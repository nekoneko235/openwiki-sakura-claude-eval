---
type: concept
title: "Deterministic Evaluators: Exact, Levenshtein, Embeddings"
description: The dependency-light reference comparators of OpenEvals — exact match over canonical JSON, normalized Levenshtein similarity, and embedding similarity over LangChain embedding models — with their normalization rules, failure semantics, and Python/TypeScript differences.
tags: [evaluators, exact-match, levenshtein, embedding-similarity, deterministic, reference-comparators]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-22T09:30:22.580Z
sources:
  - id: openwiki-source-74457646dd1ab81372175dfb
    resource: repo://js/src/exact.ts
  - id: openwiki-source-0e0490f13c99adb166de7c53
    resource: repo://js/src/index.ts
  - id: openwiki-source-2294dc193c829f51437dd04c
    resource: repo://js/src/string/embedding_similarity.ts
  - id: openwiki-source-d1fc129f818d14cf4d3259a7
    resource: repo://js/src/string/levenshtein.ts
  - id: openwiki-source-fec43e57606fb780719166cb
    resource: repo://js/src/string/tests/embedding_similarity.test.ts
  - id: openwiki-source-bafbe30a3dcede648e78b6b5
    resource: repo://js/src/string/tests/levenshtein.test.ts
  - id: openwiki-source-949d6702b69c20dd07fbd393
    resource: repo://js/src/tests/exact.test.ts
  - id: openwiki-source-726d6d24e8914878662e4ff7
    resource: repo://python/openevals/__init__.py
  - id: openwiki-source-2802349e073a7a80e82b45b8
    resource: repo://python/openevals/exact.py
  - id: openwiki-source-1e1025c43a97ed15569a7296
    resource: repo://python/openevals/string/__init__.py
  - id: openwiki-source-9f94564e7152a20fb0408d34
    resource: repo://python/openevals/string/embedding_similarity.py
  - id: openwiki-source-d21e25d563ce10c3c55199e3
    resource: repo://python/openevals/string/levenshtein.py
  - id: openwiki-source-f655279128c52ad3290d7858
    resource: repo://python/tests/test_exact.py
generated: { by: "openwiki/0.9.0", at: "2026-11-22T09:30:22.580Z" }
---

`exact_match`, `levenshtein_distance`, and `embedding_similarity` are the reference comparators of OpenEvals: short, dependency-light evaluators that score `outputs` against `reference_outputs` without calling a judge model (embedding similarity being the one exception that calls an embedding provider). They are the simplest templates of the shared evaluator contract — a scorer wrapped by the run wrapper into a single `EvaluatorResult` — so they are the best place to see the contract with nothing else in the way. The shared wrapping machinery is documented in [Evaluator Pipeline](../architecture/evaluator-pipeline.md).

| Evaluator | Python entry points | JS entry point | Feedback key | Score |
|---|---|---|---|---|
| Exact match | `exact_match`, `exact_match_async` (`openevals/exact.py`) | `exactMatch` (`js/src/exact.ts`) | `exact_match` | `bool` / `boolean` |
| Levenshtein | `levenshtein_distance`, `levenshtein_distance_async` (`openevals/string/levenshtein.py`) | `levenshteinDistance` (`js/src/string/levenshtein.ts`) | `levenshtein_distance` | float in `[0, 1]` |
| Embedding similarity | `create_embedding_similarity_evaluator`, `create_async_embedding_similarity_evaluator` (`openevals/string/embedding_similarity.py`) | `createEmbeddingSimilarityEvaluator` (`js/src/string/embedding_similarity.ts`) | `embedding_similarity` | float in `[-1, 1]` (cosine) rounded to 2 decimals |

## The evaluator contract at its smallest

Each member of this family is a stateless scorer closed over its per-example arguments and handed to the shared run wrapper with a **run name equal to its feedback key** — `exact_match`, `levenshtein_distance`, or `embedding_similarity`. The scorer returns a bare boolean or number, which the wrapper shapes into a single `EvaluatorResult` whose `key` is that feedback key, with no comment and no metadata:

- Python's public helpers call `_run_evaluator(run_name=..., scorer=get_score, feedback_key=...)` and defensively unwrap a list result with `res[0]`.
- JS calls `_runEvaluator(runName, scorer, feedbackKey, ...)`; `exactMatch` additionally passes its `params` object as the `extra` argument, so the traced run records `outputs`/`referenceOutputs` as run inputs.

Because these scorers never return tuples or keyed dicts, none of the multi-result plumbing in the pipeline is exercised here — the JSON match evaluator is the family member that does that (see [JSON Match Evaluator](json-match-evaluator.md)).

## Exact match

`exact_match` / `exactMatch` performs a deep equality check by comparing canonical JSON strings of both sides. It requires **both** `outputs` and `reference_outputs`; if either is missing it raises immediately (Python `ValueError`, JS `Error` — both with the message "Exact match requires both outputs and referenceOutputs"), rather than scoring a miss.

The two languages canonicalize before comparing, and this is the one place where behavior is *not* identical:

- **Python** compares `json.dumps(value, sort_keys=True)` for both sides. `sort_keys=True` sorts keys at every nesting level, so key insertion order never matters.
- **JS** first runs a recursive `processNestedStructures` pass that maps `undefined` → `null`, recurses into arrays, and sorts each object's keys with `localeCompare`, then compares the `JSON.stringify` of both sides.

Two porting subtleties follow. First, the explicit `undefined` → `null` rewrite means JS treats `{a: undefined}` and `{a: null}` as an exact match, a normalization Python cannot even express (there is no undefined; `None` is already `null`). Second, JS sorts with `localeCompare` while Python's `json.dumps` sorts by code point, so key ordering of non-ASCII keys can theoretically diverge — although both sides are sorted, so equality of *equal* structures is unaffected. Also note that Python's `json.dumps` raises `TypeError` on non-JSON-serializable values while `JSON.stringify` silently drops function/symbol values. The mirrored tests pin the important cases: reordered keys still match, and differing values do not.

## Normalized Levenshtein similarity

`levenshtein_distance` / `levenshteinDistance` turns both sides into strings — non-strings are `json.dumps`/`JSON.stringify`-serialized with no key sorting — and computes classic dynamic-programming edit distance over an `(m+1)×(n+1)` matrix. The distance is normalized to a similarity score:

```
score = 1.0 - distance / max(len(outputs), len(reference_outputs))    # 1.0 if max_length is 0
```

The result is a float in `[0, 1]` under feedback key `levenshtein_distance` — `1.0` for identical strings, `0.0` when one side is a single edit per character away (e.g. completely different equal-length strings), and `1.0` when both sides serialize to the empty string. Note that the *distance* is never reported; only the normalized similarity is.

One asymmetric edge: the JS scorer's guard only rejects `outputs === null || referenceOutputs === null` (Python checks `is None`), so passing `undefined` outputs in JS slips past the guard and fails later inside the scorer with a `TypeError` from the serializer, not the descriptive "requires both" error. JS's embedding evaluator avoids this with a loose `== null` check, and `exactMatch` checks both `null` and `undefined` explicitly — only the JS Levenshtein guard has the gap.

## Embedding similarity

`create_embedding_similarity_evaluator` (Python, with an `_async` twin) and `createEmbeddingSimilarityEvaluator` (JS) are the family's factories. Configuration that does not vary per example goes in the factory:

- **`model` / `embeddings`** — Python takes a model *string* (default `"openai:text-embedding-3-small"`) and resolves it to a client lazily inside each scoring pass via LangChain's `init_embeddings(model)`; the async variant awaits `aembed_query` (and re-imports `init_embeddings` inside the closure). JS instead requires a pre-built LangChain `Embeddings` client (e.g. `new OpenAIEmbeddings({ model: "text-embedding-3-small" })`) to be passed as `embeddings` at factory time. A practical consequence: a bad Python `model` string fails only when the evaluator first runs, while a JS misconfiguration fails at factory call time.
- **`algorithm`** — `"cosine"` (default) or `"dot_product"`. This is validated **up front, at factory time**, in both languages, with the same error message ("Unsupported algorithm: ... Only 'cosine' and 'dot_product' are supported."). Cosine normalizes by both vector magnitudes; `dot_product` is the raw inner product.
- **Rounding** — the similarity is rounded to 2 decimals before it becomes a score: `round(similarity, 2)` in Python, `Number(similarity.toFixed(2))` in JS.

