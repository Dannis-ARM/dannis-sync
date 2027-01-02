"""
Bootstrap orchestrator - dependency-aware concurrent scheduler.

Software are nodes in a dependency graph. Independent Software run in parallel
on a thread pool (bootstrap is dominated by subprocess and network I/O), while
dependencies and shared-resource locks preserve the ordering that matters.
"""
import logging
import os
import threading
import time
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from contextlib import contextmanager, nullcontext
from typing import Callable, Iterable, List, Optional

from . import runner
from .models import Outcome, Software, Task
from .precheck import run_pre_check
from .registry import register_software
from .runner import run_command, run_script

logger = logging.getLogger(__name__)

EventCallback = Callable[[str, dict], None]

# Most Software are I/O-bound (downloads, package managers, service setup).
# Running every independent component at once minimizes wall-clock time.
DEFAULT_MAX_WORKERS = 32
MAX_WORKERS_ENV = "BOOTSTRAP_MAX_WORKERS"

SUCCESS_STATUSES = frozenset({"installed", "already-installed", "configured", "already-configured"})


def default_max_workers() -> int:
    """Return the configured worker limit, falling back to DEFAULT_MAX_WORKERS."""
    raw = os.environ.get(MAX_WORKERS_ENV)
    if not raw:
        return DEFAULT_MAX_WORKERS
    try:
        value = int(raw)
    except ValueError:
        logger.warning("Ignoring invalid %s=%r", MAX_WORKERS_ENV, raw)
        return DEFAULT_MAX_WORKERS
    if value < 1:
        logger.warning("Ignoring non-positive %s=%r", MAX_WORKERS_ENV, raw)
        return DEFAULT_MAX_WORKERS
    return value


class ResourcePool:
    """In-process named mutexes shared by concurrent Software and Tasks.

    Locks are acquired all-at-once in sorted name order, so holders never wait
    on each other (no deadlock) and waiters are woken when any lock is freed.
    """

    def __init__(self):
        self._condition = threading.Condition()
        self._held: set[str] = set()

    @staticmethod
    def _normalize(resources: Iterable[str]) -> tuple[str, ...]:
        return tuple(sorted(set(resources)))

    def try_acquire(self, resources: Iterable[str]) -> tuple[str, ...] | None:
        """Acquire all resources without waiting; return the token or None."""
        names = self._normalize(resources)
        if not names:
            return ()
        with self._condition:
            if any(name in self._held for name in names):
                return None
            self._held.update(names)
            return names

    def release(self, token: tuple[str, ...]) -> None:
        if not token:
            return
        with self._condition:
            self._held.difference_update(token)
            self._condition.notify_all()

    @contextmanager
    def acquire(self, resources: Iterable[str]):
        """Block until every resource is free, then hold it for the block."""
        names = self._normalize(resources)
        if not names:
            yield
            return
        with self._condition:
            while any(name in self._held for name in names):
                self._condition.wait()
            self._held.update(names)
        try:
            yield
        finally:
            with self._condition:
                self._held.difference_update(names)
                self._condition.notify_all()


