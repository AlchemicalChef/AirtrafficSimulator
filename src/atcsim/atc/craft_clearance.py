"""
CRAFT IFR Clearance Format Validator.

Implements the standard CRAFT clearance format per AIM 5-1-9:
- C: Clearance limit (destination or fix)
- R: Route of flight (departure procedure, airways, fixes)
- A: Altitude (initial and expected)
- F: Frequency (departure control)
- T: Transponder (squawk code)

Reference: AIM 5-1-9, FAA 7110.65 4-2-1
"""

from __future__ import annotations

import re
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from enum import Enum, auto
from typing import Optional, List, Tuple

logger = logging.getLogger(__name__)


# CRAFT component names for reference
CRAFT_COMPONENTS = ["Clearance limit", "Route", "Altitude", "Frequency", "Transponder"]


class CRAFTValidationError(Enum):
    """Types of CRAFT clearance validation errors."""

    MISSING_CLEARANCE_LIMIT = auto()
    MISSING_ROUTE = auto()
    MISSING_ALTITUDE = auto()
    MISSING_FREQUENCY = auto()
    MISSING_TRANSPONDER = auto()
    INVALID_ALTITUDE = auto()
    INVALID_FREQUENCY = auto()
    INVALID_SQUAWK = auto()
    VOID_TIME_TOO_LONG = auto()
    MISSING_EFC_FOR_HOLD = auto()


