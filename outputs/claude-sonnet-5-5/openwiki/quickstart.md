---
type: quickstart
title: OpenEvals Quickstart
description: Entry point for OpenEvals, a dual Python/TypeScript library of LangSmith-compatible evaluators. Covers the repo layout and routes common tasks (add an evaluator, change judge or trajectory behavior, sandbox code evaluation, release, run tests) to the right wiki page.
tags: [openevals, quickstart, overview, evaluators, langsmith, task-routing]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-22T07:28:42.307Z
sources:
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
  - id: openwiki-source-0e0490f13c99adb166de7c53
    resource: repo://js/src/index.ts
  - id: openwiki-source-726d6d24e8914878662e4ff7
    resource: repo://python/openevals/__init__.py
  - id: openwiki-source-cb1c4dac8e80e65446606006
    resource: repo://python/openevals/graph/__init__.py
  - id: openwiki-source-3854efe1f0cd1d960a92dedd
    resource: repo://python/openevals/types.py
  - id: openwiki-source-e8ccc4222c6775a30580b26e
    resource: repo://python/pyproject.toml
  - id: openwiki-source-23775c3de52f3ab95a13cb8b
    resource: repo://README.md
  - id: openwiki-source-49bdb8c13010f7cbe1786d27
    resource: repo://scripts/generate_language_readmes.py
generated: { by: "openwiki/0.9.0", at: "2026-11-22T07:28:42.307Z" }
---

# OpenEvals Quickstart

OpenEvals is a library of ready-made evaluators ("evals") for LLM applications. It is published twice, as the `openevals` package on PyPI (Python) and as `openevals` on npm (TypeScript). Both expose the same ideas: LLM-as-judge, prebuilt judge prompts, exact, Levenshtein and embedding-similarity matchers, JSON/structured-output matching, code evaluation, agent trajectory evaluation, and multiturn user simulation. Evaluators follow a LangSmith-compatible calling convention, so they can be used on their own, inside `langsmith` `evaluate`, or inside the LangSmith pytest/vitest integrations. Agent-specific evals are also in the separate `agentevals` project that the README points to.

## The evaluator contract in one minute

Every evaluator is a callable taking keyword arguments `inputs`, `outputs`, `reference_outputs` and extra `**kwargs`. It returns an `EvaluatorResult` (`key`, `score`, `comment`, `metadata`, `source_run_id`), or a list of them. A score is a `float` or `bool`. Python also has async protocol twins for these callables (`SimpleAsyncEvaluator`). Details are in [Evaluator Core](architecture/evaluator-core.md).

Typical use (Python):

```python
from openevals.llm import create_llm_as_judge
from openevals.prompts import CONCISENESS_PROMPT

evaluator = create_llm_as_judge(prompt=CONCISENESS_PROMPT, model="openai:gpt-5.6-sol")
result = evaluator(inputs="...", outputs="...")
```

The TypeScript equivalent is `createLLMAsJudge({ prompt, model })` imported from `"openevals"`. Judge evaluators need a model credential such as `OPENAI_API_KEY`.

## Repository layout

| Path | What lives there |
| --- | --- |
| `python/openevals/` | Python package built with uv and setuptools. Metadata, pytest config and the 300 s per-test timeout are in `python/pyproject.toml`. |
| `js/src/` | TypeScript package built with yarn and the LangChain scripts build. Its public surface is `js/src/index.ts`. |
| `js/langchain.config.js` | Declares the multi-entrypoint build: `index`, `code/typescript`, `code/e2b`, `llm`, `prompts`, `types`, `utils`. The code entrypoints are marked as requiring optional dependencies. |
| `sandbox/e2b/` | E2B sandbox template assets used by sandboxed code evaluators. |
| `scripts/generate_language_readmes.py` | Generates the per-language READMEs. |
| `.github/workflows/` | CI, release and wiki-update workflows. |
| `README.md` (root) | The single hand-written documentation source. |

**The root `README.md` is the source for both language READMEs.** It holds Python and TypeScript examples side by side in `<details><summary>Python</summary>` / `<details><summary>TypeScript</summary>` blocks. `scripts/generate_language_readmes.py` removes the other language's blocks and unwraps the target language's blocks to produce `python/README.md` and `js/README.md`. Edit the root file, not the generated copies.

Python's package root exports only a few names (`exact_match`, `create_llm_as_judge`, the trajectory match and trajectory LLM judge creators, each with an `_async` or `create_async_*` twin). The rest is imported from submodules such as `openevals.prompts`, `openevals.code`, `openevals.json`, `openevals.string`, `openevals.simulators` and the experimental `openevals.graph`. The TypeScript root re-exports most evaluators, the prompts, trajectory and simulator helpers and the shared types, and also exports `__version__`. Code evaluators that need optional dependencies are separate subpath exports (`openevals/code/typescript`, `openevals/code/e2b`). See [Repository Layout and Dual-Language Parity](architecture/repository-layout.md).

