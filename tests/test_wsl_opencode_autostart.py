"""Tests for the WSL OpenCode Startup-folder autostart."""

import importlib.util
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent


def _load(name, relative):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


setup = _load("setup_wsl_opencode_autostart", "src/wsl/setup-wsl-opencode-autostart.py")
boot = _load("wsl_opencode_boot", "src/agents/opencode/wsl-opencode-boot.py")


def test_startup_batch_is_written_once_and_notifies_once(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.delenv("BOOTSTRAP_STREAM", raising=False)
    monkeypatch.setattr(setup, "remove_legacy_task", lambda: False)
    notifications = []
    monkeypatch.setattr(setup, "show_notification", lambda: notifications.append(1))

    assert setup.main(["--distro-name", "Rocky-9"]) == 0
    batch = (
        tmp_path / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
        / "WSL OpenCode.bat"
    )
    content = batch.read_text(encoding="utf-8")
    assert "wsl-opencode-boot.py" in content
    assert "--distro-name \"Rocky-9\"" in content
    assert "OpenCode (WSL) server: http://127.0.0.1:4096" in capsys.readouterr().out
    assert notifications == [1]

    assert setup.main(["--distro-name", "Rocky-9"]) == 0
    assert "BOOTSTRAP_STATUS=already-configured" in capsys.readouterr().out
    assert notifications == [1]


def test_bootstrap_stream_uses_notice_marker(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setenv("BOOTSTRAP_STREAM", "1")
    monkeypatch.setattr(setup, "remove_legacy_task", lambda: False)
    monkeypatch.setattr(setup, "show_notification", lambda: None)

    assert setup.main(["--distro-name", "Rocky-9"]) == 0
    out = capsys.readouterr().out
    assert "BOOTSTRAP_NOTICE OpenCode (WSL) server: http://127.0.0.1:4096" in out


def test_boot_script_retries_then_succeeds(tmp_path, monkeypatch):
    monkeypatch.setattr(boot, "LOG_PATH", tmp_path / "boot.log")
    results = iter([
        SimpleNamespace(returncode=1, stdout="", stderr="WSL not ready"),
        SimpleNamespace(returncode=0, stdout="", stderr=""),
    ])
    monkeypatch.setattr(boot.subprocess, "run", lambda *args, **kwargs: next(results))
    sleeps = []
    monkeypatch.setattr(boot.time, "sleep", sleeps.append)

    assert boot.boot_wsl("Rocky-9", attempts=3, delay=0.1) == 0
    assert sleeps == [0.1]
    log = (tmp_path / "boot.log").read_text(encoding="utf-8")
    assert "attempt 1 failed" in log
    assert "booted (attempt 2)" in log


def test_boot_script_gives_up_after_attempts(tmp_path, monkeypatch):
    monkeypatch.setattr(boot, "LOG_PATH", tmp_path / "boot.log")
    monkeypatch.setattr(
        boot.subprocess, "run",
        lambda *args, **kwargs: SimpleNamespace(returncode=1, stdout="", stderr="no distro"),
    )
    monkeypatch.setattr(boot.time, "sleep", lambda seconds: None)

    assert boot.boot_wsl("Rocky-9", attempts=2, delay=0) == 1
    assert "giving up after 2 attempts" in (tmp_path / "boot.log").read_text(encoding="utf-8")
