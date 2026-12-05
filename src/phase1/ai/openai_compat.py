"""OpenAI-compatible chat completion client (M06).

Used by LM Studio and any local OpenAI-compatible endpoint. Uses urllib so the
engine keeps its single PyYAML dependency.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request

from .base_provider import AIProvider, AIProviderError, AIRequest, AIResponse


class OpenAICompatProvider(AIProvider):
    name = "openai_compat"

    def __init__(
        self,
        endpoint: str,
        model: str,
        api_key: str = "",
        timeout: float = 120.0,
    ) -> None:
        self.endpoint = endpoint.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.timeout = timeout

    def _url(self) -> str:
        if self.endpoint.endswith("/chat/completions"):
            return self.endpoint
        return f"{self.endpoint}/chat/completions"

    def analyze(self, request: AIRequest) -> AIResponse:
        body = json.dumps({
            "model": self.model,
            "temperature": request.temperature,
            "messages": [
                {"role": "system", "content": request.system_prompt},
                {"role": "user", "content": request.user_prompt},
            ],
            "response_format": {"type": "json_object"},
        }).encode("utf-8")

        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        http_request = urllib.request.Request(
            self._url(), data=body, headers=headers, method="POST"
        )
        try:
            with urllib.request.urlopen(
                http_request, timeout=request.timeout or self.timeout
            ) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except urllib.error.URLError as exc:
            raise AIProviderError(
                f"{self.name} endpoint unreachable at {self.endpoint}: {exc}"
            ) from exc
        except TimeoutError as exc:
            raise AIProviderError(f"{self.name} request timed out.") from exc
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise AIProviderError(
                f"{self.name} returned a non-JSON HTTP response."
            ) from exc

        try:
            text = payload["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise AIProviderError(
                f"{self.name} response does not contain choices[0].message.content."
            ) from exc

        return AIResponse(
            text=text,
            provider=self.name,
            model=self.model,
            raw={"endpoint": self.endpoint},
        )

    def describe(self) -> dict:
        return {"provider": self.name, "endpoint": self.endpoint, "model": self.model}
