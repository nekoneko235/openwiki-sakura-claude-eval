---
type: concept
title: "JSON Match Evaluator"
description: The structured-output comparator that scores JSON objects key-by-key with exact matching, delegates rubric keys to an LLM judge, pairs list items under four list-match modes, and folds per-key scores through a two-tier aggregator.
tags: [evaluators, json-match, structured-output, exact-match, llm-as-judge, aggregation]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-22T09:30:22.580Z
sources:
  - id: openwiki-source-9069a5dd5fbb579fbd5470ce
    resource: repo://.github/workflows/integration_tests.yml
  - id: openwiki-source-60325918b9045838d8f3fef0
    resource: repo://js/src/json/match.ts
  - id: openwiki-source-e07e727533ffc36edc2d180a
    resource: repo://js/src/tests/json_empty_records.test.ts
  - id: openwiki-source-13e29877e7003da57a908f2b
    resource: repo://js/src/tests/json_same_elements_reorder.test.ts
  - id: openwiki-source-0dbc32879564803e6eb6a2d2
    resource: repo://js/src/tests/json.test.ts
  - id: openwiki-source-c4e0ecc58f7caefd307f814b
    resource: repo://js/src/utils.ts
  - id: openwiki-source-0706541521e88069af0ceb62
    resource: repo://python/openevals/json/match.py
  - id: openwiki-source-424ce989937a1f0807026789
    resource: repo://python/openevals/utils.py
  - id: openwiki-source-9dcc3ac733f5af899610a58d
    resource: repo://python/tests/test_json_async.py
  - id: openwiki-source-a0385e51221f92462a5ed7b9
    resource: repo://python/tests/test_json.py
generated: { by: "openwiki/0.9.0", at: "2026-11-22T09:30:22.580Z" }
---

The **JSON match evaluator** is OpenEvals' comparator for structured output: given `outputs` and `reference_outputs` (arbitrary JSON objects, or lists of them), it scores the objects **key by key**. Every top-level key not listed in `rubric` is graded by exact (deep-equality) comparison against the reference value — 1 or 0, nothing in between — while keys listed in `rubric` are delegated to an LLM judge with a per-key criteria schema. Nested objects and arrays are never recursed into for separate scoring; each top-level key's value is compared atomically as a whole. The result is almost always a *list* of `EvaluatorResult` objects (one per feedback key), which is why the public docs warn that this evaluator returns an array of scores rather than a single one.

There are two implementations that must behave identically:

- Python: `python/openevals/json/match.py` — `create_json_match_evaluator` (sync) and `create_async_json_match_evaluator` (async), ~1100 lines.
- JS: `js/src/json/match.ts` — `createJsonMatchEvaluator` (async only), ~900 lines.

Related pages: the factory → scorer → wrapper scaffolding both implementations sit on is described in [Evaluator Pipeline](../architecture/evaluator-pipeline.md), and the judge internals in [LLM as Judge](../architecture/llm-as-judge.md). For the simpler single-string comparator, see [String and Exact Evaluators](string-and-exact-evaluators.md).

## Public surface and configuration

```python
from openevals.json import create_json_match_evaluator   # also: create_async_json_match_evaluator, SYSTEM_PROMPT, USER_PROMPT

evaluator = create_json_match_evaluator(
    aggregator="all",            # or "average", or None (default)
    list_aggregator="average",   # or "all" (default)
    rubric={"a": "Does the answer mention all the fruits in the reference answer?"},
    exclude_keys=["timestamp"],
    model="openai:gpt-6-luna",   # or judge=<ModelClient | BaseChatModel>
    use_reasoning=True,
    list_match_mode="same_elements",
)
results = evaluator(outputs=..., reference_outputs=...)
```

```ts
import { createJsonMatchEvaluator } from "openevals";

const evaluator = createJsonMatchEvaluator({
  aggregator: "all",
  listAggregator: "all",
  rubric: { a: "..." },
  excludeKeys: ["timestamp"],
  judge: new OpenAI(),          // or model: "openai:gpt-6-luna"
  useReasoning: true,
  listMatchMode: "same_elements",
});
const results = await evaluator({ outputs, referenceOutputs });
```

Python's `openevals.json` subpackage re-exports both factories *and* the `SYSTEM_PROMPT`/`USER_PROMPT` templates, so callers can inspect or reuse the judge prompts; JS exports `createJsonMatchEvaluator` from the package root.

**Validation coupling.** The rubric and the judge are inseparable, and the check runs at factory-creation time, before any example is evaluated:

- a non-empty `rubric` requires `judge` *or* `model` — Python raises `ValueError("When passing rubric, either judge or model must be provided")`;
- a `judge`/`model` without a rubric is rejected — Python raises `"A judge model is only used and may only be provided when also passing a rubric for grading specific keys."` (JS wording: `"rubric must be provided if judge or model is provided"` / `"judge or model must be provided if rubric is provided"`).

Rubric and `exclude_keys` target **top-level keys only** — there is no `foo.bar` or `foo.0.bar` path syntax; to grade a nested sub-value, flatten the structure first or write a rubric entry for the top-level key.

## The scoring pipeline

```mermaid
flowchart TD
    A["Factory: create_json_match_evaluator / createJsonMatchEvaluator"] --> V{"rubric paired with judge or model?"}
    V -- "no" --> X["raise at creation time"]
    V -- "yes" --> W["wrapped evaluator receives outputs and reference_outputs"]
    W --> P["_prepare_parameters / _prepareParameters"]
    P --> L{"outputs is a list?"}
    L -- "yes" --> LM["pair items per listMatchMode and flatten to key_N raw keys"]
    LM --> EM["record unmatched empty dicts as __openevals_empty_record_N keys"]
    EM --> SC["per raw key: deep-equal exact match gives 1 or 0, missing on either side gives 0, rubric keys deferred to the judge"]
    L -- "no" --> OB["keep objects as-is"]
    OB --> SC
    SC --> AG{"aggregator set?"}
    AG -- "average or all" --> ONE["one judge call for all rubric keys, then aggregate to json_match:average or json_match:all"]
    AG -- "none" --> PER["group raw keys by base key, one scorer per base key, judge called once per rubric base key"]
    ONE --> R["_run_evaluator / _runEvaluator expands results to EvaluatorResult objects inside a json_match_evaluator run"]
    PER --> R
```

*Control flow of one JSON match evaluation: factory validation, list pairing, exact/rubric scoring, aggregation choice, and result shaping.*

### `_prepare_parameters`: pairing, flattening, and first-pass scores

`_prepare_parameters` (Python) / `_prepareParameters` (JS) is the heart of the evaluator. It:

1. **Pairs list items.** If `outputs` is a list, `use_list_reducer` turns on and `reference_outputs` must be a list too (otherwise the factory call fails with `"If outputs is a list, reference_outputs must also be a list"`). Each list item is a record; the two lists are flattened into a *single* dict pair, `outputs_to_use` and `reference_outputs_to_use`, whose keys are raw keys of the form `key_N` — the base key suffixed with the list index it was matched to.
2. **Scores non-rubric keys exactly.** Walking the flattened outputs, each raw key gets `1` if its value deep-equals the reference value, `0` otherwise. Any raw key present on only one side — including reference-only keys — scores `0`, so a missing key is penalized exactly like a wrong value. `exclude_keys` removes keys entirely: excluded keys are skipped in both scoring walks, excluded from the greedy match-count (below), and filtered out of exact record matching.
3. **Builds the judge schema for rubric keys only.** When a raw key's base key appears in `rubric`, no exact score is computed; instead its criteria are appended to `formatted_rubric` and a property is added to a JSON schema (`type: boolean`, or an object requiring `reasoning` + `score` when `use_reasoning` is true). Rubric keys are therefore excluded from exact matching *by design* — they can only be graded by the judge.

The raw key → base key split uses the text before the **last** underscore (`raw_key[: raw_key.rfind("_")]` / `rawKey.substring(0, rawKey.lastIndexOf("_"))`), so base keys that themselves contain underscores survive flattening; a guard (`rfind("_") > 0` / `lastIndexOf("_") > 0`) keeps keys with no underscore whole.

### List match modes

`list_match_mode` controls how output records are paired with reference records before flattening. The default is `"same_elements"`.

| Mode | Pairing rule | Unmatched extras |
| --- | --- | --- |
| `same_elements` (default) | Every output is matched with a reference *and* every reference with an output | Outputs left over get their own `key_N` entries; leftover references get entries under **dummy indices** `len(outputs) + j`, so they are penalized too |
| `subset` | Each output greedily claims its best-matching reference | Leftover references are ignored (outputs may be a subset) |
| `superset` | Each reference greedily claims its best-matching output | Leftover outputs are ignored (outputs may be a superset) |
| `ordered` | Strict pairing by index position | Items beyond the other list's length are unmatched; an extra empty dict becomes a sentinel key |

