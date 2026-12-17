# Working with Cedar

## Sign in

### Automatic sign-in

Open PowerShell in the folder where you installed Cedar and run

```powershell
.\Start-Cedar.ps1
```

If Cedar is in `C:\LocalAI`, you can run `C:\LocalAI\Start-Cedar.ps1` from any folder. Use the new tab that opens in your default browser. When you see the message box and model selector, you are signed in.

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
| The dashboard does not open | Run the launcher and check `data\startup.log` and `data\server.err.log` for startup errors. |
| The dashboard opens but no model is available | Start Ollama, run `ollama list` and select **Refresh models** in Cedar. |

## Try your first request

Choose a model showing Chat and tools. Use Manual while learning what your model can do. Try these examples one at a time.

- Open Chrome.
- Look up Python packaging tutorials in Brave.
- Which windows are open?
- List files in my workspace.
- Write a short README in notes.md.

Search opens results. A browser launch does not prove the page loaded. A Manual approval executes the queued action. Send a follow-up to continue if necessary. The model receives at most four tool rounds and three calls per round. It may still misunderstand a request.

## Stop a request and review results

While Cedar is answering, select **Stop** or press **Escape**. The timer shows elapsed seconds and the current stage. The server stops checking files and cancels outstanding model requests. A browser or Windows action that already started can still finish. Stop does not undo changes. Reject pending approvals separately.

For a filename, try "for pavan file" or "search for pavan file in my laptop" with Browser off. These requests go straight to Windows. Personal folders are searched ahead of Windows and application directories. The result shows how many files were checked, which drives were targeted and any limits. Expand a filename to see the full path or choose Copy path. Filter narrows the returned matches only. Show more reveals the next ten.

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

Use Find a chat to filter by title. Titles are derived locally from the first message. Existing generic titles are updated at startup. The trash button asks for confirmation before deleting the chat, messages, summary and attached proposals. Approved facts remain available under Memory. Deleting a chat does not revoke pending approvals or erase backups and audit records. The theme button switches between light and dark and remembers the choice in this browser.

## Context

Cedar uses recent messages, a rolling summary generated in the background, and saved facts. SQLite FTS5 ranks earlier excerpts in this conversation by keyword relevance. Without FTS5 the remaining memory layers still work. Context is capped at 6000 characters before model instructions, skill notes and tool results. Keyword search can miss synonyms. It is not semantic search.

Open Settings and expand Memory to suggest facts. Review each before approving it for use across conversations. Forget removes a saved fact from future shared context. It does not erase existing messages, proposals or summaries.

## Skills

Under Settings, expand Skills and tools. Enter a lowercase name such as code-review, select a reviewed Markdown file, and install. Click the skill name and type your request after the inserted prefix. For example

    /skill code-review Check this Python function for edge cases.

A note may contain up to 8192 bytes of UTF-8 text. Reusing a name is blocked. Remove a note before replacing it. Notes provide guidance for one request. They cannot add functions or grant OS permissions. Examples live in skills. Only install notes you trust.

## Troubleshooting

Use Refresh models after starting Ollama. Run ollama list to inspect installed tags. Use ollama ps during generation to see processor use. The file data/model.txt records the selected tag. If another instance owns port 8080, close it before starting this one. Use stop-local-ai.ps1 to stop the server started by this version. Ollama remains available to other apps.

## Terminal and Kubernetes

Ask "How many pods and nodes are running in Minikube?" or "List running Docker containers" in regular chat. These diagnostics run local CLIs without waiting for Qwen. Without an explicit Minikube target the current kubectl context is used. Pod counts include all namespaces unless you say "namespace NAME". Running is a pod phase, while Ready is a node condition. Connection failures produce unavailable counts.

For other tools choose Terminal, select PowerShell, CMD, WSL or Git Bash and enter a local working folder. Use plain English to request a command proposal or type /run git status to supply the exact command. Read every proposed command before approving it. Even Auto requires approval for general terminal commands. Plan previews them. The command runs in a new non-interactive process with the Cedar account's permissions. It cannot inherit an existing tab's variables or interactive prompts. WSL and Git Bash need separate installation. Commands can modify files or send data. Keep secrets out of chat, commands and output. Logs and history may retain them.

The command card displays an exit code and bounded output. Stop can terminate the shell but cannot undo changes or guarantee that child processes stop. Long commands time out after five minutes.
