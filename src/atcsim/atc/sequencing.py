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
    slot_time: Optional[datetime] = None  # Assigned slot (EDCT)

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
            entry.actual_time = datetime.utcnow()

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
    ):
        """
        Initialize departure sequencer.

        Args:
            airport_icao: Airport ICAO code
            runways: List of available departure runways
            separation_manager: Separation manager for wake turbulence
        """
        self.airport = airport_icao
        self.runways = runways
        self.separation_manager = separation_manager or SeparationManager()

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

    def add_departure(
        self,
        aircraft: Aircraft,
        runway: Optional[str] = None,
        scheduled_departure: Optional[datetime] = None,
        edct: Optional[datetime] = None,  # Expected Departure Clearance Time
        priority: SequencePriority = SequencePriority.SCHEDULED,
    ) -> SequenceEntry:
        """
        Add an aircraft to the departure queue.

        Args:
            aircraft: Aircraft to add
            runway: Assigned departure runway
            scheduled_departure: Scheduled departure time
            edct: Flow control slot time
            priority: Priority level

        Returns:
            SequenceEntry for the aircraft
        """
        if runway is None:
            runway = self._assign_runway(aircraft)

        self._sequence_counter += 1
        entry = SequenceEntry(
            callsign=aircraft.callsign,
            aircraft=aircraft,
            sequence_number=self._sequence_counter,
            runway=runway,
            scheduled_time=scheduled_departure,
            slot_time=edct,
            priority=priority,
            status=SequenceStatus.PENDING,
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

        logger.info(
            f"Added {aircraft.callsign} to {self.airport} departure queue "
            f"runway {runway}"
        )

        return entry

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

        Considers wake turbulence intervals and slot times.
        """
        queue = self._queues.get(runway)
        if not queue:
            return None

        now = datetime.utcnow()
        capacity = self._runway_capacity.get(runway)

        for entry in queue:
            # Check ground stop
            if self._ground_stop:
                if entry.aircraft.flight_plan:
                    dest = entry.aircraft.flight_plan.destination_airport
                    if dest in self._ground_stop_destinations or not self._ground_stop_destinations:
                        continue

            # Check EDCT
            if entry.slot_time and now < entry.slot_time:
                continue

            # Check wake interval
            if capacity and capacity.last_departure_time:
                interval = (now - capacity.last_departure_time).total_seconds()
                if interval < entry.spacing_sec:
                    continue

            return entry

        return None

    def release_departure(self, callsign: str) -> Optional[SequenceEntry]:
        """Release aircraft for departure."""
        entry = self._entries.get(callsign)
        if not entry:
            return None

        entry.status = SequenceStatus.CLEARED
        entry.estimated_time = datetime.utcnow()

        logger.info(f"{callsign} released for departure runway {entry.runway}")
        return entry

    def mark_airborne(self, callsign: str) -> Optional[SequenceEntry]:
        """Mark aircraft as airborne."""
        entry = self._entries.get(callsign)
        if not entry:
            return None

        entry.status = SequenceStatus.COMPLETED
        entry.actual_time = datetime.utcnow()

        # Update runway state
        if entry.runway:
            cap = self._runway_capacity.get(entry.runway)
            if cap:
                cap.last_departure_time = entry.actual_time

            # Remove from queue
            queue = self._queues.get(entry.runway)
            if queue and entry in queue:
                queue.remove(entry)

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
        }
