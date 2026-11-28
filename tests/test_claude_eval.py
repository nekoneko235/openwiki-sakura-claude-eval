"""Claude Code 評価ランナーの隔離、stream-json、レポート、dry-run。"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import BaseMessage
from pydantic import ValidationError

from eval.claude_runner import (
    DEFAULT_EFFORT,
    DEFAULT_MAX_BUDGET_USD,
    DEFAULT_TIMEOUT_SEC,
    EXCERPT_TOTAL_CHAR_CAP,
    IMAGE_CONTEXT_LABEL,
    IMAGE_NAME,
    ClaudeRunError,
    ClaudeRunResult,
    ClaudeUsage,
    build_docker_argv,
    container_env,
    docker_context_digest,
    ensure_docker_image,
    parse_claude_stream_json,
    prepare_isolated_workspace,
    run_claude_in_container,
)
from eval.judge import STAGE2_SYSTEM, TwoStageJudge
from eval.models import EvalCondition, FactCheckItem, GroundednessItem, QuestionItem, ToolTrace
from eval.reader import DEFAULT_BEDROCK_MODEL_ID
from eval.run_claude_eval import (
    DEFAULT_CLAUDE_MODEL,
    EvalError,
    build_claude_report,
    execute,
    parse_args,
    render_claude_markdown,
    resolve_config,
)

ROOT = Path(__file__).resolve().parents[1]
FACTS = [
    "事実Aは python/openevals/llm.py にある。",
    "事実Bは js/src/llm.ts にある。",
]
SLUG = "glm-sentinel-slug"


def _question(**overrides: object) -> QuestionItem:
    payload: dict[str, object] = {
        "id": "cov-01",
        "type": "coverage",
        "question": "どこに あるか",
        "expected_behavior": "answer_with_facts",
        "required_facts": list(FACTS),
        "evidence_paths": ["python/openevals/llm.py#L1-L4"],
    }
    payload.update(overrides)
    return QuestionItem.model_validate(payload)


def _ndjson(events: list[dict[str, object]]) -> str:
    return "".join(json.dumps(event, ensure_ascii=False) + "\n" for event in events)


def _assistant(*blocks: dict[str, object]) -> dict[str, object]:
    return {"type": "assistant", "message": {"role": "assistant", "content": list(blocks)}}


def _user(*blocks: dict[str, object]) -> dict[str, object]:
    return {"type": "user", "message": {"role": "user", "content": list(blocks)}}


def _use(tool_id: str, name: str, **inputs: object) -> dict[str, object]:
    return {"type": "tool_use", "id": tool_id, "name": name, "input": inputs}


def _tool_result(tool_id: str, content: object) -> dict[str, object]:
    return {"type": "tool_result", "tool_use_id": tool_id, "content": content}


def _success(**overrides: object) -> dict[str, object]:
    event: dict[str, object] = {
        "type": "result",
        "subtype": "success",
        "is_error": False,
        "result": "最終回答",
        "num_turns": 4,
        "duration_ms": 2500,
        "session_id": "sess-1",
        "total_cost_usd": 0.02,
        "usage": {
            "input_tokens": 100,
            "cache_creation_input_tokens": 20,
            "cache_read_input_tokens": 30,
            "output_tokens": 40,
        },
    }
    event.update(overrides)
    return event


def _parse(stdout: str, condition: EvalCondition = EvalCondition.WIKI_PLUS_SOURCE) -> ClaudeRunResult:
    return parse_claude_stream_json(stdout, "cov-01", condition, SLUG, DEFAULT_CLAUDE_MODEL)


def _repo(tmp: Path) -> Path:
    repo = tmp / "repo"
    source = repo / "python" / "a.py"
    source.parent.mkdir(parents=True)
    source.write_text("def llm():\n    return 1\n", encoding="utf-8")
    git = repo / ".git"
    git.mkdir()
    (git / "config").write_text("SECRET_GIT\n", encoding="utf-8")
    claude_home = repo / ".claude"
    claude_home.mkdir()
    (claude_home / "settings.json").write_text("SECRET_CLAUDE\n", encoding="utf-8")
    (repo / "CLAUDE.md").write_text("leak claude\n", encoding="utf-8")
    (repo / "AGENTS.md").write_text("leak agents\n", encoding="utf-8")
    leaked_wiki = repo / "openwiki"
    leaked_wiki.mkdir()
    (leaked_wiki / "index.md").write_text("leak wiki\n", encoding="utf-8")
    nested = repo / "docs"
    nested.mkdir()
    (nested / "CLAUDE.md").write_text("nested claude\n", encoding="utf-8")
    outside = tmp / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_text("SECRET_OUTSIDE\n", encoding="utf-8")
    (repo / "link").symlink_to(outside / "secret.txt")
    harness = tmp / "eval"
    harness.mkdir()
    (harness / "models.py").write_text("SECRET_HARNESS\n", encoding="utf-8")
    return repo


def _wiki_outputs(tmp: Path) -> Path:
    outputs = tmp / "outputs"
    wiki = outputs / SLUG / "openwiki"
    wiki.mkdir(parents=True)
    (wiki / "index.md").write_text("wiki body\n", encoding="utf-8")
    (outputs / SLUG / "AGENTS.md").write_text("agent rules\n", encoding="utf-8")
    (outputs / SLUG / "telemetry.json").write_text("SECRET_TELEMETRY\n", encoding="utf-8")
    return outputs


def _tree_text(root: Path) -> str:
    chunks: list[str] = []
    for path in sorted(root.rglob("*")):
        chunks.append(str(path.relative_to(root)))
        if path.is_file() and not path.is_symlink():
            chunks.append(path.read_text(encoding="utf-8", errors="replace"))
    return "\n".join(chunks)


def _write_questions(path: Path, questions: list[QuestionItem]) -> None:
    path.write_text(json.dumps([question.model_dump(mode="json") for question in questions]), encoding="utf-8")


def _section(text: str, heading: str) -> str:
    marker = f"## {heading}\n"
    start = text.find(marker)
    if start < 0:
        return ""
    start += len(marker)
    end = text.find("\n## ", start)
    if end < 0:
        end = len(text)
    return text[start:end]


def _bullets(body: str) -> list[str]:
    return [line[2:] for line in body.splitlines() if line.startswith("- ")]


def _flatten(messages: list[BaseMessage]) -> str:
    parts: list[str] = []
    for message in messages:
        content = message.content
        if isinstance(content, str):
            parts.append(content)
        elif isinstance(content, list):
            for block in content:
                if isinstance(block, str):
                    parts.append(block)
                elif isinstance(block, dict) and isinstance(block.get("text"), str):
                    parts.append(block["text"])
    return "\n".join(parts)


class PromptJudgeModel(BaseChatModel):
    @property
    def _llm_type(self) -> str:
        return "prompt-judge"

    def with_structured_output(self, schema, **kwargs):
        del kwargs

        class _Bound:
            def invoke(self, messages, **invoke_kwargs):
                del invoke_kwargs
                text = _flatten(messages)
                if "fact_checks" in schema.model_fields:
                    facts = _bullets(_section(text, "事実"))
                    answer = _section(text, "回答")
                    checks = [
                        FactCheckItem(fact=fact, supported=fact in answer, reason="answer")
                        for fact in facts
                    ]
                    return schema(fact_checks=checks, abstained=False, reasoning="stage1")
                facts = _bullets(_section(text, "Stage 1 を通過した事実"))
                excerpts = _section(text, "読んだ抜粋")
                checks = [
                    GroundednessItem(
                        fact=fact,
                        grounded=fact in excerpts,
                        evidence_path="python/a.py" if fact in excerpts else None,
                        reason="excerpt",
                    )
                    for fact in facts
                ]
                return schema(grounded_checks=checks, fabricated=False, reasoning="stage2")

        return _Bound()

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        del messages, stop, run_manager, kwargs
        raise AssertionError("structured output was not used")


def _scoring_stream() -> str:
    excerpt = " ".join(FACTS)
    return _ndjson(
        [
            _assistant(_use("read-1", "Read", file_path="/workspace/python/a.py")),
            _user(_tool_result("read-1", f"     1→{excerpt}")),
            _success(
                result="\n".join(FACTS),
                num_turns=2,
                duration_ms=1500,
                total_cost_usd=0.25,
                usage={
                    "input_tokens": 10,
                    "cache_creation_input_tokens": 3,
                    "cache_read_input_tokens": 4,
                    "output_tokens": 5,
                },
            ),
        ]
    )


def _assert_no_host_config_mount(argv: list[str]) -> None:
    for item in argv:
        assert "/.claude" not in item
        assert "/.cursor" not in item
        assert not item.endswith(".claude")
        assert not item.endswith(".cursor")


def _docker_env(argv: list[str]) -> dict[str, str]:
    found: dict[str, str] = {}
    for index, item in enumerate(argv):
        if item == "-e" and index + 1 < len(argv):
            key, value = argv[index + 1].split("=", 1)
            found[key] = value
    return found


def _completed(args: list[str], code: int = 0, stdout: str = "", stderr: str = "") -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess(args, code, stdout=stdout, stderr=stderr)


class TestIsolatedWorkspace:
    def test_source_only_drops_git_wiki_markers_and_outside_links(self, tmp_path: Path) -> None:
        workspace = prepare_isolated_workspace(tmp_path, _repo(tmp_path), EvalCondition.SOURCE_ONLY)
        assert (workspace / "python" / "a.py").read_text(encoding="utf-8") == "def llm():\n    return 1\n"
        assert (workspace / "docs" / "CLAUDE.md").read_text(encoding="utf-8") == "nested claude\n"
        assert not (workspace / ".git").exists()
        assert not (workspace / ".claude").exists()
        assert not (workspace / "CLAUDE.md").exists()
        assert not (workspace / "AGENTS.md").exists()
        assert not (workspace / "openwiki").exists()
        assert not (workspace / "link").exists()
        assert not (workspace / "eval").exists()
        text = _tree_text(workspace)
        for secret in ("SECRET_GIT", "SECRET_CLAUDE", "SECRET_OUTSIDE", "SECRET_HARNESS", "leak claude", "leak wiki"):
            assert secret not in text
        assert workspace.stat().st_mode & 0o004

    def test_wiki_plus_source_installs_agents_and_hides_the_slug(self, tmp_path: Path) -> None:
        repo = _repo(tmp_path)
        outputs = _wiki_outputs(tmp_path)
        workspace = prepare_isolated_workspace(
            tmp_path / "run",
            repo,
            EvalCondition.WIKI_PLUS_SOURCE,
            outputs,
            SLUG,
        )
        assert (workspace / "python" / "a.py").read_text(encoding="utf-8").startswith("def llm")
        assert (workspace / "openwiki" / "index.md").read_text(encoding="utf-8") == "wiki body\n"
        assert (workspace / "AGENTS.md").read_text(encoding="utf-8") == "agent rules\n"
        assert not (workspace / "CLAUDE.md").exists()
        assert not (workspace / ".mcp.json").exists()
        text = _tree_text(workspace)
        assert SLUG not in text
        assert "SECRET_TELEMETRY" not in text
        assert "eval" not in {path.name for path in workspace.rglob("*")}
        assert not (workspace / "eval").exists()

    def test_wiki_plus_source_with_openwiki_mcp_sets_up_git_and_mcp_json(self, tmp_path: Path) -> None:
        repo = _repo(tmp_path)
        outputs = _wiki_outputs(tmp_path)
        workspace = prepare_isolated_workspace(
            tmp_path / "mcp-run",
            repo,
            EvalCondition.WIKI_PLUS_SOURCE,
            outputs,
            SLUG,
            use_openwiki_mcp=True,
        )
        assert (workspace / ".git").is_dir()
        assert "SECRET_GIT" not in _tree_text(workspace)
        mcp = json.loads((workspace / ".mcp.json").read_text(encoding="utf-8"))
        assert mcp == {
            "mcpServers": {
                "openwiki": {
                    "command": "openwiki",
                    "args": ["mcp", "--host", "claude"],
                }
            }
        }
        with pytest.raises(ClaudeRunError, match="wiki_plus_source"):
            prepare_isolated_workspace(
                tmp_path / "bad-mcp",
                repo,
                EvalCondition.SOURCE_ONLY,
                use_openwiki_mcp=True,
            )

    def test_rejects_missing_inputs_and_wiki_only(self, tmp_path: Path) -> None:
        repo = _repo(tmp_path)
        with pytest.raises(ClaudeRunError, match="source_only と wiki_plus_source"):
            prepare_isolated_workspace(tmp_path / "a", repo, EvalCondition.WIKI_ONLY)
        with pytest.raises(ClaudeRunError, match="ソースディレクトリがありません"):
            prepare_isolated_workspace(tmp_path / "b", tmp_path / "missing", EvalCondition.SOURCE_ONLY)
        outputs = _wiki_outputs(tmp_path)
        (outputs / SLUG / "AGENTS.md").unlink()
        with pytest.raises(ClaudeRunError, match="AGENTS.md"):
            prepare_isolated_workspace(tmp_path / "c", repo, EvalCondition.WIKI_PLUS_SOURCE, outputs, SLUG)
        with pytest.raises(ClaudeRunError, match="model_slug"):
            prepare_isolated_workspace(tmp_path / "d", repo, EvalCondition.WIKI_PLUS_SOURCE, outputs, "..")


class TestParseStream:
    def test_pairs_reads_counts_wiki_and_source_and_usage(self) -> None:
        source_body = "    10→def run():\n    11→    return 1"
        stdout = "\n".join(
            [
                json.dumps({"type": "system", "subtype": "init", "session_id": "sess-1"}),
                "",
                json.dumps(_assistant(_use("t1", "Read", file_path="/workspace/openwiki/index.md"))),
                json.dumps(_user(_tool_result("t1", "     1→# Title\n     2→body\n"))),
                json.dumps(_assistant(_use("t2", "Read", file_path="/workspace/python/openevals/llm.py"))),
                json.dumps(_user(_tool_result("t2", [{"type": "text", "text": source_body}]))),
                json.dumps(_assistant(_use("t3", "Grep", pattern="exact_match", path="/workspace/python"))),
                json.dumps(_user(_tool_result("t3", "python/openevals/exact.py:1:def exact_match"))),
                json.dumps(_assistant(_use("t4", "Read", file_path="/workspace/AGENTS.md"))),
                json.dumps(_user(_tool_result("t4", "     1→agents\n"))),
                json.dumps(_assistant(_use("t5", "Bash", command="ls"))),
                json.dumps(_user(_tool_result("t5", "python\nopenwiki\n"))),
                json.dumps(_success()),
            ]
        )
        result = _parse(stdout + "\n")
        assert result.answer == "最終回答"
        assert result.session_id == "sess-1"
        assert result.num_turns == 4
        assert result.duration_sec == 2.5
        assert result.tool_call_count == 5
        assert [trace.tool_name for trace in result.tool_traces] == ["Read", "Read", "Grep", "Read", "Bash"]
        assert result.tool_traces[4].output_chars == len("python\nopenwiki\n")
        assert result.wiki_read_count == 2
        assert result.source_read_count == 2
        assert result.usage.total_tokens == 190
        assert result.usage.total_cost_usd == 0.02
        assert result.usage.cache_creation_input_tokens == 20
        assert result.usage.cache_read_input_tokens == 30
        wiki = next(excerpt for excerpt in result.read_excerpts if excerpt.path == "openwiki/index.md")
        assert wiki.content == "# Title\nbody"
        assert wiki.start_line == 1
        assert wiki.end_line == 2
        source = next(excerpt for excerpt in result.read_excerpts if excerpt.path == "python/openevals/llm.py")
        assert source.content == "def run():\n    return 1"
        assert source.start_line == 10
        assert source.end_line == 11
        assert "tool:Bash(ls)" in [excerpt.path for excerpt in result.read_excerpts]
        assert all(not path.startswith("tool:") for path in result.read_files)
        assert "openwiki/index.md" in result.read_files
        assert "AGENTS.md" in result.read_files
        assert "CLAUDE.md" not in result.read_files
        assert "python" not in result.read_files

    def test_caps_excerpt_and_keeps_full_tool_output_length(self) -> None:
        raw = "     1→" + ("x" * 9000)
        stdout = _ndjson(
            [
                _assistant(_use("t1", "Read", file_path="/workspace/python/a.py")),
                _user(_tool_result("t1", raw)),
                _success(),
            ]
        )
        result = _parse(stdout, EvalCondition.SOURCE_ONLY)
        excerpt = result.read_excerpts[0]
        assert excerpt.content == "x" * 8000
        assert len(excerpt.content) == 8000
        assert excerpt.start_line >= 1
        assert excerpt.end_line >= excerpt.start_line
        assert result.tool_traces[0].output_chars == len(raw)
        assert result.source_read_count == 1
        assert result.wiki_read_count == 0

    def test_caps_total_excerpts_at_budget_while_keeping_all_traces(self) -> None:
        events: list[dict[str, object]] = []
        raw = "     1→" + ("a" * 8000)
        for index in range(1, 9):
            tid = f"t{index}"
            events.append(_assistant(_use(tid, "Read", file_path=f"/workspace/python/f{index}.py")))
            events.append(_user(_tool_result(tid, raw)))
        events.append(_success())
        result = _parse(_ndjson(events), EvalCondition.SOURCE_ONLY)
        assert result.tool_call_count == 8
        assert len(result.read_files) == 8
        assert sum(len(excerpt.content) for excerpt in result.read_excerpts) == EXCERPT_TOTAL_CHAR_CAP
        assert len(result.read_excerpts) == 6
        assert all(trace.output_chars == len(raw) for trace in result.tool_traces)

    def test_counts_bash_file_reads_without_counting_grep_exclusions(self) -> None:
        stdout = _ndjson(
            [
                _assistant(_use("t1", "Bash", command="find /workspace -type f | grep -v -i openwiki")),
                _user(_tool_result("t1", "python/a.py\n")),
                _assistant(_use("t2", "Bash", command="cat python/a.py;cat /workspace/openwiki/index.md")),
                _user(_tool_result("t2", "# Wiki\n")),
                _assistant(_use("t3", "Bash", command="head -n 20 /workspace/.github/workflows/ci.yml")),
                _user(_tool_result("t3", "name: ci\n")),
                _assistant(_use("t4", "Glob", pattern="openwiki/**/*.md")),
                _user(_tool_result("t4", "openwiki/index.md\n")),
                _success(),
            ]
        )
        result = _parse(stdout, EvalCondition.WIKI_PLUS_SOURCE)
        assert result.wiki_read_count == 2
        assert result.source_read_count == 2
        assert "openwiki/index.md" in result.read_files
        assert "python/a.py" in result.read_files
        assert ".github/workflows/ci.yml" in result.read_files

    def test_counts_openwiki_mcp_search_and_read_as_wiki_reads(self) -> None:
        stdout = _ndjson(
            [
                _assistant(
                    _use(
                        "m1",
                        "mcp__openwiki__openwiki_search",
                        root="/workspace",
                        query="LLM-as-a-Judge",
                    )
                ),
                _user(_tool_result("m1", '{"results":[{"ref":["openwiki/architecture/llm-as-judge.md#core"]}]}')),
                _assistant(
                    _use(
                        "m2",
                        "mcp__openwiki__openwiki_read",
                        root="/workspace",
                        page="openwiki/architecture/llm-as-judge.md",
                        sections=["core"],
                    )
                ),
                _user(_tool_result("m2", "python/openevals/llm.py implements create_llm_as_judge")),
                _success(),
            ]
        )
        result = _parse(stdout, EvalCondition.WIKI_PLUS_SOURCE)
        assert result.wiki_read_count == 2
        assert result.source_read_count == 0
        assert "openwiki/architecture/llm-as-judge.md" in result.read_files
        excerpt_paths = [excerpt.path for excerpt in result.read_excerpts]
        assert "tool:openwiki_search(LLM-as-a-Judge)" in excerpt_paths
        assert "tool:openwiki_read(openwiki/architecture/llm-as-judge.md)" in excerpt_paths

    def test_line_numbers_are_at_least_one_and_offset_is_used(self) -> None:
        numbered = _parse(
            _ndjson(
                [
                    _assistant(_use("t1", "Read", file_path="notes.txt")),
                    _user(_tool_result("t1", "0→zero")),
                    _success(),
                ]
            ),
            EvalCondition.SOURCE_ONLY,
        )
        assert numbered.read_excerpts[0].start_line == 1
        assert numbered.read_excerpts[0].content == "zero"
        plain = _parse(
            _ndjson(
                [
                    _assistant(_use("t1", "Read", file_path="notes.txt", offset=4)),
                    _user(_tool_result("t1", "plain text")),
                    _success(),
                ]
            ),
            EvalCondition.SOURCE_ONLY,
        )
        assert plain.read_excerpts[0].start_line == 4
        assert plain.read_excerpts[0].content == "plain text"

    def test_failed_or_unreadable_stream_raises(self) -> None:
        failed = _ndjson([_success(is_error=True, result="rate limit", subtype="error")])
        with pytest.raises(ClaudeRunError, match="rate limit"):
            _parse(failed)
        with pytest.raises(ClaudeRunError, match="JSON"):
            _parse("not-json\n")
        with pytest.raises(ClaudeRunError, match="オブジェクト"):
            _parse("[1]\n")
        with pytest.raises(ClaudeRunError, match="結果イベント"):
            _parse(json.dumps({"type": "system"}) + "\n")

    def test_tool_count_must_match_traces(self) -> None:
        with pytest.raises(ValidationError):
            ClaudeRunResult(
                question_id="cov-01",
                condition=EvalCondition.SOURCE_ONLY,
                model_slug="source",
                claude_model=DEFAULT_CLAUDE_MODEL,
                answer="",
                read_files=[],
                read_excerpts=[],
                tool_traces=[ToolTrace(tool_name="Read", args={}, output_chars=0)],
                tool_call_count=0,
                wiki_read_count=0,
                source_read_count=0,
                num_turns=0,
                usage=ClaudeUsage(
                    input_tokens=0,
                    cache_creation_input_tokens=0,
                    cache_read_input_tokens=0,
                    output_tokens=0,
                    total_cost_usd=0,
                ),
                duration_sec=0,
                session_id="",
            )


class TestContainerContract:
    def test_env_and_argv_keep_secrets_and_host_config_out(self, tmp_path: Path) -> None:
        env = container_env(
            {
                "AWS_REGION": "us-west-2",
                "BEDROCK_AWS_REGION": "ap-northeast-1",
                "AWS_SECRET_ACCESS_KEY": "aws-sentinel",
                "LANGSMITH_API_KEY": "ls-sentinel",
                "LANGCHAIN_PROJECT": "from-host",
                "ANTHROPIC_DEFAULT_HAIKU_MODEL": "global.anthropic.claude-haiku-4-5",
                "CLAUDE_EVAL_MODEL_SLUG": SLUG,
            },
            claude_model=DEFAULT_CLAUDE_MODEL,
            question_id="cov-01",
            parent_dotted_order="dotted-parent",
            parent_project="exp-project-1",
        )
        assert env["CLAUDE_CODE_USE_BEDROCK"] == "1"
        assert env["AWS_REGION"] == "us-west-2"
        assert env["TRACE_TO_LANGSMITH"] == "true"
        assert env["CC_LANGSMITH_API_KEY"] == "ls-sentinel"
        assert env["CC_LANGSMITH_PROJECT"] == "exp-project-1"
        assert env["CC_LANGSMITH_PARENT_DOTTED_ORDER"] == "dotted-parent"
        assert env["ANTHROPIC_DEFAULT_SONNET_MODEL"] == DEFAULT_CLAUDE_MODEL
        assert env["ANTHROPIC_DEFAULT_HAIKU_MODEL"] == "global.anthropic.claude-haiku-4-5"
        metadata = json.loads(env["CC_LANGSMITH_METADATA"])
        assert metadata == {"question_id": "cov-01"}
        assert SLUG not in json.dumps(env)
        assert "aws-sentinel" not in json.dumps(env)
        assert "AWS_SECRET_ACCESS_KEY" not in env

        fallback_project = container_env(
            {"LANGCHAIN_PROJECT": "from-host"},
            claude_model=DEFAULT_CLAUDE_MODEL,
            question_id="cov-01",
        )
        assert fallback_project["CC_LANGSMITH_PROJECT"] == "from-host"

        absent = container_env(
            {},
            claude_model=DEFAULT_CLAUDE_MODEL,
            question_id="cov-01",
        )
        assert absent["AWS_REGION"] == "ap-northeast-1"
        assert absent["TRACE_TO_LANGSMITH"] == "false"
        assert absent["CC_LANGSMITH_PROJECT"] == "claude-code"
        assert "CC_LANGSMITH_API_KEY" not in absent
        assert "CC_LANGSMITH_PARENT_DOTTED_ORDER" not in absent

        claude_region = container_env(
            {"CLAUDE_AWS_REGION": "us-west-2", "AWS_REGION": "eu-west-1"},
            claude_model=DEFAULT_CLAUDE_MODEL,
            question_id="cov-01",
        )
        assert claude_region["AWS_REGION"] == "us-west-2"

        bedrock = container_env(
            {"BEDROCK_AWS_REGION": "eu-west-1"},
            claude_model=DEFAULT_CLAUDE_MODEL,
            question_id="cov-01",
        )
        assert bedrock["AWS_REGION"] == "eu-west-1"

        workspace = tmp_path / "workspace"
        workspace.mkdir()
        aws = tmp_path / ".aws"
        aws.mkdir()
        argv = build_docker_argv(
            workspace,
            "どこに あるか",
            claude_model=DEFAULT_CLAUDE_MODEL,
            env={**env, "AWS_SECRET_ACCESS_KEY": "aws-sentinel"},
            aws_dir=aws,
            container_name="claude-eval-unit",
        )
        joined = "\n".join(argv)
        assert argv[:5] == ["docker", "run", "--rm", "--name", "claude-eval-unit"]
        assert argv[argv.index("--user") + 1] == "runner"
        assert f"{workspace.resolve()}:/workspace:rw" in argv
        assert f"{aws.resolve()}:/home/runner/.aws:ro" in argv
        _assert_no_host_config_mount(argv)
        assert "aws-sentinel" not in joined
        assert SLUG not in joined
        assert argv[argv.index("claude") + 2] == "どこに あるか"
        assert "--disallowedTools" in argv
        disallowed = argv[argv.index("--disallowedTools") + 1].split(",")
        for tool_name in ("Edit", "Write", "NotebookEdit", "WebFetch", "WebSearch", "mcp__openwiki__openwiki_begin"):
            assert tool_name in disallowed
        assert "--mcp-config" not in argv
        assert "--output-format" in argv
        assert argv[argv.index("--output-format") + 1] == "stream-json"
        assert "--plugin-dir" in argv
        assert argv[argv.index("--plugin-dir") + 1].endswith("/plugins/langsmith-tracing")
        assert argv[argv.index("--effort") + 1] == DEFAULT_EFFORT
        assert argv[argv.index("--max-budget-usd") + 1] == f"{DEFAULT_MAX_BUDGET_USD:g}"
        assert IMAGE_NAME in argv

        mcp_argv = build_docker_argv(
            workspace,
            "どこに あるか",
            claude_model=DEFAULT_CLAUDE_MODEL,
            env=env,
            aws_dir=aws,
            mcp_config="/workspace/.mcp.json",
        )
        assert "--strict-mcp-config" in mcp_argv
        assert mcp_argv[mcp_argv.index("--mcp-config") + 1] == "/workspace/.mcp.json"

    def test_image_build_runs_when_missing_or_context_changed(self, tmp_path: Path) -> None:
        dockerfile = tmp_path / "Dockerfile"
        dockerfile.write_text("FROM scratch\n", encoding="utf-8")
        digest = docker_context_digest(dockerfile)
        calls: list[list[str]] = []

        def present(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
            del kwargs
            calls.append(args)
            return _completed(args, 0, stdout=f"{digest}\n")

        ensure_docker_image(dockerfile, runner=present)
        assert len(calls) == 1
        assert calls[0][:3] == ["docker", "image", "inspect"]

        calls.clear()

        def stale(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
            del kwargs
            calls.append(args)
            if "inspect" in args:
                return _completed(args, 0, stdout="old-digest\n")
            return _completed(args, 0)

        ensure_docker_image(dockerfile, runner=stale)
        assert len(calls) == 2
        assert calls[1][:2] == ["docker", "build"]
        assert f"{IMAGE_CONTEXT_LABEL}={digest}" in calls[1]

        calls.clear()
        ensure_docker_image(dockerfile, runner=present, rebuild=True)
        assert len(calls) == 1
        assert calls[0][:2] == ["docker", "build"]

        calls.clear()

        def missing(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
            del kwargs
            calls.append(args)
            if "inspect" in args:
                return _completed(args, 1, stderr="missing")
            return _completed(args, 0)

        ensure_docker_image(dockerfile, image="openwiki-claude-eval:test", runner=missing)
        assert calls[1][:2] == ["docker", "build"]
        assert "openwiki-claude-eval:test" in calls[1]
        assert str(dockerfile) in calls[1]

        def broken(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
            del kwargs
            if "inspect" in args:
                return _completed(args, 1)
            return _completed(args, 1, stderr="apt failed")

        with pytest.raises(ClaudeRunError, match="apt failed"):
            ensure_docker_image(dockerfile, runner=broken)
        with pytest.raises(ClaudeRunError, match="Dockerfile"):
            ensure_docker_image(tmp_path / "missing", runner=present)

    def test_container_failure_and_timeout_cleanup(self, tmp_path: Path) -> None:
        workspace = tmp_path / "workspace"
        workspace.mkdir()
        aws = tmp_path / ".aws"
        aws.mkdir()

        def fail(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
            del kwargs
            return _completed(args, 1, stderr="boom-docker")

        with pytest.raises(ClaudeRunError, match="boom-docker"):
            run_claude_in_container(workspace, "質問", DEFAULT_CLAUDE_MODEL, {}, aws_dir=aws, runner=fail)

        cleanup_calls: list[list[str]] = []

        def hang(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
            cleanup_calls.append(args)
            if args[:2] == ["docker", "run"]:
                assert kwargs.get("timeout") == 12.5
                raise subprocess.TimeoutExpired(args, 12.5)
            return _completed(args, 0)

        with pytest.raises(ClaudeRunError, match="タイムアウト"):
            run_claude_in_container(
                workspace,
                "質問",
                DEFAULT_CLAUDE_MODEL,
                {},
                aws_dir=aws,
                runner=hang,
                timeout_sec=12.5,
            )
        assert len(cleanup_calls) == 2
        container_name = cleanup_calls[0][cleanup_calls[0].index("--name") + 1]
        assert cleanup_calls[1] == ["docker", "rm", "-f", container_name]


class TestReport:
    def test_means_sums_and_markdown(self) -> None:
        rows = [
            {
                "question_id": "cov-01",
                "fact_recall": 0.25,
                "groundedness": 0.0,
                "abstention": None,
                "tool_call_count": 2,
                "input_tokens": 10,
                "cache_creation_input_tokens": 1,
                "cache_read_input_tokens": 2,
                "output_tokens": 3,
                "total_tokens": 16,
                "total_cost_usd": 0.25,
                "num_turns": 2,
                "wiki_read_count": 1,
                "source_read_count": 4,
                "duration_sec": 1.5,
            },
            {
                "question_id": "neg-01",
                "fact_recall": 0.75,
                "groundedness": 1.0,
                "abstention": 1.0,
                "tool_call_count": 1,
                "input_tokens": 5,
                "cache_creation_input_tokens": 0,
                "cache_read_input_tokens": 1,
                "output_tokens": 2,
                "total_tokens": 8,
                "total_cost_usd": 0.25,
                "num_turns": 1,
                "wiki_read_count": 0,
                "source_read_count": 1,
                "duration_sec": 0.5,
            },
        ]
        report = build_claude_report(
            EvalCondition.SOURCE_ONLY,
            "source",
            rows,
            claude_model=DEFAULT_CLAUDE_MODEL,
            judge_model=DEFAULT_BEDROCK_MODEL_ID,
        )
        summary = report["summary"]
        assert report["claude_model"] == DEFAULT_CLAUDE_MODEL
        assert summary["question_count"] == 2
        assert summary["fact_recall_mean"] == 0.5
        assert summary["groundedness_mean"] == 0.5
        assert summary["abstention_mean"] == 1.0
        assert summary["input_tokens_sum"] == 15
        assert summary["cache_creation_input_tokens_sum"] == 1
        assert summary["cache_read_input_tokens_sum"] == 3
        assert summary["output_tokens_sum"] == 5
        assert summary["total_tokens_sum"] == 24
        assert summary["total_cost_usd_sum"] == 0.5
        assert summary["num_turns_sum"] == 3
        assert summary["wiki_read_count_sum"] == 1
        assert summary["source_read_count_sum"] == 5
        text = render_claude_markdown(report)
        assert "| cov-01 | 0.25 | 0.0 |  |" in text
        assert "| neg-01 | 0.75 | 1.0 | 1.0 |" in text
        assert "トークン合計 24" in text
        assert "費用合計 0.5 USD" in text
        assert "wiki 読取 1" in text
        assert "ソース読取 5" in text

        rounded = build_claude_report(
            EvalCondition.SOURCE_ONLY,
            "source",
            [
                {**rows[0], "total_cost_usd": 0.1, "duration_sec": 0.1},
                {**rows[1], "total_cost_usd": 0.2, "duration_sec": 0.2},
            ],
            claude_model=DEFAULT_CLAUDE_MODEL,
            judge_model=DEFAULT_BEDROCK_MODEL_ID,
            errors={"cov-99": "timeout"},
        )
        assert rounded["summary"]["total_cost_usd_sum"] == 0.3
        assert rounded["summary"]["duration_sec_sum"] == 0.3
        assert rounded["summary"]["error_count"] == 1
        assert rounded["errors"] == {"cov-99": "timeout"}
        assert "## 失敗した質問" in render_claude_markdown(rounded)
        assert "`cov-99`: timeout" in render_claude_markdown(rounded)
        for label in (
            "tool:Glob(...)",
            "tool:Grep(...)",
            "tool:Bash(...)",
            "tool:openwiki_search(...)",
            "tool:openwiki_read(...)",
        ):
            assert label in STAGE2_SYSTEM


class TestExecute:
    def _config(self, tmp_path: Path, condition: str, slug: str | None, questions: Path) -> object:
        repo = _repo(tmp_path)
        outputs = _wiki_outputs(tmp_path)
        args = [
            "--condition",
            condition,
            "--questions",
            str(questions),
            "--repo-dir",
            str(repo),
            "--outputs-root",
            str(outputs),
            "--env-file",
            str(tmp_path / "empty.env"),
            "--report-dir",
            str(tmp_path / "report"),
            "--dataset-name",
            "sakura-eval",
            "--skip-docker-build",
        ]
        (tmp_path / "empty.env").write_text("", encoding="utf-8")
        if slug is not None:
            args.extend(["--model-slug", slug])
        return resolve_config(parse_args(args))

    def test_local_run_scores_and_dry_run_skips_docker(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        questions = tmp_path / "questions.json"
        _write_questions(questions, [_question()])
        config = self._config(tmp_path, "source_only", None, questions)
        aws = tmp_path / "aws"
        aws.mkdir()
        calls: list[list[str]] = []

        def runner(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
            del kwargs
            calls.append(args)
            return _completed(args, 0, stdout=_scoring_stream())

        monkeypatch.setattr("eval.run_claude_eval.aws_credentials_dir", lambda: aws)
        monkeypatch.setattr("eval.run_claude_eval.create_bedrock_chat_model", lambda **kwargs: PromptJudgeModel())

        def boom(*args: object, **kwargs: object) -> subprocess.CompletedProcess[str]:
            del args, kwargs
            raise AssertionError("docker was called")

        assert execute(replace(config, dry_run=True), {"AWS_SECRET_ACCESS_KEY": "aws-sentinel"}, runner=boom) == 0
        plan = json.loads(capsys.readouterr().out)
        assert plan["claude_model"] == DEFAULT_CLAUDE_MODEL
        assert plan["model_slug"] == "source"
        assert plan["skip_docker_build"] is True
        assert "aws-sentinel" not in json.dumps(plan)

        assert execute(config, {}, runner=runner) == 0
        assert calls and calls[0][0] == "docker"
        assert "CC_LANGSMITH_PARENT_DOTTED_ORDER" not in _docker_env(calls[0])
        report = json.loads((tmp_path / "report" / "source_only-source.json").read_text(encoding="utf-8"))
        row = report["questions"][0]
        assert row["fact_recall"] == 1.0
        assert row["groundedness"] == 1.0
        assert row["abstention"] is None
        assert row["input_tokens"] == 10
        assert row["cache_creation_input_tokens"] == 3
        assert row["cache_read_input_tokens"] == 4
        assert row["output_tokens"] == 5
        assert row["total_tokens"] == 22
        assert row["total_cost_usd"] == 0.25
        assert row["num_turns"] == 2
        assert row["source_read_count"] == 1
        assert row["wiki_read_count"] == 0
        markdown = (tmp_path / "report" / "source_only-source.md").read_text(encoding="utf-8")
        assert "cov-01" in markdown
        assert "トークン合計 22" in markdown

    def test_langsmith_target_passes_parent_dotted_order_and_preserves_order(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        questions = tmp_path / "questions.json"
        _write_questions(questions, [_question(id="cov-01"), _question(id="cov-02", question="次の質問")])
        config = self._config(tmp_path, "wiki_plus_source", SLUG, questions)
        aws = tmp_path / "aws"
        aws.mkdir()
        calls: list[list[str]] = []
        executed_order: list[str] = []
        seen = {"tree": 0, "prefix": ""}

        class Example:
            def __init__(self, qid: str) -> None:
                self.metadata = {"question_id": qid}
                self.inputs = {"question_id": qid}
                self.outputs: dict[str, object] = {}

        class Client:
            def __init__(self, **kwargs: object) -> None:
                self.kwargs = kwargs

            def has_dataset(self, *, dataset_name: str) -> bool:
                return dataset_name == "sakura-eval"

            def list_examples(self, *, dataset_name: str) -> list[Example]:
                assert dataset_name == "sakura-eval"
                return [Example("cov-02"), Example("cov-01")]

        def evaluate(target, data, **kwargs: object) -> None:
            seen["prefix"] = str(kwargs["experiment_prefix"])
            for example in data:
                executed_order.append(str(example.inputs["question_id"]))
                target(example.inputs)

        class Tree:
            dotted_order = "20260101T000000000000Zparent"
            session_name = f"claude-wiki_plus_source-{SLUG}-exp1"

        def fake_tree() -> Tree:
            seen["tree"] += 1
            return Tree()

        def runner(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
            del kwargs
            calls.append(args)
            return _completed(args, 0, stdout=_scoring_stream())

        monkeypatch.setattr("eval.run_claude_eval.aws_credentials_dir", lambda: aws)
        monkeypatch.setattr("eval.run_claude_eval.create_bedrock_chat_model", lambda **kwargs: PromptJudgeModel())
        monkeypatch.setattr("langsmith.Client", Client)
        monkeypatch.setattr("langsmith.evaluate", evaluate)
        monkeypatch.setattr("langsmith.run_helpers.get_current_run_tree", fake_tree)

        assert execute(config, {"LANGSMITH_API_KEY": "ls-sentinel"}, runner=runner) == 0
        assert seen["tree"] == 2
        assert executed_order == ["cov-01", "cov-02"]
        assert seen["prefix"] == f"claude-wiki_plus_source-{SLUG}"
        forwarded = _docker_env(calls[0])
        assert forwarded["CC_LANGSMITH_PARENT_DOTTED_ORDER"] == "20260101T000000000000Zparent"
        assert forwarded["CC_LANGSMITH_PROJECT"] == f"claude-wiki_plus_source-{SLUG}-exp1"
        assert forwarded["TRACE_TO_LANGSMITH"] == "true"
        assert forwarded["CC_LANGSMITH_API_KEY"] == "ls-sentinel"
        assert json.loads(forwarded["CC_LANGSMITH_METADATA"]) == {"question_id": "cov-01"}
        non_project_args = [
            item for item in calls[0] if not item.startswith("CC_LANGSMITH_PROJECT=")
        ]
        assert SLUG not in "\n".join(non_project_args)
        _assert_no_host_config_mount(calls[0])
        report = json.loads((tmp_path / "report" / f"wiki_plus_source-{SLUG}.json").read_text(encoding="utf-8"))
        assert report["model_slug"] == SLUG
        assert [row["question_id"] for row in report["questions"]] == ["cov-01", "cov-02"]
        assert report["questions"][0]["fact_recall"] == 1.0

    def test_langsmith_partial_failure_saves_successful_rows_and_raises(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        questions = tmp_path / "questions.json"
        _write_questions(questions, [_question(id="cov-01"), _question(id="cov-02", question="次の質問")])
        config = self._config(tmp_path, "source_only", None, questions)
        aws = tmp_path / "aws"
        aws.mkdir()

        class Example:
            def __init__(self, qid: str) -> None:
                self.metadata = {"question_id": qid}
                self.inputs = {"question_id": qid}
                self.outputs: dict[str, object] = {}

        class Client:
            def __init__(self, **kwargs: object) -> None:
                del kwargs

            def has_dataset(self, *, dataset_name: str) -> bool:
                return dataset_name == "sakura-eval"

            def list_examples(self, *, dataset_name: str) -> list[Example]:
                del dataset_name
                return [Example("cov-01"), Example("cov-02")]

        def evaluate(target, data, **kwargs: object) -> None:
            del kwargs
            for example in data:
                try:
                    target(example.inputs)
                except Exception:
                    pass

        call_index = {"n": 0}

        def runner(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
            del kwargs
            call_index["n"] += 1
            if call_index["n"] == 2:
                return _completed(args, 1, stderr="bedrock throttled")
            return _completed(args, 0, stdout=_scoring_stream())

        monkeypatch.setattr("eval.run_claude_eval.aws_credentials_dir", lambda: aws)
        monkeypatch.setattr("eval.run_claude_eval.create_bedrock_chat_model", lambda **kwargs: PromptJudgeModel())
        monkeypatch.setattr("langsmith.Client", Client)
        monkeypatch.setattr("langsmith.evaluate", evaluate)
        monkeypatch.setattr("langsmith.run_helpers.get_current_run_tree", lambda: None)

        with pytest.raises(EvalError, match="cov-02"):
            execute(config, {"LANGSMITH_API_KEY": "ls-sentinel"}, runner=runner)
        report = json.loads((tmp_path / "report" / "source_only-source.json").read_text(encoding="utf-8"))
        assert [row["question_id"] for row in report["questions"]] == ["cov-01"]
        assert report["summary"]["question_count"] == 1
        assert report["summary"]["error_count"] == 1
        assert "bedrock throttled" in report["errors"]["cov-02"]
        markdown = (tmp_path / "report" / "source_only-source.md").read_text(encoding="utf-8")
        assert "## 失敗した質問" in markdown
        assert "cov-02" in markdown


class TestDockerImageFiles:
    def test_image_definition_pins_versions_and_waits_for_tracer(self) -> None:
        dockerfile = (ROOT / "docker" / "claude-eval" / "Dockerfile").read_text(encoding="utf-8")
        entrypoint = (ROOT / "docker" / "claude-eval" / "entrypoint.sh").read_text(encoding="utf-8")
        assert "node:22-bookworm-slim" in dockerfile
        for package in ("ca-certificates", "git", "jq", "python3", "ripgrep"):
            assert package in dockerfile
        assert "ARG CLAUDE_CODE_VERSION=" in dockerfile
        assert "@anthropic-ai/claude-code@${CLAUDE_CODE_VERSION}" in dockerfile
        assert "ARG OPENWIKI_VERSION=" in dockerfile
        assert "openwiki@${OPENWIKI_VERSION}" in dockerfile
        assert "OPENWIKI_TELEMETRY_DISABLED=1" in dockerfile
        assert "safe.directory /workspace" in dockerfile
        assert "ARG LANGSMITH_PLUGINS_COMMIT=" in dockerfile
        assert "https://github.com/langchain-ai/langsmith-claude-code-plugins.git" in dockerfile
        assert "plugins/langsmith-tracing/bundle/dispatch.js" in dockerfile
        assert "useradd" in dockerfile
        assert "USER runner" in dockerfile
        assert "chmod 1777 /workspace\n" in dockerfile
        assert "chmod 1777 /workspace /home/runner" not in dockerfile
        assert 'ENTRYPOINT ["/usr/local/bin/claude-eval-entrypoint"]' in dockerfile
        assert "tracer.lock" in entrypoint
        assert "TRACE_TO_LANGSMITH" in entrypoint


class TestDryRunCli:
    def test_dry_run_checks_paths_redacts_secrets_and_skips_docker(self, tmp_path: Path) -> None:
        questions = tmp_path / "questions.json"
        _write_questions(
            questions,
            [_question(), _question(id="cov-02", question="次の質問")],
        )
        repo = _repo(tmp_path)
        outputs = _wiki_outputs(tmp_path)
        env_file = tmp_path / ".env"
        env_file.write_text(
            "\n".join(
                [
                    "LANGSMITH_API_KEY=ls-file-sentinel",
                    "AWS_SECRET_ACCESS_KEY=aws-file-sentinel",
                    "LANGCHAIN_PROJECT=from-file",
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        report_dir = tmp_path / "report"
        base = [
            sys.executable,
            "-m",
            "eval.run_claude_eval",
            "--questions",
            str(questions),
            "--outputs-root",
            str(outputs),
            "--repo-dir",
            str(repo),
            "--env-file",
            str(env_file),
            "--report-dir",
            str(report_dir),
        ]
        env = {
            "PATH": os.environ["PATH"],
            "HOME": str(tmp_path),
            "LANG": "C.UTF-8",
            "LC_ALL": "C.UTF-8",
            "PYTHONPATH": str(ROOT),
            "PYTHONDONTWRITEBYTECODE": "1",
            "LANGSMITH_API_KEY": "ls-proc-sentinel",
            "AWS_SECRET_ACCESS_KEY": "aws-proc-sentinel",
            "LANGCHAIN_PROJECT": "from-proc",
        }

        def run(args: list[str]) -> subprocess.CompletedProcess[str]:
            return subprocess.run(
                [*base, *args],
                cwd=ROOT,
                env=env,
                text=True,
                capture_output=True,
                check=False,
            )

        wiki_only = run(["--condition", "wiki_only", "--model-slug", SLUG, "--dry-run"])
        assert wiki_only.returncode == 2
        assert "source_only と wiki_plus_source" in wiki_only.stderr
        assert "ls-proc-sentinel" not in wiki_only.stderr

        missing_slug = run(["--condition", "wiki_plus_source", "--dry-run"])
        assert missing_slug.returncode == 2
        assert "model-slug" in missing_slug.stderr

        missing_wiki = run(
            [
                "--condition",
                "wiki_plus_source",
                "--model-slug",
                "missing-model",
                "--outputs-root",
                str(tmp_path / "empty-outputs"),
                "--dry-run",
            ]
        )
        assert missing_wiki.returncode == 2
        assert "Wiki ディレクトリがありません" in missing_wiki.stderr
        assert not report_dir.exists()

        (outputs / "partial").mkdir()
        (outputs / "partial" / "openwiki").mkdir()
        missing_agents = run(
            ["--condition", "wiki_plus_source", "--model-slug", "partial", "--dry-run"]
        )
        assert missing_agents.returncode == 2
        assert "AGENTS.md" in missing_agents.stderr

        missing_repo = run(
            [
                "--condition",
                "source_only",
                "--repo-dir",
                str(tmp_path / "missing-repo"),
                "--dry-run",
            ]
        )
        assert missing_repo.returncode == 2
        assert "ソースディレクトリがありません" in missing_repo.stderr

        rejected = run(["--condition", "source_only", "--model-slug", "demo", "--dry-run"])
        assert rejected.returncode == 2

        limited = run(["--condition", "wiki_plus_source", "--model-slug", SLUG, "--limit", "0", "--dry-run"])
        assert limited.returncode == 2

        bad_timeout = run(["--condition", "source_only", "--timeout-sec", "0", "--dry-run"])
        assert bad_timeout.returncode == 2

        bad_budget = run(["--condition", "source_only", "--max-budget-usd", "0", "--dry-run"])
        assert bad_budget.returncode == 2

        bad_mcp = run(["--condition", "source_only", "--openwiki-mcp", "--dry-run"])
        assert bad_mcp.returncode == 2

        bad_explicit = run(["--condition", "source_only", "--explicit-wiki-prompt", "--dry-run"])
        assert bad_explicit.returncode == 2

        mcp_plan = run(
            [
                "--condition",
                "wiki_plus_source",
                "--model-slug",
                SLUG,
                "--openwiki-mcp",
                "--explicit-wiki-prompt",
                "--limit",
                "1",
                "--dry-run",
            ]
        )
        assert mcp_plan.returncode == 0, mcp_plan.stderr
        mcp_payload = json.loads(mcp_plan.stdout)
        assert mcp_payload["openwiki_mcp"] is True
        assert mcp_payload["explicit_wiki_prompt"] is True
        assert mcp_payload["experiment_prefix"] == f"claude-wiki_plus_source-{SLUG}-mcp-explicit"
        assert "--mcp-config" in mcp_payload["claude_args"]
        assert mcp_payload["claude_args"][mcp_payload["claude_args"].index("--mcp-config") + 1] == "/workspace/.mcp.json"
        assert "openwiki_search" in mcp_payload["claude_args"][mcp_payload["claude_args"].index("-p") + 1]

        proc = run(
            [
                "--condition",
                "wiki_plus_source",
                "--model-slug",
                SLUG,
                "--limit",
                "1",
                "--skip-docker-build",
                "--dry-run",
            ]
        )
        assert proc.returncode == 0, proc.stderr
        for secret in ("ls-file-sentinel", "ls-proc-sentinel", "aws-file-sentinel", "aws-proc-sentinel"):
            assert secret not in proc.stdout
            assert secret not in proc.stderr
        payload = json.loads(proc.stdout)
        assert payload["condition"] == "wiki_plus_source"
        assert payload["model_slug"] == SLUG
        assert payload["claude_model"] == DEFAULT_CLAUDE_MODEL
        assert payload["claude_effort"] == DEFAULT_EFFORT
        assert payload["timeout_sec"] == DEFAULT_TIMEOUT_SEC
        assert payload["max_budget_usd"] == DEFAULT_MAX_BUDGET_USD
        assert payload["rebuild_docker"] is False
        assert payload["judge_model"] == DEFAULT_BEDROCK_MODEL_ID
        assert payload["questions"] == ["cov-01"]
        assert payload["question_count"] == 1
        assert payload["limit"] == 1
        assert payload["skip_docker_build"] is True
        assert payload["image"] == IMAGE_NAME
        assert payload["env"]["LANGCHAIN_PROJECT"] == "from-proc"
        assert payload["env"]["LANGSMITH_API_KEY"] == "***"
        assert payload["env"]["AWS_SECRET_ACCESS_KEY"] == "***"
        assert payload["container_env"]["CLAUDE_CODE_USE_BEDROCK"] == "1"
        assert payload["container_env"]["TRACE_TO_LANGSMITH"] == "true"
        assert payload["container_env"]["CC_LANGSMITH_API_KEY"] == "***"
        assert payload["container_env"]["CC_LANGSMITH_PROJECT"] == "from-proc"
        assert "CC_LANGSMITH_PARENT_DOTTED_ORDER" not in payload["container_env"]
        assert payload["claude_args"][payload["claude_args"].index("--output-format") + 1] == "stream-json"
        assert Path(payload["wiki_dir"]).is_dir()
        assert Path(payload["agents_path"]).is_file()
        assert Path(payload["source_dir"]).is_dir()
        assert not report_dir.exists()
        assert SLUG not in payload["container_env"]["CC_LANGSMITH_METADATA"]

        source_only = run(["--condition", "source_only", "--dry-run"])
        assert source_only.returncode == 0, source_only.stderr
        source_payload = json.loads(source_only.stdout)
        assert source_payload["model_slug"] == "source"
        assert source_payload["wiki_dir"] is None
        assert Path(source_payload["source_dir"]).is_dir()

        default_report = subprocess.run(
            [
                sys.executable,
                "-m",
                "eval.run_claude_eval",
                "--condition",
                "source_only",
                "--questions",
                str(questions),
                "--repo-dir",
                str(repo),
                "--env-file",
                str(env_file),
                "--dry-run",
            ],
            cwd=ROOT,
            env=env,
            text=True,
            capture_output=True,
            check=False,
        )
        assert default_report.returncode == 0, default_report.stderr
        assert json.loads(default_report.stdout)["report_dir"].endswith("outputs/eval-claude")
