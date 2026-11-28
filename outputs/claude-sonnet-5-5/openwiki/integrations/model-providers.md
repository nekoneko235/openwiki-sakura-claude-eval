---
type: integration
title: Model Provider Integrations
description: How openevals obtains judge models and embeddings. It covers LangChain model strings, BaseChatModel instances, raw OpenAI clients (ModelClient), structured-output options, embedding similarity, and the env vars and quirks that matter in tests and CI.
tags: [model-providers, llm-as-judge, langchain, openai, structured-output, embeddings, configuration]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-22T07:28:42.307Z
sources:
  - id: openwiki-source-9069a5dd5fbb579fbd5470ce
    resource: repo://.github/workflows/integration_tests.yml
  - id: openwiki-source-e3bc66e65fbfbbea4eb3b049
    resource: repo://js/package.json
  - id: openwiki-source-e69e675fc7dafbe8417724b8
    resource: repo://js/src/llm.ts
  - id: openwiki-source-2294dc193c829f51437dd04c
    resource: repo://js/src/string/embedding_similarity.ts
  - id: openwiki-source-17fff406a15b557656abe6c0
    resource: repo://js/src/types.ts
  - id: openwiki-source-7cabe090296a92425b0401ed
    resource: repo://python/openevals/llm.py
  - id: openwiki-source-9f94564e7152a20fb0408d34
    resource: repo://python/openevals/string/embedding_similarity.py
  - id: openwiki-source-3854efe1f0cd1d960a92dedd
    resource: repo://python/openevals/types.py
  - id: openwiki-source-424ce989937a1f0807026789
    resource: repo://python/openevals/utils.py
  - id: openwiki-source-e8ccc4222c6775a30580b26e
    resource: repo://python/pyproject.toml
  - id: openwiki-source-4813c6f9beb57ce16752efa8
    resource: repo://python/tests/conftest.py
  - id: openwiki-source-61c7cb50eb06a548026b6dc4
    resource: repo://python/tests/test_llm.py
generated: { by: "openwiki/0.9.0", at: "2026-11-22T07:28:42.307Z" }
---

# Model Provider Integrations

openevals does not talk to model vendors directly. Every LLM-backed evaluator is built on the shared judge scorer in `python/openevals/llm.py` and `js/src/llm.ts`. That scorer accepts a model in one of three shapes and normalises the rest of the pipeline around it. Embedding similarity uses a separate, simpler provider path. For how prompts, scores and feedback are produced once a judge exists, see [LLM-as-Judge](../architecture/llm-as-judge.md). For string evaluators, including embedding similarity, see [Structured Data and String Evaluators](../architecture/structured-data-and-string-evaluators.md).

## The three ways to supply a judge

`create_llm_as_judge` (Python), `create_async_llm_as_judge` (Python) and `createLLMAsJudge` (JS) take two related arguments, `judge` and `model`. Their combination selects the provider path:

| `judge` | `model` | Behaviour |
| --- | --- | --- |
| omitted | `"provider:model"` string | The scorer calls LangChain's `init_chat_model` (Python) or `initChatModel` from `langchain/chat_models/universal` (JS) to build a chat model. |
| LangChain `BaseChatModel` instance | optional | The instance is used as-is. `model` is ignored. |
| OpenAI-style client (`ModelClient`) | required, bare model name | The scorer calls `client.chat.completions.create` directly. |

If neither `judge` nor `model` is given, the scorer raises an error asking for a `model` string such as `openai:...`. It raises this at call time, not at factory-creation time. Python's `judge` check ends with `` `judge` must be a ModelClient or BaseChatModel `` for any other object.

```mermaid
flowchart TD
    A[judge / model arguments] --> B{judge provided?}
    B -- no --> C{model string?}
    C -- no --> E1[error: model string required]
    C -- yes --> D[init_chat_model / initChatModel]
    D --> F
    B -- yes --> F{BaseChatModel?}
    F -- yes --> G[with_structured_output + invoke]
    F -- no --> H{model given?}
    H -- no --> E2[error: model required with OpenAI client]
    H -- yes --> I[chat.completions.create with json_schema response_format]
```