Pairing for `subset`/`superset`/`same_elements` is **greedy best-match**: for each item, the matcher scans the still-available candidates and picks the one with the highest match score, where the score counts the keys present in *both* items whose values are exactly equal (ignoring `exclude_keys` and rubric keys). Ties go to the earliest candidate; a matched candidate is removed from the pool. In `superset` mode the outer loop walks references and picks outputs; in `subset`/`same_elements` it walks outputs and picks references.

**The multiset pre-pass.** Greedy matching has a failure mode: when the two lists contain the same records in different orders, a partial match can consume the "wrong" pair and make another exact pair impossible. In `same_elements` mode, before any greedy matching runs, the matcher attempts to pair *every* output with a reference whose record is exactly equal after filtering out `exclude_keys` and rubric keys. Only if every output finds such a pair *and* the list lengths are equal does this full-multiset matching take over (`exact_matches` in Python, `exactMatches` in JS); otherwise the greedy matcher runs unchanged. This is what makes `same_elements` order-invariant for genuinely equal multisets — e.g. `[{total: 1}, {total: 1, count: 2}]` vs `[{total: 1, count: 2}, {total: 1}]` scores 1 — while a wrong count (`count: 3`) still fails. Incomplete matches deliberately keep the historical greedy scoring.

### The empty-record sentinel

Matching and unmatched-item tracking are keyed on *field presence*, so a record with zero fields (`{}`) would be invisible: it would contribute no `key_N` entries, and an extra empty item on one side would silently vanish instead of being penalized. Both implementations guard against this with the sentinel field name `__openevals_empty_record` (Python `_EMPTY_RECORD_KEY`, JS `EMPTY_RECORD_KEY`): whenever an *unmatched* item is recorded and it has no fields, it is registered under `__openevals_empty_record_N` instead. A matched pair of empty records still scores (each side gets the sentinel raw key, they compare equal, score 1); an unmatched empty record gets a sentinel key present on one side only, which scores 0. Python inlines this at each unmatched-record site; JS centralizes it in the `_addUnmatchedItem` helper used by all four modes.

## Aggregation hierarchy

Scores accumulate in a flat dict of raw key → score (or `{score, reasoning}` for judge-scored keys). `_aggregate_results` / `_aggregateResults` then folds them, with the object-level `aggregator` applied *inside* each list item and `list_aggregator` (default `"all"`) applied *across* list items:

| Configuration | Results returned | Feedback keys |
| --- | --- | --- |
| single object, `aggregator` unset | one `EvaluatorResult` per key | `json_match:<key>` |
| single object, `aggregator="average"` | one result | `json_match:average` — mean of per-key scores |
| single object, `aggregator="all"` | one result | `json_match:all` — 1 only if every key scored 1 |
| list, `aggregator` unset | one result per base key | `json_match:<key>` — that key's per-index scores combined by `list_aggregator` |
| list, `aggregator="average"/"all"` | one result | `json_match:average` / `json_match:all` — `aggregator` within each item, `list_aggregator` across items |

Feedback keys are built by joining the score key with the suffix using `:` in both languages — Python `f"{score_key}:{aggregator}"`, JS `[[scoreKey, aggregator].join(":")]` — and the per-key wrapper passes `feedback_key=f"json_match:{base_key}"` to the run wrapper. Note that when the object `aggregator` is set on a list input, the returned key's suffix comes from the *object* aggregator (`json_match:all` with `aggregator="all"`, even when `list_aggregator="average"` produced a 0.5).

With `aggregator` unset on a list input, the raw keys of each base key (`a_0`, `a_1`, …) are grouped, **missing indices are filled with score 0**, and `_aggregate_results` groups by index and applies `list_aggregator` across indices — so a key absent from some list items is penalized, not silently dropped. With `aggregator="average"` the per-index means become the values that `list_aggregator` averages again; with `"all"` each index contributes 0/1 and `list_aggregator` ANDs or averages those.

## Rubric keys: delegation to the LLM judge

The judge is invoked through the shared LLM-as-judge scorer (`_create_llm_as_judge_scorer` / `_create_async_llm_as_judge_scorer` in Python, `_createLLMAsJudgeScorer` in JS — see [LLM as Judge](../architecture/llm-as-judge.md)) with the evaluator's fixed prompts. The system prompt instructs the judge to score each key against *its own* criteria only and to assign 0 for None-vs-value comparisons; the user prompt embeds `{rubric}`, `<Outputs>`, and `<Expected Outputs>` sections. The `judge` may be a raw OpenAI-compatible `ModelClient` or a LangChain `BaseChatModel`; a `model` string is resolved to a chat model inside the scorer.

