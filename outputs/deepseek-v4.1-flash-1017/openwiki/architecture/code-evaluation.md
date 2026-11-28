---
type: "Reference"
title: "Code Evaluation: Extraction, Type Checkers, and LLM Code Judges"
openwiki_generated: true
verified:
  - by: openwiki/0.9.0
    at: 2026-11-22T06:35:55.214Z
sources:
  - id: openwiki-source-e3bc66e65fbfbbea4eb3b049
    resource: repo://js/package.json
  - id: openwiki-source-a562e9385a331b984ef3dffd
    resource: repo://js/src/code/base.ts
  - id: openwiki-source-a9da3120364ee1f965f46db2
    resource: repo://js/src/code/llm.ts
  - id: openwiki-source-497a1a8d6cc57d88a810c40c
    resource: repo://js/src/code/tests/extraction.test.ts
  - id: openwiki-source-c44be393896aecbdd3481fa8
    resource: repo://js/src/code/tests/typescript.test.ts
  - id: openwiki-source-2b6420ce2922dfc65286f835
    resource: repo://js/src/code/typescript.ts
  - id: openwiki-source-c4e0ecc58f7caefd307f814b
    resource: repo://js/src/utils.ts
  - id: openwiki-source-35431901a7364c52540cacf6
    resource: repo://python/openevals/code/base.py
  - id: openwiki-source-3944d20d3924cf4d6a43a4d7
    resource: repo://python/openevals/code/llm.py
  - id: openwiki-source-a5acae1c67ee6497d2802a52
    resource: repo://python/openevals/code/mypy.py
  - id: openwiki-source-b10cc0869766ffe474969536
    resource: repo://python/openevals/code/pyright.py
  - id: openwiki-source-424ce989937a1f0807026789
    resource: repo://python/openevals/utils.py
  - id: openwiki-source-066bc3cc2830a295b221b9c0
    resource: repo://python/tests/code/test_extraction.py
generated: { by: "openwiki/0.9.0", at: "2026-11-22T06:35:55.214Z" }
---


# Code Evaluation: Extraction, Type Checkers, and LLM Code Judges

Code evaluators in OpenEvals all sit on one narrow foundation: a base evaluator that turns raw model output into a code string, then hands that string to a scorer. Three families of scorers plug into it — local static type checkers, sandboxed checkers/executors (see [E2B Sandboxes](../integrations/e2b-sandboxes.md)), and LLM judges configured with a prompt. Because the extraction layer is shared, every evaluator in the family accepts the same `outputs` shapes and the same `code_extraction_strategy` / `code_extractor` knobs, and reports extraction failures the same way.

## The shared pipeline

Both languages implement the same control flow. The base factory is `_createBaseCodeEvaluator` in `js/src/code/base.ts` and `_create_base_code_evaluator` / `_create_async_base_code_evaluator` in `python/openevals/code/base.py`. Each concrete evaluator supplies a `scorer`, a `runName`, and a `feedbackKey`; everything before the scorer is generic.

```mermaid
flowchart TD
    A["outputs: string, content object, or messages object"] --> B["normalize outputs to string"]
    B --> C{"codeExtractor supplied?"}
    C -- yes --> D["run custom extractor on raw outputs"]
    C -- no --> E{"codeExtractionStrategy"}
    E -- "none" --> F["keep normalized output as-is"]
    E -- "llm" --> G["bind ExtractCode and NoCode tools and invoke model"]
    G --> H{"first tool call is ExtractCode?"}
    H -- no --> X["return false with code_extraction_failed metadata"]
    H -- yes --> I["take code argument from tool call"]
    E -- "markdown_code_blocks" --> J["scan fenced blocks, skip shell and json fences"]
    J --> K{"any blocks collected?"}
    K -- no --> X
    K -- yes --> L["join blocks with newlines"]
    D --> M["scorer runs type checker or LLM judge"]
    F --> M
    I --> M
    L --> M
    M --> N["EvaluatorResult with key, score, comment, metadata"]
    X --> N
```

The notable edge in this diagram is `X`: extraction failure is not an exception. It short-circuits into a normal result whose `score` is `false` and whose `metadata.code_extraction_failed` is `true`, so a broken output is scored as wrong code rather than crashing a batch evaluation. The shared `_runEvaluator` / `_run_evaluator` wrappers convert the scorer's tuple into the final `EvaluatorResult` (`key` = `feedback_key`, `score`, `comment`, `metadata`), which is why the extraction-failure path needs to return the same 2- or 3-tuple shape as a real scorer.

## Normalization

