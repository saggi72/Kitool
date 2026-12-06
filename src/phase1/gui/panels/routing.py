"""Routing workspace panel (M15.18).

Shows routing statistics, candidates, failures and DRC validation.
"""
from __future__ import annotations

from PyQt6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QLabel,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)


def _table(columns: list[str]) -> QTableWidget:
    table = QTableWidget(0, len(columns))
    table.setHorizontalHeaderLabels(columns)
    table.setAlternatingRowColors(True)
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    return table


class RoutingWorkspace(QWidget):
    """Auto-routing result viewer."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self.summary = QLabel("No routing data.")
        layout.addWidget(self.summary)

        self.tabs = QTabWidget()

        self.overview = QTextEdit()
        self.overview.setReadOnly(True)
        self.tabs.addTab(self.overview, "Overview")

        self.candidates = _table(
            ["Net", "Status", "Segments", "Vias", "Length (mm)"]
        )
        self.tabs.addTab(self.candidates, "Candidates")

        self.failures = _table(["Net", "Reason"])
        self.tabs.addTab(self.failures, "Failures")

        self.validation = QTextEdit()
        self.validation.setReadOnly(True)
        self.tabs.addTab(self.validation, "DRC")

        layout.addWidget(self.tabs)

    def load(self, routing_result) -> None:
        """Fill every tab from a routing result."""
        result = routing_result.result
        self.summary.setText(
            f"Status: {routing_result.status} | "
            f"Routed: {len(result.routed_nets)} | "
            f"Unrouted: {len(result.unrouted_nets)} | "
            f"Completion: {result.completion_pct:.1f}% | "
            f"Length: {result.total_length_mm:.1f} mm | "
            f"Vias: {result.total_vias}"
        )

        lines = [
            f"Status: {routing_result.status}",
            f"Routed nets: {len(result.routed_nets)}",
            f"Unrouted nets: {len(result.unrouted_nets)}",
            f"Completion: {result.completion_pct:.1f}%",
            f"Total length: {result.total_length_mm:.1f} mm",
            f"Total vias: {result.total_vias}",
            f"Elapsed: {result.elapsed_s:.2f}s",
        ]
        if routing_result.export is not None:
            lines.extend([
                "",
                f"Export: {routing_result.export.status}",
                f"Applied segments: {routing_result.export.applied_segments}",
                f"Applied vias: {routing_result.export.applied_vias}",
                f"Output tracks: {routing_result.export.output_tracks}",
            ])
        self.overview.setPlainText("\n".join(lines))

        self.candidates.setRowCount(len(result.candidates))
        for row, candidate in enumerate(result.candidates):
            values = [
                candidate.net, candidate.status, str(len(candidate.segments)),
                str(len(candidate.vias)), f"{candidate.length_mm:.1f}",
            ]
            for column, value in enumerate(values):
                self.candidates.setItem(row, column, QTableWidgetItem(value))

        failures = [c for c in result.candidates if c.status != "ROUTED"]
        self.failures.setRowCount(len(failures))
        for row, candidate in enumerate(failures):
            values = [candidate.net, candidate.reason]
            for column, value in enumerate(values):
                self.failures.setItem(row, column, QTableWidgetItem(value))

        validation = routing_result.validation
        if validation is not None:
            self.validation.setPlainText(
                f"Status: {validation.status}\n"
                f"Violations: {validation.violation_count}\n"
                f"Unconnected: {validation.unconnected_count}\n"
                f"Baseline violations (source board): "
                f"{validation.baseline_violation_count}\n"
                f"New violations from routing: "
                f"{validation.new_violation_count}\n"
                f"Error: {validation.error}"
            )
        else:
            self.validation.setPlainText("DRC not run.")
