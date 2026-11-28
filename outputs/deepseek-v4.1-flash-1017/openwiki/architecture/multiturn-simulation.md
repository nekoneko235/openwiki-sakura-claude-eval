---
type: architecture
title: "Multiturn Simulation: Loop, Trajectory Reducer, and Simulated Users"
description: "The simulation harness in openevals that manufactures multi-turn conversation trajectories: the turn loop and its counter semantics, the id-based trajectory reducer, content-block sanitization, static and LLM simulated users, thread_id propagation for checkpointed apps, and where failures are contained."
tags: [simulation, trajectory, multiturn, evaluators, python, typescript]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-22T06:35:55.214Z
sources:
  - id: openwiki-source-0e0490f13c99adb166de7c53
    resource: repo://js/src/index.ts
  - id: openwiki-source-b6269ab2afc11cabf0cdfd9e
    resource: repo://js/src/simulators/multiturn.ts
  - id: openwiki-source-4dae888b57106eaa36276b12
    resource: repo://js/src/simulators/prebuilts.ts
  - id: openwiki-source-1ca2a3ebff69bcc4903d6b27
    resource: repo://js/src/simulators/tests/multiturn.test.ts
  - id: openwiki-source-da0a4cd9c3cb8434880da119
    resource: repo://js/src/simulators/tests/reasoning_blocks.test.ts
  - id: openwiki-source-17fff406a15b557656abe6c0
    resource: repo://js/src/types.ts
  - id: openwiki-source-726d6d24e8914878662e4ff7
    resource: repo://python/openevals/__init__.py
  - id: openwiki-source-b82241be4f03a6aa88828cdc
    resource: repo://python/openevals/simulators/__init__.py
  - id: openwiki-source-5183258802b8a4ebaf5c7dc1
    resource: repo://python/openevals/simulators/multiturn.py
  - id: openwiki-source-ac97fe654ea4a10ea8d66bb5
    resource: repo://python/openevals/simulators/prebuilts.py
  - id: openwiki-source-3854efe1f0cd1d960a92dedd
    resource: repo://python/openevals/types.py
  - id: openwiki-source-f8c736539f71844140201c8e
    resource: repo://python/tests/simulators/test_multiturn.py
  - id: openwiki-source-fb49c9f999a7b1278c6b6057
    resource: repo://python/tests/simulators/test_reasoning_blocks.py
generated: { by: "openwiki/0.9.0", at: "2026-11-22T06:35:55.214Z" }
---

# Multiturn Simulation

Trajectory evaluators (see [Trajectory Evaluation](trajectory-evaluation.md)) need a
conversation to score, and hand-written threads rarely exercise the interesting paths.
`runMultiturnSimulation` (TypeScript) and `run_multiturn_simulation` /
`run_multiturn_simulation_async` (Python) manufacture those threads: a *simulated user*
produces the next human message, your `app` answers it, and the harness merges both into a
growing trajectory until a turn budget or a stopping condition ends the run. Whatever
trajectory evaluators you passed then score the finished conversation.

The simulator is not an evaluator. It returns a `MultiturnSimulationResult`
(`{ trajectory, evaluatorResults }` in TS, `{"trajectory", "evaluator_results"}` in Python;
`/js/src/types.ts`, `/python/openevals/types.py`) and logs no feedback of its own.

## Entrypoints

| Language | Public functions | Import path |
| --- | --- | --- |
| TypeScript | `runMultiturnSimulation`, `createLLMSimulatedUser` | `openevals` (re-exported by `/js/src/index.ts`) |
| Python | `run_multiturn_simulation`, `run_multiturn_simulation_async`, `create_llm_simulated_user`, `create_async_llm_simulated_user`, `MultiturnSimulationResult` | `openevals.simulators` |

Python's simulator package is *not* re-exported from `openevals/__init__.py`, so
`from openevals.simulators import ...` is required. TypeScript has one Promise-based
function for both call styles; Python ships explicit sync and async pairs, and the async
runner wraps `app`/`user` so plain sync callables still work while trajectory evaluators
are always awaited (they must be async there).

The two implementations are intentionally parallel: the loop, reducer, sanitization,
static user, and evaluator containment are line-for-line equivalents
(`/js/src/simulators/multiturn.ts`, `/python/openevals/simulators/multiturn.py`).

## The call contract

| Participant | Receives | Must return |
| --- | --- | --- |
| `app` | `{ inputs, threadId }` (TS) / `(inputs, *, thread_id=...)` (Python) — `inputs` is **only the newest user message** | the reply message |
| simulated user | `{ trajectory, turnCounter, threadId }` (TS) / `(trajectory, *, turn_counter, thread_id)` (Python) — the **whole trajectory so far** | the next `role="user"` message |
| `stoppingCondition` / `stopping_condition` | `{ trajectory, turnCounter, threadId }` (TS) / `(trajectory, turn_counter=...)` (Python) | boolean |
| `trajectoryEvaluators` | `{ outputs, referenceOutputs }` (TS) / `outputs=..., reference_outputs=...` (Python) | `EvaluatorResult` or a list of them |

The asymmetry is the single most important invariant to internalize: the simulated user
sees the full history, the app sees one message. Stateful apps therefore keep their own
history keyed by the thread id — the README's `history[thread_id]` dictionary, or a
LangGraph checkpointer — rather than relying on the simulator to replay the thread.

Both `app` and the simulated user are wrapped at run time in `traceable` spans named
`app` and `simulated_user`; the outer run is `multiturn_simulation` (TS) or
`multiturn_simulator` (Python). The stopping condition and the trajectory evaluators are
*not* wrapped by the harness. See [Evaluating in LangSmith](../workflows/evaluating-in-langsmith.md)
for the surrounding suite structure.

## Validation and termination

- **At least one bound is mandatory.** If both `maxTurns` and `stoppingCondition` are
  absent, the run raises before the first turn: `"At least one of maxTurns or
  stoppingCondition must be provided."` Supplying only a stopping condition is legal but
  unbounded — the loop keeps going until your predicate returns true.
- **The turn budget is checked at the top of the loop**, `turnCounter >= maxTurns`, so a
  run with `maxTurns: N` performs exactly `N` user/app exchanges.
- **Counter semantics.** `turnCounter` starts at `0`. The user turn and its reducer call
  see that value; the app is called; then `turnCounter` is incremented; the app's reply is
  reduced with the incremented value; and only then is the stopping condition consulted.
  Consequently the counter a user simulator receives is the 0-based index of the turn it
  is about to speak on, while the stopping condition receives the number of *completed*
  turns.
- **That is why static responses start at index 0.** `_createStaticSimulatedUser` returns
  `staticResponses[turnCounter]`, so the first element is consumed on the first turn.
- **Running out of static responses is an error, not a fallback.**
  `"Number of conversation turns is greater than the number of static user responses.
  Please reduce the number of turns or provide more responses."` is raised from inside the
  loop, so a `user: [...]` array shorter than `maxTurns` aborts the run and no result is
  returned. The LLM-based prebuilt behaves the opposite way (see below).

## One turn, step by step

```mermaid
sequenceDiagram
    autonumber
    participant Loop as Simulation loop
    participant User as simulated_user span
    participant Reducer as Trajectory reducer
    participant App as app span
    participant Stop as stopping condition

    Loop->>Loop: break if maxTurns reached
    Loop->>User: trajectory, turnCounter, threadId
    User-->>Loop: next user message
    Loop->>Reducer: user message, source user, turnCounter
    Reducer-->>Loop: coerced and deduped trajectory
    Loop->>App: inputs is newest user message, threadId
    App-->>Loop: app message
    Loop->>Loop: turnCounter = turnCounter + 1
    Loop->>Reducer: app message, source app, turnCounter
    Reducer-->>Loop: coerced and deduped trajectory
    Loop->>Stop: trajectory, turnCounter, threadId
    Stop-->>Loop: boolean
    Loop->>Loop: break if true, else next turn
```

One simulated-user turn, one app turn, two reducer passes, one stopping check; the counter
only advances between the app call and the second reduce.

**Trajectory dict state.** Internally the loop threads one record through every step:

```text
TypeScript:  { trajectory: ChatCompletionMessage[], turnCounter: number }
Python:      { "trajectory": [...], "turn_counter": int }
```

`turnCounter` is rewritten on each reducer call and exists purely for the loop's own
bookkeeping; it is deleted immediately before the evaluators run (`delete
currentReducedTrajectory.turnCounter` / `del current_reduced_trajectory["turn_counter"]`),
so the returned result contains only `trajectory` plus the evaluator results. Nothing
downstream should expect the counter to survive the run.

## The trajectory reducer

`_trajectoryReducer` / `_trajectory_reducer` is the only writer of the trajectory, and it
runs twice per turn. Its behavior:

1. **Normalize the update.** `_normalizeToOpenAIMessagesList` accepts a single message, a
   list of messages, or an object with a `messages` key, converting LangChain
   `BaseMessage`/`BaseMessageChunk` values into OpenAI-shaped dicts. Anything else raises
   `Received unexpected trajectory update from '<source>' ...` naming `user` or `app`, which
   is the fastest way to find a mis-typed callback.
2. **Coerce and assign ids.** Each message on both sides goes through
   `_coerceAndAssignIdToMessage`, which converts, sanitizes content blocks (next section),
   and stamps a fresh UUID when `id` is missing.
3. **Merge left-biased.** The existing trajectory is kept verbatim and in order; each
   incoming message is appended only if its id is not already present. A stateful app that
   re-returns prior messages therefore cannot duplicate them — *provided* those messages
   carry stable ids.

The reverse of that guarantee is a real footgun: because de-duplication is id-based, an
app or user that returns a freshly-built copy of an already-recorded message without an id
will append a duplicate (new UUID, looks new), and one that reuses the id of an earlier
message will have that message silently dropped. Return exactly the new message, or return
history with stable ids — both patterns are what the tests and README examples do.

Note that the docstrings describe the callback return as a "trajectory update dict … under
the `messages` key"; the code is broader (single message, list, or `messages` dict) and the
README's custom-user example returns a bare message object.

## Content-block sanitization

Responses-API models emit content blocks such as `reasoning` and `function_call` that the
Chat Completions shape rejects. Since trajectories are consumed by other models
(trajectory judges, LLM simulated users, judge-based stopping conditions), every message
entering the trajectory is filtered against the accepted block types:

`text`, `image_url`, `input_audio`, `refusal`, `audio`, `file`.

Details that matter:

- Only list-shaped `content` is filtered; string content is untouched.
- Tool calls survive because they live in `tool_calls`, not in content — the sibling
  `function_call` block is dropped while `tool_calls[].id` is preserved.
- If filtering removes every block, `content` collapses to the empty string `""`, not an
  empty list, so a reasoning-only tool-calling turn stays valid input.
- Sanitization happens inside the coercion helper, so it applies equally to app replies and
  user replies, and the stopping condition and trajectory evaluators observe the already
  cleaned trajectory.

## Simulated users

### Static responses (`user` is an array)

An array `user` is replaced by `_createStaticSimulatedUser` → `staticResponses[turnCounter]`.
Strings become `{ role: "user", content, id: <uuid> }`; message objects are coerced and
id-stamped. Offsets are exactly the counter, so element `n` is spoken on turn `n`, and
exhaustion raises (see above). This is the mode to use when you need byte-identical
reproducible transcripts.

### Prebuilt LLM user

`createLLMSimulatedUser` (TS) / `create_llm_simulated_user` and
`create_async_llm_simulated_user` (Python) return a simulator that role-plays a persona from
a `system` prompt. Configuration rules:

- Exactly one of `model` or `client` must be given; both or neither raises
  (`"Either client or model must be provided"` / `"Only one of client or model should be
  provided"`). `model` strings use the same `provider:model` format as the judge factories —
  see [Model Providers](../integrations/model-providers.md).
- `fixedResponses` / `fixed_responses` are served first, indexed by `turnCounter`, so they
  are offset-0 aligned with the static mode. Once exhausted the simulator **falls back to
  LLM generation** instead of raising — the key contrast with a static `user` array.
- Python resolves the model once at factory time; TypeScript's simulator calls
  `initChatModel(model)` on each invocation when a `model` string is used, so a shared
  simulator instance re-initializes the chat client per turn.
- The reply is always returned as `{ role: "user", content: response.content, id:
  response.id }`; if the model supplies no id the reducer assigns one.

**Role inversion.** When building the prompt for the underlying model, the simulator walks
the trajectory and flips roles: recorded `user` messages become `assistant` messages and
recorded `assistant` messages (without tool calls) become `user` messages. The reason is
perspective — the simulated human's own past utterances are the "assistant" side of the
model's context, and the app's replies are what the model is responding to, so the model's
next output is naturally the next user-role message. Flipping without this step would make
the persona answer as the agent.

