---
type: architecture overview
title: Repository Layout and Dual-Language Parity
description: How the openevals monorepo is split into a Python package, a TypeScript package, an E2B sandbox template and helper scripts, and where the Python and JS APIs mirror or diverge from each other.
tags: [repository-layout, monorepo, python, typescript, parity, packaging]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-22T07:28:42.307Z
sources:
  - id: openwiki-source-625291c113f5f63dc5c85aa2
    resource: repo://.github/workflows/release_js.yml
  - id: openwiki-source-4d1d392666be6dfdd7a91a2e
    resource: repo://.github/workflows/release.yml
  - id: openwiki-source-9daafdaa244fcf7646dfc20e
    resource: repo://js/langchain.config.js
  - id: openwiki-source-e3bc66e65fbfbbea4eb3b049
    resource: repo://js/package.json
  - id: openwiki-source-996ae130fc66ee70b5f6b533
    resource: repo://js/scripts/bump-version.js
  - id: openwiki-source-3ee9b13efd49305da249b47d
    resource: repo://js/scripts/check-version.js
  - id: openwiki-source-ff76d7e5ecff0c6c5341ae92
    resource: repo://js/src/code/e2b/index.ts
  - id: openwiki-source-f2963889d29594ab74b209c6
    resource: repo://js/src/code/e2b/typescript.ts
  - id: openwiki-source-2b6420ce2922dfc65286f835
    resource: repo://js/src/code/typescript.ts
  - id: openwiki-source-0e0490f13c99adb166de7c53
    resource: repo://js/src/index.ts
  - id: openwiki-source-153debaa0f7d6cfead9b5ef8
    resource: repo://js/src/prompts/index.ts
  - id: openwiki-source-726d6d24e8914878662e4ff7
    resource: repo://python/openevals/__init__.py
  - id: openwiki-source-97b282443c60a5976621cb23
    resource: repo://python/openevals/code/e2b/pyright.py
  - id: openwiki-source-a5acae1c67ee6497d2802a52
    resource: repo://python/openevals/code/mypy.py
  - id: openwiki-source-b10cc0869766ffe474969536
    resource: repo://python/openevals/code/pyright.py
  - id: openwiki-source-cb1c4dac8e80e65446606006
    resource: repo://python/openevals/graph/__init__.py
  - id: openwiki-source-d21e25d563ce10c3c55199e3
    resource: repo://python/openevals/string/levenshtein.py
  - id: openwiki-source-e8ccc4222c6775a30580b26e
    resource: repo://python/pyproject.toml
  - id: openwiki-source-8ff5bc30cf5c61535759e059
    resource: repo://sandbox/e2b/package.json
  - id: openwiki-source-41ea30290204ac734b99c1d5
    resource: repo://sandbox/e2b/python/e2b.Dockerfile
  - id: openwiki-source-11cf6152a72f93de8ac060db
    resource: repo://sandbox/e2b/python/e2b.toml
  - id: openwiki-source-49bdb8c13010f7cbe1786d27
    resource: repo://scripts/generate_language_readmes.py
generated: { by: "openwiki/0.9.0", at: "2026-11-22T07:28:42.307Z" }
---

# Repository Layout and Dual-Language Parity

`openevals` is a monorepo that ships the same evaluator library twice: a Python package and a TypeScript package. Each has its own toolchain, version, tests and release workflow. The two are kept alike by convention, not by shared code or code generation. Before you add or change an evaluator, check what the other language already exposes.

## Top-level map

| Path | Role |
| --- | --- |
| `python/` | The `openevals` Python package. It is managed with `uv` (`pyproject.toml`, `uv.lock`) and has its own `tests/` tree. |
| `js/` | The `openevals` npm package. It is managed with yarn 3 (`packageManager: yarn@3.5.1`), is ESM (`"type": "module"`), and ships tests next to the source. |
| `sandbox/e2b/` | An E2B sandbox template (`python/e2b.toml`, `python/e2b.Dockerfile`) plus a small yarn project that pins `@e2b/cli`. |
| `scripts/` | `generate_language_readmes.py`, which derives the per-language READMEs. |
| `.github/` | Workflows (`build.yml`, `integration_tests.yml`, `release.yml`, `release_js.yml`, `openwiki-update.yml`), the `uv_setup` composite action and `dependabot.yml`. |
| `README.md` | The single source documentation for both languages. `python/README.md` and `js/README.md` are generated from it. |

