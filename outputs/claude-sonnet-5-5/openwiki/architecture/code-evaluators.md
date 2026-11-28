---
type: architecture
title: Code Evaluators (Extraction, Type Checking, Sandbox Execution)
description: How openevals evaluates generated code. It covers the shared base evaluator and its code extraction strategies, the code LLM-as-judge, local Pyright, mypy and TypeScript checks, and E2B sandbox execution and type checking with dependency install scripts.
tags: [code-evaluation, code-extraction, pyright, mypy, typescript, e2b, sandbox, llm-as-judge]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-22T07:28:42.307Z
sources:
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
  - id: openwiki-source-a9da3120364ee1f965f46db2
    resource: repo://js/src/code/llm.ts
  - id: openwiki-source-2b6420ce2922dfc65286f835
    resource: repo://js/src/code/typescript.ts
  - id: openwiki-source-8a4143a896e706577ebd6c38
    resource: repo://python/openevals/code/__init__.py
  - id: openwiki-source-35431901a7364c52540cacf6
    resource: repo://python/openevals/code/base.py
  - id: openwiki-source-19cbf8bf48d5c78c6df18579
    resource: repo://python/openevals/code/e2b/__init__.py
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
  - id: openwiki-source-424ce989937a1f0807026789
    resource: repo://python/openevals/utils.py
  - id: openwiki-source-e8ccc4222c6775a30580b26e
    resource: repo://python/pyproject.toml
  - id: openwiki-source-1cede1cb8dd252664a16b15c
    resource: repo://python/tests/code/e2b/test_execution.py
  - id: openwiki-source-25e1c518263d1a213b885d85
    resource: repo://python/tests/code/test_code_typecheck.py
generated: { by: "openwiki/0.9.0", at: "2026-11-22T07:28:42.307Z" }
---

# Code Evaluators (Extraction, Type Checking, Sandbox Execution)

The code evaluators score model output that contains source code. Every one of them is a thin scorer wrapped by one shared base evaluator. The base evaluator turns arbitrary app output into a code string. The scorer then judges that string. The scorer can be an LLM judge, a local type checker, or a run inside an [E2B](../integrations/e2b-sandbox.md) sandbox.

The evaluators exist in both the Python package (`python/openevals/code/`) and the JS package (`js/src/code/`). The two implementations share the same design but differ in which evaluators they provide (see [Python vs JS surface](#python-vs-js-surface)). For task-oriented usage see [Code Evaluation workflow](../workflows/code-evaluation.md). For the judge machinery that the code judge reuses see [LLM-as-Judge](./llm-as-judge.md).

## Architecture at a glance

```mermaid
flowchart TD
    A["app outputs: str or dict"] --> B["base code evaluator wrapper"]
    B --> C{"code_extractor given?"}
    C -->|yes| D["custom extractor returns code"]
    C -->|no| E["normalize outputs to string"]
    E --> F{"code_extraction_strategy"}
    F -->|none| G["use string as code"]
    F -->|markdown_code_blocks| H["regex block extraction"]
    F -->|llm| I["LLM with ExtractCode and NoCode tools"]
    H -->|no blocks| X["score false, code_extraction_failed"]
    I -->|NoCode| X
    D --> S["scorer"]
    G --> S
    H --> S
    I --> S
    S --> R["traced evaluator result with feedback key"]
    X --> R
```

Caption: the base wrapper resolves code through exactly one extraction path, short-circuits to a failing score when extraction finds nothing, and otherwise hands the code to the evaluator-specific scorer.

## Shared base evaluator

The base evaluator is `_create_base_code_evaluator` and `_create_async_base_code_evaluator` in `python/openevals/code/base.py`. The JS counterpart is `_createBaseCodeEvaluator` in `js/src/code/base.ts`. Each concrete evaluator passes a `scorer`, a `run_name` and a `feedback_key`. The base evaluator returns a callable that runs the scorer inside the package's tracing helper (`_run_evaluator` or `_arun_evaluator`). The feedback key then labels the result.

### Construction-time validation

- `code_extractor` and `code_extraction_strategy` are mutually exclusive. Passing a custom extractor together with any strategy other than `"none"` raises `ValueError`. JS raises the same error in `_createBaseCodeEvaluator`, but it compares against the literal `"none"` with no default. As written, an extractor passed with the strategy omitted trips the check in JS, so JS callers should pass `codeExtractionStrategy: "none"` explicitly alongside `codeExtractor`.
- With strategy `"llm"` you must supply `model` or `client`. Otherwise construction raises. Python builds the chat model with `init_chat_model(model)` immediately. JS defers `initChatModel(model)` to the first call.
- `model` and `client` are only valid with `code_extraction_strategy="llm"`. Each public type-check and execution factory enforces this with its own guard and raises `ValueError` (Python) or `Error` (JS) otherwise. These factories are the local `create_pyright_evaluator` and `create_mypy_evaluator`, the E2B execution and Pyright factories, `createTypeScriptEvaluator`, and the E2B execution and TypeScript factories. The base evaluator does not enforce it. The code LLM judge also does not enforce it, because there `model` and `judge`/`client` also configure the judge itself (see below).

### Extraction strategies

| Strategy | Behavior |
| --- | --- |
| `none` (default) | Use the normalized output string unchanged. |
| `markdown_code_blocks` | Regex-extract fenced blocks, join them with newlines, and skip blocks tagged `bash`, `sh`, `shell`, `zsh`, `fish`, `console`, `terminal` or `json`. If there are no usable blocks the result is a failure. |
| `llm` | Bind two tools, `ExtractCode` (with a `code` field) and `NoCode`, to the chat model and invoke it with a system prompt (`LLM_EXTRACTION_SYSTEM_PROMPT`). The prompt tells the model to extract code without modification and to omit install and shell commands. If the first tool call is `ExtractCode`, its `code` is used. Anything else is a failure. |
| custom `code_extractor` | A callable receives the raw (un-normalized) outputs and returns the code. The async Python path also accepts a coroutine and awaits it. |

Before any built-in strategy runs, outputs are normalized to a string. In Python this is `_normalize_final_app_outputs_as_string`. A string passes through, a dict with `content` uses that message content, and a dict with a `messages` list uses the final message. Anything else raises `ValueError`. The JS equivalent is `_normalizeOutputsAsString`.

The markdown regex matches only fences that start and end on their own lines, so inline triple backticks do not count. JS tests in `js/src/code/tests/extraction.test.ts` and Python tests in `python/tests/code/test_extraction.py` check that bash install blocks are dropped and that Python blocks are concatenated.

### Failure semantics

When the `markdown_code_blocks` or `llm` strategy finds no code, the scorer is never called. The evaluator returns a falsy score with metadata `{"code_extraction_failed": True}`. Python returns `(False, None, {...})` and JS returns `[false, "Code extraction failed", {...}]`. A "no code" answer is therefore a failed evaluation, not an exception. Python tests assert this for the Pyright LLM-extraction path (`test_pyright_extraction_llm_no_code`).

The JS `llm` path additionally throws if the chat model has no `bindTools`.

### Result contract

Scorers return a boolean, optionally with a comment and a metadata dict. The shared tuple shape is `(score, reasoning, metadata)`. In Python the evaluator is invoked with keyword arguments `inputs`, `outputs` and `reference_outputs`. In JS, `inputs` defaults to `""`.

## Code LLM-as-judge

`create_code_llm_as_judge` and `create_async_code_llm_as_judge` (Python, `python/openevals/code/llm.py`) and `createCodeLLMAsJudge` (JS, `js/src/code/llm.ts`) compose two pieces:

1. The ordinary judge scorer from the main LLM-as-judge module (`_create_llm_as_judge_scorer`, or `_createLLMAsJudgeScorer` in JS). It takes `prompt`, `system`, `continuous`, `choices`, `use_reasoning` and `few_shot_examples`. See [LLM-as-Judge](./llm-as-judge.md).
2. The base code evaluator, configured with `run_name="code_llm_as_judge"` and the default `feedback_key="code_correctness"`.

The same `model` and `judge` (Python) or `client` (JS) object is handed to both the judge scorer and the base evaluator. If the strategy is `"llm"`, the same model that judges also extracts code. The module also re-exports `CODE_CORRECTNESS_PROMPT` and `CODE_CORRECTNESS_PROMPT_WITH_REFERENCE_OUTPUTS` from `openevals.prompts`. The Python signature accepts a `Runnable` or callable prompt. The JS config narrows `prompt` to a string.

`llm.py` is also the import point from which the local `pyright.py` and `mypy.py` modules take the base-evaluator factories. The E2B modules import them from `base.py` directly.

## Local type checking

Local checkers run on the evaluating machine and need the tool installed there. These evaluators do not use a sandbox, so only run them on code you are willing to analyze locally. Type checkers analyze code without running it.

### Pyright (Python)

`create_pyright_evaluator` and `create_async_pyright_evaluator` live in `python/openevals/code/pyright.py`. They use feedback key `pyright_succeeded` and run names `pyright_evaluator` (sync) and `pyright_check` (async).

1. Write the code to a `NamedTemporaryFile(suffix=".py")` and delete it in a `finally` block.
2. Run `pyright --outputjson --level error <extra pyright_cli_args> <file>`. The sync path uses `subprocess.run` and the async path uses `asyncio.create_subprocess_exec`.
3. Parse the JSON from stdout. Keep `generalDiagnostics` entries whose severity is `error` and whose rule is not `reportMissingImports`. Drop each entry's `file` key.
4. The score is true when no diagnostics remain. The comment is `json.dumps(errors)`. Unparseable output returns `(False, "Failed to parse Pyright output: ...")`.

Ignoring `reportMissingImports` is deliberate. The evaluator checks a snippet in isolation without the dependencies the snippet imports, so unresolved imports are not counted as failures.

### mypy (Python)

`create_mypy_evaluator` and `create_async_mypy_evaluator` live in `python/openevals/code/mypy.py`. They use feedback key `mypy_succeeded` and run names `mypy_evaluator` (sync) and `mypy_check` (async). The default `mypy_cli_args` are `--no-incremental`, `--disallow-untyped-calls`, `--disallow-incomplete-defs` and `--ignore-missing-imports`. Passing `mypy_cli_args` replaces the defaults entirely.

mypy has no JSON output here, so `_parse_mypy_output` reads stdout line by line. A line counts as an error if, once split on `:`, it has more than two components and the first ends in `.py`. The temp path is replaced with `python_file.py` in the reported message. The score is true when there are no such lines.

### TypeScript (JS)

`createTypeScriptEvaluator` in `js/src/code/typescript.ts` has run name `typescript_evaluator` and feedback key `typescript_succeeded`. It writes the code to `os.tmpdir()/temp-<uuid>.ts` and builds a `ts.createProgram` with NodeNext module settings, target ES2021, `alwaysStrict` and `skipLibCheck`. It then calls `getPreEmitDiagnostics`. Diagnostics whose flattened message includes `Cannot find module` are filtered out, which is the TypeScript analogue of Pyright ignoring missing imports.

A clean run returns `true`. Otherwise the result is `[false, "(line,col): message\n..."]`. Any thrown error is caught and returned as `[false, e.message]`. The temp file is not deleted. The `typescript` package is an optional peer dependency, and the evaluator is exposed through the `code/typescript` subpath export.

## E2B sandbox evaluators

The E2B evaluators run generated code remotely, so untrusted code never runs in the host process. The caller passes in an already created `Sandbox` (Python `Sandbox` or `AsyncSandbox` from `e2b_code_interpreter`, JS `Sandbox` from `@e2b/code-interpreter`). The evaluator does not create or close it. See [E2B Sandbox integration](../integrations/e2b-sandbox.md) for setup.

E2B is an optional extra. `python/openevals/code/__init__.py` is empty, and so is `python/openevals/code/e2b/__init__.py`. Nothing is re-exported, so import from the specific submodules (`openevals.code.llm`, `openevals.code.pyright`, `openevals.code.mypy`, `openevals.code.e2b.execution`, `openevals.code.e2b.pyright`). The E2B modules import `e2b_code_interpreter` at module top. Without the `e2b-code-interpreter` extra (`pip install "openevals[e2b-code-interpreter]"`), importing them fails. On the JS side `@e2b/code-interpreter` is a dev dependency, and the evaluators ship under the `openevals/code/e2b` subpath (`js/src/code/e2b/index.ts` re-exports `execution` and `typescript`).

### Common flow

```mermaid
sequenceDiagram
    participant Eval as Code evaluator
    participant SB as E2B sandbox
    Eval->>SB: files.write cwd/outputs.py or outputs.ts
    Eval->>SB: commands.run chained install and run command
    SB->>SB: extract import names from the file
    SB->>SB: install third-party packages
    SB->>SB: print separator then run or type-check
    SB-->>Eval: stdout after separator, or CommandExitException
    Eval-->>Eval: map result to score and comment
```

Caption: each E2B evaluator writes the code into the sandbox project directory, runs a single `&&`-chained shell command that installs imports and then runs a check, and converts the outcome into a score.

All E2B evaluators:

- Write the code to `<sandbox_project_directory>/outputs.py` (Python) or `outputs.ts` (JS). The directory defaults to `openevals`. A custom directory lets you pre-seed project files, and the command runs with that directory as `cwd`.
- Run one shell command built by joining steps with `&&`, so the first failing step aborts the rest.
- Share the dependency step. A small script is `echo`ed into the sandbox that statically parses `outputs.*` for third-party imports (`EXTRACT_IMPORT_NAMES`). It skips relative and absolute paths. The Python version also skips standard-library modules and returns nothing on a `SyntaxError`. The JS version handles scoped packages and strips `node:`. The output is installed before the check.
- Print a separator marker (`---python-eval-start---` or `---typescript-eval-start---`) before the real work. The marker lets the host split install noise from the result.

### Execution evaluators

`create_e2b_execution_evaluator` and its async twin (`python/openevals/code/e2b/execution.py`), and `createE2BExecutionEvaluator` (`js/src/code/e2b/execution.ts`), have run name `e2b_execution_evaluator` and feedback key `execution_succeeded`. Success means the command exited with status 0.

Python install and run steps:

1. Write `extract_import_names.py` and run it to produce `openevals_requirements.txt`.
2. Set `PIP_DISABLE_PIP_VERSION_CHECK=1`. If `uv` is present, run `uv venv` and `uv pip install -r`. Otherwise run `pip install -r ... --upgrade-strategy only-if-needed`.
3. Echo the separator.
4. Run `<execution_command> outputs.py`, through `uv run` when `uv` exists. `execution_command` defaults to `python`.

`environment_variables` are passed as `envs` to the command. The result is `(True, None)` on success. A `CommandExitException` becomes `(False, str(e))`. Other exceptions propagate.

JS install and run steps:

1. Write `package.json`, which depends on `typescript` and `tsx` (both `latest`, `"type": "module"`).
2. Run `npm i` if `node_modules/typescript` is missing.
3. Pipe the extracted import names through `xargs` into `npm install <pkg> --prefer-offline` for any package not yet in `node_modules`.
4. Echo the separator, then `npx tsx outputs.ts`.

The JS execution evaluator also forwards `environmentVariables` as `envs`. Success returns `[true, ""]`. On failure, if the error carries `result.stderr` as a string, that stderr becomes the comment. Otherwise the error is rethrown. It runs the program with `tsx`, which strips types without checking them, so it checks that the code runs and not that it type-checks.

### E2B type checking

**Python Pyright** (`python/openevals/code/e2b/pyright.py`, run name `e2b_pyright_evaluator`, feedback key `pyright_succeeded`) writes `extract_import_names.py` and `run_pyright.py` into the sandbox. It installs the extracted imports (via `uv` or `pip`), installs Pyright with `npm i -g pyright` if it is missing, echoes the separator, and then runs `run_pyright.py`. That script runs `pyright --outputjson --level error outputs.py` and prints `json.dumps((score, errors_json))`. The host takes the text after the separator and `json.loads` it into `(score, comment)`. If the separator never appears it returns `(False, stdout)`. A `CommandExitException` returns `(False, str(e))`.

Unlike the local evaluator, the sandboxed Pyright script does not filter `reportMissingImports`. Dependencies are installed first, so unresolved imports are reported as real errors. Its command is a module-level constant, so it takes no `execution_command` or environment variables.

**JS TypeScript** (`js/src/code/e2b/typescript.ts`, run name `e2b_typescript_evaluator`, feedback key `typescript_succeeded`) writes `package.json` (with `typescript` only), `check_typescript.js` and `extract_import_names.js`. It installs the imports with `npm` and runs `node check_typescript.js`. That script prints the separator and then either `true` or a JSON `[false, issues]` array. It builds the `ts.createProgram` with `baseUrl: "."` and `paths: {"*": ["node_modules/*"]}` so the installed packages resolve. The host `JSON.parse`s the text after the separator. If there is no separator it returns `[false, stdout]`. If the error carries stderr it returns `[false, stderr]`, and otherwise it rethrows.

Unlike the local TypeScript evaluator, the sandboxed checker does not filter `Cannot find module`, because the dependencies were installed. The sandbox checker does not currently take environment variables.

## Python vs JS surface

| Capability | Python | JS |
| --- | --- | --- |
| Code LLM judge | `create_code_llm_as_judge`, `create_async_code_llm_as_judge` | `createCodeLLMAsJudge` |
| Local type check | Pyright and mypy, sync and async | TypeScript (`createTypeScriptEvaluator`) |
| E2B execution | `create_e2b_execution_evaluator` (sync and async) | `createE2BExecutionEvaluator` |
| E2B type check | Pyright, `create_e2b_pyright_evaluator` (sync and async) | `createE2BTypeScriptEvaluator` |

Python has no TypeScript checker and JS has no Pyright or mypy checker. Each language checks its own code. The Python E2B evaluators take `Sandbox` or `AsyncSandbox`, matching the sync or async variant, while the JS evaluators are all async.

## Extension points and safe changes

- To add a new code check, write a scorer taking `outputs: str` and returning `bool` or `(bool, comment, metadata)`, and wrap it with the base factory. This gives you extraction, tracing and the failure contract for free. Add the same model/client guard that the other factories use if you expose `model` or `client`.
- To handle custom output shapes, pass a `code_extractor` (and in JS, `codeExtractionStrategy: "none"` explicitly). Do not combine it with a strategy.
- Changes to `EXTRACT_IMPORT_NAMES` or the sandbox scripts are embedded in shell with single-quoted `echo '...'`, so the scripts cannot contain unescaped single quotes. The JS TypeScript script uses `"\\n"` escapes for that reason.
- The separator strings are a protocol between the sandbox script and the host parser. Change both together.
- The Python and JS base modules duplicate the extraction prompts and the markdown regex. Keep the excluded-language list and the tool schemas in sync when you change either side.

## Tests

- Python local checks: `python/tests/code/test_code_typecheck.py` and its async twin run Pyright and mypy over code samples with the `none` and `markdown_code_blocks` strategies. They also cover LLM extraction with and without code. `test_code_llm_as_judge*.py` covers the judge with default and `llm` extraction.
- Python E2B: `python/tests/code/e2b/test_execution*.py` and `test_typecheck*.py` need a live E2B sandbox. They cover pass and fail cases and custom environment variables.
- JS: `js/src/code/tests/` covers markdown extraction, the code judge and local TypeScript checking. `js/src/code/e2b/tests/` runs E2B execution and TypeScript checks. The E2B tests return early when `E2B_API_KEY` is unset. For the wider test setup see [Test Strategy](../testing/test-strategy.md).
