# WSL Setup Architecture

## Directory Structure

```
src/wsl/
├── wsl_common.py                 # Shared helpers (wsl.exe output decoding/queries, os-release check, .wslconfig merge, CHECKSUM parsing, memory sizing)
├── setup_wsl.py                  # Manual entrypoint composing the phases below
├── check_wsl_prereqs.py          # Windows build / WSL / Clash 7890 checks
├── configure_wslconfig.py        # Idempotent merge of %USERPROFILE%\.wslconfig + shutdown on change
├── install_rockylinux.py          # Import Rocky 9 WSL 2 image (checksum, os-release check, cleanup)
├── set_wsl_default.py            # Set default WSL distro
├── prepare_wsl.py                # Runs prerequisite/config/install/default-distro phases in one process with step markers
├── rockylinux_init.py            # Idempotent in-distro orchestration; stages assets via tar over stdin (no /mnt)
├── setup_wsl_opencode_autostart.py # Startup-folder batch booting WSL for opencode-serve
├── configure_opencode_firewall.py # Windows Firewall rule allowing TCP 4096 from the detected LAN subnet (Public)
├── ios-setup/                    # iOS toolchain setup: Swift/xtool scripts, Containerfile/launcher, verify.py, USB helpers
└── init-scripts/
    ├── common.py                 # Shared helpers (logging, run/run_user, proxy check, write_if_changed, version matching)
    ├── configure_wslconf.py      # Overwrite /etc/wsl.conf + podman shared mount systemd unit
    ├── create_user.py            # Create/converge default user (wheel + NOPASSWD sudo)
    ├── setup_clash.py            # Writes mirrored-only clashon/clashoff shell functions (127.0.0.1:7890) and bashrc source line
    ├── install_with_proxy.py     # Packages (incl. gh), Node.js 22, user npm prefix (~/.local), crond, timezone, shared mount and linger
    ├── install_uv.py             # Install pinned uv CLI for the target user
    ├── setup_dotfiles.py         # Apply repo dotfiles and deploy shared .gitconfig via include.path
    ├── install_opencode.py       # OpenCode CLI via official installer, bws + bwsw, opencode-serve unit + password fetched via bwsw
    ├── setup_opencode_config.py  # Deploy opencode.jsonc + AGENTS.md, install pinned skills CLI via npm, Matt Pocock skills and user-defined skills
    ├── run_init_steps.py         # Run staged post-wsl.conf steps in one WSL invocation, parallel within dependency stages
    └── verify.py                 # Exit-code based verification (systemd units, mount propagation, linger, versions, rootless podman bind mount)
```

## Flow

1. Prerequisites: `check_wsl_prereqs.py` checks Windows 11 22H2+ (build >= 22621),
   WSL availability and Clash listening on 127.0.0.1:7890
2. `configure_wslconfig.py`: merges `.wslconfig`
   (`instanceIdleTimeout=-1`, `memory` = RAM x 50% rounded up to whole GB, `swap` = memory x 25%
   rounded up to whole GB with 1GB minimum, `networkingMode=mirrored`, `autoProxy=true`,
   `autoMemoryReclaim=gradual`, `sparseVhd=true`); backs up the old file and runs `wsl --shutdown`
   only when the content changed
3. `install_rockylinux.py`
   - Checks whether the distro already exists before downloading
   - Downloads to `.part` with `curl --fail`, verifies `CHECKSUM`, imports with `--version 2`
   - Verifies `/etc/os-release` is Rocky Linux 9, then deletes the `.wsl` image
