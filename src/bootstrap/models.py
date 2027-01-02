"""
Domain models for the bootstrap system.
"""
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, List, Optional


@dataclass
class Task:
    """A single installation task that executes a script, a command, or an action.

    Exactly one of `script_path`, `command`, or `action` must be provided.
    """
    name: str
    script_path: Optional[Path] = None
    command: Optional[list[str]] = None
    action: Optional[Callable[[], Optional[str]]] = None
    description: str = ""
    always_run: bool = False
    resources: tuple[str, ...] = ()

    def __post_init__(self):
        if not self.description:
            self.description = f"Install {self.name}"
        provided = sum(
            x is not None for x in (self.script_path, self.command, self.action)
        )
        if provided != 1:
            raise ValueError(
                f"Task '{self.name}' must have exactly one of script_path, command, or action"
            )


PreCheck = Optional[Callable[[], bool]]


@dataclass
class Outcome:
    """The result of installing one Software during a bootstrap run."""
    name: str
    status: str  # installed | already-installed | configured | already-configured | failed | skipped | disabled
    elapsed: float = 0.0
    error: Optional[str] = None


@dataclass
class Software:
    """A software/tool to be installed, consisting of one or more Tasks."""
    name: str
    tasks: List[Task] = field(default_factory=list)
    dependencies: List[str] = field(default_factory=list)  # Names of other Software
    description: str = ""
    enabled: bool = True
    pre_check: PreCheck = None
    configuration: bool = False
    resources: tuple[str, ...] = ()

    def add_task(self, task: Task) -> "Software":
        self.tasks.append(task)
        return self

    def depends_on(self, *software: "Software") -> "Software":
        self.dependencies.extend(s.name for s in software)
        return self

    def uses(self, *resources: str) -> "Software":
        """Declare shared resources held for the whole Software run."""
        self.resources = tuple(dict.fromkeys((*self.resources, *resources)))
        return self

