
"""Cedar controlled desktop launcher. Actions require authenticated approval."""
import difflib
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


START_APPS_TTL = 600
_start_apps_cache = {"at": -START_APPS_TTL, "apps": {}}


def start_apps():
    """Installed apps from the Start menu: display name -> AppID (cached 10 min)."""
    now = time.monotonic()
    if now - _start_apps_cache["at"] < START_APPS_TTL:
        return _start_apps_cache["apps"]
    out = subprocess.run(
        ["powershell.exe", "-NoProfile", "-Command",
         "Get-StartApps | Select-Object Name, AppID | ConvertTo-Json -Compress"],
        capture_output=True, text=True, encoding="utf-8", timeout=30,
    )
    data = json.loads(out.stdout or "[]")
    if isinstance(data, dict):
        data = [data]
    apps = {d["Name"]: d["AppID"] for d in data if d.get("Name") and d.get("AppID")}
    _start_apps_cache.update(at=now, apps=apps)
    return apps


def resolve_app(name):
    """Map a spoken app name to a launch target: allow-listed exe or Start-menu app."""
    key = str(name or "").strip()
    low = key.lower()
    if not low or len(low) > 80:
        raise ValueError("App name is empty or too long.")
    alias = ALIASES.get(low, low)
    if alias in APP_PATHS:
        return {"app": alias, "appid": None}

    apps = start_apps()
    by_low = {n.lower(): n for n in apps}
    if low in by_low:
        match = by_low[low]
    else:
        hits = [n for n in apps if low in n.lower()]
        if not hits:
            close = difflib.get_close_matches(low, list(by_low), n=5, cutoff=0.85)
            hits = [by_low[c] for c in close]
        if not hits:
            raise ValueError("No installed app matches '" + key[:60] + "'.")
        starts = [n for n in hits if n.lower().startswith(low)]
        hits = starts or hits
        if len(hits) > 1:
            raise ValueError("Several apps match '" + key[:60] + "': " +
                             ", ".join(sorted(hits)[:6]) + ". Use the exact name.")
        match = hits[0]
    return {"app": match, "appid": apps[match]}


def visible_windows():
    """(handle, title) of visible top-level windows."""
    import win32gui

    found = []

    def collect(hwnd, _):
        if win32gui.IsWindowVisible(hwnd):
            title = win32gui.GetWindowText(hwnd).strip()
            if title and title != "Program Manager":
                found.append((hwnd, title))

    win32gui.EnumWindows(collect, None)
    return found


def find_window(name):
    low = str(name or "").strip().lower()
    if not low:
        raise ValueError("Window name is empty.")
    windows = visible_windows()
    exact = [w for w in windows if w[1].lower() == low]
    hits = exact or [w for w in windows if low in w[1].lower()]
    if not hits and " - " in low:
        # Titles change ("Untitled - Notepad" -> "notes - Notepad"); fall back to the app part.
        app = low.rsplit(" - ", 1)[1].strip()
        hits = [w for w in windows if w[1].lower().endswith(app)]
    if not hits:
        titles = sorted({t for _, t in windows})[:12]
        raise ValueError("No open window matches '" + str(name)[:60] +
                         "'. Open windows: " + "; ".join(titles))
    return hits[0]


def launch_action(item):
    if item.get("appid"):
        # Works for Store apps (e.g. new Outlook) and classic apps alike.
        subprocess.Popen(
            ["explorer.exe", "shell:AppsFolder\\" + item["appid"]],
            shell=False, close_fds=True,
        )
        return {"status": "launched", "app": item["app"]}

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
    # Store-app stubs (notepad.exe, calc.exe on Windows 11) hand off and exit 0.
    if process.poll() not in (None, 0):
        raise RuntimeError("The application exited with an error.")

    return {
        "status": "launched",
        "app": app,
        "url": url,
        "pid": process.pid,
    }


TEXT_TYPES = {"Text", "ListItem", "DataItem", "TreeItem", "Hyperlink", "Header",
              "HeaderItem", "Edit", "Document", "Button", "MenuItem", "TabItem"}


