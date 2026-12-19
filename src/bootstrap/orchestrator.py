"""
Bootstrap orchestrator - manages the entire installation flow.
"""
import logging
import time
from pathlib import Path
from typing import Callable, List, Optional, Set

from .models import Outcome, Software, Task
from .runner import run_script, run_command, ScriptRunnerError
from .registry import register_software
from .precheck import run_pre_check

logger = logging.getLogger(__name__)

EventCallback = Callable[[str, dict], None]


class BootstrapOrchestrator:
    """Orchestrates the installation of Software in the correct order.

    Fail-soft: a failed Software does not abort the run. Software that does not
    depend on it still install; dependents are marked ``skipped``. The run
    returns an :class:`Outcome` per Software so the caller can render a summary
    and choose the exit code.
    """

    def __init__(self, software_list: List[Software], on_event: Optional[EventCallback] = None):
        self.software_list = software_list
        self.installed: Set[str] = set()
        self.on_event = on_event

    def _emit(self, event: str, **data) -> None:
        if self.on_event is not None:
            self.on_event(event, data)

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

    def _run_task(self, task: Task, software_name: str) -> None:
        """Run a single Task, emitting its duration and success/failure."""
        label = self._task_label(task)
        start = time.perf_counter()
        try:
            if task.command is not None:
                run_command(task.command)
            elif task.action is not None:
                task.action()
            else:
                run_script(task.script_path)
        except ScriptRunnerError:
            elapsed = time.perf_counter() - start
            self._emit("task_failed", software=software_name, label=label, elapsed=elapsed)
            raise
        elapsed = time.perf_counter() - start
        self._emit("task_done", software=software_name, label=label, elapsed=elapsed)

    def _install_software(self, software: Software) -> Outcome:
        """Install a single Software by running all its Tasks."""
        start = time.perf_counter()

        if not software.enabled:
            self._emit("software_disabled", name=software.name)
            return Outcome(software.name, "disabled")

        if software.pre_check is not None and run_pre_check(software.pre_check):
            elapsed = time.perf_counter() - start
            self._emit("software_already_installed", name=software.name, elapsed=elapsed)
            self.installed.add(software.name)
            return Outcome(software.name, "already-installed", elapsed)

        try:
            for task in software.tasks:
                self._run_task(task, software.name)
        except ScriptRunnerError as e:
            elapsed = time.perf_counter() - start
            self._emit("software_failed", name=software.name, elapsed=elapsed, error=str(e))
            return Outcome(software.name, "failed", elapsed, error=str(e))

        elapsed = time.perf_counter() - start
        self.installed.add(software.name)
        self._emit("software_installed", name=software.name, elapsed=elapsed)
        return Outcome(software.name, "installed", elapsed)

    def run(self) -> List[Outcome]:
        """Run the entire bootstrap process, returning one Outcome per Software."""
        outcomes: List[Outcome] = []
        total = len(self.software_list)

        for index, software in enumerate(self.software_list, start=1):
            if not self._can_install(software):
                missing = [dep for dep in software.dependencies if dep not in self.installed]
                self._emit("software_skipped", name=software.name, index=index, total=total, missing=missing)
                outcomes.append(Outcome(software.name, "skipped"))
                continue

            self._emit("software_start", name=software.name, index=index, total=total)
            outcomes.append(self._install_software(software))

        return outcomes


def run_bootstrap(on_event: Optional[EventCallback] = None) -> List[Outcome]:
    """Main entry point to run the bootstrap."""
    software_list = register_software()
    orchestrator = BootstrapOrchestrator(software_list, on_event=on_event)
    return orchestrator.run()
