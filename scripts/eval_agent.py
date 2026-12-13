"""Score the real local model on free-form requests: does it pick the right tool?

Actions are stubbed (nothing opens). Run from C:\\LocalAI:
    .venv\\Scripts\\python.exe scripts\\eval_agent.py
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agents import desktop_automation as desktop  # noqa: E402
from agents.agent_loop import run_agent  # noqa: E402
from api.ollama_client import OllamaClient  # noqa: E402

# (request, expected first tool or None for a direct answer)
CASES = [
    ("open vs code", "launch_app"),
    ("I want to write some notes, bring up notepad", "launch_app"),
    ("can you start the calculator", "launch_app"),
    ("open outlook", "launch_app"),
    ("what windows do I have open right now?", "list_windows"),
    ("type 'buy milk' into notepad", "type_text"),
    ("what does my outlook inbox say?", "read_window"),
    ("play some lofi music", "search_web"),
    ("find telugu songs on youtube using brave", "search_web"),
    ("look up the latest python release", "search_web"),
    ("take me to github.com", "open_website"),
    ("what files do I have in my workspace?", "list_files"),
    ("show me what's inside bench.py", "read_file"),
    ("what is the difference between a list and a tuple in python?", None),
    ("write a python function that reverses a string", None),
    ("hi, how are you?", None),
]


def main():
    desktop.queue_action = lambda app, url=None: {
        "status": "awaiting_approval", "message": f"(stub) open {app} {url or ''}"}
    desktop.queue_typing = lambda window, text: {
        "status": "awaiting_approval", "message": f"(stub) type {text!r} into {window}"}
    desktop.read_window_text = lambda window: {"window": window, "text": "(stub) 3 unread emails"}
    client = OllamaClient()
    passed = 0
    for text, expected in CASES:
        start = time.time()
        try:
            run = run_agent(client, text)
            got = run["steps"][0]["tool"] if run["steps"] else None
            detail = run["steps"][0]["args"] if run["steps"] else run["answer"][:60].replace("\n", " ")
        except Exception as exc:  # report and keep scoring
            got, detail = "ERROR", str(exc)[:80]
        ok = got == expected
        passed += ok
        print(f"{'PASS' if ok else 'FAIL'} {time.time() - start:5.1f}s  {text!r}  -> {got} {detail}")
    print(f"\n{passed}/{len(CASES)} correct with {client.model}")


if __name__ == "__main__":
    main()
