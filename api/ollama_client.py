import os
import asyncio
from agents import jobs
from urllib.parse import urlsplit
from typing import Any, Dict, Optional

import httpx
from ollama import Client

from config import config

DEFAULT_MODEL = config.get("ollama.model", "qwen3:4b-instruct-2507-q4_K_M")
OLLAMA_HOST = os.environ.get("OLLAMA_HOST", config.get("ollama.host", "http://localhost:11434"))


class OllamaClient:
    """Thin wrapper over the local Ollama daemon. Localhost only."""

    def __init__(self, host: str = OLLAMA_HOST, model: str = DEFAULT_MODEL):
        address = urlsplit(host)
        if (address.scheme != "http" or address.hostname not in {"localhost", "127.0.0.1", "::1"}
                or address.username is not None or address.path not in ("", "/") or address.query or address.fragment):
            raise ValueError(f"Refusing non-local Ollama host: {host}")
        self.host = host
        self.model = model
        self.native_router = True
        self.chat_only = False
        self._client = Client(host=host, timeout=config.get("ollama.timeout", 120), trust_env=False)

    def inventory(self):
        response = httpx.get(self.host.rstrip("/") + "/api/tags", timeout=4, trust_env=False)
        response.raise_for_status()
        return response.json()["models"]

    def inspect_model(self, name):
        response = httpx.post(self.host.rstrip("/") + "/api/show", json={"model": name},
                              timeout=10, trust_env=False)
        response.raise_for_status()
        return response.json()

    def list_models(self) -> Dict[str, Any]:
        return {"models": self.inventory()}

    def generate(self, prompt: str, stream: bool = False,
                 options: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        opts: Dict[str, Any] = {
            "temperature": config.get("performance.temperature", 0.2),
            "num_ctx": config.get("performance.max_context_tokens", 8192),
        }
        if options:
            opts.update(options)
        result = self._client.generate(model=self.model, prompt=prompt, stream=stream, options=opts)
        return result if stream else result.model_dump()

    def chat(self, messages, tools=None) -> Dict[str, Any]:
        """One chat turn. Returns the assistant message as a plain dict."""
        opts = {
            "temperature": 0,  # tool choice should be deterministic
            "num_ctx": config.get("performance.max_context_tokens", 8192),
        }
        if jobs.current.get():
            jobs.check("Waiting for the local model")
            async def run():
                async with httpx.AsyncClient(timeout=config.get("ollama.timeout", 120), trust_env=False) as session:
                    payload = {"model":self.model,"messages":messages,"options":opts,
                               "stream":False,"keep_alive":"30m"}
                    if tools:
                        payload["tools"] = tools
                    reply = await jobs.interruptible(session.post(self.host.rstrip("/")+"/api/chat", json=payload))
                    reply.raise_for_status()
                    message = reply.json()["message"]
                    message["_native_only"] = self.native_router
                    return message
            return asyncio.run(run())
        response = self._client.chat(
            model=self.model, messages=messages, tools=tools, options=opts,
            keep_alive="30m",  # avoid a ~16 s reload after Ollama's default 5 min idle
        )
        message = response.message.model_dump()
        message["_native_only"] = self.native_router
        return message
