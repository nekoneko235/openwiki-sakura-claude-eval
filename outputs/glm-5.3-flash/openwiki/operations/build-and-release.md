---
type: operations
title: Build, CI, and Release Operations
description: How the Python and JS packages build, how GitHub Actions gates jobs on changed files, and how versions are bumped and published to PyPI and npm — plus the root-README derivation step and repo-level automation context.
tags: [ci, github-actions, release, packaging, versioning, pypi, npm, operations]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-22T09:30:22.580Z
sources:
  - id: openwiki-source-3638ff2c170b760df159d81b
    resource: repo://.github/actions/uv_setup/action.yml
  - id: openwiki-source-79b37831c9c81206da1d88ec
    resource: repo://.github/dependabot.yml
  - id: openwiki-source-7a80b79a6fb3618cbfab08a2
    resource: repo://.github/workflows/build.yml
  - id: openwiki-source-9069a5dd5fbb579fbd5470ce
    resource: repo://.github/workflows/integration_tests.yml
  - id: openwiki-source-6d4b4e707b8d60b6ccfa3425
    resource: repo://.github/workflows/openwiki-update.yml
  - id: openwiki-source-625291c113f5f63dc5c85aa2
    resource: repo://.github/workflows/release_js.yml
  - id: openwiki-source-4d1d392666be6dfdd7a91a2e
    resource: repo://.github/workflows/release.yml
  - id: openwiki-source-a0563fdb2f1773525e613e5a
    resource: repo://js/.gitignore
  - id: openwiki-source-9daafdaa244fcf7646dfc20e
    resource: repo://js/langchain.config.js
  - id: openwiki-source-e3bc66e65fbfbbea4eb3b049
    resource: repo://js/package.json
  - id: openwiki-source-996ae130fc66ee70b5f6b533
    resource: repo://js/scripts/bump-version.js
  - id: openwiki-source-03b64c6cb17c76f85db6a961
    resource: repo://js/scripts/check-npm-version.js
  - id: openwiki-source-3ee9b13efd49305da249b47d
    resource: repo://js/scripts/check-version.js
  - id: openwiki-source-0e0490f13c99adb166de7c53
    resource: repo://js/src/index.ts
  - id: openwiki-source-8ec1afc211091f3b0330ca3a
    resource: repo://js/tsconfig.cjs.json
  - id: openwiki-source-53ab77c903b51559b444a7a4
    resource: repo://js/vitest.config.ts
  - id: openwiki-source-7092d3bad95f5183dc7b4e31
    resource: repo://js/yarn.lock
  - id: openwiki-source-52aed60196e66a1b3add3cec
    resource: repo://python/.python-version
  - id: openwiki-source-e8ccc4222c6775a30580b26e
    resource: repo://python/pyproject.toml
  - id: openwiki-source-49bdb8c13010f7cbe1786d27
    resource: repo://scripts/generate_language_readmes.py
generated: { by: "openwiki/0.9.0", at: "2026-11-22T09:30:22.580Z" }
---

OpenEvals is a two-package monorepo: a Python package under `python/` published to PyPI and a TypeScript package under `js/` published to npm. Build, test, and release automation lives in four GitHub Actions workflows under `.github/workflows/`, plus a shared composite action. The two languages build, test, and release through independent pipelines with deliberately parallel structure — per-language changed-file gating in CI, per-language version records, and per-language publish gates — so each package can move at its own pace. This page covers the mechanics; the monorepo layout and language-parity model are in [Repository Architecture & Language Parity](../architecture/overview.md), and the test suites themselves in [Test Suite](../testing/test-suite.md).

## Workflow map

| Workflow | Trigger | Role |
|---|---|---|
| `build.yml` ("Build Success") | push / PR to `main`, manual dispatch | Builds the JS package; on PRs runs only when `js/` files changed |
| `integration_tests.yml` | push / PR to `main`, manual dispatch | Changed-file-gated integration suites: Python (pytest + `ruff format --check`) and JS (vitest + `prettier --check`) |
| `release.yml` (`release-python`) | push to `main` touching `python/pyproject.toml`; callable; manual dispatch | `uv build`, PyPI version probe, trusted publishing, GitHub release tag |
| `release_js.yml` | push to `main` touching `js/package.json`; manual dispatch | `yarn build`, version checks, npm publish with OIDC |

The Python release workflow's three jobs share the `.github/actions/uv_setup` composite action, which installs uv 0.5.25 (via `astral-sh/setup-uv@v5`) with the requested Python version; the integration-test workflow instead installs uv 0.6.2 directly via `astral-sh/setup-uv@v7`.

## Changed-file gating

All three gated workflows (both test workflows and the build workflow) begin with a `changed_files` job that diffs the commit against `origin/main` (checkout uses `fetch-depth: 0` so the base commit is present) and greps the changed path list against per-language regexes:

- Python: `^python/(.*\.py|pyproject\.toml|uv\.lock)$` — Python sources, the package manifest, or the lockfile.
- JS (integration tests): `^js/(.*\.(js|ts|jsx|tsx)|package\.json|yarn\.lock)$` — JS/TS sources, the package manifest, or the lockfile.
- JS (build workflow): `^js/.*\.(js|ts|jsx|tsx|json)$` — slightly broader, catching any JSON under `js/`.

The boolean results (`python_changed`, `js_changed`) are job outputs consumed by `if:` conditions, so a PR touching only one language runs only that language's jobs. Pushes to `main` and manual dispatches bypass the gating and run everything.

```mermaid
flowchart TD
    EVT["push, PR, or manual dispatch on main"] --> CF["changed_files job"]
    CF --> D["git diff --name-only origin/main HEAD"]
    D --> P{"python/ py, pyproject.toml, uv.lock changed?"}
    D --> J{"js/ source, package.json, yarn.lock changed?"}
    P -->|"yes"| PF["python_changed=true"]
    J -->|"yes"| JF["js_changed=true"]
    PF --> PJ["python_integration_test job"]
    JF --> JJ["js_integration_test job"]
    PJ --> G{"run test steps?"}
    JJ --> G
    G -->|"push, dispatch, changed files,<br/>or release label"| T["pytest / vitest with LangSmith env"]
    G -->|"no trigger met"| F["format checks only"]
```

*Caption: both integration jobs always run their install and format-check steps; only the test steps are gated by changed files, the `release` label, event type, and the dependabot actor check.*

Within each integration job, the *test steps* carry their own condition: they run on pushes to `main`, on manual dispatch, and on PRs when the language's files changed **or** when the PR carries the `release` label (a manual override that forces the full suites in both languages). Dependabot PRs (`github.actor == 'dependabot[bot]'`) never run the test steps — dependency bumps still get the format checks, and the build workflow still gates on `js/` changes for them.

## Integration test jobs

### Python

The Python job runs on a `3.13` matrix with a 20-minute job timeout. Two details matter operationally:

- **`UV_PYTHON` override.** `python/.python-version` pins 3.11 for local development, and uv would prefer it over the interpreter installed by `setup-python`. The workflow exports `UV_PYTHON: ${{ matrix.python-version }}` so every uv command uses the CI matrix version.
- **Hang containment at two levels.** The job-level 20-minute timeout exists because a hung network call would otherwise run until GitHub's 6-hour default; pytest-timeout (configured in `python/pyproject.toml`: 300s per test, `signal` method, session-wide asyncio event loop) catches hangs *inside* a test, while the job timeout covers hangs outside tests, such as LangSmith uploading results at interpreter exit.

Steps: `uv venv` + `uv sync` + `uv sync --group dev`, `uv run ruff format --check .` (formatting is a hard gate), then `uv run pytest tests -v --durations=20` — `-v` prints each test ID as it starts so a timeout names its test, and `--durations=20` surfaces tests creeping toward the timeouts.

### JS

The JS job runs Node 22.x with a Yarn cache keyed on `js/yarn.lock`, 15-minute job timeout (vitest already limits each test to 2 minutes via `js/vitest.config.ts`). Steps: `yarn install`, `yarn format:check` (prettier over `src/`), then `yarn test` (vitest with `dotenv/config` setup and a 120-second per-test timeout).

### Shared environment

Both jobs run the suites with LangSmith tracing enabled and a shared set of secrets: `LANGSMITH_TRACING`, `LANGSMITH_ENDPOINT`, `LANGSMITH_API_KEY`, `OPENAI_API_KEY`, `OPENAI_BASE_URL`, `GOOGLE_API_KEY`, and `LANGSMITH_GATEWAY`. When `LANGSMITH_GATEWAY` is set, langchain integrations route through the gateway and authenticate with `LANGSMITH_GATEWAY_API_KEY`, falling back to `LANGSMITH_API_KEY` (which is not valid for the gateway) — CI sets it to `LANGSMITH_GATEWAY_API_KEY || OPENAI_API_KEY` because `OPENAI_API_KEY` is the key CI already uses against the gateway via `OPENAI_BASE_URL`. See [LangSmith](../integrations/langsmith.md) for what tracing does to the tests.

## JS packaging: entrypoints and dual ESM/CJS

`yarn build` runs `yarn lc_build --create-entrypoints --pre --tree-shaking`, the build tool from the `@langchain/scripts` dev dependency, driven by the repo-checked configuration in `js/langchain.config.js`:

- **`entrypoints`** maps each public subpath to its source root: `index` → `index`, `code/typescript` → `code/typescript`, `code/e2b` → `code/e2b/index`, `llm` → `llm`, `prompts` → `prompts/index`, `types` → `types`, `utils` → `utils`.
- **`internals`** lists module patterns (Node builtins, `js-tiktoken`, `langsmith`, specific `@langchain/core` subpaths such as `/runnables`, `/prompts`, `/messages`, `/utils/json_schema`, and `langchain/chat_models/universal`) that lc_build consumes for its bundling/tree-shaking boundary decisions.
- **`requiresOptionalDependency`** marks `code/typescript` and `code/e2b` as the two entrypoints whose functionality needs a package openevals itself does not ship as a runtime dependency.
- **`cjsSource: "./dist-cjs"` / `cjsDestination: "./dist"`** plus `tsConfigPath` and `packageSuffix: "core"` round out the config.

The build emits generated per-entrypoint stub files at the package root and under `code/` — `index.js`/`index.cjs`/`index.d.ts`/`index.d.cts` and so on — all listed in `package.json` `files` and gitignored (they are build products, never edited by hand). `package.json` `exports` maps each subpath (`openevals`, `openevals/code/typescript`, `openevals/code/e2b`, `openevals/llm`, `openevals/prompts`, `openevals/types`, `openevals/utils`) to those stubs with `types`, `import`, and `require` conditions, so consumers get dual ESM/CJS with type definitions.

### Optional-dependency entrypoints

`requiresOptionalDependency: ["code/typescript", "code/e2b"]` reflects the dependency split: the `typescript` compiler is an optional peer dependency (`peerDependenciesMeta` marks it optional) and `@e2b/code-interpreter` is only a dev dependency. Consumers who want those evaluators must install the extra package themselves and import from the subpath rather than the root barrel — the same split exists on the Python side via the `e2b-code-interpreter` extra.

### CJS interop

Dual format is produced in two passes: `tsconfig.cjs.json` extends the base tsconfig with `"module": "commonjs"` and `declaration: false` (excluding tests) to compile the CommonJS output into `dist-cjs`, and lc_build copies it into `dist` (`cjsSource` → `cjsDestination`) alongside the ESM/tree-shaken output. The `.cjs` stubs then resolve into that merged `dist/`. `js/.eslintrc.cjs` ignores `dist-cjs` as generated output.

### The resolutions block

`package.json` `resolutions` pins floor versions for a list of transitive dependencies — `axios`, `brace-expansion`, `esbuild`, `form-data`, `glob`, `js-yaml`, `langsmith >=0.11.5`, `lodash`, `minimatch`, `picomatch`, `tar`, and `vite ">=6.4.3 <7"` — a security-and-compatibility override layer Yarn applies at install time. These are not runtime dependencies of openevals; they force the dependency tree above minimums. The `vite` range is visible in the lockfile, where it resolves to 6.4.5.

## Versioning and bump mechanics

Versions between the two languages **intentionally diverge** — they are tracked per language, triggered by different files, and drift freely (currently JS 0.2.3 vs Python 0.2.5). Never assume version parity when reporting or pinning.

