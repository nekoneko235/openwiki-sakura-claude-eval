---
type: architecture
title: LLM-as-Judge Engine
description: How create_llm_as_judge / createLLMAsJudge (and the async Python variant) turn a prompt, few-shot examples, attachments and a default or custom schema into a judge call, choose between a LangChain chat model and a raw OpenAI client, and return a score. Shared by prompt-library, trajectory, JSON match and code evaluators.
tags: [llm-as-judge, evaluator, structured-output, prompts, few-shot, openai, langchain, python, typescript]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-22T07:28:42.307Z
sources:
  - id: openwiki-source-a9da3120364ee1f965f46db2
    resource: repo://js/src/code/llm.ts
  - id: openwiki-source-60325918b9045838d8f3fef0
    resource: repo://js/src/json/match.ts
  - id: openwiki-source-e69e675fc7dafbe8417724b8
    resource: repo://js/src/llm.ts
  - id: openwiki-source-542a9a6c690d61f5c1b45a79
    resource: repo://js/src/tests/llm_structured_output_options.test.ts
  - id: openwiki-source-5bf8ff938ae4b41a8a529f85
    resource: repo://js/src/trajectory/llm.ts
  - id: openwiki-source-3944d20d3924cf4d6a43a4d7
    resource: repo://python/openevals/code/llm.py
  - id: openwiki-source-0706541521e88069af0ceb62
    resource: repo://python/openevals/json/match.py
  - id: openwiki-source-7cabe090296a92425b0401ed
    resource: repo://python/openevals/llm.py
  - id: openwiki-source-cc7fb9f584aca139cb62c72c
    resource: repo://python/openevals/trajectory/llm.py
  - id: openwiki-source-424ce989937a1f0807026789
    resource: repo://python/openevals/utils.py
  - id: openwiki-source-61c7cb50eb06a548026b6dc4
    resource: repo://python/tests/test_llm.py
generated: { by: "openwiki/0.9.0", at: "2026-11-22T07:28:42.307Z" }
---

# LLM-as-Judge Engine

The LLM-as-judge engine is the shared core that every model-graded evaluator in openevals sits on. It lives in `python/openevals/llm.py` and `js/src/llm.ts`, and the two implementations deliberately mirror each other. The public factories are:

- Python: `create_llm_as_judge` (sync) and `create_async_llm_as_judge` (async).
- TypeScript: `createLLMAsJudge` (always async).

Each factory wraps a lower-level **scorer** (`_create_llm_as_judge_scorer`, `_create_async_llm_as_judge_scorer`, `_createLLMAsJudgeScorer`). The scorer builds the prompt, calls the judge model and parses the reply. The factory then runs it through the common evaluator runner (see [Evaluator Core](evaluator-core.md)), which adds tracing, builds the `EvaluatorResult` and logs LangSmith feedback.

Other evaluators reuse the scorer directly instead of the public factory:

| Consumer | How it reuses the scorer |
| --- | --- |
| Prompt library evaluators ([Prompt Library](../concepts/prompt-library.md)) | Pass a prebuilt prompt string to `create_llm_as_judge` / `createLLMAsJudge`. |
| Trajectory LLM judge ([Trajectory Evaluators](trajectory-evaluators.md)) | Calls `_create_llm_as_judge_scorer` / `_createLLMAsJudgeScorer`. It formats the message lists to strings first, then runs the scorer with its own `feedback_key`. |
| JSON match with LLM-scored keys ([Structured Data and String Evaluators](structured-data-and-string-evaluators.md)) | Builds a per-call scorer with `SYSTEM_PROMPT`, `USER_PROMPT` and a custom `schema` for the keys that need a model. |
| Code LLM judge ([Code Evaluators](code-evaluators.md)) | Builds a scorer, then wraps it in a code-extraction base evaluator. |

## Entry points and parameters

The factory arguments (Python names; TypeScript uses camelCase) are:

- `prompt`: a string template, a LangChain `Runnable` prompt (including `StructuredPrompt`) or a callable that returns chat messages.
- `feedback_key`: defaults to `"score"`.
- `judge`: a LangChain `BaseChatModel` or an OpenAI-style client (`ModelClient`).
- `model`: a string identifier.
- `system`: an optional system message.
- `continuous`, `choices`, `use_reasoning`: control the default score schema.
- `few_shot_examples`.
- `output_schema` / `outputSchema`: a custom output schema.
- `structured_output_kwargs` / `structuredOutputOptions`: forwarded to the chat model's structured-output call.

Python's `output_schema` accepts a JSON schema dict, a Pydantic model or a TypedDict. TypeScript accepts a JSON schema or a Zod object, and converts Zod to JSON schema with `toJsonSchema` up front.

## Control flow

```mermaid
flowchart TD
    A["evaluator called with inputs, outputs, reference_outputs, kwargs"] --> B{"system set and prompt not a string?"}
    B -- yes --> X1["raise: system only supported with string prompt"]
    B -- no --> C["stringify inputs, outputs, reference_outputs"]
    C --> D{"prompt type"}
    D -- "string" --> D1["format template, splice attachments"]
    D -- "Runnable" --> D2["invoke prompt, normalize messages, adopt StructuredPrompt schema"]
    D -- "callable" --> D3["call prompt to get messages"]
    D1 --> E["prepend system message if set"]
    D2 --> E
    D3 --> E
    E --> F["append few-shot examples to last user message"]
    F --> G["build default JSON schema"]
    G --> H{"judge is None?"}
    H -- yes --> H1{"model given?"}
    H1 -- no --> X2["raise: model string required"]
    H1 -- yes --> H2["init_chat_model and cache judge"]
    H -- no --> I
    H2 --> I{"judge kind"}
    I -- "BaseChatModel" --> J["with_structured_output on custom or default schema, invoke"]
    I -- "OpenAI client" --> K["require model, response_format json_schema, chat.completions.create"]
    J --> L{"custom schema?"}
    K --> L
    L -- no --> M["return score, reasoning tuple or score"]
    L -- yes --> N["return raw parsed object"]
```

Flow of one judge call, from prompt construction to the returned result.

### 1. Validation

The factory raises immediately if `output_schema` is provided together with a `StructuredPrompt`. A structured prompt already carries its own schema, so the two are mutually exclusive. TypeScript detects this with `_isStructuredPrompt` (a runnable with a non-null `schema`).

At call time, the scorer raises if `system` is set and `prompt` is not a string. `system` is only meaningful for string templates, because Runnable and callable prompts already own their messages.

### 2. Prompt parameters

`inputs`, `outputs` and `reference_outputs` are stringified by `_stringify_prompt_param` / `_stringifyPromptParam`:

- Strings pass through unchanged.
- LangChain messages become OpenAI-format JSON.
- Dicts and lists become JSON. A `messages` list inside a dict has its `BaseMessage` entries converted first.

Parameters that are `None` are dropped, so a template cannot reference a value that was not supplied. Extra kwargs are passed through as extra template variables. This is how callers inject values such as `rubric`. TypeScript additionally stringifies the extra values; Python passes them through unchanged.

### 3. Building messages by prompt type

- **String template.** Python uses `str.format`. TypeScript uses `ChatPromptTemplate.fromTemplate`, which yields a single user message.
- **Runnable.** The prompt is invoked with the parameters and its messages are normalized to OpenAI format. If it is a `StructuredPrompt`, its `schema_` / `schema` replaces the scorer's schema. This assignment mutates the closed-over variable, so it persists across later calls on the same evaluator.
- **Callable.** It receives `inputs`, `outputs`, `reference_outputs` and the extra kwargs and returns a list of messages. TypeScript allows it to be async. Callables receive the raw, unstringified values.

