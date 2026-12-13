import os
from typing import Any, Dict, Optional

from ollama import Client

from config import config

DEFAULT_MODEL = config.get("ollama.model", "qwen2.5-coder:3b-instruct-q4_k_m")
OLLAMA_HOST = os.environ.get("OLLAMA_HOST", config.get("ollama.host", "http://localhost:11434"))


class OllamaClient:
    """Thin wrapper over the local Ollama daemon. Localhost only."""

    def __init__(self, host: str = OLLAMA_HOST, model: str = DEFAULT_MODEL):
        if "localhost" not in host and "127.0.0.1" not in host:
            raise ValueError(f"Refusing non-local Ollama host: {host}")
        self.host = host
        self.model = model
        self._client = Client(host=host)

    def list_models(self) -> Dict[str, Any]:
        return self._client.list()

    def generate(self, prompt: str, stream: bool = False,
                 options: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        opts: Dict[str, Any] = {
            "temperature": config.get("performance.temperature", 0.2),
            "num_ctx": config.get("performance.max_context_tokens", 8192),
        }
        if options:
            opts.update(options)
        return self._client.generate(model=self.model, prompt=prompt, stream=stream, options=opts)
