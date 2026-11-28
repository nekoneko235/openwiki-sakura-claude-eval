---
type: "Reference"
title: "Evaluator Runtime: Result Contract, Scorer Wrapping, and Tracing Hooks"
openwiki_generated: true
verified:
  - by: openwiki/0.9.0
    at: 2026-11-22T06:35:55.214Z
sources:
  - id: openwiki-source-a562e9385a331b984ef3dffd
    resource: repo://js/src/code/base.ts
  - id: openwiki-source-74457646dd1ab81372175dfb
    resource: repo://js/src/exact.ts
  - id: openwiki-source-60325918b9045838d8f3fef0
    resource: repo://js/src/json/match.ts
  - id: openwiki-source-e69e675fc7dafbe8417724b8
    resource: repo://js/src/llm.ts
  - id: openwiki-source-2294dc193c829f51437dd04c
    resource: repo://js/src/string/embedding_similarity.ts
  - id: openwiki-source-d1fc129f818d14cf4d3259a7
    resource: repo://js/src/string/levenshtein.ts
  - id: openwiki-source-bafbe30a3dcede648e78b6b5
    resource: repo://js/src/string/tests/levenshtein.test.ts
  - id: openwiki-source-949d6702b69c20dd07fbd393
    resource: repo://js/src/tests/exact.test.ts
  - id: openwiki-source-0dbc32879564803e6eb6a2d2
    resource: repo://js/src/tests/json.test.ts
  - id: openwiki-source-17fff406a15b557656abe6c0
    resource: repo://js/src/types.ts
  - id: openwiki-source-c4e0ecc58f7caefd307f814b
    resource: repo://js/src/utils.ts
  - id: openwiki-source-35431901a7364c52540cacf6
    resource: repo://python/openevals/code/base.py
  - id: openwiki-source-2802349e073a7a80e82b45b8
    resource: repo://python/openevals/exact.py
  - id: openwiki-source-0706541521e88069af0ceb62
    resource: repo://python/openevals/json/match.py
  - id: openwiki-source-7cabe090296a92425b0401ed
    resource: repo://python/openevals/llm.py
  - id: openwiki-source-9f94564e7152a20fb0408d34
    resource: repo://python/openevals/string/embedding_similarity.py
  - id: openwiki-source-d21e25d563ce10c3c55199e3
    resource: repo://python/openevals/string/levenshtein.py
  - id: openwiki-source-3dd325e0771cfa9e28a8b1fb
    resource: repo://python/openevals/trajectory/match.py
  - id: openwiki-source-3854efe1f0cd1d960a92dedd
    resource: repo://python/openevals/types.py
  - id: openwiki-source-424ce989937a1f0807026789
    resource: repo://python/openevals/utils.py
  - id: openwiki-source-25e1c518263d1a213b885d85
    resource: repo://python/tests/code/test_code_typecheck.py
  - id: openwiki-source-f655279128c52ad3290d7858
    resource: repo://python/tests/test_exact.py
generated: { by: "openwiki/0.9.0", at: "2026-11-22T06:35:55.214Z" }
---


# Evaluator Runtime: Result Contract, Scorer Wrapping, and Tracing Hooks

Every evaluator in the repository — from the deterministic string comparators to the LLM judges and trajectory matchers — funnels a **scorer** (the pure function that produces a score) through a shared wrapper (`_run_evaluator`/`_arun_evaluator` in Python, `_runEvaluator`/`_runEvaluatorUntyped` in TypeScript). That wrapper is the only place where a raw score is turned into an `EvaluatorResult`, where run metadata is stamped, and where feedback is logged when a LangSmith test case is active.

Two consequences make this page worth reading before touching any evaluator:

1. The **score shapes** a scorer may return are an implicit public contract. Many call sites (structured-output judging, code evaluators, JSON match, trajectory matchers) depend on a specific branch.
2. The wrapper is **transparent about values**: it never coerces, stringifies, or validates what a scorer returns as a score. Every output/input normalization in the library happens in the individual evaluator, *before* the wrapper is called.

