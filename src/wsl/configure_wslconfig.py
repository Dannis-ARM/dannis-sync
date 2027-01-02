#!/usr/bin/env python3
"""Idempotently merge WSL 2 resource/network settings into %USERPROFILE%\\.wslconfig.

Settings:
- [general] instanceIdleTimeout=-1 (disable WSL distro auto shutdown)
- memory = physical RAM x 50% (rounded up to whole GB)
- swap   = memory x 25% (rounded up to whole GB)
- networkingMode=mirrored, autoProxy=true, autoMemoryReclaim=gradual, sparseVhd=true

Unknown sections/keys and comments are preserved. A timestamped backup is written
before changes, and `wsl --shutdown` runs only when the content changed.
"""
import argparse
import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from wsl_common import (
    desired_wslconfig,
    get_physical_memory_bytes,
    memory_settings,
    merge_ini_content,
)


def default_wslconfig_path() -> Path:
    return Path(os.environ.get("USERPROFILE") or Path.home()) / ".wslconfig"


def apply_wslconfig(path: Path, *, shutdown: bool = True) -> tuple[bool, int, int]:
    memory_gb, swap_gb = memory_settings(get_physical_memory_bytes())
    desired = desired_wslconfig(memory_gb, swap_gb)

    existing = path.read_text(encoding="utf-8") if path.is_file() else ""
    merged = merge_ini_content(existing, desired)

    if merged.strip() == existing.replace("\r\n", "\n").strip():
        print(f"event=wslconfig_unchanged path={path} memory={memory_gb}GB swap={swap_gb}GB")
        return False, memory_gb, swap_gb

    if path.is_file():
        backup = path.with_name(f"{path.name}.bak.{datetime.now():%Y%m%d%H%M%S}")
        shutil.copy2(path, backup)
        print(f"event=wslconfig_backup path={backup}")

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(merged, encoding="utf-8", newline="\n")
    print(f"event=wslconfig_updated path={path} memory={memory_gb}GB swap={swap_gb}GB")

    if shutdown:
        print("event=wsl_shutdown")
        result = subprocess.run(["wsl", "--shutdown"], check=False)
        if result.returncode != 0:
            raise RuntimeError(f"wsl --shutdown failed with exit code {result.returncode}")
    return True, memory_gb, swap_gb


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Merge WSL 2 settings into .wslconfig.")
    parser.add_argument("--path", type=Path, default=default_wslconfig_path())
    parser.add_argument("--no-shutdown", action="store_true",
                        help="Do not run wsl --shutdown when the file changed")
    args = parser.parse_args(argv)

    try:
        changed, _memory_gb, _swap_gb = apply_wslconfig(
            args.path, shutdown=not args.no_shutdown
        )
    except (OSError, RuntimeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"BOOTSTRAP_STATUS={'configured' if changed else 'already-configured'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
