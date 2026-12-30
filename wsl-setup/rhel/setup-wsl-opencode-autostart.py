#!/usr/bin/env python3
"""Register a Windows logon task that boots WSL for opencode-serve.

The task runs a hidden PowerShell 7 process executing
``wsl.exe -d <distro> --exec /bin/true``. Booting WSL starts systemd, which
starts the enabled opencode-serve unit installed by install-opencode.sh.
WSL stays running because configure-wslconfig.ps1 sets
``[general] instanceIdleTimeout=-1`` in .wslconfig.
"""

import argparse
import os
import re
import shutil
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
WINTASK_DIR = REPO_ROOT / "src" / "utils" / "wintask"
sys.path.insert(0, str(WINTASK_DIR))

from wintask import TaskManager  # noqa: E402

TASK_NAME = "WSL-OpenCode-Serve"


def legacy_vbs_path() -> Path:
    local_app_data = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(local_app_data) / "opencode" / "wsl-opencode-autostart.vbs"


def build_task_kwargs(distro_name: str) -> dict:
    if not re.fullmatch(r"[A-Za-z0-9._-]+", distro_name):
        raise ValueError(f"Invalid WSL distro name: {distro_name}")

    pwsh = shutil.which("pwsh")
    if not pwsh:
        raise RuntimeError("pwsh not found on PATH; cannot register WSL autostart task")

    system_root = os.environ.get("SystemRoot") or r"C:\Windows"
    wsl = str(Path(system_root) / "System32" / "wsl.exe")
    username = os.environ.get("USERNAME", "")
    domain = os.environ.get("USERDOMAIN", "")
    user = f"{domain}\\{username}" if domain else username
    description = (
        f"Start {distro_name} at logon so opencode serve (127.0.0.1:4096) "
        "is always available"
    )
    action_arguments = (
        "-NoLogo -NoProfile -NonInteractive -WindowStyle Hidden "
        f'-Command "& \'{wsl}\' -d \'{distro_name}\' --exec /bin/true; '
        'exit $LASTEXITCODE"'
    )
    return {
        "exe_path": pwsh,
        "args_str": action_arguments,
        "trigger_type": "logon",
        "user": user,
        "description": description,
        "restart_count": 3,
        "restart_interval": 1,
        "multiple_instances": "IgnoreNew",
        "run_level": "Limited",
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Ensure the WSL OpenCode serve logon task is configured.",
    )
    parser.add_argument("--distro-name", default="Rocky-9", help="WSL distribution name")
    args = parser.parse_args(argv)

    try:
        task_kwargs = build_task_kwargs(args.distro_name)
    except (ValueError, RuntimeError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1

    status = TaskManager.ensure_task(TASK_NAME, **task_kwargs)
    if status is None:
        return 1

    legacy_vbs = legacy_vbs_path()
    changed = False
    if legacy_vbs.exists():
        legacy_vbs.unlink()
        changed = True
        print(f"Removed legacy VBS wrapper: {legacy_vbs}")

    if status == "configured" or changed:
        print("BOOTSTRAP_STATUS=configured")
    else:
        print(f"WSL OpenCode autostart already configured: {TASK_NAME}")
        print("BOOTSTRAP_STATUS=already-configured")
    return 0


if __name__ == "__main__":
    sys.exit(main())
