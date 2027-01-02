#!/usr/bin/env python3
"""Install system packages and configure system services with proxy enabled."""

import configparser
import os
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


def installed_packages() -> set[str]:
    result = run(["rpm", "-qa", "--qf", "%{NAME}\n"], capture=True)
    return set((result.stdout or "").splitlines())


def repo_enabled(name: str) -> bool:
    """Check whether a dnf repo is enabled by reading repo files."""
    for repo_file in sorted(Path("/etc/yum.repos.d").glob("*.repo")):
        parser = configparser.ConfigParser(strict=False, interpolation=None)
        try:
            parser.read(repo_file, encoding="utf-8")
        except (configparser.Error, OSError):
            continue
        if parser.has_section(name):
            value = parser.get(name, "enabled", fallback="1").strip().lower()
            if value not in ("0", "false", "no"):
                return True
    return False


def enable_repos(installed: set[str]) -> None:
    if "dnf-plugins-core" not in installed:
        log("Installing dnf-plugins-core...")
        ensure_proxy()
        run(["dnf", "install", "-y", "dnf-plugins-core"])
        installed.add("dnf-plugins-core")
    if not repo_enabled("crb"):
        log("Enabling CRB repository...")
        ensure_proxy()
        run(["dnf", "config-manager", "--set-enabled", "crb"])
    if "epel-release" not in installed:
        log("Installing EPEL repository...")
        ensure_proxy()
        run(["dnf", "install", "-y", "epel-release"])
        installed.add("epel-release")


def install_tools(installed: set[str]) -> None:
    missing = [pkg for pkg in PACKAGES if pkg not in installed]
    if not missing:
        log("System, network, and container tools already installed")
        return
    log(f"Installing missing packages: {' '.join(missing)}")
    ensure_proxy()
    run(["dnf", "install", "-y", *missing])


def node_version() -> str:
    if not shutil.which("node"):
        return ""
    result = run(["node", "--version"], capture=True, check=False)
    return (result.stdout or "").strip() if result.returncode == 0 else ""


def node_major(version: str) -> int:
    if not version.startswith("v"):
        return 0
    try:
        return int(version[1:].split(".")[0])
    except ValueError:
        return 0


def install_node() -> None:
    version = node_version()
    if node_major(version) >= 22:
        log(f"Node.js {version} already installed")
        return

    log("Installing Node.js 22 via dnf module...")
    ensure_proxy()
    run(["dnf", "module", "reset", "-y", "nodejs"], check=False)
    run(["dnf", "module", "install", "-y", "nodejs:22/common"])
    version = node_version()
    if node_major(version) < 22:
        die("Node.js 22 installation failed")
    log(f"Node.js {version} installed")


def npm_prefix_configured(user, prefix: str) -> bool:
    npmrc = user.home / ".npmrc"
    if not npmrc.is_file():
        return False
    try:
        lines = npmrc.read_text(encoding="utf-8").splitlines()
    except OSError:
        return False
    return any(line.replace(" ", "") == f"prefix={prefix}" for line in lines)


def configure_npm_prefix() -> None:
    user = load_target_user()
    prefix = str(user.home / ".local")
    if npm_prefix_configured(user, prefix):
        log(f"npm global prefix already set to {prefix}")
        return
    result = run_user(
        user, ["npm", "config", "get", "prefix"], capture=True, check=False,
    )
    if result.returncode == 0 and (result.stdout or "").strip() == prefix:
        log(f"npm global prefix already set to {prefix}")
        return
    log(f"Setting npm global prefix to {prefix}...")
    run_user(user, ["npm", "config", "set", "prefix", prefix])


def service_enabled_and_active(name: str) -> bool:
    enabled = run(["systemctl", "is-enabled", "--quiet", name], check=False).returncode == 0
    active = run(["systemctl", "is-active", "--quiet", name], check=False).returncode == 0
    return enabled and active


def config_system() -> None:
    if not Path("/run/systemd/system").is_dir():
        die("systemd is not running; cannot configure services.")

    if os.path.realpath("/etc/localtime") == "/usr/share/zoneinfo/Asia/Shanghai":
        log("Timezone already set to Asia/Shanghai")
    else:
        log("Configuring system timezone...")
        if run(["timedatectl", "set-timezone", "Asia/Shanghai"], check=False).returncode != 0:
            warn("Failed to set timezone via timedatectl.")

    if service_enabled_and_active("crond"):
        log("crond already enabled and active")
    else:
        log("Enabling crond...")
        run(["systemctl", "enable", "--now", "crond"])
        if run(["systemctl", "is-enabled", "--quiet", "crond"], check=False).returncode != 0:
            die("crond is not enabled.")
        if run(["systemctl", "is-active", "--quiet", "crond"], check=False).returncode != 0:
            die("crond is not active.")

    if write_if_changed(REGISTRIES_CONF, REGISTRIES_CONTENT):
        log("Configured Docker Hub mirrors (docker.1ms.run, docker.m.daocloud.io)")

    if service_enabled_and_active("wsl-shared-mount.service"):
        log("Podman shared mount unit already enabled and active")
    else:
        log("Enabling podman shared mount unit...")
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
    log("Starting system initialization...")
    installed = installed_packages()
    enable_repos(installed)
    install_tools(installed)
    install_node()
    configure_npm_prefix()
    config_system()
    log("System initialization completed successfully!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
