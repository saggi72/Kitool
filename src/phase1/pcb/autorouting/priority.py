"""Routing priority engine (M15.4).

Computes a priority score per net with an explicit breakdown. Power nets are
not automatically above signal nets; the score combines classification,
connectivity and difficulty.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .models import RoutingNet

# Classification base weights (higher is routed first).
_CLASS_BASE = {
    "DIFFERENTIAL_PAIR": 100,
    "HIGH_SPEED": 90,
    "CLOCK": 80,
    "CRITICAL_CONTROL": 70,
    "POWER": 60,
    "ANALOG": 50,
    "COMMUNICATION": 40,
    "GENERAL_DIGITAL": 20,
}


@dataclass
class PriorityScore:
    net: str
    score: float = 0.0
    classification: str = ""
    breakdown: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "net": self.net,
            "score": round(self.score, 3),
            "classification": self.classification,
            "breakdown": dict(self.breakdown),
        }


def compute_priority(net: RoutingNet) -> PriorityScore:
    """Compute the routing priority for one net."""
    base = _CLASS_BASE.get(net.classification, 20)
    # More pads means more routing work, so route it earlier.
    pad_bonus = min(net.pad_count, 10) * 2.0
    # Narrower nets are easier; wider nets need earlier space reservation.
    width_bonus = net.track_width_mm * 10.0
    score = base + pad_bonus + width_bonus
    return PriorityScore(
        net=net.name,
        score=score,
        classification=net.classification,
        breakdown={
            "class_base": base,
            "pad_bonus": pad_bonus,
            "width_bonus": width_bonus,
        },
    )


def rank_nets(nets: list[RoutingNet]) -> list[RoutingNet]:
    """Return nets sorted by descending priority."""
    scored = [(compute_priority(net).score, net) for net in nets]
    scored.sort(key=lambda item: (-item[0], item[1].name))
    return [net for _, net in scored]
