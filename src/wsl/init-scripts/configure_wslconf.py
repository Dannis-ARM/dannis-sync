#!/usr/bin/env python3
"""Configure /etc/wsl.conf (systemd, interop, default user) and podman unit."""

import sys

from common import check_root, log, target_user_name, write_if_changed

WSL_CONF = "/etc/wsl.conf"
SHARED_MOUNT_UNIT = "/etc/systemd/system/wsl-shared-mount.service"

SHARED_MOUNT_CONTENT = """[Unit]
Description=Make root mount shared for rootless podman
After=local-fs.target

[Service]
Type=oneshot
ExecStart=/usr/bin/mount --make-rshared /
RemainAfterExit=yes

[Install]
WantedBy=multi-user.target
"""


def main() -> int:
    log("Configuring WSL...")
    check_root()

    user = target_user_name()
    wsl_conf = (
        "[boot]\n"
        "systemd=true\n"
        "\n"
        "[interop]\n"
        "enabled = true\n"
        "appendWindowsPath = false\n"
        "\n"
        "[user]\n"
        f"default = {user}\n"
    )
    if write_if_changed(WSL_CONF, wsl_conf):
        changed = "true"
        log(f"wsl.conf updated (systemd=true, appendWindowsPath=false, default={user})")
    else:
        changed = "false"
        log("wsl.conf already up to date")

    if write_if_changed(SHARED_MOUNT_UNIT, SHARED_MOUNT_CONTENT):
        log(f"shared mount unit written to {SHARED_MOUNT_UNIT}")
    else:
        log("shared mount unit already up to date")

    print(f"WSL_CONF_CHANGED={changed}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
