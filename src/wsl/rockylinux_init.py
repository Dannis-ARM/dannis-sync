"""Initialize a Rocky Linux 9 WSL distro idempotently (no /mnt usage)."""

import argparse
import io
import os
import shlex
import subprocess
import sys
import tarfile
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

from wsl_common import (
    DEFAULT_DISTRO,
    DEFAULT_USER,
    distro_exists,
    load_versions,
    read_repo_file,
    verify_rocky9,
    verify_wsl2,
)

STAGE_PREFIX = "/tmp/wsl-setup-stage"
WAIT_SYSTEMD_TIMEOUT = 60
BOOTSTRAP_STREAM = os.environ.get("BOOTSTRAP_STREAM") == "1"


def _emit_step(kind: str, label: str) -> None:
    """Emit a bootstrap sub-step marker; ignored unless run by the bootstrap UI."""
    if BOOTSTRAP_STREAM:
        print(f"BOOTSTRAP_STEP_{kind} {label}", flush=True)


@contextmanager
def step(label: str):
    """Report a sub-step start/completion (or failure) to the bootstrap UI."""
    _emit_step("START", label)
    try:
        yield
    except BaseException:
        _emit_step("FAILED", label)
        raise
    else:
        _emit_step("DONE", label)


def run(cmd: list[str], *, input_bytes: bytes | None = None, capture: bool = False,
        check: bool = True, env: dict | None = None) -> subprocess.CompletedProcess:
    """Run a Windows-side command, optionally piping stdin bytes to WSL."""
    result = subprocess.run(
        cmd,
        input=input_bytes,
        capture_output=capture,
        env=env,
        check=False,
    )
    if check and result.returncode != 0:
        if capture:
            sys.stderr.write((result.stdout or b"").decode("utf-8", "replace"))
            sys.stderr.write((result.stderr or b"").decode("utf-8", "replace"))
        sys.exit(result.returncode)
    return result


def wsl_bash(distro: str, user: str, script: str, *, input_bytes: bytes | None = None,
             capture: bool = False, env_vars: dict[str, str] | None = None,
             check: bool = True) -> subprocess.CompletedProcess:
    """Run a bash snippet inside WSL. Env vars are passed inline (no WSLENV)."""
    assignments = ""
    if env_vars:
        assignments = " ".join(f"{k}={shlex.quote(v)}" for k, v in env_vars.items()) + " "
    cmd = ["wsl", "-d", distro, "-u", user, "--", "bash", "-c", f"{assignments}{script}"]
    return run(cmd, input_bytes=input_bytes, capture=capture, check=check)


def run_wsl_script(distro: str, stage_dir: str, script: str, *, target_user: str,
                   run_as: str = "root", env_vars: dict[str, str] | None = None,
                   capture: bool = False) -> subprocess.CompletedProcess:
    """Run a staged in-distro Python script with shared env defaults."""
    env = {
        "TARGET_USER": target_user,
        "PYTHONPATH": f"{stage_dir}/init-scripts",
        "STAGE_DIR": stage_dir,
    }
    if env_vars:
        env.update(env_vars)
    return wsl_bash(
        distro, run_as, f"python3 {shlex.quote(stage_dir)}/{script}",
        env_vars=env, capture=capture,
    )


def build_asset_tar() -> bytes:
    """Build a tar stream of all files that must enter WSL (no /mnt)."""
    script_dir = Path(__file__).resolve().parent
    init_dir = script_dir / "init-scripts"
    assets: dict[str, tuple[Path | None, bytes | None]] = {}

    for script in sorted(init_dir.glob("*.py")):
        assets[f"init-scripts/{script.name}"] = (script, None)

    dotfiles = {
        "dotfiles/.bashrc-init.sh": "configs/unix-configs/.bashrc-init.sh",
        "dotfiles/.vimrc-init.sh": "configs/unix-configs/.vimrc-init.sh",
        "dotfiles/.tmux-init.sh": "configs/unix-configs/.tmux-init.sh",
        "dotfiles/.gitconfig": "configs/git-configs/.gitconfig",
    }
    for arcname, relative in dotfiles.items():
        assets[arcname] = (None, read_repo_file(relative))

    assets["opencode/opencode.jsonc"] = (
        None, read_repo_file("src/agents/opencode/configs/opencode.jsonc")
    )
    assets["opencode/AGENTS.md"] = (
        None, read_repo_file("src/agents/AGENTS.md")
    )
    assets["opencode/external-agent-delegation-opencode.md"] = (
        None, read_repo_file("src/agents/skills/external-agent-delegation-opencode.md")
    )

    user_skills_dir = script_dir.parent / "agents" / "skills" / "user-defined"
    for skill in sorted(p for p in user_skills_dir.iterdir() if p.is_dir()):
        for file in sorted(p for p in skill.rglob("*") if p.is_file()):
            relative = file.relative_to(user_skills_dir).as_posix()
            assets[f"skills/user-defined/{relative}"] = (file, None)

    ios_dir = script_dir / "ios-setup"
    for script in sorted(ios_dir.glob("*.py")):
        assets[f"ios-setup/{script.name}"] = (script, None)
    assets["ios-setup/Containerfile"] = (None, read_repo_file("src/wsl/ios-setup/Containerfile"))
    assets["ios-setup/xtool"] = (None, read_repo_file("src/wsl/ios-setup/xtool"))
    assets["bwsw/bwsw.py"] = (None, read_repo_file("src/utils/bwsw/bwsw.py"))

    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as tar:
        for arcname, (path, data) in assets.items():
            if data is None:
                assert path is not None
                payload = path.read_bytes()
            else:
                payload = data
            payload = payload.replace(b"\r\n", b"\n")
            info = tarfile.TarInfo(name=arcname)
            info.size = len(payload)
            info.mode = 0o644
            tar.addfile(info, io.BytesIO(payload))
    return buffer.getvalue()


def stage_assets(distro: str) -> str:
    """Create a per-run root-owned staging dir and unpack assets into it."""
    tar_bytes = build_asset_tar()
    stage_dir = f"{STAGE_PREFIX}-{uuid.uuid4().hex[:12]}"
    wsl_bash(
        distro,
        "root",
        f"mkdir -p {stage_dir} && chmod 755 {stage_dir} "
        f"&& tar -xf - -C {stage_dir} "
        f"&& chmod 755 {stage_dir}/init-scripts/*.py {stage_dir}/ios-setup/*.py",
        input_bytes=tar_bytes,
    )
    print(f"event=assets_staged dir={stage_dir} files_bytes={len(tar_bytes)}")
    return stage_dir


def wait_for_systemd(distro: str) -> None:
    deadline = time.time() + WAIT_SYSTEMD_TIMEOUT
    state = None
    while time.time() < deadline:
        running = wsl_bash(
            distro, "root", "systemctl is-system-running --quiet", check=False
        )
        if running.returncode == 0:
            state = "running"
            break
        booted = wsl_bash(
            distro, "root", "systemctl is-active --quiet multi-user.target", check=False
        )
        if booted.returncode == 0:
            state = "degraded"
            break
        time.sleep(2)
    if state is None:
        sys.exit("Error: systemd did not become ready before timeout")
    if state == "degraded":
        failed = wsl_bash(distro, "root", "systemctl --failed --no-legend", capture=True)
        print("event=systemd_degraded failed_units:")
        print((failed.stdout or b"").decode("utf-8", "replace").strip())
    print(f"event=systemd_state state={state}")


