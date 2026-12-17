# Adding a port method

**Status:** CURRENT.

A port method is one method on a processing-port Protocol under `src/ag/ports/`, with an
implementation in the ArcPy adapter and one in the in-memory fake, and the conformance
cases that hold both to the same contract. This page is what a developer follows to add
one and have it pass review in about twenty minutes, without reading `core/`, `staging/`,
`lineage/` or `runtime/`. Each rule carries its reason in a sentence; the record it links
to carries the argument. The first method written by this page is `GeometryOps.buffer`,
and it is the example throughout.

The companion page for the adapter side as a whole is
[adding an adapter](adding-an-adapter.md); this page links to its sections rather than
restating them.

## 1. The reading boundary

Read these, and nothing above them:

- the port module you add to, [`src/ag/ports/geometry_ops.py`](../../src/ag/ports/geometry_ops.py),
  and the modules it imports: [`row_shape.py`](../../src/ag/ports/row_shape.py),
  [`errors.py`](../../src/ag/ports/errors.py), [`columns.py`](../../src/ag/ports/columns.py),
  [`table_ops.py`](../../src/ag/ports/table_ops.py) for `Schema` and `PARENTS_SCHEMA`,
  [`capabilities.py`](../../src/ag/ports/capabilities.py);
- the one core file a port method author reads,
  [`src/ag/core/handles.py`](../../src/ag/core/handles.py), for the four direction markers;
- the two group modules you touch, under
  [`src/ag/adapters/arcpy/geometry_ops/`](../../src/ag/adapters/arcpy/geometry_ops/) and
  [`src/ag/adapters/fakes/memory/geometry_ops/`](../../src/ag/adapters/fakes/memory/geometry_ops/),
  and the ArcPy session, [`session.py`](../../src/ag/adapters/arcpy/session.py);
- the cell registry, [`tests/conformance/cells.py`](../../tests/conformance/cells.py), and the
  port's conformance module beside it.

Do not read `core/` beyond `handles.py`, nor `staging/`, `lineage/` or `runtime/`. The
facade in `src/ag/lineage/facade.py` forwards a call to the adapter and records the row
shape the Protocol declares; it holds no lineage logic yet, and when it does, the ids it
mints or carries stay above the port. A port method never sees a `lineage_id`, never
reads a setting, and never builds a path: it is handed materialised handles and writes
what its docstring says. Why: the arrow points one way, and a method that knew what sat
above it would be a second place to change when that layer does (ADR-0018 AR-D14).

Adapters conform structurally, so an editor has no go-to-implementation link from a
Protocol method to its adapters; the mirrored paths and the matching method names are how
you find them. For `GeometryOps`:

- the port: `src/ag/ports/geometry_ops.py`;
- the ArcPy adapter: `src/ag/adapters/arcpy/geometry_ops/<group>.py`, `selection.py` and
  `shape.py` today;
- the fake: `src/ag/adapters/fakes/memory/geometry_ops/<group>.py`, the same group names;
- the conformance module: `tests/conformance/test_geometry_ops.py`, with the shared cases
  in `test_cells.py` beside it.

The other processing ports follow the same pattern under their own names.

## 2. Finding the row

Every output of a port method declares its row shape: a `Cardinality` (`ONE`, `MANY`,
`GROUP`) and an `Ids` axis (`CARRY`, `MINT`, `FOREIGN`), plus which input is the subject,
which inputs are context and, for `FOREIGN`, which ref column holds which input's ids. The
rows are decided in the design record's table A12.11, with A12.11a adding `map_fields`, in
`docs/refactor/temp/DECISIONS.md`. Find your method's row there and copy it into the
declaration:

```python
@row_shape(output=Rows(Cardinality.ONE, Ids.CARRY, subject="input"))
def buffer(...)
```

- `ONE + CARRY`: every output row is an input row with its identity, possibly fewer of
  them. `select` and `buffer`.
- `MANY + MINT`: the output rows are new things made from subject rows, one subject row to
  many; `GROUP + MINT`: many subject rows to one. `explode_multipart`, `dissolve`.
- `FOREIGN`: the output rows are new things that refer to subject rows through ref
  columns. `extract_vertices`, `spatial_join`.

The module docstring of `src/ag/ports/row_shape.py` states the two axes, the illegal cells
and the cost of each cell; read it rather than this list when a case is unclear. Methods
with several inputs or outputs come from the same table:

- Several inputs. `intersection` has the subject `input` and the context `overlay`: the
  output rows are pieces of the subject, and the overlay shaped them without becoming
  their ancestor. `merge` takes `inputs`, every one of them a subject. `spatial_join` is
  `FOREIGN` with refs to `target` and `join`, one ref column per input whose ids the
  output holds.
- Several outputs. `simplify` writes `output` and `collapsed_points`, and each output
  parameter declares its own `Rows` through `@row_shape(**outputs)`. A `MINT` method has
  one `MINT` output plus `parents: ParentsOut`, which is a table the method writes on
  request and carries no row declaration.

`Rows` refuses the cells that make no sense, `GROUP + CARRY` among them, at construction
(ADR-0017 RS-D5), so a wrong copy fails at import. If the table has no row for your method,
raise it with the team; do not infer one from a neighbour. The table is the row's home until the
methods land, when the Protocol declaration with its docstring becomes authoritative; the
surface check in `tests/static/test_row_shape.py` holds the declaration to the grammar
(ADR-0017 RS-D12).

## 3. Annotations

Every handle parameter carries exactly one direction marker from `ag.core.handles`
(ADR-0017 RS-D11): `In` for a handle the method reads, `Out` for one it writes and
creates, `ParentsOut` for the optional parents table of a `MINT` method. All parameters
are keyword-only, and a method that writes a handle returns `None`:

```python
def buffer(
    self,
    *,
    input: In,
    output: Out,
    distance_m: float,
    end_cap: EndCap = EndCap.ROUND,
    join_style: JoinStyle = JoinStyle.ROUND,
) -> None: ...
```

The value types a method takes, `EndCap` and `JoinStyle` here, do not exist yet. You
decide where one lives, and raise it with the team when unsure. The guideline, matching
the ports as they are:

- A closed choice is an `Enum`, which each adapter maps to its engine tokens in one table.
  Every closed choice under `src/ag/ports` is one, `FieldType`, `WorkspaceFormat`,
  `Comparison` and `GeometryFamily` among them, and none is a `Literal`: a `Literal` spells
  the same strings in the port, both adapters and the tests.
- A quantity is a builtin with its unit in the name: `distance_m: float`.
- A structured value is a frozen dataclass: `Predicate`.
- A value type lives beside the method while one port uses it, and in its own module once
  a second port does, as `ports/predicates.py` does.

`Mutates` exists for a method that changes its input in place, and the surface check
fails closed on it: the declaration form for such a method is not decided (ADR-0017
RS-D15), so no method on the surface may carry it until the team settles the contract;
see section 12.

## 4. The docstring

The Protocol method's docstring is the contract. It follows
[the docstring standard](docstring.md), What, How and Why, and states the contract facts a
caller and both adapters depend on:

- **Drop semantics.** Which input rows get no output row, and why: `select` drops the
  rows for which the predicate is FALSE or UNKNOWN; `buffer` drops none.
- **Null handling.** What a null geometry or a null attribute does: a subject row with a
  null geometry raises `EmptyGeometryError` before anything is written, with its native
  index in the context, as `explode_multipart` states; a method that keeps such a row
  says so instead.
- **What it never does.** The idiom the method replaces and the state it leaves behind:
  `select` materialises nothing before the call and keeps no selection state after it.
- **The preconditions whose breach is a `PortContractError`.** Two handles on one path; a
  table where a feature class is required; a value outside the method's range, such as a
  negative distance on a line input if the method refuses it.
- **The row shape in words**, one clause: "`ONE + CARRY`, since every output row is an
  input row with its identity".

A citation is optional. If a sentence relies on a decision and you know the id, cite it at
the sentence's end, `ADR-0019 PC-D5`; if you do not, leave it out, and whoever has the
context adds it later. A missing citation is never a review finding. When one is given
it is an ADR id, never a task, an A-id or a staging document; the standard's section 5
says why. Read `select`'s docstring in `geometry_ops.py` as the model.

