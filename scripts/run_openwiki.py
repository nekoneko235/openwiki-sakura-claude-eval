#!/usr/bin/env python3
"""Run one OpenWiki evaluation against an isolated copy of a repository."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import TextIO

_ENV_KEY = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_SECRET_KEY = re.compile(
    r"(API_KEY|ACCESS_KEY|(^|_)(SECRET|PASSWORD|CREDENTIALS?|TOKEN)($|_))",
    re.IGNORECASE,
)
_VISIBLE_PREFIXES = ("OPENWIKI_", "OPENAI_", "LANGSMITH_", "LANGCHAIN_", "BEDROCK_", "AWS_")
_PLACEHOLDER_CONFIG_DIR = "<fresh-temp-outside-repo>"
_PLACEHOLDER_TELEMETRY = "<fresh-temp>/telemetry.json"


class RunError(Exception):
    pass


@dataclass(frozen=True)
class ModelSpec:
    slug: str
    provider: str
    model_id: str
    notes: str


MODEL_REGISTRY: dict[str, ModelSpec] = {
    "gpt-oss-120b": ModelSpec(
        slug="gpt-oss-120b",
        provider="openai-compatible",
        model_id="gpt-oss-120b",
        notes="標準提供の基準枠",
    ),
    "deepseek-v4.1-flash-1017": ModelSpec(
        slug="deepseek-v4.1-flash-1017",
        provider="openai-compatible",
        model_id="preview/DeepSeek-V4.1-Flash-1017",
        notes="1M コンテキストの長文枠",
    ),
    "glm-5.3-flash": ModelSpec(
        slug="glm-5.3-flash",
        provider="openai-compatible",
        model_id="preview/GLM-5.3-Flash",
        notes="1M コンテキストの長文枠",
    ),
    "kimi-k2.7-code": ModelSpec(
        slug="kimi-k2.7-code",
        provider="openai-compatible",
        model_id="preview/Kimi-K2.7-Code",
        notes="コード特化。リクエスト 5 分制限の影響を見る",
    ),
    "claude-sonnet-5-5": ModelSpec(
        slug="claude-sonnet-5-5",
        provider="bedrock",
        model_id="global.anthropic.claude-sonnet-5-5",
        notes="Bedrock 上の商用基準線",
    ),
}


@dataclass(frozen=True)
class RunConfig:
    model: ModelSpec
    env_file: Path
    repo_dir: Path
    output_dir: Path
    streaming: bool
    bedrock_max_tokens: int | None
    language: str | None
    timeout: int | None
    force: bool
    keep_workdir: bool
    dry_run: bool
    openwiki_bin: str
    debug: bool


def repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def is_inside(path: Path, parent: Path) -> bool:
    try:
        path.resolve().relative_to(parent.resolve())
    except ValueError:
        return False
    return True


def parse_dotenv_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    text = path.read_text(encoding="utf-8")
    for lineno, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        if "=" not in line:
            raise RunError(f"{path}:{lineno}: KEY=VALUE 形式ではありません")
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if not _ENV_KEY.fullmatch(key):
            raise RunError(f"{path}:{lineno}: 変数名が不正です")
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
            value = value[1:-1]
        values[key] = value
    return values


def build_child_env(
    base_env: Mapping[str, str],
    file_env: Mapping[str, str],
) -> dict[str, str]:
    return {**file_env, **base_env}


def sanitize_slug(value: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9._-]+", "-", value.strip())
    slug = re.sub(r"-{2,}", "-", slug).strip(".-")
    if not slug or slug in {".", ".."}:
        raise RunError(f"モデル ID を安全なディレクトリ名にできません: {value}")
    return slug


def resolve_model(name: str, provider: str | None) -> ModelSpec:
    cleaned = name.strip()
    if not cleaned:
        raise RunError("モデル名が空です")
    override = provider.strip() if provider else None
    spec = MODEL_REGISTRY.get(cleaned)
    if spec is None:
        spec = next((item for item in MODEL_REGISTRY.values() if item.model_id == cleaned), None)
    if spec is not None:
        if override and override != spec.provider:
            return ModelSpec(spec.slug, override, spec.model_id, spec.notes)
        return spec
    if override is None:
        raise RunError(
            f"未知のモデルです: {cleaned}（カスタムモデル ID を使うには --provider を指定してください）"
        )
    return ModelSpec(sanitize_slug(cleaned), override, cleaned, "custom")


def missing_credentials(env: Mapping[str, str], provider: str) -> list[str]:
    missing: list[str] = []
    if not env.get("LANGSMITH_API_KEY"):
        missing.append("LANGSMITH_API_KEY")
    if provider == "openai-compatible" and not env.get("OPENAI_COMPATIBLE_API_KEY"):
        missing.append("OPENAI_COMPATIBLE_API_KEY")
    elif provider == "bedrock" and not (env.get("BEDROCK_AWS_REGION") or env.get("AWS_REGION")):
        missing.append("BEDROCK_AWS_REGION or AWS_REGION")
    return missing


def load_env_file(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    if not path.is_file():
        raise RunError(f"環境ファイルがファイルではありません: {path}")
    return parse_dotenv_file(path)


def ensure_credentials(env: Mapping[str, str], provider: str, env_file: Path) -> None:
    missing = missing_credentials(env, provider)
    if not missing:
        return
    names = ", ".join(missing)
    if not env_file.is_file():
        raise RunError(
            f"環境ファイルがありません: {env_file}。必要な資格情報も不足しています: {names}"
        )
    raise RunError(f"必要な資格情報が不足しています: {names}")


def child_environment(
    base_env: Mapping[str, str],
    file_env: Mapping[str, str],
    config: RunConfig,
    config_dir: str,
) -> dict[str, str]:
    env = build_child_env(base_env, file_env)
    env["OPENWIKI_PROVIDER"] = config.model.provider
    env["OPENWIKI_MODEL_ID"] = config.model.model_id
    env["OPENWIKI_CONFIG_DIR"] = config_dir
    if config.streaming:
        env["OPENWIKI_OPENAI_COMPATIBLE_STREAMING"] = "true"
    if config.bedrock_max_tokens is not None:
        env["OPENWIKI_BEDROCK_MAX_TOKENS"] = str(config.bedrock_max_tokens)
    return env


def redact_env(env: Mapping[str, str]) -> dict[str, str]:
    shown: dict[str, str] = {}
    for key in sorted(env):
        if not key.startswith(_VISIBLE_PREFIXES):
            continue
        shown[key] = "***" if _SECRET_KEY.search(key) else env[key]
    return shown


def format_dry_run(config: RunConfig, env: Mapping[str, str], command: list[str]) -> str:
    payload = {
        "slug": config.model.slug,
        "provider": config.model.provider,
        "model_id": config.model.model_id,
        "repo_dir": str(config.repo_dir),
        "output_dir": str(config.output_dir),
        "env_file": str(config.env_file),
        "command": command,
        "env": redact_env(env),
    }
    return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"


def format_model_list() -> str:
    lines = [
        f"{spec.slug}\t{spec.provider}\t{spec.model_id}\t{spec.notes}"
        for spec in MODEL_REGISTRY.values()
    ]
    return "\n".join(lines) + "\n"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    root = repo_root()
    parser = argparse.ArgumentParser(
        description="OpenWiki を隔離したコピーで実行し、成果物を出力ディレクトリへ置く"
    )
    parser.add_argument("--model", default="gpt-oss-120b")
    parser.add_argument("--provider", default=None)
    parser.add_argument("--env-file", default=str(root / ".env"))
    parser.add_argument("--repo-dir", default=str(root / "repos" / "openevals"))
    parser.add_argument("--output-dir", default=None)
    parser.add_argument("--streaming", action="store_true")
    parser.add_argument("--bedrock-max-tokens", type=int, default=None)
    parser.add_argument("--language", default=None)
    parser.add_argument("--timeout", type=int, default=None)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--keep-workdir", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--list-models", action="store_true")
    parser.add_argument("--openwiki-bin", default="openwiki")
    parser.add_argument("--debug", action="store_true")
    return parser.parse_args(argv)


def resolve_run_config(args: argparse.Namespace) -> RunConfig:
    model = resolve_model(args.model, args.provider)
    root = repo_root()
    output_dir = (
        Path(args.output_dir).expanduser().resolve()
        if args.output_dir
        else (root / "outputs" / model.slug).resolve()
    )
    if args.timeout is not None and args.timeout <= 0:
        raise RunError("--timeout は正の秒数にしてください")
    if args.bedrock_max_tokens is not None and args.bedrock_max_tokens <= 0:
        raise RunError("--bedrock-max-tokens は正の整数にしてください")
    language = args.language.strip() if args.language else None
    if args.language is not None and not language:
        raise RunError("--language が空です")
    return RunConfig(
        model=model,
        env_file=Path(args.env_file).expanduser().resolve(),
        repo_dir=Path(args.repo_dir).expanduser().resolve(),
        output_dir=output_dir,
        streaming=args.streaming,
        bedrock_max_tokens=args.bedrock_max_tokens,
        language=language,
        timeout=args.timeout,
        force=args.force,
        keep_workdir=args.keep_workdir,
        dry_run=args.dry_run,
        openwiki_bin=args.openwiki_bin,
        debug=args.debug,
    )


def staging_path(output_dir: Path) -> Path:
    return output_dir.parent / f".{output_dir.name}.staging"


def backup_path(output_dir: Path) -> Path:
    return output_dir.parent / f".{output_dir.name}.bak"


def _require_dir_or_absent(path: Path) -> None:
    if path.exists() and not path.is_dir():
        raise RunError(f"出力パスがディレクトリではありません: {path}")


def replace_with_staging(staging: Path, output_dir: Path) -> None:
    output_dir.parent.mkdir(parents=True, exist_ok=True)
    backup = backup_path(output_dir)
    if backup.exists():
        shutil.rmtree(backup)
    if output_dir.exists():
        os.rename(output_dir, backup)
    os.rename(staging, output_dir)
    if backup.exists():
        shutil.rmtree(backup)


def is_complete_bundle(staging: Path) -> bool:
    return staging.exists() and (staging / "run-meta.json").is_file()


def reconcile_output_slot(output_dir: Path) -> None:
    staging = staging_path(output_dir)
    backup = backup_path(output_dir)
    for path in (output_dir, staging, backup):
        _require_dir_or_absent(path)

    if not output_dir.exists() and backup.exists():
        if is_complete_bundle(staging):
            os.rename(staging, output_dir)
            shutil.rmtree(backup)
        else:
            if staging.exists():
                shutil.rmtree(staging)
            os.rename(backup, output_dir)
        return

    if is_complete_bundle(staging):
        replace_with_staging(staging, output_dir)
        return
    if staging.exists():
        shutil.rmtree(staging)
    if backup.exists() and output_dir.exists():
        shutil.rmtree(backup)


def make_isolated_temp(avoid: list[Path], prefix: str) -> Path:
    path = Path(tempfile.mkdtemp(prefix=prefix))
    if any(is_inside(path, parent) for parent in avoid):
        shutil.rmtree(path, ignore_errors=True)
        raise RunError("一時ディレクトリをリポジトリの外に作れませんでした")
    return path


def read_source_commit(repo_dir: Path) -> str | None:
    if not (repo_dir / ".git").exists():
        return None
    result = subprocess.run(
        ["git", "-C", str(repo_dir), "rev-parse", "HEAD"],
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        return None
    commit = result.stdout.strip()
    return commit or None


def file_changed(source_root: Path, copy_root: Path, name: str) -> bool:
    updated = copy_root / name
    if not updated.is_file():
        return False
    original = source_root / name
    if not original.is_file():
        return True
    return original.read_bytes() != updated.read_bytes()


def markdown_stats(openwiki_dir: Path) -> dict[str, int]:
    stats = {"count": 0, "total_bytes": 0, "total_chars": 0}
    if not openwiki_dir.is_dir():
        return stats
    for path in openwiki_dir.rglob("*.md"):
        if not path.is_file() or path.is_symlink():
            continue
        if ".claims" in path.relative_to(openwiki_dir).parts:
            continue
        data = path.read_bytes()
        stats["count"] += 1
        stats["total_bytes"] += len(data)
        stats["total_chars"] += len(data.decode("utf-8", errors="replace"))
    return stats


def build_command(openwiki_bin: str, telemetry: Path | str, language: str | None, debug: bool) -> list[str]:
    # openwiki without --print crashes in a non-TTY (Ink raw mode).
    command = [openwiki_bin, "code", "--init", "--print", f"--telemetry-file={telemetry}"]
    if language:
        command.extend(["--language", language])
    if debug:
        command.append("--debug")
    return command


def _stop_process(proc: subprocess.Popen[str]) -> None:
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except ProcessLookupError:
        return
    proc.wait(timeout=5)


def run_and_log(
    command: list[str],
    cwd: Path,
    env: Mapping[str, str],
    log_path: Path,
    timeout: int | None,
) -> tuple[str, int | None]:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("w", encoding="utf-8") as log:
        try:
            proc = subprocess.Popen(
                command,
                cwd=cwd,
                env=dict(env),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                start_new_session=True,
            )
        except OSError as exc:
            detail = exc.strerror or str(exc)
            raise RunError(f"openwiki を起動できません: {command[0]} ({detail})") from exc

        assert proc.stdout is not None

        def pump(stream: TextIO) -> None:
            try:
                for line in stream:
                    sys.stdout.write(line)
                    sys.stdout.flush()
                    log.write(line)
                    log.flush()
            finally:
                stream.close()

        reader = threading.Thread(
            target=pump, args=(proc.stdout,), name="openwiki-log", daemon=True
        )
        reader.start()
        timed_out = False
        try:
            proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            _stop_process(proc)
        reader.join(timeout=5)
    if timed_out:
        return "timeout", proc.returncode
    if proc.returncode == 0:
        return "success", proc.returncode
    return "failed", proc.returncode


def collect_artifacts(
    source_root: Path,
    copy_root: Path,
    staging: Path,
    telemetry_path: Path,
) -> list[str]:
    names: list[str] = []
    wiki = copy_root / "openwiki"
    if wiki.is_dir():
        shutil.copytree(wiki, staging / "openwiki", symlinks=True)
        names.append("openwiki")
    for name in ("AGENTS.md", "CLAUDE.md"):
        if file_changed(source_root, copy_root, name):
            shutil.copy2(copy_root / name, staging / name)
            names.append(name)
    names.append("run.log")
    if telemetry_path.is_file():
        shutil.copy2(telemetry_path, staging / "telemetry.json")
        names.append("telemetry.json")
    names.append("run-meta.json")
    return names


def _release_temps(keep: bool, workdir: Path | None, config_dir: Path | None) -> None:
    if keep:
        if workdir is not None:
            print(f"kept workdir: {workdir}", flush=True)
        if config_dir is not None:
            print(f"kept config dir: {config_dir}", flush=True)
        return
    if workdir is not None:
        shutil.rmtree(workdir, ignore_errors=True)
    if config_dir is not None:
        shutil.rmtree(config_dir, ignore_errors=True)


def _result_code(status: str, code: int | None) -> int:
    if status == "success":
        return 0
    if status == "timeout":
        return 124
    if code is None or code < 0:
        return 1
    return code


def execute(config: RunConfig, base_env: Mapping[str, str]) -> int:
    if not config.repo_dir.is_dir():
        raise RunError(f"評価対象のディレクトリがありません: {config.repo_dir}")
    if is_inside(config.output_dir, config.repo_dir):
        raise RunError(f"出力先が評価対象ディレクトリの中にあります: {config.output_dir}")

    file_env = load_env_file(config.env_file)
    preview = child_environment(base_env, file_env, config, _PLACEHOLDER_CONFIG_DIR)
    ensure_credentials(preview, config.model.provider, config.env_file)
    if config.dry_run:
        command = build_command(
            config.openwiki_bin,
            _PLACEHOLDER_TELEMETRY,
            config.language,
            config.debug,
        )
        sys.stdout.write(format_dry_run(config, preview, command))
        return 0

    reconcile_output_slot(config.output_dir)
    if config.output_dir.exists() and not config.force:
        raise RunError(
            f"出力ディレクトリが既にあります: {config.output_dir}（置き換えるには --force を指定してください）"
        )

    workdir: Path | None = None
    config_dir: Path | None = None
    staging: Path | None = None
    try:
        avoid = [repo_root(), config.repo_dir, config.output_dir]
        prefix = config.model.slug
        workdir = make_isolated_temp(avoid, f"openwiki-run-{prefix}-")
        config_dir = make_isolated_temp(avoid, f"openwiki-cfg-{prefix}-")
        temp_repo = workdir / "repo"
        shutil.copytree(config.repo_dir, temp_repo, symlinks=True)
        source_commit = read_source_commit(config.repo_dir)
        env = child_environment(base_env, file_env, config, str(config_dir))
        telemetry_path = workdir / "telemetry.json"
        command = build_command(
            config.openwiki_bin,
            telemetry_path,
            config.language,
            config.debug,
        )
        config.output_dir.parent.mkdir(parents=True, exist_ok=True)
        staging = staging_path(config.output_dir)
        if staging.exists():
            shutil.rmtree(staging)
        staging.mkdir()

        started_at = datetime.now(timezone.utc)
        started_mono = time.monotonic()
        status, code = run_and_log(
            command,
            temp_repo,
            env,
            staging / "run.log",
            config.timeout,
        )
        finished_at = datetime.now(timezone.utc)
        duration = round(time.monotonic() - started_mono, 3)
        project = env.get("LANGCHAIN_PROJECT") or None
        artifacts = collect_artifacts(config.repo_dir, temp_repo, staging, telemetry_path)
        meta = {
            "slug": config.model.slug,
            "provider": config.model.provider,
            "model_id": config.model.model_id,
            "source_commit": source_commit,
            "status": status,
            "exit_code": code,
            "duration_sec": duration,
            "started_at": started_at.isoformat(),
            "finished_at": finished_at.isoformat(),
            "streaming": (env.get("OPENWIKI_OPENAI_COMPATIBLE_STREAMING") or "").strip().lower()
            in {"1", "true", "yes", "on"},
            "langchain_project": project,
            "markdown_stats": markdown_stats(staging / "openwiki"),
            "artifacts": artifacts,
        }
        (staging / "run-meta.json").write_text(
            json.dumps(meta, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        replace_with_staging(staging, config.output_dir)
        return _result_code(status, code)
    except RunError:
        raise
    except OSError as exc:
        raise RunError(f"実行準備に失敗しました: {exc}") from exc
    finally:
        _release_temps(config.keep_workdir, workdir, config_dir)
        if staging is not None and staging.exists() and not (staging / "run-meta.json").is_file():
            shutil.rmtree(staging, ignore_errors=True)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.list_models:
        sys.stdout.write(format_model_list())
        return 0
    try:
        return execute(resolve_run_config(args), os.environ)
    except RunError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