Before any extraction, `_normalizeOutputsAsString` (JS) and `_normalize_final_app_outputs_as_string` (Python) accept exactly three output shapes:

- a plain string, returned unchanged;
- an object with a `content` key, whose value becomes the text;
- an object with a `messages` list, whose **last** message's content becomes the text.

Anything else throws (`Expected a string, dictionary with a 'content' key or a 'messages' key...`). Python additionally routes messages through `_convert_to_openai_message`, so LangChain message objects stringify consistently. A custom `codeExtractor` / `code_extractor` is the one exception to this ordering: it receives the **raw** `outputs`, not the normalized string, so a custom extractor must do its own shape handling.

## Extraction strategies

`code_extraction_strategy` is a three-valued enum (`"none"`, `"llm"`, `"markdown_code_blocks"`), defaulting to `"none"` in Python and to undefined (behaviourally `"none"`) in JS.

**`"none"`** — the normalized output is scored directly. This is correct only when the model was prompted to emit bare code; a chatty response will fail type checking on prose alone, which is exactly the behaviour the typecheck tests pin down (`"Sure! Here's a function..."` scores false, the bare `def` scores true).

**`"llm"`** — an extraction model is invoked with `LLM_EXTRACTION_SYSTEM_PROMPT` and `LLM_EXTRACTION_USER_PROMPT` from the same module, restricted to two tools: `ExtractCode` (with a single `code` string) and `NoCode`. The system prompt is explicit that extracted code is passed *unmodified* into an execution sandbox and that installation instructions and shell commands must be omitted. The first tool call decides the outcome: `ExtractCode` supplies the code, anything else (including `NoCode` or a missing tool call) short-circuits to the extraction-failure result.

**`"markdown_code_blocks"`** — `_extractCodeFromMarkdownCodeBlocks` (JS) / `_extract_code_from_markdown_code_blocks` (Python) scan for triple-backtick blocks whose opening and closing fences both start a line, with an optional `\w*` language tag. Blocks are filtered by tag against a fixed exclusion set — `bash`, `sh`, `shell`, `zsh`, `fish`, `console`, `terminal`, `json` — and the survivors are joined with a single `"\n"`. Two consequences matter operationally: an untagged block is kept (prose-following code blocks often have no tag), and an unterminated fence or a fence indented mid-line is not recognized at all, yielding `null` and therefore the extraction-failure result. Both languages implement the identical regex semantics, so scores for fenced output match across runtimes; the parity of this helper is what `js/src/code/tests/extraction.test.ts` and `python/tests/code/test_extraction.py` assert against the same Ollama/RAG fixture, where all `bash` blocks are dropped and all `python` blocks are concatenated.

A custom `codeExtractor` replaces all of the above and takes precedence — there is no way to combine a custom extractor with a strategy, and no way to customize the LLM extraction prompt other than writing your own extractor.

## Construction-time invariants and their asymmetries

All of these checks fire when the evaluator is *created*, not when it is invoked:

- **Mutual exclusion**: providing both a custom extractor and a non-`"none"` strategy raises (`` `codeExtractor` and `codeExtractionStrategy` cannot both be provided `` / `code_extractor and code_extraction_strategy cannot both be provided`). In JS the check is `codeExtractor && codeExtractionStrategy !== "none"`, and since the JS default is `undefined`, passing a `codeExtractor` alone **also throws** — JS callers must pass `codeExtractionStrategy: "none"` explicitly. Python's parameter defaults to `"none"`, so `code_extractor` alone is accepted there.
- **Model/client only with `"llm"`**: the model-facing evaluators (`createTypeScriptEvaluator`, `create_mypy_evaluator`, `create_pyright_evaluator` and their async/E2B siblings) reject `model`/`client`/`judge` when the strategy is not `"llm"` with `model and client may only be passed if codeExtractionStrategy is 'llm'` (Python spells it `client and model may only be passed if code_extraction_strategy is 'llm'`).
- **Model or client required for `"llm"`**: the base evaluator itself raises `You must provide either a "model" string or a "client"` if neither is supplied with the LLM strategy.
- **Tool calling required**: JS checks `client.bindTools === undefined` and throws `You must pass a model that supports tool calling.` Python has no equivalent guard — it calls `client.bind_tools([...])` directly, so an unsupported model surfaces as an `AttributeError` instead.

Client lifecycle differs too: the JS base evaluator initializes `initChatModel(model)` lazily on the first invocation and caches it in the closure; the Python factory calls `init_chat_model(model)` eagerly at construction.

## Local type-check scorers

