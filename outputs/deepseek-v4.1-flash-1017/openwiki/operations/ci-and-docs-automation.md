---
type: Operations Guide
title: "CI and Docs Automation: Integration Matrix, Change Gating, and the Generated Wiki"
description: "How the repository's GitHub automation decides whether a PR ran tests: per-language changed-file regexes, the release-label and workflow_dispatch overrides, the dependabot actor exclusion, the provider secret contract with the LangSmith gateway key fallback, the timeout layering, and the scheduled OpenWiki plus README generation pipeline."
tags: ["ci", "github-actions", "workflow", "openwiki", "documentation", "dependabot", "operations"]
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
  - id: openwiki-source-6d4b4e707b8d60b6ccfa3425
    resource: repo://.github/workflows/openwiki-update.yml
  - id: openwiki-source-4d1d392666be6dfdd7a91a2e
    resource: repo://.github/workflows/release.yml
  - id: openwiki-source-8037e2358a2c4f9b2c722a11
    resource: repo://AGENTS.md
  - id: openwiki-source-e3bc66e65fbfbbea4eb3b049
    resource: repo://js/package.json
  - id: openwiki-source-800d5dde6ae372323c1d8246
    resource: repo://js/README.md
  - id: openwiki-source-e801e35f41e3b0042bc3d1e2
    resource: repo://js/src/code/e2b/tests/execution.test.ts
  - id: openwiki-source-53ab77c903b51559b444a7a4
    resource: repo://js/vitest.config.ts
  - id: openwiki-source-52aed60196e66a1b3add3cec
    resource: repo://python/.python-version
  - id: openwiki-source-e8ccc4222c6775a30580b26e
    resource: repo://python/pyproject.toml
  - id: openwiki-source-18f88568abbfc5332724cfc8
    resource: repo://python/README.md
  - id: openwiki-source-1cede1cb8dd252664a16b15c
    resource: repo://python/tests/code/e2b/test_execution.py
  - id: openwiki-source-4813c6f9beb57ce16752efa8
    resource: repo://python/tests/conftest.py
  - id: openwiki-source-f8c736539f71844140201c8e
    resource: repo://python/tests/simulators/test_multiturn.py
  - id: openwiki-source-23775c3de52f3ab95a13cb8b
    resource: repo://README.md
  - id: openwiki-source-49bdb8c13010f7cbe1786d27
    resource: repo://scripts/generate_language_readmes.py
generated: { by: "openwiki/0.9.0", at: "2026-11-22T06:35:55.214Z" }
---

# CI and Docs Automation: Integration Matrix, Change Gating, and the Generated Wiki

Three workflows and one composite action sit around the two packages. None of them build features; they exist to answer three operational questions: *did this change break a package*, *can it be released* (covered in [Build, Versioning, and Release Operations](build-and-release.md)), and *is the documentation current*. This page covers the first and third, plus the two generators — `scripts/generate_language_readmes.py` and the OpenWiki CLI — whose output is committed to the repository.

The important thing to internalize before reading any job: **a green PR check does not mean the test suite ran.** Most of the gating lives on individual *steps*, not on jobs, so the common outcome for a small PR is a job that installs dependencies, checks formatting, skips the suite, and reports success.

## What runs where

| Artifact | Trigger | Job(s) | Responsibility |
| --- | --- | --- | --- |
| [`build.yml`](../../.github/workflows/build.yml) ("Build Success") | push to `main`, PRs to `main`, `workflow_dispatch` | `changed_files`, `js_build_test` | `yarn install --immutable` + `yarn build` for the TypeScript package. No Python counterpart. |
| [`integration_tests.yml`](../../.github/workflows/integration_tests.yml) | push to `main`, PRs to `main`, `workflow_dispatch` | `changed_files`, `python_integration_test`, `js_integration_test` | Formatting check plus the live-provider test suite per language. |
| [`openwiki-update.yml`](../../.github/workflows/openwiki-update.yml) | daily `cron: "0 8 * * *"`, `workflow_dispatch` | `update` | Regenerates the wiki and the `AGENTS.md` OpenWiki block, opens a PR. |
| [`.github/actions/uv_setup`](../../.github/actions/uv_setup/action.yml) | composite action | — | Installs a pinned uv and a requested Python version; consumed by `release.yml` only. |
| [`dependabot.yml`](../../.github/dependabot.yml) | monthly schedule | — | Grouped update PRs for four ecosystems. |

