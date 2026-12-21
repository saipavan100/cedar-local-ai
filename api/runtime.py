"""Discover local models and keep the selection separate from shared defaults."""
import copy
import threading
from pathlib import Path
from fastapi import HTTPException
from api.ollama_client import DEFAULT_MODEL

CHOICE = Path(__file__).resolve().parents[1] / "data" / "model.txt"
LOCK = threading.Lock()


def discover(base, requested=None):
    try:
        available = base.inventory()
    except Exception as error:
        raise HTTPException(503, "Cannot reach Ollama. Start Ollama and refresh.") from error
    models = [row for row in available if row.get("model") and not row.get("remote_host")
              and not row.get("remote_model") and not row["model"].lower().endswith("cloud")]
    if requested is None:
        try:
            requested = CHOICE.read_text(encoding="utf-8").strip()
        except OSError:
            requested = None
    preferences = [requested, DEFAULT_MODEL, "qwen2.5:3b"]
    def priority(row):
        for i, name in enumerate(preferences):
            if name and row["model"].casefold() == name.casefold():
                return i
        return len(preferences)
    return sorted(models, key=priority)


def select(base, requested=None, save=False):
    rows = discover(base, requested)
    for row in rows:
        name = row["model"]
        if requested and requested != name:
            continue
        try:
            info = base.inspect_model(name)
        except Exception as error:
            if requested:
                raise HTTPException(503, "Ollama could not inspect this model.") from error
            continue
        capabilities = info.get("capabilities") or []
        if info.get("remote_host") or info.get("remote_model"):
            continue
        if capabilities and "completion" not in capabilities:
            continue
        client = copy.copy(base)
        client.model = name
        client.native_router = True
        client.chat_only = "tools" not in capabilities
        if save:
            with LOCK:
                CHOICE.parent.mkdir(exist_ok=True)
                tmp = CHOICE.with_suffix(".tmp")
                tmp.write_text(name, encoding="utf-8")
                tmp.replace(CHOICE)
        return client, {"models": [r["model"] for r in rows], "selected": name,
                        "tools": not client.chat_only}
    raise HTTPException(400, "Choose an installed local chat model. Embedding and cloud models cannot be used.")
