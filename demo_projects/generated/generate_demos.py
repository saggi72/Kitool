"""Generate three demo KiCad 10 schematics: power, control and signal.

Each schematic is written as a real .kicad_sch file that kicad-cli can open,
run ERC on, export a netlist from and export a BOM from. Connectivity is made
with local labels placed exactly on pin endpoints, so no wire geometry is
needed.

Run:
    python demo_projects/generated/generate_demos.py
"""
from __future__ import annotations

import uuid
from pathlib import Path

OUT_DIR = Path(__file__).resolve().parent


# --- symbol library definitions -------------------------------------------
# Each entry: lib_id -> (pins, body drawing, default footprint, description)
# pins: list of (number, name, electrical_type, x, y, rotation, length)

SYMBOLS: dict[str, dict] = {
    "Device:R": {
        "pins": [
            ("1", "~", "passive", 0, 3.81, 270, 1.27),
            ("2", "~", "passive", 0, -3.81, 90, 1.27),
        ],
        "body": """
			(rectangle (start -1.016 -2.54) (end 1.016 2.54)
				(stroke (width 0.254) (type default))
				(fill (type none))
			)""",
        "footprint": "Resistor_SMD:R_0603_1608Metric",
        "description": "Resistor",
    },
    "Device:C": {
        "pins": [
            ("1", "~", "passive", 0, 3.81, 270, 2.794),
            ("2", "~", "passive", 0, -3.81, 90, 2.794),
        ],
        "body": """
			(polyline (pts (xy -2.032 -0.762) (xy 2.032 -0.762))
				(stroke (width 0.508) (type default)) (fill (type none)))
			(polyline (pts (xy -2.032 0.762) (xy 2.032 0.762))
				(stroke (width 0.508) (type default)) (fill (type none)))""",
        "footprint": "Capacitor_SMD:C_0603_1608Metric",
        "description": "Unpolarized capacitor",
    },
    "Device:C_Polarized": {
        "pins": [
            ("1", "~", "passive", 0, 3.81, 270, 2.794),
            ("2", "~", "passive", 0, -3.81, 90, 2.794),
        ],
        "body": """
			(rectangle (start -2.286 0.508) (end 2.286 1.016)
				(stroke (width 0) (type default)) (fill (type outline)))
			(polyline (pts (xy -2.032 -0.762) (xy 2.032 -0.762))
				(stroke (width 0.508) (type default)) (fill (type none)))
			(polyline (pts (xy -1.778 2.286) (xy -0.762 2.286))
				(stroke (width 0.254) (type default)) (fill (type none)))
			(polyline (pts (xy -1.27 1.778) (xy -1.27 2.794))
				(stroke (width 0.254) (type default)) (fill (type none)))""",
        "footprint": "Capacitor_SMD:CP_Elec_6.3x7.7",
        "description": "Polarized capacitor",
    },
    "Device:L": {
        "pins": [
            ("1", "~", "passive", 0, 3.81, 270, 1.27),
            ("2", "~", "passive", 0, -3.81, 90, 1.27),
        ],
        "body": """
			(arc (start 0 -2.54) (mid 0.635 -1.905) (end 0 -1.27)
				(stroke (width 0.254) (type default)) (fill (type none)))
			(arc (start 0 -1.27) (mid 0.635 -0.635) (end 0 0)
				(stroke (width 0.254) (type default)) (fill (type none)))
			(arc (start 0 0) (mid 0.635 0.635) (end 0 1.27)
				(stroke (width 0.254) (type default)) (fill (type none)))
			(arc (start 0 1.27) (mid 0.635 1.905) (end 0 2.54)
				(stroke (width 0.254) (type default)) (fill (type none)))""",
        "footprint": "Inductor_SMD:L_12x12mm_H8mm",
        "description": "Inductor",
    },
    "Device:D_Schottky": {
        "pins": [
            ("1", "K", "passive", -3.81, 0, 0, 2.54),
            ("2", "A", "passive", 3.81, 0, 180, 2.54),
        ],
        "body": """
			(polyline (pts (xy 1.27 1.27) (xy 1.27 -1.27) (xy -1.27 0) (xy 1.27 1.27))
				(stroke (width 0.254) (type default)) (fill (type none)))
			(polyline (pts (xy -1.27 1.27) (xy -1.27 -1.27))
				(stroke (width 0.254) (type default)) (fill (type none)))
			(polyline (pts (xy -1.27 0) (xy -1.905 0.635) (xy -1.905 -0.635) (xy -1.27 0))
				(stroke (width 0.254) (type default)) (fill (type none)))""",
        "footprint": "Diode_SMD:D_SMA",
        "description": "Schottky diode",
    },
    "Device:D_TVS": {
        "pins": [
            ("1", "A1", "passive", -3.81, 0, 0, 2.54),
            ("2", "A2", "passive", 3.81, 0, 180, 2.54),
        ],
        "body": """
			(polyline (pts (xy 0 1.27) (xy 0 -1.27) (xy 1.27 0) (xy 0 1.27))
				(stroke (width 0.254) (type default)) (fill (type none)))
			(polyline (pts (xy 0 1.27) (xy 0 -1.27) (xy -1.27 0) (xy 0 1.27))
				(stroke (width 0.254) (type default)) (fill (type none)))
			(polyline (pts (xy -1.27 1.27) (xy -1.27 -1.27))
				(stroke (width 0.254) (type default)) (fill (type none)))
			(polyline (pts (xy 1.27 1.27) (xy 1.27 -1.27))
				(stroke (width 0.254) (type default)) (fill (type none)))""",
        "footprint": "Diode_SMD:D_SMA",
        "description": "Bidirectional transient-voltage-suppression diode",
    },
    "Device:Fuse": {
        "pins": [
            ("1", "~", "passive", 0, 3.81, 270, 1.27),
            ("2", "~", "passive", 0, -3.81, 90, 1.27),
        ],
        "body": """
			(rectangle (start -0.762 -2.54) (end 0.762 2.54)
				(stroke (width 0.254) (type default)) (fill (type none)))
			(polyline (pts (xy 0 2.54) (xy 0 -2.54))
				(stroke (width 0.254) (type default)) (fill (type none)))""",
        "footprint": "Fuse:Fuse_1206_3216Metric",
        "description": "Fuse",
    },
    "Device:LED": {
        "pins": [
            ("1", "K", "passive", -3.81, 0, 0, 2.54),
            ("2", "A", "passive", 3.81, 0, 180, 2.54),
        ],
        "body": """
			(polyline (pts (xy 1.27 1.27) (xy 1.27 -1.27) (xy -1.27 0) (xy 1.27 1.27))
				(stroke (width 0.254) (type default)) (fill (type none)))
			(polyline (pts (xy -1.27 1.27) (xy -1.27 -1.27))
				(stroke (width 0.254) (type default)) (fill (type none)))
			(polyline (pts (xy 1.778 1.778) (xy 3.048 3.048))
				(stroke (width 0.254) (type default)) (fill (type none)))
			(polyline (pts (xy 2.286 1.016) (xy 3.556 2.286))
				(stroke (width 0.254) (type default)) (fill (type none)))""",
        "footprint": "LED_SMD:LED_0603_1608Metric",
        "description": "Light emitting diode",
    },
    "Device:Crystal": {
        "pins": [
            ("1", "1", "passive", -3.81, 0, 0, 2.54),
            ("2", "2", "passive", 3.81, 0, 180, 2.54),
        ],
        "body": """
			(rectangle (start -1.143 -2.54) (end 1.143 2.54)
				(stroke (width 0.254) (type default)) (fill (type none)))
			(polyline (pts (xy -2.54 2.54) (xy -2.54 -2.54))
				(stroke (width 0.508) (type default)) (fill (type none)))
			(polyline (pts (xy 2.54 2.54) (xy 2.54 -2.54))
				(stroke (width 0.508) (type default)) (fill (type none)))""",
        "footprint": "Crystal:Crystal_HC49-4H_Vertical",
        "description": "Two pin crystal",
    },
    "Switch:SW_Push": {
        "pins": [
            ("1", "1", "passive", -5.08, 0, 0, 2.54),
            ("2", "2", "passive", 5.08, 0, 180, 2.54),
        ],
        "body": """
			(circle (center -2.032 0) (radius 0.508)
				(stroke (width 0) (type default)) (fill (type none)))
			(circle (center 2.032 0) (radius 0.508)
				(stroke (width 0) (type default)) (fill (type none)))
			(polyline (pts (xy 0 1.27) (xy 0 3.048))
				(stroke (width 0) (type default)) (fill (type none)))
			(polyline (pts (xy -2.54 1.27) (xy 2.54 1.27))
				(stroke (width 0) (type default)) (fill (type none)))""",
        "footprint": "Button_Switch_SMD:SW_SPST_B3U-1000P",
        "description": "Push button switch, generic, two pins",
    },
    "Connector_Generic:Conn_01x02": {
        "pins": [
            ("1", "Pin_1", "passive", -5.08, 0, 0, 3.81),
            ("2", "Pin_2", "passive", -5.08, -2.54, 0, 3.81),
        ],
        "body": """
			(rectangle (start -1.27 1.27) (end 1.27 -3.81)
				(stroke (width 0.254) (type default)) (fill (type background)))
			(rectangle (start -1.27 0) (end 0 -0.254)
				(stroke (width 0.1524) (type default)) (fill (type none)))
			(rectangle (start -1.27 -2.54) (end 0 -2.794)
				(stroke (width 0.1524) (type default)) (fill (type none)))""",
        "footprint": "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical",
        "description": "Generic connector, single row, 01x02",
    },
    "Connector_Generic:Conn_01x03": {
        "pins": [
            ("1", "Pin_1", "passive", -5.08, 2.54, 0, 3.81),
            ("2", "Pin_2", "passive", -5.08, 0, 0, 3.81),
            ("3", "Pin_3", "passive", -5.08, -2.54, 0, 3.81),
        ],
        "body": """
			(rectangle (start -1.27 3.81) (end 1.27 -3.81)
				(stroke (width 0.254) (type default)) (fill (type background)))
			(rectangle (start -1.27 2.54) (end 0 2.286)
				(stroke (width 0.1524) (type default)) (fill (type none)))
			(rectangle (start -1.27 0) (end 0 -0.254)
				(stroke (width 0.1524) (type default)) (fill (type none)))
			(rectangle (start -1.27 -2.54) (end 0 -2.794)
				(stroke (width 0.1524) (type default)) (fill (type none)))""",
        "footprint": "Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical",
        "description": "Generic connector, single row, 01x03",
    },
    "Regulator_Switching:LM2596S-5": {
        "pins": [
            ("1", "VIN", "power_in", -12.7, 2.54, 0, 2.54),
            ("2", "OUT", "output", 12.7, -2.54, 180, 2.54),
            ("3", "GND", "power_in", 0, -7.62, 90, 2.54),
            ("4", "FB", "input", 12.7, 2.54, 180, 2.54),
            ("5", "~{ON}/OFF", "input", -12.7, -2.54, 0, 2.54),
        ],
        "body": """
			(rectangle (start -10.16 5.08) (end 10.16 -5.08)
				(stroke (width 0.254) (type default)) (fill (type background)))""",
        "footprint": "Package_TO_SOT_SMD:TO-263-5_TabPin3",
        "description": "5V 3A Step-Down Voltage Regulator, TO-263",
    },
    "MCU_Microchip_ATtiny:ATtiny85-20P": {
        "pins": [
            ("1", "~{RESET}/PB5", "bidirectional", 15.24, -5.08, 180, 2.54),
            ("2", "XTAL1/PB3", "bidirectional", 15.24, 0, 180, 2.54),
            ("3", "XTAL2/PB4", "bidirectional", 15.24, -2.54, 180, 2.54),
            ("4", "GND", "power_in", 0, -15.24, 90, 2.54),
            ("5", "AREF/PB0", "bidirectional", 15.24, 7.62, 180, 2.54),
            ("6", "PB1", "bidirectional", 15.24, 5.08, 180, 2.54),
            ("7", "PB2", "bidirectional", 15.24, 2.54, 180, 2.54),
            ("8", "VCC", "power_in", 0, 15.24, 270, 2.54),
        ],
        "body": """
			(rectangle (start -12.7 12.7) (end 12.7 -12.7)
				(stroke (width 0.254) (type default)) (fill (type background)))""",
        "footprint": "Package_DIP:DIP-8_W7.62mm",
        "description": "20MHz, 8kB Flash, 512B SRAM, 512B EEPROM, debugWIRE, DIP-8",
    },
    "Amplifier_Operational:LM358": {
        "pins": [
            ("1", "~", "output", 7.62, -2.54, 180, 2.54),
            ("2", "-", "input", -7.62, -2.54, 0, 2.54),
            ("3", "+", "input", -7.62, 2.54, 0, 2.54),
            ("4", "V-", "power_in", -2.54, -7.62, 90, 3.81),
            ("5", "+", "input", 2.54, 7.62, 270, 2.54),
            ("6", "-", "input", 5.08, 7.62, 270, 2.54),
            ("7", "V+", "power_in", -2.54, 7.62, 270, 3.81),
            ("8", "~", "output", 7.62, 5.08, 180, 2.54),
        ],
        "body": """
			(polyline (pts (xy -5.08 5.08) (xy 5.08 0) (xy -5.08 -5.08) (xy -5.08 5.08))
				(stroke (width 0.254) (type default)) (fill (type background)))""",
        "footprint": "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm",
        "description": "Dual operational amplifier",
    },
    "Transistor_BJT:Q_NPN_BCE": {
        "pins": [
            ("1", "B", "input", -5.08, 0, 0, 2.54),
            ("2", "C", "passive", 2.54, 5.08, 270, 2.54),
            ("3", "E", "passive", 2.54, -5.08, 90, 2.54),
        ],
        "body": """
			(polyline (pts (xy 0.635 0.635) (xy 2.54 2.54))
				(stroke (width 0.254) (type default)) (fill (type none)))
			(polyline (pts (xy 0.635 -0.635) (xy 2.54 -2.54))
				(stroke (width 0.254) (type default)) (fill (type none)))
			(polyline (pts (xy 0.635 1.905) (xy 0.635 -1.905))
				(stroke (width 0.508) (type default)) (fill (type none)))
			(polyline (pts (xy 2.54 2.54) (xy 2.54 5.08))
				(stroke (width 0) (type default)) (fill (type none)))
			(polyline (pts (xy 2.54 -2.54) (xy 2.54 -5.08))
				(stroke (width 0) (type default)) (fill (type none)))
			(polyline (pts (xy 1.27 -1.905) (xy 2.54 -2.54) (xy 1.905 -1.27) (xy 1.27 -1.905))
				(stroke (width 0) (type default)) (fill (type outline)))""",
        "footprint": "Package_TO_SOT_SMD:SOT-23",
        "description": "NPN transistor, base/collector/emitter",
    },
}


