import hashlib
import json
import os
import secrets
import stat
import tempfile
import threading
import time
from pathlib import Path

MAX_READ_BYTES = 1024 * 1024
MAX_WRITE_BYTES = 256 * 1024
MAX_PENDING_APPROVALS = 100
TOKEN_TTL_SECONDS = 300
REPARSE_POINT = 0x400

ALLOWED_EXTENSIONS = {
    ".txt", ".md", ".py", ".js", ".ts", ".json",
    ".yaml", ".yml", ".toml", ".ini", ".html",
    ".css", ".sql", ".xml", ".csv", ".log",
    ".ps1", ".cs", ".java", ".properties"
}


class FileConflictError(Exception):
    """The target changed after a write was prepared."""


class SecureFileTools:
    def __init__(self, root, workspace="workspace", audit_path=None):
        self.root = Path(root).resolve()
        workspace_candidate = self.root / workspace

        if self._is_reparse_point(workspace_candidate):
            raise RuntimeError("Workspace cannot be a symlink or junction")

        if not workspace_candidate.is_dir():
            raise RuntimeError("Workspace directory does not exist")

        self.workspace = workspace_candidate.resolve(strict=True)
        self.audit_path = Path(
            audit_path or self.root / "data" / "file_tool_audit.jsonl"
        )
        self.audit_path.parent.mkdir(parents=True, exist_ok=True)

        self.pending = {}
        self.lock = threading.RLock()

    @staticmethod
    def _is_reparse_point(path):
        try:
            info = path.lstat()
        except FileNotFoundError:
            return False

        attributes = getattr(info, "st_file_attributes", 0)
        return (
            stat.S_ISLNK(info.st_mode)
            or bool(attributes & REPARSE_POINT)
        )

    def _check_components(self, raw):
        current = self.workspace

        if self._is_reparse_point(current):
            raise ValueError("Workspace reparse points are forbidden")

        for part in raw.parts:
            current = current / part

            if self._is_reparse_point(current):
                raise ValueError("Symlinks and junctions are forbidden")

            if not current.exists():
                break

    def _resolve(self, relative_path, must_exist=False):
        if not isinstance(relative_path, str) or not relative_path.strip():
            raise ValueError("A relative path is required")

        if "\x00" in relative_path:
            raise ValueError("Invalid path")

        raw = Path(relative_path)

        if raw.is_absolute() or raw.drive or ".." in raw.parts:
            raise ValueError("Absolute paths and traversal are forbidden")

        # Reject drive syntax and Windows alternate data streams.
        if any(":" in part for part in raw.parts):
            raise ValueError("Drive paths and alternate data streams are forbidden")

        self._check_components(raw)

        candidate = self.workspace / raw
        resolved = candidate.resolve(strict=must_exist)

        try:
            resolved.relative_to(self.workspace)
        except ValueError:
            raise ValueError("Path is outside the workspace")

        if must_exist and not resolved.exists():
            raise FileNotFoundError(relative_path)

        return resolved

    @staticmethod
    def _check_extension(path):
        if path.suffix.lower() not in ALLOWED_EXTENSIONS:
            raise ValueError("File extension is not permitted")

    @staticmethod
    def _fingerprint(path):
        if not path.exists():
            return None

        info = path.stat()
        if not stat.S_ISREG(info.st_mode):
            raise ValueError("Target must be a regular file")

        digest = hashlib.sha256()
        with path.open("rb") as stream:
            opened_info = os.fstat(stream.fileno())
            if (
                opened_info.st_size != info.st_size
                or opened_info.st_mtime_ns != info.st_mtime_ns
            ):
                raise FileConflictError("File changed while being inspected")

            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)

        return {
            "device": info.st_dev,
            "inode": info.st_ino,
            "size": info.st_size,
            "mtime_ns": info.st_mtime_ns,
            "sha256": digest.hexdigest()
        }

    def _audit(self, action, path, outcome):
        record = {
            "timestamp": time.time(),
            "action": action,
            "path": path,
            "outcome": outcome,
            "actor": "approval_endpoint",
            "source": "local_api"
        }

        with self.lock:
            with self.audit_path.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(record) + "\n")
                stream.flush()
                os.fsync(stream.fileno())

    def list_files(self, relative_path="."):
        directory = self._resolve(relative_path, must_exist=True)

        if not directory.is_dir():
            raise ValueError("Path must be a directory")

        result = []

        for item in sorted(directory.iterdir(), key=lambda x: x.name.lower()):
            if self._is_reparse_point(item):
                continue

            if item.is_file():
                result.append({
                    "name": item.name,
                    "path": item.relative_to(self.workspace).as_posix(),
                    "type": "file",
                    "size": item.stat().st_size
                })
            elif item.is_dir():
                result.append({
                    "name": item.name,
                    "path": item.relative_to(self.workspace).as_posix(),
                    "type": "directory"
                })

        return result

    def read_file(self, relative_path):
        path = self._resolve(relative_path, must_exist=True)

        if not path.is_file():
            raise ValueError("Path must be a file")

        self._check_extension(path)

        with path.open("rb") as stream:
            info = os.fstat(stream.fileno())

            if info.st_size > MAX_READ_BYTES:
                raise ValueError("File exceeds the 1 MB read limit")

            content_bytes = stream.read(MAX_READ_BYTES + 1)

        if len(content_bytes) > MAX_READ_BYTES:
            raise ValueError("File exceeds the 1 MB read limit")

        try:
            content = content_bytes.decode("utf-8")
        except UnicodeDecodeError:
            raise ValueError("Only UTF-8 text files are supported")

        return {
            "path": path.relative_to(self.workspace).as_posix(),
            "content": content,
            "size": len(content_bytes)
        }

    def prepare_write(self, relative_path, content):
        if not isinstance(content, str):
            raise ValueError("Content must be text")

        encoded = content.encode("utf-8")
        if len(encoded) > MAX_WRITE_BYTES:
            raise ValueError("Write exceeds the 256 KB limit")

        path = self._resolve(relative_path)
        self._check_extension(path)

        if not path.parent.is_dir():
            raise ValueError("Parent directory must already exist")

        if path.exists() and not path.is_file():
            raise ValueError("Target must be a regular file")

        fingerprint = self._fingerprint(path)

        token = secrets.token_urlsafe(32)

        with self.lock:
            now = time.monotonic()

            self.pending = {
                key: value
                for key, value in self.pending.items()
                if value["expires"] > now
            }

            if len(self.pending) >= MAX_PENDING_APPROVALS:
                raise ValueError("Too many pending approvals")

            self.pending[token] = {
                "path": path.relative_to(self.workspace).as_posix(),
                "content": content,
                "fingerprint": fingerprint,
                "expires": now + TOKEN_TTL_SECONDS
            }

        return {
            "approval_token": token,
            "path": path.relative_to(self.workspace).as_posix(),
            "expires_in_seconds": TOKEN_TTL_SECONDS,
            "message": "No file has been changed. Explicit approval is required."
        }

    def approve_write(self, token):
        if not isinstance(token, str) or not token:
            raise KeyError("A valid approval token is required")

        with self.lock:
            item = self.pending.pop(token, None)

        if item is None:
            raise KeyError("Approval token is invalid or already used")

        if time.monotonic() > item["expires"]:
            raise ValueError("Approval token expired")

        relative_path = item["path"]
        path = self._resolve(relative_path)
        self._check_extension(path)

        if not path.parent.is_dir():
            raise ValueError("Target directory no longer exists")

        if path.exists() and not path.is_file():
            raise ValueError("Target is not a regular file")

        current_fingerprint = self._fingerprint(path)

        if current_fingerprint != item["fingerprint"]:
            self._audit("write", relative_path, "rejected_target_changed")
            raise FileConflictError(
                "Target changed after preparation. Prepare a new write."
            )

        temporary = None

        try:
            with tempfile.NamedTemporaryFile(
                mode="wb",
                dir=path.parent,
                prefix=".cedar-",
                suffix=".tmp",
                delete=False
            ) as stream:
                temporary = Path(stream.name)
                stream.write(item["content"].encode("utf-8"))
                stream.flush()
                os.fsync(stream.fileno())

            # Recheck immediately before the atomic replacement.
            path = self._resolve(relative_path)

            if self._fingerprint(path) != item["fingerprint"]:
                self._audit("write", relative_path, "rejected_target_changed")
                raise FileConflictError(
                    "Target changed before replacement. Prepare a new write."
                )

            self._audit("write", relative_path, "approved_write_started")
            os.replace(temporary, path)
            temporary = None
            self._audit("write", relative_path, "approved_write_completed")

            return {
                "status": "written",
                "path": relative_path,
                "bytes": len(item["content"].encode("utf-8"))
            }

        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)



