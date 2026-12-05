"""Local AI engine orchestration (M06).

Loads config/ai.yaml, builds a provider, sends the normalized payload, parses
and validates the response. Any failure is contained: the rule engine result
is always available and AI failures never abort the analysis.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from ..models import Component, Net
from .ai_validator import AIValidationResult, validate_ai_analysis
from .base_provider import AIProvider, AIProviderError, AIRequest
from .file_provider import FileProvider
from .lmstudio_provider import LMStudioProvider
from .ollama_provider import OllamaProvider
from .openai_compat import OpenAICompatProvider
from .prompt_builder import SYSTEM_PROMPT, build_payload, build_user_prompt
from .response_parser import AIResponseError, parse_analysis

SUPPORTED_PROVIDERS = {"ollama", "lmstudio", "openai_compat", "file"}


class AIConfigError(ValueError):
    pass


@dataclass
class AIConfig:
    enabled: bool = False
    provider: str = "ollama"
    endpoint: str = "http://localhost:11434"
    model: str = ""
    temperature: float = 0.1
    timeout: float = 120.0
    max_retries: int = 2
    analysis_mode: str = "hybrid"
    api_key: str = ""
    file_path: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "AIConfig":
        section = data.get("local_ai", data) or {}
        config = cls(
            enabled=bool(section.get("enabled", False)),
            provider=str(section.get("provider", "ollama")).strip().lower(),
            endpoint=str(section.get("endpoint", "http://localhost:11434")),
            model=str(section.get("model", "")),
            temperature=float(section.get("temperature", 0.1)),
            timeout=float(section.get("timeout", 120)),
            max_retries=int(section.get("max_retries", 2)),
            analysis_mode=str(section.get("analysis_mode", "hybrid")),
            api_key=str(section.get("api_key", "")),
            file_path=str(section.get("file_path", "")),
        )
        if config.provider not in SUPPORTED_PROVIDERS:
            raise AIConfigError(
                f"Unsupported AI provider '{config.provider}'. "
                f"Supported: {', '.join(sorted(SUPPORTED_PROVIDERS))}."
            )
        if config.provider == "file" and not config.file_path:
            raise AIConfigError("Provider 'file' requires 'file_path'.")
        if config.provider != "file" and not config.model:
            raise AIConfigError(f"Provider '{config.provider}' requires 'model'.")
        return config


def load_ai_config(path: Path | None) -> AIConfig:
    if path is None or not Path(path).is_file():
        return AIConfig(enabled=False)
    try:
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError) as exc:
        raise AIConfigError(f"Cannot read AI config: {exc}") from exc
    return AIConfig.from_dict(data)


def create_provider(config: AIConfig) -> AIProvider:
    if config.provider == "ollama":
        return OllamaProvider(config.endpoint, config.model, config.timeout)
    if config.provider == "lmstudio":
        return LMStudioProvider(config.endpoint, config.model, config.api_key, config.timeout)
    if config.provider == "openai_compat":
        return OpenAICompatProvider(config.endpoint, config.model, config.api_key, config.timeout)
    if config.provider == "file":
        return FileProvider(config.file_path)
    raise AIConfigError(f"Unsupported AI provider '{config.provider}'.")


@dataclass
class AIEngineResult:
    enabled: bool = False
    provider: str = ""
    model: str = ""
    status: str = "DISABLED"
    error: str = ""
    attempts: int = 0
    validation: AIValidationResult | None = None
    raw_text: str = ""
    elapsed_seconds: float = 0.0
    notes: list[str] = field(default_factory=list)


def run_ai_analysis(
    config: AIConfig,
    components: list[Component],
    nets: list[Net],
    topology=None,
    functional_blocks: dict | None = None,
    provider: AIProvider | None = None,
) -> AIEngineResult:
    """Run the local AI analysis. Never raises for runtime failures."""
    result = AIEngineResult(
        enabled=config.enabled,
        provider=config.provider,
        model=config.model,
    )
    if not config.enabled:
        result.status = "DISABLED"
        result.notes.append("Local AI disabled; rule engine results only.")
        return result

    active_provider = provider or create_provider(config)
    payload = build_payload(components, nets, topology, functional_blocks)
    request = AIRequest(
        system_prompt=SYSTEM_PROMPT,
        user_prompt=build_user_prompt(payload),
        temperature=config.temperature,
        timeout=config.timeout,
    )

    started = time.monotonic()
    last_error = ""
    for attempt in range(1, config.max_retries + 2):
        result.attempts = attempt
        try:
            response = active_provider.analyze(request)
        except AIProviderError as exc:
            last_error = str(exc)
            if attempt <= config.max_retries:
                time.sleep(min(0.5 * attempt, 2.0))
                continue
            break
        except Exception as exc:  # defensive: provider bugs must not abort analysis
            last_error = f"Unexpected provider error: {exc}"
            break

        result.raw_text = response.text
        result.provider = response.provider or result.provider
        result.model = response.model or result.model
        try:
            analysis = parse_analysis(response.text)
        except AIResponseError as exc:
            last_error = str(exc)
            if attempt <= config.max_retries:
                continue
            break

        rule_blocks = {c.reference: c.fields.get("rule_block", "") for c in components}
        result.validation = validate_ai_analysis(analysis, components, rule_blocks)
        result.status = "COMPLETED"
        result.elapsed_seconds = round(time.monotonic() - started, 3)
        return result

    result.status = "FAILED"
    result.error = last_error or "AI analysis failed."
    result.elapsed_seconds = round(time.monotonic() - started, 3)
    result.notes.append("AI failure contained; rule engine results remain valid.")
    return result
