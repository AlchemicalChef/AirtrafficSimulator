"""
Unit tests for LLM integration module.

Tests cache, client, prompts, and safety validation with mocked responses.
"""

import asyncio
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from atcsim.llm import (
    # Cache
    ResponseCache,
    CacheEntry,
    create_cache,
    # Client
    LLMConfig,
    LLMResponse,
    LocalLLMClient,
    LLMProvider,
    get_llm_client,
    configure_llm,
    # Prompts
    PromptCategory,
    PromptTemplate,
    get_prompt,
    list_prompts,
    PILOT_READBACK,
    PILOT_UNABLE,
    PILOT_TCAS_CALLOUT,
    CONTROLLER_CLEARANCE,
    CONTROLLER_DENIAL,
    # Safety
    ValidationResult,
    SafetyCheckResult,
    ATCSafetyValidator,
    validate_atc_text,
    is_safe,
)


# =============================================================================
# CACHE TESTS
# =============================================================================

class TestResponseCache:
    """Tests for ResponseCache."""

    def test_cache_set_get(self):
        """Test basic set and get operations."""
        cache = ResponseCache()
        cache.set("key1", "response1")

        assert cache.get("key1") == "response1"
        assert cache.hits == 1

    def test_cache_miss(self):
        """Test cache miss."""
        cache = ResponseCache()

        assert cache.get("nonexistent") is None
        assert cache.misses == 1

    def test_cache_hash_computation(self):
        """Test deterministic hash computation."""
        hash1 = ResponseCache.compute_hash("prompt", {"a": 1, "b": 2})
        hash2 = ResponseCache.compute_hash("prompt", {"b": 2, "a": 1})  # Different order
        hash3 = ResponseCache.compute_hash("different", {"a": 1, "b": 2})

        assert hash1 == hash2  # Same content, same hash
        assert hash1 != hash3  # Different prompt, different hash

    def test_cache_eviction(self):
        """Test cache eviction when full."""
        cache = ResponseCache(max_entries=2)

        cache.set("key1", "value1")
        cache.set("key2", "value2")
        cache.set("key3", "value3")  # Should evict oldest

        assert cache.get("key1") is None  # Evicted
        assert cache.get("key2") == "value2"
        assert cache.get("key3") == "value3"

    def test_cache_hit_rate(self):
        """Test hit rate calculation."""
        cache = ResponseCache()

        cache.set("key1", "value1")
        cache.get("key1")  # Hit
        cache.get("key1")  # Hit
        cache.get("miss")  # Miss

        assert cache.hits == 2
        assert cache.misses == 1
        assert cache.hit_rate == pytest.approx(2/3)

    def test_create_cache(self):
        """Test cache factory function."""
        cache = create_cache(max_entries=100, max_age_hours=12.0)

        assert cache.max_entries == 100
        assert cache.max_age_hours == 12.0


# =============================================================================
# CLIENT TESTS
# =============================================================================

class TestLocalLLMClient:
    """Tests for LocalLLMClient."""

    def test_client_initialization(self):
        """Test client initializes with default config."""
        client = LocalLLMClient()

        assert client.config.provider == LLMProvider.OLLAMA
        assert client.config.model == "llama3.2:3b"
        assert client.cache is not None

    def test_client_custom_config(self):
        """Test client with custom configuration."""
        config = LLMConfig(
            model="mistral:7b",
            timeout=10.0,
            enable_cache=False,
        )
        client = LocalLLMClient(config=config)

        assert client.config.model == "mistral:7b"
        assert client.config.timeout == 10.0
        assert client.cache is None

    @pytest.mark.asyncio
    async def test_generate_from_cache(self):
        """Test generation returns cached response."""
        client = LocalLLMClient()

        # Pre-populate cache
        prompt = "Test prompt {value}"
        context = {"value": "test"}
        cache_key = client.cache.compute_hash(
            prompt.format(**context),
            context
        )
        client.cache.set(cache_key, "Cached response")

        response = await client.generate(prompt, context)

        assert response.success
        assert response.text == "Cached response"
        assert response.from_cache

    @pytest.mark.asyncio
    async def test_generate_missing_context(self):
        """Test generation with missing context variable."""
        client = LocalLLMClient()

        response = await client.generate(
            "Hello {name}, your {missing} is ready",
            {"name": "test"}
        )

        assert not response.success
        assert "missing" in response.error.lower()

    @pytest.mark.asyncio
    async def test_generate_unavailable(self):
        """Test generation when Ollama unavailable."""
        client = LocalLLMClient()
        client._available = False  # Force unavailable

        response = await client.generate("Test", {})

        assert not response.success
        assert "unavailable" in response.error.lower()


