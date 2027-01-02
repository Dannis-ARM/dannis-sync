#!/usr/bin/env python3
"""Import the Rocky Linux 9 WSL 2 image (checksum, os-release check, cleanup)."""
import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

from wsl_common import (
    DEFAULT_DISTRO,
    checksum_url,
    fetch_text,
    list_distros_verbose,
    parse_checksum,
    verify_rocky9,
    verify_wsl2,
)

DEFAULT_IMAGE_URL = (
    "https://dl.rockylinux.org/pub/rocky/9/images/x86_64/"
    "Rocky-9-WSL-Base.latest.x86_64.wsl"
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download_image(url: str, part_path: Path) -> None:
    curl = shutil.which("curl")
    if curl:
        result = subprocess.run(
            [curl, "--fail", "--location", "--retry", "3", "--output", str(part_path), url],
            check=False,
        )
        if result.returncode != 0:
            part_path.unlink(missing_ok=True)
            raise RuntimeError(f"Download failed with exit code {result.returncode}")
    else:
        urllib.request.urlretrieve(url, part_path)


def main(argv=None) -> int:
    local_app_data = Path(
        os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local"
    )
    parser = argparse.ArgumentParser(description="Import Rocky Linux 9 WSL 2 image.")
    parser.add_argument("--distro-name", default=DEFAULT_DISTRO)
    parser.add_argument("--install-dir", type=Path)
    parser.add_argument("--download-dir", type=Path, default=local_app_data / "WSL")
    parser.add_argument("--image-url", default=DEFAULT_IMAGE_URL)
    args = parser.parse_args(argv)
    install_dir = args.install_dir or (local_app_data / "WSL" / args.distro_name)
    download_dir: Path = args.download_dir

    try:
        version = next(
            (v for name, _state, v, _default in list_distros_verbose()
             if name == args.distro_name),
            None,
        )
        if version is not None:
            if version != 2:
                raise RuntimeError(
                    f"'{args.distro_name}' is not WSL 2 (version={version})"
                )
            rocky_version = verify_rocky9(args.distro_name)
            print(f"Distro '{args.distro_name}' already exists "
                  f"(Rocky {rocky_version}, WSL 2).")
            print("BOOTSTRAP_STATUS=already-configured")
            return 0
    except RuntimeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    image_name = args.image_url.rsplit("/", 1)[-1]
    image_path = download_dir / image_name
    download_dir.mkdir(parents=True, exist_ok=True)
    install_dir.mkdir(parents=True, exist_ok=True)

    if not image_path.is_file():
        part_path = image_path.with_name(f"{image_name}.part")
        part_path.unlink(missing_ok=True)
        print(f"Downloading {image_name}...")
        try:
            download_image(args.image_url, part_path)
        except (OSError, RuntimeError, urllib.error.URLError) as exc:
            part_path.unlink(missing_ok=True)
            print(f"error: {exc}", file=sys.stderr)
            return 1

        checksum_text = fetch_text(checksum_url(args.image_url))
        expected = parse_checksum(checksum_text or "", image_name)
        if expected:
            actual = sha256_file(part_path)
            if actual != expected:
                part_path.unlink(missing_ok=True)
                print(f"error: Checksum mismatch for {image_name} "
                      f"(expected {expected}, got {actual})", file=sys.stderr)
                return 1
            print(f"Checksum verified: {image_name}")
        else:
            print(f"warning: No CHECKSUM entry for {image_name}; skipping verification")
        part_path.replace(image_path)

    print(f"Importing {args.distro_name} (WSL 2)...")
    result = subprocess.run(
        ["wsl", "--import", args.distro_name, str(install_dir), str(image_path),
         "--version", "2"],
        check=False,
    )
    if result.returncode != 0:
        print(f"error: Failed to import distro (exit code {result.returncode})",
              file=sys.stderr)
        return 1

    try:
        rocky_version = verify_rocky9(args.distro_name)
        verify_wsl2(args.distro_name)
    except RuntimeError as exc:
        print(f"warning: Post-import verification failed: {exc}. "
              f".wsl image kept at {image_path}", file=sys.stderr)
        return 1

    image_path.unlink(missing_ok=True)
    print(f"Imported Rocky {rocky_version} as '{args.distro_name}' (WSL 2).")
    print(f"Removed cached image: {image_path}")
    print(f"Next step: python src/wsl/rockylinux_init.py -d {args.distro_name}")
    subprocess.run(["wsl", "--list", "--verbose"], check=False)
    print("BOOTSTRAP_STATUS=configured")
    return 0


if __name__ == "__main__":
    sys.exit(main())
