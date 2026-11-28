---
type: integration
title: E2B Sandbox Integration
description: How OpenEvals runs Python Pyright checks, TypeScript type checks and code execution inside E2B code-interpreter sandboxes, including the optional extra, the OpenEvalsPython template, env vars, and project-directory handling.
tags: [e2b, sandbox, code-evaluators, pyright, typescript, execution, integration]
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
  - id: openwiki-source-58b1ad961825e4a8716045da
    resource: repo://js/src/code/e2b/tests/typescript.test.ts
  - id: openwiki-source-f2963889d29594ab74b209c6
    resource: repo://js/src/code/e2b/typescript.ts
  - id: openwiki-source-aa3811ee11363f49ff00d999
    resource: repo://python/openevals/code/e2b/execution.py
  - id: openwiki-source-97b282443c60a5976621cb23
    resource: repo://python/openevals/code/e2b/pyright.py
  - id: openwiki-source-3d458b2cd9f2c505cbb7e6a7
    resource: repo://python/openevals/code/e2b/sandbox/files.py
  - id: openwiki-source-e8ccc4222c6775a30580b26e
    resource: repo://python/pyproject.toml
  - id: openwiki-source-18f88568abbfc5332724cfc8
    resource: repo://python/README.md
  - id: openwiki-source-529eb4efb19de33bf7ac4f0a
    resource: repo://python/tests/code/e2b/test_typecheck.py
  - id: openwiki-source-8ff5bc30cf5c61535759e059
    resource: repo://sandbox/e2b/package.json
  - id: openwiki-source-41ea30290204ac734b99c1d5
    resource: repo://sandbox/e2b/python/e2b.Dockerfile
  - id: openwiki-source-11cf6152a72f93de8ac060db
    resource: repo://sandbox/e2b/python/e2b.toml
generated: { by: "openwiki/0.9.0", at: "2026-11-22T07:28:42.307Z" }
---

# E2B Sandbox Integration

