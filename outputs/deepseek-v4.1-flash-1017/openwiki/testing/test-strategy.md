---
type: testing
title: "Test Strategy: Unit Fakes, Live-Model Integration Tests, and Harness Quirks"
description: "How openevals tests itself in both languages: the Python and TypeScript test layouts, the pytest/vitest configuration, the two conftest monkeypatches that keep live-provider runs from hanging, when to use fakes versus real models, and a capability-to-test-path map."
tags: [testing, pytest, vitest, langsmith, conftest, fakes, ci, integration-tests]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-22T06:35:55.214Z
sources:
  - id: openwiki-source-9069a5dd5fbb579fbd5470ce
    resource: repo://.github/workflows/integration_tests.yml
  - id: openwiki-source-e3bc66e65fbfbbea4eb3b049
    resource: repo://js/package.json
  - id: openwiki-source-e801e35f41e3b0042bc3d1e2
    resource: repo://js/src/code/e2b/tests/execution.test.ts
  - id: openwiki-source-bafbe30a3dcede648e78b6b5
    resource: repo://js/src/string/tests/levenshtein.test.ts
  - id: openwiki-source-0dbc32879564803e6eb6a2d2
    resource: repo://js/src/tests/json.test.ts
  - id: openwiki-source-542a9a6c690d61f5c1b45a79
    resource: repo://js/src/tests/llm_structured_output_options.test.ts
  - id: openwiki-source-2aaf8f3b4ff5ad72ae79303e
    resource: repo://js/src/tests/llm.test.ts
  - id: openwiki-source-cfa2f7be0c28c6a9c1887ce5
    resource: repo://js/src/tests/multimodal.test.ts
  - id: openwiki-source-88443dbfb7906dda597810ba
    resource: repo://js/src/tests/quality_prompts.test.ts
  - id: openwiki-source-2cafc62286aab35cdfd7cbb3
    resource: repo://js/src/tests/rag.test.ts
  - id: openwiki-source-0025e40d75582bf5898dddc6
    resource: repo://js/src/trajectory/tests/matcher_arg_order.test.ts
  - id: openwiki-source-cbca7e66d5c8ad602d278399
    resource: repo://js/src/trajectory/tests/trajectory.test.ts
  - id: openwiki-source-53ab77c903b51559b444a7a4
    resource: repo://js/vitest.config.ts
  - id: openwiki-source-52aed60196e66a1b3add3cec
    resource: repo://python/.python-version
  - id: openwiki-source-726d6d24e8914878662e4ff7
    resource: repo://python/openevals/__init__.py
  - id: openwiki-source-cb1c4dac8e80e65446606006
    resource: repo://python/openevals/graph/__init__.py
  - id: openwiki-source-e8ccc4222c6775a30580b26e
    resource: repo://python/pyproject.toml
  - id: openwiki-source-1cede1cb8dd252664a16b15c
    resource: repo://python/tests/code/e2b/test_execution.py
  - id: openwiki-source-4813c6f9beb57ce16752efa8
    resource: repo://python/tests/conftest.py
  - id: openwiki-source-f8c736539f71844140201c8e
    resource: repo://python/tests/simulators/test_multiturn.py
  - id: openwiki-source-aa649981712dfddda560201a
    resource: repo://python/tests/test_conciseness.py
  - id: openwiki-source-492c586985f80872db320a19
    resource: repo://python/tests/test_embedding_similarity.py
  - id: openwiki-source-f655279128c52ad3290d7858
    resource: repo://python/tests/test_exact.py
  - id: openwiki-source-9dcc3ac733f5af899610a58d
    resource: repo://python/tests/test_json_async.py
  - id: openwiki-source-a0385e51221f92462a5ed7b9
    resource: repo://python/tests/test_json.py
  - id: openwiki-source-11f8e9e01a8ffd9e190137e4
    resource: repo://python/tests/test_llm_async.py
  - id: openwiki-source-61c7cb50eb06a548026b6dc4
    resource: repo://python/tests/test_llm.py
  - id: openwiki-source-4d47d8ba03b84379acfef3d5
    resource: repo://python/tests/test_multimodal.py
  - id: openwiki-source-b8654148d2204599dbb454a8
    resource: repo://python/tests/test_security_prompts.py
  - id: openwiki-source-3b2a08fba35b0475a04f996a
    resource: repo://python/tests/test_trajectory_prompts.py
  - id: openwiki-source-d4057e918223e6fa34a3c0ea
    resource: repo://python/tests/trajectory/test_trajectory_async.py
  - id: openwiki-source-7b8eb6ea1016859c1cd9d5dc
    resource: repo://python/tests/trajectory/test_trajectory_input_mutation.py
  - id: openwiki-source-b406b10caa62d3ce357898ab
    resource: repo://python/tests/trajectory/test_trajectory_matcher_arg_order.py
  - id: openwiki-source-65dfc9a445fa9b60f6afe0a7
    resource: repo://python/tests/trajectory/test_trajectory.py
