#!/usr/bin/env python3
"""Run WSL pre-init phases in one process, emitting bootstrap step markers."""

import contextlib
import io
import os
import sys

import check_wsl_prereqs
import configure_wslconfig
import install_rockylinux
import set_wsl_default

BOOTSTRAP_STREAM = os.environ.get("BOOTSTRAP_STREAM") == "1"


def _emit(kind: str, label: str) -> None:
    if BOOTSTRAP_STREAM:
        print(f"BOOTSTRAP_STEP_{kind} {label}", flush=True)


def main() -> int:
    phases = [
        ("Check WSL prerequisites", lambda: check_wsl_prereqs.main()),
        ("Configure .wslconfig", lambda: configure_wslconfig.main([])),
        ("Install Rocky 9 WSL image", lambda: install_rockylinux.main([])),
        ("Set default WSL distro", lambda: set_wsl_default.main([])),
    ]
    configured = False
    for label, run in phases:
        _emit("START", label)
        buffer = io.StringIO()
        try:
            with contextlib.redirect_stdout(buffer):
                returncode = run()
        except BaseException:
            _emit("FAILED", label)
            raise
        for line in buffer.getvalue().splitlines():
            if line.startswith("BOOTSTRAP_STATUS="):
                if line.split("=", 1)[1] == "configured":
                    configured = True
                continue
            if line:
                print(line, flush=True)
        if returncode != 0:
            _emit("FAILED", label)
            return returncode
        _emit("DONE", label)
    print(f"BOOTSTRAP_STATUS={'configured' if configured else 'already-configured'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
