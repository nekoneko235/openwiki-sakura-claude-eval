---
type: "Reference"
title: "Workflow: Adding or Changing an Evaluator Across Both Languages"
openwiki_generated: true
verified:
  - by: openwiki/0.9.0
    at: 2026-11-22T06:35:55.214Z
sources:
  - id: openwiki-source-7a80b79a6fb3618cbfab08a2
    resource: repo://.github/workflows/build.yml
  - id: openwiki-source-9069a5dd5fbb579fbd5470ce
    resource: repo://.github/workflows/integration_tests.yml
  - id: openwiki-source-625291c113f5f63dc5c85aa2
    resource: repo://.github/workflows/release_js.yml
  - id: openwiki-source-bac1cd526f41e38cd57314b9
    resource: repo://js/.eslintrc.cjs
  - id: openwiki-source-9daafdaa244fcf7646dfc20e
    resource: repo://js/langchain.config.js
  - id: openwiki-source-e3bc66e65fbfbbea4eb3b049
    resource: repo://js/package.json
  - id: openwiki-source-3ee9b13efd49305da249b47d
    resource: repo://js/scripts/check-version.js
  - id: openwiki-source-74457646dd1ab81372175dfb
    resource: repo://js/src/exact.ts
  - id: openwiki-source-0e0490f13c99adb166de7c53
    resource: repo://js/src/index.ts
  - id: openwiki-source-60325918b9045838d8f3fef0
    resource: repo://js/src/json/match.ts
  - id: openwiki-source-e69e675fc7dafbe8417724b8
    resource: repo://js/src/llm.ts
  - id: openwiki-source-153debaa0f7d6cfead9b5ef8
    resource: repo://js/src/prompts/index.ts
  - id: openwiki-source-5ee95cbddc01a1e7b88f5dd3
    resource: repo://js/src/prompts/quality/conciseness.ts
  - id: openwiki-source-949d6702b69c20dd07fbd393
    resource: repo://js/src/tests/exact.test.ts
  - id: openwiki-source-c4e0ecc58f7caefd307f814b
    resource: repo://js/src/utils.ts
  - id: openwiki-source-8ec1afc211091f3b0330ca3a
    resource: repo://js/tsconfig.cjs.json
  - id: openwiki-source-6e042a38d232044661b112ce
    resource: repo://js/tsconfig.json
  - id: openwiki-source-726d6d24e8914878662e4ff7
    resource: repo://python/openevals/__init__.py
  - id: openwiki-source-8a4143a896e706577ebd6c38
    resource: repo://python/openevals/code/__init__.py
  - id: openwiki-source-2802349e073a7a80e82b45b8
    resource: repo://python/openevals/exact.py
  - id: openwiki-source-62add2f65ec581c8012d1b1f
    resource: repo://python/openevals/json/__init__.py
  - id: openwiki-source-0706541521e88069af0ceb62
    resource: repo://python/openevals/json/match.py
  - id: openwiki-source-7cabe090296a92425b0401ed
    resource: repo://python/openevals/llm.py
  - id: openwiki-source-0079621c8b05579c4ee269d4
    resource: repo://python/openevals/prompts/__init__.py
  - id: openwiki-source-89bdc5260a6bedcb9d7af7a7
    resource: repo://python/openevals/prompts/quality/conciseness.py
  - id: openwiki-source-1e1025c43a97ed15569a7296
    resource: repo://python/openevals/string/__init__.py
  - id: openwiki-source-d21e25d563ce10c3c55199e3
    resource: repo://python/openevals/string/levenshtein.py
  - id: openwiki-source-424ce989937a1f0807026789
    resource: repo://python/openevals/utils.py
  - id: openwiki-source-e8ccc4222c6775a30580b26e
    resource: repo://python/pyproject.toml
  - id: openwiki-source-f655279128c52ad3290d7858
    resource: repo://python/tests/test_exact.py
  - id: openwiki-source-23775c3de52f3ab95a13cb8b
    resource: repo://README.md
  - id: openwiki-source-49bdb8c13010f7cbe1786d27
    resource: repo://scripts/generate_language_readmes.py
