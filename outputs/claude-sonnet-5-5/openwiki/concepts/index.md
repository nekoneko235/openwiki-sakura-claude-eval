# Files

- [Message, Trajectory and Attachment Normalization](messages-and-attachments.md) - How OpenEvals converts LangChain messages, dicts and OpenAI-format messages into ChatCompletionMessage lists, stringifies prompt parameters, turns multimodal attachments (image, PDF, audio) into content blocks, and normalizes those blocks per provider before judging.
- [Prebuilt Prompt Library](prompt-library.md) - Catalog and conventions of the prebuilt judge prompts shipped with openevals, grouped into quality, rag, safety, security, trajectory, conversation, image and voice, and how they plug into create_llm_as_judge through placeholders such as {inputs}, {outputs}, {reference_outputs}, {context} and {attachments}. Python and TypeScript keep mirrored copies.
