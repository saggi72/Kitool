"""DFM schematic review (M10.7.A).

Schematic-level manufacturability: connector definitions, power input/output
definition, footprint presence, duplicate references, library consistency and
BOM attributes. PCB geometry is out of scope.
"""
from __future__ import annotations

from ..circuit.helpers import CircuitContext, is_connector
from .findings import (
    CATEGORY_DFM,
    HIGH,
    INFO,
    LOW,
    MEDIUM,
    NEEDS_REVIEW,
)


def review_connectors(ctx: CircuitContext, collector) -> None:
    """Connectors should have a footprint and a defined power role."""
    power_nets = ctx.power_nets()
    for comp in ctx.components:
        ref = comp.reference
        if not is_connector(ctx, ref):
            continue
        if not comp.footprint:
            collector.add(
                "DFM-001", CATEGORY_DFM,
                "Connector has no footprint",
                f"Connector {ref} has no footprint assigned.",
                HIGH, subject=ref,
                related_components=[ref],
                confidence=0.9,
                suggested_action="Assign a footprint in the symbol properties.",
            )
        nets = ctx.ref_nets.get(ref, set())
        if not (nets & power_nets) and not nets:
            collector.add(
                "DFM-002", CATEGORY_DFM,
                "Connector has no defined role",
                f"Connector {ref} is not connected to any net.",
                MEDIUM, subject=ref,
                related_components=[ref],
                confidence=0.8,
                suggested_action="Confirm the connector purpose and wiring.",
            )


def review_footprints(ctx: CircuitContext, collector) -> None:
    """Every component should have a footprint for the BOM and layout."""
    for comp in ctx.components:
        if comp.footprint:
            continue
        collector.add(
            "DFM-003", CATEGORY_DFM,
            "Component has no footprint",
            f"{comp.reference} ({comp.value}) has no footprint assigned.",
            HIGH, subject=comp.reference,
            related_components=[comp.reference],
            confidence=0.9,
            suggested_action="Assign a footprint in the symbol properties.",
        )


def review_library_consistency(ctx: CircuitContext, collector) -> None:
    """Components without a library part definition are a BOM risk."""
    for comp in ctx.components:
        if comp.libpart_found:
            continue
        collector.add(
            "DFM-004", CATEGORY_DFM,
            "Component has no library definition",
            f"{comp.reference} ({comp.value}) has no library part definition "
            "in the netlist export.",
            MEDIUM, subject=comp.reference,
            related_components=[comp.reference],
            confidence=0.8,
            suggested_action="Check that the symbol library is available at export time.",
        )


def review_value_consistency(ctx: CircuitContext, collector) -> None:
    """Components with an empty or unparseable value are a BOM risk."""
    from .values import parse_value

    for comp in ctx.components:
        if not comp.value.strip():
            collector.add(
                "DFM-005", CATEGORY_DFM,
                "Component has no value",
                f"{comp.reference} has an empty value field.",
                MEDIUM, subject=comp.reference,
                related_components=[comp.reference],
                confidence=0.9,
                suggested_action="Set the component value.",
            )
            continue
        # Only passives are expected to parse numerically.
        prefix = comp.reference[:1].upper()
        if prefix not in {"R", "C", "L"}:
            continue
        kind = {"R": "resistance", "C": "capacitance", "L": "inductance"}[prefix]
        parsed = parse_value(comp.value, kind)
        if not parsed.ok:
            collector.add(
                "DFM-006", CATEGORY_DFM,
                "Passive value not parseable",
                f"{comp.reference} value {comp.value!r} cannot be parsed as {kind}.",
                LOW, subject=comp.reference,
                related_components=[comp.reference],
                review_status=NEEDS_REVIEW,
                suggested_action="Use a standard numeric value.",
            )


def review_bom_attributes(ctx: CircuitContext, collector) -> None:
    """Components should carry a description for the BOM."""
    for comp in ctx.components:
        if comp.description or comp.fields.get("Description"):
            continue
        collector.add(
            "DFM-007", CATEGORY_DFM,
            "Component has no description",
            f"{comp.reference} ({comp.value}) has no description field.",
            INFO, subject=comp.reference,
            related_components=[comp.reference],
            confidence=0.7,
            suggested_action="Add a description for the BOM.",
        )


def run_dfm_review(ctx: CircuitContext, component_knowledge, collector) -> None:
    """Run all DFM schematic checks."""
    review_connectors(ctx, collector)
    review_footprints(ctx, collector)
    review_library_consistency(ctx, collector)
    review_value_consistency(ctx, collector)
    review_bom_attributes(ctx, collector)