Local checkers run entirely on the host, with no dependency installation. That design choice creates one shared limitation: imports that are not installed produce "cannot find module"-class diagnostics, and each checker drops them so that a correct snippet importing `fastapi` or `express` is not scored as broken. The README states this plainly and points at the sandboxed variants for the dependency-aware equivalent.

Each checker returns a **score plus a comment string**: a boolean alone on success, and `(false, formatted_diagnostics)` on failure. The shared `_runEvaluator` wrapper maps a 2-tuple to `score` + `comment` with `metadata: undefined`; Python's `_run_evaluator_untyped` does the same with `metadata: None`.

**Pyright (Python)** — `_analyze_with_pyright` writes the code to a `NamedTemporaryFile(suffix=".py", mode="w", delete=False)`, runs `pyright --outputjson --level error <pyright_cli_args> <temp_path>` with `capture_output=True`, and parses **stdout as JSON only** (the exit code is ignored). `_parse_pyright_output` keeps entries from `generalDiagnostics` where `severity == "error"` **and** `rule != "reportMissingImports"`, deletes the `file` key from each kept entry, and `json.dumps` the list as the comment. Deleting `file` is deliberate: the absolute path contains a random temp filename, so leaving it in would make comments non-reproducible. If stdout is not valid JSON the scorer returns `(False, "Failed to parse Pyright output: ...")`. Default `pyright_cli_args` is `[]` and `--outputjson --level error` are always prepended.

**Mypy (Python)** — `_analyze_with_mypy` runs `mypy <mypy_cli_args> <temp_path>`; the defaults are `--no-incremental --disallow-untyped-calls --disallow-incomplete-defs --ignore-missing-imports`, i.e. missing imports are suppressed by flag rather than by post-filtering. Passing `mypy_cli_args` *replaces* the defaults rather than appending. `_parse_mypy_output` does the filtering on stdout lines: a line is kept only if it splits on `:` into more than two components **and** its first component ends with `.py`, which drops mypy's summary lines (`Found N errors in 1 file`) and fileless notes; the leading temp path is then rewritten to the literal `python_file.py` so comments are stable. Score is `len(errors) == 0` and the comment is the newline-joined errors (`""` on success). The `except json.JSONDecodeError` branch is inherited from the pyright parser and is dead code for mypy's plain-text output.

Both parsers live behind sync and async drivers (`asyncio.create_subprocess_exec`), and each driver pairs the subprocess with the same `delete=False` temp file.

**TypeScript (JS only)** — `_typescriptScorer` writes the code to `os.tmpdir() + "/temp-<uuid>.ts"` and builds a compiler program with `ts.createProgram([tempFilepath], {...})` using `module`/`moduleResolution: NodeNext`, `target: ES2021`, `alwaysStrict: true`, `skipLibCheck: true`. It takes `ts.getPreEmitDiagnostics(program)`, filters every diagnostic whose flattened message contains `"Cannot find module"`, and returns bare `true` when none remain. Otherwise each diagnostic with a file is formatted as `(line,character): message` (1-based) and diagnostics without a file are added as bare messages; those are joined with newlines and returned as `(false, issues)`. Any thrown error becomes `(false, e.message)`.

### Temp-file lifecycle

This is the highest-risk area for regressions:

- **Python** cleans up correctly: every path is `try { ... } finally { os.unlink(temp_path) }`, so the file is removed even when the subprocess raises or stdout fails to parse. The `finally` block is what keeps repeated evaluations from filling `/tmp`; removing it would leak one `.py` file per invocation.
- **JavaScript does not clean up at all.** `js/src/code/typescript.ts` writes the temp file and never unlinks it — there is no `fs.unlink`/`unlinkSync` anywhere under `js/src`. Each TypeScript type check therefore leaves a `temp-<uuid>.ts` behind in the OS temp directory. Any fix must also keep the `.ts` suffix: the suffix is what makes TypeScript treat the file as a module, and it is why imports resolve from the temp directory (and consequently fail and get filtered).
- Both checkers treat the file as a **single standalone module**. Relative imports such as `import { sum } from './sum'` and bare package imports cannot resolve, which is precisely the class of diagnostic the "cannot find module" filters exist to hide.

Entry points and defaults: `create_pyright_evaluator` (`run_name="pyright_evaluator"`, `feedback_key="pyright_succeeded"`), `create_mypy_evaluator` (`mypy_evaluator` / `mypy_succeeded`), and `createTypeScriptEvaluator` (`typescript_evaluator` / `typescript_succeeded`). The async Python variants use `pyright_check` and `mypy_check` as run names but keep the same feedback keys.