generated: { by: "openwiki/0.9.0", at: "2026-11-22T06:35:55.214Z" }
---


# Workflow: Adding or Changing an Evaluator Across Both Languages

`openevals` is one repository publishing two independently versioned packages — `python/openevals` (PyPI) and `js/src` (npm) — that are meant to behave identically. So there is no such thing as a one-language evaluator change: a new capability, a changed score semantic, or a renamed feedback key lands in both trees, in the same pull request, or it lands with a documented gap. The translation rules (casing, async twins, signature differences) live in [Python/TypeScript Parity](../architecture/parity-between-languages.md); this page is the mechanical order of edits that keeps the two packages and their generated documentation consistent.

Read the sibling page for the capability you are touching before editing: [LLM as Judge](../architecture/llm-as-judge.md), [Structured Output Matching](../architecture/structured-output-matching.md), [Trajectory Evaluation](../architecture/trajectory-evaluation.md), [Code Evaluation](../architecture/code-evaluation.md), [Multiturn Simulation](../architecture/multiturn-simulation.md), [Prebuilt Prompt Library](../architecture/prompt-library.md). The runtime contract a new evaluator must satisfy is in [Evaluator Runtime](../architecture/evaluator-runtime.md).

## Change propagation at a glance

```mermaid
flowchart TD
    A["1 source - scorer plus factory in python/openevals and js/src"] --> B["2 prompts - mirror constant text in both prompt trees"]
    B --> C["3 types - shared result and option shapes"]
    C --> D["4 barrels - submodule __init__ and root index in each language"]
    D --> E{"needs a new TypeScript subpath"}
    E -- yes --> F["5 packaging - langchain.config.js entrypoints, package.json files and exports, requiresOptionalDependency"]
    E -- no --> G["6 README - edit the root README only"]
    F --> G
    G --> H["7 regenerate python/README.md and js/README.md with scripts/generate_language_readmes.py"]
    H --> I["8 tests - python/tests and js/src tests directories"]
    I --> J["9 validate - format, lint, build, test in both languages"]
```

The propagation path for one evaluator change: source, prompts, types, exports, packaging, documentation, tests, validation.

## Step 0: decide where the evaluator belongs

The library is layered, and the layer decides which files a change touches.

| Layer | Python | TypeScript | Rule |
| --- | --- | --- | --- |
| Prompt text | `python/openevals/prompts/<category>/<name>.py` | `js/src/prompts/<category>/<name>.ts` | Leaf modules: no imports, no logic, plain string constants. |
| Shared result/type surface | [`python/openevals/types.py`](../../python/openevals/types.py), `python/openevals/utils.py` | [`js/src/types.ts`](../../js/src/types.ts), [`js/src/utils.ts`](../../js/src/utils.ts) | `EvaluatorResult` plus the runtime wrappers. Nothing here imports an evaluator. |
| Judge core | [`python/openevals/llm.py`](../../python/openevals/llm.py) | [`js/src/llm.ts`](../../js/src/llm.ts) | Imports `types` and `utils` only; the caller supplies the prompt. |
| Domain evaluators | `openevals/json`, `.string`, `.trajectory`, `.code`, `.simulators`, `.graph` | `js/src/json`, `string`, `trajectory`, `code`, `simulators` | May import the judge core downward. |
| Public surface | per-package `__init__.py` files | `js/src/index.ts` plus declared entrypoints | Wired last. |

A deterministic comparator (exact match, Levenshtein, embedding similarity) is a hand-written scorer plus a runtime-wrapper call; an LLM-based evaluator reuses `_createLLMAsJudgeScorer` / `_create_llm_as_judge_scorer` instead of calling a model itself. [`js/src/json/match.ts`](../../js/src/json/match.ts) is the reference for the composite case: it imports the judge scorer from `../llm.js`, `_runEvaluator` and `_deepEqual` from `../utils.js`, and types from `../types.js`, then produces one `json_match:<key>` result per rubric key.

