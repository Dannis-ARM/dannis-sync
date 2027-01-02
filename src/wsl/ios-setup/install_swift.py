#!/usr/bin/env python3
"""Install the Swift toolchain for the target user via swiftly."""

import json
import os
import shutil
import sys
import tarfile
import tempfile
from pathlib import Path

from common import (
    check_root,
    chown_user,
    die,
    ensure_proxy,
    load_target_user,
    log,
    run,
    run_user,
)

SWIFTLY_URL = "https://download.swift.org/swiftly/linux/swiftly-x86_64.tar.gz"
SWIFTLY_DIR = Path(".local/share/swiftly")
PREREQ_PACKAGES = [
    "binutils", "ca-certificates", "gcc", "gcc-c++", "git", "gzip",
    "libcurl-devel", "libedit-devel", "libuuid-devel", "libxml2-devel",
    "ncurses-devel", "python3-devel", "rsync", "sqlite-devel", "tar",
    "unzip", "zip", "zlib-devel",
]


def install_prereqs() -> None:
    log("Ensuring Swift prerequisites...")
    run(["dnf", "install", "-y", *PREREQ_PACKAGES])


def install_swiftly(user) -> None:
    swiftly = user.home / SWIFTLY_DIR / "bin" / "swiftly"
    if swiftly.is_file():
        log("swiftly already installed")
        return

    log("Downloading swiftly...")
    tmpdir = Path(tempfile.mkdtemp(prefix=".swiftly-", dir=user.home))
    chown_user(tmpdir, user)
    try:
        archive = tmpdir / "swiftly.tar.gz"
        run_user(user, ["curl", "-fsSL", "--retry", "3", "--retry-delay", "2",
                        SWIFTLY_URL, "-o", str(archive)])
        with tarfile.open(archive, "r:gz") as tar:
            tar.extractall(tmpdir)
        binary = tmpdir / "swiftly"
        if not binary.is_file():
            die("swiftly binary not found in downloaded archive")
        run_user(user, [str(binary), "init", "--skip-install", "--assume-yes",
                        "--quiet-shell-followup"], cwd=user.home)
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)

    if not swiftly.is_file():
        die("swiftly installation failed")
    log("Installed swiftly")


def install_toolchain(user, version: str) -> None:
    swiftly = user.home / SWIFTLY_DIR / "bin" / "swiftly"
    toolchain = user.home / SWIFTLY_DIR / "toolchains" / version
    if toolchain.is_dir():
        log(f"Swift {version} already installed")
        return
    log(f"Installing Swift {version}...")
    run_user(user, [str(swiftly), "install", version, "--assume-yes"],
             cwd=user.home)
    if not toolchain.is_dir():
        die(f"Swift {version} toolchain directory not found: {toolchain}")


def swiftly_in_use(user, version: str) -> bool:
    config = user.home / SWIFTLY_DIR / "config.json"
    try:
        data = json.loads(config.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False
    return isinstance(data, dict) and data.get("inUse") == version


def main() -> int:
    check_root()
    user = load_target_user()
    version = os.environ["SWIFT_VERSION"].lstrip("v")
    swiftly = user.home / SWIFTLY_DIR / "bin" / "swiftly"
    toolchain = user.home / SWIFTLY_DIR / "toolchains" / version

    if swiftly.is_file() and toolchain.is_dir():
        log(f"Swift {version} already installed")
    else:
        ensure_proxy()
        install_prereqs()
        install_swiftly(user)
        install_toolchain(user, version)

    if swiftly_in_use(user, version):
        log(f"Swift {version} already selected")
    else:
        run_user(user, [str(swiftly), "use", version, "--global-default", "--assume-yes"],
                 cwd=user.home)
    return 0


if __name__ == "__main__":
    sys.exit(main())