4. `set_wsl_default.py`: `wsl --set-default Rocky-9` sets Rocky 9 as the default WSL distro
5. `rockylinux_init.py`
   - Stages `init-scripts/`, dotfiles scripts, the shared `.gitconfig`, `opencode.jsonc`, `AGENTS.md` + delegation fragment, user-defined skills and `bwsw.py`
     as a tar stream piped to `wsl ... tar -xf -` (no `/mnt` usage)
   - `create_user.py` creates or updates the default user before configuring WSL
   - `configure_wslconf.py` (`[boot] systemd=true`, `[interop] appendWindowsPath=false`,
     `[user] default=<user>`, podman shared mount unit); terminates the distro only when `wsl.conf` changed
   - `setup_clash.py` -> `install_with_proxy.py` (packages + Node.js 22 via dnf module, user `npm config set prefix ~/.local`) -> `install_uv.py` -> `setup_dotfiles.py` -> `install_opencode.py` -> `setup_opencode_config.py` -> `ios-setup/install_swift.py` -> `ios-setup/install_xtool.py` (all run in one WSL invocation via `run_init_steps.py`, parallel within dependency stages)
   - `ios-setup/install_swift.py` installs the pinned Swift version from `src/versions.json` via `swiftly` into `~/.local/share/swiftly` (Rocky 9 uses the UBI9 toolchain), after installing the required `dnf` build dependencies
   - `ios-setup/install_xtool.py` downloads the pinned xtool AppImage, builds `localhost/xtool:<version>`
     from `src/wsl/ios-setup/Containerfile` and installs `src/wsl/ios-setup/xtool` as `~/.local/bin/xtool`; all
     network access goes through the mirrored proxy check in `common.py`
   - `install_opencode.py` installs OpenCode CLI with the official installer pinned to `src/versions.json` (`--version`, `--no-modify-path`), installs pinned `bws` (checksum-verified) and `bwsw` in WSL, and seeds `/etc/opencode/server.env` (`OPENCODE_PASSWORD`) via `bwsw get WSL_OPENCODE_SECRET` using `BWS_ACCESS_TOKEN` from the Windows environment; if unavailable, generates a random password and warns where to read it
   - `setup_opencode_config.py` deploys `opencode.jsonc` and `~/.config/opencode/AGENTS.md` (global AGENTS.md + OpenCode delegation fragment), installs the pinned skills CLI globally via npm, installs the Matt Pocock skills (`grilling`, `to-tickets`, `to-spec`, `implement`, `prototype`) globally for OpenCode, and copies the user-defined skills into `~/.agents/skills`
   - Configures `XDG_RUNTIME_DIR` in `~/.bashrc` and enables systemd linger for the default user
   - Verifies the default user launches as expected and runs `verify.py` as the target user, which checks `crond` / `opencode-serve` via `systemctl is-enabled --quiet` / `is-active --quiet`, mount propagation, linger, tool versions, and a rootless podman bind mount — all by exit code
   - Runs `ios-setup/verify.py` as the target user to check the selected Swift toolchain and xtool launcher/image state
   - Removes the staging directory
6. `setup_wsl_opencode_autostart.py`: writes the `WSL OpenCode.bat` Startup-folder batch that
   launches `src/agents/opencode/wsl_opencode_boot.py` under `pythonw.exe` at logon to boot
   WSL; with `instanceIdleTimeout=-1` in `.wslconfig`, WSL stays running and systemd keeps the
   enabled `opencode-serve` unit on 127.0.0.1:4096 reachable. Removes the legacy VBS wrapper
   and `WSL-OpenCode-Serve` scheduled task, and reports `already-configured` when nothing changed
7. `configure_opencode_firewall.py`: detects the current LAN subnet from the active
   physical adapter with an IPv4 default gateway and ensures the Windows Defender Firewall
   rule `OpenCode 4096 Public LAN` allows inbound TCP 4096 on the Public profile only from
   that subnet; prompts UAC when not elevated and keeps an existing matching rule

Bootstrap registers the phases above as separate Tasks so each prints its own status and
duration. Inside `rockylinux_init.py`, phases emit `BOOTSTRAP_STEP_*` markers (when
`BOOTSTRAP_STREAM=1`) that the bootstrap UI renders as timed sub-steps. `setup_wsl.py` composes
the same scripts for manual invocation.

## Constraints

- Rocky Linux 9 only: `/etc/os-release` (`ID=rocky`, `VERSION_ID=9*`) and WSL version 2 are verified before init
- WSL 2 only (`wsl --import --version 2`); default user `admin_dannis` with `wheel` and NOPASSWD sudo
- Mirrored networking only (Windows 11 22H2+, build >= 22621); no NAT fallback, proxy fixed at `127.0.0.1:7890`
- Swift is installed natively via swiftly (UBI9 build, works with Rocky 9 glibc 2.34); xtool still runs the AppImage in the Ubuntu 22.04 Podman container
- `/etc/wsl.conf` is fully owned by the repo (`systemd=true`, `interop enabled=true appendWindowsPath=false`, `default=<user>`)
- `crond` must be both enabled and active; systemd readiness accepts `running` or `degraded` (failed units are listed)

## Design Principles

- **Python**: all provisioning scripts, both Windows-side (`wsl_common.py`) and in-distro (`init-scripts/common.py`); Bash only for the generated user-shell `clashon`/`clashoff` functions and dotfile init scripts
- **Shared**: `wsl_common.py` and `init-scripts/common.py` hold the shared helpers
- **No `/mnt`**: assets travel over stdin; WSL downloads Node.js packages, OpenCode, bws and skills itself through the mirrored proxy
- **No PowerShell**: Windows-side logic uses Python + `wsl.exe`/`curl.exe`; no Windows-native COM/registry APIs are needed
- **Idempotent**: unchanged files are not rewritten and the distro is not restarted unnecessarily
- **Repo as source of truth**: dotfiles and `opencode.jsonc` are overwritten without backups; `.wslconfig` is merged and backed up on change
