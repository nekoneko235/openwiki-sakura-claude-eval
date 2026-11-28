---
type: operations guide
title: CI, Release and Versioning
description: How GitHub Actions builds, tests and publishes the openevals Python and JS packages, how versions are tracked and checked (and why they are duplicated and divergent), plus Dependabot and the scheduled OpenWiki update workflow.
tags: [ci, github-actions, release, versioning, pypi, npm, dependabot, openwiki]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-22T07:28:42.307Z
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
  - id: openwiki-source-53ab77c903b51559b444a7a4
    resource: repo://js/vitest.config.ts
  - id: openwiki-source-e8ccc4222c6775a30580b26e
    resource: repo://python/pyproject.toml
generated: { by: "openwiki/0.9.0", at: "2026-11-22T07:28:42.307Z" }
---

# CI, Release and Versioning

The repository ships two independently versioned packages named `openevals`: a Python package in `python/` (PyPI, built with `uv`) and a JS package in `js/` (npm, built with `yarn`). Automation lives in `.github/` and consists of three kinds of workflow: PR/push validation, release-on-version-change, and a scheduled documentation refresh. For the directory structure see [Repository Layout](../architecture/repository-layout.md); for what the tests exercise see [Test Strategy](../testing/test-strategy.md).

## Workflow map

| File | Trigger | Purpose |
| --- | --- | --- |
| `.github/workflows/build.yml` ("Build Success") | push/PR to `main`, manual | JS build check only |
| `.github/workflows/integration_tests.yml` | push/PR to `main`, manual | Python and JS formatting + integration tests |
| `.github/workflows/release.yml` (`release-python`) | push to `main` touching `python/pyproject.toml`; `workflow_call`; manual | Build, publish to PyPI, tag a GitHub release |
| `.github/workflows/release_js.yml` ("JS Release") | push to `main` touching `js/package.json`; manual | Build, check versions, `npm publish` |
| `.github/workflows/openwiki-update.yml` | daily cron `0 8 * * *`; manual | Regenerate `openwiki/` docs and open a PR |
| `.github/dependabot.yml` | monthly | Dependency update PRs |
| `.github/actions/uv_setup/action.yml` | composite action | Install `uv` + Python for release jobs |

## Validation workflows

### Change detection

Both `build.yml` and `integration_tests.yml` start with a `changed_files` job that checks out with `fetch-depth: 0` and runs `git diff --name-only origin/main HEAD | grep -E ...` to emit boolean outputs.

- `build.yml`: `js_changed` is true for any `js/**` `.js/.ts/.jsx/.tsx/.json` file.
- `integration_tests.yml`: `python_changed` matches `python/*.py`, `python/pyproject.toml`, `python/uv.lock`; `js_changed` matches `js/` source files plus `js/package.json` and `js/yarn.lock`.

These outputs gate only the expensive steps on pull requests; pushes to `main` and manual dispatches always run everything.

### JS build (`build.yml`)

`js_build_test` runs in `js/` on Node 22.x with the Yarn cache keyed on `js/yarn.lock`, then `yarn install --immutable` and `yarn build`. It runs on every push, on PRs only if JS changed, and on manual dispatch.

### Integration tests (`integration_tests.yml`)

Two parallel jobs, `python_integration_test` and `js_integration_test`.

**Python job**
- Matrix is a single version, Python **3.13**, installed via `astral-sh/setup-uv` (uv `0.6.2`) and `actions/setup-python`.
- `UV_PYTHON` is set to the matrix version because `python/.python-version` pins 3.11 for local development and `uv` would otherwise prefer it over the installed interpreter.
- Dependencies: `uv venv`, `uv sync`, `uv sync --group dev`.
- **Format check always runs** (not gated by change detection): `uv run ruff format --check .`.
- Tests: `uv run pytest tests -v --durations=20` (`-v` so a timeout banner is attributable to a test name; `--durations` to spot creeping slow tests).
- `timeout-minutes: 20` at job level. This backstops hangs outside any test, such as LangSmith uploading results at interpreter exit. Inside the test run, `pytest-timeout` (configured in `python/pyproject.toml`: `timeout = 300`, `timeout_method = "signal"`) fails a single hung test after five minutes while letting the run continue; provider clients additionally get a 90s request timeout in `tests/conftest.py`. A call that ignores the signal still runs until the 20-minute job limit.

**JS job**
- Node 22.x, `yarn install`, then **`yarn format:check`** (Prettier over `src`, always runs), then `yarn test`.
- `timeout-minutes: 15`; vitest enforces `testTimeout: 120000` (2 minutes) per test in `js/vitest.config.ts`.

