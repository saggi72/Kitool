"""Protection and safety review (M10.5).

Ten protection groups. A protection device is never treated as proof of
safety: each check verifies placement, components and coverage.
"""
from __future__ import annotations

from ..circuit.helpers import (
    CircuitContext,
    is_capacitor,
    is_connector,
    is_diode,
    is_fet,
    is_fuse,
    is_inductor,
    is_resistor,
)
from .findings import (
    CATEGORY_PROTECTION,
    HIGH,
    INFO,
    LOW,
    MEDIUM,
    NEEDS_REVIEW,
)


def review_reverse_polarity(ctx: CircuitContext, knowledge_by_ref, collector) -> None:
    """Input power should have reverse polarity protection."""
    power_nets = ctx.power_nets()
    ground_nets = ctx.ground_nets()
    for comp in ctx.components:
        ref = comp.reference
        if not is_connector(ctx, ref):
            continue
        nets = ctx.ref_nets.get(ref, set())
        if not (nets & power_nets):
            continue
        has_series_diode = False
        for net in nets & power_nets:
            for other in ctx.refs_on(net):
                if other == ref or not is_diode(ctx, other):
                    continue
                other_nets = ctx.ref_nets.get(other, set())
                if other_nets & power_nets and not (other_nets & ground_nets):
                    has_series_diode = True
                    break
        if not has_series_diode:
            collector.add(
                "PRT-001", CATEGORY_PROTECTION,
                "No reverse polarity protection",
                f"Input connector {ref} has no series diode or protection device.",
                MEDIUM, subject=ref,
                related_components=[ref],
                related_nets=sorted(nets & power_nets),
                confidence=0.6,
                suggested_action="Add a series diode or ideal-diode controller.",
            )


def review_overvoltage(ctx: CircuitContext, knowledge_by_ref, collector) -> None:
    """Power nets should have overvoltage clamping."""
    power_nets = ctx.power_nets()
    for net in sorted(power_nets):
        members = ctx.refs_on(net)
        if len(members) < 2:
            continue
        has_clamp = any(
            is_diode(ctx, ref) and "TVS" in ctx.text(ref)
            for ref in members
        )
        if not has_clamp:
            collector.add(
                "PRT-002", CATEGORY_PROTECTION,
                "Power net has no overvoltage clamp",
                f"Power net {net} has no TVS diode.",
                LOW, subject=net,
                related_components=sorted(members),
                related_nets=[net],
                confidence=0.5,
                suggested_action="Add a TVS diode if the net is exposed to transients.",
            )


def review_overcurrent(ctx: CircuitContext, knowledge_by_ref, collector) -> None:
    """Power input should have overcurrent protection."""
    power_nets = ctx.power_nets()
    for comp in ctx.components:
        ref = comp.reference
        if not is_connector(ctx, ref):
            continue
        nets = ctx.ref_nets.get(ref, set()) & power_nets
        if not nets:
            continue
        has_fuse = any(
            is_fuse(ctx, other)
            for net in nets for other in ctx.refs_on(net) if other != ref
        )
        if not has_fuse:
            collector.add(
                "PRT-003", CATEGORY_PROTECTION,
                "No overcurrent protection",
                f"Input connector {ref} has no fuse or current limiter.",
                MEDIUM, subject=ref,
                related_components=[ref],
                related_nets=sorted(nets),
                confidence=0.6,
                suggested_action="Add a fuse or current-limiting device.",
            )


def review_esd(ctx: CircuitContext, knowledge_by_ref, collector) -> None:
    """External connectors should have ESD protection."""
    ground_nets = ctx.ground_nets()
    for comp in ctx.components:
        ref = comp.reference
        if not is_connector(ctx, ref):
            continue
        nets = ctx.ref_nets.get(ref, set())
        has_esd = False
        for net in nets:
            for other in ctx.refs_on(net):
                if other == ref:
                    continue
                if is_diode(ctx, other) and (
                    "ESD" in ctx.text(other) or "TVS" in ctx.text(other)
                ):
                    has_esd = True
                    break
            if has_esd:
                break
        if not has_esd:
            collector.add(
                "PRT-004", CATEGORY_PROTECTION,
                "Connector has no ESD protection",
                f"Connector {ref} has no ESD/TVS diode on its signal nets.",
                LOW, subject=ref,
                related_components=[ref],
                related_nets=sorted(nets),
                confidence=0.5,
                suggested_action="Add ESD protection on externally accessible signals.",
            )