```mermaid
flowchart TD
    S["new evaluator"] --> Q1{"LLM judge involved"}
    Q1 -- yes --> R1["reuse _createLLMAsJudgeScorer or _create_llm_as_judge_scorer"]
    Q1 -- no --> R2["write the scorer by hand and return score, or score plus comment"]
    R1 --> Q2{"needs a third-party SDK at import time"}
    R2 --> Q2
    Q2 -- no --> E1["export from the package root barrel"]
    Q2 -- yes --> E2["new TypeScript subpath plus Python extra"]
    E1 --> W["call the runtime wrapper so the trace and metadata are stamped"]
    E2 --> W
```

Two structural decisions a new evaluator forces: whether it reuses the judge scorer, and whether it needs its own entrypoint/subpath.

If a capability can only exist in one language (external CLI, language-specific toolchain), that is allowed — but it must be recorded as a deliberate gap rather than left implicit, and labeled as language-specific in the README's section headings so the generated per-language docs show its absence honestly.

## The ordered checklist

### 1. Add the scorer and the wrapper call — in both languages

Files: `python/openevals/<area>/<name>.py`, `js/src/<area>/<name>.ts`.

- Write a scorer that returns a bare score, or a `(score, reasoning)` / `(score, reasoning, metadata)` tuple in Python and the equivalent tuple/`{ score, reasoning, metadata, sourceRunId }` shape in TypeScript. Multi-metric evaluators return a mapping, which the wrapper expands into a list of results.
- Never build `EvaluatorResult` dicts by hand: call `_run_evaluator(run_name=..., scorer=..., feedback_key=...)` in Python and `_runEvaluator(runName, scorer, feedbackKey, extra?, ls_framework?)` in TypeScript. The wrapper is what stamps the LangSmith run, its `__ls_language` tag, and the `source_run_id` / `sourceRunId` propagation.
- Python needs a second, separately implemented async twin (`create_async_<name>` for factories, `<name>_async` for direct evaluators) that uses `_arun_evaluator`. TypeScript needs nothing extra: every evaluator is already `async` and returns a `Promise`.
- Name the feedback key deliberately — it is the grouping key for dashboards and for `client.evaluate()` results — and keep the same default in both languages (`code_correctness`, `trajectory_accuracy`, `levenshtein_distance`, …).

The smallest complete examples to copy are [`python/openevals/exact.py`](../../python/openevals/exact.py) (sync + async, deterministic scorer) and [`js/src/exact.ts`](../../js/src/exact.ts) (async wrapper over the same scorer shape).

### 2. Add or reuse prompts

Files: `python/openevals/prompts/<category>/<name>.py`, `js/src/prompts/<category>/<name>.ts`.

- Reuse an existing constant before writing a new one; the catalog and each prompt's placeholder set are in [Prebuilt Prompt Library](../architecture/prompt-library.md).
- A new prompt is a plain string with `{placeholders}` only. Port the body by copy-paste and change nothing but the declaration wrapper (`NAME = """..."""` versus ``export const NAME = `...`;``) — rubric prose, tag names, indentation, and blank lines must match, because nothing in the repository diffs the two texts.
- Placeholder spelling is part of the prompt contract and stays snake_case on both sides (`{reference_outputs}`), even though the TypeScript call site uses `referenceOutputs`.
- A prompt that needs multiple messages, a LangChain template, or multimodal blocks beyond `{attachments}` belongs in user code, not the library.
- Implementation-detail prompts (code extraction, JSON-match rubric) stay module-local and are not part of the shared prompt tree.

Then register the constant: Python needs the category `__init__.py` (import line **and** `__all__` entry) plus the top-level `prompts/__init__.py` (import line **and** `__all__` entry) — four edits; TypeScript needs one named re-export in [`js/src/prompts/index.ts`](../../js/src/prompts/index.ts) whose specifier ends in `.js`.

### 3. Extend the shared types

Files: [`js/src/types.ts`](../../js/src/types.ts), [`python/openevals/types.py`](../../python/openevals/types.py).

Touch these only for genuinely shared shapes: a new `EvaluatorResult` field (which must be mirrored on both sides, e.g. `source_run_id` ↔ `sourceRunId`), a new shared option union, or a new result type such as `MultiturnSimulationResult`. Evaluator-specific option objects (like `JsonMatchEvaluatorOptions`) stay in the evaluator module. Keep the TypeScript side camelCase and the Python side snake_case, and remember that both `EvaluatorResult` declarations are public API surfaces.

