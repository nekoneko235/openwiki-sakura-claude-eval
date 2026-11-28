---
type: architecture
title: Trajectory Evaluators
description: How OpenEvals compares agent trajectories — the four match modes, tool-args matching with per-tool overrides and the swapped-operand contract, and the trajectory LLM-as-judge derived from the shared judge scorer.
tags: [evaluators, trajectories, tool-calls, llm-as-judge, agent-evaluation]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-22T09:30:22.580Z
sources:
  - id: openwiki-source-0e0490f13c99adb166de7c53
    resource: repo://js/src/index.ts
  - id: openwiki-source-ed8ccafebef2533f9b628a43
    resource: repo://js/src/trajectory/index.ts
  - id: openwiki-source-5bf8ff938ae4b41a8a529f85
    resource: repo://js/src/trajectory/llm.ts
  - id: openwiki-source-a3b8bdfa7ce3e20b04208059
    resource: repo://js/src/trajectory/match.ts
  - id: openwiki-source-6d7326aacd8855c64650c9ac
    resource: repo://js/src/trajectory/strict.ts
  - id: openwiki-source-7a88b58ae087248aa8874219
    resource: repo://js/src/trajectory/subset.ts
  - id: openwiki-source-f2ddd204b6b04d5b78e72f61
    resource: repo://js/src/trajectory/superset.ts
  - id: openwiki-source-0025e40d75582bf5898dddc6
    resource: repo://js/src/trajectory/tests/matcher_arg_order.test.ts
  - id: openwiki-source-cbca7e66d5c8ad602d278399
    resource: repo://js/src/trajectory/tests/trajectory.test.ts
  - id: openwiki-source-19456b00d63553bba6fe838d
    resource: repo://js/src/trajectory/unordered.ts
  - id: openwiki-source-aed9989c70948190126c655f
    resource: repo://js/src/trajectory/utils.ts
  - id: openwiki-source-c4e0ecc58f7caefd307f814b
    resource: repo://js/src/utils.ts
  - id: openwiki-source-726d6d24e8914878662e4ff7
    resource: repo://python/openevals/__init__.py
  - id: openwiki-source-61dd2923fb9f923b55684e69
    resource: repo://python/openevals/trajectory/__init__.py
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
  - id: openwiki-source-d4057e918223e6fa34a3c0ea
    resource: repo://python/tests/trajectory/test_trajectory_async.py
  - id: openwiki-source-7b8eb6ea1016859c1cd9d5dc
    resource: repo://python/tests/trajectory/test_trajectory_input_mutation.py
  - id: openwiki-source-b406b10caa62d3ce357898ab
    resource: repo://python/tests/trajectory/test_trajectory_matcher_arg_order.py
  - id: openwiki-source-65dfc9a445fa9b60f6afe0a7
    resource: repo://python/tests/trajectory/test_trajectory.py
generated: { by: "openwiki/0.9.0", at: "2026-11-22T09:30:22.580Z" }
---

# Trajectory Evaluators

OpenEvals ships two evaluator families for grading **agent trajectories** — ordered message lists that may include assistant tool calls and tool results:

1. **Deterministic match evaluators** — `createTrajectoryMatchEvaluator` (`js/src/trajectory/match.ts`) and `create_trajectory_match_evaluator` / `create_async_trajectory_match_evaluator` (`python/openevals/trajectory/match.py`). These compare `outputs` against `reference_outputs` structurally, with no model in the loop.
2. **Trajectory LLM-as-judge** — `createTrajectoryLLMAsJudge` (`js/src/trajectory/llm.ts`) and `create_trajectory_llm_as_judge` / `create_async_trajectory_llm_as_judge` (`python/openevals/trajectory/llm.py`). These render the trajectories to text and ask an LLM to grade accuracy.

Python and JS mirror each other; differences are called out below.

## The four trajectory match modes

`createTrajectoryMatchEvaluator` / `create_trajectory_match_evaluator` accept two knobs:

- `trajectoryMatchMode` / `trajectory_match_mode`: `"strict"` (default), `"unordered"`, `"subset"`, or `"superset"`. Anything else raises immediately: `Invalid trajectory match type`.
- `toolArgsMatchMode` / `tool_args_match_mode`: `"exact"` (default), `"ignore"`, `"subset"`, or `"superset"`. Anything else raises: `Invalid tool args match mode`.

The returned evaluator normalizes `outputs` and `referenceOutputs`/`reference_outputs` into OpenAI message lists, then invokes the mode's scorer through the shared [Evaluator Pipeline](evaluator-pipeline.md), producing an `EvaluatorResult` whose `key` is `trajectory_{mode}_match` (e.g. `trajectory_strict_match`) and whose `score` is a boolean.

