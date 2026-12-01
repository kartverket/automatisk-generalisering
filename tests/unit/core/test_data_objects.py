"""The three data objects are symbols, and `origin_roots` answers for each.

What: two declarations that look alike are two objects and two keys; a derived object
carries no location; the roots of a root are itself and the roots of a derived object are
its declared origin.
"""

from __future__ import annotations

from ag.core.data_objects import (
    Derived,
    ExternalSource,
    ProductIdentity,
    origin_roots,
)
from ag.core.types import Classification, DataType, Scale
from tests.unit.core import example_stages as ex


def test_two_declarations_that_look_alike_are_two_objects() -> None:
    twin_source = ExternalSource(
        dataset=ex.ROADS_RAW.dataset,
        scale=ex.ROADS_RAW.scale,
        location=ex.ROADS_RAW.location,
        classification=ex.ROADS_RAW.classification,
    )
    twin_identity = ProductIdentity(
        scale=ex.N100_ROAD.scale,
        dataset=ex.N100_ROAD.dataset,
        location=ex.N100_ROAD.location,
    )
    twin_derived = Derived(ex.THINNED.name, origin=ex.THINNED.origin)
    assert twin_source != ex.ROADS_RAW
    assert twin_identity != ex.N100_ROAD
    assert twin_derived != ex.THINNED
    assert len({twin_source, ex.ROADS_RAW}) == 2
    assert len({twin_identity, ex.N100_ROAD}) == 2
    assert len({twin_derived, ex.THINNED}) == 2


def test_the_data_type_defaults_to_a_feature_class_and_a_table_is_not_spatial() -> None:
    assert ex.ROADS_RAW.data_type is DataType.FEATURE_CLASS
    assert ex.N100_ROAD.data_type is DataType.FEATURE_CLASS
    assert ex.THINNED.data_type is DataType.FEATURE_CLASS
    assert ex.ROAD_NAMES.data_type is DataType.TABLE
    assert not ex.ROAD_NAMES.data_type.spatial


def test_a_derived_object_has_no_location() -> None:
    assert not hasattr(ex.THINNED, "location")


def test_origin_roots_of_a_root_is_itself() -> None:
    assert origin_roots(ex.ROADS_RAW) == (ex.ROADS_RAW,)
    assert origin_roots(ex.N100_ROAD) == (ex.N100_ROAD,)


def test_origin_roots_of_a_derived_object_is_its_declared_origin() -> None:
    combined = Derived("addressed", origin=(ex.BUILDINGS_RAW, ex.ROADS_RAW))
    assert origin_roots(ex.THINNED) == (ex.ROADS_RAW,)
    assert origin_roots(combined) == (ex.BUILDINGS_RAW, ex.ROADS_RAW)


def test_reprs_name_the_object_without_its_location() -> None:
    assert repr(ex.ROADS_RAW) == f"ExternalSource({Scale.RAW}/Road)"
    assert repr(ex.N100_ROAD) == f"ProductIdentity({Scale.N100}/Road)"
    assert repr(ex.THINNED) == "Derived('thinned_roads')"
    assert ex.BUILDINGS_RAW.classification is Classification.PREM_ONLY
