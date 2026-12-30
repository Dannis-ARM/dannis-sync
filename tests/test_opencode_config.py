"""Tests for the OpenCode config symlink script."""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPEC = importlib.util.spec_from_file_location(
    "setup_opencode_config",
    ROOT / "src" / "agents" / "opencode" / "setup-opencode-config.py",
)
opencode_config = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(opencode_config)


def test_opencode_config_link_backup_and_repoint(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    source = ROOT / "src" / "agents" / "opencode" / "configs" / "opencode.jsonc"
    config_dir = tmp_path / ".config" / "opencode"
    target = config_dir / "opencode.jsonc"
    backup_dir = config_dir / "backups"

    assert opencode_config.main() == 0
    assert "BOOTSTRAP_STATUS=configured" in capsys.readouterr().out
    assert target.is_symlink()
    assert target.read_text(encoding="utf-8") == source.read_text(encoding="utf-8")

    assert opencode_config.main() == 0
    assert "BOOTSTRAP_STATUS=already-configured" in capsys.readouterr().out
    assert not backup_dir.exists()

    target.unlink()
    target.write_text('{"model":"old"}', encoding="utf-8")
    assert opencode_config.main() == 0
    assert "BOOTSTRAP_STATUS=configured" in capsys.readouterr().out
    assert target.is_symlink()
    backups = list(backup_dir.iterdir())
    assert len(backups) == 1
    assert "old" in backups[0].read_text(encoding="utf-8")

    other = tmp_path / "other.jsonc"
    other.write_text("{}", encoding="utf-8")
    target.unlink()
    target.symlink_to(other)
    assert opencode_config.main() == 0
    assert "BOOTSTRAP_STATUS=configured" in capsys.readouterr().out
    assert opencode_config._normalize_path(Path(target.readlink())) == opencode_config._normalize_path(source)
    assert len(list(backup_dir.iterdir())) == 1
