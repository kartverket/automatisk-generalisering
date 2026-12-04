"""`read_settings` and the typed parsers: overrides win, every field is parsed, a flag is
`true` or `false` in any case and nothing else, and a log level is a name `logging` knows.
"""

from __future__ import annotations

import logging

import pytest

from ag.runtime import env
from ag.runtime.errors import SettingsError

COMPLETE = {
    env.SCRATCH_ROOT: "/scratch",
    env.KEEP_SCRATCH: "false",
    env.RUN_ID: "run_7",
    env.PAYLOAD_ROOT: "/payloads",
    env.RUN_SCRATCH_ROOT: "/run_scratch",
}

NAMES = (*COMPLETE, env.LOG_LEVEL)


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
