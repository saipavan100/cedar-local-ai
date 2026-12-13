"""Cedar automation engine: planning-only safety mode."""

from typing import Any, Dict, List, Optional

from agents.supervisor_agent import SupervisorAgent
from mcp_layer import MCPLayer


class AutomationEngine:
    """Plans tasks without automatically executing them."""

    def __init__(self, workspace_root: str = None):
        self.supervisor = SupervisorAgent(
            workspace_root or "C:/LocalAI/workspace"
        )
        self.mcp = MCPLayer()
        self.max_retries = 3

    def run_goal(
        self,
        natural_language: str,
        approval_callback=None
    ) -> Dict[str, Any]:
        """Planning only. Never automatically approves or executes."""
        plan = self.supervisor.plan_task(natural_language)

        return {
            "status": "awaiting_approval",
            "message": (
                "Plan created only. Execution is disabled until "
                "authenticated dashboard approval is implemented."
            ),
            "plan": plan,
            "executed": False
        }

    def run_goal_strict(
        self,
        natural_language: str,
        approval_callback=None
    ) -> Dict[str, Any]:
        """Disabled until approval is connected to the authenticated UI."""
        raise PermissionError(
            "Automation execution is disabled. "
            "Authenticated dashboard approval is not yet connected."
        )

    def get_status(self) -> Dict[str, Any]:
        return self.supervisor.get_status()

    def get_task_history(self) -> List[Dict]:
        return self.supervisor.get_task_history()

    def get_current_task_summary(self) -> Optional[Dict]:
        return self.supervisor.get_current_task_summary()