def review_inductive_load(ctx: CircuitContext, knowledge_by_ref, collector) -> None:
    """Inductive loads need a flyback path."""
    ground_nets = ctx.ground_nets()
    power_nets = ctx.power_nets()
    for comp in ctx.components:
        ref = comp.reference
        if not is_fet(ctx, ref):
            continue
        drain_nets = ctx.nets_with_pin_name(ref, "D", "DRAIN")
        for net in drain_nets:
            has_flyback = any(
                is_diode(ctx, other) and other != ref
                for other in ctx.refs_on(net)
            )
            has_inductive_load = any(
                is_inductor(ctx, other) or "RELAY" in ctx.text(other)
                or "SOLENOID" in ctx.text(other) or "MOTOR" in ctx.text(other)
                for other in ctx.refs_on(net)
            )
            if has_inductive_load and not has_flyback:
                collector.add(
                    "PRT-005", CATEGORY_PROTECTION,
                    "Inductive load has no flyback diode",
                    f"{ref} drain net {net} drives an inductive load without a flyback diode.",
                    HIGH, subject=ref,
                    related_components=[ref],
                    related_nets=[net],
                    confidence=0.7,
                    suggested_action="Add a flyback diode across the inductive load.",
                )


def review_thermal_protection(ctx: CircuitContext, knowledge_by_ref, collector) -> None:
    """Power ICs should declare thermal protection when available."""
    for comp in ctx.components:
        ref = comp.reference
        knowledge = knowledge_by_ref.get(ref)
        if knowledge is None:
            continue
        if not knowledge.protection_features:
            continue
        if any("thermal" in f.lower() for f in knowledge.protection_features):
            collector.add(
                "PRT-006", CATEGORY_PROTECTION,
                "Thermal protection present",
                f"{ref} declares thermal protection: "
                f"{', '.join(knowledge.protection_features)}.",
                INFO, subject=ref,
                related_components=[ref],
                confidence=0.9,
            )


def review_short_circuit(ctx: CircuitContext, knowledge_by_ref, collector) -> None:
    """Regulator outputs should have short-circuit protection when declared."""
    for comp in ctx.components:
        ref = comp.reference
        knowledge = knowledge_by_ref.get(ref)
        if knowledge is None or not knowledge.protection_features:
            continue
        if any("short" in f.lower() for f in knowledge.protection_features):
            collector.add(
                "PRT-007", CATEGORY_PROTECTION,
                "Short-circuit protection present",
                f"{ref} declares short-circuit protection.",
                INFO, subject=ref,
                related_components=[ref],
                confidence=0.9,
            )


def review_surge(ctx: CircuitContext, knowledge_by_ref, collector) -> None:
    """Surge protection is only checked when the requirement is declared."""
    collector.add(
        "PRT-008", CATEGORY_PROTECTION,
        "Surge protection requirement not declared",
        "No surge requirement was provided; surge protection is not evaluated.",
        INFO, subject="project",
        review_status=NEEDS_REVIEW,
        suggested_action="Declare the surge requirement if the product needs it.",
    )


def review_undervoltage(ctx: CircuitContext, knowledge_by_ref, collector) -> None:
    """Undervoltage lockout is only checked when declared by the IC."""
    for comp in ctx.components:
        ref = comp.reference
        knowledge = knowledge_by_ref.get(ref)
        if knowledge is None or not knowledge.protection_features:
            continue
        if any("under" in f.lower() or "uvlo" in f.lower()
               for f in knowledge.protection_features):
            collector.add(
                "PRT-009", CATEGORY_PROTECTION,
                "Undervoltage lockout present",
                f"{ref} declares undervoltage protection.",
                INFO, subject=ref,
                related_components=[ref],
                confidence=0.9,
            )


def review_output_protection(ctx: CircuitContext, knowledge_by_ref, collector) -> None:
    """Output connectors should have protection on externally exposed nets."""
    power_nets = ctx.power_nets()
    for comp in ctx.components:
        ref = comp.reference
        if not is_connector(ctx, ref):
            continue
        nets = ctx.ref_nets.get(ref, set())
        if not (nets & power_nets):
            continue
        has_cap = any(
            is_capacitor(ctx, other)
            for net in nets for other in ctx.refs_on(net) if other != ref
        )
        if not has_cap:
            collector.add(
                "PRT-010", CATEGORY_PROTECTION,
                "Output connector has no bulk capacitor",
                f"Output connector {ref} has no bulk capacitor on its power net.",
                LOW, subject=ref,
                related_components=[ref],
                related_nets=sorted(nets & power_nets),
                confidence=0.5,
                suggested_action="Add a bulk capacitor at the output connector.",
            )


def run_protection_review(ctx: CircuitContext, component_knowledge, collector) -> None:
    """Run all protection review checks."""
    knowledge_by_ref = {k.reference: k for k in component_knowledge}
    review_reverse_polarity(ctx, knowledge_by_ref, collector)
    review_overvoltage(ctx, knowledge_by_ref, collector)
    review_overcurrent(ctx, knowledge_by_ref, collector)
    review_esd(ctx, knowledge_by_ref, collector)
    review_inductive_load(ctx, knowledge_by_ref, collector)
    review_thermal_protection(ctx, knowledge_by_ref, collector)
    review_short_circuit(ctx, knowledge_by_ref, collector)
    review_surge(ctx, knowledge_by_ref, collector)
    review_undervoltage(ctx, knowledge_by_ref, collector)
    review_output_protection(ctx, knowledge_by_ref, collector)
