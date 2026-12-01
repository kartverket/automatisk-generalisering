# Slice 1c evidence: the declarations

**Status:** FILLED, 2026-11-30. Opened for the change that lifts the six core declaration
modules into `src/ag/core/`: `data_objects.py`, `findings.py`, `pipeline.py`, `graph.py`,
`policy.py` and `validation.py`, each citing its verdict in `template_review.md` §2, with
the `Stage` half of A29 (T2.13), the role guard of ADR-0021 ST-D15 and the radius
docstring of ST-D17. No engine run: `core/` is pure, and every check below is engine-free.

## What landed

- `core/data_objects.py`: lifted as is; docstrings cut to the project convention.
- `core/findings.py`: `Finding` and `Severity`, out of `validation.py` (`project_tree.md`
  §8 departure 2), so run selection never depends on the validation module.
- `core/pipeline.py`: the role guard in `StageInput.__post_init__`; the radius docstring
  on `Stage.context_radius_m`; `CALL_SEPARATOR` and `Stage.call_identities()`, a mapping
  keyed by `OperationCall` in declaration order; the same-short-name refusal naming both
  qualified names; a refusal of one call object listed twice; the undeclared-handle check
  on stage IO kept from the template. `Pipeline.external_inputs` not lifted.
- `core/graph.py`: lifted; `topological_order` as a PEP 695 generic.
- `core/policy.py`: lifted minus `pipeline_environment` and the `Environment` import
  (ADR-0018 AR-R9).
- `core/validation.py`: `validate` typed `ScaleRanking` and `Sequence[ClassificationRule]`;
  `not_statically_checkable` dropped; the three unimplemented checks keep their docstrings
  and `NotImplementedError`.
- `core/types.py`: `CallIdentity`, a transparent alias beside `StageName` and
  `OperationName`. `core/handles.py`: `namespace_of`, the one spelling of a handle
  class's namespace, read by `__set_name__` and by the own-handles check.
- Tests under `tests/unit/core/`: `example_stages.py`, two clean pipelines over portless
  operations; `test_data_objects.py`, `test_pipeline.py`, `test_graph.py`,
  `test_policy.py`, `test_validation.py`. `tests/unit/staging/test_scratch.py` and
  `tests/engine/arcpy/test_scratch.py` build their call identities from `CALL_SEPARATOR`;
  `tests/unit/docs/test_scratch_user_guide.py` ties the guide's literal identity to it, so
  the guide stays literal and a separator change still fails a test.
- `tools/break_once/cases/core.py`: cases P1 to P4.
- `docs/terminology.md`: the `call identity` row.

## Departures from the template, and why

1. **Own-handles check compares module plus qualified name.** The template compared a
   handle's namespace with `handles.__qualname__` alone; `src/ag/core/handles.py` stamps
   `f"{owner.__module__}.{owner.__qualname__}"`, so the template's check would have
   flagged every handle of every stage. `namespace_of` is the one spelling.
2. **Per-call findings name the call identity.** The template named
   `f"{stage.qualified_name}/{call.operation}"`, which is one string for two calls of one
   operation; the identity, `<stage>:<short>`, reports them apart. Per-handle findings keep
   `<stage>/<handle name>`.
3. **`validate` runs the implemented checks only.** The template's `validate` called the
   three `NotImplementedError` checks and so could not return; now it returns no findings
   on the clean example registry, which is the test that catches a check firing on every
   stage. Each of the three joins `validate` when it is written; the signature already
   takes what they read.
4. **`operation_order` returns call identities**, not short names, since A29 identifies a
   call by its identity. **`derive_stage_dependencies` is typed as keyed by `str`**, the
   qualified name, where the template said `StageName`, which is `Stage.name`.
5. **A repeat takes the first unused number**, exactly as `ScratchScope.child` does: a
   function named `thin_2` beside two calls of `thin` gives `thin`, `thin_2`, `thin_3`.
6. **`Stage.handles` is `type[object]`**, since pyright strict rejects a bare `type`.

## How ST-D15's "There is no other guard" is read

ST-D15 sits in ST-2, whose Direction covers a stage input's role, its spatiality and the
context radius. The sentence is read as: nothing rejects a radius of 0 m, and nothing
rejects a spatial CONTEXT input at any radius. The three other import-time refusals in
`core/pipeline.py` guard different facts: an undeclared handle on a `StageInput` or
`StageOutput` (a handle fact, ADR-0020 OP-D8); two functions sharing a short name, and one
`OperationCall` object listed twice (facts about the operation list, A29). None reads the
role, the spatiality or the radius. `test_a_non_spatial_context_input_and_a_zero_radius_are_legal`
pins the two legal cases.

## Observations, not decided here

- `ScaleRanking.rank` and `Scale.rank` both order the scales. `ScaleRanking` is the
  template's verdict ("keep as is") and the ranking `validate` takes; `Scale.rank` landed
  with the core lift. Whether the coarser-input check needs the runtime ranking at all is
  for the hand-off that implements it.
- The call identity's separator is spelled once in `src/ag` and in the two scratch test
  modules; `docs/user_guide/scratch.md` states the shape in prose at one place and shows
  it in rendered fences the guide test checks against the running samples.

## Hook results

Full check: `uv run --locked --extra dev pre-commit run --all-files`, 2026-11-30.

- `ruff format --check`: sandbox-blocked, `E902 Permission denied` on the parent
  repository's `.git`; on scratchpad copies of every changed Python file with the
  project's selection and format settings: `24 files already formatted`; the hook
  itself reported `460 files already formatted` beside the denial.
- `ruff check`: sandbox-blocked, same cause; on the same copies: `All checks passed!`.
- `pyright strict`: `0 errors, 0 warnings, 0 informations`.
- `import contracts (.importlinter)`: Passed.
- `source scans`: Passed.
- `pytest -m "not arcpy"`: `744 passed, 59 deselected`.
- `break-it-once case tables`: `220 cases in 10 set(s); needles match, targets collect`.
- `design record consistency`: `all checks passed`.
- `terminology anchors and headwords`: `all terminology checks passed`.

## Break-it-once run

`python -m tools.break_once core --out <scratch>/report.md`, 2026-11-30: `45 cases, 0
unexpected`; after the last restore, `149 passed`. The four new cases:

- P1, non-spatial PROCESSING input accepted: `test_a_non_spatial_processing_input_is_refused`
  failed as expected (`DID NOT RAISE TypeError`).
- P2, two functions sharing a short name accepted:
  `test_two_functions_sharing_a_short_name_are_refused_naming_both` failed as expected.
- P3, undeclared handle accepted on stage IO:
  `test_an_undeclared_handle_on_stage_io_is_refused` failed as expected.
- P4, one call object listed twice collapsed silently:
  `test_the_same_call_object_listed_twice_is_refused` failed as expected
  (`DID NOT RAISE TypeError`).
