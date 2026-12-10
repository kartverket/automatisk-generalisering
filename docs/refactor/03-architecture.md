# Architecture: packages, ports, and layering

**Status:** TARGET — not yet implemented

**Owns:** how the code is structured — the system boundary, the ports and their vocabulary,
package layering and import direction, the helper layer, observability, failure handling, and
the source tree.

**Does not own:** how the system executes — declarations, derivation, storage scopes, legality,
partition correctness and validation are [02-runtime](02-runtime.md); vocabulary is
[terminology](../terminology.md); what changes in the current codebase is
[04-migration](04-migration.md).

**Graduates when:** `.importlinter` exists and passes in CI, and at least one port has an
adapter plus a contract-test suite. At that point the tree here becomes illustrative and the
contracts file is authoritative.

**Executable companion:** [`template_code/`](template_code/README.md) was a learning pass and is
not promoted. It is the source for lifts into `src/ag`, module by module, each citing its verdict
in `temp/findings/template_review.md`; it no longer mirrors [§7](#7-the-tree). Where it and this
document disagree, this document is right and the code is the bug.

**Assumption:** all existing code is changeable. `temp_skip_folder/` is a WIP proof that the
K8s shape works; nothing in it survives as written.

Every subsection is tagged **Decided**, **Recommended** (with the question that would reopen
it), or **Open**.

---

## Summary

The system must be able to replace arcpy on need, and networkx and shapely carry the same
requirement. No second adapter is planned or scheduled, so the value delivered now is entirely
in the *shape* of the contracts: a port modelled on arcpy's spelling would pass every test today
and be worthless on the day it is needed. Port vocabulary therefore comes from OGC CQL2, OGC
Simple Features, and the ICA generalization operator taxonomy.

Six ports. `GeometryOps`, `TableOps` and `CartographicOps` split the geoprocessing seam so the
migration can be incremental. `GraphOps` covers networkx. `ArchiveClient` and `ClusterClient`
already have implementations.

A `Geometry` value type sits alongside them so row-level geometry logic survives the migration.

There is no format port and no log port.

---

## Contents

1. [System boundary and constraints](#1-system-boundary-and-constraints)
2. [The ports](#2-the-ports) — the six · vocabulary from open standards · contract shape ·
   selection is a predicate value · the other libraries · format is the same seam
3. [Rows, geometry values, and the cursor](#3-rows-geometry-values-and-the-cursor) —
   no cursor · the Geometry value type · decomposition: line_topology.py
4. [Layers and the import hierarchy](#4-layers-and-the-import-hierarchy) — the rules ·
   enforcement · thick adapters · how ports reach the code · the driving side ·
   adapter-internal scratch · deliberate deviations
5. [The helper layer](#5-the-helper-layer) · 6. [Observability](#6-observability)
7. [The tree](#7-the-tree) — src/ag · ports conventions · stage wiring · object-major ·
   symbology · contract tests
8. [Failure and disruption](#8-failure-and-disruption) ·
   9. [Open questions](#9-open-questions) · 10. [Decisions](#10-decisions)

---

## 1. System boundary and constraints

### 1.1 What is outside

**Decided.**

Everything the system reads or writes but does not control:

| external system | relationship |
|---|---|
| NVDB | raw road source, `Scale.RAW`, `PREM_ONLY` |
| the N50/N100 product registry | ladder inputs read as `ProductIdentity`, published products written back to the same |
| Scality (on-prem) | object storage, `s3://`; the restricted side |
| GCS (cloud) | object storage, `gs://` |
| the ArcGIS licence server | required by every arcpy adapter; a single point of failure for the partition tier |
| Kubernetes, two clusters | the only execution substrate |
| downstream product consumers | read published identities; the reason `Publish` is a human decision |

Two consequences that are otherwise implicit. Legality
([02-runtime §5](02-runtime.md#5-legality-and-placement)) is entirely a statement about which
of these a datum may reach. And the two lineage-root types are what "something crossing this
boundary" means — `ExternalSource` inward only, `ProductIdentity` in both directions — which is
why they are the only places a location is declared. Only the inward one carries a
classification: what we produce is computed, never declared. ADR-0021 ST-D5.

### 1.2 What forces the design

**Decided.**

**The system must be able to replace arcpy on need.** Licensing terms, vendor roadmap and
platform direction are outside our control, and a change in any of them must cost an adapter
rather than a rewrite. That is what turns the geoprocessing seam into a genuine port rather than
a wrapper: the test is a *foreseeable* second implementation, the same test
[02-runtime §10](02-runtime.md#10-explicitly-not-building) (the explicitly-not-building list)
uses to justify `ArchiveClient`. networkx and shapely carry the same requirement at smaller
scale.

**No second adapter is planned or scheduled.** The value delivered now is the shape of the
contracts, not working alternatives — and a contract shaped after the incumbent buys nothing on
the day it is needed. Hence [§2.2](#22-port-vocabulary-comes-from-open-standards).

**Python domain and Kubernetes are permanent.** File format, storage backend and processing
engine are assumed temporary.

---

## 2. The ports

### 2.1 The six

**Decided.**

| port | conversation | ~size |
|---|---|---|
| `GeometryOps` | operations on spatial datasets | 25–35 |
| `TableOps` | schema, attributes, and bulk row IO | 10–15 |
| `CartographicOps` | named generalization operators | 8–12 |
| `GraphOps` | graph algorithms over abstract topology | ~8 |
| `ArchiveClient` | object storage transport | 2 |
| `ClusterClient` | Kubernetes job lifecycle | 4–5 |

The ports and the split: ADR-0018 Direction 2 and 3, AR-D5, AR-D6. Protocols and conformance:
ADR-0018 Direction 4, AR-D14. The cartography toolbox is 78 of 2801 tool call sites here
across 16 distinct tools ([04-migration, Appendix A](04-migration.md#appendix-a-measurements)):
the residue is small and enumerable.

**Prior art:**

- Cockburn 2005 for the pattern itself.
- Percival & Gregory, *Architecture Patterns with Python* (O'Reilly), for the Python treatment
  this design follows on fakes over mocks and edge-to-edge testing — see `tests/conformance/` and
  `adapters/fakes/`. Its store-oriented patterns are rejected per
  [§4.7](#47-deliberate-deviations).
- Django's `Q` and SQLAlchemy's `BooleanClauseList` for the predicate algebra in
  [§2.4](#24-selection-is-a-predicate-value).

### 2.2 Port vocabulary comes from open standards

**Decided.**

Vocabulary from open standards: ADR-0018 AR-D12. The mappings below are reference.

**Spatial predicates: OGC CQL2 / DE-9IM.** CQL2 defines standardized spatial predicate
functions with an `s_` prefix over the DE-9IM relation model: `s_intersects`, `s_within`,
`s_contains`, `s_touches`, `s_crosses`, `s_overlaps`, `s_disjoint`, `s_equals`, plus
`s_dwithin` for distance. Two arcpy relations have no standard equivalent and are expressed as
composites rather than as magic relations:

- `WITHIN_A_DISTANCE` → `s_dwithin`; keep as `Relation.DWITHIN` + `distance_m`.
- `HAVE_THEIR_CENTER_IN` → not a relation but `s_within(centroid(geom), other)`. Express it
  that way so a SQL or dataframe adapter has something to compile. This is the rule fan-in
  uses to decide feature ownership.

**The general form, because this recurs across the cartography toolbox.** An arcpy tool with
no OGC counterpart usually decomposes into **two standard operations plus one explicit rule**,
and expressing it that way rather than adopting it as a port method is the default:

| vendor tool | standard operations | the rule |
|---|---|---|
| `HAVE_THEIR_CENTER_IN` | `centroid`, `s_within` | apply the second to the first |
| `Identity` | `intersection`, `difference` | `merge` the two results |
| `FeatureToPoint(inside=)` | `point_on_surface`, `centroid` | pick by whether the point must lie on the feature |

The test is whether the rule is something a cartographer would state. If it is, it belongs in
the domain layer where someone can argue with it; a port method named after the vendor's
composite hides it, and buys a future adapter a primitive nothing else has. If the rule is
arbitrary — true bookkeeping internal to one engine — that is the case for a port method
instead. The worked decomposition is `_attach_area_attributes` in
[`template_code`](template_code/ag/operations/road/__init__.py).

**Geometry operations: OGC Simple Features.** `buffer`, `intersection`, `difference`,
`union`, `convex_hull`, `centroid`, `boundary` carry the same semantics in PostGIS, GEOS,
shapely and DuckDB. `erase` becomes `difference`; `clip` stays `clip`, meaning dataset-level
rather than geometry-level.

**Cartographic operators: the ICA taxonomy.** Vendor-neutral operator vocabulary —
selection/elimination, simplification, smoothing, aggregation, amalgamation, collapse,
displacement, typification, exaggeration, enhancement, classification:

| arcpy tool | operator | port method |
|---|---|---|
| `ResolveBuildingConflicts` | displacement + elimination | `displace_features` |
| `ResolveRoadConflicts` | displacement | `displace_features` |
| `PropagateDisplacement` | displacement | `propagate_displacement` |
| `ThinRoadNetwork` | selection (network) | `select_network` |
| `SimplifyLine` / `SimplifyPolygon` | simplification | `simplify` |
| `SmoothLine` | smoothing | `smooth` |
| `AggregatePolygons` | aggregation | `aggregate` |
| `MergeDividedRoads`, `CollapseDualLinesToCenterline` | collapse | `collapse_to_centerline` |
| polygon-to-point | collapse | `collapse_to_point` |

The names describe what the cartographer wanted rather than which vendor button was
pressed, and each maps to a published literature trail for whoever reimplements it.

### 2.3 Contract shape

**Decided.**

- Contract shape: ADR-0019 PC-1, PC-D1 and PC-D4.
- **Every handle parameter carries a direction marker, and every output declares its row
  shape.** `In`, `Out`, `Mutates` and `ParentsOut` are `Annotated` aliases over `ScratchHandle`
  from `core/handles.py`; `@row_shape` on the Protocol method declares each `Out` on two axes,
  cardinality and ids, and names the input its rows derive from. The declaration is read from
  the Protocol, never from an adapter, and a static test over the surface rejects an undeclared
  output, an unmarked handle and the illegal cells. ADR-0017.

### 2.4 Selection is a predicate value

**Decided.**

Selection as a predicate: ADR-0019 Direction 2, PC-2, PC-D5 to PC-D9 and PC-R1. It collapses
the largest idiom cluster in the codebase, the 616-site make-layer/select triple
([04-migration, Appendix A](04-migration.md#appendix-a-measurements)), into two methods and a
value type.

The full vertical slice, port to call site — the only end-to-end example in these documents.

```python
# ── ports/predicates.py ──────────────────────────────────────────────────────
class Relation(Enum):                        # CQL2 names, see "port vocabulary" above
    INTERSECTS = "s_intersects"; WITHIN = "s_within"; DWITHIN = "s_dwithin"

class Predicate:                             # `&`, `|`, `~` construct And/Or/Not nodes
    def __and__(self, other: Predicate) -> Predicate: return And((self, other))
    def __or__(self, other: Predicate) -> Predicate:  return Or((self, other))
    def __invert__(self) -> Predicate:                return Not(self)

@dataclass(frozen=True)                      # attribute leaves (PC-D19): Compare, IsIn,
class Compare(Predicate): field: FieldName; op: Comparison; value: AttributeValue  # IsNull,
class Attr:               # RawAttr; built as Attr.cmp / Attr.in_ / Attr.is_null / Attr.raw
    @staticmethod
    def cmp(field: FieldName, op: Comparison, value: AttributeValue) -> Compare: ...
@dataclass(frozen=True)
class Spatial(Predicate): relate_to: ScratchHandle; relation: Relation; distance_m: float | None = None
@dataclass(frozen=True)
class And(Predicate):     terms: tuple[Predicate, ...]
@dataclass(frozen=True)
class Or(Predicate):      terms: tuple[Predicate, ...]
@dataclass(frozen=True)
class Not(Predicate):     term: Predicate

class GeometryOps(Protocol):
    def select(self, *, input: ScratchHandle, where: Predicate, output: ScratchHandle) -> None: ...
    def count(self, *, input: ScratchHandle, where: Predicate | None = None) -> int: ...

# ── adapters/arcpy/predicates.py ─────────────────────────────────────────────
@dataclass(frozen=True)
class Negated(Predicate): term: Predicate    # adapter-internal; never crosses the port

_COMBINE = {Combine.NEW: "NEW_SELECTION", Combine.ADD: "ADD_TO_SELECTION",
            Combine.REMOVE: "REMOVE_FROM_SELECTION", Combine.SUBSET: "SUBSET_SELECTION"}

def push_negation(p: Predicate, negate: bool = False) -> Predicate:
    """De Morgan to the leaves. arcpy inverts only at a leaf (invert_where_clause,
    invert_spatial_relationship), so Not(And(...)) has no representation."""
    match p:
        case Not(term):
            return push_negation(term, not negate)
        case And(terms):
            return (Or if negate else And)(tuple(push_negation(t, negate) for t in terms))
        case Or(terms):
            return (And if negate else Or)(tuple(push_negation(t, negate) for t in terms))
        case _:
            return Negated(p) if negate else p

def apply(layer: str, p: Predicate, combine: Combine) -> None:
    """And -> SUBSET the running selection; Or -> ADD to it."""
    match p:
        case And(terms) | Or(terms):
            rest = Combine.SUBSET if isinstance(p, And) else Combine.ADD
            apply(layer, terms[0], combine)
            for t in terms[1:]:
                apply(layer, t, rest)
        case Attr() | Negated(Attr()):
            ...          # SelectLayerByAttribute, invert_where_clause
        case Spatial() | Negated(Spatial()):
            ...          # SelectLayerByLocation, invert_spatial_relationship

# The same tree in a SQL adapter — the awkwardness above is one adapter's, not the model's:
#   And(terms) -> " AND ".join(compile(t) for t in terms)
#   Not(term)  -> f"NOT ({compile(term)})"
#   Spatial(h, Relation.DWITHIN, d) -> f"ST_DWithin(geom, {ref(h)}, {d})"

# ── runtime/partition.py ─────────────────────────────────────────────────────
toolbox = Toolbox(geometry=ArcpyGeometryOps(session), table=..., cartographic=..., graph=...)

# ── operations/road/selection.py ─────────────────────────────────────────────
# every European road within 500 m of water, excluding any that cross a railway
tb.geometry.select(
    input=roads,
    where=Attr.cmp("vegkategori", Comparison.EQ, "E") & DWithin(water, 500) & ~Intersects(railway),
    output=selected,
)
```

`DWithin(water, 500)` and `Intersects(railway)` are constructors over
`Spatial(relate_to=..., relation=Relation.DWITHIN, distance_m=500)` and
`Relation.INTERSECTS`; `Attr.cmp` builds a `Compare` leaf, one of the four structured
attribute leaves of ADR-0019 PC-3 (the field names are NVDB's).

### 2.5 The other libraries

**Decided.**

- **networkx → `GraphOps`** (ADR-0018 AR-D5, AR-D7). Build a graph from edges, connected
  components, shortest path, MST, cycle detection. Currently
  `custom_tools/general_tools/graph.py`, `_UnionFind` inside `line_topology.py`, and the
  river strahler modules.
- **shapely → below the `Geometry` value type** (ADR-0019 PC-D25).
- **numpy → not a port.** A data structure, not a capability (ADR-0018 Direction 2).

### 2.6 Format swappability is the same seam

**Decided.**

`buffer(input: ScratchHandle, output: ScratchHandle)` implies the engine can read and write
whatever those handles point at. Format and engine are not independent: a geoparquet future
is a non-arcpy-engine future.

So there is no format port. Swappability comes from the engine ports plus
`staging/workspace.py` — the one module that knows the workspace/layer join rule
(`x.gdb/layer` vs `x.gpkg` vs `dir/layer.shp`), name legality and budget, and whether a
workspace is a directory (pack for object storage) or a single file. An enum plus three
functions: data with several values, not a capability with several implementations.

---

## 3. Rows, geometry values, and the cursor

### 3.1 No cursor

**Decided.**

`SearchCursor`, `UpdateCursor` and `InsertCursor` are 483 call sites here
([04-migration, Appendix A](04-migration.md#appendix-a-measurements)) and the least portable
arcpy API: streaming row iterators with a vendor field-token language (`SHAPE@`, `OID@`,
`SHAPE@XY`).

Target engines are vectorized, where a row loop is idiomatically wrong and orders of
magnitude slower. Porting the cursor faithfully would make the slowest arcpy-shaped pattern
part of the contract and guarantee a bad second adapter. No cursor: ADR-0019 Direction 4,
PC-4, PC-D22 to PC-D24.

These 483 sites are the most expensive part of the migration and the least mechanically
translatable.

### 3.2 The `Geometry` value type

**Decided.**

Some logic manipulates geometry values in Python rather than whole datasets:
`line_topology.py` constructs `arcpy.Polyline(arcpy.Array([arcpy.Point(x, y), ...]))`,
inspects `.firstPoint` and `.lastPoint`, and inserts the results. That is our algorithm, and
a dataset-level port gives it nowhere to live.

The value type: ADR-0019 PC-D25. Adapters convert at the boundary:
`arcpy.Polyline(arcpy.Array(pts))` ↔ `LineString(coords)`, `.firstPoint`/`.lastPoint` ↔
`coords[0]`/`coords[-1]`.

### 3.3 Decomposition: `line_topology.py`

**Decided.**

6581 lines, the hardest case in the repo, and it decomposes without residue:

| today | lands in |
|---|---|
| `SearchCursor` over OIDs, near-table rows, `original_id_field` | `TableOps.read_rows` |
| `MakeFeatureLayer` + `SelectLayerByAttribute` / `ByLocation` | the `Predicate` algebra |
| `GenerateNearTable` | a `GeometryOps` method |
| `_UnionFind`, connected components | `GraphOps` (signature open: **Q-C**) |
| `arcpy.Polyline`, `.firstPoint`, `.lastPoint` | `Geometry` |
| `InsertCursor` with `SHAPE@` | `TableOps.write_rows` |

`_GeneratedLineRecord` exists only to buffer rows because arcpy cannot insert while an
`UpdateCursor` is open. Under bulk read/write it disappears.

---

## 4. Layers and the import hierarchy

```
orchestrator/                composition root for a run
runtime/                     composition root for a pod: chooses adapters, assembles Toolbox
generalization/              ALL domain code: registry > pipelines > operations > helpers >
                             tuning | errors | sources | products | classification_rules
lineage/   staging/          identity above the ports; pod-local paths. runtime/ only.
adapters/                    arcpy, fakes, networkx, storage, cluster; _shared, errors
ports/                       Protocols and the values that cross them
core/                        types, declarations, planning; imports stdlib only

observability/               horizontal leaf: stdlib + core.types; imported by all except core/
```

Nothing imports `adapters/` except the composition roots. The stack is enforced by
[`.importlinter`](../../.importlinter) at the repository root (§4.2), which is authoritative;
this section and §7 describe it.

### 4.1 The rules

**Decided** (revised 2026-09-22 when the contracts landed; the accepted tree is
`temp/findings/project_tree.md`, whose §6 is the row-by-row source of the contracts).

| package | may import | may **not** import | contract |
|---|---|---|---|
| `core/` | stdlib only | everything else in `ag` | row 3 |
| `ports/` | `core.handles`, `core.types`, `core.injection`, `core.errors`, stdlib | any other `core` module; everything above `ports` | row 4; row 5 keeps the ports acyclic: `toolbox` above `cartographic_ops` above the three independent Protocols above `predicates` above the value modules |
| `adapters/` | `ports`, `core`, `adapters._shared`, `adapters.errors`, **its own vendor library** | another adapter package; anything above `adapters` | rows 6, 7, 8, 16, 17, 18 |
| `lineage/`, `staging/` | `core`, `ports`, `adapters` | each other; anything above | rows 9, 10 (importable by `runtime` only) |
| `generalization/` | `core`, `ports`, `observability`, and inside it the layers of row 2 | `adapters`, `staging`, `runtime`, `orchestrator`, `lineage` | rows 2, 11, 12, 13 |
| `generalization/sources.py`, `products.py` | `core` only; leaves | everything else in `ag` | row 11 |
| `generalization/operations/`, `helpers/` | `core.handles`, `core.operations`, `core.types`, `core.injection`, `core.errors`, `core.warnings`, `ports`, `observability`, `generalization.helpers`, `generalization.errors` | `core.data_objects`, `core.pipeline` and anything that imports them; `sources`, `products`, `pipelines`, `registry` | rows 2, 12 |
| `observability/` | stdlib, `core.types` | everything else in `ag`; and `core`, `generalization.pipelines` may not import `observability.context` | rows 14a, 14b |
| `runtime/` | everything; `runtime.local` alone may import `adapters.fakes` | — | rows 1, 18 |
| `orchestrator/` | `core`, `generalization.registry`, `ports.cluster`, `ports.archive`, `observability`, `adapters` except `arcpy` | `generalization.operations`, `adapters.arcpy`, `staging`, `lineage`, other ports | rows 1, 10, 15 |

Every package except `core/` may import `observability/`; `core/` stays side-effect free.

**Only `adapters/` may import a third-party processing library.** `arcpy` may be imported
anywhere under `adapters/arcpy/`; tools, `arcpy.env` and vendor exceptions are reached through
`adapters/arcpy/session.py` only, enforced by the type stub in `stubs/arcpy_constrained/`,
applied by pyright execution environments to the adapter and to `tests/support/arcpy/` and
nowhere else, and a static scan, not by an import contract (`project_tree.md` §6.1; the stub
location was corrected there on 2026-10-02). `networkx` is imported by
`adapters/networkx/graph_ops.py` alone; `shapely` and the storage clients only under
`adapters/`. This makes
[02-runtime §2.6](02-runtime.md#26-declarations-must-be-constructible-without-touching-data)
(declarations constructible with no data and no arcpy) pass by construction.

Adapter choice: ADR-0018 AR-D11. The leaves: ADR-0021 ST-D3, ST-D7; a docstring saying "leaf
module" is not enforcement — a contract is.

### 4.2 Enforcement

**Decided.** Landed 2026-09-22 (slice 0).

[`.importlinter`](../../.importlinter) at the repository root, run by the `lint-imports` hook in
pre-commit and CI, is **authoritative** for the import rules; §4.1 and §7 are descriptions of
it. It holds twenty-four contracts over the eighteen rows of `project_tree.md` §6, named by row
number, and every contract was broken once on purpose with a probe module when it was written,
because a contract over an empty tree passes whether or not its names are right.

| contract type | rows | enforces |
|---|---|---|
| `layers`, `exhaustive = true` | 1 | the package stack, `core` at the bottom, `orchestrator` at the top; a new top-level package fails until it is given a layer |
| `layers`, `exhaustive = true` | 2 | the stack inside `generalization/`, and a new domain module fails until it is placed |
| `layers` | 5, 17 | the ports acyclic; inside each adapter, port packages over `support` over `_base` over the session or store |
| `forbidden` | 3, 4, 11, 12, 13, 14a, 14b, 15 | what a package may not import, following indirect imports where the rule needs it (row 12: `operations/` never reaches a `DataObject`, ADR-0019 PC-D1) |
| `forbidden`, external packages | 8 | `arcpy` only under `adapters/arcpy/`, `networkx` in one module, `shapely` and the storage clients only under `adapters/` |
| `protected` | 6, 9, 10, 18 | the allow-lists: who may import `adapters`, `staging`, `lineage`, `adapters.fakes`; written as `protected` rather than `forbidden` so that a new package is denied until added on purpose |
| `independence` | 7, 16 | adapter packages do not import each other; the group modules of one port package do not import each other |

What the contracts cannot see is covered elsewhere, as `project_tree.md` §6.1 lists:
environment reads and imports by string by `tools/scan_sources.py` (also a static test); the
reach-through `tb.geometry._port` by ruff `SLF001` over `generalization/`; the tools-only rule
for `session.py` by the ArcPy stub; class contents by `tests/static/test_adapter_groups.py`
(slice 1a). The fake's import contract (row 18) is completed by `runtime/stage_ref.py`, the
one import by string: it refuses a reference under `ag.adapters.fakes.` or `ag.runtime.`
and any module outside `ag.generalization.` before importing, and checks the imported
module's name again, since a string from the command line is the one import no contract
sees (ADR-0018 AR-D11, AR-D25).

### 4.3 Port layering and thick adapters

**Decided.**

Port layering and thick adapters: ADR-0018 Direction 3, AR-D9, AR-D10. The composition root
wires an adapter that consumes other ports:

```python
class OpenCartographicOps:                       # satisfies CartographicOps
    def __init__(self, geometry: GeometryOps, table: TableOps, graph: GraphOps): ...
    def displace_features(self, **kwargs) -> None: ...  # thousands of lines, ports only
```

The eventual non-arcpy `CartographicOps` is written against `GeometryOps`/`TableOps`/
`GraphOps`, not against GeoPandas directly, so it can be developed and tested while arcpy is
still the backend.


### 4.4 How ports reach the code

**Decided.**

How ports reach the code: ADR-0020 Direction 4, OP-3, OP-D19, OP-D20, OP-D23.

```python
@dataclass(frozen=True)
class Toolbox:
    geometry: GeometryOps
    table: TableOps
    cartographic: CartographicOps
    graph: GraphOps
```

**Composition.** `runtime/compose.py` is the one place a `Toolbox` is assembled:
`build_toolbox(ports=PortSet(...))` takes instances typed by their Protocols and never an
adapter name. `compose.arcpy_ports()` builds the set over the ArcPy adapter on the session it
opens, the process's first engine import; `runtime/local.py` builds the same set over the fake,
which it alone may import. The stage entry, `runtime/stage_entry.run_stage`, takes the
toolbox as a parameter, so the K-invariance harness and a local run drive the same function
the pod does (ADR-0018 AR-D11, AR-D25).


### 4.5 The driving side

**Decided.**

The driving side: ADR-0018 AR-D4; the primary port: AR-R5. Cockburn names a test harness as the natural primary adapter and isolated-mode execution as
the pattern's ultimate payoff.

The two entry modules are the driving adapters on the runtime side: the pod entry,
`ag.runtime.pod_entry`, and the local runner, `ag.runtime.local`, each read the settings
once, compose the toolbox and call the stage entry's one function; neither branches on where
it runs (ADR-0018 AR-D25).

### 4.6 Adapter-internal scratch

**Decided.**

**Lifetime test.** An intermediate that dies before the port method returns belongs to the
adapter. One that must survive the call is the caller's, and is a `ScratchHandle`.

**Allocation.** `ScratchFileManager` allocates a workspace for the adapter exactly as it does
for an operation. `runtime/` passes the workspace path plus the computed name budget (a plain
`int`) to the adapter constructor, so the adapter never imports `staging/` —
[§4.1](#41-the-rules) holds, and so does
[02-runtime §4.2](02-runtime.md#42-scratch-workspaces-and-naming)'s "the manager owns every
path in the pod scratch root".

**Retention differs from the declared tiers.** Adapter intermediates are deleted on successful
completion and retained on failure, so a failure lands in the scratch dump and a success does
not inflate it. Declared handles are always kept.

**On graduation to `cartography/`** ([§4.3](#43-port-layering-and-thick-adapters)), an
implementation gets a `ScratchScope` factory by constructor injection instead, so its
intermediates become trail-bearing and dumpable. Port signatures do not change.

### 4.7 Deliberate deviations

**Decided.**

Adopted selectively: ADR-0018 Direction 1, AR-1, AR-D1, AR-D2, AR-R1, AR-R2.

The K-invariance harness
([02-runtime §7.2](02-runtime.md#72-partition-invariance-is-testable--build-it-first)) is the
most valuable correctness mechanism in the system, and it is not a hexagonal artifact.
Partition correctness is data-shaped, and no architecture pattern addresses it.

---

## 5. The helper layer

**Decided.**

Helpers: ADR-0018 Direction 5, AR-4, AR-D20 to AR-D22, AR-R8. Scope passing: ADR-0020 OP-D20.

**Subject axis**, as reference: `lines.py` (segmentation,
isolated removal, endpoints, angles), `polygons.py` (hole filling, small-feature
elimination), `points.py` (rotation, placement), `topology.py` (node/edge construction,
connectivity), `attributes.py` (field derivation above `TableOps`), `extents.py` (envelope
and partition geometry).

**Promotion rule.** A helper used by one object's operations stays next to them in
`operations/road/`; it moves here on a second caller from a different object.

---

## 6. Observability

**Decided.**

Observability is not a port: ADR-0018 Direction 5, AR-4, AR-D17 to AR-D19, AR-R7.

**JSONL**, because text logs do not merge deterministically: multi-line tracebacks, no stable
sort key.

**Every record carries** `run_id`, `stage_id`, `pod_role`, `partition_index`,
`partition_count`, `operation`, `level`, `ts`, `seq`. `seq` is a per-process monotonic
counter and exists because pod clocks drift, so `ts` alone yields a plausible but wrong
interleaving. Sort key is `(ts, pod_key, seq)`: exact within a pod, approximate across pods.
The fields travel as ADR-0018 AR-D19 says, so an operation calls `log.info()` with no
plumbing.

**Two sinks per pod.** stdout is ground truth: the cluster collector receives it even if the
pod dies. A local JSONL, uploaded via `ArchiveClient` in the pod's `finally`, is the
mergeable artifact; an OOM-killed pod loses it. Layout
`logs/{run_id}/{stage_id}/{pod_role}-{partition_index:04d}.jsonl`, merged to `merged.jsonl`
beside it. **Merge lives in `orchestrator/`** (ADR-0018 AR-D18), runs once a stage reaches a terminal state
including failure, and is a streaming k-way merge (`heapq.merge`) since each per-pod file is
already sorted.

**arcpy tool messages bypass Python logging.** `adapters/arcpy/session.py` reads each tool's
messages from its result object after a successful call and logs them tagged with the tool
name, and drains the process-wide `arcpy.GetMessages()` buffer into the `EngineError` when a
tool fails — one wrapper rather than 483 call sites, a direct payoff of the port design.

**Volume rule:** per-feature at DEBUG, per-operation at INFO. `timing_decorator` emits
structured duration records, so the merged log doubles as a partition profile.

---

## 7. The tree

Packages, responsibilities and import direction. The accepted tree, with the options weighed
and the departures from the earlier draft, is `temp/findings/project_tree.md` (accepted
2026-09-21); slice 0 created it as docstring-only packages on 2026-09-22, each `__init__.py`
saying what belongs there and its membership test. **`.importlinter` is authoritative for the
import rules; this tree is illustrative.** The template under `template_code/` no longer mirrors
it: the template is the source for lifts, module by module, and its worked examples are now
`tests/fixtures/example_pipelines/`.

```
src/ag/
├── core/                    pure: stdlib only. types, injection, handles, operations,
│                            data_objects, pipeline, locations, graph, selection, policy,
│                            planning, findings, validation, errors, warnings
├── ports/                   Protocols and the values that cross them. flat, one module per
│                            port: geometry_ops, table_ops, cartographic_ops, graph_ops,
│                            archive, cluster; plus geometry, predicates, row_shape, columns,
│                            capabilities, workspace_format, errors, toolbox
├── adapters/                the only place a vendor library is imported
│   ├── errors.py                AdapterDefectError and its members
│   ├── _shared/                 engine-free code more than one adapter needs
│   ├── arcpy/                   session.py, _base.py, support/, and one package per port,
│   │                            one module per method group
│   ├── fakes/                   recording.py (the recording spy); memory/ in the same shape as arcpy/
│   ├── networkx/  storage/  cluster/
├── lineage/                 identity above the ports; imported by runtime/ only
├── staging/                 pod-local paths and transfer; imported by runtime/ only
├── observability/           horizontal leaf: records, context, timing
├── runtime/                 composition root for a pod: env, compose, stage_ref, stage_entry,
│                            local, fan_out, partition, fan_in, ingest, errors
├── orchestrator/            composition root for a run: dispatch (rest not in this pass)
└── generalization/          ALL cartographic domain code
    ├── errors.py  sources.py  products.py  classification_rules.py  registry.py
    ├── tuning/scale/            cartographic constants per scale
    ├── helpers/                 subject axis: lines, polygons, points, topology, ...
    ├── operations/              scale-free; shared/ and one package per object, with tuning/
    └── pipelines/               <object>/<scale>/: objects.py, one module per stage, __init__

stubs/arcpy_constrained/     the local ArcPy stub: non-tool names only; applied to the adapter
                             and tests/support/arcpy/ by execution environments (slice 1b)
tools/                       dev-only scripts, never shipped: scan_sources, run_example, ...
tests/                       unit/ static/ conformance/ goldens/ invariance/ smoke/ support/
                             (support/arcpy/: the engine-touching builders, constrained)
                             fixtures/example_pipelines/
tests_legacy/                the tests of the legacy packages
```

### 7.1 `src/ag/`

**Decided.**

`ag` is the distribution and import name (placeholder, see **Q-F**); `src/` is the layout.

The repository root is therefore not importable, so a module resolves only if it was actually
packaged. Tests import `ag` from the installed distribution, which is what ships in the image.

Landed 2026-09-22 (slice 0): `pyproject.toml` declares the distribution with the `src` layout,
and `pip install -e ".[dev]"` installs it editable with the pinned tools. The companion uses `ag`
as its top-level package too, so a lifted module keeps its import path; it needs a `conftest.py`
to put itself on `sys.path`, and the shipped distribution does not, which is the whole
difference. No wholesale `git mv` happens: modules are lifted one at a time in the slice that
needs them.

### 7.2 Ports directory conventions

**Decided.**

Flat; six files are browsable and a `processing/` vs `infrastructure/` split buys nothing.
Revisit past ~10.

`ports/__init__.py` carries a one-line index — "changing attributes? `table_ops`. Moving
geometry? `geometry_ops`. Named generalization operator? `cartographic_ops`."

**Adding a port** requires a distinct external capability *and* a foreseeable second
implementation. Otherwise it is a helper or an adapter detail. A distinct capability sharing
an existing conversation is a method, not a file.

### 7.3 Stage wiring

**Decided.**

Stages are declared per `(scale, object)`; `Stage` carries a `scale` field per
[02-runtime §2.3](02-runtime.md#23-stages). No `compose(object_def, scale_config)` layer.
Layout: directory per `(object, scale)`, one module per stage — a stage is the unit of
scheduling, of the grouping judgement, and of `--invalidate-from`.

Accepted consequence: N100 and N250 road each declare their own stage wiring, differing in
parameter values and which stages are present. Revisit against evidence rather than
pre-building an indirection.

### 7.4 Object-major

**Decided.**

`operations/` has no scale dimension, so a scale-major tree is not expressible there without
reintroducing the scale binding being removed. And the ladder is an object-major chain:
`road/n50 → road/n100 → road/n250` becomes a directory listing, while cross-object edges
(building_n100 reading road_n100) correctly cross a directory boundary.

### 7.5 Symbology

**Decided.**

Two different things carry the word (ADR-0021 ST-D19, ST-D20).

**Numeric symbol dimensions** are a project-wide Python resource: `LineToBufferSymbologyKwargs`
already carries `sql_selection_query: dict` plus buffer factors, and `BufferDisplacementKwargs`
carries `building_symbol_dimension: Dict[int, Tuple[int, int]]`.

**`.lyrx` files** are what arcpy's own tools demand as an input format
(`ApplySymbologyFromLayer`, `resolve_road_conflicts.py`'s `input_lyrx`). A `.lyrx` is a
symbology blueprint with no data. The arcpy adapter consumes the handle's path; a `.lyrx` a
tool writes (`lyrx_output`) is adapter-internal scratch unless a stage declares it. A
`StyleOps` port is deferred until there is map rendering to produce; its adapters would be
lyrx / SLD / QML.

### 7.6 Contract tests

**Decided.**

One suite per port, run against every adapter. Written now against the arcpy adapter, it is
the specification the future adapter must satisfy.

---

## 8. Failure and disruption

Orchestrator-level failure and the `--invalidate-from` rerun path are
[02-runtime §6.4](02-runtime.md#64-failure-and-resume). This section owns pod-level
disruption, the Job spec that survives it, and resume granularity. The log trail a failed run
leaves is [§6](#6-observability).

### 8.1 Causes, by likelihood at K partitions

**Decided.**

OOMKill and ephemeral-storage eviction come first: both are new at K and both are caused by
uneven partitions ([02-runtime §7.3](02-runtime.md#73-sizing-objective-inverts)). Then node
maintenance, autoscaler scale-down, node NotReady. Never Spot or preemptible instances for
multi-hour partitions.

### 8.2 The Job spec

**Decided.**

- **`podFailurePolicy`** (GA in Kubernetes 1.31): `Ignore` on the `DisruptionTarget`
  condition, so a maintenance drain does not consume `backoffLimit`; `FailJob` on exit codes
  that will recur. Requires `restartPolicy: Never`.
- **`terminationGracePeriodSeconds`** long enough to upload the scratch dump on SIGTERM. The
  highest-value resilience change available, and it is a number in a manifest.
- **`cluster-autoscaler.kubernetes.io/safe-to-evict: "false"`** on partition pods.
- **Explicit memory and ephemeral-storage limits**, per
  [02-runtime §11](02-runtime.md#11-open-items)'s node-disk `emptyDir` item.

### 8.3 Resume granularity is the stage

**Decided.**

Resume granularity: ADR-0021 Direction 4, ST-3, ST-D23, ST-D24, ST-R6. **Q-G** is the
measurement.

---

## 9. Open questions

**Q-A — closed.** See ADR-0018 AR-D20.

**Q-B — `CartographicOps`: one port or several?** Displacement and network selection share
no vocabulary. If the reimplementations are independent projects, splitting per operator
lets them land separately. Defer until at least one is reimplemented; settle by measurement,
not by interface segregation (ADR-0018 AR-D2).

**Q-C — Does `GraphOps` know about datasets?** Whether graph construction is a `GraphOps`
method taking a `ScratchHandle`, or a helper that calls `read_rows` and hands edges to a
pure `GraphOps`. The second is cleaner; confirm against the strahler code first.

*Evidence so far, and it is not enough to close this.* `template_code/` takes the pure form
and one caller was writable against it — `_build_topology` in `operations/road`, reaching two
of six methods. One caller is evidence that one caller was writable, not evidence about a
port's shape, and the strahler code this question actually turns on has not been read. Left
open deliberately: if it wants graph and geometry together, the dataset-aware form costs a
rewrite of that one helper and **no operation signature changes**, which is what makes
deferring cheap rather than evasive (ADR-0018 AR-D7).

**Q-D — closed.** See ADR-0021 ST-D19 and ST-D20.

**Q-E — closed.** See ADR-0020 OP-3.

**Q-F — The distribution name.** `ag` is a placeholder.

**Q-G — Is a stage split cheaper than a re-run?** For an operator whose runtime approaches
its payload's re-run cost, measure whether promoting it to its own stage costs less than
re-running the payload on failure. Measure once one operator is reimplemented
(ADR-0021 ST-D24).

---

## 10. Decisions

The decisions: `docs/decisions/README.md`, the index.
