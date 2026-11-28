#!/usr/bin/env python3
"""隔離した Claude Code と二段 Judge で質問セットを採点する。"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from eval.claude_runner import (
    DEFAULT_EFFORT,
    DEFAULT_MAX_BUDGET_USD,
    DEFAULT_TIMEOUT_SEC,
    IMAGE_NAME,
    OPENWIKI_MCP_CONFIG_PATH,
    VALID_EFFORTS,
    ClaudeRunError,
    ClaudeRunResult,
    CommandRunner,
    aws_credentials_dir,
    claude_cli_args,
    container_env,
    default_dockerfile,
    ensure_docker_image,
    parse_claude_stream_json,
    prepare_isolated_workspace,
    run_claude_in_container,
)
from eval.dataset import load_questions, sync_dataset
from eval.judge import TwoStageJudge
from eval.models import EvalCondition, QuestionItem
from eval.reader import DEFAULT_BEDROCK_MODEL_ID, create_bedrock_chat_model
from scripts.run_openwiki import RunError, build_child_env, load_env_file, redact_env

DEFAULT_CLAUDE_MODEL = "global.anthropic.claude-sonnet-5-5"
EXPLICIT_WIKI_PROMPT_PREFIX = (
    "まずこのリポジトリの OpenWiki（openwiki_search / openwiki_read、利用不可なら openwiki/quickstart.md）で"
    "関連箇所を確認し、必要に応じてソースコードで裏付けてから次の質問に答えてください。\n\n"
)
SUPPORTED_CONDITIONS = frozenset({EvalCondition.SOURCE_ONLY, EvalCondition.WIKI_PLUS_SOURCE})
CLAUDE_METRIC_KEYS = (
    "fact_recall",
    "groundedness",
    "abstention",
    "tool_call_count",
    "total_tokens_k",
    "total_cost_usd",
    "duration_sec",
    "num_turns",
    "wiki_read_count",
    "source_read_count",
)
_OUTPUT_KEYS = (
    "answer",
    "input_tokens",
    "cache_creation_input_tokens",
    "cache_read_input_tokens",
    "output_tokens",
    "total_tokens",
    *CLAUDE_METRIC_KEYS,
)
_SLUG_RE = re.compile(r"[A-Za-z0-9._-]+")
_SECRET_KEY = re.compile(
    r"(API_KEY|ACCESS_KEY|(^|_)(SECRET|PASSWORD|CREDENTIALS?|TOKEN)($|_))",
    re.IGNORECASE,
)
_INT_SUM_KEYS = (
    "tool_call_count",
    "input_tokens",
    "cache_creation_input_tokens",
    "cache_read_input_tokens",
    "output_tokens",
    "total_tokens",
    "num_turns",
    "wiki_read_count",
    "source_read_count",
)
_FLOAT_SUM_KEYS = (
    "total_cost_usd",
    "duration_sec",
)


class EvalError(Exception):
    pass


@dataclass(frozen=True)
class ClaudeEvalConfig:
    condition: EvalCondition
    model_slug: str
    claude_model: str
    judge_model: str
    questions_path: Path
    outputs_root: Path
    repo_dir: Path
    dataset_name: str
    experiment_prefix: str
    sync_dataset: bool
    limit: int | None
    dry_run: bool
    env_file: Path
    report_dir: Path
    skip_docker_build: bool
    rebuild_docker: bool = False
    timeout_sec: float | None = DEFAULT_TIMEOUT_SEC
    max_budget_usd: float | None = DEFAULT_MAX_BUDGET_USD
    claude_effort: str | None = DEFAULT_EFFORT
    openwiki_mcp: bool = False
    explicit_wiki_prompt: bool = False


@dataclass(frozen=True)
class ClaudeTargets:
    wiki_dir: Path | None
    agents_path: Path | None
    source_dir: Path


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Claude Code と二段 Judge で質問セットを採点する")
    parser.add_argument("--condition", required=True, choices=[item.value for item in EvalCondition])
    parser.add_argument("--model-slug", default=None)
    parser.add_argument("--claude-model", default=DEFAULT_CLAUDE_MODEL)
    parser.add_argument("--claude-effort", default=DEFAULT_EFFORT, choices=sorted(VALID_EFFORTS))
    parser.add_argument("--judge-model", default=DEFAULT_BEDROCK_MODEL_ID)
    parser.add_argument("--questions", type=Path, default=Path("eval/questions.json"))
    parser.add_argument("--outputs-root", type=Path, default=Path("outputs"))
    parser.add_argument("--repo-dir", type=Path, default=Path("repos/openevals"))
    parser.add_argument("--dataset-name", default="openwiki-sakura-eval-openevals-v2")
    parser.add_argument("--experiment-prefix", default=None)
    parser.add_argument("--sync-dataset", action="store_true")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--timeout-sec", type=float, default=DEFAULT_TIMEOUT_SEC)
    parser.add_argument("--max-budget-usd", type=float, default=DEFAULT_MAX_BUDGET_USD)
    parser.add_argument("--openwiki-mcp", action="store_true")
    parser.add_argument("--explicit-wiki-prompt", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--env-file", type=Path, default=Path(".env"))
    parser.add_argument("--report-dir", type=Path, default=Path("outputs/eval-claude"))
    parser.add_argument("--skip-docker-build", action="store_true")
    parser.add_argument("--rebuild-docker", action="store_true")
    return parser.parse_args(argv)


def resolve_config(args: argparse.Namespace) -> ClaudeEvalConfig:
    condition = EvalCondition(args.condition)
    if condition not in SUPPORTED_CONDITIONS:
        raise EvalError("claude 評価の条件は source_only と wiki_plus_source です")
    model_slug = _resolve_model_slug(condition, args.model_slug)
    if args.openwiki_mcp and condition is not EvalCondition.WIKI_PLUS_SOURCE:
        raise EvalError("--openwiki-mcp は wiki_plus_source 条件でのみ指定できます")
    if args.explicit_wiki_prompt and condition is not EvalCondition.WIKI_PLUS_SOURCE:
        raise EvalError("--explicit-wiki-prompt は wiki_plus_source 条件でのみ指定できます")
    if args.limit is not None and args.limit < 1:
        raise EvalError("--limit は 1 以上にしてください")
    if not str(args.claude_model).strip():
        raise EvalError("--claude-model が空です")
    if args.timeout_sec is not None and args.timeout_sec <= 0:
        raise EvalError("--timeout-sec は正の数値にしてください")
    if args.max_budget_usd is not None and args.max_budget_usd <= 0:
        raise EvalError("--max-budget-usd は正の数値にしてください")
    suffix = _mode_suffix(bool(args.openwiki_mcp), bool(args.explicit_wiki_prompt))
    prefix = args.experiment_prefix or f"claude-{condition.value}-{model_slug}{suffix}"
    return ClaudeEvalConfig(
        condition=condition,
        model_slug=model_slug,
        claude_model=args.claude_model,
        judge_model=args.judge_model,
        questions_path=_resolve_path(args.questions),
        outputs_root=_resolve_path(args.outputs_root),
        repo_dir=_resolve_path(args.repo_dir),
        dataset_name=args.dataset_name,
        experiment_prefix=prefix,
        sync_dataset=args.sync_dataset,
        limit=args.limit,
        dry_run=args.dry_run,
        env_file=_resolve_path(args.env_file),
        report_dir=_resolve_path(args.report_dir),
        skip_docker_build=args.skip_docker_build,
        rebuild_docker=bool(args.rebuild_docker),
        timeout_sec=args.timeout_sec,
        max_budget_usd=args.max_budget_usd,
        claude_effort=args.claude_effort,
        openwiki_mcp=bool(args.openwiki_mcp),
        explicit_wiki_prompt=bool(args.explicit_wiki_prompt),
    )


def resolve_targets(config: ClaudeEvalConfig) -> ClaudeTargets:
    source_dir = config.repo_dir.resolve()
    if not source_dir.is_dir():
        raise EvalError(f"ソースディレクトリがありません: {source_dir}")
    wiki_dir = None
    agents_path = None
    if config.condition is EvalCondition.WIKI_PLUS_SOURCE:
        wiki_dir = (config.outputs_root / config.model_slug / "openwiki").resolve()
        agents_path = (config.outputs_root / config.model_slug / "AGENTS.md").resolve()
        if not wiki_dir.is_dir():
            raise EvalError(f"Wiki ディレクトリがありません: {wiki_dir}")
        if not agents_path.is_file():
            raise EvalError(f"AGENTS.md がありません: {agents_path}")
    return ClaudeTargets(wiki_dir=wiki_dir, agents_path=agents_path, source_dir=source_dir)


def format_plan(
    config: ClaudeEvalConfig,
    questions: Sequence[QuestionItem],
    targets: ClaudeTargets,
    env: Mapping[str, str],
) -> str:
    sample_id = questions[0].id if questions else ""
    planned_env = container_env(env, claude_model=config.claude_model, question_id=sample_id)
    payload = {
        "condition": config.condition.value,
        "model_slug": config.model_slug,
        "claude_model": config.claude_model,
        "claude_effort": config.claude_effort,
        "judge_model": config.judge_model,
        "image": IMAGE_NAME,
        "dockerfile": str(default_dockerfile()),
        "skip_docker_build": config.skip_docker_build,
        "rebuild_docker": config.rebuild_docker,
        "timeout_sec": config.timeout_sec,
        "max_budget_usd": config.max_budget_usd,
        "openwiki_mcp": config.openwiki_mcp,
        "explicit_wiki_prompt": config.explicit_wiki_prompt,
        "wiki_dir": str(targets.wiki_dir) if targets.wiki_dir else None,
        "agents_path": str(targets.agents_path) if targets.agents_path else None,
        "source_dir": str(targets.source_dir),
        "questions": [question.id for question in questions],
        "question_count": len(questions),
        "dataset_name": config.dataset_name,
        "experiment_prefix": config.experiment_prefix,
        "sync_dataset": config.sync_dataset,
        "limit": config.limit,
        "report_dir": str(config.report_dir),
        "env_file": str(config.env_file),
        "env": redact_env(env),
        "container_env": _redact_mapping(planned_env),
        "claude_args": claude_cli_args(
            _prompt_for_question(questions[0].question, config.explicit_wiki_prompt) if questions else "",
            config.claude_model,
            effort=config.claude_effort,
            max_budget_usd=config.max_budget_usd,
            mcp_config=OPENWIKI_MCP_CONFIG_PATH if config.openwiki_mcp else None,
        ),
    }
    return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"


def score_claude_question(judge: TwoStageJudge, question: QuestionItem, result: ClaudeRunResult) -> dict[str, Any]:
    stage1 = judge.evaluate_stage1(question, result.answer)
    stage2 = judge.evaluate_stage2(question, result.answer, stage1, result.read_excerpts)
    usage = result.usage
    return {
        "question_id": result.question_id,
        "condition": result.condition.value,
        "model_slug": result.model_slug,
        "claude_model": result.claude_model,
        "answer": result.answer,
        "fact_recall": stage1.fact_recall,
        "groundedness": stage2.groundedness,
        "abstention": stage1.abstention,
        "tool_call_count": result.tool_call_count,
        "input_tokens": usage.input_tokens,
        "cache_creation_input_tokens": usage.cache_creation_input_tokens,
        "cache_read_input_tokens": usage.cache_read_input_tokens,
        "output_tokens": usage.output_tokens,
        "total_tokens": usage.total_tokens,
        "total_tokens_k": round(usage.total_tokens / 1000.0, 3),
        "total_cost_usd": usage.total_cost_usd,
        "num_turns": result.num_turns,
        "wiki_read_count": result.wiki_read_count,
        "source_read_count": result.source_read_count,
        "duration_sec": result.duration_sec,
        "session_id": result.session_id,
        "tool_traces": [t.model_dump() for t in result.tool_traces],
        "stage1_reasoning": stage1.reasoning,
        "stage2_reasoning": stage2.reasoning,
    }


def build_claude_report(
    condition: EvalCondition,
    model_slug: str,
    rows: Sequence[Mapping[str, Any]],
    *,
    claude_model: str,
    judge_model: str,
    openwiki_mcp: bool = False,
    explicit_wiki_prompt: bool = False,
    errors: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    abstentions = [float(row["abstention"]) for row in rows if row["abstention"] is not None]
    error_map = dict(errors) if errors else {}
    summary: dict[str, Any] = {
        "question_count": len(rows),
        "error_count": len(error_map),
        "fact_recall_mean": _mean([float(row["fact_recall"]) for row in rows]),
        "groundedness_mean": _mean([float(row["groundedness"]) for row in rows]),
        "abstention_mean": _mean(abstentions),
    }
    for key in _INT_SUM_KEYS:
        summary[f"{key}_sum"] = sum(_as_int(row[key]) for row in rows)
    for key in _FLOAT_SUM_KEYS:
        summary[f"{key}_sum"] = round(sum(_as_number(row[key]) for row in rows), 6)
    report: dict[str, Any] = {
        "condition": condition.value,
        "model_slug": model_slug,
        "claude_model": claude_model,
        "judge_model": judge_model,
        "openwiki_mcp": openwiki_mcp,
        "explicit_wiki_prompt": explicit_wiki_prompt,
        "summary": summary,
        "questions": [dict(row) for row in rows],
    }
    if error_map:
        report["errors"] = error_map
    return report


def render_claude_markdown(report: Mapping[str, Any]) -> str:
    lines = [
        f"# {report['condition']} / {report['model_slug']}",
        "",
        (
            "| question_id | fact_recall | groundedness | abstention | input_tokens | "
            "cache_creation_input_tokens | cache_read_input_tokens | output_tokens | total_tokens | "
            "total_cost_usd | num_turns | wiki_read_count | source_read_count |"
        ),
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for row in report["questions"]:
        abstention = "" if row["abstention"] is None else row["abstention"]
        lines.append(
            f"| {row['question_id']} | {row['fact_recall']} | {row['groundedness']} | {abstention} | "
            f"{row['input_tokens']} | {row['cache_creation_input_tokens']} | {row['cache_read_input_tokens']} | "
            f"{row['output_tokens']} | {row['total_tokens']} | {row['total_cost_usd']} | {row['num_turns']} | "
            f"{row['wiki_read_count']} | {row['source_read_count']} |"
        )
    summary = report["summary"]
    lines.extend(
        [
            "",
            (
                f"質問 {summary['question_count']} 件の平均は "
                f"fact_recall {summary['fact_recall_mean']}、"
                f"groundedness {summary['groundedness_mean']}。"
                f"トークン合計 {summary['total_tokens_sum']} "
                f"（入力 {summary['input_tokens_sum']}、"
                f"キャッシュ作成 {summary['cache_creation_input_tokens_sum']}、"
                f"キャッシュ読取 {summary['cache_read_input_tokens_sum']}、"
                f"出力 {summary['output_tokens_sum']}）。"
                f"費用合計 {summary['total_cost_usd_sum']} USD。"
                f"wiki 読取 {summary['wiki_read_count_sum']}、"
                f"ソース読取 {summary['source_read_count_sum']}。"
            ),
            "",
        ]
    )
    errors = report.get("errors")
    if isinstance(errors, Mapping) and errors:
        lines.append("## 失敗した質問")
        lines.append("")
        for qid, message in errors.items():
            lines.append(f"- `{qid}`: {message}")
        lines.append("")
    return "\n".join(lines)


def metric_evaluators() -> list[Any]:
    def make(key: str):
        def evaluate_metric(run: Any, example: Any) -> dict[str, Any]:
            del example
            outputs = getattr(run, "outputs", None) or {}
            return {"key": key, "score": outputs.get(key)}

        evaluate_metric.__name__ = key
        return evaluate_metric

    return [make(key) for key in CLAUDE_METRIC_KEYS]


def execute(
    config: ClaudeEvalConfig,
    base_env: Mapping[str, str],
    *,
    runner: CommandRunner | None = None,
) -> int:
    all_questions = _load_all(config)
    selected_questions = all_questions
    if config.limit is not None:
        selected_questions = all_questions[: config.limit]
    targets = resolve_targets(config)
    env = build_child_env(base_env, load_env_file(config.env_file))
    if config.dry_run:
        sys.stdout.write(format_plan(config, selected_questions, targets, env))
        return 0
    with _temporary_environ(env):
        if not config.skip_docker_build:
            ensure_docker_image(runner=runner, rebuild=config.rebuild_docker)
        if env.get("LANGSMITH_API_KEY") or env.get("CC_LANGSMITH_API_KEY"):
            return _run_langsmith(config, selected_questions, env, all_questions, runner)
        return _run_local(config, selected_questions, env, runner)


def main(argv: Sequence[str] | None = None) -> int:
    try:
        return execute(resolve_config(parse_args(argv)), os.environ)
    except (EvalError, ClaudeRunError, RunError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


def _run_local(
    config: ClaudeEvalConfig,
    questions: Sequence[QuestionItem],
    env: Mapping[str, str],
    runner: CommandRunner | None,
) -> int:
    judge = TwoStageJudge(create_bedrock_chat_model(model_id=config.judge_model))
    rows = [_run_one(config, question, env, judge, runner, "", "") for question in questions]
    return _write_report(config, rows)


def _run_langsmith(
    config: ClaudeEvalConfig,
    questions: Sequence[QuestionItem],
    env: Mapping[str, str],
    all_questions: Sequence[QuestionItem],
    runner: CommandRunner | None,
) -> int:
    from langsmith import Client, evaluate

    client_kwargs: dict[str, Any] = {"api_key": env.get("CC_LANGSMITH_API_KEY") or env.get("LANGSMITH_API_KEY")}
    endpoint = env.get("LANGSMITH_ENDPOINT")
    if endpoint:
        client_kwargs["api_url"] = endpoint
    client = Client(**client_kwargs)
    if config.sync_dataset:
        sync_dataset(client, config.dataset_name, list(all_questions))
    if not client.has_dataset(dataset_name=config.dataset_name):
        print(
            "LANGSMITH_API_KEY はありますがデータセットが無いため、ローカルレポートに書きます。"
            "登録するには --sync-dataset を指定してください。",
            file=sys.stderr,
        )
        return _run_local(config, questions, env, runner)

    wanted = {question.id for question in questions}
    examples_by_id: dict[str, Any] = {}
    for example in client.list_examples(dataset_name=config.dataset_name):
        question_id = _example_question_id(example)
        if question_id in wanted and question_id not in examples_by_id:
            examples_by_id[question_id] = example
    missing = sorted(wanted - set(examples_by_id))
    if missing:
        raise EvalError("データセットに質問がありません: " + ", ".join(missing))
    data = [examples_by_id[question.id] for question in questions]
    by_id = {question.id: question for question in questions}
    judge = TwoStageJudge(create_bedrock_chat_model(model_id=config.judge_model))
    scored: dict[str, dict[str, Any]] = {}
    errors: dict[str, str] = {}

    def target(inputs: dict[str, Any]) -> dict[str, Any]:
        question = by_id[str(inputs["question_id"])]
        dotted_order, parent_project = _parent_trace_context()
        try:
            row = _run_one(config, question, env, judge, runner, dotted_order, parent_project)
        except Exception as exc:
            errors[question.id] = str(exc)
            raise
        scored[question.id] = row
        return {key: row[key] for key in _OUTPUT_KEYS}

    evaluate(
        target,
        data=data,
        evaluators=metric_evaluators(),
        experiment_prefix=config.experiment_prefix,
        max_concurrency=1,
        client=client,
    )
    rows = [scored[question.id] for question in questions if question.id in scored]
    for question in questions:
        if question.id not in scored and question.id not in errors:
            errors[question.id] = "評価結果が記録されませんでした"
    _write_report(config, rows, errors=errors)
    if errors:
        failed_ids = ", ".join(errors)
        raise EvalError(f"一部の質問で評価に失敗しました（成功分は保存済み）: {failed_ids}")
    return 0


def _run_one(
    config: ClaudeEvalConfig,
    question: QuestionItem,
    env: Mapping[str, str],
    judge: TwoStageJudge,
    runner: CommandRunner | None,
    parent_dotted_order: str,
    parent_project: str,
) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="claude-eval-") as tmp:
        workspace = prepare_isolated_workspace(
            Path(tmp),
            config.repo_dir,
            config.condition,
            config.outputs_root,
            config.model_slug,
            use_openwiki_mcp=config.openwiki_mcp,
        )
        forwarded = container_env(
            env,
            claude_model=config.claude_model,
            question_id=question.id,
            parent_dotted_order=parent_dotted_order,
            parent_project=parent_project,
        )
        stdout = run_claude_in_container(
            workspace,
            _prompt_for_question(question.question, config.explicit_wiki_prompt),
            config.claude_model,
            forwarded,
            aws_dir=aws_credentials_dir(),
            runner=runner,
            timeout_sec=config.timeout_sec,
            effort=config.claude_effort,
            max_budget_usd=config.max_budget_usd,
            mcp_config=OPENWIKI_MCP_CONFIG_PATH if config.openwiki_mcp else None,
        )
    result = parse_claude_stream_json(
        stdout,
        question.id,
        config.condition,
        config.model_slug,
        config.claude_model,
    )
    return score_claude_question(judge, question, result)


def _parent_trace_context() -> tuple[str, str]:
    from langsmith.run_helpers import get_current_run_tree

    tree = get_current_run_tree()
    if tree is None:
        return "", ""
    order = getattr(tree, "dotted_order", "")
    dotted = order.strip() if isinstance(order, str) else ""
    session = getattr(tree, "session_name", "")
    project = session.strip() if isinstance(session, str) else ""
    return dotted, project


def _write_report(
    config: ClaudeEvalConfig,
    rows: Sequence[Mapping[str, Any]],
    *,
    errors: Mapping[str, str] | None = None,
) -> int:
    report = build_claude_report(
        config.condition,
        config.model_slug,
        rows,
        claude_model=config.claude_model,
        judge_model=config.judge_model,
        openwiki_mcp=config.openwiki_mcp,
        explicit_wiki_prompt=config.explicit_wiki_prompt,
        errors=errors,
    )
    path = _publish(config, report)
    print(f"report: {path}")
    return 0


def _publish(config: ClaudeEvalConfig, report: Mapping[str, Any]) -> Path:
    suffix = _mode_suffix(config.openwiki_mcp, config.explicit_wiki_prompt)
    json_path = config.report_dir / f"{config.condition.value}-{config.model_slug}{suffix}.json"
    markdown_path = config.report_dir / f"{config.condition.value}-{config.model_slug}{suffix}.md"
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_tmp = json_path.with_suffix(".json.tmp")
    markdown_tmp = markdown_path.with_suffix(".md.tmp")
    json_tmp.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    markdown_tmp.write_text(render_claude_markdown(report), encoding="utf-8")
    os.replace(json_tmp, json_path)
    os.replace(markdown_tmp, markdown_path)
    return json_path


def _mode_suffix(openwiki_mcp: bool, explicit_wiki_prompt: bool) -> str:
    parts: list[str] = []
    if openwiki_mcp:
        parts.append("mcp")
    if explicit_wiki_prompt:
        parts.append("explicit")
    return f"-{'-'.join(parts)}" if parts else ""


def _prompt_for_question(question: str, explicit_wiki_prompt: bool) -> str:
    if explicit_wiki_prompt:
        return f"{EXPLICIT_WIKI_PROMPT_PREFIX}{question}"
    return question


def _resolve_model_slug(condition: EvalCondition, model_slug: str | None) -> str:
    if condition is EvalCondition.SOURCE_ONLY:
        if model_slug in (None, "", "source"):
            return "source"
        raise EvalError("source_only の --model-slug は省略するか source にしてください")
    if not model_slug or model_slug == "source":
        raise EvalError("wiki_plus_source には --model-slug が必要です")
    if not _SLUG_RE.fullmatch(model_slug) or model_slug in {".", ".."}:
        raise EvalError(f"model_slug が不正です: {model_slug}")
    return model_slug


def _resolve_path(path: Path) -> Path:
    expanded = path.expanduser()
    if expanded.is_absolute():
        return expanded
    return (Path.cwd() / expanded).resolve()


def _load_all(config: ClaudeEvalConfig) -> list[QuestionItem]:
    try:
        return load_questions(config.questions_path)
    except (OSError, json.JSONDecodeError, ValidationError, ValueError) as exc:
        raise EvalError(f"質問ファイルを読めません: {exc}") from exc


def _example_question_id(example: Any) -> str | None:
    metadata = example.metadata or {}
    inputs = example.inputs or {}
    question_id = metadata.get("question_id") or inputs.get("question_id")
    if isinstance(question_id, str):
        return question_id
    return None


def _redact_mapping(env: Mapping[str, str]) -> dict[str, str]:
    return {key: "***" if _SECRET_KEY.search(key) else env[key] for key in sorted(env)}


def _mean(values: Sequence[float]) -> float | None:
    if not values:
        return None
    return round(sum(values) / len(values), 6)


def _as_int(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise EvalError(f"整数で集計できない値です: {value!r}")
    return value


def _as_number(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise EvalError(f"集計できない値です: {value!r}")
    return float(value)


@contextmanager
def _temporary_environ(env: Mapping[str, str]) -> Iterator[None]:
    previous = dict(os.environ)
    try:
        os.environ.clear()
        os.environ.update(env)
        yield
    finally:
        os.environ.clear()
        os.environ.update(previous)


if __name__ == "__main__":
    sys.exit(main())
