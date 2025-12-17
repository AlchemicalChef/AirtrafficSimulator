"""
Aircraft Scheduler - Tail Assignment and Rotation Management.

Manages aircraft tail numbers, rotation schedules, and prevents
conflicts like double-booking aircraft to multiple flights.

Key Features:
    - Track aircraft fleet and availability
    - Assign tail numbers to flights
    - Track multi-leg rotations (aircraft routing)
    - Handle maintenance impacts on scheduling
    - Support aircraft swaps during IROPS

Gap Addressed:
    - Previously: Same aircraft could theoretically be on multiple flights
    - Now: Strict tail tracking prevents conflicts
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from enum import Enum, auto
from typing import Dict, List, Optional, Any, Set, Tuple
from uuid import uuid4
from collections import defaultdict

logger = logging.getLogger(__name__)


class AircraftAvailability(Enum):
    """Aircraft availability status."""

    AVAILABLE = auto()        # Ready for assignment
    ASSIGNED = auto()         # Assigned to a flight (not yet flying)
    FLYING = auto()           # Currently airborne
    TURNING = auto()          # On ground between legs (turnaround)
    MAINTENANCE = auto()      # In scheduled maintenance
    AOG = auto()              # Aircraft on Ground (unscheduled maintenance)
    RESERVED = auto()         # Reserved for specific operation
    OUT_OF_SERVICE = auto()   # Long-term out of service


class MaintenanceType(Enum):
    """Type of maintenance event."""

    PREFLIGHT = auto()        # Normal preflight check
    TRANSIT = auto()          # Transit check between legs
    OVERNIGHT = auto()        # Overnight check
    A_CHECK = auto()          # A-check (every ~400-600 flight hours)
    B_CHECK = auto()          # B-check (every ~6-8 months)
    C_CHECK = auto()          # C-check (every ~20-24 months)
    D_CHECK = auto()          # D-check (heavy maintenance, every 6-10 years)
    MEL_DEFERRED = auto()     # MEL deferred item work
    UNSCHEDULED = auto()      # Unscheduled maintenance (AOG)


@dataclass
class AircraftFleet:
    """
    Represents an aircraft in the fleet.

    Tracks identity, current status, and maintenance state.
    """

    # Identity
    tail_number: str           # Registration (e.g., "N12345")
    aircraft_type: str         # ICAO type (e.g., "B738", "A320")
    airline_code: str = ""     # Operating airline (e.g., "AAL")

    # Status
    availability: AircraftAvailability = AircraftAvailability.AVAILABLE
    current_location: str = ""  # ICAO airport code
    current_flight_id: Optional[str] = None
    next_flight_id: Optional[str] = None

    # Rotation tracking
    rotation_id: Optional[str] = None  # Current rotation/trip ID
    legs_remaining: int = 0
    leg_sequence: List[str] = field(default_factory=list)  # Flight IDs in rotation

    # Maintenance tracking
    flight_hours: float = 0.0
    cycles: int = 0  # Takeoff/landing cycles
    hours_to_next_check: float = 500.0
    cycles_to_next_check: int = 300
    next_check_type: MaintenanceType = MaintenanceType.A_CHECK
    deferred_mel_items: List[str] = field(default_factory=list)

    # Position tracking
    last_arrival_time: Optional[datetime] = None
    estimated_available_time: Optional[datetime] = None

    # Capacity
    passenger_capacity: int = 150
    cargo_capacity_kg: float = 2000.0

    def __hash__(self) -> int:
        return hash(self.tail_number)


@dataclass
class FlightLeg:
    """
    Represents a single flight leg in a rotation.
    """

    flight_id: str                    # Unique flight identifier
    flight_number: str                # Display flight number (e.g., "AA100")
    origin: str                       # Origin airport ICAO
    destination: str                  # Destination airport ICAO
    scheduled_departure: datetime
    scheduled_arrival: datetime
    assigned_tail: Optional[str] = None  # Assigned aircraft tail
    actual_departure: Optional[datetime] = None
    actual_arrival: Optional[datetime] = None
    status: str = "SCHEDULED"         # SCHEDULED, DEPARTED, ARRIVED, CANCELLED
    passenger_count: int = 0
    cargo_weight_kg: float = 0.0

    @property
    def duration_minutes(self) -> int:
        """Scheduled flight duration in minutes."""
        delta = self.scheduled_arrival - self.scheduled_departure
        return int(delta.total_seconds() / 60)

    @property
    def is_completed(self) -> bool:
        """Check if flight has completed."""
        return self.status == "ARRIVED"

    @property
    def is_active(self) -> bool:
        """Check if flight is currently active."""
        return self.status == "DEPARTED"


@dataclass
class Rotation:
    """
    Aircraft rotation (sequence of flights for one aircraft in a day).

    A rotation represents the planned sequence of legs an aircraft
    will fly, typically returning to base.
    """

    rotation_id: str = field(default_factory=lambda: str(uuid4()))
    assigned_tail: Optional[str] = None
    legs: List[FlightLeg] = field(default_factory=list)
    start_base: str = ""          # Starting airport
    end_base: str = ""            # Ending airport (usually same as start)
    date: Optional[datetime] = None
    total_block_minutes: int = 0
    total_flight_minutes: int = 0

    @property
    def is_complete(self) -> bool:
        """Check if all legs are completed."""
        return all(leg.is_completed for leg in self.legs)

    @property
    def current_leg(self) -> Optional[FlightLeg]:
        """Get the current/next incomplete leg."""
        for leg in self.legs:
            if not leg.is_completed:
                return leg
        return None

    @property
    def legs_completed(self) -> int:
        """Number of completed legs."""
        return sum(1 for leg in self.legs if leg.is_completed)


@dataclass
class AssignmentResult:
    """Result of an aircraft assignment attempt."""

    success: bool
    tail_number: Optional[str] = None
    message: str = ""
    conflicts: List[str] = field(default_factory=list)


@dataclass
class SwapRequest:
    """Request to swap aircraft between flights."""

    request_id: str = field(default_factory=lambda: str(uuid4()))
    original_tail: str = ""
    replacement_tail: str = ""
    affected_flights: List[str] = field(default_factory=list)
    reason: str = ""
    requested_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


# =============================================================================
# Aircraft Scheduler
# =============================================================================

class AircraftScheduler:
    """
    Manages aircraft fleet scheduling and tail assignment.

    Ensures:
    - No aircraft is double-booked
    - Rotation continuity is maintained
    - Maintenance requirements are respected
    - IROPS swaps are handled correctly
    """

    def __init__(self):
        """Initialize the aircraft scheduler."""
        # Fleet tracking
        self._fleet: Dict[str, AircraftFleet] = {}

        # Flight tracking
        self._flights: Dict[str, FlightLeg] = {}
        self._rotations: Dict[str, Rotation] = {}

        # Assignment mappings
        self._tail_to_flights: Dict[str, List[str]] = defaultdict(list)
        self._flight_to_tail: Dict[str, str] = {}

        # Location tracking
        self._aircraft_at_airport: Dict[str, Set[str]] = defaultdict(set)

        # Current time reference
        self._current_time: datetime = datetime.now(timezone.utc)

        # Metrics
        self._assignments_made: int = 0
        self._swaps_executed: int = 0
        self._conflicts_prevented: int = 0

    # -------------------------------------------------------------------------
    # Fleet Management
    # -------------------------------------------------------------------------

    def register_aircraft(self, aircraft: AircraftFleet) -> None:
        """Register an aircraft in the fleet."""
        self._fleet[aircraft.tail_number] = aircraft
        if aircraft.current_location:
            self._aircraft_at_airport[aircraft.current_location].add(aircraft.tail_number)
        logger.info(f"Registered aircraft: {aircraft.tail_number} ({aircraft.aircraft_type})")

    def unregister_aircraft(self, tail_number: str) -> Optional[AircraftFleet]:
        """Remove an aircraft from the fleet."""
        aircraft = self._fleet.pop(tail_number, None)
        if aircraft and aircraft.current_location:
            self._aircraft_at_airport[aircraft.current_location].discard(tail_number)
        return aircraft

    def get_aircraft(self, tail_number: str) -> Optional[AircraftFleet]:
        """Get aircraft by tail number."""
        return self._fleet.get(tail_number)

    def get_all_aircraft(self) -> List[AircraftFleet]:
        """Get all registered aircraft."""
        return list(self._fleet.values())

    def update_time(self, current_time: datetime) -> None:
        """Update current simulation time."""
        self._current_time = current_time

    # -------------------------------------------------------------------------
    # Flight Management
    # -------------------------------------------------------------------------

    def add_flight(self, flight: FlightLeg) -> None:
        """Add a flight to the schedule."""
        self._flights[flight.flight_id] = flight
        logger.debug(f"Added flight: {flight.flight_id} ({flight.origin}->{flight.destination})")

    def get_flight(self, flight_id: str) -> Optional[FlightLeg]:
        """Get a flight by ID."""
        return self._flights.get(flight_id)

    def get_flights_at_airport(
        self,
        airport: str,
        include_arrivals: bool = True,
        include_departures: bool = True,
    ) -> List[FlightLeg]:
        """Get flights at a specific airport."""
        flights = []
        for flight in self._flights.values():
            if include_departures and flight.origin == airport:
                flights.append(flight)
            if include_arrivals and flight.destination == airport:
                flights.append(flight)
        return flights

    # -------------------------------------------------------------------------
    # Tail Assignment
    # -------------------------------------------------------------------------

    def assign_tail_to_flight(
        self,
        tail_number: str,
        flight_id: str,
    ) -> AssignmentResult:
        """
        Assign an aircraft tail to a flight.

        This is the core function that prevents double-booking.

        Args:
            tail_number: Aircraft registration
            flight_id: Flight to assign

        Returns:
            AssignmentResult indicating success/failure
        """
        aircraft = self._fleet.get(tail_number)
        if not aircraft:
            return AssignmentResult(
                success=False,
                message=f"Aircraft {tail_number} not found in fleet",
            )

        flight = self._flights.get(flight_id)
        if not flight:
            return AssignmentResult(
                success=False,
                message=f"Flight {flight_id} not found",
            )

        # Check aircraft availability
        if aircraft.availability in {
            AircraftAvailability.FLYING,
            AircraftAvailability.MAINTENANCE,
            AircraftAvailability.AOG,
            AircraftAvailability.OUT_OF_SERVICE,
        }:
            return AssignmentResult(
                success=False,
                message=f"Aircraft {tail_number} not available: {aircraft.availability.name}",
            )

        # Check for time conflicts with existing assignments
        conflicts = self._check_time_conflicts(tail_number, flight)
        if conflicts:
            self._conflicts_prevented += 1
            return AssignmentResult(
                success=False,
                message="Time conflict with existing assignments",
                conflicts=conflicts,
            )

        # Check aircraft is at correct location
        if aircraft.current_location and aircraft.current_location != flight.origin:
            # Check if there's a positioning leg getting it there
            if not self._has_positioning_to(tail_number, flight.origin, flight.scheduled_departure):
                return AssignmentResult(
                    success=False,
                    message=f"Aircraft at {aircraft.current_location}, flight departs from {flight.origin}",
                )

        # Check aircraft type compatibility (if needed)
        # In a real system, you'd verify the aircraft type matches the flight requirements

        # Make the assignment
        flight.assigned_tail = tail_number
        self._flight_to_tail[flight_id] = tail_number
        self._tail_to_flights[tail_number].append(flight_id)

        # Update aircraft state
        if aircraft.availability == AircraftAvailability.AVAILABLE:
            aircraft.availability = AircraftAvailability.ASSIGNED
        aircraft.next_flight_id = flight_id

        self._assignments_made += 1

        logger.info(f"Assigned {tail_number} to flight {flight_id} ({flight.origin}->{flight.destination})")

        return AssignmentResult(
            success=True,
            tail_number=tail_number,
            message="Assignment successful",
        )

    def unassign_tail_from_flight(self, flight_id: str) -> bool:
        """Remove tail assignment from a flight."""
        flight = self._flights.get(flight_id)
        if not flight or not flight.assigned_tail:
            return False

        tail = flight.assigned_tail
        flight.assigned_tail = None

        if flight_id in self._flight_to_tail:
            del self._flight_to_tail[flight_id]

        if tail in self._tail_to_flights:
            self._tail_to_flights[tail] = [
                fid for fid in self._tail_to_flights[tail] if fid != flight_id
            ]

        # Update aircraft availability
        aircraft = self._fleet.get(tail)
        if aircraft and not self._tail_to_flights[tail]:
            aircraft.availability = AircraftAvailability.AVAILABLE
            aircraft.next_flight_id = None

        logger.info(f"Unassigned {tail} from flight {flight_id}")
        return True

    def get_tail_for_flight(self, flight_id: str) -> Optional[str]:
        """Get the assigned tail for a flight."""
        return self._flight_to_tail.get(flight_id)

    def get_flights_for_tail(self, tail_number: str) -> List[FlightLeg]:
        """Get all flights assigned to a tail."""
        flight_ids = self._tail_to_flights.get(tail_number, [])
        return [self._flights[fid] for fid in flight_ids if fid in self._flights]

    def _check_time_conflicts(
        self,
        tail_number: str,
        new_flight: FlightLeg,
    ) -> List[str]:
        """Check for time conflicts with existing assignments."""
        conflicts = []

        existing_flights = self.get_flights_for_tail(tail_number)
        for existing in existing_flights:
            # Check if new flight overlaps with existing
            if self._flights_overlap(new_flight, existing):
                conflicts.append(
                    f"{existing.flight_id}: {existing.scheduled_departure} - {existing.scheduled_arrival}"
                )

        return conflicts

    def _flights_overlap(self, flight_a: FlightLeg, flight_b: FlightLeg) -> bool:
        """Check if two flights overlap in time (including turnaround buffer)."""
        min_turnaround = timedelta(minutes=45)

        # Flight A ends before Flight B starts (with buffer)
        if flight_a.scheduled_arrival + min_turnaround <= flight_b.scheduled_departure:
            return False

        # Flight B ends before Flight A starts (with buffer)
        if flight_b.scheduled_arrival + min_turnaround <= flight_a.scheduled_departure:
            return False

        return True

    def _has_positioning_to(
        self,
        tail_number: str,
        destination: str,
        by_time: datetime,
    ) -> bool:
        """Check if aircraft has a positioning flight to the destination."""
        flights = self.get_flights_for_tail(tail_number)
        for flight in flights:
            if (flight.destination == destination and
                flight.scheduled_arrival < by_time):
                return True
        return False

    # -------------------------------------------------------------------------
    # Rotation Management
    # -------------------------------------------------------------------------

    def create_rotation(
        self,
        legs: List[FlightLeg],
        tail_number: Optional[str] = None,
    ) -> Rotation:
        """
        Create a rotation (sequence of legs for one aircraft).

        Args:
            legs: Ordered list of flight legs
            tail_number: Optional pre-assigned tail

        Returns:
            Created Rotation object
        """
        rotation = Rotation(
            legs=sorted(legs, key=lambda l: l.scheduled_departure),
            start_base=legs[0].origin if legs else "",
            end_base=legs[-1].destination if legs else "",
        )

        # Calculate totals
        for leg in rotation.legs:
            rotation.total_flight_minutes += leg.duration_minutes

        # Add turnaround time between legs
        for i in range(len(rotation.legs) - 1):
            curr_leg = rotation.legs[i]
            next_leg = rotation.legs[i + 1]
            ground_time = (next_leg.scheduled_departure - curr_leg.scheduled_arrival).total_seconds() / 60
            rotation.total_block_minutes += curr_leg.duration_minutes + int(ground_time)
        if rotation.legs:
            rotation.total_block_minutes += rotation.legs[-1].duration_minutes

        # Assign tail if provided
        if tail_number:
            self.assign_tail_to_rotation(rotation.rotation_id, tail_number)

        self._rotations[rotation.rotation_id] = rotation

        logger.info(f"Created rotation {rotation.rotation_id}: {len(legs)} legs, {rotation.total_flight_minutes}min flight time")

        return rotation

    def assign_tail_to_rotation(
        self,
        rotation_id: str,
        tail_number: str,
    ) -> AssignmentResult:
        """
        Assign an aircraft to an entire rotation.

        Args:
            rotation_id: Rotation to assign
            tail_number: Aircraft to assign

        Returns:
            AssignmentResult
        """
        rotation = self._rotations.get(rotation_id)
        if not rotation:
            return AssignmentResult(
                success=False,
                message=f"Rotation {rotation_id} not found",
            )

        # Try to assign to all legs
        all_conflicts = []
        for leg in rotation.legs:
            result = self.assign_tail_to_flight(tail_number, leg.flight_id)
            if not result.success:
                # Rollback previous assignments
                for prev_leg in rotation.legs:
                    if prev_leg.flight_id == leg.flight_id:
                        break
                    self.unassign_tail_from_flight(prev_leg.flight_id)
                all_conflicts.extend(result.conflicts)
                return AssignmentResult(
                    success=False,
                    message=f"Failed to assign leg {leg.flight_id}: {result.message}",
                    conflicts=all_conflicts,
                )

        rotation.assigned_tail = tail_number

        aircraft = self._fleet.get(tail_number)
        if aircraft:
            aircraft.rotation_id = rotation_id
            aircraft.legs_remaining = len(rotation.legs)
            aircraft.leg_sequence = [leg.flight_id for leg in rotation.legs]

        return AssignmentResult(
            success=True,
            tail_number=tail_number,
            message=f"Assigned {tail_number} to rotation with {len(rotation.legs)} legs",
        )

    def get_rotation(self, rotation_id: str) -> Optional[Rotation]:
        """Get a rotation by ID."""
        return self._rotations.get(rotation_id)

    # -------------------------------------------------------------------------
    # Flight Status Updates
    # -------------------------------------------------------------------------

    def flight_departed(self, flight_id: str, actual_time: datetime) -> None:
        """Record flight departure."""
        flight = self._flights.get(flight_id)
        if not flight:
            return

        flight.actual_departure = actual_time
        flight.status = "DEPARTED"

        # Update aircraft status
        if flight.assigned_tail:
            aircraft = self._fleet.get(flight.assigned_tail)
            if aircraft:
                aircraft.availability = AircraftAvailability.FLYING
                aircraft.current_flight_id = flight_id

        logger.debug(f"Flight {flight_id} departed at {actual_time}")

    def flight_arrived(self, flight_id: str, actual_time: datetime) -> None:
        """Record flight arrival."""
        flight = self._flights.get(flight_id)
        if not flight:
            return

        flight.actual_arrival = actual_time
        flight.status = "ARRIVED"

        # Update aircraft status and location
        if flight.assigned_tail:
            aircraft = self._fleet.get(flight.assigned_tail)
            if aircraft:
                # Update location
                if aircraft.current_location:
                    self._aircraft_at_airport[aircraft.current_location].discard(aircraft.tail_number)
                aircraft.current_location = flight.destination
                self._aircraft_at_airport[flight.destination].add(aircraft.tail_number)

                # Update hours and cycles
                duration_hours = flight.duration_minutes / 60.0
                aircraft.flight_hours += duration_hours
                aircraft.cycles += 1
                aircraft.hours_to_next_check -= duration_hours
                aircraft.cycles_to_next_check -= 1

                # Update availability
                aircraft.availability = AircraftAvailability.TURNING
                aircraft.current_flight_id = None
                aircraft.last_arrival_time = actual_time

                # Check for next leg
                next_flights = [
                    f for f in self.get_flights_for_tail(aircraft.tail_number)
                    if f.status == "SCHEDULED" and f.scheduled_departure > actual_time
                ]
                if next_flights:
                    next_flights.sort(key=lambda f: f.scheduled_departure)
                    aircraft.next_flight_id = next_flights[0].flight_id
                else:
                    aircraft.availability = AircraftAvailability.AVAILABLE
                    aircraft.next_flight_id = None

        logger.debug(f"Flight {flight_id} arrived at {actual_time}")

    def flight_cancelled(self, flight_id: str, reason: str = "") -> None:
        """Cancel a flight and handle aircraft reassignment."""
        flight = self._flights.get(flight_id)
        if not flight:
            return

        flight.status = "CANCELLED"

        # Free up the aircraft
        if flight.assigned_tail:
            self.unassign_tail_from_flight(flight_id)

        logger.info(f"Flight {flight_id} cancelled: {reason}")

    # -------------------------------------------------------------------------
    # Aircraft Swaps (IROPS)
    # -------------------------------------------------------------------------

    def execute_swap(self, request: SwapRequest) -> AssignmentResult:
        """
        Execute an aircraft swap between flights.

        Used during irregular operations (IROPS) when an aircraft
        becomes unavailable and flights need to be reassigned.

        Args:
            request: Swap request details

        Returns:
            AssignmentResult
        """
        original = self._fleet.get(request.original_tail)
        replacement = self._fleet.get(request.replacement_tail)

        if not original:
            return AssignmentResult(
                success=False,
                message=f"Original aircraft {request.original_tail} not found",
            )

        if not replacement:
            return AssignmentResult(
                success=False,
                message=f"Replacement aircraft {request.replacement_tail} not found",
            )

        # Check replacement availability
        if replacement.availability not in {
            AircraftAvailability.AVAILABLE,
            AircraftAvailability.TURNING,
        }:
            return AssignmentResult(
                success=False,
                message=f"Replacement aircraft not available: {replacement.availability.name}",
            )

        # Collect affected flights
        affected_flight_ids = request.affected_flights or self._tail_to_flights.get(
            request.original_tail, []
        )

        # Filter to only future scheduled flights
        affected_flights = [
            self._flights[fid] for fid in affected_flight_ids
            if fid in self._flights and self._flights[fid].status == "SCHEDULED"
        ]

        if not affected_flights:
            return AssignmentResult(
                success=False,
                message="No affected flights to swap",
            )

        # Check for conflicts with replacement's schedule
        all_conflicts = []
        for flight in affected_flights:
            conflicts = self._check_time_conflicts(request.replacement_tail, flight)
            all_conflicts.extend(conflicts)

        if all_conflicts:
            return AssignmentResult(
                success=False,
                message="Replacement aircraft has schedule conflicts",
                conflicts=all_conflicts,
            )

        # Execute the swap
        for flight in affected_flights:
            self.unassign_tail_from_flight(flight.flight_id)
            result = self.assign_tail_to_flight(request.replacement_tail, flight.flight_id)
            if not result.success:
                # Rollback - this shouldn't happen since we checked conflicts
                logger.error(f"Swap failed mid-execution: {result.message}")
                return result

        self._swaps_executed += 1

        logger.info(
            f"Executed swap: {request.original_tail} -> {request.replacement_tail} "
            f"for {len(affected_flights)} flights ({request.reason})"
        )

        return AssignmentResult(
            success=True,
            tail_number=request.replacement_tail,
            message=f"Successfully swapped {len(affected_flights)} flights",
        )

    # -------------------------------------------------------------------------
    # Maintenance Integration
    # -------------------------------------------------------------------------

    def mark_aircraft_maintenance(
        self,
        tail_number: str,
        maintenance_type: MaintenanceType,
        duration_minutes: int,
    ) -> bool:
        """
        Mark an aircraft as entering maintenance.

        Args:
            tail_number: Aircraft registration
            maintenance_type: Type of maintenance
            duration_minutes: Expected duration

        Returns:
            True if successful
        """
        aircraft = self._fleet.get(tail_number)
        if not aircraft:
            return False

        if aircraft.availability == AircraftAvailability.FLYING:
            logger.warning(f"Cannot mark flying aircraft {tail_number} for maintenance")
            return False

        # Set maintenance status
        if maintenance_type == MaintenanceType.UNSCHEDULED:
            aircraft.availability = AircraftAvailability.AOG
        else:
            aircraft.availability = AircraftAvailability.MAINTENANCE

        # Calculate when aircraft will be available
        aircraft.estimated_available_time = self._current_time + timedelta(minutes=duration_minutes)

        # Cancel/reassign affected flights
        affected = [
            fid for fid in self._tail_to_flights.get(tail_number, [])
            if self._flights[fid].status == "SCHEDULED"
        ]

        logger.info(
            f"Aircraft {tail_number} entering {maintenance_type.name} "
            f"for {duration_minutes}min, {len(affected)} flights affected"
        )

        return True

    def mark_aircraft_available(self, tail_number: str) -> bool:
        """Mark an aircraft as available after maintenance."""
        aircraft = self._fleet.get(tail_number)
        if not aircraft:
            return False

        aircraft.availability = AircraftAvailability.AVAILABLE
        aircraft.estimated_available_time = None

        # Reset check counters if major maintenance was completed
        if aircraft.next_check_type in {MaintenanceType.A_CHECK, MaintenanceType.B_CHECK}:
            aircraft.hours_to_next_check = 500.0
            aircraft.cycles_to_next_check = 300

        logger.info(f"Aircraft {tail_number} returned to service")
        return True

    # -------------------------------------------------------------------------
    # Query Methods
    # -------------------------------------------------------------------------

    def get_available_aircraft(
        self,
        aircraft_type: Optional[str] = None,
        at_airport: Optional[str] = None,
        min_capacity: int = 0,
    ) -> List[AircraftFleet]:
        """
        Get available aircraft matching criteria.

        Args:
            aircraft_type: Filter by type (e.g., "B738")
            at_airport: Filter by location
            min_capacity: Minimum passenger capacity

        Returns:
            List of available aircraft
        """
        available = []

        for aircraft in self._fleet.values():
            # Check availability
            if aircraft.availability not in {
                AircraftAvailability.AVAILABLE,
                AircraftAvailability.TURNING,
            }:
                continue

            # Check type
            if aircraft_type and aircraft.aircraft_type != aircraft_type:
                continue

            # Check location
            if at_airport and aircraft.current_location != at_airport:
                continue

            # Check capacity
            if aircraft.passenger_capacity < min_capacity:
                continue

            available.append(aircraft)

        return available

    def get_aircraft_at_airport(self, airport: str) -> List[AircraftFleet]:
        """Get all aircraft currently at an airport."""
        tails = self._aircraft_at_airport.get(airport, set())
        return [self._fleet[tail] for tail in tails if tail in self._fleet]

    def get_aircraft_needing_maintenance(self) -> List[AircraftFleet]:
        """Get aircraft approaching maintenance due."""
        return [
            a for a in self._fleet.values()
            if a.hours_to_next_check < 50 or a.cycles_to_next_check < 30
        ]

    def get_unassigned_flights(
        self,
        within_hours: int = 24,
    ) -> List[FlightLeg]:
        """Get flights without tail assignments."""
        cutoff = self._current_time + timedelta(hours=within_hours)
        return [
            f for f in self._flights.values()
            if f.assigned_tail is None
            and f.status == "SCHEDULED"
            and f.scheduled_departure <= cutoff
        ]

    # -------------------------------------------------------------------------
    # Auto-Assignment
    # -------------------------------------------------------------------------

    def auto_assign_flights(
        self,
        flights: Optional[List[str]] = None,
        prefer_same_type: bool = True,
    ) -> Dict[str, AssignmentResult]:
        """
        Automatically assign tails to flights.

        Args:
            flights: Specific flight IDs to assign (or all unassigned)
            prefer_same_type: Prefer aircraft of same type family

        Returns:
            Dict of flight_id -> AssignmentResult
        """
        results = {}

        if flights is None:
            to_assign = self.get_unassigned_flights()
        else:
            to_assign = [self._flights[fid] for fid in flights if fid in self._flights]

        # Sort by departure time
        to_assign.sort(key=lambda f: f.scheduled_departure)

        for flight in to_assign:
            # Find best available aircraft
            available = self.get_available_aircraft(at_airport=flight.origin)

            if not available:
                results[flight.flight_id] = AssignmentResult(
                    success=False,
                    message=f"No aircraft available at {flight.origin}",
                )
                continue

            # Pick first available (could be smarter about type matching, etc.)
            best = available[0]
            results[flight.flight_id] = self.assign_tail_to_flight(
                best.tail_number, flight.flight_id
            )

        return results

    # -------------------------------------------------------------------------
    # Metrics
    # -------------------------------------------------------------------------

    def get_metrics(self) -> Dict[str, Any]:
        """Get scheduler metrics."""
        availability_counts = {}
        for status in AircraftAvailability:
            availability_counts[status.name] = sum(
                1 for a in self._fleet.values() if a.availability == status
            )

        return {
            "fleet_size": len(self._fleet),
            "total_flights": len(self._flights),
            "total_rotations": len(self._rotations),
            "assigned_flights": len(self._flight_to_tail),
            "unassigned_flights": len(self.get_unassigned_flights()),
            "availability_counts": availability_counts,
            "assignments_made": self._assignments_made,
            "swaps_executed": self._swaps_executed,
            "conflicts_prevented": self._conflicts_prevented,
        }


# =============================================================================
# Factory Functions
# =============================================================================

def create_aircraft(
    tail_number: str,
    aircraft_type: str,
    airline_code: str = "",
    current_location: str = "",
    passenger_capacity: int = 150,
) -> AircraftFleet:
    """
    Create a new aircraft for the fleet.

    Args:
        tail_number: Registration (e.g., "N12345")
        aircraft_type: ICAO type (e.g., "B738")
        airline_code: Operating airline
        current_location: Current airport location
        passenger_capacity: Passenger capacity

    Returns:
        New AircraftFleet instance
    """
    return AircraftFleet(
        tail_number=tail_number,
        aircraft_type=aircraft_type,
        airline_code=airline_code,
        current_location=current_location,
        passenger_capacity=passenger_capacity,
    )


def create_flight_leg(
    flight_number: str,
    origin: str,
    destination: str,
    departure_time: datetime,
    arrival_time: datetime,
    flight_id: Optional[str] = None,
) -> FlightLeg:
    """
    Create a flight leg.

    Args:
        flight_number: Display flight number
        origin: Origin airport ICAO
        destination: Destination airport ICAO
        departure_time: Scheduled departure
        arrival_time: Scheduled arrival
        flight_id: Optional ID (generated if not provided)

    Returns:
        New FlightLeg instance
    """
    return FlightLeg(
        flight_id=flight_id or str(uuid4()),
        flight_number=flight_number,
        origin=origin,
        destination=destination,
        scheduled_departure=departure_time,
        scheduled_arrival=arrival_time,
    )


def create_aircraft_scheduler() -> AircraftScheduler:
    """Create a new aircraft scheduler instance."""
    return AircraftScheduler()
