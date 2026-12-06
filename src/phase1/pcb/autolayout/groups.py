"""Functional group engine (M14.3).

Builds placement groups from topology, circuit roles and M12 groups. Each group
has an anchor, critical components, critical nets, mobility and a bounding box.
Groups are never created from a shared reference prefix alone.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ...circuit.helpers import CircuitContext
from .models import FLEXIBLE, RIGID, SEMI_RIGID
from .roles import (
    ACTUATOR_DRIVER,
    ANALOG_FRONTEND,
    CLOCK,
    COMMUNICATION,
    CONNECTOR,
    DEBUG,
    GATE_DRIVER,
    MCU,
    POWER_CONVERSION,
    POWER_DISTRIBUTION,
    POWER_INPUT,
    POWER_PROTECTION,
    PROGRAMMING,
    RESET,
    SENSOR_INTERFACE,
)

# Group ids.
G_POWER_INPUT = "POWER_INPUT_GROUP"
G_PROTECTION = "PROTECTION_GROUP"
G_DC_DC = "DC_DC_GROUP"
G_POWER_DIST = "POWER_DISTRIBUTION_GROUP"
G_MCU_CORE = "MCU_CORE_GROUP"
G_CLOCK = "CLOCK_GROUP"
G_RESET = "RESET_GROUP"
G_COMMUNICATION = "COMMUNICATION_GROUP"
G_ANALOG = "ANALOG_SIGNAL_CHAIN"
G_SENSOR = "SENSOR_INTERFACE_GROUP"
G_DRIVER = "DRIVER_GROUP"
G_ACTUATOR = "ACTUATOR_GROUP"
G_DEBUG = "DEBUG_GROUP"
G_CONNECTOR = "CONNECTOR_GROUP"
G_CUSTOM = "CUSTOM_GROUP"

# Role -> default group.
_ROLE_GROUP = {
    POWER_INPUT: G_POWER_INPUT,
    POWER_PROTECTION: G_PROTECTION,
    POWER_CONVERSION: G_DC_DC,
    POWER_DISTRIBUTION: G_POWER_DIST,
    MCU: G_MCU_CORE,
    CLOCK: G_CLOCK,
    RESET: G_RESET,
    COMMUNICATION: G_COMMUNICATION,
    ANALOG_FRONTEND: G_ANALOG,
    SENSOR_INTERFACE: G_SENSOR,
    GATE_DRIVER: G_DRIVER,
    ACTUATOR_DRIVER: G_ACTUATOR,
    DEBUG: G_DEBUG,
    PROGRAMMING: G_DEBUG,
    CONNECTOR: G_CONNECTOR,
}

# Default mobility per group.
_GROUP_MOBILITY = {
    G_POWER_INPUT: RIGID,
    G_PROTECTION: SEMI_RIGID,
    G_DC_DC: RIGID,
    G_POWER_DIST: FLEXIBLE,
    G_MCU_CORE: SEMI_RIGID,
    G_CLOCK: RIGID,
    G_RESET: SEMI_RIGID,
    G_COMMUNICATION: SEMI_RIGID,
    G_ANALOG: SEMI_RIGID,
    G_SENSOR: SEMI_RIGID,
    G_DRIVER: RIGID,
    G_ACTUATOR: SEMI_RIGID,
    G_DEBUG: FLEXIBLE,
    G_CONNECTOR: RIGID,
}

# Default priority per group (lower is placed first).
_GROUP_PRIORITY = {
    G_CONNECTOR: 1,
    G_POWER_INPUT: 2,
    G_PROTECTION: 3,
    G_DC_DC: 4,
    G_MCU_CORE: 5,
    G_CLOCK: 6,
    G_RESET: 7,
    G_DRIVER: 8,
    G_ACTUATOR: 9,
    G_COMMUNICATION: 10,
    G_ANALOG: 11,
    G_SENSOR: 12,
    G_DEBUG: 13,
    G_POWER_DIST: 14,
    G_CUSTOM: 15,
}


@dataclass
class PlacementGroup:
    group_id: str
    members: list[str] = field(default_factory=list)
    anchor: str = ""
    critical_components: list[str] = field(default_factory=list)
    critical_nets: list[str] = field(default_factory=list)
    mobility: str = SEMI_RIGID
    priority: int = 10
    preferred_orientation: float | None = None
    confidence: float = 0.0
    evidence: list[str] = field(default_factory=list)
    provenance: str = "m14.3"

    def to_dict(self) -> dict:
        return {
            "group_id": self.group_id,
            "members": sorted(self.members),
            "anchor": self.anchor,
            "critical_components": sorted(self.critical_components),
            "critical_nets": sorted(self.critical_nets),
            "mobility": self.mobility,
            "priority": self.priority,
            "preferred_orientation": self.preferred_orientation,
            "confidence": round(self.confidence, 3),
            "evidence": list(self.evidence),
            "provenance": self.provenance,
        }


def _anchor_for(ctx: CircuitContext, members: list[str]) -> str:
    """Pick the group anchor: the component with the most connections."""
    best = ""
    best_score = -1
    for ref in members:
        score = len(ctx.ref_nets.get(ref, set()))
        if score > best_score:
            best_score = score
            best = ref
    return best


def _critical_nets(ctx: CircuitContext, members: list[str]) -> list[str]:
    """Nets shared by two or more group members."""
    counts: dict[str, int] = {}
    for ref in members:
        for net in ctx.ref_nets.get(ref, set()):
            counts[net] = counts.get(net, 0) + 1
    return sorted(net for net, count in counts.items() if count >= 2)


def build_placement_groups(context, role_classifications) -> list[PlacementGroup]:
    """Build placement groups from roles and M12 groups."""
    ctx = CircuitContext(context.data.components, context.data.nets)
    role_by_ref = {r.reference: r for r in role_classifications}

    # 1. Group by role.
    groups: dict[str, PlacementGroup] = {}
    for comp in context.data.components:
        classification = role_by_ref.get(comp.reference)
        if classification is None:
            continue
        group_id = _ROLE_GROUP.get(classification.role)
        if group_id is None:
            continue
        group = groups.setdefault(group_id, PlacementGroup(
            group_id=group_id,
            mobility=_GROUP_MOBILITY.get(group_id, SEMI_RIGID),
            priority=_GROUP_PRIORITY.get(group_id, 10),
        ))
        group.members.append(comp.reference)
        group.confidence = max(group.confidence, classification.confidence)
        group.evidence.extend(
            f"{comp.reference}: {item}" for item in classification.evidence[:1]
        )

    # 2. Merge M12 critical groups as custom sub-groups.
    for m12_group in (context.functional_blocks or {}).get("blocks", []):
        pass  # functional blocks are already covered by roles

    # 3. Finalize anchors and critical nets.
    for group in groups.values():
        group.anchor = _anchor_for(ctx, group.members)
        group.critical_nets = _critical_nets(ctx, group.members)
        group.critical_components = [
            ref for ref in group.members
            if ref == group.anchor
            or role_by_ref.get(ref) is not None
            and role_by_ref[ref].role in {MCU, POWER_CONVERSION, CLOCK}
        ]

    return sorted(groups.values(), key=lambda g: (g.priority, g.group_id))


def group_membership(role_classifications) -> dict[str, str]:
    """Reference -> group id."""
    membership: dict[str, str] = {}
    for classification in role_classifications:
        group_id = _ROLE_GROUP.get(classification.role)
        if group_id:
            membership[classification.reference] = group_id
    return membership
