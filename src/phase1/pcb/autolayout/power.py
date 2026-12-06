"""Power and thermal placement evaluation (M14.12).

Geometric thermal risk only: power component clustering and spacing. Junction
temperature is never claimed without a thermal model.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .models import ComponentPlacement, PlacementComponent
from .roles import (
    ACTUATOR_DRIVER,
    GATE_DRIVER,
    POWER_CONVERSION,
    POWER_PROTECTION,
)

# Roles that dissipate power.
_POWER_ROLES = {POWER_CONVERSION, POWER_PROTECTION, GATE_DRIVER, ACTUATOR_DRIVER}

# Minimum spacing between two power parts before a warning.
_MIN_POWER_SPACING_MM = 5.0


@dataclass
class ThermalEstimate:
    power_component_count: int = 0
    power_density: float = 0.0
    close_pairs: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "estimated": True,
            "power_component_count": self.power_component_count,
            "power_density": round(self.power_density, 3),
            "close_pairs": list(self.close_pairs),
            "warnings": list(self.warnings),
        }


def estimate_thermal(
    placements: list[ComponentPlacement],
    components: list[PlacementComponent],
) -> ThermalEstimate:
    """Estimate geometric thermal risk from the placement."""
    by_ref = {c.reference: c for c in components}
    power = [
        p for p in placements
        if by_ref.get(p.reference) is not None
        and by_ref[p.reference].role in _POWER_ROLES
    ]
    estimate = ThermalEstimate(power_component_count=len(power))
    if not power:
        return estimate

    xs = [p.x_mm for p in power]
    ys = [p.y_mm for p in power]
    area = max((max(xs) - min(xs)) * (max(ys) - min(ys)), 1.0)
    estimate.power_density = len(power) / (area / 100.0)

    for i, a in enumerate(power):
        for b in power[i + 1:]:
            distance = ((a.x_mm - b.x_mm) ** 2 + (a.y_mm - b.y_mm) ** 2) ** 0.5
            if distance >= _MIN_POWER_SPACING_MM:
                continue
            estimate.close_pairs.append({
                "reference_a": a.reference,
                "reference_b": b.reference,
                "distance_mm": round(distance, 3),
            })

    if estimate.close_pairs:
        estimate.warnings.append("POWER_COMPONENTS_CLOSE")
    if estimate.power_density > 3.0:
        estimate.warnings.append("POWER_DENSITY_HIGH")

    return estimate


def evaluate_power_path(
    placements: list[ComponentPlacement],
    components: list[PlacementComponent],
    context=None,
) -> dict:
    """Estimate power path dispersion from the placement."""
    from ...circuit.helpers import CircuitContext

    by_ref = {c.reference: c for c in components}
    position = {p.reference: (p.x_mm, p.y_mm) for p in placements}

    power_chain: list[str] = []
    if context is not None:
        ctx = CircuitContext(context.data.components, context.data.nets)
        for net in context.data.nets:
            if not ctx.is_power_net(net.name):
                continue
            for node in net.nodes:
                ref = node["reference"]
                component = by_ref.get(ref)
                if component is None or ref not in position:
                    continue
                if component.role in _POWER_ROLES and ref not in power_chain:
                    power_chain.append(ref)

    if len(power_chain) < 2:
        return {
            "status": "NOT_VERIFIED",
            "reason": "Power chain has fewer than two placed components.",
            "chain": power_chain,
        }

    total = 0.0
    for i, ref_a in enumerate(power_chain):
        ax, ay = position[ref_a]
        for ref_b in power_chain[i + 1:]:
            bx, by = position[ref_b]
            total += abs(ax - bx) + abs(ay - by)

    return {
        "status": "ESTIMATED",
        "chain": power_chain,
        "total_manhattan_mm": round(total, 3),
        "warning": "POWER_PATH_DISPERSED" if total > 150.0 else "",
    }