_SHARED = None


def get_file_tools():
    """Shared instance, so agent-prepared writes show up in the dashboard queue."""
    global _SHARED
    if _SHARED is None:
        _SHARED = SecureFileTools(Path(__file__).resolve().parents[1])
    return _SHARED


def register_routes(app):
    from fastapi import HTTPException, Header
    from pathlib import Path
    import secrets
    import time

    tools = get_file_tools()
    key_path = Path(__file__).resolve().parents[1] / "data" / "api_auth_key.txt"

    def authorize(authorization):
        try:
            expected = key_path.read_text(encoding="utf-8").strip()
        except OSError:
            expected = ""

        supplied = ""
        if isinstance(authorization, str) and authorization.startswith("Bearer "):
            supplied = authorization[7:].strip()

        if not expected or not supplied or not secrets.compare_digest(supplied, expected):
            raise HTTPException(
                status_code=401,
                detail="Authentication required",
                headers={"WWW-Authenticate": "Bearer"}
            )

    @app.get("/tools/files/list")
    async def secure_list_files(path: str = ".", authorization: str = Header(default="")):
        authorize(authorization)
        try:
            return {"items": tools.list_files(path)}
        except (ValueError, FileNotFoundError) as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.get("/tools/files/read")
    async def secure_read_file(path: str, authorization: str = Header(default="")):
        authorize(authorization)
        try:
            return tools.read_file(path)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/tools/files/prepare-write")
    async def secure_prepare_write(payload: dict, authorization: str = Header(default="")):
        authorize(authorization)
        try:
            return tools.prepare_write(payload.get("path"), payload.get("content"))
        except (ValueError, FileNotFoundError) as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.get("/tools/files/pending")
    async def secure_pending_writes(authorization: str = Header(default="")):
        authorize(authorization)
        now = time.monotonic()
        items = []

        with tools.lock:
            expired = [
                token for token, item in tools.pending.items()
                if item["expires"] <= now
            ]
            for token in expired:
                tools.pending.pop(token, None)

            for token, item in tools.pending.items():
                items.append({
                    "approval_token": token,
                    "path": item["path"],
                    "bytes": len(item["content"].encode("utf-8")),
                    "preview": item["content"][:600],
                    "expires_in_seconds": max(0, int(item["expires"] - now))
                })

        return {"items": items}

    @app.post("/tools/files/reject-write")
    async def secure_reject_write(payload: dict, authorization: str = Header(default="")):
        authorize(authorization)
        token = payload.get("approval_token")

        if not isinstance(token, str) or not token:
            raise HTTPException(status_code=400, detail="Approval token required")

        with tools.lock:
            item = tools.pending.pop(token, None)

        if item is None:
            raise HTTPException(status_code=404, detail="Approval not found or already used")

        if time.monotonic() > item["expires"]:
            tools._audit("write", item["path"], "rejected_expired")
            raise HTTPException(status_code=400, detail="Approval expired")

        tools._audit("write", item["path"], "rejected_by_user")
        return {"status": "rejected", "path": item["path"]}

    @app.post("/tools/files/approve-write")
    async def secure_approve_write(payload: dict, authorization: str = Header(default="")):
        authorize(authorization)
        try:
            return tools.approve_write(payload.get("approval_token"))
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        except FileConflictError as exc:
            raise HTTPException(status_code=409, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
