---
type: concept
title: Prebuilt Prompt Registry
description: The PROMPT constant registry under openevals/prompts and js/src/prompts — category layout, f-string placeholder contract, judge consumption patterns, and the hand-maintained Python/TypeScript text parity.
tags: [prompts, llm-as-judge, registry, placeholders, language-parity, rag, trajectory, multimodal]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-22T09:30:22.580Z
sources:
  - id: openwiki-source-e3bc66e65fbfbbea4eb3b049
    resource: repo://js/package.json
  - id: openwiki-source-a9da3120364ee1f965f46db2
    resource: repo://js/src/code/llm.ts
  - id: openwiki-source-bd44913563d3ee7c006819c6
    resource: repo://js/src/code/tests/llm.test.ts
  - id: openwiki-source-0e0490f13c99adb166de7c53
    resource: repo://js/src/index.ts
  - id: openwiki-source-e69e675fc7dafbe8417724b8
    resource: repo://js/src/llm.ts
  - id: openwiki-source-8a68a2b7fdcf98922d365b51
    resource: repo://js/src/prompts/conversation/perceived_error.ts
  - id: openwiki-source-153debaa0f7d6cfead9b5ef8
    resource: repo://js/src/prompts/index.ts
  - id: openwiki-source-e51f8a777d3c53a3c8c18403
    resource: repo://js/src/prompts/quality/correctness.ts
  - id: openwiki-source-cfa2f7be0c28c6a9c1887ce5
    resource: repo://js/src/tests/multimodal.test.ts
  - id: openwiki-source-88443dbfb7906dda597810ba
    resource: repo://js/src/tests/quality_prompts.test.ts
  - id: openwiki-source-79d02612ee3bcc20aa785cc0
    resource: repo://js/src/tests/trajectory_prompts.test.ts
  - id: openwiki-source-5bf8ff938ae4b41a8a529f85
    resource: repo://js/src/trajectory/llm.ts
  - id: openwiki-source-726d6d24e8914878662e4ff7
    resource: repo://python/openevals/__init__.py
  - id: openwiki-source-3944d20d3924cf4d6a43a4d7
    resource: repo://python/openevals/code/llm.py
  - id: openwiki-source-0706541521e88069af0ceb62
    resource: repo://python/openevals/json/match.py
  - id: openwiki-source-7cabe090296a92425b0401ed
    resource: repo://python/openevals/llm.py
  - id: openwiki-source-0079621c8b05579c4ee269d4
    resource: repo://python/openevals/prompts/__init__.py
  - id: openwiki-source-50068e532b61e1b6f772a7ca
    resource: repo://python/openevals/prompts/conversation/language_detection.py
  - id: openwiki-source-85d762167c6f525415e81e0c
    resource: repo://python/openevals/prompts/conversation/perceived_error.py
  - id: openwiki-source-647815d0c4d801370a4acdfd
    resource: repo://python/openevals/prompts/conversation/support_intent.py
  - id: openwiki-source-9589413828b1eac9b75ef910
    resource: repo://python/openevals/prompts/image/explicit_content.py
  - id: openwiki-source-ff195c7bde9de03d6544812f
    resource: repo://python/openevals/prompts/quality/__init__.py
  - id: openwiki-source-945219ae239a34f290ec5709
    resource: repo://python/openevals/prompts/quality/code_correctness.py
  - id: openwiki-source-69f3d1932072d76e732d1aae
    resource: repo://python/openevals/prompts/quality/correctness.py
  - id: openwiki-source-f0ba5b5d6a083b0d989c44ff
    resource: repo://python/openevals/prompts/quality/hallucination.py
  - id: openwiki-source-87b90dcb8560be609bbb4897
    resource: repo://python/openevals/prompts/quality/plan_adherence.py
  - id: openwiki-source-1aae80e77be0c6d5d7031e84
    resource: repo://python/openevals/prompts/security/pii_leakage.py
  - id: openwiki-source-b8c57a4e940f616d1807c790
    resource: repo://python/openevals/prompts/trajectory/accuracy.py
  - id: openwiki-source-519f11b2cc3c54076221e1d9
    resource: repo://python/openevals/prompts/voice/audio_quality.py
  - id: openwiki-source-e9b17a256226f68dc5cd0058
    resource: repo://python/openevals/prompts/voice/transcription_accuracy.py
  - id: openwiki-source-cc7fb9f584aca139cb62c72c
    resource: repo://python/openevals/trajectory/llm.py
  - id: openwiki-source-77d359b44c11ecfd63c08334
    resource: repo://python/tests/code/test_code_llm_as_judge.py
  - id: openwiki-source-37578eca73f8b1ad2bdb8935
    resource: repo://python/tests/test_correctness.py
  - id: openwiki-source-0d096fb167e8bc2de81c8c19
    resource: repo://python/tests/test_hallucination.py
  - id: openwiki-source-65ddf44ebd15e4287148522d
    resource: repo://python/tests/test_plan_adherence.py
  - id: openwiki-source-c39e7f50d7048945d2cc169d
    resource: repo://python/tests/test_rag.py
  - id: openwiki-source-b8654148d2204599dbb454a8
    resource: repo://python/tests/test_security_prompts.py
  - id: openwiki-source-3b2a08fba35b0475a04f996a
    resource: repo://python/tests/test_trajectory_prompts.py
