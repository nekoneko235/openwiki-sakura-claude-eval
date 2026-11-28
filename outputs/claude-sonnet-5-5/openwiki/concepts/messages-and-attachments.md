---
type: concept
title: Message, Trajectory and Attachment Normalization
description: How OpenEvals converts LangChain messages, dicts and OpenAI-format messages into ChatCompletionMessage lists, stringifies prompt parameters, turns multimodal attachments (image, PDF, audio) into content blocks, and normalizes those blocks per provider before judging.
tags: [messages, normalization, attachments, multimodal, trajectory, llm-as-judge]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-22T07:28:42.307Z
sources:
  - id: openwiki-source-e69e675fc7dafbe8417724b8
    resource: repo://js/src/llm.ts
  - id: openwiki-source-cfa2f7be0c28c6a9c1887ce5
    resource: repo://js/src/tests/multimodal.test.ts
  - id: openwiki-source-c4e0ecc58f7caefd307f814b
    resource: repo://js/src/utils.ts
  - id: openwiki-source-35431901a7364c52540cacf6
    resource: repo://python/openevals/code/base.py
  - id: openwiki-source-7cabe090296a92425b0401ed
    resource: repo://python/openevals/llm.py
  - id: openwiki-source-5183258802b8a4ebaf5c7dc1
    resource: repo://python/openevals/simulators/multiturn.py
  - id: openwiki-source-cc7fb9f584aca139cb62c72c
    resource: repo://python/openevals/trajectory/llm.py
  - id: openwiki-source-42cc7be823ed8c266de68673
    resource: repo://python/openevals/trajectory/strict.py
  - id: openwiki-source-42e10415c40de9b6b08a8c4f
    resource: repo://python/openevals/trajectory/utils.py
  - id: openwiki-source-424ce989937a1f0807026789
    resource: repo://python/openevals/utils.py
  - id: openwiki-source-4d47d8ba03b84379acfef3d5
    resource: repo://python/tests/test_multimodal.py
generated: { by: "openwiki/0.9.0", at: "2026-11-22T07:28:42.307Z" }
---

# Message, Trajectory and Attachment Normalization

OpenEvals evaluators accept agent outputs in several shapes: LangChain `BaseMessage` objects, plain dicts, OpenAI-style `ChatCompletionMessage` dicts, or a dict wrapping a `messages` list. Internally everything is reduced to one canonical form, a list of OpenAI-format `ChatCompletionMessage` dicts, so that trajectory matchers, LLM judges and the multiturn simulator can treat input uniformly. A second, related layer turns user-supplied **attachments** into multimodal content blocks and adapts those blocks to the judge model's provider.

The helpers are private (underscore-prefixed) and exist in parallel in both language ports:

| Concern | Python | JavaScript |
| --- | --- | --- |
| Message normalization | `python/openevals/utils.py`, `python/openevals/trajectory/utils.py` | `js/src/utils.ts` |
| Prompt param stringification | `_stringify_prompt_param` in `python/openevals/llm.py` | `_stringifyPromptParam` in `js/src/llm.ts` |
| Attachments to blocks | `_attachment_to_content_block` | `_attachmentToContentBlock` |
| Provider block normalization | `_normalize_content_blocks` | `_normalizeContentBlocks`, plus inline audio conversion in `js/src/llm.ts` |

See [Evaluator Core](../architecture/evaluator-core.md) for how evaluators are wrapped and traced, and [LLM-as-Judge](../architecture/llm-as-judge.md) for the scorer that consumes these helpers.

## Message normalization

### Python

`_normalize_to_openai_messages_list` (in `python/openevals/utils.py`) accepts `None`, a single message, a list, or a dict:

- `None` becomes `[]`.
- A dict with a `"role"` key is treated as one message. A dict with a `"messages"` key is unwrapped to that list. Any other dict raises `ValueError`.
- A non-list is wrapped into a one-element list.
- Each element goes through `_convert_to_openai_message`, which delegates to LangChain's `convert_to_openai_messages`. It then copies the message `id` onto the converted dict when LangChain dropped it, whether the source was a `BaseMessage` or a dict.

### Trajectory variant

`python/openevals/trajectory/utils.py` has its own, more forgiving `_convert_to_openai_message` and a same-named list normalizer with identical dict/list handling. Before conversion, any non-`BaseMessage` input is made lenient:

- Assistant (`ai`/`assistant`) messages with `tool_calls` get an empty-string `id` on any tool call that lacks one.
- `tool` role messages with no `tool_call_id` get `""`.
- `content: None` becomes `""`.

