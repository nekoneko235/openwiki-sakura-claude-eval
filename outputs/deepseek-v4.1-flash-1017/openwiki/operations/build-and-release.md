---
type: "Operations Guide"
title: "Build, Versioning, and Release Operations"
description: "How the two openevals packages are built and published: the lc_build/langchain.config.js TypeScript pipeline with its version invariant, the uv/setuptools Python package metadata, and the two GitHub release workflows with their permission separation and already-published version gates."
tags: ["build", "release", "packaging", "ci", "versioning", "trusted-publishing", "operations"]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-22T06:35:55.214Z
sources:
  - id: openwiki-source-3638ff2c170b760df159d81b
    resource: repo://.github/actions/uv_setup/action.yml
  - id: openwiki-source-79b37831c9c81206da1d88ec
    resource: repo://.github/dependabot.yml
  - id: openwiki-source-7a80b79a6fb3618cbfab08a2
    resource: repo://.github/workflows/build.yml
  - id: openwiki-source-9069a5dd5fbb579fbd5470ce
    resource: repo://.github/workflows/integration_tests.yml
  - id: openwiki-source-625291c113f5f63dc5c85aa2
    resource: repo://.github/workflows/release_js.yml
  - id: openwiki-source-4d1d392666be6dfdd7a91a2e
    resource: repo://.github/workflows/release.yml
  - id: openwiki-source-a0563fdb2f1773525e613e5a
    resource: repo://js/.gitignore
  - id: openwiki-source-25a511df9e87be406d993473
    resource: repo://js/.yarnrc.yml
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
  - id: openwiki-source-6e042a38d232044661b112ce
    resource: repo://js/tsconfig.json
  - id: openwiki-source-7092d3bad95f5183dc7b4e31
    resource: repo://js/yarn.lock
  - id: openwiki-source-726d6d24e8914878662e4ff7
    resource: repo://python/openevals/__init__.py
  - id: openwiki-source-e8ccc4222c6775a30580b26e
    resource: repo://python/pyproject.toml
  - id: openwiki-source-6009d5a10fe7ac5ba1588b08
    resource: repo://python/uv.lock
  - id: openwiki-source-49bdb8c13010f7cbe1786d27
    resource: repo://scripts/generate_language_readmes.py
generated: { by: "openwiki/0.9.0", at: "2026-11-22T06:35:55.214Z" }
---

# Build, Versioning, and Release Operations

The repository publishes two independently versioned packages from one tree: `openevals` on PyPI from [`python/`](../../python/pyproject.toml) and `openevals` on npm from [`js/`](../../js/package.json). They share a design but not a build system, so this page treats them separately and then compares the two release pipelines. The architecture of the code being packaged is in [Repository Architecture Overview](../architecture/overview.md); the CI jobs that gate merges (as opposed to releases) are in [CI and Docs Automation](ci-and-docs-automation.md).

## TypeScript: `lc_build` driven by `langchain.config.js`

The entire JS build is one package script:

```bash
yarn build          # → yarn lc_build --create-entrypoints --pre --tree-shaking
```

`lc_build` is the `bin/build.js` entrypoint of the `@langchain/scripts` devDependency, which [`js/package.json`](../../js/package.json) pins **exactly** (`"@langchain/scripts": "0.1.3"`, no range). The build tool itself is therefore version-locked: output layout changes only through a deliberate bump. What the build emits is not inferred from the source tree — it is read from `config` in [`js/langchain.config.js`](../../js/langchain.config.js), and that file is the de facto build contract.

### What the config controls

