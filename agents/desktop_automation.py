
"""Cedar controlled desktop launcher. Actions require authenticated approval."""
import ipaddress
import json
import re
import secrets
import shutil
import subprocess
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(r"C:\LocalAI")
KEY_FILE = ROOT / "data" / "api_auth_key.txt"
AUDIT_FILE = ROOT / "data" / "desktop_automation_audit.jsonl"

APP_PATHS = {
    "vscode": [
        "code",
        r"C:\Program Files\Microsoft VS Code\Code.exe",
        str(Path.home() / "AppData/Local/Programs/Microsoft VS Code/Code.exe"),
    ],
    "notepad": ["notepad.exe"],
    "calculator": ["calc.exe"],
    "explorer": ["explorer.exe"],
    "chrome": [
        "chrome.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        str(Path.home() / "AppData/Local/Google/Chrome/Application/chrome.exe"),
    ],
    "brave": [
        "brave.exe",
        r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe",
        str(Path.home() / "AppData/Local/BraveSoftware/Brave-Browser/Application/brave.exe"),
    ],
    "edge": [
        "msedge.exe",
        r"C:\Program Files (x86)\Microsoft/Edge/Application/msedge.exe",
        r"C:\Program Files\Microsoft/Edge/Application/msedge.exe",
    ],
}

ALIASES = {
    "vs code": "vscode",
    "visual studio code": "vscode",
    "vscode": "vscode",
    "notepad": "notepad",
    "calculator": "calculator",
    "calc": "calculator",
    "file explorer": "explorer",
    "explorer": "explorer",
    "chrome": "chrome",
    "google chrome": "chrome",
    "edge": "edge",
    "microsoft edge": "edge",
    "brave": "brave",
    "brave browser": "brave",
}

LOCK = threading.Lock()
PENDING = {}
TTL_SECONDS = 300


def audit(action, details, outcome):
    AUDIT_FILE.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "action": action,
        "details": str(details)[:500],
        "outcome": outcome,
    }
    with AUDIT_FILE.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(entry) + "\n")


def validate_url(url):
    if not isinstance(url, str) or len(url) > 2048:
        raise ValueError("Invalid or excessively long website address.")

    parsed = urlsplit(url.strip())

    if parsed.scheme.lower() not in ("http", "https"):
        raise ValueError("Only public HTTP and HTTPS websites are allowed.")

    if not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("Website address is invalid.")

    host = parsed.hostname.rstrip(".").lower()

    if host in ("localhost",) or host.endswith((".localhost", ".local", ".internal")):
        raise ValueError("Local and internal addresses are blocked.")

    try:
        address = ipaddress.ip_address(host)
        if not address.is_global:
            raise ValueError("Private, loopback and reserved IP addresses are blocked.")
    except ValueError as exc:
        if "blocked" in str(exc):
            raise
        if re.fullmatch(r"[0-9.]+", host):
            raise ValueError("Invalid IP address.")

    if not re.fullmatch(r"[a-z0-9.-]+", host):
        raise ValueError("Invalid website hostname.")

    if ".." in host or host.startswith(".") or host.endswith("."):
        raise ValueError("Invalid website hostname.")

    return url.strip()


def resolve_executable(app):
    if app not in APP_PATHS:
        raise ValueError("Application is not allowlisted.")

    for candidate in APP_PATHS[app]:
        found = shutil.which(candidate)
        if found:
            return found

        path = Path(candidate)
        if path.is_absolute() and path.is_file():
            return str(path)

    raise FileNotFoundError(
        "Could not find " + app + ". Check that it is installed."
    )


def launch_action(item):
    app = item["app"]
    url = item.get("url")

    executable = resolve_executable(app)
    args = [executable]
    if url:
        args.append(validate_url(url))

    process = subprocess.Popen(
        args,
        cwd=str(ROOT / "workspace"),
        shell=False,
        close_fds=True,
    )

    time.sleep(0.35)
    if process.poll() is not None:
        raise RuntimeError("The application exited immediately.")

    return {
        "status": "launched",
        "app": app,
        "url": url,
        "pid": process.pid,
    }


def normalize_app(name):
    key = str(name or "").strip().lower()
    key = ALIASES.get(key, key)
    if key not in APP_PATHS:
        raise ValueError(
            "Unknown or not allow-listed app: " + str(name)[:60] +
            ". Allowed: " + ", ".join(sorted(APP_PATHS))
        )
    return key


def queue_action(app, url=None):
    """Queue an app launch (optionally opening a URL) for dashboard approval."""
    action = {
        "app": normalize_app(app),
        "url": validate_url(url) if url else None,
    }

    with LOCK:
        # Remove expired approvals and cap outstanding requests.
        now = time.monotonic()
        for key in list(PENDING):
            if PENDING[key]["expires"] <= now:
                PENDING.pop(key, None)

        if len(PENDING) >= 20:
            raise ValueError("There are already 20 pending desktop actions. Review them first.")

        action_id = uuid.uuid4().hex
        PENDING[action_id] = {**action, "expires": now + TTL_SECONDS}

    label = action["app"] + ((" -> " + action["url"]) if action["url"] else "")
    audit("prepare", label, "awaiting_user_approval")
    return {
        "status": "awaiting_approval",
        "action_id": action_id,
        "message": "Queued: open " + label +
                   ". Approve it in the Desktop Automation panel within 5 minutes.",
    }


def pending_items():
    now = time.monotonic()
    items = []

    with LOCK:
        for key in list(PENDING):
            item = PENDING[key]
            remaining = int(item["expires"] - now)
            if remaining <= 0:
                PENDING.pop(key, None)
                continue

            items.append({
                "id": key,
                "app": item["app"],
                "url": item.get("url"),
                "expires_in_seconds": remaining,
            })

    return items


def decide(action_id, approved):
    with LOCK:
        item = PENDING.pop(action_id, None)

    if item is None:
        raise KeyError("Action not found, expired or already used.")

    if time.monotonic() > item["expires"]:
        audit("expire", item["app"], "expired")
        raise ValueError("Approval expired. Please submit the request again.")

    if not approved:
        audit("reject", item["app"], "rejected_by_user")
        return {"status": "rejected", "app": item["app"]}

    label = item["app"] + ((" " + item["url"]) if item.get("url") else "")
    audit("approve", label, "approved_by_user")

    try:
        result = launch_action(item)
        audit("launch", label, "success")
        return result
    except Exception as exc:
        audit("launch", label + ": " + str(exc), "failed")
        raise


def register_routes(app):
    from fastapi import Header, HTTPException

    def authorize(authorization):
        try:
            expected = KEY_FILE.read_text(encoding="utf-8").strip()
        except OSError:
            expected = ""

        supplied = ""
        if isinstance(authorization, str) and authorization.startswith("Bearer "):
            supplied = authorization[7:].strip()

        if not expected or not supplied or not secrets.compare_digest(supplied, expected):
            raise HTTPException(
                status_code=401,
                detail="Authentication required",
                headers={"WWW-Authenticate": "Bearer"},
            )

    @app.get("/automation/desktop/pending")
    async def desktop_pending(authorization: str = Header(default="")):
        authorize(authorization)
        return {"items": pending_items()}

    @app.post("/automation/desktop/{action_id}/approve")
    async def desktop_approve(action_id: str, authorization: str = Header(default="")):
        authorize(authorization)
        try:
            return decide(action_id, True)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc)[:300])

    @app.post("/automation/desktop/{action_id}/reject")
    async def desktop_reject(action_id: str, authorization: str = Header(default="")):
        authorize(authorization)
        try:
            return decide(action_id, False)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
