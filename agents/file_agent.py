"""File management confined to allowed workspace directories. Read-only by
default: every write needs approve=True (see tools.security.require_approval)."""
import subprocess
from pathlib import Path
from typing import Any, Dict, List

from config import config
from tools.security import audit, require_approval, validate_command


class FileAgent:
    def __init__(self, workspace_root: str = config.get("workspace.root")):
        self.workspace_root = Path(workspace_root).resolve()
        self.allowed_dirs = [Path(d).resolve() for d in config.get("workspace.allowed_dirs")]

    def _is_allowed(self, path: Path) -> bool:
        resolved = path.resolve()
        return any(resolved == a or a in resolved.parents for a in self.allowed_dirs)

    def _target(self, relative: str) -> Path:
        full = (self.workspace_root / relative).resolve()
        if not self._is_allowed(full):
            audit("file_access", relative, allowed=False)
            raise PermissionError(f"Access denied outside workspace: {relative}")
        return full

    # --- read-only operations -------------------------------------------------
    def list_files(self, directory: str = "") -> List[Dict[str, Any]]:
        base = self._target(directory or ".")
        if not base.is_dir():
            raise FileNotFoundError(f"Directory not found: {directory}")
        return [{"path": str(p), "name": p.name, "size": p.stat().st_size,
                 "modified": p.stat().st_mtime}
                for p in sorted(base.rglob("*")) if p.is_file()]

    def read_file(self, file_path: str) -> str:
        full = self._target(file_path)
        if not full.is_file():
            raise FileNotFoundError(f"File not found: {file_path}")
        audit("read_file", file_path)
        return full.read_text(encoding="utf-8", errors="replace")

    # --- write operations (approval required) ---------------------------------
    def create_file(self, file_path: str, content: str, approve: bool = False) -> str:
        require_approval(approve, f"create_file:{file_path}")
        full = self._target(file_path)
        full.parent.mkdir(parents=True, exist_ok=True)
        full.write_text(content, encoding="utf-8")
        return file_path

    def create_dir(self, directory: str, approve: bool = False) -> str:
        require_approval(approve, f"create_dir:{directory}")
        self._target(directory).mkdir(parents=True, exist_ok=True)
        return directory

    def move_file(self, src: str, dest: str, approve: bool = False) -> str:
        require_approval(approve, f"move_file:{src}->{dest}")
        self._target(src).replace(self._target(dest))
        return dest

    def rename_file(self, src: str, new_name: str, approve: bool = False) -> str:
        require_approval(approve, f"rename_file:{src}->{new_name}")
        self._target(src).rename(self._target(new_name))
        return new_name

    def delete_file(self, file_path: str, approve: bool = False) -> str:
        require_approval(approve, f"delete_file:{file_path}")
        self._target(file_path).unlink()
        return file_path

    # --- commands (allowlist, no shell) ---------------------------------------
    def execute_command(self, command: str, approve: bool = False) -> str:
        require_approval(approve, f"execute:{command}")
        argv = validate_command(command)
        result = subprocess.run(argv, capture_output=True, text=True,
                                cwd=self.workspace_root, timeout=120)
        audit("execute", command)
        if result.returncode != 0:
            raise RuntimeError(f"Command failed ({result.returncode}): {result.stderr.strip()}")
        return result.stdout
