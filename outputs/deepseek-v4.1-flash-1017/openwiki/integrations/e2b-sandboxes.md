---
type: "Integration Guide"
title: "E2B Sandbox Integration: Templates, Command Recipes, and Auto-Installed Dependencies"
description: "How OpenEvals runs sandboxed type checks and code execution through E2B: the OpenEvalsPython template, the generated in-sandbox helper scripts, the exact shell pipelines per language, the separator-based parsing contract, and the caller's obligations."
tags: ["e2b", "sandbox", "code-evaluation", "python", "typescript", "dependencies", "pyright"]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-22T06:35:55.214Z
sources:
  - id: openwiki-source-79b37831c9c81206da1d88ec
    resource: repo://.github/dependabot.yml
  - id: openwiki-source-9069a5dd5fbb579fbd5470ce
    resource: repo://.github/workflows/integration_tests.yml
  - id: openwiki-source-e3bc66e65fbfbbea4eb3b049
    resource: repo://js/package.json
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
  - id: openwiki-source-1cede1cb8dd252664a16b15c
    resource: repo://python/tests/code/e2b/test_execution.py
  - id: openwiki-source-5316d978699a1a0a633b4e86
    resource: repo://python/tests/code/e2b/test_typecheck_async.py
  - id: openwiki-source-529eb4efb19de33bf7ac4f0a
    resource: repo://python/tests/code/e2b/test_typecheck.py
  - id: openwiki-source-23775c3de52f3ab95a13cb8b
    resource: repo://README.md
  - id: openwiki-source-8ff5bc30cf5c61535759e059
    resource: repo://sandbox/e2b/package.json
  - id: openwiki-source-41ea30290204ac734b99c1d5
    resource: repo://sandbox/e2b/python/e2b.Dockerfile
  - id: openwiki-source-11cf6152a72f93de8ac060db
    resource: repo://sandbox/e2b/python/e2b.toml
generated: { by: "openwiki/0.9.0", at: "2026-11-22T06:35:55.214Z" }
---

# E2B Sandbox Integration: Templates, Command Recipes, and Auto-Installed Dependencies

OpenEvals' local code evaluators (`pyright`, `mypy`, `typescript`) are fast and dependency-free, but they pay for that by ignoring unresolved imports. The E2B-backed evaluators solve the opposite problem: they actually install whatever the generated code imports, inside a disposable VM, and then either type-check it or run it. They are the only place in OpenEvals where arbitrary generated code and arbitrary generated dependencies are executed.

Three evaluator families use this path:

| Evaluator | Python | TypeScript | Feedback key |
| --- | --- | --- | --- |
| Type check | `create_e2b_pyright_evaluator`, `create_async_e2b_pyright_evaluator` | `createE2BTypeScriptEvaluator` | `pyright_succeeded` / `typescript_succeeded` |
| Execute | `create_e2b_execution_evaluator`, `create_async_e2b_execution_evaluator` | `createE2BExecutionEvaluator` | `execution_succeeded` |

All of them are thin scorers over the shared code base evaluator, so `codeExtractionStrategy` / `code_extraction_strategy`, `codeExtractor` / `code_extractor`, `model`, and `client` behave exactly as documented in [Code Evaluation](../architecture/code-evaluation.md). Everything specific to the sandbox — the template, the command pipelines, and the output parsing — is what this page covers.

## The sandbox instance is the caller's responsibility

None of these factories create a sandbox. Each takes an already-created E2B sandbox in a required `sandbox` parameter (`Sandbox` / `AsyncSandbox` from `e2b_code_interpreter` in Python, `Sandbox` from `@e2b/code-interpreter` in JS). Two consequences follow directly:

- **Lifecycle is the caller's.** Sandboxes are expensive, so the tests create one per fixture and reuse it across parametrized cases — module-scoped in `python/tests/code/e2b/test_typecheck.py`, function-scoped in `python/tests/code/e2b/test_execution.py`, and a `beforeAll` sandbox in `js/src/code/e2b/tests/typescript.test.ts`. Because a sandbox persists across invocations, whatever one case installs is visible to the next.
- **The image is the caller's.** The evaluators will work with a stock sandbox, but the published `OpenEvalsPython` template preinstalls `pyright` and `uv` so that the pipelines skip their slow install steps. The README states this directly and every Python example constructs `Sandbox("OpenEvalsPython")`.

