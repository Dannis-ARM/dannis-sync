"""Fail-soft orchestrator behavior tests.

The seam under test is BootstrapOrchestrator.run() -> list[Outcome].
Tasks are mocked via `action` callables so no subprocess is spawned.
"""
from bootstrap.models import Software, Task
from bootstrap.orchestrator import BootstrapOrchestrator
from bootstrap.runner import ScriptRunnerError


def _pass():
    return None


def _fail():
    raise ScriptRunnerError("boom")


def _fail_runtime():
    raise RuntimeError("unexpected")


def _software(name, *deps, action=None):
    s = Software(name=name)
    for d in deps:
        s.depends_on(d)
    s.add_task(Task(name=f"task-{name}", action=action or _pass))
    return s


def test_run_returns_installed_for_success():
    scoop = _software("Scoop")

    outcomes = BootstrapOrchestrator([scoop]).run()

    assert [o.status for o in outcomes] == ["installed"]


def test_run_marks_failed_and_continues():
    java = _software("Java", action=_fail)
    pwsh = _software("PowerShell")

    outcomes = BootstrapOrchestrator([java, pwsh]).run()

    by_name = {o.name: o.status for o in outcomes}
    assert by_name == {"Java": "failed", "PowerShell": "installed"}


def test_run_fail_soft_on_any_exception():
    java = _software("Java", action=_fail_runtime)
    pwsh = _software("PowerShell")

    outcomes = BootstrapOrchestrator([java, pwsh]).run()

    by_name = {o.name: o.status for o in outcomes}
    assert by_name == {"Java": "failed", "PowerShell": "installed"}


def test_run_marks_dependent_skipped_when_dep_failed():
    java = _software("Java", action=_fail)
    gh = _software("GitHub CLI", java)

    outcomes = BootstrapOrchestrator([java, gh]).run()

    by_name = {o.name: o.status for o in outcomes}
    assert by_name == {"Java": "failed", "GitHub CLI": "skipped"}


def test_run_marks_already_installed_when_precheck_passes():
    scoop = Software(name="Scoop", pre_check=lambda: True)
    scoop.add_task(Task(name="install-scoop", action=_pass))

    outcomes = BootstrapOrchestrator([scoop]).run()

    assert [o.status for o in outcomes] == ["already-installed"]


def test_precheck_still_runs_always_run_tasks():
    calls = []
    software = Software(name="Clash Verge", pre_check=lambda: True)
    software.add_task(Task(name="install", action=lambda: calls.append("install")))
    software.add_task(Task(name="configure", action=lambda: calls.append("configure"),
                           always_run=True))

    outcomes = BootstrapOrchestrator([software]).run()

    assert calls == ["configure"]
    assert [o.status for o in outcomes] == ["configured"]


def test_run_marks_disabled():
    disabled = _software("Disabled")
    disabled.enabled = False

    outcomes = BootstrapOrchestrator([disabled]).run()

    assert [o.status for o in outcomes] == ["disabled"]
