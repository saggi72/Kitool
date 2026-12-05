"""GUI application entry point (M11.1)."""
from __future__ import annotations

import sys

from PyQt6.QtWidgets import QApplication

from .main_window import MainWindow
from .services import SettingsService


def run(argv: list[str] | None = None) -> int:
    """Start the desktop application."""
    app = QApplication(argv if argv is not None else sys.argv)
    app.setApplicationName("Phase 1 Circuit Intelligence")

    settings_service = SettingsService()
    try:
        settings = settings_service.load()
    except Exception:
        settings = settings_service.settings

    window = MainWindow(settings)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(run())
