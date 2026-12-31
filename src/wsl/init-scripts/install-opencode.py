#!/usr/bin/env python3
"""Install OpenCode CLI, bws + bwsw, and the opencode-serve systemd unit."""

import hashlib
import json
import os
import platform
import re
import secrets
import shutil
import sys
import tempfile
from pathlib import Path

from common import (
    check_root,
    chown_user,
    die,
    ensure_line,
    ensure_proxy,
    load_target_user,
    log,
    run,
    run_user,
    stage_dir,
    version_of,
    warn,
    write_if_changed,
)

PASSWORD_RE = re.compile(r"^[A-Za-z0-9._~+/=-]+$")
SERVER_ENV = Path("/etc/opencode/server.env")
UNIT_NAME = "opencode-serve.service"
UNIT_PATH = Path("/etc/systemd/system") / UNIT_NAME


def install_bws(version: str) -> None:
    binary = Path("/usr/local/bin/bws")
    if binary.is_file():
        current = run([str(binary), "--version"], capture=True, check=False)
        if current.returncode == 0 and version_of(current.stdout or "") == version:
            log(f"bws {version} already installed")
            return

    ensure_proxy()
    arch = {"x86_64": "x86_64", "aarch64": "aarch64"}.get(platform.machine())
    if not arch:
        die(f"Unsupported architecture for bws: {platform.machine()}")
    asset = f"bws-{arch}-unknown-linux-gnu-{version}.zip"
    base = f"https://github.com/bitwarden/sdk-sm/releases/download/bws-v{version}"

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        log(f"Installing bws {version}...")
        run(["curl", "-fsSL", "--retry", "3", "--retry-delay", "2",
             f"{base}/{asset}", "-o", str(tmp_path / asset)])
        run(["curl", "-fsSL", "--retry", "3", "--retry-delay", "2",
             f"{base}/bws-sha256-checksums-{version}.txt",
             "-o", str(tmp_path / "checksums.txt")])

        expected = ""
        for line in (tmp_path / "checksums.txt").read_text(encoding="utf-8").splitlines():
            parts = line.split()
            if len(parts) == 2 and parts[1] == asset:
                expected = parts[0]
                break
        actual = hashlib.sha256((tmp_path / asset).read_bytes()).hexdigest()
        if expected != actual:
            die(f"bws checksum mismatch (expected '{expected}', got '{actual}')")

        run(["unzip", "-q", str(tmp_path / asset), "-d", str(tmp_path / "unpacked")])
        run(["install", "-m", "755", str(tmp_path / "unpacked" / "bws"), str(binary)])
    log(f"Installed bws {version}")


def install_bwsw() -> None:
    src = stage_dir() / "bwsw" / "bwsw.py"
    target = Path("/usr/local/lib/bwsw/bwsw.py")
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, target)
    target.chmod(0o644)

    wrapper = "#!/bin/bash\nexec python3 /usr/local/lib/bwsw/bwsw.py \"$@\"\n"
    if write_if_changed("/usr/local/bin/bwsw", wrapper, 0o755):
        log("Installed bwsw wrapper at /usr/local/bin/bwsw")


def opencode_version(binary: Path, user) -> str:
    if not binary.is_file():
        return ""
    result = run_user(user, [str(binary), "--version"], capture=True, check=False)
    return version_of(result.stdout or "") if result.returncode == 0 else ""


def install_opencode(user, expected: str) -> None:
    binary = user.home / ".opencode" / "bin" / "opencode"
    current = opencode_version(binary, user)
    if current != expected.lstrip("v"):
        ensure_proxy()
        log(f"Installing OpenCode CLI {expected}...")
        run_user(user, [
            "bash", "-c",
            (
                "set -euo pipefail\n"
                "curl -fsSL https://opencode.ai/v2/install "
                '| bash -s -- --version "$1" --no-modify-path'
            ),
            "_", expected,
        ])
        current = opencode_version(binary, user)
    if current != expected.lstrip("v"):
        die(f"OpenCode CLI version mismatch (expected {expected}, got '{current}')")
    log(f"OpenCode CLI verified: {current}")


def ensure_path(user) -> None:
    bashrc = user.home / ".bashrc"
    bashrc.touch()
    line = 'export PATH="$HOME/.opencode/bin:$HOME/.local/bin:$PATH"'
    if ensure_line(bashrc, line):
        chown_user(bashrc, user)
        log(f"Added OpenCode PATH entry to {bashrc}")


