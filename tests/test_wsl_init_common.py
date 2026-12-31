"""Tests for in-distro WSL init script helpers."""

import importlib.util
import os
import stat
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load(name, relative):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


common = _load("wsl_init_common", "src/wsl/init-scripts/common.py")


def test_write_if_changed_is_idempotent(tmp_path):
    path = tmp_path / "nested" / "file.conf"
    assert common.write_if_changed(path, "a=1\n", 0o600) is True
    assert path.read_text(encoding="utf-8") == "a=1\n"
    if os.name != "nt":
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert common.write_if_changed(path, "a=1\n", 0o600) is False
    assert common.write_if_changed(path, "a=2\n", 0o600) is True
    assert path.read_text(encoding="utf-8") == "a=2\n"


def test_ensure_line_appends_once(tmp_path):
    path = tmp_path / ".bashrc"
    assert common.ensure_line(path, "line one") is True
    assert path.read_text(encoding="utf-8") == "line one\n"
    assert common.ensure_line(path, "line one") is False

    path.write_text("no-newline", encoding="utf-8")
    assert common.ensure_line(path, "line two") is True
    assert path.read_text(encoding="utf-8") == "no-newline\nline two\n"


def test_version_helpers():
    assert common.version_of("opencode v2.6.6") == "2.6.6"
    assert common.version_of("2.6.6") == "2.6.6"
    assert common.version_of("") == ""
    assert common.version_matches("opencode v2.6.6", "2.6.6") is True
    assert common.version_matches("opencode v2.6.6", "v2.6.6") is True
    assert common.version_matches("opencode 2.6.5", "2.6.6") is False
