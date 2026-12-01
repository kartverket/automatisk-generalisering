"""A finding of a static check, and its severity.

What: `Severity.ERROR` aborts a run and `Severity.WARNING` is reported and does not;
`Finding` is one such report with where it applies.

Why: its own module, so that run selection can report findings without importing the
validation checks. The line between the severities is whether the finding describes
something that will produce a wrong result or something that only wastes work.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class Severity(Enum):
    """ERROR aborts the run; WARNING is reported and does not."""

    ERROR = "error"
    WARNING = "warning"


@dataclass(frozen=True)
class Finding:
    """One report of a static check: its severity, where it applies, and the message."""

    severity: Severity
    where: str
    message: str

    def __str__(self) -> str:
        return f"{self.severity.value}: {self.where}: {self.message}"
