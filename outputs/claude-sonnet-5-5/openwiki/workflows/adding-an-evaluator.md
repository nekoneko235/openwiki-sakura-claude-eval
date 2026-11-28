---
type: workflow
title: "Workflow: Adding or Changing an Evaluator in Both Languages"
description: Step-by-step guide for adding or modifying an openevals evaluator or prompt in the Python and TypeScript packages, covering the scorer plus async variant, the JS port, exports and subpath entrypoints, README language blocks, README regeneration, and tests.
tags: [workflow, evaluators, prompts, python, typescript, exports, entrypoints, readme, testing]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-22T07:28:42.307Z
sources:
  - id: openwiki-source-7a80b79a6fb3618cbfab08a2
    resource: repo://.github/workflows/build.yml
  - id: openwiki-source-9069a5dd5fbb579fbd5470ce
    resource: repo://.github/workflows/integration_tests.yml
  - id: openwiki-source-9daafdaa244fcf7646dfc20e
    resource: repo://js/langchain.config.js
  - id: openwiki-source-e3bc66e65fbfbbea4eb3b049
    resource: repo://js/package.json
  - id: openwiki-source-74457646dd1ab81372175dfb
    resource: repo://js/src/exact.ts
  - id: openwiki-source-0e0490f13c99adb166de7c53
    resource: repo://js/src/index.ts
  - id: openwiki-source-153debaa0f7d6cfead9b5ef8
    resource: repo://js/src/prompts/index.ts
  - id: openwiki-source-5ee95cbddc01a1e7b88f5dd3
    resource: repo://js/src/prompts/quality/conciseness.ts
  - id: openwiki-source-d1fc129f818d14cf4d3259a7
    resource: repo://js/src/string/levenshtein.ts
  - id: openwiki-source-bafbe30a3dcede648e78b6b5
    resource: repo://js/src/string/tests/levenshtein.test.ts
  - id: openwiki-source-949d6702b69c20dd07fbd393
    resource: repo://js/src/tests/exact.test.ts
  - id: openwiki-source-c4e0ecc58f7caefd307f814b
    resource: repo://js/src/utils.ts
  - id: openwiki-source-726d6d24e8914878662e4ff7
    resource: repo://python/openevals/__init__.py
  - id: openwiki-source-2802349e073a7a80e82b45b8
    resource: repo://python/openevals/exact.py
  - id: openwiki-source-0079621c8b05579c4ee269d4
    resource: repo://python/openevals/prompts/__init__.py
  - id: openwiki-source-ff195c7bde9de03d6544812f
    resource: repo://python/openevals/prompts/quality/__init__.py
  - id: openwiki-source-89bdc5260a6bedcb9d7af7a7
    resource: repo://python/openevals/prompts/quality/conciseness.py
  - id: openwiki-source-1e1025c43a97ed15569a7296
    resource: repo://python/openevals/string/__init__.py
  - id: openwiki-source-9f94564e7152a20fb0408d34
    resource: repo://python/openevals/string/embedding_similarity.py
  - id: openwiki-source-d21e25d563ce10c3c55199e3
    resource: repo://python/openevals/string/levenshtein.py
  - id: openwiki-source-f655279128c52ad3290d7858
    resource: repo://python/tests/test_exact.py
  - id: openwiki-source-23775c3de52f3ab95a13cb8b
    resource: repo://README.md
  - id: openwiki-source-49bdb8c13010f7cbe1786d27
    resource: repo://scripts/generate_language_readmes.py
generated: { by: "openwiki/0.9.0", at: "2026-11-22T07:28:42.307Z" }
---

# Workflow: Adding or Changing an Evaluator in Both Languages

