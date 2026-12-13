import json
import os
from pathlib import Path
from typing import Any, Optional


class Config:
    _instance: Optional["Config"] = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._config = cls._instance._load()
        return cls._instance

    def _load(self) -> dict:
        # config.json is the runtime config (no yaml dependency, ponytail).
        path = Path(os.environ.get("LOCALAI_CONFIG", r"C:\LocalAI\config.json"))
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
        return {
            "ollama": {"host": "http://localhost:11434", "model": "qwen2.5-coder:3b-instruct-q4_k_m"},
            "workspace": {"root": r"C:\LocalAI\workspace",
                          "allowed_dirs": [r"C:\LocalAI\workspace", r"C:\LocalAI\docs", r"C:\LocalAI\scripts"]},
            "security": {"read_only_mode": True, "require_approval_for_write": True, "allowed_commands": []},
            "performance": {"max_context_tokens": 8192, "temperature": 0.2, "top_p": 0.9},
        }

    def get(self, key: str, default=None):
        val = self._config
        for part in key.split("."):
            if not isinstance(val, dict) or part not in val:
                return default
            val = val[part]
        return val


config = Config()
