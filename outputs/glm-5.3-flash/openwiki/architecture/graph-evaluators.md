---
type: reference
title: Graph Evaluators (Python, Experimental)
description: The experimental openevals.graph module — reference-based dataflow nodes (code, LLM, and DecisionModel), construction-time graph validation with dependency-ordered execution, and adaptation of a node's outputs into a LangSmith evaluator.
tags: [evaluators, graphs, dataflow, llm-as-judge, decision-models, langsmith, python, experimental]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-22T09:30:22.580Z
sources:
  - id: openwiki-source-726d6d24e8914878662e4ff7
    resource: repo://python/openevals/__init__.py
  - id: openwiki-source-cb1c4dac8e80e65446606006
    resource: repo://python/openevals/graph/__init__.py
  - id: openwiki-source-424ce989937a1f0807026789
    resource: repo://python/openevals/utils.py
  - id: openwiki-source-e8ccc4222c6775a30580b26e
    resource: repo://python/pyproject.toml
generated: { by: "openwiki/0.9.0", at: "2026-11-22T09:30:22.580Z" }
---

# Graph Evaluators (Python, Experimental)

`openevals.graph` builds evaluators as a small dataflow graph instead of a single
factory closure. You declare nodes — plain Python functions, LLM calls, or decision-model
calls — wire them together with path references such as `Run.outputs.answer` or
`correctness.score`, and a `Graph` object validates the wiring, computes a dependency
order, executes the nodes under LangSmith tracing, and can expose any node's outputs as a
LangSmith evaluator. The module docstring states the contract plainly:
*"Evaluators built as a graph of nodes. Experimental."*

## Status and boundaries

Everything on this page lives in one file, `python/openevals/graph/__init__.py`
(roughly 300 lines). The module is deliberately fringe infrastructure:

- **Experimental.** Marked experimental in the module docstring. Nothing in the package
  README and nothing in `python/tests/` imports or exercises it, so there is no test or
  documentation contract pinning its behavior.
- **Python-only.** There is no counterpart in `js/src/`; the JS package
  (`js/src/index.ts`) exports only the exact/string/json/code/trajectory/simulator
  surfaces.
- **Not part of the public package exports.** `python/openevals/__init__.py` exports only
  the exact, LLM, and trajectory factory functions. The graph module is reachable only
  through an explicit `from openevals.graph import ...` (or `import openevals.graph`).
