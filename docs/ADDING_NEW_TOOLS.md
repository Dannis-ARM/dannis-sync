# Adding New Tools

This guide explains how to add new software/tools to the bootstrap process.

## Quick Start

### Step 1: Add your installation script

Create your script in the appropriate directory:
- `src/sdk/<your-tool>/` - For SDKs (Java, Python, Node.js, etc.)
- `src/tools/<your-tool>/` - For tools (PowerShell, GitHub CLI, etc.)
- `src/agents/<your-tool>/` - For agents/CLI tools

Prefer Python (`.py`) for script logic; use PowerShell only for Windows-native
integration and Batch only for session environment variables or shims. For a
single install command, use `Task(command=[...])` instead of a script file.

Example:
```
src/tools/my-new-tool/
└── install_my_new_tool.py
```

### Step 2: Register the Software

Edit `src/bootstrap/registry.py`:

```python
# 1. Define your Software somewhere in the file
my_new_tool = Software(
    name="My New Tool",
    description="What it does",
).add_task(Task(
    name="Install My New Tool",
    script_path=src_dir / "tools" / "my-new-tool" / "install_my_new_tool.py",
))

# 2. Add it to the INSTALL_ORDER list at the end
INSTALL_ORDER = [
    # ... existing tools ...
    my_new_tool,  # <-- Add this line
]
```

### Step 3: You're done!

Run the bootstrap:
```powershell
python src/run_bootstrap.py
```

## Dependency Management

Bootstrap runs independent Software concurrently, so ordering must be declared explicitly instead of relying on position in `INSTALL_ORDER`. If your tool depends on another tool being installed first:

```python
my_new_tool = Software(
    name="My New Tool",
    description="Depends on Scoop",
).depends_on(scoop)  # <-- pass the Software object
 .add_task(Task(...))
```

## Shared Resources

If your tool runs a command or mutates state that another component also touches, declare a named resource lock instead of adding a fake dependency. Software-level `resources` are held for the whole component; `Task(resources=(...))` locks only that task.

```python
my_new_tool = Software(
    name="My New Tool",
    resources=("scoop",),  # serialized with other scoop users
).add_task(Task(
    name="Request elevation",
    script_path=...,
    resources=("uac",),  # task-level lock
))
```

Existing lock names: `scoop` (Scoop installs/config), `user-path` (Windows user PATH writes), `agent-config` (`.codex`/agent rule files), `firewall` and `uac` (elevated Windows changes). Do not hold a lock while downloading or doing other slow work unless the shared state truly requires it.

## Multiple Tasks

A single Software can have multiple installation tasks:

```python
my_new_tool = Software(
    name="My New Tool",
    description="Multi-step install",
).add_task(Task(
    name="Step 1: Install base",
    script_path=src_dir / "tools" / "my-new-tool" / "step1.py",
)).add_task(Task(
    name="Step 2: Configure",
    script_path=src_dir / "tools" / "my-new-tool" / "step2.py",
))
```

