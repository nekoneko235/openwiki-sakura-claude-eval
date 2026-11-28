---
type: testing
title: Test Suite & Validation Strategy
description: How the integration-only Python and JS test suites run — harness configuration and timeouts, live-provider and LangSmith requirements, shared Hub fixtures and conftest safety patches, the test-file-to-subsystem map for picking the narrowest validation, and what must pass before a change ships.
tags: [testing, pytest, vitest, integration-tests, ci, langsmith, e2b, timeouts]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-22T09:30:22.580Z
sources:
  - id: openwiki-source-9069a5dd5fbb579fbd5470ce
    resource: repo://.github/workflows/integration_tests.yml
  - id: openwiki-source-8037e2358a2c4f9b2c722a11
    resource: repo://AGENTS.md
  - id: openwiki-source-e3bc66e65fbfbbea4eb3b049
    resource: repo://js/package.json
  - id: openwiki-source-e801e35f41e3b0042bc3d1e2
    resource: repo://js/src/code/e2b/tests/execution.test.ts
  - id: openwiki-source-58b1ad961825e4a8716045da
    resource: repo://js/src/code/e2b/tests/typescript.test.ts
  - id: openwiki-source-497a1a8d6cc57d88a810c40c
    resource: repo://js/src/code/tests/extraction.test.ts
  - id: openwiki-source-949d6702b69c20dd07fbd393
    resource: repo://js/src/tests/exact.test.ts
  - id: openwiki-source-0dbc32879564803e6eb6a2d2
    resource: repo://js/src/tests/json.test.ts
  - id: openwiki-source-2aaf8f3b4ff5ad72ae79303e
    resource: repo://js/src/tests/llm.test.ts
  - id: openwiki-source-cfa2f7be0c28c6a9c1887ce5
    resource: repo://js/src/tests/multimodal.test.ts
  - id: openwiki-source-cbca7e66d5c8ad602d278399
    resource: repo://js/src/trajectory/tests/trajectory.test.ts
  - id: openwiki-source-53ab77c903b51559b444a7a4
    resource: repo://js/vitest.config.ts
  - id: openwiki-source-52aed60196e66a1b3add3cec
    resource: repo://python/.python-version
  - id: openwiki-source-e8ccc4222c6775a30580b26e
    resource: repo://python/pyproject.toml
  - id: openwiki-source-1cede1cb8dd252664a16b15c
    resource: repo://python/tests/code/e2b/test_execution.py
  - id: openwiki-source-529eb4efb19de33bf7ac4f0a
    resource: repo://python/tests/code/e2b/test_typecheck.py
  - id: openwiki-source-066bc3cc2830a295b221b9c0
    resource: repo://python/tests/code/test_extraction.py
  - id: openwiki-source-4813c6f9beb57ce16752efa8
    resource: repo://python/tests/conftest.py
  - id: openwiki-source-f8c736539f71844140201c8e
    resource: repo://python/tests/simulators/test_multiturn.py
  - id: openwiki-source-fb49c9f999a7b1278c6b6057
    resource: repo://python/tests/simulators/test_reasoning_blocks.py
  - id: openwiki-source-492c586985f80872db320a19
    resource: repo://python/tests/test_embedding_similarity.py
  - id: openwiki-source-11f8e9e01a8ffd9e190137e4
    resource: repo://python/tests/test_llm_async.py
  - id: openwiki-source-61c7cb50eb06a548026b6dc4
    resource: repo://python/tests/test_llm.py
  - id: openwiki-source-4d47d8ba03b84379acfef3d5
    resource: repo://python/tests/test_multimodal.py
  - id: openwiki-source-7b8eb6ea1016859c1cd9d5dc
    resource: repo://python/tests/trajectory/test_trajectory_input_mutation.py
  - id: openwiki-source-b406b10caa62d3ce357898ab
    resource: repo://python/tests/trajectory/test_trajectory_matcher_arg_order.py
  - id: openwiki-source-65dfc9a445fa9b60f6afe0a7
    resource: repo://python/tests/trajectory/test_trajectory.py
  - id: openwiki-source-41ea30290204ac734b99c1d5
    resource: repo://sandbox/e2b/python/e2b.Dockerfile
  - id: openwiki-source-11cf6152a72f93de8ac060db
    resource: repo://sandbox/e2b/python/e2b.toml
generated: { by: "openwiki/0.9.0", at: "2026-11-22T09:30:22.580Z" }
---