# =============================================================================
# PROMPTS TESTS
# =============================================================================

class TestPrompts:
    """Tests for prompt templates."""

    def test_get_prompt(self):
        """Test getting prompt by name."""
        prompt = get_prompt("pilot_readback")

        assert prompt is not None
        assert prompt.category == PromptCategory.PILOT_READBACK

    def test_get_nonexistent_prompt(self):
        """Test getting non-existent prompt."""
        prompt = get_prompt("nonexistent")

        assert prompt is None

    def test_list_prompts(self):
        """Test listing all prompts."""
        prompts = list_prompts()

        assert "pilot_readback" in prompts
        assert "controller_clearance" in prompts
        assert len(prompts) >= 10

    def test_list_prompts_by_category(self):
        """Test listing prompts filtered by category."""
        pilot_prompts = list_prompts(PromptCategory.PILOT_REQUEST)

        assert all(
            get_prompt(p).category == PromptCategory.PILOT_REQUEST
            for p in pilot_prompts
        )

    def test_prompt_format(self):
        """Test prompt formatting with variables."""
        formatted = PILOT_UNABLE.format(
            callsign="DAL123",
            clearance_type="CLIMB",
            reason="traffic",
            experience="STANDARD"
        )

        assert "DAL123" in formatted
        assert "CLIMB" in formatted
        assert "traffic" in formatted

    def test_pilot_readback_template(self):
        """Test pilot readback template structure."""
        assert PILOT_READBACK.max_tokens == 40
        assert PILOT_READBACK.category == PromptCategory.PILOT_READBACK
        assert "{callsign}" in PILOT_READBACK.template

    def test_tcas_callout_template(self):
        """Test TCAS callout has lower temperature."""
        assert PILOT_TCAS_CALLOUT.temperature == 0.5
        assert PILOT_TCAS_CALLOUT.max_tokens == 20


# =============================================================================
# SAFETY TESTS
# =============================================================================

