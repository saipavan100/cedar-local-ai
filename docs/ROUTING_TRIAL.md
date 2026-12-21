# Compare local models

With Ollama running and both tags installed, run in PowerShell from the repository

    .\.venv\Scripts\python.exe cedar_benchmark.py qwen2.5-coder:3b-instruct-q4_k_m qwen3:4b-instruct-2507-q4_K_M
    .\.venv\Scripts\python.exe scripts\eval_agent.py

The first script compares installed tags on five browser and chat cases. The second scores the selected model on sixteen requests. Tool execution is mocked. Chat cases check whether tools were avoided. Review answer quality separately. Run twice to distinguish cold starts from normal latency. Use Plan on a few real requests before trying Auto.
