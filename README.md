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
- **Python** - uv package manager (official installer via bootstrap registry)
- **Node.js** - pnpm & bun (official installers via bootstrap registry)
- **PowerShell** - Latest PowerShell installation ([src/tools/pwsh/](src/tools/pwsh/))
- **Clash Verge** - Clash Verge Rev proxy client, version pinned in [src/versions.json](src/versions.json) under `"clash-verge"`; bootstrap also sets its mixed port to 7890, enables auto-launch, and frees the port if occupied. On a fresh machine with no proxy on 7890, bootstrap installs and configures Clash Verge first (the installer needs admin rights, so a UAC popup appears) and then prompts you to import your subscription link manually before retrying detection ([src/tools/clash-verge/](src/tools/clash-verge/))
- **Scoop** - Windows package manager (official installer via bootstrap registry)

Common Scoop apps (GitHub CLI, Windows Terminal, jq) are declared as a manifest in [src/versions.json](src/versions.json) under `scoop_apps` and installed in bulk via the bootstrap registry — no per-app wrapper scripts. Bitwarden Secrets Manager CLI is installed separately through Scoop and pinned by the `bws` version in the same file.

Clash Verge configuration checks the exact port value and auto-launch setting on reruns. When those settings already match, setup leaves port listeners alone and does not query TCP ownership. Scheduled tasks are queried by name; the 500ms shutdown wait only runs when setup attempts to stop a listener while changing configuration.

### 🤖 Agent & Skill Setup

- **User-Defined Skills** installs [user-authored skills and their scripts](src/agents/skills/user-defined) into `.codex/skills`, `.claude/skills` and `.agents/skills` under the user profile. The `opencode` skill supports explicit calls and automatic delegation. Bootstrap adds the global external-agent delegation section to `~/.codex/AGENTS.md` (references `opencode`) and `~/.config/opencode/AGENTS.md` (references `codex`) when absent. The `codex` skill supports Codex CLI / GPT-6.2 Sol delegation. The `create-readme` skill creates a project README.md from the workspace. The `ponytail` skill enables user-invoked lazy senior dev mode (`disable-model-invocation: true`).
- Claude Code CLI installation ([src/agents/claude/](src/agents/claude/))
- OpenCode Desktop, CLI (version pinned in [src/versions.json](src/versions.json) under `"opencode-cli"`), proxy environment for the background service via `opencode service set env`, and logon autostart via a Startup folder shortcut ([src/agents/opencode/](src/agents/opencode/)). The global `opencode.jsonc` is symlinked to [src/agents/opencode/configs/opencode.jsonc](src/agents/opencode/configs/opencode.jsonc) with existing configs backed up; machine-specific files (`service.json`, `auth.json`) are not synced. Plugins (`opencode-websearch`, `opencode-mobile-notifications@0.1.2`) are declared in that config and installed by OpenCode on startup; no separate plugin-add step runs during bootstrap. Regression check: `uv run pytest tests/test_opencode_config.py`
- **Codex Setup** — installs or updates Codex CLI using the [official Windows installer](https://learn.chatgpt.com/docs/codex/cli.md), deploys the desktop proxy launcher and configuration, seeds global AGENTS.md, and installs Matt Pocock skills ([src/agents/codex/setup-codex.ps1](src/agents/codex/setup-codex.ps1)). Bootstrap runs this unified setup automatically. The desktop app is installed separately.
- AGENTS.md documentation ([src/agents/AGENTS.md](src/agents/AGENTS.md))

Claude Code skills (tdd, handoff, etc.) are **project-scoped** assets. Bootstrap installs the `skills` CLI globally (version pinned in [src/versions.json](src/versions.json) under `"skills"`). Add skills per-project and commit the generated `skills-lock.json`:

```powershell
# In a project, add skills and lock them (writes .claude/skills + skills-lock.json)
skills add https://github.com/mattpocock/skills --skill tdd handoff diagnose -p -a claude-code -y

# On another machine / fresh clone, restore from the lock file
skills install
```

Manual CLI install (if not running bootstrap): `npm install -g skills@1.11.0`

OpenCode setup also installs all Matt Pocock skills globally using the pinned Skills CLI:

```powershell
skills add mattpocock/skills -a opencode -g -y
```

Bootstrap runs [OpenCode Skills setup](src/agents/opencode/setup_opencode_skills.py) after both OpenCode CLI and Skills CLI are available. Reruns check the local global skill inventory and skip installation when all tracked Matt Pocock skills have OpenCode links and their `SKILL.md` files. Missing skills or links trigger installation; inventory and installation failures fail this setup step. To explicitly update the source, run `python src/agents/opencode/setup_opencode_skills.py --force`. The flags select OpenCode, user-wide installation and non-interactive confirmation, as documented in the [official Skills CLI reference](https://github.com/vercel-labs/skills/blob/main/docs/commands.md#skills-add). See also [Matt Pocock's installation instructions](https://github.com/mattpocock/skills#installation-30-second-setup).

### 🛠️ Utilities
- **Proxy Toggle** - Clash proxy switch scripts ([src/utils/setproxy/](src/utils/setproxy/))
- **Windows Path** - Path management utilities ([src/utils/winpath/](src/utils/winpath/))
- **Windows Startup** - Startup folder management ([src/utils/winstartup/](src/utils/winstartup/))
- **ZIP Hasher** - File integrity checker ([src/utils/hasher_checker/](src/utils/hasher_checker/))
- **Bitwarden Secret Lookup** - bwsw utility ([src/utils/bwsw/](src/utils/bwsw/))

`bwsw` looks up Bitwarden Secrets Manager secrets by key and always returns a JSON object. Exact matches return all matching secrets; `--fuzzy` returns every case-insensitive substring match. Use `--project` with a project name to limit the lookup:

```powershell
bwsw get DATABASE_URL --project Development
bwsw get API --fuzzy --project Development
```

The JSON response includes a `matches` array with each secret's key, project ID and value. When `--project` is supplied, the matching project name is included too. Runtime errors also return JSON on standard output; a lookup with no matches exits with status 1.

### ⚙️ System Configurations
- Git configurations ([configs/git-configs/](configs/git-configs/)) — shared `.gitconfig` deployed to `~/.config/git-configs/.gitconfig` and included from `~/.gitconfig` by Windows bootstrap and WSL setup
- Unix-style configs (bashrc, tmux, vimrc) ([configs/unix-configs/](configs/unix-configs/))
- Vimium-C config ([configs/vimium-c.conf](configs/vimium-c.conf))

## Getting Started

The table ends with a separated **Overall** row: its status is `All successful`, `Partially successful`, or `Failed` based on component results. Disabled components are excluded; skipped dependencies count as unsuccessful. If there are no enabled components, it shows `Not run`. Its duration measures the full bootstrap run, including proxy detection, component setup, utility deployment, agent sync, VSCode sync and any interactive waiting, rather than the sum of component durations.

Bootstrap reports each **Component**, its **Status**, and **Duration**. `Installed` / `Already installed` describe software installation; `Configured` / `Already configured` distinguish applied changes from checks that require no changes. Duration includes checks and process startup: values below one second use milliseconds (`420ms`, or `<1ms` for tiny nonzero checks); longer steps use seconds (`1.2s`). Configuration scripts report `BOOTSTRAP_STATUS=configured` or `BOOTSTRAP_STATUS=already-configured`; multi-task components count as unchanged only when every task explicitly reports no changes. In verbose mode, non-marker script output is streamed live as it arrives. Long-running scripts can emit `BOOTSTRAP_STEP_START` / `BOOTSTRAP_STEP_DONE` / `BOOTSTRAP_STEP_FAILED` progress markers (when `BOOTSTRAP_STREAM=1`), which bootstrap renders as indented sub-steps with their own durations; the WSL provisioning phases use both separate Tasks and these sub-steps.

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
python src/run_bootstrap.py
```

#### Codex Setup and Desktop Proxy

Run the unified setup to install or update the standalone CLI, deploy proxy `config.json`, icon, shortcuts and HKCU Run autostart, merge proxy entries into `~/.codex/.env`, seed `~/.codex/AGENTS.md` from `src/agents/AGENTS.md` if missing, and install Matt Pocock skills. Existing launcher `config.json`, global `AGENTS.md` and user `config.toml` are preserved. No administrator rights are required.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File src/agents/codex/setup-codex.ps1
```

The setup first looks for an existing `codex` command on PATH and verifies it with `codex --version`, then falls back to the installer-managed visible binary or versioned binaries under `%LOCALAPPDATA%\OpenAI\Codex\bin`. Only when none is found does it download and run `https://chatgpt.com/codex/install.ps1` with the deployed proxy configuration. The official installer manages CLI installation and upgrades. Existing npm/bun installations are retained; open a new terminal and check `Get-Command codex` if PATH still selects an older installation. Process proxy variables are restored afterward. Custom `CODEX_HOME` is rejected because the desktop launcher uses `~/.codex`; `CODEX_INSTALL_DIR` is supported by the official installer.

Plugin setup runs `codex plugin marketplace add mattpocock/skills` and `codex plugin add mattpocock-skills@mattpocock`. Already registered/installed entries are accepted on reruns. If the installed CLI does not support `plugin add`, setup warns and skips plugins; other plugin errors fail setup. Proxy uninstall leaves the CLI, global instructions, plugins, marketplaces and `.env` in place.

Installer invocation regression check (no downloads or installation): `powershell -NoProfile -ExecutionPolicy Bypass -File tests/test_codex_setup.ps1`. This verifies proxy forwarding, paths containing spaces/apostrophes, and installer failures using the real invocation function. The setup invokes scripts directly in the current PowerShell process without encoded commands or nested PowerShell launches.

For proxy-only maintenance:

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
│   ├── tools/           # Development tools (pwsh, git, scoop, clash-verge, sqlite, dev-mode)
│   ├── utils/           # Helper utilities installed to ~/.bin
│   └── wsl/             # Rocky Linux 9 WSL provisioning (see docs/wsl-setup.md)
│       └── ios-setup/   # xtool Containerfile/launcher and optional USB device helpers
├── tests/               # Mirrors src/: agents/, bootstrap/, tools/, wsl/
├── pyproject.toml       # Project configuration
└── README.md           # This file
```

## Configuration Files

- **VSCode Settings**: [src/sync/vsc/vsc-configs/settings.json](src/sync/vsc/vsc-configs/settings.json)
- **VSCode Keybindings**: [src/sync/vsc/vsc-configs/keybindings.json](src/sync/vsc/vsc-configs/keybindings.json)
- **OpenCode Config**: [src/agents/opencode/configs/opencode.jsonc](src/agents/opencode/configs/opencode.jsonc)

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



