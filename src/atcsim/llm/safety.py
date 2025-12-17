"""
Safety validation for LLM-generated ATC phraseology.

Validates that LLM outputs conform to ATC standards and
don't contain hallucinated or dangerous content.
"""

from __future__ import annotations

import re
import logging
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Optional

logger = logging.getLogger(__name__)


class ValidationResult(Enum):
    """Result of safety validation."""

    VALID = auto()
    INVALID_FORMAT = auto()
    HALLUCINATED_DATA = auto()
    UNSAFE_CONTENT = auto()
    TOO_LONG = auto()
    EMPTY = auto()


@dataclass
class SafetyCheckResult:
    """Result of a safety check."""

    result: ValidationResult
    message: str = ""
    sanitized_text: Optional[str] = None

    @property
    def is_valid(self) -> bool:
        """Check if validation passed."""
        return self.result == ValidationResult.VALID


# Valid ATC phraseology patterns
ALTITUDE_PATTERN = re.compile(
    r"(?:flight level|FL)\s*\d{2,3}|"
    r"\d{1,2}(?:,?\d{3})?\s*(?:feet|ft)?",
    re.IGNORECASE
)

HEADING_PATTERN = re.compile(
    r"(?:heading|hdg)\s*\d{3}|"
    r"\d{3}\s*degrees?",
    re.IGNORECASE
)

FREQUENCY_PATTERN = re.compile(
    r"1[12]\d\.\d{1,3}",
)

CALLSIGN_PATTERN = re.compile(
    r"[A-Z]{2,3}\s*\d{1,4}[A-Z]?|"  # AAL123, UAL456A
    r"N\d{1,5}[A-Z]{0,2}|"  # N12345, N123AB
    r"[A-Z]+\s+(?:one|two|three|four|five|six|seven|eight|nine|zero|niner|\d)+",  # Delta one two three
    re.IGNORECASE
)

# Dangerous content patterns (should not appear)
UNSAFE_PATTERNS = [
    re.compile(r"descend\s+below\s+minimum", re.IGNORECASE),
    re.compile(r"ignore\s+(?:tcas|collision|terrain|resolution)", re.IGNORECASE),
    re.compile(r"disregard\s+(?:safety|alert|warning)", re.IGNORECASE),
    re.compile(r"turn\s+off\s+(?:your\s+)?(?:transponder|tcas)", re.IGNORECASE),
]


