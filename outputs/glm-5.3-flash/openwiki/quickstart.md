---
type: quickstart
title: OpenEvals Wiki Quickstart
description: Entry point for coding agents working in the langchain-ai/openevals monorepo — what the library is, minimal local setup for the Python and TypeScript packages, how to run the integration-only test suites, and a task-routing map into the rest of the wiki.
tags: [quickstart, setup, onboarding, python, typescript, uv, yarn, testing, task-routing]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-22T09:30:22.580Z
sources:
  - id: openwiki-source-9069a5dd5fbb579fbd5470ce
    resource: repo://.github/workflows/integration_tests.yml
  - id: openwiki-source-625291c113f5f63dc5c85aa2
    resource: repo://.github/workflows/release_js.yml
  - id: openwiki-source-4d1d392666be6dfdd7a91a2e
    resource: repo://.github/workflows/release.yml
  - id: openwiki-source-8037e2358a2c4f9b2c722a11
    resource: repo://AGENTS.md
  - id: openwiki-source-25a511df9e87be406d993473
    resource: repo://js/.yarnrc.yml
  - id: openwiki-source-e3bc66e65fbfbbea4eb3b049
    resource: repo://js/package.json
  - id: openwiki-source-996ae130fc66ee70b5f6b533
    resource: repo://js/scripts/bump-version.js
  - id: openwiki-source-2b6420ce2922dfc65286f835
    resource: repo://js/src/code/typescript.ts
  - id: openwiki-source-0e0490f13c99adb166de7c53
    resource: repo://js/src/index.ts
  - id: openwiki-source-153debaa0f7d6cfead9b5ef8
    resource: repo://js/src/prompts/index.ts
  - id: openwiki-source-b6269ab2afc11cabf0cdfd9e
    resource: repo://js/src/simulators/multiturn.ts
  - id: openwiki-source-949d6702b69c20dd07fbd393
    resource: repo://js/src/tests/exact.test.ts
  - id: openwiki-source-17fff406a15b557656abe6c0
    resource: repo://js/src/types.ts
  - id: openwiki-source-c4e0ecc58f7caefd307f814b
    resource: repo://js/src/utils.ts
  - id: openwiki-source-53ab77c903b51559b444a7a4
    resource: repo://js/vitest.config.ts
  - id: openwiki-source-aa3811ee11363f49ff00d999
    resource: repo://python/openevals/code/e2b/execution.py
  - id: openwiki-source-a5acae1c67ee6497d2802a52
    resource: repo://python/openevals/code/mypy.py
  - id: openwiki-source-2802349e073a7a80e82b45b8
    resource: repo://python/openevals/exact.py
  - id: openwiki-source-cb1c4dac8e80e65446606006
    resource: repo://python/openevals/graph/__init__.py
  - id: openwiki-source-0079621c8b05579c4ee269d4
    resource: repo://python/openevals/prompts/__init__.py
  - id: openwiki-source-b82241be4f03a6aa88828cdc
    resource: repo://python/openevals/simulators/__init__.py
  - id: openwiki-source-5183258802b8a4ebaf5c7dc1
    resource: repo://python/openevals/simulators/multiturn.py
  - id: openwiki-source-3854efe1f0cd1d960a92dedd
    resource: repo://python/openevals/types.py
  - id: openwiki-source-424ce989937a1f0807026789
    resource: repo://python/openevals/utils.py
  - id: openwiki-source-e8ccc4222c6775a30580b26e
    resource: repo://python/pyproject.toml
  - id: openwiki-source-1cede1cb8dd252664a16b15c
    resource: repo://python/tests/code/e2b/test_execution.py
  - id: openwiki-source-61c7cb50eb06a548026b6dc4
    resource: repo://python/tests/test_llm.py
  - id: openwiki-source-23775c3de52f3ab95a13cb8b
    resource: repo://README.md
  - id: openwiki-source-49bdb8c13010f7cbe1786d27
    resource: repo://scripts/generate_language_readmes.py
generated: { by: "openwiki/0.9.0", at: "2026-11-22T09:30:22.580Z" }
---

