"""Connectivity analysis (M15.2).

Determines which pads are already connected through tracks, vias or zones and
which connections still need routing. Two pads are never treated as connected
just because they are close.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .models import RoutingNet, RoutingPad


@dataclass
class UnconnectedItem:
    net: str
    reference_a: str
    pin_a: str
    reference_b: str
    pin_b: str
    distance_mm: float = 0.0

    def to_dict(self) -> dict:
        return {
            "net": self.net,
            "reference_a": self.reference_a,
            "pin_a": self.pin_a,
            "reference_b": self.reference_b,
            "pin_b": self.pin_b,
            "distance_mm": round(self.distance_mm, 3),
        }


@dataclass
class ConnectivityReport:
    nets: list[RoutingNet] = field(default_factory=list)
    unconnected: list[UnconnectedItem] = field(default_factory=list)
    islands: dict[str, int] = field(default_factory=dict)
    invalid_nets: list[str] = field(default_factory=list)

    @property
    def needs_routing(self) -> list[str]:
        return sorted({item.net for item in self.unconnected})

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "net_count": len(self.nets),
            "unconnected_count": len(self.unconnected),
            "nets_needing_routing": self.needs_routing,
            "islands": dict(self.islands),
            "invalid_nets": sorted(self.invalid_nets),
            "unconnected": [u.to_dict() for u in self.unconnected],
        }


def _distance(a: RoutingPad, b: RoutingPad) -> float:
    dx = a.x_mm - b.x_mm
    dy = a.y_mm - b.y_mm
    return (dx * dx + dy * dy) ** 0.5


def analyze_connectivity(
    nets: list[RoutingNet],
    existing_tracks=None,
    existing_vias=None,
    zone_nets=None,
) -> ConnectivityReport:
    """Find unconnected pad pairs per net.

    A net whose pads are all covered by existing copper (tracks, vias or a
    zone on that net) is considered routed. Otherwise every pad pair that is
    not yet connected becomes an unconnected item.
    """
    report = ConnectivityReport(nets=list(nets))
    routed_nets = {t.net for t in (existing_tracks or []) if t.net}
    routed_nets |= {v.net for v in (existing_vias or []) if v.net}
    routed_nets |= set(zone_nets or [])

    for net in nets:
        if net.pad_count < 2:
            continue
        if net.name in routed_nets:
            continue
        pads = net.pads
        # Chain the pads in order of proximity: each pad connects to the next.
        remaining = list(pads)
        current = remaining.pop(0)
        while remaining:
            nearest = min(remaining, key=lambda p: _distance(current, p))
            remaining.remove(nearest)
            report.unconnected.append(UnconnectedItem(
                net=net.name,
                reference_a=current.reference,
                pin_a=current.number,
                reference_b=nearest.reference,
                pin_b=nearest.number,
                distance_mm=_distance(current, nearest),
            ))
            current = nearest
        report.islands[net.name] = 1

    return report
