"""Power tree and signal flow viewers (M11.6).

Both are tree views built only from backend relationships. No edge is created
that the backend did not provide.
"""
from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

ROLE_KIND = Qt.ItemDataRole.UserRole
ROLE_PAYLOAD = Qt.ItemDataRole.UserRole + 1


class PowerTreeViewer(QWidget):
    """Power distribution tree from POWERED_BY edges."""

    node_selected = pyqtSignal(str, object)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Power net", "Powered components"])
        self.tree.itemDoubleClicked.connect(self._activate)
        layout.addWidget(self.tree)

    def load(self, knowledge_graph: dict | None) -> None:
        self.tree.clear()
        if not knowledge_graph:
            return
        from ...knowledge.graph import powered_components

        powered = powered_components(knowledge_graph)
        if not powered:
            root = QTreeWidgetItem(["No power tree available", ""])
            self.tree.addTopLevelItem(root)
            return
        for net, refs in powered.items():
            item = QTreeWidgetItem([net, ", ".join(refs)])
            item.setData(0, ROLE_KIND, "power_net")
            item.setData(0, ROLE_PAYLOAD, net)
            self.tree.addTopLevelItem(item)
            for ref in refs:
                child = QTreeWidgetItem([ref, ""])
                child.setData(0, ROLE_KIND, "component")
                child.setData(0, ROLE_PAYLOAD, ref)
                item.addChild(child)
            item.setExpanded(True)

    def _activate(self, item: QTreeWidgetItem, _column: int) -> None:
        kind = item.data(0, ROLE_KIND)
        if kind:
            self.node_selected.emit(kind, item.data(0, ROLE_PAYLOAD))


class SignalFlowViewer(QWidget):
    """Signal flow from circuit relationships."""

    node_selected = pyqtSignal(str, object)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Source", "Kind", "Target", "Via net"])
        self.tree.itemDoubleClicked.connect(self._activate)
        layout.addWidget(self.tree)

    def load(self, topology) -> None:
        self.tree.clear()
        if topology is None:
            return
        for rel in topology.relationships:
            item = QTreeWidgetItem([
                rel.source, rel.kind, rel.target, rel.via_net,
            ])
            item.setData(0, ROLE_KIND, "relationship")
            item.setData(0, ROLE_PAYLOAD, rel)
            self.tree.addTopLevelItem(item)

    def _activate(self, item: QTreeWidgetItem, _column: int) -> None:
        kind = item.data(0, ROLE_KIND)
        if kind:
            self.node_selected.emit(kind, item.data(0, ROLE_PAYLOAD))
