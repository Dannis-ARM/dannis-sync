#!/usr/bin/env python3
"""Configure /etc/wsl.conf (systemd, interop, default user) and podman unit."""

import sys
import time
from pathlib import Path

from common import check_root, die, log, run, target_user_name, write_if_changed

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


def wait_for_systemd_ready() -> None:
    deadline = time.time() + 60
    while time.time() < deadline:
        if run(["systemctl", "is-system-running", "--quiet"], check=False).returncode == 0:
            print("event=systemd_state state=running", flush=True)
            return
        if run(["systemctl", "is-active", "--quiet", "multi-user.target"],
               check=False).returncode == 0:
            print("event=systemd_state state=degraded", flush=True)
            return
        time.sleep(2)
    die("systemd did not become ready before timeout")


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
        if changed == "false" and Path("/run/systemd/system").is_dir():
            run(["systemctl", "daemon-reload"])
    else:
        log("shared mount unit already up to date")

    print(f"WSL_CONF_CHANGED={changed}")
    if changed == "false":
        wait_for_systemd_ready()
    return 0


if __name__ == "__main__":
    sys.exit(main())
