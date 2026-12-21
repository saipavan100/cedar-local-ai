# Performance and model selection

## Measured on 21 December 2026

These two synthetic, sequential Ollama generation calls used Qwen3 4B Instruct 2507 Q4_K_M on Windows 11, an i5-1135G7, Intel Iris Xe and roughly 20 GiB of RAM. Both used an 8192-token context limit, temperature zero and at most 28 output tokens. No GPU acceleration was assumed. The initial loaded-model list was empty.

| Probe | Input tokens | Output tokens | Load time | Total wall time | Decode tokens/s |
| --- | ---: | ---: | ---: | ---: | ---: |
| Cold short prompt | 15 | 3 | 7.44 s | 8.45 s | 8.93 |
| Warm repeated text | 918 | 22 | 0.006 s | 25.91 s | 5.95 |

The first prompt requested the single word Cedar. The second repeated a short benchmark sentence 150 times and requested a summary. Different prompt lengths make this unsuitable for a speedup claim. One observation per prompt cannot estimate typical latency. Model load time is part of wall time. Decode rate excludes prompt processing. The loaded-model list was empty again after the benchmark.

## Daily settings

For a burst of short tasks, keeping the model warm can avoid repeated load delays. Chat retains the original 30-minute setting. To request a shorter retention period for a single PowerShell launch, use the following with Cedar closed.

```powershell
$env:CEDAR_KEEP_ALIVE = "5m"
.\Cedar.exe
```

Use 0 for immediate release at the cost of reloading on the next turn. Whole seconds, minutes or hours up to 24 hours are accepted. An unset setting keeps the historical chat default and the Ollama server default for generation. The environment value overrides ollama.keep_alive in config.json. Keep the active model on SSD. A separate Ollama tray app can remain resident after Cedar exits.

## Evaluation

1. Record the model tag, context size, power mode, available RAM and active processes. Identify which Ollama server the client uses. The desktop host starts a private instance, so running ollama ps against the default instance may show a different model list.
2. Run the tests in [Contributing](../CONTRIBUTING.md). Use a clean checkout without personal data. The baseline recorded 195 passes and one skip with a temporary SOCKS import workaround. The integrated review build recorded 260 passes and one skip without that workaround. The Windows symlink test was skipped. These counts include different test sets.
3. For routing checks start a local Ollama instance and run `.\.venv\Scripts\python.exe scripts\eval_agent.py`. The script scores the first selected tool on sample requests. This is a routing measure, not a desktop success rate.
4. Repeat identical representative requests at least five times per configuration. Record cold and warm latency separately, peak memory, CPU, failures, approval outcomes and successful recoveries. Verify visible outcomes independently of the assistant answer. Do not count an unverified result as success.

No end-to-end success rate or before-and-after latency improvement has been established. Compare structured prompts and routing tests before considering fine-tuning. Keep optional speech and vision models unloaded unless measurements justify them.
