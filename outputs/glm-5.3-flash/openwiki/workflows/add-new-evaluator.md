---
type: workflow
title: "Workflow: Adding or Modifying an Evaluator"
description: End-to-end change workflow for extending OpenEvals — where each kind of change lands in both languages, the evaluator contract conventions, export and prompt-registry wiring, the parity checklist, and the local-plus-CI validation loop.
tags: [workflow, evaluators, contributing, language-parity, testing, ci, releases]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-22T09:30:22.580Z
sources:
  - id: openwiki-source-7a80b79a6fb3618cbfab08a2
    resource: repo://.github/workflows/build.yml
  - id: openwiki-source-9069a5dd5fbb579fbd5470ce
    resource: repo://.github/workflows/integration_tests.yml
  - id: openwiki-source-625291c113f5f63dc5c85aa2
    resource: repo://.github/workflows/release_js.yml
  - id: openwiki-source-4d1d392666be6dfdd7a91a2e
    resource: repo://.github/workflows/release.yml
  - id: openwiki-source-9daafdaa244fcf7646dfc20e
    resource: repo://js/langchain.config.js
  - id: openwiki-source-e3bc66e65fbfbbea4eb3b049
    resource: repo://js/package.json
  - id: openwiki-source-996ae130fc66ee70b5f6b533
    resource: repo://js/scripts/bump-version.js
  - id: openwiki-source-0e0490f13c99adb166de7c53
    resource: repo://js/src/index.ts
  - id: openwiki-source-e69e675fc7dafbe8417724b8
    resource: repo://js/src/llm.ts
  - id: openwiki-source-153debaa0f7d6cfead9b5ef8
    resource: repo://js/src/prompts/index.ts
  - id: openwiki-source-d1fc129f818d14cf4d3259a7
    resource: repo://js/src/string/levenshtein.ts
  - id: openwiki-source-bafbe30a3dcede648e78b6b5
    resource: repo://js/src/string/tests/levenshtein.test.ts
  - id: openwiki-source-ed8ccafebef2533f9b628a43
    resource: repo://js/src/trajectory/index.ts
  - id: openwiki-source-a3b8bdfa7ce3e20b04208059
    resource: repo://js/src/trajectory/match.ts
  - id: openwiki-source-17fff406a15b557656abe6c0
    resource: repo://js/src/types.ts
  - id: openwiki-source-c4e0ecc58f7caefd307f814b
    resource: repo://js/src/utils.ts
  - id: openwiki-source-53ab77c903b51559b444a7a4
    resource: repo://js/vitest.config.ts
  - id: openwiki-source-726d6d24e8914878662e4ff7
    resource: repo://python/openevals/__init__.py
  - id: openwiki-source-cb1c4dac8e80e65446606006
    resource: repo://python/openevals/graph/__init__.py
  - id: openwiki-source-7cabe090296a92425b0401ed
    resource: repo://python/openevals/llm.py
  - id: openwiki-source-0079621c8b05579c4ee269d4
    resource: repo://python/openevals/prompts/__init__.py
  - id: openwiki-source-ff195c7bde9de03d6544812f
    resource: repo://python/openevals/prompts/quality/__init__.py
  - id: openwiki-source-1e1025c43a97ed15569a7296
    resource: repo://python/openevals/string/__init__.py
  - id: openwiki-source-d21e25d563ce10c3c55199e3
    resource: repo://python/openevals/string/levenshtein.py
  - id: openwiki-source-3dd325e0771cfa9e28a8b1fb
    resource: repo://python/openevals/trajectory/match.py
  - id: openwiki-source-3854efe1f0cd1d960a92dedd
    resource: repo://python/openevals/types.py
  - id: openwiki-source-424ce989937a1f0807026789
    resource: repo://python/openevals/utils.py
  - id: openwiki-source-e54fe21c9ef3e788120d5bdb
    resource: repo://python/tests/test_levenshtein.py
  - id: openwiki-source-23775c3de52f3ab95a13cb8b
    resource: repo://README.md
  - id: openwiki-source-49bdb8c13010f7cbe1786d27
    resource: repo://scripts/generate_language_readmes.py
generated: { by: "openwiki/0.9.0", at: "2026-11-22T09:30:22.580Z" }
---