def resolve_server_password(user) -> str:
    if SERVER_ENV.is_file() and SERVER_ENV.stat().st_size > 0:
        for line in SERVER_ENV.read_text(encoding="utf-8").splitlines():
            if line.startswith("OPENCODE_PASSWORD="):
                password = line.split("=", 1)[1]
                if PASSWORD_RE.match(password):
                    return password
                warn(f"Ignoring invalid OpenCode server password in {SERVER_ENV}")
                break

    password = ""
    if os.environ.get("BWS_ACCESS_TOKEN"):
        result = run_user(user, ["bwsw", "get", "WSL_OPENCODE_SECRET"],
                          capture=True, check=False)
        if result.returncode == 0:
            try:
                payload = json.loads(result.stdout or "{}")
                value = payload["matches"][0]["value"]
                if isinstance(value, str) and PASSWORD_RE.match(value):
                    password = value
            except (json.JSONDecodeError, KeyError, IndexError, TypeError):
                password = ""
        if password:
            log("Using OpenCode server password from Bitwarden secret WSL_OPENCODE_SECRET")
            return password
        warn("bwsw lookup for WSL_OPENCODE_SECRET failed; generating a random password")
    else:
        warn("BWS_ACCESS_TOKEN is not set; cannot query Bitwarden Secrets Manager")

    password = secrets.token_hex(32)
    warn(f"Read the generated OpenCode server password from {SERVER_ENV} (sudo cat {SERVER_ENV})")
    return password


def write_server_env(user) -> bool:
    desired = f"OPENCODE_PASSWORD={resolve_server_password(user)}\n"
    changed = False
    if not SERVER_ENV.is_file() or SERVER_ENV.read_text(encoding="utf-8") != desired:
        SERVER_ENV.parent.mkdir(parents=True, exist_ok=True)
        SERVER_ENV.parent.chmod(0o700)
        tmp = SERVER_ENV.with_name(SERVER_ENV.name + ".tmp")
        tmp.write_text(desired, encoding="utf-8", newline="\n")
        tmp.chmod(0o600)
        tmp.replace(SERVER_ENV)
        changed = True
        log(f"Updated OpenCode server password file: {SERVER_ENV}")
    SERVER_ENV.chmod(0o600)
    return changed


def configure_service(user, env_changed: bool) -> None:
    opencode_bin_dir = user.home / ".opencode" / "bin"
    desired = f"""[Unit]
Description=OpenCode server on 127.0.0.1:4096
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User={user.name}
Group={user.group}
EnvironmentFile={SERVER_ENV}
Environment=HOME={user.home}
Environment=PATH={opencode_bin_dir}:/usr/local/bin:/usr/bin:/bin
WorkingDirectory={user.home}
ExecStart={opencode_bin_dir}/opencode serve --hostname 127.0.0.1 --port 4096
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
"""
    unit_changed = write_if_changed(UNIT_PATH, desired, 0o644)
    if unit_changed:
        run(["systemctl", "daemon-reload"])
        log(f"{UNIT_NAME} unit written to {UNIT_PATH}")
    else:
        log(f"{UNIT_NAME} unit already up to date")

    if run(["systemctl", "is-enabled", "--quiet", UNIT_NAME], check=False).returncode != 0:
        run(["systemctl", "enable", UNIT_NAME])
        log(f"Enabled {UNIT_NAME}")
    active = run(["systemctl", "is-active", "--quiet", UNIT_NAME], check=False).returncode == 0
    if unit_changed or env_changed or not active:
        run(["systemctl", "restart", UNIT_NAME])
        log(f"Started {UNIT_NAME}")


def main() -> int:
    check_root()
    user = load_target_user()
    opencode_expected = os.environ["OPENCODE_CLI_VERSION"]
    bws_expected = os.environ["BWS_VERSION"]

    install_bws(bws_expected)
    install_bwsw()
    install_opencode(user, opencode_expected)
    ensure_path(user)
    env_changed = write_server_env(user)
    configure_service(user, env_changed)

    log("OpenCode server: http://127.0.0.1:4096")
    log("OpenCode Desktop: Settings -> Servers -> Add server (URL http://127.0.0.1:4096)")
    log("OpenCode server password: sudo cat /etc/opencode/server.env")
    log(f"OpenCode setup completed for {user.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
