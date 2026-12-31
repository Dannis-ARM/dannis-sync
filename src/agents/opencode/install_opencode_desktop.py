#!/usr/bin/env python3
"""Install OpenCode Desktop from the official Windows installer."""
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

DOWNLOAD_URL = "https://opencode.ai/update/api/latest/desktop/opencode/opencode-desktop-win-x64.exe"


def download(url: str, destination: Path) -> None:
    proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("HTTP_PROXY")
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({"http": proxy, "https": proxy})
    ) if proxy else urllib.request.build_opener()
    with opener.open(url, timeout=120) as response, open(destination, "wb") as out:
        shutil.copyfileobj(response, out)


def main() -> int:
    local_app_data = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local"))
    install_dir = local_app_data / "Programs" / "ai.opencode.desktop"
    exe_path = install_dir / "opencode-desktop.exe"
    if exe_path.is_file():
        print(f"OpenCode Desktop already installed at {install_dir}")
        return 0

    installer = Path(os.environ.get("TEMP", str(Path.home() / "AppData/Local/Temp"))) / "opencode-desktop-setup.exe"
    try:
        print("Downloading OpenCode Desktop...")
        download(DOWNLOAD_URL, installer)
        subprocess.run(["taskkill", "/IM", "opencode-desktop.exe", "/F"], capture_output=True, check=False)
        time.sleep(1)
        print("Installing OpenCode Desktop...")
        result = subprocess.run([str(installer), "/S"], check=False)
        if result.returncode != 0:
            print(f"OpenCode Desktop installer exited with code {result.returncode}", file=sys.stderr)
            return result.returncode
        if not exe_path.is_file():
            print(f"Installation verification failed: {exe_path} not found", file=sys.stderr)
            return 1
        print("Installed OpenCode Desktop")
        return 0
    finally:
        installer.unlink(missing_ok=True)


if __name__ == "__main__":
    sys.exit(main())