### Lazy, cached initialisation

When `judge` is omitted, the scorer builds the chat model on the first scoring call. It then caches it in the closure (`nonlocal judge` in Python, a reassigned `judge` in JS). Later calls on the same evaluator reuse that instance. Provider packages and credentials are therefore only needed when the evaluator first runs. Creating the evaluator does not need them.

### LangChain model strings

The string format is `PROVIDER:MODEL` (for example `openai:...`, `anthropic:...` and `google_genai:...`), resolved by LangChain's universal initialiser. The Python README states that this requires the matching integration package to be installed, for example `langchain-anthropic`. The tests use `openai:` and `google_genai:` strings. Python depends on `langchain` and `langchain-openai` at runtime. Anthropic and Google GenAI packages (`langchain-anthropic`, `langchain-google-genai`) are dev-only dependencies in `python/pyproject.toml`. In JS, `@langchain/openai` and `langchain` are regular dependencies. `@langchain/google-genai` is a dev dependency, and `@langchain/core` and `zod` are peer dependencies in `js/package.json`. So OpenAI works out of the box, and other providers need the user to install their package.

### LangChain chat model instances

Any `BaseChatModel` (for example `ChatOpenAI`, `ChatAnthropic`) can be passed as `judge`. JS detects one by checking that `_modelType()` returns `"base_chat_model"`. Python uses `isinstance(judge, BaseChatModel)`. The scorer wraps the model with `with_structured_output` / `withStructuredOutput` and invokes it with the OpenAI-format messages. The wrapped model must return a parsed object.

### Raw OpenAI clients (`ModelClient`)

`ModelClient` is a structural protocol, not a concrete class. In Python it is a `runtime_checkable` Protocol with a `chat` property whose `create` method matches `chat.completions.create` (`python/openevals/types.py`). In JS it is an interface with `chat.completions.create(params)` (`js/src/types.ts`). Any OpenAI-compatible client, sync or async, that exposes that shape qualifies. The default branch is tried only after the `BaseChatModel` check.

On this path the scorer:

1. Strips a leading `openai:` from `model` if present, so both `openai:<name>` and `<name>` work.
2. Builds a `response_format` of `{"type": "json_schema", "json_schema": ...}`. If the schema has no `name`, it wraps it as `{name: "score", strict: true, schema: <schema>}`. If the inner schema has no `additionalProperties`, it sets it to `false`, which strict mode requires.
3. Calls `chat.completions.create` through a LangSmith `traceable` wrapper tagged `run_type="llm"` with `ls_provider: "openai"`, `ls_model_name` and `ls_model_type: "chat"` metadata. These runs show up as LLM runs in LangSmith traces.
4. Parses `choices[0].message.content` as JSON.

The async Python scorer runs the same steps with an awaited `create`, so the client must be an `AsyncOpenAI`-style client there. The scorer does not check which client type it was given.

Limits on this path:
- A custom `output_schema` must be a dict. Python raises `` `schema` must be JSON schema or OpenAI structured output format... `` otherwise. Pydantic models and TypedDicts only work with LangChain judges. JS raises a similar error if the wrapped `schema` is missing.
- `structured_output_kwargs` / `structuredOutputOptions` are ignored.
- The JS code mutates the schema object it was given when it adds `additionalProperties`.

## Structured output

Both runtimes always ask the judge for structured output. They never parse free text.

### Default schema

`_construct_default_output_json_schema` (Python) and `constructDefaultOutputJsonSchema` (JS) build a JSON schema with a `score` property. Its type depends on the options:

- `choices` set: a number with an `enum` of the allowed values.
- `continuous`: an unconstrained number. The description says 0.0 to 1.0.
- otherwise: a boolean.

With `use_reasoning` / `useReasoning` (default true), a required `reasoning` string is added. The description tells the model to end with `Thus, the score should be: ...`. Without a custom schema, the scorer returns `(score, reasoning)` or just `score`, and the surrounding evaluator turns that into an `EvaluatorResult`.

### Custom schemas