generated: { by: "openwiki/0.9.0", at: "2026-11-22T06:35:55.214Z" }
---

# Test Strategy: Unit Fakes, Live-Model Integration Tests, and Harness Quirks

Both packages test themselves with the same two-tier idea, but the harnesses are
not symmetric. Python puts every test under one tree (`python/tests/`) and drives
it with pytest plus the LangSmith pytest integration. TypeScript colocates a
`tests/` folder next to the module it covers and adds a single shared folder,
`js/src/tests/`, for suites that span several modules; it runs on `vitest` with
the `langsmith/vitest` wrappers.

Most tests in this repository are *integration* tests in the literal sense: they
call a real model. A minority are hermetic and exist to pin control flow — which
options get forwarded into `withStructuredOutput`, what shape a message list has,
whether an input got mutated. Knowing which tier you are in is the single most
useful thing when a test fails, because a red integration test is often a
provider problem while a red fake-based test is always a code problem.

For how evaluator results become LangSmith feedback rows during these runs, see
[LangSmith Tracing](../integrations/langsmith-tracing.md). For the change recipe
that includes "add tests in both languages", see
[Adding an Evaluator](../workflows/adding-an-evaluator.md). For the CI workflow
file itself, see [CI and Docs Automation](../operations/ci-and-docs-automation.md).

## Directory layouts

### Python: one tree, feature-named files, subfolders by capability

`python/tests/` is flat at the top, with feature-named modules — one per evaluator
family — and three subfolders for capabilities that need more than one file:

```
python/tests/
  conftest.py                      # the two monkeypatches (see below)
  test_exact.py  test_levenshtein.py  test_embedding_similarity.py
  test_json.py   test_json_async.py
  test_llm.py    test_llm_async.py
  test_security_prompts.py  test_trajectory_prompts.py  test_rag.py
  test_conciseness.py  test_correctness.py  test_hallucination.py
  test_answer_relevance.py  test_plan_adherence.py  test_toxicity.py
  test_multimodal.py
  trajectory/                      # match modes, LLM judge, matcher arg order, mutation
  simulators/                      # multiturn simulation, reasoning-block stripping
  code/                            # type checkers, code LLM judge, extraction
  code/e2b/                        # sandboxed execution and type check
```

Two conventions are load-bearing here:

- **Sync and async are separate files**, because they are separate
  implementations (`test_llm.py` / `test_llm_async.py`,
  `test_json.py` / `test_json_async.py`, `test_trajectory.py` /
  `test_trajectory_async.py`). A behavior change made only in the async path will
  leave its sync twin green.
- **Regression-specific files carry the reason in a comment.** For example
  `python/tests/trajectory/test_trajectory_input_mutation.py` asserts that the
  matchers do not mutate the caller's `outputs` / `reference_outputs` under all
  four match modes, and
  `python/tests/trajectory/test_trajectory_matcher_arg_order.py` pins that a
  custom tool-args matcher receives *output* args first. Those files exist to stop
  a specific bug from recurring, not to explore a feature.

