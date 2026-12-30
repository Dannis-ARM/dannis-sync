"""Tests for Claude Code config, CC Switch, and Scoop proxy scripts."""

import importlib.util
import json
import subprocess
from pathlib import Path
from types import SimpleNamespace
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent.parent


def _load(name, relative):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


claude_config = _load("install_cc_cfgs", "src/agents/claude/install-cc-cfgs.py")
cc_switch = _load("install_cc_switch", "src/agents/claude/install-cc-switch.py")
scoop_proxy = _load("configure_scoop_proxy", "src/tools/scoop/configure-scoop-proxy.py")


def test_claude_config_reports_status_and_preserves_hooks(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    claude_dir = tmp_path / ".claude"
    claude_dir.mkdir(parents=True)
    settings = claude_dir / "settings.json"
    settings.write_text(
        json.dumps({"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "keep-me"}]}]}}),
        encoding="utf-8",
    )

    assert claude_config.main() == 0
    assert "BOOTSTRAP_STATUS=configured" in capsys.readouterr().out
    assert (claude_dir / "status_lines" / "status_line.py").is_file()
    data = json.loads(settings.read_text(encoding="utf-8"))
    assert data["statusLine"]["command"] == "uv run ~/.claude/status_lines/status_line.py"
    stop_commands = [h["command"] for e in data["hooks"]["Stop"] for h in e["hooks"]]
    assert "keep-me" in stop_commands
    assert claude_config.SOUND_COMMAND in stop_commands

    assert claude_config.main() == 0
    assert "BOOTSTRAP_STATUS=already-configured" in capsys.readouterr().out


def test_scoop_proxy_reports_changed_and_unchanged(monkeypatch, capsys):
    state = {"proxy": "old"}
    monkeypatch.setenv("SCOOP_PROXY", "127.0.0.1:7890")

    def fake_scoop(*args):
        if args == ("config", "proxy"):
            return SimpleNamespace(returncode=0, stdout=state["proxy"] + "\n", stderr="")
        state["proxy"] = args[2]
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(scoop_proxy, "_scoop", fake_scoop)
    assert scoop_proxy.main() == 0
    assert "BOOTSTRAP_STATUS=configured" in capsys.readouterr().out
    assert scoop_proxy.main() == 0
    assert "BOOTSTRAP_STATUS=already-configured" in capsys.readouterr().out


def test_cc_switch_installs_and_skips_current_version(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setenv("TEMP", str(tmp_path))
    version = json.loads((ROOT / "src" / "versions.json").read_text(encoding="utf-8"))["cc-switch"]

    def fake_download(url, destination):
        with ZipFile(destination, "w") as archive:
            archive.writestr("CC-Switch.exe", "binary")

    monkeypatch.setattr(cc_switch, "download", fake_download)
    monkeypatch.setattr(cc_switch, "stop_processes", lambda: None)

    assert cc_switch.main() == 0
    target = tmp_path / "CC-Switch"
    assert (target / "version.txt").read_text(encoding="utf-8") == version
    assert (target / "CC-Switch.exe").is_file()
    assert not (tmp_path / "CC-Switch.zip").exists()

    def fail_download(url, destination):
        raise AssertionError("current version should not download")

    monkeypatch.setattr(cc_switch, "download", fail_download)
    assert cc_switch.main() == 0
    assert "already installed" in capsys.readouterr().out


def test_cc_switch_version_comparison(tmp_path):
    version_file = tmp_path / "version.txt"
    version_file.write_text("3.2.0", encoding="utf-8")
    assert cc_switch.installed_is_current(version_file, "3.2.0") is True
    assert cc_switch.installed_is_current(version_file, "3.0.0") is True
    assert cc_switch.installed_is_current(version_file, "3.10.0") is False
