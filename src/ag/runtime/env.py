"""`Settings`, the one reader of the environment, and the typed parsers it is built with.

What: `Settings`, the frozen record a run is configured by, built once by an entry point
through `read_settings`; the variable names, one constant each; the parsers,
`require_str`, `require_bool`, `log_level` and `optional`, each refusing with a
`SettingsError` that names the variable; `TRUE` and `FALSE`, the two spellings a flag
accepts.

How: `read_settings` reads the process environment once, lets the overrides it is given
win, and parses every field; nothing here runs at import. The local runner passes its
command-line values as overrides keyed by these constants, so it never reads the
environment itself. A flag is `true` or `false` without regard to case and nothing else,
so `1`, `yes` and an empty value are refused rather than guessed. A log level is a name
the `logging` module knows, `INFO` when the variable is absent.

Why: one reader keeps configuration out of every other module, and the static scan holds
it to this file (`tools/scan_sources.py`). The storage roots are one set because the
system has one deployment (ADR-0018 Direction 6, AR-R9), and no setting names an adapter,
since which adapter a toolbox holds is an import contract (ADR-0018 AR-D11, AR-D25).
"""

from __future__ import annotations

import logging
import os
from collections.abc import Mapping
from dataclasses import dataclass
from typing import TypeAlias

from ag.core.locations import StorageRoots
from ag.core.types import RunId
from ag.runtime.errors import SettingsError

SCRATCH_ROOT = "AG_SCRATCH_ROOT"
"""The directory a run's scratch root is created under; `<root>/<run id>` must not exist."""

KEEP_SCRATCH = "AG_KEEP_SCRATCH"
"""Whether the run's scratch root is kept after the dump; `TRUE` or `FALSE`."""

LOG_LEVEL = "AG_LOG_LEVEL"
"""A level name the `logging` module knows; `DEFAULT_LOG_LEVEL` when absent."""

RUN_ID = "AG_RUN_ID"
"""The run every remote path of this run is keyed by."""

PAYLOAD_ROOT = "AG_PAYLOAD_ROOT"
"""`StorageRoots.payloads`."""

RUN_SCRATCH_ROOT = "AG_RUN_SCRATCH_ROOT"
"""`StorageRoots.run_scratch`, which the scratch dump goes under."""

TRUE = "true"
FALSE = "false"
"""The two spellings a flag accepts, compared without regard to case."""

DEFAULT_LOG_LEVEL = logging.getLevelName(logging.INFO)

Values: TypeAlias = Mapping[str, str]
"""Variable names to their values, as the environment and the overrides give them."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Settings:
    """What a run is configured by, read once at the entry and passed on."""

    scratch_root: str
    keep_scratch: bool
    log_level: int
    run_id: RunId
    roots: StorageRoots


def read_settings(overrides: Values | None = None) -> Settings:
    """The settings from the process environment, with `overrides` winning: the one
    read of the environment in `ag`."""
    values: dict[str, str] = {**os.environ, **(overrides or {})}
    return Settings(
        scratch_root=require_str(values, SCRATCH_ROOT),
        keep_scratch=require_bool(values, KEEP_SCRATCH),
        log_level=log_level(values, LOG_LEVEL),
        run_id=require_str(values, RUN_ID),
        roots=StorageRoots(
            payloads=require_str(values, PAYLOAD_ROOT),
            run_scratch=require_str(values, RUN_SCRATCH_ROOT),
        ),
    )


def optional(values: Values, name: str) -> str | None:
    """The value of `name`, or None when it is absent or empty."""
    return values.get(name) or None


def require_str(values: Values, name: str) -> str:
    """The value of `name`; absent or empty is refused."""
    value = optional(values, name)
    if value is None:
        raise SettingsError(f"{name} is not set.")
    return value


def require_bool(values: Values, name: str) -> bool:
    """`name` as a flag: `TRUE` or `FALSE` without regard to case, and nothing else."""
    value = require_str(values, name)
    lowered = value.lower()
    if lowered == TRUE:
        return True
    if lowered == FALSE:
        return False
    raise SettingsError(
        f"{name}={value!r} is not {TRUE!r} or {FALSE!r}; a flag takes those two "
        "spellings, in any case, and nothing else."
    )


def log_level(values: Values, name: str) -> int:
    """`name` as a level the `logging` module knows, `DEFAULT_LOG_LEVEL` when absent."""
    value = optional(values, name) or DEFAULT_LOG_LEVEL
    levels = logging.getLevelNamesMapping()
    level = levels.get(value.upper())
    if level is None:
        raise SettingsError(
            f"{name}={value!r} is not a log level; one of {sorted(levels)}."
        )
    return level