**Why internal messages are excluded.** `_isInternalMessage` treats a message as internal
when `role != "user"` **and** (`role != "assistant"` or it carries `tool_calls`). That drops
`system`/`developer`/`tool` messages and every assistant turn that participates in tool
calling. Those messages are app plumbing: their roles do not alternate with the human's,
their tool-call ids reference a call/response pair the persona model knows nothing about,
and mixing them into a flipped transcript produces incoherent or rejected prompts. Tests
reuse the helper to filter internal turns out of an expected trajectory.

Two more behaviors fall out of the prompt construction:

- If no externally visible messages remain, a synthetic prompt asking the model to
  "Generate an initial query to start a conversation based on your instructions" is
  inserted, so the first turn produces an opening message rather than an answer.
- The `system` prompt is prepended as the first message on every call (TypeScript guards on
  truthiness, Python always prepends).

## `thread_id` and checkpointed apps

A `thread_id` is generated (`uuid`) when not supplied and is injected into **every** app
and simulated-user call, both as an argument and by the tracing wrapper. The contract is
that the value is stable for the whole run, so an app backed by a LangGraph checkpointer
can pass it through as `config.configurable.thread_id` and accumulate state across turns.
TypeScript also forwards `threadId` to the stopping condition; Python's stopping condition
receives only the trajectory and `turn_counter`, so a predicate that needs the thread id
must close over it.

The integration tests demonstrate this contract rather than define it: the LangGraph
`createAgent` + `MemorySaver()` apps in both languages invoke the agent with
`configurable.thread_id`, and Python additionally carries an opt-in, env-gated
`langgraph_sdk` test that pre-creates the thread
(`client.threads.create(thread_id=..., graph_id="chat")`) and then calls `client.runs.wait`.
The SDK test is evidence that remote/threaded apps fit the same contract; the harness never
creates threads itself, and no such behavior is required.

## Failure semantics

| Failure | Outcome |
| --- | --- |
| Missing `maxTurns` **and** `stoppingCondition` | raises before any turn |
| Static responses exhausted | raises mid-run, no result returned |
| `app`, simulated user, or model call throws | propagates; the run aborts with no result |
| Reducer receives an unsupported update shape | raises `Received unexpected trajectory update from '<source>'` |
| A single trajectory evaluator throws | **contained** — logged (`console.error` / `print`), that evaluator contributes nothing, the remaining evaluators still run |
| An evaluator returns an array | flattened into `evaluatorResults` / `evaluator_results` |

Only the evaluator loop is guarded. This is deliberate: a broken turn should surface as an
error rather than as a short, plausible-looking trajectory that a judge might score, while
a single bad evaluator should not discard a conversation you already paid for.

## What the tests actually pin

- **Reducer/sanitization unit tests, no model calls.** `reasoning_blocks.test.ts` and
  `test_reasoning_blocks.py` assert reasoning blocks disappear from both the trajectory and
  the trajectory seen by the stopping condition, that `function_call` blocks are dropped
  while `tool_calls` survive, that reasoning-only content becomes `""`, and that plain
  messages pass through unchanged. These are the fastest regression tests for the coercion
  path.
- **Loop tests, live models under LangSmith.** `multiturn.test.ts` / `test_multiturn.py`
  cover a satisfied-vs-unsatisfied judge pair, preset static responses with fixed-response
  offsets (asserting user messages land at filtered indices 2/4/6/8 of the trajectory), a
  judge-based stopping condition that bounds an otherwise 10-turn run, and raw OpenAI-client
  apps. Python mirrors each as sync/async pairs.
- **Gaps to be aware of.** No test exercises the `At least one of ...` validation error, the
  static-response exhaustion error, the reducer's invalid-update error, or the
  evaluator-failure containment path. Changing those messages or that control flow is
  currently unverified by the suite; see [Test Strategy](../testing/test-strategy.md).

## Related pages

- [Evaluator Runtime: Result Contract, Scorer Wrapping, and Tracing Hooks](evaluator-runtime.md) — the `EvaluatorResult` shape trajectory evaluators must return.
- [Trajectory Evaluation](trajectory-evaluation.md) — what to do with the trajectory this harness produces.
- [Model Providers](../integrations/model-providers.md) — `provider:model` strings and `client` instances accepted by `createLLMSimulatedUser`.
- [Evaluating in LangSmith](../workflows/evaluating-in-langsmith.md) — wrapping a simulation as a logged experiment.
