---
type: testing guide
title: Test Strategy and Local Development
description: How openevals tests are organized and run in Python (pytest + LangSmith integration, session event loop, timeouts) and JS (vitest), which lint/format/type tools exist, required API keys, and where tests for each area live.
tags: [testing, pytest, vitest, langsmith, ci, linting, local-development]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-22T07:28:42.307Z
sources:
  - id: openwiki-source-9069a5dd5fbb579fbd5470ce
    resource: repo://.github/workflows/integration_tests.yml
  - id: openwiki-source-bac1cd526f41e38cd57314b9
    resource: repo://js/.eslintrc.cjs
  - id: openwiki-source-e3bc66e65fbfbbea4eb3b049
    resource: repo://js/package.json
  - id: openwiki-source-e801e35f41e3b0042bc3d1e2
    resource: repo://js/src/code/e2b/tests/execution.test.ts
  - id: openwiki-source-bafbe30a3dcede648e78b6b5
    resource: repo://js/src/string/tests/levenshtein.test.ts
  - id: openwiki-source-2aaf8f3b4ff5ad72ae79303e
    resource: repo://js/src/tests/llm.test.ts
  - id: openwiki-source-cbca7e66d5c8ad602d278399
    resource: repo://js/src/trajectory/tests/trajectory.test.ts
  - id: openwiki-source-53ab77c903b51559b444a7a4
    resource: repo://js/vitest.config.ts
  - id: openwiki-source-e8ccc4222c6775a30580b26e
    resource: repo://python/pyproject.toml
  - id: openwiki-source-1cede1cb8dd252664a16b15c
    resource: repo://python/tests/code/e2b/test_execution.py
  - id: openwiki-source-4813c6f9beb57ce16752efa8
    resource: repo://python/tests/conftest.py
  - id: openwiki-source-f655279128c52ad3290d7858
    resource: repo://python/tests/test_exact.py
  - id: openwiki-source-11f8e9e01a8ffd9e190137e4
    resource: repo://python/tests/test_llm_async.py
  - id: openwiki-source-61c7cb50eb06a548026b6dc4
    resource: repo://python/tests/test_llm.py
  - id: openwiki-source-d4057e918223e6fa34a3c0ea
    resource: repo://python/tests/trajectory/test_trajectory_async.py
generated: { by: "openwiki/0.9.0", at: "2026-11-22T07:28:42.307Z" }
---

# Test Strategy and Local Development

openevals is tested almost entirely with **integration-style tests**: most tests call real evaluators, many of which call live LLM providers, and report results to LangSmith. There is no mocked-model unit-test layer to speak of. Pure-logic evaluators (exact match, Levenshtein, JSON matching, trajectory matching) are tested the same way for uniformity, so they also run under the LangSmith test integration. The two language implementations are tested separately, in `python/` and `js/`, and run as independent jobs in CI (see [CI and Release](../operations/ci-and-release.md)).

## Required environment

Tests read credentials from the environment. Locally they come from a `.env` file: Python uses `pytest-dotenv` (a dev dependency), and JS loads `dotenv/config` through vitest `setupFiles`. CI passes these secrets (`.github/workflows/integration_tests.yml`):

| Variable | Used for |
| --- | --- |
| `LANGSMITH_API_KEY`, `LANGSMITH_ENDPOINT` | Uploading test and experiment results; pushing and pulling prompts in the Hub |
| `LANGSMITH_TRACING=true` | Tracing during tests (set in CI) |
| `OPENAI_API_KEY`, `OPENAI_BASE_URL` | Default judge model (`openai:` models) and embeddings |
| `GOOGLE_API_KEY` | Multimodal tests that use `google_genai:gemini-*` (Python) or `google-genai:gemini-*` (JS) |
| `LANGSMITH_GATEWAY`, `LANGSMITH_GATEWAY_API_KEY` | Optional routing through a gateway. CI falls back to `OPENAI_API_KEY` when the gateway key is unset |
| `ANTHROPIC_API_KEY` | Python E2B agent-based tests (asserted in `python/tests/code/e2b/test_execution.py`) |
| `E2B_API_KEY` | E2B sandbox tests |