| Key | Value in this repo | Effect |
| --- | --- | --- |
| `entrypoints` | `index`, `code/typescript`, `code/e2b`, `llm`, `prompts`, `types`, `utils` | Each key becomes a package subpath; the value is the module inside `src/` that backs it (`code/e2b` → `code/e2b/index`). |
| `requiresOptionalDependency` | `code/typescript`, `code/e2b` | Those two entrypoints are built knowing their optional packages may be absent at import time. |
| `internals` | `/node:/`, `/js-tiktoken/`, `/langsmith/`, `/@langchain/core/runnables/`, `/@langchain/core/prompts/`, `/@langchain/core/messages/`, `/langchain/chat_models/universal/`, `/@langchain/core/utils/json_schema/` | Matching imports stay external in the bundle; everything else is fair game for bundling. |
| `tsConfigPath` | `./tsconfig.json` | The compiler configuration used for the ESM + declaration pass. |
| `packageSuffix` | `core` | Passed to `lc_build` as the package-family suffix; this repo leaves it at the default. |
| `cjsSource` / `cjsDestination` | `./dist-cjs` → `./dist` | Where the CommonJS pass is compiled and where it is collected from. |
| `abs` | resolver helper | Lets the config resolve paths relative to itself. |

The `internals` list is the subtle one: importing a module that matches one of those regexes leaves it external (a peer/dependency relationship), while importing anything else pulls it into the bundle. Adding a new third-party import to `src/` changes what ships in `dist/`, so treat that list as source rather than as configuration trivia.

### Dual ESM/CJS output

`js/package.json` sets `"type": "module"`, so `.js` files are ESM. The CJS half comes from a second compiler configuration, [`js/tsconfig.cjs.json`](../../js/tsconfig.cjs.json), which extends the main [`js/tsconfig.json`](../../js/tsconfig.json) with `module: "commonjs"`, `declaration: false`, and test directories excluded. The main config (`target ES2021`, `strict`, `declaration: true`, `noUnusedLocals`/`noUnusedParameters`, `src/**/*.test.ts` excluded) is what produces the `.d.ts` files.

Every declared subpath ships four artifacts at the package root, and all four are hand-listed in `files` and wired into `exports` with `types`/`import`/`require` conditions:

| Subpath | Source entry | Emitted root artifacts |
| --- | --- | --- |
| `openevals` | `src/index.ts` | `index.js`, `index.cjs`, `index.d.ts`, `index.d.cts` |
| `openevals/code/typescript` | `src/code/typescript.ts` | `code/typescript.{js,cjs,d.ts,d.cts}` |
| `openevals/code/e2b` | `src/code/e2b/index.ts` | `code/e2b.{js,cjs,d.ts,d.cts}` |
| `openevals/llm` | `src/llm.ts` | `llm.{js,cjs,d.ts,d.cts}` |
| `openevals/prompts` | `src/prompts/index.ts` | `prompts.{js,cjs,d.ts,d.cts}` |
| `openevals/types` | `src/types.ts` | `types.{js,cjs,d.ts,d.cts}` |
| `openevals/utils` | `src/utils.ts` | `utils.{js,cjs,d.ts,d.cts}` |

There is no top-level `main` or `types` field: subpath resolution depends entirely on `exports`, which also re-exports `"./package.json"` for tooling. A subpath that exists on disk but is missing from `exports` is unreachable even though the file is published.

### Why `yarn build` is the check that matters

None of those artifacts are committed — [`js/.gitignore`](../../js/.gitignore) lists `index.js`, `index.cjs`, `index.d.ts`, `index.d.cts`, the per-subpath equivalents, and `dist`. The root files only exist after a build. That makes `yarn build` the only local or CI step that proves the hand-maintained `files`/`exports` lists match reality:

- A **wrong** entry in `langchain.config.js` (source path typo, missing file) fails the build immediately, because the builder resolves each configured source.
- A **missing** entry fails silently. If you add a module to `src/` and forget the `entrypoints` key, the build still succeeds; no root artifact is emitted, `files`/`exports` (if you edited them) point at nothing, and only a consumer importing the new subpath breaks — after publish.

So the correct order is: add the source, add the `entrypoints` key, run `yarn build`, confirm the four root files appear, then update `files` and `exports`. [Adding or Changing an Evaluator](../workflows/adding-an-evaluator.md) walks that sequence. The optional-dependency split that motivates `requiresOptionalDependency` is covered in [Python/TypeScript Parity](../architecture/parity-between-languages.md).

## TypeScript versioning: three scripts, one invariant

`js/package.json` exposes three release scripts that operate on `package.json` and `src/index.ts`.

