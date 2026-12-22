"""`Settings`, the one reader of the environment, and the typed parsers it is built with.

What: `Settings`, the frozen record a run is configured by, built once by an entry point
through `read_settings`; `ObjectStoreSettings`, how the object store is reached, on it
when the store is configured; the variable names, one constant each; the parsers,
`require_str`, `require_bool`, `log_level`, `optional` and `object_store`, each refusing
with a `SettingsError` that names the variable; `TRUE` and `FALSE`, the two spellings a
flag accepts.

How: `read_settings` reads the process environment once, lets the overrides it is given
win, and parses every field; nothing here runs at import. The local runner passes its
command-line values as overrides keyed by these constants, so it never reads the
environment itself. A flag is `true` or `false` without regard to case and nothing else,
so `1`, `yes` and an empty value are refused rather than guessed. A log level is a name
the `logging` module knows, `INFO` when the variable is absent. The store's four
variables are read all or none: none gives no store, some is refused naming the missing
ones, and no message echoes a value, since two of them are credentials. The two keys are
hidden from the record's repr for the same reason.

Why: one reader keeps configuration out of every other module, and the static scan holds
it to this file (`tools/scan_sources.py`). The storage roots are one set because the
system has one deployment (ADR-0018 Direction 6, AR-R9), and no setting names an adapter,
since which adapter a toolbox holds is an import contract (ADR-0018 AR-D11, AR-D25).
The store is optional because the local runner needs none, and a half-configured store is
refused at the entry rather than at the first upload. The credentials arrive as
environment variables from the deployment, and the adapter that uses them never imports
this module: the composition root passes the values on.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Mapping
from dataclasses import dataclass, field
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

ROOT_VARIABLES: Mapping[str, str] = {
    "payloads": PAYLOAD_ROOT,
    "run_scratch": RUN_SCRATCH_ROOT,
}
"""Each `StorageRoots` field to the variable it is read from; the one pairing, used by
`read_settings` and the startup check."""

OBJECT_STORE_ENDPOINT = "AG_OBJECT_STORE_ENDPOINT"
"""`ObjectStoreSettings.endpoint`: the store's host and port, without a scheme."""

OBJECT_STORE_ACCESS_KEY = "AG_OBJECT_STORE_ACCESS_KEY"
"""`ObjectStoreSettings.access_key`; a credential, never echoed."""

OBJECT_STORE_SECRET_KEY = "AG_OBJECT_STORE_SECRET_KEY"
"""`ObjectStoreSettings.secret_key`; a credential, never echoed."""

OBJECT_STORE_SECURE = "AG_OBJECT_STORE_SECURE"
"""`ObjectStoreSettings.secure`, whether the store is reached over TLS; `TRUE` or `FALSE`."""

OBJECT_STORE_NAMES = (
    OBJECT_STORE_ENDPOINT,
    OBJECT_STORE_ACCESS_KEY,
    OBJECT_STORE_SECRET_KEY,
    OBJECT_STORE_SECURE,
)
"""The store's variables, read all or none."""

TRUE = "true"
FALSE = "false"
"""The two spellings a flag accepts, compared without regard to case."""

DEFAULT_LOG_LEVEL = logging.getLevelName(logging.INFO)

Values: TypeAlias = Mapping[str, str]
"""Variable names to their values, as the environment and the overrides give them."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ObjectStoreSettings:
    """How the object store is reached. Both keys are hidden from the repr, so a logged
    `Settings` carries no credential."""

    endpoint: str
    access_key: str = field(repr=False)
    secret_key: str = field(repr=False)
    secure: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class Settings:
    """What a run is configured by, read once at the entry and passed on. `object_store`
    is None when no store is configured, as in a local run."""

    scratch_root: str
    keep_scratch: bool
    log_level: int
    run_id: RunId
    roots: StorageRoots
    object_store: ObjectStoreSettings | None = None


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
            **{root: require_str(values, name) for root, name in ROOT_VARIABLES.items()}
        ),
        object_store=object_store(values),
    )


def object_store(values: Values) -> ObjectStoreSettings | None:
    """The store's settings when every one of `OBJECT_STORE_NAMES` is set, None when none
    is; some set and some not is refused, naming the missing ones and echoing no value."""
    missing = [name for name in OBJECT_STORE_NAMES if optional(values, name) is None]
    if len(missing) == len(OBJECT_STORE_NAMES):
        return None
    if missing:
        raise SettingsError(
            f"{', '.join(missing)} not set; the object store is configured by all of "
            f"{', '.join(OBJECT_STORE_NAMES)} or by none."
        )
    return ObjectStoreSettings(
        endpoint=require_str(values, OBJECT_STORE_ENDPOINT),
        access_key=require_str(values, OBJECT_STORE_ACCESS_KEY),
        secret_key=require_str(values, OBJECT_STORE_SECRET_KEY),
        secure=require_bool(values, OBJECT_STORE_SECURE),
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