Every evaluator added to OpenEvals is really two implementations — one under `python/openevals`, one under `js/src` — plus mirrored tests, export wiring, and (for judge prompts) a two-sided registry entry. This page is the end-to-end recipe: the conventions a new evaluator must follow, where each kind of change lands, and how to validate it locally and in CI before it ships. The shared machinery being extended — the factory → scorer → run-wrapper pipeline and the `EvaluatorResult` contract — is documented in [Evaluator Pipeline](../architecture/evaluator-pipeline.md); the repository-wide parity model behind the two-sided rule is in [Repository Architecture & Language Parity](../architecture/overview.md).

```mermaid
flowchart TD
    A["Pick module family and its wiki page"] --> B["Implement in python/openevals"]
    B --> C["Mirror in js/src"]
    C --> D{"New public surface?"}
    D -->|"yes"| E["Wire exports in both languages"]
    D -->|"no"| F{"New prompt constants?"}
    E --> F
    F -->|"yes"| G["Add constants to both prompt registries"]
    F -->|"no"| H["Add mirrored tests"]
    G --> H
    H --> I["Run narrowest tests and format checks"]
    I --> J["Open PR through CI gates"]
    J --> K{"Releasing?"}
    K -->|"yes"| L["Bump version in pyproject.toml or package.json"]
    K -->|"no"| M["Merge"]
    L --> M
```

*The evaluator change workflow: implement in both trees, wire exports and prompt registries, mirror tests, validate locally and in CI, and only then decide whether the merge carries a version bump.*

## Step 1: Pick the module family

Place the change in the family that already owns the closest behavior. Each family has a wiki page describing its internal structure, and the family determines where the files land:

| Family | Python home | JS home | Family wiki page |
|---|---|---|---|
| `llm` — judge engine | `python/openevals/llm.py` | `js/src/llm.ts` | [LLM-as-Judge Engine](../architecture/llm-as-judge.md) |
| `trajectory` | `python/openevals/trajectory/` | `js/src/trajectory/` | [Trajectory Evaluators](../architecture/trajectory-evaluators.md) |
| `code` | `python/openevals/code/` | `js/src/code/` | [Code Evaluators](../architecture/code-evaluators.md) |
| `json` | `python/openevals/json/match.py` | `js/src/json/match.ts` | [JSON Match Evaluator](../concepts/json-match-evaluator.md) |
| `string` (+ `exact`) | `python/openevals/string/`, `python/openevals/exact.py` | `js/src/string/`, `js/src/exact.ts` | [String & Exact Evaluators](../concepts/string-and-exact-evaluators.md) |
| `simulators` | `python/openevals/simulators/` | `js/src/simulators/` | [Multiturn Simulation](../architecture/multiturn-simulation.md) |
| `prompts` | `python/openevals/prompts/` | `js/src/prompts/` | [Prebuilt Prompts](../concepts/prebuilt-prompts.md) |
| `graph` — experimental, Python-only | `python/openevals/graph/` | — (no JS counterpart) | [Graph Evaluators](../architecture/graph-evaluators.md) |

Single-capability families are top-level modules (`exact.py`/`exact.ts`, `llm.py`/`llm.ts`); multi-capability families are subpackages with their own `__init__.py` (Python) or directory (JS). The `graph` family is the one deliberate asymmetry — a new Python-only addition there should say so explicitly rather than silently skipping the JS side.

## Conventions every evaluator must follow

These rules are enforced by the shared pipeline and by convention in review; violating them makes the evaluator behave inconsistently with runners like `client.evaluate`, multiturn simulation, and the LangSmith test integrations.

