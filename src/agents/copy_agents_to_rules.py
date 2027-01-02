"""
Sync the global AGENTS.md to Claude Code, OpenCode and Codex.
"""

import logging
import os
import shutil
import sys
from pathlib import Path

logger = logging.getLogger(__name__)

HOME = Path(os.path.expanduser("~"))
SKILLS_DIR = Path(__file__).parent / "skills"

# destination -> optional delegation fragment appended for that agent
DESTINATIONS = {
    HOME / ".claude" / "CLAUDE.md": None,
    HOME / ".config" / "opencode" / "AGENTS.md": SKILLS_DIR / "external-agent-delegation-opencode.md",
    HOME / ".codex" / "AGENTS.md": SKILLS_DIR / "external-agent-delegation-codex.md",
}


def agent_sync():
    source_file = Path(__file__).parent / "AGENTS.md"
    if not source_file.exists():
        logger.error("Source file not found: %s", source_file)
        return False

    for dest_file, fragment in DESTINATIONS.items():
        dest_file.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source_file, dest_file)
        if fragment and fragment.exists():
            with open(dest_file, "a", encoding="utf-8") as f:
                f.write("\n\n" + fragment.read_text(encoding="utf-8"))
        logger.info("Copied %s to %s", source_file, dest_file)
    return True


if __name__ == "__main__":
    sys.exit(0 if agent_sync() else 1)
