"""Initialize a Rocky Linux 9 WSL distro idempotently (no /mnt usage)."""

import argparse
import io
import json
import os
import shlex
import subprocess
import sys
import tarfile
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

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
    )
    if check and result.returncode != 0:
        if capture:
            sys.stderr.write((result.stdout or b"").decode("utf-8", "replace"))
            sys.stderr.write((result.stderr or b"").decode("utf-8", "replace"))
        sys.exit(result.returncode)
    return result


def decode_wsl_output(data: bytes) -> str:
    """Decode wsl.exe output that may be UTF-16LE with NUL/BOM characters."""
    if not data:
        return ""
    text = None
    if b"\x00" in data:
        try:
            text = data.decode("utf-16-le")
        except UnicodeDecodeError:
            text = None
    if text is None:
        for encoding in ("utf-8", "gbk"):
            try:
                text = data.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
    if text is None:
        text = data.decode("utf-8", "replace")
    return text.replace("\x00", "").replace("\ufeff", "")


def list_distros() -> list[str]:
    result = run(["wsl", "--list", "--quiet"], capture=True)
    text = decode_wsl_output(result.stdout or b"")
    return [line.strip() for line in text.splitlines() if line.strip()]


def distro_exists(name: str) -> bool:
    return name in list_distros()


def wsl_bash(distro: str, user: str, script: str, *, input_bytes: bytes | None = None,
             capture: bool = False, env_vars: dict[str, str] | None = None,
             check: bool = True) -> subprocess.CompletedProcess:
    """Run a bash snippet inside WSL. Env vars are passed inline (no WSLENV)."""
    assignments = ""
    if env_vars:
        assignments = " ".join(f"{k}={shlex.quote(v)}" for k, v in env_vars.items()) + " "
    cmd = ["wsl", "-d", distro, "-u", user, "--", "bash", "-c", f"{assignments}{script}"]
    return run(cmd, input_bytes=input_bytes, capture=capture, check=check)


def read_repo_file(relative: str) -> bytes:
    path = Path(__file__).resolve().parent.parent.parent / relative
    if not path.is_file():
        sys.exit(f"Error: required repo file not found: {path}")
    return path.read_bytes()


def load_versions() -> dict:
    versions_path = Path(__file__).resolve().parent.parent.parent / "src" / "versions.json"
    try:
        return json.loads(versions_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        sys.exit(f"Error: cannot read {versions_path}: {exc}")


def build_asset_tar() -> bytes:
    """Build a tar stream of all files that must enter WSL (no /mnt)."""
    script_dir = Path(__file__).resolve().parent
    init_dir = script_dir / "init-scripts"
    assets: dict[str, tuple[Path, bytes | None]] = {}

    for script in sorted(init_dir.glob("*.sh")):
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

    assets["xtool/Containerfile"] = (None, read_repo_file("ios-setup/Containerfile"))
    assets["xtool/xtool"] = (None, read_repo_file("ios-setup/xtool"))

    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as tar:
        for arcname, (path, data) in assets.items():
            payload = data if data is not None else path.read_bytes()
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
        f"&& tar -xf - -C {stage_dir} && chmod +x {stage_dir}/init-scripts/*.sh",
        input_bytes=tar_bytes,
    )
    print(f"event=assets_staged dir={stage_dir} files_bytes={len(tar_bytes)}")
    return stage_dir


def verify_rocky9(distro: str) -> str:
    result = wsl_bash(distro, "root", "cat /etc/os-release", capture=True)
    text = (result.stdout or b"").decode("utf-8", "replace")
    fields = {}
    for line in text.splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            fields[key.strip()] = value.strip().strip('"')
    if fields.get("ID") != "rocky" or not fields.get("VERSION_ID", "").startswith("9"):
        sys.exit(
            f"Error: '{distro}' is not Rocky Linux 9 "
            f"(ID={fields.get('ID')} VERSION_ID={fields.get('VERSION_ID')})"
        )
    return fields["VERSION_ID"]


def verify_wsl2(distro: str) -> None:
    result = run(["wsl", "--list", "--verbose"], capture=True)
    text = decode_wsl_output(result.stdout or b"")
    for line in text.splitlines():
        tokens = line.split()
        if tokens and tokens[0] == "*":
            tokens = tokens[1:]
        if len(tokens) >= 3 and tokens[0] == distro:
            if tokens[2] != "2":
                sys.exit(f"Error: '{distro}' is not WSL 2 (version={tokens[2]})")
            return
    sys.exit(f"Error: '{distro}' not found in wsl --list --verbose")


def opencode_server_env_ready(distro: str) -> bool:
    """Return True when /etc/opencode/server.env already holds a valid password."""
    result = wsl_bash(
        distro, "root",
        "test -s /etc/opencode/server.env && "
        "grep -Eq '^OPENCODE_(SERVER_)?PASSWORD=[A-Za-z0-9._~+/=-]+$' /etc/opencode/server.env",
        check=False,
    )
    return result.returncode == 0


