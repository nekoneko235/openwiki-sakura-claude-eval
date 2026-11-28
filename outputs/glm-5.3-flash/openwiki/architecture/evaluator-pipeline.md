---
type: architecture
title: "Evaluator Pipeline: Factory, Scorer, Result"
description: How OpenEvals factories build evaluator callables, how scorers return scores, how messages and attachments are normalized, and how results become EvaluatorResult objects traced to LangSmith.
tags: [evaluators, architecture, results, langsmith, normalization]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-22T09:30:22.580Z
sources:
  - id: openwiki-source-e3bc66e65fbfbbea4eb3b049
    resource: repo://js/package.json
  - id: openwiki-source-a562e9385a331b984ef3dffd
    resource: repo://js/src/code/base.ts
  - id: openwiki-source-2b6420ce2922dfc65286f835
    resource: repo://js/src/code/typescript.ts
  - id: openwiki-source-74457646dd1ab81372175dfb
    resource: repo://js/src/exact.ts
  - id: openwiki-source-60325918b9045838d8f3fef0
    resource: repo://js/src/json/match.ts
  - id: openwiki-source-e69e675fc7dafbe8417724b8
    resource: repo://js/src/llm.ts
  - id: openwiki-source-b6269ab2afc11cabf0cdfd9e
    resource: repo://js/src/simulators/multiturn.ts
  - id: openwiki-source-a3b8bdfa7ce3e20b04208059
    resource: repo://js/src/trajectory/match.ts
  - id: openwiki-source-19456b00d63553bba6fe838d
    resource: repo://js/src/trajectory/unordered.ts
  - id: openwiki-source-aed9989c70948190126c655f
    resource: repo://js/src/trajectory/utils.ts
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
  - id: openwiki-source-5183258802b8a4ebaf5c7dc1
    resource: repo://python/openevals/simulators/multiturn.py
  - id: openwiki-source-3dd325e0771cfa9e28a8b1fb
    resource: repo://python/openevals/trajectory/match.py
  - id: openwiki-source-0aea3f14dffedc32d8758d5b
    resource: repo://python/openevals/trajectory/unordered.py
  - id: openwiki-source-42e10415c40de9b6b08a8c4f
    resource: repo://python/openevals/trajectory/utils.py
  - id: openwiki-source-3854efe1f0cd1d960a92dedd
    resource: repo://python/openevals/types.py
  - id: openwiki-source-424ce989937a1f0807026789
    resource: repo://python/openevals/utils.py
  - id: openwiki-source-23775c3de52f3ab95a13cb8b
    resource: repo://README.md
generated: { by: "openwiki/0.9.0", at: "2026-11-22T09:30:22.580Z" }
---

Every OpenEvals evaluator, from `exact_match` to `create_llm_as_judge`, is built from the same three pieces: a **factory** that closes over configuration and returns an evaluator callable, a **scorer** that computes a score from normalized inputs, and a **run wrapper** (`_run_evaluator`/`_runEvaluator`) that shapes the scorer's return value into one or more `EvaluatorResult` objects inside a traced LangSmith run. This page documents that shared pipeline; the judge-specific prompt logic is covered in [LLM as Judge](llm-as-judge.md) and simulation consumers in [Multiturn Simulation](multiturn-simulation.md).

## The evaluator contract

The universal result shape is `EvaluatorResult`:

| Field | Python | JS | Meaning |
| --- | --- | --- | --- |
| `key` | `key: str` | `key: string` | Feedback key identifying the metric |
| `score` | `float \| bool` | `number \| boolean` | The score itself |
| `comment` | `Optional[str]` | `comment?: string` | Reasoning attached to the score |
| `metadata` | `Optional[dict]` | `metadata?: Record<string, unknown>` | Extra structured data merged into the run |
| run link | `source_run_id` | `sourceRunId` | LangSmith run id to link feedback back to its evaluator run |