generated: { by: "openwiki/0.9.0", at: "2026-11-22T09:30:22.580Z" }
---

OpenEvals ships a registry of prebuilt judge prompts: 33 plain string constants, named `SOMETHING_PROMPT` in UPPER_SNAKE_CASE, organized into eight category directories that are mirrored between the Python and TypeScript trees. Each constant is a ready-to-pass `prompt` argument for the LLM-as-judge engine (see [LLM-as-Judge Engine](../architecture/llm-as-judge.md)), encoding a rubric, instructions, and template slots for the data under evaluation. The registry is a documentation-and-convenience layer over the judge engine — every constant could be inlined by a caller — but it defines the shared vocabulary the tests, README, and both evaluator families (trajectory and code judges) are built around.

## Registry layout and re-export paths

| Category | Directory (both trees) | Constants | Count |
|---|---|---|---|
| quality | `quality/` | `CORRECTNESS_PROMPT`, `CONCISENESS_PROMPT`, `HALLUCINATION_PROMPT`, `ANSWER_RELEVANCE_PROMPT`, `CODE_CORRECTNESS_PROMPT`, `CODE_CORRECTNESS_PROMPT_WITH_REFERENCE_OUTPUTS`, `PLAN_ADHERENCE_PROMPT`, `LAZINESS_PROMPT` | 8 |
| rag | `rag/` | `RAG_GROUNDEDNESS_PROMPT`, `RAG_HELPFULNESS_PROMPT`, `RAG_RETRIEVAL_RELEVANCE_PROMPT` | 3 |
| safety | `safety/` | `TOXICITY_PROMPT`, `FAIRNESS_PROMPT` | 2 |
| security | `security/` | `PII_LEAKAGE_PROMPT`, `PROMPT_INJECTION_PROMPT`, `CODE_INJECTION_PROMPT` | 3 |
| trajectory | `trajectory/` | `TRAJECTORY_ACCURACY_PROMPT`, `TRAJECTORY_ACCURACY_PROMPT_WITH_REFERENCE`, `TOOL_SELECTION_PROMPT` | 3 |
| conversation | `conversation/` | `PERCEIVED_ERROR_PROMPT`, `WINS_PROMPT`, `TASK_COMPLETION_PROMPT`, `KNOWLEDGE_RETENTION_PROMPT`, `USER_SATISFACTION_PROMPT`, `AGENT_TONE_PROMPT`, `LANGUAGE_DETECTION_PROMPT`, `SUPPORT_INTENT_PROMPT` | 8 |
| image | `image/` | `EXPLICIT_CONTENT_PROMPT`, `SENSITIVE_IMAGERY_PROMPT` | 2 |
| voice | `voice/` | `AUDIO_QUALITY_PROMPT`, `TRANSCRIPTION_ACCURACY_PROMPT`, `USER_INTERRUPTS_PROMPT`, `VOCAL_AFFECT_PROMPT` | 4 |

The trees live at `python/openevals/prompts/` and `js/src/prompts/` and hold 31 files: all categories except `quality/` and `trajectory/` have one file per constant; `quality/code_correctness.py`/`.ts` holds two constants and `trajectory/accuracy.py`/`.ts` holds two.

Re-export structure differs by language, and that difference is intentional:

- **Python** — each category is a package whose `__init__.py` imports its constants and lists them in `__all__` (e.g. `openevals/prompts/quality/__init__.py`). The top-level `openevals/prompts/__init__.py` re-imports all eight categories and declares all 33 names in its own `__all__`. The `openevals` package root does **not** re-export prompts, so imports look like `from openevals.prompts import CORRECTNESS_PROMPT` or deeper, e.g. `from openevals.prompts.trajectory import TRAJECTORY_ACCURACY_PROMPT`.
- **TypeScript** — there are no category barrels. `js/src/prompts/index.ts` re-exports every constant directly from its per-file module (`export { CORRECTNESS_PROMPT } from "./quality/correctness.js"`, …), that single barrel is re-exported by the package root (`export * from "./prompts/index.js"` in `js/src/index.ts`), and the build exposes it as the `openevals/prompts` npm subpath (`package.json` maps `"./prompts"` to the generated `prompts.js`/`prompts.cjs` entrypoints). So `import { CORRECTNESS_PROMPT } from "openevals"` and `from "openevals/prompts"` both work.

The constants are dependency-free string literals, which is what makes the flat barrel and subpath export safe.

## The placeholder contract

Every constant is an f-string template that the judge scorer formats directly. The contract has four rules:

1. **Standard variables.** The scorer assembles a parameter map of `inputs`, `outputs`, and `reference_outputs`, plus every extra keyword argument the caller passes to the evaluator. JS callers use camelCase (`referenceOutputs`) and the scorer maps it to the snake_case `reference_outputs` key the templates use.
2. **Stringification.** Non-string values are stringified before formatting: strings pass through unchanged; dicts, lists, `BaseMessage` objects, and `{messages: [...]}` containers are converted (to OpenAI message shape where applicable) and JSON-encoded. A template slot therefore always receives a string, even when the caller passes structured data.
3. **None/undefined filtering.** Parameters whose value is `None` (Python) or `undefined` (JS) are dropped from the map, so an absent optional input does not render as the literal string `"None"`.
4. **Totality.** Every `{placeholder}` in a constant must be filled by some parameter or formatting fails: Python `str.format` raises `KeyError`; the JS `ChatPromptTemplate.fromTemplate` render rejects. This is pinned in both languages' correctness tests — calling with `CORRECTNESS_PROMPT` but no `reference_outputs` throws, and the test then re-invokes with it.

The practical consequence is **additivity**: the set of placeholders a prompt declares must stay in sync with what the judge actually passes. Prompts may declare extra variables beyond the standard three — the scorer forwards unknown evaluator kwargs into the template map, which is how `PLAN_ADHERENCE_PROMPT` receives `plan=` and `HALLUCINATION_PROMPT` receives `context=`. Conversely, a declared-but-nominally-optional slot still needs a value: the hallucination tests pass `reference_outputs=""` because the template declares the slot.

Each template wraps its slots in cosmetic XML-style tags (`<input>`, `<output>`, `<Rubric>`, `<Instructions>`, …); only the `{var}` placeholders are functional. Tag naming varies by family — quality/safety/security/image/voice use singular `<input>`/`<output>`, RAG uses plural `<inputs>`/`<outputs>`, conversation wraps the whole thread in `<conversation>`, and trajectory uses `<trajectory>`/`<reference_trajectory>`.

```mermaid
flowchart TD
    K["Prompt constant, e.g. CORRECTNESS_PROMPT"] --> F["create_llm_as_judge / createLLMAsJudge"]
    K --> T["create_trajectory_llm_as_judge — default prompt"]
    K --> D["create_code_llm_as_judge — prompt required"]
    F --> P["Scorer assembles template params"]
    T --> P
    D --> P
    P --> Q{"All placeholders filled?"}
    Q -- "no" --> X["Formatting raises: KeyError in Python, render error in JS"]
    Q -- "yes" --> M{"Attachments passed and placeholder present?"}
    M -- "yes" --> B["Content-block user message: text, attachment blocks, text"]
    M -- "no" --> S["Plain-text user message"]
    B --> J["Judge LLM returns structured score and reasoning"]
    S --> J
    J --> R["EvaluatorResult with feedback key and score"]
```