@dataclass
class CRAFTClearance:
    """
    Standard CRAFT format IFR clearance.

    Per AIM 5-1-9, a complete IFR clearance contains:
    - C: Clearance limit (usually destination airport)
    - R: Route of flight (SID, airways, fixes)
    - A: Altitude (initial and expected/cruise)
    - F: Frequency (departure control)
    - T: Transponder code

    Example:
        "N12345 cleared to Los Angeles International Airport via
        the RNAV Six departure, then as filed. Climb and maintain
        five thousand, expect flight level three five zero ten
        minutes after departure. Departure frequency 124.3,
        squawk 4521."
    """

    # C - Clearance Limit
    cleared_to: str = ""  # Destination or clearance limit fix

    # R - Route
    departure_procedure: str = ""  # SID name
    route: str = ""  # "as filed", "direct", or specific route
    transitions: List[str] = field(default_factory=list)

    # A - Altitude
    initial_altitude_ft: int = 0  # "Climb and maintain X"
    expect_altitude_ft: Optional[int] = None  # "Expect FL350"
    expect_altitude_time_min: Optional[int] = None  # "X minutes after departure"
    altitude_restrictions: List[str] = field(default_factory=list)

    # F - Frequency
    departure_frequency: float = 0.0  # MHz

    # T - Transponder
    squawk: str = ""  # 4-digit code

    # Optional elements
    void_time: Optional[datetime] = None  # Non-towered: void if not off by
    release_time: Optional[datetime] = None  # Release window
    hold_for_release: bool = False

    # Holding (if applicable)
    hold_fix: Optional[str] = None
    expect_further_clearance: Optional[datetime] = None

    # Validation state
    is_valid: bool = False
    validation_errors: List[CRAFTValidationError] = field(default_factory=list)

    def validate(self) -> Tuple[bool, List[str]]:
        """
        Validate the CRAFT clearance is complete.

        Returns:
            Tuple of (is_valid, list of error messages)
        """
        self.validation_errors = []
        messages = []

        # C - Clearance limit required
        if not self.cleared_to:
            self.validation_errors.append(CRAFTValidationError.MISSING_CLEARANCE_LIMIT)
            messages.append("Missing clearance limit (destination)")

        # R - Route required
        if not self.departure_procedure and not self.route:
            self.validation_errors.append(CRAFTValidationError.MISSING_ROUTE)
            messages.append("Missing route of flight")

        # A - Altitude required
        if self.initial_altitude_ft <= 0:
            self.validation_errors.append(CRAFTValidationError.MISSING_ALTITUDE)
            messages.append("Missing initial altitude")
        elif self.initial_altitude_ft < 1000 or self.initial_altitude_ft > 60000:
            self.validation_errors.append(CRAFTValidationError.INVALID_ALTITUDE)
            messages.append(f"Invalid altitude: {self.initial_altitude_ft}ft")

        # F - Frequency required
        if self.departure_frequency <= 0:
            self.validation_errors.append(CRAFTValidationError.MISSING_FREQUENCY)
            messages.append("Missing departure frequency")
        elif not (118.0 <= self.departure_frequency <= 137.0):
            self.validation_errors.append(CRAFTValidationError.INVALID_FREQUENCY)
            messages.append(f"Invalid frequency: {self.departure_frequency}")

        # T - Transponder required
        if not self.squawk:
            self.validation_errors.append(CRAFTValidationError.MISSING_TRANSPONDER)
            messages.append("Missing transponder code")
        elif not re.match(r'^[0-7]{4}$', self.squawk):
            self.validation_errors.append(CRAFTValidationError.INVALID_SQUAWK)
            messages.append(f"Invalid squawk code: {self.squawk}")

        # Void time validation per 7110.65 4-3-4
        if self.void_time:
            max_void = timedelta(minutes=30)
            if self.void_time - datetime.now(timezone.utc) > max_void:
                self.validation_errors.append(CRAFTValidationError.VOID_TIME_TOO_LONG)
                messages.append("Void time exceeds 30 minutes (7110.65 4-3-4)")

        # Hold requires EFC per 7110.65 4-6-1
        if self.hold_fix and not self.expect_further_clearance:
            self.validation_errors.append(CRAFTValidationError.MISSING_EFC_FOR_HOLD)
            messages.append("Holding requires EFC time (7110.65 4-6-1)")

        self.is_valid = len(self.validation_errors) == 0
        return self.is_valid, messages

    def to_phraseology(self, callsign: str) -> str:
        """
        Generate standard ATC phraseology for this clearance.

        Args:
            callsign: Aircraft callsign

        Returns:
            Clearance in standard phraseology
        """
        parts = [callsign, "CLEARED TO"]

        # Clearance limit
        parts.append(self.cleared_to.upper())

        # Route
        if self.departure_procedure:
            parts.append(f"VIA THE {self.departure_procedure.upper()} DEPARTURE")
        if self.route:
            if self.route.lower() == "as filed":
                parts.append("THEN AS FILED")
            else:
                parts.append(self.route.upper())

        # Altitude
        parts.append(f"CLIMB AND MAINTAIN {self._altitude_to_words(self.initial_altitude_ft)}")

        if self.expect_altitude_ft:
            expect_phrase = f"EXPECT {self._altitude_to_words(self.expect_altitude_ft)}"
            if self.expect_altitude_time_min:
                expect_phrase += f" {self.expect_altitude_time_min} MINUTES AFTER DEPARTURE"
            parts.append(expect_phrase)

        # Frequency
        parts.append(f"DEPARTURE FREQUENCY {self.departure_frequency:.1f}")

        # Transponder
        parts.append(f"SQUAWK {self.squawk}")

        # Void time (non-towered)
        if self.void_time:
            void_str = self.void_time.strftime("%H%M")
            parts.append(f"CLEARANCE VOID IF NOT OFF BY {void_str} ZULU")

        return " ".join(parts)

    def _altitude_to_words(self, altitude_ft: int) -> str:
        """Convert altitude to ATC phraseology."""
        if altitude_ft >= 18000:
            # Flight level
            fl = altitude_ft // 100
            return f"FLIGHT LEVEL {fl}"
        else:
            # Thousands
            thousands = altitude_ft // 1000
            hundreds = (altitude_ft % 1000) // 100
            if hundreds:
                return f"{thousands} THOUSAND {hundreds} HUNDRED"
            return f"{thousands} THOUSAND"

    def get_readback_elements(self) -> List[str]:
        """
        Get elements that require pilot readback.

        Per AIM 4-4-7, these elements require readback:
        - Altitude/flight level assignments
        - Radar vectors
        - Runway assignment
        - Hold short instructions
        - Clearance limits

        Returns:
            List of elements requiring readback
        """
        readback = []

        # Clearance limit
        if self.cleared_to:
            readback.append(f"CLEARED TO {self.cleared_to.upper()}")

        # Route (abbreviated readback acceptable)
        if self.departure_procedure:
            readback.append(f"{self.departure_procedure.upper()} DEPARTURE")

        # Altitude - CRITICAL readback element
        if self.initial_altitude_ft:
            readback.append(self._altitude_to_words(self.initial_altitude_ft))

        # Frequency
        if self.departure_frequency:
            readback.append(f"{self.departure_frequency:.1f}")

        # Squawk
        if self.squawk:
            readback.append(f"SQUAWK {self.squawk}")

        return readback


@dataclass
class ClearanceReadback:
    """Pilot readback of a clearance."""

    callsign: str
    readback_text: str
    readback_time: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    # Parsed elements
    altitude_read: Optional[int] = None
    frequency_read: Optional[float] = None
    squawk_read: Optional[str] = None
    destination_read: Optional[str] = None

    # Validation
    is_correct: bool = False
    discrepancies: List[str] = field(default_factory=list)


