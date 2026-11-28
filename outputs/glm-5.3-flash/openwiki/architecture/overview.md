---
type: architecture
title: Repository Architecture & Language Parity
description: Top-level layout of the openevals monorepo — the Python and TypeScript dual-implementation model, mirrored module families, public export surfaces, the root-README documentation flow, and independent per-language versioning and releases.
tags: [architecture, monorepo, python, typescript, language-parity, packaging, ci, versioning]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-22T09:30:22.580Z
sources:
  - id: openwiki-source-7a80b79a6fb3618cbfab08a2
    resource: repo://.github/workflows/build.yml
  - id: openwiki-source-9069a5dd5fbb579fbd5470ce
    resource: repo://.github/workflows/integration_tests.yml
  - id: openwiki-source-6d4b4e707b8d60b6ccfa3425
    resource: repo://.github/workflows/openwiki-update.yml
  - id: openwiki-source-625291c113f5f63dc5c85aa2
    resource: repo://.github/workflows/release_js.yml
  - id: openwiki-source-4d1d392666be6dfdd7a91a2e
    resource: repo://.github/workflows/release.yml
  - id: openwiki-source-8037e2358a2c4f9b2c722a11
    resource: repo://AGENTS.md
  - id: openwiki-source-25a511df9e87be406d993473
    resource: repo://js/.yarnrc.yml
  - id: openwiki-source-9daafdaa244fcf7646dfc20e
    resource: repo://js/langchain.config.js
  - id: openwiki-source-e3bc66e65fbfbbea4eb3b049
    resource: repo://js/package.json
  - id: openwiki-source-800d5dde6ae372323c1d8246
    resource: repo://js/README.md
  - id: openwiki-source-996ae130fc66ee70b5f6b533
    resource: repo://js/scripts/bump-version.js
  - id: openwiki-source-03b64c6cb17c76f85db6a961
    resource: repo://js/scripts/check-npm-version.js
  - id: openwiki-source-3ee9b13efd49305da249b47d
    resource: repo://js/scripts/check-version.js
  - id: openwiki-source-2b6420ce2922dfc65286f835
    resource: repo://js/src/code/typescript.ts
  - id: openwiki-source-0e0490f13c99adb166de7c53
    resource: repo://js/src/index.ts
  - id: openwiki-source-153debaa0f7d6cfead9b5ef8
    resource: repo://js/src/prompts/index.ts
  - id: openwiki-source-2aaf8f3b4ff5ad72ae79303e
    resource: repo://js/src/tests/llm.test.ts
  - id: openwiki-source-53ab77c903b51559b444a7a4
    resource: repo://js/vitest.config.ts
  - id: openwiki-source-52aed60196e66a1b3add3cec
    resource: repo://python/.python-version
  - id: openwiki-source-726d6d24e8914878662e4ff7
    resource: repo://python/openevals/__init__.py
  - id: openwiki-source-aa3811ee11363f49ff00d999
    resource: repo://python/openevals/code/e2b/execution.py
  - id: openwiki-source-97b282443c60a5976621cb23
    resource: repo://python/openevals/code/e2b/pyright.py
  - id: openwiki-source-a5acae1c67ee6497d2802a52
    resource: repo://python/openevals/code/mypy.py
  - id: openwiki-source-b10cc0869766ffe474969536
    resource: repo://python/openevals/code/pyright.py
  - id: openwiki-source-cb1c4dac8e80e65446606006
    resource: repo://python/openevals/graph/__init__.py
  - id: openwiki-source-0079621c8b05579c4ee269d4
    resource: repo://python/openevals/prompts/__init__.py
  - id: openwiki-source-e8ccc4222c6775a30580b26e
    resource: repo://python/pyproject.toml
  - id: openwiki-source-18f88568abbfc5332724cfc8
    resource: repo://python/README.md
  - id: openwiki-source-61c7cb50eb06a548026b6dc4
    resource: repo://python/tests/test_llm.py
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
generated: { by: "openwiki/0.9.0", at: "2026-11-22T09:30:22.580Z" }
---

OpenEvals ships one evaluator library as two peer implementations from a single repository: a Python package and a TypeScript package, both named `openevals`, published to PyPI and npm respectively. The repository is organized so the two stay synchronized — mirrored module trees, mirrored tests, one shared README from which both language READMEs are derived, and CI that builds, tests, and releases each language independently but symmetrically.

## Top-level layout

