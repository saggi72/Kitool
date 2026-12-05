"""Power circuit analysis (M03): input, protection, conversion, feedback."""
from __future__ import annotations

from ..models import CircuitInsight
from .helpers import (
    CircuitContext,
    FB_PIN_NAMES,
    OUTPUT_PIN_NAMES,
    SWITCH_PIN_NAMES,
    is_capacitor,
    is_connector,
    is_diode,
    is_fet,
    is_fuse,
    is_inductor,
    is_regulator,
    is_resistor,
    ref_prefix,
)


def _insight(
    insight_id: str,
    kind: str,
    components: list[str],
    nets: list[str],
    evidence: list[str],
    confidence: float,
    status: str = "SUGGESTED",
) -> CircuitInsight:
    return CircuitInsight(
        insight_id=insight_id,
        category="POWER",
        kind=kind,
        components=components,
        nets=nets,
        evidence=evidence,
        confidence=confidence,
        status=status,
    )


def _other_pin_net(ctx: CircuitContext, ref: str, net: str) -> str | None:
    comp = ctx.by_ref.get(ref)
    if comp is None:
        return None
    for p in comp.pins:
        if ctx.pin_net.get((ref, p.number)) != net:
            return ctx.pin_net.get((ref, p.number))
    return None


def _series_resistors_to_ground(
    ctx: CircuitContext, node_net: str, ground_nets: set[str]
) -> list[tuple[str, str]]:
    """Resistors connected to node_net whose other terminal reaches ground."""
    found = []
    for ref in ctx.refs_on(node_net):
        if not is_resistor(ctx, ref):
            continue
        other = _other_pin_net(ctx, ref, node_net)
        if other and other in ground_nets:
            found.append((ref, other))
    return found


