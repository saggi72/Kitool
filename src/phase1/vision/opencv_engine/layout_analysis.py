"""OpenCV layout analysis (M25 addendum).

Measures the component distribution, the group compactness and the local
density from the detected regions. The density heatmap uses a Gaussian
kernel over the component centres.

A compactness value is not an optimisation goal by itself: power and
thermal components may need deliberate spacing.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import cv2
import numpy as np

from .detection import ContourRegion

# A group whose members span more than this distance is fragmented.
FRAGMENT_DISTANCE_PX = 300.0

# Density heatmap kernel size, in pixels.
DENSITY_KERNEL_PX = 51


@dataclass
class GroupMetrics:
    """Spatial metrics of one component group."""

    group_id: str
    member_count: int = 0
    centroid: tuple[float, float] = (0.0, 0.0)
    mean_distance_px: float = 0.0
    max_spread_px: float = 0.0
    bbox_area_px: float = 0.0
    compactness: float = 0.0
    fragmented: bool = False

    def to_dict(self) -> dict:
        return {
            "group_id": self.group_id,
            "member_count": self.member_count,
            "centroid": [round(v, 2) for v in self.centroid],
            "mean_distance_px": round(self.mean_distance_px, 2),
            "max_spread_px": round(self.max_spread_px, 2),
            "bbox_area_px": round(self.bbox_area_px, 1),
            "compactness": round(self.compactness, 3),
            "fragmented": self.fragmented,
        }


@dataclass
class DensityResult:
    """Local density analysis result."""

    heatmap: np.ndarray | None = None
    hotspots: list[dict] = field(default_factory=list)
    mean_density: float = 0.0
    max_density: float = 0.0
    status: str = "COMPLETED"

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "status": self.status,
            "mean_density": round(self.mean_density, 4),
            "max_density": round(self.max_density, 4),
            "hotspot_count": len(self.hotspots),
            "hotspots": [dict(h) for h in self.hotspots],
        }


def group_metrics(
    group_id: str,
    regions: list[ContourRegion],
    fragment_distance_px: float = FRAGMENT_DISTANCE_PX,
) -> GroupMetrics:
    """Measure one group: centroid, spread and compactness."""
    metrics = GroupMetrics(group_id=group_id, member_count=len(regions))
    if not regions:
        return metrics
    centres = np.array([r.center for r in regions], dtype=np.float64)
    centroid = centres.mean(axis=0)
    metrics.centroid = (float(centroid[0]), float(centroid[1]))
    distances = np.linalg.norm(centres - centroid, axis=1)
    metrics.mean_distance_px = float(distances.mean())
    metrics.max_spread_px = float(distances.max())
    xs = [r.x for r in regions]
    ys = [r.y for r in regions]
    width = max(xs) + max(r.width for r in regions) - min(xs)
    height = max(ys) + max(r.height for r in regions) - min(ys)
    metrics.bbox_area_px = float(width * height)
    metrics.compactness = max(
        0.0, 1.0 - metrics.mean_distance_px / fragment_distance_px
    )
    metrics.fragmented = metrics.mean_distance_px > fragment_distance_px
    return metrics


def density_heatmap(
    regions: list[ContourRegion],
    image_shape: tuple[int, int],
    kernel_px: int = DENSITY_KERNEL_PX,
) -> DensityResult:
    """Gaussian kernel density over the component centres.

    The heatmap is normalized to 0..255. A hotspot is a local maximum
    above 70 % of the peak density.
    """
    result = DensityResult()
    height, width = image_shape[:2]
    if not regions:
        result.status = "NOT_VERIFIED"
        return result

    accumulation = np.zeros((height, width), dtype=np.float32)
    for region in regions:
        cx, cy = region.center
        x = int(min(max(cx, 0), width - 1))
        y = int(min(max(cy, 0), height - 1))
        accumulation[y, x] += 1.0

    kernel_px = max(3, kernel_px | 1)
    heatmap = cv2.GaussianBlur(accumulation, (kernel_px, kernel_px), 0)
    peak = float(heatmap.max())
    if peak > 0:
        heatmap = heatmap / peak * 255.0
    result.heatmap = heatmap.astype(np.uint8)
    result.mean_density = float(heatmap.mean()) / 255.0
    result.max_density = float(heatmap.max()) / 255.0

    # Hotspots: local maxima above 70 % of the peak.
    threshold = 0.7 * 255.0
    dilated = cv2.dilate(result.heatmap, np.ones((kernel_px, kernel_px)))
    peaks = np.argwhere(
        (result.heatmap >= threshold) & (result.heatmap == dilated)
    )
    for y, x in peaks[:20]:
        result.hotspots.append({
            "x": int(x),
            "y": int(y),
            "density": round(float(result.heatmap[y, x]) / 255.0, 3),
        })
    return result


def nearest_neighbor_distances(
    regions: list[ContourRegion],
) -> list[float]:
    """Nearest-neighbour distance of every region centre."""
    if len(regions) < 2:
        return []
    centres = np.array([r.center for r in regions], dtype=np.float64)
    distances: list[float] = []
    for i, centre in enumerate(centres):
        others = np.delete(centres, i, axis=0)
        distances.append(float(np.linalg.norm(others - centre, axis=1).min()))
    return distances


def inter_group_distance(
    metrics_a: GroupMetrics,
    metrics_b: GroupMetrics,
) -> float:
    """Distance between two group centroids."""
    ax, ay = metrics_a.centroid
    bx, by = metrics_b.centroid
    return float(((ax - bx) ** 2 + (ay - by) ** 2) ** 0.5)
