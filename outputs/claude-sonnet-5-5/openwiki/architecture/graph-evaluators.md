---
type: architecture
title: Graph Evaluators (Experimental, Python)
description: How the experimental Python-only openevals.graph module declares evaluators as a dependency graph of code, LLM and DecisionModel nodes, resolves context references such as Run.outputs.answer, and executes the graph as a LangSmith evaluator.
tags: [graph, experimental, python, evaluators, langsmith, decision-model, langchain-core]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-22T07:28:42.307Z
sources:
  - id: openwiki-source-cb1c4dac8e80e65446606006
    resource: repo://python/openevals/graph/__init__.py
  - id: openwiki-source-e8ccc4222c6775a30580b26e
    resource: repo://python/pyproject.toml
generated: { by: "openwiki/0.9.0", at: "2026-11-22T07:28:42.307Z" }
---

# Graph Evaluators (Experimental, Python)

`python/openevals/graph/__init__.py` is a single-file module whose docstring reads "Evaluators built as a graph of nodes. Experimental." It lets you compose an evaluator from several steps. Each step is a plain Python function, a prompted LLM call, or a typed-question decision model. Steps read the evaluated context (run, example, and so on) or earlier steps' outputs. A `Graph` orders the steps, runs them, and can wrap one node as a LangSmith-style evaluator function.

It sits beside the main evaluator factories described in [Evaluator Core](./evaluator-core.md). Those are `create_llm_as_judge` and related functions. It does not build on them. The module imports only `langchain_core.decisions`, `langsmith.traceable`, and, lazily, `langchain.chat_models.init_chat_model`. For where it sits in the repository, see [Repository Layout](./repository-layout.md).

## Status and caveats

- **Experimental.** The docstring says so, and nothing documents API stability.
- **Python only.** A glob for `graph*` under `/js/src` found no JavaScript counterpart.
- **No dedicated tests found.** Nothing under `python/tests` imports `Graph` or `openevals.graph`, and no other file references `openevals.graph`. Behavior is defined by the source alone.
- **Dependency floor.** `langchain_core.decisions` (`BaseDecisionModel`, `Choice`, `Noul`, `Question`, `Score`) is imported at module top level. `python/pyproject.toml` pins `langchain-core>=1.8.0` only for Python 3.11 and later. Importing the module in other environments is therefore likely to fail. This is an inference from the pins, not something the code checks.
- Python 3.11 or later is also the only marker on the optional `typesafe` extra (`langchain-typesafe`), which `typesafe:` decision models need.

## Public surface

`__all__` exports `Run`, `Thread`, `Trajectory`, `Example`, `node`, `LLM`, `DecisionModel`, `Noul`, `Score`, `Choice`, and `Graph`. `Noul`, `Score` and `Choice` are re-exported from `langchain_core.decisions` as question types for `DecisionModel`. `Question` is imported and used for type hints but is not in `__all__`.

## Context references: `_Ref`

`Run`, `Thread`, `Trajectory` and `Example` are instances of `_Ref`, with the roots `"run"`, `"thread"`, `"trajectory"` and `"example"`. A `_Ref` stores a root and a tuple of path segments. Attribute access builds a longer path, so `Run.outputs.answer` is `_Ref("run", "outputs", "answer")`. Names starting with `_` raise `AttributeError`, so private attributes are never treated as paths.

A reference is resolved lazily with `_resolve(ctx, results)`:

1. If the root is already a key in `results`, the root is a node and its output is the starting value. Otherwise the root is a context name and the value comes from `_context(ctx, name)`.
2. Each path segment is applied with subscripting (`value[key]`).

`_context` handles three cases:

- The name `ctx` returns the whole context object.
- Other names are read with `getattr(ctx, name)`.
- Pydantic-style values (anything with `model_dump`) are dumped to dicts, which covers LangSmith `Run` and `Example` objects. Uploaded evaluators receive plain dicts instead. The comment in the source notes this difference.

The result then goes through `_readable`, which recursively wraps dicts in `_Mapping`, a dict whose keys also read as attributes. This is why code written against `run.outputs.answer` works with either dict form.

Every node also exposes `__getattr__`. `some_node.field` returns `_Ref(some_node, "field")`, which is how one node's output is passed into another node's `inputs`.

## Node types

All nodes derive from `_Node`. The base class provides `_sources()` (pairs of input name and root), `_values()` (resolves inputs), and `_traced_run()`. `_traced_run` resolves inputs first and then calls the node's `_run` through `langsmith.traceable`. The trace name is the node's `_name`, and the run type is `"chain"` or `"llm"`. `process_inputs` records only the resolved input values. The comment explains the reason: the trace shows what the node reads, not the whole context and every earlier output.

### Code nodes (`@node`)

`node` is a decorator, used bare or called. `node(fn)` returns a `_CodeNode`. `node(**options)` returns the `_CodeNode` class itself, so options are accepted but ignored. The node name is `fn.__name__`.

Inputs come from the function signature (`_CodeNode._sources`):

- Parameters with defaults are skipped, because Python fills them in.
- A parameter annotated with `Run`, `Thread`, `Trajectory` or `Example` reads that context root.
- A parameter named `run`, `thread`, `trajectory`, `example` or `ctx` reads that context name.
- Any other parameter name is looked up in the function's module globals. If it names a node there, it reads that node's output. Otherwise the raw name is kept and `Graph` construction later fails.

Code nodes have no declared output keys (`_outputs` is `None`). Their output can be any value, and path validation is not applied to them.

