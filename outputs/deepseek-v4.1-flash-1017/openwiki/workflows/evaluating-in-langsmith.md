---
type: "Reference"
title: "Running Evaluators as LangSmith Tests and Experiments"
openwiki_generated: true
verified:
  - by: openwiki/0.9.0
    at: 2026-11-22T06:35:55.214Z
sources:
  - id: openwiki-source-9069a5dd5fbb579fbd5470ce
    resource: repo://.github/workflows/integration_tests.yml
  - id: openwiki-source-e69e675fc7dafbe8417724b8
    resource: repo://js/src/llm.ts
  - id: openwiki-source-b6269ab2afc11cabf0cdfd9e
    resource: repo://js/src/simulators/multiturn.ts
  - id: openwiki-source-0dbc32879564803e6eb6a2d2
    resource: repo://js/src/tests/json.test.ts
  - id: openwiki-source-88443dbfb7906dda597810ba
    resource: repo://js/src/tests/quality_prompts.test.ts
  - id: openwiki-source-c56f1b57a91c0257ea54880b
    resource: repo://js/src/tests/security_prompts.test.ts
  - id: openwiki-source-5bf8ff938ae4b41a8a529f85
    resource: repo://js/src/trajectory/llm.ts
  - id: openwiki-source-17fff406a15b557656abe6c0
    resource: repo://js/src/types.ts
  - id: openwiki-source-c4e0ecc58f7caefd307f814b
    resource: repo://js/src/utils.ts
  - id: openwiki-source-2802349e073a7a80e82b45b8
    resource: repo://python/openevals/exact.py
  - id: openwiki-source-0706541521e88069af0ceb62
    resource: repo://python/openevals/json/match.py
  - id: openwiki-source-7cabe090296a92425b0401ed
    resource: repo://python/openevals/llm.py
  - id: openwiki-source-5183258802b8a4ebaf5c7dc1
    resource: repo://python/openevals/simulators/multiturn.py
  - id: openwiki-source-3dd325e0771cfa9e28a8b1fb
    resource: repo://python/openevals/trajectory/match.py
  - id: openwiki-source-42cc7be823ed8c266de68673
    resource: repo://python/openevals/trajectory/strict.py
  - id: openwiki-source-424ce989937a1f0807026789
    resource: repo://python/openevals/utils.py
  - id: openwiki-source-37578eca73f8b1ad2bdb8935
    resource: repo://python/tests/test_correctness.py
  - id: openwiki-source-f655279128c52ad3290d7858
    resource: repo://python/tests/test_exact.py
  - id: openwiki-source-a0385e51221f92462a5ed7b9
    resource: repo://python/tests/test_json.py
  - id: openwiki-source-b8654148d2204599dbb454a8
    resource: repo://python/tests/test_security_prompts.py
  - id: openwiki-source-23775c3de52f3ab95a13cb8b
    resource: repo://README.md
generated: { by: "openwiki/0.9.0", at: "2026-11-22T06:35:55.214Z" }
---


# Running Evaluators as LangSmith Tests and Experiments

Every evaluator in this repository is a plain callable that returns an `EvaluatorResult`
(`{key, score, comment, ...}`). Nothing about the library *requires* LangSmith: you can call
`exact_match` or `create_llm_as_judge` in a script and print the dict. What LangSmith adds is
the harness — a test runner that turns each call into a row in an experiment, and an
`evaluate()` function that replays a dataset through your app and your evaluators. This page
covers the consumer side of that boundary: how to author the suites, what contract the
evaluator runtime makes with the runner, and the naming and shape rules that decide whether a
score shows up in the terminal table and on a dashboard.

The long form — full walkthroughs, screenshots and the `static/img/` examples — lives in
[`/README.md`](../../README.md) under *LangSmith Integration*. This page is the orientation
plus the parts the README does not state: the two dispatch paths inside the runtime, the
feedback-key naming table, and the reference-output contract per evaluator family.

