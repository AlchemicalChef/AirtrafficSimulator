"""
Local LLM Client for ATC phraseology generation.

Provides async interface to local LLM models via Ollama,
with caching and graceful fallback to templates.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Any, Callable, Optional

try:
    import httpx
    HTTPX_AVAILABLE = True
except ImportError:
    HTTPX_AVAILABLE = False

from atcsim.llm.cache import ResponseCache, create_cache

logger = logging.getLogger(__name__)


class LLMProvider(Enum):
    """Supported LLM providers."""

    OLLAMA = auto()  # Local via Ollama
    ANTHROPIC = auto()  # Claude API (optional)
    OPENAI = auto()  # OpenAI API (optional)
    MOCK = auto()  # For testing


@dataclass
class LLMConfig:
    """Configuration for LLM client."""

    provider: LLMProvider = LLMProvider.OLLAMA
    model: str = "llama3.2:3b"
    base_url: str = "http://localhost:11434"
    timeout: float = 5.0
    max_tokens: int = 100
    temperature: float = 0.7

    # Caching
    enable_cache: bool = True
    cache_persist_dir: Optional[str] = None

    # Fallback
    fallback_enabled: bool = True


@dataclass
class LLMResponse:
    """Response from LLM generation."""

    text: str
    from_cache: bool = False
    model: str = ""
    latency_ms: float = 0.0
    error: Optional[str] = None

    @property
    def success(self) -> bool:
        """Check if generation succeeded."""
        return self.error is None and bool(self.text)


@dataclass
class LocalLLMClient:
    """
    Async local LLM client via Ollama with caching.

    Features:
    - Async generation to avoid blocking simulation
    - Response caching for determinism and performance
    - Graceful fallback when model unavailable
    - Support for multiple Ollama models

    Usage:
        client = LocalLLMClient()
        response = await client.generate(
            "Generate pilot readback for altitude clearance",
            {"altitude": 35000, "callsign": "DAL123"}
        )
        if response.success:
            print(response.text)
    """

    config: LLMConfig = field(default_factory=LLMConfig)
    cache: Optional[ResponseCache] = None

    # Connection state
    _available: Optional[bool] = None
    _last_check: float = 0.0

    # Callbacks
    on_generate: Optional[Callable[[str, dict], None]] = None
    on_fallback: Optional[Callable[[str], None]] = None

    def __post_init__(self) -> None:
        """Initialize cache if enabled."""
        if self.config.enable_cache and self.cache is None:
            self.cache = create_cache(
                persist_dir=self.config.cache_persist_dir
            )

    async def generate(
        self,
        prompt: str,
        context: Optional[dict[str, Any]] = None,
        max_tokens: Optional[int] = None,
    ) -> LLMResponse:
        """
        Generate text using local LLM.

        Args:
            prompt: Prompt template with {placeholders}
            context: Variables to substitute into prompt
            max_tokens: Override default max tokens

        Returns:
            LLMResponse with generated text or error
        """
        context = context or {}
        max_tokens = max_tokens or self.config.max_tokens

        # Format prompt with context
        try:
            formatted_prompt = prompt.format(**context)
        except KeyError as e:
            return LLMResponse(
                text="",
                error=f"Missing context variable: {e}"
            )

        # Check cache first
        if self.cache:
            cache_key = self.cache.compute_hash(formatted_prompt, context)
            cached = self.cache.get(cache_key)
            if cached:
                return LLMResponse(
                    text=cached,
                    from_cache=True,
                    model=self.config.model,
                )

        # Check availability (with backoff)
        if not await self._check_available():
            if self.on_fallback:
                self.on_fallback(formatted_prompt)
            return LLMResponse(
                text="",
                error="LLM unavailable"
            )

        # Call Ollama
        response = await self._call_ollama(
            formatted_prompt,
            max_tokens,
        )

        # Cache successful responses
        if response.success and self.cache:
            self.cache.set(cache_key, response.text, self.config.model)

        if self.on_generate:
            self.on_generate(formatted_prompt, context)

        return response

    async def _call_ollama(
        self,
        prompt: str,
        max_tokens: int,
    ) -> LLMResponse:
        """Make async call to Ollama API."""
        if not HTTPX_AVAILABLE:
            return LLMResponse(
                text="",
                error="httpx not installed"
            )

        import time
        start = time.perf_counter()

        try:
            async with httpx.AsyncClient(timeout=self.config.timeout) as client:
                response = await client.post(
                    f"{self.config.base_url}/api/generate",
                    json={
                        "model": self.config.model,
                        "prompt": prompt,
                        "stream": False,
                        "options": {
                            "num_predict": max_tokens,
                            "temperature": self.config.temperature,
                        }
                    }
                )
                response.raise_for_status()

                data = response.json()
                text = data.get("response", "").strip()

                latency = (time.perf_counter() - start) * 1000

                return LLMResponse(
                    text=text,
                    model=self.config.model,
                    latency_ms=latency,
                )

        except httpx.ConnectError:
            self._available = False
            return LLMResponse(
                text="",
                error="Cannot connect to Ollama"
            )
        except httpx.TimeoutException:
            return LLMResponse(
                text="",
                error="Ollama request timed out"
            )
        except httpx.HTTPStatusError as e:
            return LLMResponse(
                text="",
                error=f"Ollama error: {e.response.status_code}"
            )
        except Exception as e:
            logger.error(f"LLM generation error: {e}")
            return LLMResponse(
                text="",
                error=str(e)
            )

    async def _check_available(self) -> bool:
        """Check if Ollama is available (with caching)."""
        import time

        # Cache availability for 30 seconds
        if self._available is not None:
            if time.time() - self._last_check < 30:
                return self._available

        if not HTTPX_AVAILABLE:
            self._available = False
            return False

        try:
            async with httpx.AsyncClient(timeout=2.0) as client:
                response = await client.get(f"{self.config.base_url}/api/tags")
                self._available = response.status_code == 200
        except Exception:
            self._available = False

        self._last_check = time.time()
        return self._available

    async def list_models(self) -> list[str]:
        """List available Ollama models."""
        if not HTTPX_AVAILABLE:
            return []

        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                response = await client.get(f"{self.config.base_url}/api/tags")
                response.raise_for_status()
                data = response.json()
                return [m["name"] for m in data.get("models", [])]
        except Exception:
            return []

    def set_model(self, model: str) -> None:
        """Change the active model."""
        self.config.model = model
        logger.info(f"LLM model changed to: {model}")


# Singleton client instance
_default_client: Optional[LocalLLMClient] = None


def get_llm_client() -> LocalLLMClient:
    """Get or create the default LLM client."""
    global _default_client
    if _default_client is None:
        _default_client = LocalLLMClient()
    return _default_client


def configure_llm(config: LLMConfig) -> LocalLLMClient:
    """Configure the default LLM client."""
    global _default_client
    _default_client = LocalLLMClient(config=config)
    return _default_client


async def generate_text(
    prompt: str,
    context: Optional[dict[str, Any]] = None,
) -> Optional[str]:
    """
    Convenience function for text generation.

    Args:
        prompt: Prompt template
        context: Context variables

    Returns:
        Generated text or None if failed
    """
    client = get_llm_client()
    response = await client.generate(prompt, context)
    return response.text if response.success else None
