#!/usr/bin/env python3
"""Persist the bootstrap proxy into Scoop's configuration."""
import os
import subprocess
import sys


def _scoop(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["cmd.exe", "/c", "scoop", *args], capture_output=True, text=True, check=False
    )


def main() -> int:
    expected = os.environ.get("SCOOP_PROXY")
    if not expected:
        print("event=scoop_proxy_failed reason=missing_proxy", file=sys.stderr)
        return 1
    current = _scoop("config", "proxy")
    if current.returncode != 0:
        print(f"event=scoop_proxy_failed operation=read exit_code={current.returncode}", file=sys.stderr)
        return 1
    if current.stdout.strip() == expected:
        print("BOOTSTRAP_STATUS=already-configured")
        return 0
    result = _scoop("config", "proxy", expected)
    if result.returncode != 0:
        print(f"event=scoop_proxy_failed operation=write exit_code={result.returncode}", file=sys.stderr)
        return 1
    print("BOOTSTRAP_STATUS=configured")
    return 0


if __name__ == "__main__":
    sys.exit(main())
