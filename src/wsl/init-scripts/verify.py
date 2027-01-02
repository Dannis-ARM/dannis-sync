#!/usr/bin/env python3
"""Verify the provisioned WSL environment using command exit codes."""

import os
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from common import die, ensure_proxy, run, version_matches

TARGET_USER = os.environ["TARGET_USER"]
OPENCODE_VERSION = os.environ["OPENCODE_CLI_VERSION"]
SKILLS_VERSION = os.environ["SKILLS_VERSION"]
UV_VERSION = os.environ["UV_VERSION"]
MATT_SKILLS = ("grilling", "to-tickets", "to-spec", "implement", "prototype")
USER_SKILLS = ("ponytail", "create-readme", "opencode", "github-download", "codex")


def systemd_check(unit: str, command: str) -> bool:
    return run(["systemctl", command, "--quiet", unit], check=False).returncode == 0


def check_shared_mount() -> bool:
    result = run(
        ["findmnt", "--noheadings", "--output", "PROPAGATION", "--target", "/"],
        capture=True, check=False,
    )
    return result.returncode == 0 and "shared" in (result.stdout or "").split()


def check_user_linger() -> bool:
    result = run(
        ["loginctl", "show-user", TARGET_USER, "-p", "Linger", "--value"],
        capture=True, check=False,
    )
    return (result.stdout or "").strip() == "yes"


def check_opencode_version() -> bool:
    binary = Path.home() / ".opencode" / "bin" / "opencode"
    if not binary.is_file():
        return False
    result = run([str(binary), "--version"], capture=True, check=False)
    return result.returncode == 0 and version_matches(result.stdout or "", OPENCODE_VERSION)


def check_opencode_agents() -> bool:
    agents = Path.home() / ".config" / "opencode" / "AGENTS.md"
    if not agents.is_file():
        return False
    return "## External Agent Delegation" in agents.read_text(encoding="utf-8")


def check_skills_version() -> bool:
    if not shutil.which("skills"):
        return False
    result = run(["skills", "--version"], capture=True, check=False)
    return result.returncode == 0 and version_matches(result.stdout or "", SKILLS_VERSION)


def check_skills_installed() -> bool:
    root = Path.home() / ".agents" / "skills"
    return all(
        (root / name / "SKILL.md").is_file()
        for name in MATT_SKILLS + USER_SKILLS
    )


def check_uv_version() -> bool:
    binary = Path.home() / ".local" / "bin" / "uv"
    if not binary.is_file():
        return False
    result = run([str(binary), "--version"], capture=True, check=False)
    parts = (result.stdout or "").split()
    return (result.returncode == 0 and len(parts) >= 2
            and parts[1] == UV_VERSION.lstrip("v"))


def check_npm_prefix() -> bool:
    expected = str(Path.home() / ".local")
    npmrc = Path.home() / ".npmrc"
    if npmrc.is_file():
        try:
            lines = npmrc.read_text(encoding="utf-8").splitlines()
        except OSError:
            lines = []
        if any(line.replace(" ", "") == f"prefix={expected}" for line in lines):
            return True
    result = run(["npm", "config", "get", "prefix"], capture=True, check=False)
    return result.returncode == 0 and (result.stdout or "").strip() == expected


def check_gh() -> bool:
    if not shutil.which("gh"):
        return False
    return run(["gh", "--version"], capture=True, check=False).returncode == 0


def check_podman_rootless_bind() -> bool:
    args = ["podman", "run", "--rm", "-v", "/etc/hostname:/data/hostname:ro",
            "alpine", "cat", "/data/hostname"]
    result = run([*args[:2], "--pull=never", *args[2:]], capture=True, check=False)
    if result.returncode != 0:
        ensure_proxy()
        result = run(args, capture=True, check=False)
    if result.returncode != 0:
        return False
    mounted = (result.stdout or "").strip().splitlines()
    host = Path("/etc/hostname").read_text(encoding="utf-8").strip()
    return bool(mounted) and mounted[-1] == host


CHECKS = [
    ("crond_enabled", lambda: systemd_check("crond", "is-enabled")),
    ("crond_active", lambda: systemd_check("crond", "is-active")),
    ("opencode_serve_enabled", lambda: systemd_check("opencode-serve", "is-enabled")),
    ("opencode_serve_active", lambda: systemd_check("opencode-serve", "is-active")),
    ("shared_mount", check_shared_mount),
    ("user_linger", check_user_linger),
    ("opencode_version", check_opencode_version),
    ("opencode_agents", check_opencode_agents),
    ("skills_cli_version", check_skills_version),
    ("skills_installed", check_skills_installed),
    ("uv_version", check_uv_version),
    ("npm_prefix", check_npm_prefix),
    ("gh", check_gh),
    ("podman_rootless_bind", check_podman_rootless_bind),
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
