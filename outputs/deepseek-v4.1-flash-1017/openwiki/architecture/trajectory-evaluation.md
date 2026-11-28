---
type: architecture
title: "Agent Trajectory Evaluation: Match Modes, Tool-Arg Matchers, and Trajectory Judges"
description: How the trajectory package normalizes message lists into OpenAI chat form, what each of the four match modes (strict, unordered, subset, superset) actually compares, how tool-argument matchers and per-tool overrides are resolved, and how the LLM trajectory judge renders a conversation as tagged text before calling the shared judge factory.
tags: [trajectory, evaluators, tool-calls, llm-as-judge, matching, python, typescript]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-22T06:35:55.214Z
sources:
  - id: openwiki-source-aae46c1c7ced2d33328fb154
    resource: repo://js/src/prompts/trajectory/accuracy.ts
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
  - id: openwiki-source-b8c57a4e940f616d1807c790
    resource: repo://python/openevals/prompts/trajectory/accuracy.py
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
  - id: openwiki-source-424ce989937a1f0807026789
    resource: repo://python/openevals/utils.py
  - id: openwiki-source-7b8eb6ea1016859c1cd9d5dc
    resource: repo://python/tests/trajectory/test_trajectory_input_mutation.py
  - id: openwiki-source-248edaaeb58e4247a0e258a5
    resource: repo://python/tests/trajectory/test_trajectory_llm.py
  - id: openwiki-source-b406b10caa62d3ce357898ab
    resource: repo://python/tests/trajectory/test_trajectory_matcher_arg_order.py
  - id: openwiki-source-65dfc9a445fa9b60f6afe0a7
    resource: repo://python/tests/trajectory/test_trajectory.py
generated: { by: "openwiki/0.9.0", at: "2026-11-22T06:35:55.214Z" }
---

# Agent Trajectory Evaluation

The trajectory package answers one question two different ways: *did the agent's sequence of
messages and tool calls look like the expected one?* The deterministic path compares tool calls
with configurable strictness; the model-backed path (`createTrajectoryLLMAsJudge` /
`create_trajectory_llm_as_judge`) shows a judge a rendered transcript instead.

Both paths are downstream of two shared facilities: message normalization
(`_normalizeToOpenAIMessagesList` / `_normalize_to_openai_messages_list`) and the evaluator
runtime that turns a boolean or a judge score into an `EvaluatorResult` (see
[Evaluator Runtime](evaluator-runtime.md)). Trajectories produced by the simulation harness are
the most common input (see [Multiturn Simulation](multiturn-simulation.md)).

## Entrypoints

| Language | Factory | Notes |
| --- | --- | --- |
| TypeScript | `createTrajectoryMatchEvaluator({ trajectoryMatchMode, toolArgsMatchMode, toolArgsMatchOverrides })` | one async evaluator, `trajectoryMatchMode` defaults to `"strict"` |
| TypeScript | `createTrajectoryLLMAsJudge({ prompt, feedbackKey, ...judgeOptions })` | `feedbackKey` defaults to `"trajectory_accuracy"` |
| Python | `create_trajectory_match_evaluator` / `create_async_trajectory_match_evaluator` | sync and async pair, same options in snake_case |
| Python | `create_trajectory_llm_as_judge` / `create_async_trajectory_llm_as_judge` | sync and async pair |

The TypeScript trajectory index re-exports only the two factories, the `TrajectoryMatchMode`
type, and the two prebuilt prompts ([js/src/trajectory/index.ts](../../js/src/trajectory/index.ts#L1-L9));
Python's `openevals/trajectory/__init__.py` and `openevals/__init__.py` re-export only the four
factories ([python/openevals/trajectory/__init__.py](../../python/openevals/trajectory/__init__.py#L1-L12)).
So there is exactly one supported surface: the factories.

Both match factories validate their options **at construction time**, not at call time: an unknown
`trajectoryMatchMode` throws an error naming the four legal values, and `toolArgsMatchMode` must be
one of `"exact"`, `"ignore"`, `"subset"`, `"superset"` (default `"exact"`)
([js/src/trajectory/match.ts](../../js/src/trajectory/match.ts#L35-L70),
[python/openevals/trajectory/match.py](../../python/openevals/trajectory/match.py#L68-L83)).
A misconfigured evaluator therefore fails immediately rather than on the first scored row.

The required-argument asymmetry is a deliberate contract: match evaluators **require**
`reference_outputs` / `referenceOutputs` (a required keyword in the Python signature, a required
property in the TypeScript parameter type) because every mode is a comparison against a reference,
while the LLM judge treats it as optional and falls back to an empty render. Only the judge can run
reference-free.

## Message normalization

Every entrypoint accepts the same shapes and funnels them through one normalizer, so a trajectory
can be OpenAI chat dicts, `FlexibleChatCompletionMessage`s (tool calls without ids), LangChain
`BaseMessage`s, or a wrapper object:

| Input shape | Accepted |
| --- | --- |
| `[ChatCompletionMessage, ...]` | yes |
| `[BaseMessage, ...]` (`HumanMessage`, `AIMessage`, `ToolMessage`, …) | converted to OpenAI form; LangChain message ids are preserved |
| `{ messages: [...] }` | unwrapped, elements normalized individually |
| a single message object | unwrapped into a one-element list |

The TypeScript type `TrajectoryInput` declares only the array and `{messages}` forms
([js/src/trajectory/match.ts](../../js/src/trajectory/match.ts#L17-L25)), while the runtime
normalizer also unwraps a lone message whose object has both `content` and `role`; anything else
throws ``If passing messages as an object, it must contain a "messages" key``
([js/src/utils.ts](../../js/src/utils.ts#L84-L112)). Python's signature accepts `dict` outright and
raises `if messages is a dict, it must contain a 'messages' key` for the same mistake
([python/openevals/trajectory/utils.py](../../python/openevals/trajectory/utils.py#L46-L65)).

Python's trajectory normalizer is a *trajectory-local* wrapper
(`_convert_to_openai_message`) rather than a reuse of the code-evaluator helper, because
trajectories are routinely incomplete: it fills `content` with `""` when null, adds `id: ""` to an
assistant `tool_calls` entry that has none, and adds `tool_call_id: ""` to a `tool` message that has
none, then hands the message to LangChain's `convert_to_openai_messages`. Each non-`BaseMessage`
dict is shallow-copied first, so the caller's objects are never mutated — the property
`python/tests/trajectory/test_trajectory_input_mutation.py` pins down for all four modes and both
sync and async evaluators
([python/openevals/trajectory/utils.py](../../python/openevals/trajectory/utils.py#L22-L65),
[python/tests/trajectory/test_trajectory_input_mutation.py](../../python/tests/trajectory/test_trajectory_input_mutation.py#L13-L80)).
The TypeScript converter returns plain dicts by reference without a defensive copy.

## The four match modes

`trajectoryMatchMode` selects a scorer, and the two families of scorers compare genuinely
different things: `strict` walks messages pairwise, while `unordered`, `subset` and `superset`
reduce both trajectories to a flat list of tool calls and compare nothing else.

```mermaid
flowchart TD
    F["createTrajectoryMatchEvaluator / create_trajectory_match_evaluator"] --> N["normalize outputs and referenceOutputs to OpenAI chat messages"]
    N --> D{"trajectoryMatchMode"}
    D -->|strict| S1["strict scorer: pairwise message walk, roles plus tool calls"]
    D -->|unordered| S2["unordered scorer"]
    D -->|subset| S3["subset scorer"]
    D -->|superset| S4["superset scorer"]
    S4 --> SU["_isTrajectorySuperset(outputs, referenceOutputs)"]
    S3 --> SW["_isTrajectorySuperset(referenceOutputs, outputs, swapped=true)"]
    S2 --> SU2["_isTrajectorySuperset(outputs, referenceOutputs)"]
    S2 --> SW2["_isTrajectorySuperset(referenceOutputs, outputs, swapped=true)"]
    SU2 --> BOTH["both directions must hold, else false"]
    SW2 --> BOTH
    S1 --> M["_getMatcherForToolName per tool call"]
    SU --> M
    SW --> M
    BOTH --> M
    M --> R["_runEvaluator / _run_evaluator wraps the boolean into EvaluatorResult"]
```

*Which scorer each `trajectoryMatchMode` selects, and how every mode bottoms out in one directional tool-call helper.*

Every non-strict mode is expressed in terms of one directional helper,
`_isTrajectorySuperset` / `_is_trajectory_superset`; `subset` is literally that helper called with
the two trajectories swapped.

### strict

`strict` is the only mode with a message-level contract
([js/src/trajectory/strict.ts](../../js/src/trajectory/strict.ts#L12-L90),
[python/openevals/trajectory/strict.py](../../python/openevals/trajectory/strict.py#L20-L76)):

1. the message counts must be equal, or the score is `false`;
2. for each index, the two messages must have the same `role`;
3. the two messages must agree on whether they carry tool calls at all, and if they do, on the
   number of tool calls;
4. inside one message, tool calls are matched as a small bipartite matching: each model call must
   find an unused reference call with the **same function name** and args accepted by the resolved
   matcher.

The practical consequence is worth stating plainly: **strict mode never compares message text**.
Two trajectories with identical roles and tool calls but completely different assistant prose score
`true`; the text differences in the repository's fixtures (`"It's 80 degrees…"` vs
`"It's 80˚ and sunny…"`) are deliberately irrelevant, which is why
`python/tests/trajectory/test_trajectory.py` and
`js/src/trajectory/tests/trajectory.test.ts` expect `true` for all four modes on that pair.

Within a message the tool calls are unordered — an assistant message emitting `get_weather(SF)`
then `get_weather(London)` matches a reference that lists them the other way round — but between
messages order is absolute, since matching is index-by-index. Two further fields are *not* compared
in strict mode: a `tool` message's `tool_call_id` and any tool-call `id`, so trajectories produced by
different runtimes (which mint different ids) still match, as
`test_trajectory_match_langchain_messages` shows with ids `1234` vs `4321`.

### unordered, subset, superset

These modes call `_extractToolCalls` / `_extract_tool_calls`, which concatenates the `tool_calls`
of every message in order after normalizing each call to `{ name, args }` (parsing
`function.arguments` JSON when present)
([js/src/trajectory/utils.ts](../../js/src/trajectory/utils.ts#L10-L38),
[python/openevals/trajectory/utils.py](../../python/openevals/trajectory/utils.py#L67-L87)).
Roles, message boundaries, tool result contents and assistant text are all discarded, so these
modes cannot detect a fabricated tool result or a missing final answer.

`_isTrajectorySuperset(outputs, referenceOutputs)` returns `true` when **every** reference tool call
is matched to a distinct output tool call; matching is greedy and never backtracks (first unused
output call with the same name whose args the matcher accepts wins). A reference call with no match
short-circuits to `false` ([js/src/trajectory/utils.ts](../../js/src/trajectory/utils.ts#L40-L101),
[python/openevals/trajectory/utils.py](../../python/openevals/trajectory/utils.py#L89-L141)).

| Mode | Implementation | Comparison |
| --- | --- | --- |
| `superset` | `_isTrajectorySuperset(outputs, referenceOutputs)` | every reference tool call has a distinct matching model call; extra model calls are allowed |
| `subset` | `_isTrajectorySuperset(referenceOutputs, outputs, swapped=true)` | every model tool call has a distinct matching reference call; extra reference calls are allowed |
| `unordered` | both of the above ANDed | the two tool-call multisets are equal — same calls, no extras, any order |

Order inside these modes is irrelevant: a reference call may be satisfied by any unused model call,
so tool calls emitted in a different order than the reference still match. With symmetric matchers
this makes `unordered` exactly multiset equality of tool calls, and it makes all three modes blind to
message boundaries — two tool calls in one assistant message compare equal to the same two calls
split across two messages.

The `subset` expectation shows up directly in the fixtures: when the model calls `get_weather(SF)`
but the reference calls London and SF, only `subset` scores `true`
([js/src/trajectory/tests/trajectory.test.ts](../../js/src/trajectory/tests/trajectory.test.ts#L176-L300),
[python/tests/trajectory/test_trajectory.py](../../python/tests/trajectory/test_trajectory.py#L248-L317)).
Both directions are vacuous when their source list is empty, because the helper returns `true` as
soon as there is nothing left to match: a model trajectory with **no** tool calls passes `subset`
(and therefore contributes `true` to one half of `unordered`), and a reference trajectory with no
tool calls passes `superset`. Only the ANDed `unordered` mode requires both sides to be empty
together.

## Tool-argument matching

Tool-arg comparison is a separate axis from trajectory comparison: `toolArgsMatchMode` decides how
two argument objects for the same tool name compare, and `toolArgsMatchOverrides` can replace that
decision per tool name. The public types are
`ToolArgsMatchMode = "exact" | "ignore" | "subset" | "superset"`,
`ToolArgsMatcher = (outputArgs, referenceArgs) => boolean | Promise<boolean>`, and
`ToolArgsMatchOverrides = Record<string, ToolArgsMatchMode | string[] | ToolArgsMatcher>`
([js/src/types.ts](../../js/src/types.ts#L119-L129),
[python/openevals/types.py](../../python/openevals/types.py#L95-L99)).

| Mode | Accepts when |
| --- | --- |
| `exact` (default) | the two argument objects are deeply equal (`_deepEqual` / `==`) |
| `ignore` | always |
| `subset` | every key/value of the **model's** args exists in the reference args with the same value |
| `superset` | every key/value of the **reference** args exists in the model's args with the same value |

### Override resolution order

`_getMatcherForToolName` / `_get_matcher_for_tool_name` resolves in a fixed order
([js/src/trajectory/utils.ts](../../js/src/trajectory/utils.ts#L138-L206),
[python/openevals/trajectory/utils.py](../../python/openevals/trajectory/utils.py#L168-L225)):

1. start from the matcher implied by `toolArgsMatchMode`;
2. if the tool name has an entry in the overrides mapping, **replace** it with, in order of test:
   a mode string (`"exact"`, `"ignore"`, `"subset"`, `"superset"`), a callable matcher, or a list
   of field paths;
3. otherwise keep the mode matcher.

A list override builds a partial matcher over dot-separated paths (`["time.start"]` descends into
nested objects). Each path must exist on **both** sides and compare deeply equal; a path missing
from either argument object is a non-match, which is what
`test_trajectory_match_with_nested_field_overrides_requires_key` pins down — an override naming a
key that neither side has scores `false` rather than being skipped
([python/tests/trajectory/test_trajectory.py](../../python/tests/trajectory/test_trajectory.py#L503-L541)).

The two implementations differ at the edges of this resolution:

- Python only consults an override when its value is **truthy**
  (`tool_args_match_overrides.get(tool_call_name, False)`), so `{"my_tool": []}` is silently ignored
  and the mode matcher applies; TypeScript keys off membership alone, so `{"my_tool": []}` installs a
  partial matcher with zero paths — `keys.every(...)` over an empty list — which accepts any args.
- An unsupported override value (e.g. a dict) raises `ValueError("Invalid tool args match override: …")`
  in Python; the TypeScript resolver has no final `else`, so an unrecognized value silently leaves
  the mode matcher in place.

### The argument-order guarantee

Every matcher — built-in or custom — receives the **model's** args first and the **reference's**
args second, in all four trajectory modes. This does not fall out of the code for free: `subset`
and the reverse half of `unordered` call the directional helper with the trajectories exchanged by
design, so those call sites pass `swapped = true` and the helper inverts its matcher invocation to
`matcher(refArgs, outArgs)` ([js/src/trajectory/utils.ts](../../js/src/trajectory/utils.ts#L76-L82),
[python/openevals/trajectory/utils.py](../../python/openevals/trajectory/utils.py#L126-L132)).

That invariant is pinned independently in both languages by
`matcher_arg_order.test.ts` / `test_trajectory_matcher_arg_order.py`, which register a recording
matcher that always returns `true` and assert every recorded call is
`({source: "output"}, {source: "reference"})` for `strict`, `unordered`, `subset` **and**
`superset`. The same files assert that `toolArgsMatchMode: "subset"` behaves identically across the
three tool-call modes, so `subset` args in `subset` trajectory mode still means "model args ⊆
reference args" ([js/src/trajectory/tests/matcher_arg_order.test.ts](../../js/src/trajectory/tests/matcher_arg_order.test.ts#L1-L63),
[python/tests/trajectory/test_trajectory_matcher_arg_order.py](../../python/tests/trajectory/test_trajectory_matcher_arg_order.py#L20-L70)).
Any new directional mode must keep passing that flag or custom matchers will silently flip meaning.

## Deprecated standalone functions

Before the factory existed each mode had its own function, and those remain in place, marked
deprecated:

| Language | Deprecated symbols | Replacement |
| --- | --- | --- |
| TypeScript | `trajectoryStrictMatch`, `trajectoryUnorderedMatch`, `trajectorySubset`, `trajectorySuperset` | `createTrajectoryMatchEvaluator({ trajectoryMatchMode })` |
| Python | `trajectory_strict_match`, `trajectory_unordered_match`, `trajectory_subset`, `trajectory_superset` and `*_async` variants | `create_trajectory_match_evaluator` / `create_async_trajectory_match_evaluator` |

The TypeScript versions carry `@deprecated` JSDoc pointing at the factory
([js/src/trajectory/strict.ts](../../js/src/trajectory/strict.ts#L92-L131)) and are **not** reachable
through the published package: `trajectory/index.ts` exports only the factories and prompts, and the
`package.json` export map has no `./trajectory` subpath, so a consumer cannot import them at all.
The Python versions emit a `DeprecationWarning` whose message embeds the replacement call
([python/openevals/trajectory/unordered.py](../../python/openevals/trajectory/unordered.py#L45-L76)).
New code should always use the factories: the legacy `unordered` / `subset` / `superset` functions
hard-code `tool_args_match_mode="ignore"` and expose no overrides, so they cannot express the
argument sensitivity the factory supports.

## The trajectory LLM-as-judge

`createTrajectoryLLMAsJudge` / `create_trajectory_llm_as_judge` is a thin adapter, not a scoring
engine. It renders the trajectory to text, then delegates to the shared LLM-as-judge scorer
([js/src/trajectory/llm.ts](../../js/src/trajectory/llm.ts#L41-L106),
[python/openevals/trajectory/llm.py](../../python/openevals/trajectory/llm.py#L41-L124)).

```mermaid
flowchart LR
    O["outputs: messages or messages wrapper"] --> NO["normalize to OpenAI chat messages"]
    RO["referenceOutputs optional"] --> NR["normalize, default to empty list"]
    NO --> TO["_chatCompletionMessagesToString"]
    NR --> TR["_chatCompletionMessagesToString or empty string"]
    TO --> P["prompt: outputs plus reference_outputs placeholders"]
    TR --> P
    P --> J["_createLLMAsJudgeScorer / _create_llm_as_judge_scorer"]
    J --> E["EvaluatorResult keyed by feedbackKey"]
```

*How the trajectory judge turns message lists into tagged text and hands it to the shared judge scorer.*

Because the judge receives already-rendered **strings**, it never re-serializes a message list: the
`{outputs}` and `{reference_outputs}` placeholders are filled with tagged text, not JSON. An absent
reference normalizes to `[]` and renders as `""`, so the with-reference prompt shows an empty
`<reference_trajectory>` block instead of failing — which is why the no-reference case is meant to
use `TRAJECTORY_ACCURACY_PROMPT`
([js/src/prompts/trajectory/accuracy.ts](../../js/src/prompts/trajectory/accuracy.ts#L1-L45),
[python/openevals/prompts/trajectory/accuracy.py](../../python/openevals/prompts/trajectory/accuracy.py#L1-L45)).

### The rendering format the judge depends on

`_chatCompletionMessagesToString` / `_chat_completion_messages_to_string` wrap each message in an
XML-ish tag pair derived from its `role`, append `<tool_call>` blocks for any `tool_calls`, and wrap
a message that carries `tool_call_id` in `<tool_result>`, joining messages with a blank line
([js/src/trajectory/utils.ts](../../js/src/trajectory/utils.ts#L208-L235),
[python/openevals/utils.py](../../python/openevals/utils.py#L430-L456)). For one tool-calling turn:

```
<user>
What is the weather in SF?
</user>

<assistant>
<tool_call>
<name>get_weather</name>
<arguments>{"city":"SF"}</arguments>
</tool_call>
</assistant>

<tool>
<tool_result>
<id>call_1</id>
<content>It's 80 degrees and sunny in SF.</content>
</tool_result>
</tool>
```

Note the shape details that the prompts' rubric implicitly relies on: tool call arguments stay as the
raw JSON string emitted by the model (not re-indented or parsed), a tool result is nested inside its
`<role>` tag *and* a `<tool_result>` block, and a tool-calling assistant message with empty content
renders only the `<tool_call>` blocks. Both prebuilt prompts reference `{outputs}` inside a
`<trajectory>` block and `{reference_outputs}` inside `<reference_trajectory>`, so changing this
renderer is a prompt-visible change; see [Prompt Library](prompt-library.md).

### Judge configuration

Everything else is inherited from the shared judge factory — `prompt`, `model`, `judge`
(OpenAI-style client, LangChain chat model, or `Runnable`), `continuous`, `choices`,
`useReasoning`/`use_reasoning`, `fewShotExamples`/`few_shot_examples`, and `system`
(see [LLM as Judge](llm-as-judge.md)). The adapter adds only:

- a default prompt, `TRAJECTORY_ACCURACY_PROMPT_WITH_REFERENCE`;
- a default feedback key, `trajectory_accuracy`, used both as the result `key` and inside the run
  name `llm_as_trajectory_accuracy_judge`;
- pass-through of every other call kwarg unchanged, including `inputs` — which is **not**
  message-normalized, so a custom prompt may use `{inputs}` alongside `{outputs}`, as the
  inverse-rubric test does
  ([python/tests/trajectory/test_trajectory_llm.py](../../python/tests/trajectory/test_trajectory_llm.py#L133-L212)).

`system` remains string-template-only, inherited from the judge core; the Python tests monkeypatch
`_create_llm_as_judge_scorer` to assert that `system` actually reaches the scorer.

## Invariants and failure behaviour

| Invariant | Where it is enforced |
| --- | --- |
| both trajectories must be present for any match mode | `reference_outputs`/`referenceOutputs` is a required parameter of the match factories, so omitting it is a call-signature error. The `if outputs is None ... raise ValueError` guards inside the four Python scorers are effectively unreachable through the factory: the factory (and the strict scorer itself) normalize `None` to `[]` first, so an explicit `None` compares against an empty trajectory instead |
| strict requires equal message counts and equal roles per index | `strict` scorer |
| custom matchers always see model args first, reference args second | `swapped` handling in `_isTrajectorySuperset` / `_is_trajectory_superset`, exercised by the arg-order tests in both languages |
| caller-supplied message objects are not mutated | Python's shallow copy in `_convert_to_openai_message`; not guaranteed in TypeScript |
| invalid options fail at factory call time | construction-time validation in both match factories |

## Focused tests

| Behaviour | Test |
| --- | --- |
| all four modes on a text-divergent, tool-identical pair | `test_trajectory_match`, "trajectory exact match" |
| message-count divergence (strict fails, others pass) | `test_trajectory_with_different_message_count`, "different message count" |
| extra reference tool call (only `subset` passes) | `test_trajectory_subset_tool_call`, "trajectory subset tool call" |
| tool-call reordering inside a message | `test_trajectory_with_different_tool_message_order` |
| LangChain message inputs | `test_trajectory_match_langchain_messages` |
| `toolArgsMatchMode` matrix | `test_trajectory_match_strict_params`, `test_tool_args_match_mode_superset` |
| nested-key overrides and missing-key failure | `test_trajectory_match_with_nested_field_overrides{,_requires_key}` |
| matcher argument order across all modes | `matcher_arg_order.test.ts`, `test_trajectory_matcher_arg_order.py` |
| caller dicts left unmutated | `test_trajectory_input_mutation.py` |
| judge with and without a reference, and a bad trajectory | `test_trajectory_llm.py`, `trajectory_llm.test.ts` |

## Extending the package

- **New trajectory mode** — add a scorer module exporting `_scorer(params)`, import it in
  `match.ts` / `match.py`, extend `TrajectoryMatchMode`, and wire the new branch into both the sync
  and (Python) async factories. Any directional helper must honour `swapped` so the arg-order tests
  keep passing.
- **New tool-arg comparison** — no package change needed: pass a callable (or an async callable in
  TypeScript) through `toolArgsMatchOverrides`, or a mode string / key-path list for the common
  cases. Custom matchers are invoked inside the greedy matching loop, so a non-equivalence-relation
  matcher can produce a miss where a different pairing would have succeeded.
- **New judge rubric** — pass `prompt`; keep the `{outputs}` / `{reference_outputs}` placeholders,
  and follow `TRAJECTORY_ACCURACY_PROMPT` conventions if the new rubric should stay renderer-agnostic.
- **Cross-language changes** — normalization, matcher resolution and rendering are duplicated per
  language, not generated, so behaviour drift is the usual failure mode; the override-resolution
  edge cases above are live examples. See [Parity Between Languages](parity-between-languages.md).