OpenEvals has no unit-only test run. Both packages ship **integration-only suites**: nearly every test constructs an evaluator and drives it against live model providers and LangSmith, because the library's product is an evaluator contract with those services. A behavior change is not "validated" until the mirrored test in each language proves it — the parity rule that governs everything on this page. The monorepo layout that makes the two suites mirror each other is described in [Repository Architecture & Language Parity](../architecture/overview.md), and the CI plumbing around them in [Build, CI, and Release Operations](../operations/build-and-release.md).

## What "integration-only" means here

- **Live model calls dominate.** The judge-engine tests run `gpt-6-luna` through both the raw OpenAI SDK and LangChain chat models; the prompt suites run `create_llm_as_judge` against provider endpoints; the multiturn simulator tests run real LangChain agents; the embedding-similarity tests call OpenAI embeddings. A failing assertion may be a model judgment, not a bug — read the full failure output before concluding the code is wrong.
- **LangSmith is part of the run.** Tests carry `@pytest.mark.langsmith` markers or `langsmith/vitest` wrappers, some drive `client.evaluate`/`aevaluate`, and the LLM tests push fixtures to LangChain Hub before pulling them. CI sets `LANGSMITH_TRACING: "true"` so every langchain call traces. See [LangSmith](../integrations/langsmith.md) for what that records.
- **Pure-logic tests exist but live in the same run.** Code-block extraction, JSON-match edge cases, trajectory matcher invariants, and reasoning-block stripping are covered by dedicated network-free tests (below). They are the narrowest validation available for those subsystems.

## Running the suites

Python (from `python/`):

```bash
uv sync
uv sync --group dev
uv run pytest tests -v --durations=20
```

CI runs exactly this (plus `uv run ruff format --check .` as a hard gate before the tests). The `-v` flag prints each test ID as it starts, so a timeout banner names the test that hung; `--durations=20` lists the slowest tests to spot ones creeping toward the limits. Note that `python/.python-version` pins 3.11 for local development while CI's matrix runs 3.13 — the workflow exports `UV_PYTHON` so uv follows the matrix interpreter.

JavaScript (from `js/`):

```bash
yarn install
yarn format:check   # prettier, hard gate
yarn test           # vitest run
```

### Environment variables

| Variable | Needed for | When missing |
|---|---|---|
| `OPENAI_API_KEY` | Nearly all judge, prompt, simulator, and embedding tests (`openai:gpt-6-luna`, `gpt-6.1-sol`, embeddings) | Tests fail |
| `LANGSMITH_API_KEY` | `Client()` usage: Hub push/pull fixtures, `evaluate`/`aevaluate` tests, experiment logging | Hub- and evaluation-dependent tests fail |
| `LANGSMITH_TRACING` | CI sets `"true"` so langchain calls trace; optional locally | Tracing off |
| `LANGSMITH_ENDPOINT`, `LANGSMITH_GATEWAY`, `LANGSMITH_GATEWAY_API_KEY` | CI LangSmith region and gateway routing; the gateway key falls back to `OPENAI_API_KEY`, which is the key CI already uses against the gateway via `OPENAI_BASE_URL` | Optional |
| `GOOGLE_API_KEY` | `google_genai:gemini` judges in the multimodal voice tests (currently skipped) | Those tests would fail if re-enabled |
| `E2B_API_KEY` | Sandbox tests in `tests/code/e2b/` and `src/code/e2b/tests/` | Tests skip (Python) / early-return (JS) |
| `CHAT_LANGCHAIN_API_KEY`, `CHAT_LANGCHAIN_ENDPOINT` | One multiturn test that drives a `langgraph_sdk` app | That test skips |

The dev dependency groups (`uv sync --group dev`, JS devDependencies) install the optional provider and sandbox packages: `langchain-anthropic`, `langchain-google-genai`, `langgraph`, `e2b-code-interpreter` / `@e2b/code-interpreter`. Current tests exercise OpenAI models almost exclusively; the Anthropic client patching in conftest (below) is prophylactic.

## Python harness

### pytest configuration (`python/pyproject.toml`)

Two settings in `[tool.pytest.ini_options]` do most of the work:

- **One session-wide asyncio event loop.** `asyncio_default_fixture_loop_scope` and `asyncio_default_test_loop_scope` are both `"session"`. Provider SDKs cache async HTTP clients process-wide; with per-test loops, a client created in one test is later used or closed on an already-closed loop. Everything async — tests and fixtures — must share the loop.
- **pytest-timeout at 300 s with the `signal` method.** The slowest tests normally take well under a minute, so any single test running longer than 5 minutes is hung. The `signal` method fails only the hung test, prints every thread's stack, and keeps the run going. A stalled model call usually fails earlier via the 90 s request timeouts from conftest; a call that ignores the signal still runs until the workflow's 20-minute job limit.

The config also sets `--import-mode=importlib` and `pythonpath = ["."]`.

### `tests/conftest.py` safety patches

conftest applies two monkey patches at import time, before any test runs.

**1. Always-notify fix for `AsyncExperimentResults` (lost-wakeup bug).** `client.aevaluate()` returns langsmith's `AsyncExperimentResults`, whose background `_process_data` task fills a results list while each `__anext__` call waits on an `asyncio.Condition` until the task adds a result or finishes. The task only notifies waiters on success — if it raises (for example after a transient LangSmith API error), nothing wakes the waiter, so `async for r in res` waits forever on an idle event loop and the exception is never raised in the test. CI hit this as the Python job stalling at ~24% on `test_embedding_similarity_aevaluate` until pytest-timeout ended the run, with the stack dump showing only the idle loop and the real error lost. conftest wraps `_process_data` so that a `finally` block always calls `notify_all()`; `__anext__` then sees the finished task and raises its actual exception, failing the test immediately with the real error.

**2. Request timeouts for provider clients.** langchain builds OpenAI and Anthropic clients with `timeout=None`, which the SDKs treat as *no timeout at all* (not their 10-minute default), so a stalled request — such as an embeddings call in `test_embedding_similarity_aevaluate` — waits forever. conftest wraps the constructors of `openai.OpenAI`/`openai.AsyncOpenAI` and `anthropic.Anthropic`/`anthropic.AsyncAnthropic`: when the caller passes no `timeout`, it injects `Timeout(90.0, connect=10.0)`. The 90 s read covers the slowest judge calls (the slowest test is ~40 s over several calls); with the SDKs' default 2 retries the worst case is ~3 × 90 s, which stays under the 300 s pytest-timeout limit. Clients created with an explicit timeout keep it.

Together with the CI job timeout these form layered hang containment:

```mermaid
flowchart TD
    subgraph PY["Python hang containment"]
        S1["stalled provider call"] --> L1["90 s request timeout injected by tests/conftest.py"]
        L1 --> F1["APITimeoutError - test fails with the real error"]
        S2["test-level hang"] --> L2["pytest-timeout 300 s signal method"]
        L2 --> F2["only the hung test fails, stacks dumped, run continues"]
        S3["hang outside tests, e.g. LangSmith upload at exit"] --> L3["20-minute job timeout"]
    end
    subgraph JSJ["JS hang containment"]
        S4["stalled test"] --> L4["vitest 120 s testTimeout"]
        S5["hang outside tests"] --> L5["15-minute job timeout"]
    end
```

*Caption: layered time bounds per language — the innermost bound fails the stalled unit with a real error; the outer bounds catch hangs the inner ones cannot see.*

### Fixtures, markers, and Hub state

- `@pytest.mark.langsmith` (often with `output_keys=["outputs"]`) opts a test into experiment logging; tests also call `t.log_inputs` / `t.log_outputs` / `t.log_reference_outputs` from `langsmith.testing`.
- **Hub-pushing fixtures.** `test_llm.py` and `test_llm_async.py` each define a session-scoped autouse `setup_prompts` fixture that pushes three prompts to LangChain Hub — `test-equality`, `equality-1-message`, and the structured `simple-equality-structured` — tolerating "may already exist" errors. Later tests `pull_prompt` them. These fixtures mutate shared Hub state; pushing is idempotent by design.
- **Sandbox fixtures.** The e2b tests build a `Sandbox("OpenEvalsPython")` fixture (function-scoped in the execution tests, module-scoped in the typecheck tests) — the cloud template maintained under `/sandbox/e2b/python` (e2b code-interpreter base image plus `uv` and `pyright`), so the pyright-in-sandbox evaluator has what it needs.

## JS harness

