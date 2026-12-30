"""Tests for OpenCode proxy configuration."""

import importlib.util
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
SPEC = importlib.util.spec_from_file_location(
    "setup_opencode_proxy",
    ROOT / "src" / "agents" / "opencode" / "setup-opencode-proxy.py",
)
opencode_proxy = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(opencode_proxy)


class FakeOpencode:
    def __init__(self, env):
        self.env = env
        self.calls = []

    def which(self, name):
        return "opencode" if name == "opencode" else None

    def run(self, args, **kwargs):
        self.calls.append(args)
        if args[1:] == ["service", "get", "env"]:
            import json
            return SimpleNamespace(returncode=0, stdout=json.dumps(self.env), stderr="")
        if args[1:3] == ["service", "set"]:
            self.env[args[4]] = args[5]
            return SimpleNamespace(returncode=0, stdout="", stderr="")
        return SimpleNamespace(returncode=0, stdout="", stderr="")


def _setup(monkeypatch, tmp_path, env):
    exe = tmp_path / "opencode.exe"
    exe.write_text("", encoding="utf-8")
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:7890")
    fake = FakeOpencode(env)
    monkeypatch.setattr(opencode_proxy.shutil, "which", lambda name: str(exe) if name == "opencode" else None)
    monkeypatch.setattr(opencode_proxy.subprocess, "run", fake.run)
    return fake


def test_proxy_sets_missing_vars_and_restarts(tmp_path, monkeypatch, capsys):
    fake = _setup(monkeypatch, tmp_path, {"HTTP_PROXY": "http://127.0.0.1:7890"})
    assert opencode_proxy.main() == 0
    assert "BOOTSTRAP_STATUS=configured" in capsys.readouterr().out
    assert ["service", "set", "env", "HTTPS_PROXY", "http://127.0.0.1:7890"] in [call[1:] for call in fake.calls]
    assert ["service", "start"] in [call[1:] for call in fake.calls]


def test_proxy_matching_values_is_noop(tmp_path, monkeypatch, capsys):
    env = {
        "HTTP_PROXY": "http://127.0.0.1:7890",
        "HTTPS_PROXY": "http://127.0.0.1:7890",
    }
    fake = _setup(monkeypatch, tmp_path, env)
    assert opencode_proxy.main() == 0
    assert "BOOTSTRAP_STATUS=already-configured" in capsys.readouterr().out
    assert ["service", "start"] not in [call[1:] for call in fake.calls]


def test_missing_proxy_reports_error(monkeypatch, capsys):
    monkeypatch.delenv("HTTPS_PROXY", raising=False)
    monkeypatch.delenv("HTTP_PROXY", raising=False)
    assert opencode_proxy.main() == 1
    assert "No proxy configured" in capsys.readouterr().err
