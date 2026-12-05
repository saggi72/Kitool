"""Topology understanding (M09.2).

Matches the circuit against 39 supported topologies. Each matcher returns a
match with the components, pins, nets, inputs, outputs, power and evidence it
found. A topology that only partially matches returns PARTIAL_MATCH instead of
a confident confirmation.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..circuit.helpers import (
    ADC_PIN_NAMES,
    CAN_PIN_NAMES,
    CLOCK_PIN_NAMES,
    DAC_PIN_NAMES,
    DEBUG_PIN_NAMES,
    FB_PIN_NAMES,
    GATE_DRIVER_PIN_NAMES,
    I2C_PIN_NAMES,
    LIN_PIN_NAMES,
    OUTPUT_PIN_NAMES,
    RESET_PIN_NAMES,
    RS485_PIN_NAMES,
    SPI_PIN_NAMES,
    SWITCH_PIN_NAMES,
    UART_PIN_NAMES,
    USB_PIN_NAMES,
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
    is_voltage_divider,
)

CONFIRMED = "CONFIRMED"
PARTIAL_MATCH = "PARTIAL_MATCH"
NOT_MATCHED = "NOT_MATCHED"

# The 39 supported topologies, grouped by domain.
TOPOLOGY_CATALOG: dict[str, dict] = {
    # Power electronics
    "BUCK_CONVERTER": {"name": "Buck Converter", "domain": "POWER"},
    "BOOST_CONVERTER": {"name": "Boost Converter", "domain": "POWER"},
    "BUCK_BOOST_CONVERTER": {"name": "Buck-Boost Converter", "domain": "POWER"},
    "LDO": {"name": "LDO", "domain": "POWER"},
    "INPUT_PROTECTION": {"name": "Input Protection", "domain": "POWER"},
    "REVERSE_POLARITY_PROTECTION": {"name": "Reverse Polarity Protection", "domain": "POWER"},
    "OVERCURRENT_PROTECTION": {"name": "Overcurrent Protection", "domain": "POWER"},
    "VOLTAGE_DIVIDER": {"name": "Voltage Divider", "domain": "POWER"},
    "CURRENT_SENSING": {"name": "Current Sensing", "domain": "POWER"},
    # Control electronics
    "MCU_MINIMUM_SYSTEM": {"name": "MCU Minimum System", "domain": "CONTROL"},
    "RESET_CIRCUIT": {"name": "Reset Circuit", "domain": "CONTROL"},
    "CLOCK_CIRCUIT": {"name": "Clock Circuit", "domain": "CONTROL"},
    "BOOT_CONFIGURATION": {"name": "Boot Configuration", "domain": "CONTROL"},
    "GPIO_INTERFACE": {"name": "GPIO Interface", "domain": "CONTROL"},
    "PWM_OUTPUT": {"name": "PWM Output", "domain": "CONTROL"},
    "ADC_INPUT": {"name": "ADC Input", "domain": "CONTROL"},
    "DAC_INTERFACE": {"name": "DAC Interface", "domain": "CONTROL"},
    # Communication
    "CAN_TRANSCEIVER": {"name": "CAN Transceiver", "domain": "COMMUNICATION"},
    "LIN_TRANSCEIVER": {"name": "LIN Transceiver", "domain": "COMMUNICATION"},
    "UART_INTERFACE": {"name": "UART Interface", "domain": "COMMUNICATION"},
    "RS232": {"name": "RS232", "domain": "COMMUNICATION"},
    "RS485": {"name": "RS485", "domain": "COMMUNICATION"},
    "SPI": {"name": "SPI", "domain": "COMMUNICATION"},
    "I2C": {"name": "I2C", "domain": "COMMUNICATION"},
    "AUTOMOTIVE_ETHERNET_PHY": {"name": "Automotive Ethernet PHY", "domain": "COMMUNICATION"},
    # Driver
    "LOW_SIDE_MOSFET_DRIVER": {"name": "Low-side MOSFET Driver", "domain": "DRIVER"},
    "HIGH_SIDE_MOSFET_DRIVER": {"name": "High-side MOSFET Driver", "domain": "DRIVER"},
    "HALF_BRIDGE": {"name": "Half-Bridge", "domain": "DRIVER"},
    "H_BRIDGE": {"name": "H-Bridge", "domain": "DRIVER"},
    "RELAY_DRIVER": {"name": "Relay Driver", "domain": "DRIVER"},
    "SOLENOID_DRIVER": {"name": "Solenoid Driver", "domain": "DRIVER"},
    "LED_DRIVER": {"name": "LED Driver", "domain": "DRIVER"},
    # Analog
    "OPAMP_BUFFER": {"name": "Op-Amp Buffer", "domain": "ANALOG"},
    "NON_INVERTING_AMPLIFIER": {"name": "Non-inverting Amplifier", "domain": "ANALOG"},
    "INVERTING_AMPLIFIER": {"name": "Inverting Amplifier", "domain": "ANALOG"},
    "ACTIVE_FILTER": {"name": "Active Filter", "domain": "ANALOG"},
    "RC_FILTER": {"name": "RC Filter", "domain": "ANALOG"},
    "COMPARATOR": {"name": "Comparator", "domain": "ANALOG"},
    "SENSOR_SIGNAL_CONDITIONING": {"name": "Sensor Signal Conditioning", "domain": "ANALOG"},
}


@dataclass
class TopologyMatch:
    topology_id: str
    name: str
    domain: str
    status: str
    components: list[str] = field(default_factory=list)
    pins: list[str] = field(default_factory=list)
    nets: list[str] = field(default_factory=list)
    inputs: list[str] = field(default_factory=list)
    outputs: list[str] = field(default_factory=list)
    power: list[str] = field(default_factory=list)
    signal_path: list[str] = field(default_factory=list)
    supporting: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    evidence: list[str] = field(default_factory=list)
    confidence: float = 0.0

    def to_dict(self) -> dict:
        return {
            "topology_id": self.topology_id,
            "name": self.name,
            "domain": self.domain,
            "status": self.status,
            "components": list(self.components),
            "pins": list(self.pins),
            "nets": list(self.nets),
            "inputs": list(self.inputs),
            "outputs": list(self.outputs),
            "power": list(self.power),
            "signal_path": list(self.signal_path),
            "supporting": list(self.supporting),
            "missing": list(self.missing),
            "evidence": list(self.evidence),
            "confidence": round(self.confidence, 3),
        }


def _match(
    topology_id: str,
    status: str,
    components: list[str],
    evidence: list[str],
    confidence: float,
    **kwargs,
) -> TopologyMatch:
    catalog = TOPOLOGY_CATALOG[topology_id]
    return TopologyMatch(
        topology_id=topology_id,
        name=catalog["name"],
        domain=catalog["domain"],
        status=status,
        components=components,
        evidence=evidence,
        confidence=confidence,
        **kwargs,
    )


def _match_nets(
    topology_id: str,
    status: str,
    components: list[str],
    nets: list[str],
    evidence: list[str],
    confidence: float,
    **kwargs,
) -> TopologyMatch:
    """Variant used by matchers that pass nets positionally."""
    kwargs.pop("nets", None)
    return _match(
        topology_id, status, components, evidence, confidence,
        nets=sorted(nets), **kwargs,
    )


def _other_pin_net(ctx: CircuitContext, ref: str, net: str) -> str | None:
    comp = ctx.by_ref.get(ref)
    if comp is None:
        return None
    for p in comp.pins:
        if ctx.pin_net.get((ref, p.number)) != net:
            return ctx.pin_net.get((ref, p.number))
    return None


# --- power topologies -----------------------------------------------------

def _buck_boost(ctx: CircuitContext) -> list[TopologyMatch]:
    matches = []
    for comp in ctx.components:
        ref = comp.reference
        if not is_regulator(ctx, ref):
            continue
        switch_nets = ctx.nets_with_pin_name(ref, *SWITCH_PIN_NAMES)
        if not switch_nets:
            continue
        inductors = [
            other for net in switch_nets for other in ctx.refs_on(net)
            if other != ref and is_inductor(ctx, other)
        ]
        diodes = [
            other for net in switch_nets for other in ctx.refs_on(net)
            if other != ref and is_diode(ctx, other)
        ]
        out_nets = ctx.nets_with_pin_name(ref, *OUTPUT_PIN_NAMES)
        if inductors and diodes and not out_nets:
            matches.append(_match(
                "BUCK_BOOST_CONVERTER", CONFIRMED, [ref, *inductors, *diodes],
                [f"{ref} switching pin with inductor {', '.join(inductors)} "
                 f"and diode {', '.join(diodes)}"], 0.75,
                nets=sorted(switch_nets), power=sorted(ctx.ref_nets.get(ref, set())),
            ))
    return matches


def _ldo(ctx: CircuitContext) -> list[TopologyMatch]:
    matches = []
    for comp in ctx.components:
        ref = comp.reference
        if not is_regulator(ctx, ref):
            continue
        out_nets = ctx.nets_with_pin_name(ref, *OUTPUT_PIN_NAMES)
        switch_nets = ctx.nets_with_pin_name(ref, *SWITCH_PIN_NAMES)
        if out_nets and not switch_nets:
            matches.append(_match(
                "LDO", CONFIRMED, [ref],
                [f"{ref} has output pin(s) on {', '.join(sorted(out_nets))} "
                 "and no switching pin"], 0.8,
                nets=sorted(out_nets), outputs=sorted(out_nets),
            ))
    return matches


def _input_protection(ctx: CircuitContext) -> list[TopologyMatch]:
    matches = []
    power_nets = ctx.power_nets()
    ground_nets = ctx.ground_nets()
    fuses = [c.reference for c in ctx.components if is_fuse(ctx, c.reference)]
    tvs = [
        c.reference for c in ctx.components
        if is_diode(ctx, c.reference) and "TVS" in ctx.text(c.reference)
    ]
    if fuses or tvs:
        components = fuses + tvs
        status = CONFIRMED if fuses and tvs else PARTIAL_MATCH
        missing = []
        if not fuses:
            missing.append("fuse")
        if not tvs:
            missing.append("TVS diode")
        matches.append(_match(
            "INPUT_PROTECTION", status, components,
            [f"Fuse(s): {', '.join(fuses) or 'none'}",
             f"TVS/ESD diode(s): {', '.join(tvs) or 'none'}"],
            0.85 if status == CONFIRMED else 0.6,
            missing=missing,
            power=sorted({n for ref in components for n in ctx.ref_nets.get(ref, set())} & power_nets),
        ))
    return matches


def _reverse_polarity(ctx: CircuitContext) -> list[TopologyMatch]:
    matches = []
    power_nets = ctx.power_nets()
    ground_nets = ctx.ground_nets()
    for comp in ctx.components:
        ref = comp.reference
        if not is_diode(ctx, ref):
            continue
        text = ctx.text(ref)
        if any(key in text for key in ("TVS", "ESD", "SCHOTTKY", "FLYBACK", "ZENER")):
            continue
        nets = ctx.ref_nets.get(ref, set())
        if nets & power_nets and not (nets & ground_nets):
            matches.append(_match(
                "REVERSE_POLARITY_PROTECTION", PARTIAL_MATCH, [ref],
                [f"{ref} is a series diode between power nets: {', '.join(sorted(nets))}"],
                0.6, nets=sorted(nets), missing=["confirmed diode orientation"],
            ))
    return matches


def _overcurrent(ctx: CircuitContext) -> list[TopologyMatch]:
    matches = []
    fuses = [c.reference for c in ctx.components if is_fuse(ctx, c.reference)]
    shunts = [c.reference for c in ctx.components if is_current_sense(ctx, c.reference)]
    if fuses or shunts:
        components = fuses + shunts
        matches.append(_match(
            "OVERCURRENT_PROTECTION", CONFIRMED if fuses else PARTIAL_MATCH,
            components,
            [f"Fuse(s): {', '.join(fuses) or 'none'}",
             f"Shunt(s): {', '.join(shunts) or 'none'}"],
            0.8 if fuses else 0.6,
            missing=[] if fuses else ["fuse or current limiter"],
        ))
    return matches


def _voltage_divider(ctx: CircuitContext) -> list[TopologyMatch]:
    matches = []
    resistors = [c.reference for c in ctx.components if is_resistor(ctx, c.reference)]
    seen: set[tuple[str, str]] = set()
    for i, ref_a in enumerate(resistors):
        for ref_b in resistors[i + 1:]:
            if (ref_a, ref_b) in seen:
                continue
            seen.add((ref_a, ref_b))
            if is_voltage_divider(ctx, ref_a, ref_b):
                shared = ctx.shared_nets(ref_a, ref_b)
                matches.append(_match(
                    "VOLTAGE_DIVIDER", CONFIRMED, [ref_a, ref_b],
                    [f"{ref_a} and {ref_b} form a divider via {', '.join(sorted(shared))}"],
                    0.85, nets=sorted(shared), outputs=sorted(shared),
                ))
    return matches


def _current_sensing(ctx: CircuitContext) -> list[TopologyMatch]:
    matches = []
    for comp in ctx.components:
        ref = comp.reference
        if is_current_sense(ctx, ref):
            matches.append(_match(
                "CURRENT_SENSING", CONFIRMED, [ref],
                [f"{ref} is a current-sense shunt resistor"], 0.75,
                nets=sorted(ctx.ref_nets.get(ref, set())),
            ))
    return matches


# --- control topologies ---------------------------------------------------

def _mcu_minimum_system(ctx: CircuitContext) -> list[TopologyMatch]:
    matches = []
    for comp in ctx.components:
        ref = comp.reference
        if not is_mcu(ctx, ref):
            continue
        power_nets = ctx.power_nets()
        ground_nets = ctx.ground_nets()
        nets = ctx.ref_nets.get(ref, set())
        has_power = bool(nets & power_nets)
        has_ground = bool(nets & ground_nets)
        has_clock = any(
            is_crystal(ctx, other.reference) and len(ctx.shared_nets(ref, other.reference)) >= 2
            for other in ctx.components if other.reference != ref
        )
        has_reset = bool(ctx.nets_with_pin_name(ref, *RESET_PIN_NAMES))
        has_debug = bool(ctx.nets_with_pin_name(ref, *DEBUG_PIN_NAMES))
        present = {
            "power": has_power, "ground": has_ground, "clock": has_clock,
            "reset": has_reset, "debug": has_debug,
        }
        missing = [name for name, ok in present.items() if not ok]
        status = CONFIRMED if len(missing) <= 1 else PARTIAL_MATCH
        matches.append(_match(
            "MCU_MINIMUM_SYSTEM", status, [ref],
            [f"{ref} MCU: " + ", ".join(f"{k}={'yes' if v else 'no'}" for k, v in present.items())],
            0.85 if status == CONFIRMED else 0.6,
            missing=missing, power=sorted(nets & power_nets),
        ))
    return matches


def _reset_circuit(ctx: CircuitContext) -> list[TopologyMatch]:
    matches = []
    power_nets = ctx.power_nets()
    for comp in ctx.components:
        ref = comp.reference
        if not is_mcu(ctx, ref):
            continue
        for net in ctx.nets_with_pin_name(ref, *RESET_PIN_NAMES):
            pullups = []
            for other in ctx.refs_on(net):
                if other == ref or not is_resistor(ctx, other):
                    continue
                other_net = _other_pin_net(ctx, other, net)
                if other_net and other_net in power_nets:
                    pullups.append(other)
            if pullups:
                matches.append(_match(
                    "RESET_CIRCUIT", CONFIRMED, [ref, *pullups],
                    [f"Reset net {net} with pull-up {', '.join(pullups)}"], 0.85,
                    nets=[net],
                ))
            else:
                matches.append(_match(
                    "RESET_CIRCUIT", PARTIAL_MATCH, [ref],
                    [f"Reset net {net} without a pull-up resistor"], 0.5,
                    nets=[net], missing=["pull-up resistor"],
                ))
    return matches


def _clock_circuit(ctx: CircuitContext) -> list[TopologyMatch]:
    matches = []
    for comp in ctx.components:
        ref = comp.reference
        if not is_crystal(ctx, ref):
            continue
        for other in ctx.components:
            if other.reference == ref or not is_mcu(ctx, other.reference):
                continue
            shared = ctx.shared_nets(ref, other.reference)
            if len(shared) >= 2:
                matches.append(_match(
                    "CLOCK_CIRCUIT", CONFIRMED, [ref, other.reference],
                    [f"{ref} crystal shares {len(shared)} nets with {other.reference}"],
                    0.85, nets=sorted(shared),
                ))
    return matches


def _boot_configuration(ctx: CircuitContext) -> list[TopologyMatch]:
    from ..circuit.helpers import BOOT_PIN_NAMES

    matches = []
    for comp in ctx.components:
        ref = comp.reference
        if not is_mcu(ctx, ref):
            continue
        boot_nets = ctx.nets_with_pin_name(ref, *BOOT_PIN_NAMES)
        if boot_nets:
            matches.append(_match_nets(
            "BOOT_CONFIGURATION", CONFIRMED, [ref],
            sorted(boot_nets),
            [f"Boot pin net(s): {', '.join(sorted(boot_nets))}"],
            0.7,
            
        ))
    return matches


def _gpio_interface(ctx: CircuitContext) -> list[TopologyMatch]:
    matches = []
    for comp in ctx.components:
        ref = comp.reference
        if not is_mcu(ctx, ref):
            continue
        gpio_nets = {
            net for p in comp.pins
            if p.electrical_type.lower() == "bidirectional"
            for net in [ctx.pin_net.get((ref, p.number))] if net
        }
        if gpio_nets:
            matches.append(_match(
                "GPIO_INTERFACE", CONFIRMED, [ref],
                [f"{len(gpio_nets)} bidirectional GPIO net(s) on {ref}"], 0.7,
                nets=sorted(gpio_nets),
            ))
    return matches


def _pwm_output(ctx: CircuitContext) -> list[TopologyMatch]:
    from ..circuit.helpers import PWM_PIN_NAMES

    matches = []
    for comp in ctx.components:
        ref = comp.reference
        nets = ctx.nets_with_pin_name(ref, *PWM_PIN_NAMES)
        if nets:
            matches.append(_match(
                "PWM_OUTPUT", CONFIRMED, [ref],
                [f"PWM pin net(s): {', '.join(sorted(nets))}"], 0.7,
                nets=sorted(nets), outputs=sorted(nets),
            ))
    return matches


def _adc_input(ctx: CircuitContext) -> list[TopologyMatch]:
    matches = []
    for comp in ctx.components:
        ref = comp.reference
        if not is_adc(ctx, ref):
            continue
        adc_nets = ctx.nets_with_pin_name(ref, *ADC_PIN_NAMES)
        if adc_nets:
            matches.append(_match(
                "ADC_INPUT", CONFIRMED, [ref],
                [f"{ref} ADC input net(s): {', '.join(sorted(adc_nets))}"], 0.8,
                nets=sorted(adc_nets), inputs=sorted(adc_nets),
            ))
    return matches


def _dac_interface(ctx: CircuitContext) -> list[TopologyMatch]:
    matches = []
    for comp in ctx.components:
        ref = comp.reference
        if not is_dac(ctx, ref):
            continue
        dac_nets = ctx.nets_with_pin_name(ref, *DAC_PIN_NAMES)
        matches.append(_match(
            "DAC_INTERFACE", CONFIRMED if dac_nets else PARTIAL_MATCH, [ref],
            [f"{ref} DAC output net(s): {', '.join(sorted(dac_nets)) or 'none'}"],
            0.75 if dac_nets else 0.5,
            nets=sorted(dac_nets), outputs=sorted(dac_nets),
            missing=[] if dac_nets else ["DAC output net"],
        ))
    return matches


# --- communication topologies --------------------------------------------

def _can_transceiver(ctx: CircuitContext) -> list[TopologyMatch]:
    matches = []
    for comp in ctx.components:
        ref = comp.reference
        names = ctx.pin_names(ref)
        if not (names & CAN_PIN_NAMES):
            continue
        bus_nets = ctx.nets_with_pin_name(ref, *CAN_PIN_NAMES)
        uart_nets = ctx.nets_with_pin_name(ref, *UART_PIN_NAMES)
        missing = []
        if not bus_nets:
            missing.append("CANH/CANL bus nets")
        if not uart_nets:
            missing.append("TXD/RXD logic nets")
        status = CONFIRMED if not missing else PARTIAL_MATCH
        matches.append(_match(
            "CAN_TRANSCEIVER", status, [ref],
            [f"{ref} CAN pins: {', '.join(sorted(names & CAN_PIN_NAMES))}",
             f"Bus nets: {', '.join(sorted(bus_nets)) or 'none'}",
             f"Logic nets: {', '.join(sorted(uart_nets)) or 'none'}"],
            0.85 if status == CONFIRMED else 0.6,
            nets=sorted(bus_nets | uart_nets), missing=missing,
        ))
    return matches


def _lin_transceiver(ctx: CircuitContext) -> list[TopologyMatch]:
    matches = []
    for comp in ctx.components:
        ref = comp.reference
        if not is_lin_device(ctx, ref):
            continue
        nets = ctx.nets_with_pin_name(ref, *LIN_PIN_NAMES)
        matches.append(_match(
            "LIN_TRANSCEIVER", CONFIRMED if nets else PARTIAL_MATCH, [ref],
            [f"{ref} LIN interface, bus net(s): {', '.join(sorted(nets)) or 'none'}"],
            0.75 if nets else 0.5,
            nets=sorted(nets), missing=[] if nets else ["LIN bus net"],
        ))
    return matches


def _uart_interface(ctx: CircuitContext) -> list[TopologyMatch]:
    matches = []
    for comp in ctx.components:
        ref = comp.reference
        names = ctx.pin_names(ref)
        if not (names & UART_PIN_NAMES) or (names & CAN_PIN_NAMES):
            continue
        nets = ctx.nets_with_pin_name(ref, *UART_PIN_NAMES)
        matches.append(_match_nets(
            "UART_INTERFACE", CONFIRMED if len(nets) >= 2 else PARTIAL_MATCH, [ref],
            sorted(nets),
            [f"{ref} UART pin(s): {', '.join(sorted(names & UART_PIN_NAMES))}"],
            0.75 if len(nets) >= 2 else 0.5,
            missing=[] if len(nets) >= 2 else ["TX or RX net"],
        ))
    return matches


def _rs232(ctx: CircuitContext) -> list[TopologyMatch]:
    matches = []
    for comp in ctx.components:
        ref = comp.reference
        text = ctx.text(ref)
        if "RS232" not in text and "MAX232" not in text and "ST232" not in text:
            continue
        nets = sorted(ctx.ref_nets.get(ref, set()))
        matches.append(_match_nets(
            "RS232", CONFIRMED, [ref],
            nets,
            [f"{ref} identified as RS232 transceiver by value/library text"],
            0.8,
            
        ))
    return matches


def _rs485(ctx: CircuitContext) -> list[TopologyMatch]:
    matches = []
    for comp in ctx.components:
        ref = comp.reference
        if not is_rs485_device(ctx, ref):
            continue
        nets = ctx.nets_with_pin_name(ref, *RS485_PIN_NAMES)
        matches.append(_match_nets(
            "RS485", CONFIRMED if nets else PARTIAL_MATCH, [ref],
            sorted(nets),
            [f"{ref} RS485 interface, bus net(s): {', '.join(sorted(nets)) or 'none'}"],
            0.75 if nets else 0.5,
            missing=[] if nets else ["A/B bus nets"],
        ))
    return matches


def _spi(ctx: CircuitContext) -> list[TopologyMatch]:
    matches = []
    for comp in ctx.components:
        ref = comp.reference
        if not is_spi_device(ctx, ref):
            continue
        nets = ctx.nets_with_pin_name(ref, *SPI_PIN_NAMES)
        matches.append(_match_nets(
            "SPI", CONFIRMED if len(nets) >= 3 else PARTIAL_MATCH, [ref],
            sorted(nets),
            [f"{ref} SPI pin(s): {', '.join(sorted(ctx.pin_names(ref) & SPI_PIN_NAMES))}"],
            0.75 if len(nets) >= 3 else 0.5,
            missing=[] if len(nets) >= 3 else ["SCK/MOSI/MISO nets"],
        ))
    return matches


def _i2c(ctx: CircuitContext) -> list[TopologyMatch]:
    matches = []
    for comp in ctx.components:
        ref = comp.reference
        if not is_i2c_device(ctx, ref):
            continue
        nets = ctx.nets_with_pin_name(ref, *I2C_PIN_NAMES)
        matches.append(_match_nets(
            "I2C", CONFIRMED if len(nets) >= 2 else PARTIAL_MATCH, [ref],
            sorted(nets),
            [f"{ref} I2C pin(s): {', '.join(sorted(ctx.pin_names(ref) & I2C_PIN_NAMES))}"],
            0.8 if len(nets) >= 2 else 0.5,
            missing=[] if len(nets) >= 2 else ["SDA or SCL net"],
        ))
    return matches


def _eth_phy(ctx: CircuitContext) -> list[TopologyMatch]:
    matches = []
    for comp in ctx.components:
        ref = comp.reference
        if not is_eth_phy(ctx, ref):
            continue
        nets = sorted(ctx.ref_nets.get(ref, set()))
        matches.append(_match_nets(
            "AUTOMOTIVE_ETHERNET_PHY", PARTIAL_MATCH, [ref],
            nets,
            [f"{ref} matches Ethernet PHY structure"],
            0.6,
            missing=["confirmed PHY part number"],
        ))
    return matches


# --- driver topologies ----------------------------------------------------

def _low_side_driver(ctx: CircuitContext) -> list[TopologyMatch]:
    matches = []
    ground_nets = ctx.ground_nets()
    for comp in ctx.components:
        ref = comp.reference
        if not is_fet(ctx, ref):
            continue
        source_nets = ctx.nets_with_pin_name(ref, "S", "SOURCE")
        if source_nets & ground_nets:
            matches.append(_match_nets(
            "LOW_SIDE_MOSFET_DRIVER", CONFIRMED, [ref],
            sorted(source_nets),
            [f"{ref} source connected to ground: low-side switch"],
            0.8,
            
        ))
    return matches


def _high_side_driver(ctx: CircuitContext) -> list[TopologyMatch]:
    matches = []
    power_nets = ctx.power_nets()
    for comp in ctx.components:
        ref = comp.reference
        if not is_fet(ctx, ref):
            continue
        drain_nets = ctx.nets_with_pin_name(ref, "D", "DRAIN")
        if drain_nets & power_nets:
            matches.append(_match_nets(
            "HIGH_SIDE_MOSFET_DRIVER", CONFIRMED, [ref],
            sorted(drain_nets),
            [f"{ref} drain connected to a power net: high-side switch"],
            0.75,
            
        ))
    return matches


def _half_bridge(ctx: CircuitContext) -> list[TopologyMatch]:
    matches = []
    for comp in ctx.components:
        ref = comp.reference
        if not is_half_bridge(ctx, ref):
            continue
        nets = sorted(ctx.ref_nets.get(ref, set()))
        matches.append(_match_nets(
            "HALF_BRIDGE", CONFIRMED, [ref],
            nets,
            [f"{ref} gate driver with high-side and low-side outputs"],
            0.85,
            
        ))
    return matches


def _h_bridge(ctx: CircuitContext) -> list[TopologyMatch]:
    matches = []
    for comp in ctx.components:
        ref = comp.reference
        if not is_h_bridge(ctx, ref):
            continue
        nets = sorted(ctx.ref_nets.get(ref, set()))
        matches.append(_match_nets(
            "H_BRIDGE", CONFIRMED, [ref],
            nets,
            [f"{ref} driver with two half-bridge output pairs"],
            0.8,
            
        ))
    return matches


def _relay_driver(ctx: CircuitContext) -> list[TopologyMatch]:
    matches = []
    for comp in ctx.components:
        ref = comp.reference
        if not is_relay(ctx, ref):
            continue
        nets = sorted(ctx.ref_nets.get(ref, set()))
        matches.append(_match_nets(
            "RELAY_DRIVER", CONFIRMED, [ref],
            nets,
            [f"{ref} identified as relay"],
            0.75,
            
        ))
    return matches


def _solenoid_driver(ctx: CircuitContext) -> list[TopologyMatch]:
    matches = []
    for comp in ctx.components:
        ref = comp.reference
        if "SOLENOID" not in ctx.text(ref):
            continue
        nets = sorted(ctx.ref_nets.get(ref, set()))
        matches.append(_match_nets(
            "SOLENOID_DRIVER", CONFIRMED, [ref],
            nets,
            [f"{ref} identified as solenoid load"],
            0.7,
            
        ))
    return matches


def _led_driver(ctx: CircuitContext) -> list[TopologyMatch]:
    matches = []
    for comp in ctx.components:
        ref = comp.reference
        if not is_led(ctx, ref):
            continue
        nets = sorted(ctx.ref_nets.get(ref, set()))
        matches.append(_match_nets(
            "LED_DRIVER", CONFIRMED, [ref],
            nets,
            [f"{ref} identified as LED"],
            0.7,
            
        ))
    return matches


# --- analog topologies ----------------------------------------------------

def _opamp_topologies(ctx: CircuitContext) -> list[TopologyMatch]:
    matches = []
    for comp in ctx.components:
        ref = comp.reference
        if not is_opamp(ctx, ref):
            continue
        names = ctx.pin_names(ref)
        in_plus = ctx.nets_with_pin_name(ref, "+")
        in_minus = ctx.nets_with_pin_name(ref, "-")
        out_nets = ctx.nets_with_pin_name(ref, "OUT", "OUTPUT", "~")
        feedback = bool(in_minus & out_nets)

        if is_comparator(ctx, ref):
            matches.append(_match(
                "COMPARATOR", CONFIRMED, [ref],
                [f"{ref} comparator structure without feedback"], 0.7,
                nets=sorted(in_plus | in_minus | out_nets),
            ))
            continue

        if feedback:
            # Feedback to the inverting input: buffer or amplifier.
            resistors_on_feedback = [
                other for net in (in_minus & out_nets) for other in ctx.refs_on(net)
                if other != ref and is_resistor(ctx, other)
            ]
            if resistors_on_feedback:
                matches.append(_match(
                    "NON_INVERTING_AMPLIFIER", PARTIAL_MATCH, [ref, *resistors_on_feedback],
                    [f"{ref} feedback network with {', '.join(resistors_on_feedback)}"],
                    0.65, nets=sorted(in_minus & out_nets),
                    missing=["confirmed gain configuration"],
                ))
            else:
                matches.append(_match(
                    "OPAMP_BUFFER", CONFIRMED, [ref],
                    [f"{ref} output tied to inverting input: unity buffer"], 0.8,
                    nets=sorted(in_minus & out_nets),
                ))
        else:
            matches.append(_match(
                "INVERTING_AMPLIFIER", PARTIAL_MATCH, [ref],
                [f"{ref} op-amp without a detected feedback path"], 0.5,
                nets=sorted(in_plus | in_minus | out_nets),
                missing=["feedback network"],
            ))
    return matches


def _active_filter(ctx: CircuitContext) -> list[TopologyMatch]:
    matches = []
    for comp in ctx.components:
        ref = comp.reference
        if not is_opamp(ctx, ref):
            continue
        in_minus = ctx.nets_with_pin_name(ref, "-")
        out_nets = ctx.nets_with_pin_name(ref, "OUT", "OUTPUT", "~")
        feedback_nets = in_minus & out_nets
        if not feedback_nets:
            continue
        capacitors = [
            other for net in feedback_nets for other in ctx.refs_on(net)
            if other != ref and is_capacitor(ctx, other)
        ]
        if capacitors:
            matches.append(_match_nets(
            "ACTIVE_FILTER", CONFIRMED, [ref, *capacitors],
            sorted(feedback_nets),
            [f"{ref} feedback path with capacitor(s) {', '.join(capacitors)}"],
            0.75,
            
        ))
    return matches


def _rc_filter(ctx: CircuitContext) -> list[TopologyMatch]:
    matches = []
    ground_nets = ctx.ground_nets()
    power_nets = ctx.power_nets()
    for comp in ctx.components:
        cap_ref = comp.reference
        if not is_capacitor(ctx, cap_ref):
            continue
        cap_nets = ctx.ref_nets.get(cap_ref, set())
        if not (cap_nets & ground_nets):
            continue
        for net in cap_nets - ground_nets - power_nets:
            resistors = [
                other for other in ctx.refs_on(net)
                if other != cap_ref and is_resistor(ctx, other)
            ]
            if resistors:
                matches.append(_match_nets(
            "RC_FILTER", CONFIRMED, [*resistors, cap_ref],
            [net],
            [f"{', '.join(resistors)} and {cap_ref} form an RC filter on {net}"],
            0.75,
            inputs=[net], outputs=[net],
        ))
    return matches


def _sensor_conditioning(ctx: CircuitContext) -> list[TopologyMatch]:
    matches = []
    for comp in ctx.components:
        ref = comp.reference
        if not is_sensor(ctx, ref):
            continue
        conditioners = []
        for other in ctx.components:
            if other.reference == ref:
                continue
            if is_opamp(ctx, other.reference) or is_adc(ctx, other.reference):
                if ctx.shared_nets(ref, other.reference):
                    conditioners.append(other.reference)
        status = CONFIRMED if conditioners else PARTIAL_MATCH
        matches.append(_match_nets(
            "SENSOR_SIGNAL_CONDITIONING", status, [ref, *conditioners],
            sorted(ctx.ref_nets.get(ref, set())),
            [f"{ref} sensor with conditioning: {', '.join(conditioners) or 'none'}"],
            0.75 if conditioners else 0.5,
            missing=[] if conditioners else ["conditioning stage"],
        ))
    return matches


_MATCHERS = {
    "BUCK_BOOST_CONVERTER": _buck_boost,
    "LDO": _ldo,
    "INPUT_PROTECTION": _input_protection,
    "REVERSE_POLARITY_PROTECTION": _reverse_polarity,
    "OVERCURRENT_PROTECTION": _overcurrent,
    "VOLTAGE_DIVIDER": _voltage_divider,
    "CURRENT_SENSING": _current_sensing,
    "MCU_MINIMUM_SYSTEM": _mcu_minimum_system,
    "RESET_CIRCUIT": _reset_circuit,
    "CLOCK_CIRCUIT": _clock_circuit,
    "BOOT_CONFIGURATION": _boot_configuration,
    "GPIO_INTERFACE": _gpio_interface,
    "PWM_OUTPUT": _pwm_output,
    "ADC_INPUT": _adc_input,
    "DAC_INTERFACE": _dac_interface,
    "CAN_TRANSCEIVER": _can_transceiver,
    "LIN_TRANSCEIVER": _lin_transceiver,
    "UART_INTERFACE": _uart_interface,
    "RS232": _rs232,
    "RS485": _rs485,
    "SPI": _spi,
    "I2C": _i2c,
    "AUTOMOTIVE_ETHERNET_PHY": _eth_phy,
    "LOW_SIDE_MOSFET_DRIVER": _low_side_driver,
    "HIGH_SIDE_MOSFET_DRIVER": _high_side_driver,
    "HALF_BRIDGE": _half_bridge,
    "H_BRIDGE": _h_bridge,
    "RELAY_DRIVER": _relay_driver,
    "SOLENOID_DRIVER": _solenoid_driver,
    "LED_DRIVER": _led_driver,
    "OPAMP_BUFFER": _opamp_topologies,
    "NON_INVERTING_AMPLIFIER": _opamp_topologies,
    "INVERTING_AMPLIFIER": _opamp_topologies,
    "COMPARATOR": _opamp_topologies,
    "ACTIVE_FILTER": _active_filter,
    "RC_FILTER": _rc_filter,
    "SENSOR_SIGNAL_CONDITIONING": _sensor_conditioning,
}


def analyze_topologies(ctx: CircuitContext) -> list[TopologyMatch]:
    """Run every topology matcher and return all matches."""
    matches: list[TopologyMatch] = []
    seen: set[tuple[str, tuple[str, ...]]] = set()
    for topology_id, matcher in _MATCHERS.items():
        for match in matcher(ctx):
            key = (match.topology_id, tuple(sorted(match.components)))
            if key in seen:
                continue
            seen.add(key)
            matches.append(match)
    return sorted(matches, key=lambda m: (m.domain, m.topology_id, m.components))