Setup requirements differ by language. Python exposes `e2b-code-interpreter` as an optional extra (`pip install openevals["e2b-code-interpreter"]`). JS lists `@e2b/code-interpreter` only under `devDependencies` in `js/package.json` while the README instructs users to install it themselves as a peer dependency — so the dependency is *not* auto-installed for consumers, and importing `openevals/code/e2b` without it fails at module load. Both need `E2B_API_KEY` in the environment — that is the E2B SDK's own convention, and it is what the test suites gate on.

## The template definition

`/sandbox/e2b` is a tiny, standalone yarn project whose only purpose is to build and publish the sandbox template. Its `package.json` pins `@e2b/cli` (`^2.23.0`) and nothing else; Dependabot watches that directory as its own npm ecosystem, separately from `/js`. It carries its own version (`0.0.9`), unrelated to the versions of the published `openevals` packages.

The template itself lives in `sandbox/e2b/python/`:

```dockerfile
# Make sure to use this base image
FROM e2bdev/code-interpreter:latest

RUN pip install uv

RUN npm install -g pyright
```

The base image must be `e2bdev/code-interpreter` — that is what makes the sandbox a *code-interpreter* sandbox with the `files.write` and `commands.run` APIs the evaluators use. The two additions are exactly the tools the Python pipelines look for and skip installing at runtime.

`sandbox/e2b/python/e2b.toml` binds the image to a team and a template identity:

```toml
team_id = "05b2f714-5d50-49d2-ac5d-12f657292011"
start_cmd = "/root/.jupyter/start-up.sh"
dockerfile = "e2b.Dockerfile"
template_name = "OpenEvalsPython"
template_id = "v71x59lhtunu3h64sook"
```

Either the name or the id can be passed to `Sandbox(...)`; the file's own comments show the four supported construction forms (`Sandbox`, `AsyncSandbox.create`, and the JS `Sandbox.create`). `start_cmd` is inherited from the code-interpreter base image and is not something the evaluators touch.

## The caller-side contract inside the sandbox

Ignoring extraction, each scorer does the same three things, and each of them can fail:

1. **Write the code** with `sandbox.files.write(`${cwd}/outputs.ts`, ...)` or `sandbox.files.write(f"{cwd}/outputs.py", ...)`. The filename is fixed — all generated files (`extract_import_names.*`, the checker driver, the requirement list) reference `outputs.*` by relative path, so a rename would require changing the generated sources too.
2. **Run one `&&`-joined shell pipeline** with `cwd` set to the project directory.
3. **Interpret the result**, either by parsing stdout around a separator (type checkers) or by treating a non-zero exit as failure (executor).

`cwd` is the *project directory*: `config.sandboxProjectDirectory ?? "openevals"` in JS, `sandbox_project_directory or "openevals"` in Python. It is a plain string passed to `commands.run`, and nothing in the evaluator creates it — the sandbox must already have that directory, or the write fails before the pipeline ever starts. The README frames the parameter as the way to point at a folder where you have pre-staged files or pre-installed dependencies; the implicit corollary is that a nonexistent directory is a hard error, not an auto-mkdir.

Environment variables are forwarded per invocation, not per sandbox: Python's `environment_variables` and JS' `environmentVariables` are passed as the `envs` option of `commands.run`, so generated code (and only generated code) sees them, and only for that command. The only evaluator family that exposes this knob is the executor — the type-check factories do not accept it in either language. `python/tests/code/e2b/test_execution.py` exercises it by passing `{"ANTHROPIC_API_KEY": "foo"}` to a snippet that asserts `ANTHROPIC_API_KEY in os.environ`. The README's warning belongs here as well: since the LLM controls the code, it can exfiltrate anything in that dict.

Python adds one more knob, `execution_command` (default `"python"`), used verbatim in the final runner step. It selects the interpreter or the script that runs `outputs.py` — the surrounding pipeline does not change. JS has no equivalent: the executor always runs `npx tsx outputs.ts`.

## The generated helper files

Rather than ship files into the image, every pipeline writes its helper scripts into the project directory as part of the same command string, using `echo '<source>' > file`. The sources are exported string constants:

| Constant | Python (`openevals/code/e2b/sandbox/files.py`) | TypeScript (`js/src/code/e2b/sandbox/files.ts`) | Written to |
| --- | --- | --- | --- |
| Import-name extractor | `EXTRACT_IMPORT_NAMES` | `EXTRACT_IMPORT_NAMES` | `extract_import_names.py` / `extract_import_names.js` |
| Type-check driver | `PYTHON_EVALUATOR_FILE` | `TYPESCRIPT_EVALUATOR_FILE` | `run_pyright.py` / `check_typescript.js` |
| Package manifest | — | `PACKAGE_JSON_FILE`, `PACKAGE_JSON_FILE_WITH_TSX` | `package.json` |
| Output separator | `PYTHON_EVALUATOR_SEPARATOR` | `TYPESCRIPT_EVALUATOR_SEPARATOR` | echoed, and printed by the driver |

Because the sources are interpolated into single-quoted shell words, they must not contain a literal single quote. The Python sources satisfy this trivially — `files.py` contains no `'` at all. The TypeScript extractor does not: its last line is `console.log(npmImports.join(' '));`. The result is not a parse error but a *silent content change*: `echo` receives two words, and it re-inserts a single space between them, so the file written into the sandbox contains `console.log(npmImports.join( ));` — valid JavaScript, but `join` is now called with **no argument** and defaults to a comma separator. A snippet importing two or more bare packages therefore yields one comma-joined token, `xargs` passes it to `npm install` as a single invalid package name, that step exits non-zero, the `&&` chain aborts before the separator, and the scorer reports raw stdout as the failure comment. Every case in the current TypeScript test corpus imports only one bare package at a time, so the defect is latent rather than exercised. Anyone editing that constant, or adding a multi-import case, should know this before reaching for a cosmetic fix.

### `EXTRACT_IMPORT_NAMES` (Python)

The Python extractor walks the AST of `./outputs.py`, collects top-level package names from both `ast.Import` and `ast.ImportFrom`, skips relative paths, de-duplicates while preserving order, and filters against `set(sys.stdlib_module_names)`. It writes one package per line to stdout. So `from langgraph.graph import StateGraph` contributes `langgraph`, and `import json` contributes nothing. A `SyntaxError` is swallowed and yields an empty list — the extractor never fails the run; the checker or executor is left to report the real problem.

That stdlib filter is the reason a broken snippet cannot fail on install of a nonexistent stdlib name, and also why a third-party package shadowing a stdlib name would be silently skipped.

### `EXTRACT_IMPORT_NAMES` (TypeScript)

The TypeScript extractor parses `./outputs.ts` with the TypeScript compiler API, keeps only `ImportDeclaration` nodes whose module specifier is a string literal, drops specifiers starting with `.` or `/`, strips a leading `node:`, and reduces to the installable package name: scoped imports keep two segments (`@langchain/langgraph`), everything else keeps one (`lodash`). It prints the space-separated list on one line. Unlike the Python extractor it does not consult the Node standard-library list, so `import * as fs from "fs"` produces an attempted `npm install fs`; a syntax error surfaces as a thrown exception from `createSourceFile` rather than an empty list.

### `PYTHON_EVALUATOR_FILE` (the pyright driver)

The written `run_pyright.py` shells out to `pyright --outputjson --level error outputs.py` with `capture_output=True`, parses stdout as JSON, keeps only entries in `generalDiagnostics` whose `severity == "error"`, deletes each entry's `file` key, and prints a JSON `[score, errors_json]` pair. Two deliberate choices: `--level error` suppresses warnings at the source rather than filtering afterwards, and dropping `file` keeps the comment stable across runs, because the path inside the sandbox includes the project directory. If stdout is not valid JSON the driver prints `[false, "Failed to parse Pyright output: ..."]`. Note that this driver does **not** filter `reportMissingImports` — the whole point of the sandbox path is that imports are installed, so a missing import is a genuine error here, unlike in the local checker.

### `TYPESCRIPT_EVALUATOR_FILE` (the TypeScript driver)

