#!/usr/bin/env python3

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "run_openwiki.py"

INDEX_MD = "# 桜\n"
PAGE_MD = "abc"
CLAIMS_MD = "not-counted-claims"

EXPECTED_MODELS = {
    "gpt-oss-120b": ("openai-compatible", "gpt-oss-120b"),
    "deepseek-v4.1-flash-1017": ("openai-compatible", "preview/DeepSeek-V4.1-Flash-1017"),
    "glm-5.3-flash": ("openai-compatible", "preview/GLM-5.3-Flash"),
    "kimi-k2.7-code": ("openai-compatible", "preview/Kimi-K2.7-Code"),
    "claude-sonnet-5-5": ("bedrock", "global.anthropic.claude-sonnet-5-5"),
}


def load_runner():
    spec = importlib.util.spec_from_file_location("openwiki_runner", SCRIPT)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {SCRIPT}")
    module = importlib.util.module_from_spec(spec)
    # Python 3.14 dataclasses look the class module up in sys.modules during exec.
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


RUNNER = load_runner()


def base_env(**extra: str) -> dict[str, str]:
    env = {
        "PATH": os.environ["PATH"],
        "HOME": os.environ.get("HOME", "/tmp"),
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "PYTHONIOENCODING": "utf-8",
        "PYTHONDONTWRITEBYTECODE": "1",
        "GIT_TERMINAL_PROMPT": "0",
    }
    env.update(extra)
    return env


def write_fake(path: Path) -> None:
    body = textwrap.dedent(
        """\
        #!/usr/bin/env python3
        import json
        import os
        import sys
        import time
        from pathlib import Path

        INDEX = __INDEX__
        PAGE = __PAGE__
        CLAIMS = __CLAIMS__

        cwd = Path.cwd()
        mode = os.environ.get("FAKE_OPENWIKI_MODE", "success")
        nonce = os.environ.get("FAKE_OPENWIKI_NONCE", "nonce")
        counter = os.environ.get("FAKE_OPENWIKI_COUNTER")
        if counter:
            with open(counter, "a", encoding="utf-8") as handle:
                handle.write("x")

        telemetry = None
        for arg in sys.argv[1:]:
            if arg.startswith("--telemetry-file="):
                telemetry = Path(arg.split("=", 1)[1])
        link = cwd / "LINK"
        payload = {
            "argv": sys.argv,
            "provider": os.environ.get("OPENWIKI_PROVIDER"),
            "model_id": os.environ.get("OPENWIKI_MODEL_ID"),
            "config_dir": os.environ.get("OPENWIKI_CONFIG_DIR"),
            "streaming": os.environ.get("OPENWIKI_OPENAI_COMPATIBLE_STREAMING"),
            "max_tokens": os.environ.get("OPENWIKI_BEDROCK_MAX_TOKENS"),
            "langchain_project": os.environ.get("LANGCHAIN_PROJECT"),
            "cwd": str(cwd),
            "link_is_symlink": link.is_symlink(),
        }
        if telemetry is not None:
            telemetry.parent.mkdir(parents=True, exist_ok=True)
            telemetry.write_text(json.dumps(payload), encoding="utf-8")
        config_dir = os.environ.get("OPENWIKI_CONFIG_DIR") or ""
        if config_dir and not config_dir.startswith("<"):
            marker_dir = Path(config_dir)
            marker_dir.mkdir(parents=True, exist_ok=True)
            (marker_dir / "marker").write_text("used", encoding="utf-8")
        print(
            f"provider={payload['provider']} model={payload['model_id']}",
            flush=True,
        )

        if mode == "early":
            print("early", flush=True)
            raise SystemExit(1)
        if mode == "timeout":
            wiki = cwd / "openwiki"
            wiki.mkdir(parents=True, exist_ok=True)
            (wiki / "partial.md").write_text("partial", encoding="utf-8")
            print("before-sleep", flush=True)
            time.sleep(30)
            raise SystemExit(0)
        if mode == "fail":
            wiki = cwd / "openwiki"
            wiki.mkdir(parents=True, exist_ok=True)
            (wiki / "partial.md").write_text("partial", encoding="utf-8")
            (cwd / "AGENTS.md").write_text("partial-agents\\n", encoding="utf-8")
            print("boom", flush=True)
            raise SystemExit(int(os.environ.get("FAKE_OPENWIKI_EXIT", "3")))
        if mode == "wiki-only":
            wiki = cwd / "openwiki"
            wiki.mkdir(parents=True, exist_ok=True)
            (wiki / "index.md").write_text(INDEX, encoding="utf-8")
            raise SystemExit(0)

        wiki = cwd / "openwiki"
        (wiki / "sub").mkdir(parents=True, exist_ok=True)
        (wiki / ".claims" / "nested").mkdir(parents=True, exist_ok=True)
        (wiki / "index.md").write_text(INDEX, encoding="utf-8")
        (wiki / "sub" / "page.md").write_text(PAGE, encoding="utf-8")
        (wiki / ".claims" / "hidden.md").write_text(CLAIMS, encoding="utf-8")
        (wiki / ".claims" / "nested" / "x.md").write_text("xx", encoding="utf-8")
        (cwd / "AGENTS.md").write_text(f"agents-{nonce}\\n", encoding="utf-8")
        claude = cwd / "CLAUDE.md"
        previous = claude.read_text(encoding="utf-8") if claude.exists() else ""
        claude.write_text(previous + f"updated-{nonce}\\n", encoding="utf-8")
        readme = cwd / "README.md"
        if readme.is_file():
            readme.write_text(readme.read_text(encoding="utf-8") + "DIRTY\\n", encoding="utf-8")
        raise SystemExit(0)
        """
    )
    script = (
        body.replace("__INDEX__", repr(INDEX_MD))
        .replace("__PAGE__", repr(PAGE_MD))
        .replace("__CLAIMS__", repr(CLAIMS_MD))
    )
    path.write_text(script, encoding="utf-8")
    path.chmod(0o755)