Python defines it as a `TypedDict` in `python/openevals/types.py`; JS defines the equivalent type in `js/src/types.ts`. Evaluator callables — described by the `SimpleEvaluator` / `SimpleAsyncEvaluator` protocols in Python and the `SimpleEvaluator` type in JS — accept keyword arguments `inputs`, `outputs`, and `reference_outputs` (Python snake_case) or `referenceOutputs` (JS camelCase), and return either a single `EvaluatorResult` or a list of them. Extra keyword arguments are tolerated and forwarded, because LLM-as-judge prompts may require additional template variables.

Factories follow the `create_<evaluator_name>` naming convention (`create_llm_as_judge`, `create_trajectory_match_evaluator`, `create_embedding_similarity_evaluator`, ...). Configuration that does not change per example — the judge model, match modes, prompt, feedback key — belongs in the factory; the returned callable receives only per-example data. The public entry points re-export the full surface from `python/openevals/__init__.py` and `js/src/index.ts`.

## Scorer return conventions

Scorers (the function handed to the run wrapper) may return any of three shapes, and the wrapper normalizes all of them:

1. **A bare `bool` or `number`** — becomes a single `EvaluatorResult` keyed by the wrapper's `feedback_key`, with no comment.
2. **A tuple or array of `(score, reasoning, metadata)`** — Python accepts tuples of length 2 (`score, reasoning`) or 3 (`score, reasoning, metadata`); JS accepts `[boolean | number, string, Record<string, unknown>?]`. The elements are unpacked into `score`, `comment`, and `metadata`. A tuple of any other length raises `ValueError`.
3. **A dict of multi-results keyed by feedback key** — each value is either a bare score or a dict with a `score` key plus optional `reasoning`, `metadata`, and `source_run_id`/`sourceRunId`. Every entry expands into its own `EvaluatorResult`, so one scorer pass can emit several feedback keys (the JSON match evaluator works this way). Python additionally accepts a *list* of such values per key, producing one result per list item; JS treats an array at the top level as a tuple instead, so list-valued dict entries are not supported there.

Malformed values fail fast: a dict entry without a `"score"` key raises (`_process_score` in Python, `processScore` in JS). Note that the multi-result shape changes the wrapper's return type — the wrapper returns a list once the dict shape is involved, so single-result callers should guard against a list return (the public helpers do `res[0]` when `isinstance(res, list)` in Python and flatten arrays in JS).

## The run wrapper: `_run_evaluator` and `_runEvaluator`

`_run_evaluator` / `_arun_evaluator` (Python) and `_runEvaluator` / `_runEvaluatorUntyped` (JS) are the choke point every evaluator flows through. Both take a `run_name`, the scorer, a `feedback_key`, and keyword arguments, and both delegate to an "untyped" implementation that also accepts `return_raw_outputs`.

The wrapper does three things:

1. **Wraps the scorer in a traceable run** named `run_name` — for example `trajectory_strict_match` or `embedding_similarity` — using `langsmith.traceable` (Python decorates `_run_scorer`; JS wraps the async scorer function).
2. **Stamps framework metadata** onto the run: `__ls_framework` (default `"openevals"`, overridable via the `ls_framework` parameter), `__ls_evaluator` (the run name), and `__ls_language` (`"python"` or `"js"`). Python merges these into the current run tree via `_add_metadata_and_inputs_to_run_tree`, which also folds each result's `metadata` dict into the run and records `inputs`/`reference_outputs` in test contexts; JS passes the same keys in the `metadata` option of `traceable`.
3. **Processes the score return shape** into `EvaluatorResult` objects as described above.

### Test-context feedback

When the evaluator runs inside a LangSmith-instrumented test, the wrapper switches from standalone run tracing to feedback logging:

- **Python** checks the `_TEST_CASE` context var (set by `@pytest.mark.langsmith` tests). Inside a test case it opens `t.trace_feedback(name=run_name)`, invokes the scorer, attaches metadata and inputs to the feedback run tree, and calls `t.log_feedback(key=..., score=..., comment=...)` for each result.
- **JS** checks `isInTestContext()` from `langsmith/utils/jestlike` (vitest/jest integration). Inside a test context it uses `wrapEvaluator` instead of `traceable`, passing the run name and the same `__ls_*` metadata.

