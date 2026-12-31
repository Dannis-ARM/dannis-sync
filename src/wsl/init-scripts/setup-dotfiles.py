#!/usr/bin/env python3
"""Apply repo-managed dotfiles for the target user (repo is source of truth)."""

import shutil
import sys

from common import (
    check_root,
    chown_user,
    ensure_line,
    load_target_user,
    log,
    run_user,
    stage_dir,
    warn,
)

GIT_INCLUDE_PATH = "~/.config/git-configs/.gitconfig"


def deploy_git_config(user) -> None:
    src = stage_dir() / "dotfiles" / ".gitconfig"
    config_dir = user.home / ".config" / "git-configs"
    dst = config_dir / ".gitconfig"
    changed = False

    config_dir.mkdir(parents=True, exist_ok=True)
    chown_user(config_dir, user)
    if not dst.is_file() or dst.read_bytes() != src.read_bytes():
        shutil.copyfile(src, dst)
        dst.chmod(0o644)
        chown_user(dst, user)
        changed = True
        log(f"Deployed shared Git config to {dst}")

    current = run_user(
        user, ["git", "config", "--global", "--get-all", "include.path"],
        capture=True, check=False,
    )
    if (current.stdout or "").strip() != GIT_INCLUDE_PATH:
        run_user(
            user,
            ["git", "config", "--global", "--replace-all", "include.path", GIT_INCLUDE_PATH],
        )
        changed = True
        log(f"Registered Git include.path: {GIT_INCLUDE_PATH}")

    if changed:
        log(f"Git config deployed for {user.name}")
    else:
        log(f"Git config already up to date for {user.name}")


def configure_xdg_runtime_dir(user) -> None:
    bashrc = user.home / ".bashrc"
    line = '[ -d "/run/user/$(id -u)" ] && export XDG_RUNTIME_DIR="/run/user/$(id -u)"'
    if ensure_line(bashrc, line):
        chown_user(bashrc, user)
        log(f"Configured XDG_RUNTIME_DIR in {bashrc}")
    else:
        log(f"XDG_RUNTIME_DIR already configured in {bashrc}")


def main() -> int:
    check_root()
    user = load_target_user()
    dotfiles_dir = stage_dir() / "dotfiles"

    for script in (".bashrc-init.sh", ".vimrc-init.sh", ".tmux-init.sh"):
        log(f"Applying {script} for {user.name}...")
        run_user(user, ["bash", str(dotfiles_dir / script)], cwd=user.home)

    configure_xdg_runtime_dir(user)
    deploy_git_config(user)

    code = run_user(user, ["bash", "-c", "command -v code >/dev/null 2>&1"], check=False)
    if code.returncode != 0:
        warn(
            "code not found in WSL; git difftool (vscode) will not work until "
            "VS Code Remote-WSL is connected"
        )

    log(f"Dotfiles applied for {user.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