The test suite itself — fakes versus live providers, harness monkeypatches, the 90-second provider request timeouts — is documented in [Test Strategy](../testing/test-strategy.md). The provider credentials below are analyzed from the model-access angle in [Model Providers](../integrations/model-providers.md).

## Change gating: what actually decides whether a suite runs

Both CI workflows start with a `changed_files` job that checks out with `fetch-depth: 0` — a shallow clone has no `origin/main` to diff against — and compares the whole branch against the base branch:

```bash
git diff --name-only origin/main HEAD
```

Because this is a branch-level diff rather than a per-commit one, *every* file the branch touches counts, including files committed before the latest push. The two workflows then use **different** regular expressions, and the differences matter:

| Workflow | Input | Regex |
| --- | --- | --- |
| `integration_tests.yml` | `python_changed` | `^python/(.*\.py\|pyproject\.toml\|uv\.lock)$` |
| `integration_tests.yml` | `js_changed` | `^js/(.*\.(js\|ts\|jsx\|tsx)\|package\.json\|yarn\.lock)$` |
| `build.yml` | `js_changed` | `^js/.*\.(js\|ts\|jsx\|tsx\|json)$` |

Consequences worth knowing: a change to `python/.python-version` does not trigger the Python suite (it is neither `.py` nor `pyproject.toml` nor `uv.lock`), and a change to `js/tsconfig.json` or `js/vitest.config.ts` triggers the *build* job but not the *integration* suite. Documentation-only changes trigger neither. If a config file outside these patterns can break a suite, that is a gating bug to fix in the workflow, not in the wiki.

<!-- openwiki: mermaid parse failed and this diagram was converted to a text fence so it does not break rendering. Fix the diagram source and restore the mermaid fence. Parser error: Heuristic: an unescaped angle bracket inside a label breaks rendering; rephrase the label. -->
```text
flowchart TD
    A["changed_files job: git diff --name-only origin/main HEAD"] --> B["python_changed / js_changed outputs"]
    B --> C{"github.actor == dependabot[bot]?"}
    C -->|yes| S["test step skipped<br/>job still installs and format-checks"]
    C -->|no| D{"event is push or workflow_dispatch?"}
    D -->|yes| R["run the language suite"]
    D -->|no| E{"pull_request and<br/>release label present<br/>or that language changed?"}
    E -->|yes| R
    E -->|no| S
```

The gating condition on both test steps: the actor must not be `dependabot[bot]`, **and** the event must be a `push`, a `pull_request` carrying an `release` label *or* the matching changed-file output, or a `workflow_dispatch`. Three practical readings of that expression:

- **A `release` label overrides change detection.** Labeling any PR `release` forces both suites to run on the next push, which is the escape hatch when the path regexes cannot see the risk (for example, a dependency bump in a file the regex ignores).
- **Dependabot PRs never run the suites**, regardless of labels or changed paths. Their safety net is the build job, the format checks, and review — not the integration tests.
- **`workflow_dispatch` bypasses detection entirely**, so a manual run always exercises both languages. This is the correct way to get evidence for a change the regexes miss.

The exclusion is applied at *step* level, so the enclosing job still runs for dependabot PRs and label-less PRs: it checks out, installs uv or Yarn, runs the formatter check, and then reports success with a skipped test step. Read the step list, not the job color, when asking "did this PR run tests?"

### Build Success has no actor exclusion and no Python job

