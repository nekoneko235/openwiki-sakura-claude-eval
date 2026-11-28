---
type: "Reference"
title: "LangSmith Integration: Tracing, Feedback, and Run Metadata"
openwiki_generated: true
verified:
  - by: openwiki/0.9.0
    at: 2026-11-22T06:35:55.214Z
sources:
  - id: openwiki-source-9069a5dd5fbb579fbd5470ce
    resource: repo://.github/workflows/integration_tests.yml
  - id: openwiki-source-a562e9385a331b984ef3dffd
    resource: repo://js/src/code/base.ts
  - id: openwiki-source-60325918b9045838d8f3fef0
    resource: repo://js/src/json/match.ts
  - id: openwiki-source-e69e675fc7dafbe8417724b8
    resource: repo://js/src/llm.ts
  - id: openwiki-source-b6269ab2afc11cabf0cdfd9e
    resource: repo://js/src/simulators/multiturn.ts
  - id: openwiki-source-0dbc32879564803e6eb6a2d2
    resource: repo://js/src/tests/json.test.ts
  - id: openwiki-source-c4e0ecc58f7caefd307f814b
    resource: repo://js/src/utils.ts
  - id: openwiki-source-35431901a7364c52540cacf6
    resource: repo://python/openevals/code/base.py
  - id: openwiki-source-a5acae1c67ee6497d2802a52
    resource: repo://python/openevals/code/mypy.py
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
generated: { by: "openwiki/0.9.0", at: "2026-11-22T06:35:55.214Z" }
---


# LangSmith Integration: Tracing, Feedback, and Run Metadata

`openevals` never talks to the LangSmith HTTP API directly and never sets LangSmith
tags. It binds to the platform through a small, fixed set of SDK entry points, and
everything a LangSmith user observes — feedback rows, run names, run metadata,
parent/child structure — comes from those entry points:

| SDK entry point | Language | Where it is used |
| --- | --- | --- |
| `langsmith.traceable` | Python | scorer wrapper, judge OpenAI client call, simulation loop and its per-turn callables, graph nodes |
| `langsmith.testing` (`t`) + `langsmith.testing._internal._TEST_CASE` | Python | test-context detection, `trace_feedback`, `log_feedback` |
| `langsmith.get_current_run_tree` | Python | post-hoc run metadata/inputs stamping, `source_run_id` attribution |
| `traceable` from `langsmith/traceable` | TypeScript | scorer wrapper (no test context), judge OpenAI client call, simulation loop and per-turn callables |
| `isInTestContext`, `wrapEvaluator` from `langsmith/utils/jestlike` | TypeScript | test-context detection and feedback logging |
| `getCurrentRunTree` from `langsmith/traceable` | TypeScript | `sourceRunId` attribution |

The import lists are the whole contract: [python/openevals/utils.py](../../python/openevals/utils.py),
[python/openevals/llm.py](../../python/openevals/llm.py),
[python/openevals/simulators/multiturn.py](../../python/openevals/simulators/multiturn.py),
[js/src/utils.ts](../../js/src/utils.ts),
[js/src/llm.ts](../../js/src/llm.ts),
[js/src/simulators/multiturn.ts](../../js/src/simulators/multiturn.ts).

Because attribution is carried entirely by run metadata and the run tree, this page
documents only keys that are actually written by code. For how a scorer's return
value becomes an `EvaluatorResult`, see
[Evaluator Runtime](../architecture/evaluator-runtime.md); for end-user usage of
pytest/vitest and `evaluate()`, see
[Evaluating in LangSmith](../workflows/evaluating-in-langsmith.md); for the test
harness and its timeouts, see [Test Strategy](../testing/test-strategy.md).

## The two test-context mechanisms

Every evaluator funnels through one wrapper, and that wrapper is the only place in
the library that decides whether feedback is logged.

**Python** reads the LangSmith testing `ContextVar` directly:

```python
from langsmith.testing._internal import _TEST_CASE
```

In `_run_evaluator_untyped` / `_arun_evaluator_untyped`, `if _TEST_CASE.get():`
selects the feedback path: the scorer runs inside `with t.trace_feedback(name=run_name)`
and each normalized result is reported with `t.log_feedback(key=..., score=..., comment=...)`.
When the context is unset, the same scorer still runs under `@traceable(name=run_name)`,
but nothing is logged. See [python/openevals/utils.py](../../python/openevals/utils.py)
(`_TEST_CASE.get()` at the sync and async sites).

**TypeScript** asks the LangSmith jestlike/vitest integration:

```ts
import { wrapEvaluator, isInTestContext } from "langsmith/utils/jestlike";
```

When `isInTestContext()` is true, `_runEvaluatorUntyped` hands the scoring closure to
`wrapEvaluator(runScorer)(extra ?? {}, { name: runName, metadata })`; otherwise it
builds `traceable(runScorer, { name: runName, metadata })` and calls it. The
distinction matters because the library never calls a feedback-logging API of its own
in `/js/src` — no `logFeedback` call exists there. Everything the TypeScript side
contributes is the run name, the metadata map and the returned
`{ key, score, comment, metadata }`; how that becomes a feedback row inside a test is
`langsmith/utils/jestlike`'s job. This is also why the TypeScript path only differs
inside a `ls.describe`/`ls.test` (or jest equivalent) block: outside one,
`isInTestContext()` is false and only the trace is emitted. See
[js/src/utils.ts](../../js/src/utils.ts) and the suites that
`import * as ls from "langsmith/vitest"`. The README's vitest walkthrough shows the
consuming side, where test code calls `ls.logFeedback({ key, score })` with the
evaluator's returned fields.

```mermaid
flowchart TD
    A["public evaluator calls _run_evaluator or _runEvaluator"] --> B{"is a LangSmith test context active"}
    B -- "Python: _TEST_CASE set" --> C["scorer runs inside t.trace_feedback"]
    B -- "TS: isInTestContext true" --> D["wrapEvaluator with name and metadata"]
    B -- "no test context" --> E["traceable run with the wrapper name and metadata"]
    C --> F["t.log_feedback per result: key, score, comment"]
    C --> G["result metadata merged onto the run tree"]
    D --> H["LangSmith records the returned result as test-case feedback"]
    E --> I["trace only, no feedback"]
```

*Which of the three paths an evaluator call takes, and what each path emits.*

Three behavioural asymmetries follow from these two mechanisms and are easy to
regress:

1. **`return_raw_outputs` is not handled symmetrically.** Python skips `log_feedback`
   entirely when `return_raw_outputs` is set (the caller wants a raw structured
   object, not a score). TypeScript still calls `wrapEvaluator` in a test context and
   only afterwards returns the raw object, so the wrap/unwrap cost and any
   test-runner instrumentation still happen.
2. **Only three fields become feedback.** `t.log_feedback` receives `key`, `score`
   and `comment`. A result's `metadata` and `source_run_id`/`sourceRunId` are *not*
   forwarded there; metadata reaches LangSmith as run metadata (Python) or only on
   the returned object (TypeScript), and the source run id is what LangSmith uses to
   attach feedback to a child run.
3. **Python depends on a private LangSmith module.** `_TEST_CASE` is imported from
   `langsmith.testing._internal`. If a LangSmith SDK release stops populating that
   `ContextVar` while keeping the name, nothing raises: every evaluator silently takes
   the trace-only path, with no feedback rows and no error. That is the most likely
   shape of a future breakage, and it is invisible in a green test run.

## Run names: what appears in the trace tree

Run names are the primary handle for filtering traces in LangSmith, and they are
also copied into `__ls_evaluator`. They come from the wrapper's `run_name`
argument, which each evaluator fixes:

| Producer | Run name |
| --- | --- |
| `exact_match` / `exactMatch` | `exact_match` |
| `levenshtein_distance` / `levenshteinDistance` | `levenshtein_distance` |
| embedding similarity | `embedding_similarity` |
| trajectory matchers | dedicated factories: `trajectory_strict_match`, `trajectory_subset`, `trajectory_superset`, `trajectory_unordered_match`; the mode-parameterised factory: `trajectory_{mode}_match`; trajectory LLM judge: `llm_as_{feedback_key}_judge` |
| JSON match aggregation | `json_match_evaluator` |
| code checkers | Python: `mypy_evaluator` / `mypy_check`, `pyright_evaluator` / `pyright_check`, `e2b_execution_evaluator`, `e2b_pyright_evaluator`. TypeScript: `typescript_evaluator`, `e2b_execution_evaluator`, `e2b_typescript_evaluator`. Both: `code_llm_as_judge` |
| multiturn simulation | `multiturn_simulator` (Python) vs `multiturn_simulation` (TypeScript) |

Two naming quirks are worth knowing before writing a dashboard:

- **`createLLMAsJudge` names the run from the feedback key, and the two languages
  disagree.** Python computes
  `"llm_as_judge" if feedback_key == "score" else f"llm_as_{feedback_key}_judge"`,
  so `feedback_key="correctness"` yields `llm_as_correctness_judge`. TypeScript
  computes the mirror image: when `feedbackKey !== "score"` it uses the plain name
  `llm_as_judge`, and only `feedbackKey === "score"` produces a derived
  `llm_as_score_judge`. Filtering judge runs across both packages therefore has to
  match `llm_as_judge*` rather than a shared derived name. See
  [python/openevals/llm.py](../../python/openevals/llm.py) and
  [js/src/llm.ts](../../js/src/llm.ts). The trajectory judge factories in both
  languages use `llm_as_{feedback_key}_judge` unconditionally, so they do agree.
- **Python's async code checkers rename the run.** `create_mypy_evaluator` uses
  `mypy_evaluator` while `create_async_mypy_evaluator` uses `mypy_check` (same for
  pyright); the feedback key (`mypy_succeeded`) is unchanged, so only trace
  filtering by run name is affected.

Graph nodes (Python, experimental) follow their own rule: each node traces under its
own node name with an explicit `run_type` (`chain` by default, `llm` for
`DecisionModel`), and they pass `process_inputs` so the trace's inputs show only the
values that node actually read rather than the whole context. See
[Graph Evaluators](../architecture/graph-evaluators.md).

## Metadata contract

Both wrappers stamp the same three keys, though not always on the same run object:
TypeScript attaches them at wrapper creation, Python writes them post-hoc onto the
currently active run tree.

| Key | Value (Python) | Value (TypeScript) |
| --- | --- | --- |
| `__ls_framework` | the `ls_framework` argument, default `"openevals"` | `ls_framework ?? "openevals"` |
| `__ls_evaluator` | `run_name` | `runName` |
| `__ls_language` | `"python"` | `"js"` |

The mechanism differs:

- **TypeScript** passes the map as the `metadata` option at wrapper creation, in both
  branches (`wrapEvaluator` and `traceable`). The `extra`/params object handed to the
  scorer becomes the run's inputs, so what LangSmith shows as inputs for an evaluator
  run is exactly what the evaluator was called with (`outputs`, `referenceOutputs`,
  and any extra kwargs).
- **Python** decorates the inner scorer with `@traceable(name=run_name)` and then,
  *after* the scorer returns, calls `_add_metadata_and_inputs_to_run_tree`, which reads
  `get_current_run_tree()` at that later moment instead of holding a reference to the
  decorator's run. The lookup is guarded (`if rt is not None`), so an evaluator invoked
  with no run tree in scope stamps nothing and the `__ls_*` keys are absent for that
  call. In the test branch this happens inside the `t.trace_feedback(name=run_name)`
  scope. When a run tree is found, the three `__ls_*` keys are set. If a `results`
  value is also passed, every result's `metadata` dict is merged onto the run (later
  results overwrite colliding keys) and, when the caller also supplied an `inputs`
  dict, `rt.inputs` is replaced with it. The wrapper only builds that dict in the
  test-context branch and only when at least one of `inputs` / `reference_outputs` was
  supplied, so the trace-only branch keeps the raw call arguments as inputs.

The practical consequence: in Python, a scorer-level marker such as
`{"code_extraction_failed": True}` shows up on the trace even though it never reaches
`log_feedback`; in TypeScript the same marker is only visible on the returned result
object.

### Provider metadata on child LLM runs

The only other metadata openevals writes describes the raw OpenAI client call, so
LangSmith can attribute the child run to a provider and model:

| Key | Value |
| --- | --- |
| `ls_provider` | `"openai"` |
| `ls_model_type` | `"chat"` |
| `ls_model_name` | `model` — **with the `openai:` prefix stripped in Python, kept in TypeScript** |

That asymmetry is real and observable: Python rebinds `model = model[len("openai:"):]`
before building both the request and the metadata, while TypeScript strips the prefix
inline in the request body only, leaving the original string in `ls_model_name`. No
other `ls_*` keys are set anywhere in either package, and no run sets LangSmith
`tags`.

## Tracing child LLM calls

Two judge backends take two very different paths.

**LangChain chat models (`BaseChatModel` / `init_chat_model`) are not wrapped by
openevals.** The only call site is `judge.with_structured_output(...).invoke(...)`
(or `ainvoke`), and whatever run LangChain emits for the chat-model invocation is
what appears under the evaluator run. Structured-output options — including the
`strict` propagation for schemas that declare `strict: true` — travel through that
call and are therefore not visible as openevals metadata. See
[LLM-as-Judge Internals](../architecture/llm-as-judge.md) and
[Model Provider Integration](model-providers.md).

**The raw OpenAI-style client path is explicitly wrapped** so that the HTTP call
appears as an LLM run with provider metadata. Python decorates a local closure with
`@traceable(run_type="llm", metadata={...})` and passes no `name=`, so the run name
comes from the decorated function (`invoke_llm` for sync, `ainvoke_llm` for async).
TypeScript wraps `judge.chat.completions.create.bind(judge.chat.completions)` and
passes `run_type: "llm"` plus the explicit name `"OpenAI Chat Completion"`. Because
the wrapper accepts `**params` / a `params` object, the traced inputs are the full
request (`messages`, `model`, `response_format`), which is what makes the prompt and
the JSON schema inspectable in LangSmith.

One adjacent tracing detail belongs here because it is the only other place the
library influences a child run's name: when a code evaluator uses the `llm` extraction
strategy, Python passes `{"run_name": "extract_code"}` as the LangChain invoke config,
so the extraction call is labelled `extract_code` in the trace. The TypeScript
equivalent calls `modelWithTools.invoke(...)` with no config, so its extraction run
falls back to the LangChain-generated name — a difference to remember when looking for
the extraction step of a failing code evaluation.

```mermaid
sequenceDiagram
    participant Case as LangSmith test case
    participant Eval as evaluator run
    participant Judge as judge llm run
    Case->>Eval: invoke evaluator with inputs and outputs
    Eval->>Judge: traceable wrapper around chat completions create
    Judge-->>Eval: parsed score JSON
    Eval->>Case: feedback record with key score comment
    Eval->>Eval: stamp run metadata ls evaluator keys
```

*One LLM-as-judge call in a test context: the judge LLM run is a child of the evaluator run, and the score becomes feedback only after the response is parsed.*

## Multiturn simulations

`run_multiturn_simulation`, `run_multiturn_simulation_async` and
`runMultiturnSimulation` wrap the whole loop in one traceable run —
`multiturn_simulator` in Python (the name is on both the sync and async entry
points), `multiturn_simulation` in TypeScript, where the wrapper is created at call
time inside the exported function. Inside that run, each turn produces two child
runs named `app` and `simulated_user`, created by small `_wrap` / `_awrap` helpers
that also inject `thread_id` / `threadId` into the callable. The thread id is thus
part of the traced call arguments rather than run metadata, and it is the app's
responsibility to use it for checkpointing. Trajectory evaluators run inside the
simulation run as well, and their returned results are collected rather than logged —
feedback for them is a consequence of the evaluators' own wrappers being called.

Naming note: the Python and TypeScript simulation run names differ by suffix
(`multiturn_simulator` vs `multiturn_simulation`), the same kind of drift as the
judge naming above. See
[Multiturn Simulation](../architecture/multiturn-simulation.md).

## Attribution: how feedback finds the right run

LangSmith can attach feedback to a child run rather than to the evaluator run. The
library supports this only by passing an id through the result:

- Python's `json/match.py` captures `get_current_run_tree().id` inside its per-key
  scorers and writes it into the score dict as `source_run_id`; the wrapper copies it
  onto the `EvaluatorResult` when present.
- TypeScript's `json/match.ts` does the same with `getCurrentRunTree(true)?.id` →
  `sourceRunId`. The assertion that would prove it end-to-end lives in
  `js/src/tests/json.test.ts` as a `test.skip("test json match works with evaluate")`
  block, so that path is not exercised in CI today — treat it as unverified when
  changing attribution.

The wrapper never synthesizes an id, and never forwards it to `log_feedback`. The
run tree itself is the other attribution mechanism: feedback logged inside the test
case belongs to the test's run, and nested runs (judge LLM, `app`,
`simulated_user`) hang beneath the evaluator run. Details of the result fields are in
[Evaluator Runtime](../architecture/evaluator-runtime.md).

## Operational notes: CI, hangs, and the conftest contract

CI turns tracing on and uploads to LangSmith: both jobs export
`LANGSMITH_TRACING: "true"` with `LANGSMITH_ENDPOINT` / `LANGSMITH_API_KEY`, and the
provider traffic goes through the gateway variables described in
[CI and Docs Automation](../operations/ci-and-docs-automation.md). Because tracing is
on, scripts that read experiment results hit the LangSmith API, and that is where the
two known fragilities live
([python/tests/conftest.py](../../python/tests/conftest.py)):

- **Lost wakeup in `AsyncExperimentResults`.** `client.aevaluate()` returns an object
  whose background `_process_data` task fills a results list; each `__anext__` waits
  on an `asyncio.Condition` that the task only notifies on success. If the task
  raises (a transient LangSmith API error), `async for r in res` waits forever and the
  real exception is lost — in CI this looked like the Python job stalling at ~24%.
  The conftest replaces `AsyncExperimentResults._process_data` with a version that
  notifies waiters in a `finally` block, so `__anext__` observes completion and
  re-raises.
- **Provider clients built with no timeout.** LangChain constructs OpenAI and
  Anthropic clients with `timeout=None`, which the SDKs treat as *no timeout at all*,
  so a stalled judge or embedding call hangs until pytest-timeout fires. The conftest
  monkeypatches the four client classes to inject a 90s read / 10s connect timeout
  when the caller passed none (an explicit timeout is preserved).

Both are load-bearing, and they constrain concurrency changes: `python/pyproject.toml`
also runs every async test and fixture on one session-scoped event loop precisely
because provider SDKs cache async HTTP clients process-wide, and the pytest timeout
(`timeout = 300`, `timeout_method = "signal"`) is sized so that 3 × 90s of retries
still fails with a named `APITimeoutError` before the per-test limit. The workflow
adds an outer 20-minute job limit for hangs outside tests — its comment calls out
LangSmith result upload at interpreter exit as a concrete cause. Anyone who adds
gather/task-group fan-out over `aevaluate()` or over provider clients must keep the
notify-always patch, the injected timeouts, and the single-loop policy in place;
otherwise failures degrade from "fails in seconds with a message" to "hangs until the
job is killed". See [Test Strategy](../testing/test-strategy.md).

## Extension points

- **`ls_framework`** exists so a downstream package can republish these evaluators
  under its own `__ls_framework` value. It is a keyword-only argument defaulting to
  `"openevals"` in the Python wrappers, and the fifth positional argument in
  `_runEvaluator` / `_runEvaluatorUntyped`, where `createLLMAsJudge` passes
  `undefined` explicitly (hence the `?? "openevals"` fallback). No in-repository call
  site sets a different value.
- **Run names are caller-controlled.** Evaluators pass a literal `run_name`; nothing
  validates uniqueness, so two evaluators sharing a name are indistinguishable in
  `__ls_evaluator`.
- **Raw-output mode** (`output_schema` / `outputSchema`, or a structured prompt) is
  the supported way to bypass score normalization and return a schema-shaped object.
  In Python it also suppresses `log_feedback` for that call, so no feedback row is
  produced from the wrapper; in TypeScript the `wrapEvaluator`/`traceable` call still
  happens and only the result shape changes.