E2B tests are **opt-in**: Python guards them with `@pytest.mark.skipif(os.environ.get("E2B_API_KEY") is None, ...)`, and the JS E2B tests check `process.env.E2B_API_KEY` and bail out when it is missing. CI does not pass an E2B key, so these tests are skipped there. See [E2B Sandbox](../integrations/e2b-sandbox.md).

## Python (pytest)

### Running

```bash
cd python
uv sync --group dev            # dev group: pytest, pytest-asyncio, pytest-dotenv, pytest-timeout, ruff, mypy, pyright, provider SDKs
uv run pytest tests -v --durations=20   # what CI runs
uv run pytest tests/test_exact.py       # a single file
uv run ruff format --check .            # CI formatting gate
uv run ruff format .                    # fix formatting
uv run mypy openevals                   # optional type check; mypy/pyright are dev deps with no repo config
```

`python/.python-version` pins 3.11 for local development, while CI runs Python 3.13 and sets `UV_PYTHON` so `uv` uses the matrix interpreter instead of the pin. The package supports `>=3.10`.

### LangSmith pytest integration

Test functions are decorated with `@pytest.mark.langsmith` (sometimes with arguments such as `output_keys=["outputs"]`), which makes each test a LangSmith example and logs inputs, outputs, and evaluator feedback. Async tests stack `@pytest.mark.asyncio` on top, for example `test_exact_matcher_async` in `python/tests/test_exact.py`.

Some tests instead call `Client().evaluate(...)` or `await Client().aevaluate(...)` with `data="json"` and the evaluator under test. They check that the evaluator works as a LangSmith experiment evaluator and that every result carries a score.

Prompt-dependent suites (`test_llm.py`, `test_llm_async.py`) include a session-scoped autouse fixture, `setup_prompts`. It pushes fixture prompts such as `test-equality`, `equality-1-message`, and a structured equality prompt to the LangSmith Hub before the tests run. It tolerates "already exists" errors, so these tests need a working `LANGSMITH_API_KEY`.

### Config in `pyproject.toml`

`[tool.pytest.ini_options]` sets:

- `--import-mode=importlib` and `pythonpath = ["."]`, so tests import `openevals` from the working tree.
- `asyncio_default_fixture_loop_scope` and `asyncio_default_test_loop_scope` both set to `"session"`. All async tests and fixtures share one event loop. Provider SDKs cache async HTTP clients process-wide, so per-test loops would leave a client bound to an already-closed loop.
- `timeout = 300` with `timeout_method = "signal"`. A single test that runs over 5 minutes is failed, every thread's stack is dumped, and the run continues. A call that ignores the signal is still bounded by the CI job's 20-minute limit.

### `conftest.py` workarounds

`python/tests/conftest.py` is imported for every Python test and patches two hang sources.

1. **Lost-wakeup in `AsyncExperimentResults`.** `client.aevaluate()` returns an object whose background `_process_data` task fills a results list. Waiters sleep on an `asyncio.Condition`, but the task notifies them only on success. After a transient LangSmith API error the consumer (`async for r in res`) would wait forever on an idle loop, and the real exception would be lost. The conftest wraps `_process_data` in a `try/finally` that always calls `notify_all()`. The waiter then sees the task is done and raises its actual exception, so the test fails immediately. This was observed as CI stalling on `test_embedding_similarity_aevaluate`.
2. **Default request timeouts.** langchain builds OpenAI and Anthropic clients with `timeout=None`, which the SDKs treat as "no timeout". The conftest wraps `__init__` of `openai.OpenAI`, `AsyncOpenAI`, `anthropic.Anthropic`, and `AsyncAnthropic` to inject a 90 s request timeout with a 10 s connect timeout whenever the caller passed none. Clients created with an explicit timeout keep it. With the SDKs' default 2 retries, the worst case is about 3 × 90 s, which stays under the 300 s pytest timeout. A stalled model call therefore usually fails with `APITimeoutError` before the pytest timeout fires.

