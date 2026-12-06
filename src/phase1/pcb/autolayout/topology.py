"""Power topology recognition for placement (M14.2).

Reuses the M09 topology matchers and adds placement-oriented grouping hints.
A topology is never confirmed without evidence; uncertain cases return
TOPOLOGY_UNCERTAIN.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ...circuit.helpers import CircuitContext
from ...understanding.topology import CONFIRMED, PARTIAL_MATCH, analyze_topologies

TOPOLOGY_UNCERTAIN = "TOPOLOGY_UNCERTAIN"
PARTIALLY_IDENTIFIED = "PARTIALLY_IDENTIFIED"

# Topologies that drive power placement.
_POWER_TOPOLOGIES = {
    "BUCK_CONVERTER", "BOOST_CONVERTER", "BUCK_BOOST_CONVERTER", "LDO",
    "INPUT_PROTECTION", "REVERSE_POLARITY_PROTECTION",
    "OVERCURRENT_PROTECTION", "CURRENT_SENSING",
}

# Topologies that drive control placement.
_CONTROL_TOPOLOGIES = {
    "MCU_MINIMUM_SYSTEM", "CLOCK_CIRCUIT", "RESET_CIRCUIT",
    "BOOT_CONFIGURATION", "DEBUG",
}

# Topologies that drive communication placement.
_COMMUNICATION_TOPOLOGIES = {
    "CAN_TRANSCEIVER", "LIN_TRANSCEIVER", "UART_INTERFACE", "RS232",
    "RS485", "SPI", "I2C", "AUTOMOTIVE_ETHERNET_PHY",
}

# Topologies that drive driver placement.
_DRIVER_TOPOLOGIES = {
    "LOW_SIDE_MOSFET_DRIVER", "HIGH_SIDE_MOSFET_DRIVER", "HALF_BRIDGE",
    "H_BRIDGE", "RELAY_DRIVER", "SOLENOID_DRIVER", "LED_DRIVER",
}


@dataclass
class TopologyFinding:
    topology_id: str
    status: str
    components: list[str] = field(default_factory=list)
    nets: list[str] = field(default_factory=list)
    confidence: float = 0.0
    evidence: list[str] = field(default_factory=list)
    domain: str = ""

    def to_dict(self) -> dict:
        return {
            "topology_id": self.topology_id,
            "status": self.status,
            "components": sorted(self.components),
            "nets": sorted(self.nets),
            "confidence": round(self.confidence, 3),
            "evidence": list(self.evidence),
            "domain": self.domain,
        }


@dataclass
class TopologyAnalysis:
    findings: list[TopologyFinding] = field(default_factory=list)
    power_stages: list[str] = field(default_factory=list)
    control_stages: list[str] = field(default_factory=list)
    communication_stages: list[str] = field(default_factory=list)
    driver_stages: list[str] = field(default_factory=list)
    uncertain: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "finding_count": len(self.findings),
            "power_stages": sorted(self.power_stages),
            "control_stages": sorted(self.control_stages),
            "communication_stages": sorted(self.communication_stages),
            "driver_stages": sorted(self.driver_stages),
            "uncertain": sorted(self.uncertain),
            "findings": [f.to_dict() for f in self.findings],
        }


def analyze_placement_topology(context) -> TopologyAnalysis:
    """Recognize topologies that matter for placement."""
    ctx = CircuitContext(context.data.components, context.data.nets)
    matches = analyze_topologies(ctx)

    analysis = TopologyAnalysis()
    for match in matches:
        finding = TopologyFinding(
            topology_id=match.topology_id,
            status=match.status,
            components=list(match.components),
            nets=list(match.nets),
            confidence=match.confidence,
            evidence=list(match.evidence),
            domain=match.domain,
        )
        analysis.findings.append(finding)

        if match.status == PARTIAL_MATCH:
            analysis.uncertain.append(match.topology_id)
            continue

        if match.topology_id in _POWER_TOPOLOGIES:
            analysis.power_stages.append(match.topology_id)
        elif match.topology_id in _CONTROL_TOPOLOGIES:
            analysis.control_stages.append(match.topology_id)
        elif match.topology_id in _COMMUNICATION_TOPOLOGIES:
            analysis.communication_stages.append(match.topology_id)
        elif match.topology_id in _DRIVER_TOPOLOGIES:
            analysis.driver_stages.append(match.topology_id)

    if not analysis.findings:
        analysis.uncertain.append(TOPOLOGY_UNCERTAIN)

    return analysis


def critical_relationships(context) -> list[dict]:
    """Extract critical electrical relationships for relative placement.

    Only relationships backed by a confirmed topology are returned.
    """
    ctx = CircuitContext(context.data.components, context.data.nets)
    matches = analyze_topologies(ctx)
    relationships: list[dict] = []

    for match in matches:
        if match.status != CONFIRMED:
            continue
        if match.topology_id in {"BUCK_CONVERTER", "BOOST_CONVERTER",
                                 "BUCK_BOOST_CONVERTER"}:
            relationships.append({
                "kind": "SWITCHING_LOOP",
                "topology": match.topology_id,
                "components": list(match.components),
                "nets": list(match.nets),
                "evidence": list(match.evidence),
            })
        elif match.topology_id == "CLOCK_CIRCUIT":
            relationships.append({
                "kind": "CLOCK_LOOP",
                "topology": match.topology_id,
                "components": list(match.components),
                "nets": list(match.nets),
                "evidence": list(match.evidence),
            })
        elif match.topology_id == "CAN_TRANSCEIVER":
            relationships.append({
                "kind": "COMMUNICATION_INTERFACE",
                "topology": match.topology_id,
                "components": list(match.components),
                "nets": list(match.nets),
                "evidence": list(match.evidence),
            })
        elif match.topology_id in {"LOW_SIDE_MOSFET_DRIVER",
                                   "HIGH_SIDE_MOSFET_DRIVER", "HALF_BRIDGE"}:
            relationships.append({
                "kind": "GATE_DRIVE_PATH",
                "topology": match.topology_id,
                "components": list(match.components),
                "nets": list(match.nets),
                "evidence": list(match.evidence),
            })

    return relationships
