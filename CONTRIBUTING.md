# Contributing to Cedar

## Set up a review checkout

Start with the [installation guide](README.md#install). Use a new directory and a dedicated branch for each change. Never test against another person's chat database. Do not copy a virtual environment between machines. Rebuild it with the installer. Keep your existing local model for comparisons.

## Choose the smallest extension point

| Goal | Start here | Evidence to include |
| --- | --- | --- |
| Recognize a new phrasing | agents/workflow.py and tests/test_workflow_language.py | A successful request and a negated or ambiguous counterexample |
| Add a model-backed tool | agents/tools.py, agents/agent_loop.py and agents/approvals.py | Input schema, validation, Plan preview, approval, rejection, cancellation and outcome |
| Improve local voice | agents/voice.py and dashboard/voice.js | Missing hardware, timeout, cross-origin rejection and preserved draft |
| Change browser behavior | agents/browser_tasks.py and agents/browser_agent.py | Public URL checks, blocked destinations and visible postconditions |
| Tune a model | api/runtime.py and api/ollama_client.py | Local-only routing, memory use, latency and a task-quality comparison |

## Before a pull request

Run the following in PowerShell from the repository root.

```powershell
.\.venv\Scripts\python.exe -m pytest -q -rs tests
git diff --check
git status --short
git diff --cached --stat
```

Browser fixture tests may launch a headless installed browser. Record skips and the reason. Run the local model evaluation separately as described in [Performance](docs/PERFORMANCE.md). Test with a standard Windows user. Document changes to defaults and approval behavior. Commit named files only and inspect the staged diff before pushing. Never publish secrets, local reports or machine paths. Use a pull request and retain the previous release for rollback.
