# Testing and checks

**Status:** CURRENT.

## The one list of checks

`.pre-commit-config.yaml` is the one list of checks. A commit, a manual run and a pull request
all run that file, and every hook runs its tool through uv at the version pinned in
`pyproject.toml`'s `dev` extra, so a pull request runs exactly what a commit runs and no
machine's `PATH` decides which version that is ([setup and toolchain](toolchain.md)). The
checks are:

| hook | what it covers |
|---|---|
| `ruff format --check` | formatting of every Python file |
| `ruff check` | pyflakes, import order and `SLF001` on `src/ag/generalization/`; on the legacy packages `F401` and `I001` are held back and a per-file baseline applies ([setup and toolchain](toolchain.md)) |
| `pyright` | strict type checking of `src/`, `tests/`, `tools/` |
| `lint-imports` | the import contracts in `.importlinter` |
| `tools/scan_sources.py` | environment reads outside `ag/runtime/env.py`; imports by string outside `ag/runtime/stage_ref.py`; engine reach-through outside the ArcPy session's guard under `ag/adapters/arcpy/`, `tests/support/arcpy/` and `tools/engine/` |
| `pytest -m "not arcpy"` | every test that does not need ArcPy |
| `python -m tools.break_once --check` | the break-it-once case tables still match the source and their tests still exist (see below) |
| `check_consistency.py`, `check_terminology.py` | the design record's internal consistency |

### Setting up

Once, from the repository root, with uv installed ([setup and toolchain](toolchain.md)):

```
uv sync --extra dev
pre-commit install
```

The first line creates `.venv` with `ag` editable and the pinned tools; the second makes every
commit run the hooks. The hooks run through uv, so they need `uv` on `PATH` and nothing else;
activating `.venv` is only for typing the tools' names yourself.

### Running checks by hand

All of them, over the whole tree:

```
pre-commit run --all-files
```

One of them, by its id from `.pre-commit-config.yaml`:

```
pre-commit run pyright --all-files
pre-commit run pytest --all-files
```

Or the tool directly, which is the same thing: `pyright`, `lint-imports`,
`pytest -m "not arcpy"`, `ruff check src tests tools`.

## Test layout

```
tests/
  unit/            mirrors src/ag by directory; no engine
  static/          contract tests: import contracts, source scans, row-shape check, cell
                   registry completeness, port matrix, capability records, fixture ignore
                   marks, arcpy-blocked import guard, terminology-matches-code
  conformance/     one module per port, parametrized over adapters; the in-memory adapter
                   always, ArcPy under the marker; the shared cell cases over cells.py; the
                   stage-entry test
  engine/          the adapters' expectations of their engines, one package per engine
                   (arcpy/); every test marked; never imports the engine itself
  goldens/         recorded artifacts and their replay tests
  invariance/      K = 4 against K = 16, local processes; ArcPy
  smoke/           one real stage end to end; ArcPy
  support/         engine-neutral builders, the adapter fixture, local_scope.py, .gdb builders
  fixtures/        example_pipelines/ (the worked examples; type-checked, run by the stage
                   tests and tools/run_example.py), row fixtures
tests_legacy/      the tests of the legacy packages
```

`pyproject.toml` registers the `arcpy` marker and the `testpaths` above, and sets no
`addopts`: what a run selects is always visible on its command line.

### The conformance suite

`tests/conformance/` holds one module per port, `test_geometry_ops.py` and
`test_table_ops.py`, split by method group once a module passes about three hundred lines.
Every case takes the `adapter` fixture from `tests/conformance/conftest.py`, which yields
the in-memory adapter always and the ArcPy adapter under the marker, and drives the port
Protocol directly through it, never the facade. Inputs are the engine-neutral cases in
`tests/support/cases.py`, synthetic and small.

Two kinds of case live there:

- **The shared cell cases**, `test_cells.py`, written once per row-shape cell and run for
  every method registered for that cell in `cells.py`: a method's entry names the seeded
  case, what the output must hold and the call that drives the method. For every method
  the output exists with its declared kind and the input's native indices are unchanged;
  for every method whose entry keeps its fields, the default, every input field is on
  the output, a method that exists to change fields being left to its own cases; a
  `CARRY` method holds the rows its entry keeps with their attributes; a `MINT` method
  reports the declared parentage, which input row each child came from, through the
  parents table, on a dense and a non-dense input, writes the same output with or
  without parents, and is refused with `ParentsUnavailableError` by an adapter whose
  capability record omits it. `ONE + MINT` and `FOREIGN` are legal cells with no method
  yet; their entry types and cases arrive with the first. `tests/static/test_cell_registry.py`
  fails when a method declares a cell and has no entry, an entry names a cell its
  method does not declare, or a `MINT` entry's non-dense drop leaves the kept positions
  dense, which the fake's seeding cannot show and the engine's in-place deletion does.
- **The method's own cases**, in the port's module: what is specific to one method, such
  as each child's geometry under `explode_multipart` or the predicate rules under
  `select`.

`test_stage_entry.py` runs the fixture stage end to end through the stage entry on each
adapter: the operations of `tests/fixtures/example_pipelines/` against the real scratch
manager and the output sweep, so the entry's wiring is tested on the fake in CI and on the
engine in the image. [Adding a port method](adding-a-port-method.md) says what a new
method owes each of these.

### The example fixtures and the recording spy

The worked pipelines under `tests/fixtures/example_pipelines/` are type-checked under
strict and call port methods the Protocols do not declare yet; each such call carries a
`pyright: ignore` mark. `tests/static/test_fixture_ignores.py` holds the marks to the
undeclared calls exactly, so a mark cannot outlive its method and a new undeclared call
cannot hide under a blanket ignore. `tools/run_example.py` runs every fixture stage through
the stage entry against the recording spy, `src/ag/adapters/fakes/recording.py`, a toolbox
that records every port call and computes nothing, and prints per operation the methods no
Protocol declares; `python -m tools.run_example` is the inventory of what the ports still
have to offer.

## Where each kind of test runs

| tests | pre-commit and CI (both runners) | the image |
|---|---|---|
| unit, conformance under the in-memory adapter | yes | yes |
| static | yes | no: they run pyright and the hooks' tools |
| conformance under ArcPy, `engine/`, goldens that replay the engine, invariance, smoke | never | yes; the conformance suite gates image promotion (later) |
| `tests_legacy/` | never | never: by hand under the ArcGIS Pro interpreter, which is legacy's environment and not the system's (ADR-0018 Direction 6) |

Neither GitHub runner has ArcPy, on purpose: an `import arcpy` anywhere outside the adapter
fails there, which enforces the no-ArcPy-in-core rule for free.

## The `arcpy` marker

A test that needs ArcPy is marked `@pytest.mark.arcpy`. `tests/conftest.py` gives the marker
the same behaviour in every environment:

- **A bare `pytest` where ArcPy is not installed** skips every marked test; the skip reason
  says so and points at the image. So `pytest` works in WSL, in CI and under any Python
  without ArcPy.
- **`pytest -m arcpy` where ArcPy is not installed** ends the session at once with exit
  code 1. A misconfigured image cannot report green with every ArcPy test skipped.
- **An unmarked test that imports ArcPy** is not touched: it fails on its `ImportError`. That
  is the property the marker exists for. Mark the test, or stop importing ArcPy.

The pre-commit hook and CI run `pytest -m "not arcpy"` and so exclude by marker, not by the
auto-skip; they select the same tests on every machine, including one where ArcPy is
importable. The auto-skip is for bare manual runs only.

## Running the ArcPy tests

The marked tests are the ArcPy parameter of `tests/conformance/` and every test under
`tests/engine/`. They run in the project's image, the one the `Dockerfile` declares and the
only environment of the system that has the engine (ADR-0018 Direction 6); the command
below spells its tag as a copy of that declaration. The conformance suite gates image
promotion there. The image has ArcPy and none of the dev tools, so the run brings the `dev` extra with it at `uv.lock`'s versions and names the two
roots, because the static tests import the dev tools at collection. From the repository
root in WSL, with the repository on the Linux filesystem:

```
uv export --locked --extra dev --no-emit-project --no-hashes -o /tmp/ag-dev-pins.txt && docker run --rm -i -v "$PWD":/work:ro -w /work -e PYTHONPATH=/work/src:/tmp/pt -e PYTHONDONTWRITEBYTECODE=1 ghcr.io/kartverket/arcpy-linux:12.1 bash -c 'cat > /tmp/pins.txt && pip install -q --no-cache-dir --no-deps --target /tmp/pt -r /tmp/pins.txt && python -m pytest tests/conformance tests/engine -m arcpy -ra -p no:cacheprovider' < /tmp/ag-dev-pins.txt
```

One line on purpose, so it pastes into a shell unchanged; the `<` at the end feeds the
exported pins into the container's `cat`.

A tool that needs the engine and is not a test lives in `tools/engine/`, the third root
under the constrained stub and the scan, and runs in the same image with `src` on the
path and no dev tools, as a module (`python -m tools.engine.<tool>`), since the engine
writes into `__main__` on import; the root's docstring says what it writes.
`tools/engine/time_read_rows.py` is the first, and its commands are in the evidence file
of the run that used it.

`--no-deps` with the whole exported closure means pip resolves nothing: every package is at
the lock's version, or the import fails. Nothing is installed into the image's own
environment, the mount is read-only, and the geodatabases land under pytest's temporary
directory in the container. The same command without `-m arcpy` and with `tests/unit` added
runs the unit tests on the fake engine beside the marked ones in one session: the adapter
imports the engine inside the function that reaches it, and the unit fixture installs its
fake per test. The ArcGIS Pro interpreter is not an environment of the system; B23 in the
design record records how the environment was settled.

## `tests_legacy/`

The tests of the legacy packages: `unittest.TestCase` classes that need nothing the Pro
environment does not already ship. They are not collected by a bare `pytest` (they are
outside `testpaths`), are not type-checked, and are formatted and linted by ruff like the
packages they test. Run them with the ArcGIS Pro interpreter, from the repository root,
with nothing installed:

```
C:\ArcGIS_Pro\bin\Python\envs\arcgispro-py3\python.exe -m unittest discover -s tests_legacy -t .
```

They are unmaintained: the legacy code moved on and the tests did not, so several fail
against the current code. They are neither fixed nor deleted, and the legacy packages get no
new tests; tests are written for the new architecture only. These are replaced when the n10
pipeline moves to it, and deleted with the code they test.

## Break-it-once evidence

Every new guard, static rule and import contract ships with a break-it case in the same
pull request, because a guard that has never been seen to fail is not known to work.
Ordinary behaviour tests need no case. The cases live in `tools/break_once/cases/`, one
module per guarded area, each exporting `CASES` and `SUITE`; the engine discovers every
module in the directory, so a new set needs no registration. Each case names, per guard,
the exact source text that removes it and the pytest targets that must then fail. A target
is a node id, or a test module that must fail to import. A case may edit a test-side file
when the guard is a test holding a table to the code, as `docs.py` and `conformance.py` do.

The full run is by hand, on a clean tree, from the repository root, and its report is the
evidence a pull request cites:

```
python -m tools.break_once core --out report.md
```

Per case it runs the targets on the clean tree first (they must all pass), applies the
edit, runs the same targets again (they must fail, exit code 1 with every target reported),
restores the file, and runs the set's suite after the last restore. A needle that no longer
matches exactly once, a renamed test, or a target that fails on the clean tree is a harness
error and nothing is edited.

The engine's own logic (the summary-line matcher, the verdict, the baseline parser, the
line-ending round trip) is unit-tested in `tests/unit/tools/test_break_once.py` on captured
pytest output, inside the normal suite; the scenarios that need pytest running and a real
edit (a renamed target, a baseline failure, a test that fails in isolation, a renamed
referenced test) are `python -m tools.break_once --self-check`, run by hand when the engine
changes.

The pre-commit hook `break-once-check` runs the preflight only, `--check`: every needle
matches and every target collects, with no edit. A renamed test or an edited guard then
fails on the commit that causes it, not at the next lift. A typing guard is evidenced like an
import contract: a test runs pyright on a fixture it writes, so the break is a case. If a wider
measure of suite
strength is ever wanted, that is an automated mutation tool run occasionally over
`src/ag/core`, not more hand-written cases.
