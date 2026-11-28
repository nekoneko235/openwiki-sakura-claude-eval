---
type: integration
title: LangSmith Integration
description: How every OpenEvals evaluator integrates with LangSmith — dual-mode tracing and test-context feedback logging, run-tree metadata conventions, explicitly traced judge calls, live Hub-backed test fixtures, and the CI environment that wires it together.
tags: [langsmith, tracing, feedback, metadata, testing, ci, evaluators]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-22T09:30:22.580Z
sources:
  - id: openwiki-source-9069a5dd5fbb579fbd5470ce
    resource: repo://.github/workflows/integration_tests.yml
  - id: openwiki-source-74457646dd1ab81372175dfb
    resource: repo://js/src/exact.ts
  - id: openwiki-source-60325918b9045838d8f3fef0
    resource: repo://js/src/json/match.ts
  - id: openwiki-source-e69e675fc7dafbe8417724b8
    resource: repo://js/src/llm.ts
  - id: openwiki-source-b6269ab2afc11cabf0cdfd9e
    resource: repo://js/src/simulators/multiturn.ts
  - id: openwiki-source-d1fc129f818d14cf4d3259a7
    resource: repo://js/src/string/levenshtein.ts
  - id: openwiki-source-0dbc32879564803e6eb6a2d2
    resource: repo://js/src/tests/json.test.ts
  - id: openwiki-source-2aaf8f3b4ff5ad72ae79303e
    resource: repo://js/src/tests/llm.test.ts
  - id: openwiki-source-6d7326aacd8855c64650c9ac
    resource: repo://js/src/trajectory/strict.ts
  - id: openwiki-source-c4e0ecc58f7caefd307f814b
    resource: repo://js/src/utils.ts
  - id: openwiki-source-cb1c4dac8e80e65446606006
    resource: repo://python/openevals/graph/__init__.py
  - id: openwiki-source-0706541521e88069af0ceb62
    resource: repo://python/openevals/json/match.py
  - id: openwiki-source-7cabe090296a92425b0401ed
    resource: repo://python/openevals/llm.py
  - id: openwiki-source-5183258802b8a4ebaf5c7dc1
    resource: repo://python/openevals/simulators/multiturn.py
  - id: openwiki-source-424ce989937a1f0807026789
    resource: repo://python/openevals/utils.py
  - id: openwiki-source-e8ccc4222c6775a30580b26e
    resource: repo://python/pyproject.toml
  - id: openwiki-source-4813c6f9beb57ce16752efa8
    resource: repo://python/tests/conftest.py
  - id: openwiki-source-492c586985f80872db320a19
    resource: repo://python/tests/test_embedding_similarity.py
  - id: openwiki-source-f655279128c52ad3290d7858
    resource: repo://python/tests/test_exact.py
  - id: openwiki-source-11f8e9e01a8ffd9e190137e4
    resource: repo://python/tests/test_llm_async.py
  - id: openwiki-source-61c7cb50eb06a548026b6dc4
    resource: repo://python/tests/test_llm.py
  - id: openwiki-source-23775c3de52f3ab95a13cb8b
    resource: repo://README.md
generated: { by: "openwiki/0.9.0", at: "2026-11-22T09:30:22.580Z" }
---

LangSmith is the observability and evaluation platform every OpenEvals evaluator reports into. There is no separate integration module: the integration lives in the shared evaluator plumbing, mirrored in `python/openevals/utils.py` and `js/src/utils.ts`, and every evaluator factory flows through it (see [Evaluator Pipeline](../architecture/evaluator-pipeline.md)). The root README's *LangSmith Integration* section documents the two supported consumption modes, and the rest of this page explains the mechanisms behind them: the dual-mode run wrapper, metadata propagation, feedback keying, explicitly traced judge calls, the live-service test fixtures, and the CI environment configuration.

## Two ways to run evals

The README defines two ways to consume OpenEvals evaluators under LangSmith:

1. **pytest or Vitest/Jest test runs.** Set `LANGSMITH_API_KEY` and `LANGSMITH_TRACING="true"`, then run evaluators inside LangSmith-instrumented tests — Python tests marked `@pytest.mark.langsmith` (run with `pytest test_correctness.py --langsmith-output`), JS tests declared with `ls.test` from `langsmith/vitest` (or `langsmith/jest`). The evaluator's `feedback_key` / `feedbackKey` parameter names the feedback column recorded on the test case, and the README notes this explicitly for both languages.

2. **`client.evaluate()` experiments.** Create a dataset in LangSmith and pass evaluators directly to `client.evaluate(...)` / `client.aevaluate(...)`. Because evaluators may need parameters beyond `inputs`/`outputs`/`reference_outputs`, the README recommends thin wrapper functions that adapt the evaluator's return value into the dict shape `evaluate()` expects — unless the evaluator already accepts exactly those named parameters.

The repo's own test suite exercises both modes. Most Python tests are marked `@pytest.mark.langsmith` and run through the test-context path; `test_embedding_similarity_evaluate` and `test_embedding_similarity_aevaluate` instead pass evaluators to `client.evaluate`/`client.aevaluate` against a dataset named `json`, and a (skipped-by-default) JS test does the same with `evaluate(...)` while additionally asserting that results carry a defined `sourceRunId`.

## The dual-mode run wrapper

Every built-in evaluator funnels through one choke point per language: `_run_evaluator_untyped` / `_arun_evaluator_untyped` in `python/openevals/utils.py` and `_runEvaluatorUntyped` (wrapped by `_runEvaluator`) in `js/src/utils.ts`. The wrapper takes a `run_name`, the scorer, a `feedback_key`, and the evaluator kwargs, and its behavior forks on one question: **is the caller inside a LangSmith test context?**

- Python detects the test case through the `_TEST_CASE` contextvar exported by `langsmith.testing._internal` (set by the `@pytest.mark.langsmith` runner).
- JS detects it through `isInTestContext()` from `langsmith/utils/jestlike` (set by the vitest/jest integration around `ls.test` bodies).

```mermaid
sequenceDiagram
    participant Caller
    participant Wrapper as Run wrapper
    participant Scorer
    participant LS as LangSmith

    Caller->>Wrapper: inputs outputs reference_outputs
    alt test context detected
        Note over Wrapper: Python _TEST_CASE set or JS isInTestContext
        Wrapper->>LS: open feedback trace named run_name on the test case
        Wrapper->>Scorer: invoke scorer
        Scorer-->>Wrapper: score tuple or keyed result dict
        Wrapper->>Wrapper: shape results and merge metadata into the feedback run tree
        Wrapper->>LS: log one feedback entry per result key
        Wrapper-->>Caller: EvaluatorResult or list
    else standalone run
        Wrapper->>LS: open traceable run named run_name
        Wrapper->>Scorer: invoke scorer inside the run
        Scorer-->>Wrapper: score tuple or keyed result dict
        Wrapper->>Wrapper: shape results and attach __ls metadata
        Wrapper-->>Caller: EvaluatorResult list or raw outputs
    end
```

*The shared dual-mode wrapper: the same scorer runs either as feedback on a LangSmith test case or as a standalone traced run, depending on test-context detection.*

### Outside test contexts: standalone tracing

In standalone mode the scorer executes inside a `langsmith` `traceable` run named after `run_name` — for example `exact_match`, `trajectory_strict_match`, or `json_match_evaluator`. Both languages attach the same metadata keys to the run:

| Metadata key | Value | Purpose |
| --- | --- | --- |
| `__ls_framework` | `"openevals"` by default, overridable via the wrapper's `ls_framework` parameter | Identifies the producing framework in LangSmith |
| `__ls_evaluator` | the run name | Identifies which evaluator produced the run |
| `__ls_language` | `"python"` or `"js"` | Identifies the implementation language |

