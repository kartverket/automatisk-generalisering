"""Classification over the example registry: the ranking, the rules, monotone precedence
and the taint through stage wiring.

What: `RAW` ranks below every scale; a rule matches on the fields it names; a declared
source may be more restrictive than its rules and never less; nothing matching fails
closed; a restricted context input taints a stage's output; a published identity carries
its producer's answer with any reclassification applied, and one nobody publishes falls
back to the rules.
"""

from __future__ import annotations

import pytest

from ag.core.data_objects import Derived, ExternalSource, ProductIdentity
from ag.core.pipeline import (
    Pipeline,
    Publish,
    Stage,
    StageInput,
    StageOutput,
    flatten,
)
from ag.core.policy import (
    ClassificationRule,
    classification_of,
    external_classification,
    publication_classification,
)
from ag.core.types import Classification, InputRole, ObjectName, Scale
from tests.unit.core import example_stages as ex

CLOUD_OK = Classification.CLOUD_OK
PREM_ONLY = Classification.PREM_ONLY


def test_raw_ranks_below_every_scale_in_the_ranking() -> None:
    assert ex.RANKING.rank(Scale.RAW) == -1
    assert ex.RANKING.rank(Scale.N10) == 0
    assert ex.RANKING.rank(Scale.N250) == 4


def test_a_rule_matches_on_the_fields_it_names() -> None:
    everything = ClassificationRule(scale=None, dataset=None, gives=PREM_ONLY)
    roads = ClassificationRule(scale=None, dataset="Road", gives=PREM_ONLY)
    n100 = ClassificationRule(scale=Scale.N100, dataset=None, gives=PREM_ONLY)
    assert everything.matches(ex.ROADS_RAW)
    assert roads.matches(ex.ROADS_RAW) and roads.matches(ex.N100_ROAD)
    assert not roads.matches(ex.BUILDINGS_RAW)
    assert n100.matches(ex.N100_ROAD) and not n100.matches(ex.ROADS_RAW)


def test_a_declaration_may_be_more_restrictive_than_its_rules() -> None:
    permissive = (ClassificationRule(scale=None, dataset=None, gives=CLOUD_OK),)
    assert external_classification(ex.BUILDINGS_RAW, permissive) is PREM_ONLY
    assert external_classification(ex.ROADS_RAW, permissive) is CLOUD_OK


def test_a_declaration_less_restrictive_than_its_rules_raises() -> None:
    strict = (ClassificationRule(scale=None, dataset="Road", gives=PREM_ONLY),)
    with pytest.raises(ValueError, match="never on an ExternalSource"):
        external_classification(ex.ROADS_RAW, strict)


def test_nothing_matching_fails_closed() -> None:
    """With no rule for it, a source declared open is refused: the policy must say so."""
    with pytest.raises(ValueError, match="rules require prem_only"):
        external_classification(ex.ROADS_RAW, ())
    assert external_classification(ex.BUILDINGS_RAW, ()) is PREM_ONLY


def test_a_restricted_root_taints_what_the_stage_produces() -> None:
    made = ex.registry()
    assert classification_of(ex.ROADS_RAW, made, ex.RULES) is CLOUD_OK
    assert classification_of(ex.THINNED, made, ex.RULES) is CLOUD_OK
    assert classification_of(ex.DISPLACED, made, ex.RULES) is PREM_ONLY


def test_a_restricted_context_input_taints_too() -> None:
    """Classification walks the wiring, not `origin`: the displaced roads' origin is the
    open roads, but the restricted buildings reached the stage as context."""
    restricted_context = ExternalSource(
        dataset="Building",
        scale=Scale.RAW,
        location="/archive/buildings",
        classification=PREM_ONLY,
    )
    moved = Derived("moved_roads", origin=(ex.ROADS_RAW,))
    stage = Stage(
        name="move_roads",
        scale=Scale.N100,
        object_name=ObjectName.ROAD,
        handles=ex.Displacement,
        inputs=(
            StageInput(
                obj=ex.ROADS_RAW,
                handle=ex.Displacement.roads,
                role=InputRole.PROCESSING,
            ),
            StageInput(
                obj=restricted_context,
                handle=ex.Displacement.buildings,
                role=InputRole.CONTEXT,
            ),
        ),
        outputs=(StageOutput(obj=moved, handle=ex.Displacement.displaced),),
        operations=(
            ex.displace(
                buildings=ex.Displacement.buildings,
                roads=ex.Displacement.roads,
                output=ex.Displacement.displaced,
            ),
        ),
        context_radius_m=100.0,
    )
    pipeline = Pipeline(scale=Scale.N100, object_name=ObjectName.ROAD, stages=(stage,))
    made = flatten((pipeline,))
    assert classification_of(moved, made, ex.RULES) is PREM_ONLY


def test_a_published_identity_carries_its_producers_answer() -> None:
    made = ex.registry()
    assert classification_of(ex.N100_ROAD, made, ex.RULES) is CLOUD_OK


def test_a_reclassification_applies_to_the_identity_and_the_publication() -> None:
    n100_building = ProductIdentity(
        scale=Scale.N100, dataset="Building", location="/products/n100/building"
    )
    publishing = Pipeline(
        scale=Scale.N100,
        object_name=ObjectName.BUILDING,
        stages=(ex.DISPLACE_BUILDINGS,),
        publishes=(
            Publish(obj=ex.DISPLACED, identity=n100_building, reclassify_to=CLOUD_OK),
        ),
    )
    made = flatten((ex.ROAD_N100, publishing))
    assert classification_of(ex.DISPLACED, made, ex.RULES) is PREM_ONLY
    assert publication_classification(ex.DISPLACED, made, ex.RULES) is CLOUD_OK
    assert classification_of(n100_building, made, ex.RULES) is CLOUD_OK
    assert publication_classification(ex.SMOOTHED, made, ex.RULES) is CLOUD_OK


def test_an_identity_nobody_publishes_falls_back_to_the_rules() -> None:
    made = flatten((ex.BUILDING_N100,))
    assert classification_of(ex.N100_ROAD, made, ex.RULES) is PREM_ONLY
    open_roads = (ClassificationRule(scale=None, dataset="Road", gives=CLOUD_OK),)
    assert classification_of(ex.N100_ROAD, made, open_roads) is CLOUD_OK


def test_a_derived_object_with_no_producer_fails_closed() -> None:
    orphan = Derived("orphan", origin=(ex.ROADS_RAW,))
    assert classification_of(orphan, ex.registry(), ex.RULES) is PREM_ONLY
