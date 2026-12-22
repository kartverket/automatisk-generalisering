"""`read_settings` and the typed parsers: overrides win, every field is parsed, a flag is
`true` or `false` in any case and nothing else, a log level is a name `logging` knows, and
the store's variables are read all or none with no credential in a repr or a message.
"""

from __future__ import annotations

import dataclasses
import logging
from itertools import combinations

import pytest

from ag.core.locations import StorageRoots
from ag.runtime import env
from ag.runtime.errors import SettingsError

COMPLETE = {
    env.SCRATCH_ROOT: "/scratch",
    env.KEEP_SCRATCH: "false",
    env.RUN_ID: "run_7",
    env.PAYLOAD_ROOT: "/payloads",
    env.RUN_SCRATCH_ROOT: "/run_scratch",
}

STORE = {
    env.OBJECT_STORE_ENDPOINT: "store.example:9000",
    env.OBJECT_STORE_ACCESS_KEY: "the-access-key",
    env.OBJECT_STORE_SECRET_KEY: "the-secret-key",
    env.OBJECT_STORE_SECURE: "true",
}

NAMES = (*COMPLETE, env.LOG_LEVEL, *STORE)

PARTIAL = [
    frozenset(present)
    for size in range(1, len(STORE))
    for present in combinations(sorted(STORE), size)
]
"""Every subset of the store's variables that is neither empty nor complete."""


def _present_ids(present: frozenset[str]) -> str:
    return "+".join(sorted(name.removeprefix("AG_OBJECT_STORE_") for name in present))


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in NAMES:
        monkeypatch.delenv(name, raising=False)


def test_every_field_is_read_through_its_parser() -> None:
    settings = env.read_settings({**COMPLETE, env.LOG_LEVEL: "debug"})

    assert settings.scratch_root == "/scratch"
    assert settings.keep_scratch is False
    assert settings.log_level == logging.DEBUG
    assert settings.run_id == "run_7"
    assert settings.roots.payloads == "/payloads"
    assert settings.roots.run_scratch == "/run_scratch"
    assert settings.object_store is None


def test_every_storage_root_is_paired_with_a_variable() -> None:
    assert set(env.ROOT_VARIABLES) == {
        root.name for root in dataclasses.fields(StorageRoots)
    }


def test_the_store_is_read_when_every_variable_is_set() -> None:
    settings = env.read_settings({**COMPLETE, **STORE})

    assert settings.object_store == env.ObjectStoreSettings(
        endpoint="store.example:9000",
        access_key="the-access-key",
        secret_key="the-secret-key",
        secure=True,
    )


def test_the_keys_are_absent_from_the_repr() -> None:
    settings = env.read_settings({**COMPLETE, **STORE})

    shown = repr(settings)
    assert "store.example:9000" in shown
    assert "the-access-key" not in shown
    assert "the-secret-key" not in shown


@pytest.mark.parametrize("present", PARTIAL, ids=_present_ids)
def test_a_partial_store_is_refused_naming_the_missing_variables(
    present: frozenset[str],
) -> None:
    values = {**COMPLETE, **{name: STORE[name] for name in present}}

    with pytest.raises(SettingsError, match="or by none") as caught:
        env.read_settings(values)

    message = str(caught.value)
    for name in STORE:
        assert (name in message.split(";")[0]) is (name not in present)
    for value in STORE.values():
        assert value not in message


def test_a_store_flag_in_another_spelling_is_refused() -> None:
    values = {**COMPLETE, **STORE, env.OBJECT_STORE_SECURE: "yes"}

    with pytest.raises(
        SettingsError, match=f"{env.OBJECT_STORE_SECURE}='yes'"
    ) as caught:
        env.read_settings(values)

    assert "the-secret-key" not in str(caught.value)


def test_an_override_wins_over_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in COMPLETE.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv(env.RUN_ID, "from_environment")

    assert env.read_settings({env.RUN_ID: "from_override"}).run_id == "from_override"
    assert env.read_settings().run_id == "from_environment"


@pytest.mark.parametrize("name", sorted(COMPLETE))
def test_a_missing_variable_is_refused_by_name(name: str) -> None:
    values = {other: value for other, value in COMPLETE.items() if other != name}

    with pytest.raises(SettingsError, match=f"{name} is not set"):
        env.read_settings(values)


@pytest.mark.parametrize(
    ("spelling", "expected"),
    [("true", True), ("TRUE", True), ("False", False), ("fAlSe", False)],
)
def test_a_flag_is_true_or_false_in_any_case(spelling: str, expected: bool) -> None:
    assert env.require_bool({"FLAG": spelling}, "FLAG") is expected


@pytest.mark.parametrize("spelling", ["1", "yes", "on", "0", "no", " true"])
def test_a_flag_in_any_other_spelling_is_refused(spelling: str) -> None:
    with pytest.raises(SettingsError, match="FLAG="):
        env.require_bool({"FLAG": spelling}, "FLAG")


def test_an_empty_flag_is_not_set() -> None:
    with pytest.raises(SettingsError, match="FLAG is not set"):
        env.require_bool({"FLAG": ""}, "FLAG")


def test_the_log_level_defaults_and_parses_in_any_case() -> None:
    assert env.log_level({}, env.LOG_LEVEL) == logging.INFO
    assert env.log_level({env.LOG_LEVEL: "warning"}, env.LOG_LEVEL) == logging.WARNING


def test_a_log_level_logging_does_not_know_is_refused() -> None:
    with pytest.raises(SettingsError, match="'loud' is not a log level"):
        env.log_level({env.LOG_LEVEL: "loud"}, env.LOG_LEVEL)
