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
import os
import subprocess
import sys
import time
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
    "installed": "[green]✓ Installed[/green]",
    "configured": "[green]✓ Configured[/green]",
    "already-configured": "[cyan]✓ Already configured[/cyan]",
    "already-installed": "[cyan]✓ Already installed[/cyan]",
    "failed": "[red]✗ failed[/red]",
    "skipped": "[yellow]⚠ skipped[/yellow]",
    "disabled": "[dim]- disabled[/dim]",
}


def format_duration(seconds: float) -> str:
    """Show subsecond durations in milliseconds, including nonzero tiny checks."""
    if seconds < 1:
        return "<1ms" if 0 < seconds < 0.001 else f"{seconds * 1000:.0f}ms"
    return f"{seconds:.1f}s"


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
            console.print(f"  [green]✓[/green] {data['label']} {STATUS_STYLE.get(data.get('status'), '')} [dim]({format_duration(data['elapsed'])})[/dim]")
        elif event == "task_failed":
            console.print(f"  [red]✗[/red] {data['label']} [dim]({format_duration(data['elapsed'])})[/dim]")
        elif event == "step_start":
            console.print(f"    [cyan]→[/cyan] [dim]{data['label']}[/dim]")
        elif event == "step_done":
            console.print(f"    [green]✓[/green] {data['label']} [dim]({format_duration(data['elapsed'])})[/dim]")
        elif event == "step_failed":
            console.print(f"    [red]✗[/red] {data['label']} [dim]({format_duration(data['elapsed'])})[/dim]")
        elif event == "software_already_installed":
            console.print(f"  {STATUS_STYLE[data.get('status', 'already-installed')]} [dim]({format_duration(data['elapsed'])})[/dim]")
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


def _overall_status(outcomes) -> str:
    """Summarize enabled components; skipped dependencies count as unsuccessful."""
    active = [o for o in outcomes if o.status != "disabled"]
    if not active:
        return "[dim]Not run[/dim]"
    successful = sum(o.status in {"installed", "already-installed", "configured", "already-configured"}
                     for o in active)
    if successful == len(active):
        return "[green]✓ All successful[/green]"
    if successful:
        return "[yellow]⚠ Partially successful[/yellow]"
    return "[red]✗ Failed[/red]"


def _render_summary(outcomes, total_elapsed: float) -> None:
    """Render the final per-Software summary table."""
    table = Table(title="Bootstrap summary")
    table.add_column("Component", style="bold")
    table.add_column("Status")
    table.add_column("Duration", justify="right")
    for o in outcomes:
        table.add_row(o.name, STATUS_STYLE.get(o.status, o.status), format_duration(o.elapsed))
    if outcomes:
        table.add_section()
    table.add_row("Overall", _overall_status(outcomes), format_duration(total_elapsed), style="bold")
    console.print(table)


CLASH_VERGE_SOFTWARE = ("Clash Verge", "Clash Verge Config")


def _clash_verge_exe() -> Path:
    """Return the expected Clash Verge executable path."""
    return Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Clash Verge" / "clash-verge.exe"


def _print_proxy_guidance(ports: list[int] | None) -> None:
    """Explain how to get Clash Verge and a subscription running on a fresh machine."""
    port = ports[0] if ports else 7890
    console.print()
    console.print(
        f"[yellow]No local proxy detected on 127.0.0.1:{port}.[/yellow] "
        "Bootstrap needs Clash Verge running to download tools."
    )
    console.print("Setting it up now:")
    console.print("  1. Clash Verge is installed first if missing. Installing it needs administrator")
    console.print("     privileges: Windows shows a UAC popup - click [bold]Yes[/bold] to continue.")
    console.print("  2. Clash Verge opens after setup. Import your subscription link manually:")
    console.print("     Profiles -> New -> paste your subscription URL -> Import, then select it.")
    console.print("     The subscription link is personal and is not stored in this repo.")
    console.print(f"  3. Keep Clash Verge running with mixed port {port}.")
    console.print()


def _start_clash_verge() -> None:
    """Open the Clash Verge window so the user can import a subscription."""
    exe = _clash_verge_exe()
    if not exe.is_file():
        return
    try:
        subprocess.Popen([str(exe)], cwd=str(exe.parent))
    except OSError as e:
        logger.warning("Could not launch Clash Verge: %s", e)


def _ensure_proxy(project_root: Path, on_event) -> str:
    """Inject proxy env vars, guiding the user through Clash Verge setup if none is running.

    On a fresh machine the proxy check would otherwise block bootstrap before it
    gets a chance to install Clash Verge, so install and configure it first,
    then wait for the user to import a subscription and bring port 7890 up.
    """
    from bootstrap.proxy import ProxyNotFoundError, detect_proxy, inject_proxy_env, set_proxy_env

    ports = _load_proxy_ports(project_root)

    try:
        return inject_proxy_env(ports)
    except ProxyNotFoundError:
        pass

    _print_proxy_guidance(ports)
    if not sys.stdin.isatty():
        logger.error(
            "No local proxy reachable and stdin is not interactive; "
            "start Clash Verge, import your subscription, then re-run bootstrap"
        )
        sys.exit(1)

    from bootstrap.orchestrator import BootstrapOrchestrator
    from bootstrap.registry import register_software

    console.rule("Setting up Clash Verge")
    clash_software = [s for s in register_software() if s.name in CLASH_VERGE_SOFTWARE]
    outcomes = BootstrapOrchestrator(clash_software, on_event=on_event).run()
    if any(o.status == "failed" for o in outcomes):
        console.print(
            "[red]Clash Verge setup failed.[/red] Install it manually from "
            "https://github.com/clash-verge-rev/clash-verge-rev/releases, then continue below."
        )
    else:
        console.print("Clash Verge is installed and configured (mixed port 7890, auto-launch on).")
    _start_clash_verge()

    port = ports[0] if ports else 7890
    while True:
        try:
            answer = console.input(
                f"Press Enter to retry once Clash Verge is running with your subscription "
                f"on port {port}, or type 'q' to quit: "
            ).strip().lower()
        except (EOFError, KeyboardInterrupt):
            console.print()
            sys.exit(1)
        if answer in ("q", "quit", "exit"):
            sys.exit(1)
        proxy = detect_proxy(ports)
        if proxy:
            set_proxy_env(proxy)
            return proxy
        console.print(
            f"[yellow]Still no proxy on 127.0.0.1:{port}.[/yellow] "
            "Make sure Clash Verge is running and a profile is selected."
        )


def main():
    started = time.perf_counter()
    parser = argparse.ArgumentParser(description="Bootstrap development environment")
    parser.add_argument("-v", "--verbose", action="store_true", help="Show debug logs and stream subprocess output")
    args = parser.parse_args()

    setup_logging(args.verbose)

    project_root = Path(__file__).parent.parent.resolve()
    logger.info(f"Project root: {project_root}")

    # ------------------------------
    # Step 0: Detect and inject proxy
    # ------------------------------
    on_event = _make_event_handler()
    proxy = _ensure_proxy(project_root, on_event)
    logger.info(f"Proxy detected and injected: {proxy}")

    # ------------------------------
    # Step 1: Install Software (bootstrap)
    # ------------------------------
    console.rule("Bootstrapping environment")
    from bootstrap.orchestrator import run_bootstrap
    outcomes = run_bootstrap(on_event=on_event)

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
    _render_summary(outcomes, time.perf_counter() - started)

    if any(o.status == "failed" for o in outcomes):
        console.print("[red]Bootstrap finished with failures.[/red]")
        sys.exit(1)
    console.print("[green]All done.[/green]")


if __name__ == "__main__":
    main()
