# Cedar

A Windows assistant powered by local Ollama chat models. The dashboard can answer questions, launch programs, search the web in a selected browser, inspect windows, type text, calculate and work with files in the workspace.

## Install

Use Windows, Python 3.12 on PATH and Ollama. Start Ollama first. Open PowerShell in the extracted project folder and run

    .\Install-Cedar.ps1 -WithRecommendedModel

This installs Python packages in .venv and requests Qwen3 4B Instruct 2507 Q4_K_M, about 2.5 GB. If you already have a local Ollama chat model, omit the switch. Downloading packages and models requires internet access. The scripts use the standard local Ollama port 11434 and Cedar uses 8080. Run one Cedar installation at a time.

The launcher generates a private key under data and opens a one-time sign-in link. On subsequent launches use

    .\Start-Cedar.ps1

If Cedar asks for a key or opens in a different browser, see [Sign in and troubleshoot access](docs/USER_GUIDE.md#sign-in).

For guided browsing, turn on **Browser** above the message box. See [Browser automation](docs/USER_GUIDE.md#browser-automation) for examples, privacy and limits.

Select the model from the top bar. Refresh models after installing a new one. The saved selection overrides the default model in config.json. If that model disappears Cedar tries the configured default and other installed chat models. Local models that lack reported tool support run in chat-only mode. Chat quality, speed, context limits and tool accuracy depend on your model. Model downloads are managed in Ollama.

## Controls

See [Windows automation](docs/USER_GUIDE.md#windows-automation) for laptop searches, saved tasks and software management. Manual asks before actions. Plan allows reads and previews actions. Auto can launch programs, type and write files immediately. Managed software installation and user PATH changes always show an approval card. Watch Auto sessions and switch to Manual before handling sensitive material. Window text, documents and skills can mislead an AI. Basic search opens a results page. Browser mode can read and interact with public pages in its own window. No general terminal, Git push or executable plugin installation is exposed to the model.

Settings contains pending approvals, memory, skills and registered tools. See docs/USER_GUIDE.md for examples and docs/ROUTING_TRIAL.md for evaluation.

## Data

Keep data, workspace and skills/local private. Data includes chat history, saved facts, summaries, login material, mode and audit records. Back up these directories before upgrades. Do not expose the local service to the network. Browser searches and apps may send data outside this machine. Signing out invalidates other dashboard sessions too.

## Development

    .\.venv\Scripts\python.exe -m pytest -q tests
    .\.venv\Scripts\python.exe scripts\eval_agent.py

The first command runs offline tests. The second needs Ollama and stubs tool execution.
The dashboard is served from dashboard. Model selection lives in api/runtime.py, tool definitions in agents/tools.py and retrieval in memory/manager.py.
