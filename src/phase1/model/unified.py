"""Unified Circuit Model (M08.3).

One normalized document combining project, component, connectivity, functional
block and validation information with provenance. Built from stage outputs; it
never adds connectivity that the parser did not provide.
"""
from __future__ import annotations

from datetime import datetime, timezone

from .. import __version__


def _sha256(path) -> str:
    from ..reporting import sha256_file

    return sha256_file(path)


def build_unified_model(ctx) -> dict:
    data = ctx.data
    topology = ctx.topology
    blocks = ctx.functional_blocks or {}
    validation = ctx.validation

    analysis_by_ref = (
        {a.reference: a for a in topology.component_analysis} if topology else {}
    )
    blocks_by_ref: dict[str, list[str]] = {}
    for block in blocks.get("blocks", []):
        for ref in block.get("components", []):
            blocks_by_ref.setdefault(ref, []).append(block["block_id"])

    components = []
    for comp in data.components:
        analysis = analysis_by_ref.get(comp.reference)
        components.append({
            "reference": comp.reference,
            "value": comp.value,
            "footprint": comp.footprint,
            "library_id": comp.library_id,
            "datasheet": comp.datasheet,
            "properties": dict(comp.properties),
            "pins": [
                {
                    "number": p.number,
                    "name": p.name,
                    "electrical_type": p.electrical_type,
                    "net": p.net,
                    "status": p.status,
                    "status_basis": p.status_basis,
                    "logic": dict(p.logic),
                }
                for p in comp.pins
            ],
            "functional_roles": list(analysis.roles) if analysis else [],
            "functional_blocks": blocks_by_ref.get(comp.reference, []),
        })

    relationships = topology.relationships if topology else []
    power_kinds = {"FEEDBACK", "PROTECTS"}
    signal_kinds = {"SIGNAL_TO", "DRIVES", "CLOCKS", "RESETS", "SENSES"}

    unconnected_pins = [
        {"reference": c.reference, "pin": p.number, "basis": p.status_basis}
        for c in data.components for p in c.pins if p.status == "UNCONNECTED"
    ]
    unknown_pins = [
        {"reference": c.reference, "pin": p.number, "basis": p.status_basis}
        for c in data.components for p in c.pins if p.status == "UNKNOWN"
    ]

    return {
        "schema_version": 1,
        "project": {
            "name": ctx.options.project_name or ctx.schematic.stem,
            "kicad_version": ctx.kicad_version,
            "schematic_path": str(ctx.schematic),
            "schematic_sha256": _sha256(ctx.schematic),
            "project_uuid": data.meta.get("uuid", ""),
            "analysis_timestamp": datetime.now(timezone.utc).isoformat(),
            "parser_version": "1.0.0",
            "engine_version": __version__,
        },
        "summary": ctx.summary,
        "components": components,
        "connectivity": {
            "nets": [
                {"name": n.name, "code": n.code, "nodes": list(n.nodes)}
                for n in data.nets
            ],
            "relationships": [
                {
                    "source": r.source,
                    "target": r.target,
                    "kind": r.kind,
                    "via_net": r.via_net,
                    "confidence": r.confidence,
                    "evidence": list(r.evidence),
                }
                for r in relationships
            ],
            "power_relationships": [
                {"source": r.source, "target": r.target, "kind": r.kind,
                 "via_net": r.via_net}
                for r in relationships if r.kind in power_kinds
            ],
            "signal_relationships": [
                {"source": r.source, "target": r.target, "kind": r.kind,
                 "via_net": r.via_net}
                for r in relationships if r.kind in signal_kinds
            ],
            "unconnected_pins": unconnected_pins,
            "unknown_pins": unknown_pins,
        },
        "functional_blocks": blocks.get("blocks", []),
        "validation": validation.to_dict()["findings"] if validation else [],
    }