`output_schema` / `outputSchema` replaces the default schema. The evaluator then returns the raw structured response dict rather than a score. `create_llm_as_judge` raises if you pass `output_schema` together with a LangChain `StructuredPrompt`, which carries its own schema. When the prompt is a `StructuredPrompt` and no `output_schema` was passed, the prompt's schema is adopted. Both runtimes check the prompt type on every call, so the schema is set when the prompt is rendered. Python accepts a dict, Pydantic model or TypedDict. JS accepts a JSON schema or a Zod object, which it converts with `toJsonSchema`.

### Forwarding options to `with_structured_output`

Python's `structured_output_kwargs` is spread into `judge.with_structured_output(schema, **kwargs)`. JS's `structuredOutputOptions` is passed as the second argument to `withStructuredOutput`. The typed JS options are `StructuredOutputMethodOptions` minus `includeRaw`, since the evaluator needs the parsed result. Typical use is picking provider-native structured output, for example `{"method": "json_schema"}` in Python or `{ method: "jsonSchema" }` in JS, instead of the model's default method. A Python test uses a recording `BaseChatModel` subclass. It confirms `None` forwards no kwargs and that `{"method": "json_schema"}` is forwarded verbatim.

### The `strict` quirk (JS)

If the user passes no options but the schema declares `strict: true`, the JS scorer sets `{ strict: true }` itself. A strict schema pulled from a structured hub prompt is only enforced when `strict` is also passed as an option. Otherwise the model can echo the schema back instead of answering. Explicit `structuredOutputOptions` always win. Python has no equivalent automatic step.

## Messages, multimodal content and provider differences

Prompts are normalised to OpenAI-style chat messages first (`_normalize_to_openai_messages_list`). Attachments become content blocks. Images become `image_url` blocks. PDFs become `file` blocks. Audio becomes `input_audio` blocks, with MIME aliases such as `audio/mpeg` and `audio/wav` variants normalised. After that, each provider path adapts them:

- **Python, LangChain judges:** list-valued message content goes through `_normalize_content_blocks`. This builds a `HumanMessage` and reads its canonical `content_blocks`, giving cross-provider block shapes. If that conversion fails, the original blocks are used.
- **JS, LangChain judges:** `input_audio` blocks are rewritten to LangChain's standard `{type: "audio", source_type: "base64", data, mime_type: "audio/<format>"}`, so `@langchain/openai` and `@langchain/google-genai` both dispatch through `fromStandardAudioBlock`. `image_url` blocks are left alone because both JS providers handle them natively.
- **Raw OpenAI client:** the OpenAI-format messages are sent unchanged.

The `google_genai:gemini-...` model strings in `python/tests/test_multimodal.py` exercise these paths against a non-OpenAI provider.

## Embeddings for similarity

Embedding similarity is the only evaluator that uses an embedding model rather than a chat model. The two runtimes differ in how the model is supplied:

- **Python** (`create_embedding_similarity_evaluator` and the `create_async_...` variant): takes a `model` string, default `"openai:text-embedding-3-small"`. It resolves the string with `langchain.embeddings.init_embeddings(model)` at scoring time, not at creation time. It uses `embed_query` (or `aembed_query`) for both strings.
- **JS** (`createEmbeddingSimilarityEvaluator`): takes an `embeddings` object, a LangChain `Embeddings` instance. There is no model string and no default. The tests pass `new OpenAIEmbeddings({ model: "text-embedding-3-small" })`.

Shared behaviour:
- `algorithm` is `"cosine"` (default) or `"dot_product"`. Anything else raises when the evaluator is created.
- Both `outputs` and `reference_outputs` are required. Missing either raises. Non-string values are JSON-serialised before embedding.
- The score is rounded to two decimals. Python rounds with `round(similarity, 2)` and JS uses `toFixed(2)`.
- The result is reported under the feedback key `embedding_similarity`.

Because Python does `init_embeddings` inside the scoring function, a missing provider package or API key shows up as an error from the evaluator call, not at construction.

## Environment variables and operations

The library does not read credentials itself. It leaves that to the LangChain and OpenAI SDKs. The variables below appear in tests, docs and workflows:

| Variable | Where it appears | Purpose |
| --- | --- | --- |
| `OPENAI_API_KEY` | READMEs; `.github/workflows/integration_tests.yml` | Default judge and embedding provider. The READMEs tell users to export it. |
| `OPENAI_BASE_URL` | integration workflow | Points CI at an OpenAI-compatible endpoint. The workflow comment says the same OpenAI key is used against the gateway through this URL. |
| `GOOGLE_API_KEY` | integration workflow | For the `google_genai:` multimodal tests. |
| `LANGSMITH_API_KEY`, `LANGSMITH_ENDPOINT`, `LANGSMITH_TRACING` | READMEs; workflow | Tracing and the test/eval harness. They are not model-provider credentials. |
| `LANGSMITH_GATEWAY`, `LANGSMITH_GATEWAY_API_KEY` | integration workflow | When the gateway is set, CI routes LangChain integrations through it. The workflow comment says the gateway key falls back to the OpenAI key because `LANGSMITH_API_KEY` is not valid for the gateway. |
| `ANTHROPIC_API_KEY` | `python/tests/code/e2b/test_execution.py` | Used only by the E2B code-execution test. |

The workflow runs the same env for the Python job (`uv run pytest tests`) and the JS job (`yarn test`). Both jobs are skipped for Dependabot and run only on push, `workflow_dispatch`, or PRs with relevant file changes or a `release` label.

### Python test hardening for provider clients

`python/tests/conftest.py` patches provider client constructors for the test process. LangChain builds OpenAI and Anthropic clients with `timeout=None`, which the SDKs treat as no timeout. The conftest wraps `openai.OpenAI`, `openai.AsyncOpenAI`, `anthropic.Anthropic` and `anthropic.AsyncAnthropic` so that a missing timeout becomes a 90 s request timeout with a 10 s connect timeout. A client created with an explicit timeout keeps it. With the SDKs' default two retries, the worst case is about 3 x 90 s, which stays under the 300 s `pytest-timeout` limit set in `python/pyproject.toml`. The same file patches `AsyncExperimentResults._process_data` to always notify waiters, so a failed background task raises instead of hanging an async evaluate test. `pyproject.toml` also pins pytest-asyncio to a session-wide event loop, because provider SDKs cache async HTTP clients process-wide. See [Test Strategy](../testing/test-strategy.md) for the wider setup.

Library users get none of this. Production code has no default timeout, so set `timeout` on your own client or chat model if you need one.

## Extension points and gotchas

- **New provider:** install its LangChain integration and pass `model="provider:name"`, or build the chat model yourself and pass it as `judge`. No openevals code change is needed.
- **OpenAI-compatible gateways:** pass a custom-configured `OpenAI` client as `judge` along with `model`, or a `ChatOpenAI` with a custom base URL.
- **Do not pass `model` alone with a client:** a `ModelClient` judge with no `model` is an error, because the client has no default model.
- **`system` prompts:** `system` only works with string prompts. It raises for Runnable or callable prompts on both runtimes, whichever provider is used.
- **Call-time failures:** most configuration errors (missing `model`, unsupported judge type) surface on the first evaluator call. Only `algorithm` validation and the `output_schema`/`StructuredPrompt` conflict raise at creation.

## Tests that cover this area

- `python/tests/test_llm.py` and `js/src/tests/llm.test.ts` cover judges built three ways: `model` strings, `ChatOpenAI` instances and raw OpenAI clients. They also cover custom schemas (TypedDict and Pydantic in Python), few-shot examples, mustache prompts and prompt-hub prompts. They are live-API integration tests.
- `test_llm_as_judge_structured_output_kwargs` is an offline check of option forwarding, using a fake `BaseChatModel`.
- `python/tests/test_embedding_similarity.py` and `js/src/string/tests/embedding_similarity.test.ts` exercise the embedding path with `text-embedding-3-small`.
- `python/tests/test_multimodal.py` and `js/src/tests/multimodal.test.ts` cover attachment-to-content-block conversion and the multi-provider paths.
