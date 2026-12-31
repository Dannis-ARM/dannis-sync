#!/usr/bin/env python3
"""Check WSL provisioning prerequisites: Windows 11 22H2+, WSL available, Clash on 7890."""
import socket
import subprocess
import sys

from wsl_common import PROXY_HOST, PROXY_PORT

MIN_BUILD = 22621


def check_windows_build() -> int:
    if not hasattr(sys, "getwindowsversion"):
        raise RuntimeError("This script must run on Windows")
    build = sys.getwindowsversion().build
    if build < MIN_BUILD:
        raise RuntimeError(
            f"Mirrored networking requires Windows 11 22H2+ (build >= {MIN_BUILD}), "
            f"current build is {build}"
        )
    return build


def check_wsl_available() -> None:
    result = subprocess.run(["wsl", "--version"], capture_output=True, check=False)
    if result.returncode != 0:
        raise RuntimeError("WSL is not available. Install or update WSL 2 first.")


def check_clash_listening() -> None:
    try:
        with socket.create_connection((PROXY_HOST, PROXY_PORT), timeout=1):
            return
    except OSError as exc:
        raise RuntimeError(
            f"Clash is not listening on {PROXY_HOST}:{PROXY_PORT}. "
            "Start Clash Verge, then re-run."
        ) from exc


def main() -> int:
    try:
        build = check_windows_build()
        check_wsl_available()
        check_clash_listening()
    except RuntimeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"event=precheck_ok build={build}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
