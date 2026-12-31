#!/usr/bin/env python3
"""Deploy Claude Code status line and notification hooks."""
import hashlib
import json
import os
import shutil
import sys
from pathlib import Path

STATUS_COMMAND = "uv run ~/.claude/status_lines/status_line.py"
SOUND_COMMAND = "powershell.exe -Command \"(New-Object Media.SoundPlayer 'C:\\Windows\\Media\\notify.wav').PlaySync()\""


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _has_command(entries: list[dict], command: str) -> bool:
    return any(
        hook.get("command") == command
        for entry in entries
        for hook in entry.get("hooks", [])
    )


def update_settings(settings_file: Path, file_changed: bool) -> bool:
    """Update settings.json in place; return whether anything changed."""
    if settings_file.is_file():
        data = json.loads(settings_file.read_text(encoding="utf-8-sig"))
    else:
        data = {}
    original = json.loads(json.dumps(data))

    data["statusLine"] = {"type": "command", "command": STATUS_COMMAND, "padding": 0}
    hooks = data.setdefault("hooks", {})
    for event, entry in (
        ("Stop", {"hooks": [{"type": "command", "command": SOUND_COMMAND}]}),
        ("Notification", {"matcher": "", "hooks": [{"type": "command", "command": SOUND_COMMAND}]}),
    ):
        entries = hooks.setdefault(event, [])
        if not _has_command(entries, SOUND_COMMAND):
            entries.append(entry)

    changed = data != original
    if changed:
        settings_file.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return changed or file_changed


def main() -> int:
    script_dir = Path(__file__).resolve().parent
    source_py = script_dir / "claude-cfgs" / "status_line" / "status_line.py"
    if not source_py.is_file():
        print(f"Source not found: {source_py}", file=sys.stderr)
        return 1

    home = Path(os.environ.get("USERPROFILE") or Path.home())
    claude_dir = home / ".claude"
    target_dir = claude_dir / "status_lines"
    target_py = target_dir / "status_line.py"
    settings_file = claude_dir / "settings.json"

    try:
        target_dir.mkdir(parents=True, exist_ok=True)
        file_changed = not target_py.is_file() or _sha256(source_py) != _sha256(target_py)
        if file_changed:
            shutil.copy2(source_py, target_py)
        print(f"Deployed status_line.py -> {target_py}")

        changed = update_settings(settings_file, file_changed)
        print("BOOTSTRAP_STATUS=" + ("configured" if changed else "already-configured"))
        print(f"Configured statusLine and hooks in {settings_file}")
        print("Claude config installed successfully")
        return 0
    except Exception as e:
        print(f"event=claude_config_failed error={e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
