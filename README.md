# Cedar — personal local AI assistant

Cedar runs a local LLM (via Ollama) on this laptop and wraps it with tools so it
can act on the computer — open apps, browse, work with files — with every action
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
skills/                  SKILL.md reference notes injected into prompts
agents/secure_file_tools.py    Read/write inside workspace/, writes need approval
agents/desktop_automation.py   Launch allow-listed apps, needs approval
agents/browser_automation.py   Browser task queue, needs approval
agents/browser_agent.py        Playwright runner with URL safety guard
tools/security.py        Audit log + command allowlist helpers
dashboard/               Single-page UI
config.json              Model, workspace, security settings (the only config file)
```

Not tracked by git: `data/` (keys, chats, audit logs), `logs/`, `workspace/`,
`archive/` (old phase backups and reports), `vendor/`.

## Model

`qwen2.5-coder:3b-instruct-q4_k_m` (3.1B, Q4_K_M, 1.8 GB), CPU-only on
i5-1135G7 / 20 GB RAM. Short reply ≈ 1.3 s; ~70-word reply ≈ 12 s.

## Current limits (roadmap)

- Tool choice is still regex-based in `agents/*_automation.py` (`prepare_from_chat`).
  Next: tool registry + Ollama native tool-calling loop so the model chooses tools.
- Planned tools: app launch from Start-menu discovery, Brave/default browser,
  window typing/clicking (pywinauto), local Outlook mail (pywin32).

## Security

- API and Ollama listen on `127.0.0.1` only.
- File access confined to `workspace/`; writes, app launches and browser tasks
  need an approval from the logged-in dashboard.
- Browser guard blocks local/private hosts, embedded credentials, login/bank/checkout pages.
- Audit logs in `data/*.jsonl` and `logs/audit.log`.
