"""Electrical design review (M10.2).

Voltage compatibility, current compatibility and passive component ratings.
Checks use datasheet parameters when available; without them the result is
NOT_VERIFIED rather than a guess.
"""
from __future__ import annotations

from ..circuit.helpers import (
    ADC_PIN_NAMES,
    CircuitContext,
    is_capacitor,
    is_diode,
    is_fet,
    is_inductor,
    is_regulator,
    is_resistor,
)
from .findings import (
    CATEGORY_ELECTRICAL,
    HIGH,
    INFO,
    LOW,
    MEDIUM,
    NEEDS_REVIEW,
    OPEN,
)
from .values import parse_capacitance, parse_inductance, parse_resistance

# Logic level families: (name, VIL max, VIH min, VOL max, VOH min).
_LOGIC_FAMILIES = {
    "3V3": (0.99, 1.98, 0.4, 2.9),
    "5V": (1.5, 3.5, 0.4, 4.4),
    "1V8": (0.54, 1.17, 0.2, 1.6),
}

# Net name -> nominal voltage.
_NET_VOLTAGE_RE = None


def _net_voltage(name: str) -> float | None:
    import re

    match = re.search(r"(\d+)V(\d*)", name, re.IGNORECASE)
    if not match:
        return None
    whole, frac = match.groups()
    try:
        return float(f"{whole}.{frac}" if frac else whole)
    except ValueError:
        return None


def _parameter(knowledge, group: str, name_part: str):
    """Find a parameter by partial name in a knowledge group."""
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


def review_voltage_compatibility(ctx: CircuitContext, knowledge_by_ref, collector) -> None:
    """Check logic-level compatibility between driver and receiver pins."""
    power_nets = ctx.power_nets()
    for net in sorted(ctx.nets_by_name):
        members = ctx.net_members.get(net, [])
        if len(members) < 2:
            continue
        drivers = []
        receivers = []
        for ref, pin_num in members:
            pin = ctx.pin(ref, pin_num)
            if pin is None:
                continue
            pin_type = pin.electrical_type.strip().lower()
            if pin_type in {"output", "power_out"}:
                drivers.append((ref, pin_num, pin))
            elif pin_type in {"input", "power_in"}:
                receivers.append((ref, pin_num, pin))

        if not drivers or not receivers:
            continue

        for driver_ref, driver_pin, _ in drivers:
            driver_knowledge = knowledge_by_ref.get(driver_ref)
            driver_vcc = _parameter(driver_knowledge, "recommended_operating", "supply_voltage")
            driver_vcc_value = _float(driver_vcc.value) if driver_vcc else None
            if driver_vcc_value is None:
                collector.add(
                    "ELC-001", CATEGORY_ELECTRICAL,
                    "Logic level compatibility not verified",
                    f"Driver {driver_ref}.{driver_pin} on net {net}: "
                    "supply voltage not available from datasheet.",
                    INFO, subject=f"{driver_ref}.{driver_pin}",
                    related_components=[driver_ref],
                    related_pins=[f"{driver_ref}.{driver_pin}"],
                    related_nets=[net],
                    review_status=NEEDS_REVIEW,
                    suggested_action="Provide the driver supply voltage from a datasheet.",
                )
                continue

            for receiver_ref, receiver_pin, _ in receivers:
                receiver_knowledge = knowledge_by_ref.get(receiver_ref)
                receiver_vih = _parameter(receiver_knowledge, "recommended_operating", "vih")
                receiver_vih_value = _float(receiver_vih.value) if receiver_vih else None
                if receiver_vih_value is None:
                    collector.add(
                        "ELC-002", CATEGORY_ELECTRICAL,
                        "Receiver input threshold not verified",
                        f"Receiver {receiver_ref}.{receiver_pin} on net {net}: "
                        "VIH not available from datasheet.",
                        INFO, subject=f"{receiver_ref}.{receiver_pin}",
                        related_components=[receiver_ref],
                        related_pins=[f"{receiver_ref}.{receiver_pin}"],
                        related_nets=[net],
                        review_status=NEEDS_REVIEW,
                        suggested_action="Provide the receiver VIH from a datasheet.",
                    )
                    continue

                # Driver VOH is approximated as 0.9 * VCC when not given.
                driver_voh = _parameter(driver_knowledge, "recommended_operating", "voh")
                driver_voh_value = _float(driver_voh.value) if driver_voh else driver_vcc_value * 0.9
                assumptions = []
                if driver_voh is None:
                    assumptions.append(
                        f"Driver VOH approximated as 0.9 x VCC = {driver_voh_value:.2f} V."
                    )
                if driver_voh_value < receiver_vih_value:
                    collector.add(
                        "ELC-003", CATEGORY_ELECTRICAL,
                        "Logic level mismatch",
                        f"{driver_ref}.{driver_pin} drives {receiver_ref}.{receiver_pin} "
                        f"on {net}: VOH {driver_voh_value:.2f} V < VIH {receiver_vih_value:.2f} V.",
                        HIGH, subject=f"{driver_ref}->{receiver_ref}",
                        related_components=[driver_ref, receiver_ref],
                        related_pins=[f"{driver_ref}.{driver_pin}",
                                      f"{receiver_ref}.{receiver_pin}"],
                        related_nets=[net],
                        calculation={
                            "driver_voh": driver_voh_value,
                            "receiver_vih": receiver_vih_value,
                        },
                        assumptions=assumptions,
                        confidence=0.7,
                        suggested_action="Add a level shifter or use a compatible logic family.",
                    )


