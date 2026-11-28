---
type: integration
title: E2B Sandbox Integration
description: How OpenEvals evaluates generated code in E2B cloud sandboxes — the execution and sandboxed type-check evaluator factories, their generated import-extraction and dependency-install command chains, separator-delimited result parsing, and the OpenEvalsPython sandbox template.
tags: [e2b, sandbox, code-evaluation, evaluators, integration]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-22T09:30:22.580Z
sources:
  - id: openwiki-source-9daafdaa244fcf7646dfc20e
    resource: repo://js/langchain.config.js
  - id: openwiki-source-e3bc66e65fbfbbea4eb3b049
    resource: repo://js/package.json
  - id: openwiki-source-a562e9385a331b984ef3dffd
    resource: repo://js/src/code/base.ts
  - id: openwiki-source-87742a50fa011718f6bfe303
    resource: repo://js/src/code/e2b/execution.ts
  - id: openwiki-source-ff76d7e5ecff0c6c5341ae92
    resource: repo://js/src/code/e2b/index.ts
  - id: openwiki-source-898af27d5998e3541bd244b1
    resource: repo://js/src/code/e2b/sandbox/files.ts
  - id: openwiki-source-e801e35f41e3b0042bc3d1e2
    resource: repo://js/src/code/e2b/tests/execution.test.ts
  - id: openwiki-source-f2963889d29594ab74b209c6
    resource: repo://js/src/code/e2b/typescript.ts
  - id: openwiki-source-35431901a7364c52540cacf6
    resource: repo://python/openevals/code/base.py
  - id: openwiki-source-aa3811ee11363f49ff00d999
    resource: repo://python/openevals/code/e2b/execution.py
  - id: openwiki-source-97b282443c60a5976621cb23
    resource: repo://python/openevals/code/e2b/pyright.py
  - id: openwiki-source-3d458b2cd9f2c505cbb7e6a7
    resource: repo://python/openevals/code/e2b/sandbox/files.py
  - id: openwiki-source-b10cc0869766ffe474969536
    resource: repo://python/openevals/code/pyright.py
  - id: openwiki-source-e8ccc4222c6775a30580b26e
    resource: repo://python/pyproject.toml
  - id: openwiki-source-51b39dff00445e7a06faa09d
    resource: repo://python/tests/code/e2b/test_execution_async.py
  - id: openwiki-source-1cede1cb8dd252664a16b15c
    resource: repo://python/tests/code/e2b/test_execution.py
  - id: openwiki-source-23775c3de52f3ab95a13cb8b
    resource: repo://README.md
  - id: openwiki-source-41ea30290204ac734b99c1d5
    resource: repo://sandbox/e2b/python/e2b.Dockerfile
  - id: openwiki-source-11cf6152a72f93de8ac060db
    resource: repo://sandbox/e2b/python/e2b.toml
generated: { by: "openwiki/0.9.0", at: "2026-11-22T09:30:22.580Z" }
---

# E2B Sandbox Integration

OpenEvals' sandboxed code evaluators run LLM-generated code in an [E2B](https://e2b.dev) cloud sandbox instead of on the host. The local analyzers described in [Code Evaluators](../architecture/code-evaluators.md) install nothing and must ignore diagnostics about unresolvable imports; the E2B evaluators close that gap by parsing the generated code's imports, installing the referenced packages **inside** the sandbox, and then executing the code or type-checking it with Pyright (Python) or the TypeScript compiler (JS). Results flow through the standard [evaluator pipeline](../architecture/evaluator-pipeline.md) and surface as LangSmith feedback under fixed keys.

## Factory surface

| Evaluator | Python factories | JS factory | Run name | Feedback key |
| --- | --- | --- | --- | --- |
| Sandbox execution | `create_e2b_execution_evaluator` / `create_async_e2b_execution_evaluator` | `createE2BExecutionEvaluator` | `e2b_execution_evaluator` | `execution_succeeded` |
| Sandbox Pyright | `create_e2b_pyright_evaluator` / `create_async_e2b_pyright_evaluator` | — | `e2b_pyright_evaluator` | `pyright_succeeded` |
| Sandbox TypeScript | — | `createE2BTypeScriptEvaluator` | `e2b_typescript_evaluator` | `typescript_succeeded` |

