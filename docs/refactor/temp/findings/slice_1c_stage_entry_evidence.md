# Slice 1c evidence: the stage entry and the local runner

**Status:** FILLED, 2026-12-10, the image probe included. Opened for the change that lifts
`runtime/stage_entry.py`, `core/locations.py`, `ports/archive.py` and
`staging/transfer.py`, each citing its verdict in `template_review.md`, and writes
`runtime/env.py`, `runtime/compose.py`, `runtime/stage_ref.py`, `runtime/pod.py`,
`runtime/pod_entry.py`, `runtime/local.py`, `adapters/storage/filesystem.py`,
`adapters/errors.py` and `runtime/errors.py`; the entry half of A29 (T2.13); and the
containment of the engine's import in `open_session` (T2.14, ADR-0018 AR-D27). Every
check below is engine-free; the one engine run is the probe.

## What landed

- `runtime/stage_entry.py`: `run_stage` creates `<scratch root>/<run id>`, refusing one
  that exists; builds the manager at `PodRole.POD`, partition index 0; runs
  `run_operations`; dumps the scratch root whether the operations succeeded or failed;
  deletes the root unless the settings keep it. `run_operations` materialises every
  declared handle once, creates the workspaces, checks every stage input is present
  (`StageInputMissing`), dispatches each call by keyword splat with one `ScratchScope`
  from `scope_for` and the toolbox, fills the call identity into a passing `AgError`, and
  sweeps each call's outputs through `TableOps.exists` and `data_type_of`
  (`OutputMissing`). `SUPPLIERS` maps each `Injected` kind to its supplier; a kind without
  one is `InjectionError` (`template_review.md` §5), and a unit test walks every module
  under `ag` and holds the mapping to the `Injected` subclasses it finds.
- `runtime/env.py`: `Settings` with `scratch_root`, `keep_scratch`, `log_level`, `run_id`
  and `StorageRoots`; `read_settings(overrides)` reads the environment once;
  `require_str`, `require_bool` (`true` or `false` in any case, nothing else), `log_level`
  (a name `logging` knows, `INFO` when absent) and `optional`, each refusing with
  `SettingsError` naming the variable. `require_int` not written: no consumer until the
  partition index joins the settings.
- `runtime/compose.py`: `PortSet` typed by the four Protocols, `build_toolbox(ports=)`,
  `arcpy_ports()` on the session `open_session` opens, and `NoGraphOps` in the graph slot
  while `GraphOps` has no members; its first member fails the conformance assignment there.
- `runtime/stage_ref.py`: `resolve` refuses, on the string before any import, a module
  under `ag.adapters.fakes.`, under `ag.runtime.` or outside `ag.generalization.` (the
  trailing dot included, so the package itself and `ag.generalizationx` are refused),
  checks the imported module's `__name__` again, and refuses a missing or non-`Stage`
  attribute. The tests replace `import_module`, where `stage_ref` binds it, with one that
  fails the test, so a refusal that reached the import fails whether or not the module is
  already loaded; a meta path finder would miss a module already in `sys.modules`, and the
  refused modules the tests name are.
- `runtime/pod.py`: `POD_ENTRY` and `LOCAL_ENTRY`; `tests/unit/runtime/test_pod.py` asserts
  each entry's `__name__` equals its constant.
- `runtime/pod_entry.py` and `runtime/local.py`: both read the settings once, configure
  logging at the settings' level, resolve `--stage`, compose the toolbox through
  `build_toolbox`, and call `run_stage` with the filesystem archive client; neither
  branches on where it runs and no setting names a client. The local runner takes
  `--root`, `--run-id` (default `local`) and `--keep-scratch` and passes them as settings
  overrides keyed by the variable names in `env.py`, so it reads no environment itself.
  The pod's archive root is the run-scratch storage root from the settings.
- `core/locations.py`: lifted per the verdict; `StorageRoots` from the settings,
  `for_environment` and `_dataset_of` gone (ADR-0018 AR-R9), `payload_location` typed
  `DataObject`, `scratch_dump_location(roots, run_id, stage: str, pod_stem)` taking the
  qualified name as an opaque string (B37).
- `ports/archive.py`: lifted as is, docstring to the convention. `staging/transfer.py`:
  `ScratchDumpPolicy` kept; `dump_scratch` writes the manifest as JSON at the manager's
  manifest path and uploads every entry of the root, one upload each, under the dump
  location; the duplicate Protocol, `stage_down`, `stage_up` and `SUBSTRATE` not lifted.
  `adapters/storage/filesystem.py`: the first `ArchiveClient`; copies a file or a tree,
  refuses a location with a URL scheme and a missing source as `PortContractError`,
  replaces an existing destination (ADR-0021 ST-D26).
- `staging/scratch.py`: `root`, `stage`, `pod_stem` and `manifest_path()`; the manifest
  path is settled in the constructor like every workspace path. `staging/workspace.py`:
  `MANIFEST_FILE_NAME` and `manifest_path(root)`, with the stated reason `legal_name` does
  not apply to it.
- `adapters/arcpy/session.py`: `open_session` refuses as `AdapterDefectError` when the
  engine is in `sys.modules`, snapshots `__main__`, imports, deletes every name the import
  added and rebinds every name it rebound (compared by identity), and builds the session.
  On `ExecuteError` the context's `tool_messages` is the drained buffer alone; on the two
  exact classes the exception's text is the one message. `adapters/errors.py`:
  `AdapterDefectError(AgError)`.
- Tests: `tests/unit/runtime/` (`example_stage.py` with two calls of one operation over
  `explode_multipart` and `select`, `test_stage_entry.py`, `test_stage_ref.py`,
  `test_env.py`, `test_compose.py`, `test_pod.py`, `test_local.py`);
  `tests/unit/staging/test_transfer.py`; `tests/unit/adapters/storage/test_filesystem.py`;
  `tests/unit/core/test_locations.py`; `tests/unit/adapters/arcpy/test_open_session.py`;
  `tests/support/fake_arcpy.py` gains `engine_import`, a meta path finder serving the
  fake for `import arcpy` and writing into `__main__` what the engine's import writes, and
  restoring `sys.modules` and `__main__` on exit; `tests/support/arcpy/session.py` holds
  the test process's one session, and the conformance and engine fixtures take it;
  `tests/conftest.py` answers whether ArcPy is installed through `importlib.util.find_spec`,
  so collection imports nothing; `tests/static/test_row_shape.py` lists the two transport
  methods as outside the grammar.
- `tools/break_once/cases/runtime.py` (R1 to R21), `cases/staging.py` (S21 to S23),
  `cases/arcpy_session.py` (R6, X2 to X4).
- Records: `TASKS.md` T2.13, T2.14, new T2.15 and T3.9; `DECISIONS.md` A29 moved note,
  B37 note; `02-runtime.md` §4.2 and §4.3; `03-architecture.md` §4.2, §4.4, §4.5;
  `docs/terminology.md` rows `stage entry`, `local runner`, `settings`;
  `project_tree.md` §4; `docs/user_guide/scratch.md` status and the TARGET notes.
- By explicit request: `docs/contributing/testing.md` lines 94 to 96 now say a bare run
  skips because ArcPy is not installed, which is what `find_spec` answers, and
  `pyproject.toml`'s marker description says the marked tests run only in the project
  image (ADR-0018 AR-R10) instead of under an ArcGIS Pro Python environment.

## Departures from the template and the plan, and why

1. **`scratch_location` and `payload_location` spell the stage through
   `Stage.qualified_name`**, where the template joined scale, object and name again: one
   spelling of the stage's path segment.
2. **`scratch_dump_location` takes the qualified name as a string**, not a `Stage`, so the
   dump introduces no typed stage identity (B37) and the manager, which holds the string,
   is all the dump needs.
3. **The entries take `--stage` on the command line, both of them.** The plan's pod
   identity in the settings (`JOB_COMPLETION_INDEX`, stage) joins when fan-out dispatches
   pods; until then the command line is the one way a stage is named, and the pod entry
   has the same shape as the local runner.
4. **No stage input is copied.** No port method copies a dataset; the entries check
   presence and refuse with `StageInputMissing`. T2.15 owns the copy, with `copy`'s first
   caller. The local runner therefore cannot complete a stage with inputs; the tests seed
   the store at the materialised path.
5. **The exit-code mapping of the plan's §6.3 is not written**; T3.9 owns it with the
   dispatch adapter. Both entries let an exception propagate.
6. **`Settings` carries no extent, no transfer-volume mount and no workspace format.** The
   first two have no consumer before fan-out; the format is declared once in
   `staging/workspace.py`.
7. **`compose.build_toolbox` takes no `settings` and `PortSet` has no `capabilities`
   field** (`project_tree.md` §8 departure 6a, now §4 as well): nothing reads them before
   the facade.
8. **`NoGraphOps` stands in the graph slot**: neither adapter implements `GraphOps`, which
   has no members, and the stand-in fails the conformance assignment on the first member.
9. **The two tests of the session's drain** changed with the rule: `tool_messages` on an
   `ExecuteError` is the buffer alone, and on a guarded vendor failure the buffer alone.
10. **One session per test process.** `tests/conftest.py` imported the engine at
    collection through `importlib.import_module`, and the conformance and engine fixtures
    each opened a session per test; under AR-D27 as written every marked run would have
    been refused. `find_spec` and `tests/support/arcpy/session.py` keep AR-D27's text
    unchanged. No test writes `arcpy.env`.

## The row-18 demonstration

`compose.py` with `from ag.adapters.fakes.memory.store import MemoryStore` appended, then
`lint-imports`:

```
Row 18: only ag.runtime.local imports ag.adapters.fakes BROKEN
Contracts: 23 kept, 1 broken.
Illegal imports of protected package ag.adapters.fakes:
- ag.runtime.compose -> ag.adapters.fakes.memory.store (l.75)
```

Reverted; `Contracts: 24 kept, 0 broken.` The case `runtime` R17 repeats this against
`tests/static/test_import_contracts.py::test_contract_is_kept[row-18-fakes-for-the-local-runner-only]`.

## The image probe (T2.14), prepared

The marked suite with the snapshot, the restoration, the refusal and one session per test
process in place. The command is the one in `docs/contributing/testing.md`, unchanged:

```
uv export --locked --extra dev --no-emit-project --no-hashes -o /tmp/ag-dev-pins.txt && \
docker run --rm -i -v "$PWD":/work:ro -w /work \
  -e PYTHONPATH=/work/src:/tmp/pt -e PYTHONDONTWRITEBYTECODE=1 \
  ghcr.io/kartverket/arcpy-linux:12.1 \
  bash -c 'cat > /tmp/pins.txt && pip install -q --no-cache-dir --no-deps --target /tmp/pt -r /tmp/pins.txt && python -m pytest tests/conformance tests/engine -m arcpy -ra -p no:cacheprovider' \
  < /tmp/ag-dev-pins.txt
```

What the pasted output shows: whether every marked test passes with one session for the
process, and, in `tests/engine/arcpy/test_session.py::test_a_tool_failure_after_a_success_carries_its_own_messages`,
whether each line of the exception's text occurs exactly once among `tool_messages`,
which is the new drain rule; on a failure the assertion prints the messages.

A run of the pod entry itself in the image needs a writable mount for the roots, since the
documented command mounts the repository read-only. The mount is a directory outside the
working tree, so the run leaves nothing untracked in the repository; for a stage with no
inputs:

```
PROBE_DATA="${TMPDIR:-/tmp}/ag-probe" && mkdir -p "$PROBE_DATA" && \
docker run --rm -v "$PWD":/work:ro -v "$PROBE_DATA":/data -w /work \
  -e PYTHONPATH=/work/src -e AG_SCRATCH_ROOT=/data/scratch -e AG_KEEP_SCRATCH=false \
  -e AG_RUN_ID=probe -e AG_PAYLOAD_ROOT=/data/payloads -e AG_RUN_SCRATCH_ROOT=/data/run_scratch \
  ghcr.io/kartverket/arcpy-linux:12.1 python -m ag.runtime.pod_entry --stage <module:STAGE>
```

No stage under `ag.generalization.` exists yet to name there; the command is for the
first that does.

**Result:** run by the architect 2026-12-10, output pasted:
`tests/engine/arcpy/test_session.py .....`, `60 passed, 30 deselected in 104.80s`. Every
marked test passed with one session per process; the drain rule held; the restoration did
not break the engine, so the AR-D27 fallback is not taken. The pod entry run was not
performed: no stage under `ag.generalization.` exists to name.

## Observations, not decided here

- The legacy fan-in, `custom_tools/general_tools/pvc_fan_in.py` lines 6 to 8, imports
  `xml.parsers.expat` before `arcpy`, with the comment that ArcPy loads an older expat
  incompatible with the MinIO client, so expat must load first or an S3 call be made
  first. The architect observes the order still matters, 2026-12-04. `open_session` is
  now the process's first engine import (ADR-0018 AR-D27), so when `pod_entry` composes
  the object-store `ArchiveClient` (`adapters/storage/s3.py`, `implementation_plan.md`
  slice 5; no task row owns it yet) that client's module, and with it expat, must be
  imported before `open_session` runs: a constraint on the composition order in
  `runtime/pod_entry.py`, recorded on the plan's slice 5 entry (`implementation_plan.md`
  §2.2, the bullet after `adapters/storage/s3.py`). Patching the
  expat module in the image was considered and not taken, since what ArcPy uses that
  module for is unknown.
- T2.14's doc migration into `tools/engine/__init__.py` and `docs/contributing/testing.md`
  (cite AR-D27 for why the module form is a fallback) is not done: both need an explicit
  request.
- `docs/refactor/template_code/README.md` lines 63, 70 and 71 describe the template's own
  layout and were left.
- Under the fake the dumped root holds the loose-files directory and the manifest only,
  since the fake records workspaces without creating directories.

## Hook results

Full check: `uv run --locked --extra dev pre-commit run --all-files`, 2026-12-03.

- `ruff format --check`: sandbox-blocked, `Permission denied (os error 13)` on the parent
  repository's `.git`; the hook itself reported `485 files already formatted` beside the
  denial, and `ruff format --check` on the 41 changed files named explicitly: `41 files
  already formatted`.
- `ruff check`: sandbox-blocked, same cause, `Found 1 error` being the `E902`; on the same
  41 files: `All checks passed!`.
- `pyright strict`: Passed (`0 errors, 0 warnings, 0 informations`).
- `import contracts (.importlinter)`: Passed (`Contracts: 24 kept, 0 broken.`).
- `source scans`: Passed.
- `pytest -m "not arcpy"`: Passed (`823 passed, 59 deselected`).
- `break-it-once case tables`: Passed (`248 cases in 11 set(s); needles match, targets collect`).
- `design record consistency`: Passed (`all checks passed`).
- `terminology anchors and headwords`: Passed (`all terminology checks passed`).

The session tests pass alone and in both module orders:
`tests/unit/adapters/arcpy/test_open_session.py` alone, `4 passed`; with `test_session.py`
in either order, `21 passed`; the whole unmarked run, `823 passed`.

## Break-it-once run

`python -m tools.break_once runtime staging arcpy_session --out <scratch>/report.md`,
2026-12-03: `65 cases, 0 unexpected`. After the last restore: runtime `194 passed`,
staging `62 passed`, arcpy_session `275 passed`. Every new case failed as expected:

- runtime R1 to R6 (the resolver's three string refusals, the trailing dot, the name
  recheck, the non-`Stage` attribute, the missing separator); R7 and R8 (`require_bool`,
  `log_level`); R9 and R10 (the sweep's existence and kind checks); R11 (the input check);
  R12 (`_supply`'s error class); R13 (a supplier dropped, caught by the walk); R14 and R15
  (the root's lifetime); R16 (`fill_context`); R17 (row 18, output above); R18 and R19
  (the filesystem client's scheme refusal and replacement); R20 (the local runner's flag).
  R21 (the string check moved below the import), added 2026-12-04 and run with the set
  alone: `21 cases, 0 unexpected`, runtime `194 passed` after the restore. Its five
  targets failed with `resolve reached the import of ...` naming each refused module,
  which the meta path recorder it replaces could not have seen: every one was already in
  `sys.modules`.
- staging S21 (manifest not written), S22 (policy ignored), S23 (manifest path moved).
- arcpy_session R6 (exception text drained twice), X2 (refusal removed), X3 (added names
  kept), X4 (rebound names kept).
