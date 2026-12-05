"""Review dashboard panel (M11.7).

Finding table with severity/category/status filters, a detail panel and review
actions that call the ReviewService.
"""
from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ..theme import SEVERITY_COLORS

COLUMNS = ["ID", "Severity", "Category", "Title", "Components", "Risk", "Status"]


class ReviewDashboard(QWidget):
    """Finding table plus detail panel and review actions."""

    finding_selected = pyqtSignal(str)
    decision_made = pyqtSignal(str, str)  # finding_id, decision

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._findings: list = []
        self._by_id: dict[str, object] = {}
        self._current_id: str = ""

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        # Filters
        filters = QHBoxLayout()
        self.severity_filter = QComboBox()
        self.severity_filter.addItems(
            ["All severities", "CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"]
        )
        self.severity_filter.currentTextChanged.connect(self._apply_filters)
        self.category_filter = QComboBox()
        self.category_filter.addItems([
            "All categories", "ELECTRICAL", "POWER", "SIGNAL",
            "PROTECTION", "THERMAL", "DFM", "DFT", "AI",
        ])
        self.category_filter.currentTextChanged.connect(self._apply_filters)
        self.status_filter = QComboBox()
        self.status_filter.addItems([
            "All statuses", "OPEN", "CONFIRMED", "REJECTED",
            "WAIVED", "FIXED", "NEEDS_REVIEW",
        ])
        self.status_filter.currentTextChanged.connect(self._apply_filters)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search findings...")
        self.search.textChanged.connect(self._apply_filters)
        filters.addWidget(self.severity_filter)
        filters.addWidget(self.category_filter)
        filters.addWidget(self.status_filter)
        filters.addWidget(self.search)
        layout.addLayout(filters)

        splitter = QSplitter(Qt.Orientation.Vertical)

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
        splitter.addWidget(self.table)

        # Detail panel
        detail = QWidget()
        detail_layout = QVBoxLayout(detail)
        detail_layout.setContentsMargins(0, 0, 0, 0)
        self.detail = QTextEdit()
        self.detail.setReadOnly(True)
        detail_layout.addWidget(self.detail)

        actions = QHBoxLayout()
        self.comment = QLineEdit()
        self.comment.setPlaceholderText("Comment (required for waiver)...")
        actions.addWidget(self.comment)
        for label, decision in (
            ("Confirm", "CONFIRM"), ("Reject", "REJECT"),
            ("Waive", "WAIVE"), ("Mark Fixed", "MARK_FIXED"),
            ("Comment", "COMMENT"),
        ):
            button = QPushButton(label)
            button.clicked.connect(
                lambda _checked=False, d=decision: self._decide(d)
            )
            actions.addWidget(button)
        detail_layout.addLayout(actions)
        splitter.addWidget(detail)
        splitter.setSizes([400, 250])
        layout.addWidget(splitter)

    # --- data -------------------------------------------------------------

    def load(self, findings, workflow=None) -> None:
        self._findings = list(findings)
        self._by_id = {f.finding_id: f for f in self._findings}
        self._workflow = workflow
        self.table.setRowCount(len(self._findings))
        for row, finding in enumerate(self._findings):
            status = (
                workflow.status_of(finding.finding_id) if workflow else finding.review_status
            )
            values = [
                finding.finding_id, finding.severity, finding.category,
                finding.title, ", ".join(finding.related_components),
                finding.risk_level, status,
            ]
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setData(Qt.ItemDataRole.UserRole, finding.finding_id)
                if column == 1:
                    color = SEVERITY_COLORS.get(finding.severity)
                    if color:
                        item.setForeground(QColor(color))
                self.table.setItem(row, column, item)

    def _on_selection(self) -> None:
        items = self.table.selectedItems()
        if not items:
            return
        finding_id = items[0].data(Qt.ItemDataRole.UserRole)
        if not finding_id:
            return
        self._current_id = finding_id
        finding = self._by_id.get(finding_id)
        if finding is not None:
            self.detail.setPlainText(self._format_detail(finding))
        self.finding_selected.emit(finding_id)

    def _format_detail(self, finding) -> str:
        lines = [
            f"Finding: {finding.finding_id}",
            f"Rule: {finding.rule_id}",
            f"Category: {finding.category}",
            f"Severity: {finding.severity}   Risk: {finding.risk_level}",
            f"Title: {finding.title}",
            "",
            finding.description,
            "",
            f"Components: {', '.join(finding.related_components) or '-'}",
            f"Nets: {', '.join(finding.related_nets) or '-'}",
            f"Evidence: {', '.join(finding.evidence_ids) or '-'}",
            f"Datasheet: {', '.join(finding.datasheet_references) or '-'}",
        ]
        if finding.calculation:
            lines.append(f"Calculation: {finding.calculation}")
        if finding.assumptions:
            lines.append("Assumptions:")
            lines.extend(f"  - {a}" for a in finding.assumptions)
        if finding.suggested_action:
            lines.append(f"Suggested action: {finding.suggested_action}")
        if self._workflow is not None:
            history = self._workflow.history(finding.finding_id)
            if history:
                lines.append("")
                lines.append("Review history:")
                for record in history:
                    lines.append(
                        f"  {record.timestamp} {record.decision} "
                        f"{record.previous_status} -> {record.new_status}"
                        + (f" ({record.comment})" if record.comment else "")
                    )
        return "\n".join(lines)

    def _decide(self, decision: str) -> None:
        if not self._current_id:
            return
        self.decision_made.emit(self._current_id, decision)

    def _apply_filters(self) -> None:
        severity = self.severity_filter.currentText()
        category = self.category_filter.currentText()
        status = self.status_filter.currentText()
        text = self.search.text().strip().lower()

        for row in range(self.table.rowCount()):
            finding_id = self.table.item(row, 0).data(Qt.ItemDataRole.UserRole)
            finding = self._by_id.get(finding_id)
            if finding is None:
                continue
            visible = True
            if severity != "All severities" and finding.severity != severity:
                visible = False
            if category != "All categories" and finding.category != category:
                visible = False
            if status != "All statuses":
                current = (
                    self._workflow.status_of(finding_id)
                    if getattr(self, "_workflow", None) else finding.review_status
                )
                if current != status:
                    visible = False
            if text:
                haystack = " ".join([
                    finding.finding_id, finding.title, finding.description,
                    " ".join(finding.related_components),
                ]).lower()
                if text not in haystack:
                    visible = False
            self.table.setRowHidden(row, not visible)
