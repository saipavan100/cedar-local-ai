#!/usr/bin/env python3
"""Skill Manager â€” enumerate, list, search, load, explain, reject, record usage of skills.

Phase 2: Creates a registry-driven manager that reads all SKILL.md files
from the skills/ directory and provides CLI-like operations.
"""

import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional


SKILLS_DIR = Path("C:/LocalAI/skills")
CONFIG_PATH = Path("C:/LocalAI/config.json")


def load_config() -> Dict[str, Any]:
    """Load project config."""
    if CONFIG_PATH.exists():
        import json
        with open(CONFIG_PATH, "r") as f:
            return json.load(f)
    return {}


def discover_skills() -> List[Dict[str, Any]]:
    """Discover all skills from SKILL.md files in the skills directory.

    Returns a list of skill metadata dicts.
    - Top-level SKILL.md is treated as the registry overview (not a skill).
    - Skills must be in subdirectories: skills/<name>/SKILL.md
    """
    skills = []
    if not SKILLS_DIR.exists():
        return skills

    # First, check if there's a top-level SKILL.md (registry overview)
    top_skill_md = SKILLS_DIR / "SKILL.md"
    has_registry = top_skill_md.exists()

    for skill_dir in sorted(SKILLS_DIR.iterdir()):
        if not skill_dir.is_dir():
            # Skip non-directory files (e.g., top-level SKILL.md)
            if skill_dir.name == "SKILL.md" and has_registry:
                continue  # Skip the registry overview
            continue  # Skip other non-dir files

        skill_md = skill_dir / "SKILL.md"
        if not skill_md.exists():
            continue

        # Extract skill name from directory
        skill_name = skill_dir.name

        # Read the SKILL.md and extract header info
        with open(skill_md, "r", encoding="utf-8") as f:
            content = f.read()

        # Parse the skill category from the first header
        # Skills are categorized by their first top-level section
        lines = content.split("\n")
        category = "core"
        description = ""
        for line in lines:
            stripped = line.strip()
            if stripped.startswith("###"):
                # Get the text after ###
                section_text = stripped[3:].strip()
                if section_text and not description:
                    description = section_text
                break
            elif stripped.startswith("#"):
                # Top-level heading
                # Use the full line after # as description fragment
                h_text = stripped[1:].strip()
                if h_text and not description:
                    description = h_text
                break

        if not description:
            description = f"{skill_name} skill"

        # Determine if this skill maps to an existing agent
        agent_mapping = _determine_agent_mapping(skill_name, content)

        skills.append({
            "name": skill_name,
            "category": category,
            "description": description,
            "agent_mapping": agent_mapping,
            "filepath": str(skill_md),
        })

    skills.sort(key=lambda s: s["name"])
    return skills


def _determine_agent_mapping(skill_name: str, content: str) -> Optional[str]:
    """Map a skill to an existing agent if applicable."""
    content_lower = content.lower()
    if "file" in skill_name.lower() or "management" in content_lower:
        if "code_generation" not in content_lower:
            return "file_agent"
    elif "code" in skill_name.lower() or "generation" in content_lower:
        return "coding_agent"
    elif "devops" in content_lower or "docker" in content_lower or "k8s" in content_lower:
        return "devops_agent"
    elif "browser" in content_lower or "web" in content_lower:
        return "browser_agent"
    elif "system" in content_lower or "execution" in content_lower:
        return "system_agent"
    return None


def list_skills() -> None:
    """List all available skills with their categories."""
    skills = discover_skills()
    config = load_config()

    if not skills:
        print("No skills found.")
        return

    # Group by category
    by_category: Dict[str, List[Dict[str, Any]]] = {}
    for skill in skills:
        cat = skill["category"]
        by_category.setdefault(cat, []).append(skill)

    print(f"\n=== Skills Registry ({len(skills)} skills) ===\n")

    for category, catskills in sorted(by_category.items()):
        print(f"--- {category} ---")
        for s in catskills:
            mapping_str = f" â†’ {s['agent_mapping']}" if s["agent_mapping"] else ""
            print(f"  [x] {s['name']}{mapping_str}")
            print(f"      {s['description']}")
        print()


