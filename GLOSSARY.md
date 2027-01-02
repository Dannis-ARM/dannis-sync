# Context

> Domain glossary for dannis-sync

## Terms

### Software
A single software/tool to be installed (e.g., Java, Python, GitHub CLI, PowerShell, etc.). Each Software has zero or more dependencies on other Software.

### Task
A single installation step that executes a script (`.ps1`, `.bat`, or `.cmd`). A Software may consist of one or more Tasks.

### Pre-check
A lightweight check that runs in Python **before** spawning any external processes. Returns `True` if the Software is already installed (skip execution), `False` otherwise. Avoids expensive PowerShell startup overhead for already-installed Software.

### Dependency
A relationship where one Software requires another Software to be installed first. The scheduler runs independent Software concurrently and only waits on declared dependencies.

### Resource lock
A named mutex declared on a Software or Task (`scoop`, `user-path`, `agent-config`, `firewall`, `uac`) that serializes components touching the same mutable external state.

### Bootstrap
The orchestrator that manages the entire installation flow, respecting dependency order.

### Utils
Independent utility scripts that are deployed to `~/.bin` directory and added to PATH.

### VSCode Sync
(Not to be modified) Module for synchronizing VSCode configurations (`settings.json`, `keybindings.json`) via symbolic links.

### OpenCode Config Sync
Symlinks the global `opencode.jsonc` to `src/agents/opencode/configs/opencode.jsonc` so shared settings stay in the repository. Machine-specific files (`service.json`, `auth.json`) are excluded.

