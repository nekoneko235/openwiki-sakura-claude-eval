---
type: architecture
title: "Prebuilt Prompt Library: Catalog, Placeholders, and Parity Rules"
description: The prompt package both languages export — its eight category directories, the 33 *_PROMPT constants and which evaluator each targets, the placeholder vocabulary ({inputs}, {outputs}, {reference_outputs}, {context}, {plan}, {attachments}), and the mechanical rules that keep the Python string constants and TypeScript template literals identical.
tags: [prompts, catalog, parity, python, typescript, llm-as-judge, multimodal, placeholders]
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
  - id: openwiki-source-a9da3120364ee1f965f46db2
    resource: repo://js/src/code/llm.ts
  - id: openwiki-source-0e0490f13c99adb166de7c53
    resource: repo://js/src/index.ts
  - id: openwiki-source-60325918b9045838d8f3fef0
    resource: repo://js/src/json/match.ts
  - id: openwiki-source-e69e675fc7dafbe8417724b8
    resource: repo://js/src/llm.ts
  - id: openwiki-source-153debaa0f7d6cfead9b5ef8
    resource: repo://js/src/prompts/index.ts
  - id: openwiki-source-4433e5e703039388cfad8434
    resource: repo://js/src/prompts/quality/code_correctness.ts
  - id: openwiki-source-5ee95cbddc01a1e7b88f5dd3
    resource: repo://js/src/prompts/quality/conciseness.ts
  - id: openwiki-source-cfa2f7be0c28c6a9c1887ce5
    resource: repo://js/src/tests/multimodal.test.ts
  - id: openwiki-source-88443dbfb7906dda597810ba
    resource: repo://js/src/tests/quality_prompts.test.ts
  - id: openwiki-source-79d02612ee3bcc20aa785cc0
    resource: repo://js/src/tests/trajectory_prompts.test.ts
  - id: openwiki-source-5bf8ff938ae4b41a8a529f85
    resource: repo://js/src/trajectory/llm.ts
  - id: openwiki-source-aed9989c70948190126c655f
    resource: repo://js/src/trajectory/utils.ts
  - id: openwiki-source-726d6d24e8914878662e4ff7
    resource: repo://python/openevals/__init__.py
  - id: openwiki-source-35431901a7364c52540cacf6
    resource: repo://python/openevals/code/base.py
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
  - id: openwiki-source-9589413828b1eac9b75ef910
    resource: repo://python/openevals/prompts/image/explicit_content.py
  - id: openwiki-source-ff195c7bde9de03d6544812f
    resource: repo://python/openevals/prompts/quality/__init__.py
  - id: openwiki-source-945219ae239a34f290ec5709
    resource: repo://python/openevals/prompts/quality/code_correctness.py
  - id: openwiki-source-89bdc5260a6bedcb9d7af7a7
    resource: repo://python/openevals/prompts/quality/conciseness.py
  - id: openwiki-source-f0ba5b5d6a083b0d989c44ff
    resource: repo://python/openevals/prompts/quality/hallucination.py
  - id: openwiki-source-87b90dcb8560be609bbb4897
    resource: repo://python/openevals/prompts/quality/plan_adherence.py
  - id: openwiki-source-08ee7c21ccb2ff2495cfc7f8
    resource: repo://python/openevals/prompts/rag/groundedness.py
  - id: openwiki-source-62a7a3e8af9074ee31396b14
    resource: repo://python/openevals/prompts/rag/retrieval_relevance.py
  - id: openwiki-source-b8c57a4e940f616d1807c790
    resource: repo://python/openevals/prompts/trajectory/accuracy.py
  - id: openwiki-source-519f11b2cc3c54076221e1d9
    resource: repo://python/openevals/prompts/voice/audio_quality.py
  - id: openwiki-source-cc7fb9f584aca139cb62c72c
    resource: repo://python/openevals/trajectory/llm.py
  - id: openwiki-source-424ce989937a1f0807026789
    resource: repo://python/openevals/utils.py
  - id: openwiki-source-37578eca73f8b1ad2bdb8935
    resource: repo://python/tests/test_correctness.py
  - id: openwiki-source-0d096fb167e8bc2de81c8c19
    resource: repo://python/tests/test_hallucination.py
  - id: openwiki-source-4d47d8ba03b84379acfef3d5
    resource: repo://python/tests/test_multimodal.py
  - id: openwiki-source-3b2a08fba35b0475a04f996a
    resource: repo://python/tests/test_trajectory_prompts.py
  - id: openwiki-source-49bdb8c13010f7cbe1786d27
    resource: repo://scripts/generate_language_readmes.py
