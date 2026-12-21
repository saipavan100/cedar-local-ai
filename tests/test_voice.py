"""No test requires audio hardware or executes PowerShell."""
import base64
import subprocess
from unittest.mock import MagicMock
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from agents import voice
from api import local_auth


@pytest.fixture
def client(monkeypatch):
    app = FastAPI()
    monkeypatch.setattr(local_auth, "_api_key", lambda: "test-voice")
    local_auth.install_auth(app)
    app.include_router(voice.router)
    return TestClient(app, base_url="http://127.0.0.1:8155", headers={
        "Authorization": "Bearer test-voice", "Origin": "http://127.0.0.1:8155",
        "X-Cedar-Voice": "1"})


@pytest.fixture
def process(monkeypatch):
    run = MagicMock()
    monkeypatch.setattr(voice, "_powershell", lambda: "powershell.exe")
    monkeypatch.setattr(voice.subprocess, "Popen", run)
    proc = run.return_value.__enter__.return_value
    proc.communicate.return_value = (b"Check the weather\r\n", None)
    proc.returncode = 0
    proc.poll.return_value = 0
    return run, proc


def post(client, method="dictate", **kwargs):
    return client.post("/settings/voice/" + method, json={"id": str(uuid4()), **kwargs})


def test_draft_only(client, process):
    run, proc = process
    assert post(client).json() == {"text": "Check the weather"}
    assert run.call_count == 1
    assert proc.communicate.call_args.kwargs["input"] == b""
    assert "-EncodedCommand" in run.call_args.args[0]


@pytest.mark.parametrize("header,value,code", [
    ("Authorization", "Bearer invalid", 401),
    ("Origin", "https://unrelated.invalid", 403),
    ("X-Cedar-Voice", "", 403),
])
def test_protected(client, process, header, value, code):
    client.headers[header] = value
    for name in ("dictate", "stop", "speak"):
        assert post(client, name, text="sample").status_code == code
    process[0].assert_not_called()


def test_speech_text_is_data(client, process):
    run, proc = process
    text = 'hello $(echo hello) " ; # \n\u0c05'
    assert post(client, "speak", text=text).json() == {"spoken": True}
    assert text not in str(run.call_args)
    assert base64.b64decode(proc.communicate.call_args.kwargs["input"]).decode() == text
    assert post(client, "speak", text="x"*601).status_code == 422
    assert post(client, "speak", text=" ").status_code == 422
    assert run.call_count == 1


def test_missing_recognizer(client, process):
    process[1].returncode = 11
    result = post(client)
    assert result.status_code == 503
    assert "English" in result.json()["detail"]


def test_stop_before_launch(client, process):
    job = {"id": str(uuid4())}
    assert client.post("/settings/voice/stop", json=job).is_success
    assert client.post("/settings/voice/dictate", json=job).status_code == 409
    process[0].assert_not_called()


def test_stop_running(client, process):
    proc = process[1]
    job = {"id": str(uuid4())}
    def cancel(**kwargs):
        voice.stop(voice.VoiceJob(**job))
        raise subprocess.TimeoutExpired("voice", .15)
    proc.communicate.side_effect = cancel
    proc.poll.return_value = None
    assert client.post("/settings/voice/dictate", json=job).status_code == 409
    proc.kill.assert_called_once()
    assert not voice._audio.locked()


def test_missing_windows(client, monkeypatch):
    monkeypatch.setattr(voice.sys, "platform", "linux")
    assert post(client).status_code == 503
    assert not voice._audio.locked()
