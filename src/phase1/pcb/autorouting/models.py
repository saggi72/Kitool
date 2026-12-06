"""Routing data model (M15.1).

Unified routing entities. All coordinates are millimetres in the KiCad board
frame; the CoordinateAdapter from M14 is reused for unit conversion.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

# Routing statuses.
ROUTED = "ROUTED"
PARTIAL = "PARTIAL"
UNROUTED = "UNROUTED"
FAILED = "FAILED"
NOT_VERIFIED = "NOT_VERIFIED"

# Layer kinds.
LK_SIGNAL = "SIGNAL"
LK_POWER = "POWER"
LK_MIXED = "MIXED"


@dataclass
class RoutingLayer:
    name: str
    index: int = 0
    kind: str = LK_SIGNAL
    enabled: bool = True

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "index": self.index,
            "kind": self.kind,
            "enabled": self.enabled,
        }


@dataclass
class RoutingPad:
    reference: str
    number: str
    net: str
    x_mm: float
    y_mm: float
    width_mm: float = 0.0
    height_mm: float = 0.0
    layer: str = ""
    shape: int = 0
    layers: list[str] = field(default_factory=list)
    drill_mm: float = 0.0

    @property
    def center(self) -> tuple[float, float]:
        return (self.x_mm, self.y_mm)

    @property
    def is_through_hole(self) -> bool:
        """A pad with a drill goes through every copper layer."""
        return self.drill_mm > 0.0

    @property
    def copper_layers(self) -> list[str]:
        """Copper layers the pad sits on.

        A through-hole pad sits on every layer; an SMD pad only on the layers
        the board reports for it.
        """
        if self.is_through_hole:
            return list(self.layers) if self.layers else [self.layer]
        if self.layers:
            return list(self.layers)
        return [self.layer] if self.layer else []

    def to_dict(self) -> dict:
        return {
            "reference": self.reference,
            "number": self.number,
            "net": self.net,
            "x_mm": round(self.x_mm, 4),
            "y_mm": round(self.y_mm, 4),
            "width_mm": round(self.width_mm, 4),
            "height_mm": round(self.height_mm, 4),
            "layer": self.layer,
            "layers": list(self.layers),
            "drill_mm": round(self.drill_mm, 4),
            "shape": self.shape,
        }


@dataclass
class RoutingNet:
    name: str
    net_class: str = "Default"
    track_width_mm: float = 0.25
    clearance_mm: float = 0.2
    via_diameter_mm: float = 0.8
    via_drill_mm: float = 0.4
    pads: list[RoutingPad] = field(default_factory=list)
    priority: int = 10
    classification: str = "GENERAL_DIGITAL"

    @property
    def pad_count(self) -> int:
        return len(self.pads)

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "net_class": self.net_class,
            "track_width_mm": self.track_width_mm,
            "clearance_mm": self.clearance_mm,
            "via_diameter_mm": self.via_diameter_mm,
            "via_drill_mm": self.via_drill_mm,
            "pad_count": self.pad_count,
            "priority": self.priority,
            "classification": self.classification,
            "pads": [p.to_dict() for p in self.pads],
        }


@dataclass
class RoutingObstacle:
    """An obstacle on one layer: pad, track, via or keepout."""

    kind: str
    x_mm: float
    y_mm: float
    width_mm: float
    height_mm: float
    layer: str = ""
    net: str = ""
    reference: str = ""
    # Clearance of the obstacle's own net class. KiCad uses the larger of the
    # two clearances, so the router must know this value.
    clearance_mm: float = 0.0
    # Drill diameter for pads and vias, 0 for copper without a hole.
    drill_mm: float = 0.0

    @property
    def right(self) -> float:
        return self.x_mm + self.width_mm

    @property
    def bottom(self) -> float:
        return self.y_mm + self.height_mm

    def expanded(self, margin_mm: float) -> "RoutingObstacle":
        return RoutingObstacle(
            kind=self.kind,
            x_mm=self.x_mm - margin_mm,
            y_mm=self.y_mm - margin_mm,
            width_mm=self.width_mm + 2 * margin_mm,
            height_mm=self.height_mm + 2 * margin_mm,
            layer=self.layer,
            net=self.net,
            reference=self.reference,
            clearance_mm=self.clearance_mm,
            drill_mm=self.drill_mm,
        )

    def contains_point(self, x_mm: float, y_mm: float) -> bool:
        return (self.x_mm <= x_mm <= self.right
                and self.y_mm <= y_mm <= self.bottom)

    def to_dict(self) -> dict:
        return {
            "kind": self.kind,
            "x_mm": round(self.x_mm, 4),
            "y_mm": round(self.y_mm, 4),
            "width_mm": round(self.width_mm, 4),
            "height_mm": round(self.height_mm, 4),
            "layer": self.layer,
            "net": self.net,
            "reference": self.reference,
            "clearance_mm": round(self.clearance_mm, 4),
            "drill_mm": round(self.drill_mm, 4),
        }


@dataclass
class RoutingSegment:
    """One track segment."""

    net: str
    layer: str
    start_x_mm: float
    start_y_mm: float
    end_x_mm: float
    end_y_mm: float
    width_mm: float = 0.25

    @property
    def length_mm(self) -> float:
        dx = self.end_x_mm - self.start_x_mm
        dy = self.end_y_mm - self.start_y_mm
        return (dx * dx + dy * dy) ** 0.5

    def to_dict(self) -> dict:
        return {
            "net": self.net,
            "layer": self.layer,
            "start_x_mm": round(self.start_x_mm, 4),
            "start_y_mm": round(self.start_y_mm, 4),
            "end_x_mm": round(self.end_x_mm, 4),
            "end_y_mm": round(self.end_y_mm, 4),
            "width_mm": round(self.width_mm, 4),
            "length_mm": round(self.length_mm, 4),
        }


@dataclass
class RoutingVia:
    net: str
    x_mm: float
    y_mm: float
    diameter_mm: float = 0.8
    drill_mm: float = 0.4
    from_layer: str = "F.Cu"
    to_layer: str = "B.Cu"

    def to_dict(self) -> dict:
        return {
            "net": self.net,
            "x_mm": round(self.x_mm, 4),
            "y_mm": round(self.y_mm, 4),
            "diameter_mm": round(self.diameter_mm, 4),
            "drill_mm": round(self.drill_mm, 4),
            "from_layer": self.from_layer,
            "to_layer": self.to_layer,
        }


@dataclass
class RoutingCandidate:
    """One routing attempt for one net."""

    net: str
    status: str = UNROUTED
    segments: list[RoutingSegment] = field(default_factory=list)
    vias: list[RoutingVia] = field(default_factory=list)
    path_points: list[tuple[float, float, str]] = field(default_factory=list)
    cost: float = 0.0
    reason: str = ""

    @property
    def length_mm(self) -> float:
        return sum(s.length_mm for s in self.segments)

    def to_dict(self) -> dict:
        return {
            "net": self.net,
            "status": self.status,
            "segment_count": len(self.segments),
            "via_count": len(self.vias),
            "length_mm": round(self.length_mm, 3),
            "cost": round(self.cost, 3),
            "reason": self.reason,
            "segments": [s.to_dict() for s in self.segments],
            "vias": [v.to_dict() for v in self.vias],
        }


@dataclass
class RoutingResult:
    """Result of one routing run."""

    status: str = "COMPLETED"
    candidates: list[RoutingCandidate] = field(default_factory=list)
    routed_nets: list[str] = field(default_factory=list)
    unrouted_nets: list[str] = field(default_factory=list)
    total_length_mm: float = 0.0
    total_vias: int = 0
    elapsed_s: float = 0.0
    created_utc: str = ""
    provenance: str = "m15"

    def __post_init__(self) -> None:
        if not self.created_utc:
            self.created_utc = datetime.now(timezone.utc).isoformat()

    @property
    def completion_pct(self) -> float:
        total = len(self.routed_nets) + len(self.unrouted_nets)
        if total == 0:
            return 100.0
        return 100.0 * len(self.routed_nets) / total

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "status": self.status,
            "routed_nets": sorted(self.routed_nets),
            "unrouted_nets": sorted(self.unrouted_nets),
            "routed_count": len(self.routed_nets),
            "unrouted_count": len(self.unrouted_nets),
            "completion_pct": round(self.completion_pct, 2),
            "total_length_mm": round(self.total_length_mm, 3),
            "total_vias": self.total_vias,
            "elapsed_s": round(self.elapsed_s, 3),
            "created_utc": self.created_utc,
            "provenance": self.provenance,
            "candidates": [c.to_dict() for c in self.candidates],
        }
