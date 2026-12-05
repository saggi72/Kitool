"""AI provider interface and shared types (M06).

A provider turns a structured analysis payload into raw text. Parsing,
schema validation and netlist validation happen outside the provider so that
every provider is treated with the same distrust.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


class AIProviderError(RuntimeError):
    """Raised when a provider cannot produce a response."""


@dataclass
class AIRequest:
    system_prompt: str
    user_prompt: str
    temperature: float = 0.1
    timeout: float = 120.0


@dataclass
class AIResponse:
    text: str
    provider: str = ""
    model: str = ""
    raw: dict[str, Any] = field(default_factory=dict)


class AIProvider(ABC):
    """Base class for local AI runtimes."""

    name: str = "base"

    @abstractmethod
    def analyze(self, request: AIRequest) -> AIResponse:
        """Send the request and return the raw response text."""

    def describe(self) -> dict[str, Any]:
        return {"provider": self.name}
