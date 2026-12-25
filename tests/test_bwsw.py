"""Tests for the Bitwarden Secrets Manager wrapper."""

import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest


ROOT = Path(__file__).resolve().parent.parent
SPEC = importlib.util.spec_from_file_location(
    "bwsw",
    ROOT / "src" / "utils" / "bwsw" / "bwsw.py",
)
bwsw = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(bwsw)


PROJECTS = [
    {"id": "project-dev", "name": "Development"},
    {"id": "project-prod", "name": "Production"},
]
SECRETS = [
    {
        "key": "API_TOKEN",
        "value": "dev-token",
        "projectId": "project-dev",
    },
    {
        "key": "API_URL",
        "value": "https://dev.example.test",
        "projectId": "project-dev",
    },
    {
        "key": "API_TOKEN",
        "value": "prod-token",
        "projectId": "project-prod",
    },
]


def install_bws_responses(monkeypatch, projects=PROJECTS, secrets=SECRETS):
    calls = []

    def fake_run(command, **kwargs):
        calls.append(command)
        if command[1:3] == ["project", "list"]:
            payload = projects
        elif command[1:3] == ["secret", "list"]:
            if len(command) > 3 and command[3] != "--output":
                project_id = command[3]
                payload = [s for s in secrets if s["projectId"] == project_id]
            else:
                payload = secrets
        else:
            raise AssertionError(f"Unexpected bws command: {command}")
        return SimpleNamespace(stdout=json.dumps(payload), stderr="")

    monkeypatch.setattr(bwsw.subprocess, "run", fake_run)
    return calls


def test_exact_match_uses_project_name_and_returns_json(monkeypatch, capsys):
    calls = install_bws_responses(monkeypatch)
    monkeypatch.setattr("sys.argv", ["bwsw", "get", "API_TOKEN", "--project", "development"])

    assert bwsw.main() == 0
    payload = json.loads(capsys.readouterr().out)

    assert payload["count"] == 1
    assert payload["matches"] == [{
        "key": "API_TOKEN",
        "project": {"name": "Development", "id": "project-dev"},
        "value": "dev-token",
    }]
    assert calls == [
        ["bws", "project", "list", "--output", "json"],
        ["bws", "secret", "list", "project-dev", "--output", "json"],
    ]


def test_fuzzy_match_returns_all_matches_in_one_json_envelope(monkeypatch, capsys):
    install_bws_responses(monkeypatch)
    monkeypatch.setattr("sys.argv", ["bwsw", "get", "api", "--fuzzy"])

    assert bwsw.main() == 0
    payload = json.loads(capsys.readouterr().out)

    assert payload["count"] == 3
    assert [match["key"] for match in payload["matches"]] == [
        "API_TOKEN",
        "API_URL",
        "API_TOKEN",
    ]
    assert payload["matches"][0]["project"] == {"id": "project-dev"}


def test_missing_project_returns_json_error(monkeypatch, capsys):
    install_bws_responses(monkeypatch)
    monkeypatch.setattr("sys.argv", ["bwsw", "get", "API_TOKEN", "--project", "Staging"])

    assert bwsw.main() == 1
    payload = json.loads(capsys.readouterr().out)

    assert payload["error"]["code"] == "project_not_found"


def test_ambiguous_project_name_returns_candidates(monkeypatch, capsys):
    projects = [
        {"id": "dev-one", "name": "Development"},
        {"id": "dev-two", "name": "development"},
    ]
    install_bws_responses(monkeypatch, projects=projects)
    monkeypatch.setattr("sys.argv", ["bwsw", "get", "API_TOKEN", "--project", "Development"])

    assert bwsw.main() == 1
    payload = json.loads(capsys.readouterr().out)

    assert payload["error"]["code"] == "project_name_ambiguous"
    assert len(payload["error"]["details"]) == 2


def test_no_matches_returns_empty_json_result_and_failure_status(monkeypatch, capsys):
    install_bws_responses(monkeypatch)
    monkeypatch.setattr("sys.argv", ["bwsw", "get", "MISSING"])

    assert bwsw.main() == 1
    payload = json.loads(capsys.readouterr().out)

    assert payload["count"] == 0
    assert payload["matches"] == []


@pytest.mark.parametrize("stdout", ["not-json", "{}"])
def test_invalid_bws_output_returns_json_error(monkeypatch, capsys, stdout):
    monkeypatch.setattr(
        bwsw.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(stdout=stdout, stderr=""),
    )
    monkeypatch.setattr("sys.argv", ["bwsw", "get", "API_TOKEN"])

    assert bwsw.main() == 1
    payload = json.loads(capsys.readouterr().out)

    assert payload["error"]["code"] == "invalid_bws_output"
