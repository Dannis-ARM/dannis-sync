"""Tests for the Windows OpenCode fixed-port service launcher and autostart."""

import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]


def _load(name, relative):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


service = _load("windows_opencode_service", "src/agents/opencode/windows_opencode_service.py")
setup = _load(
    "setup_windows_opencode_service", "src/agents/opencode/setup_windows_opencode_service.py"
)


def _fake_result(returncode=0, stdout="", stderr=""):
    return SimpleNamespace(returncode=returncode, stdout=stdout, stderr=stderr)


def test_fetch_password_reads_secret(monkeypatch):
    monkeypatch.setattr(service, "find_bwsw", lambda: "bwsw.bat")
    monkeypatch.setattr(
        service.subprocess, "run",
        lambda *args, **kwargs: _fake_result(stdout=json.dumps(
            {"matches": [{"key": "WSL_OPENCODE_SECRET", "value": "abc-123_XYZ"}]}
        )),
    )
    assert service.fetch_password() == "abc-123_XYZ"


def test_fetch_password_rejects_missing_or_invalid_secret(monkeypatch):
    monkeypatch.setattr(service, "find_bwsw", lambda: "bwsw")
    for stdout in (
        json.dumps({"matches": []}),
        json.dumps({"matches": [{"value": "bad password!"}]}),
        "not json",
    ):
        monkeypatch.setattr(
            service.subprocess, "run",
            lambda *args, stdout=stdout, **kwargs: _fake_result(stdout=stdout),
        )
        try:
            service.fetch_password()
        except RuntimeError:
            pass
        else:
            raise AssertionError(f"expected failure for {stdout!r}")


def test_desired_config_preserves_other_keys():
    current = {"remote": {"route": "abc"}, "env": {"HTTP_PROXY": "http://127.0.0.1:7890"}}
    updated = service.desired_config(current, "secret")
    assert updated == {
        "remote": {"route": "abc"},
        "env": {"HTTP_PROXY": "http://127.0.0.1:7890"},
        "hostname": "0.0.0.0",
        "port": 4097,
        "password": "secret",
    }


def test_dry_run_does_not_write_or_restart(tmp_path, monkeypatch, capsys):
    path = tmp_path / "service.json"
    path.write_text(json.dumps({"password": "old"}), encoding="utf-8")
    monkeypatch.setattr(service, "service_config_path", lambda: path)
    monkeypatch.setattr(service, "fetch_password", lambda: "new")
    monkeypatch.setattr(
        service, "ensure_service",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError()),
    )

    assert service.main(["--dry-run"]) == 0
    assert json.loads(path.read_text(encoding="utf-8")) == {"password": "old"}
    out = capsys.readouterr().out
    assert "password_changed=True" in out
    assert "changed=True" in out


def test_apply_writes_config_and_restarts(tmp_path, monkeypatch, capsys):
    path = tmp_path / "service.json"
    path.write_text(json.dumps({"password": "old", "env": {"X": "1"}}), encoding="utf-8")
    monkeypatch.setattr(service, "service_config_path", lambda: path)
    monkeypatch.setattr(service, "fetch_password", lambda: "new")
    monkeypatch.setattr(service, "is_healthy", lambda password: False)
    calls = []
    monkeypatch.setattr(
        service, "ensure_service",
        lambda password, changed: calls.append((password, changed)) or True,
    )

    assert service.main([]) == 0
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["hostname"] == "0.0.0.0"
    assert data["port"] == 4097
    assert data["password"] == "new"
    assert data["env"] == {"X": "1"}
    assert calls == [("new", True)]
    assert "BOOTSTRAP_STATUS=configured" in capsys.readouterr().out


def test_apply_unchanged_and_healthy_is_noop(tmp_path, monkeypatch, capsys):
    path = tmp_path / "service.json"
    path.write_text(json.dumps({
        "hostname": "0.0.0.0", "port": 4097, "password": "new",
    }), encoding="utf-8")
    before = path.read_bytes()
    monkeypatch.setattr(service, "service_config_path", lambda: path)
    monkeypatch.setattr(service, "fetch_password", lambda: "new")
    monkeypatch.setattr(service, "is_healthy", lambda password: True)
    calls = []
    monkeypatch.setattr(
        service, "ensure_service",
        lambda password, changed: calls.append((password, changed)) or True,
    )

    assert service.main([]) == 0
    assert path.read_bytes() == before
    assert calls == [("new", False)]
    assert "BOOTSTRAP_STATUS=already-configured" in capsys.readouterr().out


def test_healthy_config_skips_secret_fetch(tmp_path, monkeypatch, capsys):
    path = tmp_path / "service.json"
    path.write_text(json.dumps({
        "hostname": "0.0.0.0", "port": 4097, "password": "stored-secret",
    }), encoding="utf-8")
    monkeypatch.setattr(service, "service_config_path", lambda: path)
    monkeypatch.setattr(
        service, "fetch_password",
        lambda: (_ for _ in ()).throw(AssertionError("secret fetch should be skipped")),
    )
    monkeypatch.setattr(service, "is_healthy", lambda password: True)
    calls = []
    monkeypatch.setattr(
        service, "ensure_service",
        lambda password, changed: calls.append((password, changed)) or True,
    )

    assert service.main([]) == 0
    assert calls == [("stored-secret", False)]
    assert "BOOTSTRAP_STATUS=already-configured" in capsys.readouterr().out


def test_sync_secret_flag_fetches_even_when_healthy(tmp_path, monkeypatch, capsys):
    path = tmp_path / "service.json"
    path.write_text(json.dumps({
        "hostname": "0.0.0.0", "port": 4097, "password": "stored-secret",
    }), encoding="utf-8")
    monkeypatch.setattr(service, "service_config_path", lambda: path)
    monkeypatch.setattr(service, "fetch_password", lambda: "new-secret")
    monkeypatch.setattr(service, "is_healthy", lambda password: True)
    calls = []
    monkeypatch.setattr(
        service, "ensure_service",
        lambda password, changed: calls.append((password, changed)) or True,
    )

    assert service.main(["--sync-secret"]) == 0
    assert calls == [("new-secret", True)]
    assert json.loads(path.read_text(encoding="utf-8"))["password"] == "new-secret"
    assert "BOOTSTRAP_STATUS=configured" in capsys.readouterr().out


def test_setup_writes_batch_and_removes_legacy_shortcut(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    startup = tmp_path / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
    startup.mkdir(parents=True)
    legacy = startup / "OpenCode Service.lnk"
    legacy.write_text("legacy", encoding="utf-8")

    assert setup.main() == 0
    batch = startup / "OpenCode Windows.bat"
    content = batch.read_text(encoding="utf-8")
    assert "windows_opencode_service.py" in content
    assert "--sync-secret" in content
    assert "pythonw" in content.lower()
    assert not legacy.exists()
    assert "BOOTSTRAP_STATUS=configured" in capsys.readouterr().out

    assert setup.main() == 0
    assert "BOOTSTRAP_STATUS=already-configured" in capsys.readouterr().out