Outside a test context the scorer simply runs inside the `traceable` run. This is the mechanism that makes evaluator output visible both as experiment feedback and as ordinary traced runs; see [LangSmith Integration](../integrations/langsmith.md).

### Raw-output mode

`return_raw_outputs` / `returnRawOutputs` short-circuits `EvaluatorResult` shaping and returns the scorer's value unchanged. `create_llm_as_judge` sets it whenever an explicit `output_schema`/`outputSchema` is configured or the prompt is a LangChain `StructuredPrompt`, because in that mode the evaluator's contract is to return the raw schema-conforming object rather than an `EvaluatorResult`.

### Async

Python maintains parallel sync and async wrappers; `_arun_evaluator_untyped` awaits coroutine scorers and falls back to calling sync ones directly. JS has a single wrapper because its scorers are always awaited.

## Message normalization layer

Evaluators accept trajectories in many shapes: lists of OpenAI-style dicts, lists of LangChain `BaseMessage`s, a single message dict, or a dict with a `messages` key. `_normalize_to_openai_messages_list` collapses all of them into a `list[ChatCompletionMessage]`:

- `None` becomes an empty list.
- A dict with a `"messages"` list is unwrapped; a dict with a `"role"` key is treated as a single message; a dict with neither raises (`"if messages is a dict, it must contain a 'messages' key"`).
- Any non-list value is wrapped in a list.
- Each element passes through `_convert_to_openai_message`.

`_convert_to_openai_message` converts LangChain messages to OpenAI format — Python via `langchain_core.messages.utils.convert_to_openai_messages`, JS via a shim over `@langchain/openai` (`_convertMessagesToOpenAIParams`, falling back to `convertMessagesToCompletionsMessageParams` on newer versions). Both preserve the original message `id` when the conversion drops it: if the source message has an id and the converted dict does not, the id is copied back. Plain dicts pass through essentially unchanged.

The **trajectory** package ships its own more tolerant variant (`python/openevals/trajectory/utils.py`): for plain dicts it backfills empty strings for missing tool-call ids, missing `tool_call_id` on tool messages, and `None` content, because trajectory comparison cares about structure rather than transport validity. JS expresses the same tolerance in its type system — `FlexibleChatCompletionMessage` makes `tool_call_id` optional — and a related `_stripUnsupportedBlocks` in the simulator drops Responses-API-only content blocks that the Chat Completions format rejects.

For LLM-judged trajectories, `_chat_completion_messages_to_string` renders the normalized messages into XML-tagged text — one `<role>` block per message, with tool calls rendered in a function-call section and tool results wrapped in `<tool_result>` — so an agent trajectory can be embedded in a prompt template as a plain string.

## Attachment pipeline

`_attachment_to_content_block` turns attachments — in the LangSmith multimodal trace format `{"mime_type": "image/png", "data": "data:image/png;base64,..."}` — into provider content blocks. It is mirrored almost line-for-line in `python/openevals/utils.py` and `js/src/utils.ts`:

| Input | Output block |
| --- | --- |
| URL string | `{type: "image_url", image_url: {url}}` |
| `image/*` | `{type: "image_url", image_url: {url: data}}` |
| `application/pdf` | `{type: "file", file: {filename, file_data}}` — filename defaults to `attachment.pdf` unless `name` is provided |
| `audio/*` | `{type: "input_audio", input_audio: {data, format}}` — `data:` URI prefix is stripped and the format comes from the MIME subtype |

MIME types are lowercased and trimmed, then aliased to canonical forms first: `audio/mpeg` → `audio/mp3`, and `audio/wave` or `audio/x-wav` → `audio/wav`. A pre-formatted content block (a dict with a `type` key but no `mime_type`/`data`) passes through untouched. Anything else — a non-string non-dict, or an unsupported MIME type such as `video/mp4` — raises.

`_normalize_content_blocks` (Python) complements this by round-tripping block lists through `HumanMessage(...).contentBlocks` so provider-specific blocks are converted to LangChain's canonical form for cross-provider compatibility; it silently falls back to the input blocks on failure. Python applies it to every list-content message before invoking a `BaseChatModel` judge. JS defines the same helper in `utils.ts` but never calls it — instead, the JS judge path rewrites only `input_audio` blocks to LangChain's canonical `{type: "audio", source_type: "base64", data, mime_type}` shape inline (so `@langchain/openai` and `@langchain/google-genai` both dispatch via `fromStandardAudioBlock`) and leaves `image_url` blocks untouched.

