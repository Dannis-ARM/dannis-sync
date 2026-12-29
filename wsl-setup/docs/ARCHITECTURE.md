# WSL Setup Architecture

## Directory Structure

```
wsl-setup/
└── rhel/
    ├── setup-wsl.ps1            # Entrypoint (bootstrap + manual): precheck -> .wslconfig -> import -> set-default -> init
    ├── configure-wslconfig.ps1  # Idempotent merge of %USERPROFILE%\.wslconfig (memory/swap/mirrored/sparseVhd)
    ├── install-rocklinux.ps1    # Import Rocky 9 WSL 2 image (checksum, os-release check, cleanup)
    ├── rockylinux-init.py       # Idempotent orchestration; stages assets via tar over stdin (no /mnt)
    └── init-scirpts/
        ├── common.sh            # Shared helpers (logging, error handling, root check)
        ├── configure-wslconf.sh # Overwrite /etc/wsl.conf + podman shared mount systemd unit
        ├── create-user.sh       # Create/converge default user (wheel + NOPASSWD sudo)
        ├── setup-clash.sh       # Mirrored-only clashon/clashoff (127.0.0.1:7890)
        ├── install-with-proxy.sh# Packages, crond, timezone, shared mount verification
        ├── setup-dotfiles.sh    # Apply repo dotfiles scripts as target user
        └── install-opencode.sh  # bun, OpenCode CLI, config, skills CLI and Matt Pocock skills
```

## Flow

1. `setup-wsl.ps1` (also registered as the `WSL Rocky 9` bootstrap component)
   - Pre-check: Windows 11 22H2+ (build >= 22621), WSL available, Clash listening on port 7890
   - `configure-wslconfig.ps1 -Shutdown`: merges `.wslconfig`, runs `wsl --shutdown` only when changed
2. `install-rocklinux.ps1`
   - Checks whether the distro already exists before downloading
   - Downloads to `.part` with `curl --fail`, verifies `CHECKSUM`, imports with `--version 2`
   - Verifies `/etc/os-release` is Rocky Linux 9, then deletes the `.wsl` image
3. `wsl --set-default Rocky-9` sets Rocky 9 as the default WSL distro
4. `rockylinux-init.py`
   - Stages `init-scirpts/`, dotfiles scripts and `opencode.jsonc` as a tar stream piped to
     `wsl ... tar -xf -` (no `/mnt` usage)
   - `configure-wslconf.sh` (`[boot] systemd=true`, `[interop] appendWindowsPath=false`,
     `[user] default=<user>`, podman shared mount unit); terminates the distro only when `wsl.conf` changed
   - `create-user.sh` -> `setup-clash.sh` -> `install-with-proxy.sh` -> `setup-dotfiles.sh` -> `install-opencode.sh`
   - Verifies default user, systemd, `crond`, root mount propagation, OpenCode CLI and skills CLI versions
   - Removes the staging directory

## Design Principles

- **Python**: orchestration only (distro checks, tar staging, invoking scripts)
- **Bash**: all in-distro logic lives in standalone `.sh` files
- **Shared**: `common.sh` is sourced by the other scripts
- **No `/mnt`**: assets travel over stdin; WSL downloads bun/OpenCode/skills itself through the mirrored proxy
- **Idempotent**: unchanged files are not rewritten and the distro is not restarted unnecessarily
