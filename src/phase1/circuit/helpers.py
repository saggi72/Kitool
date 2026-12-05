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
