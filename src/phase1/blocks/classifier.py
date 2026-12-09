"""Component-to-block classification (M05).

Assigns each component a primary block and secondary blocks from its circuit
roles (M03). Components without a confident role stay in NEEDS_REVIEW.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..circuit.topology_analyzer import TopologyResult
from ..models import Component
from .rules import BlockConfig

# Roles that describe the component itself; the first one becomes primary.
_PRIMARY_ROLE_ORDER = [
    "MCU", "POWER_CONVERSION", "POWER_INPUT", "POWER_OUTPUT",
    "PROTECTION_FUSE", "PROTECTION_TVS", "PROTECTION_REVERSE_POLARITY",
    "COMMUNICATION_CAN", "COMMUNICATION_UART", "COMMUNICATION_USB",
    "COMMUNICATION_RS485", "COMMUNICATION_ETHERNET", "SENSOR",
    "SIGNAL_CONDITIONING", "ACTUATOR_DRIVER", "CLOCK", "RESET", "BOOT",
    "DEBUG", "DECOUPLING", "POWER_DISTRIBUTION", "FEEDBACK_NETWORK",
    "GATE_NETWORK", "CONNECTOR",
]


@dataclass
class BlockAssignment:
    reference: str
    primary_block: str
    secondary_blocks: list[str] = field(default_factory=list)
    roles: list[str] = field(default_factory=list)
    evidence: list[str] = field(default_factory=list)
    confidence: float = 0.0
    status: str = "NEEDS_REVIEW"
    source: str = "automatic"
    locked: bool = False


def classify_blocks(
    components: list[Component],
    topology: TopologyResult,
    config: BlockConfig,
) -> list[BlockAssignment]:
    analysis_by_ref = {a.reference: a for a in topology.component_analysis}
    assignments: list[BlockAssignment] = []

    for comp in components:
        analysis = analysis_by_ref.get(comp.reference)
        if analysis is None or not analysis.roles:
            assignments.append(BlockAssignment(
                reference=comp.reference,
                primary_block="NEEDS_REVIEW",
                evidence=["No circuit role detected"],
                status="NEEDS_REVIEW",
            ))
            continue

        mapped: list[tuple[str, str]] = []
        for role in analysis.roles:
            block_id = config.role_map.get(role)
            if block_id and (role, block_id) not in mapped:
                mapped.append((role, block_id))

        if not mapped:
            assignments.append(BlockAssignment(
                reference=comp.reference,
                primary_block="NEEDS_REVIEW",
                roles=list(analysis.roles),
                evidence=["Circuit roles have no block mapping"],
                status="NEEDS_REVIEW",
            ))
            continue

        primary_role = next(
            (r for r in _PRIMARY_ROLE_ORDER if r in analysis.roles),
            mapped[0][0],
        )
        primary_block = config.role_map[primary_role]
        secondary = sorted({block for _, block in mapped if block != primary_block})

        status = "SUGGESTED"
        if analysis.status == "NEEDS_REVIEW":
            status = "NEEDS_REVIEW"

        assignments.append(BlockAssignment(
            reference=comp.reference,
            primary_block=primary_block,
            secondary_blocks=secondary,
            roles=list(analysis.roles),
            evidence=list(analysis.evidence),
            confidence=analysis.confidence,
            status=status,
        ))

    return assignments
