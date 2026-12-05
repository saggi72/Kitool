"""LM Studio provider (M06).

LM Studio exposes an OpenAI-compatible API, so this is a thin subclass with
LM Studio defaults.
"""
from __future__ import annotations

from .openai_compat import OpenAICompatProvider


class LMStudioProvider(OpenAICompatProvider):
    name = "lmstudio"

    def __init__(
        self,
        endpoint: str = "http://localhost:1234/v1",
        model: str = "",
        api_key: str = "",
        timeout: float = 120.0,
    ) -> None:
        super().__init__(endpoint=endpoint, model=model, api_key=api_key, timeout=timeout)