The written `check_typescript.js` builds a `ts.createProgram(["./outputs.ts"], ...)` with `module`/`moduleResolution: NodeNext`, `target: ES2021`, `alwaysStrict: true`, `skipLibCheck: true`, and `paths: { "*": ["node_modules/*"] }` so that bare specifiers resolve out of the project's own `node_modules`. It collects `ts.getPreEmitDiagnostics(program)` and prints either `true` (no diagnostics) or a JSON `[false, issues]` pair where each diagnostic with a file becomes `(line,character): message` with 1-based indices and diagnostics without a file become bare flattened messages. Any thrown error becomes `[false, e.message]`. Notably it applies **no** `"Cannot find module"` filter — again the inverse of the local checker, since imports were just installed.

The driver's first executable statement is `console.log("<separator>")`, so its own output is self-delimiting and the surrounding pipeline needs no `echo` step for it.

## The command pipelines

All pipelines are built by joining steps with `&&`, so **any failing step aborts the rest**. That is what makes "write files, install, then check" safe: an `npm install` failure or an unresolvable import stops before the checker reports confusing downstream diagnostics.

### Python execution (`_create_e2b_execution_command`)

Built by `_create_e2b_execution_command(execution_command="python")` and used by both the sync and async executor:

```sh
echo '<EXTRACT_IMPORT_NAMES>' > extract_import_names.py \
&& export PIP_DISABLE_PIP_VERSION_CHECK=1 \
&& python3 extract_import_names.py > openevals_requirements.txt \
&& if command -v "uv" >/dev/null 2>&1; then uv venv --quiet && uv pip install -r openevals_requirements.txt --quiet; else pip install -r openevals_requirements.txt --quiet --upgrade-strategy only-if-needed; fi \
&& echo '---python-eval-start---' \
&& if command -v "uv" >/dev/null 2>&1; then uv run <execution_command> outputs.py; else <execution_command> outputs.py; fi
```

### Python type check (`E2B_COMMAND` in `pyright.py`)

The same pipeline plus the driver write and a `pyright` bootstrap, and with the final step running the driver instead of the user's code:

```sh
echo '<EXTRACT_IMPORT_NAMES>' > extract_import_names.py \
&& echo '<PYTHON_EVALUATOR_FILE>' > run_pyright.py \
&& export PIP_DISABLE_PIP_VERSION_CHECK=1 \
&& python3 extract_import_names.py > openevals_requirements.txt \
&& if command -v "uv" >/dev/null 2>&1; then uv venv --quiet && uv pip install -r openevals_requirements.txt --quiet; else pip install -r openevals_requirements.txt --quiet --upgrade-strategy only-if-needed; fi \
&& if command -v "pyright" >/dev/null 2>&1; then : ; else npm i -g pyright; fi \
&& echo '---python-eval-start---' \
&& if command -v "uv" >/dev/null 2>&1; then uv run python run_pyright.py; else python run_pyright.py; fi
```

The `if command -v "pyright" ... then : ; else npm i -g pyright; fi` step is the template fast path: on a stock sandbox it installs pyright globally, on `OpenEvalsPython` it is a no-op. The `:` is a shell no-op and must stay there — an empty `then` clause is a syntax error.

One ordering detail in both Python chains: the *extractor* is always invoked as `python3`, while the final step uses `python` (or whatever `execution_command` names). On the template image these are the same interpreter, but on a stock sandbox where `python` is absent or points elsewhere, import detection can succeed while the run step fails — a failure that looks like a code error but is a PATH problem.

The uv-vs-pip fork is the same idea applied to package installation, and it is stronger: `uv` availability changes *two* steps. When `uv` exists the pipeline creates a project-local virtualenv (`uv venv`) and installs into it, then runs through `uv run` so the code executes inside that venv. When it does not, packages are installed into the ambient interpreter with `pip --upgrade-strategy only-if-needed` (which, like `--prefer-offline` on the npm side, minimizes churn on a reused sandbox) and the code is run directly. This is what makes a bare `Sandbox.create()` usable at all, and it is also why the two branches can produce different error text: `uv run` reports a missing module from inside `.venv`, plain `pip` reports it from the system site-packages. Both branches set `PIP_DISABLE_PIP_VERSION_CHECK=1` first, purely to keep stderr clean. Nothing in the pipeline *installs* `uv` — it is baked into the `OpenEvalsPython` image by the Dockerfile's `pip install uv`, and the runtime `command -v "uv"` guard is what keeps a stock sandbox working without it.

