---
type: architecture component
title: Multiturn Simulators
description: How run_multiturn_simulation (sync and async) drives an app/simulated-user loop, merges messages into a deduplicated trajectory, applies stopping conditions, and invokes trajectory evaluators; plus the static and LLM-backed simulated users.
tags: [simulators, multiturn, trajectory, simulated-user, evaluators, python, typescript]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-22T07:28:42.307Z
sources:
  - id: openwiki-source-b6269ab2afc11cabf0cdfd9e
    resource: repo://js/src/simulators/multiturn.ts
  - id: openwiki-source-4dae888b57106eaa36276b12
    resource: repo://js/src/simulators/prebuilts.ts
  - id: openwiki-source-5183258802b8a4ebaf5c7dc1
    resource: repo://python/openevals/simulators/multiturn.py
  - id: openwiki-source-ac97fe654ea4a10ea8d66bb5
    resource: repo://python/openevals/simulators/prebuilts.py
  - id: openwiki-source-fb49c9f999a7b1278c6b6057
    resource: repo://python/tests/simulators/test_reasoning_blocks.py
generated: { by: "openwiki/0.9.0", at: "2026-11-22T07:28:42.307Z" }
---

# Multiturn Simulators

The multiturn simulator exercises a chat application against a simulated user for several turns, builds a single message trajectory, and then hands that trajectory to trajectory evaluators. It is implemented twice with the same design: Python in `python/openevals/simulators/multiturn.py` and `prebuilts.py`, and TypeScript in `js/src/simulators/multiturn.ts` and `prebuilts.ts`. For a task-oriented walkthrough see [Multiturn Simulation workflow](../workflows/multiturn-simulation.md); for the evaluators that consume the result see [Trajectory Evaluators](trajectory-evaluators.md).

## Entrypoints

| Language | Entrypoint | Notes |
| --- | --- | --- |
| Python | `run_multiturn_simulation` | Sync; app, user, stopping condition and evaluators are plain callables. |
| Python | `run_multiturn_simulation_async` | Async twin; awaits user, app, stopping condition and evaluators. A sync (non-coroutine) app is still accepted by the wrapper. |
| TypeScript | `runMultiturnSimulation` | Single async function; takes one params object (`app`, `user`, `maxTurns`, `trajectoryEvaluators`, `stoppingCondition`, `referenceOutputs`, `threadId`). |
| Python | `create_llm_simulated_user`, `create_async_llm_simulated_user` | LLM-backed user factories. |
| TypeScript | `createLLMSimulatedUser` | LLM-backed user factory. |

Both runners return a `MultiturnSimulationResult` holding the final `trajectory` and the collected evaluator results (`evaluator_results` in Python, `evaluatorResults` in TypeScript).

## Required arguments and validation

Either `max_turns` (`maxTurns`) or `stopping_condition` (`stoppingCondition`) must be supplied. If both are missing the runner raises `ValueError` / `Error` ("At least one of max_turns or stopping_condition must be provided") before doing any work. When both are supplied, whichever fires first ends the loop. If `thread_id` is omitted, a random uuid4 is generated.

## The turn loop

Each iteration is one "turn": the simulated user speaks, then the app answers. The loop is structurally identical in all three runners.

```mermaid
flowchart TD
    A["start: turn_counter = 0, empty trajectory"] --> B{"max_turns reached?"}
    B -- yes --> H["run trajectory evaluators"]
    B -- no --> C["call simulated user with trajectory and turn_counter"]
    C --> D["coerce, strip blocks, assign id, reduce into trajectory"]
    D --> E["call app with the user message"]
    E --> F["coerce, strip blocks, assign id, turn_counter += 1, reduce"]
    F --> G{"stopping_condition true?"}
    G -- yes --> H
    G -- no --> B
    H --> I["return trajectory and evaluator results"]
```

The diagram shows the order of operations in one simulation run.

Key ordering facts:

- The `max_turns` check happens at the top of the loop, before the user is called; the `stopping_condition` check happens at the bottom, after the app has replied and the counter has been incremented. A stopping condition therefore never fires before the first full user/app exchange, and the stop check sees `turn_counter` equal to the number of completed turns.
- The user is called with the current trajectory (a list of OpenAI-style messages) and the pre-increment `turn_counter` (0 on the first call). The app receives only the single new user message (`inputs`) plus the `thread_id`, not the whole trajectory. Apps that need history must keep it themselves, typically keyed by `thread_id` (the tests use a dict of histories or a LangGraph agent with a `MemorySaver` checkpointer).
- In Python the wrapper passes `thread_id` as a keyword to both app and user (`app(inputs, thread_id=...)`, and the user additionally receives `turn_counter=`). The stopping condition is called as `stopping_condition(trajectory, turn_counter=...)` without `thread_id`, so Python conditions should accept `**kwargs`. In TypeScript every callback receives a single params object; `threadId` is injected into the app, user and stopping condition.
- The app and user are each wrapped with LangSmith `traceable` under run names `app` and `simulated_user`, and the whole run is traced as `multiturn_simulator` (Python) or `multiturn_simulation` (TypeScript). See [LangSmith integration](../integrations/langsmith.md). In TypeScript the outer `traceable` is created inside the call "to avoid side effects" at import time.

## Message normalization and the trajectory reducer

Every message produced by the user or the app passes through `_coerce_and_assign_id_to_message` (`_coerceAndAssignIdToMessage`), which does three things in order:

1. Converts LangChain `BaseMessage` objects, dicts, or OpenAI-style messages into a Chat Completions message via `_convert_to_openai_message` (see [Messages and Attachments](../concepts/messages-and-attachments.md)).
2. Strips unsupported content blocks (below).
3. If the message has no `id`, assigns a fresh `uuid4` string.

**Unsupported block stripping.** Responses-API models can return content blocks such as `reasoning` and `function_call` that the Chat Completions API rejects. `_strip_unsupported_blocks` only touches list-valued `content` and keeps blocks whose `type` is one of `text`, `image_url`, `input_audio`, `refusal`, `audio`, or `file` (non-dict blocks are kept as-is). If every block is removed the content becomes the empty string `""`. Messages with no removed blocks are returned unchanged (same object). Tool calls survive because they live in the separate `tool_calls` field, not in `content`. `python/tests/simulators/test_reasoning_blocks.py` pins this: reasoning blocks vanish from both the returned trajectory and the trajectory passed to the stopping condition; a reasoning-only reply with a tool call becomes `content == ""` with `tool_calls` intact; `function_call` blocks are dropped while `tool_calls[0]["id"]` is preserved; and plain messages are returned equal to their input.

**The reducer.** `_trajectory_reducer` normalizes an update with `_normalize_to_openai_messages_list` (accepts a single message, a list, or a dict with a `messages` key; anything else raises "Received unexpected trajectory update from 'user'/'app'") and merges it into the running trajectory. The merge keeps the left (existing) messages, indexes them by `id`, and appends a right-hand message only if its `id` is not already present. This id-based dedup is what allows an app backed by a stateful agent to return the whole conversation (or a message that was already echoed) without duplicating turns, while new messages (including tool messages and tool-calling assistant messages) are appended in order. The reducer also stores `turn_counter` alongside the trajectory; that key is deleted before the evaluators run, so it never reaches them.

Because the runner assigns ids before calling the reducer, the message it passes to the app and the message stored in the trajectory share the same id, and re-coercion during later merges leaves ids unchanged.

## Simulated users

`user` accepts either a callable or a list.

### Static users

If `user` is a list of strings or messages, the runner builds `_create_static_simulated_user`. Response `i` is used for turn `i` (indexed by the pre-increment turn counter), so the list acts as a script. A string becomes `{"role": "user", "content": ..., "id": uuid4}`; a message object is passed through (TypeScript additionally coerces it). If the turn counter reaches `len(static_responses)` the user raises `ValueError`: "Number of conversation turns is greater than the number of static user responses". Consequently a static list needs at least as many entries as the number of turns that will run. `test_multiturn_preset_responses_async` runs 5 turns against 5 scripted responses and checks the user messages land at trajectory positions 2, 4, 6, 8 after filtering internal messages.