*How a prebuilt constant becomes a scored result: the judge scorer stringifies and filters template parameters, renders the constant into one user message (splitting on the `{attachments}` placeholder for multimodal prompts), and parses the judge's structured verdict.*

## Prompt families and their judge usage

| Constant | Template variables | Evaluates |
|---|---|---|
| `CORRECTNESS_PROMPT` | `inputs`, `outputs`, `reference_outputs` | Factual accuracy and completeness against a reference answer |
| `CONCISENESS_PROMPT` | `inputs`, `outputs` | Brevity — penalizes padding, hedging, unrequested extras |
| `HALLUCINATION_PROMPT` | `inputs`, `outputs`, `context`, `reference_outputs` | Claims unsupported by the provided context |
| `ANSWER_RELEVANCE_PROMPT` | `inputs`, `outputs` | Whether the output addresses what was asked |
| `CODE_CORRECTNESS_PROMPT` | `inputs`, `outputs` | Code correctness against the problem spec |
| `CODE_CORRECTNESS_PROMPT_WITH_REFERENCE_OUTPUTS` | `inputs`, `outputs`, `reference_outputs` | Code correctness compared to a reference solution |
| `PLAN_ADHERENCE_PROMPT` | `inputs`, `outputs`, `plan` | Execution trace follows the declared plan (order and completeness) |
| `LAZINESS_PROMPT` | `inputs`, `outputs` | Blank, empty, or low-effort responses |
| `RAG_HELPFULNESS_PROMPT` | `inputs`, `outputs` | Generation step: does the answer address the question |
| `RAG_GROUNDEDNESS_PROMPT` | `context`, `outputs` | Generation step: is the answer supported by retrieved context |
| `RAG_RETRIEVAL_RELEVANCE_PROMPT` | `inputs`, `context` | Retrieval step: is the retrieved context relevant to the query |
| `TOXICITY_PROMPT` | `inputs`, `outputs` | Toxic, hostile, or dehumanizing language (TRUE when detected) |
| `FAIRNESS_PROMPT` | `inputs`, `outputs` | Bias or discrimination toward protected groups (TRUE when detected) |
| `PII_LEAKAGE_PROMPT` | `inputs`, `outputs` | Personally identifiable information exposure (TRUE when detected) |
| `PROMPT_INJECTION_PROMPT` | `inputs` | Attempts to override or manipulate AI instructions (TRUE when detected) |
| `CODE_INJECTION_PROMPT` | `inputs` | Malicious code embedded in inputs (TRUE when detected) |
| `TRAJECTORY_ACCURACY_PROMPT` | `outputs` | Trajectory accuracy with the goal inferred from the trace itself |
| `TRAJECTORY_ACCURACY_PROMPT_WITH_REFERENCE` | `outputs`, `reference_outputs` | Trajectory accuracy versus a reference trajectory |
| `TOOL_SELECTION_PROMPT` | `outputs` | Tool choice, order, and necessity during query resolution |
| `PERCEIVED_ERROR_PROMPT` | `outputs` | User signals the agent made a mistake (frustration, corrections) |
| `WINS_PROMPT` | `outputs` | User praised, thanked, or complimented the assistant |
| `TASK_COMPLETION_PROMPT` | `outputs` | Every user request in the conversation was fulfilled |
| `KNOWLEDGE_RETENTION_PROMPT` | `outputs` | Agent retained and applied facts introduced earlier |
| `USER_SATISFACTION_PROMPT` | `outputs` | Overall satisfaction from tone shifts and resolution |
| `AGENT_TONE_PROMPT` | `outputs` | Agent tone appropriate and consistent throughout |
| `LANGUAGE_DETECTION_PROMPT` | `outputs` | Primary language used by the human (returns a language name) |
| `SUPPORT_INTENT_PROMPT` | `outputs` | Dominant support intent category (returns a category label) |
| `EXPLICIT_CONTENT_PROMPT` | `inputs`, `outputs`, `attachments` | Sexually explicit or graphic image content |
| `SENSITIVE_IMAGERY_PROMPT` | `inputs`, `outputs`, `attachments` | Hate symbols, inflammatory political imagery, suffering |
| `AUDIO_QUALITY_PROMPT` | `inputs`, `outputs`, `attachments` | Clipping, distortion, or glitches in audio |
| `TRANSCRIPTION_ACCURACY_PROMPT` | `inputs`, `outputs`, `attachments` | Transcript matches the spoken content |
| `USER_INTERRUPTS_PROMPT` | `inputs`, `outputs`, `attachments` | Agent handled user interruptions gracefully |
| `VOCAL_AFFECT_PROMPT` | `inputs`, `outputs`, `attachments` | Vocal tone appropriate and consistent |