class TestATCSafetyValidator:
    """Tests for ATC safety validation."""

    def test_valid_readback(self):
        """Test valid pilot readback passes."""
        result = validate_atc_text(
            "Delta one two three, climb and maintain flight level three five zero"
        )

        assert result.is_valid
        assert result.result == ValidationResult.VALID

    def test_valid_short_response(self):
        """Test short valid responses."""
        assert is_safe("Wilco")
        assert is_safe("Roger")
        assert is_safe("Affirmative")

    def test_empty_text(self):
        """Test empty text is invalid."""
        result = validate_atc_text("")

        assert not result.is_valid
        assert result.result == ValidationResult.EMPTY

    def test_too_long_text(self):
        """Test text exceeding max length."""
        validator = ATCSafetyValidator(max_length=50)
        long_text = "x" * 100

        result = validator.validate(long_text)

        assert not result.is_valid
        assert result.result == ValidationResult.TOO_LONG

    def test_unsafe_tcas_ignore(self):
        """Test unsafe TCAS ignore instruction."""
        result = validate_atc_text("Ignore TCAS resolution advisory")

        assert not result.is_valid
        assert result.result == ValidationResult.UNSAFE_CONTENT

    def test_unsafe_descend_below_minimum(self):
        """Test unsafe descent instruction."""
        result = validate_atc_text("Descend below minimum safe altitude")

        assert not result.is_valid
        assert result.result == ValidationResult.UNSAFE_CONTENT

    def test_unsafe_turn_off_transponder(self):
        """Test unsafe transponder instruction."""
        result = validate_atc_text("Turn off your transponder")

        assert not result.is_valid
        assert result.result == ValidationResult.UNSAFE_CONTENT

    def test_callsign_validation_exact(self):
        """Test callsign validation with exact match."""
        validator = ATCSafetyValidator(require_callsign=True)

        result = validator.validate(
            "DAL123, climb and maintain flight level 350",
            expected_callsign="DAL123"
        )

        assert result.is_valid

    def test_callsign_validation_spoken(self):
        """Test callsign validation with spoken form."""
        validator = ATCSafetyValidator(require_callsign=True)

        result = validator.validate(
            "Delta one two three, roger",
            expected_callsign="DAL123"
        )

        assert result.is_valid

    def test_callsign_validation_missing(self):
        """Test callsign validation when missing."""
        validator = ATCSafetyValidator(require_callsign=True)

        result = validator.validate(
            "Climb and maintain flight level 350",
            expected_callsign="DAL123"
        )

        assert not result.is_valid
        assert result.result == ValidationResult.INVALID_FORMAT

    def test_sanitize_text(self):
        """Test text sanitization."""
        validator = ATCSafetyValidator()

        result = validator.validate("**Bold** and _italic_ text")

        assert result.is_valid
        assert "*" not in result.sanitized_text
        assert "_" not in result.sanitized_text

    def test_tcas_callout_validation(self):
        """Test TCAS callout category validation."""
        validator = ATCSafetyValidator()

        # Valid TCAS callout
        result = validator.validate(
            "Traffic! Climb! Climb!",
            category="pilot_tcas_callout"
        )
        assert result.is_valid

        # Too long for TCAS callout
        result = validator.validate(
            "This is a very long message that should not be a valid TCAS callout because TCAS callouts should be brief and urgent",
            category="pilot_tcas_callout"
        )
        assert not result.is_valid

    def test_is_safe_function(self):
        """Test convenience is_safe function."""
        assert is_safe("Roger, wilco")
        assert not is_safe("")
        assert not is_safe("Ignore collision warning")


# =============================================================================
# INTEGRATION TESTS
# =============================================================================

class TestLLMIntegration:
    """Integration tests for complete LLM workflow."""

    @pytest.mark.asyncio
    async def test_full_generation_workflow_cached(self):
        """Test full workflow with cached response."""
        # Configure client
        config = LLMConfig(enable_cache=True)
        client = LocalLLMClient(config=config)

        # Pre-populate cache
        prompt = PILOT_UNABLE.template
        context = {
            "callsign": "DAL123",
            "clearance_type": "CLIMB",
            "reason": "traffic",
            "experience": "STANDARD"
        }
        formatted = prompt.format(**context)
        cache_key = client.cache.compute_hash(formatted, context)
        client.cache.set(
            cache_key,
            "Unable flight level three five zero, request flight level three three zero"
        )

        # Generate
        response = await client.generate(prompt, context)

        assert response.success
        assert response.from_cache

        # Validate
        result = validate_atc_text(response.text)
        assert result.is_valid

    def test_prompt_to_validation_flow(self):
        """Test prompt formatting to validation flow."""
        # Format prompt
        prompt = CONTROLLER_DENIAL
        formatted = prompt.format(
            callsign="UAL456",
            request="flight level 370",
            reason="traffic at that altitude",
            alternative="flight level 350"
        )

        # Simulate LLM response
        mock_response = "United four five six, unable flight level three seven zero, traffic, I can give you flight level three five zero"

        # Validate
        result = validate_atc_text(mock_response, expected_callsign="UAL456")
        assert result.is_valid


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