Because the `uv` branch creates `.venv` in `cwd`, the venv is per project directory. A caller who pre-installs dependencies into the project directory gets them picked up only if the pipeline's install step does not consider them absent — packages already importable are re-installed harmlessly (pip is idempotent), but a *pre-existing* `.venv` with unrelated contents could shadow them.

### TypeScript execution (`E2B_COMMAND` in `execution.ts`)

```sh
echo '<PACKAGE_JSON_FILE_WITH_TSX>' > package.json \
&& echo '<EXTRACT_IMPORT_NAMES>' > extract_import_names.js \
&& ls node_modules/typescript 2>/dev/null || npm i \
&& node extract_import_names.js | xargs -r -I {} sh -c 'ls node_modules/{} 2>/dev/null || npm install {} --prefer-offline' \
&& echo '---typescript-eval-start---' \
&& npx tsx outputs.ts
```

### TypeScript type check (`E2B_COMMAND` in `typescript.ts`)

```sh
echo '<PACKAGE_JSON_FILE>' > package.json \
&& echo '<TYPESCRIPT_EVALUATOR_FILE>' > check_typescript.js \
&& echo '<EXTRACT_IMPORT_NAMES>' > extract_import_names.js \
&& ls node_modules/typescript 2>/dev/null || npm i \
&& node extract_import_names.js | xargs -r -I {} sh -c 'ls node_modules/{} 2>/dev/null || npm install {} --prefer-offline' \
&& node check_typescript.js
```

Note the difference from the executor: this chain has **no `echo` of the separator**. `TYPESCRIPT_EVALUATOR_FILE` itself begins with `console.log("---typescript-eval-start---")`, so the driver emits the marker before it starts compiling. The executor cannot do that — `outputs.ts` is model-generated and could print anything — so its chain echoes the marker as a separate step immediately before `npx tsx outputs.ts`.

Several details in these pipelines are load-bearing:

- **Overwriting `package.json` on every invocation.** The manifests set `"type": "module"` — without it `outputs.ts` would be treated as CommonJS and top-level `await` in generated code would fail at parse time — and they declare `typescript` (plus `tsx` for the executor) as `latest`. Overwriting also means any `package.json` the caller pre-staged in the project directory is discarded.
- **`ls node_modules/typescript 2>/dev/null || npm i`** is the skip-if-present guard, and it must come *before* `node extract_import_names.js` because the extractor itself imports `typescript`. Since `&&` and `||` are left-associative with equal precedence, the chain reads as `((... && ls ...) || npm i) && node extract_import_names.js && ...`: a missing `typescript` falls through into `npm i`, a present one short-circuits past it, and only a failing `npm i` kills the rest.
- **`--prefer-offline`** on the per-import install biases npm toward the cache so repeated evaluations in a reused sandbox are cheap.
- **`xargs -r`** means "do not run if there is no input", which is what keeps a snippet with no third-party imports from installing an empty package list. `-I {}` forces one command per package.
- **The extractor's output is piped straight into `xargs`**, and the `ls node_modules/{} || npm install {}` test inside that `sh -c` installs only the packages that are actually missing, so an import already installed (including one shared between two test cases in the same reused sandbox) is not re-fetched.

## The separator contract

This is the single most fragile part of the integration. The separator constant from `sandbox/files` is used in two roles — emitted into the sandbox stream, and used by the host scorer to split that stream — and the two must agree in every pipeline:

| Language | Constant | Literal value | Emitted by |
| --- | --- | --- | --- |
| Python | `PYTHON_EVALUATOR_SEPARATOR` | `---python-eval-start---` | a dedicated `echo` step in both the pyright and execution chains |
| TypeScript | `TYPESCRIPT_EVALUATOR_SEPARATOR` | `---typescript-eval-start---` | the `echo` step in the execution chain, and the first `console.log` of `TYPESCRIPT_EVALUATOR_FILE` in the type-check chain |

Because the `echo` strings and the embedded driver source are both built from the same constant, editing the constant updates every emission site and the host-side split together. The silent-breakage risk is therefore not inside this repository's code path but at its edges: anything that hard-codes the literal externally — a log parser, a dashboard, an assertion in a downstream test — breaks without an error, and so does a driver rewritten to print its marker as a separate `console.log` from a *different* string.

