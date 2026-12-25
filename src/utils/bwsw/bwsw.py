"""Look up Bitwarden Secrets Manager values by key and emit JSON."""

import argparse
import json
import subprocess
import sys


class BwswError(Exception):
    """An expected command or lookup error that can be returned as JSON."""

    def __init__(self, code, message, details=None):
        super().__init__(message)
        self.code = code
        self.details = details


def run_bws(args):
    """Run bws and parse its JSON output."""
    try:
        result = subprocess.run(
            ["bws", *args, "--output", "json"],
            capture_output=True,
            text=True,
            check=True,
        )
    except FileNotFoundError as exc:
        raise BwswError("bws_not_found", "The bws command is not available on PATH.") from exc
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or "").strip()
        raise BwswError(
            "bws_command_failed",
            detail or f"bws exited with status {exc.returncode}.",
        ) from exc
    except OSError as exc:
        raise BwswError("bws_command_failed", str(exc)) from exc

    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise BwswError("invalid_bws_output", "bws did not return valid JSON.") from exc

    if not isinstance(payload, list):
        raise BwswError("invalid_bws_output", "Expected bws to return a JSON array.")
    return payload


def find_secrets(secret_key, project_name=None, fuzzy=False):
    """Return all matching secrets, resolving a project name when requested."""
    project = None
    projects_by_id = {}
    if project_name:
        projects = run_bws(["project", "list"])
        project_matches = [
            candidate
            for candidate in projects
            if isinstance(candidate, dict)
            and str(candidate.get("name", "")).casefold() == project_name.casefold()
        ]
        if not project_matches:
            raise BwswError("project_not_found", f"Project not found: {project_name}")
        if len(project_matches) > 1:
            raise BwswError(
                "project_name_ambiguous",
                f"More than one project is named {project_name}.",
                details=[
                    {"name": candidate.get("name"), "id": candidate.get("id")}
                    for candidate in project_matches
                ],
            )
        project = project_matches[0]
        if not project.get("id"):
            raise BwswError("invalid_bws_output", "The matching project has no ID.")
        projects_by_id[project["id"]] = project

    command = ["secret", "list"]
    if project:
        command.append(project["id"])
    secrets = run_bws(command)

    key_query = secret_key.casefold()
    results = []
    for secret in secrets:
        if not isinstance(secret, dict):
            continue
        key = str(secret.get("key", ""))
        matches = key_query in key.casefold() if fuzzy else key == secret_key
        if not matches:
            continue

        secret_project = projects_by_id.get(secret.get("projectId"), {})
        match = {
            "key": key,
            "project": {"id": secret.get("projectId")},
            "value": secret.get("value", ""),
        }
        if secret_project.get("name"):
            match["project"]["name"] = secret_project["name"]
        results.append(match)

    return results


def emit_json(payload):
    print(json.dumps(payload, ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser(
        description="Look up Bitwarden Secrets Manager secrets by key and return JSON."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    get_parser = subparsers.add_parser("get", help="Find secrets by key")
    get_parser.add_argument("secret_key", help="Secret key to look up")
    get_parser.add_argument(
        "--project",
        help="Exact project name (case-insensitive)",
    )
    get_parser.add_argument(
        "-f",
        "--fuzzy",
        action="store_true",
        help="Match keys containing the query, ignoring case; return all matches",
    )
    args = parser.parse_args()

    try:
        matches = find_secrets(
            args.secret_key,
            project_name=args.project,
            fuzzy=args.fuzzy,
        )
    except BwswError as exc:
        error = {"code": exc.code, "message": str(exc)}
        if exc.details is not None:
            error["details"] = exc.details
        emit_json({"error": error})
        return 1

    emit_json({
        "query": {
            "key": args.secret_key,
            "fuzzy": args.fuzzy,
            "project": args.project,
        },
        "count": len(matches),
        "matches": matches,
    })
    return 0 if matches else 1


if __name__ == "__main__":
    sys.exit(main())
