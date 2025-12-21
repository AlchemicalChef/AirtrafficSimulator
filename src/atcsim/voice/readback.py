"""Readback and hearback validation for ATC communications.

Implements FAA 7110.65 2-4-3 readback requirements and
monitors for readback errors.

Mandatory Readback Items (FAA 7110.65):
- Runway hold short instructions
- Runway crossing clearances
- Takeoff and landing clearances
- Altitude assignments
- Radar vectors
- Frequency changes
- Transponder codes

Hearback Requirements:
- Controller must verify critical readbacks
- Correct any readback errors immediately
- Use "NEGATIVE" or "I SAY AGAIN" for errors

References:
    - FAA 7110.65 2-4-3 - Pilot Acknowledgment/Readback
    - AC 90-66B - Non-Towered Airport Operations
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional
import re


class ReadbackItemType(Enum):
    """Types of items requiring readback."""

    ALTITUDE = "altitude"
    HEADING = "heading"
    SPEED = "speed"
    FREQUENCY = "frequency"
    SQUAWK = "squawk"
    RUNWAY = "runway"
    HOLD_SHORT = "hold_short"
    CROSSING = "crossing"
    TAKEOFF = "takeoff"
    LANDING = "landing"
    CLEARED_APPROACH = "cleared_approach"
    HOLD = "hold"
    ROUTE = "route"
    SID_STAR = "sid_star"
    ALTIMETER = "altimeter"


class ReadbackError(Enum):
    """Types of readback errors."""

    MISSING = "missing"  # Required item not read back
    INCORRECT = "incorrect"  # Wrong value read back
    PARTIAL = "partial"  # Partially correct
    TRANSPOSED = "transposed"  # Digits transposed
    CALLSIGN_WRONG = "callsign_wrong"  # Wrong callsign
    NO_READBACK = "no_readback"  # No response at all


class ReadbackStatus(Enum):
    """Status of readback validation."""

    PENDING = "pending"
    CORRECT = "correct"
    ERROR_DETECTED = "error_detected"
    ERROR_CORRECTED = "error_corrected"
    TIMEOUT = "timeout"


@dataclass
class ReadbackItem:
    """A single item that requires readback."""

    item_type: ReadbackItemType
    issued_value: str
    required: bool = True  # Some items are mandatory

    # Parsed value for comparison
    numeric_value: Optional[float] = None

    def __post_init__(self):
        """Parse numeric value if applicable."""
        if self.numeric_value is None:
            self.numeric_value = self._parse_numeric()

    def _parse_numeric(self) -> Optional[float]:
        """Extract numeric value from issued value."""
        # Extract numbers from string
        numbers = re.findall(r'\d+', self.issued_value)
        if numbers:
            try:
                return float(''.join(numbers))
            except ValueError:
                pass
        return None


@dataclass
class ReadbackRecord:
    """Record of a readback exchange."""

    record_id: str
    callsign: str
    timestamp: datetime

    # Clearance items
    items: list[ReadbackItem] = field(default_factory=list)

    # Response
    readback_received: bool = False
    readback_text: str = ""
    readback_time: Optional[datetime] = None

    # Validation
    status: ReadbackStatus = ReadbackStatus.PENDING
    errors: list[tuple[ReadbackItemType, ReadbackError, str]] = field(default_factory=list)

    # Controller action
    correction_issued: bool = False
    correction_text: str = ""

    @property
    def is_correct(self) -> bool:
        """Check if readback was correct."""
        return self.status == ReadbackStatus.CORRECT

    @property
    def has_errors(self) -> bool:
        """Check if errors were detected."""
        return len(self.errors) > 0

    @property
    def response_time_sec(self) -> Optional[float]:
        """Get response time in seconds."""
        if self.readback_time:
            return (self.readback_time - self.timestamp).total_seconds()
        return None


class ReadbackValidator:
    """Validates pilot readbacks of ATC clearances.

    Checks that mandatory items are read back correctly
    and detects common readback errors.
    """

    # Timeout for readback (seconds)
    READBACK_TIMEOUT_SEC = 30.0

    # Tolerance for numeric comparisons
    ALTITUDE_TOLERANCE = 100  # feet
    HEADING_TOLERANCE = 5  # degrees
    SPEED_TOLERANCE = 5  # knots

    def __init__(self):
        """Initialize readback validator."""
        self._records: dict[str, ReadbackRecord] = {}  # record_id -> record
        self._pending_by_callsign: dict[str, str] = {}  # callsign -> record_id
        self._record_counter = 0
        self._statistics = {
            "total_clearances": 0,
            "correct_readbacks": 0,
            "readback_errors": 0,
            "no_response": 0,
            "corrections_issued": 0,
        }

    def issue_clearance(
        self,
        callsign: str,
        items: list[ReadbackItem],
        timestamp: Optional[datetime] = None,
    ) -> ReadbackRecord:
        """Record a clearance requiring readback.

        Args:
            callsign: Aircraft callsign
            items: Items requiring readback
            timestamp: Time of clearance

        Returns:
            ReadbackRecord for tracking
        """
        if timestamp is None:
            timestamp = datetime.now()

        self._record_counter += 1
        record_id = f"RB{self._record_counter:06d}"

        record = ReadbackRecord(
            record_id=record_id,
            callsign=callsign,
            timestamp=timestamp,
            items=items,
        )

        self._records[record_id] = record
        self._pending_by_callsign[callsign] = record_id
        self._statistics["total_clearances"] += 1

        return record

    def process_readback(
        self,
        callsign: str,
        readback_text: str,
        timestamp: Optional[datetime] = None,
    ) -> Optional[ReadbackRecord]:
        """Process a pilot readback.

        Args:
            callsign: Aircraft callsign
            readback_text: Readback text
            timestamp: Time of readback

        Returns:
            Updated ReadbackRecord or None if no pending clearance
        """
        if timestamp is None:
            timestamp = datetime.now()

        record_id = self._pending_by_callsign.get(callsign)
        if record_id is None:
            return None

        record = self._records.get(record_id)
        if record is None:
            return None

        record.readback_received = True
        record.readback_text = readback_text
        record.readback_time = timestamp

        # Validate readback
        self._validate_readback(record, readback_text)

        # Update statistics
        if record.status == ReadbackStatus.CORRECT:
            self._statistics["correct_readbacks"] += 1
        elif record.has_errors:
            self._statistics["readback_errors"] += 1

        return record

    def _validate_readback(
        self,
        record: ReadbackRecord,
        readback_text: str
    ) -> None:
        """Validate readback against issued clearance.

        Args:
            record: Readback record
            readback_text: Pilot's readback text
        """
        readback_upper = readback_text.upper()
        errors: list[tuple[ReadbackItemType, ReadbackError, str]] = []

        for item in record.items:
            if not item.required:
                continue

            error = self._check_item(item, readback_upper)
            if error:
                errors.append((item.item_type, error, item.issued_value))

        record.errors = errors

        if not errors:
            record.status = ReadbackStatus.CORRECT
        else:
            record.status = ReadbackStatus.ERROR_DETECTED

    def _check_item(
        self,
        item: ReadbackItem,
        readback_text: str
    ) -> Optional[ReadbackError]:
        """Check if an item was read back correctly.

        Args:
            item: Item to check
            readback_text: Readback text (uppercase)

        Returns:
            ReadbackError if error detected, None if correct
        """
        issued = item.issued_value.upper()

        # Check if value appears in readback
        if issued in readback_text:
            return None  # Exact match

        # Type-specific checks
        if item.item_type == ReadbackItemType.ALTITUDE:
            return self._check_altitude(item, readback_text)
        elif item.item_type == ReadbackItemType.HEADING:
            return self._check_heading(item, readback_text)
        elif item.item_type == ReadbackItemType.FREQUENCY:
            return self._check_frequency(item, readback_text)
        elif item.item_type == ReadbackItemType.SQUAWK:
            return self._check_squawk(item, readback_text)
        elif item.item_type in (ReadbackItemType.RUNWAY, ReadbackItemType.HOLD_SHORT):
            return self._check_runway(item, readback_text)

        # Check for partial match
        if item.numeric_value is not None:
            # Look for the numeric portion
            issued_nums = re.findall(r'\d+', issued)
            for num in issued_nums:
                if num in readback_text:
                    return None  # Found the number

        return ReadbackError.MISSING

    def _check_altitude(
        self,
        item: ReadbackItem,
        readback_text: str
    ) -> Optional[ReadbackError]:
        """Check altitude readback."""
        if item.numeric_value is None:
            return ReadbackError.MISSING

        issued_alt = int(item.numeric_value)

        # Extract altitudes from readback
        # Handle "flight level" or "thousand"
        alt_patterns = [
            r'FLIGHT\s*LEVEL\s*(\d+)',
            r'(\d+)\s*THOUSAND',
            r'(\d+)\s*HUNDRED',
            r'(\d{4,5})',  # Bare numbers 4-5 digits
        ]

        for pattern in alt_patterns:
            match = re.search(pattern, readback_text)
            if match:
                readback_num = match.group(1)
                try:
                    readback_alt = int(readback_num)

                    # Handle flight level conversion
                    if 'FLIGHT LEVEL' in readback_text and readback_alt < 1000:
                        readback_alt *= 100

                    # Handle "thousand" conversion
                    if 'THOUSAND' in readback_text and readback_alt < 100:
                        readback_alt *= 1000

                    if abs(readback_alt - issued_alt) <= self.ALTITUDE_TOLERANCE:
                        return None

                    # Check for transposition
                    if self._is_transposed(str(issued_alt), str(readback_alt)):
                        return ReadbackError.TRANSPOSED

                    return ReadbackError.INCORRECT
                except ValueError:
                    continue

        return ReadbackError.MISSING

    def _check_heading(
        self,
        item: ReadbackItem,
        readback_text: str
    ) -> Optional[ReadbackError]:
        """Check heading readback."""
        if item.numeric_value is None:
            return ReadbackError.MISSING

        issued_hdg = int(item.numeric_value) % 360

        # Extract headings
        hdg_pattern = r'HEADING\s*(\d{1,3})'
        match = re.search(hdg_pattern, readback_text)

        if match:
            try:
                readback_hdg = int(match.group(1)) % 360
                if abs(readback_hdg - issued_hdg) <= self.HEADING_TOLERANCE:
                    return None
                if abs(readback_hdg - issued_hdg) == 180:
                    return ReadbackError.INCORRECT  # Opposite direction
                return ReadbackError.INCORRECT
            except ValueError:
                pass

        # Also check for bare 3-digit numbers
        bare_pattern = r'\b(\d{3})\b'
        matches = re.findall(bare_pattern, readback_text)
        for m in matches:
            try:
                val = int(m)
                if abs(val - issued_hdg) <= self.HEADING_TOLERANCE:
                    return None
            except ValueError:
                continue

        return ReadbackError.MISSING

    def _check_frequency(
        self,
        item: ReadbackItem,
        readback_text: str
    ) -> Optional[ReadbackError]:
        """Check frequency readback."""
        # Extract frequency from issued
        freq_match = re.search(r'(\d{3}\.\d{1,3})', item.issued_value)
        if not freq_match:
            return ReadbackError.MISSING

        issued_freq = freq_match.group(1)

        # Check if frequency appears in readback
        if issued_freq in readback_text:
            return None

        # Check with different decimal formats
        parts = issued_freq.split('.')
        if len(parts) == 2:
            alt_format = f"{parts[0]} POINT {parts[1]}"
            if alt_format in readback_text:
                return None

        return ReadbackError.INCORRECT

    def _check_squawk(
        self,
        item: ReadbackItem,
        readback_text: str
    ) -> Optional[ReadbackError]:
        """Check squawk readback."""
        squawk_match = re.search(r'(\d{4})', item.issued_value)
        if not squawk_match:
            return ReadbackError.MISSING

        issued_squawk = squawk_match.group(1)

        # Look for squawk in readback
        readback_squawk = re.search(r'SQUAWK\s*(\d{4})', readback_text)
        if readback_squawk:
            if readback_squawk.group(1) == issued_squawk:
                return None
            if self._is_transposed(issued_squawk, readback_squawk.group(1)):
                return ReadbackError.TRANSPOSED
            return ReadbackError.INCORRECT

        # Check for bare 4-digit number
        if issued_squawk in readback_text:
            return None

        return ReadbackError.MISSING

    def _check_runway(
        self,
        item: ReadbackItem,
        readback_text: str
    ) -> Optional[ReadbackError]:
        """Check runway readback."""
        # Extract runway from issued
        rwy_match = re.search(r'RUNWAY\s*(\d{1,2}[LRC]?)', item.issued_value, re.I)
        if not rwy_match:
            return ReadbackError.MISSING

        issued_rwy = rwy_match.group(1).upper()

        # Check for runway in readback
        if f"RUNWAY {issued_rwy}" in readback_text:
            return None
        if issued_rwy in readback_text:
            return None

        # Check for wrong runway (safety critical)
        any_rwy = re.search(r'RUNWAY\s*(\d{1,2}[LRC]?)', readback_text, re.I)
        if any_rwy:
            return ReadbackError.INCORRECT

        return ReadbackError.MISSING

    def _is_transposed(self, s1: str, s2: str) -> bool:
        """Check if two strings are transpositions of each other."""
        if len(s1) != len(s2):
            return False

        diffs = sum(1 for a, b in zip(s1, s2) if a != b)
        return diffs == 2 and sorted(s1) == sorted(s2)

    def issue_correction(
        self,
        record_id: str,
        correction_text: str
    ) -> bool:
        """Record that a correction was issued.

        Args:
            record_id: Record ID
            correction_text: Correction text

        Returns:
            True if successful
        """
        record = self._records.get(record_id)
        if record is None:
            return False

        record.correction_issued = True
        record.correction_text = correction_text
        record.status = ReadbackStatus.ERROR_CORRECTED
        self._statistics["corrections_issued"] += 1

        return True

    def check_timeouts(
        self,
        now: Optional[datetime] = None
    ) -> list[ReadbackRecord]:
        """Check for readback timeouts.

        Args:
            now: Current time

        Returns:
            List of timed-out records
        """
        if now is None:
            now = datetime.now()

        timed_out = []

        for callsign, record_id in list(self._pending_by_callsign.items()):
            record = self._records.get(record_id)
            if record is None:
                continue

            if record.status != ReadbackStatus.PENDING:
                del self._pending_by_callsign[callsign]
                continue

            age = (now - record.timestamp).total_seconds()
            if age > self.READBACK_TIMEOUT_SEC:
                record.status = ReadbackStatus.TIMEOUT
                record.errors.append((
                    ReadbackItemType.ALTITUDE,
                    ReadbackError.NO_READBACK,
                    "No readback received"
                ))
                self._statistics["no_response"] += 1
                timed_out.append(record)
                del self._pending_by_callsign[callsign]

        return timed_out

    def get_record(self, record_id: str) -> Optional[ReadbackRecord]:
        """Get readback record by ID.

        Args:
            record_id: Record ID

        Returns:
            Record if found
        """
        return self._records.get(record_id)

    def get_pending_for_callsign(self, callsign: str) -> Optional[ReadbackRecord]:
        """Get pending readback for callsign.

        Args:
            callsign: Aircraft callsign

        Returns:
            Pending record if exists
        """
        record_id = self._pending_by_callsign.get(callsign)
        if record_id:
            return self._records.get(record_id)
        return None

    def get_statistics(self) -> dict:
        """Get validation statistics.

        Returns:
            Dictionary with statistics
        """
        stats = self._statistics.copy()
        if stats["total_clearances"] > 0:
            stats["accuracy_rate"] = (
                stats["correct_readbacks"] / stats["total_clearances"]
            )
            stats["error_rate"] = (
                stats["readback_errors"] / stats["total_clearances"]
            )
        else:
            stats["accuracy_rate"] = 1.0
            stats["error_rate"] = 0.0
        return stats


# Factory functions

def create_readback_validator() -> ReadbackValidator:
    """Create a readback validator.

    Returns:
        Configured ReadbackValidator
    """
    return ReadbackValidator()


def create_altitude_item(altitude_ft: int, required: bool = True) -> ReadbackItem:
    """Create an altitude readback item.

    Args:
        altitude_ft: Altitude in feet
        required: Whether readback is required

    Returns:
        ReadbackItem for altitude
    """
    return ReadbackItem(
        item_type=ReadbackItemType.ALTITUDE,
        issued_value=f"{altitude_ft}",
        required=required,
        numeric_value=float(altitude_ft),
    )


def create_heading_item(heading_deg: int, required: bool = True) -> ReadbackItem:
    """Create a heading readback item.

    Args:
        heading_deg: Heading in degrees
        required: Whether readback is required

    Returns:
        ReadbackItem for heading
    """
    return ReadbackItem(
        item_type=ReadbackItemType.HEADING,
        issued_value=f"HEADING {heading_deg:03d}",
        required=required,
        numeric_value=float(heading_deg),
    )


def create_frequency_item(frequency_mhz: float, required: bool = True) -> ReadbackItem:
    """Create a frequency readback item.

    Args:
        frequency_mhz: Frequency in MHz
        required: Whether readback is required

    Returns:
        ReadbackItem for frequency
    """
    return ReadbackItem(
        item_type=ReadbackItemType.FREQUENCY,
        issued_value=f"{frequency_mhz:.3f}",
        required=required,
    )


def create_squawk_item(squawk: str, required: bool = True) -> ReadbackItem:
    """Create a squawk readback item.

    Args:
        squawk: Squawk code
        required: Whether readback is required

    Returns:
        ReadbackItem for squawk
    """
    return ReadbackItem(
        item_type=ReadbackItemType.SQUAWK,
        issued_value=squawk,
        required=required,
    )


def create_hold_short_item(runway: str) -> ReadbackItem:
    """Create a hold short readback item.

    Hold short instructions ALWAYS require readback.

    Args:
        runway: Runway identifier

    Returns:
        ReadbackItem for hold short
    """
    return ReadbackItem(
        item_type=ReadbackItemType.HOLD_SHORT,
        issued_value=f"HOLD SHORT RUNWAY {runway}",
        required=True,
    )
