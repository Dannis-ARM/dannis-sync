# WSL Setup Architecture

## Directory Structure

```
wsl-setup/
└── rhel/
    ├── setup-wsl.ps1            # Manual entrypoint composing the phases below
    ├── check-wsl-prereqs.ps1    # Windows build / WSL / Clash 7890 checks
    ├── setup-wslconfig.ps1      # Applies .wslconfig with -Shutdown
    ├── configure-wslconfig.ps1  # Idempotent merge of %USERPROFILE%\.wslconfig (instanceIdleTimeout, memory/swap from RAM, mirrored, sparseVhd)
    ├── install-rocklinux.ps1    # Import Rocky 9 WSL 2 image (checksum, os-release check, cleanup)
    ├── set-wsl-default.ps1      # Set default WSL distro
    ├── init-wsl.ps1             # Run rockylinux-init.py with Python resolved from PATH
    ├── rockylinux-init.py       # Idempotent orchestration; stages assets via tar over stdin (no /mnt)
    ├── setup-wsl-opencode-autostart.py # Windows logon task booting WSL for opencode-serve (via wintask.py)
    └── init-scripts/
        ├── common.sh            # Shared helpers (logging, error handling, root check)
        ├── configure-wslconf.sh # Overwrite /etc/wsl.conf + podman shared mount systemd unit
        ├── create-user.sh       # Create/converge default user (wheel + NOPASSWD sudo)
        ├── setup-clash.sh       # Mirrored-only clashon/clashoff (127.0.0.1:7890)
        ├── install-with-proxy.sh# Packages, crond, timezone, shared mount verification
        ├── setup-dotfiles.sh    # Apply repo dotfiles and deploy shared .gitconfig via include.path
        ├── install-opencode.sh  # bun, OpenCode CLI, config, skills CLI, Matt Pocock skills, opencode-serve unit + persistent password env
        └── install-xtool.sh     # xtool AppImage, minimal Podman image (ubuntu:22.04), ~/.local/bin/xtool launcher; all via clashon
```

## Flow

1. Prerequisites: `check-wsl-prereqs.ps1` checks Windows 11 22H2+ (build >= 22621),
   WSL availability and Clash listening on port 7890
2. `setup-wslconfig.ps1` -> `configure-wslconfig.ps1 -Shutdown`: merges `.wslconfig`
   (`instanceIdleTimeout=-1`, `memory` = RAM x 50% rounded up to whole GB, `swap` = memory x 25%
   rounded up to whole GB with 1GB minimum, `networkingMode=mirrored`, `autoProxy=true`,
   `autoMemoryReclaim=gradual`, `sparseVhd=true`); backs up the old file and runs `wsl --shutdown`
   only when the content changed
3. `install-rocklinux.ps1`
   - Checks whether the distro already exists before downloading
   - Downloads to `.part` with `curl --fail`, verifies `CHECKSUM`, imports with `--version 2`
   - Verifies `/etc/os-release` is Rocky Linux 9, then deletes the `.wsl` image
4. `set-wsl-default.ps1`: `wsl --set-default Rocky-9` sets Rocky 9 as the default WSL distro
5. `init-wsl.ps1` -> `rockylinux-init.py`
   - Stages `init-scripts/`, dotfiles scripts, the shared `.gitconfig` and `opencode.jsonc`
     as a tar stream piped to `wsl ... tar -xf -` (no `/mnt` usage)
   - `create-user.sh` creates or updates the default user before configuring WSL
   - `configure-wslconf.sh` (`[boot] systemd=true`, `[interop] appendWindowsPath=false`,
     `[user] default=<user>`, podman shared mount unit); terminates the distro only when `wsl.conf` changed
   - `setup-clash.sh` -> `install-with-proxy.sh` -> `setup-dotfiles.sh` -> `install-opencode.sh` -> `install-xtool.sh`
   - `install-xtool.sh` downloads the pinned xtool AppImage, builds `localhost/xtool:<version>`
     from `ios-setup/Containerfile` and installs `ios-setup/xtool` as `~/.local/bin/xtool`; all
     network access goes through `clashon` (no registry mirrors), and a legacy mirror
     `~/.config/containers/registries.conf` is removed if present
   - Skips Matt Pocock skills installation when all listed entries are tracked by OpenCode and have a local `SKILL.md`
   - Seeds `/etc/opencode/server.env` (`OPENCODE_PASSWORD`) from the Windows `bwsw get WSL_OPENCODE_SECRET` secret; if unavailable, generates a random password and warns where to read it
   - Configures `XDG_RUNTIME_DIR` in `~/.bashrc` and enables systemd linger for the default user
   - Verifies default user, systemd, `crond`, root mount propagation, user linger, OpenCode CLI and skills CLI versions
   - Removes the staging directory
6. `setup-wsl-opencode-autostart.py`: ensures the `WSL-OpenCode-Serve` logon scheduled
   task via `src/utils/wintask/wintask.py` (hidden PowerShell 7 process running
   `wsl.exe -d <distro> --exec /bin/true`) to boot WSL at logon; with
   `instanceIdleTimeout=-1` in `.wslconfig`, WSL stays running and systemd keeps the
   enabled `opencode-serve` unit on 127.0.0.1:4096 reachable. Removes the legacy VBS
   wrapper and reports `already-configured` when the task already matches

Bootstrap registers the five phases above as separate Tasks so each prints its own status and
duration. Inside `rockylinux-init.py`, phases emit `BOOTSTRAP_STEP_*` markers (when
`BOOTSTRAP_STREAM=1`) that the bootstrap UI renders as timed sub-steps. `setup-wsl.ps1` composes
the same scripts for manual invocation.

## Constraints

- Rocky Linux 9 only: `/etc/os-release` (`ID=rocky`, `VERSION_ID=9*`) and WSL version 2 are verified before init
- WSL 2 only (`wsl --import --version 2`); default user `admin_dannis` with `wheel` and NOPASSWD sudo
- Mirrored networking only (Windows 11 22H2+, build >= 22621); no NAT fallback, proxy fixed at `127.0.0.1:7890`
- `/etc/wsl.conf` is fully owned by the repo (`systemd=true`, `interop enabled=true appendWindowsPath=false`, `default=<user>`)
- `crond` must be both enabled and active; systemd readiness accepts `running` or `degraded` (failed units are listed)

## Design Principles

- **Python**: orchestration only (distro checks, tar staging, invoking scripts)
- **Bash**: all in-distro logic lives in standalone `.sh` files
- **Shared**: `common.sh` is sourced by the other scripts
- **No `/mnt`**: assets travel over stdin; WSL downloads bun/OpenCode/skills itself through the mirrored proxy
- **Idempotent**: unchanged files are not rewritten and the distro is not restarted unnecessarily
- **Repo as source of truth**: dotfiles and `opencode.jsonc` are overwritten without backups; `.wslconfig` is merged and backed up on change
