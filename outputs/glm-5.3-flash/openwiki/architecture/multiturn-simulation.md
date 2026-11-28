---
type: architecture
title: Multiturn Simulation Engine
description: The run_multiturn_simulation / runMultiturnSimulation engine — the app-versus-simulated-user turn loop, the id-based trajectory reducer with content-block stripping, LLM-simulated users, stopping rules, and end-of-run trajectory evaluators.
tags: [simulators, multiturn, agents, trajectories, evaluators, langsmith]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-22T09:30:22.580Z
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
  - id: openwiki-source-c4e0ecc58f7caefd307f814b
    resource: repo://js/src/utils.ts
  - id: openwiki-source-b82241be4f03a6aa88828cdc
    resource: repo://python/openevals/simulators/__init__.py
  - id: openwiki-source-5183258802b8a4ebaf5c7dc1
    resource: repo://python/openevals/simulators/multiturn.py
  - id: openwiki-source-ac97fe654ea4a10ea8d66bb5
    resource: repo://python/openevals/simulators/prebuilts.py
  - id: openwiki-source-3854efe1f0cd1d960a92dedd
    resource: repo://python/openevals/types.py
  - id: openwiki-source-424ce989937a1f0807026789
    resource: repo://python/openevals/utils.py
  - id: openwiki-source-f8c736539f71844140201c8e
    resource: repo://python/tests/simulators/test_multiturn.py
  - id: openwiki-source-fb49c9f999a7b1278c6b6057
    resource: repo://python/tests/simulators/test_reasoning_blocks.py
generated: { by: "openwiki/0.9.0", at: "2026-11-22T09:30:22.580Z" }
---

# Multiturn Simulation Engine

The multiturn simulation engine manufactures full conversation trajectories between your
application and a simulated user, then hands the finished trajectory to evaluators. It exists
because judging an agent end to end requires a representative multi-turn thread of messages,
which is hard to obtain by hand: the engine generates one by looping your `app` against either
a list of canned user responses or an LLM playing a user persona, and returns both the merged
trajectory and the results of evaluators run over it.

The engine is implemented twice, in near lockstep:

- **Python** — `run_multiturn_simulation` and `run_multiturn_simulation_async` in
  `python/openevals/simulators/multiturn.py`, plus the `create_llm_simulated_user` /
  `create_async_llm_simulated_user` prebuilts in `python/openevals/simulators/prebuilts.py`.
  All of it re-exports from `openevals.simulators` together with the
  `MultiturnSimulationResult` type.
- **TypeScript** — the single async `runMultiturnSimulation` in `js/src/simulators/multiturn.ts`
  and `createLLMSimulatedUser` in `js/src/simulators/prebuilts.ts`, exported from the package
  root `js/src/index.ts`. There is no sync JS variant.

Both languages reuse the shared message-normalization helpers
(`_normalize_to_openai_messages_list` / `_normalizeToOpenAIMessagesList` from
`openevals/utils.py` and `js/src/utils.ts`) and evaluate with the plain `SimpleEvaluator`
callable described in [Evaluator Pipeline](evaluator-pipeline.md).

## The turn loop

All parameters are keyword-only in Python:

- `app` — your application. Invoked once per turn with a **single** user message (the next
  message from the simulated user) plus `thread_id`/`threadId`. It does *not* receive the whole
  trajectory, so a stateful app must track its own history keyed by the thread id. Returns a
  message (an OpenAI-style dict or a LangChain `BaseMessage`).
- `user` — the simulated user: either a callable that receives the full reduced trajectory, the
  turn counter, and the thread id and returns the next user message, or a static list of
  strings or messages (see [Simulated users](#simulated-users)).
- `max_turns`/`maxTurns` — hard cap on conversation turns.
- `stopping_condition`/`stoppingCondition` — optional early-exit predicate.
- `trajectory_evaluators`/`trajectoryEvaluators` — evaluators run once, at the end
  (see [End-of-run trajectory evaluators](#end-of-run-trajectory-evaluators)).
- `reference_outputs`/`referenceOutputs` — passed straight through to those evaluators.
- `thread_id`/`threadId` — identifies the interaction; defaults to a fresh UUID.

At least one stopping rule is mandatory: passing neither `max_turns`/`maxTurns` nor
`stopping_condition`/`stoppingCondition` raises immediately (`ValueError` in Python, `Error` in
JS: *"At least one of max_turns or stopping_condition must be provided."*). The Python async
runner additionally tolerates sync callables for `app` and `user` — `_awrap` awaits coroutine
functions and falls back to calling others directly.

One turn proceeds in a fixed order:

1. **Loop guard** — if `turnCounter >= maxTurns`, break. With `max_turns = N` the loop runs
   exactly `N` user→app exchanges (counters `0` … `N-1`).
2. **User turn** — the user is invoked with `{trajectory, turnCounter, threadId}` (Python:
   trajectory positionally, `turn_counter` and `thread_id` as kwargs). Its raw return value is
   coerced to an OpenAI message dict, given an id if missing, and merged into the trajectory
   with source `"user"`.
3. **App turn** — the app is invoked with `{inputs, threadId}` where `inputs` is the coerced
   user message. Its reply is coerced the same way, the turn counter is incremented, and the
   reply is merged with source `"app"`.
4. **Stopping check** — the stopping condition runs only after the app reply has been merged,
   receiving the updated trajectory, the post-increment turn counter, and the thread id. A
   truthy result breaks the loop.

```mermaid
sequenceDiagram
    autonumber
    participant Sim as Simulator
    participant User as SimulatedUser
    participant App as App
    participant Eval as Trajectory evaluators

    Sim->>Sim: guard - break if turnCounter reaches maxTurns
    Sim->>User: invoke with trajectory, turnCounter, threadId
    User-->>Sim: next user message
    Sim->>Sim: coerce to OpenAI dict, assign id, merge by id
    Sim->>App: invoke with inputs and threadId
    App-->>Sim: reply message
    Sim->>Sim: merge reply by id, increment turnCounter
    Sim->>Sim: evaluate stoppingCondition on updated trajectory
    Sim->>Eval: outputs plus referenceOutputs
    Eval-->>Sim: EvaluatorResult items, errors logged and skipped
```

*One turn of `run_multiturn_simulation` / `runMultiturnSimulation`: the simulated user produces
the next input, the app replies, the reducer merges both updates by id, and the loop guard
decides whether to continue; once the loop ends, trajectory evaluators receive the final
trajectory.*

## The trajectory reducer

`_trajectory_reducer` (Python) / `_trajectoryReducer` (JS) folds each update into a single
running state:

- **Normalization** — the update passes through `_normalize_to_openai_messages_list` /
  `_normalizeToOpenAIMessagesList`, which accepts a single message, a list of messages, or a
  dict with a `messages` key (a dict with a `role` key is treated as one message). Anything else
  raises with a message that names the offending side — *"Received unexpected trajectory update
  from 'user'/'app' … Expected a message, list of messages, or dictionary with a 'messages' key
  containing messages."* The `update_source` parameter exists solely to make that error
  actionable.
- **Coercion and id assignment** — `_coerce_and_assign_id_to_message` /
  `_coerceAndAssignIdToMessage` converts LangChain `BaseMessage`s to OpenAI dicts (preserving an
  existing `id`), strips unsupported content blocks (below), and stamps a fresh `uuid4` id on
  any message that lacks one. Because coercion guarantees ids, every merged message participates
  in deduplication.
- **Merge by id** — updates append to the trajectory, but a right-side message whose id already
  appears in the trajectory is dropped: first occurrence wins. This is what makes the loop safe
  for apps that echo their input back or replay overlapping history.
- **Turn bookkeeping** — the internal reduced state carries `turn_counter`/`turnCounter` next to
  the trajectory; it is deleted before results are assembled, so the returned result contains
  only the message list and evaluator results.

### Stripping unsupported content blocks

Before anything is stored, `_strip_unsupported_blocks` / `_stripUnsupportedBlocks` filters
array-form message content down to the Chat Completions allowlist: `text`, `image_url`,
`input_audio`, `refusal`, `audio`, and `file`. Responses-API models can return blocks such as
`reasoning` and `function_call` that the Chat Completions format rejects; those are dropped
(tool calls survive separately in the message's `tool_calls` field), content reduced to nothing
becomes an empty string, and non-array content passes through untouched. The payoff is that
every stored trajectory — what the app, the user, the stopping condition, and the evaluators
all see — remains valid model input.

## Simulated users

### Static response lists

When `user` is a list, `_create_static_simulated_user` / `_createStaticSimulatedUser` compiles
it into a turn-counter-indexed responder: turn `N` returns `staticResponses[N]`, with bare
strings wrapped as `{"role": "user", "content": ..., "id": uuid4()}` and messages coerced like
any other update. Index `0` supplies the first turn (the source notes that *"the first
conversation turn is satisfied by the initial input"*). Once the turn counter reaches the
number of responses the responder raises: *"Number of conversation turns is greater than the
number of static user responses. Please reduce the number of turns or provide more
responses."* — so `max_turns` must not exceed the list length.

### The LLM-simulated user

`create_llm_simulated_user` / `create_async_llm_simulated_user` (Python) and
`createLLMSimulatedUser` (JS) build a persona-driven user. Exactly one of `model` (a
`provider:model` string for `init_chat_model`/`initChatModel`) or `client` (a LangChain
`BaseChatModel`) is required — both raise at factory time when neither or both are given.
Python resolves a model string eagerly, at factory time; JS defers `initChatModel` until the
returned simulator is first invoked.

Per turn the simulator:

1. Returns `fixed_responses[turn_counter]` / `fixedResponses[turnCounter]` when the counter is
   still within the list — strings become user messages with fresh ids, dicts/messages pass
   through — and never calls the model for those turns.
2. Otherwise builds the LLM's view of the trajectory: each message is converted to an OpenAI
   dict, **internal messages are dropped** via `_is_internal_message` / `_isInternalMessage`
   (everything that is not a plain user message or a tool-call-free assistant message — i.e.
   tool results, tool-calling assistant turns, and other non-user roles), and roles are swapped
   so the conversation reads correctly from the persona's perspective: `user` → `assistant`,
   `assistant` (without tool calls) → `user`.
3. Injects the hardcoded initial-query prompt when the view is empty — typically the very first
   turn when no fixed response covers it: *"Generate an initial query to start a conversation
   based on your instructions. Do not respond with other text."*
4. Prepends `{"role": "system", "content": system}` and invokes the model.
5. Returns `{"role": "user", "content": response.content, "id": response.id}` — the persona
   always speaks as a user, reusing the LLM response's id as the trajectory message id.

`_isInternalMessage` is exported from the JS prebuilts module specifically so tests can filter
internal messages before asserting on trajectory contents.

## End-of-run trajectory evaluators

Once the loop ends, the final trajectory is evaluated:

- Each entry of `trajectory_evaluators`/`trajectoryEvaluators` is called with the final
  trajectory as `outputs` plus `reference_outputs`/`referenceOutputs` forwarded from the run
  parameters. Evaluators are ordinary `SimpleEvaluator` callables (see
  [Evaluator Pipeline](evaluator-pipeline.md)), so an LLM-as-judge prompt interpolating
  `{outputs}` receives the entire conversation; trajectory-shaped judges from
  [Trajectory Evaluators](trajectory-evaluators.md) plug in the same way.
- A single `EvaluatorResult` return is appended; a list return is extended, so one evaluator
  can emit several feedback keys.
- **Evaluator exceptions are caught, logged (Python `print`, JS `console.error`), and skipped**
  — never raised. A failing evaluator degrades the result (its feedback is simply missing)
  instead of aborting a completed simulation.
- The run returns a `MultiturnSimulationResult`: `{"trajectory", "evaluator_results"}` (Python
  `TypedDict` in `python/openevals/types.py`) or `{trajectory, evaluatorResults}` (JS type in
  `js/src/types.ts`). The simulator is not itself an evaluator and logs no feedback of its own.

## Tracing

Both languages wrap the participants in LangSmith runs so one simulation reads as a single
trace:

- `_wrap` / `_awrap` bind the thread id into the call and wrap the app and user as `traceable`
  runs named `"app"` and `"simulated_user"`. JS applies the wrappers at runtime inside the
  simulator body (the source notes *"Wrap at runtime to avoid side effects"*).
- The whole simulation is traced as `"multiturn_simulation"` in JS and `"multiturn_simulator"`
  in Python, so a LangSmith trace nests each turn's `simulated_user` and `app` calls under one
  simulator run. See [LangSmith Integration](../integrations/langsmith.md).

## Invariants and failure modes

- **No stopping rule → immediate error.** Both `max_turns` and `stopping_condition` missing
  fails before any turn runs.
- **Static user exhausted → error.** A list `user` with more turns than responses raises;
  reduce `max_turns` or supply more responses.
- **Malformed update → error naming the side.** An app or user returning something that is not
  a message, message list, or `{messages: [...]}` dict fails with the producing side
  (`"user"`/`"app"`) in the message.
- **`max_turns = N` means exactly N exchanges.** The guard is checked before each user turn;
  the counter increments only after the app replies.
- **The stopping condition never sees a half-finished turn.** It runs only after the app reply
  is merged, with the post-increment counter.
- **Evaluator failure never aborts the run.** Errors are logged and skipped; the result omits
  the failed feedback.
- **Everything downstream sees cleaned messages.** Unsupported blocks are stripped at merge
  time, so the trajectory is Chat-Completions-valid for the app, the user, the stopping
  condition, and the evaluators alike.

## Tests that pin the behavior

- `python/tests/simulators/test_multiturn.py` (and its mirror
  `js/src/simulators/tests/multiturn.test.ts`) hold the LangSmith-marked integration tests:
  static-response ordering is pinned by `test_multiturn_preset_responses_async`, which asserts
  fixed responses land at the expected indexes of the internal-message-filtered trajectory;
  `test_multiturn_stopping_condition_async` pins early exit via an LLM-based JSON stopping
  condition (trajectory stays under 20 messages); further tests exercise raw OpenAI-client apps
  wrapped with `wrap_openai` and agent apps whose `MemorySaver` state is keyed by the supplied
  thread id.
- `python/tests/simulators/test_reasoning_blocks.py` (mirror:
  `js/src/simulators/tests/reasoning_blocks.test.ts`) are pure unit tests: a stub app returns
  crafted replies while a capturing stopping condition records what the loop sees. They assert
  that `reasoning` and `function_call` blocks are dropped while `tool_calls` survive, that
  messages without such blocks are returned unchanged, that reasoning-only content becomes an
  empty string, and that the stopping condition receives the same cleaned trajectory the
  evaluators will see.
