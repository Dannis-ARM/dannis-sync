# 01: Rework bootstrap logging + fail-soft install

**What to build:** A bootstrap run that reads clearly at a glance — nested tree (Software → Task → subprocess output), a `[n/m]` progress counter, per-task and per-Software timings, colored `✓ ✗ ⚠ →` glyphs in place of emoji — and that keeps installing after one Software fails, finishing with a summary table of every Software's outcome and exiting non-zero if anything failed. `-v` streams subprocess output live and shows DEBUG detail; the default folds subprocess noise.

**Blocked by:** None (can start immediately).

**Status:** ready-for-agent

- [ ] Add `rich` to project dependencies and route all bootstrap logging through it (including switching the agent-copy module's `print()` calls to the logger).
- [ ] Render progress as a nested tree: Software → Task → captured subprocess output, with a `[n/m]` counter on each Software node and phase separators between the proxy/bootstrap/utils/agents/VSCode stages.
- [ ] Replace emoji markers with colored Unicode glyphs (`✓ ✗ ⚠ →`) throughout.
- [ ] Report elapsed time per Task and per Software.
- [ ] Make `-v` raise the log level to DEBUG and stream subprocess stdout/stderr live; default captures subprocess output and shows a summary only on failure.
- [ ] Change the orchestrator to fail-soft: catch a Task failure, record it, continue installing Software whose dependencies are satisfied, and mark dependent Software `skipped`.
- [ ] Have the orchestrator return a per-Software outcome list (`installed` / `already-installed` / `failed` / `skipped` / `disabled`) instead of raising through.
- [ ] Render a final summary table of every Software's outcome and timing; exit non-zero if any Software failed.
- [ ] Add unit tests using `action`-based (mock) Tasks asserting the fail-soft outcome list (failed / skipped / still-ran) without spawning subprocesses.
- [ ] Write ADR `docs/adr/0001-fail-soft-bootstrap.md` recording the fail-fast → fail-soft decision and why.
