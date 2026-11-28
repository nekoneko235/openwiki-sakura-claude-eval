---
type: workflow
title: "Workflow: Simulating a Conversation and Evaluating the Trajectory"
description: End-to-end flow of a multi-turn simulation in openevals. An app and a static or LLM-backed simulated user exchange messages, a reducer builds one trajectory, and trajectory matchers, LLM judges or conversation prompts score it. The flow also covers thread_id propagation and LangSmith traces.
tags: [multiturn, simulation, trajectory, workflow, llm-as-judge, conversation-prompts, thread-id, langsmith]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-22T07:28:42.307Z
sources:
  - id: openwiki-source-7cabe090296a92425b0401ed
    resource: repo://python/openevals/llm.py
  - id: openwiki-source-36f0b8448f7f5f6a1bb4d27d
    resource: repo://python/openevals/prompts/conversation/__init__.py
  - id: openwiki-source-bee175cf8ce2360f44f0d44c
    resource: repo://python/openevals/prompts/conversation/task_completion.py
  - id: openwiki-source-e910728dff03d7606b312c24
    resource: repo://python/openevals/prompts/conversation/user_satisfaction.py
  - id: openwiki-source-5183258802b8a4ebaf5c7dc1
    resource: repo://python/openevals/simulators/multiturn.py
  - id: openwiki-source-ac97fe654ea4a10ea8d66bb5
    resource: repo://python/openevals/simulators/prebuilts.py
  - id: openwiki-source-cc7fb9f584aca139cb62c72c
    resource: repo://python/openevals/trajectory/llm.py
  - id: openwiki-source-f8c736539f71844140201c8e
    resource: repo://python/tests/simulators/test_multiturn.py
  - id: openwiki-source-3b2a08fba35b0475a04f996a
    resource: repo://python/tests/test_trajectory_prompts.py
generated: { by: "openwiki/0.9.0", at: "2026-11-22T07:28:42.307Z" }
---

# Workflow: Simulating a Conversation and Evaluating the Trajectory

This page follows one simulation from setup to scores. You supply an **app** (the system under test) and a **user** (a script or an LLM persona). `run_multiturn_simulation` alternates user and app turns and merges every message into a single trajectory. After the loop it passes that trajectory to your **trajectory evaluators**. The component-level details are in [Multiturn Simulators](../architecture/multiturn-simulators.md), [Trajectory Evaluators](../architecture/trajectory-evaluators.md) and the [Prompt Library](../concepts/prompt-library.md). This page covers how they fit together, with Python names (`python/openevals/simulators/multiturn.py`, `prebuilts.py`). The TypeScript port, `runMultiturnSimulation` in `js/src/simulators/multiturn.ts`, follows the same shape.

## The pieces you assemble

| Role | What you provide | Typical choices |
| --- | --- | --- |
| `app` | A callable that receives the newest user message plus `thread_id` and returns a message, a list of messages, or a `{"messages": [...]}` dict. | A LangGraph agent with a checkpointer, a raw OpenAI client with your own history dict, or a remote LangGraph server call. |
| `user` | A callable, or a list of strings or messages. | A list is a fixed script. `create_llm_simulated_user` or `create_async_llm_simulated_user` gives an LLM persona, optionally with `fixed_responses` for pinned opening turns. |
| Stop rule | `max_turns`, `stopping_condition`, or both. | `max_turns` as a safety cap and an LLM-backed stopping condition for early exit. |
| Scorers | `trajectory_evaluators`, a list of callables taking `outputs=` and `reference_outputs=`. | `create_trajectory_match_evaluator`, `create_trajectory_llm_as_judge`, or `create_llm_as_judge` with a conversation prompt. |

If neither `max_turns` nor `stopping_condition` is given, the runner raises `ValueError` before doing any work. The sync runner expects sync callables. `run_multiturn_simulation_async` awaits the user, the app, the stopping condition and each evaluator, and it also tolerates a non-async app.

## End-to-end sequence

```mermaid
sequenceDiagram
    participant Caller as Test or script
    participant Sim as run_multiturn_simulation
    participant User as simulated_user
    participant App as app
    participant Red as trajectory reducer
    participant Eval as trajectory evaluators
    participant LS as LangSmith trace

    Caller->>Sim: app, user, max_turns, evaluators, thread_id
    Sim->>Sim: default thread_id to uuid4, wrap app and user
    loop each turn until max_turns or stop
        Sim->>User: trajectory, turn_counter, thread_id
        User-->>Sim: user message
        Sim->>Red: coerce, add id, merge as source user
        Sim->>App: user message, thread_id
        App-->>Sim: reply message
        Sim->>Red: coerce, add id, merge as source app
        Sim->>Sim: turn_counter + 1, call stopping_condition
    end
    Sim->>Eval: outputs=trajectory, reference_outputs
    Eval-->>Sim: EvaluatorResult or list
    Sim-->>Caller: trajectory and evaluator_results
    Note over Sim,LS: app, simulated_user and each evaluator run are child runs of multiturn_simulator
```