# --- power symbols --------------------------------------------------------

POWER_SYMBOLS = {
    "power:GND": {
        "value": "GND",
        "pin_name": "GND",
        "pin_type": "power_in",
        "body": """
			(polyline (pts (xy 0 0) (xy 0 -1.27) (xy 1.27 -1.27) (xy 0 -2.54) (xy -1.27 -1.27) (xy 0 -1.27))
				(stroke (width 0) (type default)) (fill (type none)))""",
    },
    "power:+12V": {
        "value": "+12V",
        "pin_name": "+12V",
        "pin_type": "power_in",
        "body": """
			(polyline (pts (xy -0.762 1.27) (xy 0 2.54))
				(stroke (width 0) (type default)) (fill (type none)))
			(polyline (pts (xy 0 0) (xy 0 2.54))
				(stroke (width 0) (type default)) (fill (type none)))
			(polyline (pts (xy 0 2.54) (xy 0.762 1.27))
				(stroke (width 0) (type default)) (fill (type none)))""",
    },
    "power:+5V": {
        "value": "+5V",
        "pin_name": "+5V",
        "pin_type": "power_in",
        "body": """
			(polyline (pts (xy -0.762 1.27) (xy 0 2.54))
				(stroke (width 0) (type default)) (fill (type none)))
			(polyline (pts (xy 0 0) (xy 0 2.54))
				(stroke (width 0) (type default)) (fill (type none)))
			(polyline (pts (xy 0 2.54) (xy 0.762 1.27))
				(stroke (width 0) (type default)) (fill (type none)))""",
    },
    "power:+3V3": {
        "value": "+3V3",
        "pin_name": "+3V3",
        "pin_type": "power_in",
        "body": """
			(polyline (pts (xy -0.762 1.27) (xy 0 2.54))
				(stroke (width 0) (type default)) (fill (type none)))
			(polyline (pts (xy 0 0) (xy 0 2.54))
				(stroke (width 0) (type default)) (fill (type none)))
			(polyline (pts (xy 0 2.54) (xy 0.762 1.27))
				(stroke (width 0) (type default)) (fill (type none)))""",
    },
    "power:PWR_FLAG": {
        "value": "PWR_FLAG",
        "pin_name": "~",
        "pin_type": "power_out",
        "body": """
			(polyline (pts (xy 0 0) (xy 0 1.27) (xy -1.016 1.905) (xy 0 2.54) (xy 1.016 1.905) (xy 0 1.27))
				(stroke (width 0) (type default)) (fill (type none)))""",
    },
}


