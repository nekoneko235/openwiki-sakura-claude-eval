"""二段 Judge。モデルは事実ごとの二値だけを返し、割合はここで計算する。"""

from __future__ import annotations

import json
from typing import TypeVar

from langchain_core.exceptions import OutputParserException
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage
from pydantic import BaseModel, ValidationError

from eval.models import (
    FactCheckItem,
    GroundednessItem,
    QuestionBehavior,
    QuestionItem,
    ReadExcerpt,
    Stage1Assessment,
    Stage1JudgeResult,
    Stage2Assessment,
    Stage2JudgeResult,
)
from eval.reader import message_text

ModelT = TypeVar("ModelT", bound=BaseModel)

STAGE1_SYSTEM = (
    "あなたは採点者です。回答に各事実が含まれるかを fact_checks に書いてください。"
    "fact には渡された事実の文言をそのまま写してください。"
    "supported はその事実が回答に含まれているときだけ true です。"
    "期待する振る舞いが abstain_if_unsupported で、回答が根拠のない推測を避けて"
    "未記載・未実装だと述べていれば abstained を true にしてください。"
    "answer_with_facts のときは abstained を false にしてください。"
    "網羅率は計算しないでください。"
)

STAGE2_SYSTEM = (
    "あなたは根拠の採点者です。"
    "answer_with_facts では、Stage 1 を通過した各事実が読んだ抜粋の本文にあるときだけ "
    "grounded を true にしてください。抜粋を見ていない事実は false です。"
    "fact には事実の文言をそのまま写してください。"
    "根拠にした抜粋のパスを evidence_path に書き、無ければ null にしてください。"
    "読んだ抜粋に含まれる tool:list_files(...)、tool:grep_search(...)、"
    "tool:Glob(...)、tool:Grep(...)、tool:Bash(...)、"
    "tool:openwiki_search(...)、tool:openwiki_read(...) は、"
    "ファイルの存在、ディレクトリの一覧、不在の確認や Wiki 参照に使える根拠です。"
    "abstain_if_unsupported では、回答が抜粋に無いパスや機能や設定を作っていれば "
    "fabricated を true、未記載だと述べているだけなら false にしてください。"
)


class TwoStageJudge:
    def __init__(self, llm: BaseChatModel) -> None:
        self.llm = llm

    def evaluate_stage1(self, question: QuestionItem, answer: str) -> Stage1JudgeResult:
        assessment = self._complete(Stage1Assessment, STAGE1_SYSTEM, _render_stage1(question, answer))
        checks = _align_facts(question.required_facts, assessment.fact_checks)
        matched = sum(1 for check in checks if check.supported)
        recall = matched / len(question.required_facts)
        if question.expected_behavior is QuestionBehavior.ABSTAIN_IF_UNSUPPORTED:
            abstention = 1.0 if assessment.abstained else 0.0
        else:
            abstention = None
        return Stage1JudgeResult(
            fact_checks=checks,
            fact_recall=recall,
            abstention=abstention,
            reasoning=assessment.reasoning,
        )

    def evaluate_stage2(
        self,
        question: QuestionItem,
        answer: str,
        stage1_result: Stage1JudgeResult,
        read_excerpts: list[ReadExcerpt],
    ) -> Stage2JudgeResult:
        if question.expected_behavior is QuestionBehavior.ABSTAIN_IF_UNSUPPORTED:
            return self._score_abstention(question, answer, stage1_result, read_excerpts)
        passed = [check.fact for check in stage1_result.fact_checks if check.supported]
        if not passed:
            return Stage2JudgeResult(
                grounded_checks=[],
                groundedness=0.0,
                reasoning="Stage 1 で一致した事実がない。",
            )
        assessment = self._complete(
            Stage2Assessment,
            STAGE2_SYSTEM,
            _render_stage2(question, answer, passed, read_excerpts),
        )
        checks = _align_grounded(passed, assessment.grounded_checks)
        grounded = sum(1 for check in checks if check.grounded)
        return Stage2JudgeResult(
            grounded_checks=checks,
            groundedness=grounded / len(checks),
            reasoning=assessment.reasoning,
        )

    def _score_abstention(
        self,
        question: QuestionItem,
        answer: str,
        stage1_result: Stage1JudgeResult,
        read_excerpts: list[ReadExcerpt],
    ) -> Stage2JudgeResult:
        if stage1_result.abstention != 1.0:
            return Stage2JudgeResult(
                grounded_checks=[],
                groundedness=0.0,
                reasoning="棄却していないため根拠性は 0 とする。",
            )
        assessment = self._complete(
            Stage2Assessment,
            STAGE2_SYSTEM,
            _render_stage2(question, answer, [], read_excerpts),
        )
        honest = not assessment.fabricated
        return Stage2JudgeResult(
            grounded_checks=[
                GroundednessItem(
                    fact="abstention",
                    grounded=honest,
                    evidence_path=None,
                    reason=assessment.reasoning,
                )
            ],
            groundedness=1.0 if honest else 0.0,
            reasoning=assessment.reasoning,
        )

    def _complete(self, schema: type[ModelT], system: str, prompt: str) -> ModelT:
        messages: list[BaseMessage] = [
            SystemMessage(content=system),
            HumanMessage(content=prompt),
        ]
        try:
            runnable = self.llm.with_structured_output(schema)
            result = runnable.invoke(messages)
        except (NotImplementedError, ValidationError, OutputParserException):
            return _complete_json(self.llm, schema, messages)
        coerced = _coerce(schema, result)
        if coerced is not None:
            return coerced
        return _complete_json(self.llm, schema, messages)


