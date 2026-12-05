"""AI assistant panel (M11.8).

Chat panel that sends a selected context to the local AI and shows the answer.
The AI is optional: when disabled the panel explains that rule-based results
are still available.
"""
from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)


class AIAssistant(QWidget):
    """AI chat panel with a context selector."""

    request_submitted = pyqtSignal(str, str)  # context_kind, question

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        status_row = QHBoxLayout()
        self.status_label = QLabel("AI: disabled")
        self.context_selector = QComboBox()
        self.context_selector.addItems([
            "Whole circuit", "Selected component", "Selected block",
            "Selected net", "Selected finding",
        ])
        status_row.addWidget(self.status_label)
        status_row.addStretch()
        status_row.addWidget(QLabel("Context:"))
        status_row.addWidget(self.context_selector)
        layout.addLayout(status_row)

        self.conversation = QTextEdit()
        self.conversation.setReadOnly(True)
        layout.addWidget(self.conversation)

        input_row = QHBoxLayout()
        self.question = QLineEdit()
        self.question.setPlaceholderText("Ask about the circuit...")
        self.question.returnPressed.connect(self._submit)
        self.send_button = QPushButton("Send")
        self.send_button.clicked.connect(self._submit)
        input_row.addWidget(self.question)
        input_row.addWidget(self.send_button)
        layout.addLayout(input_row)

    def set_status(self, enabled: bool, provider: str = "", model: str = "") -> None:
        if enabled:
            self.status_label.setText(f"AI: {provider} / {model}")
        else:
            self.status_label.setText("AI: disabled (rule-based results available)")

    def append_message(self, role: str, text: str) -> None:
        self.conversation.append(f"<b>{role}:</b> {text}")

    def _submit(self) -> None:
        text = self.question.text().strip()
        if not text:
            return
        context_kind = self.context_selector.currentText()
        self.append_message("You", text)
        self.question.clear()
        self.request_submitted.emit(context_kind, text)
