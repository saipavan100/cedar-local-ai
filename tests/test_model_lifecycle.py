"""Offline tests for local Ollama requests. No model or listening server needed."""
import contextlib

import httpx
import pytest

from agents import jobs
from api import ollama_client as api


@pytest.fixture(autouse=True)
def clean_config(monkeypatch):
    monkeypatch.delenv("CEDAR_KEEP_ALIVE", raising=False)
    monkeypatch.delitem(api.config._config["ollama"], "keep_alive", raising=False)


@pytest.mark.parametrize("value", [-1, True, False, 3.5, "-1", "1.5m", "25h", "86401s", "1d", ""])
def test_keep_alive_rejects_invalid_duration(monkeypatch, value):
    monkeypatch.setitem(api.config._config["ollama"], "keep_alive", value)
    with pytest.raises(ValueError, match="keep_alive"):
        api.OllamaClient()


@pytest.mark.parametrize("duration", [0, "90s", "10m", "24h"])
def test_keep_alive_config(monkeypatch, duration):
    monkeypatch.setitem(api.config._config["ollama"], "keep_alive", duration)
    assert api.OllamaClient().keep_alive == duration
    monkeypatch.setenv("CEDAR_KEEP_ALIVE", "0")
    assert api.OllamaClient().keep_alive == 0


@pytest.mark.parametrize("value,expected", [(None, "30m"), ("0", 0), ("3m", "3m")])
def test_local_chat_generate_and_stream(monkeypatch, value, expected):
    if value is not None:
        monkeypatch.setenv("CEDAR_KEEP_ALIVE", value)
    monkeypatch.setenv("ALL_PROXY", "socks5://127.0.0.1:9")
    sent = []

    def post(url, *, json, timeout, trust_env):
        assert trust_env is False
        sent.append(json)
        return httpx.Response(200, request=httpx.Request("POST", url),
                              json={"message": {"content": "ready"}, "response": "ready"})

    @contextlib.contextmanager
    def stream(method, url, **kwargs):
        post(url, **kwargs)
        yield httpx.Response(200, request=httpx.Request(method, url),
                             content=b'{"response":"ok"}\n{"done":true}\n')

    monkeypatch.setattr(api.httpx, "post", post)
    monkeypatch.setattr(api.httpx, "stream", stream)
    client = api.OllamaClient()
    assert client.chat([]) == {"content": "ready", "_native_only": True}
    assert sent[0]["keep_alive"] == expected
    assert client.generate("test")["response"] == "ready"
    assert list(client.generate("test", stream=True)) == [{"response": "ok"}, {"done": True}]
    for payload in sent[1:]:
        if value is None:
            assert "keep_alive" not in payload
        else:
            assert payload["keep_alive"] == expected


def test_interruptible_local_chat(monkeypatch):
    monkeypatch.setenv("CEDAR_KEEP_ALIVE", "0")

    async def post(self, url, *, json):
        assert json["keep_alive"] == 0
        assert json["tools"] == [{"type": "function"}]
        return httpx.Response(200, request=httpx.Request("POST", url),
                              json={"message": {"content": "local reply"}})

    monkeypatch.setattr(api.httpx.AsyncClient, "post", post)
    client = api.OllamaClient()
    token = jobs.start("test-lifecycle")
    try:
        assert client.chat([], tools=[{"type": "function"}])["content"] == "local reply"
        jobs.cancel("test-lifecycle")
        with pytest.raises(jobs.Stopped):
            client.chat([])
    finally:
        jobs.finish("test-lifecycle", token)


@pytest.mark.parametrize("host", ["https://localhost", "http://localhost.example",
                                  "http://user@localhost", "http://localhost/foo"])
def test_nonlocal_host_blocked(host):
    with pytest.raises(ValueError):
        api.OllamaClient(host=host)