| Path | Contents | Role |
|---|---|---|
| `/python` | `openevals/` package, `tests/`, `pyproject.toml`, `uv.lock`, `.python-version` | Python implementation, managed with uv; `.python-version` pins 3.11 for local development (`requires-python >= 3.10`) |
| `/js` | `src/`, `scripts/`, `package.json`, `langchain.config.js`, `yarn.lock`, `.yarnrc.yml` | TypeScript implementation, a Yarn Berry 3.5.1 package (`nodeLinker: node-modules`) built to dual ESM/CJS |
| `/scripts` | `generate_language_readmes.py` | Derives `python/README.md` and `js/README.md` from the root README |
| `/sandbox/e2b` | `python/e2b.toml`, `python/e2b.Dockerfile`, `package.json` | E2B cloud-sandbox template used by the code-execution evaluators |
| `/.github/workflows` | Build, integration-test, release, and OpenWiki workflows, plus the shared `uv_setup` action | CI and release automation |
| `/openwiki` | This generated wiki | Maintained by the daily OpenWiki update workflow (below) |

Both package trees contain the same conceptual evaluator set — the parity invariant described next.

## The parity invariant

The core architectural rule of this repository: **every evaluator family, prompt constant, and behavior exists in both languages, in file trees that mirror one another.** `python/openevals/*` corresponds to `js/src/*` family-for-family (`exact.py`/`exact.ts`, `llm.py`/`llm.ts`, `json/`, `string/`, `trajectory/`, `code/`, `simulators/`, `prompts/`), and the test trees mirror too: `python/tests/*` against `js/src/tests/*` plus colocated per-family suites such as `js/src/trajectory/tests/` and `python/tests/trajectory/`. The shared plumbing is mirrored as well — `openevals/types.py` and `js/src/types.ts` each define the `EvaluatorResult` contract and evaluator protocols, while `openevals/utils.py` and `js/src/utils.ts` wrap raw scorer functions into LangSmith-traced evaluator calls (see [Evaluator Pipeline](evaluator-pipeline.md)).

The practical consequence: a behavior change or a new evaluator in one language generally requires the matching change in the other. [Add a New Evaluator](../workflows/add-new-evaluator.md) documents the two-sided checklist. The root README interleaves Python and TypeScript usage in paired `<details>` blocks precisely so the two implementations' examples are updated together.

### Module families

| Family | Python | TypeScript | Documented on |
|---|---|---|---|
| `llm` — LLM-as-judge engine | `openevals/llm.py` | `js/src/llm.ts` | [LLM-as-Judge Engine](llm-as-judge.md) |
| `prompts` — prebuilt prompt constants | `openevals/prompts/` | `js/src/prompts/` | [Prebuilt Prompts](../concepts/prebuilt-prompts.md) |
| `exact` / `string` | `openevals/exact.py`, `openevals/string/` | `js/src/exact.ts`, `js/src/string/` | [String & Exact Evaluators](../concepts/string-and-exact-evaluators.md) |
| `json` — JSON match evaluator | `openevals/json/match.py` | `js/src/json/match.ts` | [JSON Match Evaluator](../concepts/json-match-evaluator.md) |
| `trajectory` | `openevals/trajectory/` (`match`, `llm`, `strict`, `subset`, `superset`, `unordered`) | `js/src/trajectory/` (same set) | [Trajectory Evaluators](trajectory-evaluators.md) |
| `code` | `openevals/code/` (`base`, `llm`, `mypy`, `pyright`, `e2b/`) | `js/src/code/` (`base`, `llm`, `typescript`, `e2b/`) | [Code Evaluators](code-evaluators.md) |
| `simulators` | `openevals/simulators/` (`multiturn`, `prebuilts`) | `js/src/simulators/` (same set) | [Multiturn Simulation](multiturn-simulation.md) |
| `graph` | `openevals/graph/` — experimental | — (no JS equivalent) | [Graph Evaluators](graph-evaluators.md) |

### Known asymmetries within the parity model

- **`graph` is Python-only.** `openevals/graph/__init__.py` is marked "Evaluators built as a graph of nodes. Experimental." and has no JS counterpart.
- **The `code` family has a different internal shape.** Python splits local type-checking into `code/mypy.py` and `code/pyright.py`, both of which shell out to the CLI tools via `subprocess` and parse their output. JS replaces both with a single `code/typescript` evaluator that drives the TypeScript compiler API (`ts.createProgram`) in-process. Both languages otherwise share the same structure: a `code/base` evaluator wrapper, a `code/llm` judge derived from the LLM-as-judge engine, and `code/e2b` sandbox variants.
- **Public export surfaces differ** (next section): the JS root barrel re-exports almost everything, while Python's package root exports only three families.

