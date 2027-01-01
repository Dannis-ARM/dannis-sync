#!/usr/bin/env python3
"""Install system packages and configure system services with proxy enabled."""

import shutil
import sys
from pathlib import Path

from common import (
    check_root,
    die,
    ensure_proxy,
    load_target_user,
    log,
    run,
    run_user,
    warn,
    write_if_changed,
)

PACKAGES = [
    "git", "curl", "jq", "tar", "zip", "unzip", "tmux", "vim-enhanced", "htop",
    "openssh-clients", "cronie", "podman", "podman-docker", "fuse-overlayfs",
    "dnf-plugins-core", "epel-release", "python3", "gh",
]

REGISTRIES_CONF = "/etc/containers/registries.conf.d/99-mirrors.conf"
REGISTRIES_CONTENT = """[[registry]]
location = "docker.io"

[[registry.mirror]]
location = "docker.1ms.run"

[[registry.mirror]]
location = "docker.m.daocloud.io"
"""


def enable_repos() -> None:
    if run(["rpm", "-q", "dnf-plugins-core"], check=False).returncode != 0:
        log("Installing dnf-plugins-core...")
        run(["dnf", "install", "-y", "dnf-plugins-core"])
    repolist = run(["dnf", "repolist", "enabled"], capture=True, check=False)
    if not any(line.startswith("crb") for line in (repolist.stdout or "").splitlines()):
        log("Enabling CRB repository...")
        run(["dnf", "config-manager", "--set-enabled", "crb"])
    if run(["rpm", "-q", "epel-release"], check=False).returncode != 0:
        log("Installing EPEL repository...")
        run(["dnf", "install", "-y", "epel-release"])


def install_tools() -> None:
    missing = [pkg for pkg in PACKAGES
               if run(["rpm", "-q", "--quiet", pkg], check=False).returncode != 0]
    if not missing:
        log("System, network, and container tools already installed")
        return
    log(f"Installing missing packages: {' '.join(missing)}")
    run(["dnf", "install", "-y", *missing])


def install_node() -> None:
    major = 0
    if shutil.which("node"):
        result = run(
            ["node", "-p", 'process.versions.node.split(".")[0]'],
            capture=True, check=False,
        )
        if result.returncode == 0:
            major = int((result.stdout or "0").strip() or 0)
    if major >= 22:
        version = run(["node", "--version"], capture=True).stdout.strip()
        log(f"Node.js {version} already installed")
        return

    log("Installing Node.js 22 via dnf module...")
    run(["dnf", "module", "reset", "-y", "nodejs"], check=False)
    run(["dnf", "module", "install", "-y", "nodejs:22/common"])
    result = run(
        ["node", "-p", 'process.versions.node.split(".")[0]'],
        capture=True, check=False,
    )
    if result.returncode != 0 or int((result.stdout or "0").strip() or 0) < 22:
        die("Node.js 22 installation failed")
    version = run(["node", "--version"], capture=True).stdout.strip()
    log(f"Node.js {version} installed")


def configure_npm_prefix() -> None:
    user = load_target_user()
    prefix = str(user.home / ".local")
    result = run_user(
        user, ["npm", "config", "get", "prefix"], capture=True, check=False,
    )
    if result.returncode == 0 and (result.stdout or "").strip() == prefix:
        log(f"npm global prefix already set to {prefix}")
        return
    log(f"Setting npm global prefix to {prefix}...")
    run_user(user, ["npm", "config", "set", "prefix", prefix])


def config_system() -> None:
    if not Path("/run/systemd/system").is_dir():
        die("systemd is not running; cannot configure services.")

    log("Configuring system timezone...")
    if run(["timedatectl", "set-timezone", "Asia/Shanghai"], check=False).returncode != 0:
        warn("Failed to set timezone via timedatectl.")

    log("Enabling crond...")
    run(["systemctl", "enable", "--now", "crond"])
    if run(["systemctl", "is-enabled", "--quiet", "crond"], check=False).returncode != 0:
        die("crond is not enabled.")
    if run(["systemctl", "is-active", "--quiet", "crond"], check=False).returncode != 0:
        die("crond is not active.")

    if write_if_changed(REGISTRIES_CONF, REGISTRIES_CONTENT):
        log("Configured Docker Hub mirrors (docker.1ms.run, docker.m.daocloud.io)")

    log("Enabling podman shared mount unit...")
    run(["systemctl", "daemon-reload"])
    run(["systemctl", "enable", "--now", "wsl-shared-mount.service"])
    findmnt = run(
        ["findmnt", "--noheadings", "--output", "PROPAGATION", "--target", "/"],
        capture=True, check=False,
    )
    if "shared" not in (findmnt.stdout or "").split():
        die("Root mount propagation is not shared.")
    log("Root mount propagation is shared")

    user = load_target_user()
    linger = run(
        ["loginctl", "show-user", user.name, "-p", "Linger", "--value"],
        capture=True, check=False,
    )
    if (linger.stdout or "").strip() == "yes":
        log(f"Linger already enabled for {user.name}")
    else:
        run(["loginctl", "enable-linger", user.name])
        log(f"Enabled linger for {user.name}")


def main() -> int:
    check_root()
    ensure_proxy()
    log("Starting system initialization...")
    enable_repos()
    install_tools()
    install_node()
    configure_npm_prefix()
    config_system()
    log("System initialization completed successfully!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
