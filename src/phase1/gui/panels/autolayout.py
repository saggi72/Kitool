"""Auto-layout workspace panel (M14.16).

Shows the auto-layout result: optimization summary, groups, zones, ranking,
routing and thermal estimates and the export status.
"""
from __future__ import annotations

from PyQt6.QtCore import Qt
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


class AutoLayoutWorkspace(QWidget):
    """Auto-layout result viewer."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self.summary = QLabel("No auto-layout data.")
        layout.addWidget(self.summary)

        self.tabs = QTabWidget()

        self.overview = QTextEdit()
        self.overview.setReadOnly(True)
        self.tabs.addTab(self.overview, "Overview")

        self.groups = _table(["Group", "Members", "Anchor", "Mobility", "Priority"])
        self.tabs.addTab(self.groups, "Groups")

        self.zones = _table(["Zone", "Size (mm)", "Groups"])
        self.tabs.addTab(self.zones, "Zones")

        self.ranking = _table(
            ["Candidate", "Rank", "Valid", "Score", "Blocking"]
        )
        self.tabs.addTab(self.ranking, "Ranking")

        self.estimates = QTextEdit()
        self.estimates.setReadOnly(True)
        self.tabs.addTab(self.estimates, "Estimates")

        layout.addWidget(self.tabs)

    def load(self, layout_result) -> None:
        """Fill every tab from an auto-layout result."""
        optimization = layout_result.optimization
        self.summary.setText(
            f"Status: {layout_result.status} | "
            f"Components: {len(layout_result.components)} | "
            f"Groups: {len(layout_result.groups)} | "
            f"Zones: {len(layout_result.zones.zones) if layout_result.zones else 0} | "
            f"Solutions: {len(layout_result.solutions)}"
        )

        lines = [f"Status: {layout_result.status}"]
        if layout_result.reason:
            lines.append(f"Reason: {layout_result.reason}")
        if optimization is not None:
            lines.extend([
                "",
                f"Iterations: {optimization.iterations_run}",
                f"Accepted: {optimization.accepted_moves}",
                f"Rejected: {optimization.rejected_moves}",
                f"Elapsed: {optimization.elapsed_s:.2f}s",
                f"Stopping: {optimization.stopping_reason}",
                f"Hard violations: {optimization.best_score.hard_violations}",
                f"Soft score: {optimization.best_score.total:.2f}",
            ])
        if layout_result.export is not None:
            lines.extend([
                "",
                f"Export: {layout_result.export.status}",
                f"Export ok: {layout_result.export.ok}",
                f"Applied: {len(layout_result.export.applied)}",
                f"Skipped: {len(layout_result.export.skipped)}",
            ])
        self.overview.setPlainText("\n".join(lines))

        self.groups.setRowCount(len(layout_result.groups))
        for row, group in enumerate(layout_result.groups):
            values = [
                group.group_id, str(len(group.members)), group.anchor,
                group.mobility, str(group.priority),
            ]
            for column, value in enumerate(values):
                self.groups.setItem(row, column, QTableWidgetItem(value))

        zones = layout_result.zones.zones if layout_result.zones else []
        self.zones.setRowCount(len(zones))
        for row, zone in enumerate(zones):
            values = [
                zone.zone_id,
                f"{zone.width_mm:.1f} x {zone.height_mm:.1f}",
                ", ".join(zone.groups),
            ]
            for column, value in enumerate(values):
                self.zones.setItem(row, column, QTableWidgetItem(value))

        ranked = layout_result.ranking.ranked if layout_result.ranking else []
        self.ranking.setRowCount(len(ranked))
        for row, candidate in enumerate(ranked):
            values = [
                candidate.solution_id, str(candidate.rank),
                "yes" if candidate.valid else "no",
                f"{candidate.total_score:.2f}",
                str(candidate.blocking_findings),
            ]
            for column, value in enumerate(values):
                self.ranking.setItem(row, column, QTableWidgetItem(value))

        solution = layout_result.solutions[0] if layout_result.solutions else None
        if solution is not None:
            self.estimates.setPlainText(
                "Routing:\n"
                + str(solution.routing_estimation)
                + "\n\nThermal:\n"
                + str(solution.thermal_estimation)
            )
