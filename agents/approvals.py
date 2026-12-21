"""One approval queue for every action, plus the Manual / Auto / Plan mode.

Tools queue an action with a human-readable label and a function that performs it.
Nothing runs until decide(id, True) is called (the user clicking Approve, or the
agent loop itself when the mode is "auto").
"""

import json
from agents import jobs
import secrets
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KEY_FILE = ROOT / "data" / "api_auth_key.txt"
AUDIT_FILE = ROOT / "data" / "approvals_audit.jsonl"
SETTINGS_FILE = ROOT / "data" / "settings.json"

MODES = ("manual", "auto", "plan")
TTL_SECONDS = 300
MAX_PENDING = 20

LOCK = threading.Lock()
PENDING = {}


def audit(action, label, outcome):
    AUDIT_FILE.parent.mkdir(parents=True, exist_ok=True)
    entry = {"timestamp": datetime.now(timezone.utc).isoformat(), "action": action,
             "label": str(label)[:500], "outcome": str(outcome)[:300]}
    with AUDIT_FILE.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(entry) + "\n")


# -- Mode ----------------------------------------------------------------

def get_mode():
    try:
        mode = json.loads(SETTINGS_FILE.read_text(encoding="utf-8")).get("mode")
    except (OSError, ValueError):
        mode = None
    return mode if mode in MODES else "manual"  # fail safe: unknown means manual


def set_mode(mode):
    if mode not in MODES:
        raise ValueError("mode must be one of: " + ", ".join(MODES))
    SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = SETTINGS_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps({"mode": mode}), encoding="utf-8")
    tmp.replace(SETTINGS_FILE)
    audit("mode", mode, "changed")
    return mode


# -- Queue ---------------------------------------------------------------

def queue(kind, label, run):
    """Hold an action until approved. `run` is called with no arguments on approval."""
    jobs.check()
    with LOCK:
        now = time.monotonic()
        for key in [k for k, v in PENDING.items() if v["expires"] <= now]:
            PENDING.pop(key, None)
        if len(PENDING) >= MAX_PENDING:
            raise ValueError(f"There are already {MAX_PENDING} pending actions. Review them first.")
        action_id = uuid.uuid4().hex
        PENDING[action_id] = {"kind": kind, "label": label, "run": run, "expires": now + TTL_SECONDS}
    if jobs.current.get():
        jobs.current.get().pending.append(action_id)
    audit("prepare", label, "awaiting_user_approval")
    return {"status": "awaiting_approval", "action_id": action_id, "kind": kind, "label": label,
            "message": "Waiting for your approval: " + label}


def pending_items():
    now = time.monotonic()
    with LOCK:
        for key in [k for k, v in PENDING.items() if v["expires"] <= now]:
            PENDING.pop(key, None)
        return [{"id": k, "kind": v["kind"], "label": v["label"],
                 "expires_in_seconds": int(v["expires"] - now)} for k, v in PENDING.items()]


def decide(action_id, approved):
    with LOCK:
        item = PENDING.pop(action_id, None)  # one-shot: an id can be decided only once
    if item is None:
        raise KeyError("Action not found, expired or already decided.")
    label = item["label"]
    if time.monotonic() > item["expires"]:
        audit("expire", label, "expired")
        raise ValueError("Approval expired. Ask Cedar again.")
    if not approved:
        if item.get("reject"):
            item["reject"]()
        audit("reject", label, "rejected_by_user")
        return {"status": "rejected", "label": label}
    jobs.check()
    audit("approve", label, "approved")
    try:
        result = item["run"]()
    except Exception as exc:
        audit("execute", label, "failed: " + str(exc)[:200])
        raise
    result = result if isinstance(result, dict) else {"result": result}
    failed = result.get("exit_code",0) != 0 or result.get("incomplete",False)
    audit("execute", label, "failed" if failed else "success")
    return {"label": label, **result, "status": "failed" if failed else "done"}


# -- HTTP ----------------------------------------------------------------

def authorize(authorization):
    """Bearer key check; the dashboard's session cookie is turned into this header
    by api/local_auth.py for protected paths."""
    from fastapi import HTTPException

    try:
        expected = KEY_FILE.read_text(encoding="utf-8").strip()
    except OSError:
        expected = ""
    supplied = authorization[7:].strip() if isinstance(authorization, str) and authorization.startswith("Bearer ") else ""
    if not expected or not supplied or not secrets.compare_digest(supplied, expected):
        raise HTTPException(status_code=401, detail="Sign in to Cedar first",
                            headers={"WWW-Authenticate": "Bearer"})


def register_routes(app):
    from fastapi import Header, HTTPException
    from pydantic import BaseModel

    class ModeRequest(BaseModel):
        mode: str

    @app.get("/approvals")
    def approvals_pending(authorization: str = Header(default="")):
        authorize(authorization)
        return {"items": pending_items()}

    @app.get("/approvals/{action_id}/progress")
    def approval_progress(action_id: str, authorization: str = Header(default="")):
        authorize(authorization)
        with jobs.lock:
            job = jobs.running.get(("terminal",action_id))
            return {"progress":job.progress if job else ""}

    @app.post("/approvals/{action_id}/stop")
    async def stop_terminal(action_id: str, authorization: str = Header(default="")):
        authorize(authorization)
        jobs.cancel(("terminal",action_id))
        return {"requested":True}

    @app.post("/approvals/{action_id}/{decision}")
    def approvals_decide(action_id: str, decision: str, authorization: str = Header(default="")):
        authorize(authorization)
        if decision not in ("approve", "reject"):
            raise HTTPException(status_code=404, detail="Use approve or reject")
        try:
            with LOCK:
                pending = PENDING.get(action_id, {})
                record = pending.get("record")
            if pending.get("kind") in ("terminal","browser","workflow") and decision=="approve":
                key = ("terminal",action_id)
                token = jobs.start(key)
                try:
                    outcome = decide(action_id,True)
                except jobs.Stopped:
                    outcome = {"status":"failed","message":"Stop requested. Check any changes already made."}
                except (OSError,ValueError) as exc:
                    outcome = {"status":"failed","message":str(exc)}
                finally:
                    jobs.finish(key,token)
            else:
                outcome = decide(action_id, decision == "approve")
            if record:
                follow = outcome.get("next_action",{})
                with LOCK:
                    if follow.get("action_id") in PENDING:
                        PENDING[follow["action_id"]]["record"]=record
                answer = "Request rejected." if decision == "reject" else outcome.get("message")
                if answer:
                    try:
                        record(answer)
                    except KeyError:
                        pass
            return outcome
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc)[:300])

    @app.get("/settings/mode")
    def mode_get():
        return {"mode": get_mode(), "modes": list(MODES)}

    @app.post("/settings/mode")
    def mode_set(req: ModeRequest, authorization: str = Header(default="")):
        authorize(authorization)
        try:
            return {"mode": set_mode(req.mode)}
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