This lets hand-written reference trajectories omit fields that LangChain's converter would otherwise reject. Trajectory evaluators (`strict`, `subset`, `superset`, `unordered`, `match`, and the trajectory LLM judge) import the normalizer from `openevals.trajectory.utils`. The general LLM judge and the multiturn simulator ([Multiturn Simulation](../workflows/multiturn-simulation.md)) import the stricter one from `openevals.utils`.

### JavaScript

`_normalizeToOpenAIMessagesList` in `js/src/utils.ts` handles an array, an object with a `messages` array, or a single object that has both `role` and `content`. Anything else throws. `_convertToOpenAIMessage` only converts `BaseMessage` instances (using a shim over `@langchain/openai`, which supports both an older `_convertMessagesToOpenAIParams` and the newer `convertMessagesToCompletionsMessageParams`), preserving `message.id`. Plain objects pass through unchanged, so the JS port does no leniency fix-ups for missing tool-call ids.

### Trajectory tool-call extraction

After normalization, trajectory code flattens tool calls with `_extract_tool_calls`. It converts OpenAI-style `{function: {name, arguments}}` entries into `{name, args}` by JSON-parsing the arguments string. Entries without a `function` key are kept as they are. `_is_trajectory_superset` then pairs each reference tool call with an unused output call of the same name whose args satisfy the matcher. Matchers come from `_get_matcher_for_tool_name`: a global mode (`exact`, `subset`, `superset`, otherwise ignore) with optional per-tool overrides. An override can be a mode string, a callable, or a list of dotted key paths that must be equal. The `swapped` flag keeps the model's args as the matcher's first argument even when the caller passes the reference trajectory as `outputs`. See [Trajectory Evaluators](../architecture/trajectory-evaluators.md) for the matching modes.

### Trajectory text for judges

`_chat_completion_messages_to_string` renders a normalized trajectory as XML-ish text for trajectory judges. Each message becomes `<role>…</role>`. Assistant tool calls are appended as `<tool_call><name>…</name><arguments>…</arguments></tool_call>`. Messages carrying a `tool_call_id` are wrapped in `<tool_result><id>…</id><content>…</content></tool_result>`. Messages are joined by blank lines. The trajectory judge builds both the output and reference strings this way (`_format_inputs` in `python/openevals/trajectory/llm.py`).

### Final-output extraction

`_normalize_final_app_outputs_as_string` (Python, used by the code evaluators in `python/openevals/code/base.py`) and `_normalizeOutputsAsString` (JS) reduce app outputs to a string. A string passes through. A dict with `content` yields that content. A dict with a non-empty `messages` list yields the last message's content (Python converts that message to OpenAI format first). Anything else raises.

## Prompt parameter stringification

Before filling a prompt template, the judge scorer stringifies `inputs`, `outputs` and `reference_outputs` via `_stringify_prompt_param` / `_stringifyPromptParam`:

- A `str` is used verbatim.
- A `BaseMessage` becomes `json.dumps` of its OpenAI form.
- A list becomes JSON with any `BaseMessage` elements converted.
- A dict with a `messages` list has its `BaseMessage` elements converted in place, then is JSON-dumped. Because the conversion mutates the input dict's `messages` value, callers' dicts are altered.
- Everything else is JSON-dumped.

Entries that are `None`/`undefined` are filtered out of the template params, so templates only see the variables the caller supplied. One difference: the JS port also stringifies every extra keyword parameter, while Python passes extra `**kwargs` to the template unchanged. A custom callable `prompt` receives the raw, unstringified `inputs`/`outputs`/`reference_outputs`.

## Attachments to content blocks

Callers pass `attachments=` (JS `attachments`) to a judge built from a string prompt. It can be a single item or a list. Each item is converted by `_attachment_to_content_block`, which expects the LangSmith multimodal trace format `{"mime_type": ..., "data": ...}`.

| Input | Resulting block |
| --- | --- |
| Plain string | `{"type": "image_url", "image_url": {"url": s}}` (treated as an image URL) |
| `image/*` | `image_url` block with `data` as the URL (data URI or HTTPS URL) |
| `application/pdf` | `{"type": "file", "file": {"filename": name or "attachment.pdf", "file_data": data}}` |
| `audio/*` | `{"type": "input_audio", "input_audio": {"data": base64, "format": fmt}}`; a leading `data:...,` prefix is stripped and `fmt` is the MIME subtype |
| Dict with a `type` key but no `mime_type`/`data` | passed through unchanged as a pre-formatted block |