### `LLM`

`LLM(model=..., prompt=..., inputs=..., output_schema=..., feedback_key="score", name="LLM")` is a prompted structured-output call.

- `prompt` is either a string, treated as one `("user", text)` message, or a list of `(role, text)` tuples.
- `{{name}}` placeholders are replaced from the resolved inputs. A placeholder with no matching input stays as literal text.
- At run time, `init_chat_model(model)` is called and `.with_structured_output(schema).invoke(messages)` produces the result. Pydantic results are converted with `model_dump`.
- With no `output_schema`, the schema is an object with a single numeric property named `feedback_key`, and that property is required.
- Declared output keys are `{feedback_key}`, the `properties` of a dict schema, or the `__annotations__` of a TypedDict or Pydantic class.
- Dict schemas get a default `"title": "result"` when they don't set one.

### `DecisionModel`

`DecisionModel(model=..., questions={...}, inputs=..., name="DecisionModel")` asks typed questions about its inputs. `questions` maps each output key to a `Question` such as `Score`, `Choice` or `Noul`. The output keys are exactly the question names.

`model` is either a `BaseDecisionModel` instance or a string. For strings, the part before the first colon is the provider:

- Only `typesafe` is accepted, as in `typesafe:jev-latest`. Anything else raises `ValueError` telling the caller to pass a `BaseDecisionModel`.
- A `typesafe` model lazily imports `langchain_typesafe.TypeSafeClassifier`. If the package is missing, an `ImportError` points to `pip install "openevals[typesafe]"`.

Running it calls `invoke({"state": values, "questions": self._questions})`. Each answer is unpacked with `getattr(answer, answer.type)`, so the node's output is a plain dict of answer values keyed by question name.

## Graph construction and execution

```mermaid
flowchart TD
    A["Graph(nodes)"] --> B["validate sources and output keys"]
    B --> C["depth-first place into self.order"]
    C --> D["run(ctx or keywords)"]
    D --> E["for each node in order"]
    E --> F["resolve inputs from ctx and results"]
    F --> G["traceable node run"]
    G --> H["results[node] = output"]
    H --> E
    H --> I["as_evaluator picks one node's output"]
```

The diagram shows validation at construction, dependency-ordered execution, and the evaluator adapter.

### Validation at construction

The constructor deliberately fails before any model is called. It checks that:

- Every input source is either a context name in `_CONTEXT_NAMES` (`run`, `thread`, `trajectory`, `example`, `ctx`) or a node in the supplied list. Otherwise it raises `ValueError("... is not a context or a listed node")`. Dependencies therefore must be listed explicitly.
- For `LLM` and `DecisionModel` inputs that reference a node with declared outputs, the first path segment must be one of those outputs. Otherwise it raises `ValueError("No output ... in [...]")`. Code nodes have no declared outputs, so references into them are not checked.

### Ordering

`place` is a recursive depth-first topological sort. It places a node's node-sources before the node itself and appends each node once to `self.order`. If a node appears in its own ancestor path, it raises `ValueError("Graph([...]) has a cycle")`. Order follows dependencies, with ties following the list order. Execution is sequential, with no parallelism.

### `Graph.run`

`run(ctx=None, /, **context)` builds the context. Either pass one object with `run`, `example` and similar attributes, or pass keywords, which become a `SimpleNamespace`. It then walks `self.order`, calling `_traced_run` for each node. It returns a dict keyed by node object, mapping to that node's output. A context name not supplied makes `getattr` raise `AttributeError` when a node reads it.

### `Graph.as_evaluator`

`as_evaluator(node, *, key=None)` returns a function `evaluator(run, example=None)`. It requires a node that is in the graph. Otherwise it raises `ValueError`.

- The function calls `self.run(run=run, example=example)`. Only `run` and `example` are supplied, so nodes reading `thread` or `trajectory` would fail with this adapter.
- The score is `outputs["score"]` if present. Otherwise, if the node has exactly one output, that value is used. Otherwise it raises `ValueError` asking the node to return a `score`.
- The returned dict is `{"score": ...}`, plus `comment` if the node output has one, and `key` if given.
- Without `key`, naming is left to LangSmith. The docstring says it names feedback after the evaluator in LangSmith and after the node in local `evaluate()`. The function's `__name__` is set to the node's `_name`.

Because the score is read with `"score" in outputs`, the output must be a mapping. A code node that returns a bare number would not satisfy that check. A code node used as the evaluator node should return a dict.

## Usage sketch

```python
from openevals.graph import Graph, LLM, Run, Example, node

judge = LLM(
    model="openai:gpt-4o-mini",
    prompt="Rate {{answer}} against {{reference}} from 0 to 1.",
    inputs={"answer": Run.outputs.answer, "reference": Example.outputs.answer},
)
graph = Graph([judge])
evaluator = graph.as_evaluator(judge, key="correctness")
```

The model name here is only an example. Anything `init_chat_model` accepts can be used.

## Extension points and change guidance

- A new node type subclasses `_Node` and supplies `_inputs` (a name-to-`_Ref` dict), `_name`, `_run_type`, `_outputs` (optional, for validation), and `_run(values)`. `Graph` only relies on `_sources()` and `_traced_run()`.
- New context roots must be added to `_CONTEXT_NAMES` and, if they need special handling, to `_context`. Otherwise `Graph` construction rejects them.
- `LLM` and `DecisionModel` accept and ignore extra keyword arguments (`**_`), as does the `node` decorator. A misspelled option therefore does not raise an error.
