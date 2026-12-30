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

# Global verbose flag, set by bootstrap.py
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


def run_powershell_script(script_path: Path, capture_output: Optional[bool] = None,
                          on_line: Optional[OnLine] = None) -> Optional[str]:
    """Run a PowerShell script with execution policy bypass.

    Args:
        script_path: Path to the .ps1 script file
        capture_output: Whether to capture output (None = auto based on log level)
        on_line: Optional line callback; when set, output is streamed live

    Returns:
        Captured output if capture_output is True or on_line is set, else None

    Raises:
        ScriptNotFoundError: If the script file does not exist
        ScriptRunnerError: If the script execution fails
    """
    if not script_path.exists():
        error_msg = f"⚠ PowerShell script not found: {script_path}"
        logger.warning(error_msg)
        raise ScriptNotFoundError(error_msg)

    cmd = [get_pwsh_path(), "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script_path)]
    if on_line is not None:
        return _run_streaming(cmd, on_line, f"✗ PowerShell script failed: {script_path.name}")

    # Auto-detect: if not verbose, capture output
    if capture_output is None:
        capture_output = not _VERBOSE

    try:
        result = subprocess.run(
            cmd,
            check=True,
            capture_output=capture_output,
            text=True,
            encoding="utf-8",
            errors="replace"
        )
        return result.stdout if capture_output else None
    except subprocess.CalledProcessError as e:
        error_msg = f"✗ PowerShell script failed: {script_path.name}"
        logger.error(error_msg)
        if e.stdout:
            logger.error(f"   Output: {e.stdout}")
        if e.stderr:
            logger.error(f"   Error: {e.stderr}")
        raise ScriptRunnerError(error_msg) from e


def run_batch_script(script_path: Path, capture_output: Optional[bool] = None,
                     on_line: Optional[OnLine] = None) -> Optional[str]:
    """Run a Windows batch (.bat/.cmd) script.

    Args:
        script_path: Path to the .bat/.cmd script file
        capture_output: Whether to capture output (None = auto based on log level)
        on_line: Optional line callback; when set, output is streamed live

    Returns:
        Captured output if capture_output is True or on_line is set, else None

    Raises:
        ScriptNotFoundError: If the script file does not exist
        ScriptRunnerError: If the script execution fails
    """
    if not script_path.exists():
        error_msg = f"⚠ Batch script not found: {script_path}"
        logger.warning(error_msg)
        raise ScriptNotFoundError(error_msg)

    cmd = ["cmd.exe", "/c", str(script_path)]
    if on_line is not None:
        return _run_streaming(cmd, on_line, f"✗ Batch script failed: {script_path.name}")

    # Auto-detect: if not verbose, capture output
    if capture_output is None:
        capture_output = not _VERBOSE

    try:
        result = subprocess.run(
            cmd,
            check=True,
            capture_output=capture_output,
            text=True,
            encoding="utf-8",
            errors="replace"
        )
        return result.stdout if capture_output else None
    except subprocess.CalledProcessError as e:
        error_msg = f"✗ Batch script failed: {script_path.name}"
        logger.error(error_msg)
        raise ScriptRunnerError(error_msg) from e


def run_python_script(script_path: Path, capture_output: Optional[bool] = None,
                      on_line: Optional[OnLine] = None) -> Optional[str]:
    """Run a Python (.py) script with the current interpreter."""
    if not script_path.exists():
        error_msg = f"? Python script not found: {script_path}"
        logger.warning(error_msg)
        raise ScriptNotFoundError(error_msg)

    cmd = [sys.executable, "-u", str(script_path)]
    if on_line is not None:
        return _run_streaming(cmd, on_line, f"? Python script failed: {script_path.name}")

    if capture_output is None:
        capture_output = not _VERBOSE

    try:
        result = subprocess.run(
            cmd,
            check=True,
            capture_output=capture_output,
            text=True,
            encoding="utf-8",
            errors="replace"
        )
        return result.stdout if capture_output else None
    except subprocess.CalledProcessError as e:
        error_msg = f"? Python script failed: {script_path.name}"
        logger.error(error_msg)
        if e.stdout:
            logger.error(f"   Output: {e.stdout}")
        if e.stderr:
            logger.error(f"   Error: {e.stderr}")
        raise ScriptRunnerError(error_msg) from e


def run_command(command: list[str], capture_output: Optional[bool] = None,
                on_line: Optional[OnLine] = None) -> Optional[str]:
    """Run a shell command via cmd.exe (scoop shims are .cmd files).

    Args:
        command: Command and args as a list of strings
        capture_output: Whether to capture output (None = auto based on log level)
        on_line: Optional line callback; when set, output is streamed live

    Returns:
        Captured output if capture_output is True or on_line is set, else None

    Raises:
        ScriptRunnerError: If the command execution fails
    """
    cmd = ["cmd.exe", "/c", *command]
    if on_line is not None:
        return _run_streaming(cmd, on_line, f"✗ Command failed: {' '.join(command)}")

    if capture_output is None:
        capture_output = not _VERBOSE

    try:
        result = subprocess.run(
            cmd,
            check=True,
            capture_output=capture_output,
            text=True,
            encoding="utf-8",
            errors="replace"
        )
        return result.stdout if capture_output else None
    except subprocess.CalledProcessError as e:
        error_msg = f"✗ Command failed: {' '.join(command)}"
        logger.error(error_msg)
        if e.stdout:
            logger.error(f"   Output: {e.stdout}")
        if e.stderr:
            logger.error(f"   Error: {e.stderr}")
        raise ScriptRunnerError(error_msg) from e


def run_script(script_path: Path, capture_output: Optional[bool] = None,
               on_line: Optional[OnLine] = None) -> Optional[str]:
    """Run a script based on its file extension.

    Args:
        script_path: Path to the script file
        capture_output: Whether to capture output (None = auto based on log level)
        on_line: Optional line callback; when set, output is streamed live

    Returns:
        Captured output if capture_output is True or on_line is set, else None

    Raises:
        ScriptNotFoundError: If the script file does not exist
        ScriptRunnerError: If the script execution fails or the file type is unsupported
    """
    suffix = script_path.suffix.lower()

    if suffix == ".ps1":
        return run_powershell_script(script_path, capture_output, on_line)
    elif suffix in {".bat", ".cmd"}:
        return run_batch_script(script_path, capture_output, on_line)
    elif suffix == ".py":
        return run_python_script(script_path, capture_output, on_line)
    else:
        raise ScriptRunnerError(f"Unsupported script type: {suffix}")