## LLM-as-judge assembly

`create_llm_as_judge` (Python, plus `create_async_llm_as_judge`) and `createLLMAsJudge` (JS) build a scorer closure (`_create_llm_as_judge_scorer` / `_createLLMAsJudgeScorer`) whose evaluation pass:

1. Rejects `system` unless `prompt` is a string template.
2. Stringifies `inputs`, `outputs`, `reference_outputs`, and any extra prompt variables via `_stringify_prompt_param` — JSON-serializing dicts, lists, and `BaseMessage`s so they can be interpolated into templates.
3. Builds the message list: a string prompt is formatted through `ChatPromptTemplate` (JS) or `str.format` (Python); a LangChain `Runnable` prompt is invoked and its messages extracted (a `StructuredPrompt` also contributes its output schema); a callable prompt is invoked directly with the original kwargs.
4. Handles `attachments` by splitting the prompt on the `{attachments}` placeholder, rendering the before/after halves as text blocks, and inserting attachment content blocks between them. Without the placeholder, attachment blocks are appended to the final message's content.
5. Prepends the `system` message and appends `few_shot_examples` to the last user message as `<example>` blocks (raising if there is no user message to append to).
6. Constructs the default output JSON schema from `continuous` (float 0–1), `choices` (enum of allowed numbers), and `use_reasoning` (a `reasoning` string paired with `score`); an explicit `output_schema`/Zod schema (JS converts via `toJsonSchema`) overrides it. Passing both an `output_schema` and a `StructuredPrompt` is rejected.
7. Resolves the judge: `init_chat_model`/`initChatModel` requires a `model` string when no `judge` is supplied; a `BaseChatModel` judge is wrapped with `with_structured_output`/`withStructuredOutput` (extra options via `structured_output_kwargs`/`structuredOutputOptions`); an OpenAI-style `ModelClient` judge is called through `chat.completions.create` with a `json_schema` `response_format`, wrapped in its own `traceable` run of type `llm` carrying `ls_provider`/`ls_model_name`/`ls_model_type` metadata.

When no custom schema is configured, the scorer unwraps the structured response to `(score, reasoning)` or just `score` (feeding return-shape 2 above); with a schema it returns the parsed object.

The traced run is named `"llm_as_judge"` when the feedback key is the default `"score"`, and `"llm_as_<feedback_key>_judge"` otherwise — but the two languages implement this with **opposite** conditions: Python keys off `feedback_key == "score"`, while JS keys off `feedbackKey !== "score"`, so the JS default key produces the run name `llm_as_score_judge`. Anything correlating judge runs by name across languages must account for this divergence.

## Trajectory match factory

`create_trajectory_match_evaluator` (Python) and `createTrajectoryMatchEvaluator` (JS) select one of four scorers from `trajectoryMatchMode` — `strict` (message-by-message role equality plus tool-call counts and per-call argument matching), `unordered`, `subset`, or `superset` — and raise on any other value. `toolArgsMatchMode` must be one of `exact`, `ignore`, `subset`, `superset`. The returned evaluator normalizes both trajectories through the message normalizer and delegates to the run wrapper with run name and feedback key `trajectory_<mode>_match`.

Tool-argument matching resolves a matcher per tool name via `_get_matcher_for_tool_name`:

- the base mode maps to deep equality (`exact`), always-true (`ignore`), key-subset, or key-superset matching over the parsed `arguments` dicts;
- `toolArgsMatchOverrides` can replace the matcher for a specific tool with a different mode string, a list of dotted keys (a partial matcher that compares only those nested paths), or a custom two-argument callable.

`unordered` is implemented as a *mutual superset*: `_is_trajectory_superset` runs once in each direction, and the second pass passes `swapped=True` so custom matchers still receive the model's args first and the reference's args second regardless of direction.