The parsing contract is `stdout.includes(SEP)` then `stdout.split(SEP)[1]`, and the details matter:

- **Type checkers** parse that tail as JSON and return the `[score, comment]` / `[false, issues]` pair verbatim. Anything printed *after* the result would break `JSON.parse`, so the driver must print exactly one JSON value after the separator. Python's driver does this by printing a single `json.dumps(...)`; TypeScript's driver prints one `console.log`.
- **If the separator is absent**, both languages return `false` with the whole stdout as the comment. That branch is reachable in practice, because `&&` aborts the chain before the `echo` when an earlier step fails — so an install failure surfaces as a stdout-as-comment failure rather than as an exception.
- **The split is not `split(SEP, 1)` on the last occurrence**, so a result payload that itself contained the separator would be truncated. Measuring the literal makes collision implausible, but the semantics are "split at the first occurrence".
- **The executors emit the separator but never parse it.** Their scorers use only success/failure of `commands.run` and, on failure, `stderr`, so the marker in the executor pipelines serves manual debugging: it shows where install output ends and the program's own output begins when you run the pipeline by hand in a sandbox.

## Failure semantics

Success is defined differently by family, and the two definitions are not symmetric:

- **Type checkers** succeed when the driver completes and its JSON says `true`. A checker that *finds* errors is a normal, scored result (`score: false`, comment = the formatted diagnostics) — not an exception.
- **The executor** succeeds when `commands.run` does not raise. Non-zero exit is the failure signal, and the comment is the error text: JS reads `e.result.stderr`, Python stringifies the `CommandExitException`. A snippet that runs cleanly but prints wrong output still scores `true`; execution is not output validation.
- **Setup failures mostly collapse into one shape.** A failed install, or a separator-less stdout, surfaces as `score: false` with a text comment. But not everything is caught: Python's `files.write` sits *outside* the `try`, so a nonexistent project directory propagates as an exception out of the scorer; JS wraps the write inside the `try` but rethrows anything whose `e.result.stderr` is not a string, so the same failure escapes there too. Only `CommandExitException` (Python) and command results carrying a string `stderr` (JS) are converted into a scored failure.
- **Model/client misuse is a construction-time error**, shared with every other code evaluator: passing `model` or `client` when the extraction strategy is not `"llm"` raises in both languages.
- **`JSON.parse` / `json.loads` on the separator tail is unguarded.** A checker that writes its separator and then something non-JSON — a Node warning on stdout, or an extra `console.log` added during debugging — throws out of the scorer instead of producing a false score.

One round trip, end to end:

```mermaid
sequenceDiagram
    participant C as Caller
    participant E as Evaluator scorer
    participant S as E2B sandbox
    participant P as Package installer
    participant K as Checker or runtime

    C->>E: evaluator with outputs
    E->>E: normalize and extract code
    E->>S: files.write cwd slash outputs.ts or outputs.py
    E->>S: commands.run pipeline with cwd and envs
    S->>S: echo helper scripts into cwd
    S->>K: run extract_import_names
    K-->>S: newline or space separated package list
    S->>P: install only packages missing from node_modules or venv
    P-->>S: installed or skipped
    S->>S: echo separator, or driver prints it
    S->>K: run driver or execute outputs
    K-->>S: JSON pair after separator, or exit code
    S-->>E: stdout plus exit status, or CommandExitException
    E->>E: split on separator or read stderr
    E-->>C: EvaluatorResult with score and comment
```

One evaluation round trip: the only host-side work is a file write, one command, and a parse.

The ordering in that diagram is the invariant: files, then import detection, then *only missing* installs, then separator, then check/execute. Swapping any pair changes behaviour observably — detecting imports before writing the code sees a stale file, and installing after the checker runs means the checker sees unresolved imports.

## Reading results when debugging

The comment field is the only diagnostic channel, and its content depends on where the pipeline broke:

- Comment starts with the formatted `(line,character): message` list → the checker ran and found real type errors.
- Comment is raw stdout without a separator → a step *before* the `echo` failed, almost always install-related. Reproduce by running the same `sh -c` body manually in the sandbox with `cwd` set to the project directory.
- Comment is a traceback or a Node stack → the executor ran the code and it threw; the code, not the pipeline, is at fault.
- Comment is `Failed to parse Pyright output: ...` → the driver reached pyright but pyright's stdout was not JSON, which means something other than pyright wrote to that stream (a wrapper, a warning banner) or pyright failed before producing its report.

