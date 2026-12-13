import hashlib
import hmac
import json
import secrets
import time
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
API_KEY_FILE = DATA / "api_auth_key.txt"
SECRET_FILE = DATA / "session_signing_key.bin"
COOKIE_NAME = "cedar_session"
SESSION_SECONDS = 30 * 24 * 60 * 60  # localhost-only app; sign in monthly

def _secret():
    DATA.mkdir(parents=True, exist_ok=True)
    if not SECRET_FILE.exists():
        try:
            with SECRET_FILE.open("xb") as f:
                f.write(secrets.token_bytes(32))
        except FileExistsError:
            pass
    return SECRET_FILE.read_bytes()

def _api_key():
    try:
        return API_KEY_FILE.read_text(encoding="utf-8").strip()
    except OSError:
        return ""

def _signature(timestamp, secret):
    return hmac.new(
        secret,
        timestamp.encode("ascii"),
        hashlib.sha256
    ).hexdigest()

def _make_token():
    timestamp = str(int(time.time()))
    return timestamp + "." + _signature(timestamp, _secret())

def _valid_token(token):
    if not isinstance(token, str) or "." not in token:
        return False
    try:
        timestamp, supplied = token.split(".", 1)
        issued = int(timestamp)
        now = int(time.time())
        if issued > now + 60 or now - issued > SESSION_SECONDS:
            return False
        expected = _signature(timestamp, _secret())
        return hmac.compare_digest(supplied, expected)
    except (ValueError, TypeError, OSError):
        return False

def install_auth(app: FastAPI):
    @app.middleware("http")
    async def cedar_cookie_auth(request: Request, call_next):
        path = request.url.path
        protected = (
            path.startswith("/tools/files/") or
            path.startswith("/approvals") or
            path.startswith("/settings/") or
            path.startswith("/conversations/")
        )

        if protected:
            headers = list(request.scope.get("headers", []))
            has_authorization = any(
                name.lower() == b"authorization" for name, _ in headers
            )

            if not has_authorization:
                token = request.cookies.get(COOKIE_NAME, "")
                if _valid_token(token):
                    key = _api_key()
                    if key:
                        headers.append(
                            (b"authorization", ("Bearer " + key).encode("latin-1"))
                        )
                        request.scope["headers"] = headers

        return await call_next(request)

    @app.post("/auth/login")
    async def cedar_login(request: Request):
        try:
            body = await request.json()
            supplied = body.get("api_key", "")
        except Exception:
            supplied = ""

        expected = _api_key()
        if (
            not isinstance(supplied, str) or
            not expected or
            not hmac.compare_digest(supplied.strip(), expected)
        ):
            return JSONResponse(
                {"authenticated": False, "detail": "Invalid credentials"},
                status_code=401
            )

        response = JSONResponse({"authenticated": True})
        response.set_cookie(
            key=COOKIE_NAME,
            value=_make_token(),
            max_age=SESSION_SECONDS,
            httponly=True,
            secure=False,
            samesite="strict",
            path="/"
        )
        return response

    @app.get("/auth/status")
    async def cedar_auth_status(request: Request):
        return {"authenticated": _valid_token(
            request.cookies.get(COOKIE_NAME, "")
        )}

    @app.post("/auth/logout")
    async def cedar_logout():
        # Rotate the signing key, invalidating all existing sessions.
        DATA.mkdir(parents=True, exist_ok=True)
        temp = SECRET_FILE.with_suffix(".tmp")
        temp.write_bytes(secrets.token_bytes(32))
        temp.replace(SECRET_FILE)

        response = JSONResponse({"authenticated": False})
        response.delete_cookie(
            key=COOKIE_NAME,
            path="/",
            httponly=True,
            samesite="strict",
            secure=False
        )
        return response