def read_window_text(name, max_chars=4000, max_elements=1500):
    """Visible text of a window via UI Automation (read-only)."""
    from pywinauto import Desktop

    hwnd, title = find_window(name)
    window = Desktop(backend="uia").window(handle=hwnd)
    lines, last, total = [], None, 0
    for i, element in enumerate(window.iter_descendants()):
        if i >= max_elements:
            break
        info = element.element_info
        if info.control_type not in TEXT_TYPES:
            continue
        text = (info.name or "").strip()
        if info.control_type in ("Edit", "Document"):
            try:  # full document body via the UIA text pattern
                text = (element.iface_text.DocumentRange.GetText(max_chars) or text).strip()
            except Exception:
                try:
                    text = (element.get_value() or text).strip()
                except Exception:
                    pass
        # Drop icon-font glyphs (Unicode private use area).
        text = "".join(c for c in text if not 0xE000 <= ord(c) <= 0xF8FF).strip()
        if not text or text == last:
            continue
        last = text
        lines.append(text)
        total += len(text) + 1
        if total >= max_chars:
            break
    return {"window": title, "text": "\n".join(lines)[:max_chars]}


def type_action(item):
    from pywinauto import Desktop

    hwnd, title = find_window(item["window"])
    window = Desktop(backend="uia").window(handle=hwnd)
    window.set_focus()
    # Paste instead of keystrokes: Windows 11 apps drop/duplicate fast synthetic keys.
    # shortcut: only a text clipboard is restored afterwards (images etc. are lost).
    import win32clipboard as cb

    cb.OpenClipboard()
    try:
        previous = cb.GetClipboardData(cb.CF_UNICODETEXT) if cb.IsClipboardFormatAvailable(cb.CF_UNICODETEXT) else None
        cb.EmptyClipboard()
        cb.SetClipboardData(cb.CF_UNICODETEXT, item["text"].replace("\r\n", "\n").replace("\n", "\r\n"))
    finally:
        cb.CloseClipboard()
    try:
        window.type_keys("^v")
        time.sleep(0.3)  # let the target read the clipboard before restoring it
    finally:
        cb.OpenClipboard()
        try:
            cb.EmptyClipboard()
            if previous is not None:
                cb.SetClipboardData(cb.CF_UNICODETEXT, previous)
        finally:
            cb.CloseClipboard()
    return {"status": "typed", "window": title, "characters": len(item["text"])}


def normalize_app(name):
    key = str(name or "").strip().lower()
    key = ALIASES.get(key, key)
    if key not in APP_PATHS:
        raise ValueError(
            "Unknown or not allow-listed app: " + str(name)[:60] +
            ". Allowed: " + ", ".join(sorted(APP_PATHS))
        )
    return key


def _queue(item, label):
    with LOCK:
        # Remove expired approvals and cap outstanding requests.
        now = time.monotonic()
        for key in list(PENDING):
            if PENDING[key]["expires"] <= now:
                PENDING.pop(key, None)

        if len(PENDING) >= 20:
            raise ValueError("There are already 20 pending desktop actions. Review them first.")

        action_id = uuid.uuid4().hex
        PENDING[action_id] = {**item, "label": label, "expires": now + TTL_SECONDS}

    audit("prepare", label, "awaiting_user_approval")
    return {
        "status": "awaiting_approval",
        "action_id": action_id,
        "message": "Queued: " + label +
                   ". Approve it in the Desktop Automation panel within 5 minutes.",
    }


def queue_action(app, url=None):
    """Queue an app launch (a browser may also open a URL) for dashboard approval."""
    if url:
        item = {"kind": "launch", "app": normalize_app(app), "appid": None, "url": validate_url(url)}
    else:
        item = {"kind": "launch", **resolve_app(app), "url": None}
    label = "open " + item["app"] + ((" -> " + item["url"]) if item["url"] else "")
    return _queue(item, label)


def queue_typing(window, text):
    """Queue typing text into an open window for dashboard approval."""
    if not isinstance(text, str) or not text or len(text) > 2000:
        raise ValueError("Text must be 1-2000 characters.")
    _, title = find_window(window)
    preview = text if len(text) <= 80 else text[:77] + "..."
    item = {"kind": "type", "window": title, "text": text}
    return _queue(item, 'type "' + preview + '" into ' + title)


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
                "label": item["label"],
                "app": item.get("app", ""),
                "url": item.get("url"),
                "expires_in_seconds": remaining,
            })

    return items


def decide(action_id, approved):
    with LOCK:
        item = PENDING.pop(action_id, None)

    if item is None:
        raise KeyError("Action not found, expired or already used.")

    label = item["label"]
    if time.monotonic() > item["expires"]:
        audit("expire", label, "expired")
        raise ValueError("Approval expired. Please submit the request again.")

    if not approved:
        audit("reject", label, "rejected_by_user")
        return {"status": "rejected", "label": label}

    audit("approve", label, "approved_by_user")

    try:
        result = type_action(item) if item["kind"] == "type" else launch_action(item)
        audit("execute", label, "success")
        return result
    except Exception as exc:
        audit("execute", label + ": " + str(exc), "failed")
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