- **Python** records its version solely as `version = "0.2.5"` in `python/pyproject.toml`. There is no in-code `__version__` constant.
- **JS** records its version twice: `"version"` in `js/package.json` and `export const __version__` in `js/src/index.ts`.

`js/scripts/bump-version.js` (run as `yarn bump-version`, optionally with an explicit version argument) keeps the two in step in one run: it takes the argument or bumps the patch segment, rewrites `package.json`, then regex-replaces the `__version__` line in `src/index.ts`. Two guard scripts protect releases: `scripts/check-version.js` throws if `package.json` and `index.ts` disagree, and `scripts/check-npm-version.js` runs `npm view openevals version` and exits nonzero unless the package.json version is strictly greater than the registry version (it also exits nonzero on any check error).

## Python release pipeline (`release.yml`)

`release-python` triggers on pushes to `main` that touch `python/pyproject.toml` — the only version-bearing file — and can also be called as a reusable workflow (`workflow_call` with a `working-directory` input) or dispatched manually. Both non-push entry points offer a `dangerous-non-main-release` boolean that permits releasing off `main`; every job otherwise guards with `github.ref == 'refs/heads/main'`. Workflow-level env sets `PYTHON_VERSION: "3.11"`, `UV_FROZEN: "true"`, and `UV_NO_SYNC: "true"` so builds resolve strictly from the lockfile.

<!-- openwiki: mermaid parse failed and this diagram was converted to a text fence so it does not break rendering. Fix the diagram source and restore the mermaid fence. Parser error: Heuristic: an unescaped angle bracket inside a label breaks rendering; rephrase the label. -->
```text
flowchart LR
    subgraph PYREL["release-python"]
        B1["uv build"] --> ART["upload dist artifact"]
        ART --> CV["check-version against PyPI JSON API"]
        CV -->|"version already on PyPI"| NOOP["build passes, publish skipped"]
        CV -->|"404, new version"| PUB["publish job, id-token write<br/>gh-action-pypi-publish"]
        PUB --> TAG["mark-release job, contents write<br/>tag openevals==version"]
    end
    subgraph JSREL["release_js"]
        B2["yarn build"] --> CV2["check-version<br/>package.json vs __version__"]
        CV2 --> CV3["check-npm-version<br/>must exceed registry version"]
        CV3 -->|"new version"| NPM["npm publish with OIDC"]
        CV3 -->|"version exists"| NOOPN["publish skipped"]
    end
```

*Caption: each pipeline builds once, probes its registry, publishes only for a genuinely new version, and the Python pipeline additionally cuts a tagged GitHub release.*

### Build job

Runs in the `Scheduled testing` GitHub environment with default read-only permissions. It builds with `uv build`, uploads the `dist/` artifact, and runs the **Check Version** step: an inline Python script reads `project.name` and `project.version` from `pyproject.toml` and probes `https://pypi.org/pypi/{name}/{version}/json`. An HTTP 404 means the version is new (`should-publish=true`); a successful response means it already exists and publishing is skipped; any other error fails the job rather than guessing. This makes merges that edit `pyproject.toml` without bumping the version — routine dependency updates — a complete no-op for the release.

### Publish job — trusted publishing separation

The workflow's comment states the intent directly: the build stage is kept *separate* from the release stage so permissions are not shared — a malicious build step (e.g., via a compromised dependency) must not reach GitHub or PyPI credentials. Accordingly:

- **`publish`** holds only `id-token: write` (PyPI trusted publishing, which must also be configured on PyPI per package), downloads the `dist` artifact, and publishes with `pypa/gh-action-pypi-publish@release/v1` (`verbose`, `print-hash`, `attestations: false` as a temporary workaround for the v1.11.0 default).
- **`mark-release`** holds `contents: write` and, after both prior jobs succeed, creates the GitHub release with `ncipollo/release-action@v1`: tag `openevals=={version}` on `main`, `makeLatest: true`, generated release notes, and the dist artifacts attached.

## JS release pipeline (`release_js.yml`)