See [CI and Release](../operations/ci-and-release.md) for the workflows and [README Generation](../operations/readme-generation.md) for the README pipeline.

### Python package (`python/`)

The `openevals` distribution requires Python 3.10 or newer. Its core dependencies are `langchain`, `langchain-core`, `langchain-openai`, `langsmith` and `rich`. `e2b-code-interpreter` and `langchain-typesafe` are optional extras. The package source is the `python/openevals/` directory. Setuptools discovers it with `include = ["openevals*"]`.

Pytest runs with `--import-mode=importlib` and `pythonpath = ["."]`. Async tests share one session-wide event loop because provider SDKs cache async HTTP clients process-wide. Each test is also capped at 300 seconds. Tests live in `python/tests/`, which is separate from the package.

The root `openevals/__init__.py` exports only a few top-level factories: `exact_match`, `create_llm_as_judge`, the trajectory match and judge factories, and their async twins. Everything else is imported from its submodule, for example `openevals.code.*`, `openevals.prompts`, `openevals.json`, `openevals.string`, `openevals.simulators` and `openevals.graph`.

### JS package (`js/`)

The source is in `js/src/`. Unit tests are colocated in `tests/` subfolders such as `code/tests`, `trajectory/tests`, `string/tests` and `simulators/tests`, plus a top-level `src/tests/`. Vitest loads `dotenv/config` and uses a 120-second timeout.

Build tooling comes from `@langchain/scripts` (`yarn lc_build --create-entrypoints --pre --tree-shaking`). `js/langchain.config.js` declares the published entrypoints:

- `index`
- `code/typescript`
- `code/e2b` (source `code/e2b/index`)
- `llm`
- `prompts` (source `prompts/index`)
- `types`
- `utils`

`code/typescript` and `code/e2b` are listed under `requiresOptionalDependency`. The build generates the matching `exports` map in `package.json` with dual ESM and CJS output (`.js`/`.cjs` plus `.d.ts`/`.d.cts`) and the `files` list. Import `openevals/code/e2b` or `openevals/code/typescript` explicitly to use those evaluators. They are not re-exported from the root `index.ts`.

Other areas have no subpath entrypoint of their own: `json`, `string`, `simulators` and `trajectory`. They are reachable only through the root `index.ts`, which re-exports them.

`index.ts` also exports `__version__`. Two scripts keep that constant in step with the package version: `scripts/bump-version.js` rewrites both `package.json` and the `__version__` line, and `scripts/check-version.js` fails the build if they differ. Python has no equivalent constant. Its version lives only in `pyproject.toml`.

### Sandbox template (`sandbox/e2b/`)

The E2B template is named `OpenEvalsPython`. It is built from `e2bdev/code-interpreter:latest`, with `uv` installed through pip and `pyright` installed globally through npm. The template exists so that the E2B-backed code evaluators, which run in a remote sandbox, start from an environment that already has these tools. Both language packages can use the template, because the E2B SDKs for Python and JS both accept the template name (see the comments in `e2b.toml`).

### Scripts and README generation

The root `README.md` marks language-specific sections as `<details><summary>Python</summary>…</details>` and `<details><summary>TypeScript</summary>…</details>` blocks. `generate_language_readmes.py` removes the opposite language's block entirely. It unwraps the target language's block, keeping its content. It then writes `python/README.md` and `js/README.md`. Edit the root README, not the generated copies.

## Parity: what mirrors

The same module tree exists in both languages:

| Area | Python (`openevals/…`) | JS (`src/…`) |
| --- | --- | --- |
| Exact match | `exact.py` | `exact.ts` |
| LLM-as-judge | `llm.py` | `llm.ts` |
| Shared types and helpers | `types.py`, `utils.py` | `types.ts`, `utils.ts` |
| JSON match | `json/match.py` | `json/match.ts` |
| String | `string/embedding_similarity.py`, `string/levenshtein.py` | `string/embedding_similarity.ts`, `string/levenshtein.ts` |
| Trajectory | `trajectory/{match,llm,strict,subset,superset,unordered,utils}.py` | `trajectory/{match,llm,strict,subset,superset,unordered,utils}.ts` plus `index.ts` |
| Simulators | `simulators/{multiturn,prebuilts}.py` | `simulators/{multiturn,prebuilts}.ts` |
| Code | `code/{base,llm}.py`, `code/e2b/{execution,pyright}.py`, `code/e2b/sandbox/files.py` | `code/{base,llm}.ts`, `code/e2b/{execution,typescript}.ts`, `code/e2b/sandbox/files.ts` |
| Prompts | `prompts/{conversation,image,quality,rag,safety,security,trajectory,voice}/*.py` | `prompts/<same folders>/*.ts` re-exported from `prompts/index.ts` |