`python/tests/__init__.py` is present and empty; the subfolders do not have one.

### TypeScript: colocated `tests/` plus `js/src/tests/` for cross-cutting suites

Each module directory owns a `tests/` subfolder beside it, and `js/src/tests/`
holds the suites that span more than one module:

```
js/src/code/tests/            js/src/code/e2b/tests/
js/src/simulators/tests/      js/src/string/tests/       js/src/trajectory/tests/
js/src/tests/                 # cross-cutting: exact, json, llm, multimodal, prompts
```

The split is by *breadth*, not by module: `js/src/string/tests/levenshtein.test.ts`
sits next to `levenshtein.ts`, while every prompt-rubric suite lives in
`js/src/tests/` because each one imports `../llm.js` and a prompt constant. There
is no sync/async split — TypeScript has one implementation per evaluator.

Vitest discovers all of these by default; there is no include/exclude pattern in
the config.

## Harness configuration

### pytest (`python/pyproject.toml`)

```toml
[tool.pytest.ini_options]
addopts = ["--import-mode=importlib"]
pythonpath = ["."]
asyncio_default_fixture_loop_scope = "session"
asyncio_default_test_loop_scope = "session"
timeout = 300
timeout_method = "signal"
```

Each setting has a documented reason, and all four are worth keeping:

| Setting | Why it is there |
| --- | --- |
| `--import-mode=importlib` | Test modules are imported by file path with no `sys.path` insertion, so identically named modules in different directories cannot shadow each other. |
| `pythonpath = ["."]` | Tests run from `python/`, so `import openevals` resolves to the working tree rather than an installed copy. |
| `asyncio_default_fixture_loop_scope` / `asyncio_default_test_loop_scope` = `session` | Provider SDKs cache async HTTP clients process-wide. With per-test loops, a client created in one test gets reused or closed on an already-closed loop. One session-wide loop avoids that class of `Event loop is closed` failure. |
| `timeout = 300` + `timeout_method = "signal"` | Fails any single test over five minutes. The `signal` method fails only the hung test, prints every thread's stack, and lets the run continue, unlike a method that kills the process. |

The 300s budget is deliberately larger than the request timeouts the conftest
installs: a stalled model call normally raises `APITimeoutError` before
pytest-timeout fires, so the 300s limit is the backstop for hangs the SDK timeout
does not cover.

Note that `[tool.pytest.ini_options]` declares no custom markers — `pytest.mark.langsmith`
(and its `output_keys=[...]` argument) comes from the LangSmith pytest
integration, and `pytest.mark.asyncio` from `pytest-asyncio`. `pytest-dotenv` is a
dev dependency but no `env_files` setting is configured, so a local `.env` is not
loaded automatically; export credentials or use a shell-level loader.

### vitest (`js/vitest.config.ts`)

```ts
export default defineConfig({
  test: {
    setupFiles: ["dotenv/config"],
    testTimeout: 120000,
  },
});
```

The asymmetry with Python is intentional and worth remembering: TypeScript *does*
load `.env` automatically via `dotenv/config`, and its per-test budget is 120s
rather than 300s. CI relies on the latter — the JS job's own limit is 15 minutes
because vitest already caps each test at 2 minutes. `yarn test` is the entrypoint
and is defined as `vitest run`, so it is non-interactive and exits.

## The two `conftest.py` monkeypatches

`python/tests/conftest.py` is not setup boilerplate. It contains two process-wide
patches, both of which fix failure modes that are invisible in a green local run
and catastrophic in CI. Neither is noise; deleting either one restores a hang.

### 1. LangSmith `AsyncExperimentResults` lost wakeup

`AsyncExperimentResults` (from `langsmith.evaluation._arunner`) is what
`client.aevaluate()` returns. A background task (`_process_data`) fills a results
list, and each `__anext__` waits on an `asyncio.Condition` until that task adds a
result or finishes. The stock task only notifies waiters on success. If it raises
— say after a transient LangSmith API error — nothing wakes the waiter, so
`async for r in res` blocks forever on an idle event loop, and the real exception
is never surfaced to the test.