OpenEvals can run LLM-generated code in [E2B](https://e2b.dev) code-interpreter sandboxes instead of on the evaluator's own machine. The sandboxed evaluators write the generated code into a sandbox, install the third-party packages it imports, then either type-check or execute it. The result is the usual evaluator result: a boolean score plus a comment.

This page covers the E2B-specific layer. For shared code-extraction behaviour (`none`, `llm`, `markdown_code_blocks`) and the non-sandboxed evaluators, see [Code Evaluators](../architecture/code-evaluators.md). For end-to-end usage, see [Code Evaluation workflow](../workflows/code-evaluation.md).

## Evaluator inventory

| Language | Factory | Feedback key | What it does |
|---|---|---|---|
| Python | `create_e2b_pyright_evaluator` / `create_async_e2b_pyright_evaluator` (`openevals.code.e2b.pyright`) | `pyright_succeeded` | Installs imports, runs Pyright |
| Python | `create_e2b_execution_evaluator` / `create_async_e2b_execution_evaluator` (`openevals.code.e2b.execution`) | `execution_succeeded` | Installs imports, runs `outputs.py` |
| TypeScript | `createE2BTypeScriptEvaluator` (`openevals/code/e2b`) | `typescript_succeeded` | Installs imports, type-checks with the TypeScript compiler API |
| TypeScript | `createE2BExecutionEvaluator` (`openevals/code/e2b`) | `execution_succeeded` | Installs imports, runs `outputs.ts` with `tsx` |

Pyright is Python-only and the TypeScript type checker is TypeScript-only. Execution exists in both languages. Python has sync and async variants, taking `Sandbox` or `AsyncSandbox`. The JS functions are async and take a `Sandbox`.

Every factory requires a caller-supplied `sandbox`. The evaluator never creates or tears down the sandbox, so its lifecycle belongs to the caller. A sandbox can be reused across many evaluations.

## Installation and credentials

- **Python:** the E2B SDK is an optional extra, `pip install openevals["e2b-code-interpreter"]`. It maps to `e2b-code-interpreter>=1.1.1` in `python/pyproject.toml`.
- **JavaScript:** `@e2b/code-interpreter` is a dev dependency of the package, and the README tells users to install it themselves. The evaluators are exposed through the `openevals/code/e2b` subpath export, and `js/src/code/e2b/index.ts` re-exports both evaluators.
- **Credentials:** the E2B SDK reads `E2B_API_KEY` from the environment. The README tells users to set it, and the JS tests skip themselves when it is absent.

## Control flow

Each evaluator is a thin "scorer" handed to the shared base evaluator (`_create_base_code_evaluator`, `_create_async_base_code_evaluator`, `_createBaseCodeEvaluator`). The base handles code extraction and result formatting. The scorer then does the sandbox work:

```mermaid
flowchart TD
    A[Extracted code string] --> B[Write outputs.py / outputs.ts into cwd]
    B --> C[Run one &&-joined shell command in cwd]
    C --> D[Write helper scripts via echo]
    D --> E[Extract import names with ast / TypeScript AST]
    E --> F[Install packages]
    F --> G[Run Pyright / tsc check / execute]
    G --> H{Outcome}
    H -->|separator + JSON on stdout| I[Parse score, comment]
    H -->|command exits non-zero| J[score false, error text]
```

Key mechanics:

1. **Project directory.** `cwd = sandbox_project_directory or "openevals"` (Python) or `config.sandboxProjectDirectory ?? "openevals"` (JS). Code goes to `<cwd>/outputs.py` or `<cwd>/outputs.ts`, and the command runs with that `cwd`. The default is relative to the sandbox user's home, which is `/home/user/openevals` in the README's example tracebacks. A custom `sandbox_project_directory` lets you pre-provision a sandbox with dependencies or other files that the generated code can use.
2. **One composed command.** The shell steps are joined with `&&`, so any failing step aborts the rest. Helper scripts are written into the cwd with `echo '...' > file`, using the string constants in `sandbox/files.py` and `sandbox/files.ts`.
3. **Import discovery.** A helper parses the generated code and prints third-party package names.
   - Python (`EXTRACT_IMPORT_NAMES`) walks the `ast`, skips relative imports and anything in `sys.stdlib_module_names`, and keeps only the top-level package. A `SyntaxError` yields no requirements.
   - TypeScript walks top-level `import` declarations with the TypeScript API, skips `.`/`/` paths, strips a `node:` prefix, and keeps scoped packages as `@scope/name`.
4. **Installation.**
   - Python writes the names to `openevals_requirements.txt`. If `uv` is on the PATH it runs `uv venv` then `uv pip install`. Otherwise it falls back to `pip install ... --upgrade-strategy only-if-needed`. It sets `PIP_DISABLE_PIP_VERSION_CHECK=1`.
   - TypeScript writes a `package.json` that depends on `typescript` (the execution evaluator also adds `tsx`), and runs `npm i` only if `node_modules/typescript` is missing. It then installs each imported package that is not already in `node_modules`, with `--prefer-offline`. Both `package.json` files pin `latest` versions and set `"type": "module"`.
5. **Result channel.** For the type-check evaluators, the final step prints a separator marker (`---python-eval-start---` or `---typescript-eval-start---`) followed by a JSON `[score, comment]` pair. The scorer splits stdout on the separator and parses what follows. The separator keeps install output from polluting the parsed result. If the marker is missing, the scorer returns `False` with the raw stdout as the comment.

### Per-evaluator details

- **Pyright (Python).** The command installs `pyright` globally with `npm i -g pyright` only if it is not already on the PATH. The generated script `run_pyright.py` runs `pyright --outputjson --level error outputs.py`. It keeps only diagnostics with severity `error`, deletes each diagnostic's `file` field, and scores true when none remain. The comment is the JSON-serialised error list. Unparseable Pyright output yields `False` and a "Failed to parse Pyright output" message.
- **TypeScript check.** `check_typescript.js` builds a `ts.createProgram` for `./outputs.ts` with `NodeNext` module and resolution, `ES2021` target, `alwaysStrict`, `skipLibCheck`, and `paths` mapping `*` to `node_modules/*`. It collects pre-emit diagnostics and formats them as `(line,col): message`. Because the installed packages are resolvable, errors in how generated code uses dependency types are surfaced, such as calling `StateGraph.invoke` on the class.
- **Execution (Python).** Runs `python outputs.py`, or `uv run python outputs.py` when `uv` exists. The command prefix is configurable through `execution_command` (default `"python"`). The scorer returns `(True, None)` on success. A `CommandExitException` becomes `(False, str(e))`, so the comment holds the exit code and the traceback.
- **Execution (TypeScript).** Runs `npx tsx outputs.ts`. Success returns `[true, ""]`. If the thrown error carries `result.stderr`, the scorer returns `[false, stderr]`. Other errors are re-thrown. The execution command also echoes the TypeScript separator, but the scorer does not use it.

## Environment variables and security

Only the **execution** evaluators accept `environment_variables` (Python) or `environmentVariables` (JS). They are passed as `envs` to the sandbox command run, so the generated code can read them. The Pyright and TypeScript type-check evaluators expose no such parameter.

The README warns to be cautious with these variables because the code an LLM produces cannot be predicted. Treat anything passed here as readable by untrusted code. Execution evaluators run that code and install whatever packages it imports, so sandbox isolation is the safety boundary. Running the same evaluators locally would not provide it.

Install-time exposure is also worth knowing: package names come from model output, so a sandbox can install arbitrary packages from the public registries. Keep secrets out of the sandbox unless the execution evaluator needs them.

## Configuration validation

All factories reject `model` or `client` unless `code_extraction_strategy` is `"llm"`. Python raises `ValueError` and JS throws `Error`. The shared JS base additionally rejects passing both `codeExtractor` and a non-`none` strategy. `codeExtractor` is the JS name for the custom extractor.

## The `OpenEvalsPython` template

The evaluators work with any E2B sandbox, since they install `pyright` or `uv` themselves if missing. A prebuilt template removes that install cost per run. It lives under `sandbox/e2b/`:

- `python/e2b.Dockerfile` starts from `e2bdev/code-interpreter:latest` (a comment in the file says to use this base image), then runs `pip install uv` and `npm install -g pyright`.
- `python/e2b.toml` defines the template: `template_name = "OpenEvalsPython"`, `template_id = "v71x59lhtunu3h64sook"`, `dockerfile = "e2b.Dockerfile"`, and `start_cmd = "/root/.jupyter/start-up.sh"`. Its comments show using the template name with the Python and JS SDKs, for example `Sandbox("OpenEvalsPython")`. The file also records the owning E2B `team_id`.
- `package.json` (`openevals-e2b-sandbox-templates`, yarn 3.5.1) only depends on `@e2b/cli`. It exists to build and publish templates, and `.gitignore` excludes `node_modules` and `.yarn/`.

The Python README and tests use this template, for example `Sandbox("OpenEvalsPython")` in `python/tests/code/e2b/test_typecheck.py`. The JS tests use a default `Sandbox.create()`, so the JS path relies on the `npm` installs described above. There is no JS-specific template in the repository.

## Failure semantics

- A failing step in the `&&` chain, such as a failed `pip install` or `npm install`, aborts before the check or execution runs. In Python this surfaces as `CommandExitException`, which becomes a `False` score with the exception text as the comment. An install failure is therefore indistinguishable from a code failure except through the comment.
- In JS, errors without `result.stderr` (for example sandbox or network failures) propagate as exceptions rather than becoming a failed score. Python only catches `CommandExitException`, so other SDK errors also propagate.
- Code extraction failures come from the base evaluator (`Code extraction failed`, with `code_extraction_failed: true` metadata) and never reach the sandbox.

## Testing

Tests are integration tests that need a real sandbox. JS tests (`js/src/code/e2b/tests/execution.test.ts`, `typescript.test.ts`) run through `langsmith/vitest`, return early without `E2B_API_KEY`, and assert expected scores for snippets. These include valid and invalid LangGraph apps and `lodash` imports. Python tests are in `python/tests/code/e2b/`: `test_typecheck.py`, `test_typecheck_async.py`, `test_execution.py`, and `test_execution_async.py`.

## Extension points

- Provide a custom sandbox or template with preinstalled dependencies, and point `sandbox_project_directory` at it.
- Set `execution_command` (Python execution) to use something other than plain `python`, for example a different interpreter. The value is placed before `outputs.py`.
- Add new sandboxed checks by writing a scorer that uses the same pattern (write the file, run one composed command, parse a separator-delimited JSON result) and passing it to the base evaluator factory.
