"""Functional block hierarchy assembly (M05).

Builds block records with component references, input/output/internal nets,
dependencies, confidence, evidence and review status, plus the nested
hierarchy tree.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..circuit.helpers import CircuitContext
from ..models import Component, Net
from .classifier import BlockAssignment
from .rules import BlockConfig


@dataclass
class BlockRecord:
    block_id: str
    name: str
    parent: str | None
    components: list[str] = field(default_factory=list)
    input_nets: list[str] = field(default_factory=list)
    output_nets: list[str] = field(default_factory=list)
    internal_nets: list[str] = field(default_factory=list)
    dependencies: list[str] = field(default_factory=list)
    confidence: float = 0.0
    evidence: list[str] = field(default_factory=list)
    review_status: str = "SUGGESTED"


def _classify_nets(
    ctx: CircuitContext,
    members: set[str],
    all_blocks_by_ref: dict[str, set[str]],
) -> tuple[list[str], list[str], list[str]]:
    """Split nets touching a block into input, output and internal nets.

    Ground nets are excluded: they are shared reference infrastructure, not
    block-specific inputs or outputs. Power nets touching the block are inputs.
    """
    ground_nets = ctx.ground_nets()
    power_nets = ctx.power_nets()
    inputs: set[str] = set()
    outputs: set[str] = set()
    internal: set[str] = set()

    for net in sorted(ctx.nets_by_name):
        if net in ground_nets:
            continue
        refs = ctx.refs_on(net)
        if not refs:
            continue
        inside = refs & members
        outside = refs - members
        if not inside:
            continue
        if net in power_nets:
            inputs.add(net)
            continue
        if not outside:
            internal.add(net)
            continue
        # A net leaving the block through a pin the block drives is an output.
        drives_out = False
        for ref, pin_num in ctx.net_members.get(net, []):
            if ref not in inside:
                continue
            pin = ctx.pin(ref, pin_num)
            if pin and pin.electrical_type.strip().lower() in {"output", "power_out"}:
                drives_out = True
                break
        if drives_out:
            outputs.add(net)
        else:
            inputs.add(net)

    return sorted(inputs), sorted(outputs), sorted(internal)


def build_hierarchy(
    components: list[Component],
    nets: list[Net],
    assignments: list[BlockAssignment],
    config: BlockConfig,
) -> dict:
    ctx = CircuitContext(components=components, nets=nets)
    by_ref = {c.reference: c for c in components}

    # Component -> set of blocks (primary + secondary).
    blocks_by_ref: dict[str, set[str]] = {}
    for assignment in assignments:
        blocks = {assignment.primary_block, *assignment.secondary_blocks}
        blocks_by_ref[assignment.reference] = blocks

    records: dict[str, BlockRecord] = {}
    for assignment in assignments:
        for block_id in blocks_by_ref[assignment.reference]:
            if block_id == "NEEDS_REVIEW":
                continue
            definition = config.blocks.get(block_id)
            if definition is None:
                continue
            record = records.setdefault(block_id, BlockRecord(
                block_id=block_id,
                name=definition.name,
                parent=definition.parent,
            ))
            if assignment.reference not in record.components:
                record.components.append(assignment.reference)
            record.confidence = max(record.confidence, assignment.confidence)
            record.evidence.extend(
                f"{assignment.reference}: {item}" for item in assignment.evidence[:2]
            )
            if assignment.status == "NEEDS_REVIEW":
                record.review_status = "NEEDS_REVIEW"

    # Nets, dependencies and review status per block.
    for block_id, record in records.items():
        members = set(record.components)
        inputs, outputs, internal = _classify_nets(ctx, members, blocks_by_ref)
        record.input_nets = inputs
        record.output_nets = outputs
        record.internal_nets = internal
        record.components.sort()

        dependencies: set[str] = set()
        for net in inputs + outputs:
            for ref in ctx.refs_on(net):
                for other_block in blocks_by_ref.get(ref, set()):
                    if other_block != block_id and other_block != "NEEDS_REVIEW":
                        dependencies.add(other_block)
        record.dependencies = sorted(dependencies)

        if not record.evidence:
            record.review_status = "NEEDS_REVIEW"

    # NEEDS_REVIEW pseudo-block for unassigned components.
    review_refs = sorted(
        a.reference for a in assignments if a.primary_block == "NEEDS_REVIEW"
    )
    if review_refs:
        records["NEEDS_REVIEW"] = BlockRecord(
            block_id="NEEDS_REVIEW",
            name="Needs Review",
            parent=None,
            components=review_refs,
            evidence=["Components without a confident functional block"],
            review_status="NEEDS_REVIEW",
        )

    # Nested hierarchy tree: include blocks with records and their ancestors.
    present = set(records)
    for block_id in list(present):
        present.update(config.ancestors(block_id))

    def build_tree(parent: str | None) -> list[dict]:
        tree = []
        for block in sorted(config.blocks.values(), key=lambda b: b.id):
            if block.parent != parent or block.id not in present:
                continue
            tree.append({
                "id": block.id,
                "name": block.name,
                "children": build_tree(block.id),
            })
        return tree

    return {
        "schema_version": 1,
        "blocks": [
            {
                "block_id": r.block_id,
                "name": r.name,
                "parent": r.parent,
                "components": r.components,
                "input_nets": r.input_nets,
                "output_nets": r.output_nets,
                "internal_nets": r.internal_nets,
                "dependencies": r.dependencies,
                "confidence": round(r.confidence, 3),
                "evidence": r.evidence,
                "review_status": r.review_status,
            }
            for r in sorted(records.values(), key=lambda r: r.block_id)
        ],
        "hierarchy": build_tree(None),
    }
