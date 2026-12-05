"""Settings dialog (M11.11).

Edits general, KiCad, Local AI and analysis settings. Settings are validated
before saving; the AI API key is kept in memory only.
"""
from __future__ import annotations

from pathlib import Path

from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ..services.settings import AppSettings, validate_settings


class SettingsDialog(QDialog):
    """Application settings editor."""

    def __init__(self, settings: AppSettings, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self.resize(640, 480)
        self._settings = settings

        layout = QVBoxLayout(self)
        tabs = QTabWidget()
        tabs.addTab(self._general_tab(), "General")
        tabs.addTab(self._kicad_tab(), "KiCad")
        tabs.addTab(self._ai_tab(), "Local AI")
        tabs.addTab(self._analysis_tab(), "Analysis")
        layout.addWidget(tabs)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel
            | QDialogButtonBox.StandardButton.RestoreDefaults
        )
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        buttons.button(
            QDialogButtonBox.StandardButton.RestoreDefaults
        ).clicked.connect(self._reset)
        layout.addWidget(buttons)

    # --- tabs -------------------------------------------------------------

    def _general_tab(self) -> QWidget:
        widget = QWidget()
        form = QFormLayout(widget)

        self.theme = QComboBox()
        self.theme.addItems(["dark", "light"])
        self.theme.setCurrentText(self._settings.theme)
        form.addRow("Theme:", self.theme)

        self.language = QComboBox()
        self.language.addItems(["en", "vi"])
        self.language.setCurrentText(self._settings.language)
        form.addRow("Language:", self.language)

        self.output_dir = QLineEdit(self._settings.default_output_dir)
        form.addRow("Default output directory:", self._with_browse(self.output_dir))

        self.autosave = QCheckBox("Autosave preferences")
        self.autosave.setChecked(self._settings.autosave)
        form.addRow("", self.autosave)
        return widget

    def _kicad_tab(self) -> QWidget:
        widget = QWidget()
        form = QFormLayout(widget)

        self.kicad_cli = QLineEdit(self._settings.kicad_cli_path)
        self.kicad_cli.setPlaceholderText(
            r"C:\Program Files\KiCad\10.0\bin\kicad-cli.exe"
        )
        form.addRow("kicad-cli path:", self._with_browse(self.kicad_cli, file=True))

        detect = QPushButton("Auto-detect")
        detect.clicked.connect(self._detect_kicad)
        form.addRow("", detect)

        self.kicad_version = QLabel(self._settings.kicad_version or "not detected")
        form.addRow("Detected version:", self.kicad_version)
        return widget

    def _ai_tab(self) -> QWidget:
        widget = QWidget()
        form = QFormLayout(widget)

        self.ai_enabled = QCheckBox("Enable local AI")
        self.ai_enabled.setChecked(self._settings.ai_enabled)
        form.addRow("", self.ai_enabled)

        self.ai_provider = QComboBox()
        self.ai_provider.addItems(["ollama", "lmstudio", "openai_compat", "file"])
        self.ai_provider.setCurrentText(self._settings.ai_provider)
        form.addRow("Provider:", self.ai_provider)

        self.ai_endpoint = QLineEdit(self._settings.ai_endpoint)
        form.addRow("Endpoint:", self.ai_endpoint)

        self.ai_model = QLineEdit(self._settings.ai_model)
        form.addRow("Model:", self.ai_model)

        self.ai_timeout = QSpinBox()
        self.ai_timeout.setRange(1, 3600)
        self.ai_timeout.setValue(self._settings.ai_timeout)
        form.addRow("Timeout (s):", self.ai_timeout)

        self.ai_api_key = QLineEdit(self._settings.ai_api_key)
        self.ai_api_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.ai_api_key.setPlaceholderText("kept in memory only")
        form.addRow("API key:", self.ai_api_key)
        return widget

    def _analysis_tab(self) -> QWidget:
        widget = QWidget()
        form = QFormLayout(widget)

        self.enable_understanding = QCheckBox("Run circuit understanding (M09)")
        self.enable_understanding.setChecked(self._settings.enable_understanding)
        form.addRow("", self.enable_understanding)

        self.enable_review = QCheckBox("Run design review (M10)")
        self.enable_review.setChecked(self._settings.enable_review)
        form.addRow("", self.enable_review)

        self.log_level = QComboBox()
        self.log_level.addItems(["DEBUG", "INFO", "WARNING", "ERROR"])
        self.log_level.setCurrentText(self._settings.log_level)
        form.addRow("Log level:", self.log_level)
        return widget

    # --- helpers ----------------------------------------------------------

    def _with_browse(self, line_edit: QLineEdit, file: bool = False) -> QWidget:
        widget = QWidget()
        row = QHBoxLayout(widget)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(line_edit)
        button = QPushButton("Browse...")

        def browse() -> None:
            if file:
                path, _ = QFileDialog.getOpenFileName(self, "Select file")
            else:
                path = QFileDialog.getExistingDirectory(self, "Select directory")
            if path:
                line_edit.setText(path)

        button.clicked.connect(browse)
        row.addWidget(button)
        return widget

    def _detect_kicad(self) -> None:
        from ...kicad import KiCadError, find_kicad_cli

        try:
            cli = find_kicad_cli(None)
        except KiCadError:
            # Search common install locations.
            cli = ""
            for base in (
                Path(r"C:\Program Files\KiCad"),
                Path(r"C:\Program Files (x86)\KiCad"),
            ):
                if not base.is_dir():
                    continue
                for version_dir in sorted(base.iterdir(), reverse=True):
                    candidate = version_dir / "bin" / "kicad-cli.exe"
                    if candidate.is_file():
                        cli = str(candidate)
                        break
                if cli:
                    break
        if cli:
            self.kicad_cli.setText(cli)
            self.kicad_version.setText("detected")
        else:
            QMessageBox.information(
                self, "KiCad", "kicad-cli was not found. Set the path manually."
            )

    def _reset(self) -> None:
        self._settings = AppSettings()
        self.theme.setCurrentText(self._settings.theme)
        self.language.setCurrentText(self._settings.language)
        self.output_dir.setText(self._settings.default_output_dir)
        self.autosave.setChecked(self._settings.autosave)
        self.kicad_cli.setText(self._settings.kicad_cli_path)
        self.ai_enabled.setChecked(self._settings.ai_enabled)
        self.ai_provider.setCurrentText(self._settings.ai_provider)
        self.ai_endpoint.setText(self._settings.ai_endpoint)
        self.ai_model.setText(self._settings.ai_model)
        self.ai_timeout.setValue(self._settings.ai_timeout)
        self.enable_understanding.setChecked(self._settings.enable_understanding)
        self.enable_review.setChecked(self._settings.enable_review)
        self.log_level.setCurrentText(self._settings.log_level)

    def _collect(self) -> AppSettings:
        return AppSettings(
            language=self.language.currentText(),
            theme=self.theme.currentText(),
            default_output_dir=self.output_dir.text().strip(),
            autosave=self.autosave.isChecked(),
            kicad_cli_path=self.kicad_cli.text().strip(),
            kicad_version=self._settings.kicad_version,
            ai_enabled=self.ai_enabled.isChecked(),
            ai_provider=self.ai_provider.currentText(),
            ai_endpoint=self.ai_endpoint.text().strip(),
            ai_model=self.ai_model.text().strip(),
            ai_timeout=self.ai_timeout.value(),
            ai_api_key=self.ai_api_key.text(),
            enable_understanding=self.enable_understanding.isChecked(),
            enable_review=self.enable_review.isChecked(),
            log_level=self.log_level.currentText(),
        )

    def _accept(self) -> None:
        settings = self._collect()
        problems = validate_settings(settings)
        if problems:
            QMessageBox.warning(self, "Invalid settings", "\n".join(problems))
            return
        self._settings = settings
        self.accept()

    def result_settings(self) -> AppSettings:
        return self._settings