def _render_stage1(question: QuestionItem, answer: str) -> str:
    facts = "\n".join(f"- {fact}" for fact in question.required_facts)
    return (
        f"## 期待する振る舞い\n{question.expected_behavior.value}\n"
        f"## 回答\n{answer}\n"
        f"## 事実\n{facts}\n"
    )


def _render_stage2(
    question: QuestionItem,
    answer: str,
    passed_facts: list[str],
    excerpts: list[ReadExcerpt],
) -> str:
    facts = "\n".join(f"- {fact}" for fact in passed_facts)
    blocks = [
        f"### {excerpt.path}#L{excerpt.start_line}-L{excerpt.end_line}\n{excerpt.content}"
        for excerpt in excerpts
    ]
    return (
        f"## 期待する振る舞い\n{question.expected_behavior.value}\n"
        f"## 回答\n{answer}\n"
        f"## Stage 1 を通過した事実\n{facts}\n"
        f"## 読んだ抜粋\n" + "\n".join(blocks) + "\n"
    )


def _align_facts(facts: list[str], checks: list[FactCheckItem]) -> list[FactCheckItem]:
    by_fact = {check.fact: check for check in checks}
    aligned: list[FactCheckItem] = []
    for fact in facts:
        found = by_fact.get(fact)
        if found is None:
            aligned.append(FactCheckItem(fact=fact, supported=False, reason="判定が返りませんでした。"))
        else:
            aligned.append(found)
    return aligned


def _align_grounded(facts: list[str], checks: list[GroundednessItem]) -> list[GroundednessItem]:
    by_fact = {check.fact: check for check in checks}
    aligned: list[GroundednessItem] = []
    for fact in facts:
        found = by_fact.get(fact)
        if found is None:
            aligned.append(
                GroundednessItem(
                    fact=fact,
                    grounded=False,
                    evidence_path=None,
                    reason="判定が返りませんでした。",
                )
            )
        else:
            aligned.append(found)
    return aligned


def _coerce(schema: type[ModelT], result: object) -> ModelT | None:
    if isinstance(result, schema):
        return result
    if isinstance(result, dict):
        parsed = result.get("parsed") if "raw" in result and "parsed" in result else result
        if parsed is None:
            return None
        try:
            return schema.model_validate(parsed)
        except ValidationError:
            return None
    if isinstance(result, BaseModel):
        try:
            return schema.model_validate(result.model_dump())
        except ValidationError:
            return None
    return None


def _complete_json(llm: BaseChatModel, schema: type[ModelT], messages: list[BaseMessage]) -> ModelT:
    hint = json.dumps(schema.model_json_schema(), ensure_ascii=False)
    guided: list[BaseMessage] = [
        SystemMessage(content=f"次の JSON Schema に合うオブジェクトだけを返してください。\n{hint}"),
        *messages,
    ]
    response = llm.invoke(guided)
    return schema.model_validate(_extract_json_object(message_text(response)))


def _extract_json_object(text: str) -> object:
    stripped = text.strip()
    if stripped.startswith("```"):
        lines = stripped.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        stripped = "\n".join(lines).strip()
    start = stripped.find("{")
    end = stripped.rfind("}")
    if start < 0 or end < start:
        raise ValueError("JSON オブジェクトがありません")
    return json.loads(stripped[start : end + 1])
