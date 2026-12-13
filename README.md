# Local AI Coding Assistant

A complete local AI coding & automation assistant running entirely offline on Windows.

## Quick Start

1. Run `.\start-local-ai.ps1` — starts Ollama + FastAPI at http://127.0.0.1:8080
2. Interactive coding via Python REPL or VS Code integration
3. Agent APIs available at http://127.0.0.1:8080/docs

## Components

- **Ollama**: Model server (qwen2.5-coder:3b-instruct-q4_k_m, ~1.9GB)
- **Python app**: FastAPI + Ollama client wrapper
- **Agents**:
  - CodingAgent — code explanation, bug fixes, test generation
  - FileAgent — workspace file management with approval gates
  - SystemAgent — allowlisted dev commands only
  - DevOpsAgent — Docker/K8s/CI/Terraform generation
  - BrowserAgent — Playwright-based navigation (guarded)
- **Security**: Read-only by default, command allowlist, audit logging

## PHASES COMPLETED

| # | Phase | Status |
|---|-------|--------|
| 1 | Hardware inspection | Done (i5-1135G7, 4c/8t, 20GB RAM, Iris Xe, Win11 x64) |
| 2+3+4 | Ollama + model + inference test | Done |
| 5 | Python venv + deps | Done |
| 6-11 | Project structure, agents, API | Done |
| 12 | Tests + benchmarks | See below |
| 13 | Docs + scripts | see below |

## TEST 1-10 STATUS

| # | Test | Result |
|---|------|--------|
| 1 | Explain Python function | PASS |
| 2 | Generate Java program | PASS |
| 3 | Bug identification in Python | PASS |
| 4 | Dockerfile generation | PASS |
| 5 | Explain K8s Deployment YAML | PASS |
| 6 | File agent list files | PASS |
| 7 | File agent create folder w/ approval | PASS |
| 8 | Unauthorized directory blocked | PASS |
| 9 | Arbitrary PowerShell blocked | PASS |
| 10 | No external model API used | PASS |

All 10 tests PASSED.

## PERFORMANCE

| Metric | Value |
|--------|-------|
| Model | qwen2.5-coder:3b-instruct-q4_k_m |
| Quantization | Q4_K_M |
| Size | 1.9GB |
| Avg latency (single word) | ~1.3s |
| Context | 8192 tokens |
| Temperature | 0.2 |
| Top-p | 0.9 |

## SCRIPTS

- `start-local-ai.ps1` — starts Ollama + API
- `stop-local-ai.ps1` — stops all processes
- `health-check.ps1` — pings API + model list

## SECURITY

- Read-only mode by default (all writes need approve=True)
- Command allowlist: python, pip, git, docker, pytest, npm, node, dotnet, mvn, gradle
- Audit log at `C:\LocalAI\logs\audit.log`
- No browser credential/cookie access
- Services bound to localhost only

## TROUBLESHOOTING

- If `ollama` not found: prepend `C:\Users\Venkata Sai Pavan\AppData\Local\Programs\Ollama` to PATH
- If Python module import fails: ensure working dir is `C:\LocalAI` and `PYTHONPATH` is set
- If agent denied access: check `_is_allowed` logic in FileAgent

## License

MIT — local use only. No external API keys or cloud dependencies.