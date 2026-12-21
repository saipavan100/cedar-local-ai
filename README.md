# Cedar for Windows

A Windows assistant powered by local Ollama chat models. The dashboard can answer questions, launch programs, search the web in a selected browser, inspect windows, type text, calculate and work with files in the workspace.

## Install

Use Windows 11, Python 3.12, the Windows .NET Framework C# compiler, Chrome or Edge, and a per-user install of [Ollama](https://ollama.com/). For guided browser tools, see the [browser guide](docs/USER_GUIDE.md#browser-automation). Node.js and Playwright MCP are optional for the MCP path. Use a trusted local checkout. While reviewing this branch, clone it into a **new** folder.

```powershell
git clone --branch feature/cedar-local-first https://github.com/saipavan100/cedar-local-ai.git CedarReview
cd CedarReview
python --version
ollama list
```

With Ollama running, use PowerShell in the project folder to install the recommended model and build Cedar.

    .\Install-Cedar.ps1 -WithRecommendedModel

This installs Python packages in .venv and requests Qwen3 4B Instruct 2507 Q4_K_M, about 2.5 GB. If you already have a local Ollama chat model, omit the switch. Downloading packages and models requires internet access. Setup builds the Windows desktop application. Double-click Cedar.exe to start it. Closing its main window stops the private server and model. No startup task is required.

If Cedar asks for a key or opens in a different browser, see [Sign in and troubleshoot access](docs/USER_GUIDE.md#sign-in).

For guided browsing, turn on **Browser** above the message box. See [Browser automation](docs/USER_GUIDE.md#browser-automation) for examples, privacy and limits.

Select the model from the top bar. Refresh models after installing a new one. The saved selection overrides the default model in config.json. If that model disappears Cedar tries the configured default and other installed chat models. Local models that lack reported tool support run in chat-only mode. Chat quality, speed, context limits and tool accuracy depend on your model. Model downloads are managed in Ollama.

## A first workflow

Start in **Manual** and try this request.

> Could you open both Calculator and Notepad at once? Then check Docker version.

Read the proposed steps. Approve the launches only if those are the intended applications. If a launch cannot be verified, check the window and the step status before retrying. Docker checks depend on your local installation. An unavailable Docker daemon does not establish that no containers exist.

For work in a repository, choose **Terminal**, confirm the working folder and try `/run git status --short`. Review the proposed command and its output. For web research, use **Browser** and ask for a public page. A results page alone does not verify a publication or video. Complete any human verification yourself.

## Voice

Select **Dictate**, speak a short phrase in English, and check the draft before sending. Dictation never sends a message by itself. **Read reply** speaks up to the first 600 characters of the most recent assistant response. **Stop voice** cancels audio. These controls use Windows desktop speech components on demand. No Freefall installation, Gemini key or continuous listening service is required. If speech is unavailable, check Windows microphone access, installed desktop recognizers and voices. Typed chat remains available.

## Controls

| Mode | Expected behavior |
| --- | --- |
| Manual | Review proposed changes. Read-only tools can run. |
| Plan | Preview actions. Reads may still occur. |
| Auto | Allows selected launches, searches and diagnostic checks. Review workspace writes, typing, arbitrary terminal commands and managed system changes. |

Use **Stop** during a request. Cancellation cannot undo work that has already completed. Public websites and desktop tools can transmit data outside your computer. Review [security and privacy](SECURITY.md) before granting access.

## Documentation

- [Architecture, diagrams and troubleshooting](docs/ARCHITECTURE.md)
- [Sign-in, examples and daily operation](docs/USER_GUIDE.md)
- [Hardware, model settings and evaluation](docs/PERFORMANCE.md)
- [Release notes and limitations](CHANGELOG.md)
- [Contributing and testing](CONTRIBUTING.md)

## Data

Keep data, workspace and skills/local private. Data includes chat history, saved facts, summaries, login material, mode and audit records. Back up these directories before upgrades. Do not expose the local service to the network. Browser searches and apps may send data outside this machine. Signing out invalidates other dashboard sessions too.

## Development

    .\.venv\Scripts\python.exe -m pytest -q tests
    .\.venv\Scripts\python.exe scripts\eval_agent.py

The first command runs offline tests. The second needs Ollama and stubs tool execution.
The dashboard is served from dashboard. Model selection lives in api/runtime.py, tool definitions in agents/tools.py and retrieval in memory/manager.py.
