"""Component explorer panel (M11.5).

Table of components with reference, value, footprint, library, roles, blocks
and pin status. Selecting a row shows details in the properties panel.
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

COLUMNS = ["Reference", "Value", "Footprint", "Library", "Roles", "Blocks", "Pins"]


class ComponentExplorer(QWidget):
    """Component inventory table."""

    component_selected = pyqtSignal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self.search = QLineEdit()
        self.search.setPlaceholderText("Filter components...")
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

        self._rows: list[tuple[str, list[str]]] = []

    def load(self, context) -> None:
        """Fill the table from a pipeline context."""
        analysis_by_ref = {}
        if context.topology is not None:
            analysis_by_ref = {
                a.reference: a for a in context.topology.component_analysis
            }
        blocks_by_ref: dict[str, list[str]] = {}
        for block in (context.functional_blocks or {}).get("blocks", []):
            for ref in block.get("components", []):
                blocks_by_ref.setdefault(ref, []).append(block["block_id"])

        self._rows = []
        for comp in context.data.components:
            analysis = analysis_by_ref.get(comp.reference)
            roles = ", ".join(analysis.roles) if analysis else ""
            blocks = ", ".join(blocks_by_ref.get(comp.reference, []))
            connected = sum(1 for p in comp.pins if p.status == "CONNECTED")
            pins = f"{connected}/{len(comp.pins)}"
            self._rows.append((comp.reference, [
                comp.reference, comp.value, comp.footprint,
                comp.library_id, roles, blocks, pins,
            ]))

        self.table.setRowCount(len(self._rows))
        for row, (ref, values) in enumerate(self._rows):
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setData(Qt.ItemDataRole.UserRole, ref)
                self.table.setItem(row, column, item)

    def _on_selection(self) -> None:
        items = self.table.selectedItems()
        if not items:
            return
        ref = items[0].data(Qt.ItemDataRole.UserRole)
        if ref:
            self.component_selected.emit(ref)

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