def resolve_opencode_server_secret() -> str:
    """Look up WSL_OPENCODE_SECRET via Windows bwsw, returning '' on any failure."""
    command = ["bwsw", "get", "WSL_OPENCODE_SECRET"]
    if os.name == "nt":
        command = ["cmd", "/c", *command]
    try:
        result = subprocess.run(command, capture_output=True, text=True, check=True)
        value = json.loads(result.stdout)["matches"][0]["value"]
    except (OSError, subprocess.CalledProcessError, json.JSONDecodeError, KeyError, IndexError):
        return ""
    if not isinstance(value, str) or value.strip() == "null":
        return ""
    return value.strip()


def _version_of(output: str) -> str:
    """Extract the version token from `<tool> --version` output."""
    return output.split()[-1].lstrip("v") if output else ""


def wait_for_systemd(distro: str) -> None:
    deadline = time.time() + WAIT_SYSTEMD_TIMEOUT
    last_state = "unknown"
    while time.time() < deadline:
        result = wsl_bash(
            distro, "root", "systemctl is-system-running 2>/dev/null || true",
            capture=True, check=False,
        )
        last_state = (result.stdout or b"").decode("utf-8", "replace").strip()
        if last_state in ("running", "degraded"):
            break
        time.sleep(2)
    if last_state not in ("running", "degraded"):
        sys.exit(f"Error: systemd did not become ready (state={last_state})")
    if last_state == "degraded":
        failed = wsl_bash(distro, "root", "systemctl --failed --no-legend", capture=True)
        print("event=systemd_degraded failed_units:")
        print((failed.stdout or b"").decode("utf-8", "replace").strip())
    print(f"event=systemd_state state={last_state}")