```mermaid
flowchart TD
    A[test call to LLM or LangSmith] --> B{provider client timeout set?}
    B -- no --> C[conftest injects 90s read / 10s connect]
    B -- yes --> D[keep explicit timeout]
    C --> E[request stalls: APITimeoutError, retries x2]
    D --> E
    E --> F{test exceeds 300s?}
    F -- yes --> G[pytest-timeout signal fails only that test]
    F -- no --> H[test completes]
    G --> I{call ignores signal?}
    I -- yes --> J[CI job 20-minute limit]
```

## JavaScript (vitest)

### Running

```bash
cd js
yarn install
yarn test                    # vitest run (all tests, once)
yarn vitest run src/tests/llm.test.ts   # one file
yarn lint                    # eslint + dpdm
yarn lint:eslint             # eslint --cache --ext .ts,.js src/
yarn lint:dpdm               # circular dependency check
yarn lint:fix                # eslint --fix, then dpdm
yarn format                  # prettier --write "src"
yarn format:check            # prettier --check "src" (CI gate)
yarn build                   # lc_build entrypoints; verified in build.yml
```

CI uses Node 22 and Yarn (`yarn@3.5.1`).

### Config

`js/vitest.config.ts` sets `setupFiles: ["dotenv/config"]` (so `.env` is loaded) and `testTimeout: 120000`, a 2-minute per-test limit. The CI job has a 15-minute cap to cover hangs outside tests.

Tests use the LangSmith vitest wrapper: `import * as ls from "langsmith/vitest"`, with `ls.describe(...)` and `ls.test(name, { inputs: ... }, fn)`, together with vitest's `expect`. For example, `js/src/string/tests/levenshtein.test.ts` wraps `levenshteinDistance` checks this way. Setup that needs the Hub, such as pushing the `test-equality` prompts, is done in `beforeAll` in `js/src/tests/llm.test.ts`, mirroring the Python `setup_prompts` fixture.

### Lint tooling specifics

- ESLint (`js/.eslintrc.cjs`) extends airbnb-base, `eslint:recommended`, `prettier`, and `@typescript-eslint/recommended`. Notable rules: `no-process-env` is an error, `no-instanceof` is an error, and `no-floating-promises` and `no-misused-promises` are errors. `**/tests/**` is in `ignorePatterns`, so test files are not linted, which is why tests can read `process.env` directly.
- `dpdm --exit-code circular:1` fails the lint when `src/*.ts` and `src/**/*.ts` contain a circular import. This matters because the package exposes several entrypoints (`llm`, `prompts`, `types`, `utils`, `code/typescript`, `code/e2b`).
- Prettier config is `js/.prettierrc`, applied to `src`.

## What CI actually gates

`.github/workflows/integration_tests.yml` has two jobs:

| Job | Always runs | Runs only when eligible |
| --- | --- | --- |
| Python (3.13, 20-min limit) | `uv sync`, `ruff format --check .` | `uv run pytest tests -v --durations=20` |
| JS (Node 22, 15-min limit) | `yarn install`, `yarn format:check` | `yarn test` |

The test step runs on pushes to `main`, `workflow_dispatch`, and PRs that either carry the `release` label or change relevant files. It is skipped for `dependabot[bot]`, which has no secrets. A `changed_files` job decides relevance with `git diff` against `origin/main`. For Python it matches `python/**/*.py`, `pyproject.toml`, and `uv.lock`. For JS it matches `js/**/*.{js,ts,jsx,tsx}`, `package.json`, and `yarn.lock`. Use `pytest -v` and `--durations=20` output to find which test hit a timeout and which are drifting towards the limits.

