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
        resources=("scoop", "user-path"),
    ).add_task(Task(
        name="Install Scoop",
        command=[
            "powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command",
            "irm get.scoop.sh -Proxy $env:HTTPS_PROXY | iex",
        ],
    )).add_task(Task(
        name="Configure Scoop proxy",
        script_path=src_dir / "tools" / "scoop" / "configure_scoop_proxy.py",
        always_run=True,
    ))

    git_config = Software(
        name="Git Config",
        configuration=True,
        description="Deploy shared .gitconfig and include it via include.path",
    ).add_task(Task(
        name="Deploy Git config",
        script_path=src_dir / "tools" / "git" / "setup_git_config.py",
    ))

    # ------------------------------
    # SDKs
    # ------------------------------

    java = Software(
        name="Java",
        description="Java Development Kit",
        pre_check=check_command("java"),
        resources=("scoop",),
    ).depends_on(scoop).add_task(Task(
        name="Install Java",
        script_path=src_dir / "sdk" / "java" / "install_java.py",
    ))

    python_uv = Software(
        name="Python (uv)",
        description="Python with uv package manager",
        pre_check=check_command("uv"),
        resources=("user-path",),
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
        resources=("user-path",),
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
        resources=("user-path",),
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
        resources=("scoop",),
    ).depends_on(scoop).add_task(Task(
        name="Install PowerShell",
        script_path=src_dir / "tools" / "pwsh" / "install_pwsh.py",
    ))

    github_cli = Software(
        name="GitHub CLI",
        description="GitHub command-line tool",
        pre_check=check_scoop("gh"),
        resources=("scoop",),
    ).depends_on(scoop).add_task(Task(
        name="Install GitHub CLI",
        command=["scoop", "install", "gh"],
    ))

    windows_terminal = Software(
        name="Windows Terminal",
        description="Modern Windows terminal",
        pre_check=check_scoop("windows-terminal"),
        resources=("scoop",),
    ).depends_on(scoop).add_task(Task(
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
        resources=("scoop",),
    ).depends_on(scoop).add_task(Task(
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
        resources=("scoop",),
    ).depends_on(scoop).add_task(Task(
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
        resources=("uac",),
    )).add_task(Task(
        name="Configure Clash Verge port",
        script_path=src_dir / "tools" / "clash-verge" / "configure_clash_verge.py",
        always_run=True,
    ))

    # ------------------------------
    # Agents
    # ------------------------------

    claude_cli = Software(
        name="Claude CLI",
        description="Anthropic Claude Code CLI",
        pre_check=check_command("claude"),
        resources=("user-path",),
    ).depends_on(jq).add_task(Task(
        name="Install Claude CLI",
        command=[
            "powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command",
            "irm -Proxy $env:HTTPS_PROXY https://claude.ai/install.ps1 | iex",
        ],
    )).add_task(Task(
        name="Install Claude configs",
        script_path=src_dir / "agents" / "claude" / "install_cc_cfgs.py",
        always_run=True,
    ))

    cc_switch = Software(
        name="CC Switch",
        description="Claude Code provider switcher",
    ).add_task(Task(
        name="Install CC Switch",
        script_path=src_dir / "agents" / "claude" / "install_cc_switch.py",
    ))

    # Claude Code skills themselves are project-scoped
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

    opencode_desktop = Software(
        name="OpenCode Desktop",
        description="OpenCode desktop app",
        pre_check=check_file(r"%LOCALAPPDATA%\Programs\ai.opencode.desktop\opencode-desktop.exe"),
    ).add_task(Task(
        name="Install OpenCode Desktop",
        script_path=src_dir / "agents" / "opencode" / "install_opencode_desktop.py",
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
    ).depends_on(node_bun, skills_cli).add_task(Task(
        name="Install OpenCode CLI",
        script_path=src_dir / "agents" / "opencode" / "install_opencode_cli.py",
    )).add_task(Task(
        name="Link OpenCode config",
        script_path=src_dir / "agents" / "opencode" / "setup_opencode_config.py",
        always_run=True,
    )).add_task(Task(
        name="Configure OpenCode proxy",
        script_path=src_dir / "agents" / "opencode" / "setup_opencode_proxy.py",
        always_run=True,
    )).add_task(Task(
        name="Configure Windows OpenCode service autostart",
        script_path=src_dir / "agents" / "opencode" / "setup_windows_opencode_service.py",
        always_run=True,
    )).add_task(Task(
        name="Apply Windows OpenCode service config",
        script_path=src_dir / "agents" / "opencode" / "windows_opencode_service.py",
        always_run=True,
    )).add_task(Task(
        name="Allow OpenCode 4097 from EasyTier in Windows Firewall",
        script_path=src_dir / "agents" / "opencode" / "configure_opencode_firewall.py",
        resources=("firewall", "uac"),
    )).add_task(Task(
        name="Configure OpenCode skills",
        script_path=src_dir / "agents" / "opencode" / "setup_opencode_skills.py",
        always_run=True,
    ))

    user_defined_skills = Software(
        name="User-Defined Skills",
        configuration=True,
        description="Install user-authored skills for Codex, Claude Code and OpenCode",
        resources=("agent-config",),
    ).add_task(Task(
        name="Configure user-defined skills",
        script_path=src_dir / "agents" / "skills" / "setup_user_defined_skills.py",
    ))

    codex_setup = Software(
        name="Codex Setup",
        description="Codex CLI, proxy configuration and skills plugins",
        pre_check=check_command("codex"),
        resources=("agent-config", "user-path"),
    ).add_task(Task(
        name="Set up Codex CLI, proxy and plugins",
        script_path=src_dir / "agents" / "codex" / "setup-codex.ps1",
    ))

    agent_rules = Software(
        name="Agent Rules",
        configuration=True,
        description="Sync global AGENTS.md to Claude Code, OpenCode and Codex",
        resources=("agent-config",),
    ).add_task(Task(
        name="Sync agent rules",
        script_path=src_dir / "agents" / "copy_agents_to_rules.py",
    ))

    vscode_configs = Software(
        name="VSCode Configs",
        configuration=True,
        description="Link VSCode settings and keybindings to this repository",
    ).add_task(Task(
        name="Link VSCode configs",
        script_path=src_dir / "sync" / "vsc" / "vscode_config.py",
    ))

    wsl_dir = src_dir / "wsl"
    wsl_rocky9 = Software(
        name="WSL Rocky 9",
        configuration=True,
        description="Provision Rocky Linux 9 WSL distro (idempotent, mirrored networking)",
    ).depends_on(clash_verge).add_task(Task(
        name="Prepare WSL",
        script_path=wsl_dir / "prepare_wsl.py",
    )).add_task(Task(
        name="Initialize Rocky 9 WSL",
        script_path=wsl_dir / "rockylinux_init.py",
    ))

    wsl_opencode_autostart = Software(
        name="WSL OpenCode Autostart",
        configuration=True,
        description="Configure the Startup-folder batch that boots WSL for opencode-serve",
    ).add_task(Task(
        name="Configure WSL OpenCode autostart",
        script_path=wsl_dir / "setup_wsl_opencode_autostart.py",
    ))

    opencode_firewall = Software(
        name="OpenCode Firewall",
        configuration=True,
        description="Allow inbound OpenCode server ports from LAN and EasyTier",
    ).add_task(Task(
        name="Allow OpenCode 4096 from LAN in Windows Firewall",
        script_path=wsl_dir / "configure_opencode_firewall.py",
        resources=("firewall", "uac"),
    ))

    # ------------------------------
    # Installation Order
    # (Add your new Software here!)
    # ------------------------------

    INSTALL_ORDER = [
        scoop,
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
        # Agents
        claude_cli,
        cc_switch,
        skills_cli,
        opencode_desktop,
        opencode_cli,
        codex_setup,
        user_defined_skills,
        agent_rules,
        vscode_configs,
        wsl_rocky9,
        wsl_opencode_autostart,
        opencode_firewall,
    ]

    return INSTALL_ORDER

