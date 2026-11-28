---
type: architecture
title: "Evaluator Core: Types, Runner and Result Normalization"
description: The shared contract every openevals evaluator builds on. It covers the SimpleEvaluator signature, EvaluatorResult, the _run_evaluator and _arun_evaluator wrappers that handle LangSmith tracing and score normalization, and the message and attachment helpers in utils.
tags: [evaluator-core, evaluator-result, run-evaluator, score-normalization, langsmith-tracing, message-normalization, attachments]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-22T07:28:42.307Z
sources:
  - id: openwiki-source-74457646dd1ab81372175dfb
    resource: repo://js/src/exact.ts
  - id: openwiki-source-17fff406a15b557656abe6c0
    resource: repo://js/src/types.ts
  - id: openwiki-source-c4e0ecc58f7caefd307f814b
    resource: repo://js/src/utils.ts
  - id: openwiki-source-35431901a7364c52540cacf6
    resource: repo://python/openevals/code/base.py
  - id: openwiki-source-2802349e073a7a80e82b45b8
    resource: repo://python/openevals/exact.py
  - id: openwiki-source-7cabe090296a92425b0401ed
    resource: repo://python/openevals/llm.py
  - id: openwiki-source-3854efe1f0cd1d960a92dedd
    resource: repo://python/openevals/types.py
  - id: openwiki-source-424ce989937a1f0807026789
    resource: repo://python/openevals/utils.py
  - id: openwiki-source-f655279128c52ad3290d7858
    resource: repo://python/tests/test_exact.py
generated: { by: "openwiki/0.9.0", at: "2026-11-22T07:28:42.307Z" }
---

# Evaluator Core: Types, Runner and Result Normalization

Every evaluator in openevals, whether an exact matcher, an LLM judge, a trajectory matcher or a code checker, is a thin *scorer* wrapped by one shared runner. The runner is `_run_evaluator` / `_arun_evaluator` in `python/openevals/utils.py` and `_runEvaluator` in `js/src/utils.ts`. The scorer only has to compute a raw score. The runner does the following:

- It starts a LangSmith trace.
- It normalizes the many accepted score shapes into `EvaluatorResult` objects.
- It attaches metadata to the run.
- It logs feedback when the call happens inside a LangSmith test case.

The Python and JS packages implement the same contract separately. This page covers that contract and the helpers that sit next to it. Other pages cover what happens inside particular scorers. See [LLM-as-Judge](./llm-as-judge.md), [Messages and Attachments](../concepts/messages-and-attachments.md) and [LangSmith integration](../integrations/langsmith.md). To add your own evaluator, see [Adding an Evaluator](../workflows/adding-an-evaluator.md).

## The types

Python types live in `python/openevals/types.py`. JS types live in `js/src/types.ts`.

| Concept | Python | JS |
|---|---|---|
| Result | `EvaluatorResult` TypedDict: `key`, `score` (`float` or `bool`), `comment`, `metadata`, `source_run_id` | `EvaluatorResult`: `key`, `score` (`number` or `boolean`), optional `comment`, `metadata`, `sourceRunId` |
| Evaluator signature | `SimpleEvaluator` protocol: keyword-only `inputs=None`, `outputs`, `reference_outputs=None`, `**kwargs` | `SimpleEvaluator` function taking one params object with `inputs?`, `outputs`, `reference_outputs?` plus any extra keys |
| Async variant | `SimpleAsyncEvaluator` | Same function type, which may return a `Promise` |
| Return | `EvaluatorResult` or `list[EvaluatorResult]` | `EvaluatorResult` or `EvaluatorResult[]` |
| Scorer return shapes | untyped, handled in the runner | `SingleResultScorerReturnType` and `MultiResultScorerReturnType` |

Several design points follow from these types:

- **The result is a feedback record.** `key` is the LangSmith feedback key and `score` is a number or boolean. `comment` carries the reasoning text. `metadata` is a free-form dict. `source_run_id` (`sourceRunId` in JS) links to the run that produced the score, such as a judge call.
- **The signature is deliberately loose.** `inputs`, `outputs` and `reference_outputs` are `Any`/`unknown`, and extra keyword arguments are allowed. This lets the same callable be handed to LangSmith's `evaluate` as an evaluator, and lets individual evaluators take their own options.
- **Shared auxiliary types are defined here.** `ChatCompletionMessage`, `ChatCompletion`, `FewShotExample`, `Messages`, `ModelClient`, `MultiturnSimulationResult`, `ToolArgsMatchMode` and `ToolArgsMatchOverrides` are used by the judge, trajectory and simulator modules. `ChatCompletionMessage` has the OpenAI role/content/`tool_calls`/`tool_call_id` shape. JS also has `FlexibleChatCompletionMessage`, which makes `tool_call_id` optional on tool messages for backward compatibility.
- **Python's `RunnableLike` is deprecated.** It is kept only as a protocol with `invoke` and `ainvoke`. New code should use `langchain_core.runnables.Runnable`.

## Evaluator call path

```mermaid
sequenceDiagram
    participant Caller as Caller or LangSmith evaluate
    participant Wrapped as Wrapped evaluator
    participant Runner as _run_evaluator
    participant Trace as traceable run
    participant Scorer as scorer callable
    participant LS as LangSmith test context

    Caller->>Wrapped: outputs, reference_outputs, inputs, kwargs
    Wrapped->>Runner: run_name, scorer, feedback_key, kwargs
    Runner->>Trace: open run named run_name
    Trace->>Scorer: scorer kwargs
    Scorer-->>Trace: bool, float, tuple, or dict
    Trace-->>Runner: EvaluatorResult or list
    Runner->>Runner: copy metadata, set __ls_* keys
    opt inside a LangSmith test case
        Runner->>LS: log_feedback per result
    end
    Runner-->>Wrapped: EvaluatorResult or list
    Wrapped-->>Caller: EvaluatorResult
```

The diagram shows one evaluator call, from the public wrapper through the shared runner and the scorer to the normalized result.

The wrapped evaluator is the public function, for example `exact_match` in `python/openevals/exact.py`. It builds a zero-argument `get_score` closure over its arguments and calls `_run_evaluator(run_name="exact_match", scorer=get_score, feedback_key="exact_match")`. Because the runner may return a list, single-result evaluators unwrap it with `res[0]`. The async twin, `exact_match_async`, calls `_arun_evaluator` in the same way.

## The runner

### Python (`_run_evaluator_untyped` and `_arun_evaluator_untyped`)

`_run_evaluator` is a typed facade over `_run_evaluator_untyped`. It always passes `return_raw_outputs=False`. It also defaults `ls_framework="openevals"`. `_arun_evaluator` does the same for the async path, but it forwards `return_raw_outputs` to the untyped function.

`_run_evaluator_untyped` defines an inner function decorated with `@traceable(name=run_name)`. That function calls `scorer(**kwargs)` and then normalizes the result. The async version awaits the scorer when `asyncio.iscoroutinefunction(scorer)` is true. Otherwise it calls the scorer synchronously, so async evaluators can wrap plain scorers. After the traced call, the runner takes one of two paths:

- **Inside a LangSmith test case.** This is detected with `_TEST_CASE.get()` from `langsmith.testing._internal`, which is set by pytest's `@pytest.mark.langsmith`. The runner opens `t.trace_feedback(name=run_name)`, runs the scorer, enriches the run tree, and calls `t.log_feedback(key, score, comment)` for each result. The `inputs` and `reference_outputs` kwargs are written to the run tree as its inputs, but only when at least one of them is present.
- **Outside a test case.** The runner just runs the traced scorer and enriches the current run tree.

Raw mode (`return_raw_outputs=True`) skips normalization and feedback logging, and returns whatever the scorer produced. The LLM judge uses it when a custom `output_schema` or a `StructuredPrompt` is given. The structured dict then goes back to the caller unchanged. See [LLM-as-Judge](./llm-as-judge.md).

### JS (`_runEvaluatorUntyped`)

