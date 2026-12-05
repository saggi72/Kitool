"""Component grouping engine (M12.4).

Groups components that should be placed close together. Groups come from
electrical relationships, functional blocks and critical placement patterns.
A group is never created from a shared reference prefix alone.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..circuit.helpers import (
    FB_PIN_NAMES,
    GATE_DRIVER_PIN_NAMES,
    SWITCH_PIN_NAMES,
    CircuitContext,
    is_capacitor,
    is_crystal,
    is_fet,
    is_gate_driver,
    is_mcu,
    is_regulator,
    is_resistor,
    is_transceiver,
)

# Group types.
ELECTRICAL_GROUP = "ELECTRICAL"
FUNCTIONAL_GROUP = "FUNCTIONAL"
CRITICAL_PLACEMENT_GROUP = "CRITICAL_PLACEMENT"

# Criticality.
CRITICAL = "CRITICAL"
HIGH = "HIGH"
MEDIUM = "MEDIUM"
LOW = "LOW"


@dataclass
class ComponentGroup:
    group_id: str
    components: list[str] = field(default_factory=list)
    group_type: str = ELECTRICAL_GROUP
    criticality: str = MEDIUM
    required_adjacency: bool = False
    relative_order: list[str] = field(default_factory=list)
    separation: list[str] = field(default_factory=list)
    placement_priority: int = 5
    evidence: list[str] = field(default_factory=list)
    constraint_source: str = ""

    def to_dict(self) -> dict:
        return {
            "group_id": self.group_id,
            "components": sorted(self.components),
            "group_type": self.group_type,
            "criticality": self.criticality,
            "required_adjacency": self.required_adjacency,
            "relative_order": list(self.relative_order),
            "separation": list(self.separation),
            "placement_priority": self.placement_priority,
            "evidence": list(self.evidence),
            "constraint_source": self.constraint_source,
        }


class GroupCollector:
    """Collects groups and assigns unique IDs."""

    def __init__(self) -> None:
        self._groups: list[ComponentGroup] = []
        self._ids: set[str] = set()

    def add(self, group_id: str, **kwargs) -> ComponentGroup:
        base = group_id
        unique = base
        counter = 2
        while unique in self._ids:
            unique = f"{base}-{counter}"
            counter += 1
        self._ids.add(unique)
        group = ComponentGroup(group_id=unique, **kwargs)
        self._groups.append(group)
        return group

    def all(self) -> list[ComponentGroup]:
        return list(self._groups)

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "group_count": len(self._groups),
            "groups": [g.to_dict() for g in self._groups],
        }


def _decoupling_groups(ctx: CircuitContext, collector: GroupCollector) -> None:
    """IC plus its decoupling capacitors."""
    power_nets = ctx.power_nets()
    ground_nets = ctx.ground_nets()
    for comp in ctx.components:
        ref = comp.reference
        power_pins = [
            p for p in comp.pins
            if p.electrical_type.strip().lower() == "power_in"
        ]
        if not power_pins or len(comp.pins) < 3:
            continue
        comp_power_nets = {
            ctx.pin_net.get((ref, p.number)) for p in power_pins
        } - {None}
        comp_power_nets &= power_nets
        if not comp_power_nets:
            continue
        caps = []
        for other in ctx.components:
            if other.reference == ref or not is_capacitor(ctx, other.reference):
                continue
            other_nets = ctx.ref_nets.get(other.reference, set())
            if other_nets & comp_power_nets and other_nets & ground_nets:
                caps.append(other.reference)
        if caps:
            collector.add(
                f"GRP-DECOUPLING-{ref}",
                components=[ref, *caps],
                group_type=ELECTRICAL_GROUP,
                criticality=HIGH,
                required_adjacency=True,
                placement_priority=3,
                evidence=[
                    f"{ref} supply pins on {', '.join(sorted(comp_power_nets))}",
                    f"Decoupling capacitors: {', '.join(sorted(caps))}",
                ],
                constraint_source="decoupling rule",
            )


def _crystal_group(ctx: CircuitContext, collector: GroupCollector) -> None:
    """MCU plus crystal and its load capacitors."""
    for comp in ctx.components:
        ref = comp.reference
        if not is_mcu(ctx, ref):
            continue
        crystals = [
            other.reference for other in ctx.components
            if other.reference != ref and is_crystal(ctx, other.reference)
            and len(ctx.shared_nets(ref, other.reference)) >= 2
        ]
        if not crystals:
            continue
        members = [ref, *crystals]
        # Load capacitors share a net with the crystal and reach ground.
        ground_nets = ctx.ground_nets()
        for crystal in crystals:
            for other in ctx.components:
                if other.reference in members or not is_capacitor(ctx, other.reference):
                    continue
                other_nets = ctx.ref_nets.get(other.reference, set())
                if other_nets & ctx.ref_nets.get(crystal, set()) and other_nets & ground_nets:
                    members.append(other.reference)
        collector.add(
            f"GRP-CRYSTAL-{ref}",
            components=members,
            group_type=CRITICAL_PLACEMENT_GROUP,
            criticality=CRITICAL,
            required_adjacency=True,
            placement_priority=2,
            evidence=[
                f"{ref} clock pins share nets with {', '.join(crystals)}",
                "Crystal oscillator loop must be short",
            ],
            constraint_source="clock circuit",
        )


def _switching_loop_group(ctx: CircuitContext, collector: GroupCollector) -> None:
    """Regulator switching loop: IC, inductor, diode, input and output caps."""
    power_nets = ctx.power_nets()
    ground_nets = ctx.ground_nets()
    for comp in ctx.components:
        ref = comp.reference
        if not is_regulator(ctx, ref):
            continue
        switch_nets = ctx.nets_with_pin_name(ref, *SWITCH_PIN_NAMES)
        if not switch_nets:
            continue
        members = [ref]
        for net in switch_nets:
            for other in ctx.refs_on(net):
                if other != ref and other not in members:
                    members.append(other)
        # Input and output capacitors on the regulator power nets.
        reg_nets = ctx.ref_nets.get(ref, set()) & power_nets
        for other in ctx.components:
            if other.reference in members or not is_capacitor(ctx, other.reference):
                continue
            other_nets = ctx.ref_nets.get(other.reference, set())
            if other_nets & reg_nets and other_nets & ground_nets:
                members.append(other.reference)
        collector.add(
            f"GRP-SWITCHING-{ref}",
            components=members,
            group_type=CRITICAL_PLACEMENT_GROUP,
            criticality=CRITICAL,
            required_adjacency=True,
            placement_priority=1,
            evidence=[
                f"{ref} switching nets: {', '.join(sorted(switch_nets))}",
                "Switching power loop must be compact",
            ],
            constraint_source="power conversion topology",
        )


def _gate_drive_group(ctx: CircuitContext, collector: GroupCollector) -> None:
    """Gate driver, series resistor and FET."""
    for comp in ctx.components:
        ref = comp.reference
        if not is_gate_driver(ctx, ref):
            continue
        members = [ref]
        for net in ctx.nets_with_pin_name(ref, *GATE_DRIVER_PIN_NAMES):
            for other in ctx.refs_on(net):
                if other == ref:
                    continue
                if is_fet(ctx, other):
                    if other not in members:
                        members.append(other)
                elif is_resistor(ctx, other):
                    if other not in members:
                        members.append(other)
                    # Follow the resistor to the FET gate.
                    for pin in ctx.by_ref[other].pins:
                        candidate = ctx.pin_net.get((other, pin.number))
                        if not candidate or candidate == net:
                            continue
                        for fet_ref in ctx.refs_on(candidate):
                            if is_fet(ctx, fet_ref) and fet_ref not in members:
                                members.append(fet_ref)
        if len(members) > 1:
            collector.add(
                f"GRP-GATE-{ref}",
                components=members,
                group_type=ELECTRICAL_GROUP,
                criticality=HIGH,
                required_adjacency=True,
                placement_priority=3,
                evidence=[f"{ref} gate drive path: {', '.join(members)}"],
                constraint_source="gate drive topology",
            )


def _can_termination_group(ctx: CircuitContext, collector: GroupCollector) -> None:
    """CAN transceiver and its termination network."""
    for comp in ctx.components:
        ref = comp.reference
        if not is_transceiver(ctx, ref):
            continue
        names = ctx.pin_names(ref)
        if not ({"CANH", "CANL"} <= names):
            continue
        canh_nets = ctx.nets_with_pin_name(ref, "CANH", "CAN_H")
        canl_nets = ctx.nets_with_pin_name(ref, "CANL", "CAN_L")
        members = [ref]
        for net in canh_nets:
            for other in ctx.refs_on(net):
                if other != ref and is_resistor(ctx, other):
                    if ctx.ref_nets.get(other, set()) & canl_nets:
                        members.append(other)
        if len(members) > 1:
            collector.add(
                f"GRP-CAN-TERM-{ref}",
                components=members,
                group_type=ELECTRICAL_GROUP,
                criticality=HIGH,
                required_adjacency=True,
                placement_priority=4,
                evidence=[f"{ref} CAN termination: {', '.join(members)}"],
                constraint_source="CAN bus topology",
            )


def _feedback_group(ctx: CircuitContext, collector: GroupCollector) -> None:
    """Regulator feedback divider."""
    for comp in ctx.components:
        ref = comp.reference
        if not is_regulator(ctx, ref):
            continue
        for net in ctx.nets_with_pin_name(ref, *FB_PIN_NAMES):
            resistors = [
                other for other in ctx.refs_on(net)
                if other != ref and is_resistor(ctx, other)
            ]
            if len(resistors) >= 2:
                collector.add(
                    f"GRP-FEEDBACK-{ref}",
                    components=[ref, *resistors],
                    group_type=ELECTRICAL_GROUP,
                    criticality=HIGH,
                    required_adjacency=True,
                    placement_priority=3,
                    evidence=[f"{ref} feedback divider on {net}"],
                    constraint_source="feedback network",
                )


def _functional_groups(context, collector: GroupCollector) -> None:
    """One functional group per functional block with two or more components."""
    for block in (context.functional_blocks or {}).get("blocks", []):
        components = block.get("components", [])
        if len(components) < 2:
            continue
        collector.add(
            f"GRP-FUNC-{block['block_id']}",
            components=list(components),
            group_type=FUNCTIONAL_GROUP,
            criticality=MEDIUM,
            required_adjacency=False,
            placement_priority=5,
            evidence=[
                f"Functional block {block['block_id']}",
                f"Review status {block.get('review_status', '')}",
            ],
            constraint_source="functional block",
        )


def build_groups(context) -> list[ComponentGroup]:
    """Build all component groups for a project."""
    ctx = CircuitContext(context.data.components, context.data.nets)
    collector = GroupCollector()
    _switching_loop_group(ctx, collector)
    _crystal_group(ctx, collector)
    _decoupling_groups(ctx, collector)
    _gate_drive_group(ctx, collector)
    _can_termination_group(ctx, collector)
    _feedback_group(ctx, collector)
    _functional_groups(context, collector)
    return collector.all()
