"""Functional region analysis (M24.5).

Combines the existing functional block assignments with the PCB footprint
coordinates to build functional regions and measure their quality.

The block assignment comes from the M05 classifier; this module never
re-classifies a component. It measures:

  - compactness: how close the components of one block are
  - fragmentation: how many separate clusters one block forms
  - separation: how far apart two blocks are

A compactness value is not an optimisation goal by itself: power and
thermal components may need deliberate spacing.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from .models import FunctionalRegion

# A block whose components span more than this distance is fragmented.
FRAGMENT_DISTANCE_MM = 30.0

# A region with fewer components than this is not measured.
MIN_REGION_COMPONENTS = 2


@dataclass
class RegionComponent:
    """One component as the region analysis sees it."""

    reference: str
    block: str = ""
    x_mm: float = 0.0
    y_mm: float = 0.0


@dataclass
class RegionAnalysisResult:
    """Result of the functional region analysis."""

    regions: list[FunctionalRegion] = field(default_factory=list)
    status: str = "COMPLETED"
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "status": self.status,
            "region_count": len(self.regions),
            "regions": [r.to_dict() for r in self.regions],
            "warnings": list(self.warnings),
        }


def _distance(a: RegionComponent, b: RegionComponent) -> float:
    return math.hypot(a.x_mm - b.x_mm, a.y_mm - b.y_mm)


def _cluster_count(components: list[RegionComponent],
                   distance_mm: float) -> int:
    """Count the clusters of a block: components within distance join.

    A union-find over the components: two components join when they are
    closer than ``distance_mm``.
    """
    n = len(components)
    parent = list(range(n))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i in range(n):
        for j in range(i + 1, n):
            if _distance(components[i], components[j]) <= distance_mm:
                root_i, root_j = find(i), find(j)
                if root_i != root_j:
                    parent[root_j] = root_i
    return len({find(i) for i in range(n)})


def _compactness(components: list[RegionComponent]) -> float:
    """Mean pairwise distance, normalised to 0..1 (1 = very compact).

    The normalisation uses FRAGMENT_DISTANCE_MM: a mean distance of 0 gives
    1.0, a mean distance at or above the fragment distance gives 0.0.
    """
    n = len(components)
    if n < 2:
        return 1.0
    total = 0.0
    pairs = 0
    for i in range(n):
        for j in range(i + 1, n):
            total += _distance(components[i], components[j])
            pairs += 1
    mean = total / pairs
    return max(0.0, 1.0 - mean / FRAGMENT_DISTANCE_MM)


def _bbox(components: list[RegionComponent]) -> tuple[float, float, float, float]:
    xs = [c.x_mm for c in components]
    ys = [c.y_mm for c in components]
    return (min(xs), min(ys), max(xs), max(ys))


def analyze_regions(
    components: list[RegionComponent],
    fragment_distance_mm: float = FRAGMENT_DISTANCE_MM,
) -> RegionAnalysisResult:
    """Build one region per functional block and measure its quality."""
    result = RegionAnalysisResult()
    by_block: dict[str, list[RegionComponent]] = {}
    for component in components:
        block = component.block or "NEEDS_REVIEW"
        by_block.setdefault(block, []).append(component)

    for block_id, members in sorted(by_block.items()):
        if len(members) < MIN_REGION_COMPONENTS:
            result.warnings.append(
                f"Block {block_id} has {len(members)} component(s); "
                "not measured."
            )
            continue
        x0, y0, x1, y1 = _bbox(members)
        clusters = _cluster_count(members, fragment_distance_mm)
        compactness = _compactness(members)
        fragmentation = 0.0 if len(members) < 2 else (
            (clusters - 1) / (len(members) - 1)
        )
        status = "SUGGESTED"
        if clusters > 1:
            status = "NEEDS_REVIEW"
        result.regions.append(FunctionalRegion(
            region_id=f"REGION-{block_id}",
            block_id=block_id,
            components=sorted(c.reference for c in members),
            x_mm=x0,
            y_mm=y0,
            width_mm=x1 - x0,
            height_mm=y1 - y0,
            compactness=compactness,
            fragmentation=fragmentation,
            status=status,
        ))
    if not result.regions:
        result.status = "NOT_VERIFIED"
        result.warnings.append("No block with two or more components.")
    return result


def region_separation(
    regions: list[FunctionalRegion],
) -> dict[str, float]:
    """Distance between the centres of two regions, per region pair.

    The key is ``A|B`` with the block ids sorted. The distance is between
    the region bounding-box centres.
    """
    result: dict[str, float] = {}
    for i in range(len(regions)):
        for j in range(i + 1, len(regions)):
            a = regions[i]
            b = regions[j]
            ax = a.x_mm + a.width_mm / 2.0
            ay = a.y_mm + a.height_mm / 2.0
            bx = b.x_mm + b.width_mm / 2.0
            by = b.y_mm + b.height_mm / 2.0
            key = "|".join(sorted([a.block_id, b.block_id]))
            result[key] = math.hypot(ax - bx, ay - by)
    return result


def components_from_model(model, block_assignments) -> list[RegionComponent]:
    """Build region components from the PCB model and the block assignments.

    The block comes from the M05 classifier; a component without an
    assignment keeps NEEDS_REVIEW.
    """
    block_by_ref = {
        a.reference: a.primary_block for a in block_assignments
    }
    components: list[RegionComponent] = []
    for fp in getattr(model, "footprints", []) or []:
        reference = str(fp.get("reference", ""))
        if not reference:
            continue
        x = fp.get("x_mm")
        y = fp.get("y_mm")
        if x is None or y is None:
            continue
        components.append(RegionComponent(
            reference=reference,
            block=block_by_ref.get(reference, "NEEDS_REVIEW"),
            x_mm=float(x),
            y_mm=float(y),
        ))
    return components
