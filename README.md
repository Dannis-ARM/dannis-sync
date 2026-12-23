# dannis-sync

> Automated VSCode configuration management and Windows development environment setup tool

## Overview

`dannis-sync` (also known as `vsc-sync`) is a personal development environment automation toolkit designed to streamline the setup and synchronization of development tools, configurations, and SDKs on Windows systems.

## Features

### 🔄 VSCode Configuration Sync
- Creates symbolic links for VSCode `settings.json` and `keybindings.json`
- Automatic backup of existing configurations
- Synchronization between repository and local VSCode user settings
- Located in [src/sync/vsc/vsc-configs/](src/sync/vsc/vsc-configs/)

### 📦 SDK & Tool Installation
Automated installation scripts for:
- **Java** - JDK setup ([src/sdk/java/](src/sdk/java/))
- **Python** - uv package manager ([src/sdk/python/](src/sdk/python/))
- **Node.js** - pnpm & bun ([src/sdk/node/](src/sdk/node/))
- **PowerShell** - Latest PowerShell installation ([src/tools/pwsh/](src/tools/pwsh/))
- **Clash Verge** - Clash Verge Rev proxy client, version pinned in [src/versions.json](src/versions.json) under `"clash-verge"`; bootstrap also sets its mixed port to 7890, enables auto-launch, and frees the port if occupied. On a fresh machine with no proxy on 7890, bootstrap installs and configures Clash Verge first (the installer needs admin rights, so a UAC popup appears) and then prompts you to import your subscription link manually before retrying detection ([src/tools/clash-verge/](src/tools/clash-verge/))
- **Scoop** - Windows package manager ([src/install-scoop.ps1](src/install-scoop.ps1))

Common Scoop apps (GitHub CLI, Windows Terminal, jq) are declared as a manifest in [src/versions.json](src/versions.json) under `scoop_apps` and installed in bulk via the bootstrap registry — no per-app wrapper scripts.

### 🤖 Agent & Skill Setup
- Claude Code CLI installation ([src/agents/claude/](src/agents/claude/))
- OpenCode Desktop, CLI (version pinned in [src/versions.json](src/versions.json) under `"opencode-cli"`), the `opencode-websearch` plugin, proxy environment for the background service via `opencode service set env`, and logon autostart via a Startup folder shortcut ([src/agents/opencode/](src/agents/opencode/))
- **Codex Desktop Proxy** — per-app proxy launcher for the ChatGPT/Codex desktop app ([src/agents/codex/](src/agents/codex/)). Launches `chatgpt-desktop.exe` with a process-scoped proxy environment and `--proxy-server`, merges `HTTP_PROXY/HTTPS_PROXY/ALL_PROXY/NO_PROXY` into `%USERPROFILE%\.codex\.env`, copies the bundled ChatGPT/Codex icon (`src/agents/codex/chatgpt.ico`), deploys Start Menu / Desktop shortcuts named `ChatGPT (Proxy)`, and registers autostart as an `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` value visible in Settings > Apps > Startup, without enabling the Windows system proxy. Config lives in [src/agents/codex/config.json](src/agents/codex/config.json); bootstrap runs `install` automatically
- AGENTS.md documentation ([src/agents/AGENTS.md](src/agents/AGENTS.md))

Claude Code skills (tdd, handoff, etc.) are **project-scoped** assets. Bootstrap installs the `skills` CLI globally (version pinned in [src/versions.json](src/versions.json) under `"skills"`). Add skills per-project and commit the generated `skills-lock.json`:

```powershell
# In a project, add skills and lock them (writes .claude/skills + skills-lock.json)
skills add https://github.com/mattpocock/skills --skill tdd handoff diagnose -p -a claude-code -y

# On another machine / fresh clone, restore from the lock file
skills install
```

Manual CLI install (if not running bootstrap): `npm install -g skills@1.11.0`

### 🛠️ Utilities
- **Proxy Toggle** - Clash proxy switch scripts ([src/utils/setproxy/](src/utils/setproxy/))
- **Windows Path** - Path management utilities ([src/utils/winpath/](src/utils/winpath/))
- **Windows Startup** - Startup folder management ([src/utils/winstartup/](src/utils/winstartup/))
- **ZIP Hasher** - File integrity checker ([src/utils/hasher_checker/](src/utils/hasher_checker/))
- **Bitwarden Switch** - bwsw utility ([src/utils/bwsw/](src/utils/bwsw/))

### ⚙️ System Configurations
- Git configurations ([configs/git-configs/](configs/git-configs/))
- Unix-style configs (bashrc, tmux, vimrc) ([configs/unix-configs/](configs/unix-configs/))
- Vimium-C config ([configs/vimium-c.conf](configs/vimium-c.conf))

## Getting Started

### Prerequisites
- Python 3.10+
- Windows 10/11
- Git (for repository operations)

### Installation

```powershell
# Clone the repository
git clone <repository-url>
cd dannis-sync

# Set up virtual environment (optional)
python -m venv .venv
.venv\Scripts\Activate

# Install dependencies with uv
uv sync
```

### Usage

#### VSCode Configuration Sync
```powershell
# Create symbolic links for VSCode settings
uv run vsc-sync

# Or create custom symbolic links
uv run vsc-sync --src /path/to/source --symlink /path/to/destination
```

#### Full Environment Bootstrap
```powershell
# Run the Windows bootstrap script (may require Admin privileges)
python src/win-bootstrap.py
```

#### Codex Desktop Proxy
```powershell
# Deploy launcher, Start Menu / Desktop shortcuts, HKCU Run autostart, and ~/.codex/.env proxy entries (idempotent, no admin)
powershell -ExecutionPolicy Bypass -File src/agents/codex/codex-proxy.ps1 install

# Launch through the configured proxy (use -Restart to replace a running instance)
powershell -ExecutionPolicy Bypass -File "$env:LOCALAPPDATA\codex-proxy\codex-proxy.ps1" launch

# Inspect config, shortcuts, running instance, connections, .env, startup task state
powershell -ExecutionPolicy Bypass -File "$env:LOCALAPPDATA\codex-proxy\codex-proxy.ps1" status

# Remove shortcuts and the deployed launcher (leaves ~/.codex/.env untouched)
powershell -ExecutionPolicy Bypass -File "$env:LOCALAPPDATA\codex-proxy\codex-proxy.ps1" uninstall

# After install: disable the app's own startup task under Settings > Apps > Startup
# (or Task Manager > Startup apps) so only "ChatGPT (Proxy)" starts it.
```

## Project Structure

```
dannis-sync/
├── configs/              # Configuration files
│   ├── git-configs/     # Git configurations
│   └── unix-configs/    # Unix-style configs
├── src/
│   ├── agents/          # Claude Code agents & skills
│   ├── sdk/             # SDK installation scripts
│   ├── sync/            # Synchronization utilities
│   │   └── vsc/         # VSCode config sync & settings
│   ├── tools/           # Development tools
│   └── utils/           # Helper utilities
├── pyproject.toml       # Project configuration
└── README.md           # This file
```

## Configuration Files

- **VSCode Settings**: [src/sync/vsc/vsc-configs/settings.json](src/sync/vsc/vsc-configs/settings.json)
- **VSCode Keybindings**: [src/sync/vsc/vsc-configs/keybindings.json](src/sync/vsc/vsc-configs/keybindings.json)

## Development

This project uses **uv** for dependency management and **pytest** for testing.

```powershell
# Install dev dependencies
uv sync --dev

# Run tests
uv run pytest
```

## License

MIT License - see [LICENSE](LICENSE) for details.

## Skills Usage
- https://github.com/mattpocock/skills