```mermaid
flowchart TD
    CALL["evaluator called with outputs and reference_outputs"] --> NORM["normalize both to OpenAI message lists"]
    NORM --> MODE{"trajectoryMatchMode / trajectory_match_mode"}
    MODE -- "strict" --> S["strict scorer: per-message role and tool_calls comparison"]
    MODE -- "unordered" --> U["superset primitive in both directions"]
    MODE -- "subset" --> SU["superset primitive with reference first, swapped"]
    MODE -- "superset" --> SP["superset primitive with outputs first"]
    S --> ARGS["tool calls compared via tool-args matcher"]
    U --> ARGS
    SU --> ARGS
    SP --> ARGS
    ARGS --> RES["EvaluatorResult keyed trajectory_{mode}_match"]
```

One scorer selection plus a shared tool-args matcher produce a boolean trajectory verdict.

### strict

The strict scorer (`_scorer` in `js/src/trajectory/strict.ts` and `python/openevals/trajectory/strict.py`) is the only mode that looks at message structure:

- Both `outputs` and `referenceOutputs` must be present, otherwise it raises (`Strict trajectory match requires both outputs and reference_outputs`).
- The message lists must have equal length.
- Each message pair must have the same `role` and must agree on whether `tool_calls` is present (truthy-vs-null differences return `false`).
- When both messages carry tool calls, the counts must be equal, and every output tool call must find an unused reference tool call with the same `function.name` and args matching the tool-args matcher. Matching is one-to-one per message: the `seen` array marks reference calls as consumed.

Notably, strict mode ignores message **content**, tool-call **ids**, and the **order of tool calls within a message** (multiset matching per message). Two messages that differ only in assistant prose or call ids still match. Only trajectory-level order (which message comes when) is enforced.

### unordered, subset, superset — one primitive, three polarities

The other three modes are all defined in terms of a single primitive, `_isTrajectorySuperset` / `_is_trajectory_superset` (`js/src/trajectory/utils.ts`, `python/openevals/trajectory/utils.py`), which ignores message boundaries entirely: it extracts **all** tool calls from every message in each trajectory (`_extractToolCalls` / `_extract_tool_calls`) and then, for each reference tool call, finds an unused output tool call with the same name and matching args. Every reference call must match a distinct output call; a duplicate output call cannot satisfy two reference calls. If any reference call goes unmatched, the primitive returns `false`.

- **superset**: `_isTrajectorySuperset(outputs, reference, …)` — the output trajectory must contain every reference tool call; extra tool calls are allowed.
- **subset**: `_isTrajectorySuperset(reference, outputs, …, swapped=True)` — the reference trajectory must contain every output tool call; the model made fewer or equal calls.
- **unordered**: the primitive in **both directions** — the same multiset of tool calls appears in both trajectories, regardless of order or grouping into messages.

These modes consider only tool calls. Plain text messages influence nothing beyond strict mode. The Python/JS tests pin the expected score of the same scenarios per mode: a shorter output trajectory passes `subset` but fails `strict`/`unordered`/`superset`; reordered calls within one assistant message pass `unordered` and `superset` but fail `strict`.

## Tool-args matching and the swapped-operand contract

### Matcher resolution

Inside the superset primitive, each tool-call pair is compared with a matcher from `_getMatcherForToolName` / `_get_matcher_for_tool_name`, keyed on the **reference call's** tool name (strict mode keys on the output call's name; same tool either way):

- `"exact"` — deep structural equality of the whole args dicts (`_deepEqual` in JS, `==` in Python).
- `"ignore"` — always `true`; only names matter.
- `"subset"` — every key in the **output** args must exist with an equal value in the **reference** args. The model may pass fewer keys.
- `"superset"` — every key in the **reference** args must exist with an equal value in the **output** args. The model may pass extra keys.

### The `swapped` flag: matchers always see (model args, reference args)

The primitive's signature is `_isTrajectorySuperset(outputs, reference, mode, overrides, swapped=False)`. Two of the three non-strict modes call it with the operands reversed:

- **subset** passes `(reference, outputs, …, swapped=True)`, because "reference contains the output calls" means the reference plays the superset side.
- **unordered** runs a second pass `(reference, outputs, …, swapped=True)` for the reverse direction.

The `swapped` flag exists purely to **re-reverse the matcher invocation**. Without it, a custom matcher would receive `(reference args, output args)` on those paths; with it, every matcher call — custom or built-in, in every mode — receives `(model/output args, reference args)` in that order. Both implementations document this in comments ("Set when the caller passes the reference trajectory as `outputs`…so tool args matchers still receive the model's args first and the reference's args second"), and dedicated tests pin the contract:

