# Errors

**Status:** CURRENT. Describes the error modules as they are in `src/ag/`; what has not
landed is marked.

One root, `AgError`, one context shape on every instance, and one error module per layer,
each with one base. A caller can catch anything this system raised without naming layers,
and a failure can be localised from its record without a re-run. The module docstrings
carry the argument for each class; this page is the map. The rules an adapter follows
when it raises are [adding an adapter](../contributing/adding-an-adapter.md) section 3, and
what a new port method may raise is [adding a port method](../contributing/adding-a-port-method.md)
section 4; neither is repeated here.

## The taxonomy, by module

- **`src/ag/core/errors.py`**: `AgError(Exception)`, the root, carrying an `ErrorContext`;
  `ErrorContext`; `fill_context`, the one way a layer adds what it knows to a passing
  error; `InjectionError`, a value the runtime should have supplied never was. Import-time
  declaration errors stay `TypeError` and `ValueError`, since they fire while a module is
  being imported.
- **`src/ag/ports/errors.py`**: `PortError(AgError)`, what a caller can see go wrong in a
  port call, and its members: `EmptyGeometryError`, `UnmatchedInputError` and
  `ParentsUnavailableError`, the three parents conditions; `EngineError`, a wrapped engine
  failure; `StorageError`, a wrapped store or transport failure, its own class because its
  recovery differs, a transport failure being retried where an engine failure fails fast;
  `PortContractError`, a caller broke a stated precondition. Adding a port method adds
  none of these (ADR-0018 AR-D23).
- **`src/ag/adapters/errors.py`**: `AdapterDefectError(AgError)`, the adapter itself is
  wrong. A sibling of `PortError`, never a subclass, so code that handles a port condition
  can never swallow a bug in the adapter.
- **`src/ag/staging/errors.py`**: `StagingError(AgError)` and `WorkspaceError`, a name or
  path the scratch manager refuses. Raised in a pod by code `ag.runtime` imports, so not a
  `StageRunError`.
- **`src/ag/runtime/errors.py`**: `StageRunError(AgError)` with `OutputMissing` and
  `StageInputMissing`; `SettingsError(AgError)`, the environment or the command line does
  not give a setting the run needs.
- **Not landed**: a `lineage/errors.py` with `LineageError` and its members, and a domain
  error module under the generalization package. They arrive with the layers that raise
  them.

The warning side is `src/ag/core/warnings.py`: `AgWarning(UserWarning)` with
`LineageWarning`, `DataQualityWarning` and `PartitionWarning`. A warning is for a result
that is correct but degraded or suspicious; anything that makes an output or the log wrong
raises.

## What every error carries

`ErrorContext` on `AgError.context`: `operation`, `port`, `method`, `handle`,
`row_indices`, `row_count`, `tool`, `tool_messages`. Row indices are capped at the module's
`ROW_INDEX_CAP` with the total in `row_count`. The layer that knows a field fills it
through `fill_context`: the adapter fills `method`, `tool`, `tool_messages` and
`row_indices`; the facade will fill `handle` and `port`; the stage runner fills
`operation`. The rule is fill-if-empty, never overwrite, so an error raised inside a helper
keeps the innermost method and an adapter can never hide which operation was running.

## Who raises, warns and logs

- **An adapter raises** an engine failure as `EngineError`, a store failure as
  `StorageError`, a broken precondition as `PortContractError`, parents it cannot produce
  as `ParentsUnavailableError`, an empty shape in a subject as `EmptyGeometryError`, and a
  non-degenerate input it could not match as `UnmatchedInputError`. It logs the engine's
  messages per tool call at DEBUG. Planned and not landed: a `DataQualityWarning` for a
  degenerate input it skipped, and a log line per tool call with its timing at INFO; no
  adapter warns today, and nothing logs at INFO.
- **An operation catches nothing** from a port: it has no recovery, and catching would
  hide the context.
- **The stage runner** catches `AgError`, fills `operation` and re-raises; it raises
  `StageRunError` for what is its own. Planned and not landed: dumping scratch and writing
  a failure record before the re-raise.
- **The facade and the lineage layer**, when they land, raise for everything that would
  make the log wrong and downgrade nothing to a warning.
- **Exit codes** are planned and not landed: the local runner and the pod entry point are
  to turn the class into an exit code, contract, engine, lineage, runtime, adapter defect
  and storage each their own, so the orchestrator's pod failure policy can act without
  parsing text. No entry maps a class to a code today; the mapping is the entries' and
  arrives with the pod entry's failure policy.

## Engine exceptions never escape an adapter

The ArcPy session, `src/ag/adapters/arcpy/session.py`, is the one module that runs tools,
holds the engine's process-global state and names its exception classes (ADR-0018
AR-D23). `run_tool` runs a tool and turns its failure into `EngineError` with the tool's
name and messages; `guard` does the same for every other call into the engine, a cursor or
a describe. Nothing else under `adapters/arcpy/` names an engine exception: the
constrained type stub makes one a type error, `tools/scan_sources.py` rejects the name
`ExecuteError` and every reach past the stub outside the session, and a call on an engine
object is a review rule. The engine-error case for a
method is a unit test on the fake engine today, as `tests/unit/adapters/arcpy/test_geometry_ops.py`
shows; the shared case over both adapters waits for the fake's failure injection, the task
list's T4.11 item (4). An adapter over a library without process-global state, a store
client or a graph library, needs no session and wraps its library's failures where it calls
them (`StorageError` for the store).

---
### Navigation

- [Return to the documentation index](../README.md)
