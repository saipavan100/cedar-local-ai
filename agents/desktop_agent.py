"""Desktop agent — Windows UI Automation via pywinauto, semantic UI over blind coordinates.

Provides controlled Windows application interaction with approval gating.
Uses pywinauto for reliable UI element interaction instead of screen coordinates.
"""

from pathlib import Path
from typing import Any, Dict, List, Optional

from config import config
from tools.security import audit, require_approval


APPROVED_APPS = {
    "vscode": "code",
    "notepad": "notepad.exe",
    "explorer": "explorer.exe",
    "calc": "calc.exe",
    "word": "winword.exe",
    "excel": "excel.exe",
    "powerpoint": "powerpoint.exe",
}


class DesktopAgent:
    """Windows desktop automation via pywinauto with semantic UI abstraction."""

    def __init__(self):
        self.workspace = Path(config.get("workspace.root"))
        self._pywinauto = None
        self._app = None

    def _ensure_pywinauto(self):
        """Lazy-load pywinauto, raise informative error if missing."""
        if self._pywinauto is None:
            try:
                import pywinauto  # noqa: F811
                from pywinauto import application  # noqa: F811
                self._pywinauto = True
            except ImportError:
                raise RuntimeError(
                    "pywinauto not installed. Install with: pip install pywinauto"
                )
        return self._pywinauto

    def _launch_app(self, app_name: str, approve: bool = False) -> str:
        """Launch a Windows application with approval gate."""
        require_approval(approve, f"open_app:{app_name}")
        exe_name = APPROVED_APPS.get(app_name.lower())
        if not exe_name:
            audit("open_app", app_name, allowed=False)
            raise PermissionError(
                f"App not in approved list: {app_name} (approved: {sorted(APPROVED_APPS)})"
            )
        import shutil
        exe = shutil.which(exe_name) or exe_name
        self._ensure_pywinauto()
        app = __import__("pywinauto").application.Application()
        app.start(exe)
        # Wait for the app to start
        import time
        time.sleep(2)
        audit("open_app", app_name)
        self._app = app
        return f"Launched {app_name}"

    def _find_window(self, app: Any, title: str) -> Any:
        """Find window with retry logic."""
        import time
        for attempt in range(3):
            try:
                return app.window(title=title, visible_only=False)
            except Exception:
                if attempt < 2:
                    time.sleep(0.5)
        raise RuntimeError(f"Window not found: {title}")

    # ── Public API ──────────────────────────────────────────────────

    def open_app(self, app_name: str, approve: bool = False) -> str:
        """Launch a Windows application."""
        return self._launch_app(app_name, approve)

    def find_window(self, title: str, approve: bool = False) -> Dict[str, Any]:
        """Find a window by title semantic label."""
        require_approval(approve, f"find_window:{title}")
        self._ensure_pywinauto()
        if self._app is None:
            raise RuntimeError("No application launched yet. Call open_app first.")
        win = self._find_window(self._app, title)
        audit("find_window", title)
        return {
            "title": win.window_text(),
            "handle": win.handle,
            "exists": True,
        }

    def click_button(self, title: str, button_text: str, approve: bool = False) -> str:
        """Click a button in a window by button text label."""
        require_approval(approve, f"click_button:{title}:{button_text}")
        self._ensure_pywinauto()
        if self._app is None:
            raise RuntimeError("No application launched yet. Call open_app first.")
        win = self._find_window(self._app, title)
        button = win.button(title=button_text)
        button.click()
        audit("click_button", f"{title}:{button_text}")
        return f"Clicked '{button_text}' in {title}"

    def type_text(self, title: str, control_id: str, text: str, approve: bool = False) -> str:
        """Type text into a control identified by semantic label/ID."""
        require_approval(approve, f"type_text:{title}:{control_id}:{text}")
        self._ensure_pywinauto()
        if self._app is None:
            raise RuntimeError("No application launched yet. Call open_app first.")
        win = self._find_window(self._app, title)
        control = win.child_window(auto_id=control_id, control_type="Edit")
        control.set_edit_text(text)
        audit("type_text", f"{title}:{control_id}:{text}")
        return f"Typed '{text[:20]}...' into {title}"

    def get_window_info(self, title: str, approve: bool = False) -> Dict[str, Any]:
        """Get semantic info about a window."""
        require_approval(approve, f"get_window_info:{title}")
        self._ensure_pywinauto()
        if self._app is None:
            raise RuntimeError("No application launched yet. Call open_app first.")
        win = self._find_window(self._app, title)
        audit("get_window_info", title)
        return {
            "title": win.window_text(),
            "class_name": win.class_name(),
            "size": (win.width, win.height),
            "position": (win.x, win.y),
            "controls": [c.name for c in win.children()],
        }

    def list_windows(self, approve: bool = False) -> List[Dict[str, Any]]:
        """List all top-level windows."""
        require_approval(approve, "list_windows")
        self._ensure_pywinauto()
        if self._app is None:
            raise RuntimeError("No application launched yet. Call open_app first.")
        windows = []
        for win in self._app.windows():
            if win.exists():
                windows.append({
                    "title": win.window_text(),
                    "handle": win.handle,
                    "class_name": win.class_name(),
                })
        audit("list_windows")
        return windows