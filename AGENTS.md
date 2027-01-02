# dannis-sync

## Agent skills

### Issue tracker

Issues and specs live as markdown files under `.scratch/<feature-slug>/` in this repo (local-markdown tracker). See `docs/agents/issue-tracker.md`.

### Triage labels

The five canonical triage roles use their default label strings: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context layout: one `GLOSSARY.md` at the repo root plus `docs/adr/`. See `docs/agents/domain.md`.

## Coding guidelines

- Prefer the simplest readable solution; avoid unnecessary conditionals, defensive branches for impossible cases, and speculative abstractions.
- Do not preserve backward compatibility unless explicitly requested: replace old implementations directly, without legacy paths, wrappers, cleanup branches or compatibility shims.
- Prefer Python scripts over Bash or PowerShell unless shell-native state or platform-only APIs require them.
- PowerShell is allowed for Windows integration (registry, scheduled tasks, shortcuts/COM, UAC, Scoop bootstrap) and steps that run before Python is installed. Keep PowerShell scripts as simple as the rules above.
- Batch is only for shims that forward to Python, or for changing the caller shell's session environment variables. Do not put logic in batch files.
- Single-command installers should be expressed as `Task(command=[...])` in `src/bootstrap/registry.py` instead of standalone scripts.

## WSL provisioning (`src/wsl`)

- Windows-side scripts are Python (`wsl_common.py` shared helpers); WSL-side logic is Python under `src/wsl/init-scripts/` (`common.py` shared helpers), with iOS-specific scripts under `src/wsl/ios-setup/`. Bash is only for generated user-shell functions. Do not use PowerShell for WSL provisioning.
- Rocky 9 ships Python 3.9: in-distro scripts (`init-scripts` and `ios-setup`) must stay Python 3.9 compatible (no `X | Y` type unions, no `Path.write_text(newline=...)`, no 3.10+ stdlib APIs); verify with `wsl -d Rocky-9 -- python3 -m py_compile ...`.
- No `/mnt` access: stage assets into WSL as a tar stream over stdin, then delete the staging directory.
- Verify environment state by command exit codes (e.g. `systemctl is-enabled --quiet`), not by matching human-readable command output. Parse only structured or explicitly machine-readable output.
- Keep scripts idempotent: compare file contents before writing, skip restarts when nothing changed.
- Pin tool versions in `src/versions.json`; fetch secrets inside WSL with `bws` + `bwsw` (`BWS_ACCESS_TOKEN` passed from the Windows environment).
- Rocky Linux 9 + WSL 2 + mirrored networking only; fail fast instead of adding fallbacks.