| Script | File | Behavior |
| --- | --- | --- |
| `yarn bump-version [x.y.z]` | [`js/scripts/bump-version.js`](../../js/scripts/bump-version.js) | With no argument, increments the patch component; otherwise uses the argument. Rewrites `package.json` (2-space JSON, trailing newline) **and** rewrites `export const __version__ = "…";` in `src/index.ts`. |
| `yarn check-version` | [`js/scripts/check-version.js`](../../js/scripts/check-version.js) | Reads `package.json`'s `version`, extracts `__version__` from `src/index.ts` with `/__version__\s*=\s*['"]([^'"]+)['"]/`, and **throws** on mismatch. |
| `yarn check-npm-version` | [`js/scripts/check-npm-version.js`](../../js/scripts/check-npm-version.js) | Runs `npm view openevals version`, then exits `1` unless the local version is strictly greater (`semver.lte`). |

The invariant is that [`js/src/index.ts`](../../js/src/index.ts) exports `__version__` equal to `package.json`'s `version` (both `0.2.3` today). `check-version` is not a test — it is a release gate, and it is the only thing enforcing agreement. Two practical failure modes:

- `bump-version` rewrites `__version__` with the regex `/export const __version__ = "[0-9]+\.[0-9]+\.[0-9]+";/`, which only matches a plain three-part version. Passing a prerelease tag (e.g. `0.3.0-rc.1`) updates `package.json` but leaves `index.ts` on the old string, so the next `yarn check-version` fails. Edit `index.ts` by hand for any non-`x.y.z` version.
- `check-npm-version` imports `semver`, which is **not** declared in `js/package.json`; the import resolves only because Yarn's node-modules linker (`.yarnrc.yml: nodeLinker: node-modules`) hoists a transitive copy. A hoisting change breaks the release check, not the library.

Python has no equivalent script and no `__version__` in [`python/openevals/__init__.py`](../../python/openevals/__init__.py): `pyproject.toml` is the single source of truth, so there is nothing to keep in sync.

## Python: `uv build` over `pyproject.toml`

The Python package has no compile step. [`python/pyproject.toml`](../../python/pyproject.toml) is both the build input and the published metadata, and the release job runs:

```bash
uv build        # run with working-directory: python
```

Building produces `python/dist/` (sdist + wheel) which is uploaded as the `dist` artifact and re-downloaded by the later jobs, so the bytes that get published are the bytes that were built.

### Packaging metadata worth knowing

- `name = "openevals"`, `version = "0.2.5"`, `readme = "README.md"`. That README is a **generated** file: [`scripts/generate_language_readmes.py`](../../scripts/generate_language_readmes.py) derives `python/README.md` and `js/README.md` from the root `README.md` at release-doc time, so a stale per-package README ships as stale long-description metadata.
- `requires-python = ">=3.10"`, while `python/.python-version` pins `3.11` for local dev and the release workflow sets `PYTHON_VERSION: "3.11"`. Anything relying on 3.11-only syntax imports cleanly in CI and breaks for a 3.10 user.
- Runtime dependencies: `langchain>=0.3.18`, `langchain-openai>=0.3.6`, `langsmith>=0.3.32`, `rich>=13.9.4`, and `langchain-core>=1.8.0; python_version >= '3.11'` — note the marker: on 3.10 there is no direct `langchain-core` requirement.
- `[project.optional-dependencies]` declares the installability gates: `e2b-code-interpreter = ["e2b-code-interpreter>=1.1.1"]` and `typesafe = ["langchain-typesafe>=0.1.0; python_version >= '3.11']`. The `typesafe` extra installs nothing on 3.10, so `pip install "openevals[typesafe]"` silently succeeds there while the deferred import in `openevals.graph` still raises. [`python/uv.lock`](../../python/uv.lock) records these as `provides-extras = ["e2b-code-interpreter", "typesafe"]` and mirrors the markers, so a lock-file change that drops a marker is visible in review.
- The project declares no `[build-system]`, so `uv build` falls back to its default setuptools backend; package discovery is `[tool.setuptools.packages.find] include = ["openevals*"]`, which is why every new module must live inside the `openevals` package to be shipped.
- `[dependency-groups] dev` holds the test/tooling set (`pytest`, `pytest-asyncio`, `pytest-timeout`, `ruff`, `mypy`, `pyright`, provider SDKs). Dev groups are never published, so a checker or provider SDK used only by tests and examples belongs there, not in `dependencies`.

### Dependency resolution pins

Both languages carry resolution pins that constrain builds rather than library behavior:

- Python: `[tool.uv] constraint-dependencies` pins `cryptography>=50.0.0`, `pyasn1>=0.6.4`, `pygments>=2.20.0`, `setuptools>=83.0.0`. They propagate into `python/uv.lock`'s `[manifest] constraints` and affect `uv sync`/`uv lock`, not the published wheel's requirements.
- JavaScript: `js/package.json`'s `resolutions` block (`axios`, `brace-expansion`, `esbuild`, `form-data`, `glob`, `js-yaml`, `langsmith`, `lodash`, `minimatch`, `picomatch`, `tar`, `vite`) overrides what the lockfile installs. Because resolutions win over the declared range, editing a devDependency alone may not change the installed toolchain — for example `vite` is declared `^8.3.5` but resolves to `6.4.5` through `"vite": ">=6.4.3 <7"`. To move that tool you must change the resolution entry too.

## The two release workflows

```mermaid
flowchart TD
    A1["push to main touching python/pyproject.toml"] --> P1["build job: uv build, upload dist artifact"]
    A2["push to main touching js/package.json"] --> J1["if_release job: yarn install immutable then yarn build"]
    P1 --> P2["Check Version: read project name and version, GET pypi.org/pypi/name/version/json"]
    P2 --> P3{"version already on PyPI"}
    P3 -- "HTTP 200" --> P4["should-publish false"]
    P3 -- "HTTP 404" --> P5["should-publish true"]
    P3 -- "any other error" --> P6["job fails loudly"]
    P5 --> P7["publish job: id-token write, pypa gh-action-pypi-publish"]
    P7 --> P8["mark-release job: contents write, tag and GitHub release"]
    P4 --> P9["publish and mark-release skipped, run is green"]
    J1 --> J2["yarn check-version: package.json versus src/index.ts __version__"]
    J2 --> J3{"yarn check-npm-version: local version greater than npm latest"}
    J3 -- "yes" --> J4["npm publish using OIDC trusted publishing"]
    J3 -- "no, or npm view failed" --> J5["should_publish false, no publish, run is green"]
```

Trigger, build, already-published check, publish, and release marking for both packages, including where each path fails loudly versus skips.

### `release-python` (`.github/workflows/release.yml`)

Triggered by a push to `main` that touches `python/pyproject.toml`, and callable via `workflow_call` (inputs `working-directory`, `dangerous-nonmain-release`) or `workflow_dispatch` with the same inputs. The build job is additionally guarded by `if: github.ref == 'refs/heads/main' || inputs.dangerous-nonmain-release`, and it runs in the `Scheduled testing` environment — the only workflow in the repo with an environment gate on its build.

The workflow is deliberately three jobs, and the comment in the file explains why:

> We want to keep this build stage *separate* from the release stage, so that there's no sharing of permissions between them. […] Otherwise, a malicious `build` step (e.g. via a compromised dependency) could get access to our GitHub or PyPI credentials.

That reasoning is the reason to keep the jobs split if you ever edit this file:

| Job | Permissions | What it does |
| --- | --- | --- |
| `build` | workflow-level `contents: read` only | `uv build` in `python/`, upload `dist` artifact, then the inline Python version check. Emits `pkg-name`, `version`, `should-publish`. |
| `publish` | `id-token: write` only | Downloads `dist`, publishes with `pypa/gh-action-pypi-publish` (`attestations: false` as a temporary workaround). Gated on `needs.build.outputs.should-publish == 'true'`. |
| `mark-release` | `contents: write` only | Downloads `dist`, creates the GitHub release with `ncipollo/release-action`, tag `openevals==<version>`, `commit: main`, `makeLatest: true`, generated notes. |

`id-token: write` is the trusted-publishing permission: PyPI accepts the OIDC identity instead of a stored token, and the matching trusted publisher must exist on PyPI for the package. No PyPI password secret appears anywhere in the workflow — do not add one.

The version gate is the reason dependency-only commits are safe. It reads `[project]` from `pyproject.toml` with `tomllib`, then requests `https://pypi.org/pypi/{name}/{version}/json`:

- **200** → already published → `should-publish=false` → `publish` and therefore `mark-release` are skipped and the run is green.
- **404** → not published → `should-publish=true`.
- **Anything else** (network error, 5xx) → re-raised → the job fails.

Because `mark-release` declares `needs: [build, publish]`, a skipped `publish` also skips tagging, so a run that published nothing leaves no release behind.

The release environment variables `UV_FROZEN: "true"` and `UV_NO_SYNC: "true"` keep the job from re-resolving or syncing the project environment: `uv build` packages what `pyproject.toml` declares rather than re-locking. Interpreter setup goes through the composite action [`/.github/actions/uv_setup`](../../.github/actions/uv_setup/action.yml), which pins `UV_VERSION: "0.5.25"` and installs the requested `python-version` via `astral-sh/setup-uv`; this is the same action the integration-test jobs use, with a different uv pin (those jobs install `0.6.2` directly).

### `release_js` (`.github/workflows/release_js.yml`)

Triggered by a push to `main` that touches `js/package.json`, plus `workflow_dispatch` with `dangerous-non-main-release` (note the hyphenation differs from Python's `dangerous-nonmain-release`). It is a **single job**, `if_release`, guarded by the same main-branch-or-override condition, using Node 24 and `actions/setup-node` with `registry-url: 'https://registry.npmjs.org'`.

Sequence inside that one job: `yarn install --immutable` → `yarn run build` → `yarn run check-version` → `yarn run check-npm-version` (captured into `should_publish`) → `npm publish` when `should_publish == 'true'`.

Two things to know before editing it:

- **Build and publish share one job**, whose permissions are `contents: write` and `id-token: write` (declared at both workflow and job level). Every dependency script executed by `yarn install` and `yarn build` runs with repo-write and npm-publish capability — exactly the blast radius the Python workflow's comments are designed to prevent. If you touch this workflow, prefer splitting the build into its own read-only job and passing `dist`/the root artifacts as an artifact, mirroring `release.yml`.
- **Publishing relies on OIDC**, not a token secret: there is no `NODE_AUTH_TOKEN`/`npm_token` in the workflow or repository secrets, so authentication depends on `id-token: write` plus a trusted publisher registered for `openevals` on npmjs. Removing `id-token: write` breaks publishing.

The npm gate differs semantically from the PyPI one. `check-npm-version` compares against the **latest published** version and requires `version > latest`; the workflow wraps it in a shell `if`, so a non-greater version — or a failed `npm view` call, which also exits non-zero — sets `should_publish=false` and the run finishes **green without publishing**. That is safe against accidental double-publishes but silent on a transient registry failure, which is why the Python check deliberately re-raises non-404 errors instead of guessing.

### The build check that is not a release

[`.github/workflows/build.yml`](../../.github/workflows/build.yml) ("Build Success") runs on every push to `main`, on pull requests whose diff matches `^js/.*\.(js|ts|jsx|tsx|json)$`, and on `workflow_dispatch`. It has workflow-level `contents: read` only, sets up Node 22 with a `yarn.lock` cache, then runs `yarn install --immutable` and `yarn build`. This is the job that turns a broken `langchain.config.js`, a stale lockfile, or a build-breaking dependency bump into a red PR check. There is no equivalent Python build job: `uv build` runs only inside `release-python`.

## Local validation sequence

Run these before opening a PR; they mirror what CI actually executes.

**Python** (from `python/`):

```bash
uv venv
uv sync
uv sync --group dev
uv run ruff format --check .
uv run pytest tests -v --durations=20
```

The integration suite talks to real providers, so it needs `OPENAI_API_KEY`, `GOOGLE_API_KEY`, and the LangSmith variables that [`integration_tests.yml`](../../.github/workflows/integration_tests.yml) injects. CI runs the matrix on Python 3.13 with `UV_PYTHON` overriding `python/.python-version`; see [Test Strategy](../testing/test-strategy.md) for the timeout layering and harness quirks.

**JavaScript** (from `js/`):

```bash
yarn install
yarn build            # only step that proves langchain.config.js + files/exports agree
yarn format:check
yarn test             # vitest run, 120s per test
yarn lint             # eslint + dpdm circular-import check (local only)
```

Two gaps to be aware of, since CI will not catch them:

- `yarn lint` is never invoked by a workflow. A circular import that `dpdm --exit-code circular:1` would reject can still merge and then misbehave under one module system.
- Neither `tsc --noEmit`-style type checking nor mypy/pyright runs in CI. `yarn build` type-checks as a side effect of emitting declarations, but nothing type-checks the Python package except the tests that exercise it.

`yarn install --immutable` (as used in both `build.yml` and `release_js.yml`) fails if `yarn.lock` would change, so dependency edits must ship the lockfile. The Yarn version itself is pinned twice: `packageManager: yarn@3.5.1` in `package.json` and `yarnPath: .yarn/releases/yarn-3.5.1.cjs` in [`js/.yarnrc.yml`](../../js/.yarnrc.yml).

## Invariants that break releases

These are the cross-file couplings with no automated safety net beyond the gates listed. Each has caused, or would cause, a publish that is wrong rather than merely red.

1. **`package.json` version must equal `src/index.ts` `__version__`.** Enforced only by `yarn check-version`, which runs inside the release job and after `yarn build` — i.e. after the build. A mismatch fails the release, not the PR.
2. **Every published subpath needs three coordinated edits.** `langchain.config.js` `entrypoints` (so an artifact is emitted), `package.json` `files` (so it is packed), and `package.json` `exports` (so it is resolvable). Miss the first and the build is green with no artifact; miss either of the last two and npm publishes a subpath that cannot be imported.
3. **Optional-dependency entrypoints must stay in `requiresOptionalDependency`.** Moving `code/typescript` or `code/e2b` out of that list changes bundling so the optional package is no longer treated as absent, which is what makes `typescript` a genuinely optional peer.
4. **Python extras and `requires-python` decide installability, not importability.** `openevals.code.e2b.*` imports `e2b_code_interpreter` at module scope, so a missing extra is an `ImportError`, and the `typesafe` extra is inert below 3.11 because of its marker. Changing either without changing docs turns a documented install into a broken one.
5. **`[tool.setuptools.packages.find] include = ["openevals*"]` bounds the wheel.** A module placed outside the `openevals` package builds fine and never ships.
6. **`uv.lock` and `yarn.lock` are build inputs.** The release jobs use `--immutable` install (JS) or frozen uv (`UV_FROZEN`) so the lock is trusted as committed; a manifest edit that skips the lock fails the JS build and can publish Python metadata that disagrees with what CI tested.

## Dependabot and dependency churn

[`.github/dependabot.yml`](../../.github/dependabot.yml) opens **monthly**, grouped updates (`minor-and-patch` and `major` groups per ecosystem) for four ecosystems: `github-actions` at `/`, `uv` at `/python` with `versioning-strategy: increase`, `npm` at `/js`, and `npm` at `/sandbox/e2b` (the E2B sandbox CLI pin, unrelated to the published packages).

Only the build-relevant consequences matter here:

- Because both release workflows fire on manifest changes, a Dependabot bump to `python/pyproject.toml` or `js/package.json` starts a release run. On the Python side that is harmless by construction — the version gate finds the existing version on PyPI and skips publishing. On the JS side it depends on `check-npm-version` succeeding, so a bump without a version bump ends as a green no-publish run.
- Integration tests skip `dependabot[bot]` runs by actor check, but `build.yml` has no actor exclusion, so Dependabot's `js/` PRs still exercise `yarn install --immutable` + `yarn build` — which is where a lockfile or hoisting problem (including the undeclared `semver` import discussed above) surfaces first.
