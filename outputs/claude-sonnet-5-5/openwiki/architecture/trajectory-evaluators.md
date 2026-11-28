---
type: architecture
title: Trajectory Evaluators
description: How openevals scores agent trajectories, either deterministically (strict, unordered, subset or superset matching with configurable tool-argument matching and per-tool overrides) or with a trajectory LLM-as-judge that uses reference or no-reference prompts.
tags: [trajectory, evaluators, tool-calls, matching, llm-as-judge, python, javascript]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-22T07:28:42.307Z
sources:
  - id: openwiki-source-5bf8ff938ae4b41a8a529f85
    resource: repo://js/src/trajectory/llm.ts
  - id: openwiki-source-a3b8bdfa7ce3e20b04208059
    resource: repo://js/src/trajectory/match.ts
  - id: openwiki-source-6d7326aacd8855c64650c9ac
    resource: repo://js/src/trajectory/strict.ts
  - id: openwiki-source-0025e40d75582bf5898dddc6
    resource: repo://js/src/trajectory/tests/matcher_arg_order.test.ts
  - id: openwiki-source-aed9989c70948190126c655f
    resource: repo://js/src/trajectory/utils.ts
  - id: openwiki-source-b8c57a4e940f616d1807c790
    resource: repo://python/openevals/prompts/trajectory/accuracy.py
  - id: openwiki-source-cc7fb9f584aca139cb62c72c
    resource: repo://python/openevals/trajectory/llm.py
  - id: openwiki-source-3dd325e0771cfa9e28a8b1fb
    resource: repo://python/openevals/trajectory/match.py
  - id: openwiki-source-42cc7be823ed8c266de68673
    resource: repo://python/openevals/trajectory/strict.py
  - id: openwiki-source-f21e799eb11130b9f6698ce1
    resource: repo://python/openevals/trajectory/subset.py
  - id: openwiki-source-a67b7a4f510dcae32401257d
    resource: repo://python/openevals/trajectory/superset.py
  - id: openwiki-source-0aea3f14dffedc32d8758d5b
    resource: repo://python/openevals/trajectory/unordered.py
  - id: openwiki-source-42e10415c40de9b6b08a8c4f
    resource: repo://python/openevals/trajectory/utils.py
  - id: openwiki-source-3854efe1f0cd1d960a92dedd
    resource: repo://python/openevals/types.py
  - id: openwiki-source-424ce989937a1f0807026789
    resource: repo://python/openevals/utils.py
  - id: openwiki-source-7b8eb6ea1016859c1cd9d5dc
    resource: repo://python/tests/trajectory/test_trajectory_input_mutation.py
  - id: openwiki-source-b406b10caa62d3ce357898ab
    resource: repo://python/tests/trajectory/test_trajectory_matcher_arg_order.py
generated: { by: "openwiki/0.9.0", at: "2026-11-22T07:28:42.307Z" }
---

# Trajectory Evaluators

A *trajectory* is the list of chat messages an agent produced while solving a task. These messages include assistant tool calls and tool results. openevals has two families of trajectory evaluators:

1. **Match evaluators** compare an agent's trajectory with a reference trajectory without calling a model. There are four trajectory modes (`strict`, `unordered`, `subset`, `superset`). A separate setting controls how tool arguments are compared.
2. **Trajectory LLM-as-judge** formats the trajectory and, optionally, a reference as text. It then delegates grading to the generic judge machinery described in [LLM-as-Judge](llm-as-judge.md).

Both families exist in Python (`python/openevals/trajectory/`) and JavaScript (`js/src/trajectory/`). The logic is mirrored, and the tests assert the same invariants in both. Python also has async variants of each factory. Message inputs may be OpenAI-style dicts or LangChain `BaseMessage` objects; see [Messages and Attachments](../concepts/messages-and-attachments.md). Multi-turn simulations produce trajectories that these evaluators can score (see [Multiturn Simulation](../workflows/multiturn-simulation.md)).

## Entry points

| Capability | Python | JavaScript |
|---|---|---|
| Matching | `create_trajectory_match_evaluator`, `create_async_trajectory_match_evaluator` | `createTrajectoryMatchEvaluator` |
| LLM judge | `create_trajectory_llm_as_judge`, `create_async_trajectory_llm_as_judge` | `createTrajectoryLLMAsJudge` |

Older standalone functions still exist (`trajectory_strict_match`, `trajectory_unordered_match`, `trajectory_subset`, `trajectory_superset`, and their `_async` forms in Python). They are deprecated. The Python versions emit a `DeprecationWarning` and point to the factories. Except for strict mode, the legacy wrappers hard-code `tool_args_match_mode="ignore"`. Strict mode maps its `tool_call_args_exact_match` flag to `"exact"` or `"ignore"`. New code should use the factories.

## Match evaluators

### Factory behavior

