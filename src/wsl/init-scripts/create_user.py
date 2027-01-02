#!/usr/bin/env python3
"""Create or converge the default user with wheel group and NOPASSWD sudo."""

import os
import sys

from common import check_root, die, log, run, target_user_name


def main() -> int:
    check_root()
    username = sys.argv[1] if len(sys.argv) > 1 else target_user_name()

    if run(["id", username], check=False).returncode == 0:
        log(f"User {username} exists; ensuring wheel group membership")
        run(["usermod", "-aG", "wheel", username])
    else:
        log(f"Creating user {username}...")
        run(["useradd", "-m", "-c", "Admin Dannis", "-s", "/bin/bash", "-G", "wheel", username])

    sudoers = "/etc/sudoers.d/wheel-nopasswd"
    try:
        with open(sudoers, "w", encoding="utf-8") as f:
            f.write("%wheel ALL=(ALL) NOPASSWD: ALL\n")
        os.chmod(sudoers, 0o440)
    except OSError as exc:
        die(f"Failed to configure {sudoers}: {exc}")

    log(f"User {username} configured (wheel + NOPASSWD)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
