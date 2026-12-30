#!/usr/bin/env python3
"""Install aria2 and JDKs through Scoop."""
import subprocess
import sys

ARIA2_CONFIG = (
    ("aria2-enabled", "true"),
    ("aria2-max-connection-per-server", "16"),
    ("aria2-split", "32"),
    ("aria2-min-split-size", "1M"),
    ("aria2-retry-wait", "4"),
)
APPS = ("aria2", "temurin8-jdk", "temurin21-jdk")


def scoop(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["cmd.exe", "/c", "scoop", *args], capture_output=True, text=True, check=False
    )


def main() -> int:
    for name, value in ARIA2_CONFIG:
        scoop("config", name, value)

    buckets = scoop("bucket", "list")
    if not any(line.split()[:1] == ["java"] for line in buckets.stdout.splitlines()):
        print("Adding java bucket...")
        result = scoop("bucket", "add", "java")
        if result.returncode != 0:
            print(f"scoop bucket add java failed: {result.stderr or result.stdout}", file=sys.stderr)
            return 1

    for app in APPS:
        print(f"Installing {app}...")
        result = scoop("install", app)
        if result.returncode != 0:
            print(f"scoop install {app} failed: {result.stderr or result.stdout}", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
