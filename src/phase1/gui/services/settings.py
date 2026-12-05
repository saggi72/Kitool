"""Settings service (M11.11).

Application settings with validation. Settings are stored as JSON; secrets are
never written in plaintext (the AI api_key field is kept in memory only).
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path


class SettingsError(ValueError):
    pass


@dataclass
class AppSettings:
    # General
    language: str = "en"
    theme: str = "dark"
    default_project_dir: str = ""
    default_output_dir: str = "analysis_output"
    autosave: bool = True

    # KiCad
    kicad_cli_path: str = ""
    kicad_version: str = ""

    # Local AI
    ai_enabled: bool = False
    ai_provider: str = "ollama"
    ai_endpoint: str = "http://localhost:11434"
    ai_model: str = ""
    ai_timeout: int = 120
    ai_api_key: str = ""  # memory only, never persisted

    # Analysis
    enable_understanding: bool = True
    enable_review: bool = True
    log_level: str = "INFO"

    def to_dict(self, include_secrets: bool = False) -> dict:
        data = asdict(self)
        if not include_secrets:
            data.pop("ai_api_key", None)
        return data

    @classmethod
    def from_dict(cls, data: dict) -> "AppSettings":
        known = {f for f in cls.__dataclass_fields__}
        return cls(**{k: v for k, v in data.items() if k in known})


_VALID_THEMES = {"dark", "light"}
_VALID_PROVIDERS = {"ollama", "lmstudio", "openai_compat", "file"}
_VALID_LOG_LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR"}


def validate_settings(settings: AppSettings) -> list[str]:
    """Return a list of validation problems (empty when valid)."""
    problems: list[str] = []
    if settings.theme not in _VALID_THEMES:
        problems.append(f"Unknown theme: {settings.theme}")
    if settings.ai_provider not in _VALID_PROVIDERS:
        problems.append(f"Unknown AI provider: {settings.ai_provider}")
    if settings.log_level.upper() not in _VALID_LOG_LEVELS:
        problems.append(f"Unknown log level: {settings.log_level}")
    if settings.ai_timeout <= 0:
        problems.append("AI timeout must be positive.")
    if settings.ai_enabled and settings.ai_provider != "file" and not settings.ai_model:
        problems.append("AI model is required when AI is enabled.")
    if settings.kicad_cli_path and not Path(settings.kicad_cli_path).exists():
        problems.append(f"KiCad CLI path does not exist: {settings.kicad_cli_path}")
    return problems


class SettingsService:
    """Loads and saves application settings."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = Path(path) if path else None
        self.settings = AppSettings()

    def load(self) -> AppSettings:
        if self.path is None or not self.path.is_file():
            return self.settings
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise SettingsError(f"Cannot read settings: {exc}") from exc
        self.settings = AppSettings.from_dict(data)
        return self.settings

    def save(self, settings: AppSettings | None = None) -> None:
        if settings is not None:
            self.settings = settings
        problems = validate_settings(self.settings)
        if problems:
            raise SettingsError("; ".join(problems))
        if self.path is None:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps(self.settings.to_dict(), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    def reset(self) -> AppSettings:
        self.settings = AppSettings()
        return self.settings
