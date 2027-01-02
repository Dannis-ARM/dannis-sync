#!/usr/bin/env python3
"""Expose the Windows OpenCode service on a fixed port with the Bitwarden password.

Runs under pythonw.exe at Windows logon. The Bitwarden secret is the source of
truth: it is fetched with bwsw, then written into OpenCode's service.json
together with hostname/port because the service does not support file
indirection for the password. When the local config already matches and the
service is healthy, the fetch is skipped unless --sync-secret is given.
"""
import argparse
import base64
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

SECRET_KEY = "WSL_OPENCODE_SECRET"
PASSWORD_RE = re.compile(r"^[A-Za-z0-9._~+/=-]+$")
HOSTNAME = "0.0.0.0"
PORT = 4097
HEALTH_URL = f"http://127.0.0.1:{PORT}/api/info"
LOG_PATH = (
    Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    / "opencode"
    / "windows_opencode_service.log"
)


def log(message: str) -> None:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(LOG_PATH, "a", encoding="utf-8") as f:
        f.write(f"{stamp} {message}\n")


def emit(message: str, error: bool = False) -> None:
    log(message)
    stream = sys.stderr if error else sys.stdout
    if stream is not None:
        print(message, file=stream)


def service_config_path() -> Path:
    home = Path(os.environ.get("USERPROFILE") or Path.home())
    return home / ".config" / "opencode" / "service.json"


def find_bwsw() -> str:
    found = shutil.which("bwsw")
    if found:
        return found
    fallback = Path.home() / ".bin" / "bwsw.bat"
    if fallback.is_file():
        return str(fallback)
    raise RuntimeError("bwsw not found; cannot read Bitwarden secret")


def fetch_password() -> str:
    bwsw = find_bwsw()
    command = [bwsw, "get", SECRET_KEY]
    if Path(bwsw).suffix.lower() in (".bat", ".cmd"):
        command = ["cmd.exe", "/c", *command]
    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        check=False,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()
        raise RuntimeError(f"bwsw get {SECRET_KEY} failed: {detail or result.returncode}")
    try:
        payload = json.loads(result.stdout)
        value = payload["matches"][0]["value"]
    except (json.JSONDecodeError, KeyError, IndexError, TypeError) as e:
        raise RuntimeError(f"bwsw returned an unexpected payload for {SECRET_KEY}") from e
    if not isinstance(value, str) or not PASSWORD_RE.match(value):
        raise RuntimeError(
            f"Bitwarden secret {SECRET_KEY} is missing or has an invalid password format"
        )
    return value


def load_config(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        raise RuntimeError(f"Cannot read OpenCode service config {path}: {e}") from e
    if not isinstance(data, dict):
        raise RuntimeError(f"OpenCode service config {path} is not a JSON object")
    return data


def desired_config(current: dict, password: str) -> dict:
    updated = dict(current)
    updated["hostname"] = HOSTNAME
    updated["port"] = PORT
    updated["password"] = password
    return updated


def write_config(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def is_healthy(password: str, timeout: float = 2.0) -> bool:
    token = base64.b64encode(f"opencode:{password}".encode("utf-8")).decode("ascii")
    request = urllib.request.Request(HEALTH_URL, headers={"Authorization": f"Basic {token}"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status == 200
    except (urllib.error.URLError, TimeoutError, OSError):
        return False


def find_opencode() -> str:
    found = shutil.which("opencode")
    if found:
        return found
    fallback = Path.home() / ".bun" / "bin" / "opencode.exe"
    if fallback.is_file():
        return str(fallback)
    raise RuntimeError("opencode CLI not found")


def run_opencode(opencode: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [opencode, *args],
        capture_output=True,
        text=True,
        check=False,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


def ensure_service(password: str, config_changed: bool, wait_seconds: int = 30) -> bool:
    if not config_changed and is_healthy(password):
        emit(f"OpenCode service already healthy on port {PORT}")
        return True

    opencode = find_opencode()
    status = run_opencode(opencode, "service", "status")
    running = status.returncode == 0 and bool(status.stdout.strip())
    action = "restart" if (config_changed or running) else "start"
    result = run_opencode(opencode, "service", action)
    if result.returncode != 0:
        fallback = "start" if action == "restart" else "restart"
        emit(
            f"opencode service {action} failed (exit {result.returncode}); "
            f"trying {fallback}: {(result.stderr or result.stdout).strip()}",
            error=True,
        )
        result = run_opencode(opencode, "service", fallback)
    if result.returncode != 0:
        emit(
            f"opencode service {action}/{fallback} failed (exit {result.returncode}): "
            f"{(result.stderr or result.stdout).strip()}",
            error=True,
        )
        return False

    for attempt in range(1, wait_seconds + 1):
        if is_healthy(password):
            emit(f"OpenCode service healthy on port {PORT} (attempt {attempt})")
            return True
        time.sleep(1)
    emit(f"OpenCode service did not become healthy on port {PORT}", error=True)
    return False


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Fetch the secret and report config changes without writing or restarting",
    )
    parser.add_argument(
        "--sync-secret",
        action="store_true",
        help="Always fetch the password from Bitwarden before checking config",
    )
    args = parser.parse_args(argv)

    path = service_config_path()
    try:
        current = load_config(path)
        stored = current.get("password")
        if (
            not args.dry_run
            and not args.sync_secret
            and isinstance(stored, str)
            and stored
            and desired_config(current, stored) == current
            and is_healthy(stored)
        ):
            password = stored
        else:
            password = fetch_password()
    except RuntimeError as e:
        emit(str(e), error=True)
        return 1

    updated = desired_config(current, password)
    changed = updated != current
    if args.dry_run:
        emit(
            f"Dry run: config={path} hostname={HOSTNAME} port={PORT} "
            f"password_changed={current.get('password') != password} changed={changed}"
        )
        return 0

    was_healthy = is_healthy(password)
    if changed:
        try:
            write_config(path, updated)
        except OSError as e:
            emit(f"Failed to write OpenCode service config {path}: {e}", error=True)
            return 1
        emit(f"Updated OpenCode service config: {path}")

    if not ensure_service(password, changed):
        return 1
    emit(f"OpenCode service ready at http://{HOSTNAME}:{PORT}")
    if changed or not was_healthy:
        emit("BOOTSTRAP_STATUS=configured")
    else:
        emit("BOOTSTRAP_STATUS=already-configured")
    return 0


if __name__ == "__main__":
    sys.exit(main())
