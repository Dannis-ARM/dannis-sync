#!/usr/bin/env python3
"""Boot the WSL distro that hosts opencode-serve.

Runs under pythonw.exe at Windows logon via the Startup folder batch file,
so it creates no console window and never invokes PowerShell.
"""
import argparse
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

LOG_PATH = (
    Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    / "opencode"
    / "wsl-opencode-boot.log"
)


def log(message: str) -> None:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(LOG_PATH, "a", encoding="utf-8") as f:
        f.write(f"{stamp} {message}\n")


def boot_wsl(distro_name: str, attempts: int = 5, delay: float = 3.0) -> int:
    wsl = str(Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "wsl.exe")
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    for attempt in range(1, attempts + 1):
        result = subprocess.run(
            [wsl, "-d", distro_name, "--exec", "/bin/true"],
            capture_output=True,
            text=True,
            creationflags=creationflags,
            check=False,
        )
        if result.returncode == 0:
            log(f"WSL '{distro_name}' booted (attempt {attempt})")
            return 0
        detail = (result.stderr or result.stdout or "").strip()
        log(f"attempt {attempt} failed rc={result.returncode}: {detail}")
        if attempt < attempts:
            time.sleep(delay)
    log(f"giving up after {attempts} attempts")
    return 1


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--distro-name", default="Rocky-9", help="WSL distribution name")
    parser.add_argument("--attempts", type=int, default=5, help="Number of boot attempts")
    parser.add_argument("--delay", type=float, default=3.0, help="Seconds between attempts")
    args = parser.parse_args(argv)
    return boot_wsl(args.distro_name, max(1, args.attempts), max(0.0, args.delay))


if __name__ == "__main__":
    sys.exit(main())