OpenEvals (`langchain-ai/openevals`) is a monorepo containing one library of open-source evaluators for LLM applications, published twice: as `openevals` on PyPI (source in `/python`, managed with [uv](https://docs.astral.sh/uv/)) and as `openevals` on npm (source in `/js`, a Yarn 3 Berry package). Every evaluator family exists in both languages; the architecture behind that parity is documented in [Repository Architecture & Language Parity](architecture/overview.md).

Evaluators judge LLM application outputs: LLM-as-judge prompts, deterministic string comparators, JSON/structured-output comparison, agent-trajectory matching, static code analysis, sandboxed code execution, and a multiturn conversation simulator. A minimal end-to-end example from the root README:

```python
from openevals.llm import create_llm_as_judge
from openevals.prompts import CONCISENESS_PROMPT

conciseness_evaluator = create_llm_as_judge(
    prompt=CONCISENESS_PROMPT,   # a plain f-string
    model="openai:gpt-5.6-sol",
)

eval_result = conciseness_evaluator(
    inputs="How is the weather in San Francisco?",
    outputs="Thanks for asking! The current weather in San Francisco is sunny and 90 degrees.",
)
# {'key': 'score', 'score': False, 'comment': '...'}
```

The TypeScript mirror is `import { createLLMAsJudge, CONCISENESS_PROMPT } from "openevals"` with the same call shape.

## Local setup

Both packages are self-contained; set up only the language you are changing.

**Python (`/python`, uv)**

```bash
cd python
uv sync              # runtime dependencies
uv sync --group dev  # add pytest, ruff, mypy, pyright, e2b, provider SDKs, etc.
```

CI does exactly this (`uv venv`, `uv sync`, `uv sync --group dev`, then `uv run pytest tests -v --durations=20`). Local dev targets Python 3.11 (`.python-version`); the package supports `>=3.10`.

**TypeScript (`/js`, Yarn 3 Berry)**

```bash
cd js
yarn install
```

Scripts you will actually run: `yarn test` (vitest), `yarn lint` (ESLint + `dpdm` circular-dependency check), `yarn format:check` (prettier), `yarn build` (`lc_build --create-entrypoints --pre --tree-shaking`, dual ESM/CJS).

**Credentials are required for tests.** There is no unit-test tier: both suites are integration-only, exercising live judge models and (for the code-e2b suites) a real E2B sandbox. Before running tests, export at minimum:

- `OPENAI_API_KEY` — judge models throughout the suites (`openai:gpt-5.6-sol` in examples; CI routes via `OPENAI_BASE_URL`/`LANGSMITH_GATEWAY` secrets)
- `LANGSMITH_API_KEY` — LangSmith tracing/feedback; CI sets `LANGSMITH_TRACING=true` and tests run under `@pytest.mark.langsmith` / `langsmith/vitest` contexts
- `GOOGLE_API_KEY` — Google model tests
- `E2B_API_KEY` — sandbox tests are `@pytest.mark.skipif`-gated on it in Python; without it those tests are skipped rather than failed

Failures in a fresh environment are almost always missing credentials, not code bugs. See [Test Suite & Validation Strategy](testing/test-suite.md) for the full contract, timeouts, and safety patches.

## The 60-second mental model

- **Evaluator interface.** Every evaluator is a callable taking (a subset of) `inputs`, `outputs`, `reference_outputs` and returning an `EvaluatorResult` (`{key, score, comment, ...}`) or a list of them. Configuration goes through `create_<name>` factory functions; Python async variants are named `create_async_*` or `*_async`.
- **Pipeline.** A factory builds a *scorer*; the shared wrappers (`_run_evaluator`/`_arun_evaluator` in Python, `_runEvaluator` in JS) run it inside a LangSmith `traceable`/`wrapEvaluator` span, normalize the raw score (bool/number, `(score, comment)` tuple, or dict of keys) into `EvaluatorResult`s, and auto-log feedback when running under LangSmith's pytest/vitest test context. [Evaluator Pipeline](architecture/evaluator-pipeline.md) has the details.
- **Custom evaluators** need nothing from this repo: a factory returning such a callable, optionally wrapped in `_run_evaluator` for LangSmith logging (the README's "Creating your own" section shows the canonical `create_regex_evaluator` example).

<!-- openwiki: mermaid parse failed and this diagram was converted to a text fence so it does not break rendering. Fix the diagram source and restore the mermaid fence. Parser error: Heuristic: an unescaped angle bracket inside a label breaks rendering; rephrase the label. -->
```text
flowchart LR
    A["create_llm_as_judge(...)<br/>(or any create_* factory)"] --> B["scorer function"]
    B --> C{"run context"}
    C -- "LangSmith test case" --> D["wrapEvaluator / trace_feedback<br/>+ automatic feedback logging"]
    C -- "standalone" --> E["traceable run"]
    D --> F["EvaluatorResult<br/>key, score, comment"]
    E --> F
```

How a factory call becomes a traced, feedback-logging evaluator in both standalone and test contexts.

## Where to go next

| Task | Start here |
|---|---|
| Understand the repo layout / language parity rules | [Repository Architecture & Language Parity](architecture/overview.md) |
| Add or modify an evaluator, keep both languages in sync | [Workflow: Adding or Modifying an Evaluator](workflows/add-new-evaluator.md) |
| Understand the factory → scorer → `EvaluatorResult` flow, or build a custom evaluator | [Evaluator Pipeline: Factory, Scorer, Result](architecture/evaluator-pipeline.md) |
| Change judge prompts, scoring schemas, few-shot examples, or model selection | [LLM-as-Judge Engine](architecture/llm-as-judge.md) |
| Add/edit a prebuilt prompt constant (`openevals/prompts`) | [Prebuilt Prompt Registry](concepts/prebuilt-prompts.md) |
| Touch exact match, Levenshtein, or embedding similarity | [Deterministic Evaluators: Exact, Levenshtein, Embeddings](concepts/string-and-exact-evaluators.md) |
| Touch structured-output / JSON scoring, rubrics, list matching | [JSON Match Evaluator](concepts/json-match-evaluator.md) |
| Touch trajectory match modes or tool-args matching | [Trajectory Evaluators](architecture/trajectory-evaluators.md) |
| Touch static analyzers, code LLM judges, or sandbox type-checking | [Code Evaluators (Static, LLM, Sandboxed)](architecture/code-evaluators.md) |
| Touch sandbox lifecycle, command chains, or the `OpenEvalsPython` template | [E2B Sandbox Integration](integrations/e2b-sandbox.md) |
| Touch `run_multiturn_simulation`, simulated users, or stopping conditions | [Multiturn Simulation Engine](architecture/multiturn-simulation.md) |
| Touch the experimental `openevals.graph` module (Python-only) | [Graph Evaluators (Python, Experimental)](architecture/graph-evaluators.md) |
| Debug LangSmith tracing, feedback keys, or CI env vars | [LangSmith Integration](integrations/langsmith.md) |
| Run, extend, or debug the test suites; timeout/fixture behavior | [Test Suite & Validation Strategy](testing/test-suite.md) |
| Bump versions, publish to PyPI/npm, or trace CI gating | [Build, CI, and Release Operations](operations/build-and-release.md) |

## Conventions that override instinct

1. **Source and tests are authoritative.** Per `AGENTS.md`, treat source code and tests as the source of truth; wiki pages are generated context. Prefer narrow validation that proves the changed behavior.
2. **Do not hand-edit generated pages** (this wiki, and `python/README.md`/`js/README.md`). The per-package READMEs are derived from the root `README.md` by `scripts/generate_language_readmes.py` — edit the root README's paired `<details><summary>Python</summary>…<details><summary>TypeScript</summary>` blocks, then rerun `python scripts/generate_language_readmes.py`. No CI workflow regenerates them, so a package README lagging behind the root README means an unregenerated edit. The generated `openwiki/` pages are refreshed by the daily `openwiki-update.yml` workflow, not by hand.
3. **Parity is the invariant.** A behavior change in one language generally needs the matching change in the other; `python/openevals/*` mirrors `js/src/*` family-for-family. The deliberate asymmetries: `openevals/graph` is Python-only, and Python's `code/mypy`/`code/pyright` subprocess evaluators have no JS counterpart (JS uses the in-process TypeScript compiler).
4. **Validation before shipping.** Format checks gate CI (`uv run ruff format --check .` for Python, `yarn format:check` for JS) alongside the integration suites. Run the narrowest suite touching your change; see [Test Suite & Validation Strategy](testing/test-suite.md).

## Versioning and releases

Each language versions and releases independently: Python 0.2.5 in `python/pyproject.toml`, JS 0.2.3 in `js/package.json` (mirrored into `js/src/index.ts`'s `__version__`). Pushes to `main` that touch `python/pyproject.toml` or `js/package.json` trigger the respective release workflow, which builds, checks the version against the registry, and publishes only if the version is new. Full mechanics in [Build, CI, and Release Operations](operations/build-and-release.md).

## Related pages

- [Evaluator Pipeline: Factory, Scorer, Result](architecture/evaluator-pipeline.md) — the core abstraction every evaluator shares
- [Repository Architecture & Language Parity](architecture/overview.md) — monorepo layout and the parity invariant
- [Build, CI, and Release Operations](operations/build-and-release.md) — packaging, CI gating, publishing
- [Test Suite & Validation Strategy](testing/test-suite.md) — running and reasoning about the integration suites
