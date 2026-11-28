---
type: architecture
title: "Python/TypeScript Parity: Naming, Async, and Capability Gaps"
description: "Translation reference between the Python and TypeScript packages: symbol-by-symbol mapping of public factories and options, the snake_case/camelCase rules (including prompt placeholders that stay snake_case), the two async conventions, packaging differences between Python extras and JS optional-dependency subpath exports, and the capabilities that exist in only one language."
tags: [parity, naming, async, packaging, python, typescript, reference]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-22T06:35:55.214Z
sources:
  - id: openwiki-source-9daafdaa244fcf7646dfc20e
    resource: repo://js/langchain.config.js
  - id: openwiki-source-e3bc66e65fbfbbea4eb3b049
    resource: repo://js/package.json
  - id: openwiki-source-996ae130fc66ee70b5f6b533
    resource: repo://js/scripts/bump-version.js
  - id: openwiki-source-3ee9b13efd49305da249b47d
    resource: repo://js/scripts/check-version.js
  - id: openwiki-source-87742a50fa011718f6bfe303
    resource: repo://js/src/code/e2b/execution.ts
  - id: openwiki-source-f2963889d29594ab74b209c6
    resource: repo://js/src/code/e2b/typescript.ts
  - id: openwiki-source-a9da3120364ee1f965f46db2
    resource: repo://js/src/code/llm.ts
  - id: openwiki-source-2b6420ce2922dfc65286f835
    resource: repo://js/src/code/typescript.ts
  - id: openwiki-source-74457646dd1ab81372175dfb
    resource: repo://js/src/exact.ts
  - id: openwiki-source-0e0490f13c99adb166de7c53
    resource: repo://js/src/index.ts
  - id: openwiki-source-60325918b9045838d8f3fef0
    resource: repo://js/src/json/match.ts
  - id: openwiki-source-e69e675fc7dafbe8417724b8
    resource: repo://js/src/llm.ts
  - id: openwiki-source-e51f8a777d3c53a3c8c18403
    resource: repo://js/src/prompts/quality/correctness.ts
  - id: openwiki-source-b6269ab2afc11cabf0cdfd9e
    resource: repo://js/src/simulators/multiturn.ts
  - id: openwiki-source-2294dc193c829f51437dd04c
    resource: repo://js/src/string/embedding_similarity.ts
  - id: openwiki-source-d1fc129f818d14cf4d3259a7
    resource: repo://js/src/string/levenshtein.ts
  - id: openwiki-source-17fff406a15b557656abe6c0
    resource: repo://js/src/types.ts
  - id: openwiki-source-c4e0ecc58f7caefd307f814b
    resource: repo://js/src/utils.ts
  - id: openwiki-source-726d6d24e8914878662e4ff7
    resource: repo://python/openevals/__init__.py
  - id: openwiki-source-35431901a7364c52540cacf6
    resource: repo://python/openevals/code/base.py
  - id: openwiki-source-aa3811ee11363f49ff00d999
    resource: repo://python/openevals/code/e2b/execution.py
  - id: openwiki-source-97b282443c60a5976621cb23
    resource: repo://python/openevals/code/e2b/pyright.py
  - id: openwiki-source-3944d20d3924cf4d6a43a4d7
    resource: repo://python/openevals/code/llm.py
  - id: openwiki-source-a5acae1c67ee6497d2802a52
    resource: repo://python/openevals/code/mypy.py
  - id: openwiki-source-b10cc0869766ffe474969536
    resource: repo://python/openevals/code/pyright.py
  - id: openwiki-source-2802349e073a7a80e82b45b8
    resource: repo://python/openevals/exact.py
  - id: openwiki-source-cb1c4dac8e80e65446606006
    resource: repo://python/openevals/graph/__init__.py
  - id: openwiki-source-62add2f65ec581c8012d1b1f
    resource: repo://python/openevals/json/__init__.py
  - id: openwiki-source-0706541521e88069af0ceb62
    resource: repo://python/openevals/json/match.py
  - id: openwiki-source-7cabe090296a92425b0401ed
    resource: repo://python/openevals/llm.py
  - id: openwiki-source-69f3d1932072d76e732d1aae
    resource: repo://python/openevals/prompts/quality/correctness.py
  - id: openwiki-source-5183258802b8a4ebaf5c7dc1
    resource: repo://python/openevals/simulators/multiturn.py
  - id: openwiki-source-9f94564e7152a20fb0408d34
    resource: repo://python/openevals/string/embedding_similarity.py
  - id: openwiki-source-3854efe1f0cd1d960a92dedd
    resource: repo://python/openevals/types.py
  - id: openwiki-source-424ce989937a1f0807026789
    resource: repo://python/openevals/utils.py
  - id: openwiki-source-e8ccc4222c6775a30580b26e
    resource: repo://python/pyproject.toml
  - id: openwiki-source-23775c3de52f3ab95a13cb8b
    resource: repo://README.md
  - id: openwiki-source-49bdb8c13010f7cbe1786d27
    resource: repo://scripts/generate_language_readmes.py
