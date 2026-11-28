---
type: integration
title: "Model Provider Integration: Judge Backends, Model IDs, and Multimodal Conversion"
description: How models enter OpenEvals — provider-prefixed LangChain model strings, the raw OpenAI-compatible client protocol, embedding clients, per-provider multimodal content-block conversion, and the CI credentials that route provider traffic.
tags: [model-providers, judge-backends, model-strings, multimodal, embeddings, dependencies, ci]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-22T06:35:55.214Z
sources:
  - id: openwiki-source-9069a5dd5fbb579fbd5470ce
    resource: repo://.github/workflows/integration_tests.yml
  - id: openwiki-source-9daafdaa244fcf7646dfc20e
    resource: repo://js/langchain.config.js
  - id: openwiki-source-e3bc66e65fbfbbea4eb3b049
    resource: repo://js/package.json
  - id: openwiki-source-a562e9385a331b984ef3dffd
    resource: repo://js/src/code/base.ts
  - id: openwiki-source-e69e675fc7dafbe8417724b8
    resource: repo://js/src/llm.ts
  - id: openwiki-source-b6269ab2afc11cabf0cdfd9e
    resource: repo://js/src/simulators/multiturn.ts
  - id: openwiki-source-4dae888b57106eaa36276b12
    resource: repo://js/src/simulators/prebuilts.ts
  - id: openwiki-source-2294dc193c829f51437dd04c
    resource: repo://js/src/string/embedding_similarity.ts
  - id: openwiki-source-cfa2f7be0c28c6a9c1887ce5
    resource: repo://js/src/tests/multimodal.test.ts
  - id: openwiki-source-17fff406a15b557656abe6c0
    resource: repo://js/src/types.ts
  - id: openwiki-source-c4e0ecc58f7caefd307f814b
    resource: repo://js/src/utils.ts
  - id: openwiki-source-35431901a7364c52540cacf6
    resource: repo://python/openevals/code/base.py
  - id: openwiki-source-cb1c4dac8e80e65446606006
    resource: repo://python/openevals/graph/__init__.py
  - id: openwiki-source-7cabe090296a92425b0401ed
    resource: repo://python/openevals/llm.py
  - id: openwiki-source-5183258802b8a4ebaf5c7dc1
    resource: repo://python/openevals/simulators/multiturn.py
  - id: openwiki-source-ac97fe654ea4a10ea8d66bb5
    resource: repo://python/openevals/simulators/prebuilts.py
  - id: openwiki-source-9f94564e7152a20fb0408d34
    resource: repo://python/openevals/string/embedding_similarity.py
  - id: openwiki-source-3854efe1f0cd1d960a92dedd
    resource: repo://python/openevals/types.py
  - id: openwiki-source-424ce989937a1f0807026789
    resource: repo://python/openevals/utils.py
  - id: openwiki-source-e8ccc4222c6775a30580b26e
    resource: repo://python/pyproject.toml
  - id: openwiki-source-1cede1cb8dd252664a16b15c
    resource: repo://python/tests/code/e2b/test_execution.py
  - id: openwiki-source-61c7cb50eb06a548026b6dc4
    resource: repo://python/tests/test_llm.py
  - id: openwiki-source-4d47d8ba03b84379acfef3d5
    resource: repo://python/tests/test_multimodal.py
  - id: openwiki-source-23775c3de52f3ab95a13cb8b
    resource: repo://README.md
generated: { by: "openwiki/0.9.0", at: "2026-11-22T06:35:55.214Z" }
---

# Model Provider Integration

Every model-backed evaluator in OpenEvals needs a model from somewhere. There are exactly two entry points: a **provider-prefixed model string** that LangChain resolves into a chat model, or a **caller-supplied object** that the evaluator either treats as a LangChain `BaseChatModel` or as an OpenAI-compatible client exposing `chat.completions.create`. Which entry point you use determines whether a bare model name is legal, how multimodal content is rewritten before the call, and which provider packages must be installed.

