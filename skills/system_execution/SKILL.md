# system_execution

**Purpose:** Execute approved system commands (git, docker, pytest, etc.).

**When to use:**
- User requests git status, docker commands, test runs
- Command must be in allowlisted set
- Shell=False enforcement

**Security gates:**
- `validate_command()` checks allowlist + FORBIDDEN_CHARS
- `require_approval(approve=True)` gates execution
- `APPROVED_APPS` mapping for editor/explorer commands
- subprocess.run(shell=False)

**See also:** `C:\LocalAI\agents\system_agent.py`