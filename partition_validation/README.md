# Partition Validation

Analyzes how features (points, lines, polygons) interact with partition boundaries. Detects data quality issues at partition edges through geometric analysis.

**What it does:**
- **Points**: *Not implemented yet*
- **Lines**: Counts dead ends, finds road ID for these
- **Polygons**: *Not implemented yet*

---

## Quick Start

```python
from partition_validation.partition_analyzer import analyze_partition_edges

analyze_partition_edges(
    partition_iterator=partition_iter,
    input_fc="roads_before",
    output_fc="roads_after",
    partition_areas="partition_areas",
    partition_areas_dissolved="partition_dissolved",
    partition_areas_inner="partition_inner",
    partition_lines="partition_lines",
    partition_buffer="partition_buffer",
    buffer_distance=500,
    id_field="GLOBAL_ID"
)
# Results → partition_analysis_<function>_<timestamp>.json
```

---

## Architecture

```mermaid
flowchart TD
    subgraph Control["🎯 Control Layer"]
        analyzer["<b>partition_analyzer.py</b><br/>analyze_partition_edges<br/>analyze_partition_differences<br/>write_partition_analysis_to_file"]
    end

    subgraph Factory["🏭 Factory Layer"]
        factory["<b>feature_checker_factory.py</b><br/>FeatureCheckerFactory<br/>create()<br/>_detect_feature_type()"]
    end

    subgraph Strategy["📋 Strategy Layer"]
        base["<b>feature_checker_base.py</b><br/>FeatureChecker<br/>analyze()<br/>_get_area_geometry()"]
        
        point["<b>point_feature_checker.py</b><br/>PointFeatureChecker<br/>_count_points_in_area()"]
        line["<b>line_feature_checker.py</b><br/>LineFeatureChecker<br/>_get_relevant_end_points()"]
        polygon["<b>polygon_feature_checker.py</b><br/>PolygonFeatureChecker"]
    end

    Control -->|uses| Factory
    Factory -->|creates| Strategy
    base -.->|extended by| point
    base -.->|extended by| line
    base -.->|extended by| polygon
```

**Three layers:**
- **Control:** Orchestrate workflow (prepare data, analysis, write to file)
- **Factory:** Auto-detects geometry and creates appropriate checker
- **Strategy:** Implements type-specific analysis (pluggable)

---

## Return Values

Each checker returns type-specific metrics

| Feature Type | Returns |
| ----- | ----- |
| **Point** | *Not implemented yet* |
| **Line** | `{"total_dangle_count": int, "line_dangle_count": dict[str, int], "line_dangle_ids": list[int]}` |
| **Polygon** | *Not implemented yet* |

**Line example:**
```python
{
    "total_dangle_count": 5,
    "line_dangle_count": {101: 1, 102: 2, 103: 2},
    "line_dangle_ids": [101, 102, 103]
}
```

- 1: The line element has one dead end within the area of interest
- 2: Both ends are dead ends

A dead end is a point with coordinates not shared by any other points.

## Module Files

| File | Purpose |
|------|---------|
| `partition_analyzer.py` | Main orchestration & workflow |
| `feature_checker_factory.py` | Factory for creating type-specific checkers |
| `feature_checker_base.py` | Abstract base class |
| `point_feature_checker.py` | Point analysis (to be edited) |
| `line_feature_checker.py` | Line analysis (dangle detection) |
| `polygon_feature_checker.py` | Polygon analysis (to be edited) |

**Factory** — Auto-detects geometry type and instantiates the correct checker  
**Strategy** — Each feature type implements the same `analyze()` interface differently  
**Abstract Base Class** — Enforces consistent interface across all checkers

---

## Pipeline Flow

```mermaid
flowchart LR
    A["Partition Iterator"] -->|partition areas| B["Partition Processor"]
    B -->|convert to lines| C["Polygon → Lines"]
    C -->|create buffer| D["Buffered Zone"]
    
    E["Input Feature Class"] -->|select & analyze| F["Factory Creates<br/>Checker"]
    H["Output Feature Class"] -->|select & analyze| F
    D -->|provides area| F
    
    F -->|detect type| G["Strategy Checker<br/>Point/Line/Polygon"]
    G -->|geometric analysis| I["Metrics Dict"]
    
    I -->|input vs output| J["Compute Difference"]
    J -->|add metadata| K["JSON Report"]
```

---

## Execution Sequence

```mermaid
sequenceDiagram
    actor User as User Code
    participant Analyzer as partition_analyzer<br/>analyze_partition_edges
    participant Factory as FeatureCheckerFactory
    participant Checker as Strategy Checker<br/>(Point/Line/Polygon)
    participant Estimator as _estimate_difference
    participant FileIO as write_partition_analysis_to_file
    participant ArcPy as ArcPy / File System

    User->>Analyzer: analyze_partition_edges(partition_fc, stats_fc, output_path)
    Analyzer->>ArcPy: fetch_partition_areas()
    ArcPy-->>Analyzer: partition_areas_fc
    Analyzer->>ArcPy: preprocess_partition_lines(partition_areas_fc)
    ArcPy-->>Analyzer: lines, buffer, total_area, inner_area (fcs)
    Analyzer->>Analyzer: analyze_partition_differences(input, output)
    Analyzer->>Factory: create(in/out (fc), feature_type)
    Factory-->>Analyzer: checker instance
    Analyzer->>Checker: analyze(in/out (fc), area, buffer, totalt_area, inner_area)
    Checker-->>Analyzer: metrics dict
    Analyzer->>Estimator: collect metrics → calculate_diff
    Estimator-->>Analyzer: difference dict
    Analyzer->>FileIO: write_partition_analysis_to_file(results)
    FileIO->>ArcPy: JSON.dump(analysis)
    ArcPy-->>User: validation_<id>_<step>.json
```
