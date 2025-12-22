"""
Core types for arrival and departure sequencing.

Contains base enums, dataclasses, and types used across the sequencing package.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum, auto
from typing import Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from atcsim.entities.aircraft import Aircraft, Position3D, AircraftCategory


logger = logging.getLogger(__name__)


class SequenceStatus(Enum):
    """Status of an aircraft in the sequence."""

    PENDING = auto()  # Not yet in sequence
    SEQUENCED = auto()  # Assigned a sequence position
    CLEARED = auto()  # Cleared for approach/departure
    EXECUTING = auto()  # On approach/departure roll
    COMPLETED = auto()  # Landed/airborne
    CANCELLED = auto()  # Removed from sequence
    HOLDING = auto()  # Holding in sequence


class SequencePriority(Enum):
    """Priority levels for sequencing."""

    EMERGENCY = 1
    MEDEVAC = 2
    MILITARY_PRIORITY = 3
    FUEL_CRITICAL = 4
    SCHEDULED = 5
    GENERAL_AVIATION = 6
    VFR = 7


class OperationType(Enum):
    """Type of runway operation."""
    ARRIVAL = auto()
    DEPARTURE = auto()


@dataclass
class SequenceEntry:
    """An entry in the arrival or departure sequence."""

    callsign: str
    aircraft: "Aircraft"
    status: SequenceStatus = SequenceStatus.PENDING

    # Sequence position
    sequence_number: int = 0

    # Timing
    estimated_time: Optional[datetime] = None  # ETA/ETD
    scheduled_time: Optional[datetime] = None  # STA/STD
    actual_time: Optional[datetime] = None  # ATA/ATD
    slot_time: Optional[datetime] = None  # Assigned slot

    # Phase 6: EDCT (Expected Departure Clearance Time) per FAA 7110.65 5-7
    edct: Optional[datetime] = None  # Explicit EDCT for compliance tracking

    # Runway assignment
    runway: Optional[str] = None

    # Spacing
    spacing_nm: float = 0.0  # Required spacing behind preceding
    spacing_sec: float = 0.0  # Required time spacing

    # Priority
    priority: SequencePriority = SequencePriority.SCHEDULED
    delay_minutes: float = 0.0

    # Preceding aircraft (for spacing)
    preceding_callsign: Optional[str] = None

    # Fix for holding
    holding_fix: Optional[str] = None
    holding_pattern_entries: int = 0

    # SID assignment (Phase 1: FAA 7110.65 3-3 compliance)
    sid_identifier: Optional[str] = None
    sid_transition: Optional[str] = None  # Runway or enroute transition
    initial_altitude: Optional[int] = None  # Climb-to altitude from SID
    departure_heading: Optional[float] = None  # Initial heading from SID

    def __lt__(self, other: "SequenceEntry") -> bool:
        """Compare for priority queue (lower = higher priority)."""
        if self.priority.value != other.priority.value:
            return self.priority.value < other.priority.value
        if self.estimated_time and other.estimated_time:
            return self.estimated_time < other.estimated_time
        return self.sequence_number < other.sequence_number


@dataclass
class RunwayCapacity:
    """Runway capacity configuration."""

    runway: str

    # Capacity rates (operations per hour)
    arrival_rate: int = 30
    departure_rate: int = 30
    combined_rate: int = 45  # Mixed operations

    # Spacing requirements (seconds)
    min_arrival_spacing_sec: float = 90.0
    min_departure_spacing_sec: float = 60.0
    arrival_departure_spacing_sec: float = 60.0  # Departure after arrival
    departure_arrival_spacing_sec: float = 90.0  # Arrival after departure

    # Current state
    last_arrival_time: Optional[datetime] = None
    last_departure_time: Optional[datetime] = None


@dataclass
class MeteringPoint:
    """A metering point for traffic flow management."""

    fix: str
    position: "Position3D"

    # Flow rate
    rate_per_hour: int = 20
    interval_seconds: float = 180.0  # 3 minutes

    # Current state
    sequence: list[str] = field(default_factory=list)
    last_crossing_time: Optional[datetime] = None


@dataclass
class SIDValidationResult:
    """Result of SID validation for departure."""

    valid: bool
    message: Optional[str] = None
    initial_altitude: Optional[int] = None
    departure_heading: Optional[float] = None
    transition_name: Optional[str] = None


@dataclass
class RunwayOccupancy:
    """
    Track runway occupancy per FAA 7110.65 3-10-3.

    Monitors when aircraft enter and exit the runway to ensure
    safe separation and detect extended occupancy situations.
    """

    callsign: str
    runway: str
    operation_type: OperationType
    entry_time: datetime
    exit_time: Optional[datetime] = None
    category: Optional["AircraftCategory"] = None

    # Expected occupancy times (seconds)
    EXPECTED_LANDING_ROLL_SEC: float = 45.0  # Average landing roll
    EXPECTED_TAKEOFF_ROLL_SEC: float = 30.0  # Average takeoff roll
    EXTENDED_OCCUPANCY_THRESHOLD: float = 90.0  # Alert if > 90 seconds

    @property
    def occupancy_seconds(self) -> float:
        """Calculate occupancy duration in seconds."""
        if self.exit_time:
            return (self.exit_time - self.entry_time).total_seconds()
        # If still on runway, calculate current occupancy
        return (datetime.now(timezone.utc) - self.entry_time).total_seconds()

    @property
    def is_extended(self) -> bool:
        """Check if occupancy exceeds threshold."""
        return self.occupancy_seconds > self.EXTENDED_OCCUPANCY_THRESHOLD

    @property
    def is_complete(self) -> bool:
        """Check if aircraft has exited runway."""
        return self.exit_time is not None

    def get_expected_occupancy(self) -> float:
        """Get expected occupancy time based on operation type."""
        if self.operation_type == OperationType.ARRIVAL:
            return self.EXPECTED_LANDING_ROLL_SEC
        return self.EXPECTED_TAKEOFF_ROLL_SEC


@dataclass
class RunwayClosure:
    """
    Runway closure record per FAA 7110.65 3-3-1.

    Tracks when a runway is closed and ensures NOTAMs are issued.
    """

    runway: str
    closed_time: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    notam_issued: bool = True
    reason: str = ""
    closed_by: str = ""
    expected_reopen: Optional[datetime] = None


@dataclass
class LAHSOResult:
    """
    Land And Hold Short Operations result per FAA 7110.65 3-11.

    LAHSO requires pilot acceptance and adequate landing distance.
    """

    callsign: str
    landing_runway: str
    hold_short_of: str
    requires_acceptance: bool = True
    available_distance_ft: float = 0.0
    pilot_accepted: bool = False
    clearance_issued: str = ""
