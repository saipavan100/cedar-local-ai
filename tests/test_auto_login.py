import json
import time

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from api import local_auth

CODE = "a" * 64


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(local_auth, "LOGIN_CODE_FILE", tmp_path / "login_code.json")
    monkeypatch.setattr(local_auth, "SECRET_FILE", tmp_path / "session_signing_key.bin")
    monkeypatch.setattr(local_auth, "DATA", tmp_path)
    app = FastAPI()
    local_auth.install_auth(app)
    return TestClient(app)


def write_code(expires_in=120, code=CODE):
    local_auth.LOGIN_CODE_FILE.write_text(json.dumps({"code": code, "expires": time.time() + expires_in}))


def signed_in(client):
    return client.get("/auth/status").json()["authenticated"]


def test_valid_code_signs_in_once(client):
    write_code()
    r = client.get(f"/auth/open?code={CODE}", follow_redirects=False)
    assert r.status_code == 303 and "cedar_session" in r.cookies
    assert not local_auth.LOGIN_CODE_FILE.exists()  # consumed
    client.cookies.clear()
    client.get(f"/auth/open?code={CODE}")  # replay
    assert not signed_in(client)


@pytest.mark.parametrize("code,expires_in", [("b" * 64, 120), (CODE, -1)])
def test_wrong_or_expired_code_rejected_and_burned(client, code, expires_in):
    write_code(expires_in)
    client.get(f"/auth/open?code={code}")
    assert not signed_in(client)
    assert not local_auth.LOGIN_CODE_FILE.exists()  # a wrong guess burns the code


def test_no_code_file(client):
    client.get(f"/auth/open?code={CODE}")
    assert not signed_in(client)