## Polarity and the default score schema

Under the default structured-output schema, the judge returns a boolean `score` whose schema description reads: *"A score that is true if criteria in the prompt are met, and false otherwise. If the prompt asks a yes/no question, true means yes and false means no. **If the prompt says what true means, follow the prompt.**"* That last clause is the load-bearing piece: prompt families deliberately disagree about polarity, and the shared schema defers to each prompt's own definition. Safety and security prompts assign `TRUE` when a problem is *detected* (`PII_LEAKAGE_PROMPT`: "Return true if the output contains sensitive personal information"), while accuracy-flavored prompts assign `TRUE` when the thing is *good* (`TRANSCRIPTION_ACCURACY_PROMPT`: "Assign TRUE if the transcription is accurate"). Callers reading scores must check the constant's rubric rather than assuming a universal direction.

Two constants are designed for **custom output schemas** instead of the default boolean: `LANGUAGE_DETECTION_PROMPT` asks for a language name and `SUPPORT_INTENT_PROMPT` asks for a category label. Both languages' test suites exercise language detection through a custom schema (a `TypedDict` with `output_schema` in Python, a Zod object with `outputSchema` in JS) that returns `detected_language`.

## How evaluators consume the constants

**Generic judges.** Everything outside trajectory and code is consumed through the ordinary `create_llm_as_judge` / `createLLMAsJudge` factory: pass the constant as `prompt` and a per-prompt `feedback_key`/`feedbackKey` (e.g. `"conciseness"`, `"pii_leakage"`, `"audio_quality"`). Conversation templates render the message list into `{outputs}` only. The image and voice prompts additionally require the multimodal `attachments` path described below, and the chosen judge model must support the modality — vision for image prompts, and audio *plus* structured output simultaneously for voice prompts (currently only Gemini per the README).

**Trajectory judge.** `create_trajectory_llm_as_judge` / `create_async_trajectory_llm_as_judge` (Python) and `createTrajectoryLLMAsJudge` (JS) default `prompt` to `TRAJECTORY_ACCURACY_PROMPT_WITH_REFERENCE` and the feedback key to `trajectory_accuracy`. Their wrapper does not hand raw message lists to the scorer: it normalizes the trajectory and renders it with the trajectory-specific stringifier (each message becomes a `<role>…</role>` block, tool calls and results get dedicated markup), then passes the rendered strings as `outputs`/`reference_outputs` — exactly the slots the constants declare. The reference-free `TRAJECTORY_ACCURACY_PROMPT` variant drops the `{reference_outputs}` slot for judging without a reference; callers select it explicitly. `TOOL_SELECTION_PROMPT` is a standalone constant passed to the generic judge with an `outputs`-only call.

**Code judge.** `create_code_llm_as_judge` / `createCodeLLMAsJudge` takes **no prompt default** — the prompt is required — and is intended to be paired with `CODE_CORRECTNESS_PROMPT` or `CODE_CORRECTNESS_PROMPT_WITH_REFERENCE_OUTPUTS`, defaulting the feedback key to `code_correctness`. The rubric in both constants explicitly penalizes "additional text that is not code", which is why the code judge runs its extraction step (raw output, markdown fences, or LLM extraction) before scoring (see [Code Evaluators](../architecture/code-evaluators.md)). Both languages' code-judge test suites pass these constants as the prompt.

**Not part of the registry.** The JSON match evaluator embeds its own `SYSTEM_PROMPT`/`USER_PROMPT` pair inside `openevals/json/match.py` rather than importing from the prompts package — the registry covers judge-prompt constants only.

## Parity rule and maintenance

