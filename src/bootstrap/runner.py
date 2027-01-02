"""
Script runner utilities.
"""
import os
import subprocess
import logging
import shutil
import sys
from pathlib import Path
from typing import Callable, Optional


logger = logging.getLogger(__name__)

# Global verbose flag, set by run_bootstrap.py
_VERBOSE = False

OnLine = Callable[[str], None]


class ScriptRunnerError(Exception):
    """Raised when a script execution fails."""
    pass


class ScriptNotFoundError(ScriptRunnerError):
    """Raised when a script file is not found."""
    pass


def get_pwsh_path() -> str:
    """Get PowerShell executable path, preferring pwsh over powershell.exe."""
    return shutil.which("pwsh") or "powershell.exe"


def _run_streaming(cmd: list[str], on_line: OnLine, error_msg: str) -> str:
    """Run a command, forwarding each stdout line to on_line as it arrives.

    BOOTSTRAP_STREAM=1 lets child scripts emit BOOTSTRAP_STEP_* progress markers
    only when they are being observed by the bootstrap UI.
    """
    env = os.environ.copy()
    env["BOOTSTRAP_STREAM"] = "1"
    try:
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
        )
    except OSError as e:
        logger.error(f"{error_msg}: {e}")
        raise ScriptRunnerError(error_msg) from e

    lines: list[str] = []
    assert proc.stdout is not None
    for raw in proc.stdout:
        line = raw.rstrip("\r\n")
        lines.append(line)
        on_line(line)
    returncode = proc.wait()
    output = "\n".join(lines) + ("\n" if lines else "")
    if returncode != 0:
        logger.error(error_msg)
        if output:
            logger.error(f"   Output: {output}")
        raise ScriptRunnerError(error_msg)
    return output


def _run_process(cmd: list[str], capture_output: Optional[bool],
                 on_line: Optional[OnLine], error_msg: str) -> Optional[str]:
    """Run a command, streaming via on_line when given and raising on failure."""
    if on_line is not None:
        return _run_streaming(cmd, on_line, error_msg)
    if capture_output is None:
        capture_output = not _VERBOSE
    try:
        result = subprocess.run(
            cmd,
            check=True,
            capture_output=capture_output,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        return result.stdout if capture_output else None
    except subprocess.CalledProcessError as e:
        logger.error(error_msg)
        if e.stdout:
            logger.error(f"   Output: {e.stdout}")
        if e.stderr:
            logger.error(f"   Error: {e.stderr}")
        raise ScriptRunnerError(error_msg) from e


def _run_script_file(script_path: Path, label: str, cmd: list[str],
                     capture_output: Optional[bool],
                     on_line: Optional[OnLine]) -> Optional[str]:
    if not script_path.exists():
        error_msg = f"⚠ {label} script not found: {script_path}"
        logger.warning(error_msg)
        raise ScriptNotFoundError(error_msg)
    return _run_process(cmd, capture_output, on_line, f"✗ {label} script failed: {script_path.name}")


def run_powershell_script(script_path: Path, capture_output: Optional[bool] = None,
                          on_line: Optional[OnLine] = None) -> Optional[str]:
    """Run a PowerShell script with execution policy bypass."""
    cmd = [get_pwsh_path(), "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script_path)]
    return _run_script_file(script_path, "PowerShell", cmd, capture_output, on_line)


def run_batch_script(script_path: Path, capture_output: Optional[bool] = None,
                     on_line: Optional[OnLine] = None) -> Optional[str]:
    """Run a Windows batch (.bat/.cmd) script."""
    cmd = ["cmd.exe", "/c", str(script_path)]
    return _run_script_file(script_path, "Batch", cmd, capture_output, on_line)


def run_python_script(script_path: Path, capture_output: Optional[bool] = None,
                      on_line: Optional[OnLine] = None) -> Optional[str]:
    """Run a Python (.py) script with the current interpreter."""
    cmd = [sys.executable, "-u", str(script_path)]
    return _run_script_file(script_path, "Python", cmd, capture_output, on_line)


def run_command(command: list[str], capture_output: Optional[bool] = None,
                on_line: Optional[OnLine] = None) -> Optional[str]:
    """Run a shell command via cmd.exe (scoop shims are .cmd files)."""
    cmd = ["cmd.exe", "/c", *command]
    return _run_process(cmd, capture_output, on_line, f"✗ Command failed: {' '.join(command)}")


def run_script(script_path: Path, capture_output: Optional[bool] = None,
               on_line: Optional[OnLine] = None) -> Optional[str]:
    """Run a script based on its file extension."""
    suffix = script_path.suffix.lower()
    if suffix == ".ps1":
        return run_powershell_script(script_path, capture_output, on_line)
    if suffix in {".bat", ".cmd"}:
        return run_batch_script(script_path, capture_output, on_line)
    if suffix == ".py":
        return run_python_script(script_path, capture_output, on_line)
    raise ScriptRunnerError(f"Unsupported script type: {suffix}")

