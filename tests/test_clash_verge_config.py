"""Tests for Clash Verge configuration script."""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPEC = importlib.util.spec_from_file_location(
    "configure_clash_verge",
    ROOT / "src" / "tools" / "clash-verge" / "configure-clash-verge.py",
)
clash_config = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(clash_config)


def _setup_config(tmp_path, monkeypatch, config_port="7890"):
    config_dir = tmp_path / "io.github.clash-verge-rev.clash-verge-rev"
    config_dir.mkdir(parents=True)
    (config_dir / "verge.yaml").write_text(
        "verge_mixed_port: 7890\nenable_auto_launch: true", encoding="utf-8"
    )
    (config_dir / "config.yaml").write_text(f"mixed-port: {config_port}", encoding="utf-8")
    (config_dir / "clash-verge.yaml").write_text("mixed-port: 7890", encoding="utf-8")
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setenv("ProgramFiles", str(tmp_path))
    return config_dir


def test_already_configured_is_noop(tmp_path, monkeypatch, capsys):
    config_dir = _setup_config(tmp_path, monkeypatch)
    verge = config_dir / "verge.yaml"
    before = verge.stat().st_mtime_ns

    def fail_if_queried(port):
        raise AssertionError("already configured setup queried TCP ownership")

    monkeypatch.setattr(clash_config, "listening_pids", fail_if_queried)
    monkeypatch.setattr(clash_config, "task_exists", lambda name: True)

    assert clash_config.main() == 0
    assert verge.stat().st_mtime_ns == before
    assert "BOOTSTRAP_STATUS=already-configured" in capsys.readouterr().out


def test_wrong_port_is_repaired_and_queries_owners(tmp_path, monkeypatch, capsys):
    config_dir = _setup_config(tmp_path, monkeypatch, config_port="7891")
    queries = []
    task_names = []
    monkeypatch.setattr(clash_config, "listening_pids", lambda port: queries.append(port) or [])
    monkeypatch.setattr(
        clash_config, "task_exists", lambda name: task_names.append(name) or name == "Clash Verge"
    )

    assert clash_config.main() == 0
    assert queries == [7890]
    assert task_names == ["Clash Verge"]
    assert (config_dir / "config.yaml").read_text(encoding="utf-8").strip() == "mixed-port: 7890"
    assert "BOOTSTRAP_STATUS=configured" in capsys.readouterr().out


def test_reports_no_scheduled_task_when_none_exist(tmp_path, monkeypatch):
    config_dir = _setup_config(tmp_path, monkeypatch, config_port="7891")
    task_names = []
    monkeypatch.setattr(clash_config, "listening_pids", lambda port: [])
    monkeypatch.setattr(clash_config, "task_exists", lambda name: task_names.append(name) or False)

    assert clash_config.main() == 0
    assert task_names == ["Clash Verge", "Clash Verge (Admin)"]
    assert (config_dir / "config.yaml").read_text(encoding="utf-8").strip() == "mixed-port: 7890"
