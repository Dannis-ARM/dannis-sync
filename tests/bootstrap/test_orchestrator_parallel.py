"""Concurrency, dependency, and resource-lock tests for the bootstrap scheduler."""
import threading
import time

from bootstrap.models import Software, Task
from bootstrap.orchestrator import (
    BootstrapOrchestrator,
    ResourcePool,
    default_max_workers,
)
from bootstrap.registry import register_software


def _software(name, *deps, action=None, resources=(), task_resources=(), configuration=False):
    software = Software(name=name, resources=resources, configuration=configuration)
    for dep in deps:
        if isinstance(dep, str):
            software.dependencies.append(dep)
        else:
            software.depends_on(dep)
    software.add_task(Task(name=f"task-{name}", action=action or (lambda: None),
                           resources=task_resources))
    return software


def test_independent_software_run_concurrently():
    barrier = threading.Barrier(3, timeout=5)
    failures = []

    def work():
        try:
            barrier.wait()
        except threading.BrokenBarrierError:
            failures.append(True)

    software = [_software(f"S{i}", action=work) for i in range(3)]
    outcomes = BootstrapOrchestrator(software, max_workers=3).run()

    assert failures == []
    assert [o.status for o in outcomes] == ["installed"] * 3


def test_max_workers_limits_parallelism():
    lock = threading.Lock()
    active = 0
    peak = 0

    def work():
        nonlocal active, peak
        with lock:
            active += 1
            peak = max(peak, active)
        time.sleep(0.05)
        with lock:
            active -= 1

    software = [_software(f"S{i}", action=work) for i in range(8)]
    outcomes = BootstrapOrchestrator(software, max_workers=2).run()

    assert [o.status for o in outcomes] == ["installed"] * 8
    assert peak <= 2
    assert peak >= 2


def test_dependency_finishes_before_dependent_starts():
    events = []
    lock = threading.Lock()

    def record(label):
        def action():
            with lock:
                events.append((label, "start"))
            time.sleep(0.03)
            with lock:
                events.append((label, "end"))
        return action

    dep = _software("Dep", action=record("dep"))
    child = _software("Child", dep, action=record("child"))
    unrelated = _software("Other", action=record("other"))

    outcomes = BootstrapOrchestrator([child, unrelated, dep], max_workers=3).run()

    assert [o.name for o in outcomes] == ["Child", "Other", "Dep"]
    assert outcomes[2].status == "installed"
    assert events.index(("dep", "end")) < events.index(("child", "start"))
    assert outcomes[1].status == "installed"


def test_failure_skips_transitive_dependents_but_not_unrelated():
    def fail():
        raise RuntimeError("boom")

    root = _software("Root", action=fail)
    child = _software("Child", root)
    grandchild = _software("Grandchild", child)
    unrelated = _software("Unrelated")

    outcomes = BootstrapOrchestrator([root, child, grandchild, unrelated], max_workers=4).run()
    by_name = {o.name: o.status for o in outcomes}

    assert by_name == {
        "Root": "failed",
        "Child": "skipped",
        "Grandchild": "skipped",
        "Unrelated": "installed",
    }


def test_outcomes_preserve_registration_order():
    def delayed(delay):
        def action():
            time.sleep(delay)
        return action

    software = [
        _software("Slow", action=delayed(0.08)),
        _software("Fast", action=delayed(0.01)),
        _software("Medium", action=delayed(0.04)),
    ]
    outcomes = BootstrapOrchestrator(software, max_workers=3).run()

    assert [o.name for o in outcomes] == ["Slow", "Fast", "Medium"]


def test_software_resource_lock_serializes_shared_resource():
    lock = threading.Lock()
    active = 0
    peak = 0

    def work():
        nonlocal active, peak
        with lock:
            active += 1
            peak = max(peak, active)
        time.sleep(0.04)
        with lock:
            active -= 1

    software = [
        _software("A", action=work, resources=("scoop",)),
        _software("B", action=work, resources=("scoop",)),
        _software("C", action=work),
    ]
    outcomes = BootstrapOrchestrator(software, max_workers=3).run()

    assert [o.status for o in outcomes] == ["installed"] * 3
    assert peak <= 2


def test_task_resource_lock_serializes_only_shared_tasks():
    events = []
    lock = threading.Lock()

    def record(label, delay):
        def action():
            with lock:
                events.append((label, "start"))
            time.sleep(delay)
            with lock:
                events.append((label, "end"))
        return action

    first = Software(name="First").add_task(Task(name="uac", action=record("first", 0.05),
                                                 resources=("uac",)))
    second = Software(name="Second").add_task(Task(name="uac", action=record("second", 0.05),
                                                   resources=("uac",)))

    outcomes = BootstrapOrchestrator([first, second], max_workers=2).run()

    assert [o.status for o in outcomes] == ["installed", "installed"]
    first_events = [kind for label, kind in events if label == "first"]
    second_events = [kind for label, kind in events if label == "second"]
    assert first_events == ["start", "end"]
    assert second_events == ["start", "end"]
    # The two critical sections must not overlap.
    labels = [label for label, _ in events]
    assert labels in (["first", "first", "second", "second"],
                      ["second", "second", "first", "first"])


def test_resource_pool_releases_after_failure():
    pool = ResourcePool()
    try:
        with pool.acquire(("x",)):
            raise RuntimeError("boom")
    except RuntimeError:
        pass
    token = pool.try_acquire(("x",))
    assert token is not None
    pool.release(token)


def test_cycle_and_missing_dependency_are_skipped():
    a = _software("A", "B")
    b = _software("B", "A")
    missing = _software("Missing", "DoesNotExist")

    outcomes = BootstrapOrchestrator([a, b, missing], max_workers=3).run()

    assert [o.status for o in outcomes] == ["skipped", "skipped", "skipped"]


def test_default_max_workers_env_override(monkeypatch):
    monkeypatch.setenv("BOOTSTRAP_MAX_WORKERS", "6")
    assert default_max_workers() == 6
    monkeypatch.setenv("BOOTSTRAP_MAX_WORKERS", "not-a-number")
    assert default_max_workers() == 32
    monkeypatch.setenv("BOOTSTRAP_MAX_WORKERS", "0")
    assert default_max_workers() == 32


def test_registry_dependencies_and_resource_names_are_valid():
    software = register_software()
    names = [s.name for s in software]
    assert len(names) == len(set(names))
    for item in software:
        for dep in item.dependencies:
            assert dep in names, f"{item.name} depends on unknown {dep}"
    # Every component that shells out to scoop must wait for Scoop on a fresh machine.
    scoop_users = {"Java", "PowerShell", "GitHub CLI", "Windows Terminal", "jq",
                   "Bitwarden Secrets Manager CLI"}
    by_name = {s.name: s for s in software}
    for name in scoop_users:
        assert "Scoop" in by_name[name].dependencies
        assert "scoop" in by_name[name].resources
