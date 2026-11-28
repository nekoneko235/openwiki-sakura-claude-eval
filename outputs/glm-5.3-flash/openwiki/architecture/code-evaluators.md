---
type: architecture
title: Code Evaluators (Static, LLM, Sandboxed)
description: How OpenEvals code evaluators share one code-extraction base and compose local static analyzers (Pyright, mypy, TypeScript compiler), a code-focused LLM-as-judge, and E2B sandboxed type-check and execution evaluators.
tags: [evaluators, code-evaluation, static-analysis, llm-as-judge, e2b]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-22T09:30:22.580Z
sources:
  - id: openwiki-source-9daafdaa244fcf7646dfc20e
    resource: repo://js/langchain.config.js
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
  - id: openwiki-source-58b1ad961825e4a8716045da
    resource: repo://js/src/code/e2b/tests/typescript.test.ts
  - id: openwiki-source-f2963889d29594ab74b209c6
    resource: repo://js/src/code/e2b/typescript.ts
  - id: openwiki-source-a9da3120364ee1f965f46db2
    resource: repo://js/src/code/llm.ts
  - id: openwiki-source-497a1a8d6cc57d88a810c40c
    resource: repo://js/src/code/tests/extraction.test.ts
  - id: openwiki-source-c44be393896aecbdd3481fa8
    resource: repo://js/src/code/tests/typescript.test.ts
  - id: openwiki-source-2b6420ce2922dfc65286f835
    resource: repo://js/src/code/typescript.ts
  - id: openwiki-source-0e0490f13c99adb166de7c53
    resource: repo://js/src/index.ts
  - id: openwiki-source-4433e5e703039388cfad8434
    resource: repo://js/src/prompts/quality/code_correctness.ts
  - id: openwiki-source-c4e0ecc58f7caefd307f814b
    resource: repo://js/src/utils.ts
  - id: openwiki-source-726d6d24e8914878662e4ff7
    resource: repo://python/openevals/__init__.py
  - id: openwiki-source-8a4143a896e706577ebd6c38
    resource: repo://python/openevals/code/__init__.py
  - id: openwiki-source-35431901a7364c52540cacf6
    resource: repo://python/openevals/code/base.py
  - id: openwiki-source-aa3811ee11363f49ff00d999
    resource: repo://python/openevals/code/e2b/execution.py
  - id: openwiki-source-97b282443c60a5976621cb23
    resource: repo://python/openevals/code/e2b/pyright.py
  - id: openwiki-source-3d458b2cd9f2c505cbb7e6a7
    resource: repo://python/openevals/code/e2b/sandbox/files.py
  - id: openwiki-source-3944d20d3924cf4d6a43a4d7
    resource: repo://python/openevals/code/llm.py
  - id: openwiki-source-a5acae1c67ee6497d2802a52
    resource: repo://python/openevals/code/mypy.py
  - id: openwiki-source-b10cc0869766ffe474969536
    resource: repo://python/openevals/code/pyright.py
  - id: openwiki-source-945219ae239a34f290ec5709
    resource: repo://python/openevals/prompts/quality/code_correctness.py
  - id: openwiki-source-424ce989937a1f0807026789
    resource: repo://python/openevals/utils.py
  - id: openwiki-source-e8ccc4222c6775a30580b26e
    resource: repo://python/pyproject.toml
  - id: openwiki-source-1cede1cb8dd252664a16b15c
    resource: repo://python/tests/code/e2b/test_execution.py
  - id: openwiki-source-529eb4efb19de33bf7ac4f0a
    resource: repo://python/tests/code/e2b/test_typecheck.py
  - id: openwiki-source-25e1c518263d1a213b885d85
    resource: repo://python/tests/code/test_code_typecheck.py
  - id: openwiki-source-066bc3cc2830a295b221b9c0
    resource: repo://python/tests/code/test_extraction.py
  - id: openwiki-source-41ea30290204ac734b99c1d5
    resource: repo://sandbox/e2b/python/e2b.Dockerfile
  - id: openwiki-source-11cf6152a72f93de8ac060db
    resource: repo://sandbox/e2b/python/e2b.toml
generated: { by: "openwiki/0.9.0", at: "2026-11-22T09:30:22.580Z" }
---

