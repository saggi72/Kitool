"""Circuit operating principle analyzer (M09.3).

For each functional block or topology, produce a structured explanation with
ten sections: purpose, input, processing, output, power, control, protection,
feedback, dependencies and limitations. Explanations are built from topology
matches, component knowledge and rule results; anything not supported by data
is listed under limitations instead of being invented.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .topology import CONFIRMED, PARTIAL_MATCH, TopologyMatch

# Operating principle templates per topology. Each template describes the
# processing step; the analyzer fills inputs, outputs, power and control from
# the actual match.
_PRINCIPLES: dict[str, str] = {
    "BUCK_CONVERTER": (
        "The controller switches its output pin, driving current through the "
        "inductor to the output capacitor. The feedback divider senses the "
        "output and the controller adjusts the duty cycle to regulate it."
    ),
    "BOOST_CONVERTER": (
        "The controller switches the inductor to ground to store energy, then "
        "releases it through the diode into the output capacitor, producing a "
        "higher output voltage."
    ),
    "BUCK_BOOST_CONVERTER": (
        "The controller switches the inductor and diode network to produce an "
        "output voltage that can be above or below the input."
    ),
    "LDO": (
        "The regulator passes current through a pass element and adjusts it "
        "continuously to hold the output voltage at the set value."
    ),
    "INPUT_PROTECTION": (
        "The fuse limits fault current and the TVS diode clamps transient "
        "overvoltage, protecting downstream circuitry."
    ),
    "REVERSE_POLARITY_PROTECTION": (
        "A series diode blocks current when the input polarity is reversed."
    ),
    "OVERCURRENT_PROTECTION": (
        "A fuse or shunt-based limiter interrupts or limits current above the "
        "designed threshold."
    ),
    "VOLTAGE_DIVIDER": (
        "Two resistors in series scale the input voltage down to a lower "
        "voltage at their midpoint."
    ),
    "CURRENT_SENSING": (
        "A shunt resistor converts load current into a small voltage that a "
        "sense amplifier or ADC measures."
    ),
    "MCU_MINIMUM_SYSTEM": (
        "The MCU runs from its supply rails with a clock source, reset "
        "network, boot configuration and debug interface."
    ),
    "RESET_CIRCUIT": (
        "A pull-up holds the reset line inactive; an external driver or "
        "capacitor pulls it low to reset the MCU."
    ),
    "CLOCK_CIRCUIT": (
        "The crystal provides the reference frequency for the MCU oscillator."
    ),
    "BOOT_CONFIGURATION": (
        "Boot pins select the memory or interface the MCU starts from."
    ),
    "GPIO_INTERFACE": (
        "Bidirectional GPIO pins carry digital signals between the MCU and "
        "other devices."
    ),
    "PWM_OUTPUT": (
        "A timer channel drives a PWM signal used for power or motor control."
    ),
    "ADC_INPUT": (
        "The ADC samples an analog voltage and converts it to a digital value."
    ),
    "DAC_INTERFACE": (
        "The DAC converts a digital value into an analog output voltage."
    ),
    "CAN_TRANSCEIVER": (
        "The transceiver converts the MCU TXD/RXD logic signals to and from "
        "the differential CANH/CANL bus."
    ),
    "LIN_TRANSCEIVER": (
        "The transceiver converts the MCU UART signal to and from the "
        "single-wire LIN bus."
    ),
    "UART_INTERFACE": (
        "TX and RX lines carry asynchronous serial data between two devices."
    ),
    "RS232": (
        "The transceiver converts logic-level UART signals to RS232 voltage "
        "levels."
    ),
    "RS485": (
        "The transceiver drives a differential A/B bus with a direction "
        "control pin."
    ),
    "SPI": (
        "SCK clocks data between MOSI and MISO with a chip-select line."
    ),
    "I2C": (
        "SDA and SCL form a two-wire bus with pull-ups and addressed devices."
    ),
    "AUTOMOTIVE_ETHERNET_PHY": (
        "The PHY converts digital data to and from the Ethernet physical "
        "layer."
    ),
    "LOW_SIDE_MOSFET_DRIVER": (
        "The MOSFET switches a load to ground; the gate is driven above the "
        "source threshold to turn it on."
    ),
    "HIGH_SIDE_MOSFET_DRIVER": (
        "The MOSFET switches a load to the supply rail; the gate is driven "
        "above the supply to turn it on."
    ),
    "HALF_BRIDGE": (
        "High-side and low-side switches drive one output node between the "
        "supply rail and ground."
    ),
    "H_BRIDGE": (
        "Two half-bridges drive a load in both directions."
    ),
    "RELAY_DRIVER": (
        "A transistor or driver energises the relay coil, which switches its "
        "contacts."
    ),
    "SOLENOID_DRIVER": (
        "A switch controls current through a solenoid coil."
    ),
    "LED_DRIVER": (
        "A resistor or driver sets the current through the LED."
    ),
    "OPAMP_BUFFER": (
        "The op-amp output is tied to its inverting input, giving unity gain "
        "and high input impedance."
    ),
    "NON_INVERTING_AMPLIFIER": (
        "The input drives the non-inverting pin; feedback resistors set the "
        "gain above one."
    ),
    "INVERTING_AMPLIFIER": (
        "The input drives the inverting pin through a resistor; feedback sets "
        "the gain and inverts the signal."
    ),
    "ACTIVE_FILTER": (
        "The op-amp with reactive feedback components shapes the frequency "
        "response."
    ),
    "RC_FILTER": (
        "The resistor and capacitor form a low-pass filter that attenuates "
        "high frequencies."
    ),
    "COMPARATOR": (
        "The comparator switches its output based on which input is higher."
    ),
    "SENSOR_SIGNAL_CONDITIONING": (
        "The sensor output is amplified, filtered or buffered before reaching "
        "the ADC or controller."
    ),
}


@dataclass
class OperatingPrinciple:
    subject_id: str
    subject_name: str
    purpose: str = ""
    input: list[str] = field(default_factory=list)
    processing: str = ""
    output: list[str] = field(default_factory=list)
    power: list[str] = field(default_factory=list)
    control: list[str] = field(default_factory=list)
    protection: list[str] = field(default_factory=list)
    feedback: list[str] = field(default_factory=list)
    dependencies: list[str] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)
    evidence_ids: list[str] = field(default_factory=list)
    status: str = "NEEDS_REVIEW"

    def to_dict(self) -> dict:
        return {
            "subject_id": self.subject_id,
            "subject_name": self.subject_name,
            "purpose": self.purpose,
            "input": list(self.input),
            "processing": self.processing,
            "output": list(self.output),
            "power": list(self.power),
            "control": list(self.control),
            "protection": list(self.protection),
            "feedback": list(self.feedback),
            "dependencies": list(self.dependencies),
            "limitations": list(self.limitations),
            "evidence_ids": list(self.evidence_ids),
            "status": self.status,
        }


def _protection_components(ctx, components: list[str]) -> list[str]:
    from ..circuit.helpers import is_diode, is_fuse

    found = []
    for ref in components:
        if is_fuse(ctx, ref) or is_diode(ctx, ref):
            found.append(ref)
    return sorted(found)


def _feedback_components(ctx, components: list[str]) -> list[str]:
    from ..circuit.helpers import FB_PIN_NAMES, is_regulator

    found = []
    for ref in components:
        if is_regulator(ctx, ref) and ctx.nets_with_pin_name(ref, *FB_PIN_NAMES):
            found.append(ref)
    return sorted(found)


def build_operating_principles(
    matches: list[TopologyMatch],
    ctx,
    component_knowledge,
    rule_evaluations,
    evidence_store,
) -> list[OperatingPrinciple]:
    """Build one operating principle per topology match."""
    knowledge_by_ref = {k.reference: k for k in component_knowledge}
    principles: list[OperatingPrinciple] = []

    for match in matches:
        template = _PRINCIPLES.get(match.topology_id, "")
        evidence_id = evidence_store.add(
            kind="RULE",
            source_module="understanding.principle",
            source_object_id=match.topology_id,
            description=f"Topology {match.name} matched with status {match.status}",
            provenance="RULE_INFERRED",
            confidence=match.confidence,
            requires_review=match.status != CONFIRMED,
            data={"components": match.components, "nets": match.nets},
        )

        limitations: list[str] = []
        if match.status == PARTIAL_MATCH:
            limitations.append(
                "Topology only partially matched: "
                + (", ".join(match.missing) if match.missing else "missing elements")
            )
        if not template:
            limitations.append("No operating principle template for this topology.")
        for ref in match.components:
            knowledge = knowledge_by_ref.get(ref)
            if knowledge is None or not knowledge.recommended_operating:
                limitations.append(
                    f"No datasheet operating conditions for {ref}; "
                    "electrical limits not verified."
                )

        power = sorted(set(match.power) | set(match.nets))
        control = sorted(
            ref for ref in match.components
            if knowledge_by_ref.get(ref) and knowledge_by_ref[ref].category
        )

        principles.append(OperatingPrinciple(
            subject_id=match.topology_id,
            subject_name=match.name,
            purpose=f"Implement the {match.name} function.",
            input=sorted(match.inputs),
            processing=template,
            output=sorted(match.outputs),
            power=power,
            control=control,
            protection=_protection_components(ctx, match.components),
            feedback=_feedback_components(ctx, match.components),
            dependencies=sorted(match.supporting),
            limitations=limitations,
            evidence_ids=[evidence_id],
            status="SUGGESTED" if match.status == CONFIRMED and not limitations
            else "NEEDS_REVIEW",
        ))
    return principles


def build_function_principles(
    functions,
    ctx,
    component_knowledge,
    evidence_store,
) -> list[OperatingPrinciple]:
    """Build operating principles for circuit functions without a topology match."""
    knowledge_by_ref = {k.reference: k for k in component_knowledge}
    principles: list[OperatingPrinciple] = []
    for function in functions:
        limitations = []
        for ref in function.main_components:
            knowledge = knowledge_by_ref.get(ref)
            if knowledge is None or not knowledge.recommended_operating:
                limitations.append(
                    f"No datasheet operating conditions for {ref}."
                )
        principles.append(OperatingPrinciple(
            subject_id=function.function_id,
            subject_name=function.function_name,
            purpose=f"Implement the {function.function_name} function.",
            input=list(function.inputs),
            processing="",
            output=list(function.outputs),
            power=list(function.power_requirement),
            dependencies=list(function.dependencies),
            limitations=limitations or ["No topology-level operating principle available."],
            evidence_ids=list(function.evidence_ids),
            status="NEEDS_REVIEW",
        ))
    return principles