class CRAFTClearanceValidator:
    """
    Validates CRAFT format IFR clearances.

    Ensures clearances are complete and properly formatted
    per FAA 7110.65 Chapter 4 and AIM 5-1-9.
    """

    # Maximum void time per 7110.65 4-3-4
    MAX_VOID_TIME_MINUTES = 30

    def __init__(self):
        """Initialize the validator."""
        self._issued_squawks: set = set()
        self._clearance_history: List[CRAFTClearance] = []

    def create_clearance(
        self,
        destination: str,
        departure_procedure: str,
        route: str,
        initial_altitude: int,
        expect_altitude: Optional[int],
        departure_freq: float,
        squawk: str,
        void_time: Optional[datetime] = None,
    ) -> CRAFTClearance:
        """
        Create a validated CRAFT clearance.

        Args:
            destination: Destination airport/fix (C)
            departure_procedure: SID name (R)
            route: Route description (R)
            initial_altitude: Initial altitude in feet (A)
            expect_altitude: Expected cruise altitude (A)
            departure_freq: Departure frequency MHz (F)
            squawk: Transponder code (T)
            void_time: Void time for non-towered (optional)

        Returns:
            Validated CRAFTClearance
        """
        clearance = CRAFTClearance(
            cleared_to=destination,
            departure_procedure=departure_procedure,
            route=route,
            initial_altitude_ft=initial_altitude,
            expect_altitude_ft=expect_altitude,
            departure_frequency=departure_freq,
            squawk=squawk,
            void_time=void_time,
        )

        clearance.validate()

        if clearance.is_valid:
            self._issued_squawks.add(squawk)
            self._clearance_history.append(clearance)
            logger.info(f"CRAFT clearance created: {destination} via {departure_procedure}")
        else:
            logger.warning(f"Invalid CRAFT clearance: {clearance.validation_errors}")

        return clearance

    def validate_readback(
        self,
        original: CRAFTClearance,
        readback: ClearanceReadback,
    ) -> Tuple[bool, List[str]]:
        """
        Validate pilot readback against original clearance.

        Per AIM 4-4-7, critical elements must be read back correctly.

        Args:
            original: Original clearance issued
            readback: Pilot's readback

        Returns:
            Tuple of (is_correct, list of discrepancies)
        """
        discrepancies = []

        # Check altitude - CRITICAL
        if readback.altitude_read is not None:
            if readback.altitude_read != original.initial_altitude_ft:
                discrepancies.append(
                    f"Altitude: read back {readback.altitude_read}, "
                    f"issued {original.initial_altitude_ft}"
                )

        # Check frequency
        if readback.frequency_read is not None:
            if abs(readback.frequency_read - original.departure_frequency) > 0.05:
                discrepancies.append(
                    f"Frequency: read back {readback.frequency_read:.1f}, "
                    f"issued {original.departure_frequency:.1f}"
                )

        # Check squawk
        if readback.squawk_read is not None:
            if readback.squawk_read != original.squawk:
                discrepancies.append(
                    f"Squawk: read back {readback.squawk_read}, "
                    f"issued {original.squawk}"
                )

        readback.discrepancies = discrepancies
        readback.is_correct = len(discrepancies) == 0

        if not readback.is_correct:
            logger.warning(f"Readback errors for {readback.callsign}: {discrepancies}")

        return readback.is_correct, discrepancies

    def get_unique_squawk(self) -> str:
        """Generate a unique squawk code not currently in use."""
        import random

        while True:
            # Generate code avoiding special codes
            # 7500 = hijack, 7600 = radio failure, 7700 = emergency
            code = f"{random.randint(0, 7)}{random.randint(0, 7)}{random.randint(0, 7)}{random.randint(0, 7)}"

            if code not in self._issued_squawks and code not in ["7500", "7600", "7700", "1200"]:
                return code

    def release_squawk(self, squawk: str) -> None:
        """Release a squawk code for reuse."""
        self._issued_squawks.discard(squawk)


def create_craft_validator() -> CRAFTClearanceValidator:
    """Create a CRAFT clearance validator."""
    return CRAFTClearanceValidator()


def validate_craft_clearance(clearance: CRAFTClearance) -> Tuple[bool, List[str]]:
    """
    Validate a CRAFT clearance.

    Args:
        clearance: Clearance to validate

    Returns:
        Tuple of (is_valid, error messages)
    """
    return clearance.validate()