The Python factories live in `openevals.code.e2b.execution` and `openevals.code.e2b.pyright`; both JS factories are exported from the `openevals/code/e2b` entrypoint (`js/src/code/e2b/index.ts`). There is no sandboxed Pyright in JS — the JS static checker `createTypeScriptEvaluator` is local-only, and the sandboxed TypeScript evaluator is its remote counterpart.

These factories are the package's **optional-dependency entrypoints**. Python declares an `e2b-code-interpreter` extra in `python/pyproject.toml` (`pip install "openevals[e2b-code-interpreter]"`); JS ships the evaluators only from the `openevals/code/e2b` subpath entrypoint, which `js/langchain.config.js` lists under `requiresOptionalDependency` because `@e2b/code-interpreter` is a dev dependency, not a runtime dependency of `openevals`. Consumers install the SDK and pass in a sandbox themselves:

```python
from e2b_code_interpreter import Sandbox
from openevals.code.e2b.execution import create_e2b_execution_evaluator

sandbox = Sandbox("OpenEvalsPython")  # or any sandbox
evaluator = create_e2b_execution_evaluator(sandbox=sandbox)
```

Common configuration across the factories:

- `sandbox` (required) — the caller-created E2B sandbox instance (`Sandbox`/`AsyncSandbox` in Python, `Sandbox` from `@e2b/code-interpreter` in JS).
- `sandbox_project_directory` / `sandboxProjectDirectory` — the directory inside the sandbox used as the project working directory. Defaults to `openevals` when unset. Pre-seed files there ahead of time to give the evaluation a prepared project.
- `environment_variables` / `environmentVariables` — **execution evaluators only**; forwarded as `envs` to `sandbox.commands.run` so the generated code can read them. The pyright and TypeScript type-check factories do not accept this parameter.
- `execution_command` (Python execution only, default `"python"`) — the interpreter command used to run `outputs.py`.
- The extraction parameters shared with every code evaluator: `code_extraction_strategy`/`codeExtractionStrategy` (`"none"`, `"llm"`, `"markdown_code_blocks"`), `code_extractor`/`codeExtractor`, `model`, and `client`.

All six factories enforce the shared code-evaluator invariant that `model`/`client` may only be passed when `code_extraction_strategy` is `"llm"`, raising immediately otherwise.

## Shared evaluation pattern

```mermaid
flowchart TD
    IN["evaluator invoked with outputs"] --> BASE["shared code-extraction base normalizes and extracts code"]
    BASE --> WRITE["sandbox.files.write outputs.py or outputs.ts into cwd"]
    WRITE --> RUN["sandbox.commands.run chained command with cwd and optional envs"]
    RUN --> EXIT{"command exited cleanly?"}
    EXIT -- "no" --> FAIL["Python CommandExitException yields False with message, JS thrown result yields False with stderr"]
    EXIT -- "yes" --> KIND{"evaluator kind"}
    KIND -- "execution" --> PASS["score True, empty comment"]
    KIND -- "type-check" --> SEP{"separator in stdout?"}
    SEP -- "no" --> RAW["score False, full stdout as comment"]
    SEP -- "yes" --> JSON["parse text after separator as score and diagnostics"]
```

One sandboxed evaluation: extract, write into the sandbox, run the chained command, interpret.

The caller owns the sandbox lifecycle: the factories accept an already-created `Sandbox`/`AsyncSandbox` and never create, reset, or close one. For each invocation the scorer:

1. Computes `cwd = sandbox_project_directory or "openevals"`.
2. Writes the extracted code to `<cwd>/outputs.py` (Python) or `<cwd>/outputs.ts` (JS) via `sandbox.files.write`.
3. Builds (Python) or statically holds (JS) one `&&`-chained shell command and runs it with `sandbox.commands.run(cmd, cwd=cwd, envs=...)`.
4. Interprets the outcome as a `(score, comment)` pair.

## The generated command chain

Every evaluator encodes the whole remote workflow — dependency discovery, installation, and execution or checking — as a single `&&`-chained shell string, so one `sandbox.commands.run` call performs all of it.

### Python: `_create_e2b_execution_command` and the pyright `E2B_COMMAND`

`_create_e2b_execution_command(execution_command="python")` in `python/openevals/code/e2b/execution.py` joins these steps:

```text
echo '{EXTRACT_IMPORT_NAMES}' > extract_import_names.py
export PIP_DISABLE_PIP_VERSION_CHECK=1
python3 extract_import_names.py > openevals_requirements.txt
if command -v "uv" >/dev/null 2>&1; then uv venv --quiet && uv pip install -r openevals_requirements.txt --quiet; else pip install -r openevals_requirements.txt --quiet --upgrade-strategy only-if-needed; fi
echo '{PYTHON_EVALUATOR_SEPARATOR}'
if command -v "uv" >/dev/null 2>&1; then uv run python outputs.py; else python outputs.py; fi
```

