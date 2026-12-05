"""File provider (M06).

Loads a pre-computed AI analysis JSON from disk instead of calling a runtime.
This is the integration channel for analyses produced by an external local AI
assistant: the file content goes through exactly the same parsing, schema
validation and netlist validation as a live model response.
"""
from __future__ import annotations

from pathlib import Path

from .base_provider import AIProvider, AIProviderError, AIRequest, AIResponse


class FileProvider(AIProvider):
    name = "file"

    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)

    def analyze(self, request: AIRequest) -> AIResponse:
        try:
            text = self.path.read_text(encoding="utf-8")
        except OSError as exc:
            raise AIProviderError(f"Cannot read AI analysis file {self.path}: {exc}") from exc
        return AIResponse(
            text=text,
            provider=self.name,
            model="external",
            raw={"path": str(self.path.resolve())},
        )

    def describe(self) -> dict:
        return {"provider": self.name, "path": str(self.path.resolve())}
