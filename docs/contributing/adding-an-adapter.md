# Adding an adapter

An adapter is a class that carries one port over one library or service: ArcPy for the
processing ports, a filesystem or an object store for `ArchiveClient`, local processes or
Kubernetes for `ClusterClient`. This page is the one place to start from. It states what
is new and links to where everything else is recorded, in the order you meet it: where
the adapter lives and what it may import, how it conforms, what it raises, what it never
does, how it is tested, and how it reaches a run. Each rule carries its reason in a
sentence; the record it links to carries the argument.

The worked example is the filesystem archive client,
[`src/ag/adapters/storage/filesystem.py`](../../src/ag/adapters/storage/filesystem.py):
the smallest adapter in the tree, and it does everything below.

## 1. Where it lives and what it may import

- **One package per library or service** under `src/ag/adapters/`: `arcpy/`, `networkx/`,
  `storage/`, `cluster/`, and `fakes/` for the test doubles. Adapter packages do not import
  each other; `_shared/` and `errors.py` are what they may share
  ([`.importlinter`](../../.importlinter), rows 7 and 17).
- **Only the adapter imports its library.** Third-party libraries are importable under
  `adapters/` alone, and each library's ignore line in `.importlinter` row 8 names the one
  module that imports it. Why: core logic depends on ports, never on a library, so a
  library can be replaced behind its port (ADR-0018 AR-D5,
  [`docs/decisions/0018-architecture.md`](../decisions/0018-architecture.md)).
- **An adapter imports `ag.ports`, `ag.core` and its own package, nothing above them.**
  `ag.runtime` is above it in the package stack (`.importlinter` row 1), and only a
  composition root imports `ag.adapters` (row 6).
- **Settings arrive as constructor values.** The composition root reads
  [`src/ag/runtime/env.py`](../../src/ag/runtime/env.py) and passes an adapter what it needs;
  an adapter never reads the environment. Why: one reader keeps configuration out of every
  other module, and [`tools/scan_sources.py`](../../tools/scan_sources.py) holds it to that
  file, so a credential has one path into the process and no adapter can be configured
  behind the entry's back.

## 2. How it conforms

- **Structurally, with no base class.** A port is a `typing.Protocol` under
  [`src/ag/ports/`](../../src/ag/ports/), and its module docstring is the contract: what each
  method does, what it never does, and what crosses it. Read that docstring first; it is
  the specification. Why: conformance asserted statically keeps the dependency arrow
  pointing one way (ADR-0018 AR-3, AR-D14, AR-D16).
- **The compile-time check** is an `if TYPE_CHECKING:` block at the foot of the adapter
  module that assigns an instance to the port type, as `filesystem.py` does. Pyright in
  strict mode then checks every signature. There is no runtime check (AR-D15).
- **A third-party client may satisfy a port directly** when its methods match (AR-D16);
  when they do not, the adapter is the thin class that makes them match.
- **A processing-port adapter publishes a capability record**,
  [`src/ag/ports/capabilities.py`](../../src/ag/ports/capabilities.py), naming the methods
  for which it honours `parents=`, as method objects and never names.
- **For `ArchiveClient`**, a local path is a file or a directory on every adapter, and how
  a directory is stored at a location is the adapter's: the filesystem client copies the
  tree, and an object-store client packs a directory into one object. Why: packing stays at
  the stage boundary and never happens per hop between the pods of a stage, since a
  geodatabase is a directory and packing it per hop costs CPU, wall clock and a class of
  lock bugs (ADR-0021 ST-D26, [`docs/decisions/0021-stages.md`](../decisions/0021-stages.md);
  ADR-0018 AR-R11).

## 3. What it raises

Failures are translated by their cause, never by the library that raised them (ADR-0018
AR-D23). Why: the cause, not the library, decides the caller's recovery.

- **A broken stated precondition** leaves as `PortContractError`, whether the adapter
  checks it before the call or translates it after.
- **A failure of what the adapter drives** leaves as the `PortError` member
  [`src/ag/ports/errors.py`](../../src/ag/ports/errors.py) declares for it: `EngineError`
  for a tool, `StorageError` for a store or transport. `StorageError` has its own class
  and its own exit code because its recovery differs: the pod failure policy retries a
  transport failure where an engine failure fails fast. The adapter raises the class; the
  exit-code mapping is the entries' and has not landed.
- **The adapter's own defect** leaves as `AdapterDefectError`
  ([`src/ag/adapters/errors.py`](../../src/ag/adapters/errors.py)) or passes through
  unchanged. It is a sibling of `PortError`, never a subclass, so code that handles a port
  condition can never swallow a bug in the adapter.
- **The context fields an adapter fills** are `method`, `tool` and `tool_messages`, through
  `fill_context` in [`src/ag/core/errors.py`](../../src/ag/core/errors.py). Never
  `operation`: the stage runner owns it, and `fill_context` never overwrites a field already
  set, so an adapter that wrote it would hide which generalization operation was running.
- **Every adapter of a port delivers the same failure as the same class**, so the shared
  conformance cases cover all of them. Why: a caller must not handle one port's failure
  two ways. The filesystem client lets `OSError` from its copy escape today; the fix, a
  `StorageError` with the original as its cause, lands with the second storage adapter and
  its shared cases.
- **An adapter over a library that holds process-global state** has one session module
  that alone runs its tools, holds that state and names the library's exception classes;
  every other call into the library runs inside the session's guard (AR-D23; the ArcPy
  session in `src/ag/adapters/arcpy/session.py`). A library without such state, a store
  client or a graph library, needs no session.

## 4. What it never does

- Read the environment, or import `ag.runtime` (section 1).
- Choose itself. No setting names an adapter; which adapter carries a port is an import
  contract decided at the composition root (ADR-0018 AR-D11, AR-D25; section 6).
- Let a library exception out (section 3).
- Build a remote path. Every remote path comes from `src/ag/core/locations.py`, and a
  storage adapter receives a finished location.
- Compute what the port does not ask for. A port docstring says what a method never does;
  the adapter does not add to it.

## 5. How it is tested

- **The shared conformance cases** under [`tests/conformance/`](../../tests/conformance/)
  are written once per port and run over every adapter of it through a parametrised
  fixture; [`tests/conformance/conftest.py`](../../tests/conformance/conftest.py) shows the
  pattern, an `Adapter` Protocol for what a case needs beyond the port and one fixture per
  adapter. A new adapter adds itself to the fixture and changes no case. Why: the cases are
  the port's contract, and an adapter that needs a different case has a different contract.
- **Two kinds of test double, kept apart.** A processing port has a fake adapter, the
  in-memory fake under `src/ag/adapters/fakes/memory/`, which runs the same conformance cases
  as ArcPy. It is row-identity accurate and geometry naive: it keeps rows, native indices,
  field types, parents and the pre-call checks exactly, and computes no geometry, since
  anything the fake computed correctly would be a second engine to maintain and a way for a
  test to pass on the fake and fail on ArcPy for a reason the fake hid. A transport port
  fakes the library instead: a narrow Protocol of the calls the adapter makes, which the
  real client satisfies structurally (AR-D16), so the adapter's logic runs in process with
  no service reachable.
- **Unit tests** under `tests/unit/adapters/` cover what is the adapter's alone, as
  `tests/unit/adapters/storage/test_filesystem.py` does for the scheme refusal and the
  replace-not-merge rule.
- **A break-once case for every guard**, in the same pull request, so a check that has
  never been seen to fail is not trusted: [testing and checks](testing.md), the
  break-it-once section. The case files under `tools/break_once/cases/` are edited only on
  an explicit request.
- **Where a test runs** is [testing and checks](testing.md): the `arcpy` marker, what runs
  in CI, and the image run for anything that needs the engine. A test that needs a network
  service does not run in CI.

## 6. How it reaches a run

- **A processing-port adapter joins a `PortSet`** in
  [`src/ag/runtime/compose.py`](../../src/ag/runtime/compose.py), which is the one
  composition of a toolbox from port instances; `arcpy_ports` there and `memory_ports` in
  `src/ag/runtime/local.py` show the two sets. `build_toolbox` takes instances and never an
  adapter name.
- **An adapter for a port outside the toolbox**, `ArchiveClient` now and `ClusterClient`
  later, is composed by the entries, `src/ag/runtime/pod_entry.py` and
  `src/ag/runtime/local.py` (ADR-0018 AR-D25). Neither entry branches on where it runs.
- **Storage clients are chosen by the location's scheme**, through a router in
  `src/ag/adapters/storage/` that both entries compose: an `s3://` location goes to the
  object-store client and any other to the filesystem client. The scheme is declared once,
  as a constant in the adapter that serves it, and the router and the entry's check
  reference it. Why: one code path from a developer's machine to the cluster, and no
  setting picks a client (ADR-0018 AR-5).

## Before opening the pull request

- The port docstring is the contract and the adapter adds nothing to it.
- The `if TYPE_CHECKING:` conformance block is at the foot of the module.
- The library is imported in one module, named on its `.importlinter` row 8 line.
- Every failure leaves as the class section 3 names, with the context fields of section 3.
- The adapter is in the conformance fixture and every shared case passes on it.
- Every guard has a break-once case and the case table's preflight passes.
- Docstrings follow [the docstring standard](docstring.md); the full check in
  [testing and checks](testing.md) is green; every tool ran through uv as
  [setup and toolchain](toolchain.md) describes.

---
### Navigation

- [Return to the contribution guide](index.md)
