"""Generate the sensor_module demo: ATtiny85 thermostat with NTC input.

A complete new project built from scratch:

  - J1: +5V power input
  - U1: ATtiny85 controller with reset pull-up and decoupling
  - R3/R4 + C2: NTC voltage divider and filter on ADC2
  - J2: NTC sensor connector
  - R2 + D1: status LED on PB1
  - R5 + Q1 + D2 + J3: relay driver with flyback diode

Run:
    python tests/demo_circuits/generate_sensor_module.py
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from generate_demos import Schematic  # noqa: E402

OUT_DIR = HERE


def build_sensor_module() -> Schematic:
    """ATtiny85 thermostat: NTC divider, status LED and relay driver."""
    sch = Schematic("Sensor Module (ATtiny85 Thermostat)", "sensor_module")

    j1 = sch.component("Connector_Generic:Conn_01x02", "J1", "5V_IN", 30, 60)
    u1 = sch.component("MCU_Microchip_ATtiny:ATtiny85-20P", "U1",
                       "ATtiny85-20P", 80, 80)
    c1 = sch.component("Device:C", "C1", "100nF", 55, 70)
    r1 = sch.component("Device:R", "R1", "10k", 55, 90)
    sw1 = sch.component("Switch:SW_Push", "SW1", "RESET", 40, 90)
    r2 = sch.component("Device:R", "R2", "330R", 105, 65)
    d1 = sch.component("Device:LED", "D1", "STATUS", 120, 65)
    r3 = sch.component("Device:R", "R3", "10k", 105, 110)
    r4 = sch.component("Device:R", "R4", "10k", 120, 110)
    c2 = sch.component("Device:C", "C2", "100nF", 135, 110)
    j2 = sch.component("Connector_Generic:Conn_01x02", "J2", "NTC", 150, 110)
    r5 = sch.component("Device:R", "R5", "1k", 105, 95)
    q1 = sch.component("Transistor_BJT:Q_NPN_BCE", "Q1", "BC817", 120, 95)
    d2 = sch.component("Device:D_Schottky", "D2", "1N4148", 135, 95)
    j3 = sch.component("Connector_Generic:Conn_01x02", "J3", "RELAY", 150, 95)

    # Power: +5V input to VCC and decoupling; GND to GND.
    sch.power("power:+5V", *j1["1"])
    sch.power("power:+5V", *u1["8"])
    sch.power("power:+5V", *c1["1"])
    sch.power("power:PWR_FLAG", *j1["1"])
    sch.power("power:GND", *c1["2"])
    sch.power("power:GND", *u1["4"])
    sch.power("power:PWR_FLAG", *c1["2"])
    sch.power("power:GND", *j1["2"])

    # Reset: R1 pull-up, SW1 to GND.
    sch.net("RESET", u1["1"], r1["2"], sw1["1"])
    sch.power("power:+5V", *r1["1"])
    sch.power("power:GND", *sw1["2"])

    # Status LED on PB1: R2 -> D1 anode, D1 cathode -> GND.
    sch.net("LED_CTRL", u1["6"], r2["1"])
    sch.net("LED_A", r2["2"], d1["2"])
    sch.power("power:GND", *d1["1"])

    # NTC divider on ADC2 (PB4): R3 from +5V, R4 to GND, C2 filter.
    sch.net("NTC_TOP", r3["1"], r4["1"], c2["1"], u1["3"], j2["1"])
    sch.power("power:+5V", *r3["2"])
    sch.power("power:GND", *r4["2"])
    sch.power("power:GND", *c2["2"])
    sch.power("power:GND", *j2["2"])

    # Relay driver on PB2: R5 -> Q1 base, Q1 collector -> relay, flyback.
    sch.net("RELAY_CTRL", u1["7"], r5["1"])
    sch.net("Q1_BASE", r5["2"], q1["1"])
    sch.net("RELAY_COIL", q1["2"], d2["1"], j3["1"])
    sch.power("power:+5V", *d2["2"])
    sch.power("power:GND", *q1["3"])
    sch.power("power:GND", *j3["2"])

    # Unused MCU pins marked no-connect.
    sch.no_connect(*u1["5"])
    sch.no_connect(*u1["2"])
    return sch


def main() -> None:
    sch = build_sensor_module()
    target = OUT_DIR / "sensor_module.kicad_sch"
    target.write_text(sch.render(), encoding="utf-8")
    print(f"wrote {target}")


if __name__ == "__main__":
    main()