`_runEvaluator(runName, scorer, feedbackKey, extra, ls_framework)` calls `_runEvaluatorUntyped` with `returnRawOutputs=false`. The inner `runScorer` awaits the scorer and normalizes the result. Execution then depends on context:

- When `isInTestContext()` is true, the scorer is wrapped with `wrapEvaluator` from `langsmith/utils/jestlike`. The wrapper logs feedback for the Jest/Vitest integration.
- Otherwise it is wrapped with `traceable`.

In both cases the metadata is passed up front: `__ls_framework` (default `"openevals"`), `__ls_evaluator` (the run name) and `__ls_language: "js"`. The evaluator params go in as one `extra` object, and `extra ?? {}` is used when none is given.

JS evaluators generally read `referenceOutputs` (camelCase) from their params, as `exactMatch` does. The `SimpleEvaluator` type names the key `reference_outputs`. Check the individual evaluator's parameter names when calling it directly.

## Score return shapes

The scorer may return any of the following. The Python and JS runners accept almost the same set, with the differences noted below.

| Scorer returns | Result |
|---|---|
| `bool` or number | One `EvaluatorResult` with `key=feedback_key` and no comment or metadata. |
| Tuple or array `(score, reasoning)` | One result with `comment=reasoning`. |
| Tuple or array `(score, reasoning, metadata)` | One result with `comment` and `metadata`. |
| Dict `{key: bool or number}` | A list of results, one per key, each using that dict key as its `key`. |
| Dict `{key: {"score", "reasoning", "metadata", "source_run_id"}}` | A list of results. The nested fields fill `comment`, `metadata` and `source_run_id`. |
| Dict `{key: [score_or_dict, ...]}` (Python only) | One result per list item, all sharing that key. This is how one evaluator emits several results under a single key. |

Rules and failure behavior:

- **Tuples.** In Python, a tuple of length other than 2 or 3 raises `ValueError`. In JS, any array is read positionally: `[0]` is the score, `[1]` the reasoning and `[2]` the metadata. JS has no length check.
- **Dict values.** `_process_score` (Python) and `processScore` (JS) require a dict value to contain a `score` key. Otherwise they raise `ValueError` or `Error`. Python reads `reasoning`, `metadata` and `source_run_id`. JS reads `reasoning`, `metadata` and `sourceRunId`.
- **Dict mode ignores `feedback_key`.** The dict keys become the result keys. That is how multi-metric evaluators emit several named feedback entries from one run.
- **`source_run_id` is optional.** It is only set on the result when present, so single-result outputs like `EvaluatorResult(key="exact_match", score=True, comment=None, metadata=None)` do not carry the field. The Python exact-match tests assert this.
- **Return type shifts with the scorer.** JS encodes the shift in `EvaluationResultType<O>`: a multi-key dict scorer yields `EvaluatorResult[]`, and everything else yields `EvaluatorResult`.

## Metadata and run-tree enrichment

After the scorer finishes, `_add_metadata_and_inputs_to_run_tree` in Python reads the current run tree with `get_current_run_tree()` and does the following:

- It merges the `metadata` dict of every result into `run_tree.metadata`. For a list it merges each item. For a single dict it merges that item and swallows any exception.
- It overwrites `run_tree.inputs` with the evaluator's `inputs` and `reference_outputs` when they were supplied.
- It stamps `__ls_framework`, `__ls_evaluator` and `__ls_language` (`"python"`) on the run. These tags let LangSmith identify runs that came from openevals evaluators and from which language implementation.

Evaluator `metadata` therefore shows up in two places: on the returned `EvaluatorResult` and on the trace run. Only `key`, `score` and `comment` are sent to LangSmith through `log_feedback`. `metadata` and `source_run_id` are not forwarded to feedback.

## Message and attachment helpers

These helpers sit in the same `utils` module and are shared by the judges, trajectory evaluators and code evaluators. The messages model itself is described in [Messages and Attachments](../concepts/messages-and-attachments.md).

