"""Project explorer panel (M11.3).

Tree view of the project: schematic, components, blocks, connectivity, power,
signal, knowledge, datasheets, review findings by severity, AI analysis,
reports and logs.
"""
from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QLineEdit,
    QMenu,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

# Item roles: (kind, payload)
ROLE_KIND = Qt.ItemDataRole.UserRole
ROLE_PAYLOAD = Qt.ItemDataRole.UserRole + 1


class ProjectExplorer(QWidget):
    """Navigation tree for one analysed project."""

    item_activated = pyqtSignal(str, object)  # kind, payload

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self.search = QLineEdit()
        self.search.setPlaceholderText("Search project...")
        self.search.textChanged.connect(self._apply_filter)
        layout.addWidget(self.search)

        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setAlternatingRowColors(True)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._context_menu)
        self.tree.itemDoubleClicked.connect(self._activate)
        layout.addWidget(self.tree)

        self._root: QTreeWidgetItem | None = None

    # --- building ---------------------------------------------------------

    def clear(self) -> None:
        self.tree.clear()
        self._root = None

    def set_project(self, name: str) -> QTreeWidgetItem:
        self.clear()
        self._root = QTreeWidgetItem([name])
        self.tree.addTopLevelItem(self._root)
        self._root.setExpanded(True)
        return self._root

    def add_group(self, title: str, kind: str = "", payload=None,
                  parent: QTreeWidgetItem | None = None) -> QTreeWidgetItem:
        parent = parent or self._root
        item = QTreeWidgetItem([title])
        item.setData(0, ROLE_KIND, kind)
        item.setData(0, ROLE_PAYLOAD, payload)
        parent.addChild(item)
        return item

    def add_item(self, parent: QTreeWidgetItem, title: str, kind: str,
                 payload=None) -> QTreeWidgetItem:
        item = QTreeWidgetItem([title])
        item.setData(0, ROLE_KIND, kind)
        item.setData(0, ROLE_PAYLOAD, payload)
        parent.addChild(item)
        return item

    def populate(self, outcome) -> None:
        """Fill the tree from an analysis outcome."""
        context = outcome.context
        project_name = (
            context.options.project_name or context.schematic.stem
        )
        root = self.set_project(project_name)

        # Schematic
        schematic = self.add_group("Schematic", "schematic", str(context.schematic))
        self.add_item(schematic, context.schematic.name, "schematic_file",
                      str(context.schematic))

        # Components
        components = self.add_group(
            f"Components ({len(context.data.components)})", "components"
        )
        for comp in context.data.components:
            self.add_item(
                components, f"{comp.reference}  {comp.value}", "component",
                comp.reference,
            )

        # Functional blocks
        blocks = (context.functional_blocks or {}).get("blocks", [])
        blocks_group = self.add_group(f"Functional Blocks ({len(blocks)})", "blocks")
        for block in blocks:
            self.add_item(
                blocks_group,
                f"{block['block_id']} ({len(block.get('components', []))})",
                "block", block["block_id"],
            )

        # Connectivity
        nets = context.data.nets
        nets_group = self.add_group(f"Connectivity ({len(nets)} nets)", "connectivity")
        for net in nets:
            self.add_item(nets_group, net.name, "net", net.name)

        # Power architecture
        power_group = self.add_group("Power Architecture", "power")
        power_nets = context.extras.get("power_nets") or []
        for net in power_nets:
            self.add_item(power_group, net, "power_net", net)

        # Signal paths
        signal_group = self.add_group("Signal Paths", "signal")
        topology = context.topology
        if topology is not None:
            for rel in topology.relationships:
                self.add_item(
                    signal_group,
                    f"{rel.source} -> {rel.target} ({rel.kind})",
                    "relationship", rel,
                )

        # Circuit knowledge
        knowledge_group = self.add_group("Circuit Knowledge", "knowledge")
        matches = context.extras.get("topology_matches") or []
        for match in matches:
            self.add_item(
                knowledge_group,
                f"{match.name} [{match.status}]",
                "topology", match.topology_id,
            )

        # Datasheets
        datasheets = self.add_group("Datasheets", "datasheets")
        for knowledge in context.extras.get("component_knowledge", []):
            if knowledge.provenance == "DATASHEET_VERIFIED":
                self.add_item(
                    datasheets, knowledge.reference, "datasheet", knowledge.reference
                )

        # Engineering review by severity
        review_result = outcome.review_result
        review_group = self.add_group("Engineering Review", "review")
        if review_result is not None:
            for severity in ("CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"):
                findings = [
                    f for f in review_result.findings if f.severity == severity
                ]
                severity_item = self.add_item(
                    review_group, f"{severity} ({len(findings)})",
                    "severity", severity,
                )
                for finding in findings:
                    self.add_item(
                        severity_item, f"{finding.finding_id}  {finding.title}",
                        "finding", finding.finding_id,
                    )

        # AI analysis
        ai_group = self.add_group("AI Analysis", "ai")
        reasoning = context.extras.get("reasoning")
        if reasoning is not None:
            self.add_item(ai_group, f"Reasoning: {reasoning.status}", "ai_status",
                          reasoning.status)
        if review_result is not None and review_result.ai_review is not None:
            self.add_item(
                ai_group, f"Review: {review_result.ai_review.status}",
                "ai_status", review_result.ai_review.status,
            )

        # Reports
        reports = self.add_group("Reports", "reports")
        for path in sorted(outcome.output_dir.rglob("*.html")):
            self.add_item(reports, path.name, "report", str(path))

        # Logs
        self.add_group("Logs", "logs")

    # --- interaction ------------------------------------------------------

    def _activate(self, item: QTreeWidgetItem, _column: int) -> None:
        kind = item.data(0, ROLE_KIND) or ""
        payload = item.data(0, ROLE_PAYLOAD)
        if kind:
            self.item_activated.emit(kind, payload)

    def _context_menu(self, position) -> None:
        item = self.tree.itemAt(position)
        if item is None:
            return
        menu = QMenu(self)
        expand = menu.addAction("Expand All")
        collapse = menu.addAction("Collapse All")
        menu.addSeparator()
        open_item = menu.addAction("Open")
        action = menu.exec(self.tree.viewport().mapToGlobal(position))
        if action == expand:
            self.tree.expandAll()
        elif action == collapse:
            self.tree.collapseAll()
        elif action == open_item:
            self._activate(item, 0)

    def _apply_filter(self, text: str) -> None:
        text = text.strip().lower()
        root = self.tree.invisibleRootItem()
        for i in range(root.childCount()):
            self._filter_item(root.child(i), text)

    def _filter_item(self, item: QTreeWidgetItem, text: str) -> bool:
        match = not text or text in item.text(0).lower()
        child_match = False
        for i in range(item.childCount()):
            child_match = self._filter_item(item.child(i), text) or child_match
        visible = match or child_match
        item.setHidden(not visible)
        if text and child_match:
            item.setExpanded(True)
        return visible
