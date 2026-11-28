---
type: "Reference"
title: "Repository Architecture Overview: Two Parallel Evaluator Packages"
openwiki_generated: true
verified:
  - by: openwiki/0.9.0
    at: 2026-11-22T06:35:55.214Z
sources:
  - id: openwiki-source-79b37831c9c81206da1d88ec
    resource: repo://.github/dependabot.yml
  - id: openwiki-source-9069a5dd5fbb579fbd5470ce
    resource: repo://.github/workflows/integration_tests.yml
  - id: openwiki-source-625291c113f5f63dc5c85aa2
    resource: repo://.github/workflows/release_js.yml
  - id: openwiki-source-4d1d392666be6dfdd7a91a2e
    resource: repo://.github/workflows/release.yml
  - id: openwiki-source-9daafdaa244fcf7646dfc20e
    resource: repo://js/langchain.config.js
  - id: openwiki-source-e3bc66e65fbfbbea4eb3b049
    resource: repo://js/package.json
  - id: openwiki-source-03b64c6cb17c76f85db6a961
    resource: repo://js/scripts/check-npm-version.js
  - id: openwiki-source-3ee9b13efd49305da249b47d
    resource: repo://js/scripts/check-version.js
  - id: openwiki-source-a562e9385a331b984ef3dffd
    resource: repo://js/src/code/base.ts
  - id: openwiki-source-a9da3120364ee1f965f46db2
    resource: repo://js/src/code/llm.ts
  - id: openwiki-source-2b6420ce2922dfc65286f835
    resource: repo://js/src/code/typescript.ts
  - id: openwiki-source-0e0490f13c99adb166de7c53
    resource: repo://js/src/index.ts
  - id: openwiki-source-60325918b9045838d8f3fef0
    resource: repo://js/src/json/match.ts
  - id: openwiki-source-e69e675fc7dafbe8417724b8
    resource: repo://js/src/llm.ts
  - id: openwiki-source-5bf8ff938ae4b41a8a529f85
    resource: repo://js/src/trajectory/llm.ts
  - id: openwiki-source-17fff406a15b557656abe6c0
    resource: repo://js/src/types.ts
  - id: openwiki-source-c4e0ecc58f7caefd307f814b
    resource: repo://js/src/utils.ts
  - id: openwiki-source-726d6d24e8914878662e4ff7
    resource: repo://python/openevals/__init__.py
  - id: openwiki-source-35431901a7364c52540cacf6
    resource: repo://python/openevals/code/base.py
  - id: openwiki-source-aa3811ee11363f49ff00d999
    resource: repo://python/openevals/code/e2b/execution.py
  - id: openwiki-source-97b282443c60a5976621cb23
    resource: repo://python/openevals/code/e2b/pyright.py
  - id: openwiki-source-b10cc0869766ffe474969536
    resource: repo://python/openevals/code/pyright.py
  - id: openwiki-source-cb1c4dac8e80e65446606006
    resource: repo://python/openevals/graph/__init__.py
  - id: openwiki-source-0706541521e88069af0ceb62
    resource: repo://python/openevals/json/match.py
  - id: openwiki-source-7cabe090296a92425b0401ed
    resource: repo://python/openevals/llm.py
  - id: openwiki-source-3854efe1f0cd1d960a92dedd
    resource: repo://python/openevals/types.py
  - id: openwiki-source-424ce989937a1f0807026789
    resource: repo://python/openevals/utils.py
  - id: openwiki-source-e8ccc4222c6775a30580b26e
    resource: repo://python/pyproject.toml
  - id: openwiki-source-23775c3de52f3ab95a13cb8b
    resource: repo://README.md
  - id: openwiki-source-8ff5bc30cf5c61535759e059
    resource: repo://sandbox/e2b/package.json
  - id: openwiki-source-41ea30290204ac734b99c1d5
    resource: repo://sandbox/e2b/python/e2b.Dockerfile
  - id: openwiki-source-11cf6152a72f93de8ac060db
    resource: repo://sandbox/e2b/python/e2b.toml
  - id: openwiki-source-49bdb8c13010f7cbe1786d27
    resource: repo://scripts/generate_language_readmes.py
