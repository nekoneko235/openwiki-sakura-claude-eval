---
type: architecture
title: "Structured Output Matching: Rubric, Aggregation, and List Matching Modes"
description: How the JSON/structured-output match evaluator flattens outputs and references into per-key scores, splits deterministic deep-equality keys from rubric-judged keys, aggregates with aggregator/list_aggregator, matches list elements in ordered/same_elements/subset/superset modes, and keeps zero-field records scoreable with a sentinel key.
tags: [structured-output, json-match, evaluators, llm-as-judge, aggregation, parity]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-22T06:35:55.214Z
sources:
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
  - id: openwiki-source-62add2f65ec581c8012d1b1f
    resource: repo://python/openevals/json/__init__.py
  - id: openwiki-source-0706541521e88069af0ceb62
    resource: repo://python/openevals/json/match.py
  - id: openwiki-source-a0385e51221f92462a5ed7b9
    resource: repo://python/tests/test_json.py
  - id: openwiki-source-23775c3de52f3ab95a13cb8b
    resource: repo://README.md
generated: { by: "openwiki/0.9.0", at: "2026-11-22T06:35:55.214Z" }
---

# Structured Output Matching

The structured-output evaluator answers one question: given a record-shaped `outputs` and a record-shaped `referenceOutputs` (or two lists of such records), how well do they agree, per key? It is the evaluator behind extraction and tool-call scoring, and unlike most evaluators in the repository it returns **many** `EvaluatorResult`s (one per key, or one aggregated score) rather than exactly one.

Entry points:

| Language | Factory | File |
| --- | --- | --- |
| TypeScript | `createJsonMatchEvaluator(options)` | [js/src/json/match.ts](../../js/src/json/match.ts) |
| Python | `create_json_match_evaluator(...)` | [python/openevals/json/match.py](../../python/openevals/json/match.py) |
| Python (async) | `create_async_json_match_evaluator(...)` | same file, re-exported by [python/openevals/json/__init__.py](../../python/openevals/json/__init__.py) |

Both implementations run the same three-stage pipeline — flatten, score per key, aggregate — implemented by a `_prepareParameters` / `_prepare_parameters` helper and a `_aggregateResults` / `_aggregate_results` helper, with the factory body only wiring the judge and choosing the result shape. Rubric grading reuses the LLM-as-judge core with a custom schema (see [LLM-as-Judge Internals](llm-as-judge.md)); result mapping and tracing happen in `_runEvaluator` (see [Evaluator Runtime](evaluator-runtime.md)).

```mermaid
flowchart TD
    Input["outputs and referenceOutputs"] --> Q{"is outputs a list"}
    Q -->|"no, scalar record"| P1["keep both records as-is"]
    Q -->|"yes"| R{"is referenceOutputs a list"}
    R -->|"no"| E1["throw, list outputs need list references"]
    R -->|"yes"| M{"listMatchMode"}
    M -->|"ordered"| M1["pair by index, sentinel marks extras"]
    M -->|"superset"| M2["walk references, greedily pick best output"]
    M -->|"subset"| M3["walk outputs, greedily pick best reference"]
    M -->|"same_elements"| M4["exact multiset prepass, then greedy, then penalize extra references"]
    M1 --> F["flatten to key_index maps"]
    M2 --> F
    M3 --> F
    M4 --> F
    P1 --> S["score each raw key"]
    F --> S
    S --> X{"base key in excludeKeys"}
    X -->|"yes"| Skip["dropped, never scored"]
    X -->|"no"| Miss{"raw key present on both sides"}
    Miss -->|"no"| Z["score 0"]
    Miss -->|"yes"| Rub{"base key in rubric"}
    Rub -->|"no"| DE["deep equality gives 1 or 0"]
    Rub -->|"yes"| LLM["judge returns boolean or score plus reasoning"]
    Z --> AGG["aggregate per index, then across list"]
    DE --> AGG
    LLM --> AGG
    AGG --> OUT["EvaluatorResult list keyed json_match with base key, average, or all"]
```