`create_trajectory_match_evaluator` validates its configuration eagerly, when the evaluator is created. It raises `ValueError` (Python) or `Error` (JS) for an unknown `trajectory_match_mode` or an unknown `tool_args_match_mode`. It then returns a wrapper that:

1. Normalizes both `outputs` and `reference_outputs` to OpenAI-format message lists. Accepted inputs are a message list, a single message dict, or a dict with a `messages` key. A dict with neither `role` nor `messages` raises. `None` becomes an empty list.
2. Runs the mode's scorer through the shared `_run_evaluator` helper. The helper wraps the boolean result as an evaluator result whose key and run name are `trajectory_<mode>_match`.

The result is a boolean score. Match evaluators never produce partial credit.

### The four trajectory modes

Only `strict` looks at message structure. The other three flatten every tool call in every message into one list and ignore message roles, text content and tool results.

| Mode | Passes when | Implementation |
|---|---|---|
| `strict` | Same number of messages. At each position the roles are equal, and both messages either have tool calls or both do not. Tool-call lists have equal length and every output call pairs with a distinct reference call of the same name and matching args. | `strict.py` `_scorer` |
| `unordered` | The output and reference contain the same tool calls in any order. It is the superset check in both directions. | `unordered.py` |
| `subset` | Every output tool call is found in the reference. The agent did no more than the reference allows. | `subset.py` |
| `superset` | Every reference tool call is found in the output. The agent did at least what the reference requires. | `superset.py` |

Two points about `strict` that are easy to miss:

- It compares roles and tool calls only. It does not compare message `content`.
- Within a single assistant message, tool calls are paired greedily and order-insensitively, using a `seen` array over the reference calls. Order is enforced across messages, not inside one message.

```mermaid
flowchart TD
    A["outputs and reference_outputs"] --> B["normalize to OpenAI message lists"]
    B --> C{"trajectory_match_mode"}
    C -->|strict| D["compare message by message: role, tool-call presence, call count, paired calls"]
    C -->|unordered| E["superset both directions"]
    C -->|subset| F["reference covers outputs"]
    C -->|superset| G["outputs cover reference"]
    E --> H["_is_trajectory_superset: flatten tool calls and greedily match name and args"]
    F --> H
    G --> H
    D --> I["tool args matcher per tool name"]
    H --> I
    I --> J["boolean score"]
```

*Match-mode dispatch: strict walks messages, while the other three modes share one flattened superset routine.*

### The shared superset routine

`unordered`, `subset` and `superset` are all built on `_is_trajectory_superset(outputs, reference_outputs, ...)` in `trajectory/utils.py` (`_isTrajectorySuperset` in JS). It:

1. Extracts tool calls from both sides. It normalizes the OpenAI form `{function: {name, arguments}}` to `{name, args}` by running `json.loads` on the arguments string.
2. For each call on the "reference" side, scans the other side for an **unused** call with the same name whose args satisfy the matcher. When it finds one it marks it used.
3. Returns `False` as soon as one reference call has no partner.

Matching is greedy, not a global assignment, so with a loose matcher an early call can claim a partner that a later call needed. Each partner is consumed at most once, so duplicates must be present on both sides.

`subset` calls the routine with the arguments swapped (`reference_outputs` as the first parameter). `unordered` runs it once normally and once swapped. Swapping reverses the roles of the two trajectories, so the routine takes a `swapped=True` flag.

### Tool-argument matching

`tool_args_match_mode` applies to every tool unless overridden. The default is `"exact"`.

| Mode | Matcher semantics (`matcher(output_args, reference_args)`) |
|---|---|
| `exact` | The args dicts are deeply equal. |
| `ignore` | Always matches. Only tool names matter. |
| `subset` | Every key-value pair in the output args is present in the reference args. |
| `superset` | Every key-value pair in the reference args is present in the output args. |

`tool_args_match_overrides` maps a tool name to one of three override forms. The override replaces the default for that tool only:

- A match-mode string (`"exact"`, `"ignore"`, `"subset"` or `"superset"`).
- A list of key paths. The matcher passes only if each path resolves, with dot-separated nesting such as `"a.b"`, in both args and the values are equal. Other keys are ignored. A path missing on either side fails.
- A callable that takes `(output_args, reference_args)` and returns a bool. In JS it may be async, and the scorers `await` it.

`_get_matcher_for_tool_name` resolves the matcher. Python rejects an unsupported override type with `ValueError`. Python also checks the override with `.get(name, False)`, so a falsy override such as an empty list is ignored and the default matcher applies. JS tests `name in overrides`, and an empty key list therefore matches everything. Avoid empty lists.

### Invariant: matcher argument order

Custom matchers are always called as `matcher(output_args, reference_args)`, with the agent's args first and the reference's second. This holds in all four modes, including those that swap trajectories internally. The `swapped` flag exists only so the routine can undo its own swap when it calls the matcher. Without it, a `subset` or `unordered` run would hand an asymmetric matcher, such as the `subset` or `superset` tool-args modes, its inputs reversed.

