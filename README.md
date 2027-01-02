# dannis-sync

Personal Windows development environment bootstrap, configuration sync, and WSL provisioning toolkit.

`dannis-sync` (also known as `vsc-sync`) automates a reproducible Windows setup: installing SDKs and tools, configuring agents and proxies, syncing VSCode settings, deploying CLI utilities, and provisioning Rocky Linux 9 under WSL with Podman and xtool.

## Features

| Area | What it covers |
|---|---|
| **Bootstrap** | Dependency-aware, idempotent, fail-soft installation of all Windows components |
| **SDKs & tools** | Java, Python (`uv`), Node.js (`pnpm`, `bun`), PowerShell, Scoop, GitHub CLI, Windows Terminal, `jq`, Bitwarden Secrets Manager CLI, Clash Verge |
| **Agents** | Claude Code, CC Switch, OpenCode (desktop, CLI, config, proxy, autostart, skills), Codex CLI + desktop proxy, user-defined skills |
| **WSL** | Rocky Linux 9 provisioning, mirrored networking, GitHub CLI, uv, OpenCode background service |
| **iOS toolchain** | Swift via swiftly and xtool AppImage in a rootless Podman container, optional USB device passthrough |
| **VSCode sync** | Symlinks `settings.json` and `keybindings.json` from the repository, backing up existing files |
| **Utilities** | Proxy toggle, Windows PATH, startup folder, scheduled tasks, ZIP hasher, `bwsw` secret lookup |
| **Configs** | Shared Git config, Unix shell configs, Vimium-C config, proxy routing rules |

## Quick Start

### Prerequisites

- Windows 10/11
- Python 3.10+
- Git
- [uv](https://docs.astral.sh/uv/) for dependency management
- A proxy listening on `127.0.0.1:7890` when installing network-dependent tools (Clash Verge is bootstrapped if missing)

### Install and bootstrap

```powershell
git clone <repository-url>
cd dannis-sync

# Install Python dependencies
uv sync --dev

# Run the full Windows bootstrap
python src/run_bootstrap.py

# Or via the batch shim
.\bootstrap.bat
```

Use `-v` / `--verbose` to stream subprocess output and debug logs:

```powershell
python src/run_bootstrap.py --verbose
```

> [!NOTE]
> Bootstrap is fail-soft: a failed component does not abort unrelated installations. Dependents of a failed component are marked `skipped`, and the final summary reports every outcome. The process exits non-zero if anything failed.

Bootstrap runs independent components concurrently on a dependency-aware scheduler (32 workers by default). Components that share mutable state (Scoop, user PATH, agent config files, UAC/firewall) are serialized with named resource locks while unrelated work continues in parallel. Override the worker count with `--jobs N` or `BOOTSTRAP_MAX_WORKERS=N`.

### Output and statuses

Bootstrap prints each component with its status and duration, plus an **Overall** row:

- `Installed` / `Already installed` for software installation
- `Configured` / `Already configured` for configuration changes
- `skipped` for components with unmet dependencies
- `disabled` for components excluded from the run

Configuration scripts report `BOOTSTRAP_STATUS=configured` or `BOOTSTRAP_STATUS=already-configured`. Multi-task components count as unchanged only when every task reports no changes. Long-running scripts can emit `BOOTSTRAP_STEP_START` / `BOOTSTRAP_STEP_DONE` / `BOOTSTRAP_STEP_FAILED` markers, rendered as timed sub-steps.

## Usage

### VSCode configuration sync

```powershell
# Symlink repository settings/keybindings into VSCode user config
uv run vsc-sync

# Or create custom symlinks
uv run vsc-sync --src /path/to/source --symlink /path/to/destination
```

Existing VSCode config files are backed up under the VSCode user `backups/` directory before being replaced.

### Codex setup and desktop proxy

Install or update Codex CLI, deploy the proxy launcher and config, seed global `AGENTS.md`, and install Matt Pocock skills:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File src/agents/codex/setup-codex.ps1
```

The setup uses the [official Windows installer](https://learn.chatgpt.com/docs/codex/cli.md), preserves existing `config.json`, `config.toml`, and `AGENTS.md`, and requires no administrator rights. The ChatGPT/Codex desktop app is installed separately.

Proxy-only maintenance:

```powershell
# Deploy launcher, shortcuts, autostart, and ~/.codex/.env proxy entries
powershell -ExecutionPolicy Bypass -File src/agents/codex/codex-proxy.ps1 install

# Launch through the configured proxy (-Restart replaces a running instance)
powershell -ExecutionPolicy Bypass -File "$env:LOCALAPPDATA\codex-proxy\codex-proxy.ps1" launch

# Inspect config, shortcuts, running instance, connections, .env, and startup task state
powershell -ExecutionPolicy Bypass -File "$env:LOCALAPPDATA\codex-proxy\codex-proxy.ps1" status

# Remove shortcuts and the deployed launcher (leaves ~/.codex/.env untouched)
powershell -ExecutionPolicy Bypass -File "$env:LOCALAPPDATA\codex-proxy\codex-proxy.ps1" uninstall
```

After install, disable the desktop app's own startup entry under **Settings > Apps > Startup** so only **ChatGPT (Proxy)** starts it.

### Agents and skills

- **Claude Code**: CLI installation plus `statusline` and notification hooks via [src/agents/claude/](src/agents/claude/).
- **OpenCode**: Desktop and CLI installation, repository-symlinked `opencode.jsonc`, background-service proxy configuration, fixed-port Windows service on `0.0.0.0:4097` with password synced from Bitwarden at logon, EasyTier firewall rule, and global Matt Pocock skills via [src/agents/opencode/](src/agents/opencode/).
- **User-defined skills**: installed from [src/agents/skills/user-defined/](src/agents/skills/user-defined/) into `.codex/skills`, `.claude/skills`, and `.agents/skills`.
- **Project-scoped skills**: use the `skills` CLI and commit `skills-lock.json`:

```powershell
skills add https://github.com/mattpocock/skills --skill grilling to-tickets to-spec implement prototype -p -a claude-code -y
skills install
```

To explicitly refresh OpenCode's global skills inventory:

```powershell
python src/agents/opencode/setup_opencode_skills.py --force
```

### WSL Rocky Linux 9

Provisioning is part of bootstrap (`WSL Rocky 9`) and can also be run manually:

```powershell
python src/wsl/setup_wsl.py
```

The setup verifies Windows/WSL prerequisites, configures `.wslconfig` for mirrored networking and memory sizing, imports the Rocky Linux 9 image, configures the default user, installs packages, uv, and OpenCode (including the Matt Pocock and user-defined skills), installs Swift via swiftly, and deploys xtool via Podman. In-distro steps run in a single WSL invocation and execute concurrently within dependency stages.

See [docs/wsl-setup.md](docs/wsl-setup.md) for architecture and [src/wsl/ios-setup/README.md](src/wsl/ios-setup/README.md) for xtool/Podman and optional USB device setup.

### Utilities

Utility scripts under [src/utils/](src/utils/) are flattened into `~/.bin` and added to the Windows user PATH:

- `clashon` / `clashoff` — proxy toggle for PowerShell, CMD, and shell sessions
- `winpath` — Windows PATH management
- `winstartup` — startup folder helpers
- `wintask` — scheduled task helpers
- `zip_hasher` — ZIP integrity checker
- `bwsw` — Bitwarden Secrets Manager lookup

`bwsw` always returns JSON with a `matches` array. Exact lookup returns all matching secrets; `--fuzzy` performs case-insensitive substring matching; `--project` restricts the search to a project:

```powershell
bwsw get DATABASE_URL --project Development
bwsw get API --fuzzy --project Development
```

Runtime errors are returned as JSON on stdout; no matches exits with status 1.

### System configurations

- **Git**: [configs/git-configs/.gitconfig](configs/git-configs/.gitconfig) deployed to `~/.config/git-configs/.gitconfig` and included from `~/.gitconfig` by both Windows bootstrap and WSL setup
- **Unix configs**: [configs/unix-configs/](configs/unix-configs/) for bash, tmux, and vim
- **Vimium-C**: [configs/vimium-c.conf](configs/vimium-c.conf)
- **Proxy configs**: maintained in the separate private `dannis-proxy-configs` repository

## Project Structure

```text
dannis-sync/
├── configs/              # Shared Git, Unix, and Vimium-C configs
├── docs/                 # Architecture, ADRs, and contributor docs
├── src/
│   ├── agents/           # Claude, Codex, OpenCode, and user-defined skills
│   ├── bootstrap/        # Orchestrator, models, pre-checks, proxy, registry, runner
│   ├── sdk/              # SDK installation scripts
│   ├── sync/vsc/         # VSCode config sync and settings
│   ├── tools/            # PowerShell, Git, Scoop, Clash Verge, SQLite, dev mode
│   ├── utils/            # CLI utilities installed to ~/.bin
│   ├── wsl/              # Rocky Linux 9 WSL provisioning
│   │   ├── init-scripts/ # In-distro Python provisioning and verification scripts
│   │   └── ios-setup/    # Swift/xtool setup scripts, Containerfile/launcher, verify and USB helpers
│   ├── run_bootstrap.py  # Windows bootstrap entry point
│   └── versions.json     # Pinned versions and proxy settings
├── tests/                # Mirrors src/: agents/, bootstrap/, tools/, wsl/
├── bootstrap.bat         # Batch shim for the bootstrap entry point
└── pyproject.toml        # Project metadata and tool configuration
```

## Version Pinning

[src/versions.json](src/versions.json) pins versions for tools installed outside Scoop, including `cc-switch`, `pwsh`, `skills`, `opencode-cli`, `swift`, `xtool`, `clash-verge`, `bws`, and `uv`. It also declares the Scoop app manifest (`gh`, `windows-terminal`, `jq`) and `proxy_ports` (default `7890`). Tools not listed there install from their official latest release or Scoop.

## Development

```powershell
# Install dependencies
uv sync --dev

# Run the full test suite
uv run pytest

# Run a specific test module
uv run pytest tests/agents/test_opencode_config.py

# Run the Codex setup regression check (no downloads)
powershell -NoProfile -ExecutionPolicy Bypass -File tests/agents/test_codex_setup.ps1
```

To add a new bootstrap component, see [docs/ADDING_NEW_TOOLS.md](docs/ADDING_NEW_TOOLS.md). Bootstrap behavior and design decisions are documented in [docs/adr/](docs/adr/).

## Documentation

- [WSL setup architecture](docs/wsl-setup.md)
- [Adding new tools](docs/ADDING_NEW_TOOLS.md)
- [iOS / xtool setup](src/wsl/ios-setup/README.md)
- [Domain glossary](GLOSSARY.md)
- [Agent guidelines](src/agents/AGENTS.md)
