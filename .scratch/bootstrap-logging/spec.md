# Bootstrap Logging Rework

Status: ready-for-agent

## Problem Statement

Running bootstrap currently produces a flat, hard-to-scan stream of emoji-prefixed lines. The user cannot tell, at a glance, which Software is being installed, how many remain, how long each step took, or — when something fails — what got skipped because of it. A single failed install also aborts the entire run, forcing the user to re-run repeatedly to discover every broken piece.

## Solution

Rework the bootstrap console output so that:

- Output is structured as a nested tree: **Software → Task → subprocess output**.
- A global `[n/m]` counter shows progress through the Software list.
- Every Task reports its elapsed time; Software-level and phase-level timings are visible.
- Emoji markers are replaced with colored Unicode glyphs (`✓ ✗ ⚠ →`) that render reliably in Windows terminals.
- A single failed install no longer aborts the run: bootstrap continues installing Software that does not depend on the failed one, and finishes with a summary table reporting the outcome of every Software, exiting non-zero if anything failed.

The summary table and `fail-soft` behavior are the functional changes; the tree/counter/glyph changes are presentation.

## User Stories

1. As a developer running bootstrap, I want to see a clear grouping of which Task belongs to which Software, so that I can tell at a glance what is currently being installed.
2. As a developer running bootstrap, I want a global `[n/m]` counter, so that I know how far through the whole install I am and how many Software remain.
3. As a developer running bootstrap, I want each Task to print its elapsed time, so that I can spot which install is unusually slow.
4. As a developer running bootstrap, I want Software-level elapsed time, so that I can compare the cost of whole tools rather than individual steps.
5. As a developer running bootstrap, I want phase boundaries (proxy, bootstrap, utils, agents, VSCode) visually separated, so that I can navigate the long output.
6. As a developer running bootstrap on Windows, I want status glyphs that do not render as tofu boxes in the terminal, so that the output stays legible.
7. As a developer running bootstrap, I want subprocess output folded or summarized by default, so that routine install noise does not bury the progress structure.
8. As a developer running bootstrap with `-v`, I want the full subprocess output streamed live, so that I can debug a failing install.
9. As a developer running bootstrap with `-v`, I want DEBUG-level diagnostics to appear, so that I can see pre-check results and other hidden details.
10. As a developer running bootstrap, I want a single failed install to NOT abort the whole run, so that one broken tool does not force repeated re-runs.
11. As a developer running bootstrap, I want Software that depends on a failed Software to be reported as skipped (missing dependency), so that I understand why they did not run.
12. As a developer running bootstrap, I want a final summary table listing every Software with its outcome and timing, so that I can see the full result in one place.
13. As a developer running bootstrap, I want the process to exit non-zero when any Software failed, so that CI or scripts can detect failure even though the run continued.
14. As a developer running bootstrap, I want pre-checked Software reported as "already installed", so that I can distinguish "freshly installed" from "already present".

## Implementation Decisions

- **Presentation library**: adopt `rich` (add `rich` to project dependencies) for tree rendering, colored markup, rules, and the summary table. Rich is chosen over hand-rolled stdlib ANSI handling because it provides nesting, coloring, and tables for negligible cost.
- **Output structure**: a three-level tree — Software (root node) → Task (child node) → captured subprocess output (indented leaf). Phase titles use a horizontal rule rather than bare emoji banners.
- **Progress**: a `[n/m]` counter prefix on each Software node, not a progress bar (no percent-complete is computable across long-running subprocesses).
- **Glyphs**: replace emoji with colored Unicode glyphs. Status is communicated by glyph + color: `✓` green, `✗` red, `⚠` yellow, `→` default.
- **Verbosity**: `-v` raises the log level to DEBUG and streams subprocess stdout/stderr live; default captures subprocess output and shows only a summary on failure.
- **Fail-soft control flow**: the orchestrator no longer lets a failure abort the run. Each Task failure is caught and recorded; the loop continues with remaining Software whose dependencies are satisfied. Any Software whose dependency is missing gets a `skipped` outcome.
- **Outcome model**: the orchestrator returns a list of per-Software outcomes rather than raising through. Each outcome records the Software name, a status, and elapsed time. The main entry point renders this list into the summary table and chooses the exit code.
- **Status enumeration**: `installed`, `already-installed`, `failed`, `skipped` (missing dependency), `disabled`.
- **Exit code**: non-zero if any Software ended in `failed`.
- **Consistency fix**: the agent-copy module currently prints directly instead of logging; it is switched to the logger so it renders through the same rich pipeline.

## Testing Decisions

- **What makes a good test**: tests assert external behavior — which Software ran, which were skipped, which failed, and the exit code — never the rendered text or rich markup.
- **Module under test**: the orchestrator's fail-soft loop and outcome assembly.
- **Isolation technique (mock)**: Software and Task are plain dataclasses, and a Task may carry a pure-Python `action` callable instead of a script path. Tests construct Software with `action` tasks (no subprocess spawned), including one that raises, and assert the returned outcome list: the raising Software is `failed`, a dependent is `skipped`, an independent one still runs. This is mock-based isolation — the subprocess runner is replaced with in-memory callables.
- **Prior art**: no project tests currently exist; these would be the first. They are unit tests at the orchestrator boundary, not integration tests against real PowerShell/scoop.

## Out of Scope

- Restructuring subprocess scripts (`.ps1` / `.bat`) themselves — their internal output style is left as-is and only framed by the new tree.
- Structured (JSON/file) logging — output is terminal-only, human-readable.
- A real-time progress bar.
- Changing the install order or the Software registry content.

## Further Notes

- If Scoop itself fails, the summary table will show a large number of `skipped` entries, since Scoop is a dependency of nearly everything. This is honest information, not a bug.
- The fail-soft behavior is a deliberate deviation from the previous fail-fast design and is recorded as an ADR (see `docs/adr/0001-fail-soft-bootstrap.md`).
