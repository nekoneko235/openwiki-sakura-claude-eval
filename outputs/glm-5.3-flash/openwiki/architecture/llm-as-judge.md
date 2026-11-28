---
type: architecture
title: LLM-as-Judge Engine
description: How openevals builds LLM judges — prompt forms, scoring schemas, judge selection between LangChain models and raw OpenAI clients, few-shot and attachment handling, and the code/trajectory judges derived from the same scorer.
tags: [llm-as-judge, evaluators, structured-output, langchain, openai, prompts]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-22T09:30:22.580Z
sources:
  - id: openwiki-source-a562e9385a331b984ef3dffd
    resource: repo://js/src/code/base.ts
  - id: openwiki-source-a9da3120364ee1f965f46db2
    resource: repo://js/src/code/llm.ts
  - id: openwiki-source-0e0490f13c99adb166de7c53
    resource: repo://js/src/index.ts
  - id: openwiki-source-e69e675fc7dafbe8417724b8
    resource: repo://js/src/llm.ts
  - id: openwiki-source-542a9a6c690d61f5c1b45a79
    resource: repo://js/src/tests/llm_structured_output_options.test.ts
  - id: openwiki-source-2aaf8f3b4ff5ad72ae79303e
    resource: repo://js/src/tests/llm.test.ts
  - id: openwiki-source-cfa2f7be0c28c6a9c1887ce5
    resource: repo://js/src/tests/multimodal.test.ts
  - id: openwiki-source-5bf8ff938ae4b41a8a529f85
    resource: repo://js/src/trajectory/llm.ts
  - id: openwiki-source-aed9989c70948190126c655f
    resource: repo://js/src/trajectory/utils.ts
  - id: openwiki-source-c4e0ecc58f7caefd307f814b
    resource: repo://js/src/utils.ts
  - id: openwiki-source-35431901a7364c52540cacf6
    resource: repo://python/openevals/code/base.py
  - id: openwiki-source-3944d20d3924cf4d6a43a4d7
    resource: repo://python/openevals/code/llm.py
  - id: openwiki-source-7cabe090296a92425b0401ed
    resource: repo://python/openevals/llm.py
  - id: openwiki-source-0079621c8b05579c4ee269d4
    resource: repo://python/openevals/prompts/__init__.py
  - id: openwiki-source-945219ae239a34f290ec5709
    resource: repo://python/openevals/prompts/quality/code_correctness.py
  - id: openwiki-source-b8c57a4e940f616d1807c790
    resource: repo://python/openevals/prompts/trajectory/accuracy.py
  - id: openwiki-source-cc7fb9f584aca139cb62c72c
    resource: repo://python/openevals/trajectory/llm.py
  - id: openwiki-source-42e10415c40de9b6b08a8c4f
    resource: repo://python/openevals/trajectory/utils.py
  - id: openwiki-source-424ce989937a1f0807026789
    resource: repo://python/openevals/utils.py
  - id: openwiki-source-61c7cb50eb06a548026b6dc4
    resource: repo://python/tests/test_llm.py
  - id: openwiki-source-4d47d8ba03b84379acfef3d5
    resource: repo://python/tests/test_multimodal.py
  - id: openwiki-source-7b8eb6ea1016859c1cd9d5dc
    resource: repo://python/tests/trajectory/test_trajectory_input_mutation.py
  - id: openwiki-source-248edaaeb58e4247a0e258a5
    resource: repo://python/tests/trajectory/test_trajectory_llm.py
generated: { by: "openwiki/0.9.0", at: "2026-11-22T09:30:22.580Z" }
---

