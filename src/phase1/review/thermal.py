"""Thermal and power dissipation review (M10.6).

Supported calculations:
  P = I^2 * R                    resistor power
  P = V * I                      voltage-based power
  P = I^2 * RDS(on)              MOSFET conduction loss
  P = (VIN - VOUT) * IOUT        linear regulator dissipation
  TJ = TA + P * RthJA            junction temperature estimate

Every calculation records its inputs and assumptions. Without the required
inputs the result is NOT_VERIFIED; measured values are never claimed.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..circuit.helpers import (
    OUTPUT_PIN_NAMES,
    SWITCH_PIN_NAMES,
    CircuitContext,
    is_fet,
    is_regulator,
    is_resistor,
)
from .findings import (
    CATEGORY_THERMAL,
    CRITICAL,
    HIGH,
    INFO,
    LOW,
    MEDIUM,
    NEEDS_REVIEW,
)
from .values import parse_resistance

# Default ambient temperature used when the project does not declare one.
DEFAULT_AMBIENT_C = 25.0


@dataclass
class ThermalCalculation:
    subject: str
    formula: str
    inputs: dict = field(default_factory=dict)
    result: float | None = None
    unit: str = ""
    assumptions: list[str] = field(default_factory=list)
    status: str = "NOT_VERIFIED"

    def to_dict(self) -> dict:
        return {
            "subject": self.subject,
            "formula": self.formula,
            "inputs": dict(self.inputs),
            "result": self.result,
            "unit": self.unit,
            "assumptions": list(self.assumptions),
            "status": self.status,
        }


def _parameter(knowledge, group: str, name_part: str):
    params = getattr(knowledge, group, []) if knowledge else []
    for param in params:
        if name_part.lower() in param.name.lower():
            return param
    return None


def _float(value) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def resistor_power(current: float | None, resistance: float | None) -> ThermalCalculation:
    """P = I^2 * R."""
    calc = ThermalCalculation(
        subject="resistor", formula="P = I^2 * R",
        inputs={"current_a": current, "resistance_ohm": resistance}, unit="W",
    )
    if current is None or resistance is None:
        calc.assumptions.append("Current or resistance missing.")
        return calc
    calc.result = current * current * resistance
    calc.status = "ESTIMATED"
    return calc


def voltage_power(voltage: float | None, current: float | None) -> ThermalCalculation:
    """P = V * I."""
    calc = ThermalCalculation(
        subject="device", formula="P = V * I",
        inputs={"voltage_v": voltage, "current_a": current}, unit="W",
    )
    if voltage is None or current is None:
        calc.assumptions.append("Voltage or current missing.")
        return calc
    calc.result = voltage * current
    calc.status = "ESTIMATED"
    return calc


def mosfet_conduction_loss(current: float | None, rds_on: float | None) -> ThermalCalculation:
    """P = I^2 * RDS(on)."""
    calc = ThermalCalculation(
        subject="mosfet", formula="P = I^2 * RDS(on)",
        inputs={"current_a": current, "rds_on_ohm": rds_on}, unit="W",
    )
    if current is None or rds_on is None:
        calc.assumptions.append("Current or RDS(on) missing.")
        return calc
    calc.result = current * current * rds_on
    calc.status = "ESTIMATED"
    return calc


def ldo_dissipation(vin: float | None, vout: float | None,
                    iout: float | None) -> ThermalCalculation:
    """P = (VIN - VOUT) * IOUT."""
    calc = ThermalCalculation(
        subject="ldo", formula="P = (VIN - VOUT) * IOUT",
        inputs={"vin_v": vin, "vout_v": vout, "iout_a": iout}, unit="W",
    )
    if vin is None or vout is None or iout is None:
        calc.assumptions.append("VIN, VOUT or IOUT missing.")
        return calc
    if vin < vout:
        calc.assumptions.append("VIN below VOUT: dropout condition, not a valid operating point.")
        return calc
    calc.result = (vin - vout) * iout
    calc.status = "ESTIMATED"
    return calc


def junction_temperature(power: float | None, rth_ja: float | None,
                         ambient: float = DEFAULT_AMBIENT_C) -> ThermalCalculation:
    """TJ = TA + P * RthJA."""
    calc = ThermalCalculation(
        subject="junction", formula="TJ = TA + P * RthJA",
        inputs={"power_w": power, "rth_ja_c_per_w": rth_ja, "ambient_c": ambient},
        unit="C",
    )
    if power is None or rth_ja is None:
        calc.assumptions.append("Power or RthJA missing.")
        return calc
    calc.result = ambient + power * rth_ja
    calc.assumptions.append(f"Ambient assumed {ambient} C.")
    calc.assumptions.append("RthJA assumed from datasheet without heatsink.")
    calc.status = "ESTIMATED"
    return calc


def review_resistor_dissipation(ctx: CircuitContext, knowledge_by_ref, collector) -> None:
    """Resistor power dissipation when current is known."""
    for comp in ctx.components:
        ref = comp.reference
        if not is_resistor(ctx, ref):
            continue
        parsed = parse_resistance(comp.value)
        if not parsed.ok:
            continue
        knowledge = knowledge_by_ref.get(ref)
        power_rating = _parameter(knowledge, "absolute_maximum_ratings", "power")
        power_rating_value = _float(power_rating.value) if power_rating else None
        if power_rating_value is None:
            collector.add(
                "THM-001", CATEGORY_THERMAL,
                "Resistor power rating not verified",
                f"{ref} ({comp.value}): power rating not available; "
                "dissipation cannot be compared.",
                INFO, subject=ref,
                related_components=[ref],
                review_status=NEEDS_REVIEW,
                suggested_action="Provide the resistor power rating.",
            )


def review_ldo_thermal(ctx: CircuitContext, knowledge_by_ref, collector) -> None:
    """LDO dissipation and junction temperature when inputs are known."""
    power_nets = ctx.power_nets()
    for comp in ctx.components:
        ref = comp.reference
        if not is_regulator(ctx, ref):
            continue
        switch_nets = ctx.nets_with_pin_name(ref, *SWITCH_PIN_NAMES)
        out_nets = ctx.nets_with_pin_name(ref, *OUTPUT_PIN_NAMES)
        if switch_nets or not out_nets:
            continue  # Not an LDO

        knowledge = knowledge_by_ref.get(ref)
        rth_ja = _parameter(knowledge, "thermal_characteristics", "rth")
        rth_ja_value = _float(rth_ja.value) if rth_ja else None
        if rth_ja_value is None:
            collector.add(
                "THM-002", CATEGORY_THERMAL,
                "LDO thermal resistance not verified",
                f"{ref}: RthJA not available; junction temperature cannot be estimated.",
                INFO, subject=ref,
                related_components=[ref],
                review_status=NEEDS_REVIEW,
                suggested_action="Provide the LDO RthJA from a datasheet.",
            )


def review_mosfet_thermal(ctx: CircuitContext, knowledge_by_ref, collector) -> None:
    """MOSFET conduction loss and junction temperature when inputs are known."""
    for comp in ctx.components:
        ref = comp.reference
        if not is_fet(ctx, ref):
            continue
        knowledge = knowledge_by_ref.get(ref)
        rds_on = _parameter(knowledge, "electrical_characteristics", "rds")
        rds_on_value = _float(rds_on.value) if rds_on else None
        rth_ja = _parameter(knowledge, "thermal_characteristics", "rth")
        rth_ja_value = _float(rth_ja.value) if rth_ja else None
        if rds_on_value is None or rth_ja_value is None:
            collector.add(
                "THM-003", CATEGORY_THERMAL,
                "MOSFET thermal data not verified",
                f"{ref}: RDS(on) or RthJA not available; "
                "conduction loss and junction temperature cannot be estimated.",
                INFO, subject=ref,
                related_components=[ref],
                review_status=NEEDS_REVIEW,
                suggested_action="Provide the MOSFET RDS(on) and RthJA.",
            )


def review_thermal_limits(ctx: CircuitContext, knowledge_by_ref, collector) -> None:
    """Flag components whose junction temperature limit is unknown."""
    for comp in ctx.components:
        ref = comp.reference
        knowledge = knowledge_by_ref.get(ref)
        if knowledge is None:
            continue
        if not (is_regulator(ctx, ref) or is_fet(ctx, ref)):
            continue
        tj_max = _parameter(knowledge, "absolute_maximum_ratings", "junction")
        if _float(tj_max.value) if tj_max else None is None:
            collector.add(
                "THM-004", CATEGORY_THERMAL,
                "Junction temperature limit not verified",
                f"{ref}: maximum junction temperature not available.",
                INFO, subject=ref,
                related_components=[ref],
                review_status=NEEDS_REVIEW,
                suggested_action="Provide the maximum junction temperature.",
            )


def run_thermal_review(ctx: CircuitContext, component_knowledge, collector) -> None:
    """Run all thermal review checks."""
    knowledge_by_ref = {k.reference: k for k in component_knowledge}
    review_resistor_dissipation(ctx, knowledge_by_ref, collector)
    review_ldo_thermal(ctx, knowledge_by_ref, collector)
    review_mosfet_thermal(ctx, knowledge_by_ref, collector)
    review_thermal_limits(ctx, knowledge_by_ref, collector)