Python and TypeScript are meant to mirror each other, with snake_case versus camelCase names. Known differences:

- The `graph` module is Python-only and experimental ([Graph Evaluators](architecture/graph-evaluators.md)).
- Pyright and Mypy checks are Python-only, and TypeScript type-checking is TypeScript-only.
- Python has explicit async variants, while JS functions are already async.
- The two packages are versioned independently. At the time of writing `python/pyproject.toml` says 0.2.5 and `js/package.json` says 0.2.3.

## Task routing

```mermaid
flowchart TD
  Q[OpenEvals task] --> A[Add or change an evaluator]
  Q --> J[Change judge behavior]
  Q --> T[Change trajectory matching]
  Q --> C[Change code or sandbox evaluation]
  Q --> S[Change multiturn simulation]
  Q --> R[Release or CI]
  Q --> X[Run tests]
  A --> A1[workflows/adding-an-evaluator]
  J --> J1[architecture/llm-as-judge]
  T --> T1[architecture/trajectory-evaluators]
  C --> C1[architecture/code-evaluators]
  S --> S1[architecture/multiturn-simulators]
  R --> R1[operations/ci-and-release]
  X --> X1[testing/test-strategy]
```

### By task

- **Add or change an evaluator (Python and TypeScript):** start with [Adding or Changing an Evaluator in Both Languages](workflows/adding-an-evaluator.md). It covers the Python module and async variant, the JS port, exports (`js/src/index.ts`, `package.json` `exports`, `langchain.config.js` entrypoints), the README sections and tests. Then read [Evaluator Core](architecture/evaluator-core.md) for the shared contract and result normalization.
- **Change judge behavior (prompt building, schema, model handling):** [LLM-as-Judge Engine](architecture/llm-as-judge.md). Related pages are [Model Provider Integrations](integrations/model-providers.md), [Message, Trajectory and Attachment Normalization](concepts/messages-and-attachments.md) and the [Prebuilt Prompt Library](concepts/prompt-library.md). The same engine is reused by the trajectory LLM judge, the JSON-match evaluator and the code LLM judge, so changes ripple.
- **Change trajectory matching:** [Trajectory Evaluators](architecture/trajectory-evaluators.md), which covers strict, unordered, subset and superset modes, tool-args match modes and the trajectory LLM judge.
- **Change structured-data or string evaluators:** [Structured Data and String Evaluators](architecture/structured-data-and-string-evaluators.md).
- **Change code extraction, type checking or sandbox execution:** [Code Evaluators](architecture/code-evaluators.md), [E2B Sandbox Integration](integrations/e2b-sandbox.md) and the end-to-end [Evaluating LLM-Generated Code](workflows/code-evaluation.md).
- **Change multiturn simulation:** [Multiturn Simulators](architecture/multiturn-simulators.md) and the end-to-end [Simulating a Conversation and Evaluating the Trajectory](workflows/multiturn-simulation.md).
- **Work on the experimental graph evaluators (Python):** [Graph Evaluators](architecture/graph-evaluators.md).
- **LangSmith tracing, feedback keys and pytest/vitest/`evaluate` interop:** [LangSmith Integration](integrations/langsmith.md).
- **Release a package or understand CI:** [CI, Release and Versioning](operations/ci-and-release.md).
- **Edit documentation or READMEs:** [README Generation and Docs Maintenance](operations/readme-generation.md).
- **Run or write tests, lint or format:** [Test Strategy and Local Development](testing/test-strategy.md).

### Quick facts for operators

- Tests are mostly live-model integration tests, so they need provider API keys. Python uses pytest with a session-wide async event loop and a 300 s per-test timeout (`timeout_method = "signal"`). JS uses `vitest run`.
- JS quality gates in `js/package.json` are `lint` (eslint plus a `dpdm` circular-dependency check), `format:check` (prettier) and `build`.
- The Integration Tests workflow first detects whether Python or JS files changed, and runs Python integration tests on Python 3.13 with a 20-minute job limit.
- Releases are triggered by pushes to `main` that touch `python/pyproject.toml` (Python release workflow) or `js/package.json` (JS release workflow). So bumping a version file is what publishes a package.
- Optional extras: Python `e2b-code-interpreter` (sandbox execution) and `typesafe`. In JS, `@e2b/code-interpreter` is a dev dependency and `typescript` is an optional peer dependency.

## Where things sit in the architecture

1. **Contract and runner:** [Evaluator Core](architecture/evaluator-core.md) defines the result shape and the wrapper that adds LangSmith tracing and normalizes scores.
2. **Judge engine:** [LLM-as-Judge Engine](architecture/llm-as-judge.md) turns prompts and models into evaluators.
3. **Specialized evaluators:** string and structured-data, trajectory, code and graph evaluators sit on top of the contract, and several reuse the judge engine.
4. **Orchestration:** multiturn simulators produce trajectories that the evaluators then score.
5. **Delivery:** the monorepo build, READMEs, CI and release workflows.

Treat source code and tests as authoritative when this wiki and the repo disagree.
