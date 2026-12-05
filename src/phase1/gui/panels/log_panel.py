"""Log panel (M11.13).

Shows log entries with a severity filter.
"""
from __future__ import annotations

from PyQt6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class LogPanel(QWidget):
    """Log viewer with severity filter."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        row = QHBoxLayout()
        self.filter = QComboBox()
        self.filter.addItems(["All", "DEBUG", "INFO", "WARNING", "ERROR"])
        self.filter.currentTextChanged.connect(self._refresh)
        clear_button = QPushButton("Clear")
        clear_button.clicked.connect(self._clear)
        row.addWidget(self.filter)
        row.addStretch()
        row.addWidget(clear_button)
        layout.addLayout(row)

        self.view = QPlainTextEdit()
        self.view.setReadOnly(True)
        layout.addWidget(self.view)

        self._entries: list = []

    def attach(self, log_service) -> None:
        """Subscribe to a LogService."""
        self._log_service = log_service
        log_service.subscribe(self._on_entry)
        self._entries = list(log_service.entries())
        self._refresh()

    def _on_entry(self, entry) -> None:
        self._entries.append(entry)
        self._refresh()

    def _refresh(self) -> None:
        severity = self.filter.currentText()
        lines = []
        for entry in self._entries:
            if severity != "All" and entry.severity != severity:
                continue
            lines.append(entry.format())
        self.view.setPlainText("\n".join(lines))
        self.view.verticalScrollBar().setValue(
            self.view.verticalScrollBar().maximum()
        )

    def _clear(self) -> None:
        self._entries = []
        if getattr(self, "_log_service", None) is not None:
            self._log_service.clear()
        self.view.clear()