Because a reused sandbox keeps `node_modules` and `.venv` between evaluations, a failure that disappears on a fresh sandbox is an install-state problem, not a code problem.

## Tests that pin this behaviour

The E2B tests are integration tests, gated on `E2B_API_KEY` rather than mocked — Python uses `@pytest.mark.skipif(os.environ.get("E2B_API_KEY") is None, ...)` on each test, JS returns early from `beforeAll` and each test body when `process.env.E2B_API_KEY` is unset. Note that `E2B_API_KEY` is not provided by `.github/workflows/integration_tests.yml`, so in CI these cases are no-ops; they run when a developer has a key locally. See [Test Strategy](../testing/test-strategy.md).

- `python/tests/code/e2b/test_typecheck.py` and `test_typecheck_async.py` — three cases: an unresolvable import that must fail, a LangGraph app with a missing entrypoint that must fail, and the corrected app that must pass. The sync file uses a module-scoped `Sandbox("OpenEvalsPython")` fixture; the async file instead calls `await AsyncSandbox.create("OpenEvalsPython")` inside each parametrized test.
- `python/tests/code/e2b/test_execution.py` — the same three cases against the executor, plus `test_e2b_execution_evaluator_with_custom_env`, which asserts a generated `unittest` suite passes with `environment_variables={"ANTHROPIC_API_KEY": "foo"}` — the only coverage of env forwarding.
- `python/tests/code/e2b/test_execution_async.py` — the async executor over the same three-case corpus, one freshly created `AsyncSandbox` per case.
- `js/src/code/e2b/tests/typescript.test.ts` — a shared `Sandbox.create()` and three cases: a `lodash` import that must type-check, a `StateGraph.invoke` misuse that must not, and a real LangGraph app that must pass. This is the case set that proves the TypeScript import extractor installs `@langchain/langgraph` and `lodash` before checking.
- `js/src/code/e2b/tests/execution.test.ts` — four cases against the executor: the same `lodash` and `StateGraph.invoke` snippets plus two LangGraph apps, where the `.addNode("joke", ...)` variant fails and the `.addNode("test", ...)` variant with a `__start__` edge passes.

These tests are also the cheapest way to detect a template regression on the Python side: they construct `Sandbox("OpenEvalsPython")` by name, so a missing template or a broken `start_cmd` fails before any pipeline code runs. The JS tests use a default `Sandbox.create()` and therefore do *not* exercise the template — they only prove the pipeline works against a stock sandbox.

## Extending the sandbox path

The extension seams, in rough order of likelihood:

- **A new checker or runtime** means a new command builder following the same five phases and a new driver emitting the separator plus one JSON value. Keep the separator constant in the shared `sandbox/files` module so the writer and the parser cannot drift.
- **A different base environment** means editing `sandbox/e2b/python/e2b.Dockerfile` and publishing a new template revision with `@e2b/cli`; `e2b.toml`'s `template_id` is assigned at publish time, and both the name and the id in that file are valid handles for `Sandbox(...)`.
- **Per-invocation configuration** already routes through `cwd` and `envs`; adding a knob means adding it to `commands.run` options rather than into the shell string, because anything interpolated into the shell must survive single quoting (see the `join(' ')` fragility above).
- **A pre-staged project directory** is the supported way to bring your own dependencies: point `sandbox_project_directory` / `sandboxProjectDirectory` at a folder with a populated `node_modules` or `.venv`. Be aware the JS pipelines overwrite `package.json` unconditionally and the Python `uv` branch runs `uv venv` unconditionally, so a staged manifest or venv is not fully preserved.

## Related pages

- [Code Evaluation](../architecture/code-evaluation.md) — the shared extraction pipeline these scorers plug into, and the local checkers they replace.
- [Parity Between Languages](../architecture/parity-between-languages.md) — the `execution_command` and `environmentVariables` asymmetries between the Python and TypeScript factories.
- [Repository Architecture Overview](../architecture/overview.md) — where `/sandbox/e2b` sits among the repository's subsystems.
- [Test Strategy](../testing/test-strategy.md) — how key-gated integration tests are organized and run.
