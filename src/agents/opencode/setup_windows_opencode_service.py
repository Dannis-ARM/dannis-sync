#!/usr/bin/env python3
"""Configure the Startup-folder batch that runs the Windows OpenCode service.

The batch starts windows_opencode_service.py under pythonw.exe at Windows
logon, which syncs the Bitwarden password into OpenCode's service.json and
starts the fixed-port service. Replaces the old OpenCode Service shortcut.
"""
import os
import sys
from pathlib import Path

LAUNCHER = Path(__file__).resolve().parent / "windows_opencode_service.py"
STARTUP_BATCH_NAME = "OpenCode Windows.bat"
LEGACY_SHORTCUT_NAME = "OpenCode Service.lnk"
SERVER_URL = "http://0.0.0.0:4097"


def startup_dir() -> Path:
    appdata = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
    return Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"


def pythonw_path() -> Path:
    candidate = Path(sys.executable).with_name("pythonw.exe")
    return candidate if candidate.is_file() else Path(sys.executable)


def batch_content() -> str:
    return (
        "@echo off\r\n"
        f'start "" /b "{pythonw_path()}" "{LAUNCHER}" --sync-secret\r\n'
    )


def write_batch(path: Path, content: str) -> bool:
    if path.is_file() and path.read_bytes() == content.encode("utf-8"):
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content.encode("utf-8"))
    return True


def main() -> int:
    if not LAUNCHER.is_file():
        print(f"error: Launcher script not found: {LAUNCHER}", file=sys.stderr)
        return 1

    startup = startup_dir()
    changed = write_batch(startup / STARTUP_BATCH_NAME, batch_content())

    legacy = startup / LEGACY_SHORTCUT_NAME
    if legacy.exists():
        legacy.unlink()
        changed = True
        print(f"Removed legacy shortcut: {legacy}")

    print(f"OpenCode (Windows) server: {SERVER_URL}")
    print("Password: Bitwarden secret WSL_OPENCODE_SECRET (synced at logon)")
    if changed:
        print("BOOTSTRAP_STATUS=configured")
    else:
        print(f"Windows OpenCode startup already configured: {startup / STARTUP_BATCH_NAME}")
        print("BOOTSTRAP_STATUS=already-configured")
    return 0


if __name__ == "__main__":
    sys.exit(main())
