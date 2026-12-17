# Working with Cedar

Choose a model showing Chat and tools. Use Manual while learning what your model can do. Try these examples one at a time.

- Open Chrome.
- Look up Python packaging tutorials in Brave.
- Which windows are open?
- List files in my workspace.
- Write a short README in notes.md.

Search opens results. A browser launch does not prove the page loaded. A Manual approval executes the queued action. Send a follow-up to continue if necessary. The model receives at most four tool rounds and three calls per round. It may still misunderstand a request.

## Context

Cedar uses recent messages, a rolling summary generated in the background, and saved facts. SQLite FTS5 ranks earlier excerpts in this conversation by keyword relevance. Without FTS5 the remaining memory layers still work. Context is capped at 6000 characters before model instructions, skill notes and tool results. Keyword search can miss synonyms. It is not semantic search.

Open Settings and expand Memory to suggest facts. Review each before approving it for use across conversations. Forget removes a saved fact from future shared context. It does not erase existing messages, proposals or summaries.

## Skills

Under Settings, expand Skills and tools. Enter a lowercase name such as code-review, select a reviewed Markdown file, and install. Click the skill name and type your request after the inserted prefix. For example

    /skill code-review Check this Python function for edge cases.

A note may contain up to 8192 bytes of UTF-8 text. Reusing a name is blocked. Remove a note before replacing it. Notes provide guidance for one request. They cannot add functions or grant OS permissions. Examples live in skills. Only install notes you trust.

## Troubleshooting

Use Refresh models after starting Ollama. Run ollama list to inspect installed tags. Use ollama ps during generation to see processor use. The file data/model.txt records the selected tag. If another instance owns port 8080, close it before starting this one. Use stop-local-ai.ps1 to stop the server started by this version. Ollama remains available to other apps.