- **Packaged, but self-contained.** The setuptools config includes `openevals*`, so the
  submodule ships in the wheel; it works from an installed `openevals` with no extra
  dependencies except the optional `typesafe` extra (see
  [DecisionModel nodes](#decisionmodel-nodes-decisionmodel) below).
- **Change risk profile.** Because nothing outside the module depends on it, changes here
  are lower risk for the project — but they must not break the main package. The main
  package never imports the module, so its import surface is unaffected. The module's own
  eager imports (`langchain_core.decisions`, `langsmith.traceable`) resolve from the base
  dependency set, while `init_chat_model` is imported lazily inside `LLM._run`, so merely
  importing `openevals.graph` does not initialize any chat-model stack.

## An illustrative graph

```python
from openevals.graph import Graph, LLM, Run, node

helpfulness = LLM(
    model="openai:gpt-4o-mini",
    name="helpfulness",
    prompt="Question: {{question}}\nAnswer: {{answer}}\n\nScore helpfulness from 0 to 1.",
    inputs={"question": Run.inputs.question, "answer": Run.outputs.answer},
    feedback_key="helpfulness",
)

def summary(helpfulness):  # the parameter name binds to the LLM node above
    return {"verdict": "pass" if helpfulness["helpfulness"] >= 0.5 else "fail"}

graph = Graph([helpfulness, node(summary)])
evaluate_helpfulness = graph.as_evaluator(helpfulness)
```

`summary`'s parameter binds to the module-level `helpfulness` node through the function's
globals; `Graph([...])` validates that binding at construction time, before any model is
called. Passing `graph.as_evaluator(helpfulness)` to LangSmith's `evaluate()` runs the
whole graph per example and reports the `helpfulness` node's score as feedback.

## References: paths into the context and into node outputs

The wiring vocabulary of the module is `_Ref`, a lazily-built path object. Four module
singletons root paths in the evaluation context — `Run`, `Thread`, `Trajectory`, and
`Example` — and a fifth pseudo-root, `ctx`, names the raw context object itself:

| Root | Resolves against |
| --- | --- |
| `Run` | the evaluated run, `ctx.run` |
| `Thread` | `ctx.thread` |
| `Trajectory` | `ctx.trajectory` |
| `Example` | `ctx.example` |
| `ctx` | the raw context object, passed through un-normalized |
| any node instance | that node's already-computed outputs from the current execution |

Attribute access extends the path (`Run.outputs.answer` is a `_Ref` with path
`["outputs", "answer"]`), and attribute names starting with `_` raise `AttributeError`
so the reference machinery cannot be mistaken for a path. At run time, `_Ref._resolve`
checks whether the root is a node with computed outputs first (the execution's `results`
dict) and otherwise falls back to the context, then walks the remaining path segments by
key lookup. Because the graph's ordering (below) guarantees a node's sources run before
it, a node-rooted reference can never dangle.

Context values are normalized so the same path expression works against both shapes
LangSmith uses: it passes `Run` and `Example` objects to local evaluators but plain dicts
to uploaded ones. `_context` calls `.model_dump()` when the value supports it and
recursively wraps dicts and lists in `_Mapping`, a `dict` subclass whose keys also read
as attributes — so `Run.outputs.answer` attribute chains work on dict data. `ctx` is the
exception: it is returned raw, giving code nodes an escape hatch to whatever the caller
passed.

## Nodes

All node types share a `_Node` base carrying a name, an optional set of declared outputs
(`_outputs`), a LangSmith run type (`"chain"` for code nodes, `"llm"` for model nodes),
attribute-style output references, and a traced run wrapper. Accessing
`some_node.anything` builds a `_Ref` rooted at that node, which is how one node consumes
another's declared outputs. Constructor keyword arguments that are not part of the API
are accepted and ignored (`**_`), so wrapping helpers can pass through options.

### Code nodes: `node()`

`node(fn)` wraps a plain function into a code node named after `fn.__name__`. Its inputs
are **inferred from the function signature**, which is the module's main ergonomic trick:

1. Parameters with defaults are options, not inputs — Python fills them in and the graph
   does not wire them.
2. Parameters annotated with the context singletons (`run: Run`, `example: Example`, ...)
   or simply named after a context root (`run`, `thread`, `trajectory`, `example`, `ctx`)
   read the evaluation context (`ctx` receiving the raw context object).
3. Any other parameter name reads another node's outputs: the wrapper consults the
   function's module globals for a node object bound to that name (this is how the
   `summary(helpfulness)` example above works), falling back to the bare name, which the
   graph then validates against the listed nodes and context names.

The resolved values are passed to the function as keyword arguments, so a code node's
return value — typically a dict — becomes its output set.

### LLM nodes: `LLM`

An `LLM` node is the graph-native analog of an LLM-as-judge scorer (see
[LLM-as-Judge](llm-as-judge.md)):

- **Model.** The `model` string is turned into a chat model lazily at run time via
  `init_chat_model(model).with_structured_output(schema)`; the `langchain.chat_models`
  import happens inside `LLM._run`, not at module import.
- **Prompt.** A plain string (wrapped as a single user message) or a list of
  `(role, text)` tuples. `{{var}}` placeholders are replaced with the node's resolved
  inputs; a placeholder with no matching input keeps its literal `{{var}}` text rather
  than failing.
- **Inputs.** An explicit `inputs` dict mapping placeholder names to `_Ref` paths, such
  as `{"question": Run.inputs.question, "answer": Run.outputs.answer}` or
  `{"rubric": other_node.rubric}`.
- **Declared outputs.** With no `output_schema`, the node declares exactly one output,
  named after `feedback_key` (default `"score"`). A dict schema declares its
  `properties` keys; a TypedDict or Pydantic class declares its `__annotations__` keys.
- **Structured output.** With no `output_schema`, the node forces a structured-output
  schema titled `result` whose single required property is a **number** named after
  `feedback_key` — so the default shape of an LLM node's output is
  `{"score": <number>}`. A dict schema is retitled `result` if it lacks a title.
  Pydantic-class structured results are converted to plain dicts with `model_dump()`;
  TypedDict and dict schemas already yield dicts.

### DecisionModel nodes: `DecisionModel`

A `DecisionModel` node asks a decision model typed questions about its inputs and turns
each answer into an output. The module imports the decision vocabulary
(`BaseDecisionModel`, `Question`, `Score`, `Choice`, `Noul`) from
`langchain_core.decisions` at module import and re-exports `Score`, `Choice`, and `Noul`
in its `__all__` so authors can build `questions` dicts without extra imports. The
pyproject pins `langchain-core>=1.8.0` on Python 3.11+, which is the line that carries
the decisions API in the locked dependency set.

- **Model.** `model` is either a `BaseDecisionModel` instance, used as-is, or a
  `"typesafe:"`-prefixed name such as `typesafe:jev-latest`, resolved to a
  `langchain_typesafe.TypeSafeClassifier(model=name)`. Any other name form raises
  `ValueError` telling the caller to pass a `BaseDecisionModel`.
- **Optional dependency.** The `typesafe:` form needs the `langchain-typesafe` package.
  When the import fails, the node raises an `ImportError` pointing at
  `pip install "openevals[typesafe]"` — the optional dependency group declared in
  `python/pyproject.toml` as `typesafe = ["langchain-typesafe>=0.1.0; python_version >= '3.11'"]`,
  so the extra is Python 3.11+ only.
- **Outputs.** The node's declared outputs are exactly the question keys
  (`_outputs = set(questions)`).
- **Invocation.** `_run` invokes the decision model with
  `{"state": values, "questions": questions}` — the resolved inputs as `state` — and
  unpacks `response.answers` into a plain dict of
  `{question_key: getattr(answer, answer.type)}`, i.e. each typed answer object
  contributes the attribute named by its own type (`.score` for a score, `.choice` for a
  choice, and so on).

## `Graph`: validation, ordering, and execution

```mermaid
flowchart TD
    A["Graph(nodes)"] --> B{"Every source is a listed node or context name"}
    B -- "no" --> C["ValueError: name is not a context or a listed node"]
    B -- "yes" --> D{"Each ref path head declared in source node outputs"}
    D -- "no" --> E["ValueError: no output key in node outputs"]
    D -- "yes" --> F["place each node depth-first over its sources"]
    F --> G{"Node already on current path"}
    G -- "yes" --> H["ValueError: Graph has a cycle"]
    G -- "no" --> I["Append node after its sources to self.order"]
    I --> J["run walks self.order with resolved inputs and traced runs"]
```

*Construction-time validation and ordering of a `Graph`; the run phase happens later.*

`Graph(nodes)` performs all validation eagerly in the constructor — the code comment is
explicit that this is "so a mistake fails before any model is called":

- **Unknown sources raise.** For every node, every input source must be a node in the
  list or one of the five context names (`run`, `thread`, `trajectory`, `example`,
  `ctx`); anything else raises `ValueError: '<name>' is not a context or a listed node`.
- **Output keys are checked against declared outputs.** For every input reference rooted
  at a node with a non-empty path, the first path segment must appear in that node's
  `_outputs`; otherwise the constructor raises
  `No output '<key>' in [...]`. This is what makes `feedback_key`, `output_schema`, and
  `questions` load-bearing: they define the contract later nodes are validated against.
- **Cycles raise.** Ordering is computed by a depth-first `place()` pass that appends
  each node to `self.order` only after its node sources; a node that reappears on the
  current path raises `ValueError: Graph([...]) has a cycle`. Nodes shared by several
  dependents (diamonds) are placed — and later executed — once.

`Graph.run(ctx=None, /, **context)` executes `self.order` strictly sequentially: the
context is taken as one positional object or built as a `SimpleNamespace` from keyword
arguments (`graph.run(run=run, example=example)`), and each node's
`_traced_run(ctx, results)` stores its outputs into the shared `results` dict keyed by
node instance. The final return value is that dict, so callers can read any node's
outputs, not just the evaluator-facing one.

Tracing is per node: `_traced_run` resolves the node's inputs **first** — so the trace
shows only what the node actually reads, not the whole context plus every earlier node's
outputs — then wraps `_run` in a `traceable` run named after the node with the node's run
type (`chain` for code nodes, `llm` for `LLM` and `DecisionModel` nodes) and a
`process_inputs` hook exposing the resolved inputs.

## Turning a node into a LangSmith evaluator

```mermaid
sequenceDiagram
    participant EV as LangSmith evaluate
    participant CL as evaluator closure
    participant GR as Graph run
    participant ND as target node
    EV->>CL: run and example
    CL->>GR: run whole graph with run and example context
    GR->>ND: traced run with resolved inputs
    ND-->>GR: outputs dict
    GR-->>CL: target node outputs
    CL-->>EV: score plus optional comment and key
```

*How `Graph.as_evaluator` adapts one node's outputs into LangSmith feedback; the whole
graph executes, then only the chosen node's outputs become feedback.*

`Graph.as_evaluator(node, *, key=None)` returns a callable
`evaluator(run, example=None)` shaped for LangSmith's evaluator protocol (see
[LangSmith](../integrations/langsmith.md)). It rejects nodes outside the graph
(`ValueError: as_evaluator needs a node in this graph`). When invoked, it runs the entire
graph with `run` and `example` as context and adapts the chosen node's outputs:

- If the outputs contain a `"score"` key, that value becomes the feedback score; if the
  node has exactly one output, that output becomes the score; otherwise it raises,
  telling the author to return a `'score'`.
- A `"comment"` output, when present, maps to the feedback comment.
- An explicit `key` argument is copied into the result as the feedback key; without it,
  the returned dict has no key, and per the method's docstring LangSmith names the
  feedback after the evaluator in LangSmith and after the node in local `evaluate()` —
  which works because the closure is renamed to the node's name
  (`evaluator.__name__ = node._name`).

This adaptation deliberately bypasses the package's shared evaluator machinery. Mainline
factories wrap scorers with `_run_evaluator_untyped` and return `EvaluatorResult`
objects stamped with `__ls_framework` / `__ls_evaluator` / `__ls_language` metadata and
test-case feedback logging (see
[Evaluator Pipeline](evaluator-pipeline.md)); graph evaluators instead return plain
`{"score", "comment", "key"}` dicts and rely on per-node `traceable` runs for tracing.
There is no multi-result dict contract, no metadata channel, and no async variant in
this module.

## Failure modes at a glance

| Failure | Cause |
| --- | --- |
| `'<name>' is not a context or a listed node` | A code-node parameter that is neither context-named/typed nor bound to a node reachable from the function's globals, or an `inputs` ref rooted at an unlisted node |
| `No output '<key>' in [...]` | A reference path's first segment is not declared by the source node's `_outputs` (set via `feedback_key`, `output_schema`, or `questions`) |
| `Graph([...]) has a cycle` | Nodes reference each other circularly |
| `as_evaluator needs a node in this graph` | `as_evaluator` called with a node that was not part of the `Graph` |
| `'<node>' returns [...] return a 'score'` | `as_evaluator` target has multiple outputs and no `score` key |
| `Unknown decision model ... pass a BaseDecisionModel` | `DecisionModel(model=...)` given a string without a `typesafe:` prefix |
| `typesafe: models need langchain-typesafe` | `typesafe:` model used without the optional extra (`pip install "openevals[typesafe]"`) |

All of the graph-structure failures fire at `Graph([...])` construction time, before any
model call; the decision-model and score-shape failures fire at run time.

## Relationship to the rest of openevals

- **[Evaluator Pipeline](evaluator-pipeline.md)** — the shared factory/scorer/result
  contract that mainline evaluators use and this module intentionally does not.
- **[LLM-as-Judge](llm-as-judge.md)** — the single-shot factory whose scorer role the
  `LLM` node reproduces in graph form, without that factory's few-shot, system-prompt,
  continuous/choices, or `structured_output_kwargs` scaffolding.
- **[LangSmith](../integrations/langsmith.md)** — the tracing and evaluation integration
  the module targets: per-node `traceable` runs plus `as_evaluator` callables for
  `evaluate()`.
