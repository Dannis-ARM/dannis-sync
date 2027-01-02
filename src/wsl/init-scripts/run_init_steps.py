#!/usr/bin/env python3
"""Run staged in-distro init scripts in a single WSL invocation.

Steps are grouped by ``stage``: stages run sequentially, while steps in the
same stage run concurrently.
"""

import json
import os
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed

_emit_lock = threading.Lock()


def emit(enabled: bool, kind: str, label: str) -> None:
    if enabled:
        with _emit_lock:
            print(f"BOOTSTRAP_STEP_{kind} {label}", flush=True)


def run_step(step: dict, stage_dir: str, base_env: dict) -> int:
    script = f"{stage_dir}/{step['script']}"
    env = base_env.copy()
    env.update(step.get("env", {}))
    result = subprocess.run(["python3", script], env=env, cwd="/", check=False)
    return result.returncode


def main() -> int:
    spec = json.load(sys.stdin)
    stage_dir = spec["stage_dir"]
    target_user = spec["target_user"]
    emit_steps = bool(spec.get("emit_steps"))
    steps = spec["steps"]

    base_env = os.environ.copy()
    base_env.update({
        "TARGET_USER": target_user,
        "PYTHONPATH": f"{stage_dir}/init-scripts",
        "STAGE_DIR": stage_dir,
    })

    stages: dict[int, list[dict]] = {}
    for step in steps:
        stages.setdefault(int(step.get("stage", 0)), []).append(step)

    for stage_index in sorted(stages):
        stage_steps = stages[stage_index]
        for step in stage_steps:
            emit(emit_steps, "START", step["label"])
        if len(stage_steps) == 1:
            step = stage_steps[0]
            returncode = run_step(step, stage_dir, base_env)
            emit(emit_steps, "DONE" if returncode == 0 else "FAILED", step["label"])
            if returncode != 0:
                return returncode
            continue

        failed = False
        with ThreadPoolExecutor(max_workers=len(stage_steps)) as executor:
            futures = {
                executor.submit(run_step, step, stage_dir, base_env): step
                for step in stage_steps
            }
            for future in as_completed(futures):
                step = futures[future]
                returncode = future.result()
                if returncode != 0:
                    failed = True
                    emit(emit_steps, "FAILED", step["label"])
                else:
                    emit(emit_steps, "DONE", step["label"])
        if failed:
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
