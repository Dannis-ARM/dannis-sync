"""Tests for WSL OpenCode AGENTS.md staging and deployment."""

import importlib.util
import io
import sys
import tarfile
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
INIT_SCRIPTS = ROOT / "src" / "wsl" / "init-scripts"
if str(INIT_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(INIT_SCRIPTS))


def _load(name, relative):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


setup_opencode_config = _load(
    "wsl_setup_opencode_config", "src/wsl/init-scripts/setup_opencode_config.py"
)


def test_deploy_agents_appends_fragment_idempotently(tmp_path, monkeypatch):
    stage = tmp_path / "stage" / "opencode"
    stage.mkdir(parents=True)
    (stage / "AGENTS.md").write_text("# Guidelines", encoding="utf-8")
    (stage / "external-agent-delegation-opencode.md").write_text(
        "## External Agent Delegation\n", encoding="utf-8"
    )
    home = tmp_path / "home"
    user = SimpleNamespace(name="tester", home=home, uid=1000)
    chowns = []
    monkeypatch.setattr(setup_opencode_config, "stage_dir", lambda: tmp_path / "stage")
    monkeypatch.setattr(
        setup_opencode_config, "chown_user", lambda path, _user: chowns.append(path)
    )

    setup_opencode_config.deploy_agents(user)
    setup_opencode_config.deploy_agents(user)

    target = home / ".config" / "opencode" / "AGENTS.md"
    assert target.read_text(encoding="utf-8") == (
        "# Guidelines\n\n## External Agent Delegation\n"
    )
    assert chowns == [target]


def test_build_asset_tar_stages_agents_files():
    sys.path.insert(0, str(ROOT / "src" / "wsl"))
    try:
        rockylinux_init = _load("wsl_rockylinux_init", "src/wsl/rockylinux_init.py")
        data = rockylinux_init.build_asset_tar()
    finally:
        sys.path.remove(str(ROOT / "src" / "wsl"))

    with tarfile.open(fileobj=io.BytesIO(data), mode="r") as tar:
        agents = tar.extractfile("opencode/AGENTS.md").read()
        fragment = tar.extractfile(
            "opencode/external-agent-delegation-opencode.md"
        ).read()
    assert b"\r\n" not in agents
    assert b"\r\n" not in fragment
    assert agents == (ROOT / "src" / "agents" / "AGENTS.md").read_bytes().replace(
        b"\r\n", b"\n"
    )
