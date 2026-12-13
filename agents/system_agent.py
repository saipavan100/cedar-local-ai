"""Controlled system automation: allowlisted commands only, approval
required, everything audited. No shell, no arbitrary PowerShell."""
import shutil
import subprocess
from pathlib import Path

from config import config
from agents.file_agent import FileAgent
from tools.security import audit, require_approval, validate_command

APPROVED_APPS = {"vscode": "code", "notepad": "notepad.exe", "explorer": "explorer.exe"}


class SystemAgent:
    def __init__(self):
        self.files = FileAgent()
        self.workspace = Path(config.get("workspace.root"))

    def execute(self, command: str, approve: bool = False) -> str:
        """Run an allowlisted dev command (git/python/pytest/...). Never shell."""
        require_approval(approve, f"execute:{command}")
        argv = validate_command(command)
        result = subprocess.run(argv, capture_output=True, text=True,
                                cwd=self.workspace, timeout=300)
        audit("execute", command)
        if result.returncode != 0:
            raise RuntimeError(f"Command failed ({result.returncode}): {result.stderr.strip()}")
        return result.stdout or result.stderr

    def git_status(self) -> str:
        return self.execute("git status --porcelain", approve=True)

    def run_tests(self, target: str = "C:\\LocalAI\\tests", approve: bool = False) -> str:
        return self.execute(f"python -m pytest {target} -q", approve=approve)

    def open_app(self, name: str, approve: bool = False) -> str:
        require_approval(approve, f"open_app:{name}")
        exe_name = APPROVED_APPS.get(name.lower())
        if not exe_name:
            audit("open_app", name, allowed=False)
            raise PermissionError(f"App not in approved list: {name} (approved: {sorted(APPROVED_APPS)})")
        exe = shutil.which(exe_name) or exe_name
        subprocess.Popen([exe], cwd=self.workspace)
        audit("open_app", name)
        return f"Opened {name}"