openevals ships the same evaluator library twice, as `python/openevals/` and `js/src/`. Nothing generates one from the other, so a change is only complete when both trees, both export surfaces, the root `README.md` and the tests agree. This page walks through the steps using the existing evaluators as templates. The best small templates are `exact_match` (`python/openevals/exact.py`, `js/src/exact.ts`) and `levenshtein_distance` (`python/openevals/string/levenshtein.py`, `js/src/string/levenshtein.ts`). The best factory-style template is the embedding similarity evaluator in `string/embedding_similarity.*`.

Background: [Repository Layout](../architecture/repository-layout.md), [Evaluator Core](../architecture/evaluator-core.md), [Prompt Library](../concepts/prompt-library.md), [README Generation](../operations/readme-generation.md), [Test Strategy](../testing/test-strategy.md).

```mermaid
flowchart TD
    A["Decide shape: direct function, factory, or prompt"] --> B["Python module plus async variant"]
    B --> C["Python exports: submodule __init__ and optional root"]
    A --> D["JS port in js/src"]
    D --> E["JS exports: index.ts, and langchain.config.js for new subpaths"]
    C --> F["Root README sections with language details blocks"]
    E --> F
    F --> G["Run scripts/generate_language_readmes.py"]
    G --> H["Tests in both languages"]
    H --> I["Format, lint, build"]
```

*Overview of the change path from design to verification.*

## 1. Pick the shape and mirror the names

Evaluators come in three shapes in this repo:

- **Direct evaluator**: a function called with `outputs` and `reference_outputs`, for example `exact_match` and `levenshtein_distance`.
- **Factory**: a `create_*` function that validates options once and returns an evaluator closure, for example `create_embedding_similarity_evaluator`. It raises `ValueError` (Python) or throws (JS) for an unsupported `algorithm` at creation time, not at call time.
- **Prompt constant**: a string template for `create_llm_as_judge`, covered in the [prompt section](#6-adding-or-changing-a-prompt) below.

Name the Python module in `snake_case` and the JS file with the same base name, so `string/levenshtein.py` pairs with `string/levenshtein.ts`. Python functions use `snake_case` (`levenshtein_distance`) and JS functions use `camelCase` (`levenshteinDistance`). Keep the evaluator's feedback key identical in both languages, because that key is what appears in LangSmith. For example, both languages use the key `exact_match` for `exact_match`.

## 2. Write the Python module and its async twin

Both Python variants follow the same pattern in `python/openevals/exact.py`:

1. A private `_scorer(...)` holds the pure logic and is shared by the sync and async paths. It validates inputs first. For example, it raises `ValueError("Exact match requires both outputs and reference_outputs")` when either is `None`.
2. The public sync function is keyword-only (`*, outputs, reference_outputs, **kwargs`). The `**kwargs` lets the function be used as a LangSmith `evaluate` evaluator, which may pass extra fields.
3. The sync function wraps the scorer in `_run_evaluator(run_name=..., scorer=..., feedback_key=...)` from `openevals.utils`. This is the shared runner that creates the LangSmith trace, normalizes the score into an `EvaluatorResult`, and logs feedback inside a test case. See [Evaluator Core](../architecture/evaluator-core.md).
4. `_run_evaluator` can return a list, because a scorer that returns a dict of scores produces one result per key. Single-result evaluators therefore end with `if isinstance(res, list): return res[0]`.
5. The async twin uses the same `_scorer`, but wraps an `async def get_score()` in `await _arun_evaluator(...)`.

Naming convention for the async variant (also documented in the README section "Python async support"):

- Direct evaluators append `_async`: `exact_match_async`, `levenshtein_distance_async`.
- Factories insert `async` after `create_`: `create_async_embedding_similarity_evaluator`, `create_async_llm_as_judge`.

For factories, the async factory must return an async closure and call async client methods (`aembed_query` rather than `embed_query`), and its type is `SimpleAsyncEvaluator` rather than `SimpleEvaluator` (both in `openevals.types`).

### Python exports

Python's root package is deliberately small. `python/openevals/__init__.py` re-exports only `exact_match`, `create_llm_as_judge`, the trajectory match and judge factories, and their async twins, listed in `__all__`. Most evaluators are exposed only from their subpackage, which is the pattern to follow:

- Add the sync and async names to the subpackage `__init__.py` imports and `__all__`. For example, `openevals/string/__init__.py` exports both `levenshtein_distance` names and both embedding factory names.
- Add to the root `__init__.py` only if the evaluator is meant to be a top-level entry. Levenshtein is not exported from the root, and the README imports it from `openevals.string.levenshtein`.
- A new subpackage (a new folder) needs its own `__init__.py`. Setuptools discovers packages with `include = ["openevals*"]`, so no packaging list needs editing.

## 3. Port to JavaScript

Create the matching file under `js/src/`. The JS version of `exact.ts` has the same structure:

- A private `_scorer` (or `scorer`) with the same validation and the same error message wording (`referenceOutputs` instead of `reference_outputs`).
- A single exported async function (or a factory returning an async function). JS has no separate async family, so one JS function covers the Python sync and async pair.
- The body delegates to `_runEvaluator(runName, scorer, feedbackKey, extra?)` from `./utils.js`. Whatever is passed as `extra` is handed to the scorer as its params. `exactMatch` passes the whole params object so its scorer receives `{ outputs, referenceOutputs }`, while `levenshteinDistance` closes over the values and passes no `extra`.
- Relative imports inside `js/src` use the `.js` extension (`"./utils.js"`), because the package is ESM (`"type": "module"`).
- Parameters use `camelCase` (`referenceOutputs`), and functions take one params object rather than positional arguments.

Behavioral parity needs real care because the two implementations are separate. In `exact`, Python compares `json.dumps(..., sort_keys=True)`. JS recursively sorts object keys itself and maps `undefined` to `null` before `JSON.stringify`. Both treat key order as irrelevant. When you port logic, test the edge cases (missing values, nested structures, non-string inputs) on both sides, rather than assuming equal behavior.

### JS exports and entrypoints

JS exposes everything through `js/src/index.ts`, which re-exports named symbols or whole barrels:

```ts
export { exactMatch } from "./exact.js";
export { levenshteinDistance } from "./string/levenshtein.js";
export * from "./prompts/index.js";
export * from "./trajectory/index.js";
export * from "./types.js";
```

Rules of thumb:

- **Normal evaluator**: add `export { yourEvaluator } from "./path/yourModule.js";` to `index.ts`. Users then import it from `"openevals"`. No `package.json` change is needed. The README states that prompts and evaluators are importable from `openevals` in TypeScript.
- **New category folder with several exports**: add an `index.ts` barrel in the folder (as `prompts/index.ts` and `trajectory/index.ts` do) and `export * from` it in the root `index.ts`.
- **Evaluator with an optional heavy dependency or a separate import path** (like the E2B and TypeScript type-checking code evaluators): add a subpath entrypoint, described next.

#### Adding a subpath entrypoint

Published subpaths are declared in `entrypoints` in `js/langchain.config.js`. The current list, mapping subpath to source file (relative to `js/src`), is:

| Entrypoint key | Source | Import path |
| --- | --- | --- |
| `index` | `index` | `openevals` |
| `code/typescript` | `code/typescript` | `openevals/code/typescript` |
| `code/e2b` | `code/e2b/index` | `openevals/code/e2b` |
| `llm` | `llm` | `openevals/llm` |
| `prompts` | `prompts/index` | `openevals/prompts` |
| `types` | `types` | `openevals/types` |
| `utils` | `utils` | `openevals/utils` |

`code/typescript` and `code/e2b` are also listed in `requiresOptionalDependency`, which marks them as depending on optional packages. The `json`, `string`, `simulators` and `trajectory` areas have no entrypoint of their own and are reachable only from the root.

To add a subpath:

1. Add an `entrypoints` key (and the source path value) in `js/langchain.config.js`. Add the key to `requiresOptionalDependency` if it needs a package that users may not install.
2. If the module imports external packages that must not be bundled or tree-shaken in a special way, check the `internals` regex list in the same file. It currently lists `node:`, `js-tiktoken`, `langsmith`, and the `@langchain/core` runnables, prompts, messages, `utils/json_schema` and `langchain/chat_models/universal` imports.
3. Update `js/package.json`. Each entrypoint appears in two places: the `exports` map (with `types.import`, `types.require`, `types.default`, `import`, `require` conditions pointing at `./<key>.d.ts`, `.d.cts`, `.js`, `.cjs`) and the `files` list (four files per key). The build command (`yarn build`, which runs `yarn lc_build --create-entrypoints --pre --tree-shaking`) generates these files. The generated `package.json` contents and the stub files should be committed consistently, so run the build and check the diff instead of hand-writing the entries.
4. Keep the symbol also reachable from `index.ts` unless the dependency is optional. Code evaluators needing optional dependencies are deliberately not re-exported from the root.

CI builds JS with `yarn build` (`.github/workflows/build.yml`), so a missing or inconsistent entrypoint surfaces there.

## 4. Update the documentation

Documentation lives only in the root `README.md`. `python/README.md` and `js/README.md` are generated; never edit them directly.

1. Find the right section. Utility evaluators sit under "Other" (Exact match, Levenshtein distance, Embedding similarity). Prompts sit under "Prebuilt prompts" with category subsections (Quality, Safety, Security, Image, Voice, RAG). Code, trajectory and other areas have their own headings.
2. Write shared prose outside any block, and pair language-specific snippets exactly like existing sections:

   ````html
   <details>
   <summary>Python</summary>

   ```python
   from openevals.string.levenshtein import levenshtein_distance
   ```
   </details>

   <details>
   <summary>TypeScript</summary>

   ```ts
   import { levenshteinDistance } from "openevals";
   ```
   </details>
   ````

   The summary text must be exactly `Python` or `TypeScript`, and blocks must not nest `<details>`. The generator is a regex, and anything else survives into both output files. Language-only features should say so in the heading, as in "Pyright (Python-only)" and "TypeScript type-checking (TypeScript-only)".
3. For a new prompt, add a row to the category table (prompt name, parameters, what it evaluates).
4. For a new top-level section, add it to the Table of Contents near the top of the README. The TOC itself uses collapsible `<details>` entries, which are not language blocks and pass through to both generated files.
5. If you add an async Python variant, the existing "Python async support" section already documents the naming convention, so only mention the async name in the evaluator's own section if it is helpful.

Check the existing README examples against your code, since they can drift. For instance, the README's exact match output shows the key `equal` and its TypeScript snippet calls positional arguments, while the actual code returns the key `exact_match` and `exactMatch` takes one params object. Use the source as the authority when you write new snippets.

## 5. Regenerate the READMEs

From the repository root:

```bash
python scripts/generate_language_readmes.py
```

`strip_language_details` drops the opposite language's `<details>` blocks and unwraps the target's, writing `./python/README.md` and `./js/README.md`. The script does no validation, and it overwrites both files, so read the diff. The Python README should contain no TypeScript-only snippet, and the reverse. There should be no stray `</details>`. Commit the root README and both generated files together. Details and failure modes are in [README Generation](../operations/readme-generation.md).

## 6. Adding or changing a prompt

Prompts are plain string constants consumed by `create_llm_as_judge` / `createLLMAsJudge`. Template variables use single braces, such as `{inputs}`, `{outputs}`, `{reference_outputs}` and `{context}`. Per-category files exist in both languages with identical folder and file names (`quality`, `rag`, `safety`, `security`, `trajectory`, `conversation`, `image`, `voice`).

To add one:

1. Create `python/openevals/prompts/<category>/<name>.py` containing `NAME_PROMPT = """..."""`, and `js/src/prompts/<category>/<name>.ts` containing ``export const NAME_PROMPT = `...`;``. The text should be the same in both, with JS backtick escaping where required. `conciseness.py` and `conciseness.ts` are line-for-line identical apart from the quoting.
2. Export it from the category `__init__.py` (import plus `__all__`), then from `python/openevals/prompts/__init__.py` (import from the category and add to `__all__`, grouped by category comment).
3. In JS add `export { NAME_PROMPT } from "./<category>/<name>.js";` to `js/src/prompts/index.ts`. The root `index.ts` already does `export * from "./prompts/index.js"`, and the `prompts` entrypoint maps to `prompts/index`, so no other wiring is needed.
4. A new category folder in Python needs its own `__init__.py` with the same pattern.
5. Add the README table row and a usage example (see step 4), then regenerate.

When editing an existing prompt, change both languages and check that every placeholder still matches the parameters documented in the README table. Prompt wording changes alter judge behavior in both packages.

## 7. Tests

Both languages test evaluators as integration-style tests under the LangSmith test integration, even for pure logic, and the two suites are separate. See [Test Strategy](../testing/test-strategy.md) for setup and credentials.

- **Python**: add `python/tests/test_<name>.py` (or a subfolder such as `tests/trajectory/` or `tests/code/`). Decorate tests with `@pytest.mark.langsmith`. Add `@pytest.mark.asyncio` for the async variant. `test_exact.py` has four tests: sync and async, matching and non-matching. Assertions compare against `EvaluatorResult(key=..., score=..., comment=None, metadata=None)`. Test the error path (`pytest.raises(ValueError)`) for missing inputs.
- **JS**: add the test next to the source in a `tests/` subfolder (`string/tests/levenshtein.test.ts`) or in `js/src/tests/` (`exact.test.ts`). Use `ls.describe` and `ls.test` from `langsmith/vitest` with `{ inputs: {} }` and `expect` from `vitest`. Import the module with the `.js` extension. Assert the result `toEqual({ key, score })` and use `rejects.toThrow(...)` for validation errors.
- **Prompt tests** call the real judge, for example `quality_prompts.test.ts` builds `createLLMAsJudge({ prompt: CONCISENESS_PROMPT, feedbackKey: "conciseness", model: ... })` and asserts on `score`. They need provider API keys.
- Mirror cases across the two languages so parity regressions show up.

## 8. Pre-merge checks

Python (from `python/`):

```bash
uv sync --group dev
uv run ruff format --check .      # CI gate; use "ruff format ." to fix
uv run pytest tests/test_<name>.py -v
```

JavaScript (from `js/`):

```bash
yarn install
yarn format:check                 # CI gate; "yarn format" fixes
yarn lint                         # eslint plus dpdm circular-dependency check
yarn test                         # vitest run
yarn build                        # regenerates entrypoints and validates the build
```

Notes:

- `yarn lint` includes `dpdm --exit-code circular:1`, so a new module must not introduce an import cycle. Importing from `./utils.js` and `./types.js` is safe, because they are leaf modules.
- JS `index.ts` carries `__version__`. If your change is a release, `yarn bump-version` rewrites it together with `package.json`, and `scripts/check-version.js` fails when they differ. Python's version lives only in `pyproject.toml`. The two packages release independently, as described in [CI and Release](../operations/ci-and-release.md).

## Checklist

- [ ] Python module with `_scorer`, sync function and `_async` / `create_async_*` twin
- [ ] Python subpackage `__init__.py` (and root `__init__.py` if top-level) updated
- [ ] JS file in `js/src` with matching behavior, feedback key and error messages
- [ ] `js/src/index.ts` export (or `prompts/index.ts` / barrel); `langchain.config.js` and `package.json` updated if a new subpath
- [ ] Root `README.md` section with paired `Python` and `TypeScript` `<details>` blocks, and TOC entry if needed
- [ ] `python scripts/generate_language_readmes.py` run and both generated READMEs committed
- [ ] Python tests (sync and async) and JS tests added
- [ ] Formatting, lint, tests and build pass in both packages
