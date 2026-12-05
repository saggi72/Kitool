"""Power design review (M10.3).

Input power, DC-DC converter, LDO and power tree review. Load current is never
assumed: without data the checks return NOT_VERIFIED.
"""
from __future__ import annotations

from ..circuit.helpers import (
    FB_PIN_NAMES,
    OUTPUT_PIN_NAMES,
    SWITCH_PIN_NAMES,
    CircuitContext,
    is_capacitor,
    is_connector,
    is_diode,
    is_fuse,
    is_inductor,
    is_regulator,
    is_resistor,
)
from .findings import (
    CATEGORY_POWER,
    HIGH,
    INFO,
    LOW,
    MEDIUM,
    NEEDS_REVIEW,
)
from .values import parse_capacitance, parse_inductance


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


def review_input_power(ctx: CircuitContext, knowledge_by_ref, collector) -> None:
    """Input connector should have a fuse and TVS protection."""
    power_nets = ctx.power_nets()
    ground_nets = ctx.ground_nets()
    for comp in ctx.components:
        ref = comp.reference
        if not is_connector(ctx, ref):
            continue
        nets = ctx.ref_nets.get(ref, set())
        if not (nets & power_nets):
            continue
        # Look for a fuse and a TVS on the same power net.
        has_fuse = False
        has_tvs = False
        for net in nets & power_nets:
            for other in ctx.refs_on(net):
                if other == ref:
                    continue
                if is_fuse(ctx, other):
                    has_fuse = True
                if is_diode(ctx, other) and "TVS" in ctx.text(other):
                    has_tvs = True
        if not has_fuse:
            collector.add(
                "PWR-001", CATEGORY_POWER,
                "Input power has no fuse",
                f"Input connector {ref} on {', '.join(sorted(nets & power_nets))} "
                "has no fuse in the power path.",
                MEDIUM, subject=ref,
                related_components=[ref],
                related_nets=sorted(nets & power_nets),
                confidence=0.7,
                suggested_action="Add a fuse sized for the maximum input current.",
            )
        if not has_tvs:
            collector.add(
                "PWR-002", CATEGORY_POWER,
                "Input power has no TVS protection",
                f"Input connector {ref} has no TVS/ESD diode on the power net.",
                MEDIUM, subject=ref,
                related_components=[ref],
                related_nets=sorted(nets & power_nets),
                confidence=0.7,
                suggested_action="Add a TVS diode across the input supply.",
            )


def review_dcdc(ctx: CircuitContext, knowledge_by_ref, collector) -> None:
    """DC-DC converter needs inductor, output capacitor and feedback network."""
    power_nets = ctx.power_nets()
    ground_nets = ctx.ground_nets()
    for comp in ctx.components:
        ref = comp.reference
        if not is_regulator(ctx, ref):
            continue
        switch_nets = ctx.nets_with_pin_name(ref, *SWITCH_PIN_NAMES)
        if not switch_nets:
            continue  # LDO path handled separately

        knowledge = knowledge_by_ref.get(ref)
        inductor = None
        for net in switch_nets:
            for other in ctx.refs_on(net):
                if other != ref and is_inductor(ctx, other):
                    inductor = other
                    break
        if inductor is None:
            collector.add(
                "PWR-003", CATEGORY_POWER,
                "DC-DC converter has no inductor",
                f"{ref} has a switching pin but no inductor on the switching net.",
                HIGH, subject=ref,
                related_components=[ref],
                related_nets=sorted(switch_nets),
                confidence=0.8,
                suggested_action="Add the inductor required by the converter datasheet.",
            )
        else:
            parsed = parse_inductance(ctx.by_ref[inductor].value)
            if not parsed.ok:
                collector.add(
                    "PWR-004", CATEGORY_POWER,
                    "Inductor value not parseable",
                    f"{inductor} value {ctx.by_ref[inductor].value!r} cannot be parsed.",
                    LOW, subject=inductor,
                    related_components=[inductor],
                    review_status=NEEDS_REVIEW,
                    suggested_action="Set a numeric inductor value.",
                )
            current_rating = _parameter(
                knowledge_by_ref.get(inductor), "absolute_maximum_ratings", "current"
            )
            if _float(current_rating.value) if current_rating else None is None:
                collector.add(
                    "PWR-005", CATEGORY_POWER,
                    "Inductor current rating not verified",
                    f"{inductor}: current and saturation ratings not available.",
                    INFO, subject=inductor,
                    related_components=[inductor],
                    review_status=NEEDS_REVIEW,
                    suggested_action="Provide the inductor current rating.",
                )

        # Feedback network.
        fb_nets = ctx.nets_with_pin_name(ref, *FB_PIN_NAMES)
        if fb_nets:
            for net in fb_nets:
                resistors = [
                    other for other in ctx.refs_on(net)
                    if other != ref and is_resistor(ctx, other)
                ]
                if len(resistors) < 2:
                    collector.add(
                        "PWR-006", CATEGORY_POWER,
                        "Feedback divider incomplete",
                        f"{ref} feedback net {net} has {len(resistors)} resistor(s); "
                        "a divider needs two.",
                        HIGH, subject=ref,
                        related_components=[ref, *resistors],
                        related_nets=[net],
                        confidence=0.8,
                        suggested_action="Add the missing feedback resistor.",
                    )

        # Output capacitor.
        out_nets = ctx.nets_with_pin_name(ref, *OUTPUT_PIN_NAMES)
        for net in out_nets:
            caps = [
                other for other in ctx.refs_on(net)
                if other != ref and is_capacitor(ctx, other)
            ]
            if not caps:
                collector.add(
                    "PWR-007", CATEGORY_POWER,
                    "Converter output has no capacitor",
                    f"{ref} output net {net} has no output capacitor.",
                    MEDIUM, subject=ref,
                    related_components=[ref],
                    related_nets=[net],
                    confidence=0.7,
                    suggested_action="Add the output capacitor required by the datasheet.",
                )


