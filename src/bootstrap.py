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
from pathlib import Path


class BootstrapFormatter(logging.Formatter):
    """Drop the timestamp/level prefix for INFO; keep it for warnings/errors."""

    def format(self, record: logging.LogRecord) -> str:
        if record.levelno == logging.INFO:
            return record.getMessage()
        return f"{record.levelname}: {record.getMessage()}"


def setup_logging(verbose: bool):
    """Configure logging based on verbose flag."""
    # Always show INFO for our own logs, only script output capture is controlled by verbose
    level = logging.INFO
    handler = logging.StreamHandler()
    handler.setFormatter(BootstrapFormatter())
    logging.basicConfig(level=level, handlers=[handler])
    # Store verbose flag globally for runner to access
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


def main():
    parser = argparse.ArgumentParser(description="Bootstrap development environment")
    parser.add_argument("-v", "--verbose", action="store_true", help="Show all logs")
    args = parser.parse_args()

    setup_logging(args.verbose)

    project_root = Path(__file__).parent.parent.resolve()
    logger.info(f"📍 Project root: {project_root}")

    # ------------------------------
    # Step 0: Detect and inject proxy
    # ------------------------------
    from bootstrap.proxy import inject_proxy_env
    proxy = inject_proxy_env(_load_proxy_ports(project_root))
    logger.info(f"🌐 Proxy detected and injected: {proxy}")

    logger.info("🚀 Starting full bootstrap...\n")

    # ------------------------------
    # Step 1: Install Scoop (core package manager)
    # ------------------------------
    from bootstrap.orchestrator import run_bootstrap
    run_bootstrap()

    # ------------------------------
    # Step 2: Deploy utility scripts
    # ------------------------------
    logger.info("\n" + "="*60)
    logger.info("🔧 Deploying utility scripts")
    logger.info("="*60)

    import sys
    sys.path.insert(0, str(project_root / "src"))
    from utils.install_utils_scripts import PathInstaller

    utils_root = project_root / "src" / "utils"
    installer = PathInstaller(str(utils_root))
    installer.run()

    # ------------------------------
    # Step 3: Sync Agents
    # ------------------------------
    logger.info("\n" + "="*60)
    logger.info("🤖 Syncing agents")
    logger.info("="*60)

    import agents.copy_agents_to_rules as agent
    agent.agent_sync()

    # ------------------------------
    # Step 4: Sync VSCode configs (symlinks)
    # ------------------------------
    logger.info("\n" + "="*60)
    logger.info("🔗 Syncing VSCode configs")
    logger.info("="*60)

    from sync.vsc import vscode_config

    for src, dst in vscode_config.VSCODE_CONFIG_MAPPING:
        try:
            vscode_config.create_symlink(src, dst)
        except Exception as e:
            logger.warning("VSCode symlink failed for %s -> %s: %s", src, dst, e)

    logger.info("\n" + "="*60)
    logger.info("✅ All done!")
    logger.info("="*60)


if __name__ == "__main__":
    main()