The prompt category folders and file names are identical in both languages. Only the language of the file differs. A prompt constant such as `CORRECTNESS_PROMPT` is exported under the same name in both.

See [Evaluator Core](evaluator-core.md) for the shared evaluator mechanics and [Adding an Evaluator](../workflows/adding-an-evaluator.md) for the workflow of landing a change in both languages.

## Naming conventions

- Python uses `snake_case` functions and modules (`create_llm_as_judge`, `exact_match`, `levenshtein_distance`). JS uses `camelCase` (`createLLMAsJudge`, `exactMatch`, `levenshteinDistance`).
- Python provides explicit async variants, named either `create_async_*` or with an `_async` suffix. Examples are `create_async_llm_as_judge`, `create_async_trajectory_match_evaluator`, `exact_match_async`, `levenshtein_distance_async` and `create_async_e2b_execution_evaluator`. JS has no parallel `Async` family, since its evaluators are already promise-based. One JS function therefore corresponds to a sync/async pair in Python.
- The language-specific code checkers are named after their tool: `create_pyright_evaluator`, `create_mypy_evaluator` and `create_e2b_pyright_evaluator` in Python, and `createTypeScriptEvaluator` and `createE2BTypeScriptEvaluator` in JS.
- Prompt constants keep `UPPER_SNAKE_CASE` in both languages.

## Divergences

These modules or capabilities exist in only one language:

| Only in | Item | Notes |
| --- | --- | --- |
| Python | `openevals/graph/` | An experimental graph-of-nodes evaluator built on `langchain_core.decisions`. There is no `graph` directory in `js/src`. See [Graph Evaluators](graph-evaluators.md). |
| Python | `code/mypy.py`, `code/pyright.py`, `code/e2b/pyright.py` | Python type-checking evaluators, local and in an E2B sandbox. |
| JS | `code/typescript.ts`, `code/e2b/typescript.ts` | TypeScript type-checking evaluators, local and in an E2B sandbox. |
| Python | `*_async` / `create_async_*` factories | See the naming section above. |
| JS | `__version__` constant in `index.ts` | Verified against `package.json` by `check-version.js`. |
| Python | Extras `e2b-code-interpreter` and `typesafe` | The JS package gets the E2B SDK as a dev dependency. Its `code/e2b` and `code/typescript` entrypoints are flagged as requiring an optional dependency. |

Packaging differs structurally. Python's root package exposes a handful of names and relies on submodule imports. JS's `index.ts` re-exports a much broader surface: exact, string, JSON, LLM-as-judge, code-LLM-judge, simulators, prompts, trajectory and types. In JS, only the code evaluators that need optional dependencies (`code/typescript`, `code/e2b`) sit behind separate subpaths.

The JS `trajectory/` folder has an `index.ts`, and so does `prompts/`. In Python the equivalent barrels are `__init__.py` files. The Python `code/__init__.py` is empty.

## Practical implications

- A change to evaluator behavior is usually needed in both `python/openevals/<area>` and `js/src/<area>`. Mirror the file name (with the language's case convention) and keep prompt text identical.
- A new JS feature that needs a separate import path must be added to `entrypoints` in `js/langchain.config.js`. Otherwise it is reachable only through the root `index.ts`, and `package.json` `exports` will not include it.
- If the new feature's dependency is optional, also add it to `requiresOptionalDependency`.
- Documentation changes go in the root `README.md`, using the `<details>` language blocks, and are then regenerated with `scripts/generate_language_readmes.py`.
- Releases are separate. Python publishes when `python/pyproject.toml` changes on `main` and the version is not yet on PyPI. JS publishes when `js/package.json` changes on `main`, `check-version` passes and the version is not yet on npm. A feature added to both languages can ship under different version numbers. Python was at 0.2.5 and JS at 0.2.3 when this page was written.