class BootstrapOrchestrator:
    """Schedules Software in dependency order, running independent ones concurrently.

    Fail-soft: a failed Software does not abort the run. Software that does not
    depend on it still install; dependents are marked ``skipped``. The run
    returns one :class:`Outcome` per Software in registration order so the
    caller can render a deterministic summary and choose the exit code.
    """

    def __init__(self, software_list: List[Software], on_event: Optional[EventCallback] = None,
                 max_workers: Optional[int] = None):
        if max_workers is not None and max_workers < 1:
            raise ValueError("max_workers must be at least 1")
        self.software_list = software_list
        self.on_event = on_event
        self.max_workers = max_workers if max_workers is not None else default_max_workers()
        self._emit_lock = threading.Lock()

    def _emit(self, event: str, **data) -> None:
        if self.on_event is None:
            return
        with self._emit_lock:
            self.on_event(event, data)

    def _run_task(self, task: Task, configuration: bool = False,
                  pool: Optional[ResourcePool] = None, software_name: str = "") -> str | None:
        """Run a single Task, emitting its duration and success/failure.

        Script/command output is streamed through a line handler when an event
        callback is attached. BOOTSTRAP_STEP_START/DONE/FAILED markers emitted
        by child scripts become live sub-step events with their own durations.
        """
        label = task.name
        start = time.perf_counter()
        output = None
        step_starts: dict[str, float] = {}
        streamed = self.on_event is not None and task.action is None

        def on_line(line: str) -> None:
            if line.startswith("BOOTSTRAP_STEP_"):
                marker, _, step = line.partition(" ")
                step = step.strip()
                if marker == "BOOTSTRAP_STEP_START":
                    step_starts[step] = time.perf_counter()
                    self._emit("step_start", label=step, name=software_name)
                elif marker in {"BOOTSTRAP_STEP_DONE", "BOOTSTRAP_STEP_FAILED"}:
                    step_start = step_starts.pop(step, None)
                    elapsed = time.perf_counter() - step_start if step_start is not None else 0.0
                    event = "step_done" if marker == "BOOTSTRAP_STEP_DONE" else "step_failed"
                    self._emit(event, label=step, elapsed=elapsed, name=software_name)
            elif line.startswith("BOOTSTRAP_NOTICE "):
                self._emit("notice", label=line.removeprefix("BOOTSTRAP_NOTICE ").strip(),
                           name=software_name)
            elif runner._VERBOSE:
                print(line)

        stream_kwargs = {"on_line": on_line} if streamed else {}
        task_resources = getattr(task, "resources", ())
        lock = (pool.acquire(task_resources)
                if pool is not None and task_resources else nullcontext())
        with lock:
            try:
                if task.command is not None:
                    output = run_command(task.command,
                                         capture_output=True if configuration else None,
                                         **stream_kwargs)
                elif task.action is not None:
                    output = task.action()
                else:
                    output = run_script(task.script_path,
                                        capture_output=True if configuration else None,
                                        **stream_kwargs)
                if runner._VERBOSE and output and not streamed:
                    print(output, end="" if output.endswith("\n") else "\n")
            except Exception:
                elapsed = time.perf_counter() - start
                self._emit("task_failed", label=label, elapsed=elapsed, name=software_name)
                raise
        elapsed = time.perf_counter() - start
        statuses = [line.split("=", 1)[1] for line in (output or "").splitlines()
                    if line.startswith("BOOTSTRAP_STATUS=")]
        status = statuses[-1] if statuses else None
        if status is not None and status not in {"configured", "already-configured"}:
            raise ValueError(f"Invalid task status: {status}")
        self._emit("task_done", label=label, elapsed=elapsed, status=status, name=software_name)
        return status

    def _run_software(self, software: Software, pool: ResourcePool) -> Outcome:
        """Run all Tasks of one Software; worker-thread safe."""
        start = time.perf_counter()

        if not software.enabled:
            self._emit("software_disabled", name=software.name)
            return Outcome(software.name, "disabled")

        pre_checked = software.pre_check is not None and run_pre_check(software.pre_check)
        tasks = [task for task in software.tasks if not pre_checked or task.always_run]
        if pre_checked and not tasks:
            elapsed = time.perf_counter() - start
            status = "already-configured" if software.configuration else "already-installed"
            self._emit("software_already_installed", name=software.name,
                       elapsed=elapsed, status=status)
            return Outcome(software.name, status, elapsed)

        try:
            statuses = [
                self._run_task(task, software.configuration or task.always_run, pool, software.name)
                for task in tasks
            ]
        except Exception as e:
            elapsed = time.perf_counter() - start
            self._emit("software_failed", name=software.name, elapsed=elapsed, error=str(e))
            return Outcome(software.name, "failed", elapsed, error=str(e))

        elapsed = time.perf_counter() - start
        if pre_checked or software.configuration:
            all_configured = statuses and all(s == "already-configured" for s in statuses)
            status = "already-configured" if all_configured else "configured"
        else:
            status = "installed"
        return Outcome(software.name, status, elapsed)

    def _skip(self, software: Software, index: int, total: int, missing: list[str],
              outcomes: list[Optional[Outcome]], states: list[str]) -> None:
        self._emit("software_skipped", name=software.name, index=index, total=total,
                   missing=missing)
        outcomes[index - 1] = Outcome(software.name, "skipped")
        states[index - 1] = "done"

    def run(self) -> List[Outcome]:
        """Run the dependency graph, returning one Outcome per Software in input order."""
        total = len(self.software_list)
        if total == 0:
            return []

        indices: dict[str, int] = {}
        for i, software in enumerate(self.software_list):
            if software.name in indices:
                raise ValueError(f"Duplicate Software name: {software.name}")
            indices[software.name] = i

        states = ["pending"] * total  # pending | running | done
        outcomes: list[Optional[Outcome]] = [None] * total
        pool = ResourcePool()
        running: dict[Future, tuple[int, Software, tuple[str, ...]]] = {}

        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            while True:
                # Fail-soft: mark anything whose dependency can never succeed as skipped.
                for i, software in enumerate(self.software_list):
                    if states[i] != "pending":
                        continue
                    missing = [dep for dep in software.dependencies if dep not in indices]
                    missing += [
                        dep for dep in software.dependencies
                        if dep in indices and states[indices[dep]] == "done"
                        and outcomes[indices[dep]].status not in SUCCESS_STATUSES
                    ]
                    if missing:
                        self._skip(software, i + 1, total, missing, outcomes, states)

                # Start every ready Software whose resources are free.
                for i, software in enumerate(self.software_list):
                    if states[i] != "pending":
                        continue
                    deps = [indices[dep] for dep in software.dependencies if dep in indices]
                    if any(states[d] != "done" for d in deps):
                        continue
                    token = pool.try_acquire(getattr(software, "resources", ()))
                    if token is None:
                        continue
                    states[i] = "running"
                    self._emit("software_start", name=software.name, index=i + 1, total=total)
                    future = executor.submit(self._run_software, software, pool)
                    running[future] = (i, software, token)

                if not running:
                    pending = [i for i, state in enumerate(states) if state == "pending"]
                    if not pending:
                        break
                    # No runnable Software remains: the pending set is blocked by a cycle.
                    for i in pending:
                        software = self.software_list[i]
                        missing = [dep for dep in software.dependencies
                                   if dep in indices and states[indices[dep]] != "done"]
                        logger.warning("Cyclic dependency prevents running %s", software.name)
                        self._skip(software, i + 1, total, missing or list(software.dependencies),
                                   outcomes, states)
                    break

                done, _ = wait(running, return_when=FIRST_COMPLETED)
                for future in done:
                    i, software, token = running.pop(future)
                    try:
                        outcome = future.result()
                    except Exception as e:  # Defensive: worker code should already be fail-soft.
                        elapsed = 0.0
                        self._emit("software_failed", name=software.name,
                                   elapsed=elapsed, error=str(e))
                        outcome = Outcome(software.name, "failed", elapsed, error=str(e))
                    outcomes[i] = outcome
                    states[i] = "done"
                    pool.release(token)

        return [outcome for outcome in outcomes if outcome is not None]


def run_bootstrap(on_event: Optional[EventCallback] = None,
                  max_workers: Optional[int] = None) -> List[Outcome]:
    """Main entry point to run the bootstrap."""
    software_list = register_software()
    orchestrator = BootstrapOrchestrator(software_list, on_event=on_event, max_workers=max_workers)
    return orchestrator.run()
