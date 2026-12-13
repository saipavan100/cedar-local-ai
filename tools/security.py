"""Shared security boundary: audit log, write approval, command allowlist."""
import json
import shlex
from datetime import datetime, timezone
from pathlib import Path

from config import config

AUDIT_LOG = Path(r"C:\LocalAI\logs\audit.log")
FORBIDDEN_CHARS = set(";&|<>`$()\n\r")


def audit(action: str, details, allowed: bool = True) -> None:
    AUDIT_LOG.parent.mkdir(parents=True, exist_ok=True)
    entry = {"ts": datetime.now(timezone.utc).isoformat(), "action": action,
             "details": str(details), "allowed": allowed}
    with open(AUDIT_LOG, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry) + "\n")


def require_approval(approved: bool, action: str) -> None:
    """In read-only mode every write needs an explicit approve=True."""
    if config.get("security.read_only_mode", True) and not approved:
        audit(action, "write blocked: read-only mode, no approval", allowed=False)
        raise PermissionError(f"READ-ONLY: approval required for: {action}")
    audit(action, "write approved")


def validate_command(command: str) -> list:
    """Return argv if command passes the allowlist, else raise PermissionError."""
    if any(c in FORBIDDEN_CHARS for c in command):
        audit("execute", command, allowed=False)
        raise PermissionError(f"Shell metacharacters not allowed: {command}")
    argv = shlex.split(command)
    if not argv:
        raise PermissionError("Empty command")
    allowed = config.get("security.allowed_commands", [])
    exe = Path(argv[0]).name.lower().removesuffix(".exe")
    if exe not in allowed:
        audit("execute", command, allowed=False)
        raise PermissionError(f"Command not in allowlist: {argv[0]} (allowed: {allowed})")
    return argv
