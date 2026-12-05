"""Properties panel (M11.2).

Shows details of the currently selected object: component, block, net or
finding.
"""
from __future__ import annotations

from PyQt6.QtWidgets import QTextEdit, QVBoxLayout, QWidget


class PropertiesPanel(QWidget):
    """Read-only detail view for the selected object."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.view = QTextEdit()
        self.view.setReadOnly(True)
        layout.addWidget(self.view)

    def show_text(self, text: str) -> None:
        self.view.setPlainText(text)

    def show_component(self, context, reference: str) -> None:
        comp = next(
            (c for c in context.data.components if c.reference == reference), None
        )
        if comp is None:
            self.show_text(f"Component {reference} not found.")
            return
        analysis = None
        if context.topology is not None:
            analysis = next(
                (a for a in context.topology.component_analysis
                 if a.reference == reference), None
            )
        lines = [
            f"Reference: {comp.reference}",
            f"Value: {comp.value}",
            f"Footprint: {comp.footprint or '-'}",
            f"Library: {comp.library_id or '-'}",
            f"Datasheet: {comp.datasheet or '-'}",
            f"Description: {comp.description or '-'}",
            f"Block: {comp.block}",
        ]
        if analysis is not None:
            lines.append(f"Roles: {', '.join(analysis.roles) or '-'}")
            lines.append(f"Role status: {analysis.status}")
        lines.append("")
        lines.append("Pins:")
        for pin in comp.pins:
            lines.append(
                f"  {pin.number}  {pin.name}  {pin.electrical_type}  "
                f"net={pin.net or '-'}  status={pin.status}"
            )
        self.show_text("\n".join(lines))

    def show_block(self, functional_blocks: dict | None, block_id: str) -> None:
        blocks = (functional_blocks or {}).get("blocks", [])
        block = next((b for b in blocks if b.get("block_id") == block_id), None)
        if block is None:
            self.show_text(f"Block {block_id} not found.")
            return
        lines = [
            f"Block: {block.get('block_id')}",
            f"Name: {block.get('name')}",
            f"Parent: {block.get('parent') or '-'}",
            f"Components: {', '.join(block.get('components', []))}",
            f"Input nets: {', '.join(block.get('input_nets', []))}",
            f"Output nets: {', '.join(block.get('output_nets', []))}",
            f"Internal nets: {', '.join(block.get('internal_nets', []))}",
            f"Dependencies: {', '.join(block.get('dependencies', []))}",
            f"Confidence: {block.get('confidence')}",
            f"Review: {block.get('review_status')}",
            "",
            "Evidence:",
        ]
        lines.extend(f"  - {e}" for e in block.get("evidence", []))
        self.show_text("\n".join(lines))

    def show_net(self, context, net_name: str) -> None:
        net = next((n for n in context.data.nets if n.name == net_name), None)
        if net is None:
            self.show_text(f"Net {net_name} not found.")
            return
        lines = [f"Net: {net.name}", f"Code: {net.code}", "", "Nodes:"]
        for node in net.nodes:
            lines.append(
                f"  {node['reference']}.{node['pin']}  "
                f"{node.get('pinfunction', '')}  {node.get('pintype', '')}"
            )
        self.show_text("\n".join(lines))