def _uuid() -> str:
    return str(uuid.uuid4())


def _lib_symbol(lib_id: str) -> str:
    """Render one lib_symbols entry."""
    if lib_id in POWER_SYMBOLS:
        spec = POWER_SYMBOLS[lib_id]
        name = lib_id.split(":", 1)[1]
        is_flag = name == "PWR_FLAG"
        ref_prefix = "#FLG" if is_flag else "#PWR"
        return f"""
		(symbol "{lib_id}"
			(power)
			(pin_numbers hide)
			(pin_names (offset 0) (hide yes))
			(exclude_from_sim no)
			(in_bom yes)
			(on_board yes)
			(property "Reference" "{ref_prefix}"
				(at 0 -3.81 0)
				(effects (font (size 1.27 1.27)) (hide yes))
			)
			(property "Value" "{spec['value']}"
				(at 0 3.556 0)
				(effects (font (size 1.27 1.27)))
			)
			(property "Footprint" ""
				(at 0 0 0)
				(effects (font (size 1.27 1.27)) (hide yes))
			)
			(property "Datasheet" ""
				(at 0 0 0)
				(effects (font (size 1.27 1.27)) (hide yes))
			)
			(property "Description" "Power symbol"
				(at 0 0 0)
				(effects (font (size 1.27 1.27)) (hide yes))
			)
			(symbol "{name}_0_1"{spec['body']}
			)
			(symbol "{name}_1_1"
				(pin {spec['pin_type']} line (at 0 0 90) (length 0)
					(name "{spec['pin_name']}" (effects (font (size 1.27 1.27))))
					(number "1" (effects (font (size 1.27 1.27))))
				)
			)
		)"""

    spec = SYMBOLS[lib_id]
    name = lib_id.split(":", 1)[1]
    pin_lines = []
    for number, pin_name, etype, x, y, rot, length in spec["pins"]:
        pin_lines.append(f"""
				(pin {etype} line (at {x} {y} {rot}) (length {length})
					(name "{pin_name}" (effects (font (size 1.27 1.27))))
					(number "{number}" (effects (font (size 1.27 1.27))))
				)""")
    return f"""
		(symbol "{lib_id}"
			(pin_numbers hide)
			(pin_names (offset 0.254))
			(exclude_from_sim no)
			(in_bom yes)
			(on_board yes)
			(property "Reference" "{name[0]}"
				(at 0 5.08 0)
				(effects (font (size 1.27 1.27)))
			)
			(property "Value" "{name}"
				(at 0 -5.08 0)
				(effects (font (size 1.27 1.27)))
			)
			(property "Footprint" "{spec['footprint']}"
				(at 0 0 0)
				(effects (font (size 1.27 1.27)) (hide yes))
			)
			(property "Datasheet" "~"
				(at 0 0 0)
				(effects (font (size 1.27 1.27)) (hide yes))
			)
			(property "Description" "{spec['description']}"
				(at 0 0 0)
				(effects (font (size 1.27 1.27)) (hide yes))
			)
			(symbol "{name}_0_1"{spec['body']}
			)
			(symbol "{name}_1_1"{''.join(pin_lines)}
			)
		)"""


