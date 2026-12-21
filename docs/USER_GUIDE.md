# Working with Cedar

## Sign in

### Automatic sign-in

Double-click Cedar.exe or the Cedar desktop shortcut. The application starts the local backend and signs you in. Close the main window to stop the backend and its private model runtime.

The sign-in link works once and expires after two minutes. Bookmark [the dashboard](http://127.0.0.1:8080/) instead of the temporary link. Cedar keeps you signed in for up to 30 days in that browser profile. **Settings** then **Sign out** ends all Cedar sessions for this installation.

### Manual sign-in

Use this method when Cedar is running and you want to use a different browser, including the ChatGPT in-app browser.

1. Open [Cedar](http://127.0.0.1:8080/) in the browser you want to use.
2. In File Explorer, open the Cedar installation folder, then open `data\api_auth_key.txt` in Notepad. For an installation in `C:\LocalAI`, press **Windows + R**, enter `notepad C:\LocalAI\data\api_auth_key.txt` and press **Enter**.
3. Copy the entire key. Paste it into **Cedar API key** on the local sign-in screen and select **Sign in**.

Keep the key private. Anyone with the key and access to the local server can use Cedar's tools. Never paste it into a chat, support ticket or Git commit.

### Sign-in troubleshooting

| Symptom | What to do |
| --- | --- |
| The link opens the sign-in form | Run the launcher again and use the newest tab. An expired or previously used link cannot sign you in. |
| Chrome is signed in but another browser asks for a key | Each browser profile has its own session. Use manual sign-in in the second browser. |
| The key is missing or rejected | Run the launcher to create a missing key. Check that you copied the key from the installation serving port 8080. The temporary login code is different. |
| The dashboard does not open | Run the launcher and check `data\desktop.log` for startup errors. |
| The dashboard opens but no model is available | Start Ollama, run `ollama list` and select **Refresh models** in Cedar. |

## Try your first request

Choose a model showing Chat and tools. Use Manual while learning what your model can do. Try these examples one at a time.

- Open Chrome.
- Look up Python packaging tutorials in Brave.
- Which windows are open?
- List files in my workspace.
- Write a short README in notes.md.

Search opens results. A browser launch does not prove the page loaded. A Manual approval executes the queued action. Send a follow-up to continue if necessary. The model receives at most eight tool rounds and sixteen calls per round. It may still misunderstand a request.

## Stop a request and review results

While Cedar is answering, select **Stop** or press **Escape**. The timer shows elapsed seconds and the current stage. The server stops checking files and cancels outstanding model requests. A browser or Windows action that already started can still finish. Stop does not undo changes. Reject pending approvals separately.

For a filename, try "for atlas file" or "search for atlas file in my laptop" with Browser off. These requests go straight to Windows. Personal folders are searched ahead of Windows and application directories. The result shows how many files were checked, which drives were targeted and any limits. Expand a filename to see the full path or choose Copy path. Filter narrows the returned matches only. Show more reveals the next ten.

## Browser automation

Choose Browser above the composer. For example, send these requests one at a time in the same chat.

1. Search Google for "Python tutorials" in Chrome.
2. Open the second result and summarize it.
3. List links on this page.
4. Click "Documentation".
5. Scroll down.
6. Take a screenshot.
7. Go back.
8. Close browser.

You can combine steps such as "Search for Python tutorials in Brave and open the first result and summarize it". Direct public links and clear web searches can switch to Browser automatically. Turn the toggle off to return to desktop tasks. Use an installed Chrome, Edge or Brave browser. Cedar uses a separate temporary browser context per chat. It cannot see tabs, cookies or accounts in your regular browser. Up to three sessions can be open. Each expires after 15 minutes without a browser request. Deleting the chat closes its session.

In Plan, Cedar describes the task. In Manual, approve the browser request to see results in the action card. In Auto, navigation and reading can start immediately. Clicks and fills still require approval. Check the actual page before approving. Use Fill "City" with "Hyderabad" for an ordinary text field. Do not include secrets in prompts. Requests, web excerpts and approval labels may be stored locally. Search queries and typed values may be visible to websites. A screenshot is stored in the workspace folder.

Cedar reads a limited page excerpt, offers up to ten numbered links, and may miss dynamic content or sites requiring cookies. It can only target a uniquely labelled control. Downloads, sign-in, payments, form submission, verification challenges and complex sites may require manual use of your own browser. Restricted network requests can break interactive pages. If a tab was navigated manually, use Read this page to refresh the link list. If the tab was closed, start a new search.

## Windows automation

Use a model with tool support. Start in Plan to inspect a proposed change. Plan still allows read-only searches.

- "Find a file named sai on my laptop" matches filename fragments without reading file contents. Search covers accessible local fixed drives, skips links and reparse points, and stops after 45 seconds or 50 matches. A partial search cannot rule out other matches. Ordinary file reads and writes stay in the Cedar workspace.
- "Check my computer specs and available disk space" reports processor information, drive space, Windows version and selected commands visible to the server.
- "Install Docker Desktop and add it to PATH and open it" requests one reviewed action. The catalog supports Docker Desktop, Git and VS Code. Review the WinGet package and actions in the approval card. Windows may require administrator approval, installer terms, additional components, or a restart. Installation uses standard folders. If an installer needs interaction, finish the installation manually. Launching a program does not establish that its services are ready.
- "Add Docker to my user PATH" uses the verified CLI folder. Open a new terminal to pick up changes. Restart Cedar to refresh its own environment.

Expand a tool result to inspect its arguments and output. Under Settings, Saved tasks stores named prompts in this browser profile. Select one to place it in the composer, review it, then send. Saved tasks persist when you sign out or delete chats. Do not store credentials.

## Chat history and appearance

Use Find a chat to filter by title. Titles are derived locally from the first message. Existing generic titles are updated at startup. Click the trash button once. Undo restores all chats removed in the current batch. Six seconds after the last click, or when you leave the page, Cedar requests deletion of the chats, messages, summaries and attached proposals. Approved facts remain available under Memory. Deleting a chat does not revoke pending approvals or erase backups and audit records. The theme button switches between light and dark and remembers the choice in this browser.

## Context

Cedar uses recent messages, a rolling summary generated in the background, and saved facts. SQLite FTS5 ranks earlier excerpts in this conversation by keyword relevance. Without FTS5 the remaining memory layers still work. Context is capped at 6000 characters before model instructions, skill notes and tool results. Keyword search can miss synonyms. It is not semantic search.

Open Settings and expand Memory to suggest facts. Review each before approving it for use across conversations. Forget removes a saved fact from future shared context. It does not erase existing messages, proposals or summaries.

## Skills

Under Settings, expand Skills and tools. Enter a lowercase name such as code-review, select a reviewed Markdown file, and install. Click the skill name and type your request after the inserted prefix. For example

    /skill code-review Check this Python function for edge cases.

A note may contain up to 8192 bytes of UTF-8 text. Reusing a name is blocked. Remove a note before replacing it. Notes provide guidance for one request. They cannot add functions or grant OS permissions. Examples live in skills. Only install notes you trust.

## Troubleshooting

Use Refresh models after installing a model. Cedar uses a private Ollama server. Closing its main window releases that server and its models. Other Ollama sessions are independent.

## Terminal and Kubernetes

Ask “Which application is using port 8080?” to match visible local TCP listeners with Windows process names. This read-only check does not stop the process. A PID without a name means the owner could not be resolved. A process name such as python.exe identifies the executable and may be shared by several projects. Auto also permits simple Get-Process -Id and Get-NetTCPConnection -LocalPort queries with numeric arguments and supported read-only filters.

In Auto, Cedar can run simple Windows PowerShell inspections of network adapters, processes, services, volumes and drives without a prompt. Supported pipelines use plain field names, sorting, literal filters, formatting and limited first-row selection. Custom expressions, file writes and unrecognized commands still require review. A prompt means the command is outside this automatic set. Expand Tool result to inspect the underlying output when a model summary is available.

Ask "How many pods and nodes are running in Minikube?" or "List running Docker containers" in regular chat. These diagnostics run local CLIs without waiting for Qwen. Without an explicit Minikube target the current kubectl context is used. Pod counts include all namespaces unless you say "namespace NAME". Running is a pod phase, while Ready is a node condition. Connection failures produce unavailable counts.

For other tools choose Terminal, select PowerShell, CMD, WSL or Git Bash and enter a local working folder. Use plain English to request a command proposal or type /run git status to supply the exact command. Read every proposed command before approving it. Even Auto requires approval for general terminal commands. Plan previews them. The command runs in a new non-interactive process with the Cedar account's permissions. It cannot inherit an existing tab's variables or interactive prompts. WSL and Git Bash need separate installation. Commands can modify files or send data. Keep secrets out of chat, commands and output. Logs and history may retain them.

The command card displays an exit code and bounded output. Stop can terminate the shell but cannot undo changes or guarantee that child processes stop. Long commands time out after five minutes.

### YouTube playback

Try "Open Brave and play the video by Mrwhosetheboss on why internet is dead"
or "Search YouTube for jazz and play the second result". Manual mode asks once
for the full playback task. A search alone does not request playback.
If the title and channel do not identify one visible result, choose a numbered
video in the same chat. Cedar checks for advancing playback outside ads.
Consent, sign-in, unavailable content and player restrictions may require you
to continue in the browser. The isolated session expires after 15 idle minutes.

### Browser and terminal routing in 0.8

Ask "Can u open BGMI live in Brave" or "Search YouTube for jazz" followed
by "play any of it". The last six user requests in this chat can clarify a
follow-up. For live streams Cedar looks for a live badge and checks the player.
The Browser toggle still helps with ambiguous page commands. Local Docker
diagnostics work with it on. A version comparison contacts the public Moby
release endpoint without sending the installed version. This checks upstream
Engine releases only. An unreachable endpoint means freshness is unverified.

With Node and @playwright/mcp installed, Cedar starts a local MCP process
and connects it to the chat's temporary browser profile on loopback.
It detects the Windows global npm installation and npx cache. To choose a
specific trusted installation, set CEDAR_PLAYWRIGHT_MCP to its absolute
cli.js path before starting Cedar. Tested with MCP 0.0.87. Without the CLI,
Cedar uses direct Playwright. The message identifies MCP when active.
Navigation and the YouTube play control use MCP. Native Playwright handles
inspection, page guards, other controls and playback verification.
The model can request a constrained browser_action for ambiguous requests.
Known requests run through the same browser without needing model selection.
Challenges and sign-in require manual interaction. The EasyChair paper lookup
sends a site-restricted title query to DuckDuckGo and opens a unique title match.

### Crew themes

Select Change theme on the welcome screen or Theme in the sidebar. Select a
card to apply it and preview its effect without clearing the current draft.
New chat and Send use full and short versions. Motion respects system reduced
motion. Light and dark appearance are independent of the character choice.

Cedar 0.11 bundles five generated static illustrations. The artwork works
offline. Choose portrait saves your own still in this browser. Restore portrait
switches back to the bundled art. Custom portraits take priority after updates.
The overlay effects run for one second on New chat and 0.53 seconds on Send.
New chat briefly distorts the interface. Turn off Motion to disable the effects.

### Terminal access from regular chat

Models with tool support can request run_terminal for local tasks involving
any installed command. Natural language routing is best effort. Direct probes
cover Minikube, Docker, Kubernetes, named Windows services and processes.
Minikube checks the default profile, then asks kubectl for API readiness
when the host state is unavailable. Permission errors do not mean stopped.

Auto also runs a small set of exact PowerShell diagnostics immediately.
Other generated shell commands still require approval. Review the shell,
working folder and exact command. Results include the exit code and bounded
output. Plan previews commands. Each invocation uses a fresh process with
your Windows permissions. Existing terminal sessions, shell variables and
administrator rights are not inherited from another window. PowerShell 7,
WSL and Git Bash require separate installation.

### Minikube follow-ups

After asking whether Minikube is running, say "start it", "stop it" or
"restart it" in the same conversation. Cedar resolves the default minikube
profile from recent user requests. These controls do not require Ollama.
Manual and Auto both require approval to start, stop or restart Minikube. Plan previews the action.
Cedar checks the resulting host, kubelet and API server status after startup.
A failed or unverified command is reported as such.

## Multi-step terminal and browser requests

Choose Terminal and describe the outcome, for example "Check Git status and show the current branch." Cedar runs foreground commands in fresh shell processes in the selected directory. Each command can run for up to 30 minutes. Stop requests cancellation and cannot undo completed changes. Cedar reviews bounded output and the exit code before proposing another command. It stops on duplicate commands or after ten commands. Free-form commands require review. Auto can run predefined diagnostic commands directly. Use /run for a single literal command.

A search lists results. Ask ?Search Google for Python pathlib and open a match? to have Cedar inspect the page and check up to three relevant destinations. Add ?and summarize? to request a summary. Link matching uses words in the title and page, so review the URL for important decisions. Human verification and sign-in require your interaction. Explicit result numbers, video playback and EasyChair requests have separate workflows.

## Checklists and parallel launches

For independent apps, try "Open Chrome, Brave, Calculator and Notepad together". You can also put each request on its own line, with optional numbering or quotes. In Manual mode one approval covers a group of launches. A launch request does not prove that a window is ready for interaction.

For ordered actions use "Open Notepad then open Calculator", or put different tasks on separate lines. For example

    Check Minikube status
    Start it
    List pods in Minikube

Cedar keeps the latest checklist in the conversation database. Ask "task status" to display the last saved snapshot. It is historical, especially after restarting the server. Pending approvals expire and are not replayed. A newer checklist replaces the previous one. Deleting the conversation deletes the snapshot. When a required tool fails, remaining dependent steps stay pending. If a single step needs multiple separate approvals, review those actions and re-request the remaining steps.

Use at most 16 explicit tasks. Up to four independent app launches run in parallel. Other steps run in order. Use one instruction per line for mixed tasks. Avoid pasting scripts as checklists. Use /run for a literal command. Free-form shell commands require approval, including in Auto mode. Choose an installed shell in the terminal menu. Each command starts a fresh process. Interactive prompts and open terminal sessions are not controlled.
## Voice and desktop speech

Choose **Dictate** in the composer. Speak one short English phrase after the microphone starts. The local recognizer appends a draft. Check names, paths and commands before selecting Send. Editing the draft or switching conversations while recognition runs discards the incoming text. Choose **Read reply** to speak up to 600 characters. Stop voice cancels audio independently of the chat task.

Cedar uses Windows System.Speech through a short-lived Windows PowerShell process. Standard audio input, a desktop English recognizer and an installed desktop voice are required for their respective features. Check Windows language features, the default audio devices and desktop microphone permissions if unavailable. Windows voice typing can use a different recognition engine. Its availability alone does not guarantee System.Speech support.

The signed-in dashboard sends a same-origin POST under /settings/voice for dictate, speak or stop. Each job has a unique ID. Dictation and playback share one audio lock. Audio is not sent to Ollama or an online transcription service. The draft goes through ordinary chat routing only if you submit it.