def search_skills(term: str) -> List[Dict[str, Any]]:
    """Search skills by term in name or description."""
    skills = discover_skills()
    term_lower = term.lower()

    matches = []
    for s in skills:
        if term_lower in s["name"].lower() or term_lower in s["description"].lower():
            matches.append(s)
    return matches


def explain_skill(skill_name: str) -> Optional[Dict[str, Any]]:
    """Get detailed explanation of a specific skill."""
    skills = discover_skills()
    for s in skills:
        if s["name"] == skill_name:
            return s
    return None


def record_usage(skill_name: str) -> None:
    """Record that a skill was used (append to usage log)."""
    usage_log = Path("C:/LocalAI/logs/skill_usage.log")
    usage_log.parent.mkdir(parents=True, exist_ok=True)

    config = load_config()
    model = config.get("model", {}).get("name", "unknown")

    entry = {
        "timestamp": __import__("datetime").datetime.now().isoformat(),
        "skill": skill_name,
        "model": model,
    }

    # Append to log (create if doesn't exist, else append)
    with open(usage_log, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")

    print(f"âœ“ Recorded usage: {skill_name}")



def load_skill_for_request(user_text: str, max_chars: int = 5000):
    """Load one relevant skill as bounded, untrusted reference material."""

    if not isinstance(user_text, str):
        return None

    text = user_text.lower()

    if any(word in text for word in (
        "write code", "generate code", "debug", "python",
        "java", "javascript", "function", "class", "program"
    )):
        name = "code_generation"

    elif any(word in text for word in (
        "workspace file", "read file", "write file",
        "create file", "edit file", "folder"
    )):
        name = "file_management"

    elif any(word in text for word in (
        "docker", "kubectl", "powershell", "terminal",
        "command", "execute", "deployment", "devops"
    )):
        name = "system_execution"

    else:
        return None

    root = SKILLS_DIR.resolve()
    skill_dir = (root / name).resolve()
    skill_file = (skill_dir / "SKILL.md").resolve()

    if root not in skill_file.parents or not skill_file.is_file():
        return None

    try:
        limit = max(500, min(int(max_chars), 5000))
        content = skill_file.read_text(encoding="utf-8")[:limit]
    except (OSError, UnicodeError, ValueError):
        return None

    if not content.strip():
        return None

    return {"name": name, "content": content}

def main() -> int:
    """Main entry point for the Skill Manager CLI."""
    if len(sys.argv) < 2:
        print("Usage: python skill_manager.py <command> [args...]")
        print("\nCommands:")
        print("  list              List all available skills")
        print("  search <term>     Search skills by term")
        print("  explain <name>    Explain a specific skill")
        print("  record            Record skill usage")
        return 1

    command = sys.argv[1].lower()

    if command == "list":
        list_skills()
    elif command == "search":
        if len(sys.argv) < 3:
            print("Usage: python skill_manager.py search <term>")
            return 1
        term = sys.argv[2]
        matches = search_skills(term)
        if not matches:
            print(f"No skills found matching '{term}'.")
        else:
            print(f"\nFound {len(matches)} skill(s) matching '{term}':")
            for m in matches:
                mapping_str = f" â†’ {m['agent_mapping']}" if m["agent_mapping"] else ""
                print(f"  - {m['name']}{mapping_str}: {m['description']}")
    elif command == "explain":
        if len(sys.argv) < 3:
            print("Usage: python skill_manager.py explain <name>")
            return 1
        skill_name = sys.argv[2]
        skill = explain_skill(skill_name)
        if not skill:
            print(f"Skill '{skill_name}' not found.")
            return 1

        config = load_config()
        print(f"\n=== Skill: {skill['name']} ===")
        print(f"Category: {skill['category']}")
        print(f"Description: {skill['description']}")
        if skill["agent_mapping"]:
            print(f"Maps to agent: {skill['agent_mapping']}")
        else:
            print("No agent mapping")
        print(f"File: {skill['filepath']}")
    elif command == "record":
        if len(sys.argv) < 3:
            print("Usage: python skill_manager.py record <skill_name>")
            return 1
        skill_name = sys.argv[2]
        record_usage(skill_name)
    else:
        print(f"Unknown command: {command}")
        print("Usage: python skill_manager.py <command> [args...]")
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