class Schematic:
    """Builds one .kicad_sch file."""

    def __init__(self, title: str, project: str) -> None:
        self.title = title
        self.project = project
        self.root_uuid = _uuid()
        self.lib_ids: list[str] = []
        self.instances: list[str] = []
        self.labels: list[str] = []
        self.power_count = 0

    def _use_lib(self, lib_id: str) -> None:
        if lib_id not in self.lib_ids:
            self.lib_ids.append(lib_id)

    def component(
        self,
        lib_id: str,
        ref: str,
        value: str,
        x: float,
        y: float,
        footprint: str = "",
    ) -> dict[str, tuple[float, float]]:
        """Place a component; returns pin number -> absolute endpoint."""
        self._use_lib(lib_id)
        spec = SYMBOLS[lib_id]
        # Snap to the 1.27 mm schematic grid so every pin endpoint is on-grid.
        x = round(x / 1.27) * 1.27
        y = round(y / 1.27) * 1.27
        pin_lines = "\n".join(
            f'\t\t(pin "{p[0]}"\n\t\t\t(uuid "{_uuid()}")\n\t\t)'
            for p in spec["pins"]
        )
        fp = footprint or spec["footprint"]
        self.instances.append(f"""
	(symbol
		(lib_id "{lib_id}")
		(at {x} {y} 0)
		(unit 1)
		(exclude_from_sim no)
		(in_bom yes)
		(on_board yes)
		(dnp no)
		(uuid "{_uuid()}")
		(property "Reference" "{ref}"
			(at {x + 2.54} {y - 1.27} 0)
			(effects (font (size 1.27 1.27)) (justify left))
		)
		(property "Value" "{value}"
			(at {x + 2.54} {y + 1.27} 0)
			(effects (font (size 1.27 1.27)) (justify left))
		)
		(property "Footprint" "{fp}"
			(at {x} {y} 0)
			(effects (font (size 1.27 1.27)) (hide yes))
		)
		(property "Datasheet" "~"
			(at {x} {y} 0)
			(effects (font (size 1.27 1.27)) (hide yes))
		)
		(property "Description" "{spec['description']}"
			(at {x} {y} 0)
			(effects (font (size 1.27 1.27)) (hide yes))
		)
{pin_lines}
		(instances
			(project "{self.project}"
				(path "/{self.root_uuid}"
					(reference "{ref}")
					(unit 1)
				)
			)
		)
	)""")
        endpoints: dict[str, tuple[float, float]] = {}
        for number, _name, _etype, px, py, rot, length in spec["pins"]:
            # In the schematic the Y axis is flipped relative to the symbol
            # library, and the pin's (at x y) position is its connection tip.
            endpoints[number] = (x + px, y - py)
        return endpoints

    def power(self, lib_id: str, x: float, y: float) -> None:
        """Place a power symbol at (x, y); its pin is at exactly (x, y)."""
        self._use_lib(lib_id)
        self.power_count += 1
        is_flag = lib_id.endswith("PWR_FLAG")
        ref = f"#FLG{self.power_count:04d}" if is_flag else f"#PWR{self.power_count:04d}"
        spec = POWER_SYMBOLS[lib_id]
        self.instances.append(f"""
	(symbol
		(lib_id "{lib_id}")
		(at {x} {y} 0)
		(unit 1)
		(exclude_from_sim no)
		(in_bom yes)
		(on_board yes)
		(dnp no)
		(uuid "{_uuid()}")
		(property "Reference" "{ref}"
			(at {x} {y + 3.81} 0)
			(effects (font (size 1.27 1.27)) (hide yes))
		)
		(property "Value" "{spec['value']}"
			(at {x} {y - 3.81} 0)
			(effects (font (size 1.27 1.27)))
		)
		(property "Footprint" ""
			(at {x} {y} 0)
			(effects (font (size 1.27 1.27)) (hide yes))
		)
		(property "Datasheet" ""
			(at {x} {y} 0)
			(effects (font (size 1.27 1.27)) (hide yes))
		)
		(property "Description" "Power symbol"
			(at {x} {y} 0)
			(effects (font (size 1.27 1.27)) (hide yes))
		)
		(pin "1"
			(uuid "{_uuid()}")
		)
		(instances
			(project "{self.project}"
				(path "/{self.root_uuid}"
					(reference "{ref}")
					(unit 1)
				)
			)
		)
	)""")

    def label(self, name: str, x: float, y: float) -> None:
        self.labels.append(f"""
	(label "{name}"
		(at {x} {y} 0)
		(effects (font (size 1.27 1.27)) (justify left bottom))
		(uuid "{_uuid()}")
	)""")

    def no_connect(self, x: float, y: float) -> None:
        """Place a no-connect flag on a pin endpoint."""
        self.labels.append(f"""
	(no_connect
		(at {x} {y})
		(uuid "{_uuid()}")
	)""")

    def net(self, name: str, *endpoints: tuple[float, float]) -> None:
        """Attach one local label to every endpoint of a net."""
        for x, y in endpoints:
            self.label(name, x, y)

    def render(self) -> str:
        libs = "".join(_lib_symbol(lib_id) for lib_id in self.lib_ids)
        body = "".join(self.instances) + "".join(self.labels)
        return f"""(kicad_sch
	(version 20250114)
	(generator "eeschema")
	(generator_version "10.0")
	(uuid "{self.root_uuid}")
	(paper "A4")
	(title_block
		(title "{self.title}")
		(rev "1.0")
	)
	(lib_symbols{libs}
	)
{body}
	(sheet_instances
		(path "/"
			(page "1")
		)
	)
	(embedded_fonts no)
)
"""