The LLM-as-judge dispatch mechanics (prompt forms, schema derivation, return shape) live in [LLM-as-Judge Internals](../architecture/llm-as-judge.md); this page covers the provider-facing side only.

## The two judge backends

```mermaid
flowchart TD
    P["judge and model parameters"] --> Q{"judge provided"}
    Q -->|"no"| IM["initChatModel / init_chat_model with PROVIDER:MODEL string"]
    IM --> LB["LangChain backend: withStructuredOutput then invoke"]
    Q -->|"yes, BaseChatModel"| LB
    Q -->|"yes, chat.completions client"| MB{"model string given"}
    MB -->|"no"| ERR["throw: a model string is required"]
    MB -->|"yes"| ST["strip leading openai: prefix"]
    ST --> OA["chat.completions.create with response_format json_schema"]
    LB --> NR["provider normalization: TS rewrites input_audio, Python canonicalizes blocks"]
    OA --> RAW["no normalization: image_url blocks pass through as built"]
```

Two backends, four code paths: omit `judge` and LangChain instantiates the model; pass a chat model and it is wrapped for structured output; pass an OpenAI-style client and the evaluator issues the HTTP call itself.

The detection is duck-typed rather than nominal. TypeScript treats anything whose `_modelType()` returns `base_chat_model` as a chat model and sends everything else down the OpenAI-client branch ([js/src/llm.ts](../../js/src/llm.ts#L79-L88), [js/src/llm.ts](../../js/src/llm.ts#L394-L512)); Python uses `isinstance` against the `BaseChatModel` and `ModelClient` protocols and raises `ValueError("`judge` must be a ModelClient or BaseChatModel")` for anything else ([python/openevals/llm.py](../../python/openevals/llm.py#L262-L355)). `ModelClient` is a `runtime_checkable` protocol requiring only a `.chat` attribute whose `completions.create(**kwargs)` returns a `ChatCompletion` with `choices` ([python/openevals/types.py](../../python/openevals/types.py#L71-L79), [js/src/types.ts](../../js/src/types.ts#L72-L83)) — that is why the plain `openai.OpenAI()` / `new OpenAI()` client fits without an adapter.

Consequences worth internalizing:

- The **LangChain backend requires a model that supports structured output**, because it calls `withStructuredOutput`; the README states this requirement where it introduces passing a chat model instance directly ([README.md](../../README.md#L596-L598)). Provider-native versus default structured-output methods are selected through `structuredOutputOptions` (TS) / `structured_output_kwargs` (Python), for example `{method: "json_schema"}`.
- The **OpenAI-client backend requires an explicit `model` string**, because the client object carries no default model. Both languages throw a "`model` string is required" error otherwise, and the error text suggests a prefixed example such as `openai:gpt-5.6-sol` ([js/src/llm.ts](../../js/src/llm.ts#L382-L391), [python/openevals/llm.py](../../python/openevals/llm.py#L265-L273)).
- On the OpenAI-client path the schema is reshaped into OpenAI structured-output format: missing top-level `name`/`strict` are filled with `score`/`true`, and `additionalProperties: false` is injected into the schema body if the caller omitted it ([python/openevals/llm.py](../../python/openevals/llm.py#L306-L341), [js/src/llm.ts](../../js/src/llm.ts#L444-L490)). The call itself is wrapped in `traceable` with `run_type: "llm"` and `ls_provider: "openai"` metadata, so these runs are handed to LangSmith with OpenAI labels even when the endpoint is something else; see [LangSmith Tracing](langsmith-tracing.md).

## Provider-prefixed model strings

The documented convention is `PROVIDER:MODEL` — for example `anthropic:claude-3-5-sonnet-latest` — passed as `model` (TS) or `model=` (Python). The value is forwarded verbatim to `initChatModel` / `init_chat_model`, which attempts to import and initialize the matching LangChain chat model, so **the provider integration package must be installed by the user** ([README.md](../../README.md#L558-L560), [js/src/llm.ts](../../js/src/llm.ts#L390), [python/openevals/llm.py](../../python/openevals/llm.py#L274)). The package name and therefore the prefix differ per language: Python's `google_genai:` extra corresponds to TypeScript's `google-genai:`.

Instantiation timing differs, which matters when a provider errors at construction:

| Call site | When the model is created |
| --- | --- |
| `createLLMAsJudge` / `create_llm_as_judge` with no `judge` | lazily on the first invocation inside the scorer, then memoized on the closure in both languages |
| LLM code extraction (`codeExtractionStrategy: "llm"`) | TS lazily on first invocation; Python eagerly in `_create_base_code_evaluator` ([js/src/code/base.ts](../../js/src/code/base.ts#L143-L166), [python/openevals/code/base.py](../../python/openevals/code/base.py#L118-L124)) |
| Simulated user (`createLLMSimulatedUser`) | TS on each turn when `model` is given; Python once when the simulator is built ([js/src/simulators/prebuilts.ts](../../js/src/simulators/prebuilts.ts#L84-L88), [python/openevals/simulators/prebuilts.py](../../python/openevals/simulators/prebuilts.py#L69-L75)) |
| Graph `LLM` node (Python only) | Re-instantiated on every run via `init_chat_model(self._model)` ([python/openevals/graph/__init__.py](../../python/openevals/graph/__init__.py#L168-L186)) |

Related factories differ in strictness about `model` versus a ready-made client. With `codeExtractionStrategy: "llm"` / `code_extraction_strategy="llm"` the base code evaluator requires one of the two and throws "You must provide either a `model` string or a `client`" when neither is given, while supplying both is allowed and the client wins ([js/src/code/base.ts](../../js/src/code/base.ts#L138-L146), [python/openevals/code/base.py](../../python/openevals/code/base.py#L118-L124)). The simulated-user factories are stricter and reject passing both at once ([python/openevals/simulators/prebuilts.py](../../python/openevals/simulators/prebuilts.py#L69-L72), [js/src/simulators/prebuilts.ts](../../js/src/simulators/prebuilts.ts#L74-L78)).

### Where a bare model name is required

Passing a prefixed string to a raw OpenAI client would be sent to the API as the literal model ID, so both languages normalize it:

- **Raw OpenAI-compatible client** — `model` is passed straight through as the API `model`, so the `openai:` prefix is stripped when present (`model.startswith("openai:")` in Python, `model.startsWith("openai:")` in TypeScript) and the caller's own prefix-free ID reaches the endpoint ([python/openevals/llm.py](../../python/openevals/llm.py#L306-L311), [js/src/llm.ts](../../js/src/llm.ts#L476-L482)). Other prefixes are *not* stripped, so do not pass `anthropic:...` to an OpenAI-style client. The tests encode both habits: `judge=OpenAI()` pairs with `model="gpt-6-luna"`, while `model="openai:gpt-6-luna"` is used where OpenEvals instantiates the model, and one multimodal test passes the prefixed form to a raw client precisely to exercise the strip ([python/tests/test_llm.py](../../python/tests/test_llm.py#L155-L165), [python/tests/test_multimodal.py](../../python/tests/test_multimodal.py#L300-L315)).
- **Embeddings in Python** — `create_embedding_similarity_evaluator(model="openai:text-embedding-3-small")` passes the prefixed string to `init_embeddings`, so the prefix selects the provider package here ([python/openevals/string/embedding_similarity.py](../../python/openevals/string/embedding_similarity.py#L37-L72)).
- **Decision models** — the graph `DecisionModel` node accepts either a `BaseDecisionModel` or a `typesafe:` name (`typesafe:jev-latest`), splitting on the first colon itself rather than going through LangChain; an unknown prefix raises "Unknown decision model" and a missing package raises an `ImportError` that tells you to `pip install "openevals[typesafe]"` ([python/openevals/graph/__init__.py](../../python/openevals/graph/__init__.py#L212-L227)).

### Model IDs in tests and docs are examples

Every model identifier in this repository — `openai:gpt-6-luna`, `openai:gpt-5.6-sol`, `openai:gpt-6.1-sol`, `openai:o3-mini`, `anthropic:claude-3-5-sonnet-latest`, `google_genai:gemini-2.0-flash`, `google-genai:gemini-2.0-flash` — is illustrative. They appear in the README examples, in unit-test fixtures, and in factory docstrings, and they are not a support matrix or a required set. Any model that satisfies the backend's capabilities (structured output for judges, tool calling for LLM code extraction, the relevant modality for multimodal prompts, embeddings for similarity) can be substituted by editing the string.

## Embeddings as a second model surface

Embedding similarity never touches a chat model, and the two languages expose it very differently:

| | Python | TypeScript |
| --- | --- | --- |
| Input | `model` string, default `openai:text-embedding-3-small` | pre-built `embeddings: Embeddings` instance |
| Construction | `init_embeddings(model)` per scored call (the async evaluator imports it locally) | caller owns the object, e.g. `new OpenAIEmbeddings({model: "text-embedding-3-small"})` |
| Call | `embed_query(outputs)` / `aembed_query` in the async variant | `embeddings.embedQuery(...)` |
| Score | `cosine` (default) or `dot_product`, rounded to 2 decimals | same algorithms, `Number(similarity.toFixed(2))` |
| Key | `embedding_similarity` | `embedding_similarity` |

Evidence: [python/openevals/string/embedding_similarity.py](../../python/openevals/string/embedding_similarity.py#L12-L144) and [js/src/string/embedding_similarity.ts](../../js/src/string/embedding_similarity.ts#L1-L93). Both reject unspecified algorithms with the same message and require both `outputs` and `reference_outputs`; non-string inputs are `json.dumps`/`JSON.stringify`-ed first. Because Python re-creates the embeddings object inside each scored call, a bad model string fails at scoring time rather than at evaluator construction.

## Multimodal conversion across providers

Attachments enter through an `attachments` kwarg consumed by the scorer; a single mapping function turns each one into an OpenAI-style content block, and provider-specific normalization happens afterwards.

### Supported attachment MIME families

`_attachmentToContentBlock` / `_attachment_to_content_block` recognizes three families plus three acceptance rules ([js/src/utils.ts](../../js/src/utils.ts#L163-L207), [python/openevals/utils.py](../../python/openevals/utils.py#L79-L133)):

| Attachment | Block produced |
| --- | --- |
| plain string (URL) | `{type: "image_url", image_url: {url}}` — URL strings are images only |
| `image/png`, `image/jpeg`, `image/gif`, `image/webp`, any `image/*` | `{type: "image_url", image_url: {url: data}}` |
| `application/pdf` | `{type: "file", file: {filename, file_data}}`, filename defaults to `attachment.pdf` |
| `audio/*` (e.g. `audio/wav`, `audio/mp3`) | `{type: "input_audio", input_audio: {data, format}}`, data-URI prefix stripped, `format` from the subtype |
| dict that already has `type` and no `mime_type`/`data` | passed through unchanged |
| anything else | throws `Unsupported attachment MIME type` / `Unsupported attachment type` |

MIME aliases are canonicalized before dispatch — `audio/mpeg` → `audio/mp3`, `audio/wave` and `audio/x-wav` → `audio/wav` ([js/src/utils.ts](../../js/src/utils.ts#L122-L130), [python/openevals/utils.py](../../python/openevals/utils.py#L60-L68)). The README states the user-facing contract and the PDF/audio caveat: URL strings work for images only, audio and PDFs must be base64 data with `mime_type`+`data`, and audio input combined with structured output is currently Gemini-only — which is why the prebuilt voice prompts target Gemini ([README.md](../../README.md#L899-L921)). The mapping, aliases, passthrough, and error paths are pinned in both suites ([js/src/tests/multimodal.test.ts](../../js/src/tests/multimodal.test.ts#L22-L160), [python/tests/test_multimodal.py](../../python/tests/test_multimodal.py#L43-L151)).

### Per-backend normalization and why it exists

The same attachment produces different blocks on the wire depending on the backend, because providers disagree about what a valid content block looks like:

- **TypeScript, LangChain backend:** each `input_audio` block is rewritten into LangChain's canonical `{type: "audio", source_type: "base64", data, mime_type: "audio/<format>"}` so that both `@langchain/openai` and `@langchain/google-genai` dispatch through `fromStandardAudioBlock`. `image_url` blocks are deliberately left alone because both providers consume them natively ([js/src/llm.ts](../../js/src/llm.ts#L408-L436)). A generic `_normalizeContentBlocks` helper also exists in [js/src/utils.ts](../../js/src/utils.ts#L133-L148) (wrapping `new HumanMessage(...).contentBlocks`, falling back to the input on error), but the judge path uses the audio-only rewrite rather than calling it.
- **Python, LangChain backend:** any message whose content is a list is re-normalized wholesale through `HumanMessage(content=blocks).content_blocks`, yielding provider-neutral blocks — the multimodal tests therefore assert `{"type": "image", "base64": ...}` where TypeScript still sees `image_url`. The helper swallows exceptions and returns the original blocks so an unexpected shape cannot break scoring ([python/openevals/llm.py](../../python/openevals/llm.py#L283-L301), [python/openevals/utils.py](../../python/openevals/utils.py#L70-L76)).
- **Raw OpenAI-client backend (both languages):** no normalization at all — `image_url` blocks reach `chat.completions.create` exactly as built, which the raw-client tests assert ([js/src/tests/multimodal.test.ts](../../js/src/tests/multimodal.test.ts#L280-L330), [python/tests/test_multimodal.py](../../python/tests/test_multimodal.py#L290-L330)).

So `_normalize_content_blocks` / `_normalizeContentBlocks` exist to keep one canonical, provider-neutral block vocabulary available at the boundary where LangChain hands messages to a provider; the attachment mapper stays OpenAI-shaped because that shape is what prebuilt prompts and raw clients expect.

### Dropping blocks that Chat Completions rejects

A second, stricter filter guards multi-turn trajectories. Models served over the Responses API can emit content blocks such as `reasoning` and `function_call`; when that message is fed back as Chat Completions input, the request is rejected. Both simulators therefore filter every trajectory message down to a fixed allow-list — `text`, `image_url`, `input_audio`, `refusal`, `audio`, `file` — keeping tool calls in `tool_calls`, replacing an emptied block list with `""`, and leaving non-array content untouched ([python/openevals/simulators/multiturn.py](../../python/openevals/simulators/multiturn.py#L42-L82), [js/src/simulators/multiturn.ts](../../js/src/simulators/multiturn.ts#L68-L113)). This is the reason a Responses-API judge or app can be simulated without hand-sanitizing the transcript; see [Multiturn Simulation](../architecture/multiturn-simulation.md).

## Configuration: provider credentials in CI

The integration-test workflow is the canonical list of what provider access the suites expect. Both language jobs receive the same eight variables ([.github/workflows/integration_tests.yml](../../.github/workflows/integration_tests.yml#L100-L115), [.github/workflows/integration_tests.yml](../../.github/workflows/integration_tests.yml#L162-L171)):

| Variable | Role |
| --- | --- |
| `LANGSMITH_TRACING` | set to `"true"` so runs are traced |
| `LANGSMITH_ENDPOINT` | target LangSmith deployment |
| `LANGSMITH_API_KEY` | LangSmith auth; also the last-resort gateway key fallback |
| `OPENAI_API_KEY` | OpenAI traffic, and the key CI already uses against the gateway |
| `OPENAI_BASE_URL` | redirects OpenAI traffic at a custom endpoint |
| `GOOGLE_API_KEY` | Gemini traffic (voice/multimodal prompts) |
| `LANGSMITH_GATEWAY` | when set, LangChain integrations route provider traffic through the LangSmith gateway |
| `LANGSMITH_GATEWAY_API_KEY` | gateway auth, declared as `secrets.LANGSMITH_GATEWAY_API_KEY \|\| secrets.OPENAI_API_KEY` |

The fallback is called out in an inline comment: `LANGSMITH_API_KEY` is *not* valid for the gateway, so if no dedicated gateway key exists CI reuses `OPENAI_API_KEY`. Note also that CI injects OpenAI and Google credentials only — no Anthropic secret is passed — and E2B-backed suites skip themselves when `E2B_API_KEY` is unset ([python/tests/code/e2b/test_execution.py](../../python/tests/code/e2b/test_execution.py#L14-L18)), so a passing CI run is evidence about a subset of providers, not all of them. Lower-level test-harness hardening (90s provider request timeouts, session-scoped event loop) is described in [Test Strategy](../testing/test-strategy.md), and the workflow gating in [CI and Docs Automation](../operations/ci-and-docs-automation.md).

## Dependency declarations that matter to users

Installing the package does **not** install every provider. The split is deliberate:

**TypeScript** ([js/package.json](../../js/package.json#L24-L42)):

- hard `dependencies`: `@langchain/openai`, `langchain`, `langsmith`, `uuid` — OpenAI is the only provider shipped by default, because the raw-client and `ChatOpenAI` paths underpin the default examples.
- `peerDependencies`: `@langchain/core`, `zod`, `typescript`; `typescript` is marked optional via `peerDependenciesMeta`. `zod` is a peer because `outputSchema` may be a Zod object converted with `toJsonSchema`.
- Everything else a user needs for another provider (`@langchain/anthropic`, `@langchain/google-genai`) is *not* declared and must be installed separately; the README says so at each provider example.
- `@e2b/code-interpreter` appears only in `devDependencies` and is documented as a peer the user installs (`npm install @e2b/code-interpreter`); the `code/e2b` entrypoint is listed in `requiresOptionalDependency` in [js/langchain.config.js](../../js/langchain.config.js#L31-L34), so it is lazily required at runtime. See [E2B Sandboxes](e2b-sandboxes.md).

**Python** ([python/pyproject.toml](../../python/pyproject.toml#L7-L42)):

- core `dependencies`: `langchain`, `langchain-core` (declared only for Python 3.11+, while `requires-python` is `>=3.10`), `langchain-openai`, `langsmith`, `rich` — again OpenAI is the default provider.
- optional extras: `e2b-code-interpreter` for the sandboxed evaluators and `typesafe` for `typesafe:` decision models (`langchain-typesafe` is also gated to Python 3.11+). Install with `pip install "openevals[e2b-code-interpreter]"`.
- `langchain-anthropic`, `langchain-google-genai`, `openai`, `pydantic`, and `e2b-code-interpreter` also appear in the `dev` dependency group, which is what lets CI and local suites run live and mocked provider cases without making those providers mandatory for users.

## Extension points

- **New provider:** install its LangChain package and use the prefixed string — no OpenEvals change is required. Only the default-provider dependencies and the CI secret list are provider-specific.
- **New judge client style:** the only backend identity checks are `_isBaseChatModel` and the `BaseChatModel`/`ModelClient` `isinstance` chain, so an OpenAI-compatible client for another vendor already works if it exposes `chat.completions.create` and accepts `response_format`.
- **New attachment family:** extend `_attachmentToContentBlock` / `_attachment_to_content_block` plus the MIME alias normalizer, then add cases to both multimodal suites — that mapping is shared by every evaluator that accepts `attachments`, so a change there is repo-wide.
- **New message-block vocabulary:** the Chat Completions allow-list in the two simulators is the single place where "blocks we can send back to a model" is defined; extending it changes what trajectories may contain.

## Related

- [LLM-as-Judge Internals](../architecture/llm-as-judge.md) — prompt forms, schema derivation, return contract.
- [Multiturn Simulation](../architecture/multiturn-simulation.md) — trajectory construction and the block allow-list in context.
- [LangSmith Tracing](langsmith-tracing.md) — how `ls_provider`/`ls_model_name` metadata becomes trace filters.
- [E2B Sandboxes](e2b-sandboxes.md) — the optional dependency path for code execution.
- [CI and Docs Automation](../operations/ci-and-docs-automation.md) — workflow gating and secret contract.
