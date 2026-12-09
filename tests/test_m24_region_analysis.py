"""M24 Phase 5 tests: functional region analysis.

Covers the region building per functional block, the compactness, the
fragmentation (cluster count), the separation between regions, the
warnings and the component extraction from the PCB model.
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from phase1.vision.region_analysis import (  # noqa: E402
    FRAGMENT_DISTANCE_MM,
    MIN_REGION_COMPONENTS,
    RegionComponent,
    analyze_regions,
    components_from_model,
    region_separation,
)


def _comp(ref, block, x, y):
    return RegionComponent(reference=ref, block=block, x_mm=x, y_mm=y)


# --- region building ------------------------------------------------------

def test_regions_one_per_block():
    components = [
        _comp("U1", "POWER", 10, 10),
        _comp("C1", "POWER", 15, 12),
        _comp("U2", "MCU", 50, 50),
        _comp("R1", "MCU", 55, 52),
    ]
    result = analyze_regions(components)
    assert result.status == "COMPLETED"
    assert len(result.regions) == 2
    ids = {r.block_id for r in result.regions}
    assert ids == {"POWER", "MCU"}


def test_region_bbox():
    components = [
        _comp("U1", "POWER", 10, 20),
        _comp("C1", "POWER", 30, 40),
    ]
    result = analyze_regions(components)
    region = result.regions[0]
    assert region.x_mm == 10
    assert region.y_mm == 20
    assert region.width_mm == 20
    assert region.height_mm == 20


def test_region_components_sorted():
    components = [
        _comp("U1", "POWER", 10, 10),
        _comp("C1", "POWER", 15, 12),
    ]
    result = analyze_regions(components)
    assert result.regions[0].components == ["C1", "U1"]


def test_single_component_block_not_measured():
    components = [
        _comp("U1", "POWER", 10, 10),
        _comp("C1", "POWER", 15, 12),
        _comp("J1", "CONNECTOR", 100, 100),
    ]
    result = analyze_regions(components)
    assert len(result.regions) == 1
    assert any("CONNECTOR" in w for w in result.warnings)


def test_no_components():
    result = analyze_regions([])
    assert result.status == "NOT_VERIFIED"
    assert result.warnings


def test_unassigned_block_needs_review():
    """A component without a block keeps NEEDS_REVIEW."""
    components = [
        _comp("U1", "", 10, 10),
        _comp("C1", "", 15, 12),
    ]
    result = analyze_regions(components)
    assert result.regions[0].block_id == "NEEDS_REVIEW"


# --- compactness ----------------------------------------------------------

def test_compactness_close_components():
    components = [
        _comp("U1", "POWER", 10, 10),
        _comp("C1", "POWER", 12, 10),
    ]
    result = analyze_regions(components)
    # Mean distance 2 mm -> 1 - 2/30 = 0.93
    assert result.regions[0].compactness == pytest.approx(1 - 2 / FRAGMENT_DISTANCE_MM)


def test_compactness_far_components():
    components = [
        _comp("U1", "POWER", 0, 0),
        _comp("C1", "POWER", 100, 0),
    ]
    result = analyze_regions(components)
    assert result.regions[0].compactness == 0.0


def test_compactness_bounded():
    components = [
        _comp("U1", "POWER", 0, 0),
        _comp("C1", "POWER", 5, 0),
        _comp("C2", "POWER", 0, 5),
    ]
    result = analyze_regions(components)
    assert 0.0 <= result.regions[0].compactness <= 1.0


# --- fragmentation --------------------------------------------------------

def test_fragmentation_single_cluster():
    components = [
        _comp("U1", "POWER", 10, 10),
        _comp("C1", "POWER", 15, 12),
        _comp("C2", "POWER", 12, 15),
    ]
    result = analyze_regions(components)
    assert result.regions[0].fragmentation == 0.0
    assert result.regions[0].status == "SUGGESTED"


def test_fragmentation_two_clusters():
    components = [
        _comp("U1", "MCU", 10, 10),
        _comp("C1", "MCU", 15, 12),
        _comp("R1", "MCU", 100, 100),  # far away
    ]
    result = analyze_regions(components)
    assert result.regions[0].fragmentation > 0.0
    assert result.regions[0].status == "NEEDS_REVIEW"


def test_fragmentation_cluster_distance():
    """Components just inside the fragment distance join one cluster."""
    components = [
        _comp("U1", "POWER", 0, 0),
        _comp("C1", "POWER", FRAGMENT_DISTANCE_MM - 1, 0),
    ]
    result = analyze_regions(components)
    assert result.regions[0].fragmentation == 0.0


def test_fragmentation_custom_distance():
    components = [
        _comp("U1", "POWER", 0, 0),
        _comp("C1", "POWER", 10, 0),
    ]
    result = analyze_regions(components, fragment_distance_mm=5.0)
    assert result.regions[0].fragmentation > 0.0


# --- separation -----------------------------------------------------------

def test_separation_between_regions():
    components = [
        _comp("U1", "POWER", 0, 0),
        _comp("C1", "POWER", 10, 0),
        _comp("U2", "MCU", 100, 0),
        _comp("R1", "MCU", 110, 0),
    ]
    result = analyze_regions(components)
    separation = region_separation(result.regions)
    assert "MCU|POWER" in separation
    # Centres: POWER (5, 0), MCU (105, 0) -> 100 mm
    assert separation["MCU|POWER"] == pytest.approx(100.0)


def test_separation_single_region():
    components = [
        _comp("U1", "POWER", 0, 0),
        _comp("C1", "POWER", 10, 0),
    ]
    result = analyze_regions(components)
    assert region_separation(result.regions) == {}


# --- result serialisation -------------------------------------------------

def test_result_to_dict():
    components = [
        _comp("U1", "POWER", 10, 10),
        _comp("C1", "POWER", 15, 12),
    ]
    data = analyze_regions(components).to_dict()
    assert data["schema_version"] == 1
    assert data["region_count"] == 1
    assert data["regions"]


# --- components from model ------------------------------------------------

class _FakeAssignment:
    def __init__(self, reference, primary_block):
        self.reference = reference
        self.primary_block = primary_block


class _FakeModel:
    def __init__(self, footprints):
        self.footprints = footprints


def test_components_from_model():
    model = _FakeModel([
        {"reference": "U1", "x_mm": 10.0, "y_mm": 20.0},
        {"reference": "C1", "x_mm": 30.0, "y_mm": 20.0},
    ])
    assignments = [
        _FakeAssignment("U1", "POWER"),
        _FakeAssignment("C1", "POWER"),
    ]
    components = components_from_model(model, assignments)
    assert len(components) == 2
    assert components[0].block == "POWER"


def test_components_from_model_unassigned():
    model = _FakeModel([{"reference": "U1", "x_mm": 10.0, "y_mm": 20.0}])
    components = components_from_model(model, [])
    assert components[0].block == "NEEDS_REVIEW"


def test_components_from_model_skip_missing():
    model = _FakeModel([
        {"reference": "", "x_mm": 10.0, "y_mm": 20.0},
        {"reference": "U1"},
        {"reference": "C1", "x_mm": 30.0, "y_mm": 20.0},
    ])
    components = components_from_model(model, [])
    assert len(components) == 1


# --- limits ---------------------------------------------------------------

def test_limits_are_sane():
    assert FRAGMENT_DISTANCE_MM > 0
    assert MIN_REGION_COMPONENTS >= 2
