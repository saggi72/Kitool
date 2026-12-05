"""Local AI engine package (M06)."""
from .ai_validator import (
    ACCEPTED,
    NEEDS_REVIEW,
    NOT_VERIFIED,
    REJECTED,
    AIValidationResult,
    ValidatedSuggestion,
    validate_ai_analysis,
)
from .base_provider import AIProvider, AIProviderError, AIRequest, AIResponse
from .engine import (
    AIConfig,
    AIConfigError,
    AIEngineResult,
    create_provider,
    load_ai_config,
    run_ai_analysis,
)
from .file_provider import FileProvider
from .lmstudio_provider import LMStudioProvider
from .ollama_provider import OllamaProvider
from .openai_compat import OpenAICompatProvider
from .prompt_builder import SYSTEM_PROMPT, build_payload, build_user_prompt
from .response_parser import (
    AIAnalysis,
    AIComponentSuggestion,
    AIResponseError,
    parse_analysis,
)

__all__ = [
    "ACCEPTED",
    "AIAnalysis",
    "AIComponentSuggestion",
    "AIConfig",
    "AIConfigError",
    "AIEngineResult",
    "AIProvider",
    "AIProviderError",
    "AIRequest",
    "AIResponse",
    "AIResponseError",
    "AIValidationResult",
    "FileProvider",
    "LMStudioProvider",
    "NEEDS_REVIEW",
    "NOT_VERIFIED",
    "OllamaProvider",
    "OpenAICompatProvider",
    "REJECTED",
    "SYSTEM_PROMPT",
    "ValidatedSuggestion",
    "build_payload",
    "build_user_prompt",
    "create_provider",
    "load_ai_config",
    "parse_analysis",
    "run_ai_analysis",
    "validate_ai_analysis",
]
