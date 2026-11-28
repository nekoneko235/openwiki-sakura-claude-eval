# Files

- [JSON Match Evaluator](json-match-evaluator.md) - The structured-output comparator that scores JSON objects key-by-key with exact matching, delegates rubric keys to an LLM judge, pairs list items under four list-match modes, and folds per-key scores through a two-tier aggregator.
- [Prebuilt Prompt Registry](prebuilt-prompts.md) - The PROMPT constant registry under openevals/prompts and js/src/prompts — category layout, f-string placeholder contract, judge consumption patterns, and the hand-maintained Python/TypeScript text parity.
- [Deterministic Evaluators: Exact, Levenshtein, Embeddings](string-and-exact-evaluators.md) - The dependency-light reference comparators of OpenEvals — exact match over canonical JSON, normalized Levenshtein similarity, and embedding similarity over LangChain embedding models — with their normalization rules, failure semantics, and Python/TypeScript differences.
