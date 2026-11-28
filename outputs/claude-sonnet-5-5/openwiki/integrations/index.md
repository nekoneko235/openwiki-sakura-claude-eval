# Files

- [E2B Sandbox Integration](e2b-sandbox.md) - How OpenEvals runs Python Pyright checks, TypeScript type checks and code execution inside E2B code-interpreter sandboxes, including the optional extra, the OpenEvalsPython template, env vars, and project-directory handling.
- [LangSmith Integration](langsmith.md) - How openevals evaluators trace themselves with LangSmith's traceable, stamp run-tree metadata (__ls_framework, __ls_evaluator, __ls_language), emit feedback keys that work with langsmith evaluate, pytest and vitest/jest, and propagate source_run_id.
- [Model Provider Integrations](model-providers.md) - How openevals obtains judge models and embeddings. It covers LangChain model strings, BaseChatModel instances, raw OpenAI clients (ModelClient), structured-output options, embedding similarity, and the env vars and quirks that matter in tests and CI.
