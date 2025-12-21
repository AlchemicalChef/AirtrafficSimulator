"""
Pilot Readback Validation per FAA regulations.

Implements readback requirements per:
- AIM 4-4-7: Pilot/Controller Responsibilities - Readback
- FAA 7110.65 2-4-3: Read back instructions

Elements requiring readback:
- Altitude assignments, including "at pilot's discretion"
- Radar vectors
- Runway assignments for arrival/departure
- Hold short instructions
- Any clearance to enter/cross a runway

Reference: AIM 4-4-7, FAA 7110.65 2-4-3
"""

from __future__ import annotations

import re
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum, auto
from typing import Optional, List, Set, Tuple

logger = logging.getLogger(__name__)


class ReadbackElement(Enum):
    """Elements that require pilot readback per AIM 4-4-7."""

    ALTITUDE = auto()           # All altitude assignments
    HEADING = auto()            # Radar vectors
    SPEED = auto()              # Speed assignments
    RUNWAY = auto()             # Runway assignments
    HOLD_SHORT = auto()         # Hold short instructions
    RUNWAY_CROSSING = auto()    # Clearance to cross runway
    RUNWAY_ENTRY = auto()       # LUAW, position and hold
    FREQUENCY = auto()          # Frequency changes
    SQUAWK = auto()             # Transponder codes
    HOLD_CLEARANCE = auto()     # Holding instructions
    ROUTE = auto()              # Route clearance
    APPROACH = auto()           # Approach clearance
    TAKEOFF = auto()            # Takeoff clearance
    LANDING = auto()            # Landing clearance


class ReadbackError(Enum):
    """Types of readback errors."""

    ALTITUDE_ERROR = auto()      # Wrong altitude
    RUNWAY_ERROR = auto()        # Wrong runway - CRITICAL
    HEADING_ERROR = auto()       # Wrong heading
    FREQUENCY_ERROR = auto()     # Wrong frequency
    SQUAWK_ERROR = auto()        # Wrong squawk code
    MISSING_CALLSIGN = auto()    # No callsign in readback
    PARTIAL_READBACK = auto()    # Incomplete readback
    HEARBACK_FAILURE = auto()    # Controller missed error


@dataclass
class ReadbackRequirement:
    """A specific element requiring readback."""

    element_type: ReadbackElement
    expected_value: str
    is_critical: bool = False  # If true, wrong readback is safety issue

    def __post_init__(self):
        """Set critical flag for safety-critical elements."""
        critical_elements = {
            ReadbackElement.ALTITUDE,
            ReadbackElement.RUNWAY,
            ReadbackElement.HOLD_SHORT,
            ReadbackElement.RUNWAY_CROSSING,
            ReadbackElement.RUNWAY_ENTRY,
        }
        if self.element_type in critical_elements:
            self.is_critical = True


@dataclass
class ReadbackResult:
    """Result of readback validation."""

    callsign: str
    is_correct: bool
    errors: List[Tuple[ReadbackElement, str, str]] = field(default_factory=list)  # (type, expected, actual)

    # Correction phraseology if needed
    correction_required: bool = False
    correction_phraseology: str = ""

    # Severity
    has_critical_error: bool = False

    # Timing
    validated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


@dataclass
class IssuedInstruction:
    """An instruction issued by controller that requires readback."""

    callsign: str
    instruction_text: str
    issued_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    # Parsed elements
    elements: List[ReadbackRequirement] = field(default_factory=list)

    # Readback status
    readback_received: bool = False
    readback_correct: bool = False
    readback_text: Optional[str] = None
    readback_result: Optional[ReadbackResult] = None


