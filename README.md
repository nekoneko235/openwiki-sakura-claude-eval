# openwiki-sakura-claude-eval

Evaluation harness and benchmark outputs for [OpenWiki](https://docs.langchain.com/oss/openwiki/overview) generated with Sakura AI Engine and Claude Sonnet 5.5, evaluated using Claude Code inside isolated Docker containers. Target repository: [`langchain-ai/openevals`](https://github.com/langchain-ai/openevals) (commit `561ba69faf70036b6ba37f967d26387c780a11e0`).

## Structure

- `scripts/run_openwiki.py`: Generates OpenWiki in an isolated copy of the target repository.
- `eval/`, `docker/claude-eval/`: 18-question benchmark (`eval/questions.json`), Docker image definition, and two-stage judge runner (`eval/run_claude_eval.py`).
- `outputs/`: Generated wikis (`claude-sonnet-5-5`, `deepseek-v4.1-flash-1017`, `glm-5.3-flash`, `gpt-oss-120b`) and Claude Code evaluation results (`outputs/eval-claude/`). Each condition was run three times: the first run is directly under `outputs/eval-claude/`, and the second and third runs are under `run-2/` and `run-3/`.
- `tests/`: Unit tests for the harness and generation runner.

## Tests

Requires Python 3.12+.

```bash
uv sync --locked
uv run pytest -v
uv run python eval/validate_questions.py --schema-only
```

## Usage

Copy `.env.example` to `.env`, set credentials, and place the pinned target repository at `repos/openevals`.

```bash
# Run isolated Claude Code eval (GLM-5.3-Flash + OpenWiki MCP + explicit prompt)
uv run python eval/run_claude_eval.py \
  --condition wiki_plus_source \
  --model-slug glm-5.3-flash \
  --openwiki-mcp \
  --explicit-wiki-prompt

# Generate OpenWiki
uv run python scripts/run_openwiki.py --model glm-5.3-flash
```
