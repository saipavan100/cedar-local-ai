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

## Context

Cedar uses recent messages, a rolling summary generated in the background, and saved facts. SQLite FTS5 ranks earlier excerpts in this conversation by keyword relevance. Without FTS5 the remaining memory layers still work. Context is capped at 6000 characters before model instructions, skill notes and tool results. Keyword search can miss synonyms. It is not semantic search.

Open Settings and expand Memory to suggest facts. Review each before approving it for use across conversations. Forget removes a saved fact from future shared context. It does not erase existing messages, proposals or summaries.

## Skills

Under Settings, expand Skills and tools. Enter a lowercase name such as code-review, select a reviewed Markdown file, and install. Click the skill name and type your request after the inserted prefix. For example

    /skill code-review Check this Python function for edge cases.

A note may contain up to 8192 bytes of UTF-8 text. Reusing a name is blocked. Remove a note before replacing it. Notes provide guidance for one request. They cannot add functions or grant OS permissions. Examples live in skills. Only install notes you trust.

## Troubleshooting

Use Refresh models after starting Ollama. Run ollama list to inspect installed tags. Use ollama ps during generation to see processor use. The file data/model.txt records the selected tag. If another instance owns port 8080, close it before starting this one. Use stop-local-ai.ps1 to stop the server started by this version. Ollama remains available to other apps.