Rules and failure modes:

- MIME types are lowercased and trimmed. `audio/mpeg` is aliased to `audio/mp3`, and `audio/wave` and `audio/x-wav` to `audio/wav`.
- A dict with neither `mime_type`+`data` nor `type` raises. A non-string, non-dict item raises `Unsupported attachment type`. An unsupported MIME type such as `video/mp4` raises `Unsupported attachment MIME type`, naming `image/*`, `application/pdf` and `audio/*` as the supported set.
- Support for a new media type means adding a branch in `_attachment_to_content_block`, and the same change in the other language port.

### Assembling the multimodal user message

The scorer in `_create_llm_as_judge_scorer` (and its async twin) builds one `user` message whose `content` is a list of blocks:

- If the prompt string contains `{attachments}`, the template is split at that placeholder. The text before and after is each formatted with the prompt params, and the message becomes `[text-before, *attachment blocks, text-after]`. Empty text segments are omitted.
- Without the placeholder, Python treats the whole prompt as the "before" text and appends the attachments after it. JS appends the blocks after the formatted last message's text, blanking `{attachments}` in the params first.
- Without `attachments`, content stays a plain string.
- With a `Runnable` or callable prompt, attachments are not injected, so those prompts must embed multimodal blocks themselves.
- `system` is prepended as a separate message. It is only valid with a string prompt.
- `_append_few_shot_examples` adds examples to the last `user` message. If its content is already a block list, the examples are appended as a trailing `text` block, so attachments are preserved. Otherwise they are string-concatenated.

```mermaid
flowchart TD
    A["attachments argument"] --> B["_attachment_to_content_block per item"]
    B --> C["user message: text, blocks, text"]
    C --> D["system message prepended if set"]
    D --> E["few-shot examples appended as text block"]
    E --> F{"judge type"}
    F -->|"LangChain chat model"| G["normalize content blocks"]
    F -->|"raw OpenAI client"| H["send blocks as built"]
    G --> I["with_structured_output invoke"]
    H --> J["chat.completions.create with json_schema"]
```

Caption: Path from raw attachments to the judge call, showing where provider-specific normalization applies.

## Cross-provider content block normalization

The built blocks follow the OpenAI chat shape (`image_url`, `file`, `input_audio`). How they reach the judge depends on the judge type:

- **Raw OpenAI client (`ModelClient`)**: messages are sent as built, with no LangChain normalization. The tests assert the request still contains `image_url` blocks.
- **LangChain `BaseChatModel` in Python**: each message whose `content` is a list passes through `_normalize_content_blocks`. It builds a `HumanMessage(content=blocks)` and reads `.content_blocks`, which is LangChain's provider-neutral canonical form. It keeps only dict blocks. On any exception it falls back to the original blocks. In tests an `image_url` data URI ends up as `{"type": "image", "base64": ...}`.
- **LangChain `BaseChatModel` in JS**: `js/src/llm.ts` only rewrites `input_audio` blocks into the canonical `{type: "audio", source_type: "base64", data, mime_type: "audio/<format>"}`, so both `@langchain/openai` and `@langchain/google-genai` handle them. `image_url` blocks are left alone because both providers support them natively. The exported `_normalizeContentBlocks` helper in `js/src/utils.ts` is defined with the same fall-back-on-error design but is not what the judge path calls.

The effect is that one attachment spec can be judged by OpenAI, Gemini or other LangChain-backed models without caller changes.

## Tests worth knowing

- `python/tests/test_multimodal.py` and `js/src/tests/multimodal.test.ts` cover the conversion table (images, PDF with and without `name`, audio prefix stripping and `audio/mpeg` aliasing, passthrough, and error cases). They also check message shape with a mocked judge: a single attachment yields list content, several attachments yield one block each, few-shot examples leave `[text, attachment, text]`, no attachments leaves a string, and a raw OpenAI client still receives `image_url`.
- The voice-prompt integration tests (audio quality, transcription accuracy, vocal affect) call Gemini and are currently skipped.

## Practical guidance

- Pass `attachments` in `{mime_type, data}` form with data URIs, and place `{attachments}` in the prompt to control where media lands relative to text.
- When extending message handling, change the Python utils, the Python trajectory utils and the JS utils together. They are separate copies, and behavior such as missing tool-call ids already differs between them.
- Don't rely on callers' dicts staying untouched after `_stringify_prompt_param`, because `messages` is converted in place.
