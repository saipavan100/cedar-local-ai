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
        root = Path(__file__).resolve().parent
        path = Path(os.environ.get("LOCALAI_CONFIG", root / "config.json"))
        settings = json.loads(path.read_text(encoding="utf-8-sig"))
        settings["workspace"] = {"root": str(root / "workspace")}
        return settings

    def get(self, key: str, default=None):
        val = self._config
        for part in key.split("."):
            if not isinstance(val, dict) or part not in val:
                return default
            val = val[part]
        return val


config = Config()
