#!/usr/bin/env python3
"""Configure a Startup-folder batch that boots WSL for opencode-serve.

The batch runs wsl-opencode-boot.py under pythonw.exe at Windows logon.
Booting WSL starts systemd, which starts the enabled opencode-serve unit
installed by install-opencode.sh. WSL stays running because
configure-wslconfig.ps1 sets ``[general] instanceIdleTimeout=-1`` in .wslconfig.
"""

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SERVER_URL = "http://127.0.0.1:4096"
NOTIFY_SCRIPT = REPO_ROOT / "src" / "agents" / "opencode" / "show-opencode-server-info.ps1"
BOOT_SCRIPT = REPO_ROOT / "src" / "agents" / "opencode" / "wsl-opencode-boot.py"
STARTUP_BATCH_NAME = "WSL OpenCode.bat"
LEGACY_TASK_NAME = "WSL-OpenCode-Serve"


def _emit_notice(message: str) -> None:
    """Show a hint in the bootstrap UI, or plain output when run manually."""
    if os.environ.get("BOOTSTRAP_STREAM") == "1":
        print(f"BOOTSTRAP_NOTICE {message}")
    else:
        print(message)


def show_notification() -> None:
    """Show the OpenCode server URL once, when configuration is applied."""
    if not NOTIFY_SCRIPT.is_file():
        return
    subprocess.run(
        [
            "powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
            "-File", str(NOTIFY_SCRIPT), "-Url", SERVER_URL,
        ],
        check=False,
    )


def legacy_vbs_path() -> Path:
    local_app_data = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(local_app_data) / "opencode" / "wsl-opencode-autostart.vbs"


def startup_dir() -> Path:
    appdata = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
    return Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"


def pythonw_path() -> Path:
    candidate = Path(sys.executable).with_name("pythonw.exe")
    return candidate if candidate.is_file() else Path(sys.executable)


def batch_content(distro_name: str) -> str:
    return (
        "@echo off\r\n"
        f'start "" /b "{pythonw_path()}" "{BOOT_SCRIPT}" --distro-name "{distro_name}"\r\n'
    )


def write_batch(path: Path, content: str) -> bool:
    if path.is_file() and path.read_bytes() == content.encode("utf-8"):
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content.encode("utf-8"))
    return True


def remove_legacy_task() -> bool:
    """Remove the old scheduled task if present; return True when removed."""
    query = subprocess.run(
        ["schtasks.exe", "/Query", "/TN", LEGACY_TASK_NAME],
        capture_output=True, check=False,
    )
    if query.returncode != 0:
        return False
    result = subprocess.run(
        ["schtasks.exe", "/Delete", "/TN", LEGACY_TASK_NAME, "/F"],
        capture_output=True, check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(f"Failed to remove legacy scheduled task {LEGACY_TASK_NAME}")
    return True


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Ensure the WSL OpenCode boot batch is configured.",
    )
    parser.add_argument("--distro-name", default="Rocky-9", help="WSL distribution name")
    args = parser.parse_args(argv)

    if not re.fullmatch(r"[A-Za-z0-9._-]+", args.distro_name):
        print(f"error: Invalid WSL distro name: {args.distro_name}", file=sys.stderr)
        return 1
    if not BOOT_SCRIPT.is_file():
        print(f"error: Boot script not found: {BOOT_SCRIPT}", file=sys.stderr)
        return 1

    changed = write_batch(startup_dir() / STARTUP_BATCH_NAME, batch_content(args.distro_name))

    legacy_vbs = legacy_vbs_path()
    if legacy_vbs.exists():
        legacy_vbs.unlink()
        changed = True
        print(f"Removed legacy VBS wrapper: {legacy_vbs}")

    try:
        if remove_legacy_task():
            changed = True
            print(f"Removed legacy scheduled task: {LEGACY_TASK_NAME}")
    except RuntimeError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1

    _emit_notice(f"OpenCode (WSL) server: {SERVER_URL}")
    _emit_notice("OpenCode Desktop: Settings -> Servers -> Add server")
    _emit_notice("Password: sudo cat /etc/opencode/server.env (inside Rocky-9)")
    if changed:
        show_notification()
        print("BOOTSTRAP_STATUS=configured")
    else:
        print(f"WSL OpenCode startup already configured: {startup_dir() / STARTUP_BATCH_NAME}")
        print("BOOTSTRAP_STATUS=already-configured")
    return 0


if __name__ == "__main__":
    sys.exit(main())
