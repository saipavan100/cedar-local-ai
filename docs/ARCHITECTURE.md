# Cedar on Windows

Cedar runs a chat dashboard, a Python API and a private Ollama server on your computer. It can perform local checks, propose commands and interact with desktop apps and public websites. The model can misunderstand requests. Check the target, the action and the result before relying on a response.

[First launch](#first-launch) · [Request routing](#how-a-request-runs) · [Permissions](#permissions-and-trust) · [Troubleshooting](#troubleshooting) · [Developer checks](#developer-checks)

## Checking local answers

For a local question such as “Which three processes on my laptop have the most handles?”, a list of CPU specifications cannot establish the answer. The native Ollama chat path now reviews model-selected system information and local file listings against the original goal. It also checks local requests that received a text answer without any tool evidence.

The model receives up to three recent tool results and a short history excerpt. A structured decision can accept existing evidence, ask for another inspection or report uncertainty. An answer with no observations cannot be accepted as verified. A proposed Windows PowerShell 5.1 command enters the existing terminal review queue. Review the command before approval. Auto mode can run only its existing fixed set of checks without review.

After execution the terminal planner checks output and exit status, stops repeated commands and limits the chain to ten steps. An empty result alone cannot confirm a local inspection. The model can still choose an incorrect property or overlook a missing fact. Compare its conclusion with the actual output. Direct diagnostic shortcuts, browser requests, Plan mode and chat-only models use separate paths.

## First launch

Use a trusted checkout in a user-writable Windows folder. You need Python 3.12 on PATH, .NET Framework 4.8 with the 64-bit C# compiler, a per-user Ollama installation, and Chrome or Edge. The download step needs internet access. The local model does not need a paid API key.

1. Start Ollama for setup. In PowerShell, open the folder containing `Install-Cedar.ps1`. Check that `python --version` reports 3.12 and run `ollama list`.
2. If you already have a suitable local chat model, run `.\Install-Cedar.ps1`. Otherwise run `.\Install-Cedar.ps1 -WithRecommendedModel` to also download `qwen3:4b-instruct-2507-q4_K_M` (about 2.5 GB).
3. The installer creates or reuses `.venv`, installs the packages in `requirements.txt`, builds the desktop launcher and copies it to the project root. Keep the executable with the project.
4. Double-click `Cedar.exe`. Select a model with tool support and choose **Manual**. For a read-only first check, ask “Which windows are open?” Compare the result with your desktop.
5. Try “Open Notepad.” Inspect the approval card and confirm the intended application. Verify that a Notepad window appears. Closing the Cedar window stops its private services. Minimizing keeps them alive.

For a manual login, follow the [sign-in guide](USER_GUIDE.md#sign-in). Never send the API key or temporary sign-in URL to someone helping you.

## Process boundaries

```mermaid
flowchart TD
    A["Cedar.exe"] --> B["Embedded host running in .venv"]
    B --> C["Chrome or Edge app window"]
    B --> D["Uvicorn and FastAPI on loopback"]
    B --> E["Private Ollama job"]
    C -->|"Authenticated HTTP"| D
    D -->|"Local inference"| E
    E --> F["Installed Ollama model files"]
    D --> G["SQLite and local settings"]
    D --> H["Windows and browser tools"]
```

The launcher embeds [host.py](../desktop/host.py). The host tries port 8080, then asks Windows for a free loopback port if necessary. It waits for `/ready` before opening a dedicated browser profile. A temporary sign-in code expires after two minutes. The dashboard window and the isolated windows used to carry out browser tasks have different purposes.

Ollama runs on a separate loopback port in a Windows job object. Closing that object stops the private model server and its runners. Another Ollama tray app, a manually started API or programs launched at your request can remain open. The normal `ollama ps` command can target a different server, so an empty list alone does not prove Cedar has released its model.

## How a request runs

```mermaid
flowchart TD
    A["Chat message and request ID"] --> B["API authentication and job tracking"]
    B --> C{"Request type"}
    C -->|"Checklist"| D["Workflow groups"]
    D -->|"Route each task"| E["Single task"]
    C -->|"One request"| E
    E --> F["Local diagnostics or terminal"]
    E --> G["Browser session"]
    E --> H["Model and registered tools"]
    F --> I{"Policy for this operation"}
    G --> I
    H --> I
    I -->|"Preview"| J["Return a plan"]
    I -->|"Review"| K["One-time approval"]
    I -->|"Permitted"| L["Execute and inspect evidence"]
    K -->|"Approved"| L
    K -->|"Rejected or expired"| M["Stop this action"]
    L --> N["Report result or incomplete step"]
```

This diagram describes the control flow. Policy checks are implemented by each route and the shared approval queue. A direct chat answer requires no tool call.

| Area | Start reading here | What to check |
| --- | --- | --- |
| Dashboard | [script.js](../dashboard/script.js) | Message submission, mode, progress, Stop and action cards |
| Entry point | [server.py](../api/server.py) | `POST /conversations/{conversation_id}/messages`, conversation history and routing |
| Local models | [runtime.py](../api/runtime.py), [ollama_client.py](../api/ollama_client.py) | Model discovery, reported capabilities, requests and cancellation |
| Checklists | [workflow.py](../agents/workflow.py) | Independent app launches can run concurrently. Dependent tasks proceed in order and can pause for review. |
| Agent loop | [agent_loop.py](../agents/agent_loop.py), [tools.py](../agents/tools.py) | Tool definitions, bounded calls, plans and responses |
| Windows | [desktop_automation.py](../agents/desktop_automation.py), [system_tools.py](../agents/system_tools.py) | Window targeting, filenames, machine inventory and software operations |
| Terminal | [terminal.py](../agents/terminal.py) | Known diagnostics, proposed shell commands, exit codes and follow-up steps |
| Browser | [browser_tasks.py](../agents/browser_tasks.py), [browser_agent.py](../agents/browser_agent.py) | Per-chat session state, navigation, approved interactions and result extraction |
| Safety | [local_auth.py](../api/local_auth.py), [approvals.py](../agents/approvals.py), [jobs.py](../agents/jobs.py) | Authentication, approval expiry, progress and cancellation |
| Memory | [manager.py](../memory/manager.py) | Message history, checklist snapshots, summaries, facts and retrieval |

### What counts as success

| Ask Cedar | Evidence to expect | When to stop |
| --- | --- | --- |
| “How many pods and nodes are in Minikube?” | The selected context and command results. Check the difference between running and total pods. | A refused API connection means the count is unknown. |
| “Find a file named invoice on my laptop.” | Paths, drives searched and any scan limits. | A capped scan cannot rule out other matches. |
| “Open Chrome and Brave.” | Separate outcomes for each browser. | One successful launch does not establish both opened. |
| “Search for Python tutorials and summarize the first result.” | In Browser mode, inspect the destination URL and page excerpt. | A search page alone is insufficient. Handle verification challenges yourself. |
| “Show changes in this Git repository.” | In Terminal mode, select the repository folder and inspect the exact proposed command. | Reject a write or push when you only asked for a report. |

Use the same conversation for follow-ups. Give the app or file name again when more than one target is plausible. A tool's successful exit is evidence about that operation only. For example, launching a browser does not establish that a video started playing.

## Permissions and trust

| Mode | Behavior |
| --- | --- |
| **Plan** | Preview actions. Some read-only tools remain available. |
| **Manual** | Review queued changes before execution. Some diagnostics can run directly. |
| **Auto** | App launches, opening websites and searches may run immediately. Workspace writes and desktop typing require review. Review remains required for browser clicks and fills, managed software changes and most shell commands. |

**Choose Manual when trying a new workflow.** Starting, stopping and restarting Minikube require review even in Auto. Use a standard Windows account and keep private documents and signed-in applications away from automation.

The approval queue holds up to 20 actions in memory. Each ticket expires after five minutes and can be used once. A restart clears the queue. A saved checklist records progress but cannot restore permission to execute an expired action. Select **Stop** or press **Escape** to signal cancellation. Check the remaining approvals separately. Cancellation cannot undo completed actions.

### Files, commands and skills

- Ordinary file tools operate in `workspace/`. Laptop-wide filename searches can return paths outside this folder. A search result does not grant content access.
- A reviewed shell command runs with the user's permissions. The working folder is not a security boundary. Read every proposed command, including follow-ups. Never approve unexpected elevation, downloads, credential access or deletion.
- Terminal supports Windows PowerShell, PowerShell 7, CMD, Git Bash and WSL when installed. Try `/run git status --short` in the chosen repository. Model-guided sessions can propose another step using previous output. Repeated commands and step limits can end the loop before a goal is complete.
- A skill is a reviewed UTF-8 Markdown note in `skills/local/`, up to 8,192 bytes. Use `/skill name request`. Notes provide context and cannot install an executable hook. Treat text from pages, files and skill authors as untrusted.

### Browser isolation

Browser mode uses a separate context per chat with a maximum of three sessions and a 15-minute idle timeout. The Playwright driver can use an installed [Playwright MCP bridge](../agents/playwright_mcp.py) when Node.js and the CLI are available. `CEDAR_PLAYWRIGHT_MCP` can point to a trusted absolute CLI file. The bridge exposes limited operations. An ordinary browser launch is not evidence that MCP was used.

Keep the public navigation and download restrictions enabled. A search query, navigation or form entry can leave the computer. Verify each URL and use your own browser for credentials, payments and human verification. Local inference does not make an external website private.

## Memory, storage and performance

The memory manager saves conversations, messages, summaries, checklist state and proposed or approved facts in `data/memory.db`. Recall prioritizes recent context and approved facts. Where full-text search is available, it retrieves older matching excerpts within the current conversation. Removing a fact does not erase its original message.

| Path | Handling |
| --- | --- |
| `data/` | Keep private. Includes sign-in material, settings, model selection, memory and approval logs. |
| `workspace/`, `skills/local/` | Back up user files and custom notes privately. |
| `logs/`, `archive/`, `data/desktop.log` | Check for personal information before sharing diagnostics. |
| `.venv/`, generated executables | Recreate on the receiving Windows machine. |

Before upgrading, close Cedar and back up the entire installation privately, including uncommitted changes and the full data directory. Share a reviewed Git commit, never a zipped working installation. Inspect staged filenames and diffs for secrets, local paths and private content. An ignore rule cannot protect a file already tracked by Git.

Keep frequently used weights on an SSD when space permits. Disk capacity and available RAM are separate measurements. Measure cold startup and a second prompt independently.

Chat requests keep the model warm for 30 minutes by default. The generation endpoint otherwise uses Ollama's default. Set `keep_alive` inside the `ollama` section of `config.json` to override both. The `CEDAR_KEEP_ALIVE` environment variable takes precedence. Use `0` to request release after each response or a positive whole-number duration such as `90s`, `5m` or `1h` up to 24 hours. Shorter intervals can increase reload latency.

To try five minutes without editing a shared configuration, close the running Cedar window, then run these commands from a new PowerShell window in the project folder. The setting lasts only for this shell and its child processes.

```powershell
$env:CEDAR_KEEP_ALIVE = '5m'
.\Cedar.exe
```

## Troubleshooting

| Symptom | Next check |
| --- | --- |
| Wrong app at port 8080 | Use the window opened by Cedar. The desktop host can choose a different port. |
| Dashboard opens but no model works | Check `ollama list`, then **Refresh models**. Select a local completion model with tools for agent tasks. |
| Browser control stops | Inspect the action card and current URL. A changed or expired page can invalidate a prior action. Request a fresh page read. |
| Command appears stuck | Check the pending approval list and latest progress. Stop before retrying a command that may have changed state. |
| Settings differ after copying a checkout | Personal settings and selected models live outside Git. Install dependencies and choose a local model on the new machine. |
| Desktop startup fails | Inspect `data/desktop.log`. Check the per-user Ollama path, browser installation and Python environment. |

## Developer checks

Run these independently from PowerShell at the repository root.

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests
.\.venv\Scripts\python.exe scripts\eval_agent.py
Start-Process -FilePath .\Cedar.exe -ArgumentList '--check' -Wait
```

The first command runs regression tests. The second evaluates routing using a running Ollama server with stubbed tools. The final command checks desktop backend startup with a temporary database and ephemeral ports. Examine `%TEMP%\Cedar-check.log`. A successful startup check does not verify UI interaction or task completion.

After a desktop host change, rebuild the executable because it embeds the Python host. For a release, repeat setup in a fresh checkout, test sign-in, cancellation and rejected approvals, then verify a read-only desktop task and a public browser task. Record the model tag, Windows version, observed outcomes and failures. Separate simulated tool tests from live results.
