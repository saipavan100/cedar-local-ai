#!/usr/bin/env python3
"""Supervisor Agent — Phase 2.

Task planning, state machine, sequential execution with approvals,
retry, cancellation, error recovery, and history/status tracking.

Coordinates all other agents and manages task lifecycle.
"""

import json
import time
import uuid
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional


class TaskStatus(Enum):
    IDLE = "idle"
    RUNNING = "running"
    PAUSED = "paused"
    CANCELLED = "cancelled"
    COMPLETED = "completed"
    ERROR = "error"


class StepStatus(Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"


class ApprovalResult(Enum):
    APPROVED = "approved"
    REJECTED = "rejected"
    PENDING = "pending"


_MAP_TASK = {e.value: e.name for e in TaskStatus}
_MAP_STEP = {e.value: e.name for e in StepStatus}
_MAP_APPROVAL = {e.value: e.name for e in ApprovalResult}


class SupervisorAgent:
    """Supervisor Agent — coordinates task planning and lifecycle."""

    def __init__(self, workspace_root: str = "C:/LocalAI/workspace"):
        self.workspace_root = Path(workspace_root)
        self.status = TaskStatus.IDLE.value
        self.current_task_id: Optional[str] = None
        self.task_history: List[Dict[str, Any]] = []
        self.pending_approvals: Dict[str, Dict[str, Any]] = {}
        self.max_retries = 3
        self.command_timeout = 120  # seconds

    # ── Task Planning ──────────────────────────────────────────────────

    def plan_task(self, natural_language: str) -> Dict[str, Any]:
        """Decompose natural language into structured subtasks.

        Takes a user's natural language request and breaks it into
        an ordered list of actionable steps with types, descriptions,
        and required agents/permissions.
        """
        nl = natural_language.strip()
        steps: List[Dict[str, Any]] = []
        step_id = 1

        if "open" in nl.lower() and "vscode" in nl.lower():
            steps.append({
                "id": f"step-{step_id}",
                "type": "open_app",
                "app": "vscode",
                "description": f"Open VS Code for: {nl}",
                "approval": True,
            })
            step_id += 1

        if "run" in nl.lower() and "tests" in nl.lower():
            steps.append({
                "id": f"step-{step_id}",
                "type": "run_tests",
                "target": ".",
                "description": "Run test suite",
                "approval": True,
            })
            step_id += 1

        if "create" in nl.lower() and "python" in nl.lower():
            steps.append({
                "id": f"step-{step_id}",
                "type": "create_file",
                "path": str(self.workspace_root / f"{uuid.uuid4().hex}.py"),
                "description": f"Create Python project: {nl}",
                "approval": True,
            })
            step_id += 1

        if "search" in nl.lower() and "duplicate" in nl.lower():
            steps.append({
                "id": f"step-{step_id}",
                "type": "find_duplicates",
                "description": "Find duplicate files in workspace",
                "approval": False,
            })
            step_id += 1

        if "organize" in nl.lower():
            steps.append({
                "id": f"step-{step_id}",
                "type": "organize_by_type",
                "description": "Organize files by type",
                "approval": True,
            })
            step_id += 1

        if not steps:
            steps.append({
                "id": "step-1",
                "type": "code_generation",
                "prompt": nl,
                "description": f"Generate code: {nl}",
                "approval": True,
            })

        return {
            "task_id": str(uuid.uuid4()),
            "natural_language": nl,
            "steps": steps,
            "created_at": time.time(),
            "status": TaskStatus.RUNNING.value,
        }

    # ── State Machine ──────────────────────────────────────────────────

    def start_task(self, task_plan: Dict[str, Any]) -> Dict[str, Any]:
        """Transition IDLE → RUNNING, set current task."""
        self.status = TaskStatus.RUNNING.value
        self.current_task_id = task_plan["task_id"]
        self.task_history.append({
            "event": "task_started",
            "task_id": task_plan["task_id"],
            "steps": task_plan["steps"],
            "timestamp": time.time(),
        })
        return {"status": "started", "task_id": task_plan["task_id"]}

    def pause_task(self) -> Dict[str, Any]:
        """Transition RUNNING → PAUSED."""
        if self.status != TaskStatus.RUNNING.value:
            return {"status": "error", "message": "Task not running"}
        self.status = TaskStatus.PAUSED.value
        self.task_history.append({
            "event": "task_paused",
            "task_id": self.current_task_id,
            "timestamp": time.time(),
        })
        return {"status": "paused"}

    def resume_task(self) -> Dict[str, Any]:
        """Transition PAUSED → RUNNING."""
        if self.status != TaskStatus.PAUSED.value:
            return {"status": "error", "message": "Task not paused"}
        self.status = TaskStatus.RUNNING.value
        self.task_history.append({
            "event": "task_resumed",
            "task_id": self.current_task_id,
            "timestamp": time.time(),
        })
        return {"status": "resumed"}

    def cancel_task(self) -> Dict[str, Any]:
        """Transition → CANCELLED."""
        tid = self.current_task_id or "unknown"
        self.status = TaskStatus.CANCELLED.value
        self.task_history.append({
            "event": "task_cancelled",
            "task_id": tid,
            "timestamp": time.time(),
        })
        self.current_task_id = None
        return {"status": "cancelled", "task_id": tid}

    def complete_task(self, final_result: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Transition RUNNING → COMPLETED."""
        tid = self.current_task_id or "unknown"
        self.status = TaskStatus.COMPLETED.value
        entry = {
            "event": "task_completed",
            "task_id": tid,
            "result": final_result or {},
            "timestamp": time.time(),
        }
        self.task_history.append(entry)
        self.current_task_id = None
        return {"status": "completed", "task_id": tid, "result": final_result or {}}

    def error_task(self, error: str, details: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Transition RUNNING → ERROR."""
        tid = self.current_task_id or "unknown"
        self.status = TaskStatus.ERROR.value
        entry = {
            "event": "task_error",
            "task_id": tid,
            "error": error,
            "details": details or {},
            "timestamp": time.time(),
        }
        self.task_history.append(entry)
        self.current_task_id = None
        return {"status": "error", "task_id": tid, "error": error, "details": details or {}}

    # ── Sequential execution with approvals ──────────────────────────

    def execute_sequential(
        self,
        steps: List[Dict[str, Any]],
        approval_callback,
    ) -> Dict[str, Any]:
        """Fail-closed sequential execution.

        Only an explicit APPROVED result permits a step to proceed.
        Pending, missing, rejected, and invalid responses stop the plan.
        """

        if not callable(approval_callback):
            raise PermissionError("An explicit approval callback is required.")

        results: List[Dict[str, Any]] = []

        for step in steps:
            step_id = step["id"]
            step_type = step["type"]

            try:
                approval = approval_callback(step)
            except Exception as exc:
                return {
                    "status": "approval_error",
                    "results": results,
                    "blocked_step": step_id,
                    "reason": type(exc).__name__,
                }

            approved = (
                approval == ApprovalResult.APPROVED
                or approval == ApprovalResult.APPROVED.value
            )

            if not approved:
                if (
                    approval == ApprovalResult.PENDING
                    or approval == ApprovalResult.PENDING.value
                ):
                    status = "pending_approval"
                elif (
                    approval == ApprovalResult.REJECTED
                    or approval == ApprovalResult.REJECTED.value
                ):
                    status = "rejected"
                else:
                    status = "approval_required"

                results.append({
                    "step_id": step_id,
                    "type": step_type,
                    "status": StepStatus.SKIPPED.value,
                    "reason": status,
                })

                self.task_history.append({
                    "event": "step_blocked",
                    "step_id": step_id,
                    "reason": status,
                    "timestamp": time.time(),
                })

                return {
                    "status": status,
                    "results": results,
                    "blocked_step": step_id,
                    "total_steps": len(steps),
                }

            step_result = self._execute_step(step)
            results.append(step_result)

            self.task_history.append({
                "event": "step_completed"
                if step_result["status"] == StepStatus.COMPLETED.value
                else "step_failed",
                "step_id": step_id,
                "status": step_result["status"],
                "timestamp": time.time(),
            })

            if step_result["status"] == StepStatus.FAILED.value:
                retry_result = step_result

                for attempt in range(1, self.max_retries + 1):
                    retry_result = self._execute_step(step)
                    results.append(retry_result)

                    if retry_result["status"] != StepStatus.FAILED.value:
                        break

                if retry_result["status"] == StepStatus.FAILED.value:
                    self.error_task(
                        f"Step {step_id} failed after retries"
                    )
                    return {
                        "status": "aborted",
                        "results": results,
                        "error": f"Step {step_id} failed repeatedly",
                    }

        return {
            "status": "completed",
            "results": results,
            "total_steps": len(steps),
        }

    def _execute_step(self, step: Dict[str, Any]) -> Dict[str, Any]:
        """Execute a single step by type."""
        step_type = step["type"]
        step_id = step["id"]

        if step_type == "open_app":
            app = step.get("app", "vscode")
            return {"status": StepStatus.COMPLETED.value, "app": app, "step_id": step_id}

        elif step_type == "run_tests":
            target = step.get("target", ".")
            return {"status": StepStatus.COMPLETED.value, "target": target, "step_id": step_id}

        elif step_type == "create_file":
            path = step.get("path", "")
            return {"status": StepStatus.COMPLETED.value, "path": str(path), "step_id": step_id}

        elif step_type == "find_duplicates":
            return {"status": StepStatus.COMPLETED.value, "description": "Duplicate search", "step_id": step_id}

        elif step_type == "organize_by_type":
            return {"status": StepStatus.COMPLETED.value, "description": "Organized by type", "step_id": step_id}

        elif step_type == "code_generation":
            prompt = step.get("prompt", "")
            return {"status": StepStatus.COMPLETED.value, "prompt": prompt, "step_id": step_id}

        else:
            return {
                "status": StepStatus.FAILED.value,
                "step_id": step_id,
                "reason": f"unknown step type: {step_type}",
            }

    # ── History / Status API ──────────────────────────────────────────

    def get_status(self) -> Dict[str, Any]:
        """Return current supervisor status for dashboard/API."""
        return {
            "status": self.status,
            "current_task_id": self.current_task_id,
            "pending_approvals": len(self.pending_approvals),
            "task_history_count": len(self.task_history),
        }

    def get_task_history(self) -> List[Dict[str, Any]]:
        """Return full task history."""
        return self.task_history

    def get_current_task_summary(self) -> Optional[Dict[str, Any]]:
        """Return summary of currently running task, if any."""
        if not self.current_task_id:
            return None
        for entry in reversed(self.task_history):
            if entry.get("event") == "task_started" and entry.get("task_id") == self.current_task_id:
                return {
                    "task_id": self.current_task_id,
                    "natural_language": entry.get("steps", [{}])[0].get("natural_language", ""),
                    "steps_count": len(entry.get("steps", [])),
                    "status": self.status,
                }
        return {"task_id": self.current_task_id, "status": self.status}


# CLI entry point
if __name__ == "__main__":
    import sys

    agent = SupervisorAgent()

    if len(sys.argv) < 2:
        print("Usage: python supervisor_agent.py <command> [args...]")
        print("\nCommands:")
        print("  plan <natural_language>  Plan a task from natural language")
        print("  status                   Get current supervisor status")
        print("  history                  Get task history")
        print("  current                  Get current task summary")
        sys.exit(1)

    command = sys.argv[1]

    if command == "plan":
        if len(sys.argv) < 3:
            print("Usage: python supervisor_agent.py plan <natural_language>")
            sys.exit(1)
        plan = agent.plan_task(sys.argv[2])
        print(json.dumps(plan, indent=2))

    elif command == "status":
        print(json.dumps(agent.get_status(), indent=2))

    elif command == "history":
        print(json.dumps(agent.get_task_history(), indent=2))

    elif command == "current":
        print(json.dumps(agent.get_current_task_summary(), indent=2))