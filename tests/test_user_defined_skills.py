"""Tests for user-defined skills and delegation rule setup."""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPEC = importlib.util.spec_from_file_location(
    "setup_user_defined_skills",
    ROOT / "src" / "agents" / "skills" / "setup-user-defined-skills.py",
)
user_skills = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(user_skills)


def test_installs_skill_files_and_delegation_rules(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    skill_dir = ROOT / "src" / "agents" / "skills" / "user-defined" / "opencode"
    source_file = skill_dir / "SKILL.md"

    assert user_skills.main() == 0
    assert "BOOTSTRAP_STATUS=configured" in capsys.readouterr().out
    for root in user_skills.SKILL_ROOTS:
        assert (tmp_path / root / "opencode" / "SKILL.md").read_text(encoding="utf-8") == source_file.read_text(encoding="utf-8")
    assert "## External Agent Delegation" in (tmp_path / ".codex" / "AGENTS.md").read_text(encoding="utf-8")
    assert "## External Agent Delegation" in (tmp_path / ".config" / "opencode" / "AGENTS.md").read_text(encoding="utf-8")

    assert user_skills.main() == 0
    assert "BOOTSTRAP_STATUS=already-configured" in capsys.readouterr().out

    target = tmp_path / ".codex" / "skills" / "opencode" / "SKILL.md"
    target.write_text("stale", encoding="utf-8")
    assert user_skills.main() == 0
    assert "BOOTSTRAP_STATUS=configured" in capsys.readouterr().out
    assert target.read_text(encoding="utf-8") == source_file.read_text(encoding="utf-8")