[`build.yml`](../../.github/workflows/build.yml#L37-L59) gates the whole `js_build_test` job with a single `if:` that omits the dependabot exclusion: push, `workflow_dispatch`, or a PR whose JS diff matches the (broader, `json`-inclusive) regex. So a dependabot npm bump does get build-verified — which is why the Dependabot PRs in this repository are not flying blind. There is deliberately no Python build job: `uv build` runs only inside the release workflow, so a `pyproject.toml` change is proven buildable only when the release pipeline runs.

Note also the asymmetry in install strictness. `build.yml` and `release_js.yml` use `yarn install --immutable`, which fails if `yarn.lock` would change; the JS integration job uses plain `yarn install`. Lockfile drift is therefore caught by the build job, not by the test job.

### CI checks formatting, not lint or types

The only quality gates wired into CI are `uv run ruff format --check .` and `yarn format:check` ([`integration_tests.yml`](../../.github/workflows/integration_tests.yml#L83-L86), [`integration_tests.yml`](../../.github/workflows/integration_tests.yml#L146-L147)). Both run unconditionally, before and independent of the gated test step — so they *do* run on dependabot PRs.

`yarn lint` (`eslint` + `dpdm` circular-dependency check) and the Python `mypy`/`pyright` dev dependencies exist as local tooling only; no workflow invokes them ([`js/package.json`](../../js/package.json#L17-L18)). A PR can therefore be fully green while introducing a type error or an import cycle. Run those locally — the sequence is in [Build, Versioning, and Release Operations](build-and-release.md#local-validation-sequence).

## Python interpreter setup: why `UV_PYTHON` exists

The Python job's matrix is a single entry, `python-version: ["3.13"]`, and the job sets `UV_PYTHON: ${{ matrix.python-version }}` at job scope ([`integration_tests.yml`](../../.github/workflows/integration_tests.yml#L48-L56)).

The reason is a real precedence trap, documented in an inline comment: [`python/.python-version`](../../python/.python-version) pins **3.11** for local development, and `uv` prefers that file over the interpreter that `actions/setup-python` just installed. Without the override, the job would install 3.13, then silently sync and run under 3.11 — making `requires-python = ">=3.10"` and the `python_version >= '3.11'` dependency markers in [`python/pyproject.toml`](../../python/pyproject.toml#L1-L12) untested on the newest supported interpreter. `UV_PYTHON` makes every `uv` command — `uv venv`, `uv sync`, `uv run` — use the matrix version, so bumping the matrix is a one-line change with no risk of the pin file quietly winning.

Dependency installation deliberately splits the two groups:

```bash
uv venv
source .venv/bin/activate
uv sync
uv sync --group dev
```

The second command is what pulls in the live-provider SDKs (`langchain-anthropic`, `langchain-google-genai`, `openai`, `pytest-timeout`, …) from the `dev` dependency group. Without it the suite could not import the providers it tests against.

### The reusable uv action, and its version skew

[`.github/actions/uv_setup/action.yml`](../../.github/actions/uv_setup/action.yml) is a composite action with a single required input, `python-version`, and one job: call `astral-sh/setup-uv` with a pinned uv and the requested interpreter. It carries `UV_VERSION: "0.5.25"` in the action's own `env`, so every consumer gets the same uv.

It is used by the three `release.yml` jobs (`build`, `publish`, `mark-release`), each passing the workflow-level `PYTHON_VERSION: "3.11"` ([`.github/workflows/release.yml`](../../.github/workflows/release.yml#L29-L31), [`release.yml`](../../.github/workflows/release.yml#L56-L60)). The integration-test job does **not** use it: it installs `astral-sh/setup-uv@v7` directly with `version: "0.6.2"` and a separate `actions/setup-python` step. So the repository intentionally runs two uv pins — 0.5.25 for release, 0.6.2 for tests — and the action's input description restricts `python-version` to `MAJOR.MINOR`. If you need a new uv feature in CI, decide which of the two pins you are moving; changing the action alone will not affect the test job.

The action's `# TODO` header notes that dependency caching is not implemented, so CI pays a cold `uv sync` on every run.

## The secret and environment contract for integration tests

Both language jobs receive the same eight variables, declared identically ([`integration_tests.yml`](../../.github/workflows/integration_tests.yml#L98-L111), [`integration_tests.yml`](../../.github/workflows/integration_tests.yml#L158-L170)):

| Variable | Value | Role |
| --- | --- | --- |
| `LANGSMITH_TRACING` | `"true"` | Traces every run. |
| `LANGSMITH_ENDPOINT` | `secrets.LANGSMITH_ENDPOINT` | Target LangSmith deployment. |
| `LANGSMITH_API_KEY` | `secrets.LANGSMITH_API_KEY` | LangSmith auth; upload target for results. |
| `OPENAI_API_KEY` | `secrets.OPENAI_API_KEY` | OpenAI traffic, and the gateway fallback key. |
| `OPENAI_BASE_URL` | `secrets.OPENAI_BASE_URL` | Redirects OpenAI traffic, including at the gateway. |
| `GOOGLE_API_KEY` | `secrets.GOOGLE_API_KEY` | Gemini traffic for the voice and multimodal prompts. |
| `LANGSMITH_GATEWAY` | `secrets.LANGSMITH_GATEWAY` | When set, LangChain integrations route provider traffic through the LangSmith gateway. |
| `LANGSMITH_GATEWAY_API_KEY` | `secrets.LANGSMITH_GATEWAY_API_KEY \|\| secrets.OPENAI_API_KEY` | Gateway auth. |

The last row is the one that needs a comment when you touch it. The `||` is GitHub's fallback operator: when no dedicated gateway secret exists, CI authenticates to the gateway with `OPENAI_API_KEY`. The inline comment explains both halves of the reasoning — `LANGSMITH_API_KEY` is *not* valid for the gateway, and `OPENAI_API_KEY` is already the key CI uses against the gateway via `OPENAI_BASE_URL`. Editing this line to a "more correct-looking" chain such as `LANGSMITH_GATEWAY_API_KEY || LANGSMITH_API_KEY` would break gateway auth.

Two gaps are visible only by reading the suites alongside the workflow:

- **No Anthropic credential is injected.** `langchain-anthropic` is installed and some tests reference `anthropic:` model strings, but no `ANTHROPIC_API_KEY` secret reaches the job. A green run says nothing about Anthropic-backed paths.
- **No `E2B_API_KEY` is injected**, so every sandboxed code-evaluation test skips itself: Python via `@pytest.mark.skipif(os.environ.get("E2B_API_KEY") is None, ...)` ([`python/tests/code/e2b/test_execution.py`](../../python/tests/code/e2b/test_execution.py#L14-L18)), TypeScript by returning early when `process.env.E2B_API_KEY` is unset. Same reasoning for tests gated on `CHAT_LANGCHAIN_API_KEY` / `CHAT_LANGCHAIN_ENDPOINT`.

So "integration tests passed" means "the OpenAI- and Gemini-backed paths that need no sandbox passed". Sandboxes are covered in [E2B Sandboxes](../integrations/e2b-sandboxes.md) when you have a key.

## Timeout layering

Hangs are the dominant failure mode of a live-provider suite, so timeouts are stacked deliberately: each layer catches a different class of stall, and only the outermost one is about GitHub's billing of runner minutes.

| Layer | Where | Value | Catches |
| --- | --- | --- | --- |
| Job limit (Python) | [`integration_tests.yml`](../../.github/workflows/integration_tests.yml#L45-L50) | `timeout-minutes: 20` | Hangs entirely *outside* a test, such as LangSmith uploading results at interpreter exit. Normal runtime ≈ 6 min. |
| Job limit (JS) | [`integration_tests.yml`](../../.github/workflows/integration_tests.yml#L123-L127) | `timeout-minutes: 15` | The same, for the JS job. Normal runtime ≈ 2 min. |
| Per-test (Python) | [`python/pyproject.toml`](../../python/pyproject.toml#L55-L65) | `timeout = 300`, `timeout_method = "signal"` | A single hung test. `signal` fails only that test, dumps every thread's stack, and keeps the run going. |
| Provider request (Python) | [`python/tests/conftest.py`](../../python/tests/conftest.py#L35-L70) | 90 s read, 10 s connect | A single stalled SDK call, raising `APITimeoutError` naming the request. |
| Per-test (JS) | [`js/vitest.config.ts`](../../js/vitest.config.ts#L1-L8) | `testTimeout: 120000` | A single hung Vitest test. |

The layering rationale is arithmetic: with the SDKs' default two retries, the worst-case provider call is ~3 × 90 s, still under the 300 s pytest limit — so a stalled request surfaces as a *named* timeout error rather than as a silently killed job. The signals telling you which layer fired are the `-v` flag (test IDs print as they start, so the timeout banner is preceded by the test name) and `--durations=20` (the slowest tests, so you catch one creeping toward a limit before it trips). Nobody should remove the job-level limits as redundant: pytest-timeout cannot see interpreter-exit hangs, and Vitest's `testTimeout` cannot see a hang in setup or teardown.

## README generation: a derived artifact contract

[`scripts/generate_language_readmes.py`](../../scripts/generate_language_readmes.py) derives the two package READMEs from the root one. The contract is entirely structural:

1. The root [`README.md`](../../README.md) wraps each language-specific fragment in `<details><summary>Python</summary>` … `</details>` or `<details><summary>TypeScript</summary>` … `</details>` (49 blocks per language today).
2. `strip_language_details(content, target_language)` deletes every `<details>` block whose summary is the *other* language, then unwraps the blocks matching the target language, keeping their inner content, then collapses runs of three or more newlines to two ([`generate_language_readmes.py`](../../scripts/generate_language_readmes.py#L4-L31)).
3. `main()` reads `README.md`, writes `./python/README.md` with `Python` as the target and `./js/README.md` with `TypeScript` ([`generate_language_readmes.py`](../../scripts/generate_language_readmes.py#L34-L51)).

Operational consequences:

- **`/python/README.md` and `/js/README.md` are derived artifacts and must never be hand-edited.** Change the root README and regenerate; a hand edit to a derived file is silently destroyed by the next run.
- **The script takes no arguments and uses relative paths.** It must be run from the repository root: `python scripts/generate_language_readmes.py`.
- **Nothing in CI runs it.** No workflow invokes the script, so there is no check that the derived READMEs match the root README — regenerating them is a manual step in the review checklist, not a gate.
- **Matching is literal on the summary text.** Only `<summary>Python</summary>` / `<summary>TypeScript</summary>` are split. The `<details>` table-of-contents blocks, whose summaries are `<a href="#…">…</a>`, are left in both outputs — which is why both derived READMEs still contain their TOC `<details>` blocks.
- **The derived files are packaging inputs.** [`python/pyproject.toml`](../../python/pyproject.toml#L6) declares `readme = "README.md"`, so a stale `python/README.md` ships as a stale PyPI long description. The npm side publishes the same file as documentation.

## The scheduled OpenWiki update workflow

[`openwiki-update.yml`](../../.github/workflows/openwiki-update.yml) is the only workflow in the repository with `contents: write` and `pull-requests: write` ([`openwiki-update.yml`](../../.github/workflows/openwiki-update.yml#L9-L11)). It runs daily at 08:00 UTC and on demand, and its whole job is to produce a reviewable PR rather than to push to `main`.

<!-- openwiki: mermaid parse failed and this diagram was converted to a text fence so it does not break rendering. Fix the diagram source and restore the mermaid fence. Parser error: Heuristic: an unescaped angle bracket inside a label breaks rendering; rephrase the label. -->
```text
flowchart TD
    A["cron 0 8 * * * or workflow_dispatch"] --> B["checkout with fetch-depth 0"]
    B --> C["setup-node 22"]
    C --> D["npm install -g openwiki@0.9.0<br/>mermaid@11.16.0 jsdom@29.1.1"]
    D --> E["openwiki code --update --print<br/>continue-on-error, outcome recorded"]
    E --> F["rm -f openwiki/.run.json"]
    F --> G["build add-paths list<br/>CLAUDE.md only if present"]
    G --> H["create-pull-request<br/>branch openwiki/update"]
    H --> I["notice annotation with PR URL"]
    I --> J{"openwiki outcome<br/>== failure?"}
    J -->|yes| K["exit 1 so the run is red"]
    J -->|no| L["done"]
```

Each piece of that pipeline is load-bearing:

- **Full-history checkout.** `fetch-depth: 0` is required, not defensive. `openwiki code --update` diffs `HEAD` against the commit it last documented, and a shallow clone hides that commit — the update then runs against an empty change summary and rewrites pages without knowing what changed.
- **Pinned CLI and pinned model.** The CLI is installed as `openwiki@0.9.0`, so prose and page layout only change through a deliberate bump. `mermaid@11.16.0` and `jsdom@29.1.1` are optional companions that enable high-fidelity Mermaid validation; without them the run still works but diagram syntax is checked less strictly. Removing them is an explicit trade the workflow comment invites ("Remove if your wiki has none"). The generation model is pinned per-run as `OPENWIKI_MODEL_ID: "preview/DeepSeek-V4.1-Flash-1017"` against `OPENWIKI_PROVIDER: openai-compatible` with `OPENAI_COMPATIBLE_BASE_URL` read from a repository *variable* (not a secret) and `OPENAI_COMPATIBLE_API_KEY` from a secret.
- **A second credential for the connector.** `OPENWIKI_LANGSMITH_API_KEY` authenticates the LangSmith connector's code-mode pull; the comment records the scaling rule (add `OPENWIKI_LANGSMITH_API_KEY_2`, `_3`, … for extra workspaces). Separately, `LANGSMITH_API_KEY`, `LANGCHAIN_PROJECT: openwiki`, and `LANGCHAIN_TRACING_V2: "true"` optionally trace the workflow's own run.
- **Run state is removed before committing.** `rm -f -- openwiki/.run.json` deletes the transient per-run scratch file so it never lands in the PR. The other bookkeeping — [`openwiki/.page-manifest.json`](../../openwiki/.page-manifest.json) and `openwiki/.last-update.json` — is *not* removed: that state is what makes the next incremental update able to diff. Treat only `.run.json` as ephemeral.
- **A partial run still produces a PR.** OpenWiki runs with `continue-on-error: true`, and the PR body interpolates `steps.openwiki.outcome`. When the outcome is `failure`, the PR intentionally preserves only the pages completed before the failure, and merging it makes that progress the new baseline. A separate final step re-raises the failure (`exit 1`) so the *workflow run* is red while the PR still exists — this split, red run plus reviewable PR, is the design, not an accident. All the post-run steps carry `if: ${{ !cancelled() }}` so they execute after a failed step; the PR body documents this.

### The `add-paths` list

The PR stages exactly these paths, computed by shelling into `GITHUB_OUTPUT`:

```bash
paths=openwiki,AGENTS.md,.github/workflows/openwiki-update.yml
if [ -e CLAUDE.md ]; then paths="$paths,CLAUDE.md"; fi
```

Reading the list explains the workflow's self-referential nature:

- `openwiki` — the whole generated wiki directory, including the manifest and last-update bookkeeping.
- `AGENTS.md` — because the workflow rewrites the OpenWiki block inside it (see below).
- `.github/workflows/openwiki-update.yml` — the workflow is listed among its own outputs because OpenWiki regenerates the guidance comments in it. Editing that file's prose by hand is therefore futile: the next scheduled run reverts it.
- `CLAUDE.md` — conditional, because `git add` fails on a missing path and a failed add stages nothing at all. This repository currently has no `CLAUDE.md`, so the list is the three entries above.

The PR is always on the fixed branch `openwiki/update` with the fixed title `docs: update OpenWiki`, so successive runs update the same open PR instead of stacking new ones.

### Supply-chain note

This workflow is the only one that pins its third-party actions to full commit SHAs (`actions/checkout@34e1148… # v4`, `actions/setup-node@49933ea… # v4`, `peter-evans/create-pull-request@22a9089… # v7`). The CI and release workflows use floating major tags (`actions/checkout@v7`). That asymmetry is defensible — this is the job holding write tokens — and it is also why Dependabot's `github-actions` group will propose changes here that need a human to re-resolve the SHA.

### The OpenWiki block in `AGENTS.md` is generated

[`AGENTS.md`](../../AGENTS.md) is a generated file wrapped in `<!-- OPENWIKI:START -->` / `<!-- OPENWIKI:END -->` markers. Its content is agent guidance: don't preload or enumerate the wiki at task start, use retrieval just-in-time, fall back to `openwiki/quickstart.md` when retrieval tools are unavailable, and treat source and tests as authoritative over any brief.

The block ends with the maintenance rule that governs this page and every other one:

> Do not hand-edit generated OpenWiki pages unless explicitly asked; prefer updating source code/docs and letting OpenWiki regenerate.

That rule is mechanically enforced by the `add-paths` list: hand edits to `openwiki/**` or to `AGENTS.md` survive only until the next 08:00 UTC run. **A documentation change belongs in source, in the root `README.md`, or in the workflow configuration — never in a generated page.** This is also why `openwiki-update.yml` is in its own `add-paths`.

## Dependabot as the fourth automation surface

[`dependabot.yml`](../../.github/dependabot.yml) opens **monthly** updates for four ecosystems, each split into `minor-and-patch` and `major` groups so a week's churn arrives as at most two PRs per ecosystem:

| Ecosystem | Directory | Notes |
| --- | --- | --- |
| `github-actions` | `/` | Covers all workflow action pins, including the SHA-pinned ones above. |
| `uv` | `/python` | `versioning-strategy: increase`, so constraints (including the `[tool.uv] constraint-dependencies` pins) may be raised. |
| `npm` | `/js` | TypeScript package dependencies and dev tooling. |
| `npm` | `/sandbox/e2b` | The E2B sandbox CLI wrapper, unrelated to either published package. |

The interaction with the gating logic above is the operational point: Dependabot PRs are excluded from the integration suites by actor, so a uv or npm bump is validated only by the JS build job (JS side), the format checks, and review. When a bump touches something the suites actually exercise — a provider SDK, `langsmith`, `pytest-timeout` — add the `release` label to force the suites to run.

## Related reading

- [Build, Versioning, and Release Operations](build-and-release.md) — the release workflows, the local validation sequence, and the version invariant.
- [Test Strategy](../testing/test-strategy.md) — what the suites assert, the two `conftest.py` monkeypatches, and the fake-versus-live-provider choice.
- [Model Providers](../integrations/model-providers.md) — the provider credential matrix from the code's point of view.
- [Repository Architecture Overview](../architecture/overview.md) — where these workflows sit in the repository map.
- [Quickstart](../quickstart.md) — for the human path through the project rather than the automated one.
