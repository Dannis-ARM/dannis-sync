#!/usr/bin/env python3
"""Install pinned PowerShell through Scoop and configure the profile."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

PROFILE_LINES = (
    "# PSReadLine Optimization",
    "Import-Module PSReadLine -ErrorAction SilentlyContinue",
    "Set-PSReadLineOption -PredictionSource History",
    "Set-PSReadLineOption -PredictionViewStyle ListView",
    "Set-Alias cl clear",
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
    content = profile.read_text(encoding="utf-8") if profile.is_file() else ""
    missing = [line for line in PROFILE_LINES if line not in content]
    if missing:
        with open(profile, "a", encoding="utf-8", newline="") as f:
            if content and not content.endswith("\n"):
                f.write("\n")
            block = []
            if "# PSReadLine Optimization" not in content:
                block.append("# PSReadLine Optimization")
            block.extend(line for line in missing if line != "# PSReadLine Optimization")
            f.write("\n" + "\n".join(block) + "\n")
        print(f"Profile updated: {profile}")
    else:
        print("Profile already configured.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