The sequence shows one run. The `Note` line shows how the work nests under one parent trace.

## Step by step

### 1. Setup and thread identity

The runner generates a `uuid4` `thread_id` if you did not pass one. It then wraps the app and the user with `_wrap` (`_awrap` in the async runner). Each wrapper is a LangSmith `@traceable` function named `app` or `simulated_user`, and it injects `thread_id=...` as a keyword argument on every call. The whole run is traced under the name `multiturn_simulator`.

`thread_id` is purely a value handed to your callables. The simulator does not use it to group traces itself, and it does not pass it to evaluators or to the stopping condition. In Python the stopping condition is called as `stopping_condition(trajectory, turn_counter=...)`, so it should accept `**kwargs`. In the tests, the app uses the value as the key into its own state. That state is a `history` dict in the raw-OpenAI tests, and `config={"configurable": {"thread_id": thread_id}}` for a LangGraph agent with a `MemorySaver`. Passing a fixed `thread_id` (for example `"1"`) makes runs share state, and a fresh `uuid4` isolates them. The remote-server test creates a LangGraph thread with the same id up front and then calls `client.runs.wait(thread_id, ...)`.

The app only ever receives the single newest user message, not the whole trajectory. Stateful apps must therefore rebuild history from `thread_id`, as the tests do.

### 2. The turn loop

Each turn is a user message followed by an app reply:

1. If `max_turns` is reached, the loop exits. This check is at the top of the loop.
2. The user is called with the current trajectory (a list of messages) and the pre-increment `turn_counter`.
3. The raw return value goes through `_coerce_and_assign_id_to_message`. It is converted to a Chat Completions message, content blocks that Chat Completions rejects are stripped, and a `uuid4` `id` is added if one is missing. The result is merged into the trajectory.
4. The app is called with that same message. Its reply gets the same coercion and is merged.
5. `turn_counter` is incremented, and then the optional `stopping_condition(trajectory, turn_counter=...)` is checked. It never fires before one full user and app exchange.

The reducer `_trajectory_reducer` normalizes each update (a single message, a list, or a dict with a `messages` key, otherwise `ValueError`). It then appends only messages whose `id` is not already in the trajectory. Because of this, a stateful agent can return its whole message history, or an already-seen message, without duplicating turns. New tool-calling assistant messages and tool results are appended in order. The stripping step removes blocks such as `reasoning` and `function_call` from message content, so the stored trajectory is valid input for Chat Completions models later. That matters for the LLM user, the judges and any LLM stopping condition. Tool calls remain on the separate `tool_calls` field.

### 3. Where the user's messages come from

- **Static list.** Entry `i` is used on turn `i`. A string becomes a user message, and a message dict is passed through. If the loop needs more turns than there are entries, the user raises `ValueError`, and that error propagates out of the runner.
- **LLM persona.** `create_llm_simulated_user(system=..., model=... or client=...)` requires exactly one of `model` and `client`. While `turn_counter < len(fixed_responses)` it returns the fixed response and makes no model call. After that it asks the model to play the user. It sends the trajectory with roles flipped, so that earlier `user` messages become `assistant` and plain `assistant` replies become `user`. Internal messages are skipped, meaning tool messages, system messages and assistant messages with tool calls (`_is_internal_message`). A system prompt is prepended. If nothing is left after filtering, a synthetic "generate an initial query" instruction is sent. The model's reply is returned as a user message that reuses the model response's `id`.

### 4. Finishing the loop and running evaluators

When the loop exits, the internal `turn_counter` is removed. Each evaluator is then called as `evaluator(outputs=trajectory, reference_outputs=reference_outputs)`. A list result is flattened into `evaluator_results`, and a single result is appended. The runner returns a `MultiturnSimulationResult` with `trajectory` and `evaluator_results`.

An exception inside an evaluator is caught and printed (`Error in trajectory evaluator ...`). It is not raised, so the failing evaluator adds no result. Errors from the app, the user or the stopping condition are not caught. Callers should not assume `evaluator_results` has one entry per evaluator.

## Choosing how to score the trajectory

All three scoring styles receive the same final trajectory as `outputs`. They differ in how they turn it into a judgment.

| Scorer | Input handling | Best for |
| --- | --- | --- |
| `create_trajectory_match_evaluator` | Compares tool calls against `reference_outputs`. It needs a reference trajectory and makes no model call. | Checking that an agent called the expected tools during the conversation. |
| `create_trajectory_llm_as_judge` | Normalizes `outputs` and `reference_outputs` with `_normalize_to_openai_messages_list`. It renders them as XML-style text via `_chat_completion_messages_to_string`. The default prompt is `TRAJECTORY_ACCURACY_PROMPT_WITH_REFERENCE`, and the default feedback key is `trajectory_accuracy`. | Judging whether a whole agent run was sensible, with or without a reference. |
| `create_llm_as_judge` with a conversation prompt | The message list is JSON-stringified into the prompt's `{outputs}` placeholder. | Judging conversation-level qualities, with no reference. |

Pitfalls specific to this workflow:

