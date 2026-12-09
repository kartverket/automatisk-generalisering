"""Base building configs. Every field stated exactly once.

The same shape as the road tuning package, so one layout serves every object.
"""

from __future__ import annotations

from tests.fixtures.example_pipelines.operations.building import (
    DisplacementFeatureConfig,
    SimplifyPolygonsConfig,
)

SIMPLIFY_POLYGONS_BASE = SimplifyPolygonsConfig(tolerance_m=10.0)

DISPLACEMENT_FEATURE_BASE = DisplacementFeatureConfig(buffer_m=20.0)
