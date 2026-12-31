#!/usr/bin/env python3
"""Install pinned PowerShell through Scoop and configure the profile."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

PROFILE_BLOCK = (
    "\n# PSReadLine Optimization\n"
    "Import-Module PSReadLine -ErrorAction SilentlyContinue\n"
    "Set-PSReadLineOption -PredictionSource History\n"
)


def scoop(*args: str, capture: bool = False) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["cmd.exe", "/c", "scoop", *args],
        capture_output=capture, text=True, check=False,
    )


def main() -> int:
    if not shutil.which("scoop"):
        print("Scoop missing", file=sys.stderr)
        return 1
    versions = json.loads((Path(__file__).resolve().parents[2] / "versions.json").read_text(encoding="utf-8"))
    version = versions["pwsh"]

    listed = scoop("list", "pwsh", capture=True)
    if version not in listed.stdout:
        print(f"Installing pwsh {version}...")
        result = scoop("install", f"pwsh@{version}")
        if result.returncode != 0:
            print(f"scoop install pwsh@{version} failed", file=sys.stderr)
            return 1
        result = scoop("hold", "pwsh")
        if result.returncode != 0:
            print("scoop hold pwsh failed", file=sys.stderr)
            return 1

    profile = Path.home() / "Documents" / "PowerShell" / "Microsoft.PowerShell_profile.ps1"
    profile.parent.mkdir(parents=True, exist_ok=True)
    if not profile.is_file() or "PredictionSource History" not in profile.read_text(encoding="utf-8"):
        with open(profile, "a", encoding="utf-8", newline="") as f:
            f.write(PROFILE_BLOCK)
        print(f"Profile updated: {profile}")
    else:
        print("Profile already configured.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
