"""Tests for the Windows Task Scheduler wrapper."""

import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parent.parent
SPEC = importlib.util.spec_from_file_location(
    "wintask",
    ROOT / "src" / "utils" / "wintask" / "wintask.py",
)
wintask = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(wintask)


def capture_add(monkeypatch, **kwargs):
    calls = []

    def fake_run(command):
        calls.append(command)
        return 0, "", ""

    monkeypatch.setattr(wintask.TaskManager, "_run_powershell", staticmethod(fake_run))
    params = {
        "task_name": "Test-Task",
        "exe_path": sys.executable,
        "trigger_type": "logon",
        "user": r"PC\user",
        "description": "Test description",
    }
    params.update(kwargs)
    ok = wintask.TaskManager.add_task(**params)
    return ok, calls


def test_logon_task_uses_safe_defaults(monkeypatch):
    ok, calls = capture_add(monkeypatch, args_str="-NoLogo -Command \"& 'tool.exe'\"")

    assert ok is True
    command = calls[0]
    assert "New-ScheduledTaskTrigger -AtLogOn -User 'PC\\user'" in command
    assert "-AllowStartIfOnBatteries" in command
    assert "-DontStopIfGoingOnBatteries" in command
    assert "-ExecutionTimeLimit (New-TimeSpan -Minutes 0)" in command
    assert "-RestartCount 3" in command
    assert "-RestartInterval (New-TimeSpan -Minutes 1)" in command
    assert "-MultipleInstances IgnoreNew" in command
    assert "New-ScheduledTaskPrincipal -UserId 'PC\\user' -LogonType Interactive -RunLevel Limited" in command
    assert "-Argument '-NoLogo -Command \"& ''tool.exe''\"'" in command
    assert "-Description 'Test description'" in command
    assert "-Force" in command


def test_battery_restrictions_are_opt_in(monkeypatch):
    ok, calls = capture_add(monkeypatch, battery_restrictions=True)

    assert ok is True
    command = calls[0]
    assert "-AllowStartIfOnBatteries" not in command
    assert "-DontStopIfGoingOnBatteries" not in command


def test_daily_trigger_requires_time(monkeypatch):
    calls = []
    monkeypatch.setattr(
        wintask.TaskManager,
        "_run_powershell",
        staticmethod(lambda command: calls.append(command) or (0, "", "")),
    )

    ok = wintask.TaskManager.add_task(
        "Test-Task",
        sys.executable,
        trigger_type="daily",
    )

    assert ok is False
    assert calls == []


def test_run_powershell_uses_pwsh(monkeypatch):
    captured = {}

    def fake_run(command, **kwargs):
        captured["command"] = command
        return SimpleNamespace(returncode=0, stdout="ok", stderr="")

    monkeypatch.setattr(wintask.shutil, "which", lambda name: r"C:\tools\pwsh.exe" if name == "pwsh" else None)
    monkeypatch.setattr(wintask.subprocess, "run", fake_run)

    code, stdout, stderr = wintask.TaskManager._run_powershell("Get-Date")

    assert (code, stdout, stderr) == (0, "ok", "")
    assert captured["command"][:5] == [
        r"C:\tools\pwsh.exe",
        "-NoLogo",
        "-NoProfile",
        "-NonInteractive",
        "-Command",
    ]
    assert captured["command"][5] == "Get-Date"


def test_run_powershell_reports_missing_pwsh(monkeypatch):
    monkeypatch.setattr(wintask.shutil, "which", lambda name: None)

    code, stdout, stderr = wintask.TaskManager._run_powershell("Get-Date")

    assert code == 1
    assert "pwsh not found" in stderr


@pytest.mark.parametrize("trigger", ["daily", "weekly", "logon"])
def test_parser_accepts_supported_triggers(trigger):
    args = wintask.build_parser().parse_args(
        ["add", "Test", "--exe", sys.executable, "--trigger", trigger]
    )
    assert args.trigger == trigger


def _logon_params():
    return {
        "exe_path": sys.executable,
        "args_str": "-NoLogo -Command exit",
        "trigger_type": "logon",
        "user": r"PC\user",
        "description": "Test description",
    }


def test_ensure_task_skips_when_existing_matches(monkeypatch):
    params = _logon_params()
    _, spec = wintask.TaskManager._build_task_definition("Test-Task", **params)
    existing = dict(spec)
    existing["PrincipalUserId"] = "USER"  # account name matches case-insensitively
    existing["Description"] = "test DESCRIPTION"
    calls = []
    monkeypatch.setattr(wintask.TaskManager, "get_task", staticmethod(lambda name: existing))
    monkeypatch.setattr(
        wintask.TaskManager,
        "_run_powershell",
        staticmethod(lambda command: calls.append(command) or (0, "", "")),
    )

    status = wintask.TaskManager.ensure_task("Test-Task", **params)

    assert status == "already-configured"
    assert calls == []


def test_ensure_task_registers_when_fields_drift(monkeypatch):
    params = _logon_params()
    _, spec = wintask.TaskManager._build_task_definition("Test-Task", **params)
    existing = dict(spec)
    existing["Arguments"] = "something else"
    calls = []
    monkeypatch.setattr(wintask.TaskManager, "get_task", staticmethod(lambda name: existing))
    monkeypatch.setattr(
        wintask.TaskManager,
        "_run_powershell",
        staticmethod(lambda command: calls.append(command) or (0, "", "")),
    )

    status = wintask.TaskManager.ensure_task("Test-Task", **params)

    assert status == "configured"
    assert len(calls) == 1


def test_ensure_task_registers_when_missing(monkeypatch):
    calls = []
    monkeypatch.setattr(wintask.TaskManager, "get_task", staticmethod(lambda name: None))
    monkeypatch.setattr(
        wintask.TaskManager,
        "_run_powershell",
        staticmethod(lambda command: calls.append(command) or (0, "", "")),
    )

    status = wintask.TaskManager.ensure_task("Test-Task", **_logon_params())

    assert status == "configured"
    assert len(calls) == 1


def test_ensure_task_returns_none_on_registration_failure(monkeypatch):
    monkeypatch.setattr(wintask.TaskManager, "get_task", staticmethod(lambda name: None))
    monkeypatch.setattr(
        wintask.TaskManager,
        "_run_powershell",
        staticmethod(lambda command: (1, "", "denied")),
    )

    status = wintask.TaskManager.ensure_task("Test-Task", **_logon_params())

    assert status is None