generated: { by: "openwiki/0.9.0", at: "2026-11-22T06:35:55.214Z" }
---

# Python/TypeScript Parity: Naming, Async, and Capability Gaps

OpenEvals ships two packages that track each other closely but not identically: `python/pyproject.toml` publishes `openevals` for Python, and `js/package.json` publishes `openevals` for TypeScript. Almost every evaluator has a counterpart in the other language, and the *behavior* of those counterparts is meant to be the same — the prompt texts are byte-identical, the JSON-match flattening rules match, and the code-extraction strategies are implemented the same way on both sides. What differs is the surface: symbol names, casing, how async is expressed, and what the packaging lets you import. This page is the translation table for moving work between the two, plus the list of places where the translation simply does not exist.

Read the details of each capability in the sibling pages — [LLM-as-Judge](llm-as-judge.md), [Code Evaluation](code-evaluation.md), [Graph Evaluators](graph-evaluators.md) — and read this page for how to say the same thing in the other language.

## What each package exports by default

The two barrels are not symmetric. Python's top-level `openevals/__init__.py` re-exports exactly eight symbols — the exact-match pair, the LLM-as-judge pair, and the two trajectory pairs (match evaluator and LLM judge), each sync and async:

```python
from .exact import exact_match, exact_match_async
from .llm import create_llm_as_judge, create_async_llm_as_judge
from .trajectory import (
    create_trajectory_match_evaluator, create_async_trajectory_match_evaluator,
    create_trajectory_llm_as_judge, create_async_trajectory_llm_as_judge,
)
```

Everything else in Python is reached through a submodule: `openevals.json`, `openevals.string`, `openevals.simulators`, `openevals.prompts`, `openevals.code.*`, `openevals.types`, `openevals.utils`, and the experimental `openevals.graph`.

TypeScript inverts that. `js/src/index.ts` re-exports nearly the whole library from one entrypoint — `exactMatch`, `createEmbeddingSimilarityEvaluator`, `levenshteinDistance`, `createJsonMatchEvaluator`, `createLLMAsJudge`, `createCodeLLMAsJudge`, the simulators, the prompt constants, the trajectory helpers, and the shared types — and deliberately omits the two code-checker families, which you can only reach through subpath exports. So a Python `from openevals import X` translates to `import { x } from "openevals"` for only a small slice of Python's surface; for JSON matching, string metrics, simulators, and prompts the Python import path goes through a *submodule* while the TypeScript import path is the package root.

A consequence worth internalizing: a symbol being importable from the Python top level says nothing about whether its TypeScript twin is in `js/src/index.ts`, and vice versa. Check both barrels before assuming a translation exists.

## Capability mapping

The table below is derived from the actual exports, not from the README's intent. "Python symbol(s)" lists the sync and async forms together; TypeScript has no async variants (see [Async conventions](#async-conventions)).

