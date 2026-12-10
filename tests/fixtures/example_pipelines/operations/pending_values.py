"""Value types of port methods the examples call before the port declares them.

What: `DissolveOption`, what `dissolve` will take for its output form; `VertexPosition`,
what `extract_vertices` will take for which vertices. Both are spelled here once, for
the operations of both objects, and leave with the method that declares the real type
on the port; the marked call sites that use them are listed by the surface-completeness
run until then.
"""

from __future__ import annotations

from enum import Enum


class DissolveOption(Enum):
    SINGLE_PART = "single_part"


class VertexPosition(Enum):
    BOTH_ENDS = "both_ends"
