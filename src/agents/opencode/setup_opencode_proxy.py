#!/usr/bin/env python3
"""Persist proxy environment variables for the OpenCode background service."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path


def _run(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(args, capture_output=True, text=True, check=False)


def main() -> int:
    proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("HTTP_PROXY")
    if not proxy:
        print("No proxy configured; set HTTPS_PROXY or HTTP_PROXY before running this script", file=sys.stderr)
        return 1

    opencode = shutil.which("opencode") or str(Path.home() / ".bun" / "bin" / "opencode.exe")
    if not Path(opencode).is_file():
        print("opencode not found; cannot configure OpenCode proxy", file=sys.stderr)
        return 1

    current = {}
    result = _run([opencode, "service", "get", "env"])
    if result.returncode == 0 and result.stdout.strip():
        try:
            parsed = json.loads(result.stdout)
            if isinstance(parsed, dict):
                current = parsed
        except json.JSONDecodeError:
            print("Warning: Could not parse current OpenCode service environment", file=sys.stderr)
    else:
        print("Warning: Could not read current OpenCode service environment; applying proxy settings anyway", file=sys.stderr)

    settings = {"HTTP_PROXY": proxy, "HTTPS_PROXY": proxy}
    changed = []
    for name, value in settings.items():
        if current.get(name) == value:
            continue
        result = _run([opencode, "service", "set", "env", name, value])
        if result.returncode != 0:
            print(f"opencode service set env {name} failed with exit code {result.returncode}", file=sys.stderr)
            return result.returncode
        changed.append(name)

    if not changed:
        print("BOOTSTRAP_STATUS=already-configured")
        print(f"OpenCode proxy already configured: {proxy}")
        return 0

    result = _run([opencode, "service", "start"])
    if result.returncode != 0:
        print(f"opencode service start failed with exit code {result.returncode}", file=sys.stderr)
        return result.returncode
    print(f"Configured OpenCode proxy ({', '.join(changed)}): {proxy}")
    print("BOOTSTRAP_STATUS=configured")
    return 0


if __name__ == "__main__":
    sys.exit(main())
