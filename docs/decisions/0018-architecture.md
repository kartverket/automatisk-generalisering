# ADR-0018: Architecture: the boundary, the ports and the packages

**Status:** Accepted, 2026-10-22.

**Scope:** `ag/ports/` as a package, `ag/adapters/`, `ag/generalization/helpers/`,
`ag/observability/`, the composition roots in `ag/runtime/` and `ag/orchestrator/`,
`.importlinter`, and the conformance matrix in `tests/static/`. No A-items.

Related: ADR-0019 (what crosses a port), ADR-0020 (how an operation receives the ports),
ADR-0017 (row shape).

## Direction

1. Ports, adapters, composition roots, contract tests and fakes are adopted from
   ports-and-adapters. The store-oriented and application-oriented patterns of that literature
   are not: this is batch geoprocessing with one sequential executor, no requests and no
   transactional store.
2. A port is a capability the core calls out through, defined by the conversation it carries
   and not by a library. An adapter is per vendor, which adapter serves a port is chosen per
   port at the composition root, and a port's implementation may call other ports. A
   capability outside the geoprocessing seam, such as graph algorithms over abstract topology,
   is its own port.
3. The geoprocessing seam is split by kind of operation: primitive dataset operations, with
   schema and row work, on one side, and named generalization operators on the other.
   Primitive operations have near one-to-one equivalents in other engines; generalization
   operators have none and cost hundreds to thousands of lines each, so one port would block
   any non-arcpy adapter until every operator was rewritten. A generalization port may be
   built on the primitive ports, never the reverse.
4. Every port is a `typing.Protocol`. Conformance is structural and asserted statically; an
   adapter never inherits from a port.
5. A port exists only for a distinct external capability with a foreseeable second
   implementation. Logging and helpers are not ports.
6. The system runs on prem only, on SKIP, the organisation's Kubernetes platform, and has
   one engine environment: the project image, declared once in the Dockerfile. Every run
   and every test against the engine, and production, execute in it; engine-free checks
   and runs under the fake run wherever uv provides the pinned tools. The ArcGIS Pro
   interpreter is not an environment of the system. A run on a developer's machine goes
   through the same stage entry, settings reader and ports as a run on SKIP, with local
   adapters for storage and dispatch in place of SKIP's.

## AR-1 What is adopted, and on what grounds

**Direction.** Adopted decisions rest on domain-specific grounds, not textbook ones, and are
revisited on those grounds.

**Details.**

- **AR-D1** Ports are split by migration path and measured call-site frequency, not by "one
  reason to change". A port's boundary follows what the engines provide, not an application
  use case.
- **AR-D2** Ports are coarse. Interface segregation applies when clients depend on different
  subsets; here every operation may use any method of a port, and all adapters are
  constructed together. A large, implementation-oriented Protocol is the shape PEP 544
  cautions against; it is accepted knowingly. Whether the generalization port splits per
  operator is Q-B, settled by measurement once one operator is reimplemented.
- **AR-D3** Fakes over mocks: the real dependency is licensed, container-bound and slow.
- **AR-D4** The driving side is the orchestrator's CLI, the pod entry points and
  `tests/invariance/`; it sits outside the `core → ports → adapters` layering as the adapters
  on the driving side, and a composition root is where the two sides meet.
  `tests/invariance/` is a driving adapter, which is why one pipeline runs at K=4 under the
  harness and at K=16 under Kubernetes with no special-casing.

## AR-2 Ports and adapters

**Direction.** A port is a conversation the core has with an engine; the composition root
decides, per port, which adapter carries it.

**Details.**

- **AR-D5** The ports: `GeometryOps` (operations on spatial datasets), `TableOps` (schema,
  attributes and bulk row IO), `CartographicOps` (named generalization operators), `GraphOps`
  (graph algorithms over abstract topology), `ArchiveClient` (storage transport: a
  filesystem adapter for local runs and the volume, an S3 adapter for stage inputs and
  outputs), `ClusterClient` (job dispatch: local processes or Kubernetes Jobs on SKIP).
- **AR-D6** `TableOps` is separate from `GeometryOps`: a different conversation, schema and
  rows rather than geometry; it applies to non-spatial tables; and `GeometryOps.add_field()`
  reads wrong.
- **AR-D7** Whether `GraphOps` takes datasets or pure values is Q-C, open. The dataset-aware
  form changes no operation signature, so deciding is deferred until the code that turns on
  it is read.
- **AR-D8** Migration order: `TableOps` first, then `GeometryOps`, then generalization
  operators one at a time, each written against the other ports rather than a new library, so
  the arcpy `CartographicOps` adapter shrinks method by method.
- **AR-D9** `CartographicOps` may use `GeometryOps`, `TableOps` and `GraphOps`; those three
  never use `CartographicOps`. The ports stay acyclic, linted. An adapter that consumes other
  ports is a client of their contracts, not of their implementations, and the composition
  root wires it.
- **AR-D10** An implementation that adapts nothing is not an adapter. A generalization
  operator written on the primitive ports is domain logic that satisfies `CartographicOps`
  and lives in a top-level `cartography/`, so `adapters/` means "wraps somebody else's
  library", and the port names no arcpy concept.
- **AR-D11** Only `runtime/` and `orchestrator/` choose which adapter to instantiate.
  `runtime/compose.py` takes port instances, never an adapter name, and the fake is imported
  by `runtime/local.py` alone.
- **AR-D12** Port vocabulary comes from OGC CQL2, OGC Simple Features and the ICA
  generalization operator taxonomy, never from arcpy's spelling. A port modelled on arcpy
  would pass every test today and be worthless on the day it is needed.
- **AR-D13** An operation that needs several ports receives them as one `Toolbox`
  (ADR-0020 OP-3).
- **AR-D23** An adapter whose driven system holds process-global state has one session
  module that alone runs its tools, holds that state and names its exception classes; every
  other call into the driven system, including the fetches and the conversions that touch
  its objects, runs inside the session's guard. No exception from what an adapter drives
  leaves it untranslated: a broken stated precondition leaves as `PortContractError`, a
  failure of the driven system as the `PortError` member `ag.ports.errors` declares for that
  failure, carrying what was asked and what came back, and a defect of the adapter's own as
  `AdapterDefectError` or unchanged. How an adapter enforces this is its own. The ArcPy
  adapter enforces the names with a constrained type stub and the direct uses with a static
  scan; a call on an engine object is a review rule.
- **AR-D27** The ArcPy session owns what the engine's import does to the process:
  `open_session` performs the process's first engine import, snapshots the `__main__`
  namespace before it and afterwards restores every name the import added or rebound, and
  refuses when the engine is already imported, because a snapshot taken after that import
  protects nothing. A process that cannot route its first engine import through the session
  runs as a module (`python -m`), which keeps its own namespace out of `__main__`.

## AR-3 Ports are Protocols

**Direction.** Conformance is structural, asserted statically and never by inheritance, so
the dependency arrow points one way.

**Details.**

- **AR-D14** Conformance is asserted by an `if TYPE_CHECKING:` assignment at the bottom of
  each adapter module, and by one adapter × port matrix in `tests/static/` that covers the
  fakes.
- **AR-D15** There is no runtime enforcement: `@runtime_checkable` with `isinstance` checks
  method names only, not signatures.
- **AR-D16** Third-party clients and plain dataclass test doubles satisfy a Protocol with no
  wrapper.

## AR-4 Packages that are not ports

**Direction.** Observability and helpers are ordinary packages: logging has no vendor to adapt
and no second implementation, and helpers compose port calls without being scheduled.

**Details.**

- **AR-D17** There is no log port. `observability/` imports stdlib `logging` and `core.types`
  only. Every package may import it except `core/`, which stays side-effect free.
- **AR-D18** Archived logs are transported by `ArchiveClient`. The JSONL record schema is the
  contract; changing it breaks the merge in `orchestrator/`.
- **AR-D19** Context fields travel in a `ContextVar` set by a logging filter, not as a
  parameter. It is the one place ambient passing is accepted, because the context carries no
  capability (ADR-0020 OP-D23).
- **AR-D20** Reusable, object-agnostic, scale-agnostic functions that compose port calls live
  in `generalization/helpers/`, one module per subject: `lines`, `polygons`, `points`,
  `topology`, `attributes`, `extents`. They are called only from inside operations, never
  named in a stage and never scheduled.
- **AR-D21** Membership is mechanical: a helper is not decorated with `@operation`. The
  subject axis is declared, not emergent.
- **AR-D22** `operations/shared/` holds operations shared between objects. It is not a
  helpers package: a helper composes port calls and is never scheduled, a shared operation is
  declared in a stage like any other.

## AR-5 Environments

**Direction.** One engine environment and one code path from a developer's machine to SKIP:
where a run executes is an adapter choice at the composition root, never a branch in the
code it runs.

**Details.**

- **AR-D24** The Dockerfile holds the one declaration of the image and its tag. A document
  names the image by that declaration; a command that must spell the tag copies it from
  there.
- **AR-D25** The orchestrator composes a run with `ClusterClient` and names a pod's entry
  module through its constant in `runtime/pod.py`; `ag.runtime.pod_entry` composes a stage
  with `ArchiveClient` and the engine ports and calls the stage function in
  `runtime/stage_entry.py`; `ag.runtime.local` composes the same function with the fake.
  Neither entry branches on where it runs, and no pod dispatched to SKIP can run on the
  fake.
- **AR-D26** The dispatch port's first adapter is local processes; Kubernetes Jobs on SKIP
  joins when partitioning lands. The K-invariance harness drives the local adapter.

## Rejected

- **AR-R1** Repository and Unit of Work. No transactional aggregate store: the datasets the
  adapters read and write are the store, whatever their format, and the pod is the unit of
  work. Reopened by a transactional store behind a port.
- **AR-R2** The application-layer patterns: entities and aggregates, a service layer above
  operations, a message bus with domain events and CQRS. Feature classes on disk are not
  object graphs; operations are the use cases; one sequential executor and one writer per
  object. Reopened by concurrency within a pod, a second writer per object, or a
  request-serving use; any of these changes Direction 1. Nothing reopens entities.
- **AR-R5** A formal primary port. One driving actor, Kubernetes via the orchestrator. The
  CLI, the pod entry points and the invariance harness are driving adapters, not further
  actors; a Protocol around one caller is ceremony. Reopened by a second driving actor that
  needs a call shape the pod entry points do not offer.
- **AR-R6** `ABC` ports. The adapter must subclass the port, so the arrow points both ways;
  one inherited interface grows past its callers. Reopening this changes Direction 4.
- **AR-R7** A log port. It fails the port test on every clause: stdlib, no vendor to adapt,
  no second implementation foreseeable. Reopened by a log transport stdlib handlers cannot
  reach.
- **AR-R8** Other names for the helpers package: `tools/`, `toolkit/`, `composites/`. "Tool"
  is retired and collides with port methods and arcpy tools; "composite" is
  multipart-geometry vocabulary here. Reopened by the terminology retiring the collision:
  `tool` leaving the retired-words list, or multipart geometry leaving the vocabulary. The
  rename itself is one `git mv` and one `.importlinter` line.
- **AR-R9** A cloud runtime beside the on-prem one. A second runtime doubles the storage and
  dispatch adapters and brings placement into every stage. No cloud environment is built;
  the legality tracking on stage inputs is kept so that one costs as little as possible to
  add. Reopened by an organisational platform decision, at the price of a storage adapter, a
  dispatch adapter and the return of placement to the stage model, since `Classification`
  would again decide where a stage may run and not only where a product may be stored.
- **AR-R10** The ArcGIS Pro interpreter as an environment of the system. Developers have it
  and legacy runs on it, but its build is not production's and a pass there is not a pass
  in the image. Reopened only if production moved to Pro's build, which Direction 6
  excludes.
- **AR-R11** Packing per hop between the Jobs of a stage. Packing stays at the stage
  boundary, one object per transfer directory in the object store; inside a stage it is
  rejected, because a geodatabase is a directory and packing it per hop costs CPU, wall
  clock and a class of lock bugs the shared volume avoids. Reopened by the volume's
  throughput or metadata load failing at hundreds of pods per stage, or by the platform
  withdrawing ReadWriteMany.
