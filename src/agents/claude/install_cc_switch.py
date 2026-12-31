#!/usr/bin/env python3
"""Install or update CC-Switch (portable ZIP from GitHub releases)."""
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

RELEASES_URL = "https://github.com/farion1231/cc-switch/releases/download/v{version}/CC-Switch-v{version}-Windows-Portable.zip"
PROCESS_NAMES = ("CC-Switch", "cc-switch")


def version_tuple(text: str) -> tuple[int, ...]:
    parts = re.findall(r"\d+", text)
    if not parts:
        raise ValueError(f"invalid version: {text!r}")
    return tuple(int(part) for part in parts)


def installed_is_current(version_file: Path, version: str) -> bool:
    """Return True when version.txt records the target version or newer."""
    if not version_file.is_file():
        return False
    installed = version_file.read_text(encoding="utf-8").strip()
    if installed == version:
        print(f"CC-Switch v{version} already installed")
        return True
    try:
        if version_tuple(installed) >= version_tuple(version):
            print(f"CC-Switch v{installed} already installed (newer than or equal to v{version})")
            return True
    except ValueError:
        print("Warning: Could not compare versions, proceeding with install...")
    return False


def download(url: str, destination: Path) -> None:
    proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("HTTP_PROXY")
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({"http": proxy, "https": proxy})
    ) if proxy else urllib.request.build_opener()
    with opener.open(url, timeout=120) as response, open(destination, "wb") as out:
        shutil.copyfileobj(response, out)


def _process_running(name: str) -> bool:
    result = subprocess.run(
        ["tasklist", "/FI", f"IMAGENAME eq {name}.exe", "/NH"],
        capture_output=True, text=True, check=False,
    )
    return name.casefold() in result.stdout.casefold()


def stop_processes() -> None:
    for name in PROCESS_NAMES:
        if not _process_running(name):
            continue
        print(f"Stopping {name} process...")
        subprocess.run(["taskkill", "/IM", f"{name}.exe", "/F"], capture_output=True, check=False)
        time.sleep(2)
        if _process_running(name):
            subprocess.run(["taskkill", "/IM", f"{name}.exe", "/F"], capture_output=True, check=False)


def main() -> int:
    versions = json.loads((Path(__file__).resolve().parents[2] / "versions.json").read_text(encoding="utf-8"))
    version = versions["cc-switch"]
    target_dir = Path(os.environ["APPDATA"]) / "CC-Switch"
    version_file = target_dir / "version.txt"

    if installed_is_current(version_file, version):
        return 0

    url = RELEASES_URL.format(version=version)
    zip_path = Path(os.environ.get("TEMP", str(Path.home() / "AppData/Local/Temp"))) / "CC-Switch.zip"
    try:
        print("Downloading...")
        download(url, zip_path)
        stop_processes()
        print(f"Extracting to {target_dir}...")
        if target_dir.exists():
            shutil.rmtree(target_dir)
        with zipfile.ZipFile(zip_path) as archive:
            archive.extractall(target_dir)
        version_file.write_text(version, encoding="utf-8")
        print("Done")
        return 0
    finally:
        zip_path.unlink(missing_ok=True)


if __name__ == "__main__":
    sys.exit(main())
