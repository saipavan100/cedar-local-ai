# file_management

**Purpose:** Create, read, update, delete files and directories within the workspace with security gates.

**When to use:**
- User asks to create/modify files/folders
- File operations need approval gating
- Path confinement to `allowed_dirs` must be verified

**Security gates:**
- `require_approval(approve=True)` for writes
- `validate_command()` check for shell metacharacters
- `_is_allowed()` resolves path against `allowed_dirs`
- `tools/security.py` audit logging

**See also:** `C:\LocalAI\agents\file_agent.py`