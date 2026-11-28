"""Claude Code を隔離ワークスペースで実行し、stream-json から採点用の痕跡を取り出す。"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import uuid
from collections.abc import Callable, Mapping
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, computed_field, model_validator

from eval.models import EvalCondition, ReadExcerpt, ToolTrace

IMAGE_NAME = "openwiki-claude-eval:latest"
IMAGE_CONTEXT_LABEL = "openwiki.claude_eval.context_sha"
EXCERPT_CHAR_CAP = 8_000
EXCERPT_TOTAL_CHAR_CAP = 48_000
DEFAULT_EFFORT = "medium"
DEFAULT_MAX_BUDGET_USD = 2.0
DEFAULT_TIMEOUT_SEC = 600.0
VALID_EFFORTS = frozenset({"low", "medium", "high", "xhigh", "max"})
PLUGIN_DIR = "/opt/langsmith-claude-code-plugins/plugins/langsmith-tracing"
OPENWIKI_MCP_CONFIG_PATH = "/workspace/.mcp.json"
_READ_LINE = re.compile(r"^(\s*)(\d+)\u2192(.*)$")
_FILE_EXT_RE = re.compile(r"^[A-Za-z0-9._-]+\.[A-Za-z0-9]{1,10}$")
_SKIP_DIR_NAMES = frozenset({".git", ".claude"})
_WIKI_FILENAMES = frozenset({"AGENTS.md"})
_OPENWIKI_MCP_READ_TOOLS = frozenset(
    {"openwiki_search", "openwiki_read", "openwiki_list_workspaces", "openwiki_list_wikis"}
)
_PATH_KEYS = ("file_path", "path", "notebook_path")
_SEARCH_CMDS = frozenset({"grep", "egrep", "fgrep", "rg"})
_SEARCH_PATTERN_FLAGS = frozenset({"-e", "--regexp", "-f", "--file"})
_SEARCH_VALUE_FLAGS = frozenset(
    {
        "-A",
        "-B",
        "-C",
        "-m",
        "-g",
        "-t",
        "-T",
        "--max-count",
        "--glob",
        "--iglob",
        "--type",
        "--type-not",
        "--exclude",
        "--exclude-dir",
        "--include",
    }
)
_COMMON_VALUE_FLAGS = frozenset(
    {
        "-n",
        "-c",
        "-type",
        "-name",
        "-iname",
        "-path",
        "-maxdepth",
        "-mindepth",
        "-F",
        "-d",
        "-f",
        "-k",
        "-t",
    }
)
_CONTAINER_ENV_KEYS = (
    "HOME",
    "CLAUDE_CODE_USE_BEDROCK",
    "AWS_REGION",
    "AWS_PROFILE",
    "ANTHROPIC_DEFAULT_SONNET_MODEL",
    "ANTHROPIC_DEFAULT_HAIKU_MODEL",
    "TRACE_TO_LANGSMITH",
    "CC_LANGSMITH_API_KEY",
    "LANGSMITH_ENDPOINT",
    "CC_LANGSMITH_PROJECT",
    "LANGSMITH_AGENT_ID",
    "CC_LANGSMITH_PARENT_DOTTED_ORDER",
    "CC_LANGSMITH_METADATA",
)
_DISALLOWED_TOOLS = ",".join(
    (
        "Edit",
        "Write",
        "NotebookEdit",
        "WebFetch",
        "WebSearch",
        "mcp__openwiki__openwiki_begin",
        "mcp__openwiki__openwiki_submit_plan",
        "mcp__openwiki__openwiki_next_page",
        "mcp__openwiki__openwiki_inspect_page_claims",
        "mcp__openwiki__openwiki_submit_page",
        "mcp__openwiki__openwiki_finish",
    )
)

CommandRunner = Callable[..., subprocess.CompletedProcess[str]]


class ClaudeRunError(Exception):
    pass


class ClaudeUsage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    input_tokens: int = Field(ge=0)
    cache_creation_input_tokens: int = Field(ge=0)
    cache_read_input_tokens: int = Field(ge=0)
    output_tokens: int = Field(ge=0)
    total_cost_usd: float = Field(ge=0)

    @computed_field
    @property
    def total_tokens(self) -> int:
        return (
            self.input_tokens
            + self.cache_creation_input_tokens
            + self.cache_read_input_tokens
            + self.output_tokens
        )


class ClaudeRunResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question_id: str = Field(min_length=1)
    condition: EvalCondition
    model_slug: str = Field(min_length=1)
    claude_model: str = Field(min_length=1)
    answer: str
    read_files: list[str]
    read_excerpts: list[ReadExcerpt]
    tool_traces: list[ToolTrace]
    tool_call_count: int = Field(ge=0)
    wiki_read_count: int = Field(ge=0)
    source_read_count: int = Field(ge=0)
    num_turns: int = Field(ge=0)
    usage: ClaudeUsage
    duration_sec: float = Field(ge=0)
    session_id: str

    @model_validator(mode="after")
    def tool_count_matches_traces(self) -> ClaudeRunResult:
        if self.tool_call_count != len(self.tool_traces):
            raise ValueError("tool_call_count は tool_traces の件数と一致させます")
        return self


def prepare_isolated_workspace(
    tmp: Path,
    repo_dir: Path,
    condition: EvalCondition,
    outputs_root: Path | None = None,
    model_slug: str | None = None,
    *,
    use_openwiki_mcp: bool = False,
) -> Path:
    """対象リポジトリだけを `<tmp>/workspace` に置く。評価ハーネスとモデル名は入れない。"""
    if condition is EvalCondition.WIKI_ONLY:
        raise ClaudeRunError("claude 評価の条件は source_only と wiki_plus_source です")
    if use_openwiki_mcp and condition is not EvalCondition.WIKI_PLUS_SOURCE:
        raise ClaudeRunError("openwiki MCP は wiki_plus_source 条件でのみ有効にできます")
    if not repo_dir.is_dir():
        raise ClaudeRunError(f"ソースディレクトリがありません: {repo_dir}")
    workspace = tmp / "workspace"
    if workspace.exists():
        raise ClaudeRunError(f"ワークスペースが既にあります: {workspace}")
    _copy_tree(repo_dir, workspace)
    _strip_condition_files(workspace)
    if condition is EvalCondition.WIKI_PLUS_SOURCE:
        _install_wiki(workspace, outputs_root, model_slug, use_openwiki_mcp=use_openwiki_mcp)
    _relax_permissions(workspace)
    return workspace


def parse_claude_stream_json(
    stdout: str,
    question_id: str,
    condition: EvalCondition,
    model_slug: str,
    claude_model: str,
) -> ClaudeRunResult:
    events = _load_events(stdout)
    uses = _pair_tools(events)
    result_event = _success_result(events)
    excerpts: list[ReadExcerpt] = []
    traces: list[ToolTrace] = []
    read_files: list[str] = []
    wiki_read_count = 0
    source_read_count = 0
    total_excerpt_chars = 0
    for use in uses:
        output = use["output"] if use["output"] is not None else ""
        traces.append(
            ToolTrace(tool_name=use["name"], args=use["args"], output_chars=len(output))
        )
        mcp_tool = _openwiki_mcp_tool(use["name"])
        if mcp_tool is not None:
            wiki_read_count += 1
            if mcp_tool == "openwiki_read":
                page = use["args"].get("page")
                if isinstance(page, str) and page.strip():
                    disp = _display_path(page)
                    if disp and disp not in read_files:
                        read_files.append(disp)
            excerpt_path = _tool_label(use["name"], use["args"])
        else:
            path = _tool_path(use["args"])
            if path is not None:
                display = _display_path(path)
                kind = _read_kind(path)
                if kind == "wiki":
                    wiki_read_count += 1
                elif kind == "source":
                    source_read_count += 1
                if use["name"] == "Read" and display and display not in read_files:
                    read_files.append(display)
                excerpt_path = display or path
            else:
                if use["name"] == "Bash":
                    bash_paths = _bash_paths(use["args"])
                    kinds = {_read_kind(bp) for bp in bash_paths}
                    if "wiki" in kinds:
                        wiki_read_count += 1
                    if "source" in kinds:
                        source_read_count += 1
                    for bp in bash_paths:
                        disp = _display_path(bp)
                        if disp and disp not in read_files:
                            read_files.append(disp)
                elif use["name"] in {"Glob", "Grep"}:
                    pattern_kind = _pattern_kind(use["args"])
                    if pattern_kind == "wiki":
                        wiki_read_count += 1
                    elif pattern_kind == "source":
                        source_read_count += 1
                excerpt_path = _tool_label(use["name"], use["args"])
        remaining = EXCERPT_TOTAL_CHAR_CAP - total_excerpt_chars
        if remaining > 0:
            body, start_line, end_line = _excerpt_body(
                use["name"],
                use["args"],
                output,
                max_chars=min(EXCERPT_CHAR_CAP, remaining),
            )
            total_excerpt_chars += len(body)
            excerpts.append(
                ReadExcerpt(
                    path=excerpt_path,
                    start_line=start_line,
                    end_line=end_line,
                    content=body,
                )
            )
    usage = _usage_from_result(result_event)
    return ClaudeRunResult(
        question_id=question_id,
        condition=condition,
        model_slug=model_slug,
        claude_model=claude_model,
        answer=_answer_text(result_event),
        read_files=read_files,
        read_excerpts=excerpts,
        tool_traces=traces,
        tool_call_count=len(traces),
        wiki_read_count=wiki_read_count,
        source_read_count=source_read_count,
        num_turns=_optional_nonneg_int(result_event.get("num_turns"), "num_turns"),
        usage=usage,
        duration_sec=_duration_sec(result_event),
        session_id=_session_id(result_event),
    )


def container_env(
    env: Mapping[str, str],
    *,
    claude_model: str,
    question_id: str,
    parent_dotted_order: str = "",
    parent_project: str = "",
) -> dict[str, str]:
    """コンテナに渡す環境変数だけを返す。モデル名や条件名は入れない。"""
    api_key = env.get("CC_LANGSMITH_API_KEY") or env.get("LANGSMITH_API_KEY") or ""
    project = (
        parent_project
        or env.get("CC_LANGSMITH_PROJECT")
        or env.get("LANGSMITH_PROJECT")
        or env.get("LANGCHAIN_PROJECT")
        or "claude-code"
    )
    region = (
        env.get("CLAUDE_AWS_REGION")
        or env.get("AWS_REGION")
        or env.get("BEDROCK_AWS_REGION")
        or "ap-northeast-1"
    )
    values = {
        "HOME": "/home/runner",
        "CLAUDE_CODE_USE_BEDROCK": "1",
        "AWS_REGION": region,
        "ANTHROPIC_DEFAULT_SONNET_MODEL": env.get("ANTHROPIC_DEFAULT_SONNET_MODEL") or claude_model,
        "TRACE_TO_LANGSMITH": "true" if api_key else "false",
        "CC_LANGSMITH_PROJECT": project,
        "CC_LANGSMITH_METADATA": env.get("CC_LANGSMITH_METADATA")
        or json.dumps({"question_id": question_id}, ensure_ascii=False, separators=(",", ":")),
    }
    haiku_model = env.get("ANTHROPIC_DEFAULT_HAIKU_MODEL")
    if haiku_model:
        values["ANTHROPIC_DEFAULT_HAIKU_MODEL"] = haiku_model
    profile = env.get("CLAUDE_AWS_PROFILE") or env.get("AWS_PROFILE")
    if profile:
        values["AWS_PROFILE"] = profile
    if api_key:
        values["CC_LANGSMITH_API_KEY"] = api_key
    endpoint = env.get("LANGSMITH_ENDPOINT")
    if endpoint:
        values["LANGSMITH_ENDPOINT"] = endpoint
    agent_id = env.get("LANGSMITH_AGENT_ID")
    if agent_id:
        values["LANGSMITH_AGENT_ID"] = agent_id
    if parent_dotted_order:
        values["CC_LANGSMITH_PARENT_DOTTED_ORDER"] = parent_dotted_order
    return values


def claude_cli_args(
    question: str,
    claude_model: str,
    *,
    effort: str | None = DEFAULT_EFFORT,
    max_budget_usd: float | None = DEFAULT_MAX_BUDGET_USD,
    mcp_config: str | None = None,
) -> list[str]:
    argv = [
        "claude",
        "-p",
        question,
        "--model",
        claude_model,
        "--setting-sources",
        "project",
        "--strict-mcp-config",
    ]
    if mcp_config:
        argv.extend(["--mcp-config", mcp_config])
    argv.extend(
        [
            "--disable-slash-commands",
            "--plugin-dir",
            PLUGIN_DIR,
            "--permission-mode",
            "bypassPermissions",
            "--disallowedTools",
            _DISALLOWED_TOOLS,
            "--output-format",
            "stream-json",
            "--forward-subagent-text",
            "--verbose",
        ]
    )
    if effort:
        if effort not in VALID_EFFORTS:
            raise ClaudeRunError(f"effort が不正です: {effort}")
        argv.extend(["--effort", effort])
    if max_budget_usd is not None:
        if max_budget_usd <= 0:
            raise ClaudeRunError(f"max_budget_usd は正の数値にしてください: {max_budget_usd}")
        argv.extend(["--max-budget-usd", f"{max_budget_usd:g}"])
    return argv


def build_docker_argv(
    workspace: Path,
    question: str,
    *,
    claude_model: str,
    env: Mapping[str, str],
    image: str = IMAGE_NAME,
    aws_dir: Path,
    container_name: str | None = None,
    effort: str | None = DEFAULT_EFFORT,
    max_budget_usd: float | None = DEFAULT_MAX_BUDGET_USD,
    mcp_config: str | None = None,
) -> list[str]:
    argv = [
        "docker",
        "run",
        "--rm",
    ]
    if container_name:
        argv.extend(["--name", container_name])
    argv.extend(
        [
            "--user",
            "runner",
            "-v",
            f"{workspace.resolve()}:/workspace:rw",
            "-v",
            f"{aws_dir.resolve()}:/home/runner/.aws:ro",
            "-w",
            "/workspace",
        ]
    )
    for key in _CONTAINER_ENV_KEYS:
        if key in env:
            argv.extend(["-e", f"{key}={env[key]}"])
    argv.append(image)
    argv.extend(
        claude_cli_args(
            question,
            claude_model,
            effort=effort,
            max_budget_usd=max_budget_usd,
            mcp_config=mcp_config,
        )
    )
    return argv


def docker_context_digest(dockerfile: Path) -> str:
    context_dir = dockerfile.parent
    hasher = hashlib.sha256()
    for path in sorted(context_dir.rglob("*")):
        if not path.is_file() or path.is_symlink():
            continue
        rel = path.relative_to(context_dir).as_posix()
        hasher.update(rel.encode("utf-8"))
        hasher.update(b"\0")
        hasher.update(path.read_bytes())
        hasher.update(b"\0")
    return hasher.hexdigest()[:12]


def ensure_docker_image(
    dockerfile: Path | None = None,
    image: str = IMAGE_NAME,
    runner: CommandRunner | None = None,
    *,
    rebuild: bool = False,
) -> None:
    dockerfile = dockerfile or default_dockerfile()
    if not dockerfile.is_file():
        raise ClaudeRunError(f"Dockerfile がありません: {dockerfile}")
    digest = docker_context_digest(dockerfile)
    run = runner or subprocess.run
    if not rebuild:
        inspect = run(
            [
                "docker",
                "image",
                "inspect",
                "--format",
                f'{{{{ index .Config.Labels "{IMAGE_CONTEXT_LABEL}" }}}}',
                image,
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if getattr(inspect, "returncode", 1) == 0 and str(getattr(inspect, "stdout", "")).strip() == digest:
            return
    build = run(
        [
            "docker",
            "build",
            "--label",
            f"{IMAGE_CONTEXT_LABEL}={digest}",
            "-t",
            image,
            "-f",
            str(dockerfile),
            str(dockerfile.parent),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if getattr(build, "returncode", 1) != 0:
        detail = _tail(getattr(build, "stderr", "") or getattr(build, "stdout", ""))
        raise ClaudeRunError(f"Docker イメージをビルドできません: {detail}")


def run_claude_in_container(
    workspace: Path,
    question: str,
    claude_model: str,
    env: Mapping[str, str],
    image: str = IMAGE_NAME,
    aws_dir: Path | None = None,
    runner: CommandRunner | None = None,
    *,
    timeout_sec: float | None = DEFAULT_TIMEOUT_SEC,
    effort: str | None = DEFAULT_EFFORT,
    max_budget_usd: float | None = DEFAULT_MAX_BUDGET_USD,
    mcp_config: str | None = None,
) -> str:
    if not workspace.is_dir():
        raise ClaudeRunError(f"ワークスペースがありません: {workspace}")
    aws = aws_dir or aws_credentials_dir()
    if not aws.is_dir():
        raise ClaudeRunError(f"AWS 認証ディレクトリがありません: {aws}")
    if timeout_sec is not None and timeout_sec <= 0:
        raise ClaudeRunError(f"timeout_sec は正の数値にしてください: {timeout_sec}")
    forwarded = {key: env[key] for key in _CONTAINER_ENV_KEYS if key in env}
    container_name = f"claude-eval-{uuid.uuid4().hex[:12]}"
    argv = build_docker_argv(
        workspace,
        question,
        claude_model=claude_model,
        env=forwarded,
        image=image,
        aws_dir=aws,
        container_name=container_name,
        effort=effort,
        max_budget_usd=max_budget_usd,
        mcp_config=mcp_config,
    )
    run = runner or subprocess.run
    try:
        completed = run(
            argv,
            capture_output=True,
            text=True,
            check=False,
            timeout=timeout_sec,
        )
    except subprocess.TimeoutExpired as exc:
        run(
            ["docker", "rm", "-f", container_name],
            capture_output=True,
            text=True,
            check=False,
        )
        raise ClaudeRunError(f"claude の実行が {timeout_sec} 秒でタイムアウトしました") from exc
    if getattr(completed, "returncode", 1) != 0:
        detail = _tail(getattr(completed, "stderr", "") or getattr(completed, "stdout", ""))
        raise ClaudeRunError(f"claude の実行に失敗しました: {detail}")
    return str(getattr(completed, "stdout", "") or "")


def aws_credentials_dir() -> Path:
    return Path.home() / ".aws"


def default_dockerfile() -> Path:
    return Path(__file__).resolve().parents[1] / "docker" / "claude-eval" / "Dockerfile"


def _install_wiki(
    workspace: Path,
    outputs_root: Path | None,
    model_slug: str | None,
    *,
    use_openwiki_mcp: bool = False,
) -> None:
    if outputs_root is None or not model_slug:
        raise ClaudeRunError("wiki_plus_source には outputs_root と model_slug が必要です")
    slug_dir = _child_dir(outputs_root, model_slug)
    wiki_dir = slug_dir / "openwiki"
    agents = slug_dir / "AGENTS.md"
    if not wiki_dir.is_dir():
        raise ClaudeRunError(f"Wiki ディレクトリがありません: {wiki_dir}")
    if not agents.is_file():
        raise ClaudeRunError(f"AGENTS.md がありません: {agents}")
    _copy_tree(wiki_dir, workspace / "openwiki")
    shutil.copy2(agents, workspace / "AGENTS.md")
    if use_openwiki_mcp:
        _init_empty_git_repo(workspace)
        mcp_payload = {
            "mcpServers": {
                "openwiki": {
                    "command": "openwiki",
                    "args": ["mcp", "--host", "claude"],
                }
            }
        }
        (workspace / ".mcp.json").write_text(
            json.dumps(mcp_payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )


def _init_empty_git_repo(workspace: Path) -> None:
    completed = subprocess.run(
        ["git", "init", "-q"],
        cwd=workspace,
        capture_output=True,
        text=True,
        check=False,
    )
    if completed.returncode != 0:
        detail = _tail(completed.stderr or completed.stdout)
        raise ClaudeRunError(f"隔離ワークスペースの git init に失敗しました: {detail}")


def _child_dir(parent: Path, name: str) -> Path:
    if name in {"", ".", ".."} or "/" in name or "\\" in name:
        raise ClaudeRunError(f"model_slug が不正です: {name}")
    child = (parent / name).resolve()
    try:
        child.relative_to(parent.resolve())
    except ValueError as exc:
        raise ClaudeRunError(f"model_slug が出力ディレクトリの外を指しています: {name}") from exc
    return child


def _strip_condition_files(workspace: Path) -> None:
    for relative in (Path("openwiki"), Path("AGENTS.md"), Path("CLAUDE.md"), Path(".claude"), Path(".mcp.json")):
        target = workspace / relative
        if target.is_symlink():
            target.unlink()
        elif target.is_dir():
            shutil.rmtree(target)
        elif target.exists():
            target.unlink()


def _copy_tree(src: Path, dst: Path) -> None:
    if not src.is_dir():
        raise ClaudeRunError(f"ディレクトリがありません: {src}")
    src_root = src.resolve()
    dst.mkdir(parents=True, exist_ok=True)
    for dirpath, dirnames, filenames in os.walk(src, followlinks=False):
        current = Path(dirpath)
        relative_dir = current.relative_to(src)
        if any(part in _SKIP_DIR_NAMES for part in relative_dir.parts):
            dirnames.clear()
            continue
        dirnames[:] = [name for name in dirnames if name not in _SKIP_DIR_NAMES]
        target_dir = dst / relative_dir
        target_dir.mkdir(parents=True, exist_ok=True)
        for name in filenames:
            if name == ".git":
                continue
            source = current / name
            target = target_dir / name
            if source.is_symlink():
                _copy_symlink_file(source, target, src_root)
            elif source.is_file():
                shutil.copy2(source, target)


def _copy_symlink_file(path: Path, target: Path, src_root: Path) -> None:
    try:
        resolved = path.resolve()
    except OSError:
        return
    if not resolved.is_file():
        return
    try:
        resolved.relative_to(src_root)
    except ValueError:
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(resolved, target)


def _relax_permissions(root: Path) -> None:
    # コンテナの runner とホストの uid が違っても /workspace を読み書きできるようにする。
    for path in (root, *root.rglob("*")):
        if path.is_symlink():
            continue
        mode = 0o777 if path.is_dir() else 0o666
        path.chmod(path.stat().st_mode | mode)


def _load_events(stdout: str) -> list[dict[str, object]]:
    events: list[dict[str, object]] = []
    for index, line in enumerate(stdout.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            payload = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ClaudeRunError(f"stream-json の {index} 行目が JSON ではありません") from exc
        if not isinstance(payload, dict):
            raise ClaudeRunError(f"stream-json の {index} 行目がオブジェクトではありません")
        events.append(payload)
    return events


def _pair_tools(events: list[dict[str, object]]) -> list[dict[str, object]]:
    uses: list[dict[str, object]] = []
    by_id: dict[str, dict[str, object]] = {}
    for event in events:
        event_type = event.get("type")
        if event_type == "assistant":
            for block in _content_blocks(event):
                if block.get("type") != "tool_use":
                    continue
                tool_id = block.get("id")
                if not isinstance(tool_id, str) or not tool_id:
                    tool_id = f"tool-{len(uses) + 1}"
                name = block.get("name")
                use = {
                    "id": tool_id,
                    "name": name if isinstance(name, str) and name else "unknown",
                    "args": _tool_args(block.get("input")),
                    "output": None,
                }
                uses.append(use)
                by_id[tool_id] = use
        elif event_type == "user":
            for block in _content_blocks(event):
                if block.get("type") != "tool_result":
                    continue
                tool_id = block.get("tool_use_id")
                if not isinstance(tool_id, str):
                    continue
                use = by_id.get(tool_id)
                if use is None or use["output"] is not None:
                    continue
                use["output"] = _block_text(block.get("content"))
    return uses


def _success_result(events: list[dict[str, object]]) -> dict[str, object]:
    failure: str | None = None
    success: dict[str, object] | None = None
    for event in events:
        if event.get("type") != "result":
            continue
        if _result_failed(event):
            failure = _result_message(event)
        else:
            success = event
    if failure:
        raise ClaudeRunError(failure)
    if success is None:
        raise ClaudeRunError("stream-json に結果イベントがありません")
    return success


def _result_failed(event: Mapping[str, object]) -> bool:
    flag = event.get("is_error")
    if flag is True:
        return True
    if flag is False:
        return False
    subtype = event.get("subtype")
    return subtype not in (None, "success")


def _result_message(event: Mapping[str, object]) -> str:
    detail = event.get("result") or event.get("error") or event.get("subtype") or "不明なエラー"
    return f"claude の実行が失敗しました: {detail}"


def _content_blocks(event: Mapping[str, object]) -> list[Mapping[str, object]]:
    message = event.get("message")
    if not isinstance(message, dict):
        return []
    content = message.get("content")
    if not isinstance(content, list):
        return []
    return [block for block in content if isinstance(block, dict)]


def _tool_args(raw: object) -> dict[str, object]:
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            return {}
        if isinstance(parsed, dict):
            return parsed
    return {}


def _block_text(content: object) -> str:
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict):
                text = block.get("text")
                if isinstance(text, str):
                    parts.append(text)
                else:
                    nested = block.get("content")
                    if isinstance(nested, str):
                        parts.append(nested)
        return "\n".join(parts)
    if isinstance(content, dict):
        text = content.get("text")
        if isinstance(text, str):
            return text
        nested = content.get("content")
        if isinstance(nested, str):
            return nested
    return json.dumps(content, ensure_ascii=False)


def _tool_path(args: Mapping[str, object]) -> str | None:
    for key in _PATH_KEYS:
        value = args.get(key)
        if isinstance(value, str) and value.strip():
            return value
    return None


def _pattern_kind(args: Mapping[str, object]) -> str | None:
    pattern = args.get("pattern")
    if not isinstance(pattern, str) or not pattern.strip():
        return None
    cleaned = _relative_workspace_path(pattern)
    parts = [part for part in cleaned.split("/") if part not in {"", "."}]
    if not parts:
        return None
    if "openwiki" in parts or parts[-1] in _WIKI_FILENAMES:
        return "wiki"
    return None


def _split_shell_segments(command: str) -> list[str]:
    segments: list[str] = []
    buf: list[str] = []
    quote: str | None = None
    escaped = False
    index = 0
    length = len(command)
    while index < length:
        ch = command[index]
        if escaped:
            buf.append(ch)
            escaped = False
            index += 1
            continue
        if ch == "\\" and quote != "'":
            buf.append(ch)
            escaped = True
            index += 1
            continue
        if quote is not None:
            buf.append(ch)
            if ch == quote:
                quote = None
            index += 1
            continue
        if ch in {"'", '"'}:
            quote = ch
            buf.append(ch)
            index += 1
            continue
        if ch in {";", "\n", "|"} or (ch == "&" and index + 1 < length and command[index + 1] == "&"):
            segment = "".join(buf).strip()
            if segment:
                segments.append(segment)
            buf = []
            if ch in {"|", "&"} and index + 1 < length and command[index + 1] == ch:
                index += 2
            else:
                index += 1
            continue
        buf.append(ch)
        index += 1
    tail = "".join(buf).strip()
    if tail:
        segments.append(tail)
    return segments


def _looks_like_workspace_path(token: str) -> bool:
    if not token or token.startswith("-"):
        return False
    if "://" in token or any(ch in token for ch in ("<", ">", "*", "?", "=")):
        return False
    normalized = token.replace("\\", "/").strip()
    if normalized.startswith("/"):
        if not normalized.startswith("/workspace/"):
            return False
        normalized = normalized[len("/workspace/") :]
    while normalized.startswith("./"):
        normalized = normalized[2:]
    parts = [part for part in normalized.split("/") if part not in {"", "."}]
    if not parts:
        return False
    if "openwiki" in parts or parts[-1] in _WIKI_FILENAMES:
        return True
    if "/" in normalized:
        return True
    return bool(_FILE_EXT_RE.fullmatch(parts[-1]))


def _bash_paths(args: Mapping[str, object]) -> list[str]:
    command = args.get("command")
    if not isinstance(command, str) or not command.strip():
        return []
    found: list[str] = []
    for segment in _split_shell_segments(command):
        try:
            tokens = shlex.split(segment)
        except ValueError:
            tokens = segment.split()
        if not tokens:
            continue
        cmd = Path(tokens[0]).name
        is_search = cmd in _SEARCH_CMDS
        pattern_consumed = False
        end_of_options = False
        skip_next = False
        for token in tokens[1:]:
            if skip_next:
                skip_next = False
                continue
            if not end_of_options and token == "--":
                end_of_options = True
                continue
            if not end_of_options and token.startswith("-"):
                if is_search and token in _SEARCH_PATTERN_FLAGS:
                    pattern_consumed = True
                    skip_next = True
                elif is_search and token in _SEARCH_VALUE_FLAGS:
                    skip_next = True
                elif not is_search and token in _COMMON_VALUE_FLAGS:
                    skip_next = True
                continue
            if is_search and not pattern_consumed:
                pattern_consumed = True
                continue
            if _looks_like_workspace_path(token):
                found.append(token)
    return found


def _openwiki_mcp_tool(name: str) -> str | None:
    short = name.rsplit("__", 1)[-1]
    if short in _OPENWIKI_MCP_READ_TOOLS:
        return short
    return None


def _tool_label(name: str, args: Mapping[str, object]) -> str:
    mcp_tool = _openwiki_mcp_tool(name)
    if mcp_tool == "openwiki_search" and isinstance(args.get("query"), str):
        query = " ".join(args["query"].split())
        if len(query) > 80:
            query = query[:80]
        return f"tool:openwiki_search({query})"
    if mcp_tool == "openwiki_read" and isinstance(args.get("page"), str):
        return f"tool:openwiki_read({args['page']})"
    if mcp_tool is not None:
        return f"tool:{mcp_tool}"
    if name == "Bash" and isinstance(args.get("command"), str):
        command = " ".join(args["command"].split())
        if len(command) > 80:
            command = command[:80]
        return f"tool:Bash({command})"
    if name == "Grep" and isinstance(args.get("pattern"), str):
        return f"tool:Grep({args['pattern']})"
    if name == "Glob" and isinstance(args.get("pattern"), str):
        return f"tool:Glob({args['pattern']})"
    return f"tool:{name}"


def _display_path(path: str) -> str:
    normalized = path.replace("\\", "/")
    if normalized.startswith("/workspace/") or normalized == "/workspace" or not normalized.startswith("/"):
        return _relative_workspace_path(path)
    return normalized


def _relative_workspace_path(path: str) -> str:
    text = path.replace("\\", "/").strip()
    if text.startswith("/workspace/"):
        text = text[len("/workspace/") :]
    elif text == "/workspace":
        return ""
    while text.startswith("./"):
        text = text[2:]
    return text


def _read_kind(path: str) -> str | None:
    relative = _relative_workspace_path(path)
    parts = [part for part in relative.split("/") if part not in {"", "."}]
    if not parts:
        return None
    if "openwiki" in parts or parts[-1] in _WIKI_FILENAMES:
        return "wiki"
    return "source"


def _excerpt_body(
    name: str,
    args: Mapping[str, object],
    output: str,
    *,
    max_chars: int = EXCERPT_CHAR_CAP,
) -> tuple[str, int, int]:
    if name == "Read":
        numbered = _numbered_read(output)
        if numbered is not None:
            body, start, end = numbered
            return _bounded(body, start, end, max_chars=max_chars)
        return _bounded(output, _offset(args), None, max_chars=max_chars)
    return _bounded(output, 1, None, max_chars=max_chars)


def _numbered_read(output: str) -> tuple[str, int, int] | None:
    raw_lines = output.split("\n")
    if raw_lines and raw_lines[-1] == "":
        raw_lines = raw_lines[:-1]
    if not raw_lines:
        return None
    numbers: list[int] = []
    bodies: list[str] = []
    for line in raw_lines:
        match = _READ_LINE.fullmatch(line)
        if match is None:
            return None
        numbers.append(max(1, int(match.group(2))))
        bodies.append(match.group(3))
    return "\n".join(bodies), numbers[0], max(numbers[0], numbers[-1])


def _bounded(
    text: str,
    start: int,
    end: int | None,
    *,
    max_chars: int = EXCERPT_CHAR_CAP,
) -> tuple[str, int, int]:
    start_line = max(1, start)
    clipped = text[:max_chars]
    if end is None or len(clipped) != len(text):
        end_line = start_line + _line_span(clipped) - 1
    else:
        end_line = max(start_line, end)
    return clipped, start_line, max(start_line, end_line)


def _line_span(text: str) -> int:
    if text == "":
        return 1
    parts = text.split("\n")
    if parts[-1] == "":
        parts = parts[:-1]
    return max(1, len(parts))


def _offset(args: Mapping[str, object]) -> int:
    value = args.get("offset", 1)
    if isinstance(value, bool) or not isinstance(value, int):
        return 1
    return max(1, value)


def _usage_from_result(event: Mapping[str, object]) -> ClaudeUsage:
    raw = event.get("usage")
    usage = raw if isinstance(raw, dict) else {}
    cost = event.get("total_cost_usd")
    if cost is None:
        cost = usage.get("total_cost_usd", 0)
    return ClaudeUsage(
        input_tokens=_optional_nonneg_int(usage.get("input_tokens", 0), "input_tokens"),
        cache_creation_input_tokens=_optional_nonneg_int(
            usage.get("cache_creation_input_tokens", 0),
            "cache_creation_input_tokens",
        ),
        cache_read_input_tokens=_optional_nonneg_int(
            usage.get("cache_read_input_tokens", 0),
            "cache_read_input_tokens",
        ),
        output_tokens=_optional_nonneg_int(usage.get("output_tokens", 0), "output_tokens"),
        total_cost_usd=_nonneg_float(cost, "total_cost_usd"),
    )


def _answer_text(event: Mapping[str, object]) -> str:
    result = event.get("result", "")
    if result is None:
        return ""
    if not isinstance(result, str):
        raise ClaudeRunError("結果イベントの result が文字列ではありません")
    return result


def _duration_sec(event: Mapping[str, object]) -> float:
    millis = _optional_nonneg_int(event.get("duration_ms", 0), "duration_ms")
    return millis / 1000.0


def _session_id(event: Mapping[str, object]) -> str:
    value = event.get("session_id", "")
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ClaudeRunError("session_id が文字列ではありません")
    return value


def _optional_nonneg_int(value: object, label: str) -> int:
    if value is None:
        return 0
    return _nonneg_int(value, label)


def _nonneg_int(value: object, label: str) -> int:
    if isinstance(value, bool):
        raise ClaudeRunError(f"{label} が整数ではありません")
    if isinstance(value, int):
        number = value
    elif isinstance(value, float) and value.is_integer():
        number = int(value)
    else:
        raise ClaudeRunError(f"{label} が整数ではありません: {value!r}")
    if number < 0:
        raise ClaudeRunError(f"{label} が負です: {number}")
    return number


def _nonneg_float(value: object, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ClaudeRunError(f"{label} が数値ではありません: {value!r}")
    number = float(value)
    if number < 0:
        raise ClaudeRunError(f"{label} が負です: {number}")
    return number


def _tail(text: str) -> str:
    stripped = text.strip()
    if len(stripped) <= 2000:
        return stripped
    return stripped[-2000:]
