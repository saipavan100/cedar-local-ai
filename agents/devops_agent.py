"""DevOps assistant: Dockerfile/K8s/CI/Terraform generation via local model.

Security gates:
- All generated YAML reviewed before application
- Command allowlist enforced (docker, kubectl, terraform, pytest, npm, node, dotnet, mvn, gradle)
- Shell=False subprocess enforcement
- Audit JSONL logging for all generation + execution
- Approval required for write operations
"""

from pathlib import Path
from typing import Any, Dict, List, Optional

from api.ollama_client import OllamaClient
from config import config
from tools.security import audit, require_approval, validate_command


APPROVED_APPS = {
    "docker": "docker",
    "kubectl": "kubectl",
    "terraform": "terraform",
    "pytest": "pytest",
    "npm": "npm",
    "node": "node",
    "dotnet": "dotnet",
    "mvn": "mvn",
    "gradle": "gradle",
}

OPTS = {"num_predict": 768}


class DevOpsAgent:
    """DevOps assistant with security gates and approval workflow."""

    def __init__(self, client=None):
        self.client = client or OllamaClient()
        self.workspace = Path(config.get("workspace.root")).resolve()

    def _ask(self, prompt: str, approve: bool = False) -> str:
        """Generate code via local model with optional approval gate."""
        require_approval(approve, "devops_generate")
        result = self.client.generate(prompt, options=OPTS).get("response", "").strip()
        audit("devops_generate", prompt)
        return result

    def _run_command(self, command: str, approve: bool = False) -> str:
        """Run allowlisted devops command with approval gate."""
        require_approval(approve, f"devops_command:{command}")
        argv = validate_command(command)
        import subprocess
        result = subprocess.run(argv, capture_output=True, text=True,
                                cwd=self.workspace, timeout=120)
        audit("devops_command", command)
        if result.returncode != 0:
            raise RuntimeError(f"Command failed ({result.returncode}): {result.stderr.strip()}")
        return result.stdout

    # ── Code generation ──────────────────────────────────────────────

    def dockerfile(self, description: str, approve: bool = False) -> str:
        """Generate a production-ready Dockerfile."""
        text = self._ask(f"Write a production-ready Dockerfile for: {description}. "
                         "Use a slim base image, non-root user, and explain each line briefly.",
                         approve)
        audit("devops_dockerfile", description)
        return text

    def k8s_manifest(self, description: str, approve: bool = False) -> str:
        """Generate Kubernetes YAML manifests."""
        text = self._ask(f"Write Kubernetes YAML manifests for: {description}. "
                         "Include resources limits and a readiness probe.",
                         approve)
        audit("devops_k8s_manifest", description)
        return text

    def explain_yaml(self, yaml_text: str, approve: bool = False) -> str:
        """Explain Kubernetes YAML."""
        text = self._ask(f"Explain this Kubernetes YAML: what runs, replicas, resources, ports:\n```yaml\n{yaml_text}\n```",
                         approve)
        audit("devops_explain_yaml", yaml_text)
        return text

    def ci_pipeline(self, description: str, platform: str = "GitHub Actions", approve: bool = False) -> str:
        """Generate CI pipeline YAML."""
        text = self._ask(f"Write a {platform} CI pipeline YAML for: {description}",
                         approve)
        audit("devops_ci_pipeline", description)
        return text

    def explain_ci_failure(self, log: str, approve: bool = False) -> str:
        """Find root cause of CI/CD failure."""
        text = self._ask(f"This CI/CD job failed. Find the root cause and the fix:\n```\n{log}\n```",
                         approve)
        audit("devops_explain_ci_failure", log)
        return text

    def terraform_module(self, description: str, approve: bool = False) -> str:
        """Write a Terraform module."""
        text = self._ask(f"Write a Terraform module for: {description}. Include variables and outputs.",
                         approve)
        audit("devops_terraform_module", description)
        return text

    # ── Command execution ────────────────────────────────────────────

    def docker(self, command: str, approve: bool = False) -> str:
        """Run docker command with allowlist + approval."""
        return self._run_command(f"docker {command}", approve)

    def kubectl(self, command: str, approve: bool = False) -> str:
        """Run kubectl command with allowlist + approval."""
        return self._run_command(f"kubectl {command}", approve)

    def terraform(self, command: str, approve: bool = False) -> str:
        """Run terraform command with allowlist + approval."""
        return self._run_command(f"terraform {command}", approve)

    def pytest(self, *args: str, approve: bool = False) -> str:
        """Run pytest with allowlist + approval."""
        cmd = "pytest " + " ".join(args)
        return self._run_command(cmd, approve)

    def npm(self, *args: str, approve: bool = False) -> str:
        """Run npm command with allowlist + approval."""
        cmd = "npm " + " ".join(args)
        return self._run_command(cmd, approve)

    def dotnet(self, command: str, approve: bool = False) -> str:
        """Run dotnet command with allowlist + approval."""
        return self._run_command(f"dotnet {command}", approve)

    def mvn(self, command: str, approve: bool = False) -> str:
        """Run mvn command with allowlist + approval."""
        return self._run_command(f"mvn {command}", approve)

    def gradle(self, command: str, approve: bool = False) -> str:
        """Run gradle command with allowlist + approval."""
        return self._run_command(f"gradle {command}", approve)