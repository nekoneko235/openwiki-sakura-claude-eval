---
type: workflow
title: "Workflow: Evaluating LLM-Generated Code"
description: End-to-end flow of the Python code evaluators, from LLM output text through code extraction, then either a local Pyright or mypy check or E2B sandbox execution (file write, import extraction, uv or pip install, run), to a pass/fail EvaluatorResult with error feedback.
tags: [code-evaluators, e2b, sandbox, pyright, mypy, code-extraction, workflow, python]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-22T07:28:42.307Z
sources:
  - id: openwiki-source-35431901a7364c52540cacf6
    resource: repo://python/openevals/code/base.py
  - id: openwiki-source-aa3811ee11363f49ff00d999
    resource: repo://python/openevals/code/e2b/execution.py
  - id: openwiki-source-97b282443c60a5976621cb23
    resource: repo://python/openevals/code/e2b/pyright.py
  - id: openwiki-source-3d458b2cd9f2c505cbb7e6a7
    resource: repo://python/openevals/code/e2b/sandbox/files.py
  - id: openwiki-source-a5acae1c67ee6497d2802a52
    resource: repo://python/openevals/code/mypy.py
  - id: openwiki-source-b10cc0869766ffe474969536
    resource: repo://python/openevals/code/pyright.py
  - id: openwiki-source-424ce989937a1f0807026789
    resource: repo://python/openevals/utils.py
  - id: openwiki-source-1cede1cb8dd252664a16b15c
    resource: repo://python/tests/code/e2b/test_execution.py
  - id: openwiki-source-41ea30290204ac734b99c1d5
    resource: repo://sandbox/e2b/python/e2b.Dockerfile
  - id: openwiki-source-11cf6152a72f93de8ac060db
    resource: repo://sandbox/e2b/python/e2b.toml
generated: { by: "openwiki/0.9.0", at: "2026-11-22T07:28:42.307Z" }
---

# Workflow: Evaluating LLM-Generated Code

This page follows one evaluation call from raw LLM output to a pass/fail `EvaluatorResult`. The Python code evaluators share one wrapper, `_create_base_code_evaluator` in `python/openevals/code/base.py`, and an async twin, `_create_async_base_code_evaluator`. Each concrete evaluator supplies a *scorer* that checks a code string. The wrapper handles extraction, and `_run_evaluator` handles result formatting and tracing.

For the design of the evaluator family see [Code Evaluators](../architecture/code-evaluators.md). For the sandbox layer see [E2B Sandbox Integration](../integrations/e2b-sandbox.md).

## Flow overview

```mermaid
flowchart TD
    A["evaluator(outputs=...)"] --> B["_run_evaluator wraps scorer in a traced run"]
    B --> C{"code extraction"}
    C -->|"custom code_extractor"| D["code string"]
    C -->|"none"| D
    C -->|"markdown_code_blocks"| E{"blocks found?"}
    C -->|"llm"| F{"ExtractCode or NoCode tool call"}
    E -->|"no"| X["False, code_extraction_failed metadata"]
    F -->|"NoCode"| X
    E -->|"yes"| D
    F -->|"ExtractCode"| D
    D --> G{"scorer"}
    G -->|"local"| H["temp .py file, run pyright or mypy, parse output"]
    G -->|"E2B"| I["write outputs.py into cwd in sandbox"]
    I --> J["one shell command: extract imports, install, then run"]
    J -->|"exit 0"| K["True, None"]
    J -->|"CommandExitException"| L["False, str of exception"]
    H --> M["score, comment tuple"]
    K --> M
    L --> M
    X --> M
    M --> N["EvaluatorResult with key, score, comment, metadata"]
```

Caption: the shared extract-then-score pipeline, with the local and E2B scorers as alternative branches.

## Stage 1: Configure the evaluator

All factories validate arguments up front, so mistakes fail at construction rather than during an evaluation:

- `code_extractor` and `code_extraction_strategy` are mutually exclusive. Passing both raises `ValueError`.
- `code_extraction_strategy="llm"` needs a `model` string or a `client`. A `model` string is turned into a chat model with `init_chat_model`.
- The concrete factories (`create_e2b_execution_evaluator`, the Pyright and mypy evaluators, and others) reject `model` or `client` unless the strategy is `"llm"`.

The E2B factories also require a caller-owned `sandbox` (`Sandbox` or `AsyncSandbox`). The evaluator never creates or closes it. Sandbox templates are described under [Sandbox image](#sandbox-image).

## Stage 2: Extract code from the LLM output

Inside the wrapper, `_score_wrapper` first normalizes `outputs` to a string with `_normalize_final_app_outputs_as_string`. It then picks one extraction path:

| Setting | Behaviour |
|---|---|
| `code_extractor` given | Called with the *raw* `outputs`. The async wrapper also awaits it if it returns an awaitable. |
| `"none"` (default) | The whole normalized output is treated as code. |
| `"markdown_code_blocks"` | A regex collects fenced blocks and joins them with newlines. Blocks tagged `bash`, `sh`, `shell`, `zsh`, `fish`, `console`, `terminal` or `json` are dropped. If nothing remains, extraction fails. |
| `"llm"` | The chat model is bound to two tools, `ExtractCode` and `NoCode`. A system prompt tells it to extract the code unmodified and omit install commands and shell commands. The run is named `extract_code`. |

For the LLM strategy, the first tool call decides the outcome. If it is `ExtractCode`, its `code` argument becomes the code string. Any other result is treated as no code. The prompt demands unmodified extraction because the result goes straight to the checker or sandbox, and "fixing" the code would hide real errors.

When extraction fails, the scorer is skipped. The wrapper returns `(False, None, {"code_extraction_failed": True})`. That means a score of `False` with no comment and a metadata flag, so a missing-code response is distinguishable from code that failed its check.

## Stage 3a: Local static checks

The local checkers do not run the code. Each writes the extracted string to a `tempfile.NamedTemporaryFile(suffix=".py")`, runs a CLI on it, parses stdout, and deletes the file in a `finally` block. The async variants use `asyncio.create_subprocess_exec`.

- **Pyright** (`openevals.code.pyright`, feedback key `pyright_succeeded`): runs `pyright --outputjson --level error`, plus any `pyright_cli_args`. It keeps diagnostics with severity `error` and **ignores `reportMissingImports`**, because the local environment may not have the generated code's dependencies. The comment is the JSON list of remaining diagnostics, with `file` removed. If stdout is not JSON, the result is `False` with "Failed to parse Pyright output".
- **mypy** (`openevals.code.mypy`, feedback key `mypy_succeeded`): default flags are `--no-incremental --disallow-untyped-calls --disallow-incomplete-defs --ignore-missing-imports`. Each output line shaped like `<path>.py:...` counts as an error. The temp path is replaced with `python_file.py` in the comment. Any such line fails the check.

The LLM-as-judge variant, `create_code_llm_as_judge` in `openevals/code/llm.py`, reuses the same extraction wrapper but scores with a judge prompt instead of a tool. It is not a pass/fail executor.

## Stage 3b: Sandboxed execution in E2B

`create_e2b_execution_evaluator` and its async twin (`python/openevals/code/e2b/execution.py`) run the code for real. The scorer works in these steps:

1. **Write the file.** `cwd = sandbox_project_directory or "openevals"`, and the code is written to `<cwd>/outputs.py` with `sandbox.files.write`. A custom project directory lets a pre-provisioned sandbox supply other files or dependencies.
2. **Build one command.** `_create_e2b_execution_command` joins these steps with `&&`, so the first failing step aborts the rest:
   1. `echo '<EXTRACT_IMPORT_NAMES>' > extract_import_names.py` writes a helper script, the constant from `sandbox/files.py`.
   2. `export PIP_DISABLE_PIP_VERSION_CHECK=1`.
   3. `python3 extract_import_names.py > openevals_requirements.txt`.
   4. If `uv` exists, run `uv venv --quiet && uv pip install -r openevals_requirements.txt --quiet`. Otherwise run `pip install -r ... --quiet --upgrade-strategy only-if-needed`.
   5. `echo '---python-eval-start---'`. This is `PYTHON_EVALUATOR_SEPARATOR`. The execution evaluator does not parse it. The Pyright evaluator uses it to separate install noise from its JSON result.
   6. `uv run <execution_command> outputs.py` if `uv` exists, otherwise `<execution_command> outputs.py`. `execution_command` defaults to `python`.
3. **Run it.** `sandbox.commands.run(cmd=..., cwd=cwd, envs=environment_variables)` runs the command. `environment_variables` is how callers inject secrets such as API keys for the generated program.
4. **Map the outcome.** A zero exit returns `(True, None)`. A `CommandExitException` returns `(False, str(e))`, so the exception text (exit status and captured output) becomes the comment for feeding back to a developer or agent. The scorer does not catch other exceptions, such as sandbox connectivity failures.

The run is traced as `e2b_execution_evaluator` and the feedback key is `execution_succeeded`.

### Import extraction

`EXTRACT_IMPORT_NAMES` is a small Python program that parses `outputs.py` with `ast`. It collects the top-level package name for each `import` and `from ... import`. It skips relative or path-like imports, standard-library modules (via `sys.stdlib_module_names`) and duplicates. Its limits matter when you debug failures:

- On a `SyntaxError` it returns an empty list. Nothing is installed, and the later run step reports the syntax error.
- Import names are written as requirement names without any mapping. A module whose import name differs from its PyPI package name will fail to install, and the evaluation fails with the pip or uv error.

A made-up import such as `tyjfieowjiofewjiooiing` fails at the install step, which is exactly what the first case in the tests expects.

### Pyright in the sandbox

`create_e2b_pyright_evaluator` (`python/openevals/code/e2b/pyright.py`) uses the same machinery. It also writes `PYTHON_EVALUATOR_FILE` as `run_pyright.py`, installs `pyright` through npm if it is missing, and runs the script after the separator. The script prints a JSON `[score, comment]` pair. The scorer takes the stdout after the separator and returns that pair. If the separator is missing, it returns `(False, stdout)`. Unlike the local Pyright check, the sandbox script does **not** filter `reportMissingImports`, because the dependencies were just installed. Its feedback key is `pyright_succeeded`.

## Stage 4: Turn the scorer result into an EvaluatorResult

`_run_evaluator` runs the scorer inside a `@traceable` run named after the evaluator. A scorer return of `(score, comment)` or `(score, comment, metadata)` becomes `EvaluatorResult(key=feedback_key, score=score, comment=comment, metadata=metadata)`. Any other tuple length raises `ValueError`. When running inside a LangSmith test case, the result is also logged as test feedback.

| Evaluator | Run name | Feedback key |
|---|---|---|
| E2B execution | `e2b_execution_evaluator` | `execution_succeeded` |
| E2B Pyright | `e2b_pyright_evaluator` | `pyright_succeeded` |
| Local Pyright | `pyright_evaluator` | `pyright_succeeded` |
| Local mypy | `mypy_evaluator` | `mypy_succeeded` |

## Sandbox image

The `OpenEvalsPython` template is defined in `sandbox/e2b/python/e2b.Dockerfile` and `e2b.toml`. It starts from `e2bdev/code-interpreter:latest`, adds `uv` with `pip install uv`, and adds `pyright` with `npm install -g pyright`. This pre-install is why the generated commands branch on `command -v uv` and `command -v pyright`. They use the fast path on this image and fall back to `pip` or an npm install on other images. Tests create the sandbox with `Sandbox("OpenEvalsPython")`.

## Tests

`python/tests/code/e2b/test_execution.py` is an integration test that skips unless `E2B_API_KEY` is set. It exercises three behaviours:

- A bad import fails.
- A LangGraph app with an invalid graph (a node but no edges) fails at runtime.
- A valid LangGraph app passes, which shows that third-party imports are installed on demand.

A fourth test passes `environment_variables={"ANTHROPIC_API_KEY": "foo"}` and checks that the generated unit test, which asserts the variable is set, passes. That confirms the variables reach the sandbox process.

## Extension points and cautions

- Provide a `code_extractor` for custom output shapes, for example structured agent output, instead of an extraction strategy.
- Change `execution_command` to run something other than `python`, such as `pytest`. It is interpolated into the shell command, so treat it as trusted configuration.
- The command embeds helper scripts inside single-quoted `echo` strings. Any edit to the files in `sandbox/files.py` must avoid single quotes.
- Because the generated code runs only in the E2B sandbox, local evaluators are limited to static analysis. Use the sandboxed evaluators when execution is needed.
