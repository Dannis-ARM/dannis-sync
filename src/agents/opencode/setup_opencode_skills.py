#!/usr/bin/env python3
"""Install and maintain Matt Pocock skills for OpenCode."""
import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

SKILLS_SOURCE = "mattpocock/skills"
TARGET_SKILLS = ("grilling", "to-tickets", "to-spec", "implement", "prototype")


def _fail(message: str) -> int:
    print(message, file=sys.stderr)
    return 1


def _skill_inventory(skills: str) -> list[dict] | None:
    result = subprocess.run(
        [skills, "list", "-g", "-a", "opencode", "--json"],
        capture_output=True, text=True, check=False,
    )
    if result.returncode != 0:
        print(f"event=opencode_skills_failed operation=list exit_code={result.returncode}", file=sys.stderr)
        return None
    try:
        parsed = json.loads(result.stdout)
    except json.JSONDecodeError:
        parsed = []
    items = parsed if isinstance(parsed, list) else [parsed] if isinstance(parsed, dict) else []
    return [
        item for item in items
        if item.get("source") == SKILLS_SOURCE
        and item.get("name") in TARGET_SKILLS
        and item.get("path")
    ]


def _installed(skills: str) -> bool | None:
    """Return whether the source skills are installed, or None on lookup failure."""
    items = _skill_inventory(skills)
    if items is None:
        return None
    if {item.get("name") for item in items} != set(TARGET_SKILLS):
        return False
    return all(
        item.get("status") == "tracked"
        and "OpenCode" in item.get("agents", [])
        and (Path(item["path"]) / "SKILL.md").is_file()
        for item in items
    )


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--force", action="store_true", help="install even if already present")
    args = parser.parse_args(argv)

    skills = shutil.which("skills")
    if not skills:
        return _fail("event=opencode_skills_failed reason=skills_cli_not_found")

    if not args.force:
        installed = _installed(skills)
        if installed is None:
            return 1
        if installed:
            print("BOOTSTRAP_STATUS=already-configured")
            print(f"event=opencode_skills_skipped reason=already_installed source={SKILLS_SOURCE}")
            return 0

    print(f"event=opencode_skills_install source={SKILLS_SOURCE} agent=opencode scope=global")
    result = subprocess.run(
        [skills, "add", SKILLS_SOURCE, "--skill", *TARGET_SKILLS, "-a", "opencode", "-g", "-y"],
        check=False,
    )
    if result.returncode != 0:
        return _fail(f"event=opencode_skills_failed exit_code={result.returncode}")
    print(f"event=opencode_skills_configured source={SKILLS_SOURCE} agent=opencode scope=global")
    print("BOOTSTRAP_STATUS=configured")
    return 0


if __name__ == "__main__":
    sys.exit(main())
