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
        self.native_router = model.startswith(("qwen3:4b-instruct", "qwen2.5:3b"))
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

    def chat(self, messages, tools=None) -> Dict[str, Any]:
        """One chat turn. Returns the assistant message as a plain dict."""
        opts = {
            "temperature": 0,  # tool choice should be deterministic
            "num_ctx": config.get("performance.max_context_tokens", 8192),
        }
        response = self._client.chat(
            model=self.model, messages=messages, tools=tools, options=opts,
            keep_alive="30m",  # avoid a ~16 s reload after Ollama's default 5 min idle
        )
        return response.message.model_dump()
