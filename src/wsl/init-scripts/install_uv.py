#!/usr/bin/env python3
"""Install the pinned uv CLI for the target user via the official installer."""

import os
import sys

from common import (
    check_root,
    die,
    ensure_proxy,
    load_target_user,
    log,
    run_user,
    version_of,
)


def uv_version(user) -> str:
    result = run_user(
        user, ["bash", "-c", 'uv --version 2>/dev/null || "$HOME/.local/bin/uv" --version 2>/dev/null'],
        capture=True, check=False,
    )
    return version_of(result.stdout or "") if result.returncode == 0 else ""


def install_uv(user, expected: str) -> None:
    current = uv_version(user)
    if current == expected.lstrip("v"):
        log(f"uv {expected} already installed")
    else:
        ensure_proxy()
        log(f"Installing uv {expected}...")
        run_user(user, [
            "bash", "-c",
            (
                "set -euo pipefail\n"
                "curl -fsSL https://astral.sh/uv/$1/install.sh "
                "| sh -s -- --no-modify-path"
            ),
            "_", expected.lstrip("v"),
        ])
        current = uv_version(user)
    if current != expected.lstrip("v"):
        die(f"uv version mismatch (expected {expected}, got '{current}')")
    log(f"uv verified: {current}")


def main() -> int:
    check_root()
    user = load_target_user()
    install_uv(user, os.environ["UV_VERSION"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