### 4. Wire the exports

**Python** — registration is by module, so each new symbol needs the right barrel:

| Where | What to edit |
| --- | --- |
| Capability subpackage, e.g. [`python/openevals/string/__init__.py`](../../python/openevals/string/__init__.py) | Import line plus `__all__` entry for the sync and async factories. |
| [`python/openevals/__init__.py`](../../python/openevals/__init__.py) | Only for the curated top-level surface (currently eight names: the exact-match pair, the judge pair, the four trajectory factories) — add both the import and the `__all__` entry. |
| `python/openevals/code/__init__.py`, `python/openevals/code/e2b/__init__.py` | Deliberately empty; those modules are imported by full path, so do not add barrel entries there. |
| [`python/openevals/prompts/__init__.py`](../../python/openevals/prompts/__init__.py) | Prompt constants only — see step 2. |

Every new module must live *inside* the `openevals` package: `[tool.setuptools.packages.find] include = ["openevals*"]` bounds what ships, so a module placed outside it builds fine and never reaches the wheel.

**TypeScript** — two barrels, and one of them carries the version invariant:

- [`js/src/index.ts`](../../js/src/index.ts) is the aggregate root: add a named re-export with the `.js` specifier (`export { createThing } from "./area/thing.js";`), or extend an existing `export *` line (prompts, trajectory, types are already star-exported).
- [`js/src/prompts/index.ts`](../../js/src/prompts/index.ts) for prompt constants.
- `js/src/index.ts` also ends with `export const __version__ = "0.2.3";`. Do not move, reformat, or re-quote that line: [`js/scripts/check-version.js`](../../js/scripts/check-version.js) extracts it with `/__version__\s*=\s*['"]([^'"]+)['"]/` and throws when it disagrees with `package.json`'s `version`. Nothing else enforces the pairing — not the build, not the test suite — and the release job runs it after `yarn build`, so a mismatch fails the publish rather than the pull request. Python has no counterpart: `python/pyproject.toml` is the only version source.

### 5. Add a TypeScript subpath — only when the code needs its own entrypoint

Skip this entirely if the evaluator is reachable from the root barrel with no optional dependency. If it does need a new subpath (typically because it imports an optional SDK), three files must change together:

1. **[`js/langchain.config.js`](../../js/langchain.config.js)** — add a key to `entrypoints` (`"code/e2b": "code/e2b/index"` is the pattern for a directory; `"llm": "llm"` for a flat module), and add the key to `requiresOptionalDependency` if the entrypoint may be imported with that optional package absent. The builder emits artifacts for configured entrypoints only, so a source file plus `files`/`exports` entries without an `entrypoints` key produces a green build that ships nothing.
2. **[`js/package.json`](../../js/package.json) `files`** — list all four emitted artifacts for the subpath (`thing.js`, `thing.cjs`, `thing.d.ts`, `thing.d.cts`); a subpath whose files are not listed is packaged without them.
3. **[`js/package.json`](../../js/package.json) `exports`** — add the subpath with `types` (`import`/`require`/`default`), `import`, and `require` conditions mirroring the existing entries. There is no top-level `main`/`types` field, so a file that is published but missing from `exports` is unreachable.

The build inputs behind the four artifacts are [`js/tsconfig.json`](../../js/tsconfig.json) (ESM + declarations) and [`js/tsconfig.cjs.json`](../../js/tsconfig.cjs.json) (CJS pass, declarations off). Generated artifacts are gitignored, so `yarn build` is the only local step that proves `entrypoints`, `files`, and `exports` agree — and `yarn build` is exactly what [`.github/workflows/build.yml`](../../.github/workflows/build.yml) runs on `js/` changes. The packaging and release side of a new subpath is covered in [Build, Versioning, and Release Operations](../operations/build-and-release.md).

### 6–7. Update the canonical README, then regenerate the per-package ones

