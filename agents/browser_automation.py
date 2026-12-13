"""Approval-controlled natural-language browser task queue."""

import json
import secrets
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from agents.browser_agent import BrowserAgent

ROOT = Path(r"C:\LocalAI")
KEY_FILE = ROOT / "data" / "api_auth_key.txt"
AUDIT_FILE = ROOT / "data" / "browser_automation_audit.jsonl"

LOCK = threading.Lock()
PENDING = {}
JOBS = {}
TTL_SECONDS = 300
MAX_PENDING = 20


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


def pending_items():
    now = time.monotonic()
    result = []
    with LOCK:
        for key in list(PENDING):
            item = PENDING[key]
            remaining = int(item["expires"] - now)
            if remaining <= 0:
                PENDING.pop(key, None)
                continue
            result.append({
                "id": key,
                "operation": item["operation"],
                "url": item["url"],
                "description": item.get("description", ""),
                "expires_in_seconds": remaining,
            })
    return result


def _worker(action_id, item):
    try:
        result = BrowserAgent().run_task(item)
        with LOCK:
            JOBS[action_id] = {
                "status": "closed",
                "result": result,
            }
        audit("execute", item, "browser_closed")
    except Exception as exc:
        with LOCK:
            JOBS[action_id] = {
                "status": "failed",
                "error": str(exc)[:300],
            }
        audit("execute", item, "failed: " + str(exc)[:200])


def decide(action_id, approved):
    with LOCK:
        item = PENDING.pop(action_id, None)

    if item is None:
        raise KeyError("Browser request not found, expired or already used.")

    if time.monotonic() > item["expires"]:
        audit("expire", item, "expired")
        raise ValueError("Approval expired. Submit the request again.")

    if not approved:
        audit("reject", item, "rejected_by_user")
        return {"status": "rejected"}

    with LOCK:
        JOBS[action_id] = {"status": "starting"}

    audit("approve", item, "approved_by_user")
    thread = threading.Thread(
        target=_worker,
        args=(action_id, item),
        name="cedar-browser-" + action_id[:8],
        daemon=True,
    )
    thread.start()
    return {"status": "started", "job_id": action_id}


def job_status(action_id):
    with LOCK:
        return JOBS.get(action_id, {"status": "not_found"})



def register_routes(app):
    from fastapi import Header, HTTPException, Request
    from api.local_auth import COOKIE_NAME, _valid_token

    def authorize(request):
        token = request.cookies.get(COOKIE_NAME, "")
        try:
            valid = bool(token) and bool(_valid_token(token))
        except Exception:
            valid = False

        if not valid:
            raise HTTPException(
                status_code=401,
                detail="Cedar session authentication required",
            )

    @app.get("/automation/browser/pending")
    async def browser_pending(request: Request):
        authorize(request)
        return {"items": pending_items()}

    @app.get("/automation/browser/jobs/{action_id}")
    async def browser_job(action_id: str, request: Request):
        authorize(request)
        return job_status(action_id)

    @app.post("/automation/browser/{action_id}/approve")
    async def browser_approve(action_id: str, request: Request):
        authorize(request)
        try:
            return decide(action_id, True)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/automation/browser/{action_id}/reject")
    async def browser_reject(action_id: str, request: Request):
        authorize(request)
        try:
            return decide(action_id, False)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