The patch wraps `_process_data` in `try/finally` and always calls
`self._condition.notify_all()`. The waiter then observes that the task is done and
re-raises the task's exception, so the test fails immediately with the actual
error.

In CI this appeared as the Python job stalling at roughly 24%, on
`test_embedding_similarity_aevaluate`, until pytest-timeout ended the run — and
the stack dump showed only an idle event loop, so the root cause was lost. The
tests that exercise this path are the `client.aevaluate(...)` cases at the bottom
of `test_embedding_similarity.py`, `test_exact.py`, `test_json_async.py`, and
`test_levenshtein.py`.

### 2. Default request timeouts on provider clients

LangChain builds OpenAI and Anthropic clients with `timeout=None`, which those
SDKs interpret as "no timeout at all" — not their own ten-minute default. A
stalled request (an embeddings call was the observed case) then waits forever.

The patch subclasses nothing but replaces `__init__` on `openai.OpenAI`,
`openai.AsyncOpenAI`, `anthropic.Anthropic`, and `anthropic.AsyncAnthropic` so
that any client created *without* an explicit `timeout` gets
`Timeout(90.0, connect=10.0)`. Clients that pass their own timeout keep it. The
result is an `APITimeoutError` naming the request, instead of a silent hang.

The 90s figure is chosen against the pytest budget: the slowest judge test takes
about 40s across several calls, and with the SDKs' default two retries the worst
case is about 3 × 90s, which stays under the 300s pytest-timeout.

```mermaid
flowchart TD
    A["pytest starts a test"] --> B["provider client created by langchain"]
    B --> C{"caller passed timeout"}
    C -- "no" --> D["conftest sets 90s read and 10s connect"]
    C -- "yes" --> E["caller timeout kept"]
    D --> F{"request completes"}
    E --> F
    F -- "yes" --> G["assertion runs"]
    F -- "stalls" --> H["APITimeoutError after retries"]
    H --> I["test fails with the request named"]
    F -- "ignores SDK timeout" --> J["pytest-timeout signal at 300s fails the one test"]
```

*How the two timeouts cooperate: the SDK timeout catches ordinary stalls, the pytest timeout catches everything else.*

## Choosing a test style

The repository uses three styles, and the choice is determined by what you are
asserting, not by taste.

```mermaid
flowchart TD
    A["What are you asserting"] --> B{"an option is forwarded, or a message or content block has a shape"}
    A --> C{"a prompt template produces the right verdict on a sample"}
    A --> D{"behavior needs a real sandbox, service, or extra credential"}
    B --> E["fake judge: fake chat model plus RunnableLambda or a mock"]
    C --> F["live provider call through create_llm_as_judge or createLLMAsJudge"]
    D --> G["gate on the credential and degrade: skip, or early return"]
    E --> H["deterministic, no network"]
    F --> I["needs API keys, LANGSMITH_TRACING, and a tolerant budget"]
```

*The decision that separates a hermetic test from a live-provider test.*

### Fakes for control flow

Both languages build a recording judge that never calls a provider.