The LLM-as-judge engine is the shared scoring core of OpenEvals. One scorer factory per language — `_create_llm_as_judge_scorer` in [python/openevals/llm.py](https://github.com/langchain-ai/openevals) and `_createLLMAsJudgeScorer` in `js/src/llm.ts` — turns a prompt plus a judge model into a callable that returns a score tuple. Public factories wrap that scorer into a traced evaluator; the code and trajectory judge families are thin compositions over it. Both language implementations mirror each other, so behavior described here applies to both unless called out.

## Public surface and layering

There are three layers:

1. **Factories** — `create_llm_as_judge` / `create_async_llm_as_judge` (Python, `openevals/llm.py`) and `createLLMAsJudge` (JS, `js/src/llm.ts`). These validate the prompt/schema combination, build a scorer, and wrap it in a LangSmith run that converts the raw score into an [EvaluatorResult](../architecture/evaluator-pipeline.md).
2. **Scorer** — `_create_llm_as_judge_scorer` / `_create_async_llm_as_judge_scorer` / `_createLLMAsJudgeScorer` produce `get_score`/`aget_score`/`getScore`, the per-call function that resolves the prompt, invokes the judge, and parses structured output. This is the function other evaluator families reuse directly.
3. **Derived judges** — `create_code_llm_as_judge` (Python `openevals/code/llm.py`, JS `js/src/code/llm.ts`) and `create_trajectory_llm_as_judge` (`openevals/trajectory/llm.py`, `js/src/trajectory/llm.ts`), plus the JSON-match rubric scorer, which call the scorer internally.

Python exports only the sync/async judge factories from the package root (`openevals/__init__.py`); the code and trajectory variants are imported from their submodules. JS exports `createLLMAsJudge` and the code variant from `src/index.ts`, and the trajectory variant through the trajectory barrel.

## Prompt forms

The scorer accepts a `prompt` in exactly one of three shapes. Prompt variables are stringified before formatting: strings pass through unchanged, `BaseMessage` objects are converted to OpenAI message dicts and JSON-encoded, dicts (including `{messages: [...]}` containers whose `BaseMessage` members are converted) and lists are JSON-encoded, so a string template always receives string values even when callers pass message objects. Under the default schema the template parameters are `inputs`, `outputs`, and `reference_outputs`, plus any extra keyword arguments the caller passes to the evaluator (each extra var is stringified the same way; `None`/`undefined` values are filtered out).

### 1. String template (f-string)

A plain string is treated as an f-string template and rendered into a single `user` message via `prompt.format(**filtered_prompt_params)` (Python) or a `ChatPromptTemplate.fromTemplate` invoke (JS). This is the only form that accepts a `system` argument and the only form that supports the `{attachments}` placeholder (below). Any template variable can be used, including `{inputs}`, `{outputs}`, `{reference_outputs}`, or custom kwargs like a rubric.

### 2. LangChain prompt / StructuredPrompt

Any LangChain `Runnable` prompt (including mustache-format `ChatPromptTemplate`s and Hub prompts) is invoked with the filtered prompt params, and its result messages are normalized to OpenAI messages. If the runnable is a `StructuredPrompt`, its own output schema replaces the schema for this call — the scorer assigns `prompt.schema_` (Python) / `prompt.schema` (JS) into its schema variable. Combining such a prompt with an explicit `output_schema`/`outputSchema` parameter raises an error in both factory functions: `You may not provide both an 'output_schema' parameter and a LangChain prompt with output schema.`

### 3. Callable returning messages

A function is called with raw (non-stringified) `inputs`, `outputs`, `reference_outputs` — note the JS scorer passes `reference_outputs` under the snake_case key to match Python-style custom prompts — plus extra kwargs, and must return a list of chat messages. This is the escape hatch for fully custom message assembly (tool-call rendering, multi-turn context).

Passing `system` with a non-string prompt raises in both languages: `` `system` is only supported when `prompt` is a string template ``. When valid, the system message is prepended to the resolved message list before few-shot examples are appended.

## Attachments and multimodal blocks

Evaluators accept an `attachments` kwarg (single item or list). Attachments are either plain image-URL strings or `{mime_type, data}` dicts in the LangSmith multimodal-trace format; `_attachment_to_content_block` (Python `openevals/utils.py`) / `_attachmentToContentBlock` (JS `js/src/utils.ts`) normalizes MIME aliases (`audio/mpeg` → `audio/mp3`, `audio/wave`/`audio/x-wav` → `audio/wav`) and converts to provider content blocks: `image/*` → `{type: image_url, image_url: {url}}`, `application/pdf` → a `file` block (filename defaults to `attachment.pdf`), `audio/*` → an OpenAI-style `input_audio` block with any `data:` URI prefix stripped. Unsupported MIME types and non-string/non-dict attachments raise. Pre-formatted content blocks (dicts with a `type` key) pass through untouched.

For **string prompts** with attachments present, the prompt is split on the literal `{attachments}` placeholder: Python partitions the template and formats the before/after halves; JS only takes this path when the placeholder is present, otherwise it renders the whole template (with `attachments` injected as an empty string so the template still validates) and appends the attachment blocks to the final message. Either way the message becomes a content-block list: `[before-text, attachment blocks…, after-text]`, omitting empty text halves.

For **non-string prompts**, attachments must be handled by the caller's prompt function or template — the scorer does not inject them.

### Content-block normalization per judge path

How the content blocks reach the model depends on which judge branch runs:

- **Python + BaseChatModel**: every message with list content is normalized through LangChain's canonical block form (`HumanMessage(...).content_blocks` via `_normalize_content_blocks`), so an `image_url` block is sent to the model in LangChain canonical shape (tests observe `{type: image, base64, ...}`).
- **JS + BaseChatModel**: only `input_audio` blocks are converted, into LangChain canonical audio form `{type: "audio", source_type: "base64", data, mime_type: "audio/<format>"}` so `@langchain/openai` and `@langchain/google-genai` both dispatch via `fromStandardAudioBlock`; `image_url` blocks are left as-is because both JS providers handle them natively.
- **Raw OpenAI client (both languages)**: no normalization at all — attachments are sent as raw OpenAI-format blocks (`image_url` etc.), which is what the OpenAI Chat Completions API expects.

## Few-shot examples

`few_shot_examples` (list of `{inputs, outputs, score, reasoning?}`) are appended to the **last `user` message** of the resolved message list:

- The scorer scans the message list in reverse for `role == "user"`. If none exists it raises: `Appending few-shot examples requires a user message in the provided prompt`.
- Examples are serialized as joined `<example>` blocks containing `<input>`, `<output>`, and optional `<reasoning>` and `<score>` tags.
- If the last user message's content is already a content-block list (e.g. it has attachments), the examples are appended as one extra `{type: "text", text}` block; otherwise they are concatenated to the string content after two newlines.

One serialization difference between languages: JS JSON-stringifies the `inputs`/`outputs` values (so a string renders as `<input>"a"</input>` and a boolean score as `<score>true</score>`), while Python interpolates values directly (`<input>a</input>`, `<score>True</score>`). Few-shot text is therefore not byte-identical across languages, which matters only if you diff prompts.

## Scoring schemas

### Default schema

When no custom schema is given, `construct_default_output_json_schema` builds the structured-output schema from three knobs:

| Knob | Effect on `score` |
| --- | --- |
| default | `boolean` — "A score that is true if criteria in the prompt are met, and false otherwise…" |
| `continuous=True` | `number` — described as a 0.0–1.0 degree-of-criteria-met value |
| `choices=[...]` | `number` constrained to `enum: choices` |

The schema is an object with `additionalProperties: false`. With `use_reasoning=True` (the default) it also requires a `reasoning` string whose description instructs the model to end with the exact sentence `Thus, the score should be: SCORE_YOU_ASSIGN` — this primes chain-of-thought before the score and is what lands in the result's `comment`. The schema sent to the judge is wrapped as `{title: "score", description, ...}` in the LangChain path.

### Custom output schemas

`output_schema`/`outputSchema` replaces the default schema entirely and changes the return contract: the evaluator returns the **full parsed object** instead of a `(score, reasoning)` tuple, and the factory wrapper passes the raw model output through instead of building an `EvaluatorResult`.

- **Python**: accepts a plain dict (JSON Schema), a Pydantic model, or a TypedDict — passed directly to `with_structured_output`, which handles conversion.
- **JS**: accepts a plain JSON-schema record or a Zod object; Zod schemas are converted via `toJsonSchema` from `@langchain/core/utils/json_schema` before use.

When the judge is a raw OpenAI client, a custom schema **must** be a plain dict (JSON Schema or OpenAI structured-output format) — Python raises `schema must be JSON schema or OpenAI structured output format…` for other types, and JS errors when the wrapped schema has no `schema` object.

## Judge selection and the two execution paths

The scorer accepts either a `judge` instance or a `model` string. If `judge` is omitted, `model` must be set and is used to instantiate a LangChain chat model (`init_chat_model` / `initChatModel`); if neither is provided, the call raises. The `judge` argument accepts either a LangChain `BaseChatModel` or a duck-typed OpenAI client (anything with `chat.completions.create` — the `ModelClient` protocol in Python, the `ModelClient` interface in JS). The two paths diverge in API, schema handling, and tracing.

### Path A: LangChain `BaseChatModel`

```python
judge_with_structured_output = judge.with_structured_output(_schema, **structured_output_kwargs)
response = judge_with_structured_output.invoke(normalized_messages)
```

- The default schema is wrapped as `{title: "score", description, ...}`; a custom schema is forwarded as-is (pydantic/TypedDict/Zod are fine here).
- `structured_output_kwargs` (Python) / `structuredOutputOptions` (JS) are forwarded verbatim to `with_structured_output`/`withStructuredOutput` — e.g. `{"method": "json_schema"}` / `{method: "jsonSchema"}` to force provider-native structured output. Mock-model tests in both languages pin that these options reach `with_structured_output` unchanged.
- **JS only**: because LangChain does not enforce a schema-level `strict: true` flag unless the option is also passed, the scorer auto-adds `{strict: true}` when the effective schema declares `strict: true` (e.g. a Hub structured prompt) — unless the caller supplied explicit `structuredOutputOptions`, which take precedence. There is no Python equivalent.
- Under the default schema the parsed dict is unpacked to `(response["score"], response["reasoning"])` (or just the score when `use_reasoning=False`); a custom schema returns the full object.

### Path B: raw OpenAI client

```python
response = judge.chat.completions.create(
    messages=messages,
    model=model,                      # "openai:" prefix stripped
    response_format={"type": "json_schema", "json_schema": openai_json_schema},
)
parsed = json.loads(response.choices[0].message.content)
```

- A `model` string is required (the client cannot infer it); the `openai:` prefix is stripped before the API call.
- The schema is wrapped as `{name: "score", strict: true, schema: ...}` when it has no `name` (OpenAI structured-output envelope), and `additionalProperties: false` is forced into the inner schema when absent — OpenAI's strict mode requires it.
- The invocation is wrapped in `@traceable(run_type="llm", metadata={ls_provider: "openai", ls_model_name, ls_model_type: "chat"})` (Python decorator; JS `traceable(...)` with `name: "OpenAI Chat Completion"`), so raw-client judges still appear in LangSmith as LLM runs. LangChain-model judges are traced natively by the LangChain integration.
- Parsing uses `json.loads` / `JSON.parse` on `response.choices[0].message.content`, then the same tuple/object unpacking as Path A.

Any other judge type raises: `` `judge` must be a ModelClient or BaseChatModel `` (Python) / falls to the OpenAI branch in JS, which fails on the missing `chat.completions` surface.

## getScore control flow

```mermaid
flowchart TD
    A["getScore called with inputs, outputs, reference_outputs, kwargs"] --> B["Pop attachments kwarg"]
    B --> C{"Prompt form"}
    C -- "string" --> D["Stringify params, format template"]
    C -- "Runnable or StructuredPrompt" --> E["Invoke with filtered params, normalize messages"]
    C -- "function" --> F["Call with raw inputs, outputs, reference_outputs"]
    D --> G{"attachments present"}
    G -- "yes" --> H["Split on attachments placeholder, build content blocks"]
    G -- "no" --> I["Single user message"]
    E --> J["StructuredPrompt inherits schema"]
    F --> J
    H --> K{"system given"}
    I --> K
    J --> K
    K -- "yes" --> L["Prepend system message"]
    K -- "no" --> M{"few_shot_examples given"}
    L --> M
    M -- "yes" --> N["Append example blocks to last user message, error if none"]
    M -- "no" --> O["Build default schema from continuous, choices, use_reasoning"]
    N --> O
    O --> P{"Judge type"}
    P -- "BaseChatModel" --> Q["with_structured_output with schema and options"]
    P -- "OpenAI client" --> R["chat.completions.create with response_format json_schema"]
    Q --> S["Parse structured response"]
    R --> S
    S --> T{"Custom schema"}
    T -- "no" --> U["Return score and reasoning tuple"]
    T -- "yes" --> V["Return full parsed object"]
```

*The per-call path of the LLM-as-judge scorer: prompt resolution, message assembly, schema selection, judge dispatch, and result unpacking.*

The returned tuple convention is `(score, reasoning)`; a custom schema or `StructuredPrompt` changes the return to the whole structured object.

## From scorer to evaluator

The public factories wrap the scorer in `_run_evaluator_untyped` / `_runEvaluatorUntyped` (see [Evaluator Pipeline](../architecture/evaluator-pipeline.md)). For the judge engine specifically:

- The run is named `llm_as_judge` when `feedback_key == "score"` (the default), otherwise `llm_as_<feedback_key>_judge`.
- The scorer's tuple is converted to `EvaluatorResult {key: feedback_key, score, comment: reasoning, metadata}`; inside a pytest/vitest LangSmith test context the factory additionally logs feedback.
- When a custom `output_schema` or a `StructuredPrompt` is in play, `return_raw_outputs=True` skips result conversion so the caller gets the raw model object; the Python wrapper also collapses a list result to its first element.
- JS quirk: the run-name ternary is inverted relative to Python — `feedbackKey !== "score"` maps to `llm_as_judge`, and the default key produces `llm_as_score_judge`. Rely on the `key` field of the result, not the run name, when matching feedback.

## Derived judges

### Code judge — extraction first

`create_code_llm_as_judge` / `create_async_code_llm_as_judge` (Python) and `createCodeLLMAsJudge` (JS) build an LLM judge scorer with the same parameters as the base factory (no custom schema), defaulting `feedback_key` to `code_correctness`, and hand it to the shared code-evaluator base (`_create_base_code_evaluator` / `_createBaseCodeEvaluator`) under the run name `code_llm_as_judge`. That base normalizes `outputs` to a string and optionally extracts code before scoring:

- `code_extraction_strategy="none"` (default): score the raw output text.
- `"markdown_code_blocks"`: pull code from fenced blocks, excluding bash/shell/zsh/fish/console/terminal/json; no blocks → fail with `(False, None, {"code_extraction_failed": True})`.
- `"llm"`: force the model to call `ExtractCode`/`NoCode` tools; `NoCode` → the same tagged failure. Requires `model` or `client`.
- A custom `code_extractor` function overrides any strategy (mutually exclusive with one).

The intended pairing is the prebuilt `CODE_CORRECTNESS_PROMPT` / `CODE_CORRECTNESS_PROMPT_WITH_REFERENCE_OUTPUTS` constants, whose rubrics penalize non-code text and bugs — which is why extraction runs before judging. Extraction mechanics are covered on [Code Evaluators](../architecture/code-evaluators.md).

### Trajectory judge — stringified trajectories

`create_trajectory_llm_as_judge` / `create_async_trajectory_llm_as_judge` (Python) and `createTrajectoryLLMAsJudge` (JS) default `prompt` to `TRAJECTORY_ACCURACY_PROMPT_WITH_REFERENCE` and `feedback_key` to `trajectory_accuracy`, and support `system` passthrough. Their wrapper does not hand raw message lists to the scorer: it normalizes `outputs`/`reference_outputs` through the trajectory-specific message normalization (which tolerates loose dicts and backfills tool-call ids) and renders each trajectory with `_chat_completion_messages_to_string` — each message becomes `<role>…</role>`, assistant tool calls become `&#8203;` blocks with `<name>`/`<arguments>`, and tool results become `<tool_result>` blocks. The stringified trajectories are then passed as `outputs`/`reference_outputs` into the ordinary string-template judge path, which is why the trajectory prompts contain `{outputs}` and `{reference_trajectory}` text slots. Passing `inputs` is optional; the reference-free prompt variant infers the goal from the trajectory itself.

### JSON-match rubric scorer

The JSON match evaluator reuses `_create_llm_as_judge_scorer` internally to score rubric keys with a system+user prompt pair and a per-key schema. See [JSON Match Evaluator](../concepts/json-match-evaluator.md).

## Prebuilt prompt constants

The prompts package (`openevals/prompts/`, `js/src/prompts/`) ships judge-ready prompt constants across domains — `CORRECTNESS_PROMPT`, `CONCISENESS_PROMPT`, `HALLUCINATION_PROMPT`, the `RAG_*` family, `TOXICITY_PROMPT`, security prompts, `TRAJECTORY_ACCURACY_PROMPT(_WITH_REFERENCE)`, `CODE_CORRECTNESS_PROMPT(_WITH_REFERENCE_OUTPUTS)`, plus conversation, image, and voice families. They are plain string templates referencing the standard template variables and are passed as the `prompt` argument. The full registry is described on [Prebuilt Prompts](../concepts/prebuilt-prompts.md).

## Testing surface

The engine is covered by three kinds of tests, useful as behavior pins when refactoring:

- **End-to-end judge tests** (`python/tests/test_llm.py`, `test_llm_async.py`; `js/src/tests/llm.test.ts`): exercise Hub prompts, StructuredPrompts, string templates, both judge types, few-shot examples, custom schemas (dict/pydantic/TypedDict in Python; JSON Schema and Zod in JS), and structured-output kwargs forwarding via a recording fake chat model.
- **Multimodal tests** (`python/tests/test_multimodal.py`; `js/src/tests/multimodal.test.ts`): unit-test `_attachment_to_content_block` conversions and error cases, and use mocked judges to assert the exact message structure — placeholder splitting, attachment block ordering (`text, image, text` when few-shot follows attachments), plain-string content without attachments, and the raw-client path sending unnormalized `image_url` blocks.
- **Derived-judge tests** (`python/tests/trajectory/test_trajectory_llm.py`; `js/src/trajectory/tests/trajectory_llm.test.ts`, `js/src/code/tests/llm.test.ts`, `python/tests/code/`): pin the trajectory stringification and system passthrough (via monkeypatched scorer factories) and the code extraction strategies.
