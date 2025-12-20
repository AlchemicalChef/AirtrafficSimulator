"""
Arrival and departure sequencing.

Manages the sequence of aircraft for runway operations,
including arrival metering, departure release, and flow control.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum, auto
from typing import Optional, Callable
from collections import deque
import heapq

from atcsim.entities.aircraft import Aircraft, Position3D, FlightPhase, AircraftCategory
from atcsim.atc.separation import (
    SeparationManager,
    WAKE_SEPARATION_MATRIX,
    WAKE_DEPARTURE_INTERVALS,
)
from atcsim.navigation.procedures.core import SID, ProcedureTransition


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


@dataclass
class SequenceEntry:
    """An entry in the arrival or departure sequence."""

    callsign: str
    aircraft: Aircraft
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
    position: Position3D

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


class OperationType(Enum):
    """Type of runway operation."""
    ARRIVAL = auto()
    DEPARTURE = auto()


@dataclass
class RunwayOperation:
    """
    Record of a runway operation for departure-arrival coordination.

    Per FAA 7110.65 3-8-8, tracks operations for proper separation.
    """

    callsign: str
    operation_type: OperationType
    runway: str
    time: datetime
    category: AircraftCategory


@dataclass
class MixedModeCoordinator:
    """
    Coordinates departures and arrivals on same/intersecting runways.

    Per FAA 7110.65 3-8-8, ensures proper separation between
    departure releases and arrivals:
    - Departure after arrival: minimum 60 seconds
    - Arrival after departure: minimum 90 seconds
    - Wake turbulence intervals apply additionally
    """

    # Runway capacity configurations
    runway_capacity: dict[str, RunwayCapacity] = field(default_factory=dict)

    # Intersecting runway relationships (e.g., "13L": {"31L", "31R"})
    intersecting_runways: dict[str, set[str]] = field(default_factory=dict)

    # Recent operations for spacing calculation
    recent_operations: list[RunwayOperation] = field(default_factory=list)

    # Maximum operations to keep in history
    max_history: int = 50

    # Separation intervals (seconds)
    DEP_AFTER_ARR_INTERVAL: float = 60.0  # Departure after arrival
    ARR_AFTER_DEP_INTERVAL: float = 90.0  # Arrival after departure
    INTERSECTING_INTERVAL: float = 75.0   # Operations on intersecting runways

    def configure_intersecting_runways(
        self, relationships: dict[str, set[str]]
    ) -> None:
        """
        Configure intersecting runway relationships.

        Args:
            relationships: Dict mapping runway to set of intersecting runways
        """
        self.intersecting_runways = relationships
        logger.info(f"Configured intersecting runways: {relationships}")

    def record_operation(
        self,
        callsign: str,
        operation_type: OperationType,
        runway: str,
        category: AircraftCategory,
        time: Optional[datetime] = None,
    ) -> RunwayOperation:
        """
        Record a runway operation.

        Args:
            callsign: Aircraft callsign
            operation_type: ARRIVAL or DEPARTURE
            runway: Runway identifier
            category: Aircraft wake category
            time: Operation time (defaults to now)

        Returns:
            RunwayOperation record
        """
        op_time = time or datetime.now(timezone.utc)
        operation = RunwayOperation(
            callsign=callsign,
            operation_type=operation_type,
            runway=runway,
            time=op_time,
            category=category,
        )

        self.recent_operations.append(operation)

        # Trim history if needed
        if len(self.recent_operations) > self.max_history:
            self.recent_operations = self.recent_operations[-self.max_history:]

        logger.debug(
            f"Recorded {operation_type.name} {callsign} runway {runway}"
        )
        return operation

    def can_release_departure(
        self,
        runway: str,
        category: AircraftCategory,
        now: Optional[datetime] = None,
        pending_arrivals: Optional[list[tuple[str, datetime, AircraftCategory]]] = None,
    ) -> tuple[bool, Optional[str], Optional[timedelta]]:
        """
        Check if a departure can be released per 7110.65 3-8-8.

        Args:
            runway: Departure runway
            category: Departing aircraft category
            now: Current time (defaults to utcnow)
            pending_arrivals: List of (callsign, eta, category) for pending arrivals

        Returns:
            Tuple of (can_release, reason_if_blocked, delay_required)
        """
        current_time = now or datetime.now(timezone.utc)

        # Check same runway operations
        last_same_runway = self._get_last_operation(runway)
        if last_same_runway:
            if last_same_runway.operation_type == OperationType.ARRIVAL:
                elapsed = (current_time - last_same_runway.time).total_seconds()
                if elapsed < self.DEP_AFTER_ARR_INTERVAL:
                    delay = timedelta(seconds=self.DEP_AFTER_ARR_INTERVAL - elapsed)
                    return False, f"Spacing after arrival {last_same_runway.callsign}", delay

        # Check intersecting runway operations
        intersecting = self.intersecting_runways.get(runway, set())
        for int_rwy in intersecting:
            last_int_op = self._get_last_operation(int_rwy)
            if last_int_op:
                elapsed = (current_time - last_int_op.time).total_seconds()
                if elapsed < self.INTERSECTING_INTERVAL:
                    delay = timedelta(seconds=self.INTERSECTING_INTERVAL - elapsed)
                    return (
                        False,
                        f"Intersecting runway {int_rwy} operation",
                        delay,
                    )

        # Check pending arrivals
        if pending_arrivals:
            for arr_callsign, arr_eta, arr_category in pending_arrivals:
                time_to_arrival = (arr_eta - current_time).total_seconds()
                # If arrival is imminent (within 90 seconds), block departure
                if 0 < time_to_arrival < self.ARR_AFTER_DEP_INTERVAL:
                    return (
                        False,
                        f"Pending arrival {arr_callsign} at {arr_eta}",
                        timedelta(seconds=time_to_arrival + 30),
                    )

        return True, None, None

    def can_clear_arrival(
        self,
        runway: str,
        category: AircraftCategory,
        now: Optional[datetime] = None,
    ) -> tuple[bool, Optional[str], Optional[timedelta]]:
        """
        Check if an arrival can proceed per 7110.65 3-8-8.

        Args:
            runway: Arrival runway
            category: Arriving aircraft category
            now: Current time

        Returns:
            Tuple of (can_clear, reason_if_blocked, delay_required)
        """
        current_time = now or datetime.now(timezone.utc)

        # Check same runway operations
        last_same_runway = self._get_last_operation(runway)
        if last_same_runway:
            if last_same_runway.operation_type == OperationType.DEPARTURE:
                elapsed = (current_time - last_same_runway.time).total_seconds()
                if elapsed < self.ARR_AFTER_DEP_INTERVAL:
                    delay = timedelta(seconds=self.ARR_AFTER_DEP_INTERVAL - elapsed)
                    return (
                        False,
                        f"Spacing after departure {last_same_runway.callsign}",
                        delay,
                    )

        # Check intersecting runways
        intersecting = self.intersecting_runways.get(runway, set())
        for int_rwy in intersecting:
            last_int_op = self._get_last_operation(int_rwy)
            if last_int_op:
                elapsed = (current_time - last_int_op.time).total_seconds()
                if elapsed < self.INTERSECTING_INTERVAL:
                    delay = timedelta(seconds=self.INTERSECTING_INTERVAL - elapsed)
                    return (
                        False,
                        f"Intersecting runway {int_rwy} operation",
                        delay,
                    )

        return True, None, None

    def _get_last_operation(
        self, runway: str, op_type: Optional[OperationType] = None
    ) -> Optional[RunwayOperation]:
        """Get the most recent operation on a runway."""
        for op in reversed(self.recent_operations):
            if op.runway == runway:
                if op_type is None or op.operation_type == op_type:
                    return op
        return None

    def get_statistics(self) -> dict:
        """Get mixed-mode coordinator statistics."""
        arrivals = sum(
            1 for op in self.recent_operations
            if op.operation_type == OperationType.ARRIVAL
        )
        departures = sum(
            1 for op in self.recent_operations
            if op.operation_type == OperationType.DEPARTURE
        )
        return {
            "total_operations": len(self.recent_operations),
            "arrivals": arrivals,
            "departures": departures,
            "intersecting_runway_pairs": len(self.intersecting_runways),
        }


# Common intersecting runway configurations per airport
INTERSECTING_RUNWAYS_KJFK = {
    "13L": {"31L", "31R"},
    "13R": {"31L", "31R"},
    "31L": {"13L", "13R", "04L"},
    "31R": {"13L", "13R"},
    "22L": {"04L", "04R"},
    "22R": {"04L", "04R"},
    "04L": {"22L", "22R", "31L"},
    "04R": {"22L", "22R"},
}

INTERSECTING_RUNWAYS_KEWR = {
    "04L": {"22L", "22R", "11", "29"},
    "04R": {"22L", "22R", "11", "29"},
    "22L": {"04L", "04R", "11", "29"},
    "22R": {"04L", "04R", "11", "29"},
    "11": {"04L", "04R", "22L", "22R"},
    "29": {"04L", "04R", "22L", "22R"},
}

INTERSECTING_RUNWAYS_KLGA = {
    "04": {"31", "13", "22"},
    "22": {"04", "31", "13"},
    "13": {"04", "22", "31"},
    "31": {"04", "22", "13"},
}


@dataclass
class DepartureMeteringPoint:
    """
    Departure metering point for MIT/MINIT restrictions.

    Per FAA 7110.65 5-4, implements miles-in-trail and minutes-in-trail
    restrictions at departure fixes to manage traffic flow.
    """

    fix: str  # Departure fix identifier (e.g., "MERIT", "GAYEL")

    # Rate restriction
    rate_per_hour: int = 30  # Maximum departures per hour through this fix

    # Spacing restrictions (MIT/MINIT)
    miles_in_trail: Optional[float] = None  # Required MIT spacing in nm
    minutes_in_trail: Optional[float] = None  # Required MINIT spacing

    # Applicable destinations (empty = all destinations)
    destinations: set[str] = field(default_factory=set)

    # SIDs that use this fix (for filtering)
    applicable_sids: set[str] = field(default_factory=set)

    # Last release tracking
    last_release_time: Optional[datetime] = None
    last_release_callsign: Optional[str] = None

    # Restriction status
    active: bool = True

    def get_interval_seconds(self) -> float:
        """Calculate required interval between departures."""
        if self.minutes_in_trail:
            return self.minutes_in_trail * 60

        # Calculate from rate
        if self.rate_per_hour > 0:
            return 3600 / self.rate_per_hour

        return 0.0

    def can_release(self, now: datetime) -> tuple[bool, Optional[timedelta]]:
        """
        Check if a departure can be released through this metering point.

        Args:
            now: Current time

        Returns:
            Tuple of (can_release, delay_required if not)
        """
        if not self.active:
            return True, None

        if not self.last_release_time:
            return True, None

        interval = self.get_interval_seconds()
        if interval <= 0:
            return True, None

        elapsed = (now - self.last_release_time).total_seconds()
        if elapsed >= interval:
            return True, None

        delay = timedelta(seconds=interval - elapsed)
        return False, delay

    def record_release(self, callsign: str, release_time: datetime) -> None:
        """Record a departure release through this metering point."""
        self.last_release_time = release_time
        self.last_release_callsign = callsign

    def __repr__(self) -> str:
        restriction = ""
        if self.minutes_in_trail:
            restriction = f" MINIT {self.minutes_in_trail}"
        elif self.miles_in_trail:
            restriction = f" MIT {self.miles_in_trail}"
        else:
            restriction = f" {self.rate_per_hour}/hr"
        return f"DepartureMeteringPoint({self.fix}{restriction})"


@dataclass
class SIDValidator:
    """
    Validates SID assignments for departures per FAA 7110.65 3-3.

    Ensures departures have valid SID assignments before release,
    validates runway transitions, and provides initial climb parameters.
    """

    available_sids: dict[str, SID] = field(default_factory=dict)

    def validate_sid_for_departure(
        self,
        aircraft: Aircraft,
        runway: str,
        sid_identifier: str,
        airport_icao: Optional[str] = None,
    ) -> SIDValidationResult:
        """
        Validate a SID assignment for a departure.

        Per FAA 7110.65 3-3, departures must have valid procedure assignments.

        Args:
            aircraft: The departing aircraft
            runway: Assigned departure runway
            sid_identifier: Requested SID identifier
            airport_icao: Departure airport ICAO (optional, for validation)

        Returns:
            SIDValidationResult with validation status and parameters
        """
        # Check if SID exists
        sid = self.available_sids.get(sid_identifier)
        if not sid:
            return SIDValidationResult(
                valid=False,
                message=f"SID {sid_identifier} not found in procedure database",
            )

        # Check if SID is for the correct airport (if airport provided)
        if airport_icao and sid.airport_icao != airport_icao:
            return SIDValidationResult(
                valid=False,
                message=f"SID {sid_identifier} is for {sid.airport_icao}, "
                f"not {airport_icao}",
            )

        # Check if runway transition exists
        runway_trans = sid.get_transition(runway)
        if not runway_trans:
            available_runways = [t.name for t in sid.get_runway_transitions()]
            return SIDValidationResult(
                valid=False,
                message=f"SID {sid_identifier} has no transition for runway {runway}. "
                f"Available: {available_runways}",
            )

        # Get initial altitude and heading from runway transition
        initial_alt = self.get_initial_altitude(sid, runway)
        dep_heading = self.get_departure_heading(sid, runway)

        return SIDValidationResult(
            valid=True,
            message=None,
            initial_altitude=initial_alt,
            departure_heading=dep_heading,
            transition_name=runway,
        )

    def get_initial_altitude(self, sid: SID, runway: str) -> Optional[int]:
        """
        Get the initial climb altitude from a SID runway transition.

        Args:
            sid: The SID procedure
            runway: The runway transition name

        Returns:
            Initial altitude constraint in feet, or None
        """
        trans = sid.get_transition(runway)
        if not trans:
            return None

        # Check runway transition legs for altitude constraint
        for leg in trans.legs:
            if leg.altitude_constraint:
                return leg.altitude_constraint.altitude1

        # Check common route for first altitude constraint
        for leg in sid.common_route:
            if leg.altitude_constraint:
                return leg.altitude_constraint.altitude1

        return None

    def get_departure_heading(self, sid: SID, runway: str) -> Optional[float]:
        """
        Get the initial departure heading from a SID runway transition.

        Args:
            sid: The SID procedure
            runway: The runway transition name

        Returns:
            Initial heading in degrees magnetic, or None
        """
        trans = sid.get_transition(runway)
        if not trans:
            return None

        # Check runway transition legs for course (VI, VA, CF legs)
        for leg in trans.legs:
            if leg.course is not None:
                return leg.course

        return None

    def get_available_sids_for_runway(
        self, airport: str, runway: str
    ) -> list[str]:
        """
        Get list of SIDs available for a specific runway.

        Args:
            airport: Airport ICAO code
            runway: Runway identifier

        Returns:
            List of SID identifiers with valid runway transitions
        """
        available = []
        for sid_id, sid in self.available_sids.items():
            if sid.airport_icao != airport:
                continue
            if sid.get_transition(runway):
                available.append(sid_id)
        return available

    def suggest_sid_for_destination(
        self,
        airport: str,
        runway: str,
        destination: Optional[str] = None,
        route_fixes: Optional[list[str]] = None,
    ) -> Optional[str]:
        """
        Suggest an appropriate SID based on destination/route.

        Args:
            airport: Departure airport ICAO
            runway: Departure runway
            destination: Destination airport (optional)
            route_fixes: List of route fixes (optional)

        Returns:
            Suggested SID identifier or None
        """
        available = self.get_available_sids_for_runway(airport, runway)
        if not available:
            return None

        if not route_fixes:
            # Return first available if no route context
            return available[0]

        # Try to match SID departure end to route
        for sid_id in available:
            sid = self.available_sids[sid_id]
            dep_end = sid.departure_end
            if dep_end and dep_end in route_fixes:
                return sid_id

        # Return first available as fallback
        return available[0]


class ArrivalSequencer:
    """
    Manages arrival sequencing for an airport.

    Handles:
    - Final approach sequencing (FCFS with priority)
    - Wake turbulence spacing
    - Runway assignment
    - Holding pattern management
    - Delay absorption
    """

    def __init__(
        self,
        airport_icao: str,
        runways: list[str],
        separation_manager: Optional[SeparationManager] = None,
    ):
        """
        Initialize arrival sequencer.

        Args:
            airport_icao: Airport ICAO code
            runways: List of available arrival runways
            separation_manager: Separation manager for wake turbulence
        """
        self.airport = airport_icao
        self.runways = runways
        self.separation_manager = separation_manager or SeparationManager()

        # Sequence by runway
        self._sequences: dict[str, list[SequenceEntry]] = {
            rwy: [] for rwy in runways
        }

        # Aircraft lookup
        self._entries: dict[str, SequenceEntry] = {}

        # Runway capacities
        self._runway_capacity: dict[str, RunwayCapacity] = {
            rwy: RunwayCapacity(runway=rwy) for rwy in runways
        }

        # Metering points
        self._metering_points: dict[str, MeteringPoint] = {}

        # Global sequence counter
        self._sequence_counter = 0

    def add_arrival(
        self,
        aircraft: Aircraft,
        runway: Optional[str] = None,
        estimated_arrival: Optional[datetime] = None,
        priority: SequencePriority = SequencePriority.SCHEDULED,
    ) -> SequenceEntry:
        """
        Add an aircraft to the arrival sequence.

        Args:
            aircraft: Aircraft to sequence
            runway: Preferred runway (or auto-assign)
            estimated_arrival: Estimated arrival time
            priority: Sequence priority

        Returns:
            SequenceEntry for the aircraft
        """
        # Auto-assign runway if not specified
        if runway is None:
            runway = self._assign_runway(aircraft)

        # Create entry
        self._sequence_counter += 1
        entry = SequenceEntry(
            callsign=aircraft.callsign,
            aircraft=aircraft,
            sequence_number=self._sequence_counter,
            runway=runway,
            estimated_time=estimated_arrival,
            priority=priority,
            status=SequenceStatus.PENDING,
        )

        # Calculate spacing requirement
        preceding = self._get_preceding(runway)
        if preceding:
            entry.preceding_callsign = preceding.callsign
            entry.spacing_nm = self._calculate_spacing(preceding.aircraft, aircraft)
            entry.spacing_sec = entry.spacing_nm * 3600 / 150  # Assume 150kt final

        # Add to sequence
        self._sequences[runway].append(entry)
        self._entries[aircraft.callsign] = entry
        entry.status = SequenceStatus.SEQUENCED

        # Re-sort by priority and ETA
        self._sort_sequence(runway)

        logger.info(
            f"Added {aircraft.callsign} to {self.airport} arrival sequence "
            f"runway {runway}, position {self._get_position(entry)}"
        )

        return entry

    def _assign_runway(self, aircraft: Aircraft) -> str:
        """Assign optimal runway for an aircraft."""
        if len(self.runways) == 1:
            return self.runways[0]

        # Find runway with least delay
        best_runway = self.runways[0]
        min_delay = float('inf')

        for rwy in self.runways:
            queue_length = len(self._sequences[rwy])
            # Estimate delay based on queue
            delay = queue_length * 90  # ~90 sec per aircraft

            if delay < min_delay:
                min_delay = delay
                best_runway = rwy

        return best_runway

    def _get_preceding(self, runway: str) -> Optional[SequenceEntry]:
        """Get the preceding aircraft in sequence."""
        seq = self._sequences.get(runway, [])
        if seq:
            return seq[-1]
        return None

    def _calculate_spacing(
        self,
        leading: Aircraft,
        trailing: Aircraft,
    ) -> float:
        """Calculate required spacing between aircraft."""
        # Base radar separation
        base_spacing = 3.0  # Terminal radar minimum

        # Wake turbulence
        wake_spacing = WAKE_SEPARATION_MATRIX.get(
            (leading.category, trailing.category), 0.0
        )

        return max(base_spacing, wake_spacing)

    def _sort_sequence(self, runway: str) -> None:
        """Sort the sequence by priority and ETA."""
        seq = self._sequences.get(runway, [])

        # Sort by priority (emergency first), then ETA
        seq.sort(key=lambda e: (
            e.priority.value,
            e.estimated_time or datetime.max,
        ))

        # Reassign sequence numbers
        for i, entry in enumerate(seq):
            entry.sequence_number = i + 1

    def _get_position(self, entry: SequenceEntry) -> int:
        """Get position in sequence for an entry."""
        runway = entry.runway
        if runway:
            seq = self._sequences.get(runway, [])
            try:
                return seq.index(entry) + 1
            except ValueError:
                pass
        return 0

    def update_position(
        self,
        callsign: str,
        position: Position3D,
        groundspeed: float,
    ) -> Optional[SequenceEntry]:
        """
        Update aircraft position and recalculate sequence.

        Args:
            callsign: Aircraft callsign
            position: Current position
            groundspeed: Current groundspeed in knots

        Returns:
            Updated SequenceEntry or None
        """
        entry = self._entries.get(callsign)
        if not entry:
            return None

        # Update ETA if we have distance info
        # This would normally use runway threshold position
        # Simplified here

        return entry

    def get_sequence(self, runway: Optional[str] = None) -> list[SequenceEntry]:
        """Get the current sequence for a runway or all runways."""
        if runway:
            return list(self._sequences.get(runway, []))

        # Combine all sequences
        all_entries = []
        for seq in self._sequences.values():
            all_entries.extend(seq)

        all_entries.sort(key=lambda e: (
            e.priority.value,
            e.estimated_time or datetime.max,
        ))

        return all_entries

    def get_entry(self, callsign: str) -> Optional[SequenceEntry]:
        """Get sequence entry for an aircraft."""
        return self._entries.get(callsign)

    def clear_for_approach(self, callsign: str) -> Optional[SequenceEntry]:
        """Mark aircraft as cleared for approach."""
        entry = self._entries.get(callsign)
        if entry:
            entry.status = SequenceStatus.CLEARED
            logger.info(f"{callsign} cleared for approach runway {entry.runway}")
        return entry

    def mark_landed(self, callsign: str) -> Optional[SequenceEntry]:
        """Mark aircraft as landed."""
        entry = self._entries.get(callsign)
        if entry:
            entry.status = SequenceStatus.COMPLETED
            entry.actual_time = datetime.now(timezone.utc)

            # Update runway capacity
            if entry.runway:
                cap = self._runway_capacity.get(entry.runway)
                if cap:
                    cap.last_arrival_time = entry.actual_time

            # Remove from active sequence
            if entry.runway and entry in self._sequences.get(entry.runway, []):
                self._sequences[entry.runway].remove(entry)

            logger.info(f"{callsign} landed runway {entry.runway}")

        return entry

    def hold_aircraft(
        self,
        callsign: str,
        holding_fix: str,
        expect_approach_time: Optional[datetime] = None,
        reason: str = "",
        efc_minutes: Optional[float] = None,
    ) -> Optional[SequenceEntry]:
        """
        Put aircraft in holding pattern.

        Per FAA Order 7110.65:
            - Advise pilots of delay reason when known
            - Provide expect approach/further clearance time when possible

        Args:
            callsign: Aircraft callsign
            holding_fix: Fix/waypoint for holding
            expect_approach_time: Expected approach time (datetime)
            reason: Reason for hold (traffic, flow control, weather, etc.)
            efc_minutes: Expect further clearance in N minutes (alternative to EAT)

        Returns:
            SequenceEntry if aircraft found, None otherwise
        """
        entry = self._entries.get(callsign)
        if entry:
            entry.status = SequenceStatus.HOLDING
            entry.holding_fix = holding_fix
            entry.holding_pattern_entries = 0

            # Set expect time from EAT or EFC
            if expect_approach_time:
                entry.estimated_time = expect_approach_time
            elif efc_minutes is not None:
                entry.estimated_time = datetime.now(timezone.utc) + timedelta(
                    minutes=efc_minutes
                )

            # Log with FAA-compliant detail
            efc_str = ""
            if entry.estimated_time:
                efc_str = f", EFC {entry.estimated_time.strftime('%H%M')}Z"

            reason_str = f" ({reason})" if reason else ""
            logger.info(f"{callsign} holding at {holding_fix}{reason_str}{efc_str}")

        return entry

    def remove_from_sequence(self, callsign: str) -> Optional[SequenceEntry]:
        """Remove aircraft from sequence (go-around, divert, etc)."""
        entry = self._entries.get(callsign)
        if entry:
            entry.status = SequenceStatus.CANCELLED
            if entry.runway and entry in self._sequences.get(entry.runway, []):
                self._sequences[entry.runway].remove(entry)
            del self._entries[callsign]
            logger.info(f"{callsign} removed from sequence")
        return entry

    def get_delay(self, callsign: str) -> float:
        """Get estimated delay in minutes for an aircraft."""
        entry = self._entries.get(callsign)
        if not entry:
            return 0.0

        if not entry.estimated_time or not entry.scheduled_time:
            return 0.0

        delta = entry.estimated_time - entry.scheduled_time
        return delta.total_seconds() / 60

    def get_statistics(self) -> dict:
        """Get sequencing statistics."""
        total_arrivals = sum(len(s) for s in self._sequences.values())
        by_runway = {rwy: len(seq) for rwy, seq in self._sequences.items()}
        holding = sum(
            1 for e in self._entries.values()
            if e.status == SequenceStatus.HOLDING
        )

        return {
            "airport": self.airport,
            "total_in_sequence": total_arrivals,
            "by_runway": by_runway,
            "holding": holding,
        }


class DepartureSequencer:
    """
    Manages departure sequencing for an airport.

    Handles:
    - Departure release coordination
    - Wake turbulence intervals
    - EDCT/slot compliance
    - Runway assignment
    - Taxi sequencing
    """

    def __init__(
        self,
        airport_icao: str,
        runways: list[str],
        separation_manager: Optional[SeparationManager] = None,
        sid_validator: Optional[SIDValidator] = None,
    ):
        """
        Initialize departure sequencer.

        Args:
            airport_icao: Airport ICAO code
            runways: List of available departure runways
            separation_manager: Separation manager for wake turbulence
            sid_validator: SID validator for procedure validation (Phase 1)
        """
        self.airport = airport_icao
        self.runways = runways
        self.separation_manager = separation_manager or SeparationManager()
        self._sid_validator = sid_validator

        # Departure queue by runway
        self._queues: dict[str, deque[SequenceEntry]] = {
            rwy: deque() for rwy in runways
        }

        # Aircraft lookup
        self._entries: dict[str, SequenceEntry] = {}

        # Runway state
        self._runway_capacity: dict[str, RunwayCapacity] = {
            rwy: RunwayCapacity(runway=rwy) for rwy in runways
        }

        # Sequence counter
        self._sequence_counter = 0

        # Release hold (ground stop)
        self._ground_stop = False
        self._ground_stop_destinations: set[str] = set()

        # Departure metering points (Phase 2: MIT/MINIT per 7110.65 5-4)
        self._departure_metering_points: dict[str, DepartureMeteringPoint] = {}

        # Mixed-mode coordinator (Phase 3: 7110.65 3-8-8 departure-arrival coordination)
        self._mixed_mode_coordinator: Optional[MixedModeCoordinator] = None

    def set_mixed_mode_coordinator(
        self,
        coordinator: MixedModeCoordinator,
    ) -> None:
        """
        Set up mixed-mode coordination for departure-arrival separation.

        Per FAA 7110.65 3-8-8.

        Args:
            coordinator: MixedModeCoordinator instance
        """
        self._mixed_mode_coordinator = coordinator
        logger.info(
            f"{self.airport} mixed-mode coordinator configured "
            f"with {len(coordinator.intersecting_runways)} intersecting runway pairs"
        )

    def check_departure_arrival_separation(
        self,
        entry: SequenceEntry,
        now: datetime,
        pending_arrivals: Optional[list[tuple[str, datetime, AircraftCategory]]] = None,
    ) -> tuple[bool, Optional[str], Optional[timedelta]]:
        """
        Check departure-arrival separation per 7110.65 3-8-8.

        Args:
            entry: Departure sequence entry
            now: Current time
            pending_arrivals: List of (callsign, eta, category) for pending arrivals

        Returns:
            Tuple of (can_release, reason, delay)
        """
        if not self._mixed_mode_coordinator or not entry.runway:
            return True, None, None

        return self._mixed_mode_coordinator.can_release_departure(
            runway=entry.runway,
            category=entry.aircraft.category,
            now=now,
            pending_arrivals=pending_arrivals,
        )

    def set_sid_validator(self, validator: SIDValidator) -> None:
        """Set the SID validator for departure procedures."""
        self._sid_validator = validator
        logger.info(f"{self.airport} SID validator configured with {len(validator.available_sids)} SIDs")

    def set_departure_metering(
        self,
        fix: str,
        rate_per_hour: Optional[int] = None,
        miles_in_trail: Optional[float] = None,
        minutes_in_trail: Optional[float] = None,
        destinations: Optional[set[str]] = None,
        applicable_sids: Optional[set[str]] = None,
    ) -> DepartureMeteringPoint:
        """
        Set departure metering restriction at a fix.

        Per FAA 7110.65 5-4, implements MIT/MINIT restrictions.

        Args:
            fix: Departure fix identifier
            rate_per_hour: Maximum departures per hour
            miles_in_trail: MIT spacing in nautical miles
            minutes_in_trail: MINIT spacing in minutes
            destinations: Affected destinations (None = all)
            applicable_sids: SIDs that use this fix (None = all)

        Returns:
            DepartureMeteringPoint created
        """
        point = DepartureMeteringPoint(
            fix=fix,
            rate_per_hour=rate_per_hour or 30,
            miles_in_trail=miles_in_trail,
            minutes_in_trail=minutes_in_trail,
            destinations=destinations or set(),
            applicable_sids=applicable_sids or set(),
        )
        self._departure_metering_points[fix] = point

        restriction_str = ""
        if minutes_in_trail:
            restriction_str = f"MINIT {minutes_in_trail}"
        elif miles_in_trail:
            restriction_str = f"MIT {miles_in_trail}nm"
        else:
            restriction_str = f"{rate_per_hour or 30}/hr"

        logger.info(f"{self.airport} departure metering at {fix}: {restriction_str}")
        return point

    def remove_departure_metering(self, fix: str) -> bool:
        """
        Remove departure metering restriction at a fix.

        Args:
            fix: Departure fix identifier

        Returns:
            True if removed, False if not found
        """
        if fix in self._departure_metering_points:
            del self._departure_metering_points[fix]
            logger.info(f"{self.airport} departure metering lifted at {fix}")
            return True
        return False

    def check_departure_metering(
        self,
        entry: SequenceEntry,
        now: datetime,
    ) -> tuple[bool, Optional[str], Optional[timedelta]]:
        """
        Check if departure can proceed per metering constraints.

        Args:
            entry: Departure sequence entry
            now: Current time

        Returns:
            Tuple of (can_release, blocking_fix, delay_required)
        """
        if not self._departure_metering_points:
            return True, None, None

        # Get SID departure end (the fix to check)
        sid_fix = None
        if entry.sid_identifier and self._sid_validator:
            sid = self._sid_validator.available_sids.get(entry.sid_identifier)
            if sid:
                sid_fix = sid.departure_end

        # Check each metering point
        for fix, point in self._departure_metering_points.items():
            # Skip if point specifies SIDs and this SID doesn't match
            if point.applicable_sids and entry.sid_identifier:
                if entry.sid_identifier not in point.applicable_sids:
                    continue

            # Skip if SID fix doesn't match this metering point
            if sid_fix and sid_fix != fix:
                continue

            # Check destination restriction
            if point.destinations:
                dest = None
                if entry.aircraft.flight_plan_id:
                    # Would need to look up destination from flight plan
                    pass
                # If we can't determine destination, apply restriction
                # to be safe

            # Check if can release
            can_release, delay = point.can_release(now)
            if not can_release:
                return False, fix, delay

        return True, None, None

    def get_departure_metering_status(self) -> dict[str, dict]:
        """Get status of all departure metering points."""
        return {
            fix: {
                "fix": point.fix,
                "rate_per_hour": point.rate_per_hour,
                "miles_in_trail": point.miles_in_trail,
                "minutes_in_trail": point.minutes_in_trail,
                "active": point.active,
                "last_release": point.last_release_callsign,
                "last_release_time": point.last_release_time,
            }
            for fix, point in self._departure_metering_points.items()
        }

    def add_departure(
        self,
        aircraft: Aircraft,
        runway: Optional[str] = None,
        scheduled_departure: Optional[datetime] = None,
        edct: Optional[datetime] = None,  # Expected Departure Clearance Time
        priority: SequencePriority = SequencePriority.SCHEDULED,
        sid_identifier: Optional[str] = None,
    ) -> tuple[SequenceEntry, Optional[str]]:
        """
        Add an aircraft to the departure queue with SID validation.

        Per FAA 7110.65 3-3, validates SID assignment before adding to queue.

        Args:
            aircraft: Aircraft to add
            runway: Assigned departure runway
            scheduled_departure: Scheduled departure time
            edct: Flow control slot time
            priority: Priority level
            sid_identifier: SID procedure to assign (validated if validator configured)

        Returns:
            Tuple of (SequenceEntry, error_message or None)
        """
        if runway is None:
            runway = self._assign_runway(aircraft)

        # SID validation (Phase 1: FAA 7110.65 3-3 compliance)
        sid_transition: Optional[str] = None
        initial_altitude: Optional[int] = None
        departure_heading: Optional[float] = None
        sid_error: Optional[str] = None

        if sid_identifier and self._sid_validator:
            validation = self._sid_validator.validate_sid_for_departure(
                aircraft, runway, sid_identifier, airport_icao=self.airport
            )
            if not validation.valid:
                sid_error = validation.message
                logger.warning(
                    f"{aircraft.callsign} SID validation failed: {validation.message}"
                )
            else:
                sid_transition = validation.transition_name
                initial_altitude = validation.initial_altitude
                departure_heading = validation.departure_heading
                logger.debug(
                    f"{aircraft.callsign} SID {sid_identifier} validated: "
                    f"alt={initial_altitude}, hdg={departure_heading}"
                )
        elif sid_identifier and not self._sid_validator:
            # No validator configured, accept SID without validation
            logger.debug(
                f"{aircraft.callsign} SID {sid_identifier} accepted (no validator)"
            )

        self._sequence_counter += 1
        entry = SequenceEntry(
            callsign=aircraft.callsign,
            aircraft=aircraft,
            sequence_number=self._sequence_counter,
            runway=runway,
            scheduled_time=scheduled_departure,
            slot_time=edct,
            edct=edct,  # Phase 6: Explicit EDCT for compliance tracking
            priority=priority,
            status=SequenceStatus.PENDING,
            # SID fields
            sid_identifier=sid_identifier if not sid_error else None,
            sid_transition=sid_transition,
            initial_altitude=initial_altitude,
            departure_heading=departure_heading,
        )

        # Calculate spacing
        preceding = self._get_preceding(runway)
        if preceding:
            entry.preceding_callsign = preceding.callsign
            entry.spacing_sec = self._calculate_interval(
                preceding.aircraft, aircraft
            )

        # Add to queue
        self._queues[runway].append(entry)
        self._entries[aircraft.callsign] = entry
        entry.status = SequenceStatus.SEQUENCED

        sid_info = f" SID {sid_identifier}" if sid_identifier and not sid_error else ""
        logger.info(
            f"Added {aircraft.callsign} to {self.airport} departure queue "
            f"runway {runway}{sid_info}"
        )

        return entry, sid_error

    def get_departure_clearance(self, callsign: str) -> Optional[dict]:
        """
        Get departure clearance information for an aircraft.

        Returns clearance data including SID, initial altitude, and heading
        per FAA 7110.65 3-3.

        Args:
            callsign: Aircraft callsign

        Returns:
            Dictionary with clearance information or None if not found
        """
        entry = self._entries.get(callsign)
        if not entry:
            return None

        return {
            "callsign": callsign,
            "runway": entry.runway,
            "sid": entry.sid_identifier,
            "sid_transition": entry.sid_transition,
            "initial_altitude": entry.initial_altitude,
            "departure_heading": entry.departure_heading,
            "squawk": None,  # To be assigned by clearance delivery
            "departure_frequency": None,  # To be assigned by clearance delivery
        }

    def _assign_runway(self, aircraft: Aircraft) -> str:
        """Assign optimal departure runway."""
        if len(self.runways) == 1:
            return self.runways[0]

        # Find runway with shortest queue
        best = self.runways[0]
        min_queue = len(self._queues.get(best, []))

        for rwy in self.runways[1:]:
            queue_len = len(self._queues.get(rwy, []))
            if queue_len < min_queue:
                min_queue = queue_len
                best = rwy

        return best

    def _get_preceding(self, runway: str) -> Optional[SequenceEntry]:
        """Get preceding aircraft in queue."""
        queue = self._queues.get(runway)
        if queue:
            return queue[-1]
        return None

    def _calculate_interval(
        self,
        leading: Aircraft,
        trailing: Aircraft,
    ) -> float:
        """Calculate required departure interval in seconds."""
        # Get wake turbulence interval
        wake_interval = WAKE_DEPARTURE_INTERVALS.get(
            (leading.category, trailing.category), 0
        )

        # Minimum departure interval
        min_interval = 60  # 1 minute minimum

        return max(min_interval, wake_interval)

    def get_next_release(self, runway: str) -> Optional[SequenceEntry]:
        """
        Get the next aircraft cleared for release.

        Considers wake turbulence intervals, slot times, and departure metering.
        Per FAA 7110.65 5-4 (MIT/MINIT).
        """
        queue = self._queues.get(runway)
        if not queue:
            return None

        now = datetime.now(timezone.utc)
        capacity = self._runway_capacity.get(runway)

        for entry in queue:
            # Check ground stop
            if self._ground_stop:
                # If no specific destinations, block all
                if not self._ground_stop_destinations:
                    continue
                # If specific destinations set, block conservatively
                # (would need flight plan lookup for proper destination check)
                # For now, block all departures when destination-specific ground stop
                # is active - this is conservative but safe
                continue

            # Check EDCT
            if entry.slot_time and now < entry.slot_time:
                continue

            # Check wake interval
            if capacity and capacity.last_departure_time:
                interval = (now - capacity.last_departure_time).total_seconds()
                if interval < entry.spacing_sec:
                    continue

            # Check departure metering (Phase 2: 7110.65 5-4)
            can_release, blocking_fix, delay = self.check_departure_metering(entry, now)
            if not can_release:
                logger.debug(
                    f"{entry.callsign} held for metering at {blocking_fix}, "
                    f"delay {delay}"
                )
                continue

            # Check departure-arrival separation (Phase 3: 7110.65 3-8-8)
            can_release, reason, delay = self.check_departure_arrival_separation(
                entry, now
            )
            if not can_release:
                logger.debug(
                    f"{entry.callsign} held for dep-arr separation: {reason}, "
                    f"delay {delay}"
                )
                continue

            return entry

        return None

    def release_departure(self, callsign: str) -> Optional[SequenceEntry]:
        """Release aircraft for departure."""
        entry = self._entries.get(callsign)
        if not entry:
            return None

        entry.status = SequenceStatus.CLEARED
        entry.estimated_time = datetime.now(timezone.utc)

        logger.info(f"{callsign} released for departure runway {entry.runway}")
        return entry

    def mark_airborne(self, callsign: str) -> Optional[SequenceEntry]:
        """Mark aircraft as airborne and update metering points."""
        entry = self._entries.get(callsign)
        if not entry:
            return None

        entry.status = SequenceStatus.COMPLETED
        entry.actual_time = datetime.now(timezone.utc)

        # Update runway state
        if entry.runway:
            cap = self._runway_capacity.get(entry.runway)
            if cap:
                cap.last_departure_time = entry.actual_time

            # Remove from queue
            queue = self._queues.get(entry.runway)
            if queue and entry in queue:
                queue.remove(entry)

        # Update departure metering points (Phase 2: record releases)
        if entry.sid_identifier and self._sid_validator:
            sid = self._sid_validator.available_sids.get(entry.sid_identifier)
            if sid and sid.departure_end:
                metering_point = self._departure_metering_points.get(sid.departure_end)
                if metering_point:
                    metering_point.record_release(callsign, entry.actual_time)
                    logger.debug(
                        f"{callsign} release recorded at metering point {sid.departure_end}"
                    )

        # Record in mixed-mode coordinator (Phase 3: 7110.65 3-8-8)
        if self._mixed_mode_coordinator and entry.runway:
            self._mixed_mode_coordinator.record_operation(
                callsign=callsign,
                operation_type=OperationType.DEPARTURE,
                runway=entry.runway,
                category=entry.aircraft.category,
                time=entry.actual_time,
            )

        logger.info(f"{callsign} airborne from runway {entry.runway}")
        return entry

    def cancel_departure(self, callsign: str) -> Optional[SequenceEntry]:
        """Cancel a departure."""
        entry = self._entries.get(callsign)
        if entry:
            entry.status = SequenceStatus.CANCELLED
            if entry.runway:
                queue = self._queues.get(entry.runway)
                if queue and entry in queue:
                    queue.remove(entry)
            del self._entries[callsign]
            logger.info(f"{callsign} departure cancelled")
        return entry

    def set_ground_stop(
        self,
        active: bool,
        destinations: Optional[set[str]] = None,
    ) -> None:
        """
        Set ground stop status.

        Args:
            active: Whether ground stop is active
            destinations: Affected destinations (None = all)
        """
        self._ground_stop = active
        self._ground_stop_destinations = destinations or set()

        if active:
            logger.warning(
                f"Ground stop active for {self.airport}"
                + (f" to {destinations}" if destinations else "")
            )
        else:
            logger.info(f"Ground stop lifted for {self.airport}")

    def get_queue(self, runway: Optional[str] = None) -> list[SequenceEntry]:
        """Get departure queue for a runway or all runways."""
        if runway:
            return list(self._queues.get(runway, []))

        # Combine all queues
        all_entries = []
        for queue in self._queues.values():
            all_entries.extend(queue)

        return sorted(all_entries, key=lambda e: e.sequence_number)

    def get_entry(self, callsign: str) -> Optional[SequenceEntry]:
        """Get sequence entry for an aircraft."""
        return self._entries.get(callsign)

    # =========================================================================
    # Phase 6: Enhanced EDCT Compliance (FAA 7110.65 5-7)
    # =========================================================================

    def check_edct_compliance(
        self,
        callsign: str,
        now: Optional[datetime] = None,
    ) -> tuple[str, Optional[timedelta]]:
        """
        Check EDCT compliance status for a departure.

        Per FAA 7110.65 5-7, departures must occur within +/- 5 minutes
        of the assigned EDCT.

        Args:
            callsign: Aircraft callsign.
            now: Current time (uses current if None).

        Returns:
            Tuple of (status, time_delta).
            - status: "PENDING", "IN_WINDOW", "EARLY", "LATE", "MISSED"
            - time_delta: Time remaining/past relative to window.
        """
        if now is None:
            now = datetime.now()

        entry = self._entries.get(callsign)
        if not entry or not entry.edct:
            return "NO_EDCT", None

        # Check if already completed (departed)
        if entry.status == SequenceStatus.COMPLETED:
            return "DEPARTED", None

        edct = entry.edct

        # Calculate window boundaries (+/- 5 minutes per 7110.65)
        window_start = edct - timedelta(minutes=5)
        window_end = edct + timedelta(minutes=5)

        if now < window_start:
            # Before window
            time_to_window = window_start - now
            return "EARLY", time_to_window
        elif now <= window_end:
            # In window
            time_remaining = window_end - now
            return "IN_WINDOW", time_remaining
        else:
            # Past window
            time_past = now - window_end
            # Check for slot reversion (typically 25 mins after EDCT)
            reversion_time = edct + timedelta(minutes=25)
            if now > reversion_time:
                return "MISSED", time_past
            return "LATE", time_past

    def get_pushback_recommendation(
        self,
        callsign: str,
        taxi_time_minutes: float = 20.0,
        startup_time_minutes: float = 10.0,
    ) -> Optional[datetime]:
        """
        Calculate recommended pushback time to meet EDCT.

        Args:
            callsign: Aircraft callsign.
            taxi_time_minutes: Expected taxi time.
            startup_time_minutes: Engine start time.

        Returns:
            Recommended pushback time, or None if no EDCT.
        """
        entry = self._entries.get(callsign)
        if not entry or not entry.edct:
            return None

        # Pushback time = EDCT - taxi time - startup time
        total_pre_departure = taxi_time_minutes + startup_time_minutes
        pushback_time = entry.edct - timedelta(minutes=total_pre_departure)

        return pushback_time

    def get_edct_briefing(
        self,
        callsign: str,
        taxi_time_minutes: float = 20.0,
    ) -> Optional[dict]:
        """
        Get complete EDCT briefing for a departure.

        Args:
            callsign: Aircraft callsign.
            taxi_time_minutes: Expected taxi time.

        Returns:
            Dict with EDCT briefing info, or None if no EDCT.
        """
        entry = self._entries.get(callsign)
        if not entry or not entry.edct:
            return None

        now = datetime.now()
        pushback = self.get_pushback_recommendation(callsign, taxi_time_minutes)
        status, time_delta = self.check_edct_compliance(callsign, now)

        return {
            "callsign": callsign,
            "edct": entry.edct,
            "pushback_recommendation": pushback,
            "compliance_window": {
                "start": entry.edct - timedelta(minutes=5),
                "end": entry.edct + timedelta(minutes=5),
            },
            "current_status": status,
            "time_delta_minutes": time_delta.total_seconds() / 60 if time_delta else None,
            "taxi_time_minutes": taxi_time_minutes,
            "reversion_time": entry.edct + timedelta(minutes=25),
        }

    def handle_slot_reversion(
        self,
        callsign: str,
        now: Optional[datetime] = None,
    ) -> Optional[str]:
        """
        Handle EDCT slot reversion (forfeiture).

        Per FAA 7110.65 5-7, if a flight fails to depart within
        a reasonable time after EDCT, the slot may be reverted
        and assigned to another flight.

        Args:
            callsign: Aircraft callsign.
            now: Current time.

        Returns:
            Message describing the reversion action, or None.
        """
        if now is None:
            now = datetime.now()

        entry = self._entries.get(callsign)
        if not entry or not entry.edct:
            return None

        # Check if already completed (departed)
        if entry.status == SequenceStatus.COMPLETED:
            return None

        # Calculate reversion time (25 minutes after EDCT per typical policy)
        reversion_time = entry.edct + timedelta(minutes=25)

        if now > reversion_time:
            # Mark the slot as reverted
            original_edct = entry.edct
            entry.edct = None

            # Log the reversion
            logger.warning(
                f"EDCT slot reverted for {callsign}: "
                f"original EDCT was {original_edct.strftime('%H%MZ')}"
            )

            return (
                f"EDCT slot for {callsign} has been reverted. "
                f"Original EDCT: {original_edct.strftime('%H%MZ')}. "
                f"Flight must request new slot."
            )

        return None

    def check_all_slot_reversions(
        self,
        now: Optional[datetime] = None,
    ) -> list[str]:
        """
        Check and process all potential slot reversions.

        Args:
            now: Current time.

        Returns:
            List of messages for reverted slots.
        """
        if now is None:
            now = datetime.now()

        messages = []
        for callsign in list(self._entries.keys()):
            msg = self.handle_slot_reversion(callsign, now)
            if msg:
                messages.append(msg)

        return messages

    def get_edct_queue_status(self) -> dict:
        """
        Get EDCT status for all departures in queue.

        Returns:
            Dict with EDCT queue statistics.
        """
        now = datetime.now()
        stats = {
            "total_with_edct": 0,
            "pending": 0,
            "in_window": 0,
            "early": 0,
            "late": 0,
            "missed": 0,
            "no_edct": 0,
        }

        for callsign, entry in self._entries.items():
            if entry.status == SequenceStatus.COMPLETED:
                continue

            if not entry.edct:
                stats["no_edct"] += 1
                continue

            stats["total_with_edct"] += 1
            status, _ = self.check_edct_compliance(callsign, now)

            if status == "IN_WINDOW":
                stats["in_window"] += 1
            elif status == "EARLY":
                stats["early"] += 1
            elif status == "PENDING":
                stats["pending"] += 1
            elif status == "LATE":
                stats["late"] += 1
            elif status == "MISSED":
                stats["missed"] += 1

        return stats

    def get_statistics(self) -> dict:
        """Get departure queue statistics."""
        total = sum(len(q) for q in self._queues.values())
        by_runway = {rwy: len(q) for rwy, q in self._queues.items()}

        return {
            "airport": self.airport,
            "total_in_queue": total,
            "by_runway": by_runway,
            "ground_stop": self._ground_stop,
        }


class FlowManager:
    """
    Traffic Flow Management for a facility.

    Coordinates arrivals and departures across multiple runways
    and implements miles-in-trail, minutes-in-trail, and metering.
    """

    def __init__(
        self,
        facility: str,
        arrival_sequencer: ArrivalSequencer,
        departure_sequencer: DepartureSequencer,
    ):
        """
        Initialize flow manager.

        Args:
            facility: Facility identifier
            arrival_sequencer: Arrival sequencer for the facility
            departure_sequencer: Departure sequencer for the facility
        """
        self.facility = facility
        self.arrivals = arrival_sequencer
        self.departures = departure_sequencer

        # Metering points
        self._metering_points: dict[str, MeteringPoint] = {}

        # Flow restrictions
        self._miles_in_trail: dict[str, float] = {}  # fix -> miles
        self._minutes_in_trail: dict[str, float] = {}  # fix -> minutes

        # Acceptance rate
        self._acceptance_rate: Optional[int] = None  # Aircraft per hour

        # Mixed-mode coordinator (Phase 3: 7110.65 3-8-8)
        self._mixed_mode_coordinator: Optional[MixedModeCoordinator] = None

    def configure_mixed_mode(
        self,
        intersecting_runways: Optional[dict[str, set[str]]] = None,
    ) -> MixedModeCoordinator:
        """
        Configure mixed-mode runway operations for departure-arrival coordination.

        Per FAA 7110.65 3-8-8.

        Args:
            intersecting_runways: Dict of runway to set of intersecting runways

        Returns:
            MixedModeCoordinator instance
        """
        coordinator = MixedModeCoordinator()
        if intersecting_runways:
            coordinator.configure_intersecting_runways(intersecting_runways)

        self._mixed_mode_coordinator = coordinator
        self.departures.set_mixed_mode_coordinator(coordinator)

        logger.info(
            f"{self.facility} mixed-mode coordination configured"
        )
        return coordinator

    def record_arrival(
        self,
        callsign: str,
        runway: str,
        category: AircraftCategory,
    ) -> None:
        """
        Record an arrival for mixed-mode coordination.

        Args:
            callsign: Aircraft callsign
            runway: Arrival runway
            category: Aircraft wake category
        """
        if self._mixed_mode_coordinator:
            self._mixed_mode_coordinator.record_operation(
                callsign=callsign,
                operation_type=OperationType.ARRIVAL,
                runway=runway,
                category=category,
            )

    def set_metering_point(
        self,
        fix: str,
        position: Position3D,
        rate_per_hour: int = 20,
    ) -> MeteringPoint:
        """Set up a metering point."""
        point = MeteringPoint(
            fix=fix,
            position=position,
            rate_per_hour=rate_per_hour,
            interval_seconds=3600 / rate_per_hour,
        )
        self._metering_points[fix] = point
        logger.info(f"Metering point {fix} set to {rate_per_hour}/hr")
        return point

    def set_miles_in_trail(self, fix: str, miles: float) -> None:
        """Set miles-in-trail restriction at a fix."""
        self._miles_in_trail[fix] = miles
        logger.info(f"MIT {miles}nm at {fix}")

    def set_minutes_in_trail(self, fix: str, minutes: float) -> None:
        """Set minutes-in-trail restriction at a fix."""
        self._minutes_in_trail[fix] = minutes
        logger.info(f"MINIT {minutes}min at {fix}")

    def set_acceptance_rate(self, rate: Optional[int]) -> None:
        """Set facility acceptance rate (arrivals per hour)."""
        self._acceptance_rate = rate
        if rate:
            logger.info(f"{self.facility} acceptance rate: {rate}/hr")
        else:
            logger.info(f"{self.facility} acceptance rate: unrestricted")

    def get_metering_delay(
        self,
        callsign: str,
        metering_fix: str,
        current_eta: datetime,
    ) -> timedelta:
        """
        Calculate delay needed to meet metering.

        Args:
            callsign: Aircraft callsign
            metering_fix: Metering fix identifier
            current_eta: Current estimated time at fix

        Returns:
            Required delay as timedelta
        """
        point = self._metering_points.get(metering_fix)
        if not point:
            return timedelta()

        if not point.last_crossing_time:
            return timedelta()

        # Calculate next available slot
        next_slot = point.last_crossing_time + timedelta(
            seconds=point.interval_seconds
        )

        if current_eta >= next_slot:
            return timedelta()

        return next_slot - current_eta

    def check_mit_restriction(
        self,
        callsign: str,
        fix: str,
        preceding_distance: float,
    ) -> bool:
        """
        Check if miles-in-trail restriction is met.

        Args:
            callsign: Aircraft callsign
            fix: Fix identifier
            preceding_distance: Distance behind preceding aircraft

        Returns:
            True if restriction is met
        """
        required = self._miles_in_trail.get(fix, 0)
        return preceding_distance >= required

    def get_flow_restrictions(self) -> dict:
        """Get all active flow restrictions."""
        return {
            "facility": self.facility,
            "acceptance_rate": self._acceptance_rate,
            "miles_in_trail": dict(self._miles_in_trail),
            "minutes_in_trail": dict(self._minutes_in_trail),
            "metering_points": list(self._metering_points.keys()),
            "departure_metering": self.departures.get_departure_metering_status(),
        }

    # Phase 2: Departure MIT/MINIT methods

    def set_departure_mit(
        self,
        fix: str,
        miles: float,
        destinations: Optional[set[str]] = None,
        applicable_sids: Optional[set[str]] = None,
    ) -> DepartureMeteringPoint:
        """
        Set departure miles-in-trail restriction.

        Per FAA 7110.65 5-4, implements MIT for departures.

        Args:
            fix: Departure fix identifier
            miles: Required MIT spacing in nautical miles
            destinations: Affected destinations
            applicable_sids: SIDs using this fix

        Returns:
            DepartureMeteringPoint created
        """
        return self.departures.set_departure_metering(
            fix=fix,
            miles_in_trail=miles,
            destinations=destinations,
            applicable_sids=applicable_sids,
        )

    def set_departure_minit(
        self,
        fix: str,
        minutes: float,
        destinations: Optional[set[str]] = None,
        applicable_sids: Optional[set[str]] = None,
    ) -> DepartureMeteringPoint:
        """
        Set departure minutes-in-trail restriction.

        Per FAA 7110.65 5-4, implements MINIT for departures.

        Args:
            fix: Departure fix identifier
            minutes: Required MINIT spacing
            destinations: Affected destinations
            applicable_sids: SIDs using this fix

        Returns:
            DepartureMeteringPoint created
        """
        return self.departures.set_departure_metering(
            fix=fix,
            minutes_in_trail=minutes,
            destinations=destinations,
            applicable_sids=applicable_sids,
        )

    def lift_departure_restriction(self, fix: str) -> bool:
        """
        Remove departure metering restriction at a fix.

        Args:
            fix: Departure fix identifier

        Returns:
            True if removed, False if not found
        """
        return self.departures.remove_departure_metering(fix)

    def get_departure_spacing_delay(
        self,
        callsign: str,
    ) -> tuple[Optional[str], Optional[timedelta]]:
        """
        Get any departure spacing delay for an aircraft.

        Args:
            callsign: Aircraft callsign

        Returns:
            Tuple of (blocking_fix, delay) or (None, None) if no delay
        """
        entry = self.departures.get_entry(callsign)
        if not entry:
            return None, None

        now = datetime.now(timezone.utc)
        can_release, blocking_fix, delay = self.departures.check_departure_metering(
            entry, now
        )

        if can_release:
            return None, None

        return blocking_fix, delay
