#!/usr/bin/env python3
"""Deploy OpenCode config, install the skills CLI and deploy skills."""

import json
import os
import shutil
import sys
from pathlib import Path

from common import (
    check_root,
    chown_user,
    die,
    ensure_proxy,
    load_target_user,
    log,
    run,
    run_user,
    stage_dir,
    version_of,
    write_if_changed,
)

SKILLS_SOURCE = "mattpocock/skills"
TARGET_SKILLS = ("grilling", "to-tickets", "to-spec", "implement", "prototype")


def deploy_config(user) -> None:
    cfg_dir = user.home / ".config" / "opencode"
    cfg_target = cfg_dir / "opencode.jsonc"
    cfg_source = stage_dir() / "opencode" / "opencode.jsonc"

    if (cfg_target.is_file() and not cfg_target.is_symlink()
            and cfg_target.read_bytes() == cfg_source.read_bytes()):
        log("OpenCode config already up to date")
        return

    cfg_dir.mkdir(parents=True, exist_ok=True)
    chown_user(cfg_dir, user)
    if cfg_target.is_symlink():
        cfg_target.unlink()
    shutil.copyfile(cfg_source, cfg_target)
    cfg_target.chmod(0o644)
    chown_user(cfg_target, user)
    log("OpenCode config updated")


def deploy_agents(user) -> None:
    src_dir = stage_dir() / "opencode"
    content = (
        (src_dir / "AGENTS.md").read_text(encoding="utf-8")
        + "\n\n"
        + (src_dir / "external-agent-delegation-opencode.md").read_text(encoding="utf-8")
    )
    target = user.home / ".config" / "opencode" / "AGENTS.md"
    if write_if_changed(target, content):
        chown_user(target, user)
        log("OpenCode AGENTS.md updated")
    else:
        log("OpenCode AGENTS.md already up to date")


def _skills_inventory(user):
    result = run_user(
        user, ["skills", "list", "-g", "-a", "opencode", "--json"],
        capture=True, check=False,
    )
    if result.returncode != 0:
        die(f"skills list failed with exit code {result.returncode}")
    try:
        parsed = json.loads(result.stdout or "[]")
    except json.JSONDecodeError:
        parsed = []
    items = parsed if isinstance(parsed, list) else [parsed] if isinstance(parsed, dict) else []
    return [
        item for item in items
        if item.get("source") == SKILLS_SOURCE
        and item.get("name") in TARGET_SKILLS
        and item.get("path")
    ]


def skills_installed(user) -> bool:
    items = _skills_inventory(user)
    if {item.get("name") for item in items} != set(TARGET_SKILLS):
        return False
    return all(
        item.get("status") == "tracked"
        and "OpenCode" in item.get("agents", [])
        and (Path(item["path"]) / "SKILL.md").is_file()
        for item in items
    )


def install_skills(user) -> None:
    if skills_installed(user):
        log("Matt Pocock skills already installed")
        return
    ensure_proxy()
    log("Installing Matt Pocock skills for OpenCode...")
    run_user(user, [
        "skills", "add", SKILLS_SOURCE,
        "--skill", *TARGET_SKILLS,
        "-a", "opencode", "-g", "-y",
    ])
    if not skills_installed(user):
        die("Matt Pocock skills installation verification failed")
    log("Matt Pocock skills installed")


def deploy_user_skills(user) -> None:
    src_root = stage_dir() / "skills" / "user-defined"
    target_root = user.home / ".agents" / "skills"
    changed = False
    for skill in sorted(p for p in src_root.iterdir() if p.is_dir()):
        if not (skill / "SKILL.md").is_file():
            die(f"Missing SKILL.md for user-defined skill: {skill.name}")
        for file in sorted(p for p in skill.rglob("*") if p.is_file()):
            relative = file.relative_to(skill)
            target = target_root / skill.name / relative
            if target.is_file() and target.read_bytes() == file.read_bytes():
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(file, target)
            target.chmod(0o644)
            log(f"Installed user-defined skill {skill.name}/{relative.as_posix()}")
            changed = True
    if changed and target_root.is_dir():
        run(["chown", "-R", f"{user.uid}:{user.uid}", str(target_root)])
    else:
        log("User-defined skills already up to date")


def skills_version() -> str:
    if not shutil.which("skills"):
        return ""
    result = run(["skills", "--version"], capture=True, check=False)
    return version_of(result.stdout or "") if result.returncode == 0 else ""


def main() -> int:
    check_root()
    user = load_target_user()
    expected = os.environ["SKILLS_VERSION"]

    deploy_config(user)
    deploy_agents(user)

    current = skills_version()
    if current == expected.lstrip("v"):
        log(f"skills CLI {expected} already installed")
    else:
        ensure_proxy()
        log(f"Installing skills CLI {expected}...")
        run(["npm", "install", "-g", f"skills@{expected}"])
        current = skills_version()
        if current != expected.lstrip("v"):
            die(f"skills CLI version mismatch (expected {expected}, got '{current}')")
    log(f"skills CLI verified: {current}")

    install_skills(user)
    deploy_user_skills(user)
    return 0


if __name__ == "__main__":
    sys.exit(main())
