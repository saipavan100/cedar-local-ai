# Changes

## 0.19.0 review build

- Preserves the Windows desktop launcher, browser session tools, local tasks, skill notes, cancellation and chat history features from the working copy.
- Recognizes more compound English instructions and checks application names before beginning a launch group. A failed or unverified step stops dependent work.
- Adds Dictate, Read reply and Stop voice through local Windows speech. No background listening or automatic submission.
- Keeps the current Qwen default. Model retention can now be limited per installation or process. Local Ollama requests no longer require the Python Ollama SDK at import time.
- Narrows automatic approval. Typing, workspace writes and Minikube state changes require review even in Auto.
- Updates setup and architecture documentation. The new checkout uses its own private data directory. It does not migrate existing sessions.

## Remaining work

End-to-end microphone testing, optional multilingual speech, targeted OCR and local vision fallback, and benchmarking on additional Windows configurations are pending. No DeskDive daemon, voice subscription or additional model is bundled. Performance results from this machine are not minimum hardware requirements.
