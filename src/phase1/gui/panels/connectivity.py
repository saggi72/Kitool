"""Connectivity explorer panel (M11.5).

Table of nets with members, classification and related findings.
"""
from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QLineEdit,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

COLUMNS = ["Net", "Members", "Components", "Type", "Findings"]


class ConnectivityExplorer(QWidget):
    """Net table with power/signal classification."""

    net_selected = pyqtSignal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self.search = QLineEdit()
        self.search.setPlaceholderText("Filter nets...")
        self.search.textChanged.connect(self._apply_filter)
        layout.addWidget(self.search)

        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )
        self.table.itemSelectionChanged.connect(self._on_selection)
        layout.addWidget(self.table)

    def load(self, context, findings=None) -> None:
        from ...circuit.helpers import CircuitContext

        circuit = CircuitContext(context.data.components, context.data.nets)
        power_nets = circuit.power_nets()
        ground_nets = circuit.ground_nets()

        findings_by_net: dict[str, list[str]] = {}
        for finding in findings or []:
            for net in finding.related_nets:
                findings_by_net.setdefault(net, []).append(finding.finding_id)

        nets = context.data.nets
        self.table.setRowCount(len(nets))
        for row, net in enumerate(nets):
            if net.name in ground_nets:
                net_type = "GROUND"
            elif net.name in power_nets:
                net_type = "POWER"
            else:
                net_type = "SIGNAL"
            members = ", ".join(
                f"{n['reference']}.{n['pin']}" for n in net.nodes
            )
            components = ", ".join(sorted({n["reference"] for n in net.nodes}))
            values = [
                net.name, members, components, net_type,
                ", ".join(findings_by_net.get(net.name, [])),
            ]
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setData(Qt.ItemDataRole.UserRole, net.name)
                self.table.setItem(row, column, item)

    def _on_selection(self) -> None:
        items = self.table.selectedItems()
        if not items:
            return
        net = items[0].data(Qt.ItemDataRole.UserRole)
        if net:
            self.net_selected.emit(net)

    def _apply_filter(self, text: str) -> None:
        text = text.strip().lower()
        for row in range(self.table.rowCount()):
            visible = False
            for column in range(self.table.columnCount()):
                item = self.table.item(row, column)
                if item and text in item.text().lower():
                    visible = True
                    break
            self.table.setRowHidden(row, not visible)
