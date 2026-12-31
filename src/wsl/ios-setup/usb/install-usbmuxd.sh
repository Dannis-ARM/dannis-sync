#!/usr/bin/env bash
# Optional: install usbmuxd in WSL so xtool can talk to a USB-connected iPad/iPhone.
# Only needed for `xtool devices/install/launch` or `xtool dev run`; NOT needed to build an IPA.
# Idempotent: safe to re-run.
set -euo pipefail

if ! command -v dnf >/dev/null 2>&1; then
  echo "ERROR: dnf not found. This script targets Rocky Linux 9 (WSL)." >&2
  exit 1
fi

if [ -f /usr/local/bin/clash-proxy.sh ]; then
  . /usr/local/bin/clash-proxy.sh
  clashon || { echo "ERROR: clashon failed; fix Clash/network and re-run." >&2; exit 1; }
fi

if ! dnf repolist enabled 2>/dev/null | grep -q '^epel'; then
  echo "ERROR: EPEL repository is not enabled; usbmuxd/libimobiledevice-utils come from EPEL." >&2
  echo "       Enable it first (e.g. sudo dnf install -y epel-release)." >&2
  exit 1
fi

if ! rpm -q usbmuxd libimobiledevice-utils >/dev/null 2>&1; then
  echo "[1/2] Installing usbmuxd and libimobiledevice-utils"
  sudo dnf install -y usbmuxd libimobiledevice-utils
else
  echo "[1/2] Packages already installed"
fi

echo "[2/2] Enabling and starting usbmuxd"
sudo systemctl enable --now usbmuxd

if systemctl is-active --quiet usbmuxd; then
  echo "usbmuxd is running"
else
  echo "ERROR: usbmuxd failed to start; check: systemctl status usbmuxd" >&2
  exit 1
fi

if [ -S /var/run/usbmuxd ]; then
  echo "socket present: /var/run/usbmuxd"
else
  echo "WARNING: /var/run/usbmuxd not found yet; it should appear after the first USB device is attached." >&2
fi

echo
echo "Done. After attaching the iPad from Windows, verify with:"
echo "  idevice_id -l"
echo "  xtool devices"
