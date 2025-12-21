"""Arrival management and sequencing.

Implements arrival flow management including:
- Time-Based Flow Management (TBFM)
- Expected Approach Time (EAT) assignment
- Arrival sequencing and spacing
- Meter fix scheduling

References:
- FAA Order 7110.65 Chapter 7: Arrival Procedures
- FAA TBFM (Time-Based Flow Management) procedures
- ICAO Doc 4444: PANS-ATM arrival procedures
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum, auto
from typing import Optional
from uuid import uuid4
import heapq


class SequencingMethod(Enum):
    """Method for sequencing arrivals."""

    FCFS = auto()  # First Come First Served
    SCHEDULED = auto()  # Based on scheduled arrival time
    TBFM = auto()  # Time-Based Flow Management
    MANUAL = auto()  # Manual controller assignment


class ArrivalPriority(Enum):
    """Priority level for arrival sequencing."""

    EMERGENCY = 0  # Highest - declared emergency
    FUEL_CRITICAL = 1  # Fuel emergency
    MEDICAL = 2  # Medical emergency on board
    MINIMUM_FUEL = 3  # Minimum fuel advisory
    VIP = 4  # VIP movement
    NORMAL = 5  # Standard priority
    LOW = 6  # Low priority (training, etc.)


class ArrivalStatus(Enum):
    """Status of arrival in the sequence."""

    ENROUTE = auto()  # Not yet at meter fix
    METERING = auto()  # At or approaching meter fix
    SEQUENCED = auto()  # Assigned sequence position
    VECTORING = auto()  # Being vectored to final
    ESTABLISHED = auto()  # On final approach
    LANDED = auto()  # Landed and cleared runway
    CANCELLED = auto()  # Arrival cancelled/diverted


@dataclass
class MeterFix:
    """A metering fix for arrival management.

    Meter fixes are points where arrival flow is measured
    and controlled for spacing.
    """

    id: str
    name: str  # Fix identifier (e.g., "CAMRN", "PANZE")
    latitude: float = 0.0
    longitude: float = 0.0

    # Distance from runway threshold (nm)
    distance_to_runway_nm: float = 30.0

    # Typical time from fix to runway (minutes)
    typical_time_to_runway_min: float = 10.0

    # Configured spacing at this fix (seconds)
    required_spacing_sec: float = 90.0

    # Associated runway(s)
    runways: list[str] = field(default_factory=list)


@dataclass
class ArrivalSlot:
    """An arrival slot in the sequence.

    Represents one aircraft's position in the arrival stream
    with assigned times and spacing requirements.
    """

    id: str = field(default_factory=lambda: str(uuid4()))

    # Flight identification
    callsign: str = ""
    aircraft_type: str = ""
    origin: str = ""
    destination: str = ""

    # Scheduling
    scheduled_arrival: Optional[datetime] = None
    estimated_arrival: Optional[datetime] = None

    # Assigned times (TBFM)
    sta: Optional[datetime] = None  # Scheduled Time of Arrival (at runway)
    eat: Optional[datetime] = None  # Expected Approach Time
    meter_fix_time: Optional[datetime] = None  # Time at meter fix

    # Sequence information
    sequence_number: int = 0
    runway: str = ""
    meter_fix: str = ""

    # Priority
    priority: ArrivalPriority = ArrivalPriority.NORMAL

    # Status
    status: ArrivalStatus = ArrivalStatus.ENROUTE

    # Spacing
    preceding_aircraft: Optional[str] = None
    required_spacing_sec: float = 90.0
    actual_spacing_sec: float = 0.0

    # Wake turbulence
    wake_category: str = "L"  # S=Super, H=Heavy, L=Large, S=Small

    # Tracking
    distance_to_runway_nm: float = 0.0
    ground_speed_kt: float = 0.0

    # Delay
    delay_minutes: float = 0.0
    delay_absorbed: float = 0.0  # Delay already absorbed via path stretching

    @property
    def time_to_runway_min(self) -> float:
        """Estimate time to runway in minutes."""
        if self.ground_speed_kt > 0:
            return (self.distance_to_runway_nm / self.ground_speed_kt) * 60
        return 0.0

    def is_on_time(self, tolerance_sec: float = 60.0) -> bool:
        """Check if arrival is on schedule."""
        if not self.eat or not self.estimated_arrival:
            return True
        diff = abs((self.estimated_arrival - self.eat).total_seconds())
        return diff <= tolerance_sec


# Wake turbulence spacing requirements (seconds)
# [leader category][follower category]
WAKE_SPACING_MATRIX: dict[str, dict[str, float]] = {
    "J": {"J": 120, "H": 180, "L": 240, "S": 300},  # Super leader
    "H": {"J": 90, "H": 120, "L": 150, "S": 180},   # Heavy leader
    "L": {"J": 60, "H": 90, "L": 90, "S": 120},     # Large leader
    "S": {"J": 60, "H": 60, "L": 60, "S": 60},      # Small leader
}

# Default spacing if not in matrix
DEFAULT_SPACING_SEC = 90.0


def get_wake_spacing(leader_category: str, follower_category: str) -> float:
    """Get required wake spacing between aircraft.

    Args:
        leader_category: Wake category of leading aircraft
        follower_category: Wake category of following aircraft

    Returns:
        Required spacing in seconds
    """
    return WAKE_SPACING_MATRIX.get(
        leader_category, {}
    ).get(follower_category, DEFAULT_SPACING_SEC)


@dataclass
class ArrivalStream:
    """An arrival stream for a runway or airport.

    Manages the sequence of arrivals and applies TBFM
    scheduling and spacing.
    """

    id: str = field(default_factory=lambda: str(uuid4()))

    # Configuration
    airport: str = ""
    runway: str = ""
    meter_fix: Optional[MeterFix] = None

    # Capacity
    acceptance_rate: int = 30  # Arrivals per hour
    minimum_spacing_sec: float = 60.0  # Minimum spacing

    # Slots in sequence (by sequence number)
    slots: dict[str, ArrivalSlot] = field(default_factory=dict)

    # Sequence order (list of callsigns)
    sequence: list[str] = field(default_factory=list)

    # Scheduling method
    method: SequencingMethod = SequencingMethod.TBFM

    # Statistics
    total_arrivals: int = 0
    total_delay_minutes: float = 0.0
    average_delay_minutes: float = 0.0

    def add_arrival(self, slot: ArrivalSlot) -> int:
        """Add an arrival to the stream.

        Args:
            slot: ArrivalSlot to add

        Returns:
            Assigned sequence number
        """
        slot.runway = self.runway
        if self.meter_fix:
            slot.meter_fix = self.meter_fix.name

        # Assign sequence number
        slot.sequence_number = len(self.sequence) + 1

        # Calculate spacing and EAT
        self._calculate_eat(slot)

        # Add to collections
        self.slots[slot.callsign] = slot
        self.sequence.append(slot.callsign)

        return slot.sequence_number

    def _calculate_eat(self, slot: ArrivalSlot) -> None:
        """Calculate Expected Approach Time for a slot.

        Uses preceding aircraft for spacing calculation.
        """
        if not self.sequence:
            # First arrival - use scheduled or estimated time
            slot.eat = slot.estimated_arrival or slot.scheduled_arrival
            slot.sta = slot.eat
            return

        # Get preceding aircraft
        preceding_callsign = self.sequence[-1]
        preceding = self.slots.get(preceding_callsign)

        if preceding and preceding.eat:
            # Calculate required spacing
            spacing = get_wake_spacing(
                preceding.wake_category,
                slot.wake_category
            )
            spacing = max(spacing, self.minimum_spacing_sec)

            slot.required_spacing_sec = spacing
            slot.preceding_aircraft = preceding_callsign

            # Calculate EAT based on preceding + spacing
            spacing_delta = timedelta(seconds=spacing)
            slot.eat = preceding.eat + spacing_delta
            slot.sta = slot.eat

            # Calculate delay if later than estimated
            if slot.estimated_arrival:
                if slot.eat > slot.estimated_arrival:
                    slot.delay_minutes = (
                        slot.eat - slot.estimated_arrival
                    ).total_seconds() / 60.0

    def resequence(self, callsign: str, new_position: int) -> bool:
        """Move an aircraft to a new sequence position.

        Args:
            callsign: Aircraft to resequence
            new_position: New sequence position (1-based)

        Returns:
            True if resequencing successful
        """
        if callsign not in self.sequence:
            return False

        if new_position < 1 or new_position > len(self.sequence):
            return False

        # Remove from current position
        self.sequence.remove(callsign)

        # Insert at new position
        self.sequence.insert(new_position - 1, callsign)

        # Recalculate EATs for affected aircraft
        self._recalculate_eats_from(new_position - 1)

        return True

    def _recalculate_eats_from(self, start_index: int) -> None:
        """Recalculate EATs from a given position onward."""
        for i in range(start_index, len(self.sequence)):
            callsign = self.sequence[i]
            slot = self.slots.get(callsign)
            if not slot:
                continue

            slot.sequence_number = i + 1

            if i == 0:
                # First in sequence
                slot.eat = slot.estimated_arrival or slot.scheduled_arrival
                slot.sta = slot.eat
                slot.preceding_aircraft = None
            else:
                # Get preceding
                preceding_cs = self.sequence[i - 1]
                preceding = self.slots.get(preceding_cs)
                if preceding and preceding.eat:
                    spacing = get_wake_spacing(
                        preceding.wake_category,
                        slot.wake_category
                    )
                    spacing = max(spacing, self.minimum_spacing_sec)
                    slot.required_spacing_sec = spacing
                    slot.preceding_aircraft = preceding_cs
                    slot.eat = preceding.eat + timedelta(seconds=spacing)
                    slot.sta = slot.eat

    def remove_arrival(self, callsign: str) -> Optional[ArrivalSlot]:
        """Remove an arrival from the stream.

        Args:
            callsign: Aircraft to remove

        Returns:
            Removed slot, or None if not found
        """
        if callsign not in self.slots:
            return None

        slot = self.slots.pop(callsign)

        if callsign in self.sequence:
            idx = self.sequence.index(callsign)
            self.sequence.remove(callsign)
            self._recalculate_eats_from(idx)

        return slot

    def get_sequence_position(self, callsign: str) -> int:
        """Get current sequence position for an aircraft.

        Args:
            callsign: Aircraft callsign

        Returns:
            1-based position, or 0 if not found
        """
        if callsign in self.sequence:
            return self.sequence.index(callsign) + 1
        return 0

    def get_eat(self, callsign: str) -> Optional[datetime]:
        """Get Expected Approach Time for an aircraft.

        Args:
            callsign: Aircraft callsign

        Returns:
            EAT datetime, or None if not found
        """
        slot = self.slots.get(callsign)
        return slot.eat if slot else None

    def update_estimate(
        self,
        callsign: str,
        new_estimate: datetime,
        distance_nm: float = 0.0,
        ground_speed_kt: float = 0.0
    ) -> None:
        """Update estimated arrival time for an aircraft.

        Args:
            callsign: Aircraft callsign
            new_estimate: New estimated arrival time
            distance_nm: Distance to runway
            ground_speed_kt: Current ground speed
        """
        slot = self.slots.get(callsign)
        if not slot:
            return

        slot.estimated_arrival = new_estimate
        slot.distance_to_runway_nm = distance_nm
        slot.ground_speed_kt = ground_speed_kt

        # Update status based on distance
        if distance_nm > 50:
            slot.status = ArrivalStatus.ENROUTE
        elif distance_nm > 20:
            slot.status = ArrivalStatus.METERING
        elif distance_nm > 5:
            slot.status = ArrivalStatus.VECTORING
        else:
            slot.status = ArrivalStatus.ESTABLISHED

    def mark_landed(self, callsign: str, landing_time: datetime) -> None:
        """Mark an aircraft as landed.

        Args:
            callsign: Aircraft callsign
            landing_time: Actual landing time
        """
        slot = self.slots.get(callsign)
        if slot:
            slot.status = ArrivalStatus.LANDED
            self.total_arrivals += 1
            self.total_delay_minutes += slot.delay_minutes
            self.average_delay_minutes = (
                self.total_delay_minutes / self.total_arrivals
            )

    def get_current_flow_rate(self) -> float:
        """Calculate current arrival rate per hour.

        Returns:
            Arrivals per hour based on recent spacing
        """
        if len(self.sequence) < 2:
            return self.acceptance_rate

        # Calculate based on last few spacings
        recent_spacings = []
        for i in range(max(0, len(self.sequence) - 5), len(self.sequence)):
            slot = self.slots.get(self.sequence[i])
            if slot and slot.actual_spacing_sec > 0:
                recent_spacings.append(slot.actual_spacing_sec)

        if not recent_spacings:
            return self.acceptance_rate

        avg_spacing = sum(recent_spacings) / len(recent_spacings)
        if avg_spacing > 0:
            return 3600 / avg_spacing

        return self.acceptance_rate


class ArrivalManager:
    """Manages arrival flow for an airport.

    Coordinates multiple arrival streams and applies
    TBFM scheduling across all runways.
    """

    def __init__(self, airport: str):
        """Initialize arrival manager.

        Args:
            airport: ICAO airport code
        """
        self.airport = airport

        # Arrival streams by runway
        self.streams: dict[str, ArrivalStream] = {}

        # Master sequence across all runways
        self.master_sequence: list[str] = []

        # Meter fixes
        self.meter_fixes: dict[str, MeterFix] = {}

        # Airport acceptance rate (AAR)
        self.aar: int = 60  # Arrivals per hour

        # Current rate reduction (0-100%)
        self.rate_reduction_percent: float = 0.0

        # Active holds
        self.holds: dict[str, datetime] = {}  # callsign -> expected release

    def add_runway_stream(
        self,
        runway: str,
        meter_fix: Optional[MeterFix] = None,
        acceptance_rate: int = 30
    ) -> ArrivalStream:
        """Add an arrival stream for a runway.

        Args:
            runway: Runway identifier
            meter_fix: Associated meter fix
            acceptance_rate: Arrivals per hour for this runway

        Returns:
            Created ArrivalStream
        """
        stream = ArrivalStream(
            airport=self.airport,
            runway=runway,
            meter_fix=meter_fix,
            acceptance_rate=acceptance_rate
        )

        self.streams[runway] = stream

        if meter_fix:
            self.meter_fixes[meter_fix.name] = meter_fix

        return stream

    def add_arrival(
        self,
        callsign: str,
        aircraft_type: str,
        origin: str,
        runway: str,
        estimated_arrival: datetime,
        wake_category: str = "L",
        priority: ArrivalPriority = ArrivalPriority.NORMAL
    ) -> Optional[ArrivalSlot]:
        """Add an arrival to the system.

        Args:
            callsign: Aircraft callsign
            aircraft_type: ICAO aircraft type
            origin: Origin airport
            runway: Assigned arrival runway
            estimated_arrival: Estimated arrival time
            wake_category: Wake turbulence category
            priority: Arrival priority

        Returns:
            Created ArrivalSlot, or None if runway not configured
        """
        stream = self.streams.get(runway)
        if not stream:
            return None

        slot = ArrivalSlot(
            callsign=callsign,
            aircraft_type=aircraft_type,
            origin=origin,
            destination=self.airport,
            estimated_arrival=estimated_arrival,
            wake_category=wake_category,
            priority=priority
        )

        stream.add_arrival(slot)
        self.master_sequence.append(callsign)

        return slot

    def get_eat(self, callsign: str) -> Optional[datetime]:
        """Get Expected Approach Time for an aircraft.

        Args:
            callsign: Aircraft callsign

        Returns:
            EAT datetime
        """
        for stream in self.streams.values():
            eat = stream.get_eat(callsign)
            if eat:
                return eat
        return None

    def get_sequence_info(self, callsign: str) -> Optional[dict]:
        """Get sequence information for an aircraft.

        Args:
            callsign: Aircraft callsign

        Returns:
            Dict with sequence details
        """
        for stream in self.streams.values():
            slot = stream.slots.get(callsign)
            if slot:
                return {
                    "callsign": callsign,
                    "runway": stream.runway,
                    "sequence_number": slot.sequence_number,
                    "eat": slot.eat,
                    "sta": slot.sta,
                    "delay_minutes": slot.delay_minutes,
                    "preceding": slot.preceding_aircraft,
                    "spacing_sec": slot.required_spacing_sec,
                    "status": slot.status.name
                }
        return None

    def assign_hold(
        self,
        callsign: str,
        expected_release: datetime
    ) -> str:
        """Assign holding for an aircraft.

        Args:
            callsign: Aircraft callsign
            expected_release: Expected approach time

        Returns:
            Holding instruction
        """
        self.holds[callsign] = expected_release

        # Update slot status
        for stream in self.streams.values():
            slot = stream.slots.get(callsign)
            if slot:
                slot.status = ArrivalStatus.METERING
                slot.eat = expected_release

        delay_min = (expected_release - datetime.now()).total_seconds() / 60
        return (
            f"Hold as published, expect approach at "
            f"{expected_release.strftime('%H%M')}, "
            f"delay {delay_min:.0f} minutes"
        )

    def release_from_hold(self, callsign: str) -> bool:
        """Release an aircraft from holding.

        Args:
            callsign: Aircraft callsign

        Returns:
            True if released
        """
        if callsign in self.holds:
            del self.holds[callsign]

            for stream in self.streams.values():
                slot = stream.slots.get(callsign)
                if slot:
                    slot.status = ArrivalStatus.VECTORING

            return True
        return False

    def set_rate_reduction(self, percent: float) -> None:
        """Set airport-wide rate reduction.

        Args:
            percent: Reduction percentage (0-100)
        """
        self.rate_reduction_percent = min(100, max(0, percent))

        # Adjust stream acceptance rates
        for stream in self.streams.values():
            base_rate = stream.acceptance_rate
            stream.acceptance_rate = int(
                base_rate * (1 - self.rate_reduction_percent / 100)
            )

    def get_arrival_count(self, last_minutes: int = 60) -> int:
        """Get number of arrivals in a time window.

        Args:
            last_minutes: Time window in minutes

        Returns:
            Count of arrivals
        """
        return sum(stream.total_arrivals for stream in self.streams.values())

    def get_current_aar(self) -> int:
        """Get current effective airport acceptance rate.

        Returns:
            Effective AAR
        """
        return int(self.aar * (1 - self.rate_reduction_percent / 100))

    def get_status(self) -> dict:
        """Get arrival manager status.

        Returns:
            Status dictionary
        """
        total_pending = sum(len(s.sequence) for s in self.streams.values())
        avg_delay = (
            sum(s.average_delay_minutes for s in self.streams.values())
            / max(1, len(self.streams))
        )

        return {
            "airport": self.airport,
            "aar": self.get_current_aar(),
            "rate_reduction_percent": self.rate_reduction_percent,
            "pending_arrivals": total_pending,
            "aircraft_holding": len(self.holds),
            "average_delay_minutes": avg_delay,
            "runways": list(self.streams.keys()),
            "meter_fixes": list(self.meter_fixes.keys())
        }


def create_arrival_manager(airport: str) -> ArrivalManager:
    """Factory function to create an arrival manager.

    Args:
        airport: ICAO airport code

    Returns:
        Configured ArrivalManager
    """
    return ArrivalManager(airport)


def create_meter_fix(
    name: str,
    distance_nm: float = 30.0,
    time_to_runway_min: float = 10.0
) -> MeterFix:
    """Create a meter fix configuration.

    Args:
        name: Fix identifier
        distance_nm: Distance from runway
        time_to_runway_min: Typical time to runway

    Returns:
        MeterFix instance
    """
    return MeterFix(
        id=name,
        name=name,
        distance_to_runway_nm=distance_nm,
        typical_time_to_runway_min=time_to_runway_min
    )