## Public export surfaces

### TypeScript

`js/src/index.ts` is a root barrel that re-exports the full evaluator surface — `exactMatch`, `levenshteinDistance`, `createEmbeddingSimilarityEvaluator`, `createJsonMatchEvaluator`, `createLLMAsJudge`, `createCodeLLMAsJudge`, the simulator factories and `runMultiturnSimulation`, everything from `prompts/index.js`, everything from `trajectory/index.js`, and the shared types — plus an `__version__` constant.

The package additionally defines six subpath exports in `package.json`, mirroring the entrypoints declared in `langchain.config.js`:

| Subpath | Source entrypoint |
|---|---|
| `openevals` | `src/index.ts` |
| `openevals/llm` | `src/llm.ts` |
| `openevals/prompts` | `src/prompts/index.ts` |
| `openevals/types` | `src/types.ts` |
| `openevals/utils` | `src/utils.ts` |
| `openevals/code/typescript` | `src/code/typescript.ts` |
| `openevals/code/e2b` | `src/code/e2b/index.ts` |

`langchain.config.js` is the build configuration consumed by `@langchain/scripts`' `lc_build` tool: `yarn build` runs `lc_build --create-entrypoints --pre --tree-shaking`, which emits the per-entrypoint artifacts (`index.js`/`index.cjs`, `code/typescript.js`, `code/e2b.js`, `llm.js`, ...) listed under `files` and mapped under `exports` with both `import` and `require` conditions.

`requiresOptionalDependency: ["code/typescript", "code/e2b"]` marks the two code entrypoints as depending on packages that are **not** runtime dependencies of `openevals` itself: the `typescript` compiler is an optional peer dependency and `@e2b/code-interpreter` is a dev dependency. Consumers import those evaluators from their subpaths and install the extra dependency themselves — the README's code sections call this out explicitly ("you should import from the `openevals/code/typescript` entrypoint due to the additional required dependency", "you will need to install the official `@e2b/code-interpreter` package as a peer dependency").

### Python

The package root `openevals/__init__.py` exports only three families, each with a sync and async factory:

- `exact_match` / `exact_match_async`
- `create_llm_as_judge` / `create_async_llm_as_judge`
- `create_trajectory_match_evaluator` and `create_trajectory_llm_as_judge` (plus async variants)

Every other evaluator is reachable only from a submodule, as the README's Python examples show throughout: `from openevals.string.embedding_similarity import create_embedding_similarity_evaluator`, `from openevals.json import create_json_match_evaluator`, `from openevals.code.pyright import create_pyright_evaluator`, `from openevals.simulators import run_multiturn_simulation, create_llm_simulated_user`.

This is the most visible daily asymmetry between the languages: JS `import { createJsonMatchEvaluator } from "openevals"` works, while Python requires `from openevals.json import create_json_match_evaluator`.

Python packaging uses setuptools (`[tool.setuptools.packages.find]` with `include = ["openevals*"]`) and declares `[project.optional-dependencies]` extras — `e2b-code-interpreter` for the sandbox evaluators and `typesafe` (`langchain-typesafe`, Python >= 3.11) — mirroring the JS optional-dependency story for the same evaluators.

## Root README as the documentation source of truth

The root `README.md` (~4,600 lines) interleaves Python and TypeScript for every documented feature as paired `<details>` blocks. `scripts/generate_language_readmes.py` derives the per-package READMEs from it in three steps:

1. Remove every opposite-language `<details>` block entirely (regex over `<summary>TypeScript</summary>` or `<summary>Python</summary>`).
2. Unwrap the target language's blocks, keeping their content without the `<details>`/`<summary>` tags.
3. Collapse runs of 3+ blank lines, then write `python/README.md` and `js/README.md`.

```mermaid
flowchart LR
    R["README.md root README"] --> G["scripts/generate_language_readmes.py"]
    G -->|"keep Python blocks, strip TypeScript"| P["python/README.md"]
    G -->|"keep TypeScript blocks, strip Python"| J["js/README.md"]
```

The root README is the single documentation source; the generator splits its interleaved language blocks into the two package READMEs.

