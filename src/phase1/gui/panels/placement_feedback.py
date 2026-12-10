"""Placement feedback panel (M25.8).

Shows the placement feedback, the candidate comparison and a visual
preview of the original and proposed positions. The panel calls the
application service (the controller); it never runs placement algorithms
inside the widget.
"""
from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPen
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QGraphicsScene,
    QGraphicsView,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ...pcb.placement_feedback.controller import preview_payload
from ...pcb.placement_feedback.models import (
    ACTIONABLE,
    CANDIDATE_REJECTED,
    CANDIDATE_VALID,
    EXEC_COMPLETED,
    EXEC_INFEASIBLE,
    EXEC_NO_IMPROVEMENT,
    EXEC_NOT_VERIFIED,
)

_STATUS_COLORS = {
    EXEC_COMPLETED: "#1a7f37",
    EXEC_NO_IMPROVEMENT: "#9a6700",
    EXEC_INFEASIBLE: "#cf222e",
    EXEC_NOT_VERIFIED: "#57606a",
}

_ORIGINAL_COLOR = QColor(87, 96, 106, 220)
_PROPOSED_COLOR = QColor(26, 127, 55, 220)
_REJECTED_COLOR = QColor(207, 34, 46, 220)


class PlacementFeedbackPanel(QWidget):
    """Placement feedback viewer with candidate comparison and preview."""

    candidate_selected = pyqtSignal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._result = None
        self._feedbacks: list = []
        self._candidates: list = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self.summary = QLabel("No placement feedback data.")
        layout.addWidget(self.summary)

        controls = QHBoxLayout()
        self.class_filter = QComboBox()
        self.class_filter.addItems(
            ["All classes", ACTIONABLE, "MANUAL_REVIEW", "INFORMATIONAL"]
        )
        self.class_filter.currentTextChanged.connect(self._apply_filter)
        self.status_filter = QComboBox()
        self.status_filter.addItems(
            ["All statuses", CANDIDATE_VALID, CANDIDATE_REJECTED]
        )
        self.status_filter.currentTextChanged.connect(self._apply_filter)
        controls.addWidget(QLabel("Feedback:"))
        controls.addWidget(self.class_filter)
        controls.addWidget(QLabel("Candidate:"))
        controls.addWidget(self.status_filter)
        controls.addStretch()
        layout.addLayout(controls)

        self.feedback_table = QTableWidget(0, 4)
        self.feedback_table.setHorizontalHeaderLabels(
            ["Feedback", "Class", "Components", "Description"]
        )
        self.feedback_table.setAlternatingRowColors(True)
        self.feedback_table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.feedback_table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )
        self.feedback_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )
        layout.addWidget(self.feedback_table, stretch=2)

        self.candidate_table = QTableWidget(0, 6)
        self.candidate_table.setHorizontalHeaderLabels(
            ["Candidate", "Component", "From", "To", "Score", "Status"]
        )
        self.candidate_table.setAlternatingRowColors(True)
        self.candidate_table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.candidate_table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )
        self.candidate_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )
        self.candidate_table.itemSelectionChanged.connect(self._on_selection)
        layout.addWidget(self.candidate_table, stretch=2)

        self.scene = QGraphicsScene(self)
        self.view = QGraphicsView(self.scene)
        self.view.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        layout.addWidget(self.view, stretch=3)

        self.detail = QTextEdit()
        self.detail.setReadOnly(True)
        self.detail.setMaximumHeight(120)
        layout.addWidget(self.detail)

    # --- loading ----------------------------------------------------------

    def load_result(self, result) -> None:
        """Fill every view from a placement optimization result."""
        self._result = result
        self._feedbacks = list(result.feedbacks)
        self._candidates = (
            list(result.generated_candidates)
            + list(result.rejected_candidates)
        )
        self.summary.setText(
            f"Status: {result.execution_status} | "
            f"Mode: {result.mode} | "
            f"Feedbacks: {len(result.feedbacks)} | "
            f"Generated: {len(result.generated_candidates)} | "
            f"Rejected: {len(result.rejected_candidates)} | "
            f"Selected: "
            f"{result.selected_candidate.candidate_id if result.selected_candidate else '-'}"
        )
        self._fill_feedbacks(self._feedbacks)
        self._fill_candidates(self._candidates)
        self._draw_preview(result)

    def _fill_feedbacks(self, feedbacks) -> None:
        self.feedback_table.setRowCount(len(feedbacks))
        for row, feedback in enumerate(feedbacks):
            values = [
                feedback.feedback_id, feedback.classification,
                ", ".join(feedback.affected_components) or "-",
                feedback.description,
            ]
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setData(Qt.ItemDataRole.UserRole, feedback.feedback_id)
                self.feedback_table.setItem(row, column, item)

    def _fill_candidates(self, candidates) -> None:
        self.candidate_table.setRowCount(len(candidates))
        for row, candidate in enumerate(candidates):
            values = [
                candidate.candidate_id,
                candidate.component_reference,
                f"({candidate.original_x_mm:.1f}, "
                f"{candidate.original_y_mm:.1f})",
                f"({candidate.candidate_x_mm:.1f}, "
                f"{candidate.candidate_y_mm:.1f})",
                f"{candidate.total_score:.3f}",
                candidate.status,
            ]
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setData(Qt.ItemDataRole.UserRole, candidate.candidate_id)
                if column == 5:
                    color = (
                        _STATUS_COLORS.get(EXEC_COMPLETED)
                        if candidate.status == CANDIDATE_VALID
                        else _STATUS_COLORS.get(EXEC_INFEASIBLE)
                    )
                    if color:
                        item.setForeground(QColor(color))
                self.candidate_table.setItem(row, column, item)

    def _draw_preview(self, result) -> None:
        """Draw the original and proposed positions of the selected candidate."""
        self.scene.clear()
        payload = preview_payload(result)
        if payload["status"] != "READY":
            return
        for marker in payload["markers"]:
            original = marker["original"]
            proposed = marker["proposed"]
            self.scene.addEllipse(
                original["x_mm"] - 2, original["y_mm"] - 2, 4, 4,
                QPen(_ORIGINAL_COLOR, 1),
            )
            self.scene.addEllipse(
                proposed["x_mm"] - 2, proposed["y_mm"] - 2, 4, 4,
                QPen(_PROPOSED_COLOR, 2),
            )
            self.scene.addLine(
                original["x_mm"], original["y_mm"],
                proposed["x_mm"], proposed["y_mm"],
                QPen(_PROPOSED_COLOR, 1, Qt.PenStyle.DashLine),
            )
        self.view.fitInView(
            self.scene.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio
        )

    # --- interaction ------------------------------------------------------

    def _apply_filter(self) -> None:
        feedback_class = self.class_filter.currentText()
        if feedback_class == "All classes":
            self._fill_feedbacks(self._feedbacks)
        else:
            self._fill_feedbacks([
                f for f in self._feedbacks
                if f.classification == feedback_class
            ])
        status = self.status_filter.currentText()
        if status == "All statuses":
            self._fill_candidates(self._candidates)
        else:
            self._fill_candidates([
                c for c in self._candidates if c.status == status
            ])

    def _on_selection(self) -> None:
        items = self.candidate_table.selectedItems()
        if not items:
            return
        candidate_id = items[0].data(Qt.ItemDataRole.UserRole)
        candidate = next(
            (c for c in self._candidates if c.candidate_id == candidate_id),
            None,
        )
        if candidate is None:
            return
        lines = [
            f"Candidate: {candidate.candidate_id}",
            f"Component: {candidate.component_reference}",
            f"Kind: {candidate.kind}",
            f"Status: {candidate.status}",
            "",
            f"From: ({candidate.original_x_mm:.2f}, "
            f"{candidate.original_y_mm:.2f}) mm, "
            f"rotation {candidate.original_rotation:.1f}",
            f"To: ({candidate.candidate_x_mm:.2f}, "
            f"{candidate.candidate_y_mm:.2f}) mm, "
            f"rotation {candidate.candidate_rotation:.1f}",
            f"Move: {candidate.delta_mm:.2f} mm",
            "",
            f"Objectives: {candidate.objective_scores or '-'}",
            f"Total score: {candidate.total_score:.3f}",
        ]
        if candidate.rejection_reason:
            lines.append("")
            lines.append(f"Rejection: {candidate.rejection_reason}")
        self.detail.setPlainText("\n".join(lines))
        self.candidate_selected.emit(candidate.candidate_id)
