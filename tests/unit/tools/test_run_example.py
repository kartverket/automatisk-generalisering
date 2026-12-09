"""The surface-completeness run: every fixture operation runs, and the methods it
reports as undeclared are the ones no Protocol declares.

What: `run_every_stage` yields one run per call identity of every fixture stage, in the
derived order; the building selection stage, which uses declared methods only, reports
nothing undeclared, `declares` denies a method no Protocol has, and every method an
operation reports is one it denies; the list may be empty once the ports are complete.
The group splitter is checked on a synthetic sequence with the input check's leading
catalog calls. What a failure here means: an exception from an operation's body, or a
declared output no port call mentions, which the sweep reports as `OutputMissing` naming
the call; two cases in `tools/break_once/cases/example_pipelines.py` show the second,
and a test here holds that the spy's own catalog queries do not count as mentions.
"""

from __future__ import annotations

from ag.adapters.fakes.recording import PortCall, declares, recording_toolbox
from ag.core.graph import derive_stage_dependencies, topological_order
from ag.core.pipeline import flatten
from ag.ports import Attr
from tests.fixtures.example_pipelines.pipelines.building.n100_stages import SELECTION
from tests.support.memory import memory_handle
from tools import run_example


def test_every_fixture_operation_runs_and_reports_its_undeclared_methods() -> None:
    registry = flatten(run_example.PIPELINES)
    order = topological_order(
        [s.qualified_name for s in registry.stages], derive_stage_dependencies(registry)
    )

    runs = run_example.run_every_stage(registry, order)

    expected = [
        identity
        for name in order
        for stage in registry.stages
        if stage.qualified_name == name
        for identity in stage.call_identities().values()
    ]
    assert [run.identity for run in runs] == expected
    by_identity = {run.identity: run for run in runs}
    for identity in SELECTION.call_identities().values():
        assert by_identity[identity].undeclared == ()
    assert declares("geometry", "no_such_method") is False
    reported = {method for run in runs for method in run.undeclared}
    for method in reported:
        port, name = method.split(".")
        assert not declares(port, name)


def _call(port: str, method: str) -> PortCall:
    return PortCall(port=port, method=method, arguments={})


def test_the_splitter_skips_the_input_check_and_cuts_at_each_sweep() -> None:
    calls = [
        _call("table", "exists"),
        _call("table", "exists"),
        _call("geometry", "select"),
        _call("table", "exists"),
        _call("table", "data_type_of"),
        _call("geometry", "explode_multipart"),
        _call("cartographic", "simplify"),
        _call("table", "exists"),
        _call("table", "data_type_of"),
    ]

    groups = run_example.split_on_sweeps(calls)

    assert [[c.method for c in group] for group in groups] == [
        ["select"],
        ["explode_multipart", "simplify"],
    ]


def test_a_declared_output_no_call_mentions_fails_the_sweep_under_the_spy() -> None:
    toolbox, recorder = recording_toolbox()
    handle = memory_handle("never_written")

    assert toolbox.table.exists(input=handle) is False
    assert toolbox.table.exists(input=handle) is False, "asking is not a mention"
    toolbox.geometry.select(input=handle, where=Attr.is_null("x"), output=handle)
    assert toolbox.table.exists(input=handle) is True
    assert [c.method for c in recorder.calls] == [
        "exists",
        "exists",
        "select",
        "exists",
    ]
