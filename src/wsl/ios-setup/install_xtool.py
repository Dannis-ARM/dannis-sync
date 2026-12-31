#!/usr/bin/env python3
"""Install xtool for the target user: AppImage, Podman image and launcher."""

import hashlib
import os
import re
import sys
import tempfile
from pathlib import Path

from common import (
    check_root,
    chown_user,
    die,
    ensure_proxy,
    load_target_user,
    log,
    run,
    run_user,
    stage_dir,
    version_matches,
    write_text,
)


def install_appimage(user, version: str) -> None:
    data_dir = user.home / ".local" / "share" / "xtool"
    appimage = data_dir / "xtool.AppImage"
    version_file = data_dir / "xtool.version"
    installed = version_file.read_text(encoding="utf-8").strip() if version_file.is_file() else ""
    if appimage.is_file() and installed == version:
        log(f"xtool AppImage {version} already installed")
        return

    ensure_proxy()
    log(f"Downloading xtool {version} AppImage...")
    data_dir.mkdir(parents=True, exist_ok=True)
    chown_user(data_dir, user)
    url = f"https://github.com/xtool-org/xtool/releases/download/{version}/xtool-x86_64.AppImage"
    fd, tmp_name = tempfile.mkstemp(dir=data_dir, prefix="xtool.AppImage.")
    os.close(fd)
    tmp = Path(tmp_name)
    try:
        run(["curl", "-fsSL", "--retry", "3", "--retry-delay", "2", url, "-o", str(tmp)])
        tmp.chmod(0o755)
        chown_user(tmp, user)
        tmp.replace(appimage)
        write_text(version_file, f"{version}\n")
        chown_user(version_file, user)
    finally:
        tmp.unlink(missing_ok=True)
    log(f"Installed xtool AppImage {version}")


def build_image(user, containerfile: Path, image: str) -> None:
    label = "org.dannis.containerfile-sha"
    digest = hashlib.sha256(containerfile.read_bytes()).hexdigest()
    inspect = run_user(
        user, ["podman", "image", "inspect", "--format",
               '{{index .Config.Labels "%s"}}' % label, image],
        capture=True, check=False,
    )
    if inspect.returncode == 0 and (inspect.stdout or "").strip() == digest:
        log(f"Container image {image} already up to date")
        return
    ensure_proxy()
    log(f"Building container image {image}...")
    run_user(user, ["podman", "build", "--network=host", "--label", f"{label}={digest}",
                    "-t", image, "-f", str(containerfile), str(containerfile.parent)])


def install_launcher(user, launcher_src: Path, image: str) -> None:
    launcher = user.home / ".local" / "bin" / "xtool"
    desired = re.sub(r"^IMAGE=.*$", f"IMAGE={image}", launcher_src.read_text(encoding="utf-8"),
                     count=1, flags=re.MULTILINE)
    if (launcher.is_file() and not launcher.is_symlink()
            and launcher.read_text(encoding="utf-8") == desired):
        log("xtool launcher already up to date")
        return

    launcher.parent.mkdir(parents=True, exist_ok=True)
    chown_user(launcher.parent, user)
    if launcher.exists() or launcher.is_symlink():
        launcher.unlink()
    write_text(launcher, desired)
    launcher.chmod(0o755)
    chown_user(launcher, user)
    log(f"Installed xtool launcher at {launcher}")


def main() -> int:
    check_root()
    user = load_target_user()
    version = os.environ["XTOOL_VERSION"]
    image = f"localhost/xtool:{version}"
    containerfile = stage_dir() / "ios-setup" / "Containerfile"
    launcher_src = stage_dir() / "ios-setup" / "xtool"

    install_appimage(user, version)
    build_image(user, containerfile, image)
    install_launcher(user, launcher_src, image)

    launcher = user.home / ".local" / "bin" / "xtool"
    result = run_user(user, [str(launcher), "--version"], capture=True, check=False,
                      cwd=user.home)
    actual = (result.stdout or "").strip()
    if result.returncode != 0 or not version_matches(actual, version):
        die(f"xtool version mismatch (expected {version}, got '{actual or 'none'}')")
    log(f"xtool verified: {actual}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
