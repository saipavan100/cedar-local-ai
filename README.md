# Cedar â€” personal local AI assistant

Cedar runs a local LLM (via Ollama) on this laptop and wraps it with tools so it
can act on the computer â€” open apps, browse, work with files â€” with every action
gated by your approval. Fully offline model, services bound to `127.0.0.1` only.

**Goal:** an agent that understands free-form requests and picks the right tool
itself (no hard-coded phrases), similar to how Claude Code operates a machine.

## Run it

| What | How |
|---|---|
| Start (Ollama + API, opens dashboard) | `.\Start-Cedar.ps1` |
| Dashboard | http://127.0.0.1:8080/ (also `/dashboard`) |
| API docs | http://127.0.0.1:8080/docs |
| Health | `.\health-check.ps1` |
| Stop | `.\stop-local-ai.ps1` |
| Auto-start on sign-in, unlock, wake | `.\scripts\Register-CedarTask.ps1` (once) |
| Tests | `.\.venv\Scripts\python.exe -m pytest -q tests` |

Startup log: `data\startup.log`. API logs: `data\server.out.log`, `data\server.err.log`.
Dashboard login uses the key in `data\api_auth_key.txt`.

## Layout

```
api/server.py            FastAPI app: dashboard, chat, memory, /generate, /health
api/ollama_client.py     Ollama wrapper (refuses non-local hosts)
api/local_auth.py        Cookie login for the dashboard; protects action routes
memory/manager.py        SQLite chats, rolling summaries, user-approved facts (data/memory.db)
skills/                  SKILL.md reference notes (not sent to the model right now)
agents/secure_file_tools.py    Read/write inside workspace/, writes need approval
agents/desktop_automation.py   App launch, window read/type; actions need approval
agents/tools.py                Tool registry the model chooses from
agents/agent_loop.py           Model -> tool -> result loop used by chat
agents/browser_automation.py   Playwright browser queue (not wired to a tool yet)
agents/browser_agent.py        Playwright runner with URL safety guard
tools/security.py        Audit log + command allowlist helpers
dashboard/               Single-page UI
config.json              Model, workspace, security settings (the only config file)
```

Not tracked by git: `data/` (keys, chats, audit logs), `logs/`, `workspace/`,
`archive/` (old phase backups and reports), `vendor/`.

## Model

`qwen2.5-coder:3b-instruct-q4_k_m` (3.1B, Q4_K_M, 1.8 GB), CPU-only on
i5-1135G7 / 20 GB RAM. Short reply â‰ˆ 1.3 s; ~70-word reply â‰ˆ 12 s.

## Current limits (roadmap)

- The model picks tools itself: `agents/tools.py` (registry) + `agents/agent_loop.py`
  (loop via Ollama native tool calling, with a fallback for calls written as JSON text).
  Score it on real requests: `.venv\Scripts\python.exe scripts\eval_agent.py`
  (16/16 with the 3B model on 2026-12-13).
- Tools: launch_app (any Start-menu app, e.g. Outlook, by name or close typo), list_windows,
  read_window (visible text of any window via UI Automation), type_text, search_web,
  open_website (chrome/edge/brave), list_files, read_file, write_file.
  Launches, typing and file writes wait for dashboard approval; reads run directly.
- Outlook: the installed one is the new Outlook (Store app, no COM), so mail is read
  from its window with read_window; it must be open and signed in.
- How to use Cedar: see docs/USER_GUIDE.md.
- Next ideas: click buttons by name, read web pages (Playwright queue exists),
  scheduled tasks/automations.

## Security

- API and Ollama listen on `127.0.0.1` only.
- File access confined to `workspace/`; writes, app launches and browser tasks
  need an approval from the logged-in dashboard.
- Browser guard blocks local/private hosts, embedded credentials, login/bank/checkout pages.
- Audit logs in `data/*.jsonl` and `logs/audit.log`.