The legacy single-mode evaluators (`trajectory_strict_match`, `trajectory_unordered_match`, ...) remain as deprecated shims: Python emits a `DeprecationWarning` and JS a `@deprecated` JSDoc, and the old `toolCallArgsExactMatch` boolean maps onto the new `exact`/`ignore` modes.

## Exact and JSON matchers

`exact_match` requires both `outputs` and `reference_outputs` and compares canonical JSON: Python uses `json.dumps(..., sort_keys=True)`; JS recursively sorts object keys and `JSON.stringify`s both sides (converting `undefined` to `null`). JS also ships `_deepEqual`, a recursive structural-equality helper that the trajectory `exact` matcher and JSON match evaluator use instead of serialization.

`create_json_match_evaluator` is the primary multi-result consumer: it emits one feedback key per rubric entry, prefixed `json_match:<base_key>`, and attaches `source_run_id` (from the current LangSmith run tree) to each entry so results link back to the evaluator run that produced them.

## Code evaluator output normalization

Code evaluators must turn arbitrary app outputs into a code string before scoring. `_normalizeOutputsAsString` (JS) and `_normalize_final_app_outputs_as_string` (Python) accept a plain string, a dict with a `content` key, or a dict with a `messages` list (taking the last message's content), and raise otherwise. The shared `_create_base_code_evaluator` then applies the configured extraction strategy — none, markdown code blocks, or LLM tool-call extraction — before invoking the user scorer inside the run wrapper.

One language-level difference: JS depends on the `uuid` package for generated identifiers (temp-file names in the TypeScript code scorer, message and thread ids in multiturn simulation), while Python uses its standard-library `uuid` module.

## End-to-end flow

```mermaid
sequenceDiagram
    participant Caller
    participant Eval as Factory evaluator
    participant Wrap as Run wrapper
    participant Scorer
    participant Judge as Judge model
    participant LS as LangSmith

    Caller->>Eval: inputs outputs reference_outputs
    Eval->>Eval: normalize messages attachments and prompt params
    Eval->>Wrap: run_name scorer feedback_key kwargs
    alt pytest or vitest test context
        Wrap->>LS: open feedback trace on the test case
    else standalone run
        Wrap->>LS: open traceable run named run_name
    end
    Wrap->>Scorer: invoke with normalized kwargs
    opt judge-backed scorer
        Scorer->>Judge: prompt plus structured output schema
        Judge-->>Scorer: score and reasoning
    end
    Scorer-->>Wrap: bool number tuple or keyed result dict
    Wrap->>Wrap: shape results into EvaluatorResult objects
    Wrap-->>LS: stamp __ls metadata and log feedback in test context
    Wrap-->>Eval: EvaluatorResult or list of results
    Eval-->>Caller: EvaluatorResult list or raw schema dict
```

*The shared evaluator pipeline: factories normalize inputs, the run wrapper traces and shapes scorer output, and results surface either as runs or as feedback on a LangSmith test case.*

## Consumers and extension points

The contract is what lets evaluators compose with runners:

- **Multiturn simulation** invokes each configured trajectory evaluator with `outputs` set to the final conversation trajectory and `reference_outputs` passed through; list results are flattened into `evaluator_results`, and evaluator exceptions are caught and printed rather than failing the simulation. See [Multiturn Simulation](multiturn-simulation.md).
- **LangSmith experiments**: `client.evaluate` / `client.aevaluate` accept these evaluators directly, and the wrapper's test-context branch makes the same evaluators emit feedback under `pytest.mark.langsmith` / `ls.test`. The representative tests assert the exact result shape, e.g. `EvaluatorResult(key="exact_match", score=True, comment=None, metadata=None)` in `python/tests/test_exact.py` and `{key: "exact_match", score: true}` in `js/src/tests/exact.test.ts`.

To add an evaluator that behaves consistently with the built-ins, wrap your scorer in `_run_evaluator`/`_runEvaluator`, pick a stable `run_name`/`feedback_key`, and return one of the sanctioned score shapes — the procedure is described step-by-step in [Add a New Evaluator](../workflows/add-new-evaluator.md), and the same contract is documented for library users in the repository README's "Creating your own" section.