Tracing-backend specifics (traceable semantics, `wrapEvaluator`, run trees, LangSmith experiment plumbing) live in [LangSmith Integration](../integrations/langsmith-tracing.md); this page covers only what the runtime itself writes.

## The EvaluatorResult contract

`EvaluatorResult` is the returned type of essentially every public evaluator. It is a plain mapping in both languages, declared as a `TypedDict` in [python/openevals/types.py](../../python/openevals/types.py) and as a type alias in [js/src/types.ts](../../js/src/types.ts).

| Field | Python (`types.py`) | TypeScript (`types.ts`) | Meaning |
| --- | --- | --- | --- |
| metric name | `key: str` | `key: string` | feedback key the score is logged under |
| value | `score: ScoreType` (`float \| bool`) | `score: number \| boolean` | the score itself |
| justification | `comment: Optional[str]` | `comment?: string` | reasoning string from the scorer, when one exists |
| structured extras | `metadata: Optional[dict]` | `metadata?: Record<string, unknown>` | merged onto the run's metadata |
| attribution | `source_run_id: Optional[str]` | `sourceRunId?: string` | id of a child run the feedback belongs to |

The two declarations differ in a way that shows up in assertions:

- Python declares **all five keys as required**, so an emitters' result always carries `comment` and `metadata` — as the value `None` when unused. `python/tests/test_exact.py` compares against a fully populated `EvaluatorResult(key="exact_match", score=True, comment=None, metadata=None)`.
- TypeScript declares `comment`, `metadata`, and `sourceRunId` as **optional**, so unused fields are simply absent. `js/src/tests/exact.test.ts` asserts `toEqual({ key: "exact_match", score: true })`.
- The attribution id is snake_case in Python and camelCase in TypeScript, matching the conventions used pervasively in the repository ([parity](../architecture/parity-between-languages.md)).

`ScoreType` / `number | boolean` is a **type-level hint only**: neither runtime validates the score. A scorer that returns a string, a list, or an object where a scalar was expected will surface as a mis-typed `score` field rather than as an error from the wrapper. Only the dict-with-`score` branch is actually validated (see below).

## Evaluator protocols

Python defines the minimal calling convention as two `Protocol`s in `types.py`:

```python
class SimpleEvaluator(Protocol):
    def __call__(
        self,
        *,
        inputs: Optional[Any] = None,
        outputs: Any,
        reference_outputs: Optional[Any] = None,
        **kwargs,
    ) -> Union[EvaluatorResult, list[EvaluatorResult]]: ...
```

`SimpleAsyncEvaluator` is identical except for `async def __call__`. `outputs` is the only required parameter; everything else is optional keywords plus arbitrary extra kwargs (LLM prompts take extra variables, code evaluators take `context`, etc.). Factories such as `create_embedding_similarity_evaluator` and `create_trajectory_match_evaluator` return `SimpleEvaluator`/`SimpleAsyncEvaluator`, which is why the parity between them is trustworthy.

TypeScript expresses the same protocol structurally as `SimpleEvaluator` in `types.ts`: a function from `{ inputs?, outputs, reference_outputs?, [key: string]: unknown }` (note the snake_case parameter names even in TS) to `EvaluatorResult | EvaluatorResult[]`, possibly wrapped in a `Promise`.

These protocols are advisory: the wrapper's own signature is looser (`scorer: Callable` / `(params: T) => O`), so a custom evaluator can call `_run_evaluator` with any closure it likes.

## Wrapper entry points

