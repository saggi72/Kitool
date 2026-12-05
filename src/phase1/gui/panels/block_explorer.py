"""Functional block explorer panel (M11.5).

Table of functional blocks with components, nets, dependencies, confidence and
review status.
"""
from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

COLUMNS = ["Block", "Components", "Input nets", "Output nets",
           "Dependencies", "Confidence", "Review"]


class BlockExplorer(QWidget):
    """Functional block table."""

    block_selected = pyqtSignal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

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

    def load(self, functional_blocks: dict | None) -> None:
        blocks = (functional_blocks or {}).get("blocks", [])
        self.table.setRowCount(len(blocks))
        for row, block in enumerate(blocks):
            values = [
                block.get("block_id", ""),
                ", ".join(block.get("components", [])),
                ", ".join(block.get("input_nets", [])),
                ", ".join(block.get("output_nets", [])),
                ", ".join(block.get("dependencies", [])),
                f"{block.get('confidence', 0):.2f}",
                block.get("review_status", ""),
            ]
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setData(Qt.ItemDataRole.UserRole, block.get("block_id", ""))
                self.table.setItem(row, column, item)

    def _on_selection(self) -> None:
        items = self.table.selectedItems()
        if not items:
            return
        block_id = items[0].data(Qt.ItemDataRole.UserRole)
        if block_id:
            self.block_selected.emit(block_id)
