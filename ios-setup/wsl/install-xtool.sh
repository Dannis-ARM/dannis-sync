#!/usr/bin/env bash
# Install/update the WSL-side xtool setup (Podman wrapper around the official AppImage).
# Idempotent: safe to re-run. Set FORCE=1 to redownload the AppImage and rebuild the image.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SETUP_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
VERSION="${XTOOL_VERSION:-1.27.0}"
IMAGE="${XTOOL_IMAGE:-localhost/xtool:${VERSION}}"
APPIMAGE_URL="https://github.com/xtool-org/xtool/releases/download/${VERSION}/xtool-x86_64.AppImage"
DATA_DIR="$HOME/.local/share/xtool"
APPIMAGE="$DATA_DIR/xtool.AppImage"
LEGACY_APPIMAGE="$HOME/.local/bin/xtool.AppImage"
FORCE="${FORCE:-0}"

if ! command -v podman >/dev/null 2>&1; then
  echo "ERROR: podman not found. Install Podman first (e.g. sudo dnf install -y podman)." >&2
  exit 1
fi

echo "[1/4] Installing Podman registries.conf"
mkdir -p "$HOME/.config/containers"
if ! cmp -s "$SETUP_DIR/registries.conf" "$HOME/.config/containers/registries.conf"; then
  cp "$SETUP_DIR/registries.conf" "$HOME/.config/containers/registries.conf"
  echo "  updated ~/.config/containers/registries.conf"
else
  echo "  already up to date"
fi

echo "[2/4] Installing xtool AppImage ${VERSION}"
mkdir -p "$HOME/.local/bin" "$DATA_DIR"
if [ -f "$LEGACY_APPIMAGE" ] && [ ! -f "$APPIMAGE" ]; then
  mv "$LEGACY_APPIMAGE" "$APPIMAGE"
  echo "  migrated legacy AppImage from ~/.local/bin to ~/.local/share/xtool"
fi
if [ "$FORCE" = "1" ] || [ ! -f "$APPIMAGE" ]; then
  tmp="$(mktemp "$DATA_DIR/xtool.AppImage.XXXXXX")"
  trap 'rm -f "$tmp"' EXIT
  curl -fL "$APPIMAGE_URL" -o "$tmp"
  chmod +x "$tmp"
  mv "$tmp" "$APPIMAGE"
  trap - EXIT
  echo "  downloaded $APPIMAGE"
else
  echo "  already exists: $APPIMAGE (set FORCE=1 to redownload)"
fi
chmod +x "$APPIMAGE"

echo "[3/4] Building container image ${IMAGE}"
if [ "$FORCE" = "1" ] || ! podman image exists "$IMAGE"; then
  podman build -t "$IMAGE" -f "$SETUP_DIR/Containerfile" "$SETUP_DIR"
else
  echo "  image already exists (set FORCE=1 to rebuild)"
fi

echo "[4/4] Installing xtool launcher"
tmp_launcher="$(mktemp)"
sed "s|^IMAGE=.*|IMAGE=${IMAGE}|" "$SETUP_DIR/xtool" > "$tmp_launcher"
install -m 0755 "$tmp_launcher" "$HOME/.local/bin/xtool"
rm -f "$tmp_launcher"

echo
echo "Done. Verify with:"
echo "  xtool --version"
"$HOME/.local/bin/xtool" --version
