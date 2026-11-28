---
type: "Guide"
title: "OpenWiki Quickstart: Navigating the OpenEvals Code Wiki"
description: "Task-routing entry point for the OpenEvals wiki: explains that the repository ships two parallel implementations of one evaluator library (Python in /python/openevals, TypeScript in /js/src), fixes the four-word vocabulary the rest of the wiki assumes, and maps each reader intent to the one or two pages that answer it."
tags: [quickstart, navigation, openevals, evaluators, python, typescript, parity, langsmith]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-22T06:35:55.214Z
sources:
  - id: openwiki-source-8037e2358a2c4f9b2c722a11
    resource: repo://AGENTS.md
  - id: openwiki-source-9daafdaa244fcf7646dfc20e
    resource: repo://js/langchain.config.js
  - id: openwiki-source-e3bc66e65fbfbbea4eb3b049
    resource: repo://js/package.json
  - id: openwiki-source-3ee9b13efd49305da249b47d
    resource: repo://js/scripts/check-version.js
  - id: openwiki-source-74457646dd1ab81372175dfb
    resource: repo://js/src/exact.ts
  - id: openwiki-source-0e0490f13c99adb166de7c53
    resource: repo://js/src/index.ts
  - id: openwiki-source-60325918b9045838d8f3fef0
    resource: repo://js/src/json/match.ts
  - id: openwiki-source-2aaf8f3b4ff5ad72ae79303e
    resource: repo://js/src/tests/llm.test.ts
  - id: openwiki-source-17fff406a15b557656abe6c0
    resource: repo://js/src/types.ts
  - id: openwiki-source-c4e0ecc58f7caefd307f814b
    resource: repo://js/src/utils.ts
  - id: openwiki-source-726d6d24e8914878662e4ff7
    resource: repo://python/openevals/__init__.py
  - id: openwiki-source-3944d20d3924cf4d6a43a4d7
    resource: repo://python/openevals/code/llm.py
  - id: openwiki-source-2802349e073a7a80e82b45b8
    resource: repo://python/openevals/exact.py
  - id: openwiki-source-0706541521e88069af0ceb62
    resource: repo://python/openevals/json/match.py
  - id: openwiki-source-7cabe090296a92425b0401ed
    resource: repo://python/openevals/llm.py
  - id: openwiki-source-cc7fb9f584aca139cb62c72c
    resource: repo://python/openevals/trajectory/llm.py
  - id: openwiki-source-3854efe1f0cd1d960a92dedd
    resource: repo://python/openevals/types.py
  - id: openwiki-source-424ce989937a1f0807026789
    resource: repo://python/openevals/utils.py
  - id: openwiki-source-e8ccc4222c6775a30580b26e
    resource: repo://python/pyproject.toml
  - id: openwiki-source-23775c3de52f3ab95a13cb8b
    resource: repo://README.md
  - id: openwiki-source-49bdb8c13010f7cbe1786d27
    resource: repo://scripts/generate_language_readmes.py
generated: { by: "openwiki/0.9.0", at: "2026-11-22T06:35:55.214Z" }
---

# OpenWiki Quickstart: Navigating the OpenEvals Code Wiki

OpenEvals is a **two-language library of evaluators for LLM applications**, not an application: it publishes `openevals` on PyPI from [`python/`](../python/pyproject.toml) and `openevals` on npm from [`js/`](../js/package.json) — same name, same design, two independently versioned implementations that are intentionally parallel and are expected to stay in sync. Nothing in the tree is a runtime service or a CLI; the code you read here is a set of factories that take a prompt and a model (or a hand-written comparator) and return a callable you call from your own test suite, script, or LangSmith experiment. That shape drives everything else: there is no application loop, only layers — prompt strings, a judge core, domain evaluators, and an export surface — and the fastest way to be productive is to pick the layer your task lives in rather than reading files alphabetically.

## The two packages

| | Python | TypeScript |
| --- | --- | --- |
| Distribution | PyPI `openevals`, version `0.2.5` | npm `openevals`, version `0.2.3` |
| Source root | [`python/openevals/`](../python/openevals/__init__.py) | [`js/src/`](../js/src/index.ts) |
| Tests | `python/tests/` (pytest) | colocated `tests/` folders plus shared suites, e.g. [`js/src/tests`](../js/src/tests/llm.test.ts) (vitest) |
| Root export style | curated barrier: eight names in `__init__.py` | aggregate barrel re-exporting prompts, trajectory, simulators, types |

The versions differ on purpose — each package releases on its own workflow — so "make the change in both trees" does not mean "one release". [Repository Architecture Overview](architecture/overview.md) maps directories to responsibilities; [Python/TypeScript Parity](architecture/parity-between-languages.md) is the translation table when you only know one side.

## Vocabulary the rest of the wiki assumes

Four words recur on every page, and most confusion in this repo comes from conflating two of them:

| Term | What it is | Where it lives |
| --- | --- | --- |
| **Scorer** | The function that actually produces a score: a pure comparator, or an LLM call plus schema parsing. | `_create_llm_as_judge_scorer` / `_createLLMAsJudgeScorer` in `llm.py`/`llm.ts`; hand-written in `exact`, `string`, `json`, `trajectory`. |
| **Evaluator** | A factory-produced callable that accepts `inputs` / `outputs` / `reference_outputs` (plus arbitrary extras) and returns one `EvaluatorResult` or a list. TypeScript evaluators spell the reference argument `referenceOutputs`. | `create_llm_as_judge`, `createLLMAsJudge`, `create_json_match_evaluator`, `createTrajectoryMatchEvaluator`, … |
| **Feedback key** | The `key` on the result — the name the score is logged under in LangSmith. Same default string in both languages. | Every runtime-wrapper call site; see [Evaluator Runtime](architecture/evaluator-runtime.md). |
| **Reference outputs** | The ground truth handed to reference-dependent evaluators. Optional at the protocol level; required at runtime by every scorer that compares against it — `exact_match` and `exactMatch` raise when it is missing. | `SimpleEvaluator` in [`types.py`](../python/openevals/types.py) / [`types.ts`](../js/src/types.ts); guards in [`exact.py`](../python/openevals/exact.py) and [`exact.ts`](../js/src/exact.ts). |

One runtime detail is worth internalizing before you read any evaluator: no scorer builds a result dict by hand. Everything funnels through `_run_evaluator` / `_arun_evaluator` in Python and `_runEvaluator` in TypeScript, which normalizes the score shape, stamps the trace, and logs feedback under the feedback key when a LangSmith test case is active ([`python/openevals/utils.py`](../python/openevals/utils.py), [`js/src/utils.ts`](../js/src/utils.ts)). Details and the accepted score shapes are in [Evaluator Runtime](architecture/evaluator-runtime.md).

## Which language am I changing?

A quick decision hint, because the two trees are shaped differently:

- **Python** — source under [`/python/openevals`](../python/openevals/__init__.py), tests under `/python/tests` (e.g. [`test_llm.py`](../python/tests/test_llm.py)), packaging in [`/python/pyproject.toml`](../python/pyproject.toml). Public surface is the module tree: what you can import is what is on disk, and each subpackage's `__init__.py` decides whether it is re-exported.
- **TypeScript** — source under [`/js/src`](../js/src/index.ts), packaging split between [`/js/package.json`](../js/package.json) (`exports`, `files`) and [`/js/langchain.config.js`](../js/langchain.config.js) (entrypoints, optional-dependency gating). A new module is not importable until it is wired into both files, so packaging is part of the change rather than a follow-up.
- **Docs** — [`/README.md`](../README.md) is the single source of truth for both languages; it is written with `<details><summary>Python</summary>` / `<details><summary>TypeScript</summary>` pairs so it can be split mechanically. [`python/README.md`](../python/README.md) and [`js/README.md`](../js/README.md) are **generated** from it by [`scripts/generate_language_readmes.py`](../scripts/generate_language_readmes.py) — edit the root file and re-run the script from the repository root (no arguments); no CI job does it for you. Hand edits to the generated READMEs are lost, and both are build inputs, so a stale one ships as stale package metadata.

## Task-routing map

```mermaid
flowchart TD
    Q["What do you need to do?"]
    Q --> U["Understand the design"]
    U --> U1["architecture/overview.md"]
    U --> U2["architecture/evaluator-runtime.md"]
    Q --> J["Build or tune an LLM judge"]
    J --> J1["architecture/llm-as-judge.md"]
    J --> J2["architecture/prompt-library.md"]
    Q --> D["Score a specific artifact"]
    D --> D1["architecture/structured-output-matching.md"]
    D --> D2["architecture/code-evaluation.md"]
    D --> D3["architecture/trajectory-evaluation.md"]
    D --> D4["architecture/multiturn-simulation.md"]
    D --> D5["architecture/graph-evaluators.md - Python only"]
    Q --> I["Integrate with the outside world"]
    I --> I1["integrations/langsmith-tracing.md"]
    I --> I2["integrations/model-providers.md"]
    I --> I3["integrations/e2b-sandboxes.md"]
    Q --> C["Change the library"]
    C --> C1["workflows/adding-an-evaluator.md"]
    C --> C2["architecture/parity-between-languages.md"]
    C --> C3["testing/test-strategy.md"]
    Q --> S["Ship and operate"]
    S --> S1["operations/build-and-release.md"]
    S --> S2["operations/ci-and-docs-automation.md"]
```

The routing map from intent to domain to the page that owns it; clickable links for each node are in the table below.

| If your question is… | Read |
| --- | --- |
| "What is in this repository, and where does capability X live in each language?" | [Repository Architecture Overview](architecture/overview.md) |
| "How does a scorer become an `EvaluatorResult`, and what shapes may a scorer return?" | [Evaluator Runtime](architecture/evaluator-runtime.md) |
| "How do I build a judge — prompt forms, score schema, continuous or choice scores, custom output schema, model backends?" | [LLM as Judge Internals](architecture/llm-as-judge.md) |
| "Which prebuilt prompts exist, and what placeholders do they expect?" | [Prebuilt Prompt Library](architecture/prompt-library.md) |
| "How do I score extraction or tool-call JSON, per key, with rubric-graded keys and list matching modes?" | [Structured Output Matching](architecture/structured-output-matching.md) |
| "How do I evaluate generated code — extraction strategy, local type checkers, LLM code judge?" | [Code Evaluation](architecture/code-evaluation.md) |
| "How do I run code or type-check inside an E2B sandbox?" | [E2B Sandbox Integration](integrations/e2b-sandboxes.md) — plus the "sandboxed code" half of [Code Evaluation](architecture/code-evaluation.md) |
| "How do I match agent trajectories, tool arguments, or judge a trajectory?" | [Agent Trajectory Evaluation](architecture/trajectory-evaluation.md) |
| "How do I generate conversations to evaluate — simulated users, turn loop, trajectory reduction?" | [Multiturn Simulation](architecture/multiturn-simulation.md) |
| "What is the experimental graph-of-nodes evaluator DSL?" | [Graph Evaluators](architecture/graph-evaluators.md) (Python only) |
| "How do I translate a change from one language to the other — casing, async twins, capability gaps?" | [Python/TypeScript Parity](architecture/parity-between-languages.md) |
| "How do evaluators attach to LangSmith — traceable wrappers, feedback logging, `source_run_id`?" | [LangSmith Integration](integrations/langsmith-tracing.md) |
| "How do models enter the system — model strings, provider prefixes, the OpenAI-compatible client, embeddings?" | [Model Provider Integration](integrations/model-providers.md) |
| "What is the end-to-end recipe for adding or changing an evaluator?" | [Adding or Changing an Evaluator](workflows/adding-an-evaluator.md) |
| "How do I author pytest or vitest suites and run `evaluate()` over a dataset?" | [Running Evaluators as LangSmith Tests and Experiments](workflows/evaluating-in-langsmith.md) |
| "Where are the tests, what runs live models, and how do the harnesses differ?" | [Test Strategy](testing/test-strategy.md) |
| "How do I build and release a package, and why must `__version__` match `package.json`?" | [Build, Versioning, and Release Operations](operations/build-and-release.md) |
| "Which CI jobs run on my change, and how are the wiki and READMEs regenerated?" | [CI and Docs Automation](operations/ci-and-docs-automation.md) |

Two reading orders work well: for a consumer, *overview → llm-as-judge → prompt-library → evaluating-in-langsmith*; for a contributor, *overview → evaluator-runtime → parity-between-languages → adding-an-evaluator → test-strategy*.

## Source code and tests are authoritative

These pages are a map, not a specification. When prose here disagrees with the implementation, **trust the implementation** — and treat the disagreement as a documentation defect worth noting rather than silently rewriting the narrative to match a guess. The same rule is written into [`AGENTS.md`](../AGENTS.md), which also designates this page as the documented fallback entry point when OpenWiki retrieval tools are unavailable:

> - If the retrieval tools are unavailable, read `openwiki/quickstart.md` and follow its links to the relevant pages.
> - Treat source code and tests as authoritative.

Practically, that means: signatures and defaults from [`llm.py`](../python/openevals/llm.py) / [`llm.ts`](../js/src/llm.ts) and the `types` modules; behavior from the scorers themselves; and expected behavior from `python/tests/` and the colocated `tests/` folders, which encode the assertions (including field-presence differences — Python's `EvaluatorResult` declares `comment` and `metadata` as always present, TypeScript's leaves them optional). Where a claim cannot be grounded in code or a test, it belongs in a review note, not in a page.
