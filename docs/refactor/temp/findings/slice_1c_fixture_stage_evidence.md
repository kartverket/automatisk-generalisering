# Slice 1c evidence: the fixture stage end to end

**Status:** FILLED, 2026-12-10, the image run included. Opened for the change that makes
`tests/fixtures/example_pipelines/` live, runs the building selection stage through the
stage entry on both adapters, lifts the recording spy and the surface-completeness run,
lifts the road declaration tests, and adds the arcpy-blocked import guard. Every check
below is engine-free; the one engine run is the image run.

## What landed

- `tests/fixtures/example_pipelines/` imports as `tests.fixtures.example_pipelines.*`, is
  type-checked under strict, formatted and linted: the two exclusions in `pyproject.toml`
  (`[tool.ruff] extend-exclude`, `[tool.pyright] exclude`) are gone, with the comments that
  announced them. Every module's banner is rewritten to the docstring convention; nothing
  in the package names a template, a target path or a working label. Import homes: `In`,
  `Out`, `INJECTED`, `ScratchScope`, `Handles` and `handle` from `ag.core.handles`,
  `operation` from `ag.core.operations`. `pipelines/building/n100_objects.py` loses
  `ADDRESSED_BUILDINGS`, which nothing produced (`template_review.md`, fixtures row), and
  its two unused imports. Every location is `s3://`: the ten `gs://` locations went, and
  with them every passage that argued from a second environment (placement, GCS, on-prem,
  the copy to the cloud, the pipeline's `external_inputs`, which no longer exists), since
  ADR-0018 AR-R9 decided there is none and the first system stores on S3 alone. The open
  and restricted sources are told apart by their `classification` field, which they already
  carried; the deliberately inconsistent `N100_BUILDING_POLYGONS` publication stays, its
  docstring saying it waits for a location that carries a storage classification (T5.6).
- The eight positional `Attr("...")` calls are structured leaves. What forces them is
  that `Attr` has only static constructors (`src/ag/ports/predicates.py`, `Attr.cmp`,
  `Attr.in_`, `Attr.is_null`, `Attr.raw`), so a positional call is a type error and a
  runtime error. By site, in `operations/road/__init__.py` unless said otherwise:
  `select_source_roads`: `Attr.cmp(ROAD_CLASS, Comparison.LE, config.minimum_class)`;
  `join_admin_attributes`: `Attr.is_null(MUNICIPALITY)`; `_normalize_admin_codes`:
  `Attr.is_null(VALID_TO)`; `merge_divided_highways`: `Attr.cmp(DIVIDED, Comparison.EQ,
  1)`; `resolve_ramps`: `Attr.cmp(IS_RAMP, Comparison.EQ, 1)`;
  `resolve_road_railway_conflicts`: `Intersects(railway) | Attr.cmp(BRIDGE, Comparison.EQ,
  0)`; `thin_road_network`: the subquery against `merge_report` is `read_rows` over the
  report's `FEATURE_ID` followed by `Attr.in_(FEATURE_ID, merged_ids)`;
  `operations/building/__init__.py` `data_selection`: `read_rows` over the codes table's
  `CODE`, then `Attr.in_(BUILDING_TYPE, wanted)`, T2.1's form. The field names new to the
  module (`VALID_TO`, `DIVIDED`, `IS_RAMP`, `BRIDGE`, `DELTA_M`) are declared once beside
  `ROAD_CLASS`. No rewrite uses `Attr.raw`, so `tests/static/test_attr_raw_count.py`, which
  scans `src/ag` only, has nothing uncounted here.
- Every call to a method no Protocol declares carries
  `# pyright: ignore[reportAttributeAccessIssue, reportUnknownMemberType]` on the line of
  the method name: 59 lines in `operations/road/__init__.py`, 7 in
  `operations/building/__init__.py`. The two results an operation uses, `graph.degree`
  and `graph.connected_components`, are returned through `_degree` and
  `_connected_components` with the result type each method will declare, so the rows built
  from them type-check; those two return lines carry `reportUnknownVariableType` as well.
  `operations/pending_values.py` holds `DissolveOption` and `VertexPosition`, the value
  types of two undeclared methods, once for both objects; they go with `dissolve` and
  `extract_vertices`.
- `tests/static/test_fixture_ignores.py`: over the syntax tree and the comments of every
  fixture module, the set of lines with a `pyright: ignore` equals the set of lines calling
  `<anything>.<port>.<method>` where `port` is a `Toolbox` field (read from the dataclass
  through `ag.adapters.fakes.recording.PORT_PROTOCOLS`) and the field's Protocol does not
  declare `method`; a mark carries the two required rules and at most
  `reportUnknownVariableType`; a blanket ignore is refused. The receiver is not named, so a
  helper that calls its toolbox `toolbox` is held to the rule. Pyright's own
  `reportUnnecessaryTypeIgnoreComment` is not enabled in `pyproject.toml`, so this test is
  what retires a mark when its method is declared; the plan's slice 4 entry says so.
- The building selection stage: `data_selection` (read the codes, select with `Attr.in_`)
  and the new `explode_buildings` (`explode_multipart`), over the three methods the port
  declares. `Selection.single_part` is new; `SELECTED` is produced by the explode, and
  `selected` is internal to the stage. `tests/conformance/test_stage_entry.py` runs the
  stage through the stage entry on both adapters: `prepare`, the two inputs seeded into the
  stage workspace, `run_prepared`; the intermediate holds types `[1, 2]` and the output
  `[1, 2, 2]` from a case of three polygons, one of them two-part. The module docstring
  says why an end-to-end stage test sits in the conformance suite.
- `runtime/stage_entry.py`: `run_operations` is `prepare(stage, manager)` followed by
  `run_prepared(stage, manager, toolbox)`. `prepare` materialises every declared handle,
  which refuses two names the engine treats as one before anything is created, then creates
  the workspaces; `run_prepared` materialises again (`manager.handle` is idempotent), checks
  the inputs on the verbatim line R11 needles, dispatches and sweeps. `materialize` is the
  shared pass. Nothing crosses the seam but the stage, the manager and the toolbox. Two
  unit tests: the two halves equal the whole; colliding names are refused and no workspace
  exists afterwards.
- `runtime/compose.py`: `ports_on(session)`; `arcpy_ports()` is `ports_on(open_session())`.
  The conformance `Adapter` gains `ports` (`memory_ports(store)` and
  `ports_on(shared_session())`) and `seed_at(handle, case)`, which writes a case at a
  materialised handle's path outside the port, so no adapter class is built beside the
  fixture.
- `src/ag/adapters/fakes/recording.py`, the recording spy, lifted with its `__getattr__`
  form and four `cast`s, pinned in `tests/static/test_cast_count.py` with the reason.
  Added: `PORT_PROTOCOLS` (`get_type_hints(Toolbox)`), `declares(port, method)`,
  `Recorder.undeclared()`, and `record(..., mentions=False)` for the two catalog methods.
  `_EMPTY_RESULTS` is trimmed from the template's nine entries to the three methods whose
  result a fixture operation uses (`read_rows`, `degree`, `connected_components`); the
  other six named methods no fixture and no Protocol has, and an entry is added when an
  operation first uses a result.
  The last is a correction: the template's `exists` recorded its own argument before
  answering, so every handle existed from the first question on and the sweep could never
  fail under the spy; the first break-it-once run of E7 showed it (below).
- `tools/run_example.py`, lifted with changes: no `sys.path` insert; the placement and
  run-selection sections are gone (`Pipeline.external_inputs` and
  `policy.pipeline_environment` are not lifted, ADR-0018 AR-R9; `core/selection.py` is a
  later lift); `_DryRunFileManager` is not lifted at all, since `run_prepared` on the real
  manager creates nothing, which the seam made possible; the stage inputs are marked
  present on the recorder before the run; the group splitter ignores the input check's
  leading catalog calls; every operation's calls and its undeclared methods are printed and
  returned as `OperationRun` values. Test: `tests/unit/tools/test_run_example.py`.
- `tests/unit/fixtures/test_road_operations.py`: the signature test, the config test and
  the spy run of `thin_road_network`, lifted; the template's three tests of what the
  decorator refuses at a declaration site are not, since `tests/unit/core` holds them;
  `local_scope` and `local` in `tests/support/local_scope.py`
  with the scope's namespace set. The template's ArcPy test is not lifted; the conformance
  stage test is its engine-facing counterpart.
- `tests/static/test_fixtures_import_without_engine.py`: a subprocess with a meta path
  finder that raises on `arcpy` imports every fixture module and prints the count, held to
  the count the test finds; E2 is what shows the finder bites.
- `tools/break_once/cases/example_pipelines.py`, E1 to E9, and its suite.
- Records: `implementation_plan.md` §2.2 slice 1c (the fixture bullet, the done-when spy
  line) and slice 4 (done-when: the marks and the placeholders retire per method);
  `TASKS.md` T2.1 (status, the subquery bullet, files touched), T0.3, T2.10 and T5.3
  (files touched), T2.15 (the seam), new T7.10 (the filesystem half of §2.6) and new T5.6
  (the destinations item) with their order-table rows, T7.8's closing paragraph;
  `DECISIONS.md` A17.7 struck as retired with where the fix is, and the A17 group
  destination line now naming `tests/fixtures/example_pipelines/` (both approved by the
  architect, 2026-12-09); `02-runtime.md` §2.6 (which half is enforced, which is T7.10) and §4.2
  (the two halves); `03-architecture.md` §7 tree line (`recording.py (the recording spy)`);
  `docs/terminology.md` row `recording spy`; `docs/contributing/testing.md` layout lines
  for `support/` and `fixtures/`; the template `README.md` rows for the lifted files and the
  verification table; `tests/fixtures/__init__.py` docstring.

## Departures from the handoff, the template and the plan, and why

1. **Option C for the type checker, not the handoff's (a).** `docs/refactor/template_code/ag/`
   no longer holds `operations/`, `pipelines/`, `tuning/`, `sources.py` or `products.py`;
   the fixtures are the only copy. Removing the operations with undeclared methods would
   have deleted the road example, about 1,640 of the package's 2,418 lines, recoverable
   through git alone. The marks keep every operation checked for everything but the
   undeclared access, and the guard retires them. Architect's decision D1.
2. **Three declared methods in the skeleton, not two**: `read_rows` beside `select` and
   `explode_multipart`, because T2.1 names the lookup form. Plan text changed with the
   architect's approval (D2); the approved done-when text for the spy likewise (E1).
3. **The seam keeps the order**: materialise, then create. The reviewer's point that a
   bad handle name must fail before anything is created holds; `prepare` does both and
   `run_prepared` materialises again.
4. **`_DryRunFileManager` not lifted** where the review verdict kept it in `tools/`: the
   seam removes its reason, since `run_prepared` creates nothing.
5. **The spy's catalog queries are not mentions.** The template's `exists` was vacuous;
   `record(mentions=False)` is the fix, with a unit test.
6. **Two typed helpers** for the graph results, each carrying a third ignore rule on its
   return line; the alternative, annotating the assignment, left the result partially
   unknown and the error cascading into `_node_rows`.
7. **`pending_values.py`** for the two value types `ag.ports` does not have: one
   declaration for both objects, rather than a road-module import from the building
   operations or two placeholders.
8. **The terminology row cites `03-architecture.md` §7**, the tree, where the term appears,
   not §7.6 (Contract tests), which does not mention the spy; the headword check reads the
   whole document, so either anchor passes, and the one that names the spy is cited.
9. **T2.1 stays open** on the `calculate_field` expression in `finalize_road_attributes`:
   a CQL `case when` with two subqueries, an argument to an undeclared method, with no
   decision naming the expression language (`implementation_plan.md` §7.6). Architect's
   decision E2.
10. **A17.4 and A17.7 are not struck.** Their text says they retire with the fix; striking
    an A-item needs the architect's approval of the exact change, which was not asked for
    here. They are listed for that decision below.
11. **The fixtures' locations and docstrings were rewritten here**, where T7.8 and the plan
    left them to the destinations item. The item had no task row; it has one now (T5.6), and
    what it still owns is the mechanism by which a location carries a storage classification,
    `check_publications`, and the sentences that wait for both. Architect's decision,
    2026-12-09: "we will not implement gs (not ever, but not next year) it would be
    confusing for other devs having it in the example."
12. **The template copies remain**: `recording_toolbox.py`, `tools/run_example.py` and
    `tests/unit/test_road_operations.py` under `template_code/` were not deleted, since
    nothing asked for it; the README rows now point at the lifted files.

## Counts

- The fixture package before: 2,418 lines, the road example (operations with tuning,
  pipeline) 1,637. After: 2,435 and 1,656.
- Pyright strict over the package renamed to its new import root, before any other change:
  484 errors in 5 files (`operations/road/__init__.py` 229, `pipelines/road/n100.py` 160,
  `pipelines/building/n100_stages.py` 55, `operations/building/__init__.py` 38,
  `pipelines/building/n100_objects.py` 2). After: `0 errors, 0 warnings, 0 informations`.
- Marks: 66 lines, 59 in the road operations and 7 in the building operations.
- The surface-completeness run, `python -m tools.run_example`, 2026-12-09: `16 operations
  ran to completion.` and `29 methods no port declares yet:` `cartographic.collapse_to_centerline`,
  `cartographic.displace_features`, `cartographic.propagate_displacement`,
  `cartographic.select_network`, `cartographic.simplify`, `cartographic.smooth`,
  `geometry.buffer`, `geometry.cluster_points`, `geometry.copy`, `geometry.densify`,
  `geometry.difference`, `geometry.dissolve`, `geometry.extract_vertices`,
  `geometry.intersection`, `geometry.make_valid`, `geometry.merge`,
  `geometry.nearest_neighbors`, `geometry.point_on_surface`, `geometry.snap`,
  `geometry.spatial_join`, `geometry.split_at_points`, `geometry.validate_geometry`,
  `graph.connected_components`, `graph.degree`, `table.add_field`, `table.calculate_field`,
  `table.join_field`, `table.map_fields`, `table.write_table`. The building selection stage
  reports `undeclared: none` for both operations.

## Hook results

Full check: `uv run --locked --extra dev pre-commit run --all-files`, 2026-12-09.

- `ruff format --check`: sandbox-blocked, `Permission denied (os error 13)` on the parent
  repository's `.git`; the hook reported `516 files already formatted` beside the denial,
  and on the 38 changed Python files named explicitly: `38 files already formatted`.
- `ruff check`: sandbox-blocked, same cause, `Found 1 error` being the `E902`; on the same
  38 files: `All checks passed!`.
- `pyright strict`: Passed (`0 errors, 0 warnings, 0 informations`).
- `import contracts (.importlinter)`: Passed (`Contracts: 24 kept, 0 broken.`).
- `source scans`: Passed.
- `pytest -m "not arcpy"`: Passed (`847 passed, 60 deselected`).
- `break-it-once case tables`: Passed (`258 cases in 12 set(s); needles match, targets
  collect`).
- `design record consistency`: Passed (`all checks passed`).
- `terminology anchors and headwords`: Passed (`all terminology checks passed`).

## Break-it-once runs

`python -m tools.break_once example_pipelines`, 2026-12-09: `7 cases, 0 unexpected`; after
the last restore, the set's suite `20 passed, 1 skipped` (the ArcPy parameter). E1, the
explode operation edited to `pass`, failed both targets with the same error, under the
in-memory adapter and under the spy:

```
ag.runtime.errors.OutputMissing: n100/building/selection:explode_buildings declared
output='single_part' but nothing exists at '<root>/n100_building_selection__pod00000.gdb/single_part':
the tool completed without writing, and an empty selection and a silent no-op look the same
from here.
```

E2 (`import arcpy` in `sources.py`): the subprocess traceback ends in the finder's
`ImportError`. E3 (a mark dropped), E4 (a mark on a declared call), E5 (a mark with
`reportCallIssue`), E6 (`_repair_geometry` renames `tb` to `toolbox` and drops one mark):
each failed its guard test naming the file and line. E7 (`_representative_points` drops
`point_on_surface`, so `resolve_ramps` never mentions `output_points`):

```
ag.runtime.errors.OutputMissing: n100/road/network:resolve_ramps declared
output_points='ramp_points' but nothing exists at 'surface_completeness/n100_road_network__pod00000.gdb/ramp_points': ...
```

The first run of the set, before the spy's `mentions=False`, reported E7 `UNEXPECTED (exit
0)`: the spy's `exists` had noted its own argument and answered yes. That run is why the
correction exists; the second run is the one above.

`python -m tools.break_once runtime`, 2026-12-09, after the seam: `21 cases, 0 unexpected`;
`208 passed` after the last restore. R11, the `check_inputs(...)` line deleted from
`run_prepared`, failed its target with a `PortContractError` from the fake's `read_rows`
on the unseeded input, as before the split.

Three cases added on review, run the same day: runtime `22 cases, 0 unexpected`,
example_pipelines `9 cases, 0 unexpected`. R22 swaps the two lines of `prepare`, so the
workspaces are created before the handle names are checked; the colliding-names test
failed with `assert not store.is_workspace(...)`, the stage geodatabase existing. E8 makes
`declares` answer True for every method; `test_run_example` failed on
`assert declares("geometry", "no_such_method") is False` and the ignore guard's
`test_no_mark_sits_elsewhere` reported all 66 marks as stray. E9 makes the scan report the
receiver's line instead of the method's; the `split-call` parameter, a chain broken across
lines, failed with `{2} == {3}`.

## The image run, prepared

The command in `docs/contributing/testing.md`, unchanged, runs `tests/conformance` and
`tests/engine` under `-m arcpy`, which now collects
`tests/conformance/test_stage_entry.py::test_the_selection_stage_runs_to_completion[arcpy]`.
What the pasted output shows: whether `prepare` creates the stage workspace as a file
geodatabase the engine describes as a workspace, whether the two inputs seeded into it
through `gdb.seed` (a polygon feature class and a table) are found by `check_inputs`,
whether `select` with `Attr.in_` over the two codes read back from the table keeps types 1
and 2, whether `explode_multipart` yields three rows from them, and whether the sweep
accepts both outputs. On a failure the assertion prints the sorted types read back.

**Result:** run by the architect 2026-12-10, output pasted: `collected 90 items / 30
deselected / 60 selected`, `tests/conformance/test_stage_entry.py .`, `60 passed, 30
deselected in 104.80s`. The stage ran to completion on ArcPy; every point listed above held.

## Observations, not decided here

- A17.4 retires when T2.1 closes (the architect's decision, 2026-12-09); A17.7 is struck.
  The text for A17.4, in the form the file uses, for that day:
  "**A17.4** retired <date>: `thin_road_network`'s `exempt` is `read_rows` over the merge
  report then `Attr.in_` (2026-12-09), and `finalize_road_attributes`' `calculate_field`
  expression became <what T2.1 chose>."
- The cost of the break-it-once rule, measured on this branch 2026-12-09 with `date`
  around each command: full pre-commit 9.6 s; pyright 4.5 s; `pytest -m "not arcpy"`
  3.3 s; `break_once --check` over 12 sets and 255 cases 0.4 s; `lint-imports` 0.1 s;
  the mutation runs, by hand and never in CI, runtime 9.6 s for 21 cases and
  example_pipelines 2.7 s for 7, about 0.4 s a case. CI runs `--check` only
  (`.pre-commit-config.yaml`, the `break-once-check` hook; `.github/workflows/checks.yml`
  runs pre-commit), so CI time does not grow with the number of cases; what grows is
  keeping the needles in step with the code, which the architect judges the larger cost,
  and both acceptable today. The rule stands as written; the question is kept open, to
  reopen when the full pre-commit run passes about 60 s or a set's needles need repair
  more than occasionally.
- The filesystem half of `02-runtime.md` §2.6 is T7.10, open; the import guard enforces
  the `arcpy` half only, and the record says so.
- `tests/static/test_attr_raw_count.py` scans `src/ag` only; an `Attr.raw` in a fixture
  would go uncounted. None exists today.
- `docs/refactor/template_code/` still holds `ag/adapters/fakes/recording_toolbox.py`,
  `tools/run_example.py` and `tests/unit/test_road_operations.py`; its `README.md` says
  where each now lives.