**Edit [`README.md`](../../README.md) only.** [`python/README.md`](../../python/README.md) and [`js/README.md`](../../js/README.md) are generated artifacts: [`scripts/generate_language_readmes.py`](../../scripts/generate_language_readmes.py) reads the root `README.md`, deletes every `<details>` block whose summary is the other language, unwraps the blocks for the target language, collapses the resulting blank lines, and writes both files. Hand edits to the generated READMEs are lost on the next regeneration, and they are build inputs (Python's `readme = "README.md"`, the npm docs surface), so a stale generated file ships as stale package metadata.

Concretely, in the root README:

- Add the section and its table-of-contents entry.
- Document the evaluator with a Python `<details><summary>Python</summary>` block and a TypeScript `<details><summary>TypeScript</summary>` block. The `<summary>` labels are the split markers — a section written without them appears in both packages, which is correct for shared prose but wrong for code samples.
- If the evaluator comes with a prompt, add a row to that category's prompt table (`Prompt | Parameters | What it evaluates`) and make sure the parameter column matches the placeholders actually declared.
- Keep the examples honest about the two calling conventions: Python keyword-only with `reference_outputs`, TypeScript one options object with `referenceOutputs`, and `await` on the TypeScript call.

Then regenerate from the repository root (the script uses relative paths and takes no arguments; no CI workflow invokes it):

```bash
python scripts/generate_language_readmes.py
git diff --stat python/README.md js/README.md   # confirms both were regenerated
```

A new evaluator should also satisfy the public contract the README documents under "Creating your own": accept a subset of `inputs` / `outputs` / `reference_outputs`, prefer a `create_<name>` factory when configuration is needed, and return `key` / `score` / `comment`.

### 8. Add tests in both languages

Files: TypeScript `js/src/<area>/tests/<name>.test.ts` or `js/src/tests/<name>.test.ts`; Python `python/tests/test_<name>.py` (mirroring the capability layout: `python/tests/trajectory/`, `python/tests/code/`, `python/tests/simulators/`).

- Mirror the assertions, not just the intent: same expected `key`, same score for the same fixture, and one negative case. `python/tests/test_exact.py` ↔ [`js/src/tests/exact.test.ts`](../../js/src/tests/exact.test.ts) is the canonical pair.
- TypeScript tests use `langsmith/vitest` (`ls.describe` / `ls.test`) with `expect` from vitest; Python uses `@pytest.mark.langsmith` plus `@pytest.mark.asyncio` on the async twin. Both are collected by `vitest run` / `pytest tests` with no extra config.
- Deterministic scorers can be asserted exactly; LLM-judge tests need a live model, so pin a model and an obviously-passing and obviously-failing fixture rather than asserting on comment text.
- TypeScript test files are excluded from the declaration build (`src/**/*.test.ts` in [`js/tsconfig.json`](../../js/tsconfig.json)) and ignored by eslint (`**/tests/**` in [`js/.eslintrc.cjs`](../../js/.eslintrc.cjs)), so tests may use dev-only imports freely.
- If the change touches the runtime wrapper's score shapes, extend the evaluator-runtime coverage rather than only the new evaluator's tests.

Harness details (LangSmith test context, provider timeouts, key-gated skips) are in [Test Strategy](../testing/test-strategy.md).

### 9. Validate quietly, per language

Run the narrowest command that proves the change, then the full set. None of the formatting, lint, or build commands need credentials; the two test commands do.

| Language | Command | Working dir | Proves | Needs API keys |
| --- | --- | --- | --- | --- |
| JS | `yarn format:check` | `js/` | Prettier agrees with `src/` (same check CI runs). | No |
| JS | `yarn lint` | `js/` | eslint passes **and** `dpdm --exit-code circular:1` finds no import cycle. Local only. | No |
| JS | `yarn build` | `js/` | `langchain.config.js` entrypoints resolve and declarations emit; the only check that `files`/`exports` match reality. | No |
| JS | `yarn check-version` | `js/` | `package.json` version equals `src/index.ts` `__version__`. | No |
| JS | `yarn test src/tests/exact.test.ts` | `js/` | One suite (the path is appended to `vitest run`). | Yes |
| JS | `yarn test` | `js/` | Whole vitest suite, 120s per test, `.env` loaded via `dotenv/config`. | Yes |
| Python | `uv run ruff format --check .` | `python/` | Formatting (same check CI runs). | No |
| Python | `uv run pytest tests/test_exact.py -q` | `python/` | One file. | Usually |
| Python | `uv run pytest tests` | `python/` | Whole suite, session-scoped event loop, 300s per test. | Yes |

CI runs `yarn build` on `js/` changes and, gated on changed-file detection, `yarn format:check` + `yarn test` and `uv run ruff format --check .` + `uv run pytest tests` with live `OPENAI_API_KEY`, `GOOGLE_API_KEY`, and LangSmith secrets. `yarn lint` is **not** invoked by any workflow, so the circular-import check only protects you if you run it.

## Import cycles: why the layering is non-negotiable

`js/package.json` defines `lint:dpdm` as `dpdm --exit-code circular:1 --no-warning --no-tree src/*.ts src/**/*.ts`, and `lint` runs it after eslint. Any cycle is a hard failure with exit code 1. The practical rule is to depend downward only:

- `prompts` import nothing.
- `types` and `utils` import only each other and third-party packages.
- `llm` imports `types` and `utils` — never a prompt, never a domain evaluator.
- Domain evaluators (`json`, `string`, `trajectory`, `code`, `simulators`, `graph`) import `llm`, `utils`, `types`, and prompt modules.
- Barrels import modules; modules never import a barrel.

The failure mode this prevents is subtle rather than loud: `package.json` is `"type": "module"` and the build emits both ESM and CJS, so a cycle can resolve differently in the two outputs and misbehave at runtime even though `yarn build` stayed green. Because no workflow runs `yarn lint`, a cycle that merges is discovered by a consumer, not by CI.

## Common ways this change goes wrong

| Symptom | Cause | Fix |
| --- | --- | --- |
| `import` from the new TypeScript subpath fails after publish | File emitted but absent from `exports`, or absent from `files` | Edit both `files` and `exports`; rerun `yarn build` |
| `yarn build` green, subpath missing from the package | No `entrypoints` key in `langchain.config.js` | Add the entrypoint key, then rebuild and confirm the four root artifacts appear |
| Release job fails on version check | `package.json` and `src/index.ts` `__version__` diverged (e.g. a prerelease tag edited by hand in only one place) | Make them agree; `bump-version` only rewrites plain `x.y.z` |
| Python user cannot import a new symbol | Symbol added to the module but not to the submodule `__init__.py`/`__all__`, or the module sits outside the `openevals` package | Register in the barrel; keep the file under `python/openevals/` |
| Python user cannot import a new symbol from `openevals` | Top-level `__init__.py` is intentionally curated (eight names) | Import from the submodule, or extend the top-level surface deliberately |
| Prompt renders with a missing key | Placeholder renamed on one side, or an extra parameter not passed | Fix the placeholder in both trees and update the README parameter row |
| `KeyError` / rejected promise at call time | A declared placeholder whose argument was `None`/`undefined` (dropped from format inputs) | Pass the parameter, or make it optional in the prompt text |
| LangSmith table groups results under the wrong metric | Feedback key default differs from the sibling language | Align `feedback_key` / `feedbackKey` defaults |
| Generated READMEs drift or revert | Someone edited `python/README.md` or `js/README.md` | Revert, edit root `README.md`, rerun the generator |

## Where to go next

- [Python/TypeScript Parity](../architecture/parity-between-languages.md) — symbol mapping, casing, async conventions, deliberate gaps.
- [Build, Versioning, and Release Operations](../operations/build-and-release.md) — `lc_build`, subpath artifacts, the version invariant, release gates.
- [Prebuilt Prompt Library](../architecture/prompt-library.md) — the prompt catalog and the five sync rules.
- [Evaluator Runtime](../architecture/evaluator-runtime.md) — the `EvaluatorResult` contract and score shapes.
- [Test Strategy](../testing/test-strategy.md) — test styles, fakes versus live providers, timeouts.
- [Repository Architecture Overview](../architecture/overview.md) — the two packages side by side.