### LLM simulated users

`create_llm_simulated_user` (sync), `create_async_llm_simulated_user` and `createLLMSimulatedUser` build a callable that asks a chat model to play the user.

- **Configuration:** exactly one of `model` (a provider-prefixed name such as `openai:...`, resolved with `init_chat_model` / `initChatModel`) or `client` (a LangChain `BaseChatModel`) is required; neither or both raises an error. In Python the model is initialized once at factory time; in TypeScript, when `model` is used, `initChatModel` is called on every simulator invocation.
- **`fixed_responses`:** while `turn_counter < len(fixed_responses)` the simulator returns the fixed response (strings become user messages with a uuid) without calling the model; after that it falls back to the LLM. This is the usual way to pin an opening message and then let the model improvise.
- **Role flipping:** the model is playing the *user*, so from its viewpoint the app is the conversational partner. The simulator walks the trajectory, converts each message, and flips roles: trajectory `user` messages become `assistant`, and trajectory `assistant` messages without tool calls become `user`. A system prompt (`system`) is prepended. `_is_internal_message` skips everything that is not a plain conversational turn: any role other than `user`/`assistant` (such as `tool` or `system`) and any assistant message that has `tool_calls`. The TypeScript version only prepends the system message if `system` is truthy; Python always prepends it.
- **Bootstrapping:** if no messages remain after filtering (first turn with no fixed response), a synthetic user prompt "Generate an initial query to start a conversation based on your instructions. Do not respond with other text." is used so the model has something to answer. (The async Python variant omits the "Do not respond with other text." sentence.)
- **Output:** the model reply is returned as `{"role": "user", "content": response.content, "id": response.id}`, so the model's own message id is reused as the trajectory id.

The async factory differs only by using `client.ainvoke`; it must be paired with `run_multiturn_simulation_async`, whose wrapper awaits the user.

## Evaluator invocation and error handling

After the loop ends, `turn_counter` is removed from the reduced trajectory and each trajectory evaluator is called as `evaluator(outputs=trajectory, reference_outputs=reference_outputs)` (`outputs` / `referenceOutputs` in TypeScript). A list result is flattened into the results; a single result is appended. The async runner awaits each evaluator.

Each evaluator call is wrapped in a `try/except`. Exceptions are **printed, not raised**: Python does `print(f"Error in trajectory evaluator {trajectory_evaluator}: {e}")`, and TypeScript calls `console.error`. The failing evaluator simply contributes no result and the run still returns the trajectory and the other evaluators' results. Callers should therefore not assume `evaluator_results` has one entry per evaluator (for example `res["evaluator_results"][0]` as in the tests assumes a successful judge). Note that errors raised by the app, user, or stopping condition are *not* swallowed; they propagate out of the runner, as do the static-user exhaustion and invalid-update errors.

## Design notes and extension points

- The `user` and `app` contracts are intentionally small: any callable returning a message, `BaseMessage`, list, or `{"messages": [...]}` dict works, so LangGraph agents, raw OpenAI clients, or remote LangGraph servers can be adapted with a thin function (all three appear in `python/tests/simulators/test_multiturn.py`).
- A `stopping_condition` can itself be an LLM call over the trajectory (`test_multiturn_stopping_condition_async` asks a model whether a refund was granted and stops early, with `max_turns` as a safety cap).
- Python docstrings state that extra fields may be passed between app and user through the trajectory dict; in practice the reduced state only retains the merged `trajectory` and `turn_counter`.
- Python and TypeScript differ in small ways: TypeScript has no separate async runner, passes object-style params, and gives `stoppingCondition` a `threadId`; Python exposes sync and async pairs and calls the stopping condition with only the trajectory and `turn_counter`.
- Most tests in `test_multiturn.py` are LangSmith-marked integration tests that call real models; only `test_reasoning_blocks.py` exercises the reducer logic offline, using a lambda app and a stopping condition that returns `True`.