The `{EXTRACT_IMPORT_NAMES}` and `{PYTHON_EVALUATOR_SEPARATOR}` placeholders are the template-string constants from `sandbox/files.py`. The command is rebuilt on every scorer invocation so `execution_command` is honored; when `uv` is present the configured command is always invoked as `uv run <execution_command>`, so the freshly created venv (which lives in the project directory — the README's example traceback shows packages resolving from `/home/user/openevals/.venv`) supplies the imports. The separator echo is inert here: the execution scorer ignores stdout and judges by exit status.

The sandboxed pyright evaluator's `E2B_COMMAND` (`python/openevals/code/e2b/pyright.py`) follows the same skeleton with three deltas: it also writes the embedded checker as `run_pyright.py` (from `PYTHON_EVALUATOR_FILE`), installs Pyright globally via `npm i -g pyright` when the `pyright` command is missing, and ends with `python run_pyright.py` (or `uv run python run_pyright.py`) instead of executing `outputs.py`.

### JS: the `E2B_COMMAND` strings

`js/src/code/e2b/execution.ts` and `js/src/code/e2b/typescript.ts` each define a module-level `E2B_COMMAND` array joined with `&&`:

```text
echo '{PACKAGE_JSON_FILE[_WITH_TSX]}' > package.json
echo '{EXTRACT_IMPORT_NAMES}' > extract_import_names.js
echo '{TYPESCRIPT_EVALUATOR_FILE}' > check_typescript.js   # type-check chain only
ls node_modules/typescript 2>/dev/null || npm i
node extract_import_names.js | xargs -r -I {} sh -c 'ls node_modules/{} 2>/dev/null || npm install {} --prefer-offline'
echo '{TYPESCRIPT_EVALUATOR_SEPARATOR}'                    # execution chain only (inert)
npx tsx outputs.ts                                         # execution chain
node check_typescript.js                                   # type-check chain
```

The execution chain's generated `package.json` (`PACKAGE_JSON_FILE_WITH_TSX`) pins `typescript` and `tsx` at latest — that is what makes `npx tsx` work — while the type-check chain's (`PACKAGE_JSON_FILE`) pins only `typescript`. The `npm i` bootstrap runs only when `node_modules/typescript` is absent, because the extractor and checker scripts themselves need the compiler. Each extracted import is checked against `node_modules` before `npm install <pkg> --prefer-offline` runs, and `xargs -r` skips installation entirely when the extractor prints nothing. In the type-check chain the separator is printed by `check_typescript.js` itself rather than echoed by the chain.

### Import extraction

Both ecosystems discover third-party, non-relative top-level imports before installing anything:

- **Python** (`EXTRACT_IMPORT_NAMES` in `python/openevals/code/e2b/sandbox/files.py`): parses `./outputs.py` with `ast`, walks `ast.Import`/`ast.ImportFrom` nodes, takes the first path segment as the base package, skips relative (`.`/`/`-prefixed) modules and anything in `sys.stdlib_module_names`, and prints one package per line — which becomes the contents of `openevals_requirements.txt`.
- **JS** (`EXTRACT_IMPORT_NAMES` in `js/src/code/e2b/sandbox/files.ts`): parses `./outputs.ts` with the TypeScript compiler API (`ts.createSourceFile`), reads string-literal module specifiers from import declarations, skips relative specifiers, maps `node:x` to `x`, keeps scoped packages whole (`@org/pkg`), and prints the packages space-separated.

Syntax errors are tolerated on the Python side (`ast.parse` failure yields an empty list, so nothing is installed and the execution or type-check step reports the real problem).

## Result interpretation and failure semantics

**Execution evaluators judge by exit status.** A clean run returns `(True, None)` in Python and `[true, ""]` in JS. A non-zero exit is converted instead of raised: Python catches `CommandExitException` and returns `(False, str(e))` (the comment carries the sandbox traceback), while JS catches the thrown command result and returns `[false, e.result.stderr]`, rethrowing only when no stderr string is attached.

**Type-check evaluators return results through stdout.** The embedded checker prints a separator constant followed by a JSON payload, and the host parses the tail:

- Python: the chain echoes `PYTHON_EVALUATOR_SEPARATOR` (`---python-eval-start---`) before `python run_pyright.py`; the scorer splits `cmd.stdout` on the separator and `json.loads` the remainder into `(score, comment)`.
- JS: `check_typescript.js` prints `TYPESCRIPT_EVALUATOR_SEPARATOR` (`---typescript-eval-start---`) itself; the scorer splits `res.stdout` and `JSON.parse`s the remainder into `true` or `[false, issues]`.

A missing separator means the setup half of the chain failed before the checker ran, so both scorers return `(False, <full stdout>)` and the raw output becomes the comment. The `CommandExitException`/thrown-result conversion also applies to the type-check scorers (an in-sandbox checker crash surfaces as a failed evaluation, not an exception). Any other error — for example a sandbox API failure from `files.write` — propagates as a normal evaluator error. All scorer results are then wrapped by `_run_evaluator`/`_runEvaluator` into `EvaluatorResult` objects keyed by the factory's feedback key.

## Embedded sandbox scripts

The scripts that run inside the sandbox live as template-string constants in `python/openevals/code/e2b/sandbox/files.py` and `js/src/code/e2b/sandbox/files.ts`:

| Constant | Role |
| --- | --- |
| `EXTRACT_IMPORT_NAMES` (both) | The import extractors described above, written into the sandbox and executed to produce the dependency list. |
| `PYTHON_EVALUATOR_FILE` | Written as `run_pyright.py`; runs `pyright --outputjson --level error` on `outputs.py` via `subprocess`, parses the JSON, keeps every diagnostic with `severity == "error"`, deletes each error's `file` key, and prints `json.dumps([score, errors])`. |
| `TYPESCRIPT_EVALUATOR_FILE` | Written as `check_typescript.js`; builds a `ts.createProgram` over `outputs.ts` with `module`/`moduleResolution` `NodeNext`, `target ES2021`, `alwaysStrict`, `skipLibCheck`, `baseUrl "."`, and `paths: { "*": ["node_modules/*"] }`, then prints the separator followed by `true` or `JSON.stringify([false, issues])`. |
| `PYTHON_EVALUATOR_SEPARATOR` / `TYPESCRIPT_EVALUATOR_SEPARATOR` | The stdout delimiters the host parses. |
| `PACKAGE_JSON_FILE` / `PACKAGE_JSON_FILE_WITH_TSX` | The generated JS manifests. |

Note what the in-sandbox checkers do **not** do: unlike the local Pyright evaluator, which drops `reportMissingImports` diagnostics, the sandboxed parser keeps every `severity == "error"` diagnostic (and the TS checker keeps `Cannot find module` errors) because the referenced dependencies were just installed — an unresolved import is now a genuine failure. These constants are interpolated into single-quoted shell `echo` commands, so edits change what executes inside the remote sandbox, must stay compatible with that quoting, and require updating the E2B tests described below.

## The OpenEvalsPython sandbox template

The repository ships the E2B template the evaluators are tuned for under `sandbox/e2b`:

- `python/e2b.Dockerfile` builds from `e2bdev/code-interpreter:latest` and preinstalls the two tools the command chains look for: `pip install uv` and `npm install -g pyright`.
- `python/e2b.toml` pins `template_name = "OpenEvalsPython"` with `template_id = "v71x59lhtunu3h64sook"` (team-owned), `start_cmd = "/root/.jupyter/start-up.sh"`, and `dockerfile = "e2b.Dockerfile"`, plus usage snippets for both the Python and JS E2B SDKs.
- `sandbox/e2b/package.json` provides `@e2b/cli` for building and pushing the template.

The evaluator code never references the template — the factories accept any already-created sandbox, and the chain's runtime fallbacks (`pip` when `uv` is absent, `npm i -g pyright` when Pyright is absent, `npm i` when `node_modules/typescript` is absent) make a plain sandbox work. The template is an operational optimization that turns those fallbacks into no-ops. Accordingly, the Python tests create sandboxes explicitly from `OpenEvalsPython` (`Sandbox("OpenEvalsPython")` sync, `AsyncSandbox.create("OpenEvalsPython")` async), while the JS tests use a default `Sandbox.create()` in `beforeAll`.

## Tests

The suites are live integration tests, skipped entirely unless `E2B_API_KEY` is set, and each case asserts `eval_result["score"]` / `evalResult.score`:

- `python/tests/code/e2b/test_execution.py` and `test_execution_async.py` — the sync module uses a fixture that creates `Sandbox("OpenEvalsPython")`; the async tests call `AsyncSandbox.create("OpenEvalsPython")` per test. Cases: a nonexistent import, a broken LangGraph app (missing `START` edge), and a working one — the full install → execute → parse path.
- `python/tests/code/e2b/test_typecheck.py` and `test_typecheck_async.py` — the same three-scenario shape for `create_e2b_pyright_evaluator` / `create_async_e2b_pyright_evaluator`.
- `js/src/code/e2b/tests/execution.test.ts` and `typescript.test.ts` — one `Sandbox.create()` sandbox in `beforeAll`, reused across cases (LangSmith vitest wrappers). The execution suite asserts `false` for a lodash-importing snippet, a `StateGraph.invoke` class-method call, and a graph whose node name collides with a channel name, and `true` for a well-formed graph. The TypeScript suite asserts `true` for the lodash import (dependency installation makes it resolvable) and for the node/channel-collision app (a runtime, not type, error), and `false` for `StateGraph.invoke` — the two JS evaluators catch different failure classes on nearly identical inputs.

`test_execution.py` additionally covers the `environment_variables` passthrough: it injects `{"ANTHROPIC_API_KEY": "foo"}` and the generated `unittest` code itself asserts the variable is visible inside the sandbox.

## Operational cautions

- **Injected secrets are readable by generated code.** Anything passed via `environment_variables`/`environmentVariables` is exported into the sandbox command environment, and the READMEs warn that there is no way to predict exactly what code an LLM will generate — do not pass real credentials.
- **State accumulates per project directory.** Dependencies are installed into the `cwd` (the uv `.venv` or `node_modules`), so evaluations sharing one sandbox and directory accumulate installed packages — which speeds up later runs but means each evaluation is not hermetic.
- **E2B API key.** Creating sandboxes requires `E2B_API_KEY`; the tests use it as their skip condition.
