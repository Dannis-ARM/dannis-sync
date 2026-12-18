"""
Bootstrap orchestrator - manages the entire installation flow.
"""
import logging
import time
from pathlib import Path
from typing import List, Set

from .models import Software, Task
from .runner import run_script, run_command, ScriptRunnerError
from .registry import register_software
from .precheck import run_pre_check

logger = logging.getLogger(__name__)


class BootstrapOrchestrator:
    """Orchestrates the installation of Software in the correct order."""

    def __init__(self, software_list: List[Software]):
        self.software_list = software_list
        self.installed: Set[str] = set()

    def _can_install(self, software: Software) -> bool:
        """Check if all dependencies of a Software are installed."""
        return all(dep in self.installed for dep in software.dependencies)

    @staticmethod
    def _task_label(task: Task) -> str:
        if task.command is not None:
            return " ".join(task.command)
        if task.action is not None:
            return task.name
        return task.script_path.name

    def _run_task(self, task: Task) -> None:
        """Run a single Task and log its duration and success/failure."""
        label = self._task_label(task)
        start = time.perf_counter()
        try:
            logger.info(f"🔹 {label}")
            if task.command is not None:
                run_command(task.command)
            elif task.action is not None:
                task.action()
            else:
                run_script(task.script_path)
        except ScriptRunnerError:
            elapsed = time.perf_counter() - start
            logger.error(f"❌ {label} failed ({elapsed:.1f}s)")
            raise
        elapsed = time.perf_counter() - start
        logger.info(f"⏱️  {label}: {elapsed:.1f}s ✅")

    def _install_software(self, software: Software) -> None:
        """Install a single Software by running all its Tasks."""
        if not software.enabled:
            logger.info(f"⏭️ Skipping disabled software: {software.name}")
            return

        # Run pre-check first (in Python, no PowerShell spawned yet)
        if software.pre_check is not None:
            logger.debug(f"🔍 Running pre-check for: {software.name}")
            if run_pre_check(software.pre_check):
                logger.info(f"✨ {software.name} already installed, skipping")
                self.installed.add(software.name)
                return

        for task in software.tasks:
            self._run_task(task)

        self.installed.add(software.name)

    def run(self) -> None:
        """Run the entire bootstrap process."""
        # Simple linear installation (order respects dependencies)
        for software in self.software_list:
            if not self._can_install(software):
                missing = [dep for dep in software.dependencies if dep not in self.installed]
                logger.warning(f"⚠️ Skipping {software.name} - missing dependencies: {missing}")
                continue

            self._install_software(software)


def run_bootstrap() -> None:
    """Main entry point to run the bootstrap."""
    software_list = register_software()
    orchestrator = BootstrapOrchestrator(software_list)
    orchestrator.run()

