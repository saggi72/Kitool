"""Functional placement zones (M12.3).

Maps functional blocks and circuit roles to PCB placement zones. A component
has one primary zone and may have secondary zones. Zone assignment always
carries evidence.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

from .component_model import (
    CROSS_ZONE_COMPONENT,
    PRIMARY_ZONE,
    SECONDARY_ZONE,
    SHARED_COMPONENT,
    ZONE_NEEDS_REVIEW,
)

# Default zones.
POWER_INPUT = "POWER_INPUT"
POWER_CONVERSION = "POWER_CONVERSION"
POWER_DISTRIBUTION = "POWER_DISTRIBUTION"
MCU_CONTROL = "MCU_CONTROL"
COMMUNICATION = "COMMUNICATION"
ANALOG_SENSOR = "ANALOG_SENSOR"
DRIVER_ACTUATOR = "DRIVER_ACTUATOR"
PROTECTION = "PROTECTION"
DEBUG_PROGRAMMING = "DEBUG_PROGRAMMING"
CONNECTOR_INTERFACE = "CONNECTOR_INTERFACE"

DEFAULT_ZONES: dict[str, dict] = {
    POWER_INPUT: {"name": "Power Input", "priority": 1},
    POWER_CONVERSION: {"name": "Power Conversion", "priority": 2},
    POWER_DISTRIBUTION: {"name": "Power Distribution", "priority": 3},
    MCU_CONTROL: {"name": "MCU / Central Control", "priority": 4},
    COMMUNICATION: {"name": "Communication", "priority": 5},
    ANALOG_SENSOR: {"name": "Analog / Sensor", "priority": 6},
    DRIVER_ACTUATOR: {"name": "Driver / Actuator", "priority": 7},
    PROTECTION: {"name": "Protection", "priority": 8},
    DEBUG_PROGRAMMING: {"name": "Debug / Programming", "priority": 9},
    CONNECTOR_INTERFACE: {"name": "Connector / Interface", "priority": 10},
}

# Functional block -> zone.
_BLOCK_TO_ZONE = {
    "POWER_INPUT": POWER_INPUT,
    "INPUT_PROTECTION": PROTECTION,
    "DC_DC_CONVERTER": POWER_CONVERSION,
    "POWER_DISTRIBUTION": POWER_DISTRIBUTION,
    "OUTPUT_CONNECTOR": CONNECTOR_INTERFACE,
    "MCU": MCU_CONTROL,
    "CLOCK_RESET": MCU_CONTROL,
    "DEBUG": DEBUG_PROGRAMMING,
    "CAN": COMMUNICATION,
    "LIN": COMMUNICATION,
    "UART": COMMUNICATION,
    "USB": COMMUNICATION,
    "RS485": COMMUNICATION,
    "ETHERNET": COMMUNICATION,
    "SENSOR": ANALOG_SENSOR,
    "SIGNAL_CONDITIONING": ANALOG_SENSOR,
    "ACTUATOR_DRIVER": DRIVER_ACTUATOR,
    "PROTECTION": PROTECTION,
    "GROUND_REFERENCE": POWER_DISTRIBUTION,
}

# Circuit role -> zone.
_ROLE_TO_ZONE = {
    "POWER_INPUT": POWER_INPUT,
    "POWER_CONVERSION": POWER_CONVERSION,
    "POWER_OUTPUT": CONNECTOR_INTERFACE,
    "POWER_DISTRIBUTION": POWER_DISTRIBUTION,
    "DECOUPLING": POWER_DISTRIBUTION,
    "PROTECTION_FUSE": PROTECTION,
    "PROTECTION_TVS": PROTECTION,
    "PROTECTION_REVERSE_POLARITY": PROTECTION,
    "MCU": MCU_CONTROL,
    "CLOCK": MCU_CONTROL,
    "RESET": MCU_CONTROL,
    "BOOT": MCU_CONTROL,
    "DEBUG": DEBUG_PROGRAMMING,
    "COMMUNICATION_CAN": COMMUNICATION,
    "COMMUNICATION_UART": COMMUNICATION,
    "COMMUNICATION_USB": COMMUNICATION,
    "COMMUNICATION_RS485": COMMUNICATION,
    "COMMUNICATION_ETHERNET": COMMUNICATION,
    "SENSOR": ANALOG_SENSOR,
    "SIGNAL_CONDITIONING": ANALOG_SENSOR,
    "ACTUATOR_DRIVER": DRIVER_ACTUATOR,
    "GATE_NETWORK": DRIVER_ACTUATOR,
    "FEEDBACK_NETWORK": POWER_CONVERSION,
    "CONNECTOR": CONNECTOR_INTERFACE,
}

# Roles that describe the component itself. These outrank context roles such
# as DECOUPLING, which are attached to a component because of its neighbours.
_SELF_ROLES = {
    "MCU", "POWER_CONVERSION", "POWER_INPUT", "POWER_OUTPUT",
    "PROTECTION_FUSE", "PROTECTION_TVS", "PROTECTION_REVERSE_POLARITY",
    "COMMUNICATION_CAN", "COMMUNICATION_UART", "COMMUNICATION_USB",
    "COMMUNICATION_RS485", "COMMUNICATION_ETHERNET", "SENSOR",
    "SIGNAL_CONDITIONING", "ACTUATOR_DRIVER", "CLOCK", "RESET", "BOOT",
    "DEBUG", "CONNECTOR",
}


class ZoneConfigError(ValueError):
    pass


@dataclass
class FunctionalZone:
    zone_id: str
    name: str
    priority: int = 10
    components: list[str] = field(default_factory=list)
    preferred_location: str = ""
    allowed_region: str = ""
    dependencies: list[str] = field(default_factory=list)
    adjacency: list[str] = field(default_factory=list)
    separation: list[str] = field(default_factory=list)
    keepout: bool = False
    evidence: list[str] = field(default_factory=list)
    confidence: float = 0.0
    user_override: bool = False

    def to_dict(self) -> dict:
        return {
            "zone_id": self.zone_id,
            "name": self.name,
            "priority": self.priority,
            "components": sorted(self.components),
            "preferred_location": self.preferred_location,
            "allowed_region": self.allowed_region,
            "dependencies": sorted(self.dependencies),
            "adjacency": sorted(self.adjacency),
            "separation": sorted(self.separation),
            "keepout": self.keepout,
            "evidence": list(self.evidence),
            "confidence": round(self.confidence, 3),
            "user_override": self.user_override,
        }


def load_zone_config(path: Path | None) -> dict[str, dict]:
    """Load zone definitions from YAML, falling back to defaults."""
    if path is None or not Path(path).is_file():
        return dict(DEFAULT_ZONES)
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    if data.get("schema_version") != 1:
        raise ZoneConfigError("Zone config must declare schema_version: 1.")
    zones = {}
    for entry in data.get("zones", []):
        zone_id = str(entry.get("id", "")).strip()
        if not zone_id:
            raise ZoneConfigError("Zone entry without id.")
        zones[zone_id] = {
            "name": str(entry.get("name", zone_id)),
            "priority": int(entry.get("priority", 10)),
        }
    return zones or dict(DEFAULT_ZONES)


def assign_zones(pcb_components, context) -> list[FunctionalZone]:
    """Assign every PCB component to a primary zone with evidence."""
    # Blocks per component from M05.
    blocks_by_ref: dict[str, list[str]] = {}
    for block in (context.functional_blocks or {}).get("blocks", []):
        for ref in block.get("components", []):
            blocks_by_ref.setdefault(ref, []).append(block["block_id"])

    # Roles per component from M03.
    roles_by_ref: dict[str, list[str]] = {}
    if context.topology is not None:
        for analysis in context.topology.component_analysis:
            roles_by_ref[analysis.reference] = list(analysis.roles)

    zones: dict[str, FunctionalZone] = {
        zone_id: FunctionalZone(
            zone_id=zone_id,
            name=info["name"],
            priority=info["priority"],
        )
        for zone_id, info in DEFAULT_ZONES.items()
    }

    for comp in pcb_components:
        ref = comp.reference
        candidate_zones: list[tuple[str, str]] = []

        for block in blocks_by_ref.get(ref, []):
            zone = _BLOCK_TO_ZONE.get(block)
            if zone:
                candidate_zones.append((zone, f"functional block {block}"))

        for role in roles_by_ref.get(ref, []):
            zone = _ROLE_TO_ZONE.get(role)
            if zone:
                candidate_zones.append((zone, f"circuit role {role}"))

        if not candidate_zones:
            comp.preferred_zone = ""
            comp.zone_role = ZONE_NEEDS_REVIEW
            comp.evidence.append("No functional block or role maps to a zone")
            continue

        # Primary zone: self roles outrank context roles, then priority.
        unique_zones = {zone for zone, _ in candidate_zones}
        self_zones = {
            _ROLE_TO_ZONE[role] for role in roles_by_ref.get(ref, [])
            if role in _SELF_ROLES and role in _ROLE_TO_ZONE
        }
        pool = self_zones or unique_zones
        primary = min(pool, key=lambda z: DEFAULT_ZONES[z]["priority"])
        comp.preferred_zone = primary
        comp.allowed_zones = sorted(unique_zones)

        if len(unique_zones) == 1:
            comp.zone_role = PRIMARY_ZONE
        elif len(unique_zones) == 2:
            comp.zone_role = SECONDARY_ZONE
        elif len(unique_zones) >= 3:
            comp.zone_role = SHARED_COMPONENT

        for zone, reason in candidate_zones:
            zones[zone].components.append(ref)
            zones[zone].evidence.append(f"{ref}: {reason}")
            zones[zone].confidence = max(zones[zone].confidence, 0.7)
            comp.evidence.append(f"zone {zone} from {reason}")

    # Zone dependencies from block dependencies.
    for block in (context.functional_blocks or {}).get("blocks", []):
        zone = _BLOCK_TO_ZONE.get(block.get("block_id", ""))
        if zone is None:
            continue
        for dep in block.get("dependencies", []):
            dep_zone = _BLOCK_TO_ZONE.get(dep)
            if dep_zone and dep_zone != zone:
                if dep_zone not in zones[zone].dependencies:
                    zones[zone].dependencies.append(dep_zone)

    # Analog and switching zones should be separated.
    if zones[ANALOG_SENSOR].components and zones[POWER_CONVERSION].components:
        zones[ANALOG_SENSOR].separation.append(POWER_CONVERSION)
        zones[POWER_CONVERSION].separation.append(ANALOG_SENSOR)

    return [z for z in zones.values() if z.components]
