"""Application theme (M11.11).

Dark and light stylesheets for the main window.
"""
from __future__ import annotations

DARK = """
QMainWindow, QWidget { background: #1e1f22; color: #d7d9dd; }
QMenuBar, QMenu { background: #2b2d31; color: #d7d9dd; }
QMenuBar::item:selected, QMenu::item:selected { background: #3a3d43; }
QToolBar { background: #2b2d31; border: none; spacing: 4px; }
QToolButton { padding: 6px 10px; border-radius: 4px; }
QToolButton:hover { background: #3a3d43; }
QTabWidget::pane { border: 1px solid #3a3d43; }
QTabBar::tab { background: #2b2d31; padding: 8px 16px; }
QTabBar::tab:selected { background: #3a3d43; }
QTreeView, QTableView, QListView, QPlainTextEdit, QTextEdit {
    background: #26282c; alternate-background-color: #2b2d31;
    border: 1px solid #3a3d43; gridline-color: #3a3d43;
}
QHeaderView::section { background: #2b2d31; padding: 6px; border: none; }
QLineEdit, QComboBox, QSpinBox { background: #26282c; border: 1px solid #3a3d43;
    padding: 4px; border-radius: 3px; }
QPushButton { background: #3a3d43; border: 1px solid #4a4d53; padding: 6px 12px;
    border-radius: 4px; }
QPushButton:hover { background: #4a4d53; }
QStatusBar { background: #2b2d31; }
QSplitter::handle { background: #3a3d43; }
"""

LIGHT = """
QMainWindow, QWidget { background: #f5f6f8; color: #20242a; }
QMenuBar, QMenu { background: #ffffff; color: #20242a; }
QMenuBar::item:selected, QMenu::item:selected { background: #e6e8eb; }
QToolBar { background: #ffffff; border: none; spacing: 4px; }
QToolButton { padding: 6px 10px; border-radius: 4px; }
QToolButton:hover { background: #e6e8eb; }
QTabWidget::pane { border: 1px solid #d0d3d8; }
QTabBar::tab { background: #ffffff; padding: 8px 16px; }
QTabBar::tab:selected { background: #e6e8eb; }
QTreeView, QTableView, QListView, QPlainTextEdit, QTextEdit {
    background: #ffffff; alternate-background-color: #f5f6f8;
    border: 1px solid #d0d3d8; gridline-color: #e6e8eb;
}
QHeaderView::section { background: #f0f2f5; padding: 6px; border: none; }
QLineEdit, QComboBox, QSpinBox { background: #ffffff; border: 1px solid #d0d3d8;
    padding: 4px; border-radius: 3px; }
QPushButton { background: #e6e8eb; border: 1px solid #c4c8ce; padding: 6px 12px;
    border-radius: 4px; }
QPushButton:hover { background: #d8dbe0; }
QStatusBar { background: #ffffff; }
QSplitter::handle { background: #d0d3d8; }
"""

SEVERITY_COLORS = {
    "CRITICAL": "#cf222e",
    "HIGH": "#bc4c00",
    "MEDIUM": "#9a6700",
    "LOW": "#57606a",
    "INFO": "#1a7f37",
}


def stylesheet(theme: str) -> str:
    return LIGHT if theme == "light" else DARK
