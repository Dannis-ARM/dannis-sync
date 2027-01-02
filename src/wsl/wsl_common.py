"""Shared helpers for WSL provisioning scripts (no /mnt usage)."""
import ctypes
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DISTRO = "Rocky-9"
DEFAULT_USER = "admin_dannis"
PROXY_HOST = "127.0.0.1"
PROXY_PORT = 7890


def run(cmd: list[str], *, input_bytes: bytes | None = None, capture: bool = False,
        check: bool = True) -> subprocess.CompletedProcess:
    """Run a command, optionally piping stdin bytes."""
    result = subprocess.run(cmd, input=input_bytes, capture_output=capture, check=False)
    if check and result.returncode != 0:
        if capture:
            sys.stderr.write((result.stdout or b"").decode("utf-8", "replace"))
            sys.stderr.write((result.stderr or b"").decode("utf-8", "replace"))
        raise RuntimeError(f"Command failed with exit code {result.returncode}: {cmd}")
    return result


def decode_wsl_output(data: bytes) -> str:
    """Decode wsl.exe output that may be UTF-16LE with NUL/BOM characters."""
    if not data:
        return ""
    text = None
    if b"\x00" in data:
        try:
            text = data.decode("utf-16-le")
        except UnicodeDecodeError:
            text = None
    if text is None:
        for encoding in ("utf-8", "gbk"):
            try:
                text = data.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
    if text is None:
        text = data.decode("utf-8", "replace")
    return text.replace("\x00", "").replace("\ufeff", "")


def list_distros() -> list[str]:
    """Return installed WSL distro names; raise when wsl query fails."""
    result = run(["wsl", "--list", "--quiet"], capture=True)
    text = decode_wsl_output(result.stdout or b"")
    return [line.strip() for line in text.splitlines() if line.strip()]


def distro_exists(name: str) -> bool:
    return name in list_distros()


def list_distros_verbose() -> list[tuple[str, str, int, bool]]:
    """Return (name, state, version, is_default) parsed from wsl --list --verbose."""
    result = run(["wsl", "--list", "--verbose"], capture=True)
    text = decode_wsl_output(result.stdout or b"")
    entries = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        is_default = stripped.startswith("*")
        tokens = stripped.lstrip("*").split()
        if len(tokens) < 3 or not tokens[-1].isdigit():
            continue
        version = int(tokens[-1])
        state = tokens[-2]
        name = " ".join(tokens[:-2])
        entries.append((name, state, version, is_default))
    return entries


def wsl_version_of(name: str) -> int | None:
    for distro_name, _state, version, _default in list_distros_verbose():
        if distro_name == name:
            return version
    return None


def default_distro() -> str | None:
    for name, _state, _version, is_default in list_distros_verbose():
        if is_default:
            return name
    return None


def verify_wsl2(name: str) -> None:
    version = wsl_version_of(name)
    if version is None:
        raise RuntimeError(f"'{name}' not found in wsl --list --verbose")
    if version != 2:
        raise RuntimeError(f"'{name}' is not WSL 2 (version={version})")


def parse_os_release(text: str) -> dict[str, str]:
    fields = {}
    for line in text.splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            fields[key.strip()] = value.strip().strip('"')
    return fields


def verify_rocky9(distro: str) -> str:
    """Verify the distro is Rocky Linux 9 and return its VERSION_ID."""
    result = run(
        ["wsl", "-d", distro, "-u", "root", "--", "cat", "/etc/os-release"],
        capture=True,
    )
    fields = parse_os_release((result.stdout or b"").decode("utf-8", "replace"))
    if fields.get("ID") != "rocky" or not fields.get("VERSION_ID", "").startswith("9"):
        raise RuntimeError(
            f"'{distro}' is not Rocky Linux 9 "
            f"(ID={fields.get('ID')} VERSION_ID={fields.get('VERSION_ID')})"
        )
    return fields["VERSION_ID"]


def read_repo_file(relative: str) -> bytes:
    path = REPO_ROOT / relative
    if not path.is_file():
        sys.exit(f"Error: required repo file not found: {path}")
    return path.read_bytes()