class PilotReadbackValidator:
    """
    Validates pilot readbacks per AIM 4-4-7.

    Per AIM 4-4-7, pilots should read back:
    - All runway assignments including hold short instructions
    - Altitudes, headings, or any control instructions
    - ATC instructions to hold short of any runway

    Controllers must ensure correct readback of:
    - Runway assignments (especially critical)
    - Altitude assignments
    - Hold short instructions
    """

    # Patterns for parsing elements
    ALTITUDE_PATTERN = re.compile(
        r'(?:climb|descend|maintain|cross at)\s+(?:and maintain\s+)?'
        r'(?:flight level\s+)?(\d+)(?:\s*(?:hundred|thousand|ft|feet))?',
        re.IGNORECASE
    )

    HEADING_PATTERN = re.compile(
        r'(?:fly|turn|heading)\s+(\d{3})',
        re.IGNORECASE
    )

    RUNWAY_PATTERN = re.compile(
        r'runway\s+(\d{1,2}[LRC]?)',
        re.IGNORECASE
    )

    HOLD_SHORT_PATTERN = re.compile(
        r'hold short\s+(?:of\s+)?runway\s+(\d{1,2}[LRC]?)',
        re.IGNORECASE
    )

    FREQUENCY_PATTERN = re.compile(
        r'(?:contact|frequency|monitor)\s+(\d{3}\.?\d{0,3})',
        re.IGNORECASE
    )

    SQUAWK_PATTERN = re.compile(
        r'squawk\s+(\d{4})',
        re.IGNORECASE
    )

    def __init__(self):
        """Initialize the readback validator."""
        self._pending_readbacks: dict[str, IssuedInstruction] = {}  # callsign -> instruction
        self._readback_history: List[ReadbackResult] = []
        self._statistics = {
            "total_instructions": 0,
            "total_readbacks": 0,
            "correct_readbacks": 0,
            "altitude_errors": 0,
            "runway_errors": 0,
            "other_errors": 0,
        }

    def register_instruction(
        self,
        callsign: str,
        instruction_text: str,
    ) -> IssuedInstruction:
        """
        Register an instruction that requires readback.

        Args:
            callsign: Aircraft callsign
            instruction_text: Controller instruction text

        Returns:
            IssuedInstruction with parsed elements
        """
        instruction = IssuedInstruction(
            callsign=callsign,
            instruction_text=instruction_text,
        )

        # Parse elements requiring readback
        instruction.elements = self._parse_readback_elements(instruction_text)

        self._pending_readbacks[callsign] = instruction
        self._statistics["total_instructions"] += 1

        logger.debug(
            f"Registered instruction for {callsign}: "
            f"{len(instruction.elements)} elements require readback"
        )

        return instruction

    def _parse_readback_elements(
        self,
        instruction_text: str,
    ) -> List[ReadbackRequirement]:
        """
        Parse instruction text for elements requiring readback.

        Args:
            instruction_text: Controller instruction

        Returns:
            List of ReadbackRequirements
        """
        elements = []

        # Check for altitude
        altitude_match = self.ALTITUDE_PATTERN.search(instruction_text)
        if altitude_match:
            elements.append(ReadbackRequirement(
                element_type=ReadbackElement.ALTITUDE,
                expected_value=altitude_match.group(1),
            ))

        # Check for heading
        heading_match = self.HEADING_PATTERN.search(instruction_text)
        if heading_match:
            elements.append(ReadbackRequirement(
                element_type=ReadbackElement.HEADING,
                expected_value=heading_match.group(1),
            ))

        # Check for hold short (CRITICAL)
        hold_short_match = self.HOLD_SHORT_PATTERN.search(instruction_text)
        if hold_short_match:
            elements.append(ReadbackRequirement(
                element_type=ReadbackElement.HOLD_SHORT,
                expected_value=hold_short_match.group(1).upper(),
            ))

        # Check for runway
        runway_match = self.RUNWAY_PATTERN.search(instruction_text)
        if runway_match and not hold_short_match:
            elements.append(ReadbackRequirement(
                element_type=ReadbackElement.RUNWAY,
                expected_value=runway_match.group(1).upper(),
            ))

        # Check for frequency
        freq_match = self.FREQUENCY_PATTERN.search(instruction_text)
        if freq_match:
            elements.append(ReadbackRequirement(
                element_type=ReadbackElement.FREQUENCY,
                expected_value=freq_match.group(1),
            ))

        # Check for squawk
        squawk_match = self.SQUAWK_PATTERN.search(instruction_text)
        if squawk_match:
            elements.append(ReadbackRequirement(
                element_type=ReadbackElement.SQUAWK,
                expected_value=squawk_match.group(1),
            ))

        return elements

    def validate_readback(
        self,
        callsign: str,
        readback_text: str,
    ) -> ReadbackResult:
        """
        Validate a pilot readback against the issued instruction.

        Per AIM 4-4-7:
        - Pilots should read back critical elements
        - Controllers should ensure correct readback

        Args:
            callsign: Aircraft callsign
            readback_text: Pilot's readback

        Returns:
            ReadbackResult with validation status
        """
        instruction = self._pending_readbacks.get(callsign)

        result = ReadbackResult(
            callsign=callsign,
            is_correct=True,
        )

        if not instruction:
            logger.warning(f"No pending instruction for {callsign}")
            result.is_correct = False
            return result

        # Parse readback for elements
        readback_elements = self._parse_readback_elements(readback_text)
        readback_values = {e.element_type: e.expected_value for e in readback_elements}

        # Check each required element
        for required in instruction.elements:
            actual_value = readback_values.get(required.element_type)

            if actual_value is None:
                # Element not read back
                result.errors.append((
                    required.element_type,
                    required.expected_value,
                    "NOT READ BACK"
                ))
                result.is_correct = False
                if required.is_critical:
                    result.has_critical_error = True

            elif not self._values_match(required.element_type, required.expected_value, actual_value):
                # Wrong value read back
                result.errors.append((
                    required.element_type,
                    required.expected_value,
                    actual_value
                ))
                result.is_correct = False
                if required.is_critical:
                    result.has_critical_error = True

        # Update instruction status
        instruction.readback_received = True
        instruction.readback_text = readback_text
        instruction.readback_correct = result.is_correct
        instruction.readback_result = result

        # Generate correction if needed
        if not result.is_correct:
            result.correction_required = True
            result.correction_phraseology = self._generate_correction(
                callsign, result.errors
            )

        # Update statistics
        self._statistics["total_readbacks"] += 1
        if result.is_correct:
            self._statistics["correct_readbacks"] += 1
        else:
            for error_type, _, _ in result.errors:
                if error_type == ReadbackElement.ALTITUDE:
                    self._statistics["altitude_errors"] += 1
                elif error_type in [ReadbackElement.RUNWAY, ReadbackElement.HOLD_SHORT]:
                    self._statistics["runway_errors"] += 1
                else:
                    self._statistics["other_errors"] += 1

        # Clear pending if correct
        if result.is_correct:
            del self._pending_readbacks[callsign]

        self._readback_history.append(result)

        logger.info(
            f"Readback validation for {callsign}: "
            f"{'CORRECT' if result.is_correct else 'INCORRECT - ' + str(len(result.errors)) + ' errors'}"
        )

        return result

    def _values_match(
        self,
        element_type: ReadbackElement,
        expected: str,
        actual: str,
    ) -> bool:
        """
        Check if readback value matches expected.

        Args:
            element_type: Type of element
            expected: Expected value
            actual: Actual readback value

        Returns:
            True if values match
        """
        # Normalize for comparison
        expected = expected.upper().strip()
        actual = actual.upper().strip()

        if element_type == ReadbackElement.ALTITUDE:
            # Normalize altitude (e.g., "5000" == "5000" == "five thousand")
            return self._normalize_altitude(expected) == self._normalize_altitude(actual)

        elif element_type == ReadbackElement.FREQUENCY:
            # Frequencies may have different decimal formats
            try:
                return abs(float(expected) - float(actual)) < 0.01
            except ValueError:
                return expected == actual

        else:
            # Direct comparison for other elements
            return expected == actual

    def _normalize_altitude(self, altitude: str) -> int:
        """Normalize altitude to feet."""
        try:
            alt = int(re.sub(r'[^\d]', '', altitude))
            # If small number, assume flight level or thousands
            if alt < 1000:
                if alt > 180:  # Likely flight level
                    return alt * 100
                else:  # Likely thousands
                    return alt * 1000
            return alt
        except ValueError:
            return 0

    def _generate_correction(
        self,
        callsign: str,
        errors: List[Tuple[ReadbackElement, str, str]],
    ) -> str:
        """
        Generate correction phraseology for readback errors.

        Per AIM 4-4-7, controller should correct:
        - "[Callsign], negative, I said [correct instruction]"

        Args:
            callsign: Aircraft callsign
            errors: List of (element, expected, actual)

        Returns:
            Correction phraseology
        """
        corrections = []

        for element_type, expected, actual in errors:
            if element_type == ReadbackElement.ALTITUDE:
                corrections.append(f"ALTITUDE {expected}")
            elif element_type == ReadbackElement.RUNWAY:
                corrections.append(f"RUNWAY {expected}")
            elif element_type == ReadbackElement.HOLD_SHORT:
                corrections.append(f"HOLD SHORT OF RUNWAY {expected}")
            elif element_type == ReadbackElement.HEADING:
                corrections.append(f"HEADING {expected}")
            elif element_type == ReadbackElement.FREQUENCY:
                corrections.append(f"FREQUENCY {expected}")
            elif element_type == ReadbackElement.SQUAWK:
                corrections.append(f"SQUAWK {expected}")

        if corrections:
            return f"{callsign}, NEGATIVE, I SAID {', '.join(corrections)}"

        return f"{callsign}, SAY AGAIN"

    def get_critical_elements(self) -> Set[ReadbackElement]:
        """Get set of critical readback elements."""
        return {
            ReadbackElement.ALTITUDE,
            ReadbackElement.RUNWAY,
            ReadbackElement.HOLD_SHORT,
            ReadbackElement.RUNWAY_CROSSING,
            ReadbackElement.RUNWAY_ENTRY,
        }

    def has_pending_readback(self, callsign: str) -> bool:
        """Check if aircraft has pending readback."""
        return callsign in self._pending_readbacks

    def get_pending_readback(self, callsign: str) -> Optional[IssuedInstruction]:
        """Get pending readback instruction for aircraft."""
        return self._pending_readbacks.get(callsign)

    def cancel_pending_readback(self, callsign: str) -> None:
        """Cancel pending readback (e.g., instruction amended)."""
        if callsign in self._pending_readbacks:
            del self._pending_readbacks[callsign]

    def get_statistics(self) -> dict:
        """Get readback validation statistics."""
        total = self._statistics["total_readbacks"]
        correct = self._statistics["correct_readbacks"]

        return {
            **self._statistics,
            "accuracy_rate": (correct / total * 100) if total > 0 else 100.0,
            "runway_error_rate": (
                self._statistics["runway_errors"] / total * 100
            ) if total > 0 else 0.0,
        }

    def get_recent_errors(self, count: int = 10) -> List[ReadbackResult]:
        """Get recent readback errors."""
        errors = [r for r in self._readback_history if not r.is_correct]
        return errors[-count:]


def create_readback_validator() -> PilotReadbackValidator:
    """Create a pilot readback validator."""
    return PilotReadbackValidator()


def requires_readback(instruction_text: str) -> bool:
    """
    Check if an instruction requires readback.

    Per AIM 4-4-7, the following require readback:
    - Runway assignments
    - Hold short instructions
    - Altitude/heading/speed assignments
    - Clearances to enter/cross runways

    Args:
        instruction_text: Controller instruction text

    Returns:
        True if readback is required
    """
    readback_keywords = [
        r'runway\s+\d',
        r'hold short',
        r'cross runway',
        r'cleared',
        r'climb',
        r'descend',
        r'maintain',
        r'heading',
        r'turn',
        r'squawk',
        r'contact',
        r'line up and wait',
        r'position and hold',
    ]

    text_lower = instruction_text.lower()
    for pattern in readback_keywords:
        if re.search(pattern, text_lower):
            return True

    return False
