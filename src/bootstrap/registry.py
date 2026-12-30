"""
Registry of all Software available for installation.

This is where you add new Software!
"""
import json
from pathlib import Path
from .models import Software, Task
from .precheck import (
    check_command,
    check_command_version,
    check_file,
    check_scoop,
    check_uninstall_app_version,
    ensure_scoop_bucket,
)


def get_project_root() -> Path:
    """Get the project root directory."""
    return Path(__file__).parent.parent.parent.resolve()


def _load_pinned_version(src_dir: Path, key: str) -> str | None:
    """Read a pinned version from src/versions.json, returning None on failure."""
    try:
        with open(src_dir / "versions.json", encoding="utf-8") as f:
            return json.load(f).get(key)
    except (OSError, json.JSONDecodeError):
        return None


def register_software() -> list[Software]:
    """
    Register all Software and their installation Tasks.

    TO ADD NEW SOFTWARE:
    1. Create your script(s) in the appropriate directory (sdk/, tools/, agents/)
    2. Add a new Software instance below
    3. Add it to the INSTALL_ORDER list

    Returns:
        List of all registered Software
    """
    project_root = get_project_root()
    src_dir = project_root / "src"

    # ------------------------------
    # Core Dependencies (install first)
    # ------------------------------

    scoop = Software(
        name="Scoop",
        description="Windows command-line package manager",
        pre_check=check_command("scoop"),
    ).add_task(Task(
        name="Install Scoop",
        command=[
            "powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command",
            "irm get.scoop.sh -Proxy $env:HTTPS_PROXY | iex",
        ],
    ))

    scoop_proxy = Software(
        name="Scoop Proxy",
        configuration=True,
        description="Persist detected proxy into scoop config",
    ).depends_on(scoop).add_task(Task(
        name="Configure Scoop proxy",
        script_path=src_dir / "tools" / "scoop" / "configure-scoop-proxy.py",
    ))

    git_config = Software(
        name="Git Config",
        configuration=True,
        description="Deploy shared .gitconfig and include it via include.path",
    ).add_task(Task(
        name="Deploy Git config",
        script_path=src_dir / "tools" / "git" / "setup-git-config.py",
    ))

    # ------------------------------
    # SDKs
    # ------------------------------

    java = Software(
        name="Java",
        description="Java Development Kit",
        pre_check=check_command("java"),
    ).add_task(Task(
        name="Install Java",
        script_path=src_dir / "sdk" / "java" / "install-java.py",
    ))

    python_uv = Software(
        name="Python (uv)",
        description="Python with uv package manager",
        pre_check=check_command("uv"),
    ).add_task(Task(
        name="Install uv",
        command=[
            "powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command",
            "irm https://astral.sh/uv/install.ps1 | iex",
        ],
    ))

    node_pnpm = Software(
        name="Node.js (pnpm)",
        description="Node.js with pnpm package manager",
        pre_check=check_command("pnpm"),
    ).add_task(Task(
        name="Install pnpm",
        command=[
            "powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command",
            "Set-Location $env:USERPROFILE; iwr https://get.pnpm.io/install.ps1 -UseBasicParsing | Invoke-Expression",
        ],
    ))

    node_bun = Software(
        name="Node.js (bun)",
        description="Node.js with Bun runtime",
        pre_check=check_command("bun"),
    ).add_task(Task(
        name="Install Bun",
        command=[
            "powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command",
            "Set-Location $env:USERPROFILE; irm bun.sh/install.ps1 | iex",
        ],
    ))

    # ------------------------------
    # Tools
    # ------------------------------

    powershell = Software(
        name="PowerShell",
        description="Latest PowerShell",
        pre_check=check_scoop("pwsh"),
    ).add_task(Task(
        name="Install PowerShell",
        script_path=src_dir / "tools" / "pwsh" / "install-pwsh.py",
    ))

    github_cli = Software(
        name="GitHub CLI",
        description="GitHub command-line tool",
        pre_check=check_scoop("gh"),
    ).add_task(Task(
        name="Install GitHub CLI",
        command=["scoop", "install", "gh"],
    ))

    windows_terminal = Software(
        name="Windows Terminal",
        description="Modern Windows terminal",
        pre_check=check_scoop("windows-terminal"),
    ).add_task(Task(
        name="Ensure extras bucket",
        action=ensure_scoop_bucket("extras"),
    )).add_task(Task(
        name="Install Windows Terminal",
        command=["scoop", "install", "windows-terminal"],
    ))

    jq = Software(
        name="jq",
        description="Lightweight and flexible command-line JSON processor",
        pre_check=check_command("jq"),
    ).add_task(Task(
        name="Install jq",
        command=["scoop", "install", "jq"],
    ))

    bws_version = _load_pinned_version(src_dir, "bws")
    bws = Software(
        name="Bitwarden Secrets Manager CLI",
        description="Bitwarden Secrets Manager command-line interface",
        pre_check=(
            check_command_version("bws", bws_version)
            if bws_version
            else check_scoop("bitwarden-secrets-manager-cli")
        ),
    ).add_task(Task(
        name="Install Bitwarden Secrets Manager CLI",
        command=[
            "scoop",
            "install",
            f"bitwarden-secrets-manager-cli@{bws_version}",
        ] if bws_version else ["scoop", "install", "bitwarden-secrets-manager-cli"],
    ))

    clash_verge_version = _load_pinned_version(src_dir, "clash-verge")
    clash_verge = Software(
        name="Clash Verge",
        description="Clash Verge Rev proxy client",
        pre_check=(
            check_uninstall_app_version("Clash Verge", clash_verge_version)
            if clash_verge_version
            else check_file(r"%ProgramFiles%\Clash Verge\clash-verge.exe")
        ),
    ).add_task(Task(
        name="Install Clash Verge",
        script_path=src_dir / "tools" / "clash-verge" / "install-clash-verge.ps1",
    ))

    clash_verge_config = Software(
        name="Clash Verge Config",
        configuration=True,
        description="Set Clash Verge mixed port to 7890 and enable auto-launch",
    ).depends_on(clash_verge).add_task(Task(
        name="Configure Clash Verge port",
        script_path=src_dir / "tools" / "clash-verge" / "configure-clash-verge.py",
    ))

    # ------------------------------
    # Agents
    # ------------------------------

    claude_cli = Software(
        name="Claude CLI",
        description="Anthropic Claude Code CLI",
        pre_check=check_command("claude"),
    ).add_task(Task(
        name="Install Claude CLI",
        command=[
            "powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command",
            "irm -Proxy $env:HTTPS_PROXY https://claude.ai/install.ps1 | iex",
        ],
    ))

    cc_switch = Software(
        name="CC Switch",
        description="Claude Code provider switcher",
    ).add_task(Task(
        name="Install CC Switch",
        script_path=src_dir / "agents" / "claude" / "install-cc-switch.py",
    ))

    # Claude Code skills themselves (tdd, handoff, etc.) are project-scoped
    # assets managed per-project via `skills-lock.json`, NOT installed by
    # bootstrap. Only the `skills` CLI itself is installed globally.
    skills_version = _load_pinned_version(src_dir, "skills")
    skills_cli = Software(
        name="Skills CLI",
        description="Agent skills CLI (skills add/install)",
        pre_check=(
            check_command_version("skills", skills_version)
            if skills_version
            else check_command("skills")
        ),
    ).depends_on(node_pnpm).add_task(Task(
        name="Install Skills CLI",
        command=["npm", "install", "-g", f"skills@{skills_version}" if skills_version else "skills"],
    ))

    claude_cfgs = Software(
        name="Claude Configs",
        configuration=True,
        description="Claude Code configs (statusline, notification hooks)",
    ).depends_on(claude_cli, jq).add_task(Task(
        name="Install Claude configs",
        script_path=src_dir / "agents" / "claude" / "install-cc-cfgs.py",
    ))

    opencode_desktop = Software(
        name="OpenCode Desktop",
        description="OpenCode desktop app",
        pre_check=check_file(r"%LOCALAPPDATA%\Programs\ai.opencode.desktop\opencode-desktop.exe"),
    ).add_task(Task(
        name="Install OpenCode Desktop",
        script_path=src_dir / "agents" / "opencode" / "install-opencode-desktop.py",
    ))

    opencode_cli_version = _load_pinned_version(src_dir, "opencode-cli")
    opencode_cli = Software(
        name="OpenCode CLI",
        description="OpenCode command-line interface",
        pre_check=(
            check_command_version("opencode", opencode_cli_version)
            if opencode_cli_version
            else check_command("opencode")
        ),
    ).depends_on(node_bun).add_task(Task(
        name="Install OpenCode CLI",
        script_path=src_dir / "agents" / "opencode" / "install-opencode-cli.py",
    ))

    opencode_config = Software(
        name="OpenCode Config",
        configuration=True,
        description="Symlink global OpenCode config to repository",
    ).depends_on(opencode_cli).add_task(Task(
        name="Link OpenCode config",
        script_path=src_dir / "agents" / "opencode" / "setup-opencode-config.py",
    ))

    opencode_proxy = Software(
        name="OpenCode Proxy",
        configuration=True,
        description="Proxy environment for the OpenCode background service",
    ).depends_on(opencode_cli).add_task(Task(
        name="Configure OpenCode proxy",
        script_path=src_dir / "agents" / "opencode" / "setup-opencode-proxy.py",
    ))

    opencode_autostart = Software(
        name="OpenCode Autostart",
        configuration=True,
        description="Start the OpenCode background service at Windows logon",
    ).depends_on(opencode_cli).add_task(Task(
        name="Configure OpenCode service autostart",
        script_path=src_dir / "agents" / "opencode" / "setup-opencode-autostart.ps1",
    ))

    opencode_skills = Software(
        name="OpenCode Skills",
        configuration=True,
        description="Global Matt Pocock skills for OpenCode",
    ).depends_on(opencode_cli, skills_cli).add_task(Task(
        name="Configure OpenCode skills",
        script_path=src_dir / "agents" / "opencode" / "setup-opencode-skills.py",
    ))

    user_defined_skills = Software(
        name="User-Defined Skills",
        configuration=True,
        description="Install user-authored skills for Codex, Claude Code and OpenCode",
    ).add_task(Task(
        name="Configure user-defined skills",
        script_path=src_dir / "agents" / "skills" / "setup-user-defined-skills.py",
    ))

    codex_setup = Software(
        name="Codex Setup",
        description="Codex CLI, proxy configuration and skills plugins",
        pre_check=check_command("codex"),
    ).add_task(Task(
        name="Set up Codex CLI, proxy and plugins",
        script_path=src_dir / "agents" / "codex" / "setup-codex.ps1",
    ))

    wsl_dir = project_root / "wsl-setup" / "rhel"
    wsl_rocky9 = Software(
        name="WSL Rocky 9",
        configuration=True,
        description="Provision Rocky Linux 9 WSL distro (idempotent, mirrored networking)",
    ).depends_on(clash_verge).add_task(Task(
        name="Check WSL prerequisites",
        script_path=wsl_dir / "check-wsl-prereqs.ps1",
    )).add_task(Task(
        name="Configure .wslconfig",
        script_path=wsl_dir / "setup-wslconfig.ps1",
    )).add_task(Task(
        name="Install Rocky 9 WSL image",
        script_path=wsl_dir / "install-rocklinux.ps1",
    )).add_task(Task(
        name="Set default WSL distro",
        script_path=wsl_dir / "set-wsl-default.ps1",
    )).add_task(Task(
        name="Initialize Rocky 9 WSL",
        script_path=wsl_dir / "init-wsl.ps1",
    )).add_task(Task(
        name="Configure WSL OpenCode autostart",
        script_path=wsl_dir / "setup-wsl-opencode-autostart.py",
    ))

    # ------------------------------
    # Installation Order
    # (Add your new Software here!)
    # ------------------------------

    INSTALL_ORDER = [
        scoop,
        scoop_proxy,
        git_config,
        # SDKs
        java,
        python_uv,
        node_pnpm,
        node_bun,
        # Tools
        powershell,
        github_cli,
        windows_terminal,
        jq,
        bws,
        clash_verge,
        clash_verge_config,
        # Agents
        claude_cli,
        cc_switch,
        skills_cli,
        claude_cfgs,
        opencode_desktop,
        opencode_cli,
        opencode_config,
        opencode_proxy,
        opencode_autostart,
        opencode_skills,
        codex_setup,
        user_defined_skills,
        wsl_rocky9,
    ]

    return INSTALL_ORDER

