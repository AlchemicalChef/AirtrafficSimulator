"""
LLM integration for natural ATC phraseology generation.

Provides local LLM support via Ollama for generating realistic
pilot and controller communications.
"""

from atcsim.llm.cache import (
    CacheEntry,
    ResponseCache,
    create_cache,
)
from atcsim.llm.client import (
    LLMProvider,
    LLMConfig,
    LLMResponse,
    LocalLLMClient,
    get_llm_client,
    configure_llm,
    generate_text,
)
from atcsim.llm.prompts import (
    PromptCategory,
    PromptTemplate,
    PROMPTS,
    get_prompt,
    list_prompts,
    # Individual prompts
    PILOT_READBACK,
    PILOT_UNABLE,
    PILOT_REQUEST,
    PILOT_WEATHER_DEVIATION,
    PILOT_TCAS_CALLOUT,
    CONTROLLER_CLEARANCE,
    CONTROLLER_DENIAL,
    CONTROLLER_TRAFFIC_ADVISORY,
    CONTROLLER_CONFLICT_RESOLUTION,
    ATIS_NARRATIVE,
    EMERGENCY_PILOT_DECLARATION,
    EMERGENCY_CONTROLLER_RESPONSE,
)
from atcsim.llm.safety import (
    ValidationResult,
    SafetyCheckResult,
    ATCSafetyValidator,
    get_validator,
    validate_atc_text,
    is_safe,
)

__all__ = [
    # Cache
    "CacheEntry",
    "ResponseCache",
    "create_cache",
    # Client
    "LLMProvider",
    "LLMConfig",
    "LLMResponse",
    "LocalLLMClient",
    "get_llm_client",
    "configure_llm",
    "generate_text",
    # Prompts
    "PromptCategory",
    "PromptTemplate",
    "PROMPTS",
    "get_prompt",
    "list_prompts",
    "PILOT_READBACK",
    "PILOT_UNABLE",
    "PILOT_REQUEST",
    "PILOT_WEATHER_DEVIATION",
    "PILOT_TCAS_CALLOUT",
    "CONTROLLER_CLEARANCE",
    "CONTROLLER_DENIAL",
    "CONTROLLER_TRAFFIC_ADVISORY",
    "CONTROLLER_CONFLICT_RESOLUTION",
    "ATIS_NARRATIVE",
    "EMERGENCY_PILOT_DECLARATION",
    "EMERGENCY_CONTROLLER_RESPONSE",
    # Safety
    "ValidationResult",
    "SafetyCheckResult",
    "ATCSafetyValidator",
    "get_validator",
    "validate_atc_text",
    "is_safe",
]
