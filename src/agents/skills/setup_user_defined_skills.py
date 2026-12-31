#!/usr/bin/env python3
"""Install user-authored skills and delegation rules for Codex, Claude Code and OpenCode."""
import hashlib
import os
import re
import shutil
import sys
from pathlib import Path

SKILL_ROOTS = (".codex/skills", ".claude/skills", ".agents/skills")
DELEGATION_RULE_HEADING = "## External Agent Delegation"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    digest.update(path.read_bytes())
    return digest.hexdigest()


def ensure_delegation_rule(agents_path: Path, fragment_path: Path) -> bool:
    """Append the delegation fragment when the section heading is absent."""
    content = agents_path.read_text(encoding="utf-8") if agents_path.is_file() else None
    if content is not None and re.search(rf"^{DELEGATION_RULE_HEADING}\s*$", content, re.MULTILINE):
        return False
    rule = fragment_path.read_text(encoding="utf-8")
    agents_path.parent.mkdir(parents=True, exist_ok=True)
    if content is not None:
        rule = "\n\n" + rule
    with open(agents_path, "a", encoding="utf-8", newline="") as f:
        f.write(rule)
    print(f"event=external_agent_delegation_configured file={agents_path}")
    return True


def main() -> int:
    home = Path(os.environ.get("USERPROFILE") or Path.home())
    script_dir = Path(__file__).resolve().parent
    skills_dir = script_dir / "user-defined"
    changed = False

    for skill in sorted(p for p in skills_dir.iterdir() if p.is_dir()):
        skill_md = skill / "SKILL.md"
        if not skill_md.is_file():
            print(f"Missing SKILL.md for user-defined skill: {skill}", file=sys.stderr)
            return 1
        for file in sorted(p for p in skill.rglob("*") if p.is_file()):
            relative = file.relative_to(skill)
            digest = _sha256(file)
            for root in SKILL_ROOTS:
                target = home / root / skill.name / relative
                if target.is_file() and _sha256(target) == digest:
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(file, target)
                print(f"event=user_skill_installed skill={skill.name} root={root} file={relative}")
                changed = True

    changed |= ensure_delegation_rule(
        home / ".codex" / "AGENTS.md", script_dir / "external-agent-delegation-codex.md"
    )
    changed |= ensure_delegation_rule(
        home / ".config" / "opencode" / "AGENTS.md",
        script_dir / "external-agent-delegation-opencode.md",
    )
    print("BOOTSTRAP_STATUS=configured" if changed else "BOOTSTRAP_STATUS=already-configured")
    return 0


if __name__ == "__main__":
    sys.exit(main())