def load_versions() -> dict:
    versions_path = REPO_ROOT / "src" / "versions.json"
    try:
        return json.loads(versions_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        sys.exit(f"Error: cannot read {versions_path}: {exc}")


class _MemoryStatusEx(ctypes.Structure):
    _fields_ = [
        ("dwLength", ctypes.c_ulong),
        ("dwMemoryLoad", ctypes.c_ulong),
        ("ullTotalPhys", ctypes.c_ulonglong),
        ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong),
        ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong),
        ("ullAvailVirtual", ctypes.c_ulonglong),
        ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]


def get_physical_memory_bytes() -> int:
    """Return total physical RAM in bytes (Windows)."""
    status = _MemoryStatusEx()
    status.dwLength = ctypes.sizeof(_MemoryStatusEx)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
        raise RuntimeError("GlobalMemoryStatusEx failed")
    return int(status.ullTotalPhys)


def memory_settings(total_bytes: int) -> tuple[int, int]:
    """Return (memory_gb, swap_gb): 50% RAM and 25% of memory, rounded up to whole GB."""
    total_gb = total_bytes / (1024 ** 3)
    memory_gb = max(2, math.ceil(total_gb / 2))
    swap_gb = max(1, math.ceil(memory_gb / 4))
    return memory_gb, swap_gb


def merge_ini_content(content: str, desired: dict[str, dict[str, str]]) -> str:
    """Merge desired sections/keys into INI text, preserving unknown content."""
    preamble: list[str] = []
    sections: list[dict] = []
    current = None
    for raw in content.replace("\r\n", "\n").splitlines():
        line = raw.strip()
        if line.startswith("[") and line.endswith("]"):
            current = {"name": line[1:-1].strip(), "lines": []}
            sections.append(current)
        elif current is None:
            if line:
                preamble.append(line)
        else:
            current["lines"].append(line)

    for section_name, entries in desired.items():
        section = next((s for s in sections if s["name"].lower() == section_name.lower()), None)
        if section is None:
            section = {"name": section_name, "lines": []}
            sections.append(section)
        for key, value in entries.items():
            entry = f"{key}={value}"
            for index, line in enumerate(section["lines"]):
                if "=" in line and line.split("=", 1)[0].strip().lower() == key.lower():
                    section["lines"][index] = entry
                    break
            else:
                section["lines"].append(entry)

    blocks = []
    if preamble:
        blocks.append("\n".join(preamble))
    for section in sections:
        lines = [line for line in section["lines"] if line]
        blocks.append("\n".join([f"[{section['name']}]", *lines]))
    return "\n\n".join(blocks) + "\n"


def checksum_url(url: str) -> str:
    """Return the CHECKSUM URL next to the image URL."""
    base = url.rsplit("/", 1)[0]
    return f"{base}/CHECKSUM"


def parse_checksum(content: str, filename: str) -> str | None:
    """Parse a BSD-style CHECKSUM file and return the lowercase SHA256 for filename."""
    for raw_line in content.splitlines():
        entry = raw_line.strip()
        if not entry.startswith("SHA256"):
            continue
        if "(" not in entry or ")" not in entry or "=" not in entry:
            continue
        name = entry[entry.index("(") + 1:entry.index(")")]
        digest = entry.rsplit("=", 1)[1].strip().lower()
        if name == filename and len(digest) == 64 and all(c in "0123456789abcdef" for c in digest):
            return digest
    return None


def fetch_text(url: str, timeout: int = 15) -> str | None:
    """Fetch a small text resource with curl, returning None on failure."""
    curl = shutil.which("curl")
    if not curl:
        return None
    result = subprocess.run(
        [curl, "-fsSL", "--max-time", str(timeout), url],
        capture_output=True, check=False,
    )
    if result.returncode != 0 or not result.stdout:
        return None
    return decode_wsl_output(result.stdout)


def desired_wslconfig(memory_gb: int, swap_gb: int) -> dict[str, dict[str, str]]:
    return {
        "general": {"instanceIdleTimeout": "-1"},
        "wsl2": {
            "memory": f"{memory_gb}GB",
            "swap": f"{swap_gb}GB",
            "networkingMode": "mirrored",
            "autoProxy": "true",
        },
        "experimental": {
            "autoMemoryReclaim": "gradual",
            "sparseVhd": "true",
        },
    }