1. **Signature.** The evaluator callable accepts keyword arguments `inputs`, `outputs`, and `reference_outputs` (Python snake_case; JS camelCase `referenceOutputs`), plus **arbitrary extra keyword arguments** — LLM-judge evaluators format unknown kwargs into prompt template variables, so never reject them. Python types this as the `SimpleEvaluator`/`SimpleAsyncEvaluator` protocols in `openevals/types.py`; JS as the `SimpleEvaluator` type in `js/src/types.ts`. Not every evaluator uses all three standard parameters, but all three must be tolerated.
2. **Return.** Return an `EvaluatorResult` (`key`, `score`, `comment`, `metadata`, and `source_run_id`/`sourceRunId`) or a list of them. When a scorer may produce multiple feedback keys, return the keyed-dict shape described next and let the wrapper expand it.
3. **Wrap in the run wrapper.** Route every scoring pass through `_run_evaluator`/`_arun_evaluator` (Python) or `_runEvaluator` (JS), passing a **`run_name`** and a **`feedback_key`**. The wrapper traces the scorer as a named LangSmith run (or logs feedback on the current test case under pytest/vitest), stamps `__ls_framework`/`__ls_evaluator`/`__ls_language` metadata, and shapes the scorer's return into `EvaluatorResult` objects. Python's `_run_evaluator` takes keyword arguments; JS's `_runEvaluator` takes them positionally as `(runName, scorer, feedbackKey, extra?)`.
4. **Scorer return shapes.** The scorer handed to the wrapper may return a bare `bool`/`number`, a tuple of `(score, reasoning)` or `(score, reasoning, metadata)`, or a dict of `{feedback_key: score-or-{score, reasoning, metadata, source_run_id}}` entries for multi-result evaluators. A dict entry without a `"score"` key raises (`_process_score`/`processScore`). Public single-result helpers defensively unwrap a list return with `res[0]`.
5. **Run naming.** Simple evaluators pass `run_name` equal to the `feedback_key`, both the snake_case evaluator name (`exact_match`, `levenshtein_distance`, `embedding_similarity`). Family factories derive both from configuration: the trajectory match factory uses `trajectory_<mode>_match`. LLM judges derive `llm_as_<feedback_key>_judge` — with one known divergence: Python picks the plain `"llm_as_judge"` when `feedback_key == "score"`, while JS does so when `feedbackKey !== "score"`, so the JS default key produces `llm_as_score_judge`. Pick the convention that matches your family and mirror it exactly.
6. **Async.** Python ships parallel sync and async variants of every evaluator, with `async` placed immediately after `create_` for factories (`create_async_llm_as_judge`) and as a `_async` suffix for direct evaluators (`exact_match_async`, `levenshtein_distance_async`). JS exposes a single `async` function per capability — its wrapper always awaits scorers. Adding a Python sync variant without its async twin is a review-blocking gap.
7. **Errors.** Raise descriptive errors for missing required parameters, matching the existing message style, and validate static configuration at factory time (it cannot vary per example) while validating per-example requirements at call time. The family's error strings are part of parity: Python and JS raise the identical text `"Levenshtein distance requires both outputs and reference_outputs"`, while `exactMatch` says `referenceOutputs` — copy the wording of the closest sibling and keep both trees in agreement.
8. **Reuse the normalizers.** For message-list inputs use `_normalize_to_openai_messages_list`; for turning arbitrary app outputs into strings use `_normalize_final_app_outputs_as_string` (Python) / `_normalizeOutputsAsString` (JS). Do not hand-roll conversions the pipeline already owns.

## Step 2: Implement in Python and mirror in JS

Implement under `/python/openevals` and mirror under `/js/src` in the same change. Use two existing evaluators as structural templates:

- **Simplest template — `levenshtein`** (`python/openevals/string/levenshtein.py`, `js/src/string/levenshtein.ts`): a private `_scorer`, a public sync/async pair (Python) or one async export (JS), each calling the run wrapper with `run_name="levenshtein_distance"` and `feedback_key="levenshtein_distance"` and unwrapping list returns. If your evaluator needs no configuration, this is the whole pattern.

  ```python
  def levenshtein_distance(*, outputs: Any, reference_outputs: Any, **kwargs: Any) -> EvaluatorResult:
      def get_score():
          return _scorer(outputs, reference_outputs)

      res = _run_evaluator(
          run_name="levenshtein_distance",
          scorer=get_score,
          feedback_key="levenshtein_distance",
      )
      if isinstance(res, list):
          return res[0]
      return res
  ```