Like the other members, the returned evaluator requires both `outputs` and `reference_outputs` (raising otherwise) and JSON-serializes non-string values before embedding. Every scoring call issues **two live provider requests** — `embed_query` for the output and for the reference — so this evaluator is the only one in the family with external I/O and cost, and both sides must be embedded even when the caller reuses a reference across many examples.

```mermaid
sequenceDiagram
    participant Caller
    participant Eval as evaluator closure
    participant Wrap as run wrapper
    participant Emb as Embeddings client

    Caller->>Eval: outputs and referenceOutputs
    Eval->>Eval: require both values and stringify non-strings
    Eval->>Wrap: run name and feedback key embedding_similarity
    Wrap->>Emb: embedQuery outputs text
    Wrap->>Emb: embedQuery reference text
    Emb-->>Wrap: two vectors from the live provider
    Wrap->>Wrap: cosine or dot product rounded to 2 decimals
    Wrap-->>Caller: EvaluatorResult with key embedding_similarity
```

*Embedding similarity is the family's only external-I/O path: both sides are embedded through a live provider per scoring call, then compared. In Python the client itself is resolved per call via `init_embeddings(model)`; in JS the caller supplies it.*

## Language parity and export surface

The three families mirror one another file-for-file (`openevals/exact.py` ↔ `js/src/exact.ts`, `openevals/string/*` ↔ `js/src/string/*`), per the repository's parity invariant described in [Repository Architecture & Language Parity](../architecture/overview.md). The **export surface is asymmetric**, and this family is the canonical example:

- The JS root barrel (`js/src/index.ts`) re-exports all three: `exactMatch`, `levenshteinDistance`, and `createEmbeddingSimilarityEvaluator`.
- The Python package root (`openevals/__init__.py`) exports **only** `exact_match` / `exact_match_async`. The string evaluators are reachable solely from the `openevals.string` subpackage, which is why every Python example imports them as `from openevals.string.embedding_similarity import create_embedding_similarity_evaluator`.

Python additionally ships parallel sync and async variants of all three (`exact_match_async`, `levenshtein_distance_async`, `create_async_embedding_similarity_evaluator`), while JS exposes only single async functions/evaluators — its wrappers always await scorers.

## How the tests pin behavior

The mirrored tests double as executable spec for the normalization rules:

- `python/tests/test_exact.py` asserts the full result shape — `EvaluatorResult(key="exact_match", score=True, comment=None, metadata=None)` — and `js/src/tests/exact.test.ts` asserts `{key: "exact_match", score: true}` plus that missing values reject with the exact error message.
- `js/src/string/tests/levenshtein.test.ts` and `js/src/string/tests/embedding_similarity.test.ts` assert the feedback key and a score of exactly `1.0` for identical values and `< 1.0` for differing ones.
- All of these are LangSmith-instrumented suites (`@pytest.mark.langsmith` / `ls.test`), and the embedding tests construct real clients (`OpenAIEmbeddings`, default `create_embedding_similarity_evaluator()`), so they hit a live embedding provider — they are integration tests, not unit tests. Both languages also include `client.evaluate` integration checks that run the evaluators inside real LangSmith experiments.

## Related pages

- [Evaluator Pipeline](../architecture/evaluator-pipeline.md) — the run wrapper and `EvaluatorResult` shaping every member of this family relies on
- [JSON Match Evaluator](json-match-evaluator.md) — the per-rubric multi-result sibling
- [Repository Architecture & Language Parity](../architecture/overview.md) — the export-asymmetry section and parity invariant
- [LLM-as-Judge Engine](../architecture/llm-as-judge.md) — the non-deterministic end of the evaluator spectrum
