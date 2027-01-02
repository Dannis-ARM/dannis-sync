"""Tests for bootstrap script runner dispatch."""

from bootstrap import runner


def test_run_script_dispatches_python_scripts(tmp_path):
    script = tmp_path / "hello.py"
    script.write_text('print("BOOTSTRAP_STATUS=configured")\n', encoding="utf-8")

    output = runner.run_script(script, capture_output=True)

    assert "BOOTSTRAP_STATUS=configured" in output
