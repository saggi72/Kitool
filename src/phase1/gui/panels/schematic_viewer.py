"""Schematic viewer panel (M11.4).

Renders a KiCad SVG export with zoom and pan. KiCad's SVG export does not carry
reference designators or UUIDs, so component highlighting is done through the
component list and selection sync rather than direct SVG highlighting. This
limitation is shown in the panel.
"""
from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtSvgWidgets import QGraphicsSvgItem
from PyQt6.QtWidgets import (
    QComboBox,
    QGraphicsScene,
    QGraphicsView,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class SchematicViewer(QWidget):
    """SVG schematic viewer with zoom and pan."""

    page_changed = pyqtSignal(int)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        row = QHBoxLayout()
        self.page_selector = QComboBox()
        self.page_selector.currentIndexChanged.connect(self._show_page)
        zoom_in = QPushButton("Zoom +")
        zoom_in.clicked.connect(lambda: self.view.scale(1.2, 1.2))
        zoom_out = QPushButton("Zoom -")
        zoom_out.clicked.connect(lambda: self.view.scale(1 / 1.2, 1 / 1.2))
        fit = QPushButton("Fit")
        fit.clicked.connect(self._fit)
        row.addWidget(QLabel("Page:"))
        row.addWidget(self.page_selector)
        row.addStretch()
        row.addWidget(zoom_in)
        row.addWidget(zoom_out)
        row.addWidget(fit)
        layout.addLayout(row)

        self.scene = QGraphicsScene(self)
        self.view = QGraphicsView(self.scene)
        self.view.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.view.setRenderHints(self.view.renderHints())
        layout.addWidget(self.view)

        self.limitation = QLabel(
            "KiCad SVG export does not include reference designators or UUIDs. "
            "Use the component list to navigate; direct SVG highlighting is not available."
        )
        self.limitation.setWordWrap(True)
        layout.addWidget(self.limitation)

        self._svg_files: list[Path] = []
        self._temp_dir: Path | None = None

    # --- loading ----------------------------------------------------------

    def export_svg(self, schematic: Path, kicad_cli: str | None = None) -> list[Path]:
        """Export the schematic to SVG with kicad-cli."""
        from ...kicad import find_kicad_cli

        exe = find_kicad_cli(kicad_cli)
        if self._temp_dir is not None:
            shutil.rmtree(self._temp_dir, ignore_errors=True)
        self._temp_dir = Path(tempfile.mkdtemp(prefix="phase1_svg_"))
        cmd = [exe, "sch", "export", "svg", "-o", str(self._temp_dir),
               str(schematic)]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
        if proc.returncode != 0:
            raise RuntimeError(
                f"SVG export failed: {proc.stderr.strip() or proc.stdout.strip()}"
            )
        self._svg_files = sorted(self._temp_dir.glob("*.svg"))
        return self._svg_files

    def load_svg_files(self, files: list[Path]) -> None:
        self._svg_files = list(files)
        self.page_selector.blockSignals(True)
        self.page_selector.clear()
        self.page_selector.addItems([f.name for f in self._svg_files])
        self.page_selector.blockSignals(False)
        if self._svg_files:
            self._show_page(0)

    def _show_page(self, index: int) -> None:
        if index < 0 or index >= len(self._svg_files):
            return
        self.scene.clear()
        item = QGraphicsSvgItem(str(self._svg_files[index]))
        if not item.renderer().isValid():
            self.limitation.setText(
                f"Cannot render {self._svg_files[index].name}."
            )
            return
        self.scene.addItem(item)
        self.scene.setSceneRect(item.boundingRect())
        self._fit()
        self.page_changed.emit(index)

    def _fit(self) -> None:
        if self.scene.items():
            self.view.fitInView(
                self.scene.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio
            )

    def cleanup(self) -> None:
        if self._temp_dir is not None:
            shutil.rmtree(self._temp_dir, ignore_errors=True)
            self._temp_dir = None