- `python/tests/trajectory/test_trajectory_matcher_arg_order.py` — a recording custom matcher asserts `output_args == {"source": "output"}` and `reference_args == {"source": "reference"}` across all four trajectory modes.
- `js/src/trajectory/tests/matcher_arg_order.test.ts` — the same assertion for JS.

The same file also pins a second subtlety: `toolArgsMatchMode: "subset"` is **consistent across trajectory modes** — args-level subset means output args ⊆ reference args even when the trajectory-level mode is `unordered`, `subset`, or `superset` (both passes use the same tool-args mode). Any refactor of the operand order or flag handling must preserve both properties; the tests will catch a regression.

```mermaid
sequenceDiagram
    participant EV as Evaluator
    participant SC as Mode scorer
    participant PR as Superset primitive
    participant M as Tool-args matcher
    EV->>SC: outputs, reference_outputs, args mode, overrides
    SC->>PR: superset direction (order depends on mode)
    SC->>PR: reverse direction with swapped=true for unordered
    PR->>M: matcher(outArgs, refArgs) or re-reversed when swapped
    M-->>PR: boolean per candidate pair
    PR-->>SC: all reference calls matched distinctly
    SC-->>EV: boolean score
```

Tool-args matchers always observe the model's args as the first parameter, regardless of which direction the mode scorer drives the primitive.

### Per-tool overrides

`toolArgsMatchOverrides` / `tool_args_match_overrides` (a dict of tool name → override) replaces the base matcher for that tool only. Three shapes are accepted, resolved in `_getMatcherForToolName` / `_get_matcher_for_tool_name`:

1. **Mode string** — e.g. `{"get_weather": "ignore"}` compiles to that mode's matcher.
2. **Custom matcher function** — `(output_args, reference_args) -> bool`; in JS it may return a `Promise<boolean>` (the primitive awaits matchers), in Python it is synchronous. The docstring example shows a case-insensitive query comparison.
3. **Array of dotted key paths** — e.g. `{"lookup_policy": ["time.start"]}` builds a **partial matcher** via `_getPartialMatcherOnKeys` / `_get_partial_matcher_on_keys` that walks each dotted path in both args dicts and requires every listed key to exist and be deep-equal in both. A missing key on either side fails the match (pinned by the "requires key" tests: identical args missing `time.start` score `false`). This is the way to compare only semantically meaningful fields and ignore volatile ones like timestamps elsewhere in the args.

Python raises `ValueError` for an override that is not a string, callable, or list; JS silently falls back to the base matcher.

### Test

`python/tests/trajectory/test_trajectory_matcher_arg_order.py` is the focused regression test for this section: it builds a `get_flight_info` trajectory whose tool arguments are JSON strings, parametrizes over all four trajectory modes with a recording custom matcher, asserts the `(output, reference)` argument order, and separately asserts args-subset consistency for the three non-strict modes. The mirrored JS test is `js/src/trajectory/tests/matcher_arg_order.test.ts`.

## Input normalization and its Python-only strictness

Before scoring, both languages normalize trajectories to OpenAI message lists, and both accept loose inputs: `BaseMessage` lists (LangChain), dicts with a `messages` key, a single message dict, or plain ChatCompletion-style dicts.

- **Python** uses `_normalize_to_openai_messages_list` from `python/openevals/trajectory/utils.py`, which is a **stricter** variant than the same-named helper in `python/openevals/utils.py`: before delegating to LangChain's `convert_to_openai_messages`, it backfills assistant tool-call `id` to `""`, `tool_call_id` to `""` on tool messages, and `None` content to `""`. `FlexibleChatCompletionMessage`-style inputs (missing `tool_call_id`) are therefore tolerated, and `test_trajectory_input_mutation.py` pins that normalization **copies** rather than mutates caller inputs.
- **JS** reuses the generic `_normalizeToOpenAIMessagesList` from `js/src/utils.ts` with no id/content backfill; JS type tolerance comes from `FlexibleChatCompletionMessage` and the matcher's JSON parsing instead.

Inside scorers, raw OpenAI-style tool calls are normalized from `{function: {name, arguments-as-JSON-string}}` to `{name, args}` (`_normalizeToolCall` / `_normalize_tool_call`), so matchers always operate on parsed arg dicts; `strict.ts` parses `function.arguments` directly. This is why tests pass `arguments: JSON.stringify({...})`.

## Trajectory LLM-as-judge