# Code Evaluators (Static, LLM, Sandboxed)

OpenEvals ships a family of evaluators for grading code produced by LLM agents. They fall into three groups that all funnel through the same extraction base:

- **Local static analyzers** — Pyright and mypy for Python, the TypeScript compiler for TypeScript. They check the code in place on the host, install nothing, and deliberately ignore diagnostics about unresolvable imports.
- **LLM-as-judge for code** — [create_code_llm_as_judge](llm-as-judge.md), which composes the extraction base with the generic LLM-as-judge scorer and the `CODE_CORRECTNESS_PROMPT` rubrics.
- **Sandboxed evaluators** — E2B-backed variants that install the generated code's dependencies and type-check or execute it remotely. See the [E2B sandbox integration](../integrations/e2b-sandbox.md) for template and operations details.

Every evaluator in this family accepts `outputs` as a plain string, a message-like object with a `content` key, or an object with a `messages` list (the final message's content is used). This is handled by `_normalize_final_app_outputs_as_string` in Python and `_normalizeOutputsAsString` in JS, which raise for anything else.

## The shared extraction base

`_create_base_code_evaluator` / `_create_async_base_code_evaluator` (`python/openevals/code/base.py`) and `_createBaseCodeEvaluator` (`js/src/code/base.ts`) are private factories that every public code evaluator builds on. Given a language-specific `scorer`, they return an evaluator function that:

1. Normalizes `outputs` to a string (skipped when a custom extractor is supplied).
2. Applies the configured extraction step.
3. Calls the scorer with the extracted code.
4. Delegates to `_run_evaluator` / `_runEvaluator`, which wraps the call in a traceable LangSmith run named `run_name` and converts the scorer's `(score, comment, metadata)` tuple into an `EvaluatorResult` under the factory's `feedback_key`.

The extraction step is configured by two mutually exclusive parameters:

- `code_extraction_strategy` — `"none"` (default; score the raw output), `"llm"`, or `"markdown_code_blocks"`.
- `code_extractor` — a custom callable from outputs to a code string (may be async in the Python async variant). Supplying both a custom extractor and a non-`"none"` strategy raises immediately.

```mermaid
flowchart TD
    IN["evaluator called with outputs"] --> EX{"custom code_extractor set?"}
    EX -- "yes" --> CE["run custom extractor on raw outputs"]
    EX -- "no" --> NORM["normalize outputs to a string"]
    NORM --> ST{"codeExtractionStrategy"}
    ST -- "none" --> SCORE
    ST -- "markdown_code_blocks" --> MD["keep fenced blocks except bash, shell, zsh, fish, console, terminal, json"]
    MD -- "no blocks remain" --> FAIL["score false with code_extraction_failed metadata"]
    ST -- "llm" --> LLM["model must call ExtractCode or NoCode"]
    LLM -- "NoCode or no tool call" --> FAIL
    LLM -- "ExtractCode" --> SCORE["language scorer receives extracted code"]
    CE --> SCORE
    SCORE --> RES["EvaluatorResult keyed by feedback_key"]
```

One evaluator pipeline shared by all code evaluators: normalize, extract, then score.

### `markdown_code_blocks` strategy

`_extract_code_from_markdown_code_blocks` / `_extractCodeFromMarkdownCodeBlocks` scans for fenced code blocks (with or without a language tag), drops any tagged `bash`, `sh`, `shell`, `zsh`, `fish`, `console`, `terminal`, or `json`, and joins the remaining blocks with newlines. Shell and install-command blocks are excluded because they are instructions, not code to evaluate. If no eligible block remains, extraction fails.

### `llm` strategy

The `llm` strategy uses a chat model to pull code out of arbitrary prose. The factory requires a `model` string or `client` up front (Python resolves it eagerly with `init_chat_model`; JS resolves lazily at first invocation), then binds two tools, `ExtractCode` and `NoCode`, and invokes the model with a fixed system prompt. The prompt instructs the model to reproduce extracted code **without modifications** — errors included — because the result is passed directly into a type-checker or sandbox, and to omit installation instructions and shell commands.

If the model's first tool call is `ExtractCode`, its `code` argument becomes the scorer input. Otherwise the evaluator short-circuits with a score of `False` and metadata `{"code_extraction_failed": True}` — Python returns `(False, None, {"code_extraction_failed": True})`, JS returns `[false, "Code extraction failed", { code_extraction_failed: true }]`. The scorer never runs, so a chatty non-code answer is reported as an extraction failure rather than a code failure. JS additionally throws if the supplied client does not support `bindTools`.

## Code LLM-as-judge

`create_code_llm_as_judge` / `create_async_code_llm_as_judge` (`python/openevals/code/llm.py`) and `createCodeLLMAsJudge` (`js/src/code/llm.ts`) compose the two halves: `_create_llm_as_judge_scorer` provides the scoring half with the same arguments as the generic [LLM-as-judge](llm-as-judge.md) (`prompt`, `system`, `judge`/`model`, `continuous`, `choices`, `use_reasoning`, `few_shot_examples`), and the extraction base provides the front half. The run name is `code_llm_as_judge` and the feedback key defaults to `code_correctness` (overridable). Note that on the code judge, `model`/`client` serve double duty: they are the judge, and — when `code_extraction_strategy="llm"` — also the extractor.

Callers supply the rubric via the prebuilt prompts re-exported from `openevals.code.llm` / the JS `prompts` entrypoint:

- `CODE_CORRECTNESS_PROMPT` — grades code against the input alone (validity, edge cases, efficiency, no non-code text).
- `CODE_CORRECTNESS_PROMPT_WITH_REFERENCE_OUTPUTS` — adds a `{reference_outputs}` section instructing the judge to favor solutions matching the reference behavior.

Both live in `python/openevals/prompts/quality/code_correctness.py` and `js/src/prompts/quality/code_correctness.ts`; see [Prebuilt Prompts](../concepts/prebuilt-prompts.md) for how prompt constants are organized.

## Local static analyzers

The three local analyzers share a shape: write the extracted code to a fresh temp file, run the checker (a subprocess for Python, the compiler API for TS), parse diagnostics, and return `(passed, diagnostics)` — `passed` is true only when no relevant diagnostics remain, and the diagnostics text becomes the result's `comment`. Because they run on the host and install nothing, they all filter diagnostics caused by unresolvable imports; the [sandboxed variants](#sandboxed-evaluators-e2b) exist precisely to close that gap.

| Evaluator | Python factory | JS factory | Run name | Feedback key |
| --- | --- | --- | --- | --- |
| Pyright (local) | `create_pyright_evaluator` / `create_async_pyright_evaluator` | — | `pyright_evaluator` / `pyright_check` | `pyright_succeeded` |
| mypy (local) | `create_mypy_evaluator` / `create_async_mypy_evaluator` | — | `mypy_evaluator` / `mypy_check` | `mypy_succeeded` |
| TypeScript (local) | — | `createTypeScriptEvaluator` | `typescript_evaluator` | `typescript_succeeded` |

### Pyright (Python)

`_analyze_with_pyright` writes the code to a `NamedTemporaryFile` with a `.py` suffix (deleted in a `finally`), then runs the `pyright` CLI as a subprocess with `--outputjson --level error`, so only errors (not warnings) are reported. `_parse_pyright_output` keeps diagnostics with `severity == "error"` **except** those whose rule is `reportMissingImports`, strips each error's `file` key, and returns `(len(errors) == 0, json.dumps(errors))`. A non-JSON stdout (e.g. the CLI is missing) yields `(False, "Failed to parse Pyright output: …")`. Extra CLI flags can be passed via `pyright_cli_args`; the async variant uses `asyncio.create_subprocess_exec`. The `pyright` package must be installed on the host (`pip install pyright`).

### Mypy (Python)

`create_mypy_evaluator` defaults `mypy_cli_args` to `["--no-incremental", "--disallow-untyped-calls", "--disallow-incomplete-defs", "--ignore-missing-imports"]`; passing `mypy_cli_args` replaces this list entirely. `_parse_mypy_output` walks stdout line by line, treats each line whose first `:`-component ends in `.py` as an error, and rebuilds the line with a fixed `python_file.py` prefix so the random temp-file path does not leak into feedback. The score is `True` only when no such lines appear. The async variant mirrors Pyright's (`asyncio.create_subprocess_exec`), and `mypy` must be installed on the host.

### TypeScript (JS)

`_typescriptScorer` writes the code to `os.tmpdir()/temp-<uuid>.ts` and compiles it in-process with `ts.createProgram`, using `module`/`moduleResolution` `NodeNext`, `target` `ES2021`, `alwaysStrict`, and `skipLibCheck`. It filters out any diagnostic whose flattened message contains `Cannot find module` (the same "no dependency installation" compromise as the Python analyzers), formats remaining diagnostics as `(line,character): message` joined by newlines, and returns `true` on success or `[false, issues]`; any thrown error becomes `[false, e.message]`. Unlike the Python analyzers, it does not delete its temp file. `typescript` must be installed as a **regular** dependency of the consuming project (it is an optional peer dependency of `openevals`), and the evaluator is imported from the `openevals/code/typescript` subpath entrypoint for that reason.

## Argument-validation invariants

All the static and sandboxed evaluator factories enforce one easily-broken rule when refactoring signatures: **`model`/`client` may only be passed when `code_extraction_strategy` is `"llm"`** in both languages, because only that strategy consumes them. This check is duplicated in every factory:

- Python: `create_pyright_evaluator`, `create_async_pyright_evaluator`, `create_mypy_evaluator`, `create_async_mypy_evaluator`, `create_e2b_execution_evaluator`, `create_async_e2b_execution_evaluator`, `create_e2b_pyright_evaluator`, `create_async_e2b_pyright_evaluator`.
- JS: `createTypeScriptEvaluator`, `createE2BExecutionEvaluator`, `createE2BTypeScriptEvaluator`.

The code LLM judge is the exception: its `model`/`client` configure the judge itself, so they are always allowed, and only the inverse constraint applies — with the `llm` extraction strategy, one of them must be provided.

## Sandboxed evaluators (E2B)

The sandboxed evaluators wrap the same extraction base but replace the scorer with remote sandbox work. They all take a live `sandbox` object (`Sandbox`/`AsyncSandbox` in Python, `Sandbox` from `@e2b/code-interpreter` in JS) plus optional `environment_variables`/`environmentVariables` and `sandbox_project_directory`/`sandboxProjectDirectory` (default `openevals`), write the extracted code into that working directory, and run a chained shell command. The [E2B sandbox integration](../integrations/e2b-sandbox.md) covers template setup, the `OpenEvalsPython` image (which preinstalls `uv` and `pyright`), and operational cautions (e.g. generated code can read any injected environment variables).

| Evaluator | Python factory | JS factory | Feedback key |
| --- | --- | --- | --- |
| Execution | `create_e2b_execution_evaluator` / `create_async_e2b_execution_evaluator` | `createE2BExecutionEvaluator` | `execution_succeeded` |
| Pyright type-check | `create_e2b_pyright_evaluator` / `create_async_e2b_pyright_evaluator` | — | `pyright_succeeded` |
| TypeScript type-check | — | `createE2BTypeScriptEvaluator` | `typescript_succeeded` |

Python-only extras: mypy has no sandboxed variant, and local Pyright is Python-only. There is no sandboxed Pyright in JS.

### Dependency discovery and installation

All sandboxed evaluators share one pattern: before checking or running the code, they parse the outputs file for top-level, non-relative imports and install those packages inside the sandbox.

```mermaid
flowchart TD
    W["write outputs file into sandbox cwd"] --> EX["run embedded extract_import_names script"]
    EX --> DEPS["produce dependency list from non-relative imports"]
    DEPS --> PY["Python - uv venv and uv pip install when uv exists, else pip install"]
    DEPS --> JS["JS - npm i when typescript is missing, then npm install each missing import"]
    PY --> SEP["echo evaluator separator"]
    JS --> SEP
    SEP --> EXEC["run outputs file or embedded checker"]
    EXEC --> RES["exit status or separator-delimited result becomes score and comment"]
```

Command chain shared by the sandboxed evaluators, with per-language installation strategies.

The two embedded discovery scripts differ by ecosystem and live as template strings in `code/e2b/sandbox/files.py` and `code/e2b/sandbox/files.ts` — changing them changes remote sandbox behavior:

- **Python** (`EXTRACT_IMPORT_NAMES`): parses `outputs.py` with `ast`, collects base package names from `ast.Import`/`ast.ImportFrom`, skipping relative imports and anything in `sys.stdlib_module_names`, and prints them one per line.
- **JS** (`EXTRACT_IMPORT_NAMES`): parses `outputs.ts` with the TypeScript compiler API, skips relative and `node:` specifiers, maps `node:x` to `x`, and keeps the scope prefix (`@org/pkg`) for scoped packages.

Installation then diverges. The Python command (`_create_e2b_execution_command` and the `E2B_COMMAND` in `e2b/pyright.py`) sets `PIP_DISABLE_PIP_VERSION_CHECK=1`, writes the import list to `openevals_requirements.txt`, and prefers `uv venv` + `uv pip install` when `uv` is on PATH, falling back to `pip install --upgrade-strategy only-if-needed`. The JS command writes a generated `package.json`, runs `npm i` if `node_modules/typescript` is absent, then pipes the import list through `xargs` to `npm install <pkg> --prefer-offline` for each package not already in `node_modules`.

### Execution evaluators

The execution evaluators (`create_e2b_execution_evaluator`, `createE2BExecutionEvaluator`) simply run the code: Python executes `outputs.py` via `python` (or the configured `execution_command`, prefixed with `uv run` when available), JS executes `outputs.ts` with `npx tsx` (hence the generated `package.json` also includes `tsx`). A clean exit returns `(True, None)` / `[true, ""]`; a failing command surfaces as `(False, str(CommandExitException))` in Python or `[false, e.result.stderr]` in JS (rethrown if no stderr is attached).

### Sandboxed type-checking

The sandboxed type-checkers cannot easily return values from the sandbox, so they embed a checker script in the command and delimit its JSON output with a separator constant:

- Python (`PYTHON_EVALUATOR_SEPARATOR = "---python-eval-start---"`): the command writes `run_pyright.py` from `PYTHON_EVALUATOR_FILE`, which runs `pyright --outputjson --level error` on `outputs.py` **inside the sandbox** and prints `(score, json.dumps(errors))`. The host splits `cmd.stdout` on the separator and `json.loads` the remainder; a missing separator means the setup failed and stdout becomes the failure comment. Note the in-sandbox parser keeps **all** `severity == "error"` diagnostics — no `reportMissingImports` filter — because dependencies were just installed.
- JS (`TYPESCRIPT_EVALUATOR_SEPARATOR = "---typescript-eval-start---"`): the command writes `check_typescript.js` from `TYPESCRIPT_EVALUATOR_FILE`, which builds a program over `outputs.ts` with `baseUrl: "."` and `paths: { "*": ["node_modules/*"] }` and prints the separator followed by `JSON.stringify([false, issues])` or `true`. Like its Python counterpart, it does **not** filter `Cannot find module`.

## Packaging surface

- **Python**: the top-level `openevals` package does not re-export code evaluators — import them from submodules (`openevals.code.llm`, `openevals.code.pyright`, `openevals.code.mypy`, `openevals.code.e2b.execution`, `openevals.code.e2b.pyright`). `e2b-code-interpreter` is an optional dependency extra (`pip install "openevals[e2b-code-interpreter]"`); `mypy` and `pyright` are dev-group tools expected on the host.
- **JS**: `createCodeLLMAsJudge` is exported from the root entrypoint, but the analyzers and sandboxed evaluators are only available from the subpath entrypoints `openevals/code/typescript` and `openevals/code/e2b`, both declared in `requiresOptionalDependency` in `langchain.config.js` (with `typescript` an optional peer dependency).

## Tests

- `python/tests/code/test_extraction.py` and `js/src/code/tests/extraction.test.ts` unit-test the markdown extractor against realistic prose-with-code outputs.
- `python/tests/code/test_code_typecheck*.py` and `test_code_llm_as_judge*.py` (pytest, marked `@pytest.mark.langsmith`) plus `js/src/code/tests/typescript.test.ts` and `llm.test.ts` (LangSmith vitest wrappers) exercise the local analyzers and judge against live models, including the `code_extraction_failed` metadata path.
- Sandboxed tests live in `python/tests/code/e2b/` and `js/src/code/e2b/tests/`, are skipped unless `E2B_API_KEY` is set, and create sandboxes from the `OpenEvalsPython` template (JS creates one in `beforeAll`).
