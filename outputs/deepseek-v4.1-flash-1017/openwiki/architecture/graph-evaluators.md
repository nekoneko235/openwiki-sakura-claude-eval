---
type: architecture
title: "Graph Evaluators (Python, Experimental): Nodes, Refs, and Validation"
description: "The experimental Python-only DSL in openevals/graph that builds evaluators as a DAG of code, LLM, and decision-model nodes, validates it eagerly, traces each node, and adapts a terminal node into a LangSmith evaluator."
tags: [evaluators, python, graph, langsmith, experimental]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-22T06:35:55.214Z
sources:
  - id: openwiki-source-9069a5dd5fbb579fbd5470ce
    resource: repo://.github/workflows/integration_tests.yml
  - id: openwiki-source-0e0490f13c99adb166de7c53
    resource: repo://js/src/index.ts
  - id: openwiki-source-726d6d24e8914878662e4ff7
    resource: repo://python/openevals/__init__.py
  - id: openwiki-source-cb1c4dac8e80e65446606006
    resource: repo://python/openevals/graph/__init__.py
  - id: openwiki-source-424ce989937a1f0807026789
    resource: repo://python/openevals/utils.py
  - id: openwiki-source-e8ccc4222c6775a30580b26e
    resource: repo://python/pyproject.toml
  - id: openwiki-source-6009d5a10fe7ac5ba1588b08
    resource: repo://python/uv.lock
generated: { by: "openwiki/0.9.0", at: "2026-11-22T06:35:55.214Z" }
---

# Graph Evaluators (Python, Experimental)

`python/openevals/graph/__init__.py` is a single-module DSL for building evaluators as a
small directed acyclic graph instead of one monolithic judge call. A graph is a list of
nodes; each node declares which pieces of the evaluated context (`Run`, `Example`,
`Thread`, `Trajectory`) or which other nodes' outputs it reads. The graph then sorts the
nodes topologically, runs each one inside its own traced span, and can expose any node's
result as a LangSmith-compatible evaluator through `Graph.as_evaluator`.

```python
from openevals.graph import Example, Graph, LLM, Run, node

@node
def normalize(run):
    return {"answer": str(run.outputs.get("answer", "")).strip()}

judge = LLM(
    model="openai:gpt-4o",
    prompt="Question: {{question}}\nAnswer: {{answer}}",
    inputs={"question": Run.inputs.question, "answer": normalize.answer},
    feedback_key="correctness",
)

@node
def report(judge, example):
    return {"score": judge["correctness"]}

graph = Graph([judge, report, normalize])   # declared order need not be execution order
evaluator = graph.as_evaluator(report, key="correctness")
```

## Status and scope

Read this page as documentation of an in-progress surface, not a stable API:

- **Experimental.** The module's own docstring is `"""Evaluators built as a graph of nodes. Experimental."""`.
- **Python only.** The TypeScript package has no counterpart: `/js/src/index.ts` exports
  the evaluator factories, simulators, prompts, trajectory helpers, and types, and nothing
  graph-shaped. There is no parity obligation yet — see
  [Python/TypeScript Parity](parity-between-languages.md).
- **Not re-exported.** `openevals/__init__.py` re-exports only the exact-match, LLM-as-judge,
  and trajectory factories. You must import from `openevals.graph` explicitly, and nothing
  else in the package imports it.
