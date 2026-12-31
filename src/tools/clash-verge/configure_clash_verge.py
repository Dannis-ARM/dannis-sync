#!/usr/bin/env python3
"""Configure Clash Verge: mixed port 7890 and auto-launch on logon."""
import os
import re
import subprocess
import sys
import time
from pathlib import Path

PORT = 7890
TASK_NAMES = ("Clash Verge", "Clash Verge (Admin)")
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "Clash Verge Auto Launch"

VERGE_PORT = f"verge_mixed_port: {PORT}"
MIXED_PORT = f"mixed-port: {PORT}"
AUTO_LAUNCH = "enable_auto_launch: true"


def _read(path: Path) -> str:
    return path.read_bytes().decode("utf-8") if path.exists() else ""


def _matches(path: Path, pattern: str) -> bool:
    return re.search(pattern, _read(path), re.MULTILINE) is not None


def set_yaml_value(path: Path, pattern: str, line: str) -> bool:
    """Replace the line matching pattern, or append line; return True if changed."""
    content = _read(path)
    if re.search(rf"^{re.escape(line)}[ \t]*\r?$", content, re.MULTILINE):
        return False
    if re.search(pattern, content, re.MULTILINE):
        new_content = re.sub(pattern, line, content, flags=re.MULTILINE)
    elif content:
        new_content = content.rstrip() + "\n" + line + "\n"
    else:
        new_content = line + "\n"
    if new_content == content:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(new_content.encode("utf-8"))
    return True


def listening_pids(port: int) -> list[int]:
    """Return PIDs listening on TCP port (Windows netstat)."""
    result = subprocess.run(
        ["netstat", "-ano"], capture_output=True, text=True, check=False
    )
    pids = []
    for line in result.stdout.splitlines():
        parts = line.split()
        if len(parts) < 5 or parts[0] != "TCP" or parts[3] != "LISTENING":
            continue
        if parts[1].rsplit(":", 1)[-1] != str(port):
            continue
        if parts[4].isdigit() and int(parts[4]) != os.getpid():
            pids.append(int(parts[4]))
    return pids


def stop_listeners(port: int) -> bool:
    """Stop processes listening on port; return True if anything was stopped."""
    stopped = False
    for pid in listening_pids(port):
        print(f"Stopping process listening on port {port} (PID {pid})...")
        subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True, check=False)
        stopped = True
    if stopped:
        time.sleep(0.5)
    return stopped


def task_exists(name: str) -> bool:
    result = subprocess.run(
        ["schtasks", "/Query", "/TN", name],
        capture_output=True,
        check=False,
    )
    return result.returncode == 0


def ensure_run_autostart(exe_path: Path) -> bool:
    """Create the HKCU Run entry Clash Verge uses when no scheduled task exists."""
    import winreg

    expected = f'"{exe_path}"'
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
        try:
            current, _ = winreg.QueryValueEx(key, RUN_NAME)
        except FileNotFoundError:
            current = None
        if current == expected:
            return False
        winreg.SetValueEx(key, RUN_NAME, 0, winreg.REG_SZ, expected)
        return True


def main() -> int:
    appdata = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    config_dir = appdata / "io.github.clash-verge-rev.clash-verge-rev"
    verge_yaml = config_dir / "verge.yaml"
    config_yaml = config_dir / "config.yaml"
    runtime_yaml = config_dir / "clash-verge.yaml"

    port_pattern = rf"^verge_mixed_port:[ \t]*{PORT}[ \t]*\r?$"
    mixed_pattern = rf"^mixed-port:[ \t]*{PORT}[ \t]*\r?$"
    auto_pattern = r"^enable_auto_launch:\s*true\s*$"

    needs_update = not (
        _matches(verge_yaml, port_pattern)
        and _matches(config_yaml, mixed_pattern)
        and _matches(runtime_yaml, mixed_pattern)
        and _matches(verge_yaml, auto_pattern)
    )
    if needs_update:
        stop_listeners(PORT)

    changed = False
    for path, pattern, line in (
        (verge_yaml, r"^verge_mixed_port:.*$", VERGE_PORT),
        (verge_yaml, r"^enable_auto_launch:.*$", AUTO_LAUNCH),
        (config_yaml, r"^mixed-port:.*$", MIXED_PORT),
        (runtime_yaml, r"^mixed-port:.*$", MIXED_PORT),
    ):
        if set_yaml_value(path, pattern, line):
            changed = True

    exe_path = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Clash Verge" / "clash-verge.exe"
    if not any(task_exists(name) for name in TASK_NAMES) and exe_path.is_file():
        if ensure_run_autostart(exe_path):
            changed = True

    if changed:
        print("Clash Verge configured: mixed port 7890, auto-launch enabled")
        print("BOOTSTRAP_STATUS=configured")
    else:
        print("Clash Verge already configured: mixed port 7890, auto-launch enabled")
        print("BOOTSTRAP_STATUS=already-configured")
    return 0


if __name__ == "__main__":
    sys.exit(main())