- **`_normalize_to_openai_messages_list`** (`_normalizeToOpenAIMessagesList`) takes `None`, one message, a list of messages, or a dict with a `messages` key. It returns a list of OpenAI-style `ChatCompletionMessage` dicts. A dict that has `role` is treated as a single message. A dict with `messages` is unwrapped. Any other dict raises an error. Python returns `[]` for `None`. JS does not.
- **`_convert_to_openai_message`** converts LangChain `BaseMessage` objects through `convert_to_openai_messages` in Python. In JS it uses `@langchain/openai`'s message-param converter, with a shim for old and new export names. In both languages it preserves the message `id` when the conversion drops it. Plain dict messages pass through in JS, but Python also runs them through the converter.
- **`_attachment_to_content_block`** turns an attachment into a provider-ready content block. A string becomes an `image_url` block. A dict with `mime_type` and `data` is mapped by MIME type: `image/*` becomes `image_url`, `application/pdf` becomes a `file` block with `filename` (default `attachment.pdf`) and `file_data`, and `audio/*` becomes `input_audio` with the base64 payload and a format. A dict with only a `type` key is passed through as a pre-formatted block. Anything else raises. MIME aliases are first canonicalized: `audio/mpeg` becomes `audio/mp3`, and `audio/wave` and `audio/x-wav` become `audio/wav`.
- **`_normalize_content_blocks`** runs blocks through `HumanMessage(...).content_blocks` (`contentBlocks` in JS) so LangChain produces its canonical cross-provider form. If that raises, the original blocks are returned unchanged.
- **`_chat_completion_messages_to_string`** (Python in `utils.py`, JS in `trajectory/utils.ts`) renders messages as XML-like text. Each message is wrapped in a `<role>` tag. Tool calls become `<tool_call>` elements with `<name>` and `<arguments>`. Tool-role messages are wrapped as `<tool_result>` with `<id>` and `<content>`.
- **`_normalize_final_app_outputs_as_string`** (`_normalizeOutputsAsString` in JS) reduces app output to a string for code evaluators. A string passes through. A dict with `content` yields that content. A dict with a non-empty `messages` list yields the last message's content. Anything else raises. Python converts the message through the OpenAI converter first. JS reads `.content` directly.

Because `_attachment_to_content_block` and the `_normalize_*` functions raise on unsupported input, the evaluator fails loudly instead of sending a malformed multimodal prompt to a judge model.

## Invariants and extension points

- A scorer must be callable with the evaluator's keyword arguments only. In Python, `_run_scorer(**kwargs)` forwards exactly the kwargs given to the runner, so scorers are usually closures that capture their arguments, as `exact_match` does.
- Scorers should raise for bad input rather than return a falsy score. Exact match raises `ValueError` when `outputs` or `reference_outputs` is `None`. The exception propagates out of the traced run and nothing is logged as feedback.
- To add an evaluator, write a scorer returning one of the shapes above, then wrap it with `_run_evaluator` and `_arun_evaluator` (or `_runEvaluator` in JS). Pick a stable `run_name` and `feedback_key`. See [Adding an Evaluator](../workflows/adding-an-evaluator.md).
- To emit several metrics at once, return a dict keyed by feedback name. To return a structured payload unmodified, use the untyped runner with `return_raw_outputs=True`, as the LLM judge does.
- The `ls_framework` argument lets wrappers built on openevals relabel the `__ls_framework` metadata.
- Exact match shows the usual per-language differences: Python compares `json.dumps(..., sort_keys=True)` strings, while JS recursively sorts keys with `localeCompare`, maps `undefined` to `null`, and compares the JSON.

## Tests

The tests that matter most for this layer are `python/tests/test_exact.py` and `js/src/tests/multimodal.test.ts`.

`python/tests/test_exact.py` asserts the full `EvaluatorResult` shape for sync and async evaluators under `@pytest.mark.langsmith`. It also calls `Client.evaluate` and `aevaluate` with the evaluators directly. That shows the evaluator signature is directly usable as a LangSmith evaluator.

The JS multimodal test covers `_attachmentToContentBlock`. Individual evaluator suites such as `test_llm.py` and `test_json.py` exercise the runner indirectly.
