"""質問ごとに状態を分けた Reader Agent。"""

from __future__ import annotations

import json
import time
from collections.abc import Mapping
from pathlib import Path

from langchain_aws import ChatBedrockConverse
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import BaseTool

from eval.models import (
    EvalCondition,
    QuestionItem,
    ReaderResult,
    ToolTrace,
)
from eval.sandbox_tools import ReadTracker, SandboxRoots, build_tools

READER_INSTRUCTIONS: dict[EvalCondition, str] = {
    EvalCondition.WIKI_ONLY: (
        "参照できるのは wiki/ 以下の Wiki だけです。source/ は開けません。"
        "Wiki に書いていない実装詳細を補わないでください。"
        "ツールは list_files、read_file、grep_search だけを使ってください。"
        "パスは wiki/ から始まる相対パスです。絶対パスと .. は拒否されます。"
        "読んでいない内容は書かず、資料に無いことは無いと答えてください。"
    ),
    EvalCondition.WIKI_PLUS_SOURCE: (
        "wiki/ を第一の参照にしてください。"
        "wiki/ だけで質問に足りる根拠があるときは、source/ を開かずにそのまま答えてください。"
        "source/ を調べるのは、実装の詳細が wiki/ に無いときと、wiki/ の記述だけでは確認できない分岐があるときだけです。"
        "質問のたびに wiki/ と source/ の両方を読む必要はありません。"
        "Wiki にしか無い記述を、ソースで確認できない実装詳細として書かないでください。"
        "ツールは list_files、read_file、grep_search だけを使ってください。"
        "パスは wiki/ または source/ から始まる相対パスです。絶対パスと .. は拒否されます。"
        "読んでいない内容は書かず、資料に無いことは無いと答えてください。"
    ),
    EvalCondition.SOURCE_ONLY: (
        "参照できるのは source/ 以下のソースだけです。wiki/ はありません。"
        "ツールは list_files、read_file、grep_search だけを使ってください。"
        "パスは source/ から始まる相対パスです。絶対パスと .. は拒否されます。"
        "読んでいない内容は書かず、資料に無いことは無いと答えてください。"
    ),
}

MAX_TURNS_ANSWER = "最大ターン数に達したため、調査を打ち切りました。"
DEFAULT_BEDROCK_MODEL_ID = "global.openai.gpt-6.2-sol"
_MAX_TURNS_SUMMARY = (
    "ツール呼び出しの上限に達しました。これ以上ツールを呼ばず、これまでに取得した情報だけを使って質問への回答を簡潔にまとめてください。"
)


def create_bedrock_chat_model(
    model_id: str = DEFAULT_BEDROCK_MODEL_ID,
    region_name: str = "ap-northeast-1",
    max_tokens: int = 4096,
    temperature: float | None = None,
) -> BaseChatModel:
    kwargs: dict[str, object] = {
        "model": model_id,
        "region_name": region_name,
        "max_tokens": max_tokens,
    }
    if temperature is not None:
        kwargs["temperature"] = temperature
    return ChatBedrockConverse(**kwargs)


def message_text(message: BaseMessage) -> str:
    content = message.content
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return ""
    parts: list[str] = []
    for block in content:
        if isinstance(block, str):
            parts.append(block)
        elif isinstance(block, dict):
            text = block.get("text")
            if isinstance(text, str):
                parts.append(text)
    return "".join(parts)


def usage_counts(message: AIMessage) -> tuple[int, int, int]:
    raw = getattr(message, "usage_metadata", None)
    if not raw:
        return 0, 0, 0

    def pick(key: str) -> int:
        if isinstance(raw, Mapping):
            value = raw.get(key)
        else:
            value = getattr(raw, key, None)
        if value is None:
            return 0
        return int(value)

    incoming = pick("input_tokens")
    outgoing = pick("output_tokens")
    total = pick("total_tokens")
    if total == 0:
        total = incoming + outgoing
    return incoming, outgoing, total


class ReaderAgent:
    def __init__(
        self,
        llm: BaseChatModel,
        condition: EvalCondition,
        wiki_dir: Path | None,
        source_dir: Path | None,
        model_slug: str = "",
        max_turns: int = 25,
    ) -> None:
        if max_turns < 1:
            raise ValueError("max_turns は 1 以上にしてください")
        self.llm = llm
        self.roots = SandboxRoots(condition, wiki_dir, source_dir)
        self.model_slug = model_slug
        self.max_turns = max_turns

    def run(self, question: QuestionItem) -> ReaderResult:
        tracker = ReadTracker()
        tools = build_tools(self.roots, tracker)
        tool_map = {tool.name: tool for tool in tools}
        bound = self.llm.bind_tools(tools)
        messages: list[BaseMessage] = [
            SystemMessage(content=READER_INSTRUCTIONS[self.roots.condition]),
            HumanMessage(content=question.question),
        ]
        started = time.monotonic()
        llm_calls = 0
        tool_call_count = 0
        input_tokens = 0
        output_tokens = 0
        total_tokens = 0
        traces: list[ToolTrace] = []
        answer = ""
        hit_max_turns = False

        def take(response: BaseMessage) -> AIMessage:
            nonlocal llm_calls, input_tokens, output_tokens, total_tokens
            message = response if isinstance(response, AIMessage) else AIMessage(content=message_text(response))
            llm_calls += 1
            incoming, outgoing, total = usage_counts(message)
            input_tokens += incoming
            output_tokens += outgoing
            total_tokens += total
            return message

        for _ in range(self.max_turns):
            ai = take(bound.invoke(messages))
            messages.append(ai)
            calls = list(ai.tool_calls or [])
            if not calls:
                answer = message_text(ai)
                break
            for call in calls:
                output = _run_tool(tool_map, call)
                tool_call_count += 1
                args = call.get("args") if isinstance(call.get("args"), dict) else {}
                traces.append(
                    ToolTrace(
                        tool_name=str(call.get("name") or ""),
                        args=args,
                        output_chars=len(output),
                    )
                )
                messages.append(
                    ToolMessage(
                        content=output,
                        tool_call_id=str(call.get("id") or f"call-{tool_call_count}"),
                    )
                )
        else:
            hit_max_turns = True
            summary = take(self.llm.invoke([*messages, HumanMessage(content=_MAX_TURNS_SUMMARY)]))
            answer = message_text(summary) or MAX_TURNS_ANSWER
        return ReaderResult(
            question_id=question.id,
            condition=self.roots.condition,
            model_slug=self.model_slug,
            answer=answer,
            read_files=list(tracker.read_files),
            read_excerpts=list(tracker.excerpts),
            tool_traces=traces,
            tool_call_count=tool_call_count,
            llm_calls=llm_calls,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            total_tokens=total_tokens,
            duration_sec=round(time.monotonic() - started, 3),
            hit_max_turns=hit_max_turns,
        )


def _run_tool(tool_map: Mapping[str, BaseTool], call: Mapping[str, object]) -> str:
    name = str(call.get("name") or "")
    args = call.get("args") or {}
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except json.JSONDecodeError:
            return "ツール引数が JSON ではありません"
    if not isinstance(args, dict):
        return "ツール引数の形が不正です"
    tool = tool_map.get(name)
    if tool is None:
        return f"未知のツールです: {name}"
    try:
        result = tool.invoke(args)
    except Exception as exc:
        return f"ツール実行に失敗しました: {exc}"
    if isinstance(result, str):
        return result
    return str(result)