Both `test_trajectory_matcher_arg_order.py` and the JS `matcher_arg_order.test.ts` pin this behavior:

- A recording matcher must see `{"source": "output"}` first and `{"source": "reference"}` second in every mode.
- `tool_args_match_mode="subset"` must behave consistently in `unordered`, `subset` and `superset`. Output args `{flight_no}` match reference args `{flight_no, foo}` in each.

Anyone changing the swap logic or adding a mode should keep these tests green.

### Invariant: inputs are never mutated

`_convert_to_openai_message` copies dict messages (`dict(message)`) before filling defaults:

- A missing `content` becomes `""`.
- A tool message without `tool_call_id` gets `""`.
- Assistant tool calls without an `id` get `""`.
- A message `id` is carried onto the converted message.

`test_trajectory_input_mutation.py` guards that evaluators do not modify the caller's lists or messages. It checks the following:

- It deep-copies the inputs and verifies equality after normalization. It does this for a single message, a list, and a `{"messages": [...]}` container.
- It runs every mode in both sync and async variants and checks that `outputs` and `reference_outputs` are unchanged afterwards.

The same test also confirms the defaults above appear on the *normalized* copy only. This matters because datasets and reference trajectories are commonly reused across many evaluator runs. Keep any new normalization non-destructive.

Normalization is also repeated inside the Python `strict` scorer. It is harmless because it operates on already-normalized copies.

## Trajectory LLM-as-judge

`create_trajectory_llm_as_judge` (and `createTrajectoryLLMAsJudge`) is a thin adapter over the generic judge scorer (`_create_llm_as_judge_scorer` / `_createLLMAsJudgeScorer`). Prompt rendering, model or `judge` selection, `continuous`, `choices`, `use_reasoning` and `few_shot_examples` are defined in [LLM-as-Judge](llm-as-judge.md). The adapter only supplies trajectory-specific defaults and formatting:

- **Defaults.** `feedback_key="trajectory_accuracy"`, and the run name is `llm_as_<feedback_key>_judge`. The default prompt is `TRAJECTORY_ACCURACY_PROMPT_WITH_REFERENCE`.
- **Formatting.** `_format_inputs` normalizes both trajectories, then serializes them with `_chat_completion_messages_to_string`. Each message becomes `<role>…</role>`. Tool calls become `<tool_call><name>…</name><arguments>…</arguments></tool_call>`. A message with a `tool_call_id` is wrapped in `<tool_result><id>…</id><content>…</content></tool_result>`. The prompt receives these strings as `{outputs}` and `{reference_outputs}`.
- **Optional reference.** `reference_outputs` defaults to `None`. A missing or empty reference is formatted as an empty string. Extra keyword arguments, such as `inputs`, are forwarded to the judge prompt.

### Reference and no-reference prompts

Two prompts ship under `python/openevals/prompts/trajectory/accuracy.py`. The JS port has an equivalent under `js/src/prompts/trajectory/accuracy.ts`. Both are re-exported from the `llm` module:

| Prompt | Use when | Rubric |
|---|---|---|
| `TRAJECTORY_ACCURACY_PROMPT_WITH_REFERENCE` (default) | A reference trajectory exists. | The trajectory makes logical sense, progresses clearly, is reasonably efficient, and is *semantically equivalent* to `<reference_trajectory>`. |
| `TRAJECTORY_ACCURACY_PROMPT` | No reference. | The same rubric without the equivalence criterion. The prompt tells the judge to infer the goal from the input or first message and the final output. |

Because the default needs a reference, callers who do not have one should pass `prompt=TRAJECTORY_ACCURACY_PROMPT` explicitly. Otherwise the default prompt renders an empty `<reference_trajectory>` block. The repository also ships a `TOOL_SELECTION_PROMPT` (`prompts/trajectory/tool_selection.py`, with a JS counterpart). It grades tool choice, necessity and ordering and can be passed as the `prompt`.

## Choosing between the two families

Use match evaluators when the expected tool sequence is known and cheap, deterministic regression checks are wanted. Typical setups:

- `superset` with `tool_args_match_mode="ignore"` checks that required tools were called.
- `subset` checks that no unexpected tools were called.
- `strict` checks the exact flow.
- A per-tool override, such as a case-insensitive `query` comparison or a key list like `["city"]`, relaxes noisy arguments for one tool.

Use the LLM judge when many different trajectories are acceptable and equivalence is semantic.

## Testing notes

Python tests live in `python/tests/trajectory/`. JS tests live in `js/src/trajectory/tests/` (`trajectory.test.ts`, `trajectory_llm.test.ts`, `matcher_arg_order.test.ts`). The two invariant suites above (no input mutation and matcher argument order) are the ones most likely to catch regressions when touching `utils.py` or `utils.ts`. See [Test Strategy](../testing/test-strategy.md) for how the repository's tests are organized.
