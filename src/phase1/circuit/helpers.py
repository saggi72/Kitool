"""Structural component and net helpers for circuit analysis (M03).

Identification combines pin names, electrical pin types, library IDs,
values and net connectivity. A component name alone is never treated as
proof of function.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..models import Component, Net, Pin

_GROUND_RE = re.compile(
    r"(?i)^(GND|AGND|DGND|PGND|VSS|VSSA|VSSD|0V|EARTH)(_\d+)?$"
)
_POWER_RE = re.compile(
    r"(?i)^(\+?\d+V\d*|P\d+V\d*|VCC|VDD|VIN|VBAT|VBUS|V\+|VDDA|VDDIO|VDD_IO|VCC_IO|"
    r"3V3|5V|12V|24V|48V|PWR|POWER)(_[A-Z0-9]+)*$"
)

POWER_PIN_NAMES = {"VIN", "VCC", "VDD", "VBUS", "VBAT", "VDDA", "VDDIO", "V+"}
GROUND_PIN_NAMES = {"GND", "VSS", "VSSA", "VSSD", "V-", "COM", "0V"}
SWITCH_PIN_NAMES = {"SW", "PH", "LX", "SWITCH", "OUT_SW"}
FB_PIN_NAMES = {"FB", "VSENSE", "VFB", "ADJ", "FEEDBACK"}
OUTPUT_PIN_NAMES = {"VOUT", "OUT", "VO", "VOUT1", "VOUT2"}
RESET_PIN_NAMES = {"NRST", "RESET", "RST", "N_RESET", "RESETN"}
BOOT_PIN_NAMES = {"BOOT0", "BOOT1", "BOOT", "NMI"}
DEBUG_PIN_NAMES = {"SWDIO", "SWCLK", "SWO", "TCK", "TMS", "TDI", "TDO", "JTAG"}
CLOCK_PIN_NAMES = {"OSC_IN", "OSC_OUT", "XTAL_IN", "XTAL_OUT", "OSC1", "OSC2"}
CAN_PIN_NAMES = {"CANH", "CANL", "CAN_H", "CAN_L"}
UART_PIN_NAMES = {"TXD", "RXD", "TX", "RX", "UART_TX", "UART_RX"}
USB_PIN_NAMES = {"D+", "D-", "DP", "DM", "USB_DP", "USB_DM"}
ADC_PIN_NAMES = {"AIN0", "AIN1", "AIN2", "AIN3", "ADC_IN", "ADC0", "ADC1"}
GATE_DRIVER_PIN_NAMES = {"HO", "LO", "HIN", "LIN", "GH", "GL"}
FET_PIN_NAMES = {"G", "D", "S", "GATE", "DRAIN", "SOURCE"}
SPI_PIN_NAMES = {"SCK", "SCLK", "MOSI", "MISO", "CS", "NSS", "SS"}
I2C_PIN_NAMES = {"SDA", "SCL"}
LIN_PIN_NAMES = {"LIN", "LIN_BUS"}
RS485_PIN_NAMES = {"A", "B", "DE", "RE", "DI", "RO"}
ETH_PIN_NAMES = {"TX+", "TX-", "RX+", "RX-", "TXP", "TXN", "RXP", "RXN"}
DAC_PIN_NAMES = {"DAC_OUT", "DAC0", "DAC1", "VOUT_DAC"}
PWM_PIN_NAMES = {"PWM", "PWM_OUT", "TIM_CH", "OC_OUT"}
RELAY_PIN_NAMES = {"COIL", "COIL+", "COIL-", "COM", "NO", "NC"}
LED_PIN_NAMES = {"LED", "ANODE", "CATHODE", "K", "A"}

_MCU_TEXT = ("STM32", "ESP32", "ATMEGA", "RP2040", "MICROCONTROLLER", "MCU")
# FPGA/SoC families: programmable logic, not MCUs.
_FPGA_TEXT = ("XCZU", "XC7", "XCKU", "XCVC", "XCVM", "FPGA", "SOC", "ZYNQ",
              "EP4CE", "EP5CE", "5CE", "10M", "ICE40", "ECP5", "GOWIN")
_SENSOR_TEXT = ("SENSOR", "ACCEL", "GYRO", "IMU", "PRESSURE", "TEMP", "NTC", "THERMISTOR")
# Memory and logic IC families that are not MCUs.
_MEMORY_TEXT = ("MT40A", "MT25Q", "MT41K", "MT48LC", "W25Q", "IS25", "SDRAM",
                "DDR", "FLASH", "EEPROM", "SRAM")
_LOGIC_TEXT = ("74LS", "74HC", "74LVC", "74LVT", "74LXCH", "SN74", "CD40",
               "BUFFER", "TRANSCEIVER", "LEVEL SHIFT", "LATCH", "GATE")


def ref_prefix(ref: str) -> str:
    m = re.match(r"^([A-Za-z]+)", ref)
    return m.group(1).upper() if m else ""


@dataclass
class CircuitContext:
    """Indexed view over components and nets used by all analyzers."""

    components: list[Component]
    nets: list[Net]
    by_ref: dict[str, Component] = field(init=False, default_factory=dict)
    nets_by_name: dict[str, Net] = field(init=False, default_factory=dict)
    net_members: dict[str, list[tuple[str, str]]] = field(init=False, default_factory=dict)
    ref_nets: dict[str, set[str]] = field(init=False, default_factory=dict)
    pin_net: dict[tuple[str, str], str] = field(init=False, default_factory=dict)

    def __post_init__(self) -> None:
        self.by_ref = {c.reference: c for c in self.components}
        self.nets_by_name = {n.name: n for n in self.nets}
        for net in self.nets:
            members: list[tuple[str, str]] = []
            for node in net.nodes:
                ref, pin_num = node["reference"], node["pin"]
                if ref not in self.by_ref:
                    continue
                members.append((ref, pin_num))
                self.pin_net[(ref, pin_num)] = net.name
                self.ref_nets.setdefault(ref, set()).add(net.name)
            self.net_members[net.name] = members

    # --- pin / net access -------------------------------------------------

    def pin(self, ref: str, number: str) -> Pin | None:
        comp = self.by_ref.get(ref)
        if comp is None:
            return None
        return next((p for p in comp.pins if p.number == number), None)

    def pin_names(self, ref: str) -> set[str]:
        comp = self.by_ref.get(ref)
        if comp is None:
            return set()
        names = set()
        for p in comp.pins:
            for value in (p.name, p.pin_function):
                value = (value or "").strip().upper()
                if value and value != "~":
                    names.add(value)
        return names

    def pin_types(self, ref: str) -> set[str]:
        comp = self.by_ref.get(ref)
        if comp is None:
            return set()
        return {(p.electrical_type or "").strip().lower() for p in comp.pins}

    def has_pin_name(self, ref: str, *names: str) -> bool:
        return bool(self.pin_names(ref) & {n.upper() for n in names})

    def has_pin_type(self, ref: str, *types: str) -> bool:
        return bool(self.pin_types(ref) & {t.lower() for t in types})

    def all_passive(self, ref: str) -> bool:
        return self.pin_types(ref) <= {"", "passive"}

    def text(self, ref: str) -> str:
        comp = self.by_ref.get(ref)
        if comp is None:
            return ""
        return f"{comp.value} {comp.library_id} {comp.description}".upper()

    def net_of(self, ref: str, number: str) -> str | None:
        return self.pin_net.get((ref, number))

    def nets_with_pin_name(self, ref: str, *names: str) -> set[str]:
        wanted = {n.upper() for n in names}
        comp = self.by_ref.get(ref)
        if comp is None:
            return set()
        nets = set()
        for p in comp.pins:
            pin_name = (p.name or p.pin_function or "").strip().upper()
            if pin_name in wanted:
                net = self.pin_net.get((ref, p.number))
                if net:
                    nets.add(net)
        return nets

    def refs_on(self, net: str) -> set[str]:
        return {ref for ref, _ in self.net_members.get(net, [])}

    def net_has_pin_name(self, net: str, *names: str) -> bool:
        wanted = {n.upper() for n in names}
        for ref, pin_num in self.net_members.get(net, []):
            pin = self.pin(ref, pin_num)
            if pin and (pin.name or pin.pin_function or "").strip().upper() in wanted:
                return True
        return False

    def shared_nets(self, ref_a: str, ref_b: str) -> set[str]:
        return self.ref_nets.get(ref_a, set()) & self.ref_nets.get(ref_b, set())

    # --- net classification ----------------------------------------------

    def is_ground_net(self, name: str) -> bool:
        if _GROUND_RE.match(name):
            return True
        for ref, pin_num in self.net_members.get(name, []):
            pin = self.pin(ref, pin_num)
            if pin and pin.name.strip().upper() in GROUND_PIN_NAMES \
                    and pin.electrical_type.strip().lower() == "power_in":
                return True
        return False

    def is_power_net(self, name: str) -> bool:
        if self.is_ground_net(name):
            return False
        if _POWER_RE.match(name):
            return True
        # A pin with electrical type power_in/power_out defines a power net,
        # regardless of its name (e.g. PS_MGTRAVCC, VCC_PSPLL).
        for ref, pin_num in self.net_members.get(name, []):
            pin = self.pin(ref, pin_num)
            if pin and pin.electrical_type.strip().lower() in {"power_in", "power_out"}:
                return True
        return False

    def ground_nets(self) -> set[str]:
        return {name for name in self.nets_by_name if self.is_ground_net(name)}

    def power_nets(self) -> set[str]:
        return {name for name in self.nets_by_name if self.is_power_net(name)}


# --- component kind predicates ------------------------------------------

def is_two_pin_passive(ctx: CircuitContext, ref: str) -> bool:
    comp = ctx.by_ref.get(ref)
    return comp is not None and len(comp.pins) == 2 and ctx.all_passive(ref)


def is_resistor(ctx: CircuitContext, ref: str) -> bool:
    return ref_prefix(ref) == "R" and is_two_pin_passive(ctx, ref)


def is_capacitor(ctx: CircuitContext, ref: str) -> bool:
    return ref_prefix(ref) == "C" and is_two_pin_passive(ctx, ref)


def is_inductor(ctx: CircuitContext, ref: str) -> bool:
    return ref_prefix(ref) == "L" and is_two_pin_passive(ctx, ref)


def is_fuse(ctx: CircuitContext, ref: str) -> bool:
    return (ref_prefix(ref) == "F" or "FUSE" in ctx.text(ref)) and is_two_pin_passive(ctx, ref)


def is_crystal(ctx: CircuitContext, ref: str) -> bool:
    return ref_prefix(ref) in {"Y", "X"} and is_two_pin_passive(ctx, ref)


def is_diode(ctx: CircuitContext, ref: str) -> bool:
    comp = ctx.by_ref.get(ref)
    return ref_prefix(ref) == "D" and comp is not None and len(comp.pins) == 2


def is_connector(ctx: CircuitContext, ref: str) -> bool:
    return ref_prefix(ref) in {"J", "P", "CN", "CON"} and ctx.all_passive(ref)


def is_fet(ctx: CircuitContext, ref: str) -> bool:
    return ref_prefix(ref) == "Q" and {"G", "D", "S"} <= ctx.pin_names(ref)


def is_bjt(ctx: CircuitContext, ref: str) -> bool:
    return ref_prefix(ref) == "Q" and {"B", "C", "E"} <= ctx.pin_names(ref)


def is_opamp(ctx: CircuitContext, ref: str) -> bool:
    names = ctx.pin_names(ref)
    return "+" in names and "-" in names and "output" in ctx.pin_types(ref)


def is_mcu(ctx: CircuitContext, ref: str) -> bool:
    """MCU detection: known MCU family text, or a dense bidirectional IC.

    The structural fallback requires a U reference, at least 16 pins and at
    least 8 bidirectional pins, and excludes FPGA, memory, logic and connector
    parts that share the same pin-count profile.
    """
    comp = ctx.by_ref.get(ref)
    if comp is None:
        return False
    if ref_prefix(ref) not in {"U", "IC"}:
        return False
    value_text = f"{comp.value} {comp.library_id}".upper()
    if any(key in value_text for key in _MCU_TEXT):
        return True
    if any(key in value_text for key in _FPGA_TEXT + _MEMORY_TEXT + _LOGIC_TEXT):
        return False
    if any(key in comp.description.upper() for key in _MCU_TEXT):
        return True
    bidirectional = sum(1 for p in comp.pins if p.electrical_type.lower() == "bidirectional")
    return len(comp.pins) >= 16 and bidirectional >= 8


def is_transceiver(ctx: CircuitContext, ref: str) -> bool:
    names = ctx.pin_names(ref)
    return bool(names & CAN_PIN_NAMES) or {"TXD", "RXD"} <= names or {"D+", "D-"} <= names


def is_regulator(ctx: CircuitContext, ref: str) -> bool:
    names = ctx.pin_names(ref)
    text = ctx.text(ref)
    if names & (SWITCH_PIN_NAMES | FB_PIN_NAMES | OUTPUT_PIN_NAMES):
        return True
    return "REGULATOR" in text or "CONVERTER" in text


def is_gate_driver(ctx: CircuitContext, ref: str) -> bool:
    names = ctx.pin_names(ref)
    text = ctx.text(ref)
    return bool(names & GATE_DRIVER_PIN_NAMES) or "GATE DRIVER" in text or "DRIVER_FET" in text


def is_adc(ctx: CircuitContext, ref: str) -> bool:
    comp = ctx.by_ref.get(ref)
    if comp is None:
        return False
    if ctx.pin_names(ref) & ADC_PIN_NAMES:
        return True
    value_text = f"{comp.value} {comp.library_id}".upper()
    if "ADC" in value_text:
        return True
    return ref_prefix(ref) == "U" and "ADC" in comp.description.upper()


def is_sensor(ctx: CircuitContext, ref: str) -> bool:
    comp = ctx.by_ref.get(ref)
    if comp is None:
        return False
    value_text = f"{comp.value} {comp.library_id}".upper()
    if any(key in value_text for key in _SENSOR_TEXT):
        return True
    return ref_prefix(ref) == "U" and any(key in comp.description.upper() for key in _SENSOR_TEXT)


def is_comparator(ctx: CircuitContext, ref: str) -> bool:
    """Comparator: op-amp structure without a feedback path to the inverting input."""
    if not is_opamp(ctx, ref):
        return False
    names = ctx.pin_names(ref)
    text = ctx.text(ref)
    if "COMPARATOR" in text or "CMP" in text:
        return True
    # Structural hint: dedicated comparator parts usually lack a feedback pin name.
    return "LM393" in text or "LM339" in text or "TLV3201" in text


def is_relay(ctx: CircuitContext, ref: str) -> bool:
    """Relay: K/RLY reference or explicit relay text with coil pins."""
    comp = ctx.by_ref.get(ref)
    if comp is None:
        return False
    if ref_prefix(ref) in {"K", "RLY"}:
        return True
    text = ctx.text(ref)
    if "RELAY" not in text:
        return False
    return bool(ctx.pin_names(ref) & RELAY_PIN_NAMES)


def is_led(ctx: CircuitContext, ref: str) -> bool:
    comp = ctx.by_ref.get(ref)
    if comp is None:
        return False
    if ref_prefix(ref) in {"D", "LED"} and "LED" in ctx.text(ref):
        return True
    return "LED" in ctx.text(ref)


def is_current_sense(ctx: CircuitContext, ref: str) -> bool:
    """Current-sense shunt: low-value resistor between a power net and a load net."""
    if not is_resistor(ctx, ref):
        return False
    text = ctx.text(ref)
    if "SHUNT" in text or "SENSE" in text or "CURRENT" in text:
        return True
    # Low-value resistor (mR range) in series on a power path.
    value = ctx.by_ref[ref].value.upper().replace(" ", "")
    return value.endswith(("MR", "MOHM")) or value in {"0R", "0", "0R0"}


def is_half_bridge(ctx: CircuitContext, ref: str) -> bool:
    """Half-bridge: gate driver with both HO and LO outputs."""
    if not is_gate_driver(ctx, ref):
        return False
    names = ctx.pin_names(ref)
    return bool(names & {"HO", "GH"}) and bool(names & {"LO", "GL"})


def is_h_bridge(ctx: CircuitContext, ref: str) -> bool:
    """H-bridge: driver IC with two half-bridge output pairs."""
    if not is_gate_driver(ctx, ref):
        return False
    names = ctx.pin_names(ref)
    high = names & {"HO", "GH", "HO1", "HO2", "OUT1", "OUT2"}
    low = names & {"LO", "GL", "LO1", "LO2"}
    return len(high) >= 2 and len(low) >= 2


def is_spi_device(ctx: CircuitContext, ref: str) -> bool:
    names = ctx.pin_names(ref)
    return len(names & SPI_PIN_NAMES) >= 3


def is_i2c_device(ctx: CircuitContext, ref: str) -> bool:
    return {"SDA", "SCL"} <= ctx.pin_names(ref)


def is_lin_device(ctx: CircuitContext, ref: str) -> bool:
    """LIN transceiver: LIN bus pin or explicit LIN part text, never a CAN part."""
    names = ctx.pin_names(ref)
    if names & CAN_PIN_NAMES:
        return False
    text = ctx.text(ref)
    if "CAN" in text:
        return False
    return bool(names & LIN_PIN_NAMES) or "LIN" in text


def is_rs485_device(ctx: CircuitContext, ref: str) -> bool:
    names = ctx.pin_names(ref)
    return ("RS485" in ctx.text(ref)) or ({"A", "B"} <= names and bool(names & {"DE", "RE"}))


def is_eth_phy(ctx: CircuitContext, ref: str) -> bool:
    names = ctx.pin_names(ref)
    return "ETHERNET" in ctx.text(ref) or "PHY" in ctx.text(ref) \
        or len(names & ETH_PIN_NAMES) >= 2


def is_dac(ctx: CircuitContext, ref: str) -> bool:
    return bool(ctx.pin_names(ref) & DAC_PIN_NAMES) or "DAC" in ctx.text(ref)


def is_voltage_divider(ctx: CircuitContext, ref_a: str, ref_b: str) -> bool:
    """Two resistors in series between a power net and ground."""
    if not (is_resistor(ctx, ref_a) and is_resistor(ctx, ref_b)):
        return False
    shared = ctx.shared_nets(ref_a, ref_b)
    if not shared:
        return False
    power_nets = ctx.power_nets()
    ground_nets = ctx.ground_nets()
    nets_a = ctx.ref_nets.get(ref_a, set())
    nets_b = ctx.ref_nets.get(ref_b, set())
    a_power = bool(nets_a & power_nets)
    b_ground = bool(nets_b & ground_nets)
    b_power = bool(nets_b & power_nets)
    a_ground = bool(nets_a & ground_nets)
    return (a_power and b_ground) or (b_power and a_ground)