def verify_all(distro: str, user: str, opencode_version: str, skills_version: str,
               xtool_version: str) -> None:
    default_user = run(["wsl", "-d", distro, "--", "whoami"], capture=True)
    actual_user = (default_user.stdout or b"").decode("utf-8", "replace").strip()
    if actual_user != user:
        sys.exit(f"Error: default user verification failed (expected {user!r}, got {actual_user!r})")
    print(f"event=verified check=default_user value={actual_user}")

    checks = [
        ("crond_enabled", "systemctl is-enabled crond", "enabled"),
        ("crond_active", "systemctl is-active crond", "active"),
        ("opencode_serve_enabled", "systemctl is-enabled opencode-serve", "enabled"),
        ("opencode_serve_active", "systemctl is-active opencode-serve", "active"),
        ("shared_mount", "findmnt -no PROPAGATION /", "shared"),
        ("user_linger", f"loginctl show-user {user} -p Linger --value", "yes"),
    ]
    for name, command, expected in checks:
        result = wsl_bash(distro, user, command, capture=True)
        actual = (result.stdout or b"").decode("utf-8", "replace").strip()
        if actual != expected:
            sys.exit(f"Error: verification '{name}' failed (expected {expected!r}, got {actual!r})")
        print(f"event=verified check={name} value={actual}")

    result = wsl_bash(
        distro, user,
        "test -x ~/.bun/bin/opencode && ~/.bun/bin/opencode --version",
        capture=True,
    )
    actual = (result.stdout or b"").decode("utf-8", "replace").strip()
    if _version_of(actual) != opencode_version.lstrip("v"):
        sys.exit(
            f"Error: opencode version mismatch (expected {opencode_version}, got {actual!r})"
        )
    print(f"event=verified check=opencode_version value={actual}")

    result = wsl_bash(
        distro, user,
        "test -x ~/.bun/bin/skills && ~/.bun/bin/bun ~/.bun/bin/skills --version",
        capture=True,
    )
    actual = (result.stdout or b"").decode("utf-8", "replace").strip()
    if _version_of(actual) != skills_version.lstrip("v"):
        sys.exit(f"Error: skills version mismatch (expected {skills_version}, got {actual!r})")
    print(f"event=verified check=skills_cli value={actual}")

    result = wsl_bash(
        distro, user,
        'cd "$HOME" && ~/.local/bin/xtool --version',
        capture=True,
    )
    actual = (result.stdout or b"").decode("utf-8", "replace").strip()
    if _version_of(actual) != xtool_version.lstrip("v"):
        sys.exit(
            f"Error: xtool version mismatch (expected {xtool_version}, got {actual!r})"
        )
    print(f"event=verified check=xtool_version value={actual}")

    # Rootless podman bind mount smoke test (image is cached after first run; pull uses proxy)
    test_cmd = (
        ". /usr/local/bin/clash-proxy.sh && clashon >/dev/null && "
        "podman run --rm -v /etc/hostname:/data/hostname:ro alpine cat /data/hostname"
    )
    result = wsl_bash(distro, user, test_cmd, capture=True)
    container_hostname = (result.stdout or b"").decode("utf-8", "replace").strip().splitlines()[-1] \
        if (result.stdout or b"").strip() else ""
    host_hostname = wsl_bash(distro, user, "cat /etc/hostname", capture=True)
    expected_hostname = (host_hostname.stdout or b"").decode("utf-8", "replace").strip()
    if not container_hostname or container_hostname != expected_hostname:
        sys.exit(
            f"Error: rootless podman bind mount test failed "
            f"(got {container_hostname!r}, expected {expected_hostname!r})"
        )
    print(f"event=verified check=podman_rootless_bind value={container_hostname}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Initialize WSL Rocky Linux 9 distro.")
    parser.add_argument("-d", "--distro", default="Rocky-9", help="Distro name (default: Rocky-9)")
    parser.add_argument("-u", "--user", default="admin_dannis",
                        help="Default user (default: admin_dannis)")
    args = parser.parse_args()

    if not distro_exists(args.distro):
        sys.exit(f"Error: distro '{args.distro}' not found.")
    verify_wsl2(args.distro)
    rocky_version = verify_rocky9(args.distro)
    print(f"event=init_start distro={args.distro} rocky={rocky_version} user={args.user}")

    versions = load_versions()
    opencode_version = versions.get("opencode-cli")
    skills_version = versions.get("skills")
    xtool_version = versions.get("xtool")
    if not opencode_version or not skills_version or not xtool_version:
        sys.exit("Error: 'opencode-cli', 'skills' or 'xtool' missing in src/versions.json")

    stage_dir = None
    try:
        with step("Stage WSL assets"):
            stage_dir = stage_assets(args.distro)
        stage_env = {"STAGE_DIR": stage_dir}

        # 1. Default user (wheel + sudoers)
        with step("Create default user"):
            wsl_bash(args.distro, "root",
                     f"{stage_dir}/init-scripts/create-user.sh {shlex.quote(args.user)}")

        # 2. /etc/wsl.conf (systemd, interop, default user) + podman shared mount unit
        with step("Configure wsl.conf"):
            result = wsl_bash(
                args.distro, "root", f"{stage_dir}/init-scripts/configure-wslconf.sh",
                capture=True, env_vars={"TARGET_USER": args.user},
            )
            output = (result.stdout or b"").decode("utf-8", "replace")
            print(output, end="")
            changed = "WSL_CONF_CHANGED=true" in output
            if changed:
                print("event=wsl_terminate reason=wsl_conf_changed")
                run(["wsl", "-t", args.distro])
            wait_for_systemd(args.distro)

        # 3. clashon/clashoff (mirrored only)
        with step("Configure clash proxy"):
            wsl_bash(args.distro, "root", f"{stage_dir}/init-scripts/setup-clash.sh",
                     env_vars={"TARGET_USER": args.user})

        # 4. Packages + system services (crond, podman shared mount, user linger)
        with step("Install packages"):
            wsl_bash(args.distro, "root", f"{stage_dir}/init-scripts/install-with-proxy.sh",
                     env_vars={"TARGET_USER": args.user})

        # 5. Dotfiles (repo is source of truth)
        with step("Deploy dotfiles"):
            wsl_bash(args.distro, "root", f"{stage_dir}/init-scripts/setup-dotfiles.sh",
                     env_vars={"TARGET_USER": args.user, **stage_env})

        # 6. OpenCode (bun + CLI + config + skills)
        with step("Install OpenCode"):
            secret = "" if opencode_server_env_ready(args.distro) else resolve_opencode_server_secret()
            wsl_bash(args.distro, "root", f"{stage_dir}/init-scripts/install-opencode.sh",
                     env_vars={
                         "TARGET_USER": args.user,
                         **stage_env,
                         "OPENCODE_CLI_VERSION": opencode_version,
                         "SKILLS_VERSION": skills_version,
                         "OPENCODE_PASSWORD_SECRET": secret,
                     })

        # 7. xtool (AppImage + Podman image + launcher, all via clashon)
        with step("Install xtool"):
            wsl_bash(args.distro, "root", f"{stage_dir}/init-scripts/install-xtool.sh",
                     env_vars={
                         "TARGET_USER": args.user,
                         **stage_env,
                         "XTOOL_VERSION": xtool_version,
                     })

        # 8. Verify
        with step("Verify WSL setup"):
            verify_all(args.distro, args.user, opencode_version, skills_version,
                       xtool_version)
    finally:
        if stage_dir:
            wsl_bash(args.distro, "root", f"rm -rf {shlex.quote(stage_dir)}", check=False)

    print(f"event=init_complete distro={args.distro} user={args.user}")


if __name__ == "__main__":
    main()