The adapter's group module has a docstring too, and it states something else: how the
engine is driven, and what was confirmed on the engine. `shape.py` in the ArcPy adapter
ends with a "Confirmed on the engine" paragraph naming four facts the method relies on.
Keep the two apart: contract facts in the port docstring, engine facts in the group
module, never crossed, so a reader of either knows what the other holds.

## 5. The adapter method

In each adapter the method goes into the group module of the Protocol section it is
declared under, `src/ag/adapters/arcpy/geometry_ops/<group>.py` and the same path under
`fakes/memory/`. The group class gets the method and nothing else; helpers are
module-level functions; no code in a port package assigns `self.<name>`, since state
lives in the base class and the shared object. The composed class in the package's
`__init__.py` lists the group classes and has no body of its own, and its
`if TYPE_CHECKING:` assignment is what checks conformance (ADR-0018 AR-D14).
`tests/static/test_adapter_groups.py` enforces every one of these.

The body of an ArcPy method, in order:

1. Refuse two handles on one path with `distinct_paths` from `ag.adapters._shared.preconditions`.
2. Describe the input through `support/dataset_schema.py` and check the method's stated
   preconditions, raising `PortContractError` with an `ErrorContext` naming the handle.
3. Translate the arguments into the tool's parameters. Engine tokens are constants in
   the group module, spelled once.
4. Run the tool through `self._session.run_tool("analysis.PairwiseBuffer", ...)`. It is
   the one way a tool runs; it drains the engine's messages and turns an engine failure
   into `EngineError` carrying `tool` and `tool_messages`.
5. Every other call into the engine, a cursor, a describe, a field list, runs inside
   `with self._session.guard("SearchCursor"):`. ADR-0018 AR-D23: an adapter whose driven
   system holds process-global state has one session module that alone runs its tools,
   holds that state and names its exception classes, and every other call into the driven
   system runs inside its guard. The ArcPy adapter is such an adapter.

No module outside `session.py` names an engine exception. The constrained type stub makes
an engine exception a type error under pyright, and `tools/scan_sources.py` rejects the
name `ExecuteError` and every reach past the stub, a `getattr` on the engine or a
submodule import, outside the session; a call on an engine object, a cursor's method for
one, is a review rule. What the method raises and what it carries is
[adding an adapter](adding-an-adapter.md) section 3.

## 6. What each cell obliges the adapter to do

The shared cases in `tests/conformance/test_cells.py` assert these on both adapters; the
adapter has to deliver them.

**Every method.** The output exists with the declared `DataType`, and the input's native
indices are unchanged by the call.

**Every method that keeps its fields.** Every field of the input is on the output with
its name, type and length, a tool that adds a field being allowed. A cell fixes how row
identity moves, not which fields survive, so the registry entry says whether this applies:
`keeps_fields` is true by default and false for a method whose purpose is to change
fields, `map_fields` for one, whose own cases then say what the output holds. A `GROUP +
MINT` or `FOREIGN` method keeps no field set by construction; its entry type, when it
arrives, says so.

**`ONE + CARRY`.** The output holds the input rows the docstring says it keeps, with their
attribute values. The output's native indices are the engine's fresh ones, never the
input's: identity is carried by the layer above, not by the index.

**`ONE + MINT`.** Legal, and empty today: no method on the surface issues one new id per
input row. The first such method brings its entry type and shared case, as `FOREIGN`'s
does below; the module docstring of `row_shape.py` states what the cell costs.

**`FOREIGN`.** The declared ref columns, named in `ag.ports.columns`, exist and hold
subject native indices; a null ref is permitted and present on a no-match input; no
`lineage_id` column is created. No `FOREIGN` method is declared yet, so the shared case
does not exist; the first such method brings its call type into `cells.py` and the case
asserting these three facts, and the completeness check in
`tests/static/test_cell_registry.py` fails until the method is registered.

**`MANY + MINT` and `GROUP + MINT`.** The method takes `parents: ParentsOut = None`.
When it is a handle, the adapter writes a table there with the `PARENT_ID` and `CHILD_ID`
columns of `ag.ports.columns`, in the schema `PARENTS_SCHEMA` from `ag.ports.table_ops`,
one row per (subject row, output row) pair in native indices, `PARENT_ID` referring to
the subject only. The output is the same whether or not parents were asked for: the
engine's own reference field is dropped from the output on every call, and the pre-call
checks do not depend on `parents`. An adapter that honours `parents=` for the method
names it in its capability record, section 10; one that cannot raises
`ParentsUnavailableError` and never returns an empty table (ADR-0019 PC-D29). A subject
row with a null geometry is refused before the tool runs, with its indices in the
context. `shape.py` in both adapters is the model.

## 7. Adapter helpers

- A helper is a private module-level function in the group module until a second group
  needs it; then it moves to the adapter's `support/`, with the second caller named in
  its docstring. `support/dataset_schema.py` and `support/dataset_writer.py` are there
  because two groups read a schema and write a table.
- A support function takes the session and values, never a handle set, a `Toolbox`, an
  `In` or `Out`, or a port method: it is below the port's vocabulary.
- Contract facts live in the port docstring and the conformance cases, never in a
  helper's docstring. A support module is tested through the methods that use it, plus
  a unit test for what is its own, as `tests/unit/adapters/arcpy/test_dataset_schema.py`
  does.
- There is one `run_tool`, in the session. Do not wrap it again.
- A fake's helper marks an effect and computes no geometry; section 8.
- Size is a review trigger, not a rule: a support module past about three hundred lines
  or a method body past about forty is asked what it does twice.

## 8. The fake

The in-memory adapter has the same package shape as the ArcPy one and reads and writes
rows only through the `MemoryStore` it is handed,
[`src/ag/adapters/fakes/memory/store.py`](../../src/ag/adapters/fakes/memory/store.py).
What it keeps and what it never computes is
[adding an adapter](adding-an-adapter.md) section 5: it is row-identity accurate and
geometry naive. For a new method that means:

- **Must.** Read the input through `self._store.read`, apply the method's pre-call
  checks exactly as the ArcPy adapter does, write the output through `self._store.write`
  so it gets fresh native indices from the store's one counter, keep every declared
  field and its type unless changing fields is the method's purpose, and for a `MINT`
  method build the parents table by the declared rule, one child per part for
  `explode_multipart`.
- **Must not.** Compute geometry: `buffer` copies each input geometry unchanged, a
  dissolve concatenates parts, an overlay keeps every input row. Model tolerances,
  engine messages or performance. Anything the fake computed correctly would be a second
  engine to maintain and a way for a test to pass on the fake and fail on ArcPy for a
  reason the fake hid.

The store has no failure injection yet; section 9 says what that means for the
engine-error case.

## 9. Conformance

The shared cases run the same assertions on the in-memory adapter in CI and on ArcPy in
the image, so a green CI run is evidence about the engine for exactly the facts the cases
assert, and no more. That is why a case asserts contract facts, identities, fields and
parentage, and never geometry, and why the fake computes none: anything the fake got
right would let a case pass on it and say nothing about the engine.

- **Register the method.** Add one entry per cell to
  [`tests/conformance/cells.py`](../../tests/conformance/cells.py): a `CarryCall` with the
  seeded case, the positions the output keeps and the call that drives the method; a
  `MintCall` with the case, the expected parentage as child counts per position, the
  positions the non-dense seeding drops, which must leave a gap in the kept positions
  since the engine deletes in place, and the call. Both take `keeps_fields`, false
  only for a method that exists to change fields. The shared cases in
  `test_cells.py` then run for the method on every adapter. The completeness check in
  `tests/static/test_cell_registry.py` fails until the entry exists, and fails again if
  the entry names a cell the method does not declare.
- **Write the method's own cases** in the port's conformance module,
  `tests/conformance/test_geometry_ops.py`: what is specific to the method, such as each
  child's geometry for `explode_multipart` or that a negative distance on a polygon does
  not raise for `buffer`. One module per port until it passes about three hundred lines,
  then one per group. Cases are engine-neutral: inputs come from
  `tests/support/cases.py`, synthetic and small, and no case compares geometry across
  engines; it asserts the parentage and the identities.
- **Drive the Protocol, never the facade.** A case calls `adapter.geometry_ops.buffer(...)`
  through the `Adapter` fixture in `tests/conformance/conftest.py`. The facade is the
  layer above's and is tested there.
- **Both parametrisations.** The in-memory adapter runs in pre-commit and CI; the ArcPy
  parametrisation runs only in the project image, by whoever runs it, with the command in
  [testing and checks](testing.md). Prepare it; never report it as passing until the run's
  output has been pasted back.
- **The engine-error case, for now.** Until the fake can be told to fail, a method's
  engine-error case is a unit test of the ArcPy adapter on the fake engine, as
  `test_a_tool_failure_leaves_as_an_engine_error_with_its_messages` in
  `tests/unit/adapters/arcpy/test_geometry_ops.py` does: set the tool's failure on the
  engine, assert `EngineError` with the tool's name and messages. The task list's T4.11
  item (4), the fake's failure injection and the shared engine-error case over the
  registry, replaces this rule when it lands. Until then the processing ports do not yet
  meet the rule in [adding an adapter](adding-an-adapter.md) section 3 that every adapter
  of a port delivers the same failure as the same class under the shared cases; do not
  write as if they did.

## 10. The capability record

Each adapter publishes what it states about itself at construction, `capabilities()` in
`src/ag/adapters/arcpy/__init__.py` and `src/ag/adapters/fakes/memory/__init__.py`
(ADR-0019 PC-D28). A `MINT` method whose `parents=` the adapter honours is added to
`parents_for` as the Protocol's method object, never as a name.
`tests/static/test_capabilities.py` fails when a `MINT` method the adapter implements is
missing from its record or a method the record names is not implemented.

## 11. The two-way check

Three static checks hold the declaration to what uses it:

- `tests/static/test_row_shape.py`: every `Out` has a row and every row names an `Out`,
  over every Protocol under `ag.ports`.
- `tests/static/test_cell_registry.py`: every declared cell is registered, every entry
  declares its cell, and every `MINT` entry's non-dense drop leaves a gap.
- `tests/static/test_fixture_ignores.py`: the example pipelines under
  `tests/fixtures/example_pipelines/` call methods the ports do not declare yet, each call
  carrying a `pyright: ignore` mark, and the marks must equal the undeclared calls
  exactly. Declaring `buffer` makes its mark stale at every call site, two today, in
  `operations/road/__init__.py` and `operations/building/__init__.py`, and the test
  fails until every one is removed. `python -m tools.run_example` prints, per operation,
  the methods still undeclared.

The full two-way check between the design record's table and the Protocol surface, every
row has a method and every method a row, does not exist; it is the task list's T4.2 and
lands with the surface. Until then the row lookup in section 2 is by hand.

## 12. Methods whose contract is not settled yet

Raise these with the team before starting:

- any method that would carry `Mutates`: it has no declaration form, and the surface
  check fails closed on it;
- `dissolve`, and every other `GROUP + MINT` method: the registry has no entry type shaped
  as groups, so the method cannot register until one is written;
- the mutators `add_field`, `join_field`, `update_rows`, `delete_fields` and
  `calculate_field`: which parameter names the fields a mutator writes is not decided,
  and for `calculate_field` neither is the expression language;
- `write_table`, `describe_fields` and the native index accessor: they enter with the
  lineage id map, each with a declaration that work decides, the call-site ids
  declaration for `write_table` and join-key addressability for the accessor;
- extensions of `select`;
- anything that needs a change to `.importlinter`, `pyproject.toml` or `uv.lock`: that is
  a project decision, not a method's.

## 13. The reviewer's checklist

Three questions, and nothing else:

1. Does the row match the design record's table, in the declaration and in the docstring's
   one clause?
2. Does the docstring state the contract facts assigned to this method: drop semantics,
   null handling, what it never does, the `PortContractError` preconditions?
3. Do the conformance cases assert the row-shape claim, through the registry entry and
   the method's own cases, and not merely that the tool ran?

Anything else the reviewer has to ask is a bug in this page.

## Before opening the pull request

The full check in [testing and checks](testing.md) is green. It covers the markers, the
registry, the capability record and the fixture ignore marks. Four things it cannot see:

- The declared row matches the method's row in the design record's table, because that
  comparison is by hand until the two-way check in section 11 lands.
- A new guard has a break-once case, because the preflight checks only that the existing
  cases still match their source.
- The ArcPy parametrisation is prepared and run in the image, because CI has no engine.
- The port docstring states the method's contract facts, because that is a review
  question and no check reads prose.

---
### Navigation

- [Return to the contribution guide](index.md)