def verify_all(distro: str, user: str, stage_dir: str, opencode_version: str,
               skills_version: str, uv_version: str, swift_version: str,
               xtool_version: str) -> None:
    default_user = run(
        ["wsl", "-d", distro, "--", "bash", "-c",
         f'test "$(whoami)" = {shlex.quote(user)}'],
        check=False,
    )
    if default_user.returncode != 0:
        sys.exit(f"Error: default user verification failed (expected {user!r})")
    print(f"event=verified check=default_user value={user}")

    run_wsl_script(
        distro, stage_dir, "init-scripts/verify.py", target_user=user, run_as=user,
        env_vars={
            "OPENCODE_CLI_VERSION": opencode_version.lstrip("v"),
            "SKILLS_VERSION": skills_version.lstrip("v"),
            "UV_VERSION": uv_version.lstrip("v"),
        },
    )
    run_wsl_script(
        distro, stage_dir, "ios-setup/verify.py", target_user=user, run_as=user,
        env_vars={
            "SWIFT_VERSION": swift_version.lstrip("v"),
            "XTOOL_VERSION": xtool_version.lstrip("v"),
        },
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Initialize WSL Rocky Linux 9 distro.")
    parser.add_argument("-d", "--distro", default=DEFAULT_DISTRO,
                        help=f"Distro name (default: {DEFAULT_DISTRO})")
    parser.add_argument("-u", "--user", default=DEFAULT_USER,
                        help=f"Default user (default: {DEFAULT_USER})")
    args = parser.parse_args()

    try:
        if not distro_exists(args.distro):
            sys.exit(f"Error: distro '{args.distro}' not found.")
        verify_wsl2(args.distro)
        rocky_version = verify_rocky9(args.distro)
    except RuntimeError as exc:
        sys.exit(f"Error: {exc}")
    print(f"event=init_start distro={args.distro} rocky={rocky_version} user={args.user}")

    versions = load_versions()
    opencode_version = versions.get("opencode-cli")
    skills_version = versions.get("skills")
    swift_version = versions.get("swift")
    xtool_version = versions.get("xtool")
    bws_version = versions.get("bws")
    uv_version = versions.get("uv")
    if (not opencode_version or not skills_version or not swift_version
            or not xtool_version or not bws_version or not uv_version):
        sys.exit("Error: 'opencode-cli', 'skills', 'swift', 'xtool', 'bws' or 'uv' missing in src/versions.json")

    stage_dir = None
    try:
        with step("Stage WSL assets"):
            stage_dir = stage_assets(args.distro)

        # 1. Default user (wheel + sudoers)
        with step("Create default user"):
            wsl_bash(args.distro, "root",
                     f"python3 {stage_dir}/init-scripts/create_user.py {shlex.quote(args.user)}")

        # 2. /etc/wsl.conf (systemd, interop, default user) + podman shared mount unit
        with step("Configure wsl.conf"):
            result = run_wsl_script(
                args.distro, stage_dir, "init-scripts/configure_wslconf.py",
                target_user=args.user, capture=True,
            )
            output = (result.stdout or b"").decode("utf-8", "replace")
            print(output, end="")
            changed = "WSL_CONF_CHANGED=true" in output.splitlines()
            if changed:
                print("event=wsl_terminate reason=wsl_conf_changed")
                run(["wsl", "-t", args.distro])
            wait_for_systemd(args.distro)

        # 3. clashon/clashoff (mirrored only)
        with step("Configure clash proxy"):
            run_wsl_script(args.distro, stage_dir, "init-scripts/setup_clash.py",
                           target_user=args.user)

        # 4. Packages + system services (crond, podman shared mount, user linger)
        with step("Install packages"):
            run_wsl_script(args.distro, stage_dir, "init-scripts/install_with_proxy.py",
                           target_user=args.user)

        # 4b. uv (pinned official installer, user-local)
        with step("Install uv"):
            run_wsl_script(
                args.distro, stage_dir, "init-scripts/install_uv.py",
                target_user=args.user,
                env_vars={"UV_VERSION": uv_version},
            )

        # 5. Dotfiles (repo is source of truth)
        with step("Deploy dotfiles"):
            run_wsl_script(args.distro, stage_dir, "init-scripts/setup_dotfiles.py",
                           target_user=args.user)

        # 6. OpenCode (CLI, bws/bwsw, password, systemd service)
        with step("Install OpenCode"):
            run_wsl_script(
                args.distro, stage_dir, "init-scripts/install_opencode.py",
                target_user=args.user,
                env_vars={
                    "OPENCODE_CLI_VERSION": opencode_version,
                    "BWS_VERSION": bws_version,
                    "BWS_ACCESS_TOKEN": os.environ.get("BWS_ACCESS_TOKEN", ""),
                },
            )

        # 6b. OpenCode config + skills CLI
        with step("Configure OpenCode and skills"):
            run_wsl_script(
                args.distro, stage_dir, "init-scripts/setup_opencode_config.py",
                target_user=args.user,
                env_vars={"SKILLS_VERSION": skills_version},
            )

        # 7. Swift 6.4 toolchain (swiftly + UBI9 build, all via clashon)
        with step("Install Swift"):
            run_wsl_script(
                args.distro, stage_dir, "ios-setup/install_swift.py",
                target_user=args.user,
                env_vars={"SWIFT_VERSION": swift_version},
            )

        # 8. xtool (AppImage + Podman image + launcher, all via clashon)
        with step("Install xtool"):
            run_wsl_script(
                args.distro, stage_dir, "ios-setup/install_xtool.py",
                target_user=args.user,
                env_vars={"XTOOL_VERSION": xtool_version},
            )

        # 9. Verify
        with step("Verify WSL setup"):
            verify_all(args.distro, args.user, stage_dir, opencode_version,
                       skills_version, uv_version, swift_version, xtool_version)
    finally:
        if stage_dir:
            wsl_bash(args.distro, "root", f"rm -rf {shlex.quote(stage_dir)}", check=False)

    print(f"event=init_complete distro={args.distro} user={args.user}")


if __name__ == "__main__":
    main()
