"""Tests for shared WSL provisioning helpers and .wslconfig handling."""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src" / "wsl"))

import wsl_common  # noqa: E402


def _load(name, relative):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


configure = _load("configure_wslconfig", "src/wsl/configure-wslconfig.py")


def test_decode_wsl_output_handles_utf16le_bom_and_nul():
    data = "Rocky-9\r\nUbuntu\r\n".encode("utf-16-le")
    assert wsl_common.decode_wsl_output(b"\xff\xfe" + data) == "Rocky-9\r\nUbuntu\r\n"
    assert wsl_common.decode_wsl_output(b"\xef\xbb\xbfRocky-9\n") == "Rocky-9\n"
    assert wsl_common.decode_wsl_output(b"") == ""


def test_parse_os_release():
    fields = wsl_common.parse_os_release(
        'NAME="Rocky Linux"\nID="rocky"\nVERSION_ID="9.4"\n'
    )
    assert fields == {"NAME": "Rocky Linux", "ID": "rocky", "VERSION_ID": "9.4"}


def test_memory_settings_rounds_up():
    gib = 1024 ** 3
    assert wsl_common.memory_settings(32 * gib) == (16, 4)
    assert wsl_common.memory_settings(16 * gib) == (8, 2)
    assert wsl_common.memory_settings(int(31.2 * gib)) == (16, 4)
    assert wsl_common.memory_settings(2 * gib) == (2, 1)
    assert wsl_common.memory_settings(1 * gib) == (2, 1)


def test_merge_ini_updates_existing_and_preserves_unknown_content():
    existing = (
        "# my comment\n"
        "[wsl2]\n"
        "memory=4GB\n"
        "customKey=keep\n"
    )
    desired = wsl_common.desired_wslconfig(16, 4)
    merged = wsl_common.merge_ini_content(existing, desired)

    assert "# my comment" in merged
    assert "customKey=keep" in merged
    assert "memory=16GB" in merged
    assert "memory=4GB" not in merged
    assert "[general]\ninstanceIdleTimeout=-1" in merged
    assert "networkingMode=mirrored" in merged
    assert "sparseVhd=true" in merged

    # Idempotent: merging the result again yields the same text
    assert wsl_common.merge_ini_content(merged, desired) == merged


def test_apply_wslconfig_is_idempotent_and_backs_up(tmp_path, monkeypatch):
    path = tmp_path / ".wslconfig"
    path.write_text("[wsl2]\nmemory=1GB\n", encoding="utf-8")
    monkeypatch.setattr(configure, "get_physical_memory_bytes", lambda: 32 * 1024 ** 3)

    changed, memory_gb, swap_gb = configure.apply_wslconfig(path, shutdown=False)
    assert (changed, memory_gb, swap_gb) == (True, 16, 4)
    assert path.read_text(encoding="utf-8") == wsl_common.merge_ini_content(
        "[wsl2]\nmemory=1GB\n", wsl_common.desired_wslconfig(16, 4)
    )
    backups = list(tmp_path.glob(".wslconfig.bak.*"))
    assert len(backups) == 1

    changed, _, _ = configure.apply_wslconfig(path, shutdown=False)
    assert changed is False
    assert len(list(tmp_path.glob(".wslconfig.bak.*"))) == 1


def test_parse_checksum():
    digest = "a" * 64
    content = f"SHA256 (Rocky-9-WSL-Base.latest.x86_64.wsl) = {digest.upper()}\n"
    assert wsl_common.parse_checksum(content, "Rocky-9-WSL-Base.latest.x86_64.wsl") == digest
    assert wsl_common.parse_checksum(content, "other.wsl") is None
    assert wsl_common.parse_checksum("garbage", "other.wsl") is None
    assert wsl_common.checksum_url("https://host/pub/rocky/img.wsl") == "https://host/pub/rocky/CHECKSUM"