**Python**: `test_llm.py` and `test_llm_async.py` define
`StructuredOutputRecordingChatModel`, a `BaseChatModel` subclass whose
`with_structured_output` appends its kwargs to a list and returns
`RunnableLambda(lambda _: {"score": True, "reasoning": "equal"})`. The assertion
is then on `structured_output_kwargs`, i.e. on what the evaluator passed down.
`test_multimodal.py` does the same with `unittest.mock.patch` over
`openevals.llm.init_chat_model` (or `patch.object` on a real
`OpenAI(api_key="fake-key")` client's `chat.completions.create`), then inspects
`call_args` to verify message structure.

**TypeScript**: `js/src/tests/llm_structured_output_options.test.ts` subclasses
`FakeListChatModel` from `@langchain/core/utils/testing`, overrides
`withStructuredOutput` to record its config and return a `RunnableLambda`, and
asserts on `recordedOptions`. `js/src/tests/multimodal.test.ts` casts a plain
object literal to `BaseChatModel` with just `_modelType` and
`withStructuredOutput`.

A subclass or a cast object, plus a `RunnableLambda` (Python `RunnableLambda`,
TS `RunnableLambda.from`) or a `MagicMock`, is the whole pattern. Use it whenever
the question is "did we pass this through" rather than "does this prompt work".

### Real providers for prompt quality

Every prompt-rubric suite sends a hand-written sample to a real model and asserts
the boolean verdict: `test_conciseness.py`, `test_correctness.py`,
`test_security_prompts.py`, `test_trajectory_prompts.py`, `test_rag.py`, and the
`js/src/tests/*_prompts.test.ts` / `rag.test.ts` equivalents. These are the tests
that tell you a prompt edit degraded judgment quality, which no fake can do. They
also mean the Python job is mostly a live-model job.

### Skips and guards when credentials are absent

There are three distinct degradation patterns, and they behave differently enough
to matter:

| Pattern | Where | Effect when the credential is missing |
| --- | --- | --- |
| `@pytest.mark.skipif(os.environ.get("E2B_API_KEY") is None, ...)` | `python/tests/code/e2b/*.py` | Test reports as **skipped**; visible in output. |
| `@pytest.mark.skipif(not os.getenv("CHAT_LANGCHAIN_API_KEY") or not os.getenv("CHAT_LANGCHAIN_ENDPOINT"), reason="Requires additional auth.")` | `python/tests/simulators/test_multiturn.py` (the `chat-langchain` case) | Skipped. |
| `if (!process.env.E2B_API_KEY) { return; }` inside `beforeAll` and again inside the test body | `js/src/code/e2b/tests/*.test.ts` | Test reports as **passing** with no assertions run. |
| `@pytest.mark.skip(reason="Google model tests are temporarily disabled")` / `describe.skip` | voice suites in both languages | Always skipped, credential or not. |

The TypeScript early-`return` idiom is the one to be careful with: a green e2b run
in a terminal without `E2B_API_KEY` proves nothing about the evaluator, and
nothing in the output says so. Python's `skipif` makes the same situation visible.

The voice suites are disabled in *both* languages — six tests carrying
`@pytest.mark.skip(reason="Google model tests are temporarily disabled")` in
`test_multimodal.py`, and a single `describe.skip("LLM Judge Voice", ...)` block
in `js/src/tests/multimodal.test.ts`. The attachment-building tests they used to
cover still run; only the audio-model assertions are off.

## Non-hermetic tests you should not treat as deterministic

Three things reach outside the process, and each fails in its own way.

**Remote assets with a short timeout.** `python/tests/test_multimodal.py` declares
`PUBLIC_IMAGE_URL` (a JPEG on an external CDN) and a `scope="module"` fixture
`fruit_image_b64` that fetches it with `urllib.request.urlopen(..., timeout=10)`
and calls `pytest.skip(...)` on any exception. The fixture is currently not
requested by any test in the file, so it costs nothing today — but if you attach
it to a test, that test inherits an external CDN dependency with a 10s budget and
a silent skip path. The TypeScript file has no equivalent fetch; both sides build
their multimodal fixtures from inline base64 constants (`TINY_PNG_DATA_URI`,
`TINY_WAV_DATA_URI`), which *are* hermetic.

**LangChain Hub writes at collection time.** `python/tests/test_llm.py` has a
`scope="session", autouse=True` fixture `setup_prompts` that pushes three prompts
(`test-equality`, `equality-1-message`, `simple-equality-structured`) to the Hub
before any test runs, swallowing failures with a print. `js/src/tests/llm.test.ts`
performs the same three pushes in a `beforeAll`. Both need network *and*
LangSmith write access; a Hub outage surfaces as confusing assertions on prompts
that silently were not refreshed. The prompt-hub tests then `pull` those names
back, so they also depend on what the push actually left behind.

**A skipped `evaluate()` test in TypeScript.** `js/src/tests/json.test.ts` ends
with `test.skip("test json match works with evaluate", ...)`, a 60-second
per-test override. The Python side has live `client.evaluate` / `client.aevaluate`
coverage (`test_exact.py`, `test_json.py`, `test_json_async.py`,
`test_levenshtein.py`, `test_embedding_similarity.py`), so the `evaluate` path is
only unverified for the JSON evaluator in TypeScript.

## Which tests a change touches

Use this table to find the tests for a capability before changing it. "—" means
that language has no counterpart, typically because the feature itself is
one-sided.

| Capability | Python test path | TypeScript test path |
| --- | --- | --- |
| Exact match (+ `evaluate`/`aevaluate`) | `python/tests/test_exact.py` | `js/src/tests/exact.test.ts` |
| Levenshtein similarity | `python/tests/test_levenshtein.py` | `js/src/string/tests/levenshtein.test.ts` |
| Embedding similarity | `python/tests/test_embedding_similarity.py` | `js/src/string/tests/embedding_similarity.test.ts` |
| LLM-as-judge core, schemas, Hub prompts | `python/tests/test_llm.py`, `test_llm_async.py` | `js/src/tests/llm.test.ts` |
| `structuredOutputOptions`/`structured_output_kwargs` forwarding | `python/tests/test_llm.py` (`test_llm_as_judge_structured_output_kwargs`), `test_llm_async.py` | `js/src/tests/llm_structured_output_options.test.ts` |
| Schema `strict` propagation into `withStructuredOutput` | — (Python has no propagation) | `js/src/tests/llm_structured_output_options.test.ts` |
| JSON match, aggregators, rubrics, list modes | `python/tests/test_json.py`, `test_json_async.py` | `js/src/tests/json.test.ts`, `json_empty_records.test.ts`, `json_same_elements_reorder.test.ts` |
| Quality prompts (conciseness, correctness, hallucination) | one file each: `test_conciseness.py`, `test_correctness.py`, `test_hallucination.py` | `js/src/tests/quality_prompts.test.ts` (grouped, three `ls.describe` blocks) |
| Answer relevance, plan adherence prompts | `test_answer_relevance.py`, `test_plan_adherence.py` | — |
| RAG prompts | `python/tests/test_rag.py` | `js/src/tests/rag.test.ts` |
| Security and safety prompts | `python/tests/test_security_prompts.py` (also covers toxicity, fairness) plus `test_toxicity.py` | `js/src/tests/security_prompts.test.ts` (also covers toxicity, fairness) |
| Conversation/trajectory prompts | `python/tests/test_trajectory_prompts.py` | `js/src/tests/trajectory_prompts.test.ts` |
| Trajectory match modes and arg order | `python/tests/trajectory/test_trajectory.py`, `test_trajectory_async.py`, `test_trajectory_matcher_arg_order.py` | `js/src/trajectory/tests/trajectory.test.ts`, `matcher_arg_order.test.ts` |
| Trajectory evaluators must not mutate inputs | `python/tests/trajectory/test_trajectory_input_mutation.py` | — |
| Trajectory LLM judge | `python/tests/trajectory/test_trajectory_llm.py`, `test_trajectory_llm_async.py` | `js/src/trajectory/tests/trajectory_llm.test.ts` |
| Code LLM as judge | `python/tests/code/test_code_llm_as_judge.py`, `test_code_llm_as_judge_async.py` | `js/src/code/tests/llm.test.ts` |
| Markdown code extraction | `python/tests/code/test_extraction.py` | `js/src/code/tests/extraction.test.ts` |
| Mypy and Pyright checkers | `python/tests/code/test_code_typecheck.py`, `test_code_typecheck_async.py` | — |
| In-process TypeScript type check | — | `js/src/code/tests/typescript.test.ts` |
| Sandboxed execution (E2B) | `python/tests/code/e2b/test_execution.py`, `test_execution_async.py` | `js/src/code/e2b/tests/execution.test.ts` |
| Sandboxed type check (E2B) | `python/tests/code/e2b/test_typecheck.py`, `test_typecheck_async.py` | `js/src/code/e2b/tests/typescript.test.ts` |
| Multiturn simulation | `python/tests/simulators/test_multiturn.py` | `js/src/simulators/tests/multiturn.test.ts` |
| Reasoning-block stripping in trajectories | `python/tests/simulators/test_reasoning_blocks.py` | `js/src/simulators/tests/reasoning_blocks.test.ts` |
| Multimodal attachment blocks | `python/tests/test_multimodal.py` | `js/src/tests/multimodal.test.ts` |
| Graph evaluators (`openevals.graph`) | — (no test module imports it) | — (no equivalent module) |

Rows worth reading twice:

- **`openevals.graph` has no tests at all.** No module under `python/tests`
  imports it, so the DSL is source-verified but unpinned; see
  [Graph Evaluators](../architecture/graph-evaluators.md).
- **Python answers many capabilities with one file per feature; TypeScript groups
  them.** Adding a quality-prompt test in Python means a new file; in TypeScript it
  means a new `ls.describe` block in `quality_prompts.test.ts`.
- **The input-mutation guarantee is only pinned in Python.** If you change the
  TypeScript trajectory matchers to normalize in place, no test will notice.

## Running the suites, locally and in CI

Locally, from each package root:

```bash
# python/
uv sync --group dev
uv run pytest tests -v --durations=20

# js/
yarn install
yarn test          # vitest run
```

`.github/workflows/integration_tests.yml` gates both runs and is more selective
than "run on every push":

- A `changed_files` job diffs `origin/main...HEAD` and sets `python_changed`
  when any `^python/(.*\.py|pyproject\.toml|uv\.lock)$` matches and `js_changed`
  when any `^js/(.*\.(js|ts|jsx|tsx)|package\.json|yarn\.lock)$` matches.
- The Python and JS test steps then run only when the actor is not
  `dependabot[bot]` **and** it is a push, a `workflow_dispatch`, or a PR that
  either carries the `release` label or changed a file in that language. A PR
  that touches only docs runs neither suite.
- Formatting is checked unconditionally in the same jobs — `uv run ruff format
  --check .` and `yarn format:check` — so a formatting regression fails even on a
  run where the tests are gated off.
- Credentials are injected only into the test steps: `LANGSMITH_TRACING: "true"`,
  `LANGSMITH_ENDPOINT`, `LANGSMITH_API_KEY`, `OPENAI_API_KEY`, `OPENAI_BASE_URL`,
  `GOOGLE_API_KEY`, `LANGSMITH_GATEWAY`, and `LANGSMITH_GATEWAY_API_KEY` (falling
  back to `OPENAI_API_KEY`). There is no `E2B_API_KEY` in CI, so the sandboxed
  suites are always skipped or short-circuited there.
- `LANGSMITH_TRACING=true` is what makes the run produce traces and feedback; the
  `langsmith` marks and `langsmith/vitest` wrappers are what make it produce
  experiment rows.
- Both jobs set a job-level `timeout-minutes` (20 for Python, 15 for JS) to catch
  hangs *outside* a test — for example LangSmith uploading results at interpreter
  exit — which the in-test limits cannot cover.

The Python job runs on `3.13` via a matrix and sets `UV_PYTHON` to override
`python/.python-version`, which pins 3.11 for local development. A test that only
passes on 3.13 but not 3.11 (or vice versa) will not be caught by CI.

Because the tests are live-model tests, two failure signatures should be read as
infrastructure rather than code: a burst of `APITimeoutError` across unrelated
suites points at a provider or gateway problem, and a single test failing at the
300s signal with an idle-loop stack dump points at the LangSmith
`AsyncExperimentResults` wakeup path (re-check that the conftest patch is still
present and still effective against the installed `langsmith` version).