Mustache-format `ChatPromptTemplate`s work through the Runnable path (see `test_llm_as_judge_mustache_prompt` in `python/tests/test_llm.py`).

### 4. Attachments

`attachments` is popped from the kwargs and only applies to string prompts. See [Messages and Attachments](../concepts/messages-and-attachments.md) for the attachment formats.

- If the template contains `{attachments}`, the template is split at that placeholder. The text before and after is rendered, and the attachment content blocks go in between. The result is one user message with a list of content blocks.
- If the placeholder is absent, the attachment blocks are appended after the rendered text (Python reaches this through the same split with an empty tail; TypeScript appends them to the last message explicitly).
- Each attachment goes through `_attachment_to_content_block` / `_attachmentToContentBlock`. This maps image MIME types to `image_url`, PDFs to `file` and audio to `input_audio`, and rejects unsupported types.
- Runnable and callable prompts do not receive attachments at all.

### 5. System message and few-shot examples

When `system` is set, it is prepended as a `system` message. Few-shot examples are then appended to the **last user message**. Each example is rendered as an `<example><input>…</input><output>…</output>` block, with optional `<reasoning>` and `<score>` tags. If the target message content is already a list of blocks, as with attachments, the examples go in as one extra text block. Otherwise they are appended after a blank line. If the prompt has no user message, the call raises `"Appending few-shot examples requires a user message in the provided prompt"`.

### 6. Default output schema

`_construct_default_output_json_schema` / `constructDefaultOutputJsonSchema` builds an object schema with `additionalProperties: false` and a `score` property whose type depends on the flags (checked in this order):

1. `choices` set: `number` with an `enum` of the allowed values.
2. `continuous`: `number`, described as 0.0 to 1.0.
3. Otherwise: `boolean`.

When `use_reasoning` is true (the default), a required `reasoning` string is added before `score`. Its description tells the model to end with "Thus, the score should be: SCORE_YOU_ASSIGN." The function also returns the score description, which becomes the `description` of the schema titled `"score"` on the LangChain path.

### 7. Choosing and caching the judge

The judge is resolved lazily on the first call:

- If `judge` is unset, `model` is required. The scorer then calls `init_chat_model` / `initChatModel` and stores the result in the closed-over `judge` variable (`nonlocal judge` in Python). **Every later call on the same evaluator reuses that instance.**
- In Python, `model` is also `nonlocal`. On the OpenAI-client path the `openai:` prefix is stripped from it permanently.
- A missing `model` raises a `ValueError` / `Error` asking for a model string such as `openai:...`.

Dispatch then depends on the judge type.

**LangChain `BaseChatModel` path:**
- The engine calls `with_structured_output` / `withStructuredOutput` with the custom schema if present, or the default schema titled `"score"`.
- `structured_output_kwargs` / `structuredOutputOptions` are forwarded as-is. For example, `{"method": "json_schema"}` in Python or `{ method: "jsonSchema" }` in TypeScript selects provider-native structured output. When nothing is passed, Python forwards no extra kwargs and TypeScript passes `undefined`; both are covered by unit tests with recording fake models.
- In TypeScript, if the caller supplies no options and the schema declares `strict: true`, `{ strict: true }` is passed automatically. Without it a model may echo the schema back instead of answering, as can happen with schemas pulled from a structured hub prompt. Caller options take precedence, and `strict: false` or no flag forwards nothing.
- Content-block lists are normalized for cross-provider compatibility. Python uses `_normalize_content_blocks`, which goes through LangChain's canonical content blocks. TypeScript rewrites `input_audio` blocks into LangChain's canonical `{type: "audio", source_type: "base64", ...}` form.
- The model is then invoked: `invoke`, or `ainvoke` in the async Python scorer.

