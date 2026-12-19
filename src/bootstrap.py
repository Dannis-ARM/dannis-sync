"""
Main bootstrap entry point.

Sets up the entire Windows development environment:
1. Installs Scoop (package manager)
2. Installs SDKs (Java, Python, Node.js)
3. Installs tools (PowerShell, GitHub CLI, Windows Terminal)
4. Installs Claude Code CLI
5. Deploys utility scripts to ~/.bin

VSCode Sync is in src/sync/vsc/ — config files live at src/sync/vsc/vsc-configs/.
"""
import argparse
import json
import logging
import sys
from pathlib import Path

from rich.console import Console
from rich.logging import RichHandler
from rich.table import Table

# Windows defaults to the active code page (often GBK); rich's glyphs (✓ ✗ ⚠)
# are not encodable there. Force UTF-8 so output survives any console.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass

console = Console()

STATUS_STYLE = {
    "installed": "[green]✓ installed[/green]",
    "already-installed": "[cyan]✓ already installed[/cyan]",
    "failed": "[red]✗ failed[/red]",
    "skipped": "[yellow]⚠ skipped[/yellow]",
    "disabled": "[dim]- disabled[/dim]",
}


def setup_logging(verbose: bool):
    """Configure logging: rich handler for our logs; verbose controls subprocess capture."""
    handler = RichHandler(console=console, show_time=False, show_level=False, show_path=False, markup=True)
    logging.basicConfig(level=logging.DEBUG if verbose else logging.INFO, handlers=[handler])
    import bootstrap.runner as runner
    runner._VERBOSE = verbose


logger = logging.getLogger(__name__)


def _load_proxy_ports(project_root: Path) -> list[int]:
    """Read the proxy port list from versions.json, falling back to defaults."""
    versions_path = project_root / "src" / "versions.json"
    try:
        with open(versions_path, encoding="utf-8") as f:
            data = json.load(f)
        return data.get("proxy_ports")
    except (OSError, json.JSONDecodeError):
        return None


def _make_event_handler():
    """Return the orchestrator event callback that renders the software/task tree."""
    def on_event(event: str, data: dict) -> None:
        if event == "software_start":
            index, total = data["index"], data["total"]
            console.print(f"[bold cyan][{index}/{total}][/bold cyan] [bold]{data['name']}[/bold]")
        elif event == "task_done":
            console.print(f"  [green]✓[/green] {data['label']} [dim]({data['elapsed']:.1f}s)[/dim]")
        elif event == "task_failed":
            console.print(f"  [red]✗[/red] {data['label']} [dim]({data['elapsed']:.1f}s)[/dim]")
        elif event == "software_already_installed":
            console.print(f"  [cyan]✓ already installed[/cyan] [dim]({data['elapsed']:.1f}s)[/dim]")
        elif event == "software_failed":
            console.print(f"  [red]✗ failed[/red]")
        elif event == "software_disabled":
            console.print(f"  [dim]- disabled[/dim]")
        elif event == "software_skipped":
            index, total = data["index"], data["total"]
            missing = ", ".join(data["missing"])
            console.print(f"[bold cyan][{index}/{total}][/bold cyan] [bold]{data['name']}[/bold]")
            console.print(f"  [yellow]⚠ skipped (missing: {missing})[/yellow]")
    return on_event


def _render_summary(outcomes) -> None:
    """Render the final per-Software summary table."""
    table = Table(title="Bootstrap summary")
    table.add_column("Software", style="bold")
    table.add_column("Status")
    table.add_column("Time", justify="right")
    for o in outcomes:
        table.add_row(o.name, STATUS_STYLE.get(o.status, o.status), f"{o.elapsed:.1f}s")
    console.print(table)


def main():
    parser = argparse.ArgumentParser(description="Bootstrap development environment")
    parser.add_argument("-v", "--verbose", action="store_true", help="Show debug logs and stream subprocess output")
    args = parser.parse_args()

    setup_logging(args.verbose)

    project_root = Path(__file__).parent.parent.resolve()
    logger.info(f"Project root: {project_root}")

    # ------------------------------
    # Step 0: Detect and inject proxy
    # ------------------------------
    from bootstrap.proxy import inject_proxy_env
    proxy = inject_proxy_env(_load_proxy_ports(project_root))
    logger.info(f"Proxy detected and injected: {proxy}")

    # ------------------------------
    # Step 1: Install Software (bootstrap)
    # ------------------------------
    console.rule("Bootstrapping environment")
    from bootstrap.orchestrator import run_bootstrap
    outcomes = run_bootstrap(on_event=_make_event_handler())

    # ------------------------------
    # Step 2: Deploy utility scripts
    # ------------------------------
    console.rule("Deploying utility scripts")

    sys.path.insert(0, str(project_root / "src"))
    from utils.install_utils_scripts import PathInstaller

    utils_root = project_root / "src" / "utils"
    installer = PathInstaller(str(utils_root))
    installer.run()

    # ------------------------------
    # Step 3: Sync Agents
    # ------------------------------
    console.rule("Syncing agents")

    import agents.copy_agents_to_rules as agent
    agent.agent_sync()

    # ------------------------------
    # Step 4: Sync VSCode configs (symlinks)
    # ------------------------------
    console.rule("Syncing VSCode configs")

    from sync.vsc import vscode_config

    for src, dst in vscode_config.VSCODE_CONFIG_MAPPING:
        try:
            vscode_config.create_symlink(src, dst)
        except Exception as e:
            logger.warning("VSCode symlink failed for %s -> %s: %s", src, dst, e)

    # ------------------------------
    # Summary
    # ------------------------------
    _render_summary(outcomes)

    if any(o.status == "failed" for o in outcomes):
        console.print("[red]Bootstrap finished with failures.[/red]")
        sys.exit(1)
    console.print("[green]All done.[/green]")


if __name__ == "__main__":
    main()