- **Mid-complexity template — trajectory match** (`python/openevals/trajectory/match.py`, `js/src/trajectory/match.ts`): a `create_*` factory that validates its mode options at factory time (raising `ValueError`/`Error` for invalid `trajectory_match_mode` and `tool_args_match_mode`), selects one of several scorers, closes over the configuration, normalizes both trajectories through the message normalizer, and delegates to the run wrapper with derived run name and feedback key `trajectory_<mode>_match`. Follow this shape whenever configuration exists — including the pattern of validating before returning the closure, so misconfiguration fails at factory call time.

Mirroring means mirroring behavior, not bytes: the same defaults, the same scorer semantics, the same error conditions, with camelCase parameter names in JS. When the two languages cannot agree exactly (JS `undefined` vs Python `None`, serializer differences), copy the approach of the closest sibling and document the divergence in the family page.

## Step 3: Wire exports

Export wiring is where the languages genuinely differ — check both halves against this list:

**Python** (`/python/openevals`):

1. Add the new symbols to the **submodule's `__init__.py`** (e.g. `openevals/trajectory/__init__.py` imports from `match` and `llm` and declares `__all__`). This is mandatory and usually sufficient.
2. Add to the **package root `openevals/__init__.py` only if the evaluator belongs in the narrow root API**. The root deliberately exports only three families today — `exact_match`/`exact_match_async`, the `create_llm_as_judge` pair, and the trajectory factories (sync and async each) — so string, JSON, code, and simulator evaluators are imported from submodules. If you do add a root export, add both the sync and async variants together.
3. Prompt constants are **not** root exports at all (see Step 5).

**JS** (`/js/src`):

1. Export from the **family barrel if one exists** — `trajectory/index.ts` re-exports `createTrajectoryMatchEvaluator` and the trajectory judge; the root barrel picks it up via `export * from "./trajectory/index.js"`. Families without a barrel (`string`, `json`) are listed directly in the root barrel.
2. Add the symbol to the **root barrel `js/src/index.ts`** (unless it must live only in a subpath, like the code evaluators).
3. Only for a **brand-new npm subpath** (the precedent is `code/typescript` and `code/e2b`, which isolate optional dependencies): add an `entrypoints` entry in `langchain.config.js`, an `exports` entry (plus `files` entries) in `package.json`, and `requiresOptionalDependency` if the subpath needs a package openevals does not ship as a runtime dependency. The build (`yarn build` → `lc_build --create-entrypoints`) generates the root-level stub files — they are gitignored build products; never hand-edit them.

## Step 4: Add mirrored tests

Tests are mirrored across languages and double as the executable spec of parity:

- **Locations.** Python: `/python/tests` (flat files like `test_levenshtein.py`, or a family directory like `tests/trajectory/`). JS: colocated per-family under `js/src/**/tests/` (e.g. `js/src/string/tests/levenshtein.test.ts`, `js/src/trajectory/tests/trajectory.test.ts`) or central in `js/src/tests/`.
- **Instrumentation.** Python tests use `@pytest.mark.langsmith` (plus `@pytest.mark.asyncio` for async) so each case is reported to LangSmith; JS uses `ls.describe`/`ls.test` from `langsmith/vitest`. The test steps in CI run with `LANGSMITH_TRACING` enabled and provider credentials; judge and embedding tests make live provider calls, so a green local run needs `LANGSMITH_API_KEY`/`OPENAI_API_KEY` (JS additionally loads `dotenv/config` via `vitest.config.ts`).
- **Coverage to mirror.** At minimum: a pass case and a fail case asserting the result's `key` and `score` (and `comment` where relevant), the async variants in Python, and error cases for missing/invalid parameters. Python also conventionally includes a `client.evaluate`/`client.aevaluate` integration check (see `test_levenshtein.py`).

## Step 5: Prompt constants, both registries, identical text

If the evaluator introduces prompt constants (`SOMETHING_PROMPT`, UPPER_SNAKE_CASE):

