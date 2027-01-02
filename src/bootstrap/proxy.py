"""
Proxy auto-detection and environment injection.

Detects a local proxy by probing common ports and injects the result into
os.environ so all child processes (PowerShell, cmd, scoop, etc.) inherit it.
"""
import logging
import os
import socket
from typing import Optional

logger = logging.getLogger(__name__)

DEFAULT_PORTS = [7890]
_NO_PROXY = "localhost,127.0.0.1,::1"


class ProxyNotFoundError(Exception):
    """Raised when no local proxy port is reachable."""


def _port_open(port: int, timeout: float = 0.3) -> bool:
    """Return True if a TCP connection to 127.0.0.1:port succeeds."""
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=timeout):
            return True
    except OSError:
        return False


def detect_proxy(ports: Optional[list[int]] = None) -> Optional[str]:
    """Return the first reachable proxy URL, or None if none are open."""
    for port in ports or DEFAULT_PORTS:
        if _port_open(port):
            return f"http://127.0.0.1:{port}"
    return None


def set_proxy_env(proxy: str) -> None:
    """Inject proxy variables for `proxy` into os.environ for child processes."""
    port = proxy.rsplit(":", 1)[1]
    os.environ["HTTP_PROXY"] = proxy
    os.environ["HTTPS_PROXY"] = proxy
    os.environ["http_proxy"] = proxy
    os.environ["https_proxy"] = proxy
    os.environ["NO_PROXY"] = _NO_PROXY
    os.environ["no_proxy"] = _NO_PROXY
    # scoop config proxy expects host:port without the scheme
    os.environ["SCOOP_PROXY"] = f"127.0.0.1:{port}"


def inject_proxy_env(ports: Optional[list[int]] = None) -> str:
    """Detect a local proxy, inject it into os.environ, and return its URL.

    Raises ProxyNotFoundError if no proxy is reachable.
    """
    proxy = detect_proxy(ports)
    if proxy is None:
        raise ProxyNotFoundError(f"No local proxy reachable on ports: {ports or DEFAULT_PORTS}")
    set_proxy_env(proxy)
    return proxy