Locally, mypy, pyright, and the full ESLint/dpdm run are available but are **not** enforced by this workflow. `.github/workflows/build.yml` separately runs `yarn install --immutable` and `yarn build` for JS changes.

## Where tests live

The two implementations are laid out differently. Python keeps all tests in one top-level `python/tests/` tree. JS **co-locates tests** in `tests/` folders next to the code they cover (`src/**/tests/*.test.ts`), plus a general `js/src/tests/`.

| Area | Python (`python/tests/`) | JS (`js/src/`) |
| --- | --- | --- |
| LLM-as-judge ([LLM-as-Judge](../architecture/llm-as-judge.md)) | `test_llm.py`, `test_llm_async.py` | `tests/llm.test.ts`, `tests/llm_structured_output_options.test.ts` |
| Quality and safety prompts ([Prompt Library](../concepts/prompt-library.md)) | `test_answer_relevance.py`, `test_conciseness.py`, `test_correctness.py`, `test_hallucination.py`, `test_toxicity.py`, `test_security_prompts.py`, `test_trajectory_prompts.py` | `tests/quality_prompts.test.ts`, `tests/security_prompts.test.ts`, `tests/trajectory_prompts.test.ts` |
| RAG | `test_rag.py` | `tests/rag.test.ts` |
| Multimodal ([Messages and Attachments](../concepts/messages-and-attachments.md)) | `test_multimodal.py` | `tests/multimodal.test.ts` |
| Exact match and JSON ([Structured Data and String Evaluators](../architecture/structured-data-and-string-evaluators.md)) | `test_exact.py`, `test_json.py`, `test_json_async.py` | `tests/exact.test.ts`, `tests/json.test.ts`, `tests/json_empty_records.test.ts`, `tests/json_same_elements_reorder.test.ts` |
| String similarity | `test_levenshtein.py`, `test_embedding_similarity.py` | `string/tests/levenshtein.test.ts`, `string/tests/embedding_similarity.test.ts` |
| Trajectory ([Trajectory Evaluators](../architecture/trajectory-evaluators.md)) | `trajectory/test_trajectory*.py` (sync and async, LLM variants, input mutation, matcher argument order), `test_plan_adherence.py` | `trajectory/tests/trajectory.test.ts`, `trajectory_llm.test.ts`, `matcher_arg_order.test.ts` |
| Code evaluators ([Code Evaluators](../architecture/code-evaluators.md)) | `code/test_code_typecheck*.py`, `code/test_code_llm_as_judge*.py`, `code/test_extraction.py` | `code/tests/typescript.test.ts`, `llm.test.ts`, `extraction.test.ts` |
| E2B sandbox | `code/e2b/test_execution*.py`, `code/e2b/test_typecheck*.py` | `code/e2b/tests/execution.test.ts`, `typescript.test.ts` |
| Multiturn simulators ([Multiturn Simulators](../architecture/multiturn-simulators.md)) | `simulators/test_multiturn.py`, `simulators/test_reasoning_blocks.py` | `simulators/tests/multiturn.test.ts`, `reasoning_blocks.test.ts` |

Conventions that follow from the layout:

- Python async variants live in a sibling `*_async.py` file (`test_llm_async.py`, `test_json_async.py`, `trajectory/test_trajectory_async.py`) or, for small evaluators, as extra `@pytest.mark.asyncio` tests in the same file (`test_exact.py`, `test_levenshtein.py`). JS evaluators are mostly async-first, so there are no separate async test files.
- When adding an evaluator in both languages, add the matching test in each tree and keep test names parallel.
- Judge and multimodal tests use `openai:` models and `google_genai:`/`google-genai:` Gemini models, so `OPENAI_API_KEY` and `GOOGLE_API_KEY` must be set.
- Because a test failure often comes from a hung network call rather than a logic bug, check `python/tests/conftest.py` and the `pyproject.toml` timeout settings before raising a timeout.
