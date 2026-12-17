# Cedar local routing trial

Run from C:\LocalAI in PowerShell with Ollama running.

    ollama pull qwen3:4b-instruct-2507-q4_K_M
    .\.venv\Scripts\python.exe cedar_benchmark.py qwen2.5-coder:3b-instruct-q4_k_m qwen3:4b-instruct-2507-q4_K_M

Tool execution is mocked. Repeat to distinguish cold loads from normal latency.
The two chat cases check absence of actions only. Inspect answer quality separately.
For a smaller alternative pull qwen2.5:3b and include it in the command.

Set ollama.model in config.json to the installed tag you prefer, restart Cedar,
and select Auto in the dashboard to run registered actions without individual approval. Both proposed tags enable native routing. The original coder
tag keeps the earlier planner. Browser search opens results only. Auto can type into windows and write workspace files. Use Plan for dry runs. Use ollama ps to check CPU/GPU use.

## Local skills

Read a trusted SKILL.md before installation. In the repo run

    .\.venv\Scripts\python.exe -m agents.skill_notes git-review .\path\to\SKILL.md

With native routing, type /skill git-review followed by your question.
Notes are limited to 8192 bytes. They influence the model and cannot register
new tools. Use only trusted notes in Auto mode. Remove the note from skills/local to uninstall.
Do not commit private notes. Executable plugins require separate review and integration.