def manifest(root: Path) -> dict[str, object]:
    found: dict[str, object] = {}
    for path in root.rglob("*"):
        rel = path.relative_to(root)
        if ".git" in rel.parts:
            continue
        if path.is_symlink():
            found[rel.as_posix()] = ("symlink", os.readlink(path))
        elif path.is_file():
            found[rel.as_posix()] = ("file", path.read_bytes())
    return found


def load_json(text: str) -> dict:
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise AssertionError(f"{exc}\n{text}") from exc


class ParseDotenvTests(unittest.TestCase):
    def test_ignores_comments_and_strips_matching_quotes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / ".env"
            path.write_text(
                "\n".join(
                    [
                        "# comment",
                        "",
                        "  # indented",
                        'export QUOTED="hello world"',
                        "SINGLE='sakura'",
                        "PLAIN=raw",
                        "EMPTY=",
                        'HASH="a#b"',
                        "SPACED = value",
                        "export   PADDED=\"z\"",
                        "MISMATCH=\"abc'",
                        "A=1",
                        "A=2",
                        "",
                    ]
                ),
                encoding="utf-8",
            )
            parsed = RUNNER.parse_dotenv_file(path)
        self.assertEqual(
            parsed,
            {
                "QUOTED": "hello world",
                "SINGLE": "sakura",
                "PLAIN": "raw",
                "EMPTY": "",
                "HASH": "a#b",
                "SPACED": "value",
                "PADDED": "z",
                "MISMATCH": "\"abc'",
                "A": "2",
            },
        )

    def test_rejects_a_line_without_equals(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / ".env"
            path.write_text("NOT_A_PAIR\n", encoding="utf-8")
            with self.assertRaises(RUNNER.RunError) as caught:
                RUNNER.parse_dotenv_file(path)
        self.assertIn(":1:", str(caught.exception))


class BuildChildEnvTests(unittest.TestCase):
    def test_process_env_beats_dotenv(self) -> None:
        merged = RUNNER.build_child_env(
            {"A": "proc", "B": "proc"},
            {"A": "file", "C": "file"},
        )
        self.assertEqual(merged["A"], "proc")
        self.assertEqual(merged["B"], "proc")
        self.assertEqual(merged["C"], "file")


class ResolveModelTests(unittest.TestCase):
    def test_registry_lists_the_five_eval_models(self) -> None:
        self.assertEqual(list(RUNNER.MODEL_REGISTRY), list(EXPECTED_MODELS))
        for slug, (provider, model_id) in EXPECTED_MODELS.items():
            spec = RUNNER.MODEL_REGISTRY[slug]
            self.assertEqual((spec.slug, spec.provider, spec.model_id), (slug, provider, model_id))
            self.assertTrue(spec.notes)
            with self.assertRaises(AttributeError):
                setattr(spec, "slug", "other")

    def test_resolves_slug_or_model_id_and_sanitizes_custom_ids(self) -> None:
        for slug, spec in RUNNER.MODEL_REGISTRY.items():
            self.assertEqual(RUNNER.resolve_model(slug, None), spec)
            self.assertEqual(RUNNER.resolve_model(spec.model_id, None), spec)

        custom = RUNNER.resolve_model("acme/Foo Bar", "openai-compatible")
        self.assertEqual(custom.slug, "acme-Foo-Bar")
        self.assertEqual(custom.model_id, "acme/Foo Bar")
        self.assertEqual(custom.provider, "openai-compatible")
        self.assertEqual(RUNNER.resolve_model("../x", "openai-compatible").slug, "x")

        overridden = RUNNER.resolve_model("gpt-oss-120b", "bedrock")
        self.assertEqual(overridden.provider, "bedrock")
        self.assertEqual(overridden.model_id, "gpt-oss-120b")
        self.assertEqual(overridden.slug, "gpt-oss-120b")

        with self.assertRaises(RUNNER.RunError) as unknown:
            RUNNER.resolve_model("no-such-model", None)
        self.assertIn("--provider", str(unknown.exception))
        with self.assertRaises(RUNNER.RunError):
            RUNNER.resolve_model("///", "openai-compatible")

    def test_defaults_and_rejects_non_positive_limits(self) -> None:
        config = RUNNER.resolve_run_config(RUNNER.parse_args([]))
        self.assertEqual(config.model.slug, "gpt-oss-120b")
        self.assertEqual(config.env_file, (ROOT / ".env").resolve())
        self.assertEqual(config.repo_dir, (ROOT / "repos" / "openevals").resolve())
        self.assertEqual(config.output_dir, (ROOT / "outputs" / "gpt-oss-120b").resolve())
        self.assertFalse(config.streaming)
        self.assertIsNone(config.bedrock_max_tokens)
        with self.assertRaises(RUNNER.RunError):
            RUNNER.resolve_run_config(RUNNER.parse_args(["--timeout", "0"]))
        with self.assertRaises(RUNNER.RunError):
            RUNNER.resolve_run_config(RUNNER.parse_args(["--bedrock-max-tokens", "-1"]))


class ScriptLayoutTests(unittest.TestCase):
    def test_script_is_executable(self) -> None:
        first = SCRIPT.read_text(encoding="utf-8").splitlines()[0]
        self.assertEqual(first, "#!/usr/bin/env python3")
        self.assertTrue(os.access(SCRIPT, os.X_OK))


class CliCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="openwiki-test-"))
        self.repo = self.tmp / "repo"
        self.repo.mkdir()
        self.output = self.tmp / "out"
        self.env_file = self.tmp / ".env"
        self.fake = self.tmp / "fake-openwiki.py"
        self.counter = self.tmp / "counter"
        write_fake(self.fake)
        (self.repo / "README.md").write_text("readme\n", encoding="utf-8")

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_cli(
        self,
        args: list[str],
        env: dict[str, str] | None = None,
        timeout: float = 20,
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            cwd=self.tmp,
            env=base_env() if env is None else env,
            text=True,
            capture_output=True,
            timeout=timeout,
            check=False,
        )

    def write_env(self, text: str) -> None:
        self.env_file.write_text(text, encoding="utf-8")


class ListModelsTests(CliCase):
    def test_list_models_exits_zero_without_credentials(self) -> None:
        proc = self.run_cli(["--list-models"], env=base_env())
        self.assertEqual(proc.returncode, 0, proc.stderr)
        rows = [line.split("\t") for line in proc.stdout.splitlines()]
        self.assertEqual([row[0] for row in rows], list(EXPECTED_MODELS))
        for slug, provider, model_id, _notes in rows:
            self.assertEqual((provider, model_id), EXPECTED_MODELS[slug])


class DryRunTests(CliCase):
    def test_missing_env_file_and_keys_fail(self) -> None:
        missing = self.tmp / "missing.env"
        proc = self.run_cli(
            [
                "--dry-run",
                "--env-file",
                str(missing),
                "--repo-dir",
                str(self.repo),
                "--output-dir",
                str(self.output),
            ],
            env=base_env(),
        )
        self.assertEqual(proc.returncode, 2)
        self.assertIn("LANGSMITH_API_KEY", proc.stderr)
        self.assertIn("OPENAI_COMPATIBLE_API_KEY", proc.stderr)
        self.assertIn(str(missing), proc.stderr)
        self.assertFalse(self.output.exists())

    def test_existing_env_file_with_a_missing_key_fails(self) -> None:
        self.write_env("LANGSMITH_API_KEY=ls-secret-sentinel\n")
        proc = self.run_cli(
            [
                "--dry-run",
                "--env-file",
                str(self.env_file),
                "--repo-dir",
                str(self.repo),
                "--output-dir",
                str(self.output),
            ]
        )
        self.assertEqual(proc.returncode, 2)
        self.assertIn("OPENAI_COMPATIBLE_API_KEY", proc.stderr)
        self.assertNotIn("環境ファイルがありません", proc.stderr)
        self.assertNotIn("ls-secret-sentinel", proc.stderr)
        self.assertFalse(self.output.exists())

    def test_valid_dry_run_redacts_secrets_and_skips_output(self) -> None:
        nested = self.tmp / "nested" / "out"
        self.write_env(
            "\n".join(
                [
                    "LANGSMITH_API_KEY=ls-file-secret",
                    "OPENAI_COMPATIBLE_API_KEY=sk-file-secret",
                    "LANGCHAIN_PROJECT=from-file",
                ]
            )
            + "\n"
        )
        proc = self.run_cli(
            [
                "--dry-run",
                "--env-file",
                str(self.env_file),
                "--repo-dir",
                str(self.repo),
                "--output-dir",
                str(nested),
                "--openwiki-bin",
                str(self.fake),
                "--language",
                "ja",
                "--debug",
            ],
            env=base_env(
                LANGSMITH_API_KEY="ls-secret-sentinel",
                OPENAI_COMPATIBLE_API_KEY="sk-sentinel",
                LANGCHAIN_PROJECT="from-proc",
            ),
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("ls-secret-sentinel", proc.stdout)
        self.assertNotIn("sk-sentinel", proc.stdout)
        self.assertNotIn("ls-file-secret", proc.stdout)
        self.assertNotIn("sk-file-secret", proc.stdout)
        self.assertIn('"***"', proc.stdout)
        payload = load_json(proc.stdout)
        self.assertEqual(payload["slug"], "gpt-oss-120b")
        self.assertEqual(payload["env"]["LANGCHAIN_PROJECT"], "from-proc")
        self.assertEqual(payload["env"]["LANGSMITH_API_KEY"], "***")
        self.assertEqual(payload["env"]["OPENWIKI_CONFIG_DIR"], "<fresh-temp-outside-repo>")
        command = payload["command"]
        self.assertEqual(command[1:4], ["code", "--init", "--print"])
        self.assertIn("--telemetry-file=<fresh-temp>/telemetry.json", command)
        self.assertEqual(command[command.index("--language") + 1], "ja")
        self.assertIn("--debug", command)
        self.assertFalse(nested.exists())
        self.assertFalse((self.tmp / "nested").exists())
        self.assertFalse(self.counter.exists())

    def test_process_env_beats_dotenv_and_cli_flags_override_both(self) -> None:
        self.write_env(
            "\n".join(
                [
                    "LANGSMITH_API_KEY=ls-file-secret",
                    "OPENAI_COMPATIBLE_API_KEY=sk-file-secret",
                    "LANGCHAIN_PROJECT=from-file",
                    "OPENWIKI_PROVIDER=openai-compatible",
                    "OPENWIKI_MODEL_ID=gpt-oss-120b",
                    "OPENWIKI_BEDROCK_MAX_TOKENS=222",
                    "OPENWIKI_OPENAI_COMPATIBLE_STREAMING=from-file-stream",
                ]
            )
            + "\n"
        )
        common = [
            "--dry-run",
            "--env-file",
            str(self.env_file),
            "--repo-dir",
            str(self.repo),
            "--output-dir",
            str(self.output),
        ]
        proc = self.run_cli(
            common,
            env=base_env(
                LANGSMITH_API_KEY="ls-secret-sentinel",
                OPENAI_COMPATIBLE_API_KEY="sk-sentinel",
                LANGCHAIN_PROJECT="from-proc",
                OPENWIKI_BEDROCK_MAX_TOKENS="111",
                OPENWIKI_OPENAI_COMPATIBLE_STREAMING="from-proc-stream",
            ),
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        env = load_json(proc.stdout)["env"]
        self.assertEqual(env["LANGCHAIN_PROJECT"], "from-proc")
        self.assertEqual(env["OPENWIKI_BEDROCK_MAX_TOKENS"], "111")
        self.assertEqual(env["OPENWIKI_OPENAI_COMPATIBLE_STREAMING"], "from-proc-stream")
        self.assertNotIn("ls-secret-sentinel", proc.stdout)
        self.assertNotIn("sk-file-secret", proc.stdout)

        file_only = self.run_cli(
            common,
            env=base_env(
                LANGSMITH_API_KEY="ls-secret-sentinel",
                OPENAI_COMPATIBLE_API_KEY="sk-sentinel",
            ),
        )
        self.assertEqual(file_only.returncode, 0, file_only.stderr)
        file_env = load_json(file_only.stdout)["env"]
        self.assertEqual(file_env["LANGCHAIN_PROJECT"], "from-file")
        self.assertEqual(file_env["OPENWIKI_BEDROCK_MAX_TOKENS"], "222")
        self.assertEqual(file_env["OPENWIKI_OPENAI_COMPATIBLE_STREAMING"], "from-file-stream")

        overridden = self.run_cli(
            [
                *common,
                "--model",
                "deepseek-v4.1-flash-1017",
                "--streaming",
                "--bedrock-max-tokens",
                "333",
            ],
            env=base_env(
                LANGSMITH_API_KEY="ls-secret-sentinel",
                OPENAI_COMPATIBLE_API_KEY="sk-sentinel",
                LANGCHAIN_PROJECT="from-proc",
                OPENWIKI_PROVIDER="bedrock",
                OPENWIKI_MODEL_ID="preview/should-not-win",
                OPENWIKI_BEDROCK_MAX_TOKENS="111",
                OPENWIKI_OPENAI_COMPATIBLE_STREAMING="from-proc-stream",
            ),
        )
        self.assertEqual(overridden.returncode, 0, overridden.stderr)
        payload = load_json(overridden.stdout)
        self.assertEqual(payload["provider"], "openai-compatible")
        self.assertEqual(payload["model_id"], "preview/DeepSeek-V4.1-Flash-1017")
        flagged = payload["env"]
        self.assertEqual(flagged["OPENWIKI_PROVIDER"], "openai-compatible")
        self.assertEqual(flagged["OPENWIKI_MODEL_ID"], "preview/DeepSeek-V4.1-Flash-1017")
        self.assertEqual(flagged["OPENWIKI_BEDROCK_MAX_TOKENS"], "333")
        self.assertEqual(flagged["OPENWIKI_OPENAI_COMPATIBLE_STREAMING"], "true")
        self.assertEqual(flagged["LANGCHAIN_PROJECT"], "from-proc")
        self.assertNotIn("preview/should-not-win", overridden.stdout)

    def test_model_flag_beats_dotenv_and_process_env(self) -> None:
        self.write_env(
            "\n".join(
                [
                    "OPENWIKI_PROVIDER=openai-compatible",
                    "OPENWIKI_MODEL_ID=gpt-oss-120b",
                    "LANGSMITH_API_KEY=ls-file-secret",
                    "BEDROCK_AWS_REGION=ap-northeast-1",
                ]
            )
            + "\n"
        )
        proc = self.run_cli(
            [
                "--dry-run",
                "--model",
                "claude-sonnet-5-5",
                "--env-file",
                str(self.env_file),
                "--repo-dir",
                str(self.repo),
                "--output-dir",
                str(self.output),
            ],
            env=base_env(
                OPENWIKI_PROVIDER="openai-compatible",
                OPENWIKI_MODEL_ID="preview/should-not-win",
                OPENWIKI_CONFIG_DIR=str(self.repo / "poison-cfg"),
            ),
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        payload = load_json(proc.stdout)
        self.assertEqual(payload["provider"], "bedrock")
        self.assertEqual(payload["model_id"], "global.anthropic.claude-sonnet-5-5")
        self.assertEqual(payload["env"]["OPENWIKI_PROVIDER"], "bedrock")
        self.assertEqual(payload["env"]["OPENWIKI_MODEL_ID"], "global.anthropic.claude-sonnet-5-5")
        self.assertEqual(payload["env"]["OPENWIKI_CONFIG_DIR"], "<fresh-temp-outside-repo>")
        self.assertNotIn("poison-cfg", proc.stdout)
        self.assertNotIn("ls-file-secret", proc.stdout)
        self.assertFalse((self.repo / "poison-cfg").exists())

    def test_aws_region_satisfies_bedrock_and_provider_override(self) -> None:
        self.write_env("LANGSMITH_API_KEY=ls-file-secret\nAWS_REGION=ap-northeast-1\n")
        proc = self.run_cli(
            [
                "--dry-run",
                "--model",
                "gpt-oss-120b",
                "--provider",
                "bedrock",
                "--env-file",
                str(self.env_file),
                "--repo-dir",
                str(self.repo),
                "--output-dir",
                str(self.output),
            ]
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        payload = load_json(proc.stdout)
        self.assertEqual(payload["provider"], "bedrock")
        self.assertEqual(payload["model_id"], "gpt-oss-120b")
        self.assertEqual(payload["env"]["AWS_REGION"], "ap-northeast-1")

    def test_custom_model_slug_is_not_created_on_dry_run(self) -> None:
        self.write_env(
            "LANGSMITH_API_KEY=ls-file-secret\nOPENAI_COMPATIBLE_API_KEY=sk-file-secret\n"
        )
        proc = self.run_cli(
            [
                "--dry-run",
                "--model",
                "acme/Foo Bar",
                "--provider",
                "openai-compatible",
                "--env-file",
                str(self.env_file),
                "--repo-dir",
                str(self.repo),
            ]
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        payload = load_json(proc.stdout)
        self.assertEqual(payload["slug"], "acme-Foo-Bar")
        self.assertEqual(payload["model_id"], "acme/Foo Bar")
        self.assertFalse((ROOT / "outputs" / "acme-Foo-Bar").exists())

    def test_unknown_model_without_provider_is_rejected(self) -> None:
        proc = self.run_cli(["--model", "no-such-model", "--dry-run"])
        self.assertEqual(proc.returncode, 2)
        self.assertIn("--provider", proc.stderr)

    def test_missing_repo_and_output_inside_repo_fail(self) -> None:
        missing = self.tmp / "missing-repo"
        proc = self.run_cli(
            ["--dry-run", "--env-file", str(self.env_file), "--repo-dir", str(missing)]
        )
        self.assertEqual(proc.returncode, 2)
        self.assertIn(str(missing), proc.stderr)

        inside = self.repo / "nested-out"
        self.write_env(
            "LANGSMITH_API_KEY=ls-file-secret\nOPENAI_COMPATIBLE_API_KEY=sk-file-secret\n"
        )
        blocked = self.run_cli(
            [
                "--dry-run",
                "--env-file",
                str(self.env_file),
                "--repo-dir",
                str(self.repo),
                "--output-dir",
                str(inside),
            ]
        )
        self.assertEqual(blocked.returncode, 2)
        self.assertIn(str(inside), blocked.stderr)
        self.assertFalse(inside.exists())

    def test_env_path_must_be_a_file(self) -> None:
        directory = self.tmp / "env-dir"
        directory.mkdir()
        proc = self.run_cli(
            [
                "--dry-run",
                "--env-file",
                str(directory),
                "--repo-dir",
                str(self.repo),
                "--output-dir",
                str(self.output),
            ]
        )
        self.assertEqual(proc.returncode, 2)
        self.assertIn(str(directory), proc.stderr)


class ExecuteTests(CliCase):
    def common_args(self, *extra: str) -> list[str]:
        return [
            "--env-file",
            str(self.env_file),
            "--repo-dir",
            str(self.repo),
            "--output-dir",
            str(self.output),
            "--openwiki-bin",
            str(self.fake),
            *extra,
        ]

    def test_run_keeps_source_clean_and_force_replaces_output(self) -> None:
        (self.repo / "CLAUDE.md").write_text("claude-old\n", encoding="utf-8")
        (self.repo / "LINK").symlink_to("README.md")
        self.write_env(
            "\n".join(
                [
                    "OPENWIKI_PROVIDER=openai-compatible",
                    "OPENWIKI_MODEL_ID=gpt-oss-120b",
                    "LANGSMITH_API_KEY=ls-secret-sentinel",
                    "BEDROCK_AWS_REGION=ap-northeast-1",
                    "LANGCHAIN_PROJECT=from-file",
                ]
            )
            + "\n"
        )
        subprocess.run(["git", "init", "-b", "main"], cwd=self.repo, check=True, env=base_env())
        subprocess.run(["git", "add", "-A"], cwd=self.repo, check=True, env=base_env())
        subprocess.run(
            [
                "git",
                "-c",
                "user.email=test@example.com",
                "-c",
                "user.name=Test",
                "commit",
                "-m",
                "pin",
            ],
            cwd=self.repo,
            check=True,
            env=base_env(),
        )
        head = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=self.repo,
            check=True,
            env=base_env(),
            text=True,
            capture_output=True,
        ).stdout.strip()
        before = manifest(self.repo)

        first_env = base_env(
            LANGCHAIN_PROJECT="from-proc",
            OPENWIKI_CONFIG_DIR=str(self.repo / "poison-cfg"),
            OPENWIKI_MODEL_ID="preview/should-not-win",
            OPENWIKI_PROVIDER="openai-compatible",
            FAKE_OPENWIKI_NONCE="one",
            FAKE_OPENWIKI_COUNTER=str(self.counter),
        )
        proc = self.run_cli(
            self.common_args(
                "--model",
                "claude-sonnet-5-5",
                "--streaming",
                "--bedrock-max-tokens",
                "16000",
                "--language",
                "ja",
                "--debug",
                "--timeout",
                "30",
            ),
            env=first_env,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(manifest(self.repo), before)
        self.assertFalse((self.repo / "poison-cfg").exists())
        self.assertNotIn(b"ls-secret-sentinel", _output_bytes(self.output))
        self.assertNotIn(b"DIRTY", (self.repo / "README.md").read_bytes())

        telemetry = load_json((self.output / "telemetry.json").read_text(encoding="utf-8"))
        argv = telemetry["argv"]
        self.assertEqual(Path(argv[0]).resolve(), self.fake.resolve())
        self.assertEqual(argv[1:4], ["code", "--init", "--print"])
        telemetry_arg = next(arg for arg in argv if arg.startswith("--telemetry-file="))
        telemetry_path = Path(telemetry_arg.split("=", 1)[1])
        self.assertTrue(telemetry_path.is_absolute())
        self.assertFalse(RUNNER.is_inside(telemetry_path, self.repo))
        self.assertFalse(RUNNER.is_inside(telemetry_path, ROOT))
        self.assertFalse(RUNNER.is_inside(telemetry_path, self.output))
        self.assertEqual(argv[argv.index("--language") + 1], "ja")
        self.assertIn("--debug", argv)
        self.assertEqual(telemetry["provider"], "bedrock")
        self.assertEqual(telemetry["model_id"], "global.anthropic.claude-sonnet-5-5")
        self.assertEqual(telemetry["streaming"], "true")
        self.assertEqual(telemetry["max_tokens"], "16000")
        self.assertEqual(telemetry["langchain_project"], "from-proc")
        self.assertTrue(telemetry["link_is_symlink"])
        self.assertNotEqual(Path(telemetry["cwd"]).resolve(), self.repo.resolve())
        config_dir = Path(telemetry["config_dir"])
        self.assertFalse(RUNNER.is_inside(config_dir, ROOT))
        self.assertFalse(RUNNER.is_inside(config_dir, self.output))
        self.assertFalse(config_dir.exists())
        self.assertTrue(config_dir.name.startswith("openwiki-cfg-claude-sonnet-5-5-"))

        meta = load_json((self.output / "run-meta.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["slug"], "claude-sonnet-5-5")
        self.assertEqual(meta["provider"], "bedrock")
        self.assertEqual(meta["model_id"], "global.anthropic.claude-sonnet-5-5")
        self.assertEqual(meta["source_commit"], head)
        self.assertEqual(meta["status"], "success")
        self.assertEqual(meta["exit_code"], 0)
        self.assertGreaterEqual(meta["duration_sec"], 0)
        self.assertTrue(meta["started_at"].endswith("+00:00"))
        self.assertTrue(meta["finished_at"] >= meta["started_at"])
        self.assertTrue(meta["streaming"])
        self.assertEqual(meta["langchain_project"], "from-proc")
        self.assertEqual(
            meta["markdown_stats"],
            {
                "count": 2,
                "total_bytes": len(INDEX_MD.encode()) + len(PAGE_MD.encode()),
                "total_chars": len(INDEX_MD) + len(PAGE_MD),
            },
        )
        self.assertEqual(
            meta["artifacts"],
            ["openwiki", "AGENTS.md", "CLAUDE.md", "run.log", "telemetry.json", "run-meta.json"],
        )
        self.assertEqual((self.output / "openwiki" / "index.md").read_text(encoding="utf-8"), INDEX_MD)
        self.assertTrue((self.output / "openwiki" / ".claims" / "hidden.md").is_file())
        self.assertEqual((self.output / "AGENTS.md").read_text(encoding="utf-8"), "agents-one\n")
        self.assertIn("updated-one", (self.output / "CLAUDE.md").read_text(encoding="utf-8"))
        self.assertFalse((self.output / "README.md").exists())
        self.assertIn("provider=bedrock", (self.output / "run.log").read_text(encoding="utf-8"))
        self.assertEqual(self.counter.read_text(encoding="utf-8"), "x")
        self.assertFalse((self.tmp / ".out.staging").exists())
        self.assertFalse((self.tmp / ".out.bak").exists())

        blocked = self.run_cli(self.common_args("--model", "claude-sonnet-5-5"), env=first_env)
        self.assertEqual(blocked.returncode, 2, blocked.stderr)
        self.assertIn("--force", blocked.stderr)
        self.assertEqual((self.output / "AGENTS.md").read_text(encoding="utf-8"), "agents-one\n")
        self.assertEqual(self.counter.read_text(encoding="utf-8"), "x")

        replaced_env = dict(first_env)
        replaced_env["FAKE_OPENWIKI_NONCE"] = "three"
        replaced = self.run_cli(
            self.common_args("--model", "claude-sonnet-5-5", "--force"),
            env=replaced_env,
        )
        self.assertEqual(replaced.returncode, 0, replaced.stderr)
        self.assertEqual((self.output / "AGENTS.md").read_text(encoding="utf-8"), "agents-three\n")
        self.assertNotIn("agents-one", (self.output / "AGENTS.md").read_text(encoding="utf-8"))
        self.assertEqual(self.counter.read_text(encoding="utf-8"), "xx")
        self.assertEqual(manifest(self.repo), before)
        self.assertFalse((self.tmp / ".out.staging").exists())
        self.assertFalse((self.tmp / ".out.bak").exists())

    def test_unchanged_agent_files_are_left_out(self) -> None:
        (self.repo / "AGENTS.md").write_text("keep-agents\n", encoding="utf-8")
        (self.repo / "CLAUDE.md").write_text("keep-claude\n", encoding="utf-8")
        before = manifest(self.repo)
        self.write_env("LANGSMITH_API_KEY=ls-secret-sentinel\nOPENAI_COMPATIBLE_API_KEY=sk-sentinel\n")
        proc = self.run_cli(
            self.common_args("--model", "gpt-oss-120b"),
            env=base_env(FAKE_OPENWIKI_MODE="wiki-only"),
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(manifest(self.repo), before)
        self.assertFalse((self.output / "AGENTS.md").exists())
        self.assertFalse((self.output / "CLAUDE.md").exists())
        self.assertEqual((self.output / "openwiki" / "index.md").read_text(encoding="utf-8"), INDEX_MD)
        meta = load_json((self.output / "run-meta.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["source_commit"], None)
        self.assertNotIn("AGENTS.md", meta["artifacts"])
        self.assertNotIn("CLAUDE.md", meta["artifacts"])

    def test_failure_keeps_partial_artifacts(self) -> None:
        before = manifest(self.repo)
        self.write_env("LANGSMITH_API_KEY=ls-secret-sentinel\nOPENAI_COMPATIBLE_API_KEY=sk-sentinel\n")
        proc = self.run_cli(
            self.common_args("--model", "deepseek-v4.1-flash-1017"),
            env=base_env(FAKE_OPENWIKI_MODE="fail", FAKE_OPENWIKI_EXIT="3"),
        )
        self.assertEqual(proc.returncode, 3, proc.stderr)
        self.assertEqual(manifest(self.repo), before)
        self.assertEqual((self.output / "openwiki" / "partial.md").read_text(encoding="utf-8"), "partial")
        self.assertEqual((self.output / "AGENTS.md").read_text(encoding="utf-8"), "partial-agents\n")
        self.assertIn("boom", (self.output / "run.log").read_text(encoding="utf-8"))
        meta = load_json((self.output / "run-meta.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["status"], "failed")
        self.assertEqual(meta["exit_code"], 3)
        self.assertEqual(meta["slug"], "deepseek-v4.1-flash-1017")
        self.assertEqual(meta["model_id"], "preview/DeepSeek-V4.1-Flash-1017")
        self.assertEqual(meta["markdown_stats"]["count"], 1)
        self.assertIn("openwiki", meta["artifacts"])
        config_dir = Path(load_json((self.output / "telemetry.json").read_text(encoding="utf-8"))["config_dir"])
        self.assertFalse(config_dir.exists())
        self.assertNotIn(b"ls-secret-sentinel", _output_bytes(self.output))
        self.assertNotIn(b"sk-sentinel", _output_bytes(self.output))

    def test_early_failure_publishes_log_without_openwiki(self) -> None:
        self.write_env("LANGSMITH_API_KEY=ls-secret-sentinel\nOPENAI_COMPATIBLE_API_KEY=sk-sentinel\n")
        proc = self.run_cli(
            self.common_args("--model", "glm-5.3-flash"),
            env=base_env(FAKE_OPENWIKI_MODE="early"),
        )
        self.assertEqual(proc.returncode, 1, proc.stderr)
        self.assertFalse((self.output / "openwiki").exists())
        self.assertIn("early", (self.output / "run.log").read_text(encoding="utf-8"))
        meta = load_json((self.output / "run-meta.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["status"], "failed")
        self.assertEqual(meta["exit_code"], 1)
        self.assertEqual(meta["markdown_stats"], {"count": 0, "total_bytes": 0, "total_chars": 0})
        self.assertNotIn("openwiki", meta["artifacts"])

    def test_timeout_keeps_partial_artifacts_and_cleans_config(self) -> None:
        self.write_env("LANGSMITH_API_KEY=ls-secret-sentinel\nOPENAI_COMPATIBLE_API_KEY=sk-sentinel\n")
        proc = self.run_cli(
            self.common_args("--model", "kimi-k2.7-code", "--timeout", "1"),
            env=base_env(FAKE_OPENWIKI_MODE="timeout"),
            timeout=10,
        )
        self.assertEqual(proc.returncode, 124, proc.stderr)
        self.assertEqual((self.output / "openwiki" / "partial.md").read_text(encoding="utf-8"), "partial")
        meta = load_json((self.output / "run-meta.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["status"], "timeout")
        self.assertEqual(meta["slug"], "kimi-k2.7-code")
        self.assertNotEqual(meta["exit_code"], 0)
        self.assertGreaterEqual(meta["duration_sec"], 0.5)
        config_dir = Path(load_json((self.output / "telemetry.json").read_text(encoding="utf-8"))["config_dir"])
        self.assertFalse(config_dir.exists())
        self.assertFalse(RUNNER.is_inside(config_dir, self.repo))

    def test_keep_workdir_prints_paths_outside_the_repo(self) -> None:
        self.write_env("LANGSMITH_API_KEY=ls-secret-sentinel\nOPENAI_COMPATIBLE_API_KEY=sk-sentinel\n")
        proc = self.run_cli(
            self.common_args("--model", "gpt-oss-120b", "--keep-workdir"),
            env=base_env(FAKE_OPENWIKI_MODE="early"),
        )
        self.assertEqual(proc.returncode, 1, proc.stderr)
        workdir = _kept_path(proc.stdout, "kept workdir:")
        config_dir = _kept_path(proc.stdout, "kept config dir:")
        try:
            self.assertTrue(workdir.is_dir())
            self.assertTrue(config_dir.is_dir())
            self.assertFalse(RUNNER.is_inside(workdir, ROOT))
            self.assertFalse(RUNNER.is_inside(config_dir, ROOT))
            self.assertFalse(RUNNER.is_inside(config_dir, self.output))
            self.assertTrue(config_dir.name.startswith("openwiki-cfg-gpt-oss-120b-"))
            self.assertTrue((config_dir / "marker").is_file())
        finally:
            shutil.rmtree(workdir, ignore_errors=True)
            shutil.rmtree(config_dir, ignore_errors=True)

    def test_missing_binary_does_not_publish(self) -> None:
        self.write_env("LANGSMITH_API_KEY=ls-secret-sentinel\nOPENAI_COMPATIBLE_API_KEY=sk-sentinel\n")
        missing_bin = self.tmp / "missing-bin"
        proc = self.run_cli(
            [
                "--env-file",
                str(self.env_file),
                "--repo-dir",
                str(self.repo),
                "--output-dir",
                str(self.output),
                "--openwiki-bin",
                str(missing_bin),
            ]
        )
        self.assertEqual(proc.returncode, 2, proc.stderr)
        self.assertIn(str(missing_bin), proc.stderr)
        self.assertFalse(self.output.exists())
        self.assertFalse((self.tmp / ".out.staging").exists())

    def test_interrupted_publish_is_restored_without_another_run(self) -> None:
        self.write_env("LANGSMITH_API_KEY=ls-secret-sentinel\nOPENAI_COMPATIBLE_API_KEY=sk-sentinel\n")
        staging = self.tmp / ".out.staging"
        backup = self.tmp / ".out.bak"
        staging.mkdir()
        (staging / "AGENTS.md").write_text("from-staging\n", encoding="utf-8")
        (staging / "run-meta.json").write_text('{"status":"success"}\n', encoding="utf-8")
        backup.mkdir()
        (backup / "AGENTS.md").write_text("from-backup\n", encoding="utf-8")

        proc = self.run_cli(
            self.common_args("--model", "gpt-oss-120b"),
            env=base_env(FAKE_OPENWIKI_COUNTER=str(self.counter)),
        )
        self.assertEqual(proc.returncode, 2, proc.stderr)
        self.assertIn("--force", proc.stderr)
        self.assertEqual((self.output / "AGENTS.md").read_text(encoding="utf-8"), "from-staging\n")
        self.assertFalse(staging.exists())
        self.assertFalse(backup.exists())
        self.assertFalse(self.counter.exists())

    def test_backup_is_restored_when_staging_disappears(self) -> None:
        self.write_env("LANGSMITH_API_KEY=ls-secret-sentinel\nOPENAI_COMPATIBLE_API_KEY=sk-sentinel\n")
        backup = self.tmp / ".out.bak"
        backup.mkdir()
        (backup / "AGENTS.md").write_text("from-backup\n", encoding="utf-8")
        proc = self.run_cli(
            self.common_args("--model", "gpt-oss-120b"),
            env=base_env(FAKE_OPENWIKI_COUNTER=str(self.counter)),
        )
        self.assertEqual(proc.returncode, 2, proc.stderr)
        self.assertEqual((self.output / "AGENTS.md").read_text(encoding="utf-8"), "from-backup\n")
        self.assertFalse(backup.exists())
        self.assertFalse(self.counter.exists())

    def test_incomplete_staging_is_discarded(self) -> None:
        self.write_env("LANGSMITH_API_KEY=ls-secret-sentinel\nOPENAI_COMPATIBLE_API_KEY=sk-sentinel\n")
        self.output.mkdir()
        (self.output / "AGENTS.md").write_text("published\n", encoding="utf-8")
        staging = self.tmp / ".out.staging"
        staging.mkdir()
        (staging / "AGENTS.md").write_text("abandoned\n", encoding="utf-8")
        proc = self.run_cli(
            self.common_args("--model", "gpt-oss-120b"),
            env=base_env(FAKE_OPENWIKI_COUNTER=str(self.counter)),
        )
        self.assertEqual(proc.returncode, 2, proc.stderr)
        self.assertEqual((self.output / "AGENTS.md").read_text(encoding="utf-8"), "published\n")
        self.assertFalse(staging.exists())
        self.assertFalse(self.counter.exists())


def _output_bytes(root: Path) -> bytes:
    chunks: list[bytes] = []
    for path in root.rglob("*"):
        if path.is_file() and not path.is_symlink():
            chunks.append(path.read_bytes())
    return b"\n".join(chunks)


def _kept_path(stdout: str, label: str) -> Path:
    for line in stdout.splitlines():
        if line.startswith(label):
            return Path(line.split(":", 1)[1].strip())
    raise AssertionError(f"{label} missing from:\n{stdout}")


if __name__ == "__main__":
    unittest.main()