def review_adc_range(ctx: CircuitContext, knowledge_by_ref, collector) -> None:
    """ADC input must stay within the ADC reference range."""
    for comp in ctx.components:
        ref = comp.reference
        adc_nets = ctx.nets_with_pin_name(ref, *ADC_PIN_NAMES)
        if not adc_nets:
            continue
        knowledge = knowledge_by_ref.get(ref)
        vref = _parameter(knowledge, "recommended_operating", "reference")
        vref_value = _float(vref.value) if vref else None
        if vref_value is None:
            collector.add(
                "ELC-004", CATEGORY_ELECTRICAL,
                "ADC input range not verified",
                f"{ref} ADC input range cannot be checked: reference voltage not available.",
                INFO, subject=ref,
                related_components=[ref],
                related_nets=sorted(adc_nets),
                review_status=NEEDS_REVIEW,
                suggested_action="Provide the ADC reference voltage from a datasheet.",
            )
            continue
        for net in sorted(adc_nets):
            net_voltage = _net_voltage(net)
            if net_voltage is None:
                continue
            if net_voltage > vref_value:
                collector.add(
                    "ELC-005", CATEGORY_ELECTRICAL,
                    "ADC input exceeds reference",
                    f"{ref} ADC input on {net} ({net_voltage} V) exceeds "
                    f"reference {vref_value} V.",
                    HIGH, subject=f"{ref}:{net}",
                    related_components=[ref],
                    related_nets=[net],
                    calculation={"net_voltage": net_voltage, "vref": vref_value},
                    confidence=0.8,
                    suggested_action="Add a divider or clamp to keep the input within range.",
                )


