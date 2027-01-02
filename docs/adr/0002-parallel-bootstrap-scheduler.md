# Parallel bootstrap scheduler

Bootstrap originally ran Software strictly one after another in `INSTALL_ORDER`. Almost all of the wall-clock time is spent waiting on subprocesses, package managers, downloads, and WSL provisioning, so the serial loop left most of the machine idle and relied on list position for ordering.

We replaced the serial loop with a dependency-aware scheduler:

- Each Software is a node in a DAG; `depends_on(...)` declares ordering explicitly. Independent Software run concurrently on a thread pool (default 32 workers, overridable with `--jobs` / `BOOTSTRAP_MAX_WORKERS`).
- Tasks inside one Software still run sequentially; a Software is only scheduled after all dependencies have succeeded.
- Named resource locks (`Software(resources=...)`, `Task(resources=...)`) serialize components that mutate shared state: `scoop`, `user-path`, `agent-config`, `firewall`, and `uac`. Locks are acquired atomically in sorted order, so concurrent tasks cannot deadlock.
- Fail-soft semantics are unchanged: a failed Software skips its transitive dependents while unrelated Software continue. Results are stored by registration index, so the summary order and exit code remain deterministic.
- Events are emitted through a lock and carry the component name, so interleaved progress lines remain attributable to a Software.

Why threads rather than processes: work is I/O-bound and each Task already spawns an external process, so threads avoid pickling constraints and let the existing Task/action seams and tests remain unchanged. The cost is that a badly behaved Task could touch shared state without declaring a lock; the registry tests check dependency validity and the known shared-resource users.