Triggers on pushes to `main` touching `js/package.json` (plus a manual dispatch with the same `dangerous-non-main-release` escape hatch). The single `if_release` job runs on **Node 24.x** — one version newer than the 22.x used in build/test CI — configured with `registry-url: https://registry.npmjs.org` for npm auth, and holds both `contents: write` and `id-token: write` (npm OIDC). Steps:

1. `yarn install --immutable`, then `yarn run build` (the same `lc_build` pipeline as CI).
2. `yarn run check-version` — fails the release if `package.json` and `src/index.ts` `__version__` disagree.
3. `yarn run check-npm-version`, captured into a `should_publish` output — publishing proceeds only for a version strictly greater than the one on npm.
4. `npm publish` (gated on `should_publish == true`).

Unlike the Python pipeline there is no separate build job and no GitHub release step; the safety boundary is the version-check gate plus OIDC rather than job separation.

## Root README derivation

The root `README.md` (~4,600 lines) is the canonical documentation: every documented feature interleaves Python and TypeScript usage in paired `<details><summary>Python</summary>` / `<details><summary>TypeScript</summary>` blocks so the two implementations' examples are edited together. `scripts/generate_language_readmes.py` derives the per-package READMEs from it in three steps per target language:

1. Remove every opposite-language `<details>` block entirely (regex over the `<summary>` text with DOTALL matching).
2. Unwrap the target language's blocks, keeping the inner content without the `<details>`/`<summary>` tags.
3. Collapse runs of three or more newlines, then write `./python/README.md` and `./js/README.md`.

Run it from the repository root after editing the root README (`python scripts/generate_language_readmes.py`); never edit the language READMEs directly — they are derived artifacts and your edits would be overwritten by the next regeneration. No CI workflow invokes the generator, so regeneration is a manual maintenance step: stale package READMEs signal an unregenerated root edit. The derivation matters downstream, too — `python/pyproject.toml` sets `readme = "README.md"`, so the *derived* `python/README.md` is what `uv build` packages into the PyPI distribution.

## Repository automation context

Two scheduled automations operate alongside the build/release pipelines:

- **Dependabot** (`.github/dependabot.yml`) updates four ecosystems monthly — `github-actions` at the root, `uv` in `python/`, and `npm` in both `js/` and `sandbox/e2b` — grouping PRs into minor-and-patch and major batches. Per the gating rules above, dependabot PRs skip integration test steps but still receive format checks and the JS build gate.
- **`openwiki-update.yml`** runs on a daily cron (`0 8 * * *`) and manual dispatch: it checks out full history, runs `openwiki code --update --print`, and opens an update PR on the `openwiki/update` branch whose staged paths are limited to `openwiki/`, `AGENTS.md`, and the workflow file itself (plus `CLAUDE.md` when present). Wiki regeneration is handled by this documented OpenWiki maintenance process — it is documentation tooling, not part of build or release.

## Operational notes

- **Node version split.** Build/test CI pins Node 22.x; the JS release runs Node 24.x. A package that builds on 22 and publishes on 24 is the intended configuration — do not "fix" the mismatch by aligning them without checking both.
- **Release safety nets are asymmetric.** Python: registry probe makes non-version `pyproject.toml` merges no-ops, and build/publish permissions are separated for trusted publishing. JS: `check-version` and `check-npm-version` gates plus OIDC, all inside one job.
- **Timeouts are layered.** Job-level timeouts (20 min Python, 15 min JS) exist to stop hangs *outside* tests; in-test timeouts (pytest-timeout 300s signal method, vitest 120s) stop hangs inside them.
- **Generated vs. checked-in.** The JS entrypoint stubs, `dist/`, and `dist-cjs/` are gitignored build products; `python/README.md` and `js/README.md` are derived from the root README and checked in. Editing generated files directly is always the wrong move — regenerate instead.
- **Escape hatches.** Both release workflows support `dangerous-non-main-release` for emergency releases off `main`, and `release.yml` exposes a `working-directory` input for reusable-workflow callers.

## Related pages

- [Repository Architecture & Language Parity](../architecture/overview.md) — the monorepo layout, export surfaces, and parity model these pipelines build and ship
- [Test Suite](../testing/test-suite.md) — what the gated integration jobs actually run
- [LangSmith](../integrations/langsmith.md) — the tracing and gateway environment the CI suites run under