**Raw OpenAI client path:**
- A `model` string is **required**, because a client carries no default model. A missing `model` raises an error.
- The `openai:` prefix is stripped.
- The schema (custom or default) is wrapped as `{name: "score", strict: true, schema: ...}` unless it already has a `name`, so the caller may pass either a bare JSON schema or OpenAI's structured-output format.
- `additionalProperties: false` is added to the inner schema if missing.
- A custom schema must be a dict on this path. In Python, a Pydantic or TypedDict type raises. The TypeScript equivalent checks the shape of the wrapped schema.
- The request is `chat.completions.create` with `response_format={"type": "json_schema", ...}`, wrapped in a `traceable` run of type `llm` with `ls_provider: openai` metadata. The reply content is parsed with `json.loads` / `JSON.parse`.
- The Python engine raises `"judge must be a ModelClient or BaseChatModel"` for anything else. The TypeScript engine treats anything that is not a `BaseChatModel` as an OpenAI client.

### 8. Return value

- With the default schema, the scorer returns `(score, reasoning)` when reasoning is on and a bare `score` otherwise. The runner turns this into an `EvaluatorResult` with `key=feedback_key`, `score`, and `comment=reasoning`.
- With a custom schema (`output_schema` or a `StructuredPrompt`), the **raw parsed object is returned** and the runner is invoked with `return_raw_outputs` set. No `EvaluatorResult` is built and no feedback is logged from it. On the LangChain path in Python, a Pydantic schema gives back a model instance, as `test_llm_as_judge_custom_output_schema_pydantic` asserts. A TypedDict or JSON schema gives back a dict. On the OpenAI-client path it is always the parsed dict.
- Without a custom schema, Python's wrapper unwraps a one-element result list into a single `EvaluatorResult`.

## State and lifecycle

The scorer is a closure. Per-evaluator state is the resolved `judge`, the `model` string (Python) and the `schema`, which can be overwritten by a `StructuredPrompt`. These survive across calls, so the model is initialized once. As a consequence:

- Changing the global environment after the first call does not re-create the judge.
- Sharing one evaluator between threads or tasks relies on those closure variables being set idempotently.
- Reusing the scorer from other evaluators (JSON match builds a new scorer per evaluation call) re-initializes the model each time when only a `model` string is passed. Passing an explicit `judge` avoids that.

## Failure modes

| Condition | Result |
| --- | --- |
| `output_schema` plus a `StructuredPrompt` | Raised at factory time. |
| `system` with a non-string prompt | Raised on each call. |
| Few-shot examples with no user message | Raised on each call. |
| No `judge` and no `model` | Raised on each call. |
| OpenAI client without `model` | Raised on each call. |
| Non-dict custom schema with a raw OpenAI client (Python) | Raised on each call. |
| Unsupported attachment type or MIME | Raised while building content blocks. |

## Tests worth knowing

- `python/tests/test_llm.py` covers the OpenAI-client and LangChain paths, string, hub, structured and mustache prompts, few-shot examples, and TypedDict, Pydantic and raw OpenAI JSON-schema output. A recording fake `BaseChatModel` verifies how `structured_output_kwargs` is forwarded.
- `js/src/tests/llm_structured_output_options.test.ts` uses a recording chat model to verify option forwarding and the `strict: true` pass-through rules (including that caller options win).
- `js/src/tests/multimodal.test.ts` exercises message construction with attachments against a mocked judge.

## Extension points and cross-implementation notes

- To add a model-graded evaluator, build a prompt and either call `create_llm_as_judge`, or call the private scorer and wrap it with the evaluator runner, as the trajectory, JSON match and code evaluators do.
- Provider selection and model strings are covered in [Model Providers](../integrations/model-providers.md).
- Python provides a separate async scorer that duplicates the sync logic but uses `ainvoke` and an async `traceable` call. Keep the two in sync when editing.
- The TypeScript runner name logic is inverted relative to Python. The TypeScript wrapper names the traced run `llm_as_judge` when `feedbackKey` is not `"score"`, and `llm_as_score_judge` otherwise. Python uses `llm_as_judge` for the default key and `llm_as_{feedback_key}_judge` otherwise. This affects trace names only.