| Language | Function | Shape | Notes |
| --- | --- | --- | --- |
| Python | `_run_evaluator` | `(run_name, scorer, feedback_key, ls_framework="openevals", **kwargs)` → `EvaluatorResult \| list` | Pins `return_raw_outputs=False`; delegates to `_run_evaluator_untyped` |
| Python | `_run_evaluator_untyped` | same + `return_raw_outputs: bool = False` → `EvaluatorResult \| list \| dict` | Used directly by `create_llm_as_judge` when a custom `output_schema` is supplied |
| Python | `_arun_evaluator` | async, same params **including** `return_raw_outputs` | Awaits coroutine scorers, calls sync ones inline |
| Python | `_arun_evaluator_untyped` | async core | |
| TypeScript | `_runEvaluator` | `(runName, scorer, feedbackKey, extra?, ls_framework?)` → `EvaluationResultType<O>` | Pins raw-outputs to `false` |
| TypeScript | `_runEvaluatorUntyped` | same + `returnRawOutputs?: true \| false` | Four overloads so a raw return narrows the result to `Record<string, unknown>` |

`get_score`/`getScore` closures are the idiom used by the deterministic evaluators: the public function closes over `outputs` and `reference_outputs` and passes a zero-argument scorer, so the wrapper's `**kwargs` stay empty (see [python/openevals/exact.py](../../python/openevals/exact.py) and [js/src/string/levenshtein.ts](../../js/src/string/levenshtein.ts)). Evaluators that need to pass arguments (trajectory matchers, code evaluators, JSON match) pass them as `**kwargs` / `extra` instead, which also becomes the traced run's inputs.

`ls_framework` defaults to `"openevals"` and is not overridden by any in-repository call site — it exists so downstream packages can rebrand the metadata. In TypeScript it is the fifth positional argument and is explicitly passed as `undefined` from `createLLMAsJudge`.

## Accepted scorer return shapes

The normalizer is `_run_evaluator_untyped`'s inner `_run_scorer` (Python, lines ~209–261 of `utils.py`) and `runScorer` (TypeScript, `utils.ts`). Per-key values go through Python's `_process_score` / TypeScript's `processScore`.

### Python

| Scorer returns | Result |
| --- | --- |
| `True` / `False` / `float` (or any non-tuple, non-dict) | `EvaluatorResult(key=feedback_key, score=value, comment=None, metadata=None)` |
| `(score, comment)` | `key=feedback_key`, `comment=comment`, `metadata=None` |
| `(score, comment, metadata)` | `metadata` carried through; merged onto the run |
| any other tuple length | raises `ValueError("Expected a tuple of length 2 or 3, got ...")` |
| `{key: bool \| float}` | one result per dict entry, keyed by the **dict key**, `comment=None` |
| `{key: {"score", "reasoning", "metadata", "source_run_id"}}` | one result per entry: `score`→`score`, `reasoning`→`comment`, `metadata`, and `source_run_id` copied onto the result when not `None` |
| `{key: [item, item, ...]}` | **fan-out**: one result per list item, all sharing the same dict key |
| `{key: {...}}` without a `"score"` key | raises `ValueError("Expected a dictionary with keys 'score' and 'reasoning', but got ...")` |

Because the dict branch returns a `list` (even for a single entry) while the scalar branch returns a single dict, the declared return type is a union — which is why Python evaluators end with the `if isinstance(res, list): return res[0]` boilerplate.

### TypeScript

| Scorer returns | Result |
| --- | --- |
| `boolean` / `number` | `{ key: feedbackKey, score }` — `comment` and `metadata` omitted |
| `[score]`, `[score, reasoning]`, `[score, reasoning, metadata]` | `score = arr[0]`, `comment = arr[1]`, `metadata = arr[2]`; **no length validation** and extra elements are ignored |
| `{key: boolean \| number}` | one result per entry, keyed by the dict key |
| `{key: {score, reasoning?, metadata?, sourceRunId?}}` | mapped as above; `sourceRunId` copied only when it is a non-empty string |
| `{key: {...}}` without `"score"` | throws `Expected a dictionary with a "score" key, but got ...` |
| `null` | falls into the object branch and throws inside `Object.entries` |
| `{key: [ ... ]}` (list-valued entry) | throws — TypeScript has **no per-item fan-out** counterpart to Python |

### Per-language differences worth remembering