generated: { by: "openwiki/0.9.0", at: "2026-11-22T06:35:55.214Z" }
---


# Repository Architecture Overview: Two Parallel Evaluator Packages

OpenEvals is one repository that publishes **two packages under the same name**: `openevals` on PyPI (built from [`python/`](../../python/pyproject.toml)) and `openevals` on npm (built from [`js/`](../../js/package.json)). They are not a Python library with a wrapper, nor a TypeScript library with a port; they are two parallel implementations of one design, versioned independently (currently Python `0.2.5`, TypeScript `0.2.3`) and documented from a single canonical [README](../../README.md).

Everything else in the tree exists to serve those two packages: a sandbox template definition used by the E2B-based evaluators, a script that derives the per-package READMEs, and GitHub workflows that build, test, and release each language separately.

## Repository map

| Path | Responsibility |
| --- | --- |
| [`README.md`](../../README.md) | Canonical documentation for both languages, written with `<details><summary>Python</summary>` / `<details><summary>TypeScript</summary>` blocks so it can be split mechanically. |
| [`python/`](../../python/pyproject.toml) | PyPI package: the importable `openevals` tree, `pyproject.toml`, `tests/`, `uv.lock`, `.python-version` (3.11 for local dev). |
| [`js/`](../../js/package.json) | npm package: TypeScript sources in `src/`, `package.json` (exports, deps, build/test scripts), [`langchain.config.js`](../../js/langchain.config.js) (entrypoint and bundling config), `vitest.config.ts`, and `scripts/` version-consistency checks. |
| [`sandbox/e2b/`](../../sandbox/e2b/python/e2b.toml) | E2B sandbox template definition (`OpenEvalsPython`) plus the `@e2b/cli` wrapper used to build/publish it. |
| [`scripts/`](../../scripts/generate_language_readmes.py) | Repository-level tooling; currently one README generator. |
| [`.github/`](../../.github/workflows/build.yml) | CI: JS build check, cross-language integration tests, PyPI release, npm release, Dependabot, and the OpenWiki update workflow. |
| `openwiki/` | Generated documentation (this wiki). |

## The shared conceptual model

Both packages are built from the same four-part vocabulary, and reading any file requires holding it in mind:

- **Prompt** — a plain template string with `{placeholders}` (e.g. `CORRECTNESS_PROMPT`). Prompts are data: prompt modules import nothing, and users are expected to copy and edit them. See [Prebuilt Prompt Library](prompt-library.md).
- **Judge / scorer** — the function that actually produces a score. `_createLLMAsJudgeScorer` / `_create_llm_as_judge_scorer` is the LLM-backed one; deterministic comparators (`exact`, Levenshtein, embedding similarity, JSON match, trajectory match) are hand-written scorers. See [LLM as Judge](llm-as-judge.md).
- **Evaluator** — a factory (`createLLMAsJudge`, `createJsonMatchEvaluator`, `create_trajectory_match_evaluator`, …) returning a callable that accepts `inputs` / `outputs` / `reference_outputs` and returns an `EvaluatorResult` (or a list of them).
- **Runtime wrapper** — `_runEvaluator` / `_run_evaluator` turns a scorer's return value into the `EvaluatorResult` mapping and stamps the LangSmith run. Every evaluator funnels through it, which is why the result shape is uniform across capabilities. Details and the accepted score shapes live in [Evaluator Runtime](evaluator-runtime.md).

`EvaluatorResult` itself is declared once per language ([`python/openevals/types.py`](../../python/openevals/types.py), [`js/src/types.ts`](../../js/src/types.ts)) with `key` / `score` / `comment` / `metadata` / `source_run_id`-`sourceRunId`. Field-by-field parity lives in [Python/TypeScript Parity](parity-between-languages.md).

## Layering and dependency direction

Both packages are layered the same way, and the layering is what makes the code navigable: prompts are leaves, the judge core sits above them, domain evaluators sit above the judge core, and only the export layer is public.

