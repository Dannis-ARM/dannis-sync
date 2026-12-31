import importlib.util
import io
from pathlib import Path

import pytest
from rich.console import Console

from bootstrap.models import Outcome, Software, Task
from bootstrap.orchestrator import BootstrapOrchestrator


def load_main():
    spec = importlib.util.spec_from_file_location("bootstrap_main", Path(__file__).parents[2] / "src/run_bootstrap.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("seconds,expected", [(0, "0ms"), (0.0001, "<1ms"), (0.012, "12ms"),
                                               (0.999, "999ms"), (1, "1.0s"), (2.25, "2.2s")])
def test_duration(seconds, expected):
    assert load_main().format_duration(seconds) == expected


@pytest.mark.parametrize("verbose", [False, True])
@pytest.mark.parametrize("statuses,expected", [
    (["already-configured"], "already-configured"),
    (["configured"], "configured"),
    (["configured", "already-configured"], "configured"),
    ([None], "configured"),
])
def test_configuration_results(monkeypatch, capsys, verbose, statuses, expected):
    from bootstrap import runner
    monkeypatch.setattr(runner, "_VERBOSE", verbose)
    component = Software(name="Config", configuration=True)
    for i, status in enumerate(statuses):
        output = f"BOOTSTRAP_STATUS={status}\n" if status else None
        component.add_task(Task(name=str(i), action=lambda output=output: output))
    dependency = Software(name="Dependent").depends_on(component)
    outcomes = BootstrapOrchestrator([component, dependency]).run()
    assert outcomes[0].status == expected
    assert outcomes[1].status == "installed"


def test_script_status_capture(monkeypatch):
    def run_script(path, capture_output):
        assert capture_output is True
        return "diagnostic output\nBOOTSTRAP_STATUS=already-configured\n"
    monkeypatch.setattr("bootstrap.orchestrator.run_script", run_script)
    component = Software(name="Config", configuration=True).add_task(
        Task(name="Config", script_path=Path("config.ps1")))
    assert BootstrapOrchestrator([component]).run()[0].status == "already-configured"


def test_streaming_substeps_emit_events(monkeypatch):
    from bootstrap import runner
    monkeypatch.setattr(runner, "_VERBOSE", False)

    def run_script(path, capture_output, on_line=None):
        assert capture_output is True and on_line is not None
        for line in (
            "BOOTSTRAP_STEP_START Install packages",
            "package output",
            "BOOTSTRAP_STEP_DONE Install packages",
            "BOOTSTRAP_STATUS=configured",
        ):
            on_line(line)
        return "BOOTSTRAP_STEP_START Install packages\nBOOTSTRAP_STEP_DONE Install packages\nBOOTSTRAP_STATUS=configured\n"

    monkeypatch.setattr("bootstrap.orchestrator.run_script", run_script)
    events = []
    component = Software(name="Config", configuration=True).add_task(
        Task(name="Init", script_path=Path("init.ps1")))
    outcomes = BootstrapOrchestrator(
        [component], on_event=lambda event, data: events.append((event, data))
    ).run()
    assert outcomes[0].status == "configured"
    step_events = [(e, d) for e, d in events if e.startswith("step_")]
    assert [e for e, _ in step_events] == ["step_start", "step_done"]
    assert step_events[1][1]["label"] == "Install packages"
    assert step_events[1][1]["elapsed"] >= 0


def test_streaming_substep_failure_emits_event(monkeypatch):
    from bootstrap import runner
    from bootstrap.runner import ScriptRunnerError
    monkeypatch.setattr(runner, "_VERBOSE", False)

    def run_script(path, capture_output, on_line=None):
        on_line("BOOTSTRAP_STEP_START Install packages")
        on_line("BOOTSTRAP_STEP_FAILED Install packages")
        raise ScriptRunnerError("failed")

    monkeypatch.setattr("bootstrap.orchestrator.run_script", run_script)
    events = []
    component = Software(name="Config", configuration=True).add_task(
        Task(name="Init", script_path=Path("init.ps1")))
    outcomes = BootstrapOrchestrator(
        [component], on_event=lambda event, data: events.append((event, data))
    ).run()
    assert outcomes[0].status == "failed"
    assert any(e == "step_failed" and d["label"] == "Install packages" for e, d in events)


@pytest.mark.parametrize("elapsed,expected", [(8.4, "8.4s"), (0.42, "420ms")])
def test_summary_headers_and_statuses(elapsed, expected):
    main = load_main()
    stream = io.StringIO()
    main.console = Console(file=stream, width=120, color_system=None)
    main._render_summary([Outcome("Config", "already-configured", 0.42),
                          Outcome("Changed", "configured", 1.2),
                          Outcome("Tool", "already-installed", 0.012)], total_elapsed=elapsed)
    output = stream.getvalue()
    for text in ("Component", "Duration", "Already configured", "Configured", "Already installed", "420ms", "1.2s", "12ms"):
        assert text in output
    overall = next(line for line in output.splitlines() if "Overall" in line)
    assert "All successful" in overall
    assert expected in overall
    assert overall.startswith("│") and overall.endswith("│")
    assert output.index("Tool") < output.index("Overall") < output.index("└")


@pytest.mark.parametrize("statuses,expected", [
    (["installed", "already-installed", "configured", "already-configured"], "All successful"),
    (["already-configured", "disabled"], "All successful"),
    (["configured", "failed", "skipped"], "Partially successful"),
    (["installed", "skipped"], "Partially successful"),
    (["failed", "skipped", "disabled"], "Failed"),
    (["skipped"], "Failed"),
    (["disabled"], "Not run"),
    ([], "Not run"),
])
def test_overall_status(statuses, expected):
    main = load_main()
    stream = io.StringIO()
    main.console = Console(file=stream, width=120, color_system=None)
    main._render_summary([Outcome(str(i), status) for i, status in enumerate(statuses)], 2.5)
    overall = next(line for line in stream.getvalue().splitlines() if "Overall" in line)
    assert expected in overall
    assert "2.5s" in overall
