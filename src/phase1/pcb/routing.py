"""Routing requirement preparation (M12.7).

Classifies nets and prepares routing priorities and track constraints. Track
widths and impedances are only reported when a source provides them; otherwise
they are UNDEFINED.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..circuit.helpers import CircuitContext

# Net classes.
NC_POWER = "POWER"
NC_GROUND = "GROUND"
NC_ANALOG = "ANALOG"
NC_DIGITAL = "DIGITAL"
NC_CLOCK = "CLOCK"
NC_COMMUNICATION = "COMMUNICATION"
NC_HIGH_CURRENT = "HIGH_CURRENT"
NC_DIFFERENTIAL = "DIFFERENTIAL"
NC_SENSITIVE = "SENSITIVE"
NC_SWITCHING = "SWITCHING"
NC_GENERAL = "GENERAL"

UNDEFINED = "UNDEFINED"

# Routing priority: lower number is routed first.
_PRIORITY_BY_CLASS = {
    NC_SWITCHING: 1,
    NC_HIGH_CURRENT: 2,
    NC_POWER: 3,
    NC_DIFFERENTIAL: 4,
    NC_CLOCK: 5,
    NC_SENSITIVE: 6,
    NC_ANALOG: 7,
    NC_COMMUNICATION: 8,
    NC_GROUND: 9,
    NC_DIGITAL: 10,
    NC_GENERAL: 11,
}

_CLOCK_HINTS = ("CLK", "CLOCK", "OSC", "XTAL", "MCLK", "SCLK")
_DIFF_HINTS = ("D+", "D-", "CANH", "CANL", "TX+", "TX-", "RX+", "RX-",
               "USB_DP", "USB_DM", "DP", "DM")
_COMM_HINTS = ("TX", "RX", "TXD", "RXD", "SDA", "SCL", "MOSI", "MISO",
               "CAN", "LIN", "UART", "SPI", "I2C")


@dataclass
class NetClass:
    net: str
    classification: str = NC_GENERAL
    evidence: list[str] = field(default_factory=list)
    confidence: float = 0.0
    review_status: str = "NEEDS_REVIEW"

    def to_dict(self) -> dict:
        return {
            "net": self.net,
            "classification": self.classification,
            "evidence": list(self.evidence),
            "confidence": round(self.confidence, 3),
            "review_status": self.review_status,
        }


@dataclass
class RoutingRequirement:
    net: str
    classification: str = NC_GENERAL
    priority: int = 11
    min_width_mm: float | None = None
    preferred_width_mm: float | None = None
    max_width_mm: float | None = None
    clearance_mm: float | None = None
    via_restriction: str = ""
    layer_preference: list[str] = field(default_factory=list)
    length_matching: str = ""
    differential_impedance_ohm: float | None = None
    net_class_name: str = ""
    source: str = ""
    status: str = UNDEFINED

    def to_dict(self) -> dict:
        return {
            "net": self.net,
            "classification": self.classification,
            "priority": self.priority,
            "min_width_mm": self.min_width_mm,
            "preferred_width_mm": self.preferred_width_mm,
            "max_width_mm": self.max_width_mm,
            "clearance_mm": self.clearance_mm,
            "via_restriction": self.via_restriction,
            "layer_preference": list(self.layer_preference),
            "length_matching": self.length_matching,
            "differential_impedance_ohm": self.differential_impedance_ohm,
            "net_class_name": self.net_class_name,
            "source": self.source,
            "status": self.status,
        }


@dataclass
class RoutingRelationship:
    net: str
    source_component: str
    source_pin: str
    target_component: str
    target_pin: str
    priority: int = 11
    preferred_corridor: str = ""
    zones: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "net": self.net,
            "source_component": self.source_component,
            "source_pin": self.source_pin,
            "target_component": self.target_component,
            "target_pin": self.target_pin,
            "priority": self.priority,
            "preferred_corridor": self.preferred_corridor,
            "zones": list(self.zones),
        }


def classify_net(ctx: CircuitContext, net_name: str) -> NetClass:
    """Classify one net from connectivity and naming evidence."""
    evidence: list[str] = []
    upper = net_name.upper()

    if ctx.is_ground_net(net_name):
        return NetClass(net_name, NC_GROUND, ["ground net"], 0.9, "SUGGESTED")
    if ctx.is_power_net(net_name):
        return NetClass(net_name, NC_POWER, ["power net"], 0.9, "SUGGESTED")

    # Switching node: connected to a regulator switching pin.
    for ref, pin_num in ctx.net_members.get(net_name, []):
        pin = ctx.pin(ref, pin_num)
        if pin is None:
            continue
        pin_name = (pin.name or pin.pin_function or "").upper()
        if pin_name in {"SW", "PH", "LX", "SWITCH"}:
            return NetClass(
                net_name, NC_SWITCHING,
                [f"{ref}.{pin_num} is a switching pin"], 0.85, "SUGGESTED",
            )

    if any(hint in upper for hint in _DIFF_HINTS):
        return NetClass(net_name, NC_DIFFERENTIAL,
                        ["differential pair naming"], 0.6, "NEEDS_REVIEW")
    if any(hint in upper for hint in _CLOCK_HINTS):
        return NetClass(net_name, NC_CLOCK,
                        ["clock naming"], 0.6, "NEEDS_REVIEW")
    if any(hint in upper for hint in _COMM_HINTS):
        return NetClass(net_name, NC_COMMUNICATION,
                        ["communication naming"], 0.6, "NEEDS_REVIEW")

    # Analog: connected to an ADC input pin.
    for ref, pin_num in ctx.net_members.get(net_name, []):
        pin = ctx.pin(ref, pin_num)
        if pin is None:
            continue
        pin_name = (pin.name or pin.pin_function or "").upper()
        if pin_name.startswith("AIN") or pin_name.startswith("ADC"):
            return NetClass(net_name, NC_ANALOG,
                            [f"{ref}.{pin_num} is an ADC input"], 0.7, "SUGGESTED")

    # Digital: driven by a bidirectional or output pin.
    for ref, pin_num in ctx.net_members.get(net_name, []):
        pin = ctx.pin(ref, pin_num)
        if pin is None:
            continue
        if pin.electrical_type.strip().lower() in {"output", "bidirectional"}:
            return NetClass(net_name, NC_DIGITAL,
                            [f"{ref}.{pin_num} is a digital driver"], 0.5,
                            "NEEDS_REVIEW")

    return NetClass(net_name, NC_GENERAL, ["no classification evidence"], 0.0,
                    "NEEDS_REVIEW")


def build_routing_requirements(context, pcb_project) -> dict:
    """Build net classes, routing requirements and relationships."""
    ctx = CircuitContext(context.data.components, context.data.nets)

    # Net class defaults from the PCB project.
    netclass_by_name = {
        nc.get("name", ""): nc for nc in (pcb_project.net_classes or [])
    }
    default_class = netclass_by_name.get("Default", {})

    classes: list[NetClass] = []
    requirements: list[RoutingRequirement] = []
    relationships: list[RoutingRelationship] = []

    for net in context.data.nets:
        net_class = classify_net(ctx, net.name)
        classes.append(net_class)

        requirement = RoutingRequirement(
            net=net.name,
            classification=net_class.classification,
            priority=_PRIORITY_BY_CLASS.get(net_class.classification, 11),
            net_class_name="Default" if default_class else "",
            source="kicad_netclass" if default_class else "",
        )
        if default_class:
            requirement.min_width_mm = default_class.get("track_width_mm")
            requirement.preferred_width_mm = default_class.get("track_width_mm")
            requirement.clearance_mm = default_class.get("clearance_mm")
            requirement.status = "DEFINED"
        else:
            requirement.status = UNDEFINED
        requirements.append(requirement)

        # Relationships: first two members of the net.
        members = ctx.net_members.get(net.name, [])
        if len(members) >= 2:
            (src_ref, src_pin), (dst_ref, dst_pin) = members[0], members[1]
            relationships.append(RoutingRelationship(
                net=net.name,
                source_component=src_ref,
                source_pin=src_pin,
                target_component=dst_ref,
                target_pin=dst_pin,
                priority=requirement.priority,
            ))

    return {
        "schema_version": 1,
        "net_classes": [c.to_dict() for c in classes],
        "requirements": [r.to_dict() for r in requirements],
        "relationships": [r.to_dict() for r in relationships],
        "undefined_count": sum(1 for r in requirements if r.status == UNDEFINED),
    }
