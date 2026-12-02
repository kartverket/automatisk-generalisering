"""The data object model: the three things a stage can name, and lineage.

What: `ExternalSource` is data entering the project from outside, declared once with its
location and its classification; `ProductIdentity` is a published identity with a
location, declared once; `Derived` is a new object a stage produces, with no location,
ever. `OriginRoot` names the two that carry a location, `DataObject` anything a
`StageInput` may name, and `origin_roots` the roots an object belongs to.

Why: all three are symbols with identity equality, because each is declared once and
both sides of a publication reference the symbol, so there is nothing to reconcile and
find-references answers who produces and who reads it. A `ProductIdentity` carries no
classification: the legality of what we produce is computed over the stage wiring, and
the one human assertion that generalization removed a restriction lives on a `Publish`.
`origin` names lineage roots only, what dataset an object fundamentally is, and legality
is never computed from it: displaced buildings encode the road positions they were pushed
from, so every root that reaches a stage taints what the stage produces, whatever the
origin says. ADR-0021 ST-1, ST-D1 to ST-D5.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TypeAlias

from ag.core.types import Classification, DatasetName, DataType, Location, Scale


@dataclass(frozen=True, eq=False)
class ExternalSource:
    """Data entering the project from outside it, declared once.

    Why: identity equality, since there is one declaration per dataset. `classification`
    has no default, so a new restricted source fails at import until someone states its
    legality, and the statement is a diff in the one file that shows everything entering
    the project. ADR-0021 ST-D1.
    """

    dataset: DatasetName
    scale: Scale
    location: Location
    classification: Classification
    data_type: DataType = DataType.FEATURE_CLASS

    def __repr__(self) -> str:
        return f"ExternalSource({self.scale}/{self.dataset})"


@dataclass(frozen=True, eq=False)
class ProductIdentity:
    """A published identity, declared once: the symbol a `Publish` promotes a `Derived`
    to and a consuming `StageInput` names.

    Why: the location belongs to the identity and exists whether or not anything reads
    it, so a product nobody consumes still has one, and producer and consumer link by
    symbol rather than by a string match. No `classification` field; see the module
    docstring. ADR-0021 ST-D2, ST-D3.
    """

    scale: Scale
    dataset: DatasetName
    location: Location
    data_type: DataType = DataType.FEATURE_CLASS

    def __repr__(self) -> str:
        return f"ProductIdentity({self.scale}/{self.dataset})"


OriginRoot: TypeAlias = ExternalSource | ProductIdentity
"""What an object can fundamentally be: the two things that carry a location."""


@dataclass(frozen=True, eq=False)
class Derived:
    """A data object produced by a stage.

    What: `origin` names lineage roots only, usually one for the object's whole life, more
    only when data is genuinely combined. There is no `location`: a derived object cannot
    carry one, by construction.

    Why: identity equality, so two separately written declarations are two objects. The
    `name` stays a literal: nothing requires it to match the symbol it is bound to, so it
    is a value, and because the scratch location is built from it, its uniqueness within a
    pipeline is a validation check rather than a naming mechanism. ADR-0021 ST-1.
    """

    name: str
    origin: tuple[OriginRoot, ...]
    data_type: DataType = DataType.FEATURE_CLASS

    def __repr__(self) -> str:
        return f"Derived({self.name!r})"


DataObject: TypeAlias = ExternalSource | ProductIdentity | Derived
"""Anything a `StageInput` may name. A `StageOutput` names a `Derived` only."""


def origin_roots(obj: DataObject) -> tuple[OriginRoot, ...]:
    """The roots an object belongs to; no walk, since `origin` is already roots only."""
    return obj.origin if isinstance(obj, Derived) else (obj,)
