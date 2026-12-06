"""Component role classification (M14.2).

Roles come from circuit predicates, pin structure, functional blocks and
circuit roles. A reference prefix alone is never enough. Every role carries a
confidence and evidence; unknown components get UNKNOWN_ROLE.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ...circuit.helpers import (
    CircuitContext,
    is_adc,
    is_bjt,
    is_capacitor,
    is_comparator,
    is_connector,
    is_crystal,
    is_current_sense,
    is_dac,
    is_diode,
    is_eth_phy,
    is_fet,
    is_fuse,
    is_gate_driver,
    is_h_bridge,
    is_half_bridge,
    is_i2c_device,
    is_inductor,
    is_led,
    is_lin_device,
    is_mcu,
    is_opamp,
    is_regulator,
    is_relay,
    is_resistor,
    is_rs485_device,
    is_sensor,
    is_spi_device,
    is_transceiver,
)

# Roles.
POWER_INPUT = "POWER_INPUT"
POWER_PROTECTION = "POWER_PROTECTION"
POWER_CONVERSION = "POWER_CONVERSION"
POWER_DISTRIBUTION = "POWER_DISTRIBUTION"
MCU = "MCU"
CLOCK = "CLOCK"
RESET = "RESET"
COMMUNICATION = "COMMUNICATION"
ANALOG_FRONTEND = "ANALOG_FRONTEND"
SENSOR_INTERFACE = "SENSOR_INTERFACE"
GATE_DRIVER = "GATE_DRIVER"
ACTUATOR_DRIVER = "ACTUATOR_DRIVER"
CONNECTOR = "CONNECTOR"
DEBUG = "DEBUG"
PROGRAMMING = "PROGRAMMING"
PASSIVE = "PASSIVE"
TEST_POINT = "TEST_POINT"
UNKNOWN_ROLE = "UNKNOWN_ROLE"

ROLES = {
    POWER_INPUT, POWER_PROTECTION, POWER_CONVERSION, POWER_DISTRIBUTION,
    MCU, CLOCK, RESET, COMMUNICATION, ANALOG_FRONTEND, SENSOR_INTERFACE,
    GATE_DRIVER, ACTUATOR_DRIVER, CONNECTOR, DEBUG, PROGRAMMING,
    PASSIVE, TEST_POINT, UNKNOWN_ROLE,
}

# Circuit role (M03) -> placement role.
_CIRCUIT_ROLE_MAP = {
    "POWER_INPUT": POWER_INPUT,
    "POWER_CONVERSION": POWER_CONVERSION,
    "POWER_DISTRIBUTION": POWER_DISTRIBUTION,
    "DECOUPLING": POWER_DISTRIBUTION,
    "PROTECTION_FUSE": POWER_PROTECTION,
    "PROTECTION_TVS": POWER_PROTECTION,
    "PROTECTION_REVERSE_POLARITY": POWER_PROTECTION,
    "MCU": MCU,
    "CLOCK": CLOCK,
    "RESET": RESET,
    "BOOT": PROGRAMMING,
    "DEBUG": DEBUG,
    "COMMUNICATION_CAN": COMMUNICATION,
    "COMMUNICATION_UART": COMMUNICATION,
    "COMMUNICATION_USB": COMMUNICATION,
    "COMMUNICATION_RS485": COMMUNICATION,
    "COMMUNICATION_ETHERNET": COMMUNICATION,
    "SENSOR": SENSOR_INTERFACE,
    "SIGNAL_CONDITIONING": ANALOG_FRONTEND,
    "ACTUATOR_DRIVER": ACTUATOR_DRIVER,
    "GATE_NETWORK": GATE_DRIVER,
    "CONNECTOR": CONNECTOR,
}


@dataclass
class RoleClassification:
    reference: str
    role: str = UNKNOWN_ROLE
    confidence: float = 0.0
    evidence: list[str] = field(default_factory=list)
    secondary_roles: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "reference": self.reference,
            "role": self.role,
            "confidence": round(self.confidence, 3),
            "evidence": list(self.evidence),
            "secondary_roles": list(self.secondary_roles),
        }


def _predicate_role(ctx: CircuitContext, ref: str) -> tuple[str, list[str]]:
    """Classify a component from structural predicates."""
    evidence: list[str] = []

    if is_connector(ctx, ref):
        return CONNECTOR, ["passive connector structure"]
    if is_mcu(ctx, ref):
        return MCU, ["MCU family text or dense bidirectional pin structure"]
    if is_gate_driver(ctx, ref):
        return GATE_DRIVER, ["gate driver pin structure"]
    if is_half_bridge(ctx, ref) or is_h_bridge(ctx, ref):
        return ACTUATOR_DRIVER, ["bridge driver pin structure"]
    if is_regulator(ctx, ref):
        return POWER_CONVERSION, ["regulator pin structure"]
    if is_transceiver(ctx, ref):
        return COMMUNICATION, ["transceiver pin structure"]
    if is_eth_phy(ctx, ref):
        return COMMUNICATION, ["Ethernet PHY structure"]
    if is_rs485_device(ctx, ref):
        return COMMUNICATION, ["RS485 structure"]
    if is_lin_device(ctx, ref):
        return COMMUNICATION, ["LIN structure"]
    if is_spi_device(ctx, ref):
        return COMMUNICATION, ["SPI pin structure"]
    if is_i2c_device(ctx, ref):
        return COMMUNICATION, ["I2C pin structure"]
    if is_opamp(ctx, ref) or is_comparator(ctx, ref):
        return ANALOG_FRONTEND, ["op-amp or comparator structure"]
    if is_adc(ctx, ref) or is_dac(ctx, ref):
        return ANALOG_FRONTEND, ["ADC or DAC structure"]
    if is_sensor(ctx, ref):
        return SENSOR_INTERFACE, ["sensor text"]
    if is_fet(ctx, ref) or is_bjt(ctx, ref):
        return ACTUATOR_DRIVER, ["transistor structure"]
    if is_relay(ctx, ref) or is_led(ctx, ref):
        return ACTUATOR_DRIVER, ["relay or LED load"]
    if is_fuse(ctx, ref):
        return POWER_PROTECTION, ["fuse structure"]
    if is_diode(ctx, ref):
        return POWER_PROTECTION, ["diode structure"]
    if is_crystal(ctx, ref):
        return CLOCK, ["crystal structure"]
    if is_current_sense(ctx, ref):
        return POWER_DISTRIBUTION, ["current sense shunt"]
    if is_inductor(ctx, ref):
        return POWER_CONVERSION, ["inductor structure"]
    if is_capacitor(ctx, ref) or is_resistor(ctx, ref):
        return PASSIVE, ["two-pin passive"]
    return UNKNOWN_ROLE, evidence


def classify_role(
    ctx: CircuitContext,
    ref: str,
    circuit_roles: list[str] | None = None,
    functional_blocks: list[str] | None = None,
) -> RoleClassification:
    """Classify one component into a placement role."""
    classification = RoleClassification(reference=ref)

    # 1. Circuit roles from M03 carry the strongest functional meaning.
    for role in circuit_roles or []:
        mapped = _CIRCUIT_ROLE_MAP.get(role)
        if mapped is None:
            continue
        if classification.role == UNKNOWN_ROLE:
            classification.role = mapped
            classification.confidence = 0.8
            classification.evidence.append(f"circuit role {role}")
        elif mapped != classification.role:
            classification.secondary_roles.append(mapped)
            classification.evidence.append(f"secondary circuit role {role}")

    # 2. Functional blocks refine the role.
    for block in functional_blocks or []:
        mapped = _CIRCUIT_ROLE_MAP.get(block)
        if mapped and mapped != classification.role:
            if classification.role == UNKNOWN_ROLE:
                classification.role = mapped
                classification.confidence = 0.7
                classification.evidence.append(f"functional block {block}")
            elif mapped not in classification.secondary_roles:
                classification.secondary_roles.append(mapped)

    # 3. Structural predicates fill the gaps.
    if classification.role == UNKNOWN_ROLE:
        role, evidence = _predicate_role(ctx, ref)
        if role != UNKNOWN_ROLE:
            classification.role = role
            classification.confidence = 0.6
            classification.evidence.extend(evidence)

    if classification.role == UNKNOWN_ROLE:
        classification.evidence.append("no role evidence")

    return classification


def classify_all(context) -> list[RoleClassification]:
    """Classify every component in a pipeline context."""
    ctx = CircuitContext(context.data.components, context.data.nets)

    circuit_roles: dict[str, list[str]] = {}
    if context.topology is not None:
        for analysis in context.topology.component_analysis:
            circuit_roles[analysis.reference] = list(analysis.roles)

    blocks_by_ref: dict[str, list[str]] = {}
    for block in (context.functional_blocks or {}).get("blocks", []):
        for ref in block.get("components", []):
            blocks_by_ref.setdefault(ref, []).append(block["block_id"])

    return [
        classify_role(
            ctx,
            comp.reference,
            circuit_roles.get(comp.reference),
            blocks_by_ref.get(comp.reference),
        )
        for comp in context.data.components
    ]