```mermaid
flowchart TB
    subgraph Layers["Shared internal layering"]
        L1["prompts - literal template strings, import nothing"]
        L2["judge core and plain scorers - llm, exact, string, json"]
        L3["domain evaluators - code, trajectory, simulators, Python graph"]
        L4["public surface - entrypoints and submodules"]
        L1 --> L2
        L2 --> L3
        L3 --> L4
    end

    PY["PyPI openevals - python/openevals"] -.-> L4
    JS["npm openevals - js/src"] -.-> L4

    L2 --> LC["LangChain chat models - initChatModel and init_chat_model"]
    L2 --> OAI["OpenAI-compatible client - ModelClient"]
    L2 --> LS["LangSmith - traceable, testing helpers"]
    L3 --> E2B["E2B sandboxes - e2b-code-interpreter SDKs"]
    L4 --> USERS["LangSmith evaluate and pytest or vitest suites"]
```

The diagram shows the shared layers, which package owns the public surface at each language, and where the boundary sits between the library and the services it talks to.

The important invariant is the **direction of imports**: they point downward only.

- Domain modules reach into the judge core, not the reverse: [`js/src/json/match.ts`](../../js/src/json/match.ts) imports `_createLLMAsJudgeScorer` from `../llm.js`, and [`js/src/trajectory/llm.ts`](../../js/src/trajectory/llm.ts) does the same; on the Python side [`python/openevals/json/match.py`](../../python/openevals/json/match.py) imports `_create_llm_as_judge_scorer` from `openevals.llm`.
- The judge core imports only `types` and `utils` ([`js/src/llm.ts`](../../js/src/llm.ts), [`python/openevals/llm.py`](../../python/openevals/llm.py)). It never imports an evaluator and never imports a prompt — the caller supplies the prompt, which is why `llm.ts`/`llm.py` sit next to the prompt tree rather than under it.
- Code evaluators all sit on one base factory: [`js/src/code/base.ts`](../../js/src/code/base.ts) and [`python/openevals/code/base.py`](../../python/openevals/code/base.py). Concrete evaluators only supply a scorer plus run/feedback names — see [`js/src/code/llm.ts`](../../js/src/code/llm.ts) and [Code Evaluation](code-evaluation.md).
- Trajectory matching fans downward within its own package: `trajectory/match.ts` dispatches to `strict` / `unordered` / `subset` / `superset` scorers, each of which uses `utils` and `types` only ([Trajectory Evaluation](trajectory-evaluation.md)).

New code should therefore depend **downward** (`types`, `utils`, `llm`, `prompts`) and be wired into the export layer last. The TypeScript package enforces the no-cycle half of this mechanically: `yarn lint` runs `dpdm --exit-code circular:1`, so a circular import fails CI rather than silently working on one module system and not the other ([`js/package.json`](../../js/package.json)).

## Public surface per language

### Python: a package hierarchy

Python's public surface is the module tree under [`python/openevals/`](../../python/openevals/__init__.py). There is no generated entrypoint mapping; what you can import is what is on disk (the package ships `py.typed`, so type checkers use the inline hints).

| Import path | Provides |
| --- | --- |
| `openevals` | Eight names only: `exact_match`, `exact_match_async`, `create_llm_as_judge`, `create_async_llm_as_judge`, and the four trajectory factories. |
| `openevals.llm` | `create_llm_as_judge` / async variant and the scorer internals. |
| `openevals.prompts` (plus `prompts.quality`, `.rag`, `.safety`, `.security`, `.trajectory`, `.conversation`, `.image`, `.voice`) | Every prebuilt prompt. |
| `openevals.types`, `openevals.utils` | `EvaluatorResult`/`SimpleEvaluator` protocols and runtime helpers. |
| `openevals.json`, `openevals.string`, `openevals.trajectory`, `openevals.simulators` | Capability packages whose `__init__.py` re-exports the public factories. |
| `openevals.code.pyright`, `.mypy`, `.llm`, `.base` | Local type checkers and the code LLM judge. [`python/openevals/code/__init__.py`](../../python/openevals/code/__init__.py) is empty, so these are always imported by full module path. |
| `openevals.code.e2b.pyright`, `openevals.code.e2b.execution` | Sandboxed checkers; `code/e2b/__init__.py` is empty too, and the modules import `e2b_code_interpreter` at module import time. |
| `openevals.graph` | Experimental graph-of-nodes evaluators, deliberately not re-exported from `openevals` ([Graph Evaluators](graph-evaluators.md)). |

