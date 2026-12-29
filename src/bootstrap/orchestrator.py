"""
Bootstrap orchestrator - manages the entire installation flow.
"""
import time
from typing import Callable, List, Optional, Set

from .models import Outcome, Software, Task
from .runner import run_script, run_command
from . import runner
from .registry import register_software
from .precheck import run_pre_check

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
        if task.name:
            return task.name
        if task.command is not None:
            return " ".join(task.command)
        return task.script_path.name

    def _run_task(self, task: Task, configuration: bool = False) -> str | None:
        """Run a single Task, emitting its duration and success/failure.

        Script/command output is streamed through a line handler when an event
        callback is attached. BOOTSTRAP_STEP_START/DONE/FAILED markers emitted
        by child scripts become live sub-step events with their own durations.
        """
        label = self._task_label(task)
        start = time.perf_counter()
        output = None
        step_starts: dict[str, float] = {}
        streamed = self.on_event is not None and task.action is None

        def on_line(line: str) -> None:
            if line.startswith("BOOTSTRAP_STEP_START "):
                step = line.removeprefix("BOOTSTRAP_STEP_START ").strip()
                step_starts[step] = time.perf_counter()
                self._emit("step_start", label=step)
            elif line.startswith("BOOTSTRAP_STEP_DONE "):
                step = line.removeprefix("BOOTSTRAP_STEP_DONE ").strip()
                step_start = step_starts.pop(step, None)
                elapsed = time.perf_counter() - step_start if step_start is not None else 0.0
                self._emit("step_done", label=step, elapsed=elapsed)
            elif line.startswith("BOOTSTRAP_STEP_FAILED "):
                step = line.removeprefix("BOOTSTRAP_STEP_FAILED ").strip()
                step_start = step_starts.pop(step, None)
                elapsed = time.perf_counter() - step_start if step_start is not None else 0.0
                self._emit("step_failed", label=step, elapsed=elapsed)
            elif runner._VERBOSE:
                print(line)

        stream_kwargs = {"on_line": on_line} if streamed else {}
        try:
            if task.command is not None:
                output = run_command(task.command, capture_output=True if configuration else None,
                                     **stream_kwargs)
            elif task.action is not None:
                output = task.action()
            else:
                output = run_script(task.script_path, capture_output=True if configuration else None,
                                    **stream_kwargs)
            if runner._VERBOSE and output and not streamed:
                print(output, end="" if output.endswith("\n") else "\n")
        except Exception:
            elapsed = time.perf_counter() - start
            self._emit("task_failed", label=label, elapsed=elapsed)
            raise
        elapsed = time.perf_counter() - start
        statuses = [line.removeprefix("BOOTSTRAP_STATUS=") for line in (output or "").splitlines()
                    if line.startswith("BOOTSTRAP_STATUS=")]
        status = statuses[-1] if statuses else None
        if status is not None and status not in {"configured", "already-configured"}:
            raise ValueError(f"Invalid task status: {status}")
        self._emit("task_done", label=label, elapsed=elapsed, status=status)
        return status

    def _install_software(self, software: Software) -> Outcome:
        """Install a single Software by running all its Tasks."""
        start = time.perf_counter()

        if not software.enabled:
            self._emit("software_disabled", name=software.name)
            return Outcome(software.name, "disabled")

        if software.pre_check is not None and run_pre_check(software.pre_check):
            elapsed = time.perf_counter() - start
            status = "already-configured" if software.configuration else "already-installed"
            self._emit("software_already_installed", name=software.name, elapsed=elapsed, status=status)
            self.installed.add(software.name)
            return Outcome(software.name, status, elapsed)

        try:
            statuses = [self._run_task(task, software.configuration) for task in software.tasks]
        except Exception as e:
            elapsed = time.perf_counter() - start
            self._emit("software_failed", name=software.name, elapsed=elapsed, error=str(e))
            return Outcome(software.name, "failed", elapsed, error=str(e))

        elapsed = time.perf_counter() - start
        self.installed.add(software.name)
        status = "installed"
        if software.configuration:
            status = "already-configured" if statuses and all(s == "already-configured" for s in statuses) else "configured"
        return Outcome(software.name, status, elapsed)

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
