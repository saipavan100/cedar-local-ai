# Cedar — user guide

Cedar is your private AI that runs on this laptop. You type what you want in plain
words; Cedar's local model (Qwen 2.5 Coder 3B, via Ollama) decides whether to answer
or to use a tool, such as opening an app, searching the web or typing into a window.
For action requests, its planner analyzes the message and selects from Cedar's available tools;
it can plan multiple actions in one request, but cannot perform actions the tools do not support.
Nothing is sent to the internet except the websites you ask it to open.

---

## 1. Starting Cedar

You normally do nothing. A Windows scheduled task named **Cedar Local AI** runs
`C:\LocalAI\Start-Cedar.ps1`:

| When | Delay |
|---|---|
| You sign in to Windows (after a shutdown or restart) | 30 seconds |
| You unlock the screen | immediately |
| The laptop wakes from sleep (opening the lid) | 15 seconds |

The script starts Ollama and the Cedar server only if they are not already running,
then opens the dashboard in your default browser, already signed in.

To start or open it by hand, run:

```powershell
C:\LocalAI\Start-Cedar.ps1
```

Dashboard address: **http://127.0.0.1:8080/**

If the task is ever broken, rebuild it with `C:\LocalAI\scripts\Register-CedarTask.ps1`.
What happened at each start is written to `C:\LocalAI\data\startup.log`.

To stop everything: `C:\LocalAI\stop-local-ai.ps1`. To check health: `C:\LocalAI\health-check.ps1`.

## 2. Signing in

Signing in proves to Cedar that the person clicking **Approve** is you. It is needed to
chat, approve actions and change the mode.

- **Automatic:** when `Start-Cedar.ps1` opens the dashboard, it passes a one-time code
  (valid 2 minutes, usable once), and you are signed in without typing anything.
- **Lasts 30 days** in that browser, across shutdowns and restarts.
- **Sign in by hand** (other browser, cleared cookies, after 30 days): run
  `Start-Cedar.ps1` again, or paste your key into the **Cedar API key** box at the top.
  The key is in `C:\LocalAI\data\api_auth_key.txt`. Keep that file private.

The pill at the top shows **Signed in** (green) or **Not signed in** (grey).

## 3. Talking to Cedar

There are no special commands. Type normally, for example:

| You type | Cedar does |
|---|---|
| open outlook | Opens the Outlook app |
| open calculator and youtube | Queues two approvals: Calculator and YouTube in Chrome |
| open calculator and play telugu songs on youtube | Queues Calculator and a YouTube search; choose a song from the results |
| open calculator, then open chrome to youtube and play telugu songs | Queues Calculator and a YouTube search in Chrome; choose a song from the results |
| play some lofi music in brave | Searches YouTube in Brave |
| take me to github.com | Opens that website |
| what windows are open? | Lists open windows |
| what does my outlook inbox say? | Reads the text of the Outlook window |
| type "meeting at 5" into notepad | Types the text into Notepad |
| what's 18% of 2450? | Calculates it |
| write a python function to sort a list | Answers with code in the chat |
| what files are in my workspace? | Lists `C:\LocalAI\workspace` |

Tips for the local model:

- Compound requests are supported; name each action, site and topic clearly. In Plan mode, check the proposed steps before switching to Manual mode to approve them.
- Chrome, Edge and Brave are supported; name one when it matters ("search for ... in Brave"). If you do not specify a browser, web actions default to Chrome.
- Long explanations can take 30–60 seconds on this CPU; actions take about 5–10 seconds.
- Cedar uses the latest message to decide whether a tool is needed; old plans are context, not new instructions.
- In Manual mode, an action still needs approval before it runs. Reject an approval you did not ask for.

## 4. Modes (top bar)

| Mode | What happens | Use it when |
|---|---|---|
| **Manual** | Every action waits for your **Approve** click. | Default. Safest. |
| **Auto** | Actions run immediately; Cedar can do several steps in a row. | You are watching the screen. |
| **Plan** | Cedar may read (windows, files, math) but only *describes* actions: "Plan (nothing was run)". | You want to see what it would do first. |

**Auto mode warning:** Cedar reads emails, web pages and windows. Text in them could try
to steer the model ("type this…"), and in Auto mode nothing stops an action before it runs.
Use Auto only while you watch, and switch back to Manual when you leave.

Always blocked, in every mode: shell commands, files outside `C:\LocalAI\workspace`,
login/banking/checkout web pages, local network addresses.

## 5. Approvals

In Manual mode an action appears twice: as a card under Cedar's reply in the chat, and in the
**Approvals** panel on the right. Both cards refer to the same action; deciding in either place
updates the other. Click **Approve** to run it or **Reject** to cancel.
Requests expire after 5 minutes and can only be decided once.

## 6. Memory (left sidebar)

Cedar forgets each chat when you start a new one, except for **remembered facts**:

- **Remembered** — facts added to every conversation, so Cedar always knows them
  (e.g. "I use Brave as my main browser").
- **+ Find facts to remember** — open a conversation first, then click it. Cedar reads that
  chat (can take a few minutes on CPU) and proposes up to 5 facts under **Waiting for you**.
- Nothing is remembered until you click **Approve** on a proposal.

## 7. What Cedar can and cannot do today

Can: open any app in your Start menu (with small typos), open websites and web searches in
Chrome/Edge/Brave, list windows, read a window's text (Outlook, Notepad…), type into a
window, calculate, read/write text files inside `C:\LocalAI\workspace`, answer questions and
write code.

Cannot yet: click buttons inside apps, read web page content, send email, run commands,
delete files, work on files outside the workspace.

## 8. Troubleshooting

| Problem | Fix |
|---|---|
| Dashboard doesn't open after startup | Look at `C:\LocalAI\data\startup.log`; run `Start-Cedar.ps1` |
| "Not signed in" | Run `Start-Cedar.ps1` (signs you in), or paste the key |
| Very slow reply | Normal for long answers on CPU. First message after a long break loads the model (~15 s). |
| Cedar did the wrong thing | Rephrase; use Manual or Plan mode |
| Outlook text not read | Outlook must be open, signed in and showing the inbox |

## 9. Files

| Path | What |
|---|---|
| `C:\LocalAI\data\memory.db` | Your chats and remembered facts |
| `C:\LocalAI\data\settings.json` | Current mode |
| `C:\LocalAI\data\approvals_audit.jsonl` | Log of every action requested, approved, rejected |
| `C:\LocalAI\workspace\` | The only folder Cedar can write files to |
| `C:\LocalAI\scripts\eval_agent.py` | Tests how well the model picks tools |

The `data` folder is never uploaded to GitHub.