Call granularity depends on the aggregator:

- **With `aggregator` set**, one scorer handles everything: a *single* judge call receives the full schema (all rubric raw keys) and both prompt sections; its per-key scores are merged with the exact scores and aggregated once into the single result.
- **Without an aggregator**, raw keys are grouped by base key and each base key gets its own scorer and its own `_run_evaluator` invocation; every rubric base key therefore costs **one judge call**, with a schema containing just that key's raw-key properties and a prompt limited to its criteria.

In list mode the schema properties are the *raw* keys (`description_0`, `description_1`, …) with criteria pulled from `rubric[base_key]`, so the judge sees index-suffixed keys. Judge outputs arrive as `{score, reasoning}` dicts keyed by raw key and merge into the score dict; `reasoning` later becomes the result's `comment`. Single-key results also attach `source_run_id` (Python) / `sourceRunId` (JS) from the current LangSmith run tree so feedback links back to the evaluator run.

## Result shaping and tracing

Every scorer runs inside a traced run named `json_match_evaluator` via the shared wrapper (`_run_evaluator` / `_arun_evaluator`, `_runEvaluator` in JS). Scorers return a multi-result dict (`{"json_match:a": 1, "json_match:description": {score, reasoning}, ...}`) which the wrapper expands into one `EvaluatorResult` per entry, mapping `reasoning` → `comment` and honoring `source_run_id`/`sourceRunId`; inside a LangSmith test context the results are additionally logged as feedback. Run metadata is stamped with `__ls_framework: openevals`, `__ls_evaluator: json_match_evaluator`, and the language tag. The mechanics are documented in [Evaluator Pipeline](../architecture/evaluator-pipeline.md).

## Python/JS parity

`match.py` (~1112 lines) and `match.ts` (~899 lines) are independent implementations of one specification, and nothing marks a divergence as a bug in one of them — they must behave identically, because users of both languages expect the same scores for the same inputs. The JSON test suites are the regression net for this: `python/tests/test_json.py` (+ `test_json_async.py`) and `js/src/tests/json.test.ts` mirror each other case-for-case (base, average, all, exclude, rubric with/without reasoning, every aggregator × list-aggregator combination, mismatch cases, list modes, extra items), and two focused JS files pin the subtle behaviors — `json_empty_records.test.ts` (13 sentinel cases across all four modes) and `json_same_elements_reorder.test.ts` (reordered records, subset-field records, excluded keys, and the "partial matches keep greedy scoring" case). **Run both suites when editing either file.**

Known, deliberate-or-tolerated divergences to keep in mind when diffing behavior:

- **Type strictness of exact match.** Python compares with `==` (so `1 == true`), while JS uses `_deepEqual`, which is `===`-based (so `1` and `true` differ). Mixed-type JSON values can therefore score differently across languages.
- **Aggregate-path prompt rendering.** In the single-call aggregated path, Python omits rubric keys missing from the outputs when building the prompt sections, while JS renders every schema key and produces `key: undefined` lines for missing ones. The per-key (no-aggregator) JS path does filter, so only the aggregated path diverges.
- **Cosmetic schema differences.** The `_prepare_parameters` schema title is `"structured_match_score"` in Python but `"json_match"` in JS (the per-key schemas agree on `"structured_match_score"`); this only affects judge-visible metadata, not scores.

## Tests and operations

- Python: `uv run pytest tests/test_json.py tests/test_json_async.py` from `python/` (pytest-asyncio, session-scoped loop).
- JS: `yarn vitest run src/tests/json.test.ts src/tests/json_empty_records.test.ts src/tests/json_same_elements_reorder.test.ts` from `js/` (`yarn test` runs everything).
- CI (`integration_tests.yml`) gates pushes and PRs by changed language: the Python job runs `uv run pytest tests -v` and the JS job `yarn test`.

The exact-match, aggregation, list-mode, empty-record, and error-path tests are credential-free and run anywhere. Rubric/judge tests construct a real OpenAI client against `openai:gpt-6-luna` and only pass with provider credentials, so locally they are the ones to skip; `test_error_no_rubric` / `test_error_no_model` (and JS equivalents) pin the factory-time validation coupling. A final integration test in each language drives the evaluator through LangSmith's `evaluate()` — the Python variant asserts a non-null score arrives, while the JS variant (asserting `sourceRunId` propagation) is currently `test.skip`.
