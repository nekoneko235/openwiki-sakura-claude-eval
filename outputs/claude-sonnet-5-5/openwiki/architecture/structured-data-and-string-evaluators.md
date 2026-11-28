---
type: architecture
title: Structured Data and String Evaluators
description: How the deterministic and hybrid non-code evaluators work in openevals - exact match, Levenshtein, embedding similarity, and the JSON match evaluator with rubric-graded keys, list_match_mode matching, exclude keys, empty-record sentinel and aggregators.
tags: [evaluators, json-match, levenshtein, embedding-similarity, exact-match, list-matching, rubric]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-22T07:28:42.307Z
sources:
  - id: openwiki-source-74457646dd1ab81372175dfb
    resource: repo://js/src/exact.ts
  - id: openwiki-source-60325918b9045838d8f3fef0
    resource: repo://js/src/json/match.ts
  - id: openwiki-source-2294dc193c829f51437dd04c
    resource: repo://js/src/string/embedding_similarity.ts
  - id: openwiki-source-d1fc129f818d14cf4d3259a7
    resource: repo://js/src/string/levenshtein.ts
  - id: openwiki-source-e07e727533ffc36edc2d180a
    resource: repo://js/src/tests/json_empty_records.test.ts
  - id: openwiki-source-13e29877e7003da57a908f2b
    resource: repo://js/src/tests/json_same_elements_reorder.test.ts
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
  - id: openwiki-source-a0385e51221f92462a5ed7b9
    resource: repo://python/tests/test_json.py
generated: { by: "openwiki/0.9.0", at: "2026-11-22T07:28:42.307Z" }
---

# Structured Data and String Evaluators

This page covers the evaluators that compare `outputs` with `reference_outputs` without running code. Three are fully deterministic or embedding-based: exact match, Levenshtein distance and embedding similarity. The fourth, the JSON match evaluator, is a hybrid. It scores most keys with deterministic equality and sends only the keys named in a `rubric` to an LLM judge.

Python and TypeScript implement the same behavior in parallel:

| Evaluator | Python | TypeScript |
|---|---|---|
| Exact match | `python/openevals/exact.py` | `js/src/exact.ts` |
| Levenshtein | `python/openevals/string/levenshtein.py` | `js/src/string/levenshtein.ts` |
| Embedding similarity | `python/openevals/string/embedding_similarity.py` | `js/src/string/embedding_similarity.ts` |
| JSON match | `python/openevals/json/match.py` | `js/src/json/match.ts` |

All of them delegate result construction, run naming and tracing to the shared `_run_evaluator` / `_arun_evaluator` helpers (`_runEvaluator` in TypeScript). See [Evaluator Core](./evaluator-core.md). The judge call used by JSON match is the internal scorer described in [LLM-as-Judge](./llm-as-judge.md). Model and embedding provider selection is covered in [Model Providers](../integrations/model-providers.md).

## Simple evaluators

**Exact match** (`exact_match`, `exact_match_async`; feedback key `exact_match`) returns a boolean. It raises if either side is `None`. Python serializes both values with `json.dumps(..., sort_keys=True)` and compares the strings. TypeScript recursively sorts object keys, turns `undefined` into `null`, and compares the `JSON.stringify` output. Dictionary key order therefore never matters, but list order does.

**Levenshtein** (`levenshtein_distance`; feedback key `levenshtein_distance`) stringifies non-string inputs with JSON. It computes character-level edit distance with a dynamic-programming matrix (insert, delete and substitute each cost 1). The score is `1 - distance / max(len)`, so it lies in 0..1 and 1.0 is an exact match. Two empty strings score 1.0. Both inputs are required.

**Embedding similarity** (feedback key `embedding_similarity`) stringifies non-string inputs, embeds both texts and returns a similarity rounded to two decimals.
- `algorithm="cosine"` is the default. `"dot_product"` is the only other option. Any other value raises at construction time.
- In Python the evaluator is built from a `model` string (default `openai:text-embedding-3-small`), resolved lazily inside the scorer with LangChain's `init_embeddings`. There are sync and async factories (`create_embedding_similarity_evaluator` and `create_async_embedding_similarity_evaluator`).
- In TypeScript the caller passes an `Embeddings` instance instead (`createEmbeddingSimilarityEvaluator({ embeddings, algorithm })`).
- Both inputs are required, otherwise it raises.

## JSON match evaluator

`create_json_match_evaluator` (and `create_async_json_match_evaluator`; TypeScript `createJsonMatchEvaluator`) compares structured outputs to a reference. The rules for each key are:

- A key listed in `exclude_keys` / `excludeKeys` is ignored.
- A key listed in `rubric` is graded by an LLM against its criteria.
- Every other key is graded by deep equality (Python `==`, TypeScript `_deepEqual`) and scores 1 or 0.
- A key present on one side only scores 0. This covers output keys missing from the reference and reference keys missing from the output, unless the key is excluded. A rubric key absent from the output therefore scores 0 without involving the judge.

### Configuration and validation

| Option | Meaning |
|---|---|
| `aggregator` | `None` (default) returns one result per key. `"average"` or `"all"` collapses everything into a single result. |
| `list_aggregator` | `"all"` (default) or `"average"`. Combines per-item scores when the inputs are lists. |
| `rubric` | Map from key to criteria text. |
| `exclude_keys` | Keys to skip. |
| `judge` / `model` | Judge for rubric keys. |
| `use_reasoning` | Default true. Rubric keys return `{reasoning, score}` instead of a bare boolean. |
| `list_match_mode` | `same_elements` (default), `subset`, `superset` or `ordered`. |

Validation runs at construction. A rubric without `judge` or `model` raises. A `judge` or `model` without a rubric also raises, because the judge would never be used (`_validate_parameters` in Python, an inline check in TypeScript).

### Result keys

Without an aggregator, each base key yields a result with feedback key `json_match:<key>`. With `aggregator`, the result key is `json_match:all` or `json_match:average`. For list inputs, the `<key>` part is the field name with the item index stripped, and the per-item scores are combined by `list_aggregator`. Each single-key result carries `source_run_id`, the current run tree id when tracing is active. Rubric results also carry the judge's `reasoning` when reasoning is enabled.

### Data flow

```mermaid
flowchart TD
  A["outputs and reference_outputs"] --> B{"outputs is a list?"}
  B -- "yes" --> C["match items by list_match_mode and flatten to key_index names"]
  B -- "no" --> D["use dicts as is"]
  C --> E["score each key"]
  D --> E
  E --> F["exact keys get 0 or 1 locally"]
  E --> G["rubric keys go into a judge JSON schema"]
  G --> H["judge call returns per-key boolean or reasoning plus score"]
  F --> I["aggregate by aggregator and list_aggregator"]
  H --> I
```

The diagram shows `_prepare_parameters` feeding either per-key results or one aggregated result.

### List handling and `list_match_mode`

When `outputs` is a list, `reference_outputs` must also be a list, otherwise a `ValueError` or `Error` is raised. Each matched item is flattened into the keys `<field>_<index>`, with the same index on both sides. This lets the rest of the pipeline treat lists as one big dictionary. Base keys are recovered by cutting at the last underscore, so field names that contain underscores still work.

Items are paired by a greedy score. For a candidate pair, the score is the number of keys that are present on both sides, not excluded, not in the rubric, and deep-equal. The highest score wins. Ties go to the first candidate, since the comparison is a strict `>`. The scores come only from exact-match keys, so rubric keys never influence pairing.

The modes differ in which side drives the loop and which leftovers are penalized:

- **`same_elements`** (default) iterates outputs and picks the best remaining reference for each. Any references left over are added under dummy indices after the last output index, so they score 0. Extra outputs are also penalized, so both sides must be fully accounted for. Before the greedy pass, an exact multiset pre-pass runs. If both lists have the same length and every output has an exactly equal counterpart (ignoring excluded and rubric keys), those pairings are fixed. This makes the mode order-invariant for reordered records, including records whose fields are a subset of another record's. If the multiset match is incomplete, the pre-pass is discarded and plain greedy scoring applies unchanged.
- **`subset`** uses the same output-driven loop but does not add leftover references. Extra references are free. Extra outputs score 0.
- **`superset`** is the mirror image. It iterates references and finds the best output for each. Extra outputs are free. Unmatched references are penalized.
- **`ordered`** pairs by index position with no searching. Extra items on either side are unmatched and penalized.

### Empty-record sentinel

Unmatched-item tracking is keyed on field presence. A list item that is an empty dict, such as `{}`, has no fields and would otherwise vanish from scoring. For these items the code emits a sentinel field, `__openevals_empty_record_<index>` (the `_EMPTY_RECORD_KEY` constant, `_addUnmatchedItem` in TypeScript). It appears on whichever side holds the unmatched empty item, so it scores 0 against the missing counterpart.