The pipeline: scalar versus list inputs, key flattening and element matching, per-key scoring, aggregation, and the result shape.

## Options and validation invariants

The option names are the same in both languages up to casing (`excludeKeys`/`exclude_keys`, `useReasoning`/`use_reasoning`, `listAggregator`/`list_aggregator`, `listMatchMode`/`list_match_mode`).

| Option | Type | Default | Role |
| --- | --- | --- | --- |
| `aggregator` | `"average" \| "all" \| undefined` | `undefined` (Python `None`) | collapse keys **within one record**; `undefined` keeps per-key results |
| `listAggregator` / `list_aggregator` | `"average" \| "all"` | `"all"` | collapse scores **across list elements** for the same key |
| `rubric` | `Record<string, string>` / `Dict[str, str]` | `{}` | per-top-level-key natural-language criteria routed to the LLM judge |
| `excludeKeys` / `exclude_keys` | `string[]` / `list[str]` | `[]` | keys ignored entirely |
| `judge` / `model` | `ModelClient \| BaseChatModel` / `str` | unset | judge backend for rubric keys |
| `useReasoning` / `use_reasoning` | `boolean` / `bool` | `true` | whether rubric keys get a `reasoning` field |
| `listMatchMode` / `list_match_mode` | `"ordered" \| "same_elements" \| "subset" \| "superset"` | `"same_elements"` | element pairing for list inputs |

The validation invariants are enforced at **factory** call time, before any evaluation happens, and are symmetric in both languages:

- A `rubric` (non-empty) with neither `judge` nor `model` is an error. TypeScript throws `judge or model must be provided if rubric is provided`; Python raises `ValueError("When passing rubric, either judge or model must be provided")`.
- A `judge` or `model` with an empty `rubric` is an error. TypeScript throws `rubric must be provided if judge or model is provided`; Python raises `ValueError("A judge model is only used and may only be provided when also passing a rubric for grading specific keys.")`.
- List `outputs` require list `referenceOutputs`. TypeScript throws `If outputs is a list, referenceOutputs must also be a list`; Python raises `ValueError("If outputs is a list, reference_outputs must also be a list")`. The check runs during preparation, i.e. per call, not at factory time ([js/src/json/match.ts](../../js/src/json/match.ts#L114-L121), [python/openevals/json/match.py](../../python/openevals/json/match.py#L91-L98)).
- Allowed `aggregator` values are `"average"`, `"all"`, or unset; allowed `listAggregator` values are `"average"` and `"all"`. Both are enforced **only at the type level** (`AggregatorType`, `Literal[...]`), never at runtime — an invalid string falls into the "no aggregator" code branch instead of raising. Likewise an unrecognized `listMatchMode` falls into the non-`ordered`, non-`superset` branch, so it behaves like `subset` (the `same_elements`-only exact prepass and unmatched-reference penalty are gated on the literal string).

The rubric/judge pairing invariants are covered by tests: `test json throws error no rubric` / `test json throws error no model` in [js/src/tests/json.test.ts](../../js/src/tests/json.test.ts#L1036-L1074) and `test_error_no_rubric` / `test_error_no_model` in [python/tests/test_json.py](../../python/tests/test_json.py#L719-L730).

## Stage 1: flattening records into `key_<index>` entries

A **scalar** pair of records is passed through untouched: the raw key *is* the top-level key.

A **list** pair is reduced to two flat maps whose keys are `<field>_<index>`, and `useListReducer`/`use_list_reducer` is set to `true`. Every later stage derives the *base key* by stripping the segment after the last underscore ([js/src/json/match.ts](../../js/src/json/match.ts#L300-L306), [python/openevals/json/match.py](../../python/openevals/json/match.py#L269-L276)). Two consequences matter:

- Field names containing underscores survive because the grouping code additionally requires the last underscore to be at position > 0 before splitting ([js/src/json/match.ts](../../js/src/json/match.ts#L644-L661), [python/openevals/json/match.py](../../python/openevals/json/match.py#L589-L608)).
- The index suffix is also how aggregation recovers which list element a score belongs to.

Which elements are paired — and therefore which `<field>_<index>` entries exist — is decided by `listMatchMode`.

### Matching heuristics

All modes score a candidate pair the same way: count how many shared keys are deep-equal, ignoring keys in `excludeKeys` and keys in `rubric` (rubric keys are graded by the judge, not by equality). Ties go to the first candidate seen because the comparison is strict `>`.

| Mode | Direction | Extra elements |
| --- | --- | --- |
| `ordered` | index position only — no matching | extra elements on either side become unmatched entries |
| `superset` | iterate `referenceOutputs`, greedily pick the best unused `outputs` element | extra **outputs** are ignored; extra **references** are penalized |
| `subset` | iterate `outputs`, greedily pick the best unused `referenceOutputs` element | extra **outputs** are penalized; extra **references** are ignored |
| `same_elements` | same greedy pass as `subset`, plus an exact-multiset prepass and a penalty pass for leftover references | both sides penalized |

`ordered` simply stamps every field with its own index on both sides, and appends an unmatched entry when one list is longer than the other ([js/src/json/match.ts](../../js/src/json/match.ts#L126-L144), [python/openevals/json/match.py](../../python/openevals/json/match.py#L103-L119)).

`superset` walks the references and, for each, picks the best-scoring still-available output; the chosen output's fields are re-indexed under the *reference's* index so that a pair shares an index ([js/src/json/match.ts](../../js/src/json/match.ts#L145-L195), [python/openevals/json/match.py](../../python/openevals/json/match.py#L120-L174)). This is the "model produced more list items than required" case, which is why extra outputs are free: `[{"a": 1}, {"b": 1}, {"c": 1}]` against `[{"b": 1}, {"a": 1}]` scores 1.

`subset` mirrors it: walk the outputs, pick the best available reference, and re-index under the *output's* index. Extra references are free, extra outputs are penalized: `[{"a": 1}, {"b": 1}]` against `[{"b": 1}, {"c": 1}, {"a": 1}]` scores 1. Note that a pair with a match score of `0` is still consumed as long as some reference remains available — the initial best score is `-1`, so "no shared equal fields" still counts as a pairing.

`same_elements` (the default) has two extra mechanisms layered onto the `subset` greedy pass:

1. **Exact multiset prepass.** Before greedy matching, both sides' records are filtered to their non-excluded, non-rubric fields, and each output record is matched against the first still-unclaimed reference record that is deeply equal. If this claims *every* output and the two lists are the same length, those exact pairings are used verbatim and the greedy pass only runs for the remaining cases. This exists so that a reordered list where one record's fields are a subset of another's (e.g. `{total: 1}` versus `{total: 1, count: 2}`) is not broken by greedy partial matching consuming the wrong partner ([js/src/json/match.ts](../../js/src/json/match.ts#L196-L247), [python/openevals/json/match.py](../../python/openevals/json/match.py#L175-L212)). Coverage: `json_same_elements_reorder.test.ts` and `test_json_match_mode_same_elements_reordered_records`.
2. **Leftover-reference penalty.** After pairing, any reference still unclaimed is emitted under a dummy index (`outputs.length + position`) so it produces `0`-scoring keys rather than disappearing ([js/src/json/match.ts](../../js/src/json/match.ts#L284-L291), [python/openevals/json/match.py](../../python/openevals/json/match.py#L253-L266)).

Because pairing is greedy, it is a heuristic rather than an optimal assignment; the exact-multiset prepass is what makes the common reorder case exact. Partial-match behavior is deliberately unchanged — [`json_same_elements_reorder.test.ts`](../../js/src/tests/json_same_elements_reorder.test.ts#L70-L90) pins `[{"a":1,"d":2},{"a":1,"b":2}]` vs `[{"a":1,"b":2},{"a":1,"b":2,"c":3}]` at `0.5` under `average`/`average`.

### The empty-record sentinel: `__openevals_empty_record`

Every stage of this evaluator is **keyed on field presence**. An empty record (`{}`) contributes no entries to the flattened map, so without special handling an unmatched empty list item would simply vanish — and vanishing means *not* penalized, so `[{"total": 6}, {}]` against `[{"total": 6}]` would wrongly score a perfect match.

The fix is a reserved field name, `__openevals_empty_record` (TypeScript `EMPTY_RECORD_KEY`, Python `_EMPTY_RECORD_KEY`), written as `__openevals_empty_record_<idx>` whenever an **unmatched** item has zero entries ([js/src/json/match.ts](../../js/src/json/match.ts#L18-L33), [python/openevals/json/match.py](../../python/openevals/json/match.py#L17-L21)). The resulting raw key exists on one side only, so per-key scoring assigns `0` and aggregation penalizes it like any other miss.

Details worth knowing when changing this:

- The sentinel is only added for **unmatched** items. Two empty records that pair with each other emit no keys at all and therefore contribute nothing — which is why `[{"total": 6}, {}]` vs `[{"total": 6}, {}]` still scores 1 while `[{"total": 6}, {}]` vs `[{"total": 6}]` scores 0.
- Its base key is `__openevals_empty_record`, so with `aggregator` unset an unmatched empty record surfaces as a `json_match:__openevals_empty_record` result. That key is part of the observable output; do not rename it casually.
- All four modes need the marker, not just `same_elements`: `ordered` covers extras on either side, `superset` covers extra references, `subset` covers extra outputs, and `same_elements` covers both plus the dummy-index penalty pass. [`json_empty_records.test.ts`](../../js/src/tests/json_empty_records.test.ts) and `test_json_match_unmatched_empty_records_other_modes` in [python/tests/test_json.py](../../python/tests/test_json.py#L487-L517) enumerate the matrix.

## Stage 2: per-key scoring — deep equality versus rubric

`excludeKeys` and `rubric` partition the top-level key space into three disjoint treatment classes, decided by the **base** key:

| Class | Treatment |
| --- | --- |
| in `excludeKeys` | skipped before any scoring; no entry in `scores`, no schema property, not counted in any denominator |
| in `rubric` | handed to the LLM judge with its criteria string |
| everything else | deterministic exact match |

For the deterministic class the rule is binary: if the raw key is absent from the reference side the score is `0`; if present and deeply equal, `1`; if present and not equal, `0` ([js/src/json/match.ts](../../js/src/json/match.ts#L300-L317), [python/openevals/json/match.py](../../python/openevals/json/match.py#L269-L283)). A second pass walks the reference side and gives `0` to every non-excluded reference key that the output lacks, so extra *and* missing fields both hurt. Nested objects and arrays are compared as whole values (TypeScript `_deepEqual`, Python `==`), never path-by-path — `rubric` and `excludeKeys` are top-level only and do not accept dotted paths such as `foo.bar` or `foo.0.bar`, as the README states explicitly ([README.md](../../README.md#L2067)).

For the rubric class, the evaluator does not score at all; it **builds a JSON schema** the judge must fill in. Every rubric key that is present in the processed outputs becomes one schema property (a rubric key missing from the output is never sent to the judge — it is already `0` from the missing-key rule above), and `formattedRubric` accumulates `Key: <base key>, Criteria: <criteria>\n` lines:

- `useReasoning: true` (default) → the property is an object with `reasoning` (string) and `score` (boolean), `required: ["score", "reasoning"]`.
- `useReasoning: false` → the property is a plain `boolean`, and per-key `comment` is absent from the results.

The schema is `{type: "object", title: "json_match" (TS) / "structured_match_score" (Python), additionalProperties: false}` and is passed to `_createLLMAsJudgeScorer` / `_create_llm_as_judge_scorer` together with the module-level `SYSTEM_PROMPT` and `USER_PROMPT` ([js/src/json/match.ts](../../js/src/json/match.ts#L318-L350), [python/openevals/json/match.py](../../python/openevals/json/match.py#L284-L309)). The judge prompt is built from **only** the rubric-graded keys — `key: value` lines joined by newlines — so a wrong key in the deterministic class never pollutes the judge's view.

`SYSTEM_PROMPT` encodes two judging invariants that show up in tests: score each key independently ("DO NOT convolute the scores of different keys"), and treat only the criteria as relevant ("If the output does not match the reference output in some way that is not mentioned in the criteria that is not a problem"), with an explicit `None` versus non-`None` rule scoring `0`.

## Stage 3: aggregation and the feedback-key naming scheme

The naming scheme is observable output and is depended on by the repository's tests and by downstream dashboards. It is built by joining with `:`:

| Situation | Feedback key |
| --- | --- |
| `aggregator` unset (default) | `json_match:<baseKey>`, one result per base key, e.g. `json_match:name`, `json_match:description` |
| `aggregator: "average"` | single result `json_match:average` |
| `aggregator: "all"` | single result `json_match:all` |

The prefix literal is `"json_match"` in both languages (`scoreKey` in `_aggregateResults`), and the evaluator's traced run name is `json_match_evaluator` in both the per-key path and the aggregated path ([js/src/json/match.ts](../../js/src/json/match.ts#L628-L645), [python/openevals/json/match.py](../../python/openevals/json/match.py#L591-L610)). Tests assert against these strings directly, e.g. `expect(first.key).toBe("json_match:all")` and `assert result[0]["key"] == "json_match:average"`.

Aggregation happens in two nested dimensions:

1. **Within a record** (`aggregator`): `"average"` averages the key scores of that record; `"all"` yields `1` only if every key score is exactly `1`, otherwise `0`.
2. **Across list elements** (`listAggregator`): scores are first grouped by the index suffix of each raw key, the within-record aggregator (if any) is applied per group, and then `listAggregator` combines the per-index results — `"average"` averages them, `"all"` requires all to be `1` ([js/src/json/match.ts](../../js/src/json/match.ts#L383-L500), [python/openevals/json/match.py](../../python/openevals/json/match.py#L324-L460)).

When `aggregator` is unset but the input was a list, aggregation still runs per base key: `_aggregateResults` is called with the per-key scores grouped by index and `aggregator: undefined`, which lands in the "complex structure" branch and produces `json_match:<baseKey>` by applying `listAggregator` across indices. Missing indices are backfilled with `0` before that call, derived from the set of indices observed anywhere in `scores`, so a key that one element lacks is properly penalized ([js/src/json/match.ts](../../js/src/json/match.ts#L838-L870), [python/openevals/json/match.py](../../python/openevals/json/match.py#L722-L752)).

Three edge cases fall out of these rules:

- `"all"` over an **empty** score set is vacuously `1` (no score differs from 1), while `"average"` over an empty set is `0`. This is what makes `[{}]` vs `[{}]` score a perfect match under `aggregator: "all"`: the two empty records pair, emit no keys, and the aggregator sees nothing to fail.
- With `aggregator` **unset**, that same all-empty case produces no raw keys at all, so the per-key path returns an **empty result list** rather than a score. Callers that assume at least one result must handle this.
- `"avg"` / `"every"`-style synonyms do not exist, and passing one does not raise: the string falls through the `aggregator` checks into the "no aggregator" branch, so you silently get per-key results instead of an aggregated one.

The README examples pin the combined behavior: `aggregator: "all"` with `listAggregator: "average"` on two elements where one aggregates to `1` and the other to `0` yields `json_match:all` = `0.5`.

## Result shape and ordering

Both languages return a list of `EvaluatorResult` mappings (`{key, score, comment?, metadata?, sourceRunId?}`; Python spells attribution `source_run_id`). The evaluator never constructs these directly — it returns score dictionaries to `_runEvaluator`/`_run_evaluator`, which maps `reasoning` → `comment` and copies the run id.

- **Aggregated path** (`aggregator` set): one scorer call, one runtime call, results are the single `json_match:average` / `json_match:all` entry.
- **Per-key path**: keys are grouped by base key, groups are processed in **sorted base-key order**, and each group gets its own `json_match_evaluator` run with `feedback_key = json_match:<baseKey>`. Results are therefore deterministically ordered, which is why tests can sort defensively but still assert indexes.
- **Attribution**: when a single base key produces a single score, the per-key path attaches `sourceRunId` / `source_run_id` so feedback can be attributed to that key's own run. When the key spans multiple list indices, the per-key path instead returns the `listAggregator`-collapsed numbers without an id, and the aggregated path never attaches one.
- **Reasoning**: present as `comment` only for rubric keys evaluated with `useReasoning` left at its default — `test json match rubric without reasoning` asserts `comment` is `undefined`, and its Python equivalent asserts `None`. This is a per-language shape difference (absent versus `None`) documented in [Evaluator Runtime](evaluator-runtime.md).
- **Reasoning is lost under aggregation.** Setting `aggregator` collapses everything to one scalar, so per-key `reasoning` never reaches the result — the README accordingly notes that reasoning "is not currently supported if there is an aggregator specified" ([README.md](../../README.md#L1936)). Keep `aggregator` unset if you need per-key justifications.

## Divergence risk between the two implementations

The two files are maintained in parallel and are *not* generated from a shared source, so **verify both sides whenever you change matching, scoring, or aggregation logic**. The following differences are real in the current code and are the ones most likely to bite:

| Area | TypeScript | Python |
| --- | --- | --- |
| Equality predicate | `_deepEqual`: strict `===`, equal own-key sets, array length and element-wise recursion | `==` on values, so `1 == True` counts as a match |
| Rubric schema `required` | pushes every rubric raw key onto the top-level `jsonSchema.required`, so the aggregated path sends a schema whose `required` lists all rubric keys | never populates the top-level `required` list; only the nested `["score", "reasoning"]` of a reasoning property. The per-key path rebuilds `required` in both languages, so this only diverges when `aggregator` is set |
| `listAggregator: "all"` on rubric keys with reasoning, `aggregator` unset | the complex branch compares each indexed value — a `{score, reasoning}` object — to `1`, which is never true, so the collapsed per-key result is always `0` | unwraps `v["score"]` before the `!= 1` comparison, so the aggregation actually reflects the scores. The `"average"` listAggregator unwraps in both languages here |
| Missing-index backfill in the per-key path | present in both the LLM and non-LLM scorers | present in the sync scorer and the async LLM scorer, but the async **non-LLM** branch calls `_aggregate_results` without backfilling, so a key absent from one element is not penalized there |

Beyond that list, the structural parity is high: identical option names modulo casing, identical default modes (`same_elements`), identical aggregation semantics, identical sentinel name, and identical feedback-key strings. Cross-language parity in general is discussed in [Python/TypeScript Parity](parity-between-languages.md).

Because the greedy matchers are heuristic and the sentinel/backfill rules are subtle, a change to one implementation should land with the same test cases on both sides. The relevant suites are [js/src/tests/json.test.ts](../../js/src/tests/json.test.ts), [js/src/tests/json_empty_records.test.ts](../../js/src/tests/json_empty_records.test.ts), [js/src/tests/json_same_elements_reorder.test.ts](../../js/src/tests/json_same_elements_reorder.test.ts), [python/tests/test_json.py](../../python/tests/test_json.py), and [python/tests/test_json_async.py](../../python/tests/test_json_async.py); the repository-wide conventions are in [Test Strategy](../testing/test-strategy.md). Note that most `json.test.ts` / `test_json.py` cases are LangSmith-traced and some call a live model, so a rubric-path change needs an actual judge run, while the deterministic list/scoring/sentinel matrices run without a model.

## Safe-change checklist

- [ ] Touching flattening or matching? Check `ordered`, `superset`, `subset`, and `same_elements` in **both** languages, and keep the sentinel branch for unmatched zero-field records.
- [ ] Touching scoring? Keep reference-only keys scoring `0`, keep `rubric`/`excludeKeys` top-level only, and remember `excludeKeys` is checked first, so a key listed in both is excluded rather than judged.
- [ ] Touching aggregation? Preserve the `json_match:<key>` / `json_match:average` / `json_match:all` strings and the two-level (within record, across list) order.
- [ ] Touching output shape? `reasoning` must map to `comment` and only exist when `useReasoning` is on.
