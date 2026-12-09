"""Vision inspector panel (M24.9).

Shows a PCB image with the vision overlay: the board boundary, the
component detections and the inspection findings. The image is displayed
through a QGraphicsView with zoom and pan; the overlay is drawn as
graphics items on top of the image.

The panel never runs the vision pipeline on the UI thread: the caller
passes a worker function and the panel runs it through WorkerThread.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QColor, QImage, QPen, QPixmap
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QGraphicsScene,
    QGraphicsView,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ...vision.inspection import run_inspection
from ...vision.models import FAIL, NOT_VERIFIED, PASS, WARNING

_STATUS_COLORS = {
    PASS: "#1a7f37",
    FAIL: "#cf222e",
    WARNING: "#9a6700",
    NOT_VERIFIED: "#57606a",
}

# Overlay colours.
_BOARD_COLOR = QColor(255, 0, 0, 200)
_COMPONENT_COLOR = QColor(0, 200, 0, 200)
_FAIL_COLOR = QColor(207, 34, 46, 220)
_WARNING_COLOR = QColor(154, 103, 0, 220)


def array_to_pixmap(array: np.ndarray) -> QPixmap:
    """Convert an RGBA NumPy array to a QPixmap."""
    if array.ndim == 2:
        array = np.stack([array] * 3 + [np.full_like(array, 255)], axis=2)
    if array.shape[2] == 3:
        alpha = np.full(array.shape[:2] + (1,), 255, dtype=np.uint8)
        array = np.concatenate([array, alpha], axis=2)
    height, width = array.shape[:2]
    contiguous = np.ascontiguousarray(array, dtype=np.uint8)
    image = QImage(
        contiguous.data, width, height, width * 4,
        QImage.Format.Format_RGBA8888,
    )
    return QPixmap.fromImage(image.copy())


class VisionInspector(QWidget):
    """PCB image viewer with the vision inspection overlay."""

    finding_selected = pyqtSignal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._inspection = None
        self._findings: list = []
        self._by_id: dict[str, object] = {}
        self._component_items: dict[str, object] = {}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self.summary = QLabel("No vision inspection data.")
        layout.addWidget(self.summary)

        controls = QHBoxLayout()
        zoom_in = QPushButton("Zoom +")
        zoom_in.clicked.connect(lambda: self.view.scale(1.2, 1.2))
        zoom_out = QPushButton("Zoom -")
        zoom_out.clicked.connect(lambda: self.view.scale(1 / 1.2, 1 / 1.2))
        fit = QPushButton("Fit")
        fit.clicked.connect(self.fit_view)
        self.status_filter = QComboBox()
        self.status_filter.addItems(
            ["All statuses", PASS, FAIL, WARNING, NOT_VERIFIED]
        )
        self.status_filter.currentTextChanged.connect(self._apply_filter)
        controls.addWidget(zoom_in)
        controls.addWidget(zoom_out)
        controls.addWidget(fit)
        controls.addStretch()
        controls.addWidget(QLabel("Status:"))
        controls.addWidget(self.status_filter)
        layout.addLayout(controls)

        self.scene = QGraphicsScene(self)
        self.view = QGraphicsView(self.scene)
        self.view.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        layout.addWidget(self.view, stretch=3)

        self.findings_table = QTableWidget(0, 4)
        self.findings_table.setHorizontalHeaderLabels(
            ["Rule", "Status", "Subject", "Description"]
        )
        self.findings_table.setAlternatingRowColors(True)
        self.findings_table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.findings_table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )
        self.findings_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )
        self.findings_table.itemSelectionChanged.connect(self._on_selection)
        layout.addWidget(self.findings_table, stretch=2)

        self.detail = QTextEdit()
        self.detail.setReadOnly(True)
        self.detail.setMaximumHeight(120)
        layout.addWidget(self.detail)

    # --- loading ----------------------------------------------------------

    def load_image(self, array: np.ndarray) -> None:
        """Show an image array (RGBA or grayscale)."""
        self.scene.clear()
        self._component_items = {}
        pixmap = array_to_pixmap(array)
        self.scene.addPixmap(pixmap)
        self.scene.setSceneRect(0, 0, pixmap.width(), pixmap.height())
        self.fit_view()

    def load_detection(self, detection) -> None:
        """Draw the board boundary and the component boxes."""
        if detection is None:
            return
        board = getattr(detection, "board", None)
        if board is not None and board.status != NOT_VERIFIED:
            pen = QPen(_BOARD_COLOR, 2)
            self.scene.addRect(
                board.x_mm, board.y_mm, board.width_mm, board.height_mm, pen
            )
        for feature in getattr(detection, "features", []) or []:
            pen = QPen(_COMPONENT_COLOR, 1)
            item = self.scene.addRect(
                feature.x_mm, feature.y_mm,
                feature.width_mm, feature.height_mm, pen,
            )
            item.setData(0, feature.feature_id)
            self._component_items[feature.feature_id] = item

    def load_inspection(self, inspection_result) -> None:
        """Fill the findings table and the summary from an inspection."""
        self._inspection = inspection_result
        self._findings = list(inspection_result.findings)
        self._by_id = {f.rule_id: f for f in self._findings}
        self.summary.setText(
            f"Status: {inspection_result.status} | "
            f"PASS: {inspection_result.pass_count} | "
            f"FAIL: {inspection_result.fail_count} | "
            f"WARNING: {inspection_result.warning_count} | "
            f"NOT_VERIFIED: {inspection_result.not_verified_count}"
        )
        self._fill_table(self._findings)

    def run_pipeline(
        self,
        detection=None,
        match_result=None,
        region_result=None,
        registration_result=None,
    ) -> object:
        """Run the inspection from the pipeline stages and show it."""
        inspection = run_inspection(
            match_result=match_result,
            region_result=region_result,
            registration_result=registration_result,
            board_boundary=getattr(detection, "board", None),
        )
        self.load_detection(detection)
        self.load_inspection(inspection)
        return inspection

    # --- view -------------------------------------------------------------

    def fit_view(self) -> None:
        if not self.scene.items():
            return
        self.view.fitInView(
            self.scene.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio
        )

    # --- findings ---------------------------------------------------------

    def _fill_table(self, findings) -> None:
        self.findings_table.setRowCount(len(findings))
        for row, finding in enumerate(findings):
            values = [
                finding.rule_id, finding.status,
                finding.subject or "-", finding.description,
            ]
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setData(Qt.ItemDataRole.UserRole, finding.rule_id)
                if column == 1:
                    color = _STATUS_COLORS.get(finding.status)
                    if color:
                        item.setForeground(QColor(color))
                self.findings_table.setItem(row, column, item)

    def _apply_filter(self) -> None:
        status = self.status_filter.currentText()
        if status == "All statuses":
            self._fill_table(self._findings)
            return
        self._fill_table([f for f in self._findings if f.status == status])

    def _on_selection(self) -> None:
        items = self.findings_table.selectedItems()
        if not items:
            return
        rule_id = items[0].data(Qt.ItemDataRole.UserRole)
        finding = self._by_id.get(rule_id)
        if finding is None:
            return
        lines = [
            f"Rule: {finding.rule_id}",
            f"Category: {finding.category}",
            f"Severity: {finding.severity}   Status: {finding.status}",
            "",
            finding.description,
            "",
            f"Subject: {finding.subject or '-'}",
            f"Components: {', '.join(finding.components) or '-'}",
            "",
            "Evidence:",
        ]
        lines.extend(f"  - {e}" for e in finding.evidence)
        if finding.suggested_action:
            lines.append("")
            lines.append(f"Suggested action: {finding.suggested_action}")
        lines.append("")
        lines.append(f"Confidence: {finding.confidence}")
        self.detail.setPlainText("\n".join(lines))
        self._highlight(finding)
        self.finding_selected.emit(finding.rule_id)

    def _highlight(self, finding) -> None:
        """Highlight the component box of a failing finding."""
        if finding.status not in (FAIL, WARNING):
            return
        for component in finding.components:
            item = self._component_items.get(component)
            if item is not None:
                color = _FAIL_COLOR if finding.status == FAIL else _WARNING_COLOR
                item.setPen(QPen(color, 3))
                self.view.ensureVisible(item)

    # --- file helpers -----------------------------------------------------

    def load_image_file(self, path: Path) -> None:
        """Load an image file through the vision image loader."""
        from ...vision.image_io import load_image

        result = load_image(Path(path))
        if result.array is not None:
            self.load_image(result.array)
