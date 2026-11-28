---
type: architecture
title: "LLM-as-Judge Internals: Prompt Forms, Schemas, and Judge Backends"
description: How createLLMAsJudge / create_llm_as_judge resolve the three prompt forms, stringify evaluator inputs, inject system and few-shot content, map attachments to multimodal content blocks, derive the default score schema, and dispatch to LangChain chat models versus raw OpenAI clients.
tags: [llm-as-judge, prompts, structured-output, multimodal, evaluators, parity]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-22T06:35:55.214Z
sources:
  - id: openwiki-source-a9da3120364ee1f965f46db2
    resource: repo://js/src/code/llm.ts
  - id: openwiki-source-60325918b9045838d8f3fef0
    resource: repo://js/src/json/match.ts
  - id: openwiki-source-e69e675fc7dafbe8417724b8
    resource: repo://js/src/llm.ts
  - id: openwiki-source-542a9a6c690d61f5c1b45a79
    resource: repo://js/src/tests/llm_structured_output_options.test.ts
  - id: openwiki-source-cfa2f7be0c28c6a9c1887ce5
    resource: repo://js/src/tests/multimodal.test.ts
  - id: openwiki-source-5bf8ff938ae4b41a8a529f85
    resource: repo://js/src/trajectory/llm.ts
  - id: openwiki-source-c4e0ecc58f7caefd307f814b
    resource: repo://js/src/utils.ts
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
  - id: openwiki-source-4d47d8ba03b84379acfef3d5
    resource: repo://python/tests/test_multimodal.py
generated: { by: "openwiki/0.9.0", at: "2026-11-22T06:35:55.214Z" }
---

# LLM-as-Judge Internals

`createLLMAsJudge` (TypeScript, [js/src/llm.ts](../../js/src/llm.ts)) and `create_llm_as_judge` (Python, [python/openevals/llm.py](../../python/openevals/llm.py)) are the factories behind nearly every LLM-backed evaluator in the repo. They are also the mechanism most other evaluators are built on, so understanding their contract explains why scores, comments, and raw schema objects come back in different shapes.

The page covers the mechanics only. For the prompt text itself see [Prompt Library](prompt-library.md); for how results become LangSmith feedback see [Evaluator Runtime](evaluator-runtime.md); for provider-specific model behavior see [Model Providers](../integrations/model-providers.md).

## Two layers: factory and scorer

Each factory is a thin public shell around an internal scorer factory:

| Layer | TypeScript | Python |
| --- | --- | --- |
| Public factory | `createLLMAsJudge` | `create_llm_as_judge` / `create_async_llm_as_judge` |
| Internal scorer factory | `_createLLMAsJudgeScorer` | `_create_llm_as_judge_scorer` / `_create_async_llm_as_judge_scorer` |
| Result wrapper | `_runEvaluatorUntyped` | `_run_evaluator_untyped` / `_arun_evaluator_untyped` |

