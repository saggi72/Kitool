"""Placement priority engine (M12.8).

Assigns a placement priority score and category to every component. The score
is computed from transparent inputs; AI never sets a score without explanation.
"""
from __future__ import annotations

from dataclasses import dataclass, field

# Priority categories, strongest first.
CAT_MECHANICAL = "MECHANICAL"
CAT_CONNECTOR = "CONNECTOR"
CAT_FIXED = "FIXED"
CAT_CRITICAL_POWER = "CRITICAL_POWER"
CAT_MCU = "MCU"
CAT_HIGH_CURRENT = "HIGH_CURRENT_DRIVER"
CAT_ANALOG = "SENSITIVE_ANALOG"
CAT_COMMUNICATION = "COMMUNICATION"
CAT_SUPPORTING = "SUPPORTING"
CAT_PASSIVE = "GENERAL_PASSIVE"

# Category order (lower is placed first).
_CATEGORY_ORDER = {
    CAT_MECHANICAL: 1,
    CAT_CONNECTOR: 2,
    CAT_FIXED: 3,
    CAT_CRITICAL_POWER: 4,
    CAT_MCU: 5,
    CAT_HIGH_CURRENT: 6,
    CAT_ANALOG: 7,
    CAT_COMMUNICATION: 8,
    CAT_SUPPORTING: 9,
    CAT_PASSIVE: 10,
}

# Base score by category (higher is more important).
_BASE_SCORE = {
    CAT_MECHANICAL: 100,
    CAT_CONNECTOR: 90,
    CAT_FIXED: 85,
    CAT_CRITICAL_POWER: 80,
    CAT_MCU: 70,
    CAT_HIGH_CURRENT: 60,
    CAT_ANALOG: 50,
    CAT_COMMUNICATION: 40,
    CAT_SUPPORTING: 30,
    CAT_PASSIVE: 10,
}


@dataclass
class PlacementPriority:
    reference: str
    score: int = 0
    category: str = CAT_PASSIVE
    evidence: list[str] = field(default_factory=list)
    predecessors: list[str] = field(default_factory=list)
    dependencies: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "reference": self.reference,
            "score": self.score,
            "category": self.category,
            "evidence": list(self.evidence),
            "predecessors": list(self.predecessors),
            "dependencies": list(self.dependencies),
        }


def _category_for(comp, roles: list[str], blocks: list[str]) -> tuple[str, list[str]]:
    """Determine the priority category for one component."""
    evidence: list[str] = []
    ref = comp.reference.upper()

    if comp.locked:
        return CAT_FIXED, ["Footprint is locked"]
    if ref.startswith(("J", "P", "CN", "CON")):
        return CAT_CONNECTOR, ["Reference indicates a connector"]
    if "POWER_CONVERSION" in roles or "DC_DC_CONVERTER" in blocks:
        return CAT_CRITICAL_POWER, ["Power conversion role"]
    if "MCU" in roles or "MCU" in blocks:
        return CAT_MCU, ["MCU role"]
    if "ACTUATOR_DRIVER" in roles or "ACTUATOR_DRIVER" in blocks:
        return CAT_HIGH_CURRENT, ["Driver role"]
    if "SENSOR" in roles or "SIGNAL_CONDITIONING" in roles:
        return CAT_ANALOG, ["Analog role"]
    if any(r.startswith("COMMUNICATION_") for r in roles) or "COMMUNICATION" in blocks:
        return CAT_COMMUNICATION, ["Communication role"]
    if "POWER_DISTRIBUTION" in roles or "DECOUPLING" in roles:
        return CAT_SUPPORTING, ["Supporting power role"]
    if "PROTECTION" in " ".join(roles):
        return CAT_SUPPORTING, ["Protection role"]
    return CAT_PASSIVE, ["No critical role"]


def build_priorities(pcb_components, context, groups) -> list[PlacementPriority]:
    """Compute placement priorities for all components."""
    roles_by_ref: dict[str, list[str]] = {}
    if context.topology is not None:
        for analysis in context.topology.component_analysis:
            roles_by_ref[analysis.reference] = list(analysis.roles)

    blocks_by_ref: dict[str, list[str]] = {}
    for block in (context.functional_blocks or {}).get("blocks", []):
        for ref in block.get("components", []):
            blocks_by_ref.setdefault(ref, []).append(block["block_id"])

    # Group membership for dependency notes.
    groups_by_ref: dict[str, list[str]] = {}
    for group in groups:
        for ref in group.components:
            groups_by_ref.setdefault(ref, []).append(group.group_id)

    priorities: list[PlacementPriority] = []
    for comp in pcb_components:
        roles = roles_by_ref.get(comp.reference, [])
        blocks = blocks_by_ref.get(comp.reference, [])
        category, evidence = _category_for(comp, roles, blocks)

        score = _BASE_SCORE[category]
        # Connectivity centrality: more connected nets raise the score.
        score += min(len(comp.connected_nets), 10)
        if comp.footprint.has_geometry:
            score += 2
        else:
            evidence.append("Footprint geometry unknown")

        priority = PlacementPriority(
            reference=comp.reference,
            score=score,
            category=category,
            evidence=evidence,
            dependencies=groups_by_ref.get(comp.reference, []),
        )
        priorities.append(priority)

    # Predecessors: connectors and fixed parts come before their groups.
    by_category = {p.reference: p for p in priorities}
    for priority in priorities:
        for group_id in priority.dependencies:
            group = next((g for g in groups if g.group_id == group_id), None)
            if group is None:
                continue
            for member in group.components:
                if member == priority.reference:
                    continue
                other = by_category.get(member)
                if other and _CATEGORY_ORDER[other.category] < _CATEGORY_ORDER[priority.category]:
                    priority.predecessors.append(member)

    return sorted(priorities, key=lambda p: (-p.score, p.reference))