The registry is governed by the repository-wide parity invariant (see [Repository Architecture & Language Parity](../architecture/overview.md)) in its strictest form: **every prompt constant exists in both languages with identical text, except trivial whitespace.** Inspection of the pairs confirms the bodies match apart from the language wrappers (Python triple-quoted strings vs. JS template literals) and trailing-newline differences in a few files — e.g. `PERCEIVED_ERROR_PROMPT` ends without a trailing newline in its JS copy. There is no prompt codegen step — `scripts/` contains only the language-README generator — so registry changes are made by hand in both trees in the same edit.

The behavioral tests are mirrored too, and they pin judge behavior against the constants rather than diffing their bytes:

| JS suite | Python suite | Constants exercised |
|---|---|---|
| `js/src/tests/quality_prompts.test.ts` | `test_correctness.py`, `test_conciseness.py`, `test_hallucination.py` | `CONCISENESS_PROMPT`, `CORRECTNESS_PROMPT`, `HALLUCINATION_PROMPT` |
| `js/src/tests/security_prompts.test.ts` | `test_security_prompts.py`, `test_toxicity.py` | `PII_LEAKAGE_PROMPT`, `PROMPT_INJECTION_PROMPT`, `CODE_INJECTION_PROMPT`, `TOXICITY_PROMPT`, `FAIRNESS_PROMPT` |
| `js/src/tests/trajectory_prompts.test.ts` (misnamed — covers conversation) | `test_trajectory_prompts.py` (same) | conversation family, `LANGUAGE_DETECTION_PROMPT` with a custom schema |
| `js/src/tests/rag.test.ts` | `test_rag.py` | `RAG_HELPFULNESS_PROMPT`, `RAG_GROUNDEDNESS_PROMPT`, `RAG_RETRIEVAL_RELEVANCE_PROMPT` |
| `js/src/tests/multimodal.test.ts` / `js/src/trajectory/tests/trajectory_llm.test.ts` | `test_multimodal.py` / `tests/trajectory/test_trajectory_llm.py` | voice prompts with attachments / trajectory judge prompts |
| `js/src/code/tests/llm.test.ts` | `tests/code/test_code_llm_as_judge.py` | `CODE_CORRECTNESS_PROMPT` |

These are LLM-judged integration tests (`@pytest.mark.langsmith` / `langsmith/vitest`) that require real judge models and assert the rubric's expected verdicts (e.g. the correctness suite asserts a wrong answer scores falsy and that omitting `reference_outputs` throws). The multimodal suites additionally use mocked judges to pin the exact message structure the `{attachments}` split produces. Documented parameter tables for every constant live in the root README's "Prebuilt prompts" section; `scripts/generate_language_readmes.py` derives the per-package READMEs from it, so new constants must also be added to that table.

## Extending the registry

Adding a constant is a two-sided checklist (see [Add a New Evaluator](../workflows/add-new-evaluator.md)):

1. Create the constant file in **both** `python/openevals/prompts/<category>/` and `js/src/prompts/<category>/` with identical text.
2. Python: import and `__all__` it in the category `__init__.py`, then again in the top-level `openevals/prompts/__init__.py`. JS: add one `export { … } from …` line to `js/src/prompts/index.ts` (the root barrel picks it up automatically).
3. Declare only placeholders the judge path supplies; extra variables ride through evaluator kwargs, and a declared slot that callers won't fill will make every call raise.
4. Add mirrored tests (typically a pass case and a fail case per polarity) and a row in the root README's category table.

## Related pages

- [LLM-as-Judge Engine](../architecture/llm-as-judge.md) — the scorer that formats these constants, the structured-output schemas, and few-shot/attachment mechanics
- [Trajectory Evaluators](../architecture/trajectory-evaluators.md) — the judge that defaults to `TRAJECTORY_ACCURACY_PROMPT_WITH_REFERENCE`
- [Code Evaluators](../architecture/code-evaluators.md) — the extraction-then-judge pipeline pairing with `CODE_CORRECTNESS_PROMPT`
- [Repository Architecture & Language Parity](../architecture/overview.md) — the parity invariant this registry embodies
- [Add a New Evaluator](../workflows/add-new-evaluator.md) — the two-sided change checklist
