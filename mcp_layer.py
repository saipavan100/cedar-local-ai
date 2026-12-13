"""MCP (Moderated Computing Platform) layer — connects all agents with security gates and routing.

This is the central dispatcher that:
1. Routes user requests to the appropriate agent
2. Enforces approval gates per agent type
3. Maintains audit log of all operations
4. Provides a unified API endpoint
"""

from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from agents.file_agent import FileAgent
from agents.coding_agent import CodingAgent
from agents.system_agent import SystemAgent
from agents.devops_agent import DevOpsAgent
from agents.desktop_agent import DesktopAgent
from agents.browser_agent import BrowserAgent
from config import config
from tools.security import audit, require_approval


class MCPLayer:
    """Moderated Computing Platform — routes requests to agents with security gates."""

    def __init__(self):
        self.workspace = Path(config.get("workspace.root")).resolve()
        self.file_agent = FileAgent()
        self.coding_agent = CodingAgent()
        self.system_agent = SystemAgent()
        self.devops_agent = DevOpsAgent()
        self.desktop_agent = DesktopAgent()
        self.browser_agent = BrowserAgent()
        self.approved_agents = {
            "file": self.file_agent,
            "coding": self.coding_agent,
            "system": self.system_agent,
            "devops": self.devops_agent,
            "desktop": self.desktop_agent,
            "browser": self.browser_agent,
        }

    def route(
        self,
        agent_type: str,
        operation: str,
        params: Dict[str, Any],
        approve: bool = False
    ) -> Any:
        """Restricted MCP dispatcher.

        Only text-only code generation and explanation are enabled.
        The legacy approve argument is never treated as authorization.
        """

        if not isinstance(params, dict):
            raise PermissionError("MCP parameters must be a dictionary.")

        if agent_type != "coding":
            audit(
                "mcp_route",
                f"blocked:{agent_type}:{operation}",
                allowed=False
            )
            raise PermissionError(
                f"MCP operation disabled: {agent_type}.{operation}"
            )

        if operation == "generate_code":
            if set(params) != {"description"}:
                raise PermissionError(
                    "Only the description parameter is permitted."
                )

            description = params["description"]

            if (
                not isinstance(description, str)
                or not description.strip()
                or len(description) > 6000
            ):
                raise ValueError("Invalid code-generation description.")

            audit("mcp_route", "coding.generate_code")

            return self.coding_agent.generate_code(
                description=description
            )

        if operation == "explain_code":
            if set(params) != {"code"}:
                raise PermissionError(
                    "Only the code parameter is permitted."
                )

            code = params["code"]

            if not isinstance(code, str) or not code.strip() or len(code) > 12000:
                raise ValueError("Invalid code input.")

            audit("mcp_route", "coding.explain_code")

            return self.coding_agent.explain_code(code=code)

        audit(
            "mcp_route",
            f"blocked:coding:{operation}",
            allowed=False
        )

        raise PermissionError(
            f"MCP coding operation disabled: {operation}"
        )


    # ── File operations ──────────────────────────────────────────────

    def file_create(self, file_path: str, content: str, approve: bool = False) -> str:
        return self.route("file", "create_file", {"file_path": file_path, "content": content, "approve": approve}, approve)

    def file_read(self, file_path: str, approve: bool = False) -> str:
        return self.route("file", "read_file", {"file_path": file_path, "approve": approve}, approve)

    def file_list(self, directory: str = "", approve: bool = False) -> List[Dict]:
        return self.route("file", "list_files", {"directory": directory, "approve": approve}, approve)

    def file_delete(self, file_path: str, approve: bool = False) -> str:
        return self.route("file", "delete_file", {"file_path": file_path, "approve": approve}, approve)

    def file_move(self, src: str, dest: str, approve: bool = False) -> str:
        return self.route("file", "move_file", {"src": src, "dest": dest, "approve": approve}, approve)

    def file_rename(self, src: str, new_name: str, approve: bool = False) -> str:
        return self.route("file", "rename_file", {"src": src, "new_name": new_name, "approve": approve}, approve)

    # ── Coding operations ─────────────────────────────────────────────

    def code_generate(self, prompt: str, approve: bool = False) -> str:
        return self.route(
            "coding", "generate_code", {"description": prompt}, approve
        )

    def code_explain(self, code: str, approve: bool = False) -> str:
        return self.route(
            "coding", "explain_code", {"code": code}, approve
        )

    def code_fix(self, file_path: str, bug_description: str, approve: bool = False) -> str:
        return self.route("coding", "fix_bug", {"file_path": file_path, "bug_description": bug_description, "approve": approve}, approve)

    # ── System operations ─────────────────────────────────────────────

    def system_command(self, command: str, approve: bool = False) -> str:
        return self.route("system", "run_command", {"command": command}, approve)

    # ── DevOps operations ─────────────────────────────────────────────

    def devops_dockerfile(self, description: str, approve: bool = False) -> str:
        return self.route("devops", "dockerfile", {"description": description, "approve": approve}, approve)

    def devops_k8s(self, description: str, approve: bool = False) -> str:
        return self.route("devops", "k8s_manifest", {"description": description, "approve": approve}, approve)

    def devops_terraform(self, description: str, approve: bool = False) -> str:
        return self.route("devops", "terraform_module", {"description": description, "approve": approve}, approve)

    def devops_pipeline(self, description: str, approve: bool = False) -> str:
        return self.route("devops", "ci_pipeline", {"description": description, "approve": approve}, approve)

    # ── Desktop operations ────────────────────────────────────────────

    def desktop_open_app(self, app_name: str, approve: bool = False) -> str:
        return self.route("desktop", "open_app", {"app_name": app_name, "approve": approve}, approve)

    def desktop_find_window(self, title: str, approve: bool = False) -> Dict:
        return self.route("desktop", "find_window", {"title": title, "approve": approve}, approve)

    def desktop_click(self, title: str, button_text: str, approve: bool = False) -> str:
        return self.route("desktop", "click_button", {"title": title, "button_text": button_text, "approve": approve}, approve)

    def desktop_type(self, title: str, control_id: str, text: str, approve: bool = False) -> str:
        return self.route("desktop", "type_text", {"title": title, "control_id": control_id, "text": text, "approve": approve}, approve)

    # ── Browser operations ────────────────────────────────────────────

    def browser_navigate(self, url: str, approve: bool = False) -> str:
        return self.route("browser", "navigate_and_read", {"url": url, "approve": approve}, approve)

    def browser_screenshot(self, url: str, filename: str = "screenshot.png", approve: bool = False) -> str:
        return self.route("browser", "screenshot", {"url": url, "filename": filename, "approve": approve}, approve)

    def browser_fill(self, url: str, field_selector: str, value: str, approve: bool = False) -> str:
        return self.route("browser", "fill_form", {"url": url, "field_selector": field_selector, "value": value, "approve": approve}, approve)