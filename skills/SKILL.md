# Skills Registry — SKILL.md

Skill directory: `C:\LocalAI\skills/`

## Overview

This directory documents every available skill the AI can invoke. Each skill has its own `SKILL.md` file describing:
- What it does
- When to use it
- How it maps to agent actions
- Required approvals and security gates

The Skill Manager (Phase 2) will enumerate these, enable listing/searching/loading, and record usage.

## How to Use This Registry

```bash
# List all available skills
ls C:\LocalAI\skills\

# Read a skill's documentation
cat C:\LocalAI\skills\<skill-name>\SKILL.md
```

## Core Skills (Phase 1)

### `file_management`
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

---

### `code_generation`
**Purpose:** Generate code in response to natural language prompts.

**When to use:**
- User requests Python/Java/other language code
- Code explanation, bug fixing, or test generation
- Must pass prompt + context to OllamaClient.generate()

**Security gates:**
- OPTS = {"num_predict": 768} for code model
- No external API keys needed (fully offline)
- Generated code reviewed before execution

**See also:** `C:\LocalAI\agents\coding_agent.py`

---

### `system_execution`
**Purpose:** Execute approved system commands (git, docker, pytest, etc.).

**When to use:**
- User requests git status, docker commands, test runs
- Command must be in allowlisted set
- Shell=False enforcement

**Security gates:**
- `validate_command()` checks allowlist + FORBIDDEN_CHARS
- `require_approval(approve=True)` gates execution
- `APPROVED_APPS` mapping for editor/ explorer commands
- subprocess.run(shell=False)

**See also:** `C:\LocalAI\agents\system_agent.py`

---

### `devops_automation`
**Purpose:** Generate YAML manifests and execute DevOps pipeline commands.

**When to use:**
- Dockerfile generation
- K8s YAML manifests
- CI/CD pipeline creation
- Terraform/module explanations

**Security gates:**
- Same command allowlist as system_agent
- Generated YAML reviewed before application
- No untargeted destructive operations

**See also:** `C:\LocalAI\agents\devops_agent.py`

---

### `browser_automation`
**Purpose:** Control browser for web navigation and UI operations.

**When to use:**
- Search tutorials, download reports
- UI interactions on web pages
- Must use dedicated profile, no personal credentials

**Security gates:**
- Playwright with dedicated profile (no personal Chrome creds)
- Guard blocked hints: login, signin, bank, password, credential
- Navigation only to approved URLs

**See also:** `C:\LocalAI\agents\browser_agent.py`

---

## Skill Manager (Planned: Phase 2)

Once Phase 2 completes, the Skill Manager will provide:

| Command | Description |
|---------|-------------|
| `skills list` | Enumerate all registered skills |
| `skills search <term>` | Find skills by topic/keyword |
| `skills load <name>` | Mark skill as loaded/in-use |
| `skills explain <name>` | Show skill's purpose and gates |
| `skills reject <name>` | Mark skill as unavailable/blocked |
| `skills usage record <name>` | Log when a skill was invoked |

The Skill Manager reads all `SKILL.md` files in this directory and presents a unified interface.

---

## Adding a New Skill

1. Create `<skill-name>/SKILL.md` following this template
2. Ensure the skill maps to an existing agent or defines new behavior
3. Register any security gates (approval checks, command allowlists)
4. Test that `skills list` picks it up after Phase 2

---

*End of SKILL.md*