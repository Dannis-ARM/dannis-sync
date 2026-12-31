#!/usr/bin/env python3
"""Link the global OpenCode config to this repository."""
import os
import shutil
import sys
from datetime import datetime
from pathlib import Path


def _normalize_path(path: Path) -> str:
    text = str(path)
    if text.startswith("\\\\?\\"):
        text = text[4:]
    return os.path.normcase(os.path.abspath(text))


def main() -> int:
    source = (Path(__file__).resolve().parent / "configs" / "opencode.jsonc").resolve()
    home = Path(os.environ.get("USERPROFILE") or Path.home())
    config_dir = home / ".config" / "opencode"
    target = config_dir / "opencode.jsonc"
    backup_dir = config_dir / "backups"

    if target.is_symlink():
        link_target = Path(os.readlink(target))
        resolved = link_target if link_target.is_absolute() else config_dir / link_target
        if _normalize_path(resolved) == _normalize_path(source):
            print("BOOTSTRAP_STATUS=already-configured")
            print(f"OpenCode config already linked: {target} -> {source}")
            return 0

    if target.is_dir() and not target.is_symlink():
        print(f"OpenCode config target is a directory: {target}", file=sys.stderr)
        return 1
    if target.exists() or target.is_symlink():
        if not target.is_symlink():
            backup_dir.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            backup_path = backup_dir / f"opencode_{stamp}{target.suffix}"
            shutil.copy2(target, backup_path)
            print(f"Backed up existing OpenCode config: {target} -> {backup_path}")
        target.unlink()

    config_dir.mkdir(parents=True, exist_ok=True)
    try:
        os.symlink(source, target)
    except OSError as e:
        print(
            f"Failed to create OpenCode config symlink {target} -> {source} "
            f"(enable Developer Mode or run elevated): {e}",
            file=sys.stderr,
        )
        return 1
    print(f"Configured OpenCode config symlink: {target} -> {source}")
    print("BOOTSTRAP_STATUS=configured")
    return 0


if __name__ == "__main__":
    sys.exit(main())
