"""Tests for the Git config deployment script."""

import importlib.util
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPEC = importlib.util.spec_from_file_location(
    "setup_git_config",
    ROOT / "src" / "tools" / "git" / "setup-git-config.py",
)
git_config = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(git_config)


def _git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True, check=False)


def test_git_config_deploy_idempotency_and_collapse(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("HOME", str(tmp_path))
    source = ROOT / "configs" / "git-configs" / ".gitconfig"
    target = tmp_path / ".config" / "git-configs" / ".gitconfig"
    include_path = "~/.config/git-configs/.gitconfig"

    assert git_config.main() == 0
    assert "BOOTSTRAP_STATUS=configured" in capsys.readouterr().out
    assert target.read_bytes() == source.read_bytes()
    includes = _git("config", "--global", "--get-all", "include.path").stdout.splitlines()
    assert includes == [include_path]
    assert _git("config", "--global", "--includes", "--get", "user.name").stdout.strip() == "Dannis"

    assert git_config.main() == 0
    assert "BOOTSTRAP_STATUS=already-configured" in capsys.readouterr().out

    target.write_text("# stale", encoding="utf-8")
    assert git_config.main() == 0
    assert "BOOTSTRAP_STATUS=configured" in capsys.readouterr().out
    assert target.read_bytes() == source.read_bytes()

    _git("config", "--global", "--add", "include.path", "~/other.gitconfig")
    assert git_config.main() == 0
    assert "BOOTSTRAP_STATUS=configured" in capsys.readouterr().out
    includes = _git("config", "--global", "--get-all", "include.path").stdout.splitlines()
    assert includes == [include_path]