**Test-step gating.** The test step (not the format check) only runs when `github.actor != 'dependabot[bot]'` and one of: the event is a push; the event is a PR that carries the `release` label or whose language-specific `*_changed` output is true; or manual dispatch. Dependabot PRs therefore get install and format checks but no live-model tests, since they cannot access secrets. The `release` label is the way to force the integration tests on a PR that touches neither package's source (for example a release PR).

**Secrets and environment.** The test steps run with `LANGSMITH_TRACING=true` and pull `LANGSMITH_ENDPOINT`, `LANGSMITH_API_KEY`, `OPENAI_API_KEY`, `OPENAI_BASE_URL`, `GOOGLE_API_KEY`, `LANGSMITH_GATEWAY` and `LANGSMITH_GATEWAY_API_KEY` from repository secrets. `LANGSMITH_GATEWAY_API_KEY` falls back to `OPENAI_API_KEY` (`secrets.LANGSMITH_GATEWAY_API_KEY || secrets.OPENAI_API_KEY`) because, when a gateway is configured, integrations authenticate to it with that key and `LANGSMITH_API_KEY` is not valid for the gateway. Tests therefore hit real model providers and LangSmith; there is no mocked CI tier. Workflow permissions are `contents: read` and `pull-requests: read`.

## Versioning

The version is recorded in several places that must be maintained by hand or script:

| Location | Current value | Consumer |
| --- | --- | --- |
| `python/pyproject.toml` `[project] version` | `0.2.5` | Python release workflow |
| `js/package.json` `version` | `0.2.3` | JS release workflow, `npm publish` |
| `js/src/index.ts` `export const __version__` | `0.2.3` | runtime export; checked against `package.json` |

Key points:
- **The Python and JS versions are independent and currently differ** (0.2.5 vs 0.2.3). A release of one package does not imply or require a release of the other, and tags/releases are created only for Python (see below).
- **In JS the version is duplicated** between `package.json` and `__version__` in `src/index.ts`. Edit them together.
- Python has a single source of truth (`pyproject.toml`); no equivalent in-code constant is checked by CI.

### JS version scripts (`js/scripts/`)

Exposed as `package.json` scripts `bump-version`, `check-version`, `check-npm-version`.

- `bump-version.js [x.y.z]` — sets `package.json` `version` to the argument, or increments the patch component if none is given, and rewrites `export const __version__ = "x.y.z";` in `src/index.ts` via regex. It only matches strict `MAJOR.MINOR.PATCH` literals, so pre-release suffixes (e.g. `-beta.1`) would not be rewritten in `index.ts` and would then fail the check below.
- `check-version.js` — fails with `Version mismatch!` if `package.json` and the `__version__` found in `src/index.ts` differ. Run it in the release workflow after the build.
- `check-npm-version.js` — runs `npm view <name> version` and uses `semver.lte`; exits 1 if the local version is not strictly greater than the published one, and also exits 1 if the npm lookup itself errors.

## Python release (`release.yml`)

Triggered by a push to `main` that modifies `python/pyproject.toml`, by `workflow_call` (inputs `working-directory`, `dangerous-nonmain-release`), or manual dispatch (working directory choice is only `python`). The `build` job only runs on `refs/heads/main` unless `dangerous-nonmain-release` is set. Jobs are deliberately split so credentials are scoped narrowly:

```mermaid
flowchart LR
  A["build: uv build, upload dist artifact"] --> B["Check Version vs PyPI"]
  B -->|"not on PyPI (404)"| C["publish: PyPI trusted publishing"]
  C --> D["mark-release: GitHub release and tag"]
  B -->|"already on PyPI"| E["skip"]
```

1. **build** (`environment: Scheduled testing`, `contents: read`) — sets up Python 3.11 + uv through the local `uv_setup` action, runs `uv build`, uploads `dist/` as an artifact, then runs an inline Python "Check Version" step. It reads name and version from `pyproject.toml` and requests `https://pypi.org/pypi/<name>/<version>/json`. A 200 means the version already exists, so `should-publish=false`; a 404 means publish; any other HTTP error fails the job rather than guessing. This is what makes edits to `pyproject.toml` that do not bump the version (such as dependency changes) harmless no-ops. Outputs: `pkg-name`, `version`, `should-publish`.
2. **publish** — runs only if `should-publish == 'true'`; has just `id-token: write`; downloads the artifact and uses `pypa/gh-action-pypi-publish@release/v1` with PyPI **trusted publishing** (OIDC, no stored token; must be configured on PyPI). Attestations are disabled as a workaround.
3. **mark-release** — `contents: write`; creates a GitHub release via `ncipollo/release-action` with the dist files attached, auto-generated notes, tag `<pkg-name>==<version>` (for example `openevals==0.2.5`), `commit: main`, and `makeLatest: true`.

