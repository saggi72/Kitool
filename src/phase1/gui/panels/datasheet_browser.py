"""Datasheet browser panel (M11.9).

Shows component datasheet parameters with provenance. Missing data is shown as
UNKNOWN, never filled in.
"""
from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

COLUMNS = ["Parameter", "Value", "Unit", "Group", "Source", "Page", "Provenance"]


class DatasheetBrowser(QWidget):
    """Datasheet parameter browser."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        row = QHBoxLayout()
        self.component_selector = QComboBox()
        self.component_selector.currentTextChanged.connect(self._show_component)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search parameters...")
        self.search.textChanged.connect(self._apply_filter)
        row.addWidget(QLabel("Component:"))
        row.addWidget(self.component_selector)
        row.addWidget(self.search)
        layout.addLayout(row)

        self.summary = QLabel("No datasheet data loaded.")
        layout.addWidget(self.summary)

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
        layout.addWidget(self.table)

        self._knowledge_by_ref: dict[str, object] = {}

    def load(self, component_knowledge) -> None:
        self._knowledge_by_ref = {k.reference: k for k in component_knowledge}
        self.component_selector.blockSignals(True)
        self.component_selector.clear()
        self.component_selector.addItems(sorted(self._knowledge_by_ref))
        self.component_selector.blockSignals(False)

        verified = sum(
            1 for k in component_knowledge if k.provenance == "DATASHEET_VERIFIED"
        )
        self.summary.setText(
            f"{len(component_knowledge)} components, "
            f"{verified} with datasheet data."
        )
        if self.component_selector.count():
            self._show_component(self.component_selector.currentText())

    def _show_component(self, reference: str) -> None:
        knowledge = self._knowledge_by_ref.get(reference)
        self.table.setRowCount(0)
        if knowledge is None:
            return
        rows = []
        for group_name, params in (
            ("electrical_characteristics", knowledge.electrical_characteristics),
            ("absolute_maximum_ratings", knowledge.absolute_maximum_ratings),
            ("recommended_operating", knowledge.recommended_operating),
            ("thermal_characteristics", knowledge.thermal_characteristics),
        ):
            for param in params:
                rows.append([
                    param.name, str(param.value), param.unit, group_name,
                    param.source, param.page, param.provenance,
                ])
        if not rows:
            self.summary.setText(
                f"{reference}: no datasheet parameters (provenance "
                f"{knowledge.provenance})."
            )
            return
        self.table.setRowCount(len(rows))
        for row, values in enumerate(rows):
            for column, value in enumerate(values):
                self.table.setItem(row, column, QTableWidgetItem(value))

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