1. Create the constant file in **both** `python/openevals/prompts/<category>/` and `js/src/prompts/<category>/` with **identical text** (modulo the language's string-literal wrapper).
2. Python: import and `__all__` it in the category `__init__.py`, then again in the top-level `openevals/prompts/__init__.py` (33 constants across eight categories are registered this way today). JS: add one `export { … } from …` line to `js/src/prompts/index.ts` — the root barrel re-exports it automatically.
3. Declare only placeholders the judge scorer actually supplies: `inputs`, `outputs`, `reference_outputs`, plus extra evaluator kwargs; an unfilled slot makes every call raise at format time.
4. Document the constant in the root README's prompt table — `scripts/generate_language_readmes.py` derives `python/README.md` and `js/README.md` from the root README, so a constant missing there is missing from both package docs.

For non-prompt documentation changes, the root README is likewise the single source: edit it in paired `<details><summary>Python</summary>` / `<details><summary>TypeScript</summary>` blocks, then regenerate the package READMEs (`python scripts/generate_language_readmes.py`). The "Creating your own" section of the README shows the minimal custom-evaluator pattern that in-repo evaluators follow.

## Validation loop

Run, in order, the narrowest checks that can fail:

1. **Narrowest tests.** Python: `cd python && uv run pytest tests/test_<family>.py -v` (or `tests/trajectory/test_trajectory.py` etc.). JS: `cd js && yarn test <path/to/file.test.ts>` (vitest filters by path). Fix failures here first — they are almost always parity breaks.
2. **Python format gate.** `uv run ruff format --check .` from `python/` — CI treats this as a hard gate before the tests even run.
3. **JS format, lint, and build.** From `js/`: `yarn format:check` (prettier), `yarn lint` (eslint plus the `dpdm` circular-dependency check), and `yarn build` (the `lc_build` pipeline) — the build is what CI's build workflow runs, and it catches entrypoint/barrel mistakes that unit tests cannot.

### CI gates

- **`integration_tests.yml`** — both jobs always run install and their format checks; the test steps are additionally gated on changed files (a `git diff` grep against `^python/...` and `^js/...` patterns), event type, the `release` label, and a dependabot exclusion. Tests run with LangSmith tracing and provider secrets, so an evaluator whose tests pass locally but rely on unset credentials will surface there.
- **`build.yml`** — runs the JS build; on pull requests it executes only when `js/` source files changed, so a Python-only PR does not pay for it.

### Releases

Publishing is triggered exclusively by **version-bump commits**: `release.yml` fires on pushes to `main` touching `python/pyproject.toml` (publishing only when that version is not yet on PyPI, so dependency-only edits are no-ops), and `release_js.yml` fires on `js/package.json` pushes, gated by `check-version` (package.json vs the `__version__` constant in `src/index.ts`) and `check-npm-version` (must exceed the registry version). Bump JS with `yarn bump-version` (it rewrites both version records in one run); edit `pyproject.toml` directly for Python. The two version streams drift intentionally — merging an evaluator without a bump ships nothing. Full mechanics are in [Build & Release](../operations/build-and-release.md).

## Parity checklist

Before opening the PR, confirm every line for both languages:

- [ ] **Same factory/evaluator names** modulo camelCase (`create_trajectory_match_evaluator` ↔ `createTrajectoryMatchEvaluator`).
- [ ] **Same `feedback_key` defaults** and the same run-name derivation (including the `llm_as_*_judge` pattern and its default-key quirk, if judge-family).
- [ ] **Same validation errors** — same conditions, and identical message text where the languages allow.
- [ ] **Same score return conventions** — bare score / tuple / keyed multi-result dict, with the same aggregation semantics.
- [ ] **Same prompt constants** — identical text in both registries, same placeholder sets.
- [ ] **Tests covering the same cases** — pass, fail, async (Python), and error cases mirrored.
- [ ] **Exports wired in both trees** — Python submodule (and root only if warranted), JS family/root barrel (and subpath only if warranted).
- [ ] **Root README updated** in paired language blocks, package READMEs regenerated.
- [ ] **Version bump decision made** — usually only on the release-bound merge.

## Related pages

- [Evaluator Pipeline](../architecture/evaluator-pipeline.md) — the factory/scorer/wrapper machinery these conventions formalize
- [Repository Architecture & Language Parity](../architecture/overview.md) — the mirrored-tree invariant and export-surface asymmetries behind Steps 2–3
- [Prebuilt Prompts](../concepts/prebuilt-prompts.md) — prompt registry layout and the placeholder contract for Step 5
- [Test Suite](../testing/test-suite.md) — what the mirrored test trees and CI jobs actually run
- [Build & Release](../operations/build-and-release.md) — CI workflow map, version-bump triggers, and publish gates