- `yarn test` runs `vitest run`.
- `js/vitest.config.ts` sets `setupFiles: ["dotenv/config"]` (a `.env` in `js/` is loaded at test start) and `testTimeout: 120000` — a global **120-second ceiling per test**. No test file overrides it: the e2b files set no per-file timeouts of their own, and the only per-test override in the tree is a 60 s timeout on a *skipped* `client.evaluate` test in `json.test.ts`.
- **Tests are colocated with source** in `src/**/tests` rather than a top-level tree: `src/tests` for the shared families, plus per-family suites in `src/trajectory/tests`, `src/simulators/tests`, `src/code/tests`, `src/code/e2b/tests`, and `src/string/tests`.
- **`langsmith/vitest` wrappers.** Integration tests use `ls.describe` / `ls.test`, passing a fixtures object (`{ inputs, referenceOutputs }`) whose entries become logged test data, plus `ls.logOutputs` for results. Plain vitest `describe`/`test` imports run with no LangSmith logging at all — that is the JS "quiet test" convention (see below).
- **Hub-pushing fixtures.** `llm.test.ts` pushes the same three prompts (`test-equality`, `equality-1-message`, `simple-equality-structured`) in `beforeAll` before tests pull them — a direct mirror of the Python fixture.
- **Sandbox conventions.** The e2b files create one shared `Sandbox` per file in `beforeAll` (guarded on `process.env.E2B_API_KEY`) and early-return from each test body when the key is absent — the tests pass trivially rather than being reported as skipped. Unlike the Python side they call `Sandbox.create()` with no template argument, so they run on the default sandbox rather than the pinned `OpenEvalsPython` template.
- **Skip convention.** Disabled integration paths use `describe.skip` / `test.skip`: the `LLM Judge Voice` suite in `multimodal.test.ts` and the JSON `evaluate` test in `json.test.ts`.

## Test file → subsystem map

Use this map to pick the narrowest suite that proves a change. Both columns list the mirrored test locations.

| Subsystem | Python (`python/tests/`) | JS (`js/src/**/tests`) | What the tests pin |
|---|---|---|---|
| Judge engine (LLM-as-judge) | `test_llm.py`, `test_llm_async.py` | `src/tests/llm.test.ts`, `src/tests/llm_structured_output_options.test.ts` | Raw OpenAI and LangChain judges, `init_chat_model` strings, Hub prompts, few-shot examples, custom output schemas (Pydantic / TypedDict / JSON Schema / Zod), mustache templates, continuous vs binary scoring, `structured_output_kwargs` passthrough (quiet recording-model tests) |
| JSON match | `test_json.py`, `test_json_async.py` | `src/tests/json.test.ts`, `src/tests/json_empty_records.test.ts`, `src/tests/json_same_elements_reorder.test.ts` | Per-key scores, aggregators, rubrics, list modes, `exclude_keys`, unmatched empty records, reordered `same_elements` records, error cases. See [JSON Match Evaluator](../concepts/json-match-evaluator.md) |
| Trajectory match | `trajectory/` | `src/trajectory/tests/` | Four match modes (`strict`/`unordered`/`subset`/`superset`), the matcher arg-order invariant, tool-args mode consistency, input-mutation invariants. See [Trajectory Evaluators](../architecture/trajectory-evaluators.md) |
| Trajectory LLM judge | `trajectory/test_trajectory_llm*.py` | `src/trajectory/tests/trajectory_llm.test.ts` | `system` passthrough to the scorer, prompts with and without reference |
| Code evaluators | `code/` | `src/code/tests/` | Markdown code-block extraction (quiet), code-correctness judge, local type-checking (pyright + mypy vs in-process `tsc`). See [Code Evaluators](../architecture/code-evaluators.md) |
| E2B sandboxes | `code/e2b/` | `src/code/e2b/tests/` | Execution and typecheck in the cloud sandbox, sandbox env-var propagation, template/fixture conventions |
| Multiturn simulators | `simulators/` | `src/simulators/tests/` | Sync and async runs with raw OpenAI apps and LangChain agents, fixed responses, stopping conditions, reasoning-block stripping. See [Multiturn Simulation](../architecture/multiturn-simulation.md) |
| Multimodal attachments | `test_multimodal.py` | `src/tests/multimodal.test.ts` | Attachment→content-block conversion (quiet), mocked-scorer message construction (quiet), live voice judges (skipped) |
| Prebuilt prompts | `test_rag.py`, `test_security_prompts.py`, `test_trajectory_prompts.py`, `test_correctness.py`, `test_conciseness.py`, `test_answer_relevance.py`, `test_hallucination.py`, `test_plan_adherence.py`, `test_toxicity.py` | `src/tests/rag.test.ts`, `security_prompts.test.ts`, `trajectory_prompts.test.ts`, `quality_prompts.test.ts` | Positive and negative cases per prompt constant; missing template variables raise `KeyError` (correctness, hallucination). See [Prebuilt Prompts](../concepts/prebuilt-prompts.md) |
| String & exact | `test_exact.py`, `test_levenshtein.py`, `test_embedding_similarity.py` | `src/tests/exact.test.ts`, `src/string/tests/` | Sync and async evaluators plus `client.evaluate`/`aevaluate` wiring. See [String & Exact Evaluators](../concepts/string-and-exact-evaluators.md) |