The public factory does three things and nothing else: it rejects `outputSchema` combined with a structured prompt, builds the scorer once (capturing `prompt`, `judge`, `model`, `system`, `continuous`, `choices`, `useReasoning`, `fewShotExamples`, and the resolved schema), and returns a function that hands the scorer to the evaluator runtime together with the feedback key and the evaluator name ([js/src/llm.ts](../../js/src/llm.ts#L628-L666), [python/openevals/llm.py](../../python/openevals/llm.py#L622-L666)).

Because the scorer is exported internally (as `_createLLMAsJudgeScorer` / `_create_llm_as_judge_scorer`), sibling evaluators reuse it directly instead of re-implementing prompting and schema handling: code judges ([js/src/code/llm.ts](../../js/src/code/llm.ts#L33-L44), [python/openevals/code/llm.py](../../python/openevals/code/llm.py#L76-L86)), trajectory judges ([js/src/trajectory/llm.ts](../../js/src/trajectory/llm.ts#L78-L87), [python/openevals/trajectory/llm.py](../../python/openevals/trajectory/llm.py#L100-L111)), and the JSON-match rubric path ([js/src/json/match.ts](../../js/src/json/match.ts#L605-L620), [python/openevals/json/match.py](../../python/openevals/json/match.py#L536-L556)). Those callers pass a custom `schema` so the judge returns a keyed object rather than `[score, reasoning]`.

## Message construction pipeline

Every invocation walks the same pipeline: guard the `system` invariant, stringify inputs, resolve the prompt into a message list, prepend the system message, append few-shot examples, and only then decide the schema and judge backend.

```mermaid
flowchart TD
    Call["evaluator call with inputs, outputs, referenceOutputs, attachments, rest"] --> Guard{"system set and prompt is not a string"}
    Guard -->|"yes"| Err["throw: system needs a string prompt"]
    Guard -->|"no"| Form{"prompt form"}
    Form -->|"Runnable"| R1["invoke with stringified params"]
    Form -->|"string template"| S1{"attachments given and placeholder present"}
    Form -->|"callable"| C1["call with raw params"]
    S1 -->|"yes"| S2["split on placeholder, render both halves, insert blocks"]
    S1 -->|"no"| S3["render template as one user message"]
    S3 --> Att["append attachment blocks when attachments given"]
    R1 --> SP["structured prompt: adopt its schema"]
    SP --> Sys["prepend system message when set"]
    S2 --> Sys
    Att --> Sys
    C1 --> Sys
    Sys --> FS["append few-shot examples to last user message"]
    FS --> Sch["choose schema: caller, structured prompt, or derived default"]
    Sch --> J{"judge backend"}
    J -->|"BaseChatModel"| LC["withStructuredOutput then invoke"]
    J -->|"OpenAI ModelClient"| OA["chat.completions.create with json_schema"]
    J -->|"unset"| IM["initChatModel then withStructuredOutput"]
    LC --> Ret{"schema resolved"}
    OA --> Ret
    IM --> Ret
    Ret -->|"no"| Std["return score and reasoning tuple or bare score"]
    Ret -->|"yes"| Raw["return parsed schema object verbatim"]
```

The branch structure of `getScore`: which prompt form, which judge backend, and whether a schema was resolved.

### Input stringification

`inputs`, `outputs`, `referenceOutputs`, and every extra keyword argument are passed through `_stringifyPromptParam` / `_stringify_prompt_param` before being handed to a prompt ([js/src/llm.ts](../../js/src/llm.ts#L204-L228), [python/openevals/llm.py](../../python/openevals/llm.py#L131-L153)). The rules are:

- a string is used as-is (no JSON quoting);
- a `BaseMessage` is converted to an OpenAI chat message dict and JSON-encoded;
- a list is JSON-encoded element-wise, converting `BaseMessage` entries first;
- a dict containing a `messages` list has its `BaseMessage` entries converted and is JSON-encoded;
- anything else is JSON-encoded.

The values are then placed under fixed template names: `inputs`, `outputs`, `reference_outputs`, plus each extra argument under its own name. Note the casing mismatch that bites TypeScript users: the evaluator parameter is `referenceOutputs`, but the template variable is `reference_outputs`. Parameters whose value is `undefined` / `None` are dropped from the format inputs, so a template that references a variable the caller did not supply fails at format time rather than rendering empty. One divergence to keep in mind: TypeScript tests the three named parameters for truthiness before stringifying, while Python tests `is not None`, so a falsy-but-present value such as `0`, `false`, or `""` is stringified only in Python.

Stringification applies only to the string-template and Runnable paths. A callable prompt receives the raw `inputs`, `outputs`, and `reference_outputs` objects.

### The three prompt forms

**1. Runnable / LangChain prompt template.** The prompt is invoked with the filtered, stringified parameters and its `.messages` become the message list. This is the escape hatch for multi-message prompts, alternate template formats such as mustache, and prompts pulled from LangChain Hub. If the Runnable is a `StructuredPrompt` (has a non-null `schema` in TS, `isinstance(prompt, StructuredPrompt)` in Python), its schema is adopted as the output schema at invocation time and **overrides** whatever schema the factory computed earlier ([js/src/llm.ts](../../js/src/llm.ts#L300-L305), [python/openevals/llm.py](../../python/openevals/llm.py#L210-L215)).

**2. String template.** The string is compiled into a prompt template and invoked, yielding a single user message. Two implementations differ in detail: TypeScript uses `ChatPromptTemplate.fromTemplate`, Python uses `str.format` ([js/src/llm.ts](../../js/src/llm.ts#L306-L364), [python/openevals/llm.py](../../python/openevals/llm.py#L216-L239)).

**3. Callable.** The callable is awaited with `{ inputs, outputs, reference_outputs, ...rest }` and must return a list of chat messages. Because `attachments` is destructured out of the invocation parameters before this point, a callable never receives attachments — multimodal content must be built into the returned messages.

### System message and few-shot injection

`system` is prepended as a leading `{role: "system"}` message after the prompt has been resolved, so it composes with all three prompt forms conceptually — but the factories only *permit* it with a string prompt. Passing `system` with a Runnable or callable raises `system` is only supported when `prompt` is a string template ([js/src/llm.ts](../../js/src/llm.ts#L261-L265), [python/openevals/llm.py](../../python/openevals/llm.py#L183-L186)). Multi-message prompts should carry their own system message instead.

`fewShotExamples` / `few_shot_examples` are appended to the **last user message** as a block of `<example>` elements containing `<input>`, `<output>`, and optional `<reasoning>` and `<score>` tags. If the message has string content the text is appended after two newlines; if it has block-array content (the attachment path), a trailing `{type: "text"}` block is added so the multimodal blocks survive ([js/src/llm.ts](../../js/src/llm.ts#L89-L137), [python/openevals/llm.py](../../python/openevals/llm.py#L37-L77)). Injecting few-shot examples into a prompt with no user message throws. The multimodal tests assert exactly this ordering — `text`, `image`, `text` ([js/src/tests/multimodal.test.ts](../../js/src/tests/multimodal.test.ts#L231-L262), [python/tests/test_multimodal.py](../../python/tests/test_multimodal.py#L227-L265)).

## Attachments and multimodal content

Multimodal input arrives through an `attachments` keyword argument that is consumed by the scorer, never forwarded to prompts or callables. Two shapes are accepted: a single item or a list of items, where an item is either a URL string or an object with `mime_type` and `data` (the LangSmith multimodal trace format).

### The `{attachments}` placeholder path

When the prompt is a string **and** it contains `{attachments}`, the template is split at the placeholder, the halves before and after are rendered independently against the same parameters, and the pieces are assembled into one user message: leading text block (omitted when empty), then one content block per attachment in order, then trailing text block (omitted when empty) ([js/src/llm.ts](../../js/src/llm.ts#L306-L332), [python/openevals/llm.py](../../python/openevals/llm.py#L216-L235)). Prebuilt image and voice prompts embed this placeholder already; see [Prompt Library](prompt-library.md).

When attachments are supplied but the placeholder is absent the behavior diverges: TypeScript sets the `attachments` template variable to the empty string and appends the blocks to the last formatted message, while Python partitions on the placeholder anyway, so the whole template becomes the leading text block of a single user message.

### MIME to content block mapping

`_attachmentToContentBlock` / `_attachment_to_content_block` is the single mapping point ([js/src/utils.ts](../../js/src/utils.ts#L163-L207), [python/openevals/utils.py](../../python/openevals/utils.py#L79-L133)):

| Input | Resulting content block |
| --- | --- |
| plain string | `{type: "image_url", image_url: {url}}` — URL strings are image-only |
| `image/*` | `{type: "image_url", image_url: {url: data}}` |
| `application/pdf` | `{type: "file", file: {filename, file_data: data}}`, `filename` defaults to `attachment.pdf` |
| `audio/*` | `{type: "input_audio", input_audio: {data, format}}` with any `data:...,base64,` prefix stripped and `format` taken from the subtype |
| object that already has a `type` key and no `mime_type`/`data` | passed through unchanged |
| anything else | throws `Unsupported attachment MIME type` / `Unsupported attachment type` |

Before dispatch, MIME aliases are canonicalized: `audio/mpeg` becomes `audio/mp3`, and `audio/wave` plus `audio/x-wav` become `audio/wav` ([js/src/utils.ts](../../js/src/utils.ts#L122-L128), [python/openevals/utils.py](../../python/openevals/utils.py#L60-L68)). The unit tests enumerate the mapping, the alias normalization, pre-formatted passthrough, and both error paths ([js/src/tests/multimodal.test.ts](../../js/src/tests/multimodal.test.ts#L22-L160), [python/tests/test_multimodal.py](../../python/tests/test_multimodal.py#L43-L151)).

### Provider-facing normalization

The two languages normalize differently before the judge call, and this is why the same test sees different block types:

- **TypeScript, LangChain path:** every `input_audio` block is rewritten into LangChain's canonical `{type: "audio", source_type: "base64", data, mime_type: "audio/<format>"}`, so both `@langchain/openai` and `@langchain/google-genai` dispatch through `fromStandardAudioBlock`. `image_url` blocks are left untouched because both JS providers consume them natively ([js/src/llm.ts](../../js/src/llm.ts#L408-L436)).
- **Python, LangChain path:** any message whose content is a list is re-normalized through `HumanMessage(content=blocks).content_blocks`, which yields provider-neutral blocks such as `{"type": "image", "base64": ...}`, falling back to the original blocks if that raises ([python/openevals/llm.py](../../python/openevals/llm.py#L283-L301), [python/openevals/utils.py](../../python/openevals/utils.py#L70-L77)).
- **Raw OpenAI client path, both languages:** no normalization at all; `image_url` blocks reach `chat.completions.create` unchanged, which the raw-client tests assert ([js/src/tests/multimodal.test.ts](../../js/src/tests/multimodal.test.ts#L280-L328), [python/tests/test_multimodal.py](../../python/tests/test_multimodal.py#L290-L322)).

## Default score schema derivation

When no schema is otherwise resolved, `constructDefaultOutputJsonSchema` / `_construct_default_output_json_schema` builds one ([js/src/llm.ts](../../js/src/llm.ts#L139-L202), [python/openevals/llm.py](../../python/openevals/llm.py#L80-L133)). The `score` type is chosen with strict precedence **choices > continuous > boolean**, and the object always sets `additionalProperties: false`:

| Option | `score` schema | Rationale embedded in the description |
| --- | --- | --- |
| `choices: [...]` | `type: number` with `enum: choices` | degree to which the prompt criteria are met |
| `continuous: true` | `type: number` | 0.0 to 1.0, with 0.5 meaning exactly half the criteria are met |
| neither (default) | `type: boolean` | true when criteria are met; a yes/no prompt maps true to yes |

`useReasoning` (default `true` in both languages) decides whether a `reasoning` string property is added alongside `score` and both are marked required. The reasoning description instructs the model to end with a fixed sentence, `Thus, the score should be: SCORE_YOU_ASSIGN.`, which stabilizes extraction of the rationale. Both languages pass the derived schema to `withStructuredOutput` as `{title: "score", description, ...jsonSchema}`, reusing the score description as the top-level object description.

Two consequences matter operationally. First, `useReasoning`, `continuous`, and `choices` are **only** inputs to the default schema; supplying a custom schema or a structured prompt makes all three irrelevant, because the caller's schema fully replaces it. Second, `choices` wins over `continuous` when both are set, so a contradictory configuration silently ignores `continuous`.

## Custom output schemas

The schema resolution order inside the scorer is: the caller's schema, then a structured prompt's schema (adopted during prompt invocation), then the derived default. At factory time TypeScript converts a Zod object to JSON Schema via `toJsonSchema`; a plain JSON Schema object is used as-is ([js/src/llm.ts](../../js/src/llm.ts#L243-L250)). Python passes `output_schema` through untouched, which lets `with_structured_output` accept a `TypedDict`, a Pydantic model, or JSON Schema — the tests assert both the `TypedDict` and Pydantic return shapes ([python/tests/test_llm.py](../../python/tests/test_llm.py#L311-L366)).

Supplying `outputSchema` together with a LangChain prompt that already has an output schema is rejected at construction time with "You may not provide both an `outputSchema` parameter and a LangChain prompt with output schema." Because the check happens in the public factory, the ambiguity is caught before any model call.

## Judge backends and what they return

The scorer supports three judge configurations, and the return contract depends on both the backend and whether a schema was resolved.

### Backend 1: LangChain chat model (`BaseChatModel`)

Detection is duck-typed in TypeScript (`_modelType() === "base_chat_model"`) and `isinstance`-based in Python. The model is wrapped with `withStructuredOutput(schema ?? default)` and invoked with the normalized messages ([js/src/llm.ts](../../js/src/llm.ts#L391-L443), [python/openevals/llm.py](../../python/openevals/llm.py#L262-L301)).

`model` is **not** required on this path — the judge object already knows its model.

Structured-output options are forwarded to `withStructuredOutput` as `structuredOutputOptions` (TS) / `structured_output_kwargs` (Python); the TS type omits `includeRaw` because the evaluator expects parsed output. One subtlety is encoded in TypeScript: a schema that declares `strict: true` (typically a hub-pulled structured prompt) is only enforced if `strict` is also passed as an *option*, otherwise the model can echo the schema instead of answering. So when the caller passes no options and `schema.strict === true`, the scorer injects `{ strict: true }`; explicit caller options always win, and `strict: false` or a missing flag injects nothing ([js/src/llm.ts](../../js/src/llm.ts#L393-L404)). A recording chat model pins all four cases — `strict: true` alone, no flag, `strict: false`, and caller options overriding a strict schema ([js/src/tests/llm_structured_output_options.test.ts](../../js/src/tests/llm_structured_output_options.test.ts#L44-L89)). Python has no equivalent propagation — it only forwards the caller's kwargs — so `strict` passthrough is a TypeScript-only behavior.

### Backend 2: OpenAI-style `ModelClient`

Any object exposing `chat.completions.create` is treated as a raw OpenAI client. Here `model` **is** required, and a leading `openai:` prefix is stripped before being sent as the API `model` value. The schema is normalized into OpenAI structured-output format:

1. if the schema has no top-level `name`, wrap it as `{name: "score", strict: true, schema}`;
2. require the resulting `schema` key to be an object — TypeScript throws an explicit error here (`outputSchema` must be JSON Schema or OpenAI structured-output format on this path), and Python rejects a non-dict `output_schema` with the same message upfront;
3. inject `additionalProperties: false` when the schema body does not declare it.

The call is issued through a `traceable` wrapper with `run_type: "llm"` and `ls_provider: openai` / `ls_model_type: chat` / `ls_model_name: model` metadata (TypeScript names the run `OpenAI Chat Completion`), and the reply is `JSON.parse`d / `json.loads`d from `choices[0].message.content` ([js/src/llm.ts](../../js/src/llm.ts#L444-L505), [python/openevals/llm.py](../../python/openevals/llm.py#L302-L355)). Python raises `ValueError` if the judge is neither a `ModelClient` nor a `BaseChatModel`; TypeScript has no such guard, so any non-chat-model judge is routed into this branch and fails on attribute access instead of with a clear message.

### Backend 3: no judge (`initChatModel`)

When `judge` is unset, `model` must be a LangChain model identifier (for example `openai:gpt-5.6-sol`). The model is created with `initChatModel(model)` / `init_chat_model(model=model)` and then follows the chat-model path. The assignment is memoized on the closure, so the model is instantiated once on the first invocation rather than per call. A missing `model` throws `model` string is required ([js/src/llm.ts](../../js/src/llm.ts#L382-L389), [python/openevals/llm.py](../../python/openevals/llm.py#L265-L273)).

### Return contract and `useReasoning`

| Schema resolved? | Scorer returns | Evaluator returns |
| --- | --- | --- |
| no, `useReasoning` true | `[score, reasoning]` tuple | `{key: feedbackKey, score, comment: reasoning}` |
| no, `useReasoning` false | bare `score` | `{key: feedbackKey, score, comment: undefined}` |
| yes (custom schema or structured prompt) | parsed object, verbatim | the parsed object, unwrapped |

The mechanism behind the third row is the `returnRawOutputs` flag: the factory passes `outputSchema !== undefined || _isStructuredPrompt(prompt)` (TS) / `output_schema is not None or isinstance(prompt, StructuredPrompt)` (Python) into the evaluator runtime, which short-circuits the `EvaluatorResult` mapping and returns the scorer output as-is ([js/src/llm.ts](../../js/src/llm.ts#L653-L664), [python/openevals/llm.py](../../python/openevals/llm.py#L645-L666), [python/openevals/utils.py](../../python/openevals/utils.py#L197-L261)). This is why a custom-schema evaluator is not a drop-in `SimpleEvaluator` and why the README warns that such evaluators must log feedback manually; see [Evaluator Runtime](evaluator-runtime.md).

`useReasoning` therefore behaves predictably only on the default-schema path: setting it to `false` removes the `reasoning` property from the requested schema *and* stops the scorer from returning the reasoning half of the tuple, so `comment` is absent rather than empty. Conversely, when a caller-supplied schema happens to include a `reasoning` field, the scorer returns the whole object and `useReasoning` is ignored.

Internal consumers that want a keyed object but still feedback-shaped results have two routes. The runtime does it automatically when raw outputs were not requested: a scorer returning an object has each top-level key turned into its own `EvaluatorResult` via `processScore` / `_process_score` ([js/src/utils.ts](../../js/src/utils.ts#L211-L240), [python/openevals/utils.py](../../python/openevals/utils.py#L136-L150)). The JSON-match rubric judge instead calls the scorer factory directly and merges the returned keyed scores into its own aggregate ([js/src/json/match.ts](../../js/src/json/match.ts#L605-L650), [python/openevals/json/match.py](../../python/openevals/json/match.py#L536-L570)).

## Feedback key and evaluator name

`feedbackKey` / `feedback_key` defaults to `"score"` and becomes the `key` of the returned `EvaluatorResult`, so downstream LangSmith feedback is keyed by it. It also determines the trace name, but the two languages disagree on the mapping:

| `feedbackKey` | TypeScript run name | Python run name |
| --- | --- | --- |
| `"score"` (default) | `llm_as_score_judge` | `llm_as_judge` |
| any other value, e.g. `"correctness"` | `llm_as_judge` | `llm_as_correctness_judge` |

TypeScript computes `feedbackKey !== "score" ? "llm_as_judge" : \`llm_as_${feedbackKey}_judge\`` ([js/src/llm.ts](../../js/src/llm.ts#L654-L656)), while Python computes `"llm_as_judge" if feedback_key == "score" else f"llm_as_{feedback_key}_judge"` ([python/openevals/llm.py](../../python/openevals/llm.py#L645-L650)). The Python form is what the internal reuse sites mirror (`llm_as_${feedbackKey}_judge` in the trajectory and code judges), so the TypeScript inversion is a naming divergence to be aware of when comparing traces across languages rather than a documented contract.

## Invariants and failure modes

| Condition | Behavior |
| --- | --- |
| `system` with a Runnable or callable prompt | throws: `system` is only supported when `prompt` is a string template |
| `outputSchema` together with a `StructuredPrompt` | throws at construction time |
| `judge` unset and `model` missing | throws: `model` string is required |
| OpenAI-style `judge` and `model` missing | throws: `model` string is required |
| OpenAI client with a non-object schema body | throws: `outputSchema` must be JSON schema or OpenAI structured output format |
| attachment with an unsupported MIME type, or a non-object non-string item | throws `Unsupported attachment MIME type` / `Unsupported attachment type` |
| attachment object with neither `mime_type`+`data` nor `type` | throws an explanatory error |
| `fewShotExamples` with no user message in the prompt | throws: appending few-shot examples requires a user message |
| options-only mode (`choices`/`continuous`/`useReasoning`) with a custom schema | ignored, no error |

## Where to change things

- To support a new attachment kind, extend `_attachmentToContentBlock` / `_attachment_to_content_block` and add cases to the multimodal tests in both languages; the mapping is shared by every evaluator that accepts `attachments`.
- To change the default score shape, edit the two `constructDefaultOutputJsonSchema` implementations together — the schema text and precedence are the cross-language contract.
- To add a judge backend, extend the dispatch after the schema is resolved; both the TS `_isBaseChatModel` check and the Python `isinstance` chain are the only places backend identity is decided.
- To reuse the judge inside a new evaluator, call the internal scorer factory and pass a custom `schema`, as the code, trajectory, and JSON-match evaluators do.
