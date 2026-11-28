---
type: integration
title: LangSmith Integration
description: How openevals evaluators trace themselves with LangSmith's traceable, stamp run-tree metadata (__ls_framework, __ls_evaluator, __ls_language), emit feedback keys that work with langsmith evaluate, pytest and vitest/jest, and propagate source_run_id.
tags: [langsmith, tracing, feedback, pytest, vitest, evaluate, run-tree, source-run-id]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-22T07:28:42.307Z
sources:
  - id: openwiki-source-60325918b9045838d8f3fef0
    resource: repo://js/src/json/match.ts
  - id: openwiki-source-e69e675fc7dafbe8417724b8
    resource: repo://js/src/llm.ts
  - id: openwiki-source-0dbc32879564803e6eb6a2d2
    resource: repo://js/src/tests/json.test.ts
  - id: openwiki-source-c4e0ecc58f7caefd307f814b
    resource: repo://js/src/utils.ts
  - id: openwiki-source-0706541521e88069af0ceb62
    resource: repo://python/openevals/json/match.py
  - id: openwiki-source-7cabe090296a92425b0401ed
    resource: repo://python/openevals/llm.py
  - id: openwiki-source-424ce989937a1f0807026789
    resource: repo://python/openevals/utils.py
  - id: openwiki-source-4813c6f9beb57ce16752efa8
    resource: repo://python/tests/conftest.py
  - id: openwiki-source-492c586985f80872db320a19
    resource: repo://python/tests/test_embedding_similarity.py
generated: { by: "openwiki/0.9.0", at: "2026-11-22T07:28:42.307Z" }
---

# LangSmith Integration

openevals evaluators are built to be dropped straight into LangSmith. Every evaluator runs through one shared wrapper, `_run_evaluator` in Python or `_runEvaluator` in JS. The wrapper does three jobs:

- It runs the scorer inside a LangSmith trace.
- It tags that trace with identifying metadata.
- It returns, and in test contexts logs, feedback records shaped the way LangSmith expects.

This page covers only the LangSmith-facing behavior. The evaluator contract and score normalization are in [Evaluator Core](../architecture/evaluator-core.md). The simulators that trace their own runs are in [Multiturn Simulators](../architecture/multiturn-simulators.md). How the suite exercises these paths is in [Test Strategy](../testing/test-strategy.md).

Main entrypoints:

- Python: `_run_evaluator`, `_arun_evaluator` and the `_untyped` variants in `python/openevals/utils.py`.
- JS: `_runEvaluator` and `_runEvaluatorUntyped` in `js/src/utils.ts`.

## Three ways an evaluator gets called

The same evaluator callable works in three LangSmith settings. The wrapper picks the behavior by checking whether a test context is active.

| Caller | Detection | What the wrapper does |
| --- | --- | --- |
| `client.evaluate` / `aevaluate`, or a direct call | no test case active | Runs the scorer under a traced run named `run_name`. Returns the `EvaluatorResult` or list, and LangSmith turns it into feedback. |
| pytest with `@pytest.mark.langsmith` | `_TEST_CASE.get()` is truthy (imported from `langsmith.testing._internal`) | Opens `t.trace_feedback(name=run_name)`, runs the scorer, enriches the run tree, and calls `t.log_feedback` for each result. |
| vitest/jest via `langsmith/utils/jestlike` | `isInTestContext()` | Delegates to LangSmith's `wrapEvaluator`, which handles run creation and feedback logging. |

```mermaid
flowchart TD
    A["evaluator called"] --> B{"in LangSmith test context?"}
    B -- "no" --> C["traceable scorer run"]
    C --> D["Python: stamp metadata on current run tree"]
    D --> R["return EvaluatorResult or list"]
    B -- "pytest" --> E["trace_feedback name=run_name"]
    E --> F["traceable scorer run"]
    F --> G["stamp metadata and inputs on run tree"]
    G --> H["log_feedback key score comment"]
    H --> R
    B -- "vitest or jest" --> I["wrapEvaluator with metadata"]
    I --> R
```

Caption: the three call paths of the shared evaluator wrapper. The pytest branch is Python-only and the `wrapEvaluator` branch is JS-only.

The result is always returned to the caller in every branch. The test-context branches additionally log feedback as a side effect.

## Tracing with `@traceable`

### Python

`_run_evaluator_untyped` defines an inner `_run_scorer` decorated with `@traceable(name=run_name)`. The async twin `_arun_evaluator_untyped` does the same, and it awaits the scorer only if it is a coroutine function. The scorer's raw return value is normalized inside the traced function. As a result, the run's outputs are the final `EvaluatorResult` objects rather than the scorer's raw return. With `return_raw_outputs=True`, the scorer's raw return is passed through unchanged.

### JS

Outside a test context, `runScorer` is wrapped with `traceable(runScorer, { name, metadata })` and called with `extra ?? {}`. Inside a test context it is wrapped with `wrapEvaluator(runScorer)(extra ?? {}, { name, metadata })`. Both pass the same metadata block.

### LLM and other nested runs

Other parts of the library also create child runs. They show up nested under the evaluator run when called from inside it.

- The OpenAI-client judge path in `llm.py` and `llm.ts` wraps the `chat.completions.create` call in a `traceable` with `run_type="llm"` and `ls_provider`, `ls_model_name` and `ls_model_type` metadata. This makes the judge call appear as an LLM run with model info in LangSmith.
- The multiturn simulators and graph nodes use `traceable` for their own run names. See [Multiturn Simulators](../architecture/multiturn-simulators.md).

## Run-tree metadata

Three reserved metadata keys identify an openevals evaluator run:

| Key | Value |
| --- | --- |
| `__ls_framework` | The `ls_framework` argument, which defaults to `"openevals"`. |
| `__ls_evaluator` | The evaluator's `run_name`, for example `json_match_evaluator`. |
| `__ls_language` | `"python"` or `"js"`, set by the implementation. |

Python and JS differ in how they apply these keys.

- **JS** passes them as `metadata` to `traceable` or `wrapEvaluator`. They are set on the run when it is created. The value of `__ls_framework` is `ls_framework ?? "openevals"`.
- **Python** applies them after the scorer returns, in `_add_metadata_and_inputs_to_run_tree`. The function reads `get_current_run_tree()`. If a run tree exists, it sets the three keys on it. Because the call happens after the traced scorer function has returned, the run tree it sees is the enclosing one. Inside pytest that is the `trace_feedback` run. Under `client.evaluate` it is the evaluator run that LangSmith opened. With no tracing context at all, `get_current_run_tree()` returns `None` and nothing is stamped.
- Python also copies each result's `metadata` dict into `rt.metadata`, for both single and list results. In a test case it additionally sets `rt.inputs` to `{"inputs": ..., "reference_outputs": ...}`, but only when at least one of those kwargs was provided. Otherwise the run's inputs are left alone.
- `ls_framework` is a parameter on every wrapper function. The shipped evaluators leave it at the default, so the extension point exists but no built-in evaluator overrides it. A library layered on openevals can pass its own framework name.

## Feedback keys and result shape

Every evaluator returns an `EvaluatorResult` (or a list of them) with `key`, `score`, `comment`, `metadata` and optionally `source_run_id` (`sourceRunId` in JS). LangSmith's `evaluate` reads `key` and `score` as the feedback key and value. Each evaluator constructor provides a default `feedback_key`, which is `embedding_similarity` for the embedding evaluator, for instance.

The scorer can return several shapes. The wrapper turns them into results as follows.

- A bare number or boolean becomes one result with the evaluator's `feedback_key`.
- A tuple (Python) or array (JS) of `(score, reasoning[, metadata])` becomes one result with `comment=reasoning`. A Python tuple of any other length raises `ValueError`.
- A dict of `{key: value}` becomes a list of results, one per key. The dict key becomes the feedback key. Each value may be a plain score or a dict with `score`, `reasoning`, `metadata` and the source run id. A dict value without a `score` key raises an error.
- In Python only, a dict value may also be a list. Each list item then becomes its own result under the same key.

### Feedback logged in a pytest test case

In the pytest branch, `t.log_feedback` is called with only `key`, `score` and `comment`. `metadata` and `source_run_id` are not forwarded to `log_feedback`. In JS test contexts, LangSmith's `wrapEvaluator` receives the full result objects, so what is logged depends on the SDK. In Python, `metadata` reaches LangSmith only through the run tree metadata update described above.

## `source_run_id` handling

`source_run_id` identifies the run that produced a score. LangSmith uses it to link a feedback record back to the underlying run, which is typically a judge or nested evaluator call. It is optional. The wrapper only sets it on a result when the scorer supplied a value.

- In Python, `_process_score` reads `value["source_run_id"]` from a per-key dict. The wrapper sets `result["source_run_id"]` only if it is not `None`.
- In JS, `processScore` reads `value.sourceRunId`, and the wrapper sets `result.sourceRunId` only when it is a string.
- Both implementations drop the field in the single-score paths. For a bare score, a tuple or an array, no `source_run_id` is ever set. To carry one you must use the dict-of-keys return form.
- The JSON match evaluator is the built-in producer. Its single-key path looks up the current run tree with `get_current_run_tree()` (Python) or `getCurrentRunTree(true)` (JS) and puts that run's id into the per-key result as `source_run_id` / `sourceRunId`. Python wraps the lookup in a `try/except`. JS uses optional chaining on the lookup, so the id is `undefined` when no tree exists. The result is that LangSmith can link the `json_match:<key>` feedback to the run that computed it.
- In the multi-key list-aggregation branch, results go through `_aggregate_results` and do not set the id.

The JS suite has a `test.skip`-ped test, "test json match works with evaluate". It would assert `sourceRunId` is defined on `evaluationResults.results[0]` from `evaluate`. It is skipped, so this path has no live coverage in JS.

## Using evaluators with `evaluate`, pytest and vitest

- **`client.evaluate` / `aevaluate`**: pass the evaluator directly in `evaluators=[...]`. `SimpleEvaluator` takes `inputs`, `outputs` and `reference_outputs` and tolerates extra kwargs, so LangSmith's argument-name detection works. `python/tests/test_embedding_similarity.py` does this for both the sync and async variants. It asserts that `evaluation_results["results"][0].score` is not `None`. Neither test carries `@pytest.mark.langsmith`.
- **pytest**: decorate tests with `@pytest.mark.langsmith`. The same file calls evaluators inside such tests and asserts the full result shape, for example `key == "embedding_similarity"`, `score == 1.0` and `comment is None`. Async tests combine `@pytest.mark.langsmith` with `@pytest.mark.asyncio`. Logged feedback and traces show up in the LangSmith test experiment.
- **vitest/jest**: use the `langsmith/vitest` or `langsmith/jest` wrappers. `isInTestContext()` then returns true and `wrapEvaluator` is used. The helper imports come from `langsmith/utils/jestlike` and `langsmith/traceable`.

## Operational notes and failure modes

- **Hang on API errors in `aevaluate` (test workaround).** `python/tests/conftest.py` monkeypatches `AsyncExperimentResults._process_data` so it always calls `notify_all()` on the internal condition in a `finally` block. Without it, a failure in the background task (a transient LangSmith API error) left `async for r in res` waiting forever, and the real exception was lost. With the patch, the iterator wakes, sees the task is done, and raises the actual error. This is test-only code, not shipped behavior. It is tied to LangSmith SDK internals and may need revisiting after SDK upgrades.
- **Provider client timeouts (test-only).** The same `conftest.py` fills in a 90 s request timeout and a 10 s connect timeout for OpenAI and Anthropic clients created without one. LangChain passes `timeout=None`, which the SDKs treat as no timeout. With the SDKs' default two retries the worst case is about 3 x 90 s, which stays under the 300 s pytest limit that the comment cites. Clients created with an explicit timeout keep it.
- **Private LangSmith API in Python.** The Python wrapper imports `_TEST_CASE` from `langsmith.testing._internal`. This is a private module, so SDK changes can break test-context detection without any change in openevals.
- **No run tree available.** Python metadata stamping is skipped when `get_current_run_tree()` returns `None`. The evaluator still returns its results.
- **Python vs JS asymmetry.** Python stamps metadata after the fact and logs feedback explicitly. JS delegates both to `traceable` and `wrapEvaluator`. When changing one implementation, check the other so metadata keys and feedback shape stay aligned.

## Extending

- To add a new evaluator that traces correctly, route it through `_run_evaluator` or `_arun_evaluator` in Python, or `_runEvaluator` in JS, with a distinct `run_name` and `feedback_key`. See [Evaluator Core](../architecture/evaluator-core.md).
- To attach a source run, return a dict-of-keys result whose values include `source_run_id` (Python) or `sourceRunId` (JS).
- To label runs for a downstream framework, pass `ls_framework`.
- To add extra searchable data to a run, return `metadata` in the result. In Python it is merged into the run tree metadata.