## LLM-as-judge for code

`create_code_llm_as_judge` / `create_async_code_llm_as_judge` (Python) and `createCodeLLMAsJudge` (JS) are thin compositions rather than a separate judge implementation. Each builds a scorer with the ordinary judge factory (`_create_llm_as_judge_scorer`, `_createLLMAsJudgeScorer`) and then wraps it in the code base evaluator:

- the judge arguments (`prompt`, `system`/`feedback_key`, `continuous`, `choices`, `use_reasoning`/`useReasoning`, `few_shot_examples`/`fewShotExamples`, custom schema) pass straight through to the judge factory, so judging semantics are identical to the generic path documented in [LLM as Judge](llm-as-judge.md);
- `runName` is `code_llm_as_judge` and `feedback_key` defaults to `code_correctness`;
- the extraction layer runs *before* the judge prompt, so the judge sees the extracted code as `outputs` — the reason the prebuilt `CODE_CORRECTNESS_PROMPT` and `CODE_CORRECTNESS_PROMPT_WITH_REFERENCE_OUTPUTS` prompts can demand "valid code without any additional text".

Only `outputs` is replaced by the extracted code; `inputs` reaches the judge prompt unchanged. Reference outputs, however, do not survive the same way in both languages: Python's `_score_wrapper` forwards its `**kwargs` (including `reference_outputs`) to the judge scorer, whereas the JS `wrappedScorer` calls the scorer with exactly `{ inputs, outputs }`. In JS a code judge therefore never sees reference outputs, even when the caller supplies `referenceOutputs` and the prompt contains a `{reference_outputs}` placeholder.

One coupling is easy to miss: the judge model and the extraction model are the same parameter. The wrapper forwards `model`/`judge` (JS: `model`/`client`) into the base evaluator, where those values are used *only* for LLM extraction. So `create_code_llm_as_judge(prompt=..., model="openai:gpt-5.6-sol", code_extraction_strategy="llm")` uses that one model for both extraction and judging; there is no separate extraction-model argument. The code prompts themselves live in the shared library — see [Prompt Library](prompt-library.md).

## Failure semantics worth knowing

- Extraction failure yields `score: false` plus `metadata.code_extraction_failed: true` — asserted by `python/tests/code/test_code_typecheck.py::test_pyright_extraction_llm_no_code` and by the "llm extraction fails" case in `js/src/code/tests/typescript.test.ts`.
- The comment on failure differs by language: JS returns the string `"Code extraction failed"`; Python returns `None` and relies on the metadata flag.
- Python's LLM branch indexes `res.tool_calls[0]` without a guard, so a judge/extraction model that returns no tool calls at all raises `IndexError` instead of producing a false score; JS uses `res.tool_calls?.[0]?.name` and falls through to the metadata path.
- Unsupported `outputs` shapes throw during normalization — before extraction, before the scorer, and outside the extraction-failure path.

## Scope across languages

Python ships **both** `mypy` and `pyright` local checkers (each with sync and async drivers) plus their E2B counterparts; TypeScript ships **only** the compiler-API checker locally (plus its E2B counterpart). The TypeScript checker is a separate package entrypoint, `openevals/code/typescript`, because `typescript` is an optional peer dependency; the sandboxed evaluators live under `openevals/code/e2b`. Python exposes the checkers as importable modules (`openevals.code.pyright`, `openevals.code.mypy`, `openevals.code.llm`, `openevals.code.e2b.*`) and requires `mypy` / `pyright` on the host PATH for the local variants. These export and dependency differences, along with the naming asymmetries above, are tracked in [Parity Between Languages](parity-between-languages.md).

## Tests that pin this behaviour

- `js/src/code/tests/extraction.test.ts` and `python/tests/code/test_extraction.py` — identical fixtures asserting that shell and `bash` fences are dropped and remaining blocks joined.
- `js/src/code/tests/typescript.test.ts` — every strategy over the same code corpus, plus explicit assertions that `metadata.code_extraction_failed` is absent on success and `true` on failure.
- `python/tests/code/test_code_typecheck.py` and `test_code_typecheck_async.py` — parametrized `pyright`/`mypy` cases covering prose-wrapped code, missing-module imports that must be ignored, real syntax errors, and markdown-fence extraction.
- `python/tests/code/test_code_llm_as_judge.py`, `test_code_llm_as_judge_async.py`, `js/src/code/tests/llm.test.ts` — default vs `"llm"` extraction behaviour of the code judge.
