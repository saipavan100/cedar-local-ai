# Cedar prompt checks

The [106 English prompts](../tests/cedar_prompts.txt) are grouped by conversation. A heading resets history. The Browser group turns on Browser mode. Voice examples enter as transcripts.

Run this from the repository in PowerShell to print each first route.

```powershell
.\.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider -q -s tests/test_runtime.py::test_prompt_routing_matrix
```

The test posts each prompt to the chat API with temporary storage. It checks which handler receives the request. It replaces the model, browser, desktop launches, terminal execution, file search and diagnostics with recording functions. No microphone, account or live model is required.

| First route | Prompts | What remains to check |
|---|---:|---|
| General model agent | 65 | Tool selection, answer accuracy and task completion |
| Browser | 11 | Real pages, signed-in state, playback and verification |
| Terminal planner | 9 | Generated command, approval and actual output |
| Diagnostics, control and app groups | 21 | Local permissions, installed tools and changing machine state |

The route count is a regression baseline. A route can be correct even if the eventual task fails. For example, a model receiving a multi-part request may answer only part of it. Inspect the final response against each requested item before counting a live success.

## Additional checks

The numbered system questions have separate API tests with controlled power, RAM and disk readings. Power tests distinguish external power from active charging. The Minikube test simulates a state change between request and approval. Video tests simulate the current player and reject unrelated pages. These checks do not start a cluster or open YouTube.

For live testing, repeat the three system questions in a new chat. Compare battery state with the Windows battery indicator, available RAM with Task Manager and free space with This PC. Values can change between samples. Storage ranks fixed drives by free bytes, excluding drives that could not be inspected.

On December 21, 2026 the isolated routing sweep passed and the three system checks returned live Windows readings. A wider suite triggered a blocked connection to Visual Studio telemetry. Full-suite and end-to-end completion remain unverified.
