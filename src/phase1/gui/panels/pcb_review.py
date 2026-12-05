"""PCB review dashboard panel (M13.13).

Shows the PCB review summary, findings by severity and category, DRC results
and recommendations.
"""
from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ..theme import SEVERITY_COLORS

_SEVERITY_COLORS = {
    "CRITICAL": "#cf222e",
    "ERROR": "#cf222e",
    "WARNING": "#9a6700",
    "INFO": "#1a7f37",
}


def _table(columns: list[str]) -> QTableWidget:
    table = QTableWidget(0, len(columns))
    table.setHorizontalHeaderLabels(columns)
    table.setAlternatingRowColors(True)
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    return table


class PCBReviewDashboard(QWidget):
    """PCB design review dashboard."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._findings: list = []
        self._by_id: dict[str, object] = {}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self.summary = QLabel("No PCB review data.")
        layout.addWidget(self.summary)

        filters = QHBoxLayout()
        self.severity_filter = QComboBox()
        self.severity_filter.addItems(
            ["All severities", "CRITICAL", "ERROR", "WARNING", "INFO"]
        )
        self.severity_filter.currentTextChanged.connect(self._apply_filters)
        self.category_filter = QComboBox()
        self.category_filter.addItems([
            "All categories", "CONNECTIVITY", "PLACEMENT", "FUNCTIONAL_ZONE",
            "POWER_INTEGRITY", "THERMAL", "ROUTING", "DFM",
            "SIGNAL_INTEGRITY", "KICAD_DRC",
        ])
        self.category_filter.currentTextChanged.connect(self._apply_filters)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search findings...")
        self.search.textChanged.connect(self._apply_filters)
        filters.addWidget(self.severity_filter)
        filters.addWidget(self.category_filter)
        filters.addWidget(self.search)
        layout.addLayout(filters)

        self.tabs = QTabWidget()

        self.findings_table = _table(
            ["ID", "Severity", "Category", "Description", "Subject", "Status"]
        )
        self.findings_table.itemSelectionChanged.connect(self._on_selection)
        self.tabs.addTab(self.findings_table, "Findings")

        self.detail = QTextEdit()
        self.detail.setReadOnly(True)
        self.tabs.addTab(self.detail, "Detail")

        self.drc_table = _table(
            ["Type", "Severity", "Description", "Items"]
        )
        self.tabs.addTab(self.drc_table, "KiCad DRC")

        self.recommendations = _table(
            ["Recommendation", "Finding", "Action"]
        )
        self.tabs.addTab(self.recommendations, "Recommendations")

        layout.addWidget(self.tabs)

    def load(self, review_result) -> None:
        """Fill every tab from a PCB review result."""
        self._findings = list(review_result.findings)
        self._by_id = {f.finding_id: f for f in self._findings}

        self.summary.setText(
            f"Status: {review_result.overall_status} | "
            f"Findings: {len(self._findings)} | "
            f"Critical: {review_result.severity_counts.get('CRITICAL', 0)} | "
            f"Error: {review_result.severity_counts.get('ERROR', 0)} | "
            f"Warning: {review_result.severity_counts.get('WARNING', 0)} | "
            f"Info: {review_result.severity_counts.get('INFO', 0)}"
        )

        # Findings table
        self.findings_table.setRowCount(len(self._findings))
        for row, finding in enumerate(self._findings):
            values = [
                finding.finding_id, finding.severity, finding.category,
                finding.description,
                finding.component or finding.net or "-",
                finding.status,
            ]
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setData(Qt.ItemDataRole.UserRole, finding.finding_id)
                if column == 1:
                    color = _SEVERITY_COLORS.get(finding.severity)
                    if color:
                        item.setForeground(QColor(color))
                self.findings_table.setItem(row, column, item)

        # DRC table
        drc = review_result.drc_report
        violations = drc.violations if drc else []
        self.drc_table.setRowCount(len(violations))
        for row, violation in enumerate(violations):
            values = [
                violation.type, violation.severity, violation.description,
                ", ".join(i.description for i in violation.items),
            ]
            for column, value in enumerate(values):
                self.drc_table.setItem(row, column, QTableWidgetItem(value))

        # Recommendations
        from ...pcb.review import build_recommendations

        recommendations = build_recommendations(self._findings)
        self.recommendations.setRowCount(len(recommendations))
        for row, recommendation in enumerate(recommendations):
            values = [
                recommendation["recommendation_id"],
                recommendation["finding_id"],
                recommendation["action"],
            ]
            for column, value in enumerate(values):
                self.recommendations.setItem(row, column, QTableWidgetItem(value))

    def _on_selection(self) -> None:
        items = self.findings_table.selectedItems()
        if not items:
            return
        finding_id = items[0].data(Qt.ItemDataRole.UserRole)
        finding = self._by_id.get(finding_id)
        if finding is None:
            return
        lines = [
            f"Finding: {finding.finding_id}",
            f"Rule: {finding.rule_id}",
            f"Category: {finding.category}",
            f"Severity: {finding.severity}   Status: {finding.status}",
            "",
            finding.description,
            "",
            f"Component: {finding.component or '-'}",
            f"Net: {finding.net or '-'}",
            f"Footprint: {finding.footprint or '-'}",
            f"Layer: {finding.layer or '-'}",
            f"Coordinates: {finding.coordinates or '-'}",
            "",
            "Evidence:",
        ]
        lines.extend(f"  - {e}" for e in finding.evidence)
        if finding.rationale:
            lines.append("")
            lines.append(f"Rationale: {finding.rationale}")
        if finding.recommended_action:
            lines.append(f"Recommended action: {finding.recommended_action}")
        lines.append("")
        lines.append(f"Confidence: {finding.confidence}")
        lines.append(f"Verification: {finding.verification_method}")
        lines.append(f"Provenance: {finding.provenance}")
        self.detail.setPlainText("\n".join(lines))
        self.tabs.setCurrentWidget(self.detail)

    def _apply_filters(self) -> None:
        severity = self.severity_filter.currentText()
        category = self.category_filter.currentText()
        text = self.search.text().strip().lower()

        for row in range(self.findings_table.rowCount()):
            finding_id = self.findings_table.item(row, 0).data(
                Qt.ItemDataRole.UserRole
            )
            finding = self._by_id.get(finding_id)
            if finding is None:
                continue
            visible = True
            if severity != "All severities" and finding.severity != severity:
                visible = False
            if category != "All categories" and finding.category != category:
                visible = False
            if text:
                haystack = " ".join([
                    finding.finding_id, finding.description,
                    finding.component, finding.net,
                ]).lower()
                if text not in haystack:
                    visible = False
            self.findings_table.setRowHidden(row, not visible)