| Capability | Python symbol(s) | TypeScript symbol(s) | Notable signature differences |
|---|---|---|---|
| Exact match | `exact_match`, `exact_match_async` (top-level `openevals`) | `exactMatch` | Both require `outputs` and a reference at runtime and throw when either is missing — Python's `reference_outputs` is a required keyword, while TypeScript declares `referenceOutputs?: unknown` and rejects it inside the scorer. Both deep-compare via key-sorted JSON; Python's error text says `reference_outputs`, TypeScript's says `referenceOutputs`. |
| Levenshtein similarity | `levenshtein_distance`, `levenshtein_distance_async` (`openevals.string`) | `levenshteinDistance` (package root) | Python does not re-export it from `openevals`, so the import path differs even though the algorithm is identical. |
| Embedding similarity | `create_embedding_similarity_evaluator`, `create_async_embedding_similarity_evaluator` (`openevals.string`) | `createEmbeddingSimilarityEvaluator` | Python takes `model: str = "openai:text-embedding-3-small"` and calls `init_embeddings(model)` per invocation; TypeScript requires an `embeddings: Embeddings` instance and has no model-string option. Both share `algorithm`/`"cosine" \| "dot_product"` with cosine default. |
| LLM-as-judge | `create_llm_as_judge`, `create_async_llm_as_judge` | `createLLMAsJudge` | Python is keyword-only (`*`) with `output_schema` accepting a dict, Pydantic model, or TypedDict; TypeScript takes one options object, `outputSchema` accepting a JSON schema record or a Zod object, and declares overloads so the return type is `EvaluatorResult` when no schema is given and a raw `Record<string, unknown>` when one is. TypeScript also injects `{ strict: true }` into `withStructuredOutput` when the schema declares `strict` and the caller passed no options — Python has no such propagation. |
| Structured-output (JSON) match | `create_json_match_evaluator`, `create_async_json_match_evaluator` (`openevals.json`), plus exported `SYSTEM_PROMPT` / `USER_PROMPT` | `createJsonMatchEvaluator` | Option names are camelCase; the two prompt constants are module-private in TypeScript (`const SYSTEM_PROMPT`), so Python users can retemplate the judge prompt and TypeScript users cannot. The rubric/judge cross-validation exists in both with slightly different messages. |
| Trajectory match | `create_trajectory_match_evaluator`, `create_async_trajectory_match_evaluator` | `createTrajectoryMatchEvaluator` | Same four modes (`strict`, `unordered`, `subset`, `superset`) and same `tool_args_match_mode`/`toolArgsMatchMode` values; the option names are camelCase in TypeScript (`trajectoryMatchMode`, `toolArgsMatchOverrides`). The per-tool override value shape is the same three forms (mode string, list of keys, matcher callable), but only the TypeScript matcher may return a `Promise<boolean>`. |
| Trajectory LLM-as-judge | `create_trajectory_llm_as_judge`, `create_async_trajectory_llm_as_judge` | `createTrajectoryLLMAsJudge` | Both default `feedback_key`/`feedbackKey` to `trajectory_accuracy` and the prompt to `TRAJECTORY_ACCURACY_PROMPT_WITH_REFERENCE`. Python declares `system` explicitly; TypeScript inherits it from the shared scorer params type. |
| Code LLM-as-judge | `create_code_llm_as_judge`, `create_async_code_llm_as_judge` (`openevals.code.llm`) | `createCodeLLMAsJudge` (package root) | Python keeps the full prompt union (`str \| Runnable \| Callable`), takes `judge: BaseChatModel`, and passes that same object down as the base code evaluator's `client` — so one `judge` serves both judging and `code_extraction_strategy="llm"` extraction. It exposes no `output_schema`. TypeScript's `CodeLLMAsJudgeConfig` is `Omit<Parameters<typeof createLLMAsJudge>[0], "prompt">` plus extraction options, so `judge`, `outputSchema`, `structuredOutputOptions`, `fewShotExamples`, and `choices` all pass through, but it adds a *separate* `client` field for extraction and narrows `prompt` to a plain `string`. Both default `feedback_key`/`feedbackKey` to `code_correctness` and run name `code_llm_as_judge`. |
| Pyright type check (host CLI) | `create_pyright_evaluator`, `create_async_pyright_evaluator` (`openevals.code.pyright`) | — | Python-only; requires the `pyright` CLI on `PATH` and accepts `pyright_cli_args`. Ignores `reportMissingImports` diagnostics. |
| Mypy type check (host CLI) | `create_mypy_evaluator`, `create_async_mypy_evaluator` (`openevals.code.mypy`) | — | Python-only; requires `mypy` on `PATH` and accepts `mypy_cli_args` (with a non-empty default flag set). |
| TypeScript type check (in-process) | — | `createTypeScriptEvaluator` (`openevals/code/typescript` only) | TypeScript-only; uses the `typescript` compiler API on a temp file and requires `typescript` installed as a *dependency* (it is an optional peer). |
| Sandboxed Pyright | `create_e2b_pyright_evaluator`, `create_async_e2b_pyright_evaluator` (`openevals.code.e2b.pyright`) | — | Python-only; takes a `Sandbox`/`AsyncSandbox`, installs imports and Pyright, writes `outputs.py`. |
| Sandboxed TypeScript check | — | `createE2BTypeScriptEvaluator` (`openevals/code/e2b`) | TypeScript-only; writes `outputs.ts`, installs imports, runs `check_typescript.js`. |
| Sandboxed execution | `create_e2b_execution_evaluator`, `create_async_e2b_execution_evaluator` (`openevals.code.e2b.execution`) | `createE2BExecutionEvaluator` (`openevals/code/e2b`) | Python exposes `execution_command` (default `"python"`) and `environment_variables`; TypeScript exposes `environmentVariables` but no command option — it always runs `npx tsx outputs.ts`. Both report `feedback_key`/`feedbackKey` `execution_succeeded`. |
| Multiturn simulation | `run_multiturn_simulation`, `run_multiturn_simulation_async`, `create_llm_simulated_user`, `create_async_llm_simulated_user` (`openevals.simulators`) | `runMultiturnSimulation`, `createLLMSimulatedUser` (package root) | Parameter casing and callable shapes differ — see [Multiturn and result-shape differences](#multiturn-and-result-shape-differences). |
| Prompt library | `openevals.prompts` (plus per-category submodules) | `openevals` or `openevals/prompts` | Same constant names and same prompt text; only the import path and the language-specific default model strings differ. |
| Graph evaluators (experimental) | `openevals.graph`: `Run`, `Thread`, `Trajectory`, `Example`, `node`, `LLM`, `DecisionModel`, `Noul`, `Score`, `Choice`, `Graph` | — | Python-only DSL; see [Graph Evaluators](graph-evaluators.md). |
| Shared result/type surface | `openevals.types`: `EvaluatorResult`, `SimpleEvaluator`, `SimpleAsyncEvaluator`, `ModelClient`, `ChatCompletionMessage`, `FewShotExample`, `MultiturnSimulationResult` | `openevals/types` (also re-exported from the root) | Field-name and protocol differences below. |

## Parameter-name translations

Casing is mechanical on the evaluator *call surface*: the TypeScript side is camelCase, the Python side is snake_case, and the two call shapes differ (Python is keyword-only; TypeScript passes one object).

| Python | TypeScript | Notes |
|---|---|---|
| `outputs` | `outputs` | Unchanged; the only required argument in either language. |
| `inputs` | `inputs` | Unchanged. |
| `reference_outputs` | `referenceOutputs` | See the placeholder exception below. |
| `feedback_key` | `feedbackKey` | Selects the `EvaluatorResult.key`. |
| `use_reasoning` | `useReasoning` | Defaults to `True` / `true` in both. |
| `few_shot_examples` | `fewShotExamples` | Same `FewShotExample` shape minus the casing. |
| `code_extraction_strategy` | `codeExtractionStrategy` | `"none" \| "llm" \| "markdown_code_blocks"`. |
| `code_extractor` | `codeExtractor` | Mutually exclusive with a non-`"none"` strategy in both. |
| `structured_output_kwargs` | `structuredOutputOptions` | Not a pure rename: Python splats a `dict` into `with_structured_output(**kwargs)`; TypeScript takes a typed `Omit<StructuredOutputMethodOptions<false>, "includeRaw">`. |
| `output_schema` | `outputSchema` | Python also accepts Pydantic models and TypedDicts; TypeScript also accepts Zod objects (converted with `toJsonSchema`). |
| `list_match_mode` | `listMatchMode` | JSON match only. |
| `exclude_keys` / `list_aggregator` / `aggregator` / `rubric` | `excludeKeys` / `listAggregator` / `aggregator` / `rubric` | JSON match only; `aggregator` is the one unchanged name. |
| `max_turns` / `trajectory_evaluators` / `stopping_condition` / `thread_id` / `reference_outputs` | `maxTurns` / `trajectoryEvaluators` / `stoppingCondition` / `threadId` / `referenceOutputs` | Simulation only. |
| `sandbox_project_directory` / `environment_variables` | `sandboxProjectDirectory` / `environmentVariables` | E2B only. |
| `fixed_responses` | `fixedResponses` | Simulated-user factory. |
| `pyright_cli_args` / `mypy_cli_args` | — | No TypeScript counterpart; the checkers themselves are Python-only. |
| `judge`, `model`, `system`, `continuous`, `choices` | `judge`, `model`, `system`, `continuous`, `choices` | Unchanged names across the LLM-as-judge family. The `judge` type is wider in Python (`ModelClient \| BaseChatModel` in `create_llm_as_judge`, `BaseChatModel` in the code judge); TypeScript accepts `ModelClient \| BaseChatModel` in the judge factory and `BaseChatModel` only for `createCodeLLMAsJudge`'s `client`. |

**The one exception to camelCasing: prompt template variables.** A prompt string is a template whose placeholders are part of the *prompt contract*, not part of the host language's API. So the TypeScript judge still formats `{inputs}`, `{outputs}`, and `{reference_outputs}` — and still passes `reference_outputs` into a dictionary prompt parameter map and into callable prompts — even though the evaluator itself is invoked with `referenceOutputs`. This is what keeps the prebuilt prompt constants identical between `python/openevals/prompts/**` and `js/src/prompts/**`. If you camelCase a placeholder, prebuilt prompts stop filling in on one side.

There is one wart to know about when writing typed wrappers: the shared `SimpleEvaluator` type in `js/src/types.ts` still declares its parameter as `reference_outputs`, while every concrete TypeScript evaluator destructures `referenceOutputs`. Trust the concrete evaluators (and the tests) over the shared type alias.

## Async conventions

Python expresses sync and async as two parallel APIs with distinct names; TypeScript expresses everything as one always-async API. Neither convention is derivable from the other, so the translation is mechanical in exactly one direction.

**Python.** A factory gets `async` inserted immediately after `create_`, and a directly-invoked evaluator gets an `_async` suffix:

- factories: `create_llm_as_judge` → `create_async_llm_as_judge`, `create_json_match_evaluator` → `create_async_json_match_evaluator`, `create_e2b_pyright_evaluator` → `create_async_e2b_pyright_evaluator`, and the same for every other factory in the package;
- direct evaluators: `exact_match` → `exact_match_async`, `levenshtein_distance` → `levenshtein_distance_async`;
- runner: `run_multiturn_simulation` → `run_multiturn_simulation_async`.

This is not a thin alias layer: the sync and async paths are separately implemented, down to `_run_evaluator` versus `_arun_evaluator`, `_create_llm_as_judge_scorer` versus `_create_async_llm_as_judge_scorer`, and `_create_base_code_evaluator` versus `_create_async_base_code_evaluator` (which `ainvoke`s the extraction model and awaits an awaitable `code_extractor` or scorer). A behavior change must therefore be made twice in Python, and sync/async test files are split accordingly (`python/tests/test_llm.py` and `python/tests/test_llm_async.py`, for example). When a judge is a bare OpenAI client, the async evaluator needs `AsyncOpenAI` rather than `OpenAI`.

**TypeScript.** There are no `createAsync*` symbols anywhere in `js/src`. Every evaluator is an `async` function that returns a `Promise` — `exactMatch`, `levenshteinDistance`, `createEmbeddingSimilarityEvaluator`'s returned evaluator, `runMultiturnSimulation` — and callers simply `await`. Translating a Python async evaluator to TypeScript therefore means using the *same* symbol name as the sync one.

```mermaid
flowchart TD
    A["capability you need in TypeScript"] --> B{"generated TypeScript to type-check?"}
    B -- yes --> C["import from openevals/code/typescript"]
    C --> D["install typescript as a dependency"]
    B -- no --> E{"code to run inside a sandbox?"}
    E -- yes --> F["import from openevals/code/e2b"]
    F --> G["install @e2b/code-interpreter"]
    E -- no --> H["import from openevals"]
    H --> I["core dependencies only"]
```

Which TypeScript entrypoint a capability requires, and the extra install each one implies. In Python the same capability split exists, but it is expressed as module paths plus extras rather than separate entrypoints.

## Packaging-level differences

Both packages gate optional functionality, but they gate it at different layers, which changes what a user can even write down.

**Python gates by module plus extras.** Optional dependencies are declared in `[project.optional-dependencies]`: `e2b-code-interpreter` (for the sandboxed evaluators) and `typesafe` (for `typesafe:` decision models in `openevals.graph`). Because `openevals.code.e2b.pyright` and its siblings import `e2b_code_interpreter` at module scope, the extra is effectively required before the import succeeds at all — the failure is an `ImportError` at import time, not a helpful runtime message. `openevals.graph` is the exception that does the right thing: it imports `langchain_typesafe` lazily inside `DecisionModel._decision_model()` and raises an `ImportError` telling you to `pip install "openevals[typesafe]"`. The host CLI checkers (`pyright`, `mypy`) are not extras at all — they are external binaries you must put on `PATH` yourself.

**TypeScript gates by subpath export.** `js/langchain.config.js` builds the package with an explicit `entrypoints` map (`index`, `code/typescript`, `code/e2b`, `llm`, `prompts`, `types`, `utils`) and lists `code/typescript` and `code/e2b` in `requiresOptionalDependency`, so those entrypoints are built in a mode where their optional packages stay external rather than bundled. `js/package.json` mirrors the map with subpath `exports`, and `typescript` is declared an *optional* peer dependency (`peerDependenciesMeta`). `@e2b/code-interpreter` is only a devDependency, so a user who imports `openevals/code/e2b` must install it themselves.

The practical difference for a translator:

| | Python | TypeScript |
|---|---|---|
| Optional sandbox support | `pip install openevals[e2b-code-interpreter]`, then `from openevals.code.e2b.pyright import ...` | `npm install @e2b/code-interpreter`, then `import ... from "openevals/code/e2b"` |
| Optional checker | install the `pyright`/`mypy` CLI on `PATH`; import is ungated | `npm install typescript`, then `import ... from "openevals/code/typescript"` |
| Optional decision models | `pip install openevals[typesafe]`, lazily imported | no counterpart (no graph evaluators) |
| Failure mode when missing | `ImportError` at import (sandbox), or a lazy `ImportError` with install advice (graph) | module resolution failure for the subpath, or a missing-peer warning at install |

One more packaging asymmetry that bites release work: the TypeScript package carries its version in two places and enforces it. `js/src/index.ts` exports `__version__`, and `js/scripts/check-version.js` fails the release if it disagrees with `package.json` (`bump-version.js` rewrites both). The Python package has no `__version__` in `openevals/__init__.py`; `python/pyproject.toml` is the only source of truth.

## Multiturn and result-shape differences

The simulation family is where casing is not the only translation — the callable shapes differ too.

- **Python**: `run_multiturn_simulation(*, app, user, max_turns, trajectory_evaluators, stopping_condition, reference_outputs, thread_id)`. `app` is called positionally with the message plus `thread_id=`; a callable `user` is called with the trajectory plus `thread_id=` and `turn_counter=`; a `stopping_condition` receives `(trajectory, turn_counter=...)`. The result is a `MultiturnSimulationResult` TypedDict with keys `trajectory` and `evaluator_results`.
- **TypeScript**: `runMultiturnSimulation({ app, user, maxTurns, trajectoryEvaluators, stoppingCondition, referenceOutputs, threadId })`. Every callback takes a single named-parameter object: `app` receives `{ inputs, threadId }`, a callable `user` receives `{ trajectory, turnCounter, threadId }`, and `stoppingCondition` receives `{ trajectory, turnCounter, threadId }`. The result is `{ trajectory, evaluatorResults }`.

The single-object-vs-keyword split is the same everywhere in the package, but here it also changes *how many arguments* each callback receives, so a ported simulation needs its callbacks rewritten rather than merely renamed.

Two result-shape translations apply across every evaluator:

- `EvaluatorResult.source_run_id` (Python) ↔ `EvaluatorResult.sourceRunId` (TypeScript), emitted only when a per-key scorer reports a source run.
- `metadata` keys passed to LangSmith are identical except for the language tag: `__ls_framework`, `__ls_evaluator`, and `__ls_language` set to `"python"` or `"js"`. Dashboards that filter on `__ls_language` will see two distinct values, not "python"/"typescript".

The `SimpleEvaluator` protocols also differ: Python has `SimpleEvaluator` and `SimpleAsyncEvaluator` as two separate protocols; TypeScript has a single `SimpleEvaluator` type whose return union already includes `Promise`, which is the type-level echo of the async convention above.

## Deliberate gaps

These are the capabilities that exist in one language only. The list is short, and each entry is a decision rather than a backlog item unless someone ports it.

**Python-only**

- `openevals.graph` — the node/ref DSL (`Graph`, `node`, `LLM`, `DecisionModel`) described in [Graph Evaluators](graph-evaluators.md). Its own docstring marks it experimental, and it also has no async form.
- The local type-checking evaluators `create_pyright_evaluator` and `create_mypy_evaluator`, plus their `create_async_*` twins. These shell out to Python tooling, so a TypeScript port would be meaningless.
- `create_e2b_pyright_evaluator` / `create_async_e2b_pyright_evaluator` — the sandboxed variant of the same Python-only checker.
- The exported `SYSTEM_PROMPT` / `USER_PROMPT` constants for JSON matching (`openevals.json`), which TypeScript keeps module-private.
- A `__version__` attribute on the package.

**TypeScript-only**

- `createTypeScriptEvaluator` and `createE2BTypeScriptEvaluator`, plus the `openevals/code/typescript` entrypoint itself. Python has no TypeScript checker.

Everything else has a twin. Note that "sandboxed code evaluation" is *not* a gap — both languages have it under `code/e2b` — but the tools inside the sandbox differ by language, so the capability is parallel rather than shared.

The repository keeps this list honest by labeling it in the shared README (sections titled "Pyright (Python-only)", "Mypy (Python-only)", "TypeScript type-checking (TypeScript-only)"), from which `scripts/generate_language_readmes.py` derives `python/README.md` and `js/README.md` by stripping the other language's `<details>` blocks. So if a capability is missing from one language, it should be visible to that language's readers as absent, not silently undocumented.

## The parity rule

A feature shipped in one language must be **either ported or documented as a deliberate gap** — never left implicit. Practically, that means when you add or change an evaluator:

1. Implement the capability in both `python/openevals/**` and `js/src/**`, keeping the *behavioral* pieces shared in substance: identical prompt text, identical scoring semantics, identical `feedback_key` defaults.
2. Apply the naming rules above so the two surfaces differ only in casing (plus the documented signature differences in the mapping table).
3. In Python, add the `create_async_*` / `*_async` twin, since there is no always-async fallback.
4. Register the symbol in the right barrels: `python/openevals/**/__init__.py` for Python, `js/src/index.ts` for anything meant to be importable from the root, and an `entrypoints` entry plus a `package.json` subpath when the code needs an optional dependency.
5. If a port is genuinely out of scope, record the gap — an entry in the asymmetry list above, a language label in the README, and a note on the relevant sibling architecture page.

The full mechanical checklist (file layout, barrel edits, `langchain.config.js` entrypoints, prompt mirroring, tests in both `python/tests/**` and `js/src/**/tests/**`) lives in [Adding an Evaluator](../workflows/adding-an-evaluator.md). For the packaging and release side of adding a subpath entrypoint, see [Build and Release](../operations/build-and-release.md).

## Where to go next

- [Overview](overview.md) — how the two packages sit in the repository.
- [Evaluator Runtime](evaluator-runtime.md) — the `EvaluatorResult` contract and `_run_evaluator` / `_runEvaluator`, whose Python/TypeScript name difference is the root of most casing here.
- [LLM-as-Judge](llm-as-judge.md) — the `structured_output_kwargs` / `structuredOutputOptions` divergence in full.
- [Code Evaluation](code-evaluation.md) — the shared extraction pipeline and the per-language checker split.
- [Adding an Evaluator](../workflows/adding-an-evaluator.md) — the mechanics of keeping parity when you extend the library.