The package READMEs are derived artifacts: edit the root README and re-run the script. No CI workflow invokes the generator, so regeneration is a manual maintenance step — stale package READMEs signal an unregenerated root edit.

## E2B sandbox template

`sandbox/e2b` holds the E2B template definition backing the cloud code evaluators. `python/e2b.toml` names the template `OpenEvalsPython` (template id `v71x59lhtunu3h64sook`, with usage snippets for both the Python and JS E2B SDKs) and sets the start command to `/root/.jupyter/start-up.sh`; `python/e2b.Dockerfile` builds from `e2bdev/code-interpreter:latest` and preinstalls `uv` plus a global `pyright` — the tools the E2B evaluators look for inside the sandbox (with runtime fallback installs if missing). `sandbox/e2b/package.json` provides `@e2b/cli` for building and pushing the template.

The evaluators themselves never reference the template: factories such as `create_e2b_execution_evaluator` accept an already-created `Sandbox`/`AsyncSandbox` object. The template is an operational prerequisite — create a sandbox from `OpenEvalsPython` and pass it in. See [E2B Sandbox](../integrations/e2b-sandbox.md) and [Code Evaluators](code-evaluators.md).

## CI, releases, and the OpenWiki loop

| Workflow | Trigger | Purpose |
|---|---|---|
| `build.yml` | push / PR to main | Builds the JS package; on PRs it runs only when `js/` source files changed |
| `integration_tests.yml` | push / PR to main | Python (pytest, `ruff format --check`) and JS (vitest, `prettier --check`) integration suites, gated on changed paths, with LangSmith tracing enabled |
| `release.yml` (release-python) | push to main touching `python/pyproject.toml` | `uv build`, then publish to PyPI via trusted publishing; skips publishing when the version already exists on PyPI |
| `release_js.yml` | push to main touching `js/package.json` | `yarn build`, version checks, npm publish with OIDC |
| `openwiki-update.yml` | daily cron (`0 8 * * *`) + manual dispatch | Regenerates this wiki and opens an update PR |

Each workflow computes which language's files changed (a `grep` over `git diff --name-only origin/main HEAD`, e.g. `^python/(.*\.py|pyproject\.toml|uv\.lock)$` and `^js/(.*\.(js|ts|jsx|tsx)|package\.json|yarn\.lock)$`) and gates the matching job, so the two halves build and test independently; pushes to main run both. The suites themselves are the mirrored test trees with per-language runners: pytest with a session-wide asyncio event loop and 300-second signal-based per-test timeouts on the Python side, vitest with dotenv setup and a 120-second per-test timeout (plus the `langsmith/vitest` integration) on the JS side. See [Test Suite](../testing/test-suite.md) and [LangSmith](../integrations/langsmith.md).

The `/openwiki` directory is generated documentation, not hand-maintained source: `openwiki-update.yml` runs `openwiki code --update` and opens a PR whose staged paths are limited to `openwiki/`, `AGENTS.md`, and the workflow file itself. `AGENTS.md` positions the wiki as optional just-in-time context for agents, with source code and tests remaining authoritative. Release mechanics are covered in [Build & Release](../operations/build-and-release.md).

## Independent versioning

Versions are tracked per language and can drift:

- **JS** records the version twice — `package.json` `"version"` and `export const __version__` in `src/index.ts` — and keeps them in step with `yarn bump-version` (`js/scripts/bump-version.js` rewrites both files in one run). `scripts/check-version.js` fails the release if the two disagree, and `scripts/check-npm-version.js` refuses to publish a version not greater than the one already on npm.
- **Python** records the version solely as `version = "0.2.5"` in `pyproject.toml`; there is no in-code constant.

The release pipelines trigger on changes to those different files (above), so the two version streams move independently — currently JS 0.2.3 versus Python 0.2.5. Never assume version parity across languages when reporting or pinning.

## Related pages

- [Evaluator Pipeline](evaluator-pipeline.md) — the shared scorer-to-`EvaluatorResult` wrapping every family relies on
- [LLM-as-Judge Engine](llm-as-judge.md)
- [Prebuilt Prompts](../concepts/prebuilt-prompts.md)
- [Build & Release](../operations/build-and-release.md)
- [Add a New Evaluator](../workflows/add-new-evaluator.md)
- [Test Suite](../testing/test-suite.md)
- [Quickstart](../quickstart.md)