Matched empty records pair normally with each other. In `ordered` mode the sentinel is only added for items past the end of the other list. The tests (`js/src/tests/json_empty_records.test.ts`, the Python empty-record tests in `python/tests/test_json.py`) fix the expected outcomes:
- `same_elements`: an extra empty item on either side gives 0, and equal empty records give 1.
- `superset`: `[{total:6}]` against `[{total:6}, {}]` gives 0, and the reverse gives 1.
- `subset`: `[{total:6}, {}]` against `[{total:6}]` gives 0, and the reverse gives 1.
- `ordered`: any length mismatch gives 0.

`js/src/tests/json_same_elements_reorder.test.ts` covers the reorder behavior:
- Reordered records still score 1, including nested values and empty records.
- A record that differs only in an excluded key still pairs.
- Wrong values still score 0.
- Partial matches keep the old greedy scoring, giving 0.5 in the average-average case.

### How rubric scores are produced (single judge call, per-key schema)

During preparation, each non-excluded key that is in the rubric, present on both sides, and listed for judging adds an entry to a single JSON schema. The entry is named by the raw key (`field` or `field_index`):
- With `use_reasoning` it is an object `{reasoning: string, score: boolean}`, with both fields required.
- Without reasoning it is a plain boolean.
- Each property description embeds that key's criteria. The same criteria are also written into a rubric block of the form `Key: <key>, Criteria: <text>`.

The judge is therefore asked for a boolean per key, structured by the schema, rather than for a free-form single score. The system prompt tells the model to grade each key independently, to use only the stated criteria, and to give 0 when a None value is compared with a non-None value. The user prompt contains the rubric, the outputs and the expected outputs. Outputs and references are rendered as `rawKey: value` lines for only the judged keys. The call goes through the internal LLM-as-judge scorer ([LLM-as-Judge](./llm-as-judge.md)). That scorer uses the supplied schema in place of its default `score`/`reasoning` schema and returns the parsed object, which is then merged with the locally computed 0/1 scores.

How many judge calls happen depends on the aggregator:

- **With an `aggregator`**, one judge call covers all rubric keys, including every list index, using the whole schema. The merged scores go into one aggregation and a single `json_match` result.
- **Without an aggregator**, a judge call is made per base key. The schema is narrowed to that key's raw keys (its list indices), so a list field graded by rubric costs one call for the whole list, not one per item. Non-rubric base keys make no model call. Results are emitted in sorted base-key order, each wrapped in its own evaluator run named `json_match_evaluator`.

If no key needs the judge, because the rubric is empty or the rubric keys are missing or excluded, no model is called.

Failure semantics. Missing data scores 0 rather than raising. In the per-key list branch, indices that are missing for a base key are filled with 0 before list aggregation. Dictionary scores returned to the shared runner must contain a `score` field, because `_process_score` raises otherwise (see [Evaluator Core](./evaluator-core.md)).

### Aggregation

`_aggregateResults` / `_aggregate_results` work on the flattened scores, where a value is a number or a `{score, reasoning}` dict.

- **Non-list inputs.** `average` is the mean of all key scores (0 if empty). `all` is 1 only if every score is exactly 1. With no aggregator, each key is returned separately.
- **List inputs.** Scores are first grouped by index. If `aggregator` is set, each index group is reduced to one number, by average or all. `list_aggregator` then reduces across indices. If every group is a single number, the result is one key, `json_match:<aggregator>`. Otherwise it is one result per field, `json_match:<field>`, reduced across indices.
- **Default behavior.** With `aggregator=None` and `list_aggregator="all"`, each field's result is 1 only if that field matched in every list item.

## Extension and operational notes

- **Choosing a judge.** `judge` accepts a LangChain chat model or an OpenAI-style client, and `model` a provider-prefixed string. See [Model Providers](../integrations/model-providers.md).
- **Per-language differences.** TypeScript takes camelCase options (`listMatchMode`, `excludeKeys`, `useReasoning`). Python has separate sync and async evaluators for every function, with `_async` or `create_async_` names. TypeScript is promise-based throughout.
- **Cost.** Exact, Levenshtein and JSON match without a rubric make no model calls. Levenshtein is quadratic in string length. Embedding similarity makes two embedding calls per evaluation.
- **Tests.** `python/tests/test_json.py` is the main behavioral spec. It covers the aggregator and list_aggregator combinations, all list_match_mode behaviors, rubric reasoning on and off, construction errors, and use with `evaluate`. Several tests require a judge model.
