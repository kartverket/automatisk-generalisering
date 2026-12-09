"""Cases for the worked examples under `tests/fixtures/example_pipelines`: the output
sweep over the building selection stage, the import guard, the marks on calls to
undeclared port methods and the scan behind them, the surface-completeness run, and the
spy's answer to what a port declares.
"""

from __future__ import annotations

from ..engine import Case, tests_in

BUILDING_OPS = "tests/fixtures/example_pipelines/operations/building/__init__.py"
ROAD_OPS = "tests/fixtures/example_pipelines/operations/road/__init__.py"
SOURCES = "tests/fixtures/example_pipelines/sources.py"
RECORDING = "src/ag/adapters/fakes/recording.py"
T_STAGE = "tests/conformance/test_stage_entry.py"
T_IMPORT = "tests/static/test_fixtures_import_without_engine.py"
T_MARKS = "tests/static/test_fixture_ignores.py"
T_RUN = "tests/unit/tools/test_run_example.py"

MARK = "  # pyright: ignore[reportAttributeAccessIssue, reportUnknownMemberType]"
EXPLODE = "    tb.geometry.explode_multipart(input=selected, output=output)\n"

CASES: tuple[Case, ...] = (
    Case(
        "E1",
        "the explode operation returns without writing its output",
        BUILDING_OPS,
        ((EXPLODE, "    pass\n"),),
        tests_in(
            T_STAGE,
            "test_the_selection_stage_runs_to_completion[memory]",
        )
        + tests_in(
            T_RUN,
            "test_every_fixture_operation_runs_and_reports_its_undeclared_methods",
        ),
    ),
    Case(
        "E2",
        "a fixture module imports the engine",
        SOURCES,
        (
            (
                "from __future__ import annotations\n",
                "from __future__ import annotations\n\nimport arcpy  # probe\n",
            ),
        ),
        tests_in(T_IMPORT, "test_every_fixture_module_imports_with_arcpy_blocked"),
    ),
    Case(
        "E3",
        "an undeclared call loses its mark",
        BUILDING_OPS,
        (
            (
                f"    tb.geometry.copy(input=input, output=prepared){MARK}\n",
                "    tb.geometry.copy(input=input, output=prepared)\n",
            ),
        ),
        tests_in(T_MARKS, "test_every_undeclared_call_is_marked"),
    ),
    Case(
        "E4",
        "a declared call carries a mark",
        BUILDING_OPS,
        ((EXPLODE, f"{EXPLODE[:-1]}{MARK}\n"),),
        tests_in(T_MARKS, "test_no_mark_sits_elsewhere"),
    ),
    Case(
        "E5",
        "a mark carries a rule outside the allowed set",
        BUILDING_OPS,
        (
            (
                f"    tb.geometry.copy(input=input, output=prepared){MARK}\n",
                "    tb.geometry.copy(input=input, output=prepared)"
                "  # pyright: ignore[reportAttributeAccessIssue, reportUnknownMemberType, "
                "reportCallIssue]\n",
            ),
        ),
        tests_in(T_MARKS, "test_marks_carry_only_the_allowed_rules"),
    ),
    Case(
        "E6",
        "a helper names its toolbox differently and drops a mark",
        ROAD_OPS,
        (
            (
                "def _repair_geometry(*, features: In, output: Out, errors: Out, tb: Toolbox) -> None:\n",
                "def _repair_geometry(*, features: In, output: Out, errors: Out, toolbox: Toolbox) -> None:\n",
            ),
            (
                f"    tb.geometry.validate_geometry(input=features, output=errors){MARK}\n"
                f"    tb.geometry.make_valid(input=features, output=output){MARK}\n",
                "    toolbox.geometry.validate_geometry(input=features, output=errors)\n"
                f"    toolbox.geometry.make_valid(input=features, output=output){MARK}\n",
            ),
        ),
        tests_in(T_MARKS, "test_every_undeclared_call_is_marked"),
    ),
    Case(
        "E7",
        "a road operation drops a declared output",
        ROAD_OPS,
        (
            (
                f"    tb.geometry.point_on_surface(input=clusters, output=output){MARK}\n",
                "    pass\n",
            ),
        ),
        tests_in(
            T_RUN,
            "test_every_fixture_operation_runs_and_reports_its_undeclared_methods",
        ),
    ),
    Case(
        "E8",
        "the spy declares every method",
        RECORDING,
        (
            (
                '    return inspect.isfunction(found) and not method.startswith("_")\n',
                "    return True\n",
            ),
        ),
        tests_in(
            T_RUN,
            "test_every_fixture_operation_runs_and_reports_its_undeclared_methods",
        )
        + tests_in(T_MARKS, "test_no_mark_sits_elsewhere"),
    ),
    Case(
        "E9",
        "the scan reports the receiver's line, not the method's",
        T_MARKS,
        (
            (
                "            line = func.end_lineno if func.end_lineno is not None else func.lineno\n",
                "            line = func.lineno\n",
            ),
        ),
        tests_in(
            T_MARKS,
            "test_the_scan_finds_undeclared_calls_by_port_not_receiver[split-call]",
        ),
    ),
)

SUITE: tuple[str, ...] = (
    "tests/unit/fixtures",
    "tests/unit/tools/test_run_example.py",
    "tests/static/test_fixture_ignores.py",
    "tests/static/test_fixtures_import_without_engine.py",
    "tests/conformance/test_stage_entry.py",
)