- **Undocumented and untested.** Neither `/python/README.md` nor `/README.md` mentions the
  graph DSL, and no test module under `/python/tests` imports it. Treat every behavior on
  this page as source-verified but unpinned by tests (see [Verification gap](#verification-gap)).
- **Import cost.** The module imports `langchain_core.decisions`
  (`BaseDecisionModel`, `Choice`, `Noul`, `Question`, `Score`) and `langsmith.traceable` at
  import time, so the whole module fails to import if that `langchain_core` API is absent.
  Note the conditional pin: `langchain-core>=1.8.0` applies only to `python_version >= '3.11'`
  while `requires-python` is `>=3.10`, so on 3.10 the availability of `langchain_core.decisions`
  is *not* guaranteed by the dependency spec. Verify before relying on the DSL there.
- **Optional extra.** `typesafe:` decision-model names need `langchain-typesafe`, declared as
  the `typesafe` extra (`pip install "openevals[typesafe]"`, `langchain-typesafe>=0.1.0`, also
  gated on Python ≥3.11).

## Export surface

Everything the module advertises lives in one `__all__`:

| Export | Kind | Role |
| --- | --- | --- |
| `Run`, `Thread`, `Trajectory`, `Example` | `_Ref` singletons | Entry points for declaring context paths |
| `node` | decorator / factory | Wraps a function as a code node (`_CodeNode`) |
| `LLM` | node class | Structured-output chat-model node |
| `DecisionModel` | node class | Typed-question node backed by `BaseDecisionModel` |
| `Noul`, `Score`, `Choice` | re-exports | Answer types for `DecisionModel` questions |
| `Graph` | class | Validates, orders, runs, and adapts nodes |

## Context refs: `_Ref` and readable contexts

`Run`, `Thread`, `Trajectory`, and `Example` are module-level `_Ref` instances rooted at the
string names `"run"`, `"thread"`, `"trajectory"`, and `"example"`. Attribute access on a ref
appends a path segment rather than reading data, so `Run.outputs.answer` is simply
`_Ref(root="run", path=("outputs", "answer"))`. Any non-underscore attribute name is
accepted, which means typos are never caught at declaration time.

Resolution happens per node, per run, in `_Ref._resolve`:

1. If the root is a node that has already produced results, take `results[root]`.
2. Otherwise treat the root as context and call `_context(ctx, root)`.
3. Then walk the path with plain `value[key]` indexing.

`_context` is where the two LangSmith calling conventions are reconciled. LangSmith hands
local evaluators a `Run`/`Example` **object** but hands uploaded evaluators a **dict**, so the
helper calls `model_dump()` when the attribute is pydantic-like and then wraps every dict —
recursively, including dicts inside lists — in `_Mapping`, a `dict` subclass whose keys also
read as attributes. That is what makes `run.outputs.answer` and `example.outputs["answer"]`
both work against either shape.

The recognized context names are fixed: `{"run", "thread", "trajectory", "example", "ctx"}`.
`ctx` is special-cased to return the whole context object, but there is no exported ref
singleton for it, so only a function parameter can bind the raw context; `LLM` and
`DecisionModel` inputs cannot.

Because refs index with at least one path segment, every ref into a node must name a key that
the node actually returns (`normalize.answer` above). There is no "whole outputs" ref for
`inputs=` dicts — only code nodes receive a source node's entire output dict.

## Node kinds

Every node implements the same internal protocol: `_run(values)` computes the outputs,
`_sources()` yields `(parameter or input name, source)` pairs used for validation and
ordering, `_outputs` is the declared output-name set (`None` when unknown), `_name` is the
trace name, and `_run_type` is the LangSmith run type.

### Code nodes via `@node`

`node(fn)` returns `_CodeNode(fn)`; used bare as `@node` or called as `node(fn)`. The trace
name is the function's `__name__`, `_run_type` stays `"chain"`, and `_outputs` is `None`
(nothing is validated about what the function returns). Inputs are inferred from the
signature, in this order:

| Parameter shape | Bound to |
| --- | --- |
| Has a default value | Skipped — treated as an option Python fills in |
| Annotated with the `Run`/`Thread`/`Trajectory`/`Example` singleton (identity check) | That ref's root context |
| Named `run`, `thread`, `trajectory`, `example`, or `ctx` | That context value |
| Anything else | The value of the same name in the function's `__globals__`, falling back to the bare string |

The last rule is the node-to-node wiring mechanism, and it has two consequences worth
planning around. First, the lookup is on the function's module globals, so a node must be
reachable as a module-level name — closures and function-local node variables are not found,
and the graph then rejects the leftover string. Second, when the global *is* a node, the
parameter receives that node's whole outputs dict (not a sub-path).

A code node with no recognized inputs is still valid: `def report(): return {"score": 1.0}`
declares no sources and runs first.

### `LLM` nodes

`LLM` is a declarative structured-output judge. It takes `model` (passed to
`init_chat_model`), `prompt`, `inputs`, `output_schema`, `feedback_key` (default `"score"`),
and `name` (default `"LLM"`); `_run_type` is `"llm"`.

- **Inputs** are `dict[str, _Ref]`, so they can mix context paths and node paths:
  `{"answer": Run.outputs.answer, "verdict": prior_node.score}`.
- **Prompt** is either a string (wrapped as a single `user` message) or a list of
  `(role, content)` tuples. Placeholders use double braces — `{{answer}}` — and are filled
  from the *resolved input names* via `re.sub` on `\{\{(\w+)\}\}`. A placeholder with no
  matching input is left in the text verbatim rather than raising.
- **Outputs** are derived from the schema declaration at construction time:
  `output_schema=None` → `{feedback_key}`; a dict schema → `set(output_schema["properties"])`
  (a dict without a `properties` key raises `KeyError` right there); a pydantic model or
  `TypedDict` → `set(output_schema.__annotations__)`.
- **Execution** builds a default schema when none was given — an object with one required
  numeric property named after `feedback_key` — prepends `"title": "result"` to dict schemas
  (a caller-supplied title wins), then calls
  `init_chat_model(model).with_structured_output(schema).invoke(messages)`. Pydantic results
  are dumped with `model_dump()`; `TypedDict` and dict schemas already yield dicts. The
  import of `init_chat_model` is deferred into `_run` rather than done at module scope.

### `DecisionModel` nodes

`DecisionModel` asks a `BaseDecisionModel` a set of typed questions about its inputs. It
takes `model`, `questions` (`dict[str, Question]`), `inputs`, and `name` (default
`"DecisionModel"`); `_run_type` is `"llm"`.

- **Outputs** are exactly the question keys: `_outputs = set(questions)`, which makes
  `node.<question_key>` refs checkable at graph construction.
- **Model selection** accepts a `BaseDecisionModel` instance, or a `"provider:name"` string.
  Only `typesafe` is implemented: it imports `TypeSafeClassifier` from `langchain_typesafe`
  and constructs it with the suffix as the model name. Any other provider raises
  `ValueError(f"Unknown decision model {self._model!r}; pass a BaseDecisionModel")`, and a
  missing package raises `ImportError` that names the extra:
  `'typesafe: models need langchain-typesafe; install it with `pip install "openevals[typesafe]"`'`.
- **Execution** invokes the model with `{"state": values, "questions": self._questions}` and
  flattens `response.answers` into `{key: getattr(answer, answer.type)}` — the answer's own
  `type` attribute names the field holding the value.

Both `LLM` and `DecisionModel` (and `node`) accept and silently ignore extra keyword
arguments through a trailing `**_`, so a misspelled option is *not* an error — a real hazard
when editing an existing graph.

## Graph construction: eager validation and order

`Graph(nodes)` does all of its checking in `__init__`, before any model is called, in two
passes, then computes `self.order`. The three author-facing guardrails, by intent:

| Intent | Check | Error |
| --- | --- | --- |
| A node reads something that is neither a context nor in this graph | For each `(name, src)` in every node's `_sources()`: `src` must be in `nodes` or in `_CONTEXT_NAMES` | `ValueError(f"{name!r} is not a context or a listed node")` |
| A ref names an output the source node does not declare | For each `_Ref` in a node's `_inputs`: if its root node has non-`None` `_outputs`, the first path segment must be in that set | `ValueError(f"No output {ref._path[0]!r} in {sorted(keys)}")` |
| The graph is not acyclic | Recursive `place()` carries the current DFS path and re-enters a node already on it | `ValueError("Graph([...]) has a cycle")` |

The blind spots matter as much as the checks:

- Only the **first** path segment of an `inputs` ref is validated (`run.outputs.answer` has
  only `run` checked, and only when the root is a node). Deeper segments are resolved at run
  time with plain indexing and surface as `KeyError`/`TypeError`.
- Code nodes have `_outputs = None`, so any attribute ref into them passes construction.
- Context contents are never checked. A node reading `Thread.messages` builds fine and fails
  during the run, after earlier nodes may already have burned model calls.

Ordering is a depth-first placement in declared-list order: to place a node, each `_Node`
source is placed first (context refs contribute nothing), then the node is appended to
`self.order`. The result is a deterministic dependency-first ordering — memory of the declared
list order only breaks ties between independent nodes. Every listed node ends up in `order`,
including nodes nobody reads, so an unused node still executes and still costs a trace.

## Running a graph

`Graph.run(ctx=None, /, **context)` accepts the context either positionally, as one object
exposing the referenced attributes, or as keywords — `graph.run(run=run, example=example)` —
which are packed into a `SimpleNamespace`. It returns `{node: outputs}` keyed by node
identity, so callers can inspect every intermediate result, not just the terminal one.

Execution is synchronous and sequential over `self.order`, and each node runs inside its own
LangSmith span created by `_traced_run`. Two details of that span are deliberate:

- Inputs are resolved **before** `traceable` wraps the call, and `process_inputs` narrows the
  logged inputs to the resolved `values` dict. The trace therefore shows only what the node
  actually read, rather than the entire context and every earlier node's outputs.
- The decorated wrapper is built inside `_traced_run`, so each node invocation gets a fresh
  `traceable(...)` wrapper with `name=self._name` and `run_type=self._run_type`.

```mermaid
flowchart TD
    subgraph declared["Declared order: Graph([judge, report, normalize])"]
        d1["judge, LLM node"]
        d2["report, code node"]
        d3["normalize, code node"]
    end

    subgraph order["self.order after DFS placement"]
        o1["1. normalize"]
        o2["2. judge"]
        o3["3. report"]
    end

    ctx["evaluation context"]
    ctx -->|"run.outputs.answer"| o1
    o1 -->|"outputs dict, normalize.answer"| o2
    ctx -->|"run.inputs.question"| o2
    o2 -->|"outputs dict, judge.correctness"| o3
    ctx -->|"example.outputs"| o3

    o1 -.-> t1["traced run: name normalize, run_type chain"]
    o2 -.-> t2["traced run: name LLM, run_type llm"]
    o3 -.-> t3["traced run: name report, run_type chain"]
    o3 --> result["as_evaluator picks score"]
```

Declaring a node after the nodes that read it is legal; the DFS placement reorders execution
and emits one traced run per node in that computed order.

## Turning a node into an evaluator

`Graph.as_evaluator(node, *, key=None)` returns a plain synchronous callable with the
LangSmith evaluator signature `(run, example=None) -> dict`. It first asserts membership:
reporting a node that is not in `self.order` raises
`ValueError("as_evaluator needs a node in this graph")` — this also catches nodes that were
only ever referenced, never listed.

The returned evaluator runs the *whole* graph with `self.run(run=run, example=example)`, then
reduces the reported node's outputs to feedback:

1. If the outputs contain `"score"`, that value becomes the score.
2. Otherwise, if the node returns exactly one output, that value becomes the score.
3. Otherwise it raises
   `ValueError(f"{node._name!r} returns {sorted(outputs)}; return a 'score' to use it as the evaluator's result")`.

A `"comment"` key in the outputs is forwarded when present, and `key` is attached only when
the caller passed one. `evaluator.__name__` is set to the node's name, which keeps tracebacks
and LangSmith-displayed names meaningful.

```mermaid
flowchart TD
    call["evaluator(run, example)"] --> graphRun["graph.run(run=run, example=example)"]
    graphRun --> outs["outputs of the reported node"]
    outs --> hasScore{"has a score key"}
    hasScore -->|"yes"| takeScore["score from outputs"]
    hasScore -->|"no"| oneOut{"exactly one output"}
    oneOut -->|"yes"| takeOnly["score from the only value"]
    oneOut -->|"no"| fail["ValueError, return a score key"]
    takeScore --> build["result dict with score, optional comment, optional key"]
    takeOnly --> build
```

**Key naming.** Without `key=`, the feedback name is derived by the harness, not the graph.
The docstring records the split: LangSmith names the feedback after the evaluator, while a
local `evaluate()` run names it after `node`. Because the evaluator's `__name__` is the node
name, those defaults often coincide, but they are separate mechanisms — pass `key=` whenever a
stable feedback key matters for dashboards or comparisons, as the surrounding library always
does with its `feedback_key` arguments (see [Evaluator Runtime](evaluator-runtime.md)).

**What it deliberately skips.** `as_evaluator` does not route through `_run_evaluator`, so the
result is a bare `{"score", ...}` dict rather than an `EvaluatorResult`: no `metadata` or
`source_run_id`, no `__ls_framework`/`__ls_evaluator` stamping, no `_TEST_CASE` branch that
mirrors feedback via `trace_feedback`/`log_feedback`. Graph nodes are traced individually
instead. There is also no async variant.

**Context limitation.** Because the adapter only supplies `run` and `example`, any node that
reads `Thread` or `Trajectory` raises `AttributeError` when the graph is driven through
`as_evaluator`; such graphs must be executed via `graph.run(thread=..., trajectory=...)` with
a context object that provides those attributes.

## Extension points

The node protocol is the seam for new node kinds: subclass `_Node`, implement `_run(values)`,
override `_sources()` to declare dependencies (returning `_Node` instances for node
dependencies and context-name strings for context ones), and set `_outputs` so ref validation
can check declared outputs, plus `_name` and `_run_type` for the trace. Validation, ordering,
tracing, and `as_evaluator` are all generic over that protocol and need no change. A node kind
that cannot enumerate its outputs should leave `_outputs = None`, which disables the
"no output with that name" check for refs into it.

## Verification gap

There is currently **no automated coverage** of `openevals/graph`. CI's Python job validates
the package by running `uv run pytest tests` from `/python`, and no module under
`/python/tests` imports `openevals.graph` — so the validators, the topological sort, the
`process_inputs` trace filtering, and the `as_evaluator` score rule are all unexercised. Any
change here needs manual validation until tests exist. A minimal manual pass that covers the
contract:

1. Import the module and assert `__all__`; build the three-node example above and assert the
   computed `graph.order` differs from the declared list in the expected direction.
2. Trigger each guardrail and check the message *intent*: a parameter naming a non-context,
   non-listed global; `LLM(inputs={"x": other.bogus})` with `other` declaring `{"score"}`;
   and two code nodes whose parameters name each other.
3. Run the graph with a fake `SimpleNamespace` context and inspect that each `traceable` run
   logs only the resolved inputs.
4. Call `as_evaluator` on a multi-output node and on a `score`-only node, and confirm the
   resolve-then-raise behavior plus the default key difference between LangSmith and local
   `evaluate()`.

For how the rest of the library is tested, and why the graph module is the odd one out, see
[Test Strategy](../testing/test-strategy.md); for the judge machinery these nodes reuse, see
[LLM-as-Judge Internals](llm-as-judge.md).
