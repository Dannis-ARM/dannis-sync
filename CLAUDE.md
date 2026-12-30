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
- Prefer Python when the script does not need shell-native state or Windows-only APIs.
- PowerShell is allowed for Windows integration (registry, scheduled tasks, shortcuts/COM, UAC, WSL, Scoop bootstrap) and steps that run before Python is installed. Keep PowerShell scripts as simple as the rules above.
- Batch is only for shims that forward to Python, or for changing the caller shell's session environment variables. Do not put logic in batch files.
- Single-command installers should be expressed as `Task(command=[...])` in `src/bootstrap/registry.py` instead of standalone scripts.
