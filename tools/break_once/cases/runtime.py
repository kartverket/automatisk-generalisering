"""Cases for the runtime: the stage reference resolver, the settings parsers, the stage
entry's sweep, input check, suppliers and the order of its preparation, the scratch root's
lifetime, the composition's import contract, the filesystem archive client and the local
runner's flag.
"""

from __future__ import annotations

from ..engine import Case, tests_in

STAGE_REF = "src/ag/runtime/stage_ref.py"
ENV = "src/ag/runtime/env.py"
STAGE_ENTRY = "src/ag/runtime/stage_entry.py"
COMPOSE = "src/ag/runtime/compose.py"
LOCAL = "src/ag/runtime/local.py"
STORAGE = "src/ag/runtime/storage.py"
POD_ENTRY = "src/ag/runtime/pod_entry.py"
FILESYSTEM = "src/ag/adapters/storage/filesystem.py"
T_STAGE_REF = "tests/unit/runtime/test_stage_ref.py"
T_ENV = "tests/unit/runtime/test_env.py"
T_STAGE_ENTRY = "tests/unit/runtime/test_stage_entry.py"
T_LOCAL = "tests/unit/runtime/test_local.py"
T_POD = "tests/unit/runtime/test_pod.py"
T_FILESYSTEM = "tests/unit/adapters/storage/test_filesystem.py"
T_CONTRACTS = "tests/static/test_import_contracts.py"