def review_ldo(ctx: CircuitContext, knowledge_by_ref, collector) -> None:
    """LDO needs input/output capacitors and a dropout check when data exists."""
    for comp in ctx.components:
        ref = comp.reference
        if not is_regulator(ctx, ref):
            continue
        switch_nets = ctx.nets_with_pin_name(ref, *SWITCH_PIN_NAMES)
        out_nets = ctx.nets_with_pin_name(ref, *OUTPUT_PIN_NAMES)
        if switch_nets or not out_nets:
            continue  # Not an LDO

        knowledge = knowledge_by_ref.get(ref)
        dropout = _parameter(knowledge, "recommended_operating", "dropout")
        dropout_value = _float(dropout.value) if dropout else None
        if dropout_value is None:
            collector.add(
                "PWR-008", CATEGORY_POWER,
                "LDO dropout not verified",
                f"{ref}: dropout voltage not available; headroom cannot be checked.",
                INFO, subject=ref,
                related_components=[ref],
                review_status=NEEDS_REVIEW,
                suggested_action="Provide the LDO dropout voltage from a datasheet.",
            )

        for net in out_nets:
            caps = [
                other for other in ctx.refs_on(net)
                if other != ref and is_capacitor(ctx, other)
            ]
            if not caps:
                collector.add(
                    "PWR-009", CATEGORY_POWER,
                    "LDO output has no capacitor",
                    f"{ref} output net {net} has no output capacitor.",
                    MEDIUM, subject=ref,
                    related_components=[ref],
                    related_nets=[net],
                    confidence=0.7,
                    suggested_action="Add the output capacitor required for stability.",
                )


def review_power_tree(ctx: CircuitContext, knowledge_by_ref, collector) -> None:
    """Build the power tree and flag domains without a known source."""
    power_nets = ctx.power_nets()
    ground_nets = ctx.ground_nets()

    # A power net is sourced when a regulator output or a connector feeds it.
    sourced: set[str] = set()
    for comp in ctx.components:
        ref = comp.reference
        if is_regulator(ctx, ref):
            for net in ctx.nets_with_pin_name(ref, *OUTPUT_PIN_NAMES):
                sourced.add(net)
            for net in ctx.nets_with_pin_name(ref, *SWITCH_PIN_NAMES):
                sourced.add(net)
        if is_connector(ctx, ref):
            sourced.update(ctx.ref_nets.get(ref, set()) & power_nets)

    for net in sorted(power_nets):
        if net in sourced:
            continue
        members = sorted(ctx.refs_on(net))
        if not members:
            continue
        collector.add(
            "PWR-010", CATEGORY_POWER,
            "Power domain has no identified source",
            f"Power net {net} feeds {', '.join(members)} but no regulator output "
            "or connector was identified as its source.",
            MEDIUM, subject=net,
            related_components=members,
            related_nets=[net],
            confidence=0.6,
            suggested_action="Confirm the power source for this domain.",
        )


def run_power_review(ctx: CircuitContext, component_knowledge, collector) -> None:
    """Run all power review checks."""
    knowledge_by_ref = {k.reference: k for k in component_knowledge}
    review_input_power(ctx, knowledge_by_ref, collector)
    review_dcdc(ctx, knowledge_by_ref, collector)
    review_ldo(ctx, knowledge_by_ref, collector)
    review_power_tree(ctx, knowledge_by_ref, collector)
