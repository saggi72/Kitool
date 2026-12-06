"""Routing-aware placement estimation (M14.11).

Estimates routing difficulty from placement: Manhattan distance between
connected pins, congestion and critical net detour. This is an estimate, not a
routing result.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .models import ComponentPlacement, PlacementComponent

# Net classes.
NC_POWER = "POWER"
NC_GROUND = "GROUND"
NC_HIGH_CURRENT = "HIGH_CURRENT"
NC_SWITCHING = "SWITCHING"
NC_ANALOG = "ANALOG"
NC_CLOCK = "CLOCK"
NC_DIFFERENTIAL = "DIFFERENTIAL_PAIR"
NC_COMMUNICATION = "COMMUNICATION"
NC_GENERAL = "GENERAL_DIGITAL"

# Cost weight per net class.
_CLASS_WEIGHT = {
    NC_SWITCHING: 3.0,
    NC_HIGH_CURRENT: 2.5,
    NC_POWER: 2.0,
    NC_DIFFERENTIAL: 2.0,
    NC_CLOCK: 1.8,
    NC_ANALOG: 1.5,
    NC_COMMUNICATION: 1.2,
    NC_GROUND: 1.0,
    NC_GENERAL: 1.0,
}

_CLOCK_HINTS = ("CLK", "CLOCK", "OSC", "XTAL", "MCLK", "SCLK")
_DIFF_HINTS = ("D+", "D-", "CANH", "CANL", "CAN_H", "CAN_L",
               "TX+", "TX-", "RX+", "RX-")
_COMM_HINTS = ("TX", "RX", "TXD", "RXD", "SDA", "SCL", "MOSI", "MISO")


@dataclass
class NetEstimate:
    net: str
    net_class: str = NC_GENERAL
    manhattan_mm: float = 0.0
    weighted_cost: float = 0.0
    pin_count: int = 0

    def to_dict(self) -> dict:
        return {
            "net": self.net,
            "net_class": self.net_class,
            "manhattan_mm": round(self.manhattan_mm, 3),
            "weighted_cost": round(self.weighted_cost, 3),
            "pin_count": self.pin_count,
        }


@dataclass
class RoutingEstimate:
    total_cost: float = 0.0
    congestion: float = 0.0
    nets: list[NetEstimate] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "estimated": True,
            "total_cost": round(self.total_cost, 3),
            "congestion": round(self.congestion, 3),
            "net_count": len(self.nets),
            "warnings": list(self.warnings),
            "nets": [n.to_dict() for n in self.nets],
        }


def classify_net_name(net: str) -> str:
    """Classify a net from its name."""
    upper = net.upper()
    if upper in {"GND", "AGND", "DGND", "VSS"}:
        return NC_GROUND
    if upper in {"VCC", "VDD", "3V3", "5V", "12V", "24V", "48V"} \
            or upper.startswith(("+", "V")):
        return NC_POWER
    if any(hint in upper for hint in _DIFF_HINTS):
        return NC_DIFFERENTIAL
    if any(hint in upper for hint in _CLOCK_HINTS):
        return NC_CLOCK
    if any(hint in upper for hint in _COMM_HINTS):
        return NC_COMMUNICATION
    return NC_GENERAL


def estimate_routing(
    placements: list[ComponentPlacement],
    components: list[PlacementComponent],
    context=None,
) -> RoutingEstimate:
    """Estimate routing cost from the placement."""
    by_ref = {c.reference: c for c in components}
    position = {p.reference: (p.x_mm, p.y_mm) for p in placements}

    # Net membership from the schematic context when available.
    net_members: dict[str, list[str]] = {}
    if context is not None:
        for net in context.data.nets:
            refs = sorted({
                node["reference"] for node in net.nodes
                if node["reference"] in position
            })
            if len(refs) >= 2:
                net_members[net.name] = refs

    estimate = RoutingEstimate()
    for net, refs in sorted(net_members.items()):
        net_class = classify_net_name(net)
        weight = _CLASS_WEIGHT.get(net_class, 1.0)
        total = 0.0
        for i, ref_a in enumerate(refs):
            ax, ay = position[ref_a]
            for ref_b in refs[i + 1:]:
                bx, by = position[ref_b]
                total += abs(ax - bx) + abs(ay - by)
        weighted = total * weight
        estimate.nets.append(NetEstimate(
            net=net,
            net_class=net_class,
            manhattan_mm=total,
            weighted_cost=weighted,
            pin_count=len(refs),
        ))
        estimate.total_cost += weighted

    # Congestion: components per 100 mm2 of used area.
    if position:
        xs = [p[0] for p in position.values()]
        ys = [p[1] for p in position.values()]
        area = max((max(xs) - min(xs)) * (max(ys) - min(ys)), 1.0)
        estimate.congestion = len(position) / (area / 100.0)

    if estimate.congestion > 5.0:
        estimate.warnings.append("ROUTING_CONGESTION_HIGH")
    for net in estimate.nets:
        if net.net_class == NC_SWITCHING and net.manhattan_mm > 50.0:
            estimate.warnings.append("CRITICAL_NET_DETOUR")
            break

    return estimate