### TypeScript: declared subpath entrypoints

TypeScript's surface is declared, not inferred. [`js/langchain.config.js`](../../js/langchain.config.js) lists the entrypoints used by the build, and [`js/package.json`](../../js/package.json) mirrors them in `exports` (with `types`/`import`/`require` conditions) and `files` (dual ESM + CJS artifacts at the package root).

| Subpath | Source entrypoint | Optional dependency |
| --- | --- | --- |
| `openevals` | `index` | — |
| `openevals/llm` | `llm` | — |
| `openevals/prompts` | `prompts/index` | — |
| `openevals/types` | `types` | — |
| `openevals/utils` | `utils` | — |
| `openevals/code/typescript` | `code/typescript` | `typescript` |
| `openevals/code/e2b` | `code/e2b/index` | `@e2b/code-interpreter` |

Two consequences of this declaration style:

- The root entrypoint is an aggregate, not a minimal facade. [`js/src/index.ts`](../../js/src/index.ts) re-exports the whole prompt library, the trajectory package, the simulators, and `types`, and defines `__version__`. Python's top-level `__init__.py`, by contrast, curates eight names.
- `createCodeLLMAsJudge` is reachable from the root entrypoint even though the `code/*` subpaths are optional-dependency gated, because [`js/src/code/llm.ts`](../../js/src/code/llm.ts) depends only on `llm.ts` and `code/base.ts` — no `typescript`, no E2B SDK.

The build also inlines a fixed set of `internals` in [`js/langchain.config.js`](../../js/langchain.config.js) (`langsmith`, `@langchain/core` runnables/prompts/messages, `langchain/chat_models/universal`, `js-tiktoken`, `@langchain/core/utils/json_schema`). Importing one of those from new code changes what ends up in `dist/`, so the list is effectively part of the build contract.

### The asymmetry: subpath gating vs extras

> **Note.** TypeScript isolates optional dependencies at the *packaging* layer; Python isolates them at the *installation* layer.

In TypeScript, `requiresOptionalDependency: ["code/typescript", "code/e2b"]` in [`js/langchain.config.js`](../../js/langchain.config.js) tells the build that those entrypoints may be imported with the dependency absent. `typescript` is listed as a peer dependency marked optional via `peerDependenciesMeta`, and `@e2b/code-interpreter` is a devDependency that the README instructs users to install as a peer. Practically: `import "openevals"` never resolves `typescript` or the E2B SDK, and `import "openevals/code/typescript"` fails at module load, not at a call site.

In Python, `openevals.code.*` is always importable as a path; nothing in packaging prevents you from writing the import. What differs is when it breaks:

- `openevals.code.e2b.pyright` and `.execution` import `e2b_code_interpreter` at the top of the module, so they raise `ImportError` unless the `e2b-code-interpreter` extra is installed (`pip install openevals["e2b-code-interpreter"]`, declared in [`python/pyproject.toml`](../../python/pyproject.toml)).
- `openevals.code.pyright` / `.mypy` need no extra but shell out to the `pyright` / `mypy` CLIs on `PATH`, so the failure mode is a subprocess error at call time.
- `openevals.graph` reaches for the optional `typesafe` extra only when a `typesafe:` decision model is actually used, via a deferred import.

So a new capability that needs a third-party SDK has two different "right answers" depending on language: add a subpath entrypoint plus an optional peer in TypeScript, or add an extra plus a module that imports lazily (or not at all) in Python. [Python/TypeScript Parity](parity-between-languages.md) tracks which gaps are deliberate.

## Auxiliary systems