The languages apply the metadata differently: JS passes the dict as the `metadata` option of `traceable(...)` (so the wrapper's own run carries it), while Python stamps the keys onto whatever run tree is current when `_add_metadata_and_inputs_to_run_tree` executes — a no-op when `get_current_run_tree()` returns nothing (see the next section for exactly when this runs).

### Inside test contexts: feedback logging

In a test context the wrapper switches from "create a run" to "record feedback on the test case":

- **Python** opens `t.trace_feedback(name=run_name)` (from `langsmith.testing`), runs the scorer inside it, stamps metadata and inputs onto the still-open feedback run tree, then calls `t.log_feedback(key=..., score=..., comment=...)` once per `EvaluatorResult`.
- **JS** replaces `traceable` with the SDK's `wrapEvaluator`, passing the run name and the same `__ls_*` metadata; the wrapped call is traced on the current test case and the returned results are recorded as feedback keyed by each result's `key` field.

Either way, the `feedback_key` the evaluator was configured with is what names the feedback in LangSmith — for single-result scorers the wrapper assigns `feedback_key` to the result's `key`, and for multi-result dicts each entry's own key is used.

## Metadata and run-tree propagation (Python)

`_add_metadata_and_inputs_to_run_tree` is Python's metadata channel, and it does more than stamp the three `__ls_*` keys:

1. **Result metadata merge.** Each `EvaluatorResult`'s `metadata` dict is merged into the current run tree's metadata, so structured extras a scorer attaches travel onto the LangSmith run. (This works for both a list of results and a single dict result.)
2. **Inputs recording.** In test contexts the wrapper passes `inputs={"inputs": ..., "reference_outputs": ...}` when either is present, and the helper writes it to `rt.inputs` — so the feedback trace shows what was evaluated against what.
3. **Framework stamps.** `__ls_framework`, `__ls_evaluator`, and `__ls_language` are set last.

Because the helper mutates *the run tree that is current when it executes*, timing matters: in test contexts it runs inside the still-open `t.trace_feedback` block, so the feedback run tree is the target. In standalone mode it runs after the `traceable`-decorated scorer returns, so the stamp lands on whatever enclosing run tree exists (or does nothing when none does). The JS wrapper has no equivalent of the per-result merge or the inputs recording — its metadata is fixed per evaluator, passed as traceable/wrapEvaluator options.

## Multi-result feedback and source-run linking

Scorers may return a dict keyed by feedback key instead of a single score. The wrapper expands it through `_process_score` (Python) / `processScore` (JS) into **one `EvaluatorResult` per key**, each of which becomes its own feedback entry in test contexts (Python logs each explicitly; JS's `wrapEvaluator` records each keyed result). Entries may carry `source_run_id` (Python) / `sourceRunId` (JS), which the wrapper preserves on the result.

The JSON match evaluator is the main producer: for single-key results it reads the current run tree (`get_current_run_tree().id` in Python, `getCurrentRunTree(true)?.id` in JS) and attaches it as `source_run_id`, so feedback logged during a `client.evaluate()` experiment links back to the evaluator run that produced it. Note one asymmetry: Python's test-context `t.log_feedback` forwards only `key`, `score`, and `comment`, so the passthrough matters in the `evaluate()` path, where the full result dict (including `source_run_id`) is what LangSmith consumes.

## Raw-output mode

`return_raw_outputs` (Python) / `returnRawOutputs` (JS) short-circuits `EvaluatorResult` shaping entirely: the scorer's return value is passed through unchanged. `create_llm_as_judge` enables it whenever an explicit `output_schema`/`outputSchema` is configured or the prompt is a LangChain `StructuredPrompt`, because in that mode the evaluator's contract is to return the raw schema-conforming object rather than a `{key, score}` result. In test contexts Python also skips `t.log_feedback` in raw-output mode — no feedback is logged for a schema-shaped response. JS's test-context branch returns the raw results with an explicit TODO noting the LangSmith SDK's type definitions don't yet capture this shape.

## Explicitly traced OpenAI-client judges

LangChain chat models (`BaseChatModel` judges) are traced automatically by the LangChain–LangSmith integration. Raw OpenAI clients (`ModelClient` judges — anything exposing `chat.completions.create`) are **not** auto-traced, so both languages wrap the judge call explicitly:

```python
@traceable(
    run_type="llm",
    metadata={
        "ls_provider": "openai",
        "ls_model_name": model,
        "ls_model_type": "chat",
    },
)
def invoke_llm(**params):
    return judge.chat.completions.create(**params)
```

JS does the same with `traceable(judge.chat.completions.create.bind(judge.chat.completions), { metadata: {...}, run_type: "llm", name: "OpenAI Chat Completion" })`. The effect is that every OpenAI-client judge call appears in LangSmith as an `llm`-typed run carrying provider and model-name metadata, nested under the evaluator's own run — instead of being invisible to tracing. This wrapper applies only to the raw-client path; the `init_chat_model` and `BaseChatModel` paths rely on native LangChain tracing.

## Tracing beyond evaluators

Two other subsystems integrate with LangSmith tracing directly rather than through the evaluator wrapper:

- **Multiturn simulation.** Python decorates `run_multiturn_simulation` (and its async twin) with `@traceable(name="multiturn_simulator")` and wraps the app and simulated user as traceable runs named `app` and `simulated_user`. JS wraps the whole simulation in `traceable(..., { name: "multiturn_simulation" })` with the same per-participant wraps — note the top-level run name differs across languages (`multiturn_simulator` vs `multiturn_simulation`). Trajectory evaluators passed to the simulation run through the normal dual-mode wrapper, so their results surface as runs or test feedback like any other evaluator.
- **Graph evaluators (Python, experimental).** `openevals.graph` deliberately bypasses the shared wrapper: each node executes under its own `traceable` run named after the node, typed `chain` (code nodes) or `llm` (model/decision nodes), with a `process_inputs` hook exposing only the inputs the node actually resolved. `Graph.as_evaluator` returns a plain `{score, comment, key}` dict for `client.evaluate()` — there is no `__ls_*` metadata stamping, no `EvaluatorResult`, and no test-case feedback logging. See [Graph Evaluators](../architecture/graph-evaluators.md).

## Run names and feedback keys

Run names are stable identifiers worth knowing when reading traces: `exact_match`, `levenshtein_distance`, `embedding_similarity`, `json_match_evaluator` (feedback keys `json_match:<base_key>`), `trajectory_<mode>_match`, `code_llm_as_judge`, and the judge family below. For the LLM-as-judge wrapper the derivation is:

- **Python:** `llm_as_judge` when `feedback_key == "score"` (the default), else `llm_as_<feedback_key>_judge`.
- **JS:** the ternary is inverted — `llm_as_judge` when `feedbackKey !== "score"`, else `llm_as_<feedbackKey>_judge`.

The two languages therefore never produce the same run name for the same feedback key: the Python default yields `llm_as_judge` while the JS default yields `llm_as_score_judge`, and a key like `correctness` yields `llm_as_correctness_judge` in Python but `llm_as_judge` in JS. Anything correlating judge runs by name across languages must account for this; match on the result's `key` field instead.

## Test suites depend on the live LangSmith service

The integration test suites are not hermetic — they need a working LangSmith deployment:

- **LangChain Hub prompts.** The LLM-judge suites push three prompts to LangChain Hub before running: `test-equality`, `equality-1-message`, and `simple-equality-structured`. Python does this in a session-scoped autouse `setup_prompts` fixture (`test_llm.py`, `test_llm_async.py`); JS does it in `beforeAll` (`llm.test.ts`). Push failures are tolerated with a "may already exist" log, but tests then pull the prompts back with `Client().pull_prompt(...)` / `hub.pull(...)`, so the prompts must exist in the account's Hub — a missing or unreachable LangSmith API key fails those tests.
- **Tracing at runtime.** With `LANGSMITH_TRACING="true"` set (as CI does), LangChain model calls emit traces to `LANGSMITH_ENDPOINT`, making every judge call inspectable in the LangSmith UI.
- **Hang protection around the service.** `python/tests/conftest.py` patches `AsyncExperimentResults._process_data` to always notify waiters: LangSmith's `aevaluate` background task only notified waiters on success, so a transient LangSmith API error deadlocked `async for` iteration (observed in CI as the Python job stalling on `test_embedding_similarity_aevaluate`). The same conftest fills a 90-second read / 10-second connect timeout into any OpenAI or Anthropic client created without one, so stalled judge calls fail with a timeout error instead of hanging past the 300-second pytest-timeout limit. The CI jobs' own 20-minute (Python) and 15-minute (JS) timeouts cover hangs outside tests, such as LangSmith uploading results at interpreter exit.

## CI environment and gateway routing

Both jobs in `.github/workflows/integration_tests.yml` (Python: `uv run pytest tests -v --durations=20`; JS: `yarn test`, with `dotenv/config` loaded by `vitest.config.ts` so local runs can source a `.env`) configure LangSmith and model routing through environment variables:

| Variable | Source | Role |
| --- | --- | --- |
| `LANGSMITH_TRACING` | literal `"true"` | Enables tracing for LangChain integrations |
| `LANGSMITH_ENDPOINT` | secret | LangSmith API endpoint |
| `LANGSMITH_API_KEY` | secret | Authenticates tracing/feedback/Hub calls |
| `OPENAI_API_KEY` | secret | Authenticates model calls |
| `OPENAI_BASE_URL` | secret | Routes OpenAI model calls (through the gateway in CI) |
| `GOOGLE_API_KEY` | secret | Google model calls |
| `LANGSMITH_GATEWAY` | secret | When set, langchain integrations route model calls through the LangSmith gateway |
| `LANGSMITH_GATEWAY_API_KEY` | `secrets.LANGSMITH_GATEWAY_API_KEY \|\| secrets.OPENAI_API_KEY` | Authenticates against the gateway |

```mermaid
flowchart TD
    A["CI job environment"] --> B{"LANGSMITH_GATEWAY set"}
    B -- "yes" --> C["langchain model calls route through the gateway"]
    C --> D["authenticate with LANGSMITH_GATEWAY_API_KEY falling back to OPENAI_API_KEY"]
    B -- "no" --> E["langchain model calls go to provider APIs"]
    E --> F["authenticate with OPENAI_API_KEY via OPENAI_BASE_URL"]
```

*Model-call routing in CI: setting LANGSMITH_GATEWAY switches both the endpoint and the authenticating credential for langchain model calls.*

The gateway fallback is load-bearing, per the workflow's own comment: when `LANGSMITH_GATEWAY` is set, langchain integrations authenticate with `LANGSMITH_GATEWAY_API_KEY`, falling back to `LANGSMITH_API_KEY` — which is *not* valid for the gateway. CI therefore sets `LANGSMITH_GATEWAY_API_KEY` to the gateway secret or, failing that, `OPENAI_API_KEY` (the credential already valid against the gateway via `OPENAI_BASE_URL`). Changing `LANGSMITH_GATEWAY` without fixing the key pair breaks authentication of model calls even though tracing variables are unchanged.

Both jobs also gate execution on event type and changed paths (skipping dependabot; running on pushes, on PRs labeled `release`, when the language's files changed, and on manual dispatch), so a docs-only PR runs neither suite — and therefore never touches LangSmith.

## Related pages

- [Evaluator Pipeline](../architecture/evaluator-pipeline.md) — the factory/scorer/result pipeline the wrapper sits in
- [Graph Evaluators](../architecture/graph-evaluators.md) — the Python-only module that bypasses the wrapper for per-node tracing
- [Test Suite](../testing/test-suite.md) — the mirrored pytest/vitest suites these mechanisms run under
