# Template code

**Status:** TEMPLATE — not shipped, not imported by anything in this repository.

**Owns:** nothing. Every design decision here belongs to a document or an ADR; this is
those decisions expressed as type-checked Python so they can be run, and so the source
tree in [03-architecture §7](../03-architecture.md#7-the-tree) is checkable with `ls`
rather than being prose that drifts.

**Does not own:** any decision. Where this code and a document disagree, **the document
is right and this is the bug** — with one exception, recorded below.

**Kept as:** a reference. `src/ag/` exists and the lifts are recorded module by module in
the design record; this directory stays as what each lift was judged against, and is
corrected only where an error here governs a lift.

---

## Read this first

This is **not the system**. `ag/staging/scratch.py` is the sketch the `ScratchFileManager`
in `src/ag/staging/scratch.py` was lifted from, kept as a reference. Every module says so
in its first line. Nothing here is packaged, nothing is on `PYTHONPATH`, and no production
module imports it.

It exists for two reasons:

1. **It ran.** `tools/run_example.py` flattened two worked pipelines and printed the
   dependency graph, the topological order, per-stage internal-vs-exported handles,
   lineage against legality, the publication table, and placement — none of which is
   declared anywhere. The worked pipelines are now `tests/fixtures/example_pipelines/`,
   the run is the repository's `tools/run_example.py`, and the recording toolbox is
   `src/ag/adapters/fakes/recording.py`; the copies left here are reference only.
2. **It stops the documents drifting.** They already did once: an audit found the
   validation list wrong in five places, three code examples that would not run, a
   legality error, and an ADR numbering conflict. Co-locating the code with the docs
   makes the next drift a single reviewable diff instead of two directories nobody puts
   side by side.

## Running it

```
cd docs/refactor/template_code
python3 tools/dump_tuning.py n100 road  # resolved configs for one (scale, object)
pytest tests/                           # declaration tests; the arcpy one skips
```

Nothing type-checks or lints this directory: it is outside the repository's pyright
include list and excluded from ruff in `pyproject.toml`, and its own `.importlinter`
resolves the installed `ag`, not the modules here, so no hook runs it.

`conftest.py` puts this directory on `sys.path`; the two `tools/` scripts do the same
inline. The real distribution is installed, so `ag` resolves from the installed package
and none of that exists ([03-architecture §7.1](../03-architecture.md#71-srcag)).

Operations raise `NotImplementedError` with the tool sequence they would run. That is
deliberate: the design claim is about *declarations*, and every declaration is real.

## Layout

Mirrors [03-architecture §7](../03-architecture.md#7-the-tree) exactly, so the tree can
be diffed against the document rather than trusted.

| here | target | holds |
|---|---|---|
| `ag/core/` | `src/ag/core/` | types, data objects, handles, `@operation`, Stage, graph, policy, planning, locations, validation |
| `sources.py`, `products.py`, `classification_rules.py`, `operations/`, `tuning/`, `pipelines/` | `tests/fixtures/example_pipelines/` | moved there whole, as the worked examples the stage tests and `tools/run_example.py` run; nothing of them remains here |
| `ag/staging/` | same | `workspace.py` (format), `scratch.py` (pod paths), `transfer.py` |
| `ag/runtime/` | same | `stage_entry.py` — the pod dispatch loop and output sweep |
| `ag/orchestrator/` | same | `execute.py` |
| `tools/`, `tests/` | repo root | dev scripts; declaration tests. `run_example.py` and `test_road_operations.py` are reference copies of what was lifted to the repository's `tools/run_example.py` and `tests/unit/fixtures/test_road_operations.py` |

**`ports/` is now written** — six `Protocol`s, the `Geometry` value type and the
`Toolbox`, with every method traceable to a call site in the worked examples. `adapters/`
holds reference copies of two lifted modules: the pure half of the arcpy predicate compiler,
now `src/ag/adapters/arcpy/support/predicate_compiler.py`, and the recording Toolbox, now
`src/ag/adapters/fakes/recording.py`. Still directories with only a docstring:
`helpers/` (empty by the promotion rule — no second caller from a different object) and
`observability/`. Each `__init__.py` names what belongs there and links the ADRs that
already settled it.

`runtime/` and `orchestrator/` are likewise partial: `fan_out`, `partition`, `fan_in`,
`jobs`, `metadata`, `log_merge` and `cli` are all designed and unwritten.

## Where this code leads the documents

Nothing, currently. The one standing exception — no `Toolbox`, operations naming arcpy
tools in `NotImplementedError` strings — is closed: `ports/` exists, every operation
calls it, and `@operation` admits `Toolbox` as a fifth parameter kind via ADR-0020 OP-2.

Two things this pass discovered that the documents did not have, both now written
back into them rather than left here:

- **The general decomposition form** — a vendor tool with no OGC counterpart is usually
  two standard operations plus one explicit rule. Found by trying to write `Identity` as
  a port method. Now [03-architecture §2.2](../03-architecture.md#22-port-vocabulary-comes-from-open-standards).
- **Q-C's evidence, and why it is insufficient.** One caller, two of six methods. Now
  [03-architecture §9](../03-architecture.md#9-open-questions); the question stays open.

## What is verified, and by what

| claim | check |
|---|---|
| the derivation rules produce the documented graph | the repository's `tools/run_example.py`, over the fixtures |
| declarations need no data and no arcpy (02-runtime §2.6) | `tests/static/test_fixtures_import_without_engine.py`, over the fixtures |
| a misspelled parameter fails at import, not in a pod | `tests/unit/fixtures/test_road_operations.py` in the repository |
| a string annotation still classifies as injected | `tests/unit/test_operation_classification.py` |
| the De Morgan rewrite ADR-0019 PC-2 depends on | `tests/unit/test_predicates.py` |
| every operation runs to completion against the ports | the repository's `tools/run_example.py`, last section, which also lists the methods no port declares yet |
| tuning resolves by reading, not computing (ADR-0020 OP-4) | `tools/dump_tuning.py` |

## Conventions

- **The worked examples are under `tests/fixtures/example_pipelines/`**, and say `EXAMPLE`
  in their first line. Road is the fuller of the two: a genuine multi-origin join,
  multi-output operations, a non-adjacent stage edge, publication from a non-final
  stage, and per-output reclassification.
- **Everything else is the model itself** and says `TEMPLATE`. That distinction matters:
  copying an example is expected, copying `staging/scratch.py` into production is not.
- The building pipeline deliberately leaves one inconsistency standing —
  `N100_BUILDING_POLYGONS` is a `gs://` location for a product that computes
  `PREM_ONLY` with no `reclassify_to` — so `check_publications` has something real to
  catch. See `tests/fixtures/example_pipelines/pipelines/building/n100_stages.py`.