### Sandbox templates (`/sandbox/e2b`)

The E2B-based evaluators need a sandbox image with the checkers preinstalled. [`sandbox/e2b/python/e2b.toml`](../../sandbox/e2b/python/e2b.toml) defines the `OpenEvalsPython` template (team id, `start_cmd`, `dockerfile`, and the published template id) and [`sandbox/e2b/python/e2b.Dockerfile`](../../sandbox/e2b/python/e2b.Dockerfile) builds it from `e2bdev/code-interpreter:latest` plus `pip install uv` and `npm install -g pyright`. [`sandbox/e2b/package.json`](../../sandbox/e2b/package.json) exists only to pin `@e2b/cli` for building the template, and Dependabot watches it separately from `/js`.

The template is an optimization, not a requirement: the README states the evaluators work with any sandbox, and there is no JS-specific template — the TypeScript sandbox tests call `Sandbox.create()` directly. See [E2B Sandboxes](../integrations/e2b-sandboxes.md).

### README generation (`/scripts`)

[`scripts/generate_language_readmes.py`](../../scripts/generate_language_readmes.py) reads the root `README.md`, removes every `<details>` block whose summary is the *other* language, unwraps the blocks for the target language, collapses the resulting blank lines, and writes `python/README.md` and `js/README.md`. Both per-package READMEs are build inputs (`readme = "README.md"` in `pyproject.toml`; the npm `files`/docs surface) and neither should be hand-edited — edit the root README and re-run the script from the repository root, since it uses relative paths and no arguments. No workflow invokes it; it is a manual developer step.

### CI and releases (`/.github`)

The workflows are split by language and gated by path filters (documented in [CI and Docs Automation](../operations/ci-and-docs-automation.md) and [Build and Release](../operations/build-and-release.md)):

- [`build.yml`](../../.github/workflows/build.yml) builds `js/` on every push to `main` and on PRs that touch `js/` sources.
- [`integration_tests.yml`](../../.github/workflows/integration_tests.yml) computes `python_changed` / `js_changed` from `git diff origin/main HEAD`, then runs `ruff format --check` + `pytest` and `yarn format:check` + `yarn test` with live `OPENAI_API_KEY` / `GOOGLE_API_KEY` / LangSmith credentials. Both suites talk to real providers, which is why the Python job is limited to 20 minutes and each test to 300 seconds — see [Test Strategy](../testing/test-strategy.md).
- [`release.yml`](../../.github/workflows/release.yml) triggers on `python/pyproject.toml` changes, builds with `uv build`, asks PyPI whether that exact version already exists, and publishes via trusted publishing only if it does not, then tags `openevals==<version>`.
- [`release_js.yml`](../../.github/workflows/release_js.yml) triggers on `js/package.json` changes, runs `yarn build` and then `npm publish` when `check-npm-version` reports the version is unpublished.

One cross-file invariant is enforced here rather than by tests: `js/src/index.ts` must export `__version__` equal to `package.json`'s `version`, and [`js/scripts/check-version.js`](../../js/scripts/check-version.js) fails the release when they diverge.

## Where to go next

- Runtime contract, scorer shapes, tracing hooks: [Evaluator Runtime](evaluator-runtime.md).
- Translating a change between languages, symbol by symbol: [Python/TypeScript Parity](parity-between-languages.md).
- Adding a new evaluator to both packages: [Adding an Evaluator](../workflows/adding-an-evaluator.md).
- Capability internals: [LLM as Judge](llm-as-judge.md), [Prebuilt Prompt Library](prompt-library.md), [Structured Output Matching](structured-output-matching.md), [Code Evaluation](code-evaluation.md), [Trajectory Evaluation](trajectory-evaluation.md), [Multiturn Simulation](multiturn-simulation.md), [Graph Evaluators](graph-evaluators.md).
- Boundaries with services: [Model Providers](../integrations/model-providers.md), [LangSmith Tracing](../integrations/langsmith-tracing.md), [E2B Sandboxes](../integrations/e2b-sandboxes.md).
- Getting started: [Quickstart](../quickstart.md).