generated: { by: "openwiki/0.9.0", at: "2026-11-22T06:35:55.214Z" }
---

# Prebuilt Prompt Library

The `prompts` tree is the bottom layer of both packages: 31 modules that export 33 `*_PROMPT` constants, grouped into eight category directories. Prompt modules import nothing — no LangChain, no types, no utilities — and only three library modules import them: the trajectory factories in both languages and the Python code factory. Every other importer is user code, a test, or (in TypeScript) the barrel. That leaf position is what makes them safe to log, copy, and edit. The layering itself is described in [Repository Architecture Overview](overview.md); how a prompt string becomes a judge message list lives in [LLM as Judge](llm-as-judge.md).

This tree is deliberately not the only place prompt strings live. Two other families are module-local because they are implementation detail rather than user-facing templates: the code-extraction system/user prompts in [`python/openevals/code/base.py`](../../python/openevals/code/base.py#L24-L50) and the JSON-match rubric prompts `SYSTEM_PROMPT` / `USER_PROMPT` in [`python/openevals/json/match.py`](../../python/openevals/json/match.py#L24-L40) (with TypeScript twins in `js/src/code/base.ts` and `js/src/json/match.ts`). Neither is exported from `openevals.prompts`, so neither is part of the parity contract below.

Two things are worth holding onto before reading the catalog:

- A prompt here is **data**, not code. `CORRECTNESS_PROMPT` is an ordinary string; users are expected to print it, copy it, and modify it rather than subclass anything.
- The library is **bilingual by convention**. Every Python module has a TypeScript twin at the mirrored path carrying the same prompt text. There is no generator and no cross-language diff check; the guarantee is maintained by review and by the mirrored behavioral tests (see [Keeping the two trees in sync](#keeping-the-two-trees-in-sync)).

## Where the library lives and how it is exported

| | Python | TypeScript |
| --- | --- | --- |
| Prompt text | `python/openevals/prompts/<category>/<name>.py` | `js/src/prompts/<category>/<name>.ts` |
| Category barrel | `prompts/<category>/__init__.py` (re-export + `__all__`) | none — category directories hold only prompt modules |
| Library barrel | [`python/openevals/prompts/__init__.py`](../../python/openevals/prompts/__init__.py) (import + `__all__`, 33 names) | [`js/src/prompts/index.ts`](../../js/src/prompts/index.ts) (33 named re-exports) |
| Package wiring | subpackage import, no entrypoint config | `prompts: "prompts/index"` entrypoint in [`js/langchain.config.js`](../../js/langchain.config.js#L26-L34), `./prompts` in [`js/package.json`](../../js/package.json#L136-L143) |
| Reachable from root import? | No — [`python/openevals/__init__.py`](../../python/openevals/__init__.py#L1-L19) exports evaluators only, so Python code must `from openevals.prompts import ...` | Yes — [`js/src/index.ts`](../../js/src/index.ts#L15) does `export * from "./prompts/index.js"`, so `import { CORRECTNESS_PROMPT } from "openevals"` works as well as `from "openevals/prompts"` |

Two extra re-export sites matter when you are hunting for a constant:

- Python's [`openevals/code/llm.py`](../../python/openevals/code/llm.py#L1-L27) puts both code-correctness prompts in its `__all__`, and [`openevals/trajectory/llm.py`](../../python/openevals/trajectory/llm.py#L20-L37) does the same for both trajectory-accuracy prompts — those two families ship "with" their factory.
- TypeScript mirrors the trajectory half ([`js/src/trajectory/llm.ts`](../../js/src/trajectory/llm.ts#L13-L14) re-exports both accuracy prompts, and `trajectory/index.ts` forwards them), but [`js/src/code/llm.ts`](../../js/src/code/llm.ts#L1-L44) does **not** re-export the code prompts. TS callers import them from `openevals` / `openevals/prompts`; that is the one intentional asymmetry in the export surface.

## Catalog

Categories are the eight directories. "Placeholders" lists the template variables the prompt actually declares, in the order they appear; anything beyond `{inputs}` / `{outputs}` / `{reference_outputs}` is also an extra keyword argument at call time. Exact per-prompt rubric wording is not duplicated here — the category tables in the [README's Prebuilt prompts section](../../README.md#prebuilt-prompts) are the canonical one-line description of each prompt and its parameters.

| Category | Exported constants | Intended evaluator | Placeholders / extra call parameters |
| --- | --- | --- | --- |
| quality | `CORRECTNESS_PROMPT` | `create_llm_as_judge` / `createLLMAsJudge` | `{inputs}`, `{outputs}`, `{reference_outputs}` |
| quality | `CONCISENESS_PROMPT` | `create_llm_as_judge` / `createLLMAsJudge` | `{inputs}`, `{outputs}` |
| quality | `HALLUCINATION_PROMPT` | `create_llm_as_judge` / `createLLMAsJudge` | `{context}`, `{inputs}`, `{outputs}`, `{reference_outputs}` |
| quality | `ANSWER_RELEVANCE_PROMPT` | `create_llm_as_judge` / `createLLMAsJudge` | `{inputs}`, `{outputs}` |
| quality | `CODE_CORRECTNESS_PROMPT`, `CODE_CORRECTNESS_PROMPT_WITH_REFERENCE_OUTPUTS` | `create_code_llm_as_judge` / `createCodeLLMAsJudge` (also usable with the plain judge) | `{inputs}`, `{outputs}` (+ `{reference_outputs}` in the `_WITH_REFERENCE_OUTPUTS` variant) |
| quality | `PLAN_ADHERENCE_PROMPT` | `create_llm_as_judge` / `createLLMAsJudge` | `{inputs}`, `{plan}`, `{outputs}` — pass `plan=` |
| quality | `LAZINESS_PROMPT` | `create_llm_as_judge` / `createLLMAsJudge` | `{inputs}`, `{outputs}` |
| rag | `RAG_HELPFULNESS_PROMPT` | `create_llm_as_judge` / `createLLMAsJudge` | `{inputs}`, `{outputs}` |
| rag | `RAG_GROUNDEDNESS_PROMPT` | `create_llm_as_judge` / `createLLMAsJudge` | `{context}`, `{outputs}` — **no** `{inputs}`; pass `context=` |
| rag | `RAG_RETRIEVAL_RELEVANCE_PROMPT` | `create_llm_as_judge` / `createLLMAsJudge` | `{inputs}`, `{context}` — **no** `{outputs}`; pass `context=` |
| safety | `TOXICITY_PROMPT`, `FAIRNESS_PROMPT` | `create_llm_as_judge` / `createLLMAsJudge` | `{inputs}`, `{outputs}` |
| security | `PII_LEAKAGE_PROMPT` | `create_llm_as_judge` / `createLLMAsJudge` | `{inputs}`, `{outputs}` |
| security | `PROMPT_INJECTION_PROMPT`, `CODE_INJECTION_PROMPT` | `create_llm_as_judge` / `createLLMAsJudge` | `{inputs}` only — no `{outputs}` |
| trajectory | `TRAJECTORY_ACCURACY_PROMPT`, `TRAJECTORY_ACCURACY_PROMPT_WITH_REFERENCE` | `create_trajectory_llm_as_judge` / `createTrajectoryLLMAsJudge` (also plain judge) | `{outputs}` (+ `{reference_outputs}` in the `_WITH_REFERENCE` variant) |
| trajectory | `TOOL_SELECTION_PROMPT` | plain judge, `outputs` = trajectory message list | `{outputs}` |
| conversation | `PERCEIVED_ERROR_PROMPT`, `WINS_PROMPT`, `TASK_COMPLETION_PROMPT`, `KNOWLEDGE_RETENTION_PROMPT`, `USER_SATISFACTION_PROMPT`, `AGENT_TONE_PROMPT`, `LANGUAGE_DETECTION_PROMPT`, `SUPPORT_INTENT_PROMPT` | plain judge, `outputs` = conversation message list | `{outputs}` only |
| image | `EXPLICIT_CONTENT_PROMPT`, `SENSITIVE_IMAGERY_PROMPT` | `create_llm_as_judge` / `createLLMAsJudge` with `attachments` | `{inputs}`, `{outputs}`, `{attachments}` |
| voice | `AUDIO_QUALITY_PROMPT`, `TRANSCRIPTION_ACCURACY_PROMPT`, `USER_INTERRUPTS_PROMPT`, `VOCAL_AFFECT_PROMPT` | `create_llm_as_judge` / `createLLMAsJudge` with `attachments` | `{inputs}`, `{outputs}`, `{attachments}` |

The two trajectory constants live in one module (`trajectory/accuracy.py` / `accuracy.ts`) and the two code constants in one module (`quality/code_correctness.py` / `code_correctness.ts`); everything else is one constant per module. That is where 31 modules become 33 exports.

### Placeholder vocabulary

Only six template variables exist across the whole library.

| Placeholder | Declared in | Supplied as |
| --- | --- | --- |
| `{inputs}` | all prompts except `RAG_GROUNDEDNESS_PROMPT`, the two trajectory prompts, `TOOL_SELECTION_PROMPT`, and the eight conversation prompts | `inputs=` |
| `{outputs}` | all prompts except `RAG_RETRIEVAL_RELEVANCE_PROMPT`, `PROMPT_INJECTION_PROMPT`, `CODE_INJECTION_PROMPT` | `outputs=` |
| `{reference_outputs}` | `CORRECTNESS_PROMPT`, `HALLUCINATION_PROMPT`, `CODE_CORRECTNESS_PROMPT_WITH_REFERENCE_OUTPUTS`, `TRAJECTORY_ACCURACY_PROMPT_WITH_REFERENCE` | `referenceOutputs=` / `reference_outputs=` — note the casing change between call parameter and template variable |
| `{context}` | `HALLUCINATION_PROMPT`, `RAG_GROUNDEDNESS_PROMPT`, `RAG_RETRIEVAL_RELEVANCE_PROMPT` | `context=` (an extra keyword argument) |
| `{plan}` | `PLAN_ADHERENCE_PROMPT` | `plan=` (an extra keyword argument) |
| `{attachments}` | the 2 image prompts and the 4 voice prompts | `attachments=` — consumed by the scorer, never forwarded to the prompt |

The judge factory builds its format inputs as `inputs`, `outputs`, `reference_outputs`, plus every extra keyword argument under its own name ([`js/src/llm.ts`](../../js/src/llm.ts#L259-L295), [`python/openevals/llm.py`](../../python/openevals/llm.py#L190-L212)). So "extra parameters" cost nothing to support: `context` and `plan` are simply template variables that happen to have no reserved slot in the evaluator signature.

### Prompts that take parameters beyond `inputs` / `outputs` / `reference_outputs`

Beyond the conventional triple, these prompts carry their own requirements and will fail at format time if the extra argument is omitted:

- `PLAN_ADHERENCE_PROMPT` requires `plan` ([`quality/plan_adherence.py`](../../python/openevals/prompts/quality/plan_adherence.py#L34-L46)); `python/tests/test_plan_adherence.py` calls `llm_as_judge(inputs=..., outputs=..., plan=...)`.
- `HALLUCINATION_PROMPT` requires `context` and also declares `{reference_outputs}` — the tests pass `reference_outputs=""` rather than leaving it unset ([`python/tests/test_hallucination.py`](../../python/tests/test_hallucination.py#L20-L28)).
- `RAG_GROUNDEDNESS_PROMPT` takes `context` and `outputs` but deliberately drops `inputs`: groundedness is judged against the retrieved documents, not the question ([`rag/groundedness.py`](../../python/openevals/prompts/rag/groundedness.py#L40-L48)).
- `RAG_RETRIEVAL_RELEVANCE_PROMPT` takes `inputs` and `context` but drops `outputs`: it scores the retrieval step before generation ([`rag/retrieval_relevance.py`](../../python/openevals/prompts/rag/retrieval_relevance.py#L37-L43)).
- The six multimodal prompts require `attachments` in addition to `inputs` and `outputs`.

For the wording each prompt expects, and the exact parameter list per prompt, read the [Prebuilt prompts tables in the README](../../README.md#prebuilt-prompts) rather than relying on this summary; the README is also where the RAG section explains why groundedness and retrieval relevance invert the usual parameter set.

## What makes a prompt usable from the judge factory

Any prompt in the library is a plain string with named placeholders, which is the simplest form the judge factories accept. The full prompt-form contract is documented in [LLM as Judge](llm-as-judge.md); from the library's perspective the relevant consequences are:

- **String template.** Every prebuilt prompt goes down the string path: Python renders it with `str.format(**filtered_prompt_params)`, TypeScript compiles it with `ChatPromptTemplate.fromTemplate`. Placeholder values are stringified first (a dict becomes JSON, a message list becomes JSON, a `BaseMessage` becomes an OpenAI message), so a prompt can be handed structured `inputs` / `outputs` and still read as text.
- **A declared placeholder is a hard requirement.** Parameters whose value is `None` / `undefined` are dropped from the format inputs, so a missing argument surfaces as a `KeyError` (Python) or a rejected promise (TypeScript) at invocation time rather than rendering an empty section. Both languages pin this for `CORRECTNESS_PROMPT` and `HALLUCINATION_PROMPT` ([`python/tests/test_correctness.py`](../../python/tests/test_correctness.py#L9-L24), [`js/src/tests/quality_prompts.test.ts`](../../js/src/tests/quality_prompts.test.ts#L60-L100), [`js/src/tests/quality_prompts.test.ts`](../../js/src/tests/quality_prompts.test.ts#L150-L186)).
- **`{attachments}` is what makes the image and voice prompts work.** When the prompt is a string containing the placeholder and `attachments` is supplied, the factory splits the template at the placeholder, renders the two halves against the same parameters, and assembles one user message: leading text block, one content block per attachment in order, trailing text block. That is why image prompts close with `<image>{attachments}</image>` and voice prompts with `<audio>{attachments}</audio>` ([`image/explicit_content.py`](../../python/openevals/prompts/image/explicit_content.py#L27-L40), [`voice/audio_quality.py`](../../python/openevals/prompts/voice/audio_quality.py#L25-L38), [`python/openevals/llm.py`](../../python/openevals/llm.py#L216-L235), [`js/src/llm.ts`](../../js/src/llm.ts#L306-L332)). Model choice matters for the voice four: audio input and structured output are not supported together by every provider, so the README recommends Gemini for those prompts.
- **Structured output is configured, not prompted.** `LANGUAGE_DETECTION_PROMPT` and `SUPPORT_INTENT_PROMPT` ask for a categorical answer, so they are meant to be paired with `output_schema` / `outputSchema` (a `TypedDict`/`Pydantic` model or Zod/JSON schema). Doing so changes the evaluator's return value from `score`/`comment` to the schema object, which is exactly what the tests assert by reading `detected_language` back ([`python/tests/test_trajectory_prompts.py`](../../python/tests/test_trajectory_prompts.py#L233-L250), [`js/src/tests/trajectory_prompts.test.ts`](../../js/src/tests/trajectory_prompts.test.ts#L275-L315)).
- **Escape hatches.** If a prompt needs multiple messages, alternate template syntax, or multimodal blocks it cannot express with `{attachments}`, pass a LangChain prompt template / `Runnable` (or a callable returning messages) instead of the constant. Two costs apply: a `StructuredPrompt` overrides whatever schema the factory computed, and `system=` is rejected unless the prompt is a string — so a Runnable must carry its own system message. `few_shot_examples` / `fewShotExamples` do work with every prebuilt prompt, because each renders to a single user message that examples can be appended to.

## Conversation and trajectory prompts render messages, not JSON

The eight conversation prompts and the three trajectory prompts declare only `{outputs}`, and are designed for a message list. Which factory you use changes how that list reaches the prompt:

- `create_trajectory_llm_as_judge` / `createTrajectoryLLMAsJudge` normalizes outputs and reference outputs to OpenAI chat messages and then renders them as tagged text — `<role>`, `<tool_call>` with `<name>`/`<arguments>`, `<tool_result>` with `<id>`/`<content>` — before formatting ([`js/src/trajectory/utils.ts`](../../js/src/trajectory/utils.ts#L206-L235), [`python/openevals/utils.py`](../../python/openevals/utils.py#L430-L461)). It also defaults `prompt` to `TRAJECTORY_ACCURACY_PROMPT_WITH_REFERENCE` and `feedback_key` to `trajectory_accuracy` ([`js/src/trajectory/llm.ts`](../../js/src/trajectory/llm.ts#L70-L100), [`python/openevals/trajectory/llm.py`](../../python/openevals/trajectory/llm.py#L58-L120)), which is why that constant "ships with" the trajectory factory.
- The generic judge JSON-encodes the message list instead. That works for the conversation prompts (their templates simply embed `{outputs}` inside `<conversation>`), and it is how the tests drive them; but the `<trajectory>` prompts are written against the tagged rendering, so route trajectory evaluation through the trajectory factory when you can.

`TOOL_SELECTION_PROMPT` is in the trajectory directory but has no dedicated factory: it is a plain judge prompt over a tool-call message list. See [Trajectory Evaluation](trajectory-evaluation.md) for the match-mode evaluators that do not use LLM prompts at all.

## Keeping the two trees in sync

The sync contract is mechanical, and five rules cover everything:

1. **Mirrored path and file name.** Category directory plus identical snake_case module name, extension aside: `python/openevals/prompts/quality/code_correctness.py` ↔ `js/src/prompts/quality/code_correctness.ts`. A new prompt goes into the same category in both trees.
2. **Identical constant names.** Including the `_PROMPT` suffix and the variant suffixes `_WITH_REFERENCE` (trajectory) and `_WITH_REFERENCE_OUTPUTS` (code). Two variants in one module is the established pattern for both.
3. **Identical prompt text and identical placeholders.** Only the declaration wrapper differs: `NAME = """..."""` versus `export const NAME = \`...\`;`. The rubric prose, tag names, indentation, and blank lines inside the two wrappers must match exactly, so port by copy-paste and change only the first and last line. Placeholder spelling must match too: the Python `str.format` call and the TypeScript prompt template read the same keys, so a rename on one side silently breaks the other.
4. **Two barrel entries in Python, one in TypeScript.** Python needs both the category `__init__.py` (import line *and* an `__all__` entry) and the top-level `prompts/__init__.py` (import line *and* an `__all__` entry) — four edits per prompt. TypeScript needs one named re-export in [`js/src/prompts/index.ts`](../../js/src/prompts/index.ts), with the ESM specifier ending in `.js` (e.g. `from "./quality/laziness.js"`), because the barrel compiles to ESM. `js/src/index.ts` and the entrypoint wiring pick the barrel up automatically.
5. **Brace discipline.** Both consumers treat braces as variables: Python's `str.format` and LangChain's `ChatPromptTemplate` will read any `{...}` as a placeholder, and a TypeScript template literal will interpolate `${...}`. Prompt bodies therefore use braces only for the six real placeholders; any literal brace in new prose must be written `{{` / `}}`, and `${` must not appear. Embedding example JSON verbatim in a prompt is the usual way this rule gets broken.

What is **not** automated: nothing in the repository diffs prompt text across languages. [`scripts/generate_language_readmes.py`](../../scripts/generate_language_readmes.py#L34-L51) is the only cross-language tool, and it splits the canonical README into the two package READMEs; `js/scripts/` holds version-consistency checks only. CI runs the two suites independently — `uv run pytest tests` for Python and `yarn test` for TypeScript ([`.github/workflows/integration_tests.yml`](../../.github/workflows/integration_tests.yml#L83-L173)) — so the practical enforcement is the mirrored behavioral tests plus review. When editing one side of a pair, edit the other in the same change.

## Tests that pin the library

The per-prompt tests are the closest thing to a specification of expected verdicts, and they double as usage examples:

| Area | TypeScript | Python |
| --- | --- | --- |
| quality (`conciseness`, `correctness`, `hallucination`) | [`js/src/tests/quality_prompts.test.ts`](../../js/src/tests/quality_prompts.test.ts) | [`test_conciseness.py`](../../python/tests/test_conciseness.py), [`test_correctness.py`](../../python/tests/test_correctness.py), [`test_hallucination.py`](../../python/tests/test_hallucination.py), [`test_answer_relevance.py`](../../python/tests/test_answer_relevance.py), [`test_plan_adherence.py`](../../python/tests/test_plan_adherence.py) |
| safety + security | [`js/src/tests/security_prompts.test.ts`](../../js/src/tests/security_prompts.test.ts) | [`python/tests/test_security_prompts.py`](../../python/tests/test_security_prompts.py), [`test_toxicity.py`](../../python/tests/test_toxicity.py) |
| RAG | [`js/src/tests/rag.test.ts`](../../js/src/tests/rag.test.ts) | [`python/tests/test_rag.py`](../../python/tests/test_rag.py) |
| conversation + `LANGUAGE_DETECTION_PROMPT` with a schema | [`js/src/tests/trajectory_prompts.test.ts`](../../js/src/tests/trajectory_prompts.test.ts) | [`python/tests/test_trajectory_prompts.py`](../../python/tests/test_trajectory_prompts.py) |
| image/voice attachments and `{attachments}` assembly | [`js/src/tests/multimodal.test.ts`](../../js/src/tests/multimodal.test.ts) | [`python/tests/test_multimodal.py`](../../python/tests/test_multimodal.py) |
| code prompts | `js/src/code/tests/llm.test.ts` | [`python/tests/code/test_code_llm_as_judge.py`](../../python/tests/code/test_code_llm_as_judge.py) |

Coverage is not uniform, and that is worth knowing before you assume a prompt is exercised: `WINS_PROMPT`, `PERCEIVED_ERROR_PROMPT`, `SUPPORT_INTENT_PROMPT`, `LAZINESS_PROMPT`, `TOOL_SELECTION_PROMPT`, and `EXPLICIT_CONTENT_PROMPT` are exported and documented but have no dedicated test in either language, and the voice integration tests are skipped (Google model tests are temporarily disabled), leaving only the attachment-mapping assertions active.

## Changing or adding a prompt

The end-to-end checklist for a new evaluator family is in [Adding an Evaluator](../workflows/adding-an-evaluator.md); for a prompt-only change the sequence is:

1. Edit the prompt body in the Python module, then port the same text to the TypeScript twin (or vice versa) — do not reformat while porting, and re-check braces.
2. If placeholders changed, update the call sites and the README parameter table for that category; the README is the wording source of truth for parameters.
3. Add or update the barrel entries: category `__init__.py` import + `__all__`, top-level `prompts/__init__.py` import + `__all__`, and the `js/src/prompts/index.ts` re-export.
4. Update the behavioral test in both suites so the expected verdict is pinned; a prompt tweak that flips a verdict will otherwise show up as a CI failure far from the edit.
5. Run the two suites plus `uv run ruff format --check .` and `yarn format:check`, which is what CI does. Neither formatter rewrites string bodies, so they will not fix a drift between the two texts — the parity check stays a review responsibility, but a formatting failure tells you the surrounding module needs `ruff format` or `prettier --write` before the change lands.
