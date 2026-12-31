"""Proxy detection/injection and first-run guidance tests."""
import importlib.util
import io
from pathlib import Path
from types import SimpleNamespace

import pytest
from rich.console import Console

from bootstrap import proxy as proxy_mod
from bootstrap.proxy import ProxyNotFoundError, detect_proxy, inject_proxy_env

ROOT = Path(__file__).resolve().parents[2]
PROXY_ENV_KEYS = (
    "HTTP_PROXY",
    "HTTPS_PROXY",
    "http_proxy",
    "https_proxy",
    "NO_PROXY",
    "no_proxy",
    "SCOOP_PROXY",
)


def _load_bootstrap_main():
    spec = importlib.util.spec_from_file_location("bootstrap_main", ROOT / "src" / "run_bootstrap.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _preserve_proxy_env(monkeypatch):
    for key in PROXY_ENV_KEYS:
        monkeypatch.setenv(key, "")


def test_detect_proxy_returns_first_open_port(monkeypatch):
    monkeypatch.setattr(proxy_mod, "_port_open", lambda port, timeout=0.3: port == 7891)

    assert detect_proxy([7890, 7891]) == "http://127.0.0.1:7891"


def test_inject_proxy_env_raises_when_none_reachable(monkeypatch):
    monkeypatch.setattr(proxy_mod, "detect_proxy", lambda ports=None: None)

    with pytest.raises(ProxyNotFoundError):
        inject_proxy_env([7890])


def test_inject_proxy_env_sets_child_process_vars(monkeypatch):
    _preserve_proxy_env(monkeypatch)
    monkeypatch.setattr(proxy_mod, "detect_proxy", lambda ports=None: "http://127.0.0.1:7890")

    assert inject_proxy_env() == "http://127.0.0.1:7890"
    assert proxy_mod.os.environ["HTTPS_PROXY"] == "http://127.0.0.1:7890"
    assert proxy_mod.os.environ["https_proxy"] == "http://127.0.0.1:7890"
    assert proxy_mod.os.environ["SCOOP_PROXY"] == "127.0.0.1:7890"


def test_ensure_proxy_installs_clash_verge_then_waits_for_subscription(monkeypatch):
    _preserve_proxy_env(monkeypatch)
    mod = _load_bootstrap_main()

    results = iter([None, "http://127.0.0.1:7890"])
    monkeypatch.setattr(proxy_mod, "detect_proxy", lambda ports=None: next(results))

    buf = io.StringIO()
    test_console = Console(file=buf, width=140, record=True)
    monkeypatch.setattr(mod, "console", test_console)
    monkeypatch.setattr(mod.sys, "stdin", SimpleNamespace(isatty=lambda: True))
    monkeypatch.setattr(test_console, "input", lambda prompt="": "")

    started = []
    monkeypatch.setattr(mod, "_start_clash_verge", lambda: started.append(True))

    class FakeOrchestrator:
        seen = []

        def __init__(self, software_list, on_event=None):
            FakeOrchestrator.seen.append([s.name for s in software_list])

        def run(self):
            return []

    import bootstrap.orchestrator as orchestrator_mod

    monkeypatch.setattr(orchestrator_mod, "BootstrapOrchestrator", FakeOrchestrator)

    proxy = mod._ensure_proxy(ROOT, on_event=None)

    output = buf.getvalue()
    assert proxy == "http://127.0.0.1:7890"
    assert FakeOrchestrator.seen == [["Clash Verge", "Clash Verge Config"]]
    assert started == [True]
    assert "UAC" in output and "subscription" in output
    assert proxy_mod.os.environ["HTTPS_PROXY"] == "http://127.0.0.1:7890"


def test_ensure_proxy_exits_when_non_interactive(monkeypatch):
    _preserve_proxy_env(monkeypatch)
    mod = _load_bootstrap_main()
    monkeypatch.setattr(proxy_mod, "detect_proxy", lambda ports=None: None)
    monkeypatch.setattr(mod.sys, "stdin", SimpleNamespace(isatty=lambda: False))

    with pytest.raises(SystemExit):
        mod._ensure_proxy(ROOT, on_event=None)