CASES: tuple[Case, ...] = (
    Case(
        "R1",
        "the allowed prefix without its trailing dot",
        STAGE_REF,
        (
            (
                'ALLOWED_PREFIX = f"{ag.generalization.__name__}."\n',
                'ALLOWED_PREFIX = f"{ag.generalization.__name__}"\n',
            ),
        ),
        tests_in(
            T_STAGE_REF,
            "test_a_refused_reference_imports_nothing[package-itself]",
            "test_a_refused_reference_imports_nothing[sibling-prefix]",
            "test_the_prefix_check_carries_the_trailing_dot",
        ),
    ),
    Case(
        "R2",
        "the fake-adapter refusal removed",
        STAGE_REF,
        (("    if name.startswith(FAKES_PREFIX):\n", "    if False:\n"),),
        tests_in(T_STAGE_REF, "test_a_refused_reference_imports_nothing[fakes]"),
    ),
    Case(
        "R3",
        "the runtime refusal removed",
        STAGE_REF,
        (("    if name.startswith(RUNTIME_PREFIX):\n", "    if False:\n"),),
        tests_in(T_STAGE_REF, "test_a_refused_reference_imports_nothing[runtime]"),
    ),
    Case(
        "R4",
        "the imported module's name not checked again",
        STAGE_REF,
        (("    _check_module_name(module.__name__, reference=reference)\n", ""),),
        tests_in(T_STAGE_REF, "test_the_imported_module_name_is_checked_again"),
    ),
    Case(
        "R5",
        "an attribute that is not a Stage accepted",
        STAGE_REF,
        (("    if not isinstance(found, Stage):\n", "    if False:\n"),),
        tests_in(T_STAGE_REF, "test_an_attribute_that_is_not_a_stage_is_refused"),
    ),
    Case(
        "R6",
        "a reference without the separator accepted",
        STAGE_REF,
        (
            (
                "    if not separator or not module_name or not attribute:\n",
                "    if False:\n",
            ),
        ),
        tests_in(
            T_STAGE_REF,
            "test_a_refused_reference_imports_nothing[no-separator]",
            "test_a_refused_reference_imports_nothing[no-attribute]",
        ),
    ),
    Case(
        "R7",
        "a flag in any other spelling read as false",
        ENV,
        (("    if lowered == FALSE:\n        return False\n", "    return False\n"),),
        tests_in(T_ENV, "test_a_flag_in_any_other_spelling_is_refused"),
    ),
    Case(
        "R8",
        "a log level logging does not know accepted",
        ENV,
        (("    if level is None:\n", "    if False:\n"),),
        tests_in(T_ENV, "test_a_log_level_logging_does_not_know_is_refused"),
    ),
    Case(
        "R9",
        "the sweep's existence check removed",
        STAGE_ENTRY,
        (
            (
                "        if not table.exists(input=actual):\n"
                "            raise OutputMissing(",
                "        if False:\n            raise OutputMissing(",
            ),
        ),
        tests_in(
            T_STAGE_ENTRY, "test_an_operation_that_skips_an_output_fails_the_sweep"
        ),
    ),
    Case(
        "R10",
        "the sweep's kind check removed",
        STAGE_ENTRY,
        (("        if found is not declared.data_type:\n", "        if False:\n"),),
        tests_in(T_STAGE_ENTRY, "test_an_output_of_another_kind_fails_the_sweep"),
    ),
    Case(
        "R11",
        "the input check removed",
        STAGE_ENTRY,
        (
            (
                "    check_inputs(stage, materialized=materialized, table=toolbox.table)\n",
                "",
            ),
        ),
        tests_in(
            T_STAGE_ENTRY,
            "test_a_missing_stage_input_is_refused_before_the_first_operation",
        ),
    ),
    Case(
        "R12",
        "an unsupplied injected kind raised as a builtin",
        STAGE_ENTRY,
        (
            (
                '        raise InjectionError(\n            f"{identity} declares',
                '        raise TypeError(\n            f"{identity} declares',
            ),
        ),
        tests_in(
            T_STAGE_ENTRY,
            "test_an_injected_kind_without_a_supplier_is_an_injection_error",
        ),
    ),
    Case(
        "R13",
        "a supplier dropped from the mapping",
        STAGE_ENTRY,
        (
            (
                "    {ScratchScope: _scope, Toolbox: _toolbox}\n",
                "    {ScratchScope: _scope}\n",
            ),
        ),
        tests_in(T_STAGE_ENTRY, "test_every_injected_subclass_in_ag_has_a_supplier"),
    ),
    Case(
        "R14",
        "an existing scratch root reused",
        STAGE_ENTRY,
        (
            (
                "    try:\n        os.makedirs(root)\n",
                "    try:\n        os.makedirs(root, exist_ok=True)\n",
            ),
        ),
        tests_in(T_STAGE_ENTRY, "test_run_stage_refuses_a_root_that_exists"),
    ),
    Case(
        "R15",
        "the scratch root kept without the flag",
        STAGE_ENTRY,
        (
            (
                "        if not settings.keep_scratch:\n            shutil.rmtree(root)\n",
                "        if False:\n            shutil.rmtree(root)\n",
            ),
        ),
        tests_in(
            T_STAGE_ENTRY,
            "test_run_stage_dumps_the_root_with_its_manifest_and_deletes_it",
        ),
    ),
    Case(
        "R16",
        "the call identity not filled into a passing error",
        STAGE_ENTRY,
        (
            (
                "            fill_context(error, operation=identity)\n",
                "            pass\n",
            ),
        ),
        tests_in(
            T_STAGE_ENTRY,
            "test_an_ag_error_from_an_operation_carries_the_call_identity",
        ),
    ),
    Case(
        "R17",
        "the composition imports the fake",
        COMPOSE,
        (("", "\nfrom ag.adapters.fakes.memory.store import MemoryStore  # probe\n"),),
        tests_in(
            T_CONTRACTS, "test_contract_is_kept[row-18-fakes-for-the-local-runner-only]"
        ),
    ),
    Case(
        "R18",
        "a location with a URL scheme served as a path",
        FILESYSTEM,
        (("    if SCHEME.match(location) is not None:\n", "    if False:\n"),),
        tests_in(
            T_FILESYSTEM,
            "test_a_location_with_a_url_scheme_is_refused_before_anything_is_made",
        ),
    ),
    Case(
        "R19",
        "an existing destination merged into",
        FILESYSTEM,
        (
            (
                "        _remove(target)\n        parent = os.path.dirname(target)\n",
                "        parent = os.path.dirname(target)\n",
            ),
        ),
        tests_in(T_FILESYSTEM, "test_an_existing_destination_is_replaced_not_merged"),
    ),
    Case(
        "R20",
        "the keep-scratch flag not passed on",
        LOCAL,
        (
            (
                "        KEEP_SCRATCH: TRUE if options.keep_scratch else FALSE,\n",
                "        KEEP_SCRATCH: FALSE,\n",
            ),
        ),
        tests_in(T_LOCAL, "test_keep_scratch_keeps_the_root"),
    ),
    Case(
        "R22",
        "the workspaces created before the handle names are checked",
        STAGE_ENTRY,
        (
            (
                "    materialize(stage, manager)\n    manager.create_workspaces()\n",
                "    manager.create_workspaces()\n    materialize(stage, manager)\n",
            ),
        ),
        tests_in(
            T_STAGE_ENTRY,
            "test_prepare_refuses_colliding_names_before_creating_a_workspace",
        ),
    ),
    Case(
        "R23",
        "a partial store configuration accepted",
        ENV,
        (
            (
                "    if missing:\n        raise SettingsError(\n",
                "    if False:\n        raise SettingsError(\n",
            ),
        ),
        tests_in(
            T_ENV,
            "test_a_partial_store_is_refused_naming_the_missing_variables[ENDPOINT]",
            "test_a_partial_store_is_refused_naming_the_missing_variables[ENDPOINT+SECURE]",
        ),
    ),
    Case(
        "R24",
        "the secret key shown in the repr",
        ENV,
        (
            (
                "    secret_key: str = field(repr=False)\n",
                "    secret_key: str\n",
            ),
        ),
        tests_in(T_ENV, "test_the_keys_are_absent_from_the_repr"),
    ),
    Case(
        "R25",
        "an S3 root accepted without object-store settings",
        STORAGE,
        (
            (
                "            if root.startswith(S3_SCHEME):\n",
                "            if False:\n",
            ),
        ),
        tests_in(
            "tests/unit/runtime/test_storage.py",
            "test_s3_roots_require_object_store_settings",
        ),
    ),
    Case(
        "R26",
        "the object-store module imported after opening the ArcPy session",
        POD_ENTRY,
        (
            ("from ag.runtime.storage import archive_client\n", ""),
            (
                "    toolbox = build_toolbox(ports=arcpy_ports())\n",
                "    toolbox = build_toolbox(ports=arcpy_ports())\n"
                "    from ag.runtime.storage import archive_client\n",
            ),
        ),
        tests_in(T_POD, "test_storage_dependencies_load_before_opening_the_session"),
    ),
    Case(
        "R21",
        "the module name checked only after the import",
        STAGE_REF,
        (
            (
                "    _check_module_name(module_name, reference=reference)\n"
                "    module = import_module(module_name)\n",
                "    module = import_module(module_name)\n"
                "    _check_module_name(module_name, reference=reference)\n",
            ),
        ),
        tests_in(
            T_STAGE_REF,
            "test_a_refused_reference_imports_nothing[outside]",
            "test_a_refused_reference_imports_nothing[package-itself]",
            "test_a_refused_reference_imports_nothing[sibling-prefix]",
            "test_a_refused_reference_imports_nothing[fakes]",
            "test_a_refused_reference_imports_nothing[runtime]",
        ),
    ),
)

SUITE: tuple[str, ...] = (
    "tests/unit/runtime",
    "tests/unit/adapters/storage",
    "tests/static",
)