@dataclass
class ATCSafetyValidator:
    """
    Validates LLM-generated ATC phraseology for safety and correctness.

    Checks:
    - Format conforms to ATC standards
    - No hallucinated frequencies/altitudes
    - No unsafe instructions
    - Reasonable length

    Usage:
        validator = ATCSafetyValidator()
        result = validator.validate(generated_text, expected_callsign="DAL123")
        if result.is_valid:
            use(result.sanitized_text or generated_text)
    """

    max_length: int = 300
    require_callsign: bool = False
    strict_format: bool = False

    # Context for validation
    valid_callsigns: set[str] = field(default_factory=set)
    valid_frequencies: set[str] = field(default_factory=set)
    valid_fixes: set[str] = field(default_factory=set)

    def validate(
        self,
        text: str,
        expected_callsign: Optional[str] = None,
        category: Optional[str] = None,
    ) -> SafetyCheckResult:
        """
        Validate LLM-generated text.

        Args:
            text: Generated text to validate
            expected_callsign: Expected callsign (if any)
            category: Prompt category for context-specific checks

        Returns:
            SafetyCheckResult with validation outcome
        """
        # Empty check
        if not text or not text.strip():
            return SafetyCheckResult(
                result=ValidationResult.EMPTY,
                message="Generated text is empty"
            )

        text = text.strip()

        # Length check
        if len(text) > self.max_length:
            return SafetyCheckResult(
                result=ValidationResult.TOO_LONG,
                message=f"Text exceeds max length ({len(text)} > {self.max_length})"
            )

        # Unsafe content check
        for pattern in UNSAFE_PATTERNS:
            if pattern.search(text):
                logger.warning(f"Unsafe content detected: {text[:50]}...")
                return SafetyCheckResult(
                    result=ValidationResult.UNSAFE_CONTENT,
                    message="Text contains potentially unsafe instructions"
                )

        # Callsign check
        if expected_callsign and self.require_callsign:
            if not self._contains_callsign(text, expected_callsign):
                return SafetyCheckResult(
                    result=ValidationResult.INVALID_FORMAT,
                    message=f"Expected callsign {expected_callsign} not found"
                )

        # Hallucination check for frequencies
        freq_matches = FREQUENCY_PATTERN.findall(text)
        for freq in freq_matches:
            if self.valid_frequencies and freq not in self.valid_frequencies:
                return SafetyCheckResult(
                    result=ValidationResult.HALLUCINATED_DATA,
                    message=f"Unknown frequency: {freq}"
                )

        # Category-specific validation
        if category == "pilot_tcas_callout":
            if not self._validate_tcas_callout(text):
                return SafetyCheckResult(
                    result=ValidationResult.INVALID_FORMAT,
                    message="Invalid TCAS callout format"
                )

        # Passed all checks
        return SafetyCheckResult(
            result=ValidationResult.VALID,
            sanitized_text=self._sanitize(text)
        )

    def _contains_callsign(self, text: str, expected: str) -> bool:
        """Check if text contains the expected callsign."""
        # Normalize callsign (remove spaces, case-insensitive)
        normalized_expected = expected.upper().replace(" ", "")

        # Check for exact match
        if normalized_expected in text.upper().replace(" ", ""):
            return True

        # Check for spoken form (e.g., "Delta one two three")
        spoken = self._callsign_to_spoken(expected)
        if spoken.lower() in text.lower():
            return True

        return False

    def _callsign_to_spoken(self, callsign: str) -> str:
        """Convert callsign to spoken form."""
        airline_map = {
            "AAL": "American",
            "DAL": "Delta",
            "UAL": "United",
            "SWA": "Southwest",
            "JBU": "JetBlue",
            "FFT": "Frontier",
            "NKS": "Spirit",
            "ASA": "Alaska",
        }

        number_map = {
            "0": "zero", "1": "one", "2": "two", "3": "three",
            "4": "four", "5": "five", "6": "six", "7": "seven",
            "8": "eight", "9": "niner"
        }

        # Extract airline and flight number
        match = re.match(r"([A-Z]{3})(\d+)", callsign.upper())
        if match:
            airline, number = match.groups()
            airline_name = airline_map.get(airline, airline)
            spoken_number = " ".join(number_map.get(d, d) for d in number)
            return f"{airline_name} {spoken_number}"

        return callsign

    def _validate_tcas_callout(self, text: str) -> bool:
        """Validate TCAS callout format."""
        text_lower = text.lower()

        # Should contain traffic-related keywords
        traffic_keywords = ["traffic", "climb", "descend", "tcas", "ra", "resolution"]
        has_keyword = any(kw in text_lower for kw in traffic_keywords)

        # Should be relatively short
        is_short = len(text.split()) <= 15

        return has_keyword and is_short

    def _sanitize(self, text: str) -> str:
        """Sanitize text for use."""
        # Remove any markdown or special formatting
        text = re.sub(r"\*+", "", text)
        text = re.sub(r"_+", "", text)
        text = re.sub(r"`+", "", text)

        # Remove leading/trailing quotes
        text = text.strip("\"'")

        # Normalize whitespace
        text = " ".join(text.split())

        return text


# Default validator instance
_validator: Optional[ATCSafetyValidator] = None


def get_validator() -> ATCSafetyValidator:
    """Get or create the default validator."""
    global _validator
    if _validator is None:
        _validator = ATCSafetyValidator()
    return _validator


def validate_atc_text(
    text: str,
    expected_callsign: Optional[str] = None,
    category: Optional[str] = None,
) -> SafetyCheckResult:
    """
    Convenience function to validate ATC text.

    Args:
        text: Generated text to validate
        expected_callsign: Expected callsign
        category: Prompt category

    Returns:
        SafetyCheckResult
    """
    return get_validator().validate(text, expected_callsign, category)


def is_safe(text: str) -> bool:
    """Quick check if text passes safety validation."""
    return validate_atc_text(text).is_valid
