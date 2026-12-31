#!/usr/bin/env python3
"""Verify the provisioned iOS toolchain using command exit codes."""

import os
import sys
from pathlib import Path

from common import die, run, version_matches

SWIFT_VERSION = os.environ["SWIFT_VERSION"]
XTOOL_VERSION = os.environ["XTOOL_VERSION"]


def check_swift_version() -> bool:
    binary = Path.home() / ".local" / "share" / "swiftly" / "bin" / "swift"
    if not binary.is_file():
        return False
    result = run([str(binary), "--version"], capture=True, check=False, cwd=Path.home())
    return result.returncode == 0 and f"Swift version {SWIFT_VERSION} " in (result.stdout or "")


def check_xtool_version() -> bool:
    binary = Path.home() / ".local" / "bin" / "xtool"
    if not binary.is_file():
        return False
    result = run([str(binary), "--version"], capture=True, check=False, cwd=Path.home())
    return result.returncode == 0 and version_matches(result.stdout or "", XTOOL_VERSION)


CHECKS = [
    ("swift_version", check_swift_version),
    ("xtool_version", check_xtool_version),
]


def main() -> int:
    for name, check in CHECKS:
        if not check():
            die(f"verification '{name}' failed")
        print(f"event=verified check={name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