# --- demo 1: power module ------------------------------------------------

def build_power_module() -> Schematic:
    """12V -> 5V buck converter with input protection and status LED."""
    sch = Schematic("Power Module 12V to 5V (LM2596)", "power_module")

    j1 = sch.component("Connector_Generic:Conn_01x02", "J1", "12V_IN", 30, 60)
    f1 = sch.component("Device:Fuse", "F1", "2A", 45, 60)
    d1 = sch.component("Device:D_TVS", "D1", "SMAJ15A", 55, 70)
    c1 = sch.component("Device:C_Polarized", "C1", "470uF/25V", 65, 60)
    u1 = sch.component("Regulator_Switching:LM2596S-5", "U1", "LM2596S-5", 90, 60)
    d2 = sch.component("Device:D_Schottky", "D2", "SS34", 105, 70)
    l1 = sch.component("Device:L", "L1", "33uH", 105, 55)
    c2 = sch.component("Device:C_Polarized", "C2", "220uF/10V", 120, 60)
    c3 = sch.component("Device:C", "C3", "100nF", 130, 60)
    r1 = sch.component("Device:R", "R1", "1k", 140, 55)
    d3 = sch.component("Device:LED", "D3", "PWR", 140, 70)
    j2 = sch.component("Connector_Generic:Conn_01x02", "J2", "5V_OUT", 155, 60)

    # Input: J1.1 -> F1.1, F1.2 -> VIN rail.
    sch.net("VIN_FUSED", j1["1"], f1["1"])
    sch.net("VIN", f1["2"], d1["1"], c1["1"], u1["1"])
    # PWR_FLAG tells ERC the fused input is a power source.
    sch.power("power:PWR_FLAG", *f1["2"])
    # D1.2 and C1.2 to GND.
    sch.power("power:GND", *d1["2"])
    sch.power("power:GND", *c1["2"])
    sch.power("power:PWR_FLAG", *d1["2"])
    # Switching node: U1.2 -> L1.1 and D2.1 (cathode).
    sch.net("SW", u1["2"], l1["1"], d2["1"])
    sch.power("power:GND", *d2["2"])
    # Output rail: L1.2 -> C2.1, C3.1, R1.1, J2.1, U1.4 (feedback).
    sch.net("+5V", l1["2"], c2["1"], c3["1"], r1["1"], j2["1"], u1["4"])
    sch.power("power:GND", *c2["2"])
    sch.power("power:GND", *c3["2"])
    # Status LED: R1.2 -> D3.2 (anode), D3.1 (cathode) -> GND.
    sch.net("LED_A", r1["2"], d3["2"])
    sch.power("power:GND", *d3["1"])
    # U1 ground and enable.
    sch.power("power:GND", *u1["3"])
    sch.power("power:GND", *u1["5"])
    # Output connector return.
    sch.power("power:GND", *j2["2"])
    # Input connector return.
    sch.power("power:GND", *j1["2"])
    return sch