The workflow env sets `UV_FROZEN=true` and `UV_NO_SYNC=true` so builds use the lockfile exactly. The comment in the workflow explains the separation of build and publish: a compromised build dependency must not be able to reach the PyPI or repo-write credentials.

### `uv_setup` composite action

`.github/actions/uv_setup/action.yml` takes a `python-version` input (MAJOR.MINOR only) and runs `astral-sh/setup-uv@v5` with a pinned `UV_VERSION` of `0.5.25`. It is used only by the release workflow; the integration test workflow installs uv itself (pinned `0.6.2`), so the two use different uv versions.

## JS release (`release_js.yml`)

Triggered by pushes to `main` that touch `js/package.json`, or manual dispatch (with `dangerous-non-main-release`). The single `if_release` job is limited to `main` unless that flag is set, and has `contents: write` and `id-token: write`. Steps in `js/`: Node 24.x with the npm registry URL, `yarn install --immutable`, `yarn run build`, `yarn run check-version` (package.json vs `__version__`; a mismatch fails the release), then `yarn run check-npm-version`, whose success or failure is turned into a `should_publish` output **without failing the job**. `npm publish` runs only if that output is `true`.

Consequences:
- Changing `package.json` without bumping the version (e.g. dependency edits) is a safe no-op.
- A failed npm lookup is indistinguishable from "already published" and silently skips publishing; check the step log if a release does not appear.
- Unlike Python, the JS workflow creates no GitHub release or tag.
- Bumping only `package.json` but not `src/index.ts` makes the release fail at `check-version` before publishing.

A typical JS release: run `yarn bump-version [x.y.z]` in `js/`, review that both files changed, merge to `main`, and the workflow publishes. A typical Python release: bump `version` in `python/pyproject.toml` and merge.

## Dependabot

`.github/dependabot.yml` schedules monthly updates for four ecosystems: GitHub Actions (`/`), `uv` (`/python`, `versioning-strategy: increase`), npm (`/js`), and npm (`/sandbox/e2b`). Each groups updates into a `minor-and-patch` group and a separate `major` group. Dependabot PRs skip the integration test step (see gating above). Because pyproject/package changes trigger the release workflows only on merge, dependency bumps that don't change the version do not publish.

## OpenWiki update workflow (`openwiki-update.yml`)

Runs daily at 08:00 UTC and on demand with `contents: write` and `pull-requests: write`. It checks out full history (`fetch-depth: 0`, needed so `openwiki code --update` can diff `HEAD` against the commit it last documented), sets up Node 22, and globally installs pinned `openwiki@0.9.0` plus optional `mermaid` and `jsdom` (used for higher-fidelity Mermaid validation). Third-party actions here are pinned by commit SHA.

`openwiki code --update --print` runs with `continue-on-error: true` using the Bedrock provider (`OPENWIKI_PROVIDER=bedrock`, AWS credentials from secrets, region from a repository variable, a fixed `OPENWIKI_MODEL_ID`) and `OPENWIKI_LANGSMITH_API_KEY` for the LangSmith connector pull; `LANGSMITH_API_KEY`/`LANGCHAIN_*` optionally trace the run itself. Afterwards, regardless of outcome unless cancelled:

1. the transient `openwiki/.run.json` is deleted;
2. the paths to commit are assembled: `openwiki`, `AGENTS.md`, the workflow file itself, plus `CLAUDE.md` only if it exists (because `git add` on a missing path stages nothing);
3. `peter-evans/create-pull-request` opens or updates the branch `openwiki/update` with the title `docs: update OpenWiki`; the body records the OpenWiki outcome. On failure the PR deliberately keeps only the pages completed before the failure so that merging it advances the baseline for the next run;
4. a notice annotates the PR URL, and a final step fails the job if OpenWiki's outcome was `failure`, so a partial PR is produced but the run is still marked red.

The generated documentation is separate from the README generation flow described in [README Generation](readme-generation.md).

## Operational checklist and pitfalls

- Release by changing the version, not by dispatching, in normal operation: path filters on `python/pyproject.toml` and `js/package.json` start the workflows, and registry checks make re-runs idempotent.
- Keep JS `package.json` and `src/index.ts` in sync (use `yarn bump-version`).
- Do not assume the Python and JS versions match; they are tracked separately.
- Formatting is enforced in CI: `ruff format --check` for Python (run `ruff format` in `python/`) and Prettier on `js/src` (`yarn format`).
- Integration tests need real credentials; fork PRs and Dependabot PRs will not have them.
- The "dangerous non-main release" inputs bypass the `main`-only guard; use only deliberately.
- Release workflows use Python 3.11 and Node 24, while test workflows use Python 3.13 and Node 22; the build workflow uses Node 22.
