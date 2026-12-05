"""Functional relationship analysis between components (M03).

Relationships are only created from netlist evidence: a shared net plus a
structural pin/component pattern. They never imply electrical simulation.
"""
from __future__ import annotations

from ..models import CircuitRelationship
from .helpers import (
    FB_PIN_NAMES,
    GATE_DRIVER_PIN_NAMES,
    RESET_PIN_NAMES,
    CircuitContext,
    is_adc,
    is_capacitor,
    is_crystal,
    is_fet,
    is_gate_driver,
    is_mcu,
    is_opamp,
    is_regulator,
    is_resistor,
    is_sensor,
    is_transceiver,
)


def _rel(
    source: str,
    target: str,
    kind: str,
    via_net: str,
    evidence: list[str],
    confidence: float,
) -> CircuitRelationship:
    return CircuitRelationship(
        source=source,
        target=target,
        kind=kind,
        via_net=via_net,
        evidence=evidence,
        confidence=confidence,
    )


def _pin_name_on_net(ctx: CircuitContext, ref: str, net: str) -> str:
    comp = ctx.by_ref.get(ref)
    if comp is None:
        return ""
    for p in comp.pins:
        if ctx.pin_net.get((ref, p.number)) == net:
            return (p.name or p.pin_function or "").strip().upper()
    return ""


def _other_pin_net(ctx: CircuitContext, ref: str, net: str) -> str | None:
    comp = ctx.by_ref.get(ref)
    if comp is None:
        return None
    for p in comp.pins:
        if ctx.pin_net.get((ref, p.number)) != net:
            return ctx.pin_net.get((ref, p.number))
    return None


def analyze_relationships(ctx: CircuitContext) -> list[CircuitRelationship]:
    relationships: list[CircuitRelationship] = []
    seen: set[tuple[str, str, str, str]] = set()

    def add(rel: CircuitRelationship) -> None:
        key = (rel.source, rel.target, rel.kind, rel.via_net)
        if key not in seen:
            seen.add(key)
            relationships.append(rel)

    # DRIVES: gate driver -> FET gate, MCU -> gate driver input, MCU -> FET gate.
    for comp in ctx.components:
        ref = comp.reference
        if is_gate_driver(ctx, ref):
            for net in ctx.nets_with_pin_name(ref, *GATE_DRIVER_PIN_NAMES):
                for other in ctx.refs_on(net):
                    if other == ref:
                        continue
                    if is_fet(ctx, other):
                        add(_rel(ref, other, "DRIVES", net,
                                 [f"{ref} gate-driver output on {net}",
                                  f"{other} gate pin on {net}"], 0.85))
                    elif is_resistor(ctx, other):
                        # Gate resistor: driver -> resistor -> FET gate.
                        gate_net = _other_pin_net(ctx, other, net)
                        if gate_net:
                            for fet_ref in ctx.refs_on(gate_net):
                                if is_fet(ctx, fet_ref):
                                    add(_rel(ref, fet_ref, "DRIVES", gate_net,
                                             [f"{ref} output on {net}",
                                              f"series gate resistor {other}",
                                              f"{fet_ref} gate on {gate_net}"], 0.8))
        if is_mcu(ctx, ref):
            for other in ctx.components:
                if other.reference == ref or not is_gate_driver(ctx, other.reference):
                    continue
                shared = ctx.shared_nets(ref, other.reference)
                for net in sorted(shared):
                    add(_rel(ref, other.reference, "DRIVES", net,
                             [f"{ref} and {other.reference} share control net {net}"], 0.7))
            for other in ctx.components:
                if other.reference == ref or not is_fet(ctx, other.reference):
                    continue
                shared = ctx.shared_nets(ref, other.reference)
                for net in sorted(shared):
                    if ctx.net_has_pin_name(net, "G", "GATE"):
                        add(_rel(ref, other.reference, "DRIVES", net,
                                 [f"{ref} drives {other.reference} gate on {net}"], 0.7))

    # CLOCKS: MCU <-> crystal.
    for comp in ctx.components:
        ref = comp.reference
        if not is_crystal(ctx, ref):
            continue
        for other in ctx.components:
            if other.reference == ref or not is_mcu(ctx, other.reference):
                continue
            for net in sorted(ctx.shared_nets(ref, other.reference)):
                add(_rel(other.reference, ref, "CLOCKS", net,
                         [f"{other.reference} clock pin on {net}",
                          f"{ref} crystal terminal on {net}"], 0.85))

    # RESETS: MCU reset pin -> resistor network.
    for comp in ctx.components:
        ref = comp.reference
        if not is_mcu(ctx, ref):
            continue
        for net in ctx.nets_with_pin_name(ref, *RESET_PIN_NAMES):
            for other in ctx.refs_on(net):
                if other != ref and is_resistor(ctx, other):
                    add(_rel(ref, other, "RESETS", net,
                             [f"{ref} reset pin on {net}",
                              f"{other} connected to reset net {net}"], 0.75))

    # FEEDBACK: regulator feedback pin -> divider resistors.
    for comp in ctx.components:
        ref = comp.reference
        if not is_regulator(ctx, ref):
            continue
        for net in ctx.nets_with_pin_name(ref, *FB_PIN_NAMES):
            for other in ctx.refs_on(net):
                if other != ref and is_resistor(ctx, other):
                    add(_rel(ref, other, "FEEDBACK", net,
                             [f"{ref} feedback pin on {net}",
                              f"{other} in feedback network"], 0.8))

    # SENSES: sensor -> conditioning amplifier/ADC.
    power_or_ground = ctx.power_nets() | ctx.ground_nets()
    for comp in ctx.components:
        ref = comp.reference
        if not is_sensor(ctx, ref):
            continue
        for other in ctx.components:
            if other.reference == ref:
                continue
            if is_opamp(ctx, other.reference) or is_adc(ctx, other.reference):
                for net in sorted(ctx.shared_nets(ref, other.reference) - power_or_ground):
                    add(_rel(ref, other.reference, "SENSES", net,
                             [f"{ref} sensor output on {net}",
                              f"{other.reference} input on {net}"], 0.7))

    # SIGNAL_TO: transceiver <-> MCU on signal nets.
    for comp in ctx.components:
        ref = comp.reference
        if not is_transceiver(ctx, ref):
            continue
        for other in ctx.components:
            if other.reference == ref or not is_mcu(ctx, other.reference):
                continue
            for net in sorted(ctx.shared_nets(ref, other.reference) - power_or_ground):
                add(_rel(ref, other.reference, "SIGNAL_TO", net,
                         [f"{ref} and {other.reference} share signal net {net}"], 0.75))

    # PROTECTS: TVS/fuse on a power net protects the other components on it.
    power_nets = ctx.power_nets()
    for comp in ctx.components:
        ref = comp.reference
        text = ctx.text(ref)
        if "TVS" in text or "ESD" in text or "FUSE" in text:
            for net in sorted(ctx.ref_nets.get(ref, set()) & power_nets):
                for other in ctx.refs_on(net):
                    if other != ref:
                        add(_rel(ref, other, "PROTECTS", net,
                                 [f"{ref} protection device on power net {net}",
                                  f"{other} shares protected net {net}"], 0.65))

    return relationships
