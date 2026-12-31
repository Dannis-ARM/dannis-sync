#!/usr/bin/env python3
"""Deploy the shared .gitconfig and include it from the global Git config."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

INCLUDE_PATH = "~/.config/git-configs/.gitconfig"


def main() -> int:
    source = (Path(__file__).resolve().parents[3] / "configs" / "git-configs" / ".gitconfig").resolve()
    home = Path(os.environ.get("USERPROFILE") or Path.home())
    config_dir = home / ".config" / "git-configs"
    target = config_dir / ".gitconfig"

    if not shutil.which("git"):
        print("git not found on PATH; cannot configure globals", file=sys.stderr)
        return 1

    changed = False
    config_dir.mkdir(parents=True, exist_ok=True)
    desired = source.read_bytes()
    if not target.is_file() or target.read_bytes() != desired:
        target.write_bytes(desired)
        changed = True
        print(f"Deployed shared Git config: {target}")

    existing = subprocess.run(
        ["git", "config", "--global", "--get-all", "include.path"],
        capture_output=True, text=True, check=False,
    )
    includes = existing.stdout.splitlines() if existing.returncode == 0 else []
    if includes != [INCLUDE_PATH]:
        result = subprocess.run(
            ["git", "config", "--global", "--replace-all", "include.path", INCLUDE_PATH],
            check=False,
        )
        if result.returncode != 0:
            print("Failed to set include.path in global Git config", file=sys.stderr)
            return 1
        changed = True
        print(f"Registered include.path: {INCLUDE_PATH}")

    if changed:
        print("BOOTSTRAP_STATUS=configured")
    else:
        print(f"Shared Git config already up to date: {target}")
        print("BOOTSTRAP_STATUS=already-configured")
    return 0


if __name__ == "__main__":
    sys.exit(main())
