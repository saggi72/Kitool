"""PCB workspace panel (M12.12).

Shows board information, component placement preparation, functional zones,
constraints, routing preparation and layout validation.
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


class PCBWorkspace(QWidget):
    """PCB layout preparation workspace."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self.summary = QLabel("No PCB data.")
        layout.addWidget(self.summary)

        self.tabs = QTabWidget()

        self.overview = QTextEdit()
        self.overview.setReadOnly(True)
        self.tabs.addTab(self.overview, "PCB Overview")

        self.components = _table(
            ["Reference", "Footprint", "Zone", "Group", "Priority", "Fixed"]
        )
        self.tabs.addTab(self.components, "Placement Prep")

        self.zones = _table(["Zone", "Components", "Dependencies", "Separation"])
        self.tabs.addTab(self.zones, "Functional Zones")

        self.constraints = _table(
            ["Constraint", "Type", "Kind", "Priority", "Result"]
        )
        self.tabs.addTab(self.constraints, "Constraints")

        self.routing = _table(
            ["Net", "Class", "Priority", "Width", "Clearance", "Status"]
        )
        self.tabs.addTab(self.routing, "Routing Prep")

        self.validation = _table(["Rule", "Severity", "Subject", "Message"])
        self.tabs.addTab(self.validation, "Validation")

        layout.addWidget(self.tabs)

    def load(self, layout_result) -> None:
        """Fill every tab from a layout result."""
        project = layout_result.pcb_project
        board = layout_result.board
        validation = layout_result.validation

        self.summary.setText(
            f"Mode: {project.mode} | Source: {project.source} | "
            f"Components: {len(layout_result.components)} | "
            f"Zones: {len(layout_result.zones)} | "
            f"Validation: {validation.status} | "
            f"Handoff: {'yes' if validation.can_handoff else 'no'}"
        )

        self.overview.setPlainText(
            f"Board: {board.width_mm:.2f} x {board.height_mm:.2f} mm\n"
            f"Thickness: {board.thickness_mm} mm\n"
            f"Copper layers: {board.copper_layers}\n"
            f"Outline available: {board.outline_available}\n"
            f"Edge clearance: {board.edge_clearance_mm} mm\n"
            f"Area: {board.area_mm2:.1f} mm2\n"
            f"Connectors: {len(board.connectors)}\n"
            f"KiCad version: {project.kicad_version or 'unknown'}\n"
            f"Warnings: {', '.join(project.warnings) or 'none'}"
        )

        # Placement prep
        groups_by_ref: dict[str, list[str]] = {}
        for group in layout_result.groups:
            for ref in group.components:
                groups_by_ref.setdefault(ref, []).append(group.group_id)
        priorities_by_ref = {p.reference: p for p in layout_result.priorities}

        self.components.setRowCount(len(layout_result.components))
        for row, comp in enumerate(layout_result.components):
            priority = priorities_by_ref.get(comp.reference)
            values = [
                comp.reference,
                comp.footprint_id or "-",
                comp.preferred_zone or "-",
                ", ".join(groups_by_ref.get(comp.reference, [])) or "-",
                f"{priority.score} ({priority.category})" if priority else "-",
                "yes" if comp.fixed or comp.locked else "no",
            ]
            for column, value in enumerate(values):
                self.components.setItem(row, column, QTableWidgetItem(value))

        # Zones
        self.zones.setRowCount(len(layout_result.zones))
        for row, zone in enumerate(layout_result.zones):
            values = [
                zone.zone_id,
                ", ".join(sorted(zone.components)),
                ", ".join(zone.dependencies) or "-",
                ", ".join(zone.separation) or "-",
            ]
            for column, value in enumerate(values):
                self.zones.setItem(row, column, QTableWidgetItem(value))

        # Constraints
        self.constraints.setRowCount(len(layout_result.constraints))
        for row, constraint in enumerate(layout_result.constraints):
            values = [
                constraint.constraint_id,
                constraint.constraint_type,
                constraint.kind,
                str(constraint.priority),
                constraint.validation_result,
            ]
            for column, value in enumerate(values):
                self.constraints.setItem(row, column, QTableWidgetItem(value))

        # Routing
        requirements = layout_result.routing.get("requirements", [])
        self.routing.setRowCount(len(requirements))
        for row, requirement in enumerate(requirements):
            values = [
                requirement["net"],
                requirement["classification"],
                str(requirement["priority"]),
                str(requirement["preferred_width_mm"] or "UNDEFINED"),
                str(requirement["clearance_mm"] or "UNDEFINED"),
                requirement["status"],
            ]
            for column, value in enumerate(values):
                self.routing.setItem(row, column, QTableWidgetItem(value))

        # Validation
        findings = validation.findings
        self.validation.setRowCount(len(findings))
        for row, finding in enumerate(findings):
            values = [
                finding.rule_id, finding.severity,
                finding.subject, finding.message,
            ]
            for column, value in enumerate(values):
                self.validation.setItem(row, column, QTableWidgetItem(value))
