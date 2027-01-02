"""Tests for OpenCode skills setup."""

import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "setup_opencode_skills",
    ROOT / "src" / "agents" / "opencode" / "setup_opencode_skills.py",
)
opencode_skills = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(opencode_skills)


class FakeSkills:
    def __init__(self, skill_dir, inventory="installed", exit_code=0):
        self.skill_dir = skill_dir
        self.inventory = inventory
        self.exit_code = exit_code
        self.calls = []

    def which(self, name):
        return "skills" if name == "skills" else None

    def run(self, args, **kwargs):
        self.calls.append(args)
        if args[1] == "list":
            if self.inventory == "empty":
                stdout = "[]"
            else:
                stdout = json.dumps([{
                    "name": name,
                    "source": "mattpocock/skills",
                    "agents": ["OpenCode"],
                    "path": str(self.skill_dir),
                    "status": "tracked",
                } for name in opencode_skills.TARGET_SKILLS])
            return SimpleNamespace(returncode=0, stdout=stdout)
        return SimpleNamespace(returncode=self.exit_code, stdout="")

    def add_calls(self):
        return [call for call in self.calls if call[1] == "add"]


def _setup(monkeypatch, tmp_path, **kwargs):
    skill_dir = tmp_path / "skill"
    skill_dir.mkdir(exist_ok=True)
    (skill_dir / "SKILL.md").write_text("# Test skill", encoding="utf-8")
    fake = FakeSkills(skill_dir, **kwargs)
    monkeypatch.setattr(opencode_skills.shutil, "which", fake.which)
    monkeypatch.setattr(opencode_skills.subprocess, "run", fake.run)
    return fake, skill_dir


def test_already_installed_skips_installation(tmp_path, monkeypatch, capsys):
    fake, _ = _setup(monkeypatch, tmp_path)
    assert opencode_skills.main([]) == 0
    assert fake.add_calls() == []
    assert "BOOTSTRAP_STATUS=already-configured" in capsys.readouterr().out


def test_force_installs_with_expected_arguments(tmp_path, monkeypatch, capsys):
    fake, _ = _setup(monkeypatch, tmp_path)
    assert opencode_skills.main(["--force"]) == 0
    assert [call[1:] for call in fake.calls] == [
        ["add", "mattpocock/skills", "--skill", *opencode_skills.TARGET_SKILLS,
         "-a", "opencode", "-g", "-y"]
    ]
    assert "BOOTSTRAP_STATUS=configured" in capsys.readouterr().out


def test_empty_inventory_installs(tmp_path, monkeypatch):
    fake, _ = _setup(monkeypatch, tmp_path, inventory="empty")
    assert opencode_skills.main([]) == 0
    assert len(fake.add_calls()) == 1


def test_missing_skill_file_repairs(tmp_path, monkeypatch):
    fake, skill_dir = _setup(monkeypatch, tmp_path)
    (skill_dir / "SKILL.md").unlink()
    assert opencode_skills.main([]) == 0
    assert len(fake.add_calls()) == 1


def test_cli_failure_is_propagated(tmp_path, monkeypatch, capsys):
    _, _ = _setup(monkeypatch, tmp_path, exit_code=23)
    assert opencode_skills.main(["--force"]) == 1
    assert "exit_code=23" in capsys.readouterr().err


def test_missing_skills_cli_reported(monkeypatch, capsys):
    monkeypatch.setattr(opencode_skills.shutil, "which", lambda name: None)
    assert opencode_skills.main([]) == 1
    assert "skills_cli_not_found" in capsys.readouterr().err
