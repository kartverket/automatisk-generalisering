"""The fixtures' type-checker marks are exactly their calls to undeclared port methods.

What: over the syntax tree and the comments of every module under
`tests/fixtures/example_pipelines`, every call `<anything>.<port>.<method>(...)` whose
port is a `Toolbox` field and whose method the field's Protocol does not declare must
carry a `pyright: ignore` on the line of the method name; no such mark may sit anywhere
else; and a mark carries the two rules the undeclared access raises, with the rule for an
unknown result allowed where the result is returned, and nothing more.

Why: the fixtures are type-checked under strict, and an operation that calls a method the
port does not declare yet is kept, as the inventory of what the ports still have to offer.
The mark makes it type-check; without this test a mark would outlive its method, hiding a
real error once the method is declared, or a new undeclared call would be marked with a
blanket ignore. Pyright's own unnecessary-ignore report is not enabled, so this is the
check. The receiver is not named, so a helper that calls its toolbox something other
than `tb` is held to the same rule. Each rule is broken once in
`tools/break_once/cases/example_pipelines.py`.
"""

from __future__ import annotations

import ast
import io
import re
import tokenize
from dataclasses import dataclass
from pathlib import Path

import pytest

import tests.fixtures.example_pipelines as fixtures
from ag.adapters.fakes.recording import PORT_PROTOCOLS, declares

ROOT = Path(fixtures.__file__).resolve().parent
PACKAGE_ROOT = ROOT.parents[2]

MARK = re.compile(r"#\s*pyright:\s*ignore(?:\[(?P<rules>[^\]]*)\])?")
REQUIRED_RULES = frozenset({"reportAttributeAccessIssue", "reportUnknownMemberType"})
"""What an undeclared attribute access raises under strict."""
OPTIONAL_RULES = frozenset({"reportUnknownVariableType"})
"""What returning the unknown result raises; allowed only beside the required rules."""


@dataclass(frozen=True)
class Site:
    """One line of one fixture module."""

    module: str
    line: int

    def __str__(self) -> str:
        return f"{self.module}:{self.line}"


@dataclass(frozen=True)
class Mark:
    site: Site
    rules: frozenset[str] | None
    """None for a blanket ignore."""


def _modules() -> list[Path]:
    return sorted(ROOT.rglob("*.py"))


def _relative(path: Path) -> str:
    return path.relative_to(PACKAGE_ROOT).as_posix()


def undeclared_calls(path: Path) -> set[Site]:
    """The lines on which `path` calls a port method no Protocol declares."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    found: set[Site] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if not (
            isinstance(func, ast.Attribute) and isinstance(func.value, ast.Attribute)
        ):
            continue
        port, method = func.value.attr, func.attr
        if port in PORT_PROTOCOLS and not declares(port, method):
            line = func.end_lineno if func.end_lineno is not None else func.lineno
            found.add(Site(_relative(path), line))
    return found


def marks(path: Path) -> list[Mark]:
    """Every `pyright: ignore` comment in `path`, with its rules."""
    found: list[Mark] = []
    tokens = tokenize.generate_tokens(
        io.StringIO(path.read_text(encoding="utf-8")).readline
    )
    for token in tokens:
        if token.type != tokenize.COMMENT:
            continue
        match = MARK.search(token.string)
        if match is None:
            continue
        rules = match.group("rules")
        found.append(
            Mark(
                Site(_relative(path), token.start[0]),
                None
                if rules is None
                else frozenset(rule.strip() for rule in rules.split(",")),
            )
        )
    return found


def all_undeclared_calls() -> set[Site]:
    return {site for path in _modules() for site in undeclared_calls(path)}


def all_marks() -> list[Mark]:
    return [mark for path in _modules() for mark in marks(path)]


def test_every_undeclared_call_is_marked() -> None:
    marked = {mark.site for mark in all_marks()}
    unmarked = sorted(str(site) for site in all_undeclared_calls() - marked)
    assert unmarked == [], (
        "calls to methods no port declares without a pyright ignore on the line: "
        f"{unmarked}; mark them, or declare the method"
    )


def test_no_mark_sits_elsewhere() -> None:
    undeclared = all_undeclared_calls()
    stray = sorted(
        str(mark.site) for mark in all_marks() if mark.site not in undeclared
    )
    assert stray == [], (
        f"pyright ignores on lines that call no undeclared port method: {stray}; the "
        "method has been declared, so the mark goes, or the line hides another error"
    )


def test_marks_carry_only_the_allowed_rules() -> None:
    bad: list[str] = []
    for mark in all_marks():
        if mark.rules is None:
            bad.append(f"{mark.site}: blanket ignore")
        elif not REQUIRED_RULES <= mark.rules <= REQUIRED_RULES | OPTIONAL_RULES:
            bad.append(f"{mark.site}: {sorted(mark.rules)}")
    assert bad == [], (
        f"marks outside the allowed rules {sorted(REQUIRED_RULES)} plus "
        f"{sorted(OPTIONAL_RULES)} for a returned result: {bad}"
    )


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("tb.geometry.select(input=a, output=b)\n", set[int]()),
        ("tb.geometry.buffer(input=a, output=b)\n", {1}),
        ("toolbox.cartographic.simplify(\n    input=a,\n)\n", {1}),
        ("other.geometry.copy(\n    input=a, output=b\n)\n", {1}),
        ("tb.table.read_rows(input=a, fields=())\n", set[int]()),
        ("x.unknown.copy(input=a)\n", set[int]()),
    ],
    ids=["declared", "undeclared", "other-receiver", "split-call", "table", "no-port"],
)
def test_the_scan_finds_undeclared_calls_by_port_not_receiver(
    tmp_path: Path, source: str, expected: set[int]
) -> None:
    probe = tmp_path / "probe.py"
    probe.write_text(source, encoding="utf-8")
    tree = ast.parse(source)
    lines: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            value = node.func.value
            if (
                isinstance(value, ast.Attribute)
                and value.attr in PORT_PROTOCOLS
                and not declares(value.attr, node.func.attr)
            ):
                lines.add(node.func.lineno)
    assert lines == expected
