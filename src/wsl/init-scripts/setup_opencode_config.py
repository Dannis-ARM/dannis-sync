#!/usr/bin/env python3
"""Deploy OpenCode config and install the pinned skills CLI via npm."""

import os
import shutil
import sys

from common import (
    check_root,
    chown_user,
    die,
    ensure_proxy,
    load_target_user,
    log,
    run,
    stage_dir,
    version_of,
)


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
    return 0


if __name__ == "__main__":
    sys.exit(main())