def review_passive_ratings(ctx: CircuitContext, knowledge_by_ref, collector) -> None:
    """Check passive component ratings against the nets they connect to."""
    power_nets = ctx.power_nets()
    for comp in ctx.components:
        ref = comp.reference
        knowledge = knowledge_by_ref.get(ref)

        if is_capacitor(ctx, ref):
            parsed = parse_capacitance(comp.value)
            rating = parsed.voltage_rating
            if rating is None:
                datasheet_rating = _parameter(knowledge, "absolute_maximum_ratings", "voltage")
                rating = _float(datasheet_rating.value) if datasheet_rating else None
            nets = ctx.ref_nets.get(ref, set()) & power_nets
            if not nets:
                continue
            if rating is None:
                collector.add(
                    "ELC-006", CATEGORY_ELECTRICAL,
                    "Capacitor voltage rating not verified",
                    f"{ref} ({comp.value}) on {', '.join(sorted(nets))}: "
                    "voltage rating not available.",
                    INFO, subject=ref,
                    related_components=[ref],
                    related_nets=sorted(nets),
                    review_status=NEEDS_REVIEW,
                    suggested_action="Provide the capacitor voltage rating.",
                )
                continue
            for net in sorted(nets):
                net_voltage = _net_voltage(net)
                if net_voltage is None:
                    continue
                if rating < net_voltage * 1.2:
                    collector.add(
                        "ELC-007", CATEGORY_ELECTRICAL,
                        "Capacitor voltage rating too low",
                        f"{ref} rated {rating} V on {net} ({net_voltage} V): "
                        "margin below 1.2x.",
                        HIGH, subject=f"{ref}:{net}",
                        related_components=[ref],
                        related_nets=[net],
                        calculation={"rating": rating, "net_voltage": net_voltage,
                                     "required": net_voltage * 1.2},
                        confidence=0.8,
                        suggested_action="Use a capacitor rated at least 1.2x the net voltage.",
                    )

        elif is_resistor(ctx, ref):
            parsed = parse_resistance(comp.value)
            if not parsed.ok:
                continue
            # Power rating is only known from a datasheet.
            power_rating = _parameter(knowledge, "absolute_maximum_ratings", "power")
            power_rating_value = _float(power_rating.value) if power_rating else None
            if power_rating_value is None:
                collector.add(
                    "ELC-008", CATEGORY_ELECTRICAL,
                    "Resistor power rating not verified",
                    f"{ref} ({comp.value}): power rating not available; "
                    "dissipation cannot be checked.",
                    INFO, subject=ref,
                    related_components=[ref],
                    review_status=NEEDS_REVIEW,
                    suggested_action="Provide the resistor power rating.",
                )

        elif is_inductor(ctx, ref):
            parsed = parse_inductance(comp.value)
            if not parsed.ok:
                continue
            current_rating = _parameter(knowledge, "absolute_maximum_ratings", "current")
            if _float(current_rating.value) if current_rating else None is None:
                collector.add(
                    "ELC-009", CATEGORY_ELECTRICAL,
                    "Inductor current rating not verified",
                    f"{ref} ({comp.value}): current and saturation ratings not available.",
                    INFO, subject=ref,
                    related_components=[ref],
                    review_status=NEEDS_REVIEW,
                    suggested_action="Provide the inductor current and saturation ratings.",
                )

        elif is_diode(ctx, ref):
            reverse_voltage = _parameter(knowledge, "absolute_maximum_ratings", "voltage")
            if _float(reverse_voltage.value) if reverse_voltage else None is None:
                collector.add(
                    "ELC-010", CATEGORY_ELECTRICAL,
                    "Diode reverse voltage not verified",
                    f"{ref} ({comp.value}): reverse voltage rating not available.",
                    INFO, subject=ref,
                    related_components=[ref],
                    review_status=NEEDS_REVIEW,
                    suggested_action="Provide the diode reverse voltage rating.",
                )


def review_current_compatibility(ctx: CircuitContext, knowledge_by_ref, collector) -> None:
    """Check regulator and MOSFET current capability against known loads."""
    for comp in ctx.components:
        ref = comp.reference
        knowledge = knowledge_by_ref.get(ref)
        if is_regulator(ctx, ref):
            output_current = _parameter(knowledge, "recommended_operating", "output_current")
            if _float(output_current.value) if output_current else None is None:
                collector.add(
                    "ELC-011", CATEGORY_ELECTRICAL,
                    "Regulator output current not verified",
                    f"{ref}: output current capability not available; "
                    "load current cannot be checked.",
                    INFO, subject=ref,
                    related_components=[ref],
                    review_status=NEEDS_REVIEW,
                    suggested_action="Provide the regulator output current rating.",
                )
        elif is_fet(ctx, ref):
            drain_current = _parameter(knowledge, "absolute_maximum_ratings", "current")
            if _float(drain_current.value) if drain_current else None is None:
                collector.add(
                    "ELC-012", CATEGORY_ELECTRICAL,
                    "MOSFET current rating not verified",
                    f"{ref}: drain current rating not available.",
                    INFO, subject=ref,
                    related_components=[ref],
                    review_status=NEEDS_REVIEW,
                    suggested_action="Provide the MOSFET current rating.",
                )


def run_electrical_review(ctx: CircuitContext, component_knowledge, collector) -> None:
    """Run all electrical review checks."""
    knowledge_by_ref = {k.reference: k for k in component_knowledge}
    review_voltage_compatibility(ctx, knowledge_by_ref, collector)
    review_adc_range(ctx, knowledge_by_ref, collector)
    review_passive_ratings(ctx, knowledge_by_ref, collector)
    review_current_compatibility(ctx, knowledge_by_ref, collector)
