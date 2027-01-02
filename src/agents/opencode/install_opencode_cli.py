#!/usr/bin/env python3
"""Install the pinned OpenCode CLI through Bun."""
import json
import shutil
import subprocess
import sys
from pathlib import Path


def main() -> int:
    versions = json.loads((Path(__file__).resolve().parents[2] / "versions.json").read_text(encoding="utf-8"))
    version = versions.get("opencode-cli")
    if not version:
        print("Missing 'opencode-cli' version in src/versions.json", file=sys.stderr)
        return 1

    bun_home = Path.home() / ".bun" / "bin"
    bun = shutil.which("bun") or str(bun_home / "bun.exe")
    if not Path(bun).is_file():
        print("bun not found; cannot install OpenCode CLI", file=sys.stderr)
        return 1

    opencode = shutil.which("opencode") or str(bun_home / "opencode.exe")
    current = None
    if Path(opencode).is_file():
        result = subprocess.run([opencode, "--version"], capture_output=True, text=True, check=False)
        if result.returncode == 0:
            current = result.stdout.strip()
    if current and version in current:
        print(f"OpenCode CLI v{version} already installed")
        return 0

    print(f"Installing OpenCode CLI v{version}...")
    result = subprocess.run(
        [bun, "install", "-g", "--trust", f"@opencode/cli@{version}"], check=False
    )
    if result.returncode != 0:
        print(f"bun install -g @opencode/cli@{version} failed with exit code {result.returncode}", file=sys.stderr)
        return result.returncode
    if not Path(opencode).is_file():
        print(f"Installation verification failed: {opencode} not found", file=sys.stderr)
        return 1
    print(f"Installed OpenCode CLI v{version}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
