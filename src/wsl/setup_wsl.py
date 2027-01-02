#!/usr/bin/env python3
"""Manual provisioning entrypoint for Rocky Linux 9 on WSL (idempotent).

Phases:
1. Pre-check: Windows build supports mirrored networking, WSL is available,
   Clash listens on 127.0.0.1:7890
2. Merge %USERPROFILE%\\.wslconfig; shutdown WSL only if changed
3. Import Rocky 9 WSL image if missing
4. Set Rocky 9 as the default WSL distro
5. Run rockylinux_init.py to converge the distro
6. Configure the OpenCode autostart batch

Bootstrap runs these phases as separate Tasks; this script composes them for
manual invocation.
"""
import argparse
import subprocess
import sys
from pathlib import Path

from wsl_common import DEFAULT_DISTRO, DEFAULT_USER

SCRIPT_DIR = Path(__file__).resolve().parent


def run_phase(script: str, *args: str) -> None:
    cmd = [sys.executable, str(SCRIPT_DIR / script), *args]
    result = subprocess.run(cmd, check=False)
    if result.returncode != 0:
        raise RuntimeError(f"{script} failed with exit code {result.returncode}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Provision Rocky Linux 9 on WSL.")
    parser.add_argument("--distro-name", default=DEFAULT_DISTRO)
    parser.add_argument("--user", default=DEFAULT_USER)
    parser.add_argument("--skip-wsl-config", action="store_true")
    args = parser.parse_args()

    print("event=precheck_start")
    try:
        run_phase("check_wsl_prereqs.py")
        if not args.skip_wsl_config:
            run_phase("configure_wslconfig.py")
        run_phase("install_rockylinux.py", "--distro-name", args.distro_name)
        run_phase("set_wsl_default.py", "--distro-name", args.distro_name)
        run_phase("rockylinux_init.py", "-d", args.distro_name, "-u", args.user)
        run_phase("setup_wsl_opencode_autostart.py", "--distro-name", args.distro_name)
    except RuntimeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"event=wsl_setup_complete distro={args.distro_name} user={args.user}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