### Quiet (network-free) coverage

Several behaviors are deliberately pinned by tests that make no model or LangSmith call, so they are the narrowest — and most deterministic — validation available:

- **Markdown code-block extraction**: `code/test_extraction.py` and `code/tests/extraction.test.ts`.
- **JSON-match edge cases**: the unmatched-empty-records and reordered-`same_elements` files in both languages (`json_empty_records.test.ts`, `json_same_elements_reorder.test.ts` and their Python counterparts in `test_json.py`).
- **Trajectory matcher invariants**: `trajectory/test_trajectory_matcher_arg_order.py` and `trajectory/tests/matcher_arg_order.test.ts` pin that a custom tool-args matcher receives *output* args first in all four trajectory modes and that `tool_args_match_mode` applies consistently across modes; `trajectory/test_trajectory_input_mutation.py` pins that normalization and the match evaluators never mutate the caller's messages.
- **Reasoning-block stripping**: `simulators/test_reasoning_blocks.py` and `simulators/tests/reasoning_blocks.test.ts` pin that multiturn trajectories drop `reasoning`/`function_call` content blocks, keep tool calls, reduce reasoning-only content to an empty string, and hand the stopping condition the same cleaned trajectory.
- **Message construction with a mocked judge**: `test_multimodal.py` patches `init_chat_model` (JS uses a stub judge object) to verify the exact message shape attachments produce, without any network.

For everything else — judge behavior, prompt judgments, simulator conversations, sandbox execution — validation necessarily crosses a network, and the parity rule applies in full.

## Validation strategy before a change ships

1. **Prove it in both languages.** Behavioral changes must be verified in the Python *and* JS suites; the mirrored trees make the equivalent test findable. A change that only makes sense in one language still deserves a comment or test on the other side when behavior is shared. This is the same checklist [Add a New Evaluator](../workflows/add-new-evaluator.md) enforces for new code.
2. **Prefer the narrowest quiet test that proves the changed behavior.** If the change is pure logic, extend the network-free tests above rather than a live-model test. If it is message plumbing, use the mocked-judge pattern. Reach for a live-provider test only when the behavior genuinely depends on a model or service.
3. **Preserve complete failure output.** Run with `-v` (pytest) and read the whole assertion output — a judge disagreement often looks like a bug but is not. Never trim failure output when reporting.
4. **Format and build gates run regardless of test gating.** `ruff format --check` and `prettier --check` are hard gates in CI even on PRs whose test steps are skipped, and the JS build workflow gates packaging separately.

## CI gating summary

`.github/workflows/integration_tests.yml` runs on pushes and PRs to `main` and on manual dispatch. A `changed_files` job diffs the commit against `origin/main` (`fetch-depth: 0`) and sets two flags: Python changes are `python/**.py`, `pyproject.toml`, or `uv.lock`; JS changes are `js/**.(js|ts|jsx|tsx)`, `package.json`, or `yarn.lock`. The *test steps* run on pushes, dispatches, and PRs that either touch the language's files or carry the `release` label (a manual override forcing both suites); dependabot PRs never run tests. Install and format-check steps always run.

The Python job (3.13 matrix, `UV_PYTHON` override) has a 20-minute timeout because the suite normally takes ~6 minutes and a hung network call would otherwise run to GitHub's 6-hour default — pytest-timeout catches hangs inside a test, and the job timeout covers hangs outside tests, such as LangSmith uploading results at interpreter exit. The JS job (Node 22) has a 15-minute timeout for the same reason; vitest already bounds each test at 120 seconds. Both jobs inject the shared secret set listed above, with `LANGSMITH_TRACING: "true"`.