`create_trajectory_llm_as_judge` / `create_async_trajectory_llm_as_judge` and `createTrajectoryLLMAsJudge` build a judge by composing the shared [LLM-as-judge scorer](llm-as-judge.md) (`_create_llm_as_judge_scorer` / `_create_async_llm_as_judge_scorer` / `_createLLMAsJudgeScorer`) with trajectory-specific input formatting:

- `_format_inputs` (Python; `_formatInputs` in JS) normalizes both trajectories through the trajectory normalizer, then renders each with `_chat_completion_messages_to_string` / `_chatCompletionMessagesToString`: each message becomes `<{role}>{content}</{role}>`, assistant tool calls are appended as `robust` blocks with `<name>`/`<arguments>`, and tool results are wrapped as `<tool_result><id>…</id><content>…</content></tool_result>`.
- The two resulting strings are passed to the judge scorer as `outputs` and `reference_outputs` — which is why the trajectory prompts contain `{outputs}` and `{reference_outputs}` text slots.
- `feedback_key` defaults to `trajectory_accuracy`; the LangSmith run is named `llm_as_{feedback_key}_judge`. The default `prompt` is `TRAJECTORY_ACCURACY_PROMPT_WITH_REFERENCE`; `TRAJECTORY_ACCURACY_PROMPT` is the reference-free variant that infers the goal from the trajectory itself. Passing `inputs` is optional.
- All standard judge options pass through: `judge`/`model`, `continuous`, `choices`, `use_reasoning`, `few_shot_examples`, and `system` (string prompts only).

The judge family shares the prompts module (`TRAJECTORY_ACCURACY_PROMPT(_WITH_REFERENCE)`, plus `TOOL_SELECTION_PROMPT`, which grades tool choice rather than overall trajectory accuracy).

## Deprecated entry points

The pre-factory module-level evaluators are kept and emit `DeprecationWarning`s directing callers to the factories:

- Python: `trajectory_strict_match(_async)`, `trajectory_unordered_match(_async)`, `trajectory_subset(_async)`, `trajectory_superset(_async)` in `python/openevals/trajectory/{strict,unordered,subset,superset}.py`. They still run through `_run_evaluator`/`_arun_evaluator` with the same run names/keys as the factory. Two compatibility quirks: `trajectory_strict_match` takes the legacy boolean `tool_call_args_exact_match` (mapped to the `exact`/`ignore` tool-args mode), and the non-strict deprecated wrappers hardcode `toolArgsMatchMode: "ignore"`, whereas the factory defaults to `"exact"`.
- JS: `trajectoryStrictMatch`, `trajectoryUnorderedMatch`, `trajectorySubset`, `trajectorySuperset` in `js/src/trajectory/{strict,unordered,subset,superset}.ts`, marked only with `@deprecated` JSDoc (no runtime warning) and mapping `toolCallArgsExactMatch` the same way.

Existing tests still exercise the deprecated Python functions (`test_trajectory.py` references `trajectory_strict_match` in its key parametrizations), so do not remove them without checking the test suite first.

## Public surface

Exports are intentionally narrow — factories in, implementation details hidden:

- Python: `openevals/trajectory/__init__.py` exports the four factory functions; the package root re-exports them. Deprecated functions and scorers must be imported from their submodules.
- JS: `js/src/trajectory/index.ts` exports `createTrajectoryMatchEvaluator`, `TrajectoryMatchMode`, `createTrajectoryLLMAsJudge`, and the two accuracy prompts; `js/src/index.ts` re-exports the barrel.

## Tests

- `python/tests/trajectory/test_trajectory.py` and `test_trajectory_async.py` — score expectations per mode (same scenarios across modes), LangChain-message inputs, all four tool-args modes, nested-field overrides; the langsmith-marked parametrizations also cover the deprecated `trajectory_strict_match` key.
- `js/src/trajectory/tests/trajectory.test.ts` — the JS mirror, including the "requires key" partial-matcher case.
- `python/tests/trajectory/test_trajectory_input_mutation.py` — normalization must not mutate caller inputs, for both sync and async evaluators.
- `python/tests/trajectory/test_trajectory_matcher_arg_order.py` and `js/src/trajectory/tests/matcher_arg_order.test.ts` — the swapped-operand contract and args-mode consistency.

## Relationships

- [Evaluator Pipeline](evaluator-pipeline.md) — the shared normalize → score → `EvaluatorResult` machinery (`_run_evaluator` / `_runEvaluator`).
- [LLM-as-Judge](llm-as-judge.md) — the judge scorer and prompt/schema machinery the trajectory judge composes; also documents `TRAJECTORY_ACCURACY_PROMPT(_WITH_REFERENCE)`.
- [Multiturn Simulation](multiturn-simulation.md) — the simulator that produces trajectories and feeds them to `trajectoryEvaluators` as `outputs`.