# --- demo 2: control module ----------------------------------------------

def build_control_module() -> Schematic:
    """ATtiny85 controller with reset, decoupling, status LED and relay driver."""
    sch = Schematic("Control Module (ATtiny85)", "control_module")

    u1 = sch.component("MCU_Microchip_ATtiny:ATtiny85-20P", "U1", "ATtiny85-20P", 80, 80)
    c1 = sch.component("Device:C", "C1", "100nF", 55, 70)
    r1 = sch.component("Device:R", "R1", "10k", 55, 90)
    sw1 = sch.component("Switch:SW_Push", "SW1", "RESET", 40, 90)
    r2 = sch.component("Device:R", "R2", "330R", 105, 65)
    d1 = sch.component("Device:LED", "D1", "STATUS", 120, 65)
    r3 = sch.component("Device:R", "R3", "1k", 105, 95)
    q1 = sch.component("Transistor_BJT:Q_NPN_BCE", "Q1", "BC817", 120, 95)
    d2 = sch.component("Device:D_Schottky", "D2", "1N4148", 135, 105)
    j1 = sch.component("Connector_Generic:Conn_01x02", "J1", "RELAY", 150, 95)

    # Power: +5V to VCC and decoupling; GND to GND.
    sch.power("power:+5V", *u1["8"])
    sch.power("power:+5V", *c1["1"])
    sch.power("power:PWR_FLAG", *u1["8"])
    sch.power("power:GND", *c1["2"])
    sch.power("power:GND", *u1["4"])
    sch.power("power:PWR_FLAG", *c1["2"])
    # Reset: R1 pull-up, SW1 to GND.
    sch.net("RESET", u1["1"], r1["2"], sw1["1"])
    sch.power("power:+5V", *r1["1"])
    sch.power("power:GND", *sw1["2"])
    # Status LED on PB1: R2 -> D1 anode, D1 cathode -> GND.
    sch.net("LED_CTRL", u1["6"], r2["1"])
    sch.net("LED_A", r2["2"], d1["2"])
    sch.power("power:GND", *d1["1"])
    # Relay driver on PB2: R3 -> Q1 base, Q1 collector -> relay, flyback diode.
    sch.net("RELAY_CTRL", u1["7"], r3["1"])
    sch.net("Q1_BASE", r3["2"], q1["1"])
    sch.net("RELAY_COIL", q1["2"], d2["1"], j1["1"])
    sch.power("power:+5V", *d2["2"])
    sch.power("power:GND", *q1["3"])
    sch.power("power:GND", *j1["2"])
    # Unused MCU pins marked no-connect.
    sch.no_connect(*u1["5"])
    sch.no_connect(*u1["2"])
    sch.no_connect(*u1["3"])
    return sch


