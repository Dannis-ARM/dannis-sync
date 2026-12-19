"""
Copy AGENTS.md to Documents\Cline\Rules directory.
"""

import logging
import os
import shutil
from pathlib import Path

logger = logging.getLogger(__name__)


def agent_sync():
    # Define source and destination paths
    source_file = Path(__file__).parent / "AGENTS.md"
    dest_dir = Path(os.path.expanduser("~")) / "Documents" / "Cline" / "Rules"
    dest_file = dest_dir / "AGENTS.md"
    claude_dir = Path(os.path.expanduser("~")) / ".claude"
    claude_file = claude_dir / "CLAUDE.md"

    # Check if source file exists
    if not source_file.exists():
        logger.error("Source file not found: %s", source_file)
        return False

    # Create destination directories if they don't exist
    dest_dir.mkdir(parents=True, exist_ok=True)
    claude_dir.mkdir(parents=True, exist_ok=True)

    # Copy the files
    shutil.copy2(source_file, dest_file)
    logger.info("Copied %s to %s", source_file, dest_file)
    shutil.copy2(source_file, claude_file)
    logger.info("Copied %s to %s", source_file, claude_file)
    return True


if __name__ == "__main__":
    agent_sync()