- **Tuples vs arrays.** Python enforces tuple arity (2 or 3) and rejects anything else; TypeScript destructures the array positionally and tolerates length 1 to N.
- **Multi-result fan-out.** Only Python expands a list value inside a score dict into multiple results. Porting a multi-score evaluator between languages is where this bites.
- **Key source.** In the multi-result branch the dict key wins in both languages; `feedbackKey` only names single results.
- **Attribution field name.** `source_run_id` (Python) vs `sourceRunId` (TS) — see below.

```mermaid
flowchart TD
    A["Evaluator function such as exact_match"] --> B["_run_evaluator / _runEvaluator"]
    B --> C["wrap scorer with run name"]
    C --> D["invoke scorer with params"]
    D --> E{"return raw outputs"}
    E -- yes --> R["return scorer output verbatim, no normalization, no feedback"]
    E -- no --> F{"scorer return shape"}
    F -- "dict of scores" --> G["per key process_score / processScore"]
    G --> G1["mapped score, reasoning, metadata, source run id"]
    G --> G2["Python only: list value fans out per item"]
    G1 --> H["list of EvaluatorResult"]
    G2 --> H
    F -- "tuple of 2 or 3, Python" --> I["score plus comment plus optional metadata"]
    F -- "array, TypeScript" --> I
    F -- "bool or number" --> J["score only"]
    I --> K["single EvaluatorResult keyed by feedback key"]
    J --> K
    H --> L{"active test case"}
    K --> L
    L -- "Python _TEST_CASE" --> M["trace_feedback plus log_feedback per result, stamp metadata"]
    L -- "TypeScript test context" --> N["wrapEvaluator with run name and metadata"]
    L -- "no test context" --> P["traceable run, stamp metadata"]
```

*Flow of a scorer through the shared runtime, including the raw-outputs escape hatch and the two test-context branches.*

## Tracing hooks and metadata conventions

The wrapper's second job is bookkeeping. It stamps three keys on the run it creates, in both languages:

| Metadata key | Value |
| --- | --- |
| `__ls_framework` | `ls_framework` argument, default `"openevals"` |
| `__ls_evaluator` | the `run_name` passed to the wrapper (e.g. `exact_match`, `llm_as_groundedness_judge`, `json_match_evaluator`) |
| `__ls_language` | `"python"` or `"js"` |

The mechanism differs by language:

- **TypeScript** passes the map as `metadata` to whichever wrapper it uses — `traceable(runScorer, { name: runName, metadata })` when no test context is active, `wrapEvaluator(runScorer)(extra, { name, metadata })` inside one. The `extra` object (the scorer's params) becomes the traced run's inputs.
- **Python** decorates the inner `_run_scorer` with `@traceable(name=run_name)` and then, *after* the scorer returns, calls `_add_metadata_and_inputs_to_run_tree`, which mutates `get_current_run_tree().metadata` with the three keys. In the `_TEST_CASE` branch it additionally sets `rt.inputs` to `{"inputs": ..., "reference_outputs": ...}` (only when at least one is present).

Python also **promotes each result's `metadata` onto the run tree**: for a single result the dict is merged, and for a list every result's metadata is merged in order (later results overwrite colliding keys). This is how a scorer-level marker such as `{"code_extraction_failed": True}` becomes inspectable on the trace while *also* being present on the returned `EvaluatorResult` (see `python/tests/code/test_code_typecheck.py`). TypeScript has no equivalent merge; metadata travels only on the returned result objects.

Scenario selection:

- **Python** checks `_TEST_CASE` (imported from `langsmith.testing._internal`). When set, the scorer runs inside `t.trace_feedback(name=run_name)` and each result is reported with `t.log_feedback(key=..., score=..., comment=...)`.
- **TypeScript** checks `isInTestContext()` from `langsmith/utils/jestlike`, which requires the LangSmith jestlike/vitest integration (see [LangSmith Integration](../integrations/langsmith-tracing.md)).

Two asymmetries in feedback logging matter for anyone changing it:

1. `log_feedback` receives **only** `key`, `score`, and `comment`. `metadata` and `source_run_id` are not forwarded there — they reach LangSmith through the run metadata (Python) and through the returned result object (both languages).
2. When `return_raw_outputs`/`returnRawOutputs` is set, feedback logging is **skipped entirely** in both languages, because the caller is asking for a raw structured object rather than a scored result.

## The `source_run_id` passthrough

`source_run_id` (Python) / `sourceRunId` (TypeScript) lets an evaluator attribute a score to a *child* run rather than to the evaluator's own run — the mechanism JSON-match aggregation relies on to keep per-key feedback attached to the sub-run that produced it.

The runtime only copies the field; it never synthesizes it:

- Python's `_process_score` reads `value.get("source_run_id")` from a dict-shaped score, and `_run_evaluator_untyped` writes `result["source_run_id"]` **only when it is not `None`** — so the key is usually absent from Python results too, despite the `TypedDict` declaring it required.
- TypeScript's `processScore` reads `value.sourceRunId`, and `runScorer` assigns `result.sourceRunId` only when it is `undefined`-free and a string.
- The producers are the composed evaluators, not the wrapper: `python/openevals/json/match.py` fills `source_run_id` from `get_current_run_tree().id` inside its per-key scorers, and `js/src/json/match.ts` does the same with `getCurrentRunTree(true)?.id`. `js/src/tests/json.test.ts` asserts the id survives all the way into `evaluate()` output (`r.evaluationResults.results[0].sourceRunId`).

Because the value is captured *inside* the scorer, it is the id of the run active at scoring time — which, for these composed evaluators, is the nested evaluator run rather than the outer aggregate.

## Deterministic evaluators as reference implementations

The three deterministic evaluators are small enough to read as the canonical examples of each branch, and each one normalizes its inputs *before* handing anything to the runtime.

**`exact_match` / `exactMatch` — the scalar-boolean branch.**
Python `_scorer` raises `ValueError` if either side is `None`, then compares `json.dumps(value, sort_keys=True)` of both sides. JavaScript canonicalizes recursively first (`undefined`→`null`, arrays mapped, object keys sorted with `localeCompare`) before `JSON.stringify`, and throws when either side is `null` **or** `undefined`. The scorer returns a bare boolean, so the runtime takes the scalar branch and produces `{key: "exact_match", score}` with no comment. Both languages therefore support key-order-insensitive deep equality without sharing an implementation; the JS test explicitly covers `{a:1,b:2}` vs `{b:2,a:1}`.

**`levenshtein_distance` / `levenshteinDistance` — the scalar-float branch.**
Both compute a classic dynamic-programming edit distance and normalize it to `1.0 - distance / max_length`, returning `1.0` when both strings are empty. Non-string inputs are stringified with `json.dumps` / `JSON.stringify` *before* the distance is computed — this is the "normalize non-string outputs before comparing" pattern, and it is why `{"a":1,"b":2}` scores `1.0` against itself in both test suites. Failure semantics differ slightly: Python rejects `None` with `ValueError`, while JS only rejects `null` (passing `undefined` fails later in `JSON.stringify(...).length`).

**Embedding similarity — the float-score branch plus a factory.**
Python `create_embedding_similarity_evaluator(model="openai:text-embedding-3-small", algorithm="cosine")` validates `algorithm` (`cosine` or `dot_product`), stringifies non-string inputs, and builds the scorer so `init_embeddings(model)` + `embed_query` run *inside* the traced run. The async factory uses `aembed_query` and imports `init_embeddings` lazily inside the closure. The similarity is `round(similarity, 2)`. JavaScript's `createEmbeddingSimilarityEvaluator({ embeddings, algorithm })` takes an `Embeddings` instance instead of a model string, awaits `embedQuery` inside an async `getScore`, and rounds with `Number(similarity.toFixed(2))` — a signature difference to keep in mind when porting. Both return a single float result keyed `embedding_similarity`.

What these three *don't* do is equally instructive: none of them touches `comment`, `metadata`, or `source_run_id`, and none of them validates its score type. They delegate entirely to the wrapper — which is why the runtime's scalar branch is the most heavily exercised path in the library.

## Invariants, failure modes, and extension points

**Invariants**

- The wrapper never mutates the values a scorer returns; normalization is a pure mapping into `EvaluatorResult` fields.
- Every normalized result carries a `key`. In the single-result branch it is `feedbackKey`; in the multi-result branch it is the scorer's own dict key, and `feedbackKey` is ignored.
- Python results always carry the `comment`/`metadata` keys (as `None`); TypeScript results omit them when unset.
- `run_name` becomes both the trace name and `__ls_evaluator`; nothing validates uniqueness, so two evaluators sharing a run name are indistinguishable in metadata except by their scores.

**Failure modes**

- Scorer exceptions are **not** caught. They propagate out of `_run_evaluator`/`_runEvaluator` (recording an errored traceable run), and in the Python test branch they abort the `trace_feedback` context before any feedback is logged.
- Malformed multi-result entries raise: a dict without `"score"` in Python, a dict without `"score"` (or a `null` return) in TypeScript.
- Python rejects non-2/3 tuples; TypeScript silently accepts a 1-element array and produces `comment: undefined`. Shared code ported from Python should not assume arity checks exist in TS.
- Missing required inputs are the evaluator's responsibility, not the runtime's: each deterministic evaluator raises its own `ValueError`/`Error` naming both `outputs` and `reference_outputs`/`referenceOutputs`.

**Extension points**

- Custom evaluators are meant to wrap their scorer in `_run_evaluator`/`_arun_evaluator` (Python) or `_runEvaluator` (TypeScript) so results work with LangSmith runners — the recipe and the regex example are documented in the package READMEs and expanded in [Adding an Evaluator](../workflows/adding-an-evaluator.md).
- `return_raw_outputs`/`returnRawOutputs` is the escape hatch for evaluators whose output *must not* be reshaped: `create_llm_as_judge` sets it when the caller supplies an `output_schema` (Python) or `outputSchema`/a structured prompt (TypeScript), and then returns the judge's raw structured dict. This is why the declared return types lie in that path (`Union[EvaluatorResult, dict]` with a `# type: ignore`).
- `ls_framework` allows a downstream package to republish openevals evaluators under its own `__ls_framework` value.
- `EvaluationResultType<O>` in TypeScript narrows on the scorer's return type, so multi-result evaluators get `EvaluatorResult[]` without casts. Python has no equivalent conditional type, which is the root cause of the `isinstance(res, list)` boilerplate in every Python evaluator.

## Where this is tested

Tests double as contract specifications because they assert whole result objects rather than individual fields:

- `python/tests/test_exact.py` — full `EvaluatorResult` equality (scalar boolean branch, `comment=None`, `metadata=None`), plus `client.evaluate`/`aevaluate` integration.
- `js/src/tests/exact.test.ts` — `toEqual({key, score})` proving optional keys are omitted, executed inside `ls.describe` so the **test-context** branch of the runtime is what the suite exercises.
- `python/tests/test_levenshtein.py`, `js/src/string/tests/levenshtein.test.ts`, `python/tests/test_embedding_similarity.py`, `js/src/string/tests/embedding_similarity.test.ts` — float-score branch and the value-preserving behavior of non-string inputs.
- `python/tests/code/test_code_typecheck.py` — the 3-tuple branch and `metadata.code_extraction_failed` both on the result and (via Python's metadata promotion) on the run.
- `js/src/tests/json.test.ts` — `sourceRunId` present in `evaluate()` results.

The harness that decides whether these assertions run in or out of a LangSmith test context is covered in [Test Strategy](../testing/test-strategy.md); the structured-output path that bypasses normalization is covered in [LLM-as-Judge Internals](llm-as-judge.md) and [Structured Output Matching](structured-output-matching.md).
