"""Signal circuit analysis (M03): MCU, clock/reset, communication, sensor, driver."""
from __future__ import annotations

from ..models import CircuitInsight
from .helpers import (
    ADC_PIN_NAMES,
    BOOT_PIN_NAMES,
    CAN_PIN_NAMES,
    CLOCK_PIN_NAMES,
    DEBUG_PIN_NAMES,
    RESET_PIN_NAMES,
    UART_PIN_NAMES,
    USB_PIN_NAMES,
    CircuitContext,
    is_adc,
    is_bjt,
    is_capacitor,
    is_connector,
    is_crystal,
    is_diode,
    is_fet,
    is_gate_driver,
    is_mcu,
    is_opamp,
    is_resistor,
    is_sensor,
    is_transceiver,
    ref_prefix,
)


def _insight(
    insight_id: str,
    category: str,
    kind: str,
    components: list[str],
    nets: list[str],
    evidence: list[str],
    confidence: float,
    status: str = "SUGGESTED",
) -> CircuitInsight:
    return CircuitInsight(
        insight_id=insight_id,
        category=category,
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


def _mcu_insights(ctx: CircuitContext, ref: str) -> list[CircuitInsight]:
    insights: list[CircuitInsight] = []
    ground_nets = ctx.ground_nets()
    power_nets = ctx.power_nets()
    comp = ctx.by_ref[ref]
    nets = sorted(ctx.ref_nets.get(ref, set()))

    insights.append(_insight(
        f"MCU-{ref}", "MCU", "MCU", [ref], nets,
        [f"{ref} identified as MCU by value/library text or pin structure",
         f"Pin count: {len(comp.pins)}",
         f"Bidirectional pins: {sum(1 for p in comp.pins if p.electrical_type.lower() == 'bidirectional')}"],
        0.85,
    ))

    # Clock: crystal sharing two nets with the MCU.
    for other in ctx.components:
        if other.reference == ref or not is_crystal(ctx, other.reference):
            continue
        shared = ctx.shared_nets(ref, other.reference)
        if len(shared) >= 2:
            insights.append(_insight(
                f"CLK-{other.reference}", "CLOCK_RESET", "CLOCK", [ref, other.reference],
                sorted(shared),
                [f"{other.reference} is a two-pin crystal",
                 f"Shares {len(shared)} net(s) with {ref}: {', '.join(sorted(shared))}"],
                0.85,
            ))

    # Reset: reset pin net with a pull-up resistor to power.
    for reset_net in ctx.nets_with_pin_name(ref, *RESET_PIN_NAMES):
        pullups = []
        for other in ctx.refs_on(reset_net):
            if other == ref or not is_resistor(ctx, other):
                continue
            other_net = _other_pin_net(ctx, other, reset_net)
            if other_net and other_net in power_nets:
                pullups.append(other)
        if pullups:
            insights.append(_insight(
                f"RST-{ref}", "CLOCK_RESET", "RESET", [ref, *pullups], [reset_net],
                [f"Reset net {reset_net} has pull-up resistor(s): {', '.join(pullups)}"],
                0.8,
            ))

    # Boot pins.
    boot_nets = ctx.nets_with_pin_name(ref, *BOOT_PIN_NAMES)
    if boot_nets:
        insights.append(_insight(
            f"BOOT-{ref}", "MCU", "BOOT", [ref], sorted(boot_nets),
            [f"Boot pin net(s): {', '.join(sorted(boot_nets))}"],
            0.7,
        ))

    # Debug interface.
    debug_nets = ctx.nets_with_pin_name(ref, *DEBUG_PIN_NAMES)
    if debug_nets:
        insights.append(_insight(
            f"DBG-{ref}", "DEBUG_INTERFACE", "DEBUG", [ref], sorted(debug_nets),
            [f"Debug pin net(s): {', '.join(sorted(debug_nets))}"],
            0.75,
        ))

    # Decoupling: capacitors between a power net and ground.
    decoupling = []
    for other in ctx.components:
        other_ref = other.reference
        if other_ref == ref or not is_capacitor(ctx, other_ref):
            continue
        other_nets = ctx.ref_nets.get(other_ref, set())
        if other_nets & power_nets and other_nets & ground_nets:
            decoupling.append(other_ref)
    if decoupling:
        insights.append(_insight(
            f"DEC-{ref}", "MCU", "DECOUPLING", [ref, *decoupling],
            sorted(ctx.ref_nets.get(ref, set()) & power_nets),
            [f"Capacitor(s) between power and ground: {', '.join(decoupling)}"],
            0.7,
        ))

    return insights


def _communication_insights(ctx: CircuitContext, ref: str) -> list[CircuitInsight]:
    insights: list[CircuitInsight] = []
    names = ctx.pin_names(ref)
    nets = sorted(ctx.ref_nets.get(ref, set()))

    if names & CAN_PIN_NAMES:
        insights.append(_insight(
            f"COMM-CAN-{ref}", "COMMUNICATION", "CAN", [ref], nets,
            [f"{ref} has CAN bus pin(s): {', '.join(sorted(names & CAN_PIN_NAMES))}"],
            0.85,
        ))
    elif names & UART_PIN_NAMES:
        insights.append(_insight(
            f"COMM-UART-{ref}", "COMMUNICATION", "UART", [ref], nets,
            [f"{ref} has UART pin(s): {', '.join(sorted(names & UART_PIN_NAMES))}"],
            0.75,
        ))
    if names & USB_PIN_NAMES:
        insights.append(_insight(
            f"COMM-USB-{ref}", "COMMUNICATION", "USB", [ref], nets,
            [f"{ref} has USB pin(s): {', '.join(sorted(names & USB_PIN_NAMES))}"],
            0.8,
        ))
    if "RS485" in ctx.text(ref) or {"A", "B"} <= names and "DE" in names:
        insights.append(_insight(
            f"COMM-RS485-{ref}", "COMMUNICATION", "RS485", [ref], nets,
            [f"{ref} matches RS485 transceiver structure"],
            0.7,
        ))
    if "ETHERNET" in ctx.text(ref) or {"TX+", "TX-", "RX+", "RX-"} <= names:
        insights.append(_insight(
            f"COMM-ETH-{ref}", "COMMUNICATION", "ETHERNET", [ref], nets,
            [f"{ref} matches Ethernet PHY structure"],
            0.7,
        ))
    return insights


def _sensor_insights(ctx: CircuitContext, ref: str) -> list[CircuitInsight]:
    insights: list[CircuitInsight] = []
    nets = sorted(ctx.ref_nets.get(ref, set()))
    if is_sensor(ctx, ref):
        insights.append(_insight(
            f"SENS-{ref}", "SENSOR", "SENSOR", [ref], nets,
            [f"{ref} identified as sensor by value/library text: {ctx.text(ref).strip()}"],
            0.75,
        ))
    if is_opamp(ctx, ref):
        insights.append(_insight(
            f"COND-OPAMP-{ref}", "SIGNAL_CONDITIONING", "OPAMP", [ref], nets,
            [f"{ref} has +, - and output pins"],
            0.8,
        ))
    if is_adc(ctx, ref):
        insights.append(_insight(
            f"COND-ADC-{ref}", "SIGNAL_CONDITIONING", "ADC", [ref], nets,
            [f"{ref} has ADC input pin(s): {', '.join(sorted(ctx.pin_names(ref) & ADC_PIN_NAMES))}"],
            0.8,
        ))
    return insights


def _driver_insights(ctx: CircuitContext, ref: str) -> list[CircuitInsight]:
    insights: list[CircuitInsight] = []
    nets = sorted(ctx.ref_nets.get(ref, set()))
    if is_fet(ctx, ref):
        insights.append(_insight(
            f"DRV-FET-{ref}", "ACTUATOR_DRIVER", "MOSFET", [ref], nets,
            [f"{ref} has G/D/S pin structure"],
            0.85,
        ))
    if is_bjt(ctx, ref):
        insights.append(_insight(
            f"DRV-BJT-{ref}", "ACTUATOR_DRIVER", "BJT", [ref], nets,
            [f"{ref} has B/C/E pin structure"],
            0.85,
        ))
    if is_gate_driver(ctx, ref):
        insights.append(_insight(
            f"DRV-GATE-{ref}", "ACTUATOR_DRIVER", "GATE_DRIVER", [ref], nets,
            [f"{ref} has gate-driver pin(s): {', '.join(sorted(ctx.pin_names(ref) & {'HO', 'LO', 'HIN', 'LIN', 'GH', 'GL'}))}"],
            0.85,
        ))
    if is_diode(ctx, ref) and "SCHOTTKY" in ctx.text(ref):
        insights.append(_insight(
            f"DRV-FLYBACK-{ref}", "ACTUATOR_DRIVER", "FLYBACK_DIODE", [ref], nets,
            [f"{ref} is a Schottky diode near a switching load"],
            0.6, "NEEDS_REVIEW",
        ))
    return insights


def _filter_insights(ctx: CircuitContext) -> list[CircuitInsight]:
    """RC low-pass: resistor and capacitor sharing a signal net, capacitor to ground.

    Power and ground nets are excluded: a resistor plus a decoupling capacitor
    on a supply rail is not a signal filter.
    """
    insights: list[CircuitInsight] = []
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
            for other in ctx.refs_on(net):
                if other == cap_ref or not is_resistor(ctx, other):
                    continue
                insights.append(_insight(
                    f"COND-RC-{other}-{cap_ref}", "SIGNAL_CONDITIONING", "RC_FILTER",
                    [other, cap_ref], [net],
                    [f"{other} and {cap_ref} share signal net {net}",
                     f"{cap_ref} returns to ground"],
                    0.7,
                ))
    return insights


def analyze_signal(ctx: CircuitContext) -> list[CircuitInsight]:
    insights: list[CircuitInsight] = []
    for comp in ctx.components:
        ref = comp.reference
        if is_mcu(ctx, ref):
            insights.extend(_mcu_insights(ctx, ref))
        if is_transceiver(ctx, ref) or is_connector(ctx, ref):
            insights.extend(_communication_insights(ctx, ref))
        insights.extend(_sensor_insights(ctx, ref))
        insights.extend(_driver_insights(ctx, ref))
    insights.extend(_filter_insights(ctx))
    insights.extend(_connector_insights(ctx))
    return insights


def _connector_insights(ctx: CircuitContext) -> list[CircuitInsight]:
    """Connectors without a power role are generic signal/output connectors."""
    insights: list[CircuitInsight] = []
    power_or_ground = ctx.power_nets() | ctx.ground_nets()
    for comp in ctx.components:
        ref = comp.reference
        if not is_connector(ctx, ref):
            continue
        nets = ctx.ref_nets.get(ref, set())
        signal_nets = nets - power_or_ground
        if signal_nets:
            insights.append(_insight(
                f"CONN-{ref}", "CONNECTOR", "CONNECTOR", [ref], sorted(signal_nets),
                [f"{ref} is a passive connector",
                 f"Signal net(s): {', '.join(sorted(signal_nets))}"],
                0.7,
            ))
    return insights
