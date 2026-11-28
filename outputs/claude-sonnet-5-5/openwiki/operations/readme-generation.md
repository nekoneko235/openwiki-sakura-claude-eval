---
type: operations procedure
title: README Generation and Docs Maintenance
description: How the single root README.md is turned into python/README.md and js/README.md by scripts/generate_language_readmes.py, and how to edit the docs without breaking the generated copies.
tags: [documentation, readme, scripts, maintenance, operations]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-22T07:28:42.307Z
sources:
  - id: openwiki-source-7a80b79a6fb3618cbfab08a2
    resource: repo://.github/workflows/build.yml
  - id: openwiki-source-800d5dde6ae372323c1d8246
    resource: repo://js/README.md
  - id: openwiki-source-e8ccc4222c6775a30580b26e
    resource: repo://python/pyproject.toml
  - id: openwiki-source-18f88568abbfc5332724cfc8
    resource: repo://python/README.md
  - id: openwiki-source-23775c3de52f3ab95a13cb8b
    resource: repo://README.md
  - id: openwiki-source-49bdb8c13010f7cbe1786d27
    resource: repo://scripts/generate_language_readmes.py
generated: { by: "openwiki/0.9.0", at: "2026-11-22T07:28:42.307Z" }
---

# README Generation and Docs Maintenance

OpenEvals ships one hand-written README that documents both the Python and TypeScript packages. The language-specific READMEs are **derived artifacts**. A small script produces them by filtering `<details>` blocks. For where these files sit in the repo, see [Repository Layout](../architecture/repository-layout.md).

> **Warning: do not hand-edit `python/README.md` or `js/README.md`.** Any change you make there is overwritten the next time `scripts/generate_language_readmes.py` runs. Make the change in the root `README.md`, then regenerate.

## Roles of the files

| File | Role |
| --- | --- |
| `README.md` (root) | The only file humans edit. It contains shared prose plus paired language-specific blocks. |
| `scripts/generate_language_readmes.py` | Reads the root README and writes both outputs. |
| `python/README.md` | Generated. `python/pyproject.toml` sets `readme = "README.md"`, so this is the Python package's long description. |
| `js/README.md` | Generated. It is the README that sits beside the JS package. |

## How the generator works

The entrypoint is `main()` in `scripts/generate_language_readmes.py`. It uses paths relative to the current directory (`README.md`, `./python/README.md`, `./js/README.md`), so **run it from the repository root**:

```bash
python scripts/generate_language_readmes.py
```

It uses only the standard library (`re`). It reads the root README once and calls `strip_language_details(content, target_language)` twice, with `"Python"` and `"TypeScript"`. Each call does three steps:

1. **Remove the opposite language.** A regex matches `<details ...>`, optional whitespace, then `<summary>{Opposite}</summary>`, then everything up to the first `</details>`. It is applied with `re.DOTALL`, and every match is deleted outright.
2. **Unwrap the target language.** The same shape of match for the target language is replaced by its inner content, stripped of surrounding whitespace. The `<details>` and `<summary>` wrapper disappears and the code or prose stays inline.
3. **Collapse blank lines.** Any run of three or more newlines becomes exactly two, which tidies the gaps left by removed blocks.

<!-- openwiki: mermaid parse failed and this diagram was converted to a text fence so it does not break rendering. Fix the diagram source and restore the mermaid fence. Parser error: Heuristic: an unescaped angle bracket inside a label breaks rendering; rephrase the label. -->
```text
flowchart LR
    R[README.md<br/>shared prose + details blocks] --> S[strip_language_details]
    S -->|target = Python<br/>drop TypeScript blocks, unwrap Python| P[python/README.md]
    S -->|target = TypeScript<br/>drop Python blocks, unwrap TypeScript| J[js/README.md]
```

Anything outside a matching language block is copied to both outputs unchanged. The language is chosen only by the exact `<summary>` text, so the filter is not aware of the Markdown structure around it.

## Authoring rules for the root README

Following these rules keeps the generator's output correct:

- **Wrap each language-specific snippet in its own block** with the summary on its own line, exactly as the existing sections do:

  ```html
  <details>
  <summary>Python</summary>

  ...python-only content...
  </details>

  <details>
  <summary>TypeScript</summary>

  ...TypeScript-only content...
  </details>
  ```

- **Use the exact summary text** `Python` or `TypeScript`. The match is case-sensitive and requires `<summary>` to immediately follow `<details>` (attributes on `<details>` are allowed, whitespace between the tags is allowed). A variant like `<summary>Python </summary>` or `<summary>JavaScript</summary>` is not recognised. Such a block is not stripped and appears in **both** generated READMEs as a collapsed section.
- **Do not nest `<details>` inside a language block.** The regex is non-greedy and ends at the first `</details>`, so a nested block would cut the language section short and leave a stray closing tag.
- **Pair content for both languages** whenever the guidance applies to both. A section with only a Python block produces a TypeScript README with a gap, and the reverse. Look at how existing evaluator sections give a Python block followed by a TypeScript block.
- **Shared prose is shared.** Text outside language blocks (for example the introduction, parameter explanations, and anchor links) appears in both packages, so avoid wording that is correct for only one language.
- **Other `<details>` are untouched.** The Table of Contents uses collapsible `<details><summary><a href=...>` entries. Their summaries are not `Python` or `TypeScript`, so they pass through to both generated files. The generated READMEs also contain these TOC `<details>` entries.
- **Use anchors that exist in both outputs.** Intra-document links such as `#llm-as-judge` resolve in all three files only if the target heading is not inside a language block that is dropped for one language.

## Maintenance workflow

1. Edit the root `README.md` only.
2. From the repo root run `python scripts/generate_language_readmes.py`.
3. Review the diffs of `python/README.md` and `js/README.md`. Check that the Python file has no TypeScript-only snippets and the JS file has no Python-only snippets, and that no stray `<details>`/`</details>` remains around the sections you touched.
4. Commit the root README and both regenerated files together.

When you add or document an evaluator (see [Adding an Evaluator](../workflows/adding-an-evaluator.md)), update the root README with the new section, with paired Python and TypeScript blocks, and then regenerate.

## Things to know and failure modes

- **No automation was found.** Nothing under `.github/` references the README or the script, and neither package manifest invokes it. Regeneration is a manual step, so the generated files can silently drift from the root README if someone forgets to run it.
- **No validation.** The script does not check that blocks are balanced or that both languages are covered. It overwrites the outputs unconditionally, and a malformed block produces malformed output with no error. The files are opened with the default encoding, which matters because the README contains emoji.
- **Formatting differences in committed copies.** The committed `python/README.md` shows some code reformatted compared to the root README. For example, the quickstart `outputs` string is wrapped in parentheses in the Python file but is one long line in the root. A raw run of the script copies the root text verbatim, so a regeneration may produce a formatting-only diff relative to a file that was later formatted. Treat the root README as the authority on content.
- **Different lengths are expected.** The root README is much longer than either output, since each output drops one language's blocks.
- **Published metadata.** Because `python/pyproject.toml` points at `python/README.md`, a stale or wrongly generated file ends up as the PyPI project description at the next release.