def analyze_power(ctx: CircuitContext) -> list[CircuitInsight]:
    insights: list[CircuitInsight] = []
    ground_nets = ctx.ground_nets()
    power_nets = ctx.power_nets()

    # --- POWER_INPUT: connector on a power net ---------------------------
    for comp in ctx.components:
        ref = comp.reference
        if not is_connector(ctx, ref):
            continue
        power_refs = [n for n in ctx.ref_nets.get(ref, set()) if n in power_nets]
        if power_refs:
            insights.append(_insight(
                f"PWR-INPUT-{ref}", "POWER_INPUT", [ref], sorted(power_refs),
                [f"{ref} is a passive connector",
                 f"Connects to power net(s): {', '.join(sorted(power_refs))}"],
                0.8,
            ))

    # --- FUSE -------------------------------------------------------------
    for comp in ctx.components:
        ref = comp.reference
        if not is_fuse(ctx, ref):
            continue
        nets = sorted(ctx.ref_nets.get(ref, set()))
        insights.append(_insight(
            f"PWR-FUSE-{ref}", "FUSE", [ref], nets,
            [f"{ref} is a two-pin passive fuse",
             f"Placed in series on net(s): {', '.join(nets)}"],
            0.85,
        ))

    # --- TVS / ESD protection --------------------------------------------
    for comp in ctx.components:
        ref = comp.reference
        if not is_diode(ctx, ref):
            continue
        text = ctx.text(ref)
        nets = ctx.ref_nets.get(ref, set())
        if "TVS" in text or "ESD" in text:
            touches_ground = bool(nets & ground_nets)
            insights.append(_insight(
                f"PWR-TVS-{ref}", "TVS_PROTECTION", [ref], sorted(nets),
                [f"{ref} is a diode with TVS/ESD marking",
                 f"Ground connection: {'yes' if touches_ground else 'no'}",
                 f"Nets: {', '.join(sorted(nets))}"],
                0.85 if touches_ground else 0.6,
                "SUGGESTED" if touches_ground else "NEEDS_REVIEW",
            ))
        elif nets & power_nets and not (nets & ground_nets) \
                and not any(key in text for key in ("SCHOTTKY", "FLYBACK", "ZENER")):
            insights.append(_insight(
                f"PWR-REVPOL-{ref}", "REVERSE_POLARITY", [ref], sorted(nets),
                [f"{ref} is a diode in series between power nets",
                 f"Nets: {', '.join(sorted(nets))}"],
                0.6, "NEEDS_REVIEW",
            ))

    # --- Regulators: buck / boost / LDO ----------------------------------
    for comp in ctx.components:
        ref = comp.reference
        if not is_regulator(ctx, ref):
            continue
        names = ctx.pin_names(ref)
        nets = sorted(ctx.ref_nets.get(ref, set()))
        switch_nets = ctx.nets_with_pin_name(ref, *SWITCH_PIN_NAMES)
        fb_nets = ctx.nets_with_pin_name(ref, *FB_PIN_NAMES)
        out_nets = ctx.nets_with_pin_name(ref, *OUTPUT_PIN_NAMES)

        inductor_on_switch = []
        diode_on_switch = []
        for net in switch_nets:
            for other in ctx.refs_on(net):
                if other == ref:
                    continue
                if is_inductor(ctx, other):
                    inductor_on_switch.append(other)
                if is_diode(ctx, other):
                    diode_on_switch.append(other)

        if switch_nets and inductor_on_switch:
            kind = "DC_DC_BOOST" if diode_on_switch and not out_nets else "DC_DC_BUCK"
            insights.append(_insight(
                f"PWR-CONV-{ref}", kind, [ref, *inductor_on_switch], nets,
                [f"{ref} has switching pin(s) on net(s): {', '.join(sorted(switch_nets))}",
                 f"Inductor(s) on switching net: {', '.join(inductor_on_switch)}",
                 f"Feedback net(s): {', '.join(sorted(fb_nets)) or 'none'}",
                 f"Diode(s) on switching net: {', '.join(diode_on_switch) or 'none'}"],
                0.85,
            ))
        elif out_nets and not switch_nets:
            insights.append(_insight(
                f"PWR-CONV-{ref}", "LDO", [ref], nets,
                [f"{ref} has output pin(s) on net(s): {', '.join(sorted(out_nets))}",
                 "No switching pin detected"],
                0.7,
            ))
        else:
            insights.append(_insight(
                f"PWR-CONV-{ref}", "POWER_CONVERSION_UNKNOWN", [ref], nets,
                [f"{ref} looks like a regulator but the topology is not conclusive",
                 f"Pins: {', '.join(sorted(names))}"],
                0.4, "NEEDS_REVIEW",
            ))

    # --- Feedback divider -------------------------------------------------
    for comp in ctx.components:
        ref = comp.reference
        if not is_regulator(ctx, ref):
            continue
        for fb_net in ctx.nets_with_pin_name(ref, *FB_PIN_NAMES):
            to_ground = _series_resistors_to_ground(ctx, fb_net, ground_nets)
            if not to_ground:
                continue
            lower = to_ground[0][0]
            lower_other = to_ground[0][1]
            upper = None
            for other in ctx.refs_on(fb_net):
                if other in {ref, lower} or not is_resistor(ctx, other):
                    continue
                other_net = _other_pin_net(ctx, other, fb_net)
                if other_net and other_net in power_nets:
                    upper = other
                    break
            if upper:
                insights.append(_insight(
                    f"PWR-FB-{ref}", "FEEDBACK_DIVIDER", [upper, lower, ref],
                    [fb_net, lower_other],
                    [f"{upper} and {lower} form a divider on {fb_net}",
                     f"{lower} returns to {lower_other}",
                     f"Divider midpoint drives {ref} feedback pin"],
                    0.85,
                ))

    # --- POWER_OUTPUT: connector on a converted power net -----------------
    converted_nets = {
        net for ins in insights if ins.kind in {"DC_DC_BUCK", "DC_DC_BOOST", "LDO"}
        for net in ins.nets if net in power_nets
    }
    input_connectors = {
        ins.components[0] for ins in insights if ins.kind == "POWER_INPUT"
    }
    for comp in ctx.components:
        ref = comp.reference
        if not is_connector(ctx, ref) or ref in input_connectors:
            continue
        out = ctx.ref_nets.get(ref, set()) & converted_nets
        if out:
            insights.append(_insight(
                f"PWR-OUTPUT-{ref}", "POWER_OUTPUT", [ref], sorted(out),
                [f"{ref} is a connector on converted power net(s): {', '.join(sorted(out))}"],
                0.75,
            ))

    # --- POWER_DISTRIBUTION: power nets with several members --------------
    for net in sorted(power_nets):
        members = ctx.net_members.get(net, [])
        if len(members) >= 3:
            refs = sorted({ref for ref, _ in members})
            insights.append(_insight(
                f"PWR-DIST-{net}", "POWER_DISTRIBUTION", refs, [net],
                [f"Power net {net} feeds {len(refs)} component(s): {', '.join(refs)}"],
                0.7,
            ))

    # --- POWER_CAPACITOR: capacitor between a power net and ground --------
    for comp in ctx.components:
        ref = comp.reference
        if not is_capacitor(ctx, ref):
            continue
        nets = ctx.ref_nets.get(ref, set())
        power_side = nets & power_nets
        if power_side and nets & ground_nets:
            insights.append(_insight(
                f"PWR-CAP-{ref}", "POWER_CAPACITOR", [ref], sorted(nets),
                [f"{ref} is a capacitor between power and ground",
                 f"Power net(s): {', '.join(sorted(power_side))}"],
                0.7,
            ))

    # --- GATE_NETWORK: FET gate driven through a resistor -----------------
    for comp in ctx.components:
        ref = comp.reference
        if not is_fet(ctx, ref):
            continue
        for gate_net in ctx.nets_with_pin_name(ref, "G", "GATE"):
            for other in ctx.refs_on(gate_net):
                if other == ref or not is_resistor(ctx, other):
                    continue
                driver_net = _other_pin_net(ctx, other, gate_net)
                if driver_net:
                    insights.append(_insight(
                        f"DRV-GATE-NET-{ref}-{other}", "GATE_NETWORK", [ref, other],
                        [gate_net, driver_net],
                        [f"{ref} gate on {gate_net}",
                         f"Series gate resistor {other} to {driver_net}"],
                        0.75,
                    ))

    return insights