## Two runners, one evaluator surface

LangSmith offers two ways to run evals, and this library supports both without a separate
"LangSmith mode" ([`/README.md`](../../README.md#L4367-L4375)):

| Runner | Entry point | Where the evaluator call happens |
| --- | --- | --- |
| pytest integration (Python) | `@pytest.mark.langsmith` + `langsmith.testing` logging helpers | inside the test body; `pytest --langsmith-output` renders the table |
| Vitest/Jest "jestlike" (TypeScript) | `ls.describe` / `ls.test` from `langsmith/vitest` or `langsmith/jest` | inside the test callback |
| `evaluate()` / `aevaluate()` | `langsmith` `Client.evaluate` (Python) or `langsmith/evaluation` `evaluate` (TypeScript) | inside the experiment runner, once per dataset example |

Because evaluators are ordinary functions in both cases, the same factory output works
everywhere: [`python/tests/test_exact.py`](../../python/tests/test_exact.py#L45-L62) calls the
very `exact_match` it asserts on inside one file and passes it straight to
`client.evaluate(...)`/`client.aevaluate(...)` in another, and
[`js/src/tests/quality_prompts.test.ts`](../../js/src/tests/quality_prompts.test.ts#L1-L60)
builds `createLLMAsJudge` evaluators inside `ls.describe` blocks.

## Environment and credentials

Two different sets of variables are in play, and conflating them is the most common setup
failure.

**LangSmith itself** — required for both the test runners and `evaluate()`
([`/README.md`](../../README.md#L4377-L4381)):

```bash
export LANGSMITH_API_KEY="your_langsmith_api_key"
export LANGSMITH_TRACING="true"
```

`LANGSMITH_TRACING="true"` is what makes the library's `traceable`-wrapped scorer runs
actually upload; without it the tests still pass locally but no runs or feedback land in
LangSmith. `LANGSMITH_ENDPOINT` is only needed when pointing at a non-default deployment —
CI sets it explicitly, so a workspace other than the public one is normal for this repo.

**The judge / embedding provider** — every LLM-as-judge or embedding evaluator talks to a real
model, so the provider key must be present too. The quickstart uses
`OPENAI_API_KEY` ([`/README.md`](../../README.md#L33-L37)); some prebuilt prompts require other
providers (`GOOGLE_API_KEY` for the Gemini-backed voice/multimodal prompts).

**CI injects all of these as secrets.** Both jobs of
[`.github/workflows/integration_tests.yml`](../../.github/workflows/integration_tests.yml#L89-L116)
and its JS counterpart export `LANGSMITH_TRACING: "true"`, `LANGSMITH_ENDPOINT`,
`LANGSMITH_API_KEY`, `OPENAI_API_KEY`, `OPENAI_BASE_URL`, `GOOGLE_API_KEY`, and the
`LANGSMITH_GATEWAY*` pair, all from `secrets.*`. The gateway variables matter when
`LANGSMITH_GATEWAY` is set: LangChain integrations then authenticate with
`LANGSMITH_GATEWAY_API_KEY`, falling back to `OPENAI_API_KEY`, because the plain
`LANGSMITH_API_KEY` is not valid for the gateway. Locally, `.env` is gitignored at the
repository root; the JS suite loads it via `setupFiles: ["dotenv/config"]` in
[`js/vitest.config.ts`](../../js/vitest.config.ts#L1-L8), and the Python dev group installs
`pytest-dotenv`, which reads the same file.

## Inside a test case versus outside it

This is the single most important runtime distinction for anyone writing LangSmith suites,
because it decides whether a score is visible at all.

Every evaluator funnels its scorer through one wrapper — `_run_evaluator`/`_arun_evaluator`
in Python, `_runEvaluator` in TypeScript. That wrapper is the only place that talks to the
test runner, and it branches on whether a LangSmith test case is active
([evaluator runtime](../architecture/evaluator-runtime.md),
[LangSmith integration](../integrations/langsmith-tracing.md)):

| | Test case active | No test case |
| --- | --- | --- |
| Python detection | `langsmith.testing._internal._TEST_CASE` is set | unset |
| Python effect | scorer runs in `t.trace_feedback(name=run_name)`, then `t.log_feedback(key, score, comment)` per result | scorer runs under `@traceable`, run metadata stamped |
| TypeScript detection | `isInTestContext()` from `langsmith/utils/jestlike` | false |
| TypeScript effect | `wrapEvaluator(runScorer)(params, {name, metadata})` | `traceable(runScorer, {name, metadata})` |
| Result visible in the runner's table | yes | no — a trace is emitted, nothing is scored |

Concretely, in Python the branch is
[`python/openevals/utils.py`](../../python/openevals/utils.py#L264-L296) (sync) and its async
twin; in TypeScript it is
[`js/src/utils.ts`](../../js/src/utils.ts#L378-L396). Two consequences follow directly:

- A script that calls an evaluator outside a test case and outside `evaluate()` produces a
  trace and a returned dict — nothing else. Printing the dict is the only feedback you get.
- Only `key`, `score` and `comment` reach `log_feedback`. A result's `metadata` and
  `source_run_id`/`sourceRunId` are *not* forwarded there; metadata reaches LangSmith as run
  metadata (Python) or merely rides on the returned object (TypeScript).

The TypeScript side has one further wrinkle worth knowing: the library exports no
`logFeedback` call at all — the jestlike wrapper is the only mechanism inside `/js/src`, and
the README's vitest example additionally performs an explicit
`ls.logFeedback({ key: result.key, score: result.score })` using the evaluator's returned
fields ([`/README.md`](../../README.md#L4441-L4468)). If a TypeScript evaluator's score is
missing from a run, check first whether the test was inside `ls.describe`/`ls.test` and second
whether that explicit call was made.

## Minimal pytest

Python tests carry `@pytest.mark.langsmith`, log the case inputs/outputs/references with
`langsmith.testing`, and simply call the evaluator — logging is the wrapper's job once the
test case exists.

```python
import pytest
from langsmith import testing as t

from openevals.llm import create_llm_as_judge
from openevals.prompts import CORRECTNESS_PROMPT

correctness = create_llm_as_judge(
    prompt=CORRECTNESS_PROMPT,
    feedback_key="correctness",
    model="openai:gpt-5.6-sol",
)

@pytest.mark.langsmith
def test_correctness():
    inputs = "How much has the price of doodads changed in the past year?"
    outputs = "Doodads have increased in price by 10% in the past year."
    reference_outputs = "The price of doodads has decreased by 50% in the past year."
    t.log_inputs({"question": inputs})
    t.log_outputs({"answer": outputs})
    t.log_reference_outputs({"answer": reference_outputs})

    correctness(
        inputs=inputs,
        outputs=outputs,
        reference_outputs=reference_outputs,
    )
```

```bash
pytest test_correctness.py --langsmith-output
```

`--langsmith-output` is what prints the per-test feedback table in the terminal. The
repository's own suites are the same shape: [`python/tests/test_correctness.py`](../../python/tests/test_correctness.py#L1-L42)
asserts `eval_result["score"]`, and the prompt suites call `t.log_reference_outputs` with the
expected score when the "reference" is a judgement rather than an answer
([`python/tests/test_security_prompts.py`](../../python/tests/test_security_prompts.py#L15-L28)).
CI itself runs plain `uv run pytest tests -v --durations=20` without
`--langsmith-output`, so the table is a local affordance; CI relies on assertions and on the
uploaded experiment.

## Minimal vitest

The TypeScript tests use the jestlike API: `ls.describe` wraps a suite, `ls.test` supplies the
case metadata (`inputs`, `referenceOutputs`) and hands those values to the callback.

```ts
import * as ls from "langsmith/vitest";
// import * as ls from "langsmith/jest";

import { createLLMAsJudge, CORRECTNESS_PROMPT } from "openevals";

const correctness = createLLMAsJudge({
  prompt: CORRECTNESS_PROMPT,
  feedbackKey: "correctness",
  model: "openai:gpt-5.6-sol",
});

ls.describe("Correctness", () => {
  ls.test(
    "incorrect answer",
    {
      inputs: {
        question: "How much has the price of doodads changed in the past year?",
      },
      referenceOutputs: {
        answer: "The price of doodads has decreased by 50% in the past year.",
      },
    },
    async ({ inputs, referenceOutputs }) => {
      const outputs = "Doodads have increased in price by 10% in the past year.";
      ls.logOutputs({ answer: outputs });

      const result = await correctness({ inputs, outputs, referenceOutputs });
      ls.logFeedback({ key: result.key, score: result.score });
    }
  );
});
```

```bash
vitest run test_correctness.eval.ts
```

`ls.test.each([...])` is the parametrisation idiom the repository uses for evaluator-only
suites that do not need per-case metadata beyond `{ inputs: {} }` — see
[`js/src/trajectory/tests/trajectory.test.ts`](../../js/src/trajectory/tests/trajectory.test.ts#L10-L35),
which derives `trajectoryMatchMode` and `feedbackKey` from the table. Vitest's own config caps
each test at 120 s ([`js/vitest.config.ts`](../../js/vitest.config.ts#L1-L8)).

## Running an experiment with `evaluate()` / `aevaluate()`

The second path replays a LangSmith dataset: a target function produces outputs per example, and
each evaluator is invoked with the example's `inputs`, the target's `outputs`, and the example's
`reference_outputs`. In Python the target is passed positionally and the dataset by name;
`aevaluate()` takes an async target and returns an async iterator of results.

```python
from langsmith import Client
from openevals.exact import exact_match, exact_match_async

client = Client()

# sync
results = client.evaluate(lambda inputs: inputs, data="json", evaluators=[exact_match])
for r in results:
    print(r["evaluation_results"]["results"][0].score)

# async
async def target(inputs):
    return inputs

async def main():
    res = await client.aevaluate(target, data="json", evaluators=[exact_match_async])
    async for r in res:
        print(r["evaluation_results"]["results"][0].score)
```

```ts
import { evaluate } from "langsmith/evaluation";

await evaluate(target, { data: datasetName, evaluators: [myEvaluator] });
```

The Python suites assert exactly this shape — `r["evaluation_results"]["results"][0].score is not
None` — for deterministic, embedding, JSON-match and async variants
([`python/tests/test_exact.py`](../../python/tests/test_exact.py#L45-L62),
[`python/tests/test_json.py`](../../python/tests/test_json.py#L708-L720),
[`python/tests/test_json_async.py`](../../python/tests/test_json_async.py#L584-L596)), and they
all point at a dataset literally named `json` created in the workspace CI uses.

The path through the runner looks like this:

```mermaid
sequenceDiagram
    participant Dataset as LangSmith dataset example
    participant Runner as evaluate or aevaluate runner
    participant App as target app function
    participant Eval as evaluator call
    participant LS as LangSmith run tree

    Runner->>Dataset: read one example with inputs and reference outputs
    Runner->>App: invoke target with example inputs
    App-->>Runner: outputs plus the app run
    Runner->>Eval: call evaluator with inputs, outputs, reference outputs
    Eval->>Eval: build feedback key, score, comment
    Eval->>LS: create traceable scorer run with run name and ls metadata
    Eval-->>Runner: EvaluatorResult or list of results
    Runner->>LS: attach feedback to the example run keyed by feedback key
```

*One dataset example through `evaluate()`: the app run and the evaluator run are separate children of the experiment, and the score is attached by feedback key.*

Two wrapping rules make the difference between an experiment that reports and one that errors:

- **Python: return exactly one result.** The README's `wrapped_conciseness_evaluator` raises
  `TypeError("Expected a single evaluation result")` when a prebuilt evaluator returns a
  `list`, because a multi-result evaluator (JSON match, trajectory match on some paths) yields
  several feedback rows the runner cannot attribute on its own
  ([`/README.md`](../../README.md#L4506-L4518)).
- **Wrap only when the signature differs.** If an evaluator accepts exactly
  `inputs`/`outputs`/`reference_outputs`(`referenceOutputs`), it can be passed straight into
  `evaluators=[...]`; wrappers exist to map extra parameters or to narrow a list to one result.
  The README states this explicitly as a tip.

There is also a runner-visible gap to keep in mind: the TypeScript attribution assertion lives in
`test.skip("test json match works with evaluate", ...)`
([`js/src/tests/json.test.ts`](../../js/src/tests/json.test.ts#L1077-L1095)), so the
`sourceRunId` passthrough is *not* exercised by CI. Do not treat a green JS run as proof that
child-run attribution works.

## Feedback keys: what dashboards group by

A feedback key is the metric's identity. Experiments, dashboards, and regression comparisons
group by it, so reusing `score` for everything — the default — makes two different judges
indistinguishable. The `comment`/`reasoning` string is per-row prose; the key is the column.

In the single-result branch the key is exactly the `feedback_key`/`feedbackKey` you pass to the
factory. In the multi-result branch the scorer's own dict key wins and `feedbackKey` is ignored
([evaluator runtime](../architecture/evaluator-runtime.md)). What each family produces:

| Evaluator | Feedback key | Configured or fixed |
| --- | --- | --- |
| `create_llm_as_judge` / `createLLMAsJudge` | `feedback_key` / `feedbackKey`, default `"score"` | configured |
| trajectory LLM judge | `feedback_key` / `feedbackKey`, default `"trajectory_accuracy"` | configured |
| code LLM judge | `feedback_key` / `feedbackKey`, default `"code_correctness"` | configured |
| JSON match, per-key mode | `json_match:<field>`, one row per output field | fixed prefix |
| JSON match, `aggregator="average"` / `"all"` | `json_match:average` / `json_match:all` | fixed |
| trajectory match | `trajectory_<mode>_match` (`strict`, `unordered`, `subset`, `superset`) | derived from mode |
| `exact_match` / `exactMatch` | `exact_match` | fixed |
| `levenshtein_distance` / `levenshteinDistance` | `levenshtein_distance` | fixed |
| embedding similarity | `embedding_similarity` | fixed |
| code typesafe / sandbox checkers | `mypy_succeeded`, `pyright_succeeded`, `typescript_succeeded`, `execution_succeeded` | fixed |

The JSON-match prefixing is visible in the assertions:
[`python/tests/test_json.py`](../../python/tests/test_json.py#L5-L60) checks
`json_match:a`/`json_match:b` for per-key output and `json_match:average`/`json_match:all` when
an aggregator is set, and the factory documents that aggregating renames the key to `json_match`
([`python/openevals/json/match.py`](../../python/openevals/json/match.py#L455-L483)). The
trajectory key is derived from the mode inside the factory
([`python/openevals/trajectory/match.py`](../../python/openevals/trajectory/match.py#L84-L104)).

Feedback keys and *run names* are separate identifiers, and the two languages disagree about
the latter for judges. Python builds
`"llm_as_judge" if feedback_key == "score" else f"llm_as_{feedback_key}_judge"`
([`python/openevals/llm.py`](../../python/openevals/llm.py#L645-L665)); TypeScript builds the
mirror image, using the plain `"llm_as_judge"` whenever `feedbackKey !== "score"`
([`js/src/llm.ts`](../../js/src/llm.ts#L652-L665)). Filtering traces by run name across both
packages therefore needs `llm_as_judge*`, while feedback keys match exactly across languages.
Run names also land in the run metadata as `__ls_evaluator`, alongside `__ls_framework` and
`__ls_language`, which is how you tell a Python run from a JS run in a mixed workspace
([LangSmith integration](../integrations/langsmith-tracing.md)).

## Reference outputs across evaluator families

`reference_outputs` (Python) / `referenceOutputs` (TypeScript) is the third universal parameter,
but its status ranges from "required" to "ignored". Passing it everywhere is harmless; assuming
it is optional is not.

| Family | Relationship to reference outputs |
| --- | --- |
| `exact_match`, `levenshtein_distance`, embedding similarity | **Required.** Each scorer raises naming both parameters when either is `None`/`null` ([`python/openevals/exact.py`](../../python/openevals/exact.py#L8-L11), [`js/src/exact.ts`](../../js/src/exact.ts#L3-L12)) |
| trajectory match (`strict`/`unordered`/`subset`/`superset`) | **Required**, normalised to OpenAI messages before scoring; missing values raise (`"Strict trajectory match requires both outputs and reference_outputs"`) ([`python/openevals/trajectory/match.py`](../../python/openevals/trajectory/match.py#L84-L104), [`python/openevals/trajectory/strict.py`](../../python/openevals/trajectory/strict.py#L23-L32)) |
| JSON match | **Required** keyword; it is the comparison target for every field ([`python/openevals/json/match.py`](../../python/openevals/json/match.py#L506-L521)) |
| LLM-as-judge with a prompt containing `{reference_outputs}` | Required *by the prompt*: `correctness`, `code_correctness`, `hallucination`, trajectory accuracy. Omitting it raises `KeyError` from the f-string formatting — the behaviour [`python/tests/test_correctness.py`](../../python/tests/test_correctness.py#L18-L23) asserts |
| LLM-as-judge with a prompt without the placeholder | Ignored. `None`/`undefined` values are filtered out before formatting, so reference-free prompts (`conciseness`, `toxicity`, …) never see it ([`python/openevals/llm.py`](../../python/openevals/llm.py#L190-L215), [`js/src/llm.ts`](../../js/src/llm.ts#L260-L300)) |
| code evaluators | Optional; forwarded to the underlying checker so a snippet can be compared against a reference solution ([`python/openevals/code/base.py`](../../python/openevals/code/base.py#L130-L185)) |

Two gotchas when moving between languages:

1. **Invocation is camelCase, prompts are snake_case.** TypeScript evaluators destructure
   `referenceOutputs` from the call params, but a prompt template still uses
   `{reference_outputs}` — the placeholder is prompt contract, not host-language API
   ([parity between languages](../architecture/parity-between-languages.md)). The shared
   `SimpleEvaluator` type alias in `js/src/types.ts` still declares `reference_outputs`, so trust
   the concrete evaluators and the tests over the alias.
2. **Reference outputs are stringified.** For judges, dicts and message lists are JSON-encoded
   before being substituted into the prompt, so a reference that reads well as a Python dict
   still appears as JSON to the model.

Multiturn simulations take reference outputs one level up: you pass `reference_outputs` /
`referenceOutputs` to the simulation, which forwards the final trajectory as `outputs` and the
reference to each `trajectory_evaluators` / `trajectoryEvaluators` entry
([`python/openevals/simulators/multiturn.py`](../../python/openevals/simulators/multiturn.py#L274-L290),
[multiturn simulation](../architecture/multiturn-simulation.md)). The simulator catches per-evaluator
exceptions and prints them rather than failing, so a broken trajectory evaluator shows up as a
missing row, not a red test.

## Score shapes the runners accept

The wrapper is transparent about values but strict about *structure*, and the two runners add
their own expectations. Mismatches here are the usual cause of "the test passes but no feedback
appears".

| Scorer returns | Wrapper result | Runner consequence |
| --- | --- | --- |
| `bool` / `float` | one result keyed by the feedback key | one feedback row |
| `(score, comment)` or `(score, comment, metadata)` (Python) / `[score, comment, metadata]` (TS) | one result with reasoning | one feedback row with a comment |
| dict of `key → score` | one result **per entry**, keyed by the dict keys | several feedback rows; a Python `list`, which `evaluate()` wrappers must narrow |
| dict of `key → {score, reasoning, metadata}` | same, with reasoning/metadata carried | several rows, plus `source_run_id` when supplied |
| a bare dict without `"score"` | raises `ValueError` (Python) / `Error` (TS) | test fails, no feedback |
| tuple of arity ≠ 2 or 3 (Python only) | raises `ValueError` | test fails |
| a schema-shaped dict from `output_schema` | returned **verbatim**, no normalization and no feedback | you must log the metric yourself |

Three operational corollaries:

- **Scores must be `bool` or `number`.** Nothing validates this, but a string or nested object
  lands in the feedback column as-is and dashboards cannot aggregate it.
- **Structured-output judges opt out.** When `output_schema`/`outputSchema` (or a
  `StructuredPrompt`) is supplied, `create_llm_as_judge` calls the wrapper with
  `return_raw_outputs=True`; Python skips `log_feedback` entirely, and TypeScript only changes
  the returned shape. The README's guidance is to log feedback keys manually in that case and,
  for `evaluate`, to wrap the evaluator so it maps the schema dict into
  `{key, score}` ([`/README.md`](../../README.md#L889-L893)).
- **`source_run_id` is attribution, not data.** It rides on the result so LangSmith can attach
  the row to a child run; it is never passed to `log_feedback`. The wrapper only copies it —
  the JSON-match evaluators are the producers.

## Operational notes

- **Two clocks.** Python's suite is bounded by `timeout = 300` with `timeout_method = "signal"`
  in [`python/pyproject.toml`](../../python/pyproject.toml#L46-L65), inside a 20-minute job
  limit; Vitest caps each test at 120 s inside a 15-minute job. The workflow comments call out
  hangs *outside* tests — LangSmith uploading results at interpreter exit is named — as the
  reason the job limits exist. See [Test Strategy](../testing/test-strategy.md) for the
  conftest patches (lost-wakeup in `AsyncExperimentResults`, injected provider timeouts) that
  keep a transient API error from turning into a stalled job.
- **Path filtering.** The integration jobs run only when `git diff origin/main HEAD` touches the
  relevant package (`python/**/*.py`, `python/pyproject.toml`, `python/uv.lock`, or
  `js/**/*.js|ts|jsx|tsx`, `js/package.json`, `js/yarn.lock`), when the PR carries the `release`
  label, on push to `main`, or via `workflow_dispatch`; Dependabot actors are skipped
  ([`.github/workflows/integration_tests.yml`](../../.github/workflows/integration_tests.yml#L9-L34)).
  A doc-only change will therefore show green CI without having exercised any evaluator.
- **Everything talks to real providers.** There are no fixtures: CI spends real tokens against
  the gateway, which is why the judge model strings are pinned per test and why a missing
  provider secret surfaces as an auth error rather than a skip.

## Where to read next

- The wrapper internals, result contract and per-branch normalization:
  [Evaluator Runtime](../architecture/evaluator-runtime.md).
- Test-context detection, run names, metadata keys, and the `__ls_*` conventions:
  [LangSmith Integration](../integrations/langsmith-tracing.md).
- Writing an evaluator that behaves correctly under both runners:
  [Adding an Evaluator](adding-an-evaluator.md).
- Multi-turn app evaluation with the same trajectory evaluators:
  [Multiturn Simulation](../architecture/multiturn-simulation.md).
- CI wiring, gating and secrets:
  [CI and Docs Automation](../operations/ci-and-docs-automation.md).