- The trajectory judge's default prompt expects a reference. With no `reference_outputs`, pass `prompt=TRAJECTORY_ACCURACY_PROMPT` explicitly. Otherwise the reference block renders empty.
- The trajectory is the complete message list, including tool-calling assistant messages and tool results, not only the visible user and assistant chat. Conversation prompts therefore see those messages too. Filter first if you want a clean transcript, as the preset-responses test does with `_is_internal_message`.
- Match evaluators inspect only tool calls (and, in strict mode, roles and message counts). The trajectory they receive includes every tool call the app made across all turns, so the reference must describe the whole conversation, not one turn.

### Conversation prompts

`openevals.prompts.conversation` exports eight prompts. Each one takes the transcript through `{outputs}`, wrapped in a `<conversation>` block. All are written for a whole human and AI conversation:

| Prompt | Question it answers |
| --- | --- |
| `TASK_COMPLETION_PROMPT` | Was every request the human made fully completed? |
| `USER_SATISFACTION_PROMPT` | Is the user satisfied by the end, with extra weight on the final message? |
| `AGENT_TONE_PROMPT` | Did the AI keep an appropriate and consistent tone? |
| `KNOWLEDGE_RETENTION_PROMPT` | Did the agent keep and correctly apply facts from earlier turns? |
| `WINS_PROMPT` | Did the user praise, thank or compliment the assistant? |
| `PERCEIVED_ERROR_PROMPT` | Does the user perceive that the agent made an error or is heading the wrong way? |
| `LANGUAGE_DETECTION_PROMPT` | What is the human's primary language? |
| `SUPPORT_INTENT_PROMPT` | What is the human's primary intent? |

Pair a prompt with `create_llm_as_judge(prompt=..., feedback_key=..., model=...)` and pass the resulting evaluator in `trajectory_evaluators`. Custom inline prompts work the same way: the tests use strings like `"Based on the below conversation, was the user satisfied?\n{outputs}"`.

## Example wiring

```python
from openevals.simulators import run_multiturn_simulation, create_llm_simulated_user
from openevals.llm import create_llm_as_judge
from openevals.prompts.conversation import USER_SATISFACTION_PROMPT

user = create_llm_simulated_user(
    system="You are an angry customer who wants a refund.",
    model="openai:...",
    fixed_responses=["I want a refund right now!"],   # pinned opener, LLM afterwards
)
judge = create_llm_as_judge(
    prompt=USER_SATISFACTION_PROMPT,
    feedback_key="user_satisfaction",
    model="openai:...",
)
res = run_multiturn_simulation(
    app=my_app,                     # def my_app(inputs, *, thread_id): ...
    user=user,
    max_turns=3,
    trajectory_evaluators=[judge],
    thread_id="refund-1",
)
res["evaluator_results"][0]["score"]
```

## LangSmith traces and feedback

The run is traced in LangSmith under the `multiturn_simulator` name. The `app` and `simulated_user` wrappers appear as named child runs. Evaluators are called inside the traced runner, so each evaluator run appears under the same simulation trace. They use the shared evaluator wrapper that records the run name and `feedback_key`. See [LangSmith Integration](../integrations/langsmith.md). Inside a `@pytest.mark.langsmith` test, the evaluator calls also log feedback. The tests then call `t.log_outputs(res)` to attach the result (trajectory plus evaluator results) to the test case. The runner sets no `thread_id` trace metadata of its own. The wrappers add `thread_id` inside the traced function, so it reaches your callables but is not recorded as a wrapper input. A caller-supplied `thread_id` is recorded as an input of the outer `multiturn_simulator` run, because it is a keyword argument of the traced function.

## Testing and operations

- `python/tests/simulators/test_multiturn.py` holds integration tests that call real models. Each one is marked `@pytest.mark.langsmith`. The refusing agent should be judged not satisfied. The agreeable agent should be judged satisfied. A preset-responses test checks that user messages land at positions 2, 4, 6 and 8 of the filtered trajectory. A stopping-condition test uses an LLM that detects "refund granted" and asserts that the trajectory is shorter than twenty messages. One test targets a remote LangGraph server and is skipped unless `CHAT_LANGCHAIN_API_KEY` and `CHAT_LANGCHAIN_ENDPOINT` are set.
- `python/tests/test_trajectory_prompts.py` exercises the conversation prompts through `create_llm_as_judge` on small hand-written conversations that carry a ground-truth label.
- Costs and latency scale as `max_turns` times (user model call + app call) plus one call per judge and per LLM stopping check. Keep `max_turns` as a safety cap even when a stopping condition exists.
- A static script shorter than `max_turns`, a malformed app return value, or an app that raises will abort the run instead of producing partial results.

## Extension points

- Any callable returning a message (or list, or `{"messages": ...}`) can be an app or a user. This includes a hand-rolled persona with custom role handling.
- A `stopping_condition` can be any function of the trajectory, including an LLM classifier.
- Custom evaluators need only accept `outputs` and `reference_outputs` keyword arguments and return an `EvaluatorResult` or a list of them.
