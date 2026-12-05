"""Ollama provider (M06).

Talks to the native Ollama API (/api/chat) with JSON output enforced.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request

from .base_provider import AIProvider, AIProviderError, AIRequest, AIResponse


class OllamaProvider(AIProvider):
    name = "ollama"

    def __init__(self, endpoint: str, model: str, timeout: float = 120.0) -> None:
        self.endpoint = endpoint.rstrip("/")
        self.model = model
        self.timeout = timeout

    def analyze(self, request: AIRequest) -> AIResponse:
        body = json.dumps({
            "model": self.model,
            "stream": False,
            "format": "json",
            "options": {"temperature": request.temperature},
            "messages": [
                {"role": "system", "content": request.system_prompt},
                {"role": "user", "content": request.user_prompt},
            ],
        }).encode("utf-8")

        http_request = urllib.request.Request(
            f"{self.endpoint}/api/chat",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(
                http_request, timeout=request.timeout or self.timeout
            ) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except urllib.error.URLError as exc:
            raise AIProviderError(
                f"ollama endpoint unreachable at {self.endpoint}: {exc}"
            ) from exc
        except TimeoutError as exc:
            raise AIProviderError("ollama request timed out.") from exc
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise AIProviderError("ollama returned a non-JSON HTTP response.") from exc

        text = payload.get("message", {}).get("content")
        if not isinstance(text, str):
            raise AIProviderError("ollama response does not contain message.content.")

        return AIResponse(
            text=text,
            provider=self.name,
            model=self.model,
            raw={"endpoint": self.endpoint},
        )

    def describe(self) -> dict:
        return {"provider": self.name, "endpoint": self.endpoint, "model": self.model}
