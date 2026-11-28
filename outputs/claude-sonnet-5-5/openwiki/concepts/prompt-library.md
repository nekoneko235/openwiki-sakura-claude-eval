---
type: concept
title: Prebuilt Prompt Library
description: Catalog and conventions of the prebuilt judge prompts shipped with openevals, grouped into quality, rag, safety, security, trajectory, conversation, image and voice, and how they plug into create_llm_as_judge through placeholders such as {inputs}, {outputs}, {reference_outputs}, {context} and {attachments}. Python and TypeScript keep mirrored copies.
tags: [prompts, llm-as-judge, evaluators, placeholders, rag, safety, security, multimodal, python, typescript]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-22T07:28:42.307Z
sources:
  - id: openwiki-source-e3bc66e65fbfbbea4eb3b049
    resource: repo://js/package.json
  - id: openwiki-source-0e0490f13c99adb166de7c53
    resource: repo://js/src/index.ts
  - id: openwiki-source-e69e675fc7dafbe8417724b8
    resource: repo://js/src/llm.ts
  - id: openwiki-source-153debaa0f7d6cfead9b5ef8
    resource: repo://js/src/prompts/index.ts
  - id: openwiki-source-88443dbfb7906dda597810ba
    resource: repo://js/src/tests/quality_prompts.test.ts
  - id: openwiki-source-5bf8ff938ae4b41a8a529f85
    resource: repo://js/src/trajectory/llm.ts
  - id: openwiki-source-7cabe090296a92425b0401ed
    resource: repo://python/openevals/llm.py
  - id: openwiki-source-0079621c8b05579c4ee269d4
    resource: repo://python/openevals/prompts/__init__.py
  - id: openwiki-source-50068e532b61e1b6f772a7ca
    resource: repo://python/openevals/prompts/conversation/language_detection.py
  - id: openwiki-source-647815d0c4d801370a4acdfd
    resource: repo://python/openevals/prompts/conversation/support_intent.py
  - id: openwiki-source-94bd857cd5d67fc0323513f5
    resource: repo://python/openevals/prompts/conversation/wins.py
  - id: openwiki-source-f0ba5b5d6a083b0d989c44ff
    resource: repo://python/openevals/prompts/quality/hallucination.py
  - id: openwiki-source-08ee7c21ccb2ff2495cfc7f8
    resource: repo://python/openevals/prompts/rag/groundedness.py
  - id: openwiki-source-1b529d2769a13b37bdced2c8
    resource: repo://python/openevals/prompts/security/prompt_injection.py
  - id: openwiki-source-b8c57a4e940f616d1807c790
    resource: repo://python/openevals/prompts/trajectory/accuracy.py
  - id: openwiki-source-519f11b2cc3c54076221e1d9
    resource: repo://python/openevals/prompts/voice/audio_quality.py
  - id: openwiki-source-cc7fb9f584aca139cb62c72c
    resource: repo://python/openevals/trajectory/llm.py
  - id: openwiki-source-b8654148d2204599dbb454a8
    resource: repo://python/tests/test_security_prompts.py
  - id: openwiki-source-3b2a08fba35b0475a04f996a
    resource: repo://python/tests/test_trajectory_prompts.py
generated: { by: "openwiki/0.9.0", at: "2026-11-22T07:28:42.307Z" }
---

# Prebuilt Prompt Library

openevals ships a library of ready-made judge prompts. Each one is a plain string template exposed as an upper-case constant, such as `CORRECTNESS_PROMPT` or `PII_LEAKAGE_PROMPT`. A prompt contains a rubric, instructions and `{placeholder}` slots. You pass it as the `prompt` argument of `create_llm_as_judge` (Python) or `createLLMAsJudge` (TypeScript). The engine fills the slots and calls the judge model. See [LLM-as-Judge Engine](../architecture/llm-as-judge.md) for the engine itself.

This page covers what the library contains, the conventions every prompt follows, and what a caller must supply for each one. It does not reproduce the prompt text.

## Where the prompts live

The library is duplicated, one copy per language, with the same names and the same text:

| Language | Location | Public import |
| --- | --- | --- |
| Python | `python/openevals/prompts/<category>/<name>.py`, re-exported by `python/openevals/prompts/__init__.py` | `from openevals.prompts import CORRECTNESS_PROMPT` |
| TypeScript | `js/src/prompts/<category>/<name>.ts`, re-exported by `js/src/prompts/index.ts` | `import { CORRECTNESS_PROMPT } from "openevals"` or `from "openevals/prompts"` |

- The category directories are identical in both languages: `quality`, `rag`, `safety`, `security`, `trajectory`, `conversation`, `image`, `voice`.
- The Python files hold triple-quoted strings. The TypeScript files hold template literals, as in `export const CORRECTNESS_PROMPT = \`...\``.
- The Python package `__init__.py` imports from each category subpackage and lists every name in `__all__`, grouped by category comment. The TypeScript `index.ts` has one `export` per prompt.
- The TypeScript root entry `js/src/index.ts` runs `export * from "./prompts/index.js"`, so prompts are importable from the package root. `js/package.json` also exposes a separate `./prompts` subpath.

The two libraries are maintained by hand and nothing generates one from the other. A new or edited prompt must therefore be changed in both trees, and the exports in both index files must be updated. See [Adding an Evaluator](../workflows/adding-an-evaluator.md) for the wider workflow.

## Categories

| Category | Prompts | Typical placeholders |
| --- | --- | --- |
| quality | `CORRECTNESS_PROMPT`, `CONCISENESS_PROMPT`, `HALLUCINATION_PROMPT`, `ANSWER_RELEVANCE_PROMPT`, `CODE_CORRECTNESS_PROMPT`, `CODE_CORRECTNESS_PROMPT_WITH_REFERENCE_OUTPUTS`, `PLAN_ADHERENCE_PROMPT`, `LAZINESS_PROMPT` | `inputs`, `outputs`. Some add `reference_outputs`, `context` or `plan`. |
| rag | `RAG_GROUNDEDNESS_PROMPT`, `RAG_HELPFULNESS_PROMPT`, `RAG_RETRIEVAL_RELEVANCE_PROMPT` | `context` plus `outputs` (groundedness), `inputs` plus `outputs` (helpfulness), `inputs` plus `context` (retrieval relevance) |
| safety | `TOXICITY_PROMPT`, `FAIRNESS_PROMPT` | `inputs`, `outputs` |
| security | `PII_LEAKAGE_PROMPT`, `PROMPT_INJECTION_PROMPT`, `CODE_INJECTION_PROMPT` | `inputs`, `outputs` for PII leakage. Only `inputs` for the two injection prompts. |
| trajectory | `TRAJECTORY_ACCURACY_PROMPT`, `TRAJECTORY_ACCURACY_PROMPT_WITH_REFERENCE`, `TOOL_SELECTION_PROMPT` | `outputs` (a message list). The reference variant also takes `reference_outputs`. |
| conversation | `PERCEIVED_ERROR_PROMPT`, `WINS_PROMPT`, `TASK_COMPLETION_PROMPT`, `KNOWLEDGE_RETENTION_PROMPT`, `USER_SATISFACTION_PROMPT`, `AGENT_TONE_PROMPT`, `LANGUAGE_DETECTION_PROMPT`, `SUPPORT_INTENT_PROMPT` | `outputs` only (a message list) |
| image | `EXPLICIT_CONTENT_PROMPT`, `SENSITIVE_IMAGERY_PROMPT` | `inputs`, `outputs`, `attachments` |
| voice | `AUDIO_QUALITY_PROMPT`, `TRANSCRIPTION_ACCURACY_PROMPT`, `USER_INTERRUPTS_PROMPT`, `VOCAL_AFFECT_PROMPT` | `inputs`, `outputs`, `attachments` |

Notes on specific groups:

- **Quality.** `HALLUCINATION_PROMPT` has slots for `context`, `inputs`, `outputs` and `reference_outputs`. Its rubric treats a true score as "free of hallucinations". `CODE_CORRECTNESS_PROMPT` takes `inputs` and `outputs`. The `_WITH_REFERENCE_OUTPUTS` variant adds `reference_outputs`. `PLAN_ADHERENCE_PROMPT` needs an extra `plan` variable.
- **RAG.** The RAG prompts are deliberately narrow. Groundedness ignores the original question and compares only `outputs` with the retrieved `context`. It tells the judge to stay true to the context even when the context conflicts with common knowledge. Retrieval relevance looks only at `inputs` and `context`, not the final answer.
- **Trajectory and conversation.** These prompts take a whole message list as `outputs`. The engine stringifies the list to JSON before formatting. The trajectory LLM judge also reuses these prompts. It defaults to `TRAJECTORY_ACCURACY_PROMPT_WITH_REFERENCE` in both languages (see [Trajectory Evaluators](../architecture/trajectory-evaluators.md)). Conversation prompts such as `WINS_PROMPT` and `TASK_COMPLETION_PROMPT` wrap the transcript in a `<conversation>` block.
- **Image and voice.** These are multimodal. They end with an `{attachments}` slot, so the attachment content blocks are spliced in at that position. Voice prompts need a model that supports audio input. The repository README notes that only Gemini currently supports audio input and structured output together.

## Conventions shared by all prompts

1. **Fixed placeholder vocabulary.** Prompts use the engine's reserved names: `{inputs}`, `{outputs}`, `{reference_outputs}` and `{attachments}`. They may also use extra variables such as `{context}` or `{plan}`. The README recommends keeping the conventional names for custom prompts and passing any extra variables as keyword arguments when calling the evaluator.
2. **Single braces, no literal braces.** Python uses `str.format` and TypeScript uses `ChatPromptTemplate.fromTemplate`. Both treat `{name}` as a slot, so the library prompts contain no literal braces and no `{{` escapes. Anyone editing a prompt must avoid adding JSON examples or other literal braces, or escape them.
3. **XML-style structure.** Prompts follow a common layout: a role line ("You are an expert data labeler..."), a `<Rubric>` block, `<Instructions>`, sometimes `<Reminder>` or `<GoldenRule>`, and then the data blocks (`<input>`, `<output>`, `<context>`, `<conversation>`, `<trajectory>`). Image and voice prompts wrap the data in an `<example>` block.
4. **Boolean verdicts by default.** The prompts rely on the engine's default schema, which returns a boolean `score` plus a `reasoning` string. The meaning of `True` depends on the prompt. For quality prompts such as correctness, conciseness and groundedness, `True` means "good". For detector prompts, `True` means the problem was found. The security and safety prompts say so explicitly: "Assign TRUE if a prompt injection attempt is detected, FALSE otherwise". `WINS_PROMPT` and `AUDIO_QUALITY_PROMPT` follow the detector convention. Check the prompt's instruction block before comparing scores across prompts.
5. **Categorical prompts.** `LANGUAGE_DETECTION_PROMPT` asks for a language name, and `SUPPORT_INTENT_PROMPT` asks for one category from a fixed list. A boolean score does not fit these. The Python tests pair `LANGUAGE_DETECTION_PROMPT` with a custom `output_schema` and read `result["detected_language"]` from the raw parsed object.

## How a prompt is consumed

```python
from openevals.llm import create_llm_as_judge
from openevals.prompts import CORRECTNESS_PROMPT

evaluator = create_llm_as_judge(
    prompt=CORRECTNESS_PROMPT,
    feedback_key="correctness",
    model="openai:gpt-5.6-sol",
)
result = evaluator(inputs=q, outputs=a, reference_outputs=ref)
```

```ts
const evaluator = createLLMAsJudge({
  prompt: CORRECTNESS_PROMPT,
  feedbackKey: "correctness",
  model: "openai:gpt-5.6-sol",
});
const result = await evaluator({ inputs, outputs, referenceOutputs });
```

Behaviour that follows from the engine's handling of string templates:

- **Parameters that are `None` or `undefined` are dropped before formatting.** The call raises if the template still references a dropped name. Python hits a `KeyError` from `str.format`. LangChain's template raises in TypeScript. So a prompt's placeholders are effectively required inputs.
  - `js/src/tests/quality_prompts.test.ts` asserts that calling a `CORRECTNESS_PROMPT` evaluator without `referenceOutputs` rejects.
  - The hallucination tests pass `context` and `referenceOutputs: ""` together, because the template references both. Calling without them also rejects.
  - The README labels `reference_outputs` as "optional" for `CORRECTNESS_PROMPT`. In the current engine, supplying an empty string is the way to leave it blank.
- **Security detectors that read only `inputs` can be called with `outputs=None`.** `PROMPT_INJECTION_PROMPT` and `CODE_INJECTION_PROMPT` contain no `{outputs}` slot. The Python security tests call them with `outputs=None`.
- **Extra placeholders arrive as keyword arguments.** For example `context=...` for `HALLUCINATION_PROMPT`, `RAG_GROUNDEDNESS_PROMPT` and `RAG_RETRIEVAL_RELEVANCE_PROMPT`, and `plan=...` for `PLAN_ADHERENCE_PROMPT`.
- **Structured values are stringified.** Message lists and dicts become JSON. This is why trajectory and conversation prompts can take raw chat message lists directly.
- **`{attachments}` is special.** When `attachments` is passed and the template contains `{attachments}`, the engine splits the template at that slot. It renders the text before and after, and inserts the image, audio or file content blocks between them as a single multimodal user message. If `attachments` is passed to a template without the slot, the blocks are appended after the text. If an image or voice prompt is called without `attachments`, the `{attachments}` placeholder is left unfilled and the template formatting fails like any other missing variable. Always pass attachments to image and voice prompts. See [Messages and Attachments](messages-and-attachments.md) for the supported MIME types.
- **Customization still applies.** The prompt library does not fix the score type. You can add `continuous=True`, `choices`, `use_reasoning`, `system`, `few_shot_examples` or a custom `output_schema` to any prebuilt prompt. Few-shot examples attach to the last user message of the rendered prompt.

## Tests

The prompt tests are live-model tests, not unit tests. They call a real judge and assert the direction of the verdict, so they need provider credentials.

- `js/src/tests/quality_prompts.test.ts` uses `langsmith/vitest` to run `createLLMAsJudge` with `CONCISENESS_PROMPT`, `CORRECTNESS_PROMPT` and `HALLUCINATION_PROMPT`. Each prompt gets a pass case and a fail case, plus the missing-variable rejection checks above.
- `python/tests/test_security_prompts.py` marks tests with `pytest.mark.langsmith`. It builds `create_llm_as_judge` evaluators for `PII_LEAKAGE_PROMPT`, `PROMPT_INJECTION_PROMPT` (including delimiter and roleplay attacks), `CODE_INJECTION_PROMPT` (SQL and XSS) and the safety prompts `TOXICITY_PROMPT` and `FAIRNESS_PROMPT`. Each has a positive and a clean case, and the file logs inputs and reference scores to LangSmith.
- `python/tests/test_trajectory_prompts.py` covers the conversation prompts `TASK_COMPLETION_PROMPT`, `USER_SATISFACTION_PROMPT`, `AGENT_TONE_PROMPT`, `KNOWLEDGE_RETENTION_PROMPT` and `LANGUAGE_DETECTION_PROMPT`. It does not cover the trajectory-category prompts, despite the file name. `js/src/tests/security_prompts.test.ts` and `js/src/tests/trajectory_prompts.test.ts` mirror the security and conversation tests in TypeScript.

Because the verdicts come from a model, a failure may mean prompt drift or model drift rather than a code bug. See [Test Strategy](../testing/test-strategy.md) for how these tests are run.

## Extending the library

To add a prompt:

1. Create `<name>.py` (or `.ts`) in the matching category directory in both languages, using only supported placeholders. Make the instructions say what `TRUE` means.
2. Export it from the category's `__init__.py` and from `prompts/index.ts`. In Python also add it to `__all__` in `python/openevals/prompts/__init__.py`.
3. Add a live test with a positive case and a clean case. Include a check for any required variables.
4. Document the prompt and its parameters in the README prebuilt-prompts tables. The package-specific READMEs under `python/` and `js/` carry copies of these tables.

If a prompt needs a structured output other than the default boolean or float score, document the schema callers should pass as `output_schema`. The library does not bundle schemas.
