"""Shared helpers for WSL init scripts (run inside the distro)."""

import os
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import NoReturn, Optional, Union

CLASH_PROXY_SCRIPT = "/usr/local/bin/clash-proxy.sh"
CLASH_PROXY_URL = "http://127.0.0.1:7890"
PROXY_TEST_URLS = (
    "https://dl.rockylinux.org/pub/rocky/",
    "https://registry.npmjs.org/",
)

_state = {"proxy_ready": False}


@dataclass
class User:
    name: str
    home: Path
    group: str
    uid: int


def log(message: str) -> None:
    print(f"[{datetime.now():%Y-%m-%dT%H:%M:%S}] INFO: {message}")


def warn(message: str) -> None:
    print(f"[{datetime.now():%Y-%m-%dT%H:%M:%S}] WARN: {message}", file=sys.stderr)


def die(message: str) -> NoReturn:
    print(f"[{datetime.now():%Y-%m-%dT%H:%M:%S}] ERROR: {message}", file=sys.stderr)
    sys.exit(1)


def check_root() -> None:
    if run(["id", "-u"], capture=True).stdout.strip() != "0":
        die("This script must be run as root/sudo.")


def target_user_name() -> str:
    return os.environ.get("TARGET_USER", "admin_dannis")


def stage_dir() -> Path:
    return Path(os.environ.get("STAGE_DIR", "/tmp/wsl-setup-stage"))


def load_target_user(name: Optional[str] = None) -> User:
    username = name or target_user_name()
    result = run(["getent", "passwd", username], capture=True, check=False)
    fields = (result.stdout or "").strip().split(":")
    if result.returncode != 0 or len(fields) < 7:
        die(f"User not found: {username}")
    home = Path(fields[5])
    if not home.is_dir():
        die(f"Home directory not found for user {username}")
    group = run(["id", "-gn", username], capture=True).stdout.strip()
    uid = int(run(["id", "-u", username], capture=True).stdout.strip())
    return User(username, home, group, uid)


def run(cmd: list[str], *, capture: bool = False, check: bool = True,
        cwd: Optional[Union[Path, str]] = None) -> subprocess.CompletedProcess:
    result = subprocess.run(
        cmd,
        capture_output=capture,
        text=capture,
        check=False,
        cwd=str(cwd) if cwd else None,
    )
    if check and result.returncode != 0:
        if capture:
            sys.stderr.write(result.stdout or "")
            sys.stderr.write(result.stderr or "")
        die(f"Command failed with exit code {result.returncode}: {' '.join(cmd)}")
    return result


def run_user(user: User, cmd: list[str], *, capture: bool = False,
             check: bool = True,
             cwd: Optional[Union[Path, str]] = None) -> subprocess.CompletedProcess:
    env_args = [
        f"HOME={user.home}",
        f"XDG_RUNTIME_DIR=/run/user/{user.uid}",
        f"DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/{user.uid}/bus",
        f"HTTP_PROXY={os.environ.get('HTTP_PROXY', '')}",
        f"HTTPS_PROXY={os.environ.get('HTTPS_PROXY', '')}",
        f"http_proxy={os.environ.get('http_proxy', '')}",
        f"https_proxy={os.environ.get('https_proxy', '')}",
        f"NO_PROXY={os.environ.get('NO_PROXY', '')}",
        f"no_proxy={os.environ.get('no_proxy', '')}",
        f"BWS_ACCESS_TOKEN={os.environ.get('BWS_ACCESS_TOKEN', '')}",
        f"PATH={user.home}/.opencode/bin:{user.home}/.local/bin:/usr/local/bin:/usr/bin:/bin",
    ]
    return run(
        ["runuser", "-u", user.name, "--", "env", *env_args, *cmd],
        capture=capture, check=check, cwd=cwd,
    )


def ensure_proxy() -> None:
    """Verify the mirrored Clash proxy reaches required sources and export proxy env."""
    if _state["proxy_ready"]:
        return
    for url in PROXY_TEST_URLS:
        result = run(
            ["curl", "-fsS", "--connect-timeout", "5", "--max-time", "20",
             "-x", CLASH_PROXY_URL, "-o", "/dev/null", url],
            check=False,
        )
        if result.returncode != 0:
            die(
                f"Cannot reach {url} through {CLASH_PROXY_URL}. "
                "Check that Clash is running on Windows port 7890 and WSL uses mirrored networking."
            )
    os.environ.update({
        "HTTP_PROXY": CLASH_PROXY_URL,
        "HTTPS_PROXY": CLASH_PROXY_URL,
        "http_proxy": CLASH_PROXY_URL,
        "https_proxy": CLASH_PROXY_URL,
        "NO_PROXY": "localhost,127.0.0.1,::1",
        "no_proxy": "localhost,127.0.0.1,::1",
    })
    _state["proxy_ready"] = True


def write_text(path: Union[Path, str], content: str) -> None:
    """Write UTF-8 text with LF newlines (Python 3.9 compatible)."""
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(content)


def write_if_changed(path: Union[Path, str], content: str, mode: int = 0o644) -> bool:
    """Write text only when it differs; return True when the file changed."""
    target = Path(path)
    if target.is_file() and target.read_text(encoding="utf-8") == content:
        return False
    target.parent.mkdir(parents=True, exist_ok=True)
    write_text(target, content)
    target.chmod(mode)
    return True


def ensure_line(path: Union[Path, str], line: str) -> bool:
    """Append a line unless already present; return True when appended."""
    target = Path(path)
    existing = target.read_text(encoding="utf-8") if target.is_file() else ""
    if line in existing.splitlines():
        return False
    prefix = existing if not existing or existing.endswith("\n") else existing + "\n"
    write_text(target, f"{prefix}{line}\n")
    return True


def version_of(output: str) -> str:
    parts = output.split()
    return parts[-1].lstrip("v") if parts else ""


def version_matches(actual: str, expected: str) -> bool:
    return version_of(actual) == expected.lstrip("v")


def chown_user(path: Union[Path, str], user: User) -> None:
    run(["chown", f"{user.uid}:{user.uid}", str(path)])