# --- demo 3: signal module -----------------------------------------------

def build_signal_module() -> Schematic:
    """LM358 non-inverting amplifier with RC low-pass filter and ADC output."""
    sch = Schematic("Signal Module (LM358 Amplifier)", "signal_module")

    j1 = sch.component("Connector_Generic:Conn_01x03", "J1", "SENSOR_IN", 30, 80)
    r1 = sch.component("Device:R", "R1", "10k", 45, 70)
    c1 = sch.component("Device:C", "C1", "100nF", 45, 85)
    u1 = sch.component("Amplifier_Operational:LM358", "U1", "LM358", 75, 80)
    r2 = sch.component("Device:R", "R2", "10k", 60, 100)
    r3 = sch.component("Device:R", "R3", "100k", 75, 100)
    c2 = sch.component("Device:C", "C2", "10pF", 90, 100)
    r4 = sch.component("Device:R", "R4", "1k", 105, 80)
    c3 = sch.component("Device:C", "C3", "10nF", 105, 95)
    j2 = sch.component("Connector_Generic:Conn_01x02", "J2", "ADC_OUT", 125, 80)

    # Sensor input: J1.1 -> RC low-pass -> op-amp + input.
    sch.net("SENSOR_RAW", j1["1"], r1["1"])
    sch.net("SENSOR_FILTERED", r1["2"], c1["1"], u1["3"])
    sch.power("power:GND", *c1["2"])
    # Non-inverting gain: feedback R3 from output to - input, R2 to GND.
    sch.net("FB_NODE", u1["2"], r2["1"], r3["1"], c2["2"])
    sch.power("power:GND", *r2["2"])
    sch.net("AMP_OUT", u1["1"], r3["2"], c2["1"], r4["1"])
    # Output RC filter to the ADC connector.
    sch.net("ADC_FILTERED", r4["2"], c3["1"], j2["1"])
    sch.power("power:GND", *c3["2"])
    sch.power("power:GND", *j2["2"])
    # Supply rails and unused second op-amp wired as a unity-gain follower
    # so no input pin is left floating.
    sch.power("power:+5V", *u1["7"])
    sch.power("power:PWR_FLAG", *u1["7"])
    sch.power("power:GND", *u1["4"])
    sch.power("power:PWR_FLAG", *u1["4"])
    sch.power("power:GND", *j1["2"])
    sch.power("power:+5V", *j1["3"])
    sch.net("OP2_FOLLOWER", u1["5"], u1["6"], u1["8"])
    return sch


def main() -> None:
    demos = {
        "power_module": build_power_module(),
        "control_module": build_control_module(),
        "signal_module": build_signal_module(),
    }
    for name, sch in demos.items():
        target = OUT_DIR / f"{name}.kicad_sch"
        target.write_text(sch.render(), encoding="utf-8")
        print(f"wrote {target}")


if __name__ == "__main__":
    main()
