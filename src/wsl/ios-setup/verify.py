#!/usr/bin/env python3
"""Verify the provisioned iOS toolchain using structured state and exit codes."""

import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from common import die, run

SWIFT_VERSION = os.environ["SWIFT_VERSION"]
XTOOL_VERSION = os.environ["XTOOL_VERSION"]


def check_swift_version() -> bool:
    swiftly_dir = Path.home() / ".local" / "share" / "swiftly"
    binary = swiftly_dir / "bin" / "swift"
    toolchain = swiftly_dir / "toolchains" / SWIFT_VERSION
    if not (binary.is_file() and toolchain.is_dir()):
        return False
    try:
        config = json.loads((swiftly_dir / "config.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False
    return isinstance(config, dict) and config.get("inUse") == SWIFT_VERSION


def check_xtool_version() -> bool:
    version = XTOOL_VERSION.lstrip("v")
    binary = Path.home() / ".local" / "bin" / "xtool"
    if not binary.is_file() or not os.access(binary, os.X_OK):
        return False
    data_dir = Path.home() / ".local" / "share" / "xtool"
    version_file = data_dir / "xtool.version"
    appimage = data_dir / "xtool.AppImage"
    try:
        installed = version_file.read_text(encoding="utf-8").strip()
        launcher = binary.read_text(encoding="utf-8")
    except OSError:
        return False
    image = f"localhost/xtool:{version}"
    if installed != version or not appimage.is_file() or f"IMAGE={image}" not in launcher:
        return False
    return run(["podman", "image", "exists", image], check=False).returncode == 0


CHECKS = [
    ("swift_version", check_swift_version),
    ("xtool_version", check_xtool_version),
]


def main() -> int:
    with ThreadPoolExecutor(max_workers=len(CHECKS)) as executor:
        futures = [(name, executor.submit(check)) for name, check in CHECKS]
        for name, future in futures:
            if not future.result():
                die(f"verification '{name}' failed")
            print(f"event=verified check={name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
