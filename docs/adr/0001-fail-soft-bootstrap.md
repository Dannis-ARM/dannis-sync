# Fail-soft bootstrap

Bootstrap originally aborted the entire install run the moment any Software failed, raising the error up through the orchestrator. We switched to fail-soft: a failed Software is recorded and the run continues installing Software that does not depend on it, with dependents marked `skipped`. The entry point renders a per-Software summary and exits non-zero if anything failed.

Why: in an environment-setup run, one broken tool (say Java) should not prevent unrelated tools (PowerShell, GitHub CLI) from installing. Fail-soft lets a single run complete as much as possible and report every outcome at once, instead of forcing repeated re-runs to discover each broken piece one at a time. The cost is that a failed core dependency (Scoop) now surfaces as a long list of `skipped` dependents rather than an early abort — honest information, but noisier.
