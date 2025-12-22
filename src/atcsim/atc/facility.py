"""
ATC Facility models.

Defines Tower, TRACON, and Center facilities with their
positions, sectors, and operations.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum, auto
from typing import Optional, Callable
from uuid import uuid4

from atcsim.entities.aircraft import Aircraft, Position3D, AircraftCategory
from atcsim.entities.airport import Airport
from atcsim.entities.clearance import Clearance, ClearanceType, ClearanceDelivery
from atcsim.atc.controller import (
    ControllerPosition,
    PositionType,
    PositionStatus,
    Frequency,
    SectorBoundary,
    HandoffManager,
    Handoff,
    WorkloadLevel,
)
from atcsim.atc.separation import SeparationManager, ConflictSeverity
from atcsim.atc.sequencing import (
    ArrivalSequencer,
    DepartureSequencer,
    FlowManager,
    SequenceEntry,
)
from atcsim.atc.fuel_priority import (
    FuelAwarePriorityManager,
    create_fuel_priority_manager,
)
from atcsim.atc.runway_config import (
    RunwayConfigurationManager,
    create_runway_config_manager,
)
from atcsim.atc.runway_suitability import (
    RunwaySuitabilityChecker,
    create_runway_suitability_checker,
)
from atcsim.atc.intersection_departures import (
    IntersectionDepartureManager,
    create_intersection_departure_manager,
)


logger = logging.getLogger(__name__)


# ============================================================================
# Departure Phase Tracking (Phase 5: FAA 7110.65 5-1-13 Compliance)
# ============================================================================


class DeparturePhase(Enum):
    """
    Departure phase tracking per FAA 7110.65 5-1-13.

    Tracks aircraft progress from preflight through departure control handoff.
    """

    PREFLIGHT = auto()  # Not yet cleared
    CLEARANCE = auto()  # At clearance delivery
    PUSHBACK = auto()  # Cleared for pushback
    TAXI = auto()  # Taxiing to runway
    HOLD_SHORT = auto()  # At runway hold line
    LINEUP = auto()  # Line up and wait
    TAKEOFF = auto()  # Rolling/airborne
    DEPARTURE = auto()  # With departure control


@dataclass
class DepartureFlowEntry:
    """
    Entry tracking a departure through the clearance flow.

    Maintains state for CD→GC→LC→DEP handoff orchestration.
    """

    callsign: str
    phase: DeparturePhase = DeparturePhase.PREFLIGHT

    # IFR clearance info
    ifr_clearance: Optional[Clearance] = None
    cleared_altitude: Optional[int] = None
    squawk_code: Optional[str] = None

    # Taxi/runway info
    runway: Optional[str] = None
    taxi_route: list[str] = field(default_factory=list)

    # SID info
    sid: Optional[str] = None
    departure_heading: Optional[float] = None

    # Frequencies
    departure_frequency: Optional[float] = None
    current_frequency: Optional[float] = None

    # Timing
    clearance_time: Optional[datetime] = None
    pushback_time: Optional[datetime] = None
    taxi_time: Optional[datetime] = None
    takeoff_time: Optional[datetime] = None
    handoff_time: Optional[datetime] = None

    # Position tracking for radar handoff
    last_position: Optional[Position3D] = None
    radar_identified: bool = False

    def get_elapsed_time(self, phase: DeparturePhase) -> Optional[timedelta]:
        """Get elapsed time since a specific phase began."""
        now = datetime.now()
        if phase == DeparturePhase.CLEARANCE and self.clearance_time:
            return now - self.clearance_time
        elif phase == DeparturePhase.PUSHBACK and self.pushback_time:
            return now - self.pushback_time
        elif phase == DeparturePhase.TAXI and self.taxi_time:
            return now - self.taxi_time
        elif phase == DeparturePhase.TAKEOFF and self.takeoff_time:
            return now - self.takeoff_time
        return None


@dataclass
class DepartureFlowController:
    """
    Controller for departure clearance flow orchestration.

    Manages the CD→GC→LC→DEP handoff sequence per FAA 7110.65 5-1-13.
    Coordinates between Tower and TRACON facilities for seamless handoffs.
    """

    airport_icao: str
    tower: Optional["Tower"] = None
    tracon: Optional["TRACON"] = None

    # Departure tracking
    departures: dict[str, DepartureFlowEntry] = field(default_factory=dict)

    # Configuration
    default_departure_altitude: int = 5000
    radar_contact_altitude: int = 500  # Altitude for radar identification

    def __post_init__(self):
        """Initialize departure flow controller."""
        # Starting squawk code: 1001 octal = 513 decimal
        # Transponder codes use octal digits (0-7 only)
        self._squawk_counter = 513

    def _generate_squawk(self) -> str:
        """Generate a unique squawk code using valid octal digits (0-7 only)."""
        while True:
            # Convert counter to 4-digit octal representation
            # Each digit must be 0-7 (transponder limitation)
            d1 = (self._squawk_counter // 512) % 8  # 8^3 position
            d2 = (self._squawk_counter // 64) % 8   # 8^2 position
            d3 = (self._squawk_counter // 8) % 8    # 8^1 position
            d4 = self._squawk_counter % 8           # 8^0 position

            squawk = f"{d1}{d2}{d3}{d4}"
            self._squawk_counter += 1

            # Wrap around: 7777 octal = 4095 decimal, back to 1001 octal = 513 decimal
            if self._squawk_counter > 4095:
                self._squawk_counter = 513

            # Skip special/reserved codes per AIM 4-1-20
            if squawk not in ("7500", "7600", "7700", "0000", "1200"):
                return squawk

    def register_departure(
        self,
        callsign: str,
        sid: Optional[str] = None,
        departure_heading: Optional[float] = None,
    ) -> DepartureFlowEntry:
        """
        Register a new departure for flow tracking.

        Args:
            callsign: Aircraft callsign.
            sid: Assigned SID (optional).
            departure_heading: Departure heading (optional).

        Returns:
            The created DepartureFlowEntry.
        """
        entry = DepartureFlowEntry(
            callsign=callsign,
            phase=DeparturePhase.PREFLIGHT,
            sid=sid,
            departure_heading=departure_heading,
        )
        self.departures[callsign] = entry
        logger.info(f"{self.airport_icao}: Registered departure {callsign}")
        return entry

    def issue_clearance(
        self,
        callsign: str,
        destination: str,
        route: Optional[list[str]] = None,
        altitude: Optional[int] = None,
        squawk: Optional[str] = None,
    ) -> tuple[bool, Optional[str]]:
        """
        Issue IFR clearance (Clearance Delivery).

        Transitions aircraft from PREFLIGHT to CLEARANCE phase.

        Args:
            callsign: Aircraft callsign.
            destination: Destination airport.
            route: Route of flight (optional).
            altitude: Cleared altitude (optional, uses default).
            squawk: Squawk code (optional, auto-generates).

        Returns:
            Tuple of (success, error_message).
        """
        entry = self.departures.get(callsign)
        if not entry:
            return False, f"No departure registered for {callsign}"

        if entry.phase != DeparturePhase.PREFLIGHT:
            return False, f"{callsign} already cleared (phase: {entry.phase.name})"

        # Generate squawk if not provided
        if squawk is None:
            squawk = self._generate_squawk()

        # Use default altitude if not specified
        if altitude is None:
            altitude = self.default_departure_altitude

        # Create clearance
        clearance = Clearance(
            clearance_type=ClearanceType.IFR_CLEARANCE,
            aircraft_callsign=callsign,
            issued_by="CD",
            fix=destination,
            route=route,
            altitude=altitude,
            squawk_code=squawk,
        )

        # Update entry
        entry.ifr_clearance = clearance
        entry.cleared_altitude = altitude
        entry.squawk_code = squawk
        entry.phase = DeparturePhase.CLEARANCE
        entry.clearance_time = datetime.now()

        logger.info(f"CD: Cleared {callsign} to {destination}, maintain {altitude}, squawk {squawk}")
        return True, None

    def approve_pushback(
        self,
        callsign: str,
    ) -> tuple[bool, Optional[str]]:
        """
        Approve pushback (Ground Control).

        Transitions aircraft from CLEARANCE to PUSHBACK phase.

        Args:
            callsign: Aircraft callsign.

        Returns:
            Tuple of (success, error_message).
        """
        entry = self.departures.get(callsign)
        if not entry:
            return False, f"No departure registered for {callsign}"

        if entry.phase != DeparturePhase.CLEARANCE:
            return False, f"{callsign} not ready for pushback (phase: {entry.phase.name})"

        entry.phase = DeparturePhase.PUSHBACK
        entry.pushback_time = datetime.now()

        logger.info(f"GC: {callsign} pushback approved")
        return True, None

    def issue_taxi(
        self,
        callsign: str,
        runway: str,
        taxi_route: list[str],
    ) -> tuple[bool, Optional[str]]:
        """
        Issue taxi clearance (Ground Control).

        Transitions aircraft from PUSHBACK to TAXI phase.

        Args:
            callsign: Aircraft callsign.
            runway: Assigned runway.
            taxi_route: List of taxiways.

        Returns:
            Tuple of (success, error_message).
        """
        entry = self.departures.get(callsign)
        if not entry:
            return False, f"No departure registered for {callsign}"

        if entry.phase != DeparturePhase.PUSHBACK:
            return False, f"{callsign} not ready for taxi (phase: {entry.phase.name})"

        entry.runway = runway
        entry.taxi_route = taxi_route
        entry.phase = DeparturePhase.TAXI
        entry.taxi_time = datetime.now()

        route_str = ", ".join(taxi_route) if taxi_route else "direct"
        logger.info(f"GC: {callsign} taxi via {route_str} to runway {runway}")
        return True, None

    def hold_short(
        self,
        callsign: str,
    ) -> tuple[bool, Optional[str]]:
        """
        Mark aircraft at runway hold line.

        Transitions aircraft from TAXI to HOLD_SHORT phase.

        Args:
            callsign: Aircraft callsign.

        Returns:
            Tuple of (success, error_message).
        """
        entry = self.departures.get(callsign)
        if not entry:
            return False, f"No departure registered for {callsign}"

        if entry.phase != DeparturePhase.TAXI:
            return False, f"{callsign} not taxiing (phase: {entry.phase.name})"

        entry.phase = DeparturePhase.HOLD_SHORT

        logger.info(f"LC: {callsign} holding short runway {entry.runway}")
        return True, None

    def line_up_and_wait(
        self,
        callsign: str,
    ) -> tuple[bool, Optional[str]]:
        """
        Issue line up and wait instruction (Local Control).

        Transitions aircraft from HOLD_SHORT to LINEUP phase.

        Args:
            callsign: Aircraft callsign.

        Returns:
            Tuple of (success, error_message).
        """
        entry = self.departures.get(callsign)
        if not entry:
            return False, f"No departure registered for {callsign}"

        if entry.phase != DeparturePhase.HOLD_SHORT:
            return False, f"{callsign} not at hold line (phase: {entry.phase.name})"

        entry.phase = DeparturePhase.LINEUP

        logger.info(f"LC: {callsign} runway {entry.runway} line up and wait")
        return True, None

    def issue_takeoff(
        self,
        callsign: str,
        heading: Optional[float] = None,
    ) -> tuple[bool, Optional[str]]:
        """
        Issue takeoff clearance (Local Control).

        Transitions aircraft from HOLD_SHORT or LINEUP to TAKEOFF phase.

        Args:
            callsign: Aircraft callsign.
            heading: Optional heading restriction.

        Returns:
            Tuple of (success, error_message).
        """
        entry = self.departures.get(callsign)
        if not entry:
            return False, f"No departure registered for {callsign}"

        if entry.phase not in (DeparturePhase.HOLD_SHORT, DeparturePhase.LINEUP):
            return False, f"{callsign} not ready for takeoff (phase: {entry.phase.name})"

        if heading:
            entry.departure_heading = heading

        entry.phase = DeparturePhase.TAKEOFF
        entry.takeoff_time = datetime.now()

        # Determine departure frequency
        if self.tracon:
            dep_pos = self.tracon.get_departure_position(
                self.airport_icao,
                heading=entry.departure_heading,
            )
            if dep_pos:
                pos = self.tracon.positions.get(dep_pos)
                if pos and pos.primary_frequency:
                    entry.departure_frequency = pos.primary_frequency.freq_mhz

        heading_str = f" fly heading {int(heading)}" if heading else ""
        logger.info(
            f"LC: {callsign} runway {entry.runway} cleared for takeoff{heading_str}, "
            f"contact departure on {entry.departure_frequency or 'assigned frequency'}"
        )
        return True, None

    def radar_identify(
        self,
        callsign: str,
        position: Position3D,
    ) -> tuple[bool, Optional[str]]:
        """
        Establish radar identification (DEP).

        Per FAA 7110.65 2-1-17, radar identification must be
        established before handoff.

        Args:
            callsign: Aircraft callsign.
            position: Current aircraft position.

        Returns:
            Tuple of (success, error_message).
        """
        entry = self.departures.get(callsign)
        if not entry:
            return False, f"No departure registered for {callsign}"

        if entry.phase != DeparturePhase.TAKEOFF:
            return False, f"{callsign} not airborne (phase: {entry.phase.name})"

        # Check altitude is sufficient for radar contact
        if position.altitude_msl < self.radar_contact_altitude:
            return False, f"{callsign} below radar contact altitude"

        entry.last_position = position
        entry.radar_identified = True

        logger.info(f"DEP: {callsign} radar contact, {int(position.altitude_msl)} feet")
        return True, None

    def handoff_to_departure(
        self,
        callsign: str,
    ) -> tuple[bool, Optional[str]]:
        """
        Complete handoff to departure control.

        Transitions aircraft from TAKEOFF to DEPARTURE phase.

        Args:
            callsign: Aircraft callsign.

        Returns:
            Tuple of (success, error_message).
        """
        entry = self.departures.get(callsign)
        if not entry:
            return False, f"No departure registered for {callsign}"

        if entry.phase != DeparturePhase.TAKEOFF:
            return False, f"{callsign} not taking off (phase: {entry.phase.name})"

        if not entry.radar_identified:
            return False, f"{callsign} not radar identified"

        entry.phase = DeparturePhase.DEPARTURE
        entry.handoff_time = datetime.now()

        # Track in TRACON if available
        if self.tracon:
            dep_pos = self.tracon.get_departure_position(
                self.airport_icao,
                heading=entry.departure_heading,
            )
            if dep_pos:
                logger.info(
                    f"DEP: {callsign} with {dep_pos}, "
                    f"climb and maintain {entry.cleared_altitude}"
                )

        return True, None

    def get_departure(self, callsign: str) -> Optional[DepartureFlowEntry]:
        """Get departure flow entry for an aircraft."""
        return self.departures.get(callsign)

    def remove_departure(self, callsign: str) -> bool:
        """Remove a departure from tracking."""
        if callsign in self.departures:
            del self.departures[callsign]
            return True
        return False

    def get_departures_by_phase(
        self, phase: DeparturePhase
    ) -> list[DepartureFlowEntry]:
        """Get all departures in a specific phase."""
        return [e for e in self.departures.values() if e.phase == phase]

    def get_flow_statistics(self) -> dict:
        """Get flow controller statistics."""
        phase_counts = {}
        for phase in DeparturePhase:
            phase_counts[phase.name] = len(self.get_departures_by_phase(phase))

        # Calculate average times
        taxi_times = []
        for entry in self.departures.values():
            if entry.taxi_time and entry.takeoff_time:
                taxi_times.append((entry.takeoff_time - entry.taxi_time).total_seconds())

        return {
            "airport": self.airport_icao,
            "total_departures": len(self.departures),
            "phase_counts": phase_counts,
            "avg_taxi_time_seconds": sum(taxi_times) / len(taxi_times) if taxi_times else 0,
        }


class FacilityType(Enum):
    """Type of ATC facility."""

    TOWER = auto()  # Airport Traffic Control Tower
    TRACON = auto()  # Terminal Radar Approach Control
    CENTER = auto()  # Air Route Traffic Control Center (ARTCC)
    FSS = auto()  # Flight Service Station
    COMBINED = auto()  # Combined Tower/TRACON


class FacilityStatus(Enum):
    """Operating status of a facility."""

    OPEN = auto()  # Full operations
    REDUCED = auto()  # Reduced staffing/operations
    ATC_ZERO = auto()  # No ATC services available
    CLOSED = auto()  # Facility closed


@dataclass
class Sector:
    """
    An airspace sector within a facility.

    Sectors are the fundamental unit of airspace control.
    """

    id: str
    name: str
    facility: str

    # Airspace
    boundary: SectorBoundary
    floor_ft: int
    ceiling_ft: int

    # Parent/child relationships
    parent_sector: Optional[str] = None
    child_sectors: list[str] = field(default_factory=list)

    # Assigned position
    assigned_position: Optional[str] = None

    # Traffic info
    aircraft_count: int = 0
    entry_points: list[str] = field(default_factory=list)  # Fix names
    exit_points: list[str] = field(default_factory=list)

    def contains(self, position: Position3D) -> bool:
        """Check if position is within this sector."""
        return self.boundary.contains(position)


@dataclass
class ATCFacility:
    """
    Base class for ATC facilities.

    Manages positions, sectors, and coordination.
    """

    id: str = field(default_factory=lambda: str(uuid4()))

    # Identification
    name: str = ""
    facility_type: FacilityType = FacilityType.TRACON
    identifier: str = ""  # e.g., "N90", "ZNY", "JFK"

    # Status
    status: FacilityStatus = FacilityStatus.OPEN

    # Radar availability per FAA 7110.65 Chapter 6
    radar_available: bool = True
    radar_failure_time: Optional[datetime] = None

    def is_radar_operational(self) -> bool:
        """
        Check if radar is available for this facility.

        Per FAA 7110.65 Chapter 6, non-radar separation standards
        apply when radar is unavailable.
        """
        return self.radar_available

    def set_radar_failure(self) -> None:
        """
        Mark radar as failed.

        Triggers transition to non-radar separation standards.
        """
        self.radar_available = False
        self.radar_failure_time = datetime.now()
        logger.warning(
            f"{self.identifier}: RADAR FAILURE - "
            f"transitioning to non-radar separation"
        )

    def restore_radar(self) -> None:
        """Restore radar service."""
        self.radar_available = True
        self.radar_failure_time = None
        logger.info(f"{self.identifier}: Radar service restored")

    # Coverage
    primary_airport: Optional[str] = None  # For towers
    airports_served: list[str] = field(default_factory=list)  # For TRACONs

    # Positions
    positions: dict[str, ControllerPosition] = field(default_factory=dict)

    # Sectors
    sectors: dict[str, Sector] = field(default_factory=dict)

    # Frequencies
    frequencies: dict[str, Frequency] = field(default_factory=dict)

    # Managers
    handoff_manager: HandoffManager = field(default_factory=HandoffManager)
    separation_manager: Optional[SeparationManager] = None

    # Operational managers (integrated in Phase 2.2)
    fuel_priority_manager: Optional[FuelAwarePriorityManager] = None
    runway_config_manager: Optional[RunwayConfigurationManager] = None
    runway_suitability_checker: Optional[RunwaySuitabilityChecker] = None
    intersection_manager: Optional[IntersectionDepartureManager] = None

    # Aircraft tracking
    aircraft_tracked: dict[str, str] = field(default_factory=dict)  # callsign -> position_id

    # Timing
    opened_at: Optional[datetime] = None

    def initialize_operational_managers(
        self,
        airport_id: Optional[str] = None,
        runways: Optional[list[str]] = None,
    ) -> None:
        """
        Initialize operational managers for the facility.

        Creates and configures fuel priority, runway configuration,
        runway suitability, and intersection departure managers.

        Args:
            airport_id: Airport ICAO code (defaults to primary_airport)
            runways: List of runway identifiers
        """
        airport_id = airport_id or self.primary_airport or self.identifier

        # Initialize fuel priority manager
        if self.fuel_priority_manager is None:
            self.fuel_priority_manager = create_fuel_priority_manager()
            logger.debug(f"{self.identifier}: Fuel priority manager initialized")

        # Initialize runway configuration manager
        if self.runway_config_manager is None and runways:
            self.runway_config_manager = create_runway_config_manager(
                airport_id=airport_id,
                available_runways=runways,
            )
            logger.debug(f"{self.identifier}: Runway config manager initialized")

        # Initialize runway suitability checker
        if self.runway_suitability_checker is None:
            self.runway_suitability_checker = create_runway_suitability_checker()
            logger.debug(f"{self.identifier}: Runway suitability checker initialized")

        # Initialize intersection departure manager
        if self.intersection_manager is None and runways:
            self.intersection_manager = create_intersection_departure_manager(
                airport_id=airport_id,
            )
            logger.debug(f"{self.identifier}: Intersection departure manager initialized")

        logger.info(f"{self.identifier}: Operational managers initialized")

    def add_position(self, position: ControllerPosition) -> None:
        """Add a controller position to the facility."""
        position.facility = self.identifier
        self.positions[position.position_id] = position

    def add_sector(self, sector: Sector) -> None:
        """Add a sector to the facility."""
        self.sectors[sector.id] = sector

    def get_position_for_aircraft(self, aircraft: Aircraft) -> Optional[ControllerPosition]:
        """Get the position responsible for an aircraft."""
        position_id = self.aircraft_tracked.get(aircraft.callsign)
        if position_id:
            return self.positions.get(position_id)
        return None

    def get_sector_for_position(self, position: Position3D) -> Optional[Sector]:
        """Get the sector containing a position."""
        for sector in self.sectors.values():
            if sector.contains(position):
                return sector
        return None

    def track_aircraft(
        self,
        aircraft: Aircraft,
        position_id: Optional[str] = None,
    ) -> None:
        """
        Start tracking an aircraft.

        Args:
            aircraft: Aircraft to track
            position_id: Position to assign (auto-assigns if None)
        """
        if position_id is None:
            # Find appropriate position based on aircraft position
            sector = self.get_sector_for_position(aircraft.state.position)
            if sector and sector.assigned_position:
                position_id = sector.assigned_position
            else:
                # Use first open position
                for pos in self.positions.values():
                    if pos.status == PositionStatus.OPEN:
                        position_id = pos.position_id
                        break

        if position_id:
            self.aircraft_tracked[aircraft.callsign] = position_id
            pos = self.positions.get(position_id)
            if pos:
                pos.add_aircraft(aircraft.callsign)

            if self.separation_manager:
                self.separation_manager.add_aircraft(aircraft)

            logger.info(f"{self.identifier} tracking {aircraft.callsign} on {position_id}")

    def drop_track(self, callsign: str) -> None:
        """Stop tracking an aircraft."""
        position_id = self.aircraft_tracked.get(callsign)
        if position_id:
            pos = self.positions.get(position_id)
            if pos:
                pos.remove_aircraft(callsign)

            if self.separation_manager:
                self.separation_manager.remove_aircraft(callsign)

            del self.aircraft_tracked[callsign]
            logger.info(f"{self.identifier} dropped track on {callsign}")

    def initiate_handoff(
        self,
        callsign: str,
        to_position_id: str,
        aircraft: Optional[Aircraft] = None,
        validate: bool = False,
    ) -> Optional[Handoff]:
        """Initiate a handoff within the facility."""
        from_position_id = self.aircraft_tracked.get(callsign)
        if not from_position_id:
            logger.warning(f"Cannot handoff {callsign} - not tracking")
            return None

        from_pos = self.positions.get(from_position_id)
        to_pos = self.positions.get(to_position_id)

        if not from_pos or not to_pos:
            return None

        # Intra-facility handoffs skip validation by default since they're
        # always between adjacent positions
        handoff, error = self.handoff_manager.initiate_handoff(
            callsign, from_pos, to_pos, aircraft, validate=validate
        )
        if error:
            logger.warning(f"Handoff validation failed: {error}")
        return handoff

    def accept_handoff(self, callsign: str) -> Optional[Handoff]:
        """Accept a handoff."""
        handoff = self.handoff_manager.get_handoff(callsign)
        if not handoff:
            return None

        from_pos = self.positions.get(handoff.from_position)
        to_pos = self.positions.get(handoff.to_position)

        if from_pos and to_pos:
            return self.handoff_manager.accept_handoff(callsign, from_pos, to_pos)
        return None

    def complete_handoff(self, callsign: str) -> Optional[Handoff]:
        """Complete a handoff."""
        handoff = self.handoff_manager.get_handoff(callsign)
        if not handoff:
            return None

        from_pos = self.positions.get(handoff.from_position)
        to_pos = self.positions.get(handoff.to_position)

        if from_pos and to_pos:
            result = self.handoff_manager.complete_handoff(callsign, from_pos, to_pos)
            if result:
                self.aircraft_tracked[callsign] = handoff.to_position
            return result
        return None

    def check_conflicts(self) -> list[tuple[str, str, ConflictSeverity]]:
        """Check for separation conflicts."""
        if not self.separation_manager:
            return []

        conflicts = []
        states = self.separation_manager.check_all_separations()

        for state in states:
            if state.severity in (ConflictSeverity.WARNING, ConflictSeverity.VIOLATION):
                conflicts.append((state.aircraft1, state.aircraft2, state.severity))

        return conflicts

    def get_statistics(self) -> dict:
        """Get facility statistics."""
        open_positions = sum(
            1 for p in self.positions.values()
            if p.status == PositionStatus.OPEN
        )
        total_aircraft = len(self.aircraft_tracked)
        pending_handoffs = sum(
            p.pending_handoffs for p in self.positions.values()
        )

        return {
            "facility": self.identifier,
            "type": self.facility_type.name,
            "status": self.status.name,
            "positions_open": open_positions,
            "total_positions": len(self.positions),
            "aircraft_tracked": total_aircraft,
            "pending_handoffs": pending_handoffs,
        }


class Tower(ATCFacility):
    """
    Airport Traffic Control Tower.

    Handles ground movement, runway operations, and local traffic.
    """

    def __init__(
        self,
        airport: Airport,
        name: Optional[str] = None,
    ):
        """
        Initialize tower facility.

        Args:
            airport: Airport this tower controls
            name: Tower name (defaults to airport name + Tower)
        """
        super().__init__()
        self.facility_type = FacilityType.TOWER
        self.identifier = airport.icao
        self.name = name or f"{airport.name} Tower"
        self.primary_airport = airport.icao

        self._airport = airport
        self.separation_manager = SeparationManager(is_terminal=True)

        # Clearance delivery
        self.clearance_delivery = ClearanceDelivery(facility=self.identifier)

        # Create standard tower positions
        self._create_tower_positions(airport)

    def _create_tower_positions(self, airport: Airport) -> None:
        """Create standard tower positions."""
        # Clearance Delivery
        cd = ControllerPosition(
            position_id="CD",
            position_type=PositionType.CLEARANCE_DELIVERY,
            primary_frequency=Frequency(121.65, f"{airport.icao} Clearance"),
        )
        self.add_position(cd)

        # Ground Control
        gc = ControllerPosition(
            position_id="GC",
            position_type=PositionType.GROUND_CONTROL,
            primary_frequency=Frequency(121.9, f"{airport.icao} Ground"),
        )
        self.add_position(gc)

        # Local Control (Tower)
        lc = ControllerPosition(
            position_id="LC",
            position_type=PositionType.LOCAL_CONTROL,
            primary_frequency=Frequency(119.1, f"{airport.icao} Tower"),
        )
        self.add_position(lc)

    def issue_ifr_clearance(
        self,
        aircraft: Aircraft,
        destination: str,
        route: Optional[list[str]] = None,
        altitude: int = 0,
        squawk: str = "1200",
    ) -> Clearance:
        """Issue an IFR clearance to an aircraft."""
        clearance = Clearance(
            clearance_type=ClearanceType.IFR_CLEARANCE,
            aircraft_callsign=aircraft.callsign,
            issued_by="CD",
            fix=destination,
            route=route,
            altitude=altitude,
            squawk_code=squawk,
        )

        self.clearance_delivery.issue(clearance)
        logger.info(f"IFR clearance issued to {aircraft.callsign}: {clearance.to_phraseology()}")

        return clearance

    def issue_taxi_clearance(
        self,
        aircraft: Aircraft,
        runway: str,
        taxi_route: list[str],
    ) -> Clearance:
        """Issue taxi clearance."""
        clearance = Clearance(
            clearance_type=ClearanceType.TAXI,
            aircraft_callsign=aircraft.callsign,
            issued_by="GC",
            runway=runway,
            taxi_route=taxi_route,
        )

        self.clearance_delivery.issue(clearance)
        return clearance

    def issue_takeoff_clearance(
        self,
        aircraft: Aircraft,
        runway: str,
        heading: Optional[int] = None,
    ) -> Clearance:
        """Issue takeoff clearance."""
        clearance = Clearance(
            clearance_type=ClearanceType.TAKEOFF,
            aircraft_callsign=aircraft.callsign,
            issued_by="LC",
            runway=runway,
            heading=heading,
        )

        self.clearance_delivery.issue(clearance)
        logger.info(f"Takeoff clearance issued to {aircraft.callsign} runway {runway}")

        return clearance

    def issue_landing_clearance(
        self,
        aircraft: Aircraft,
        runway: str,
    ) -> Clearance:
        """Issue landing clearance."""
        clearance = Clearance(
            clearance_type=ClearanceType.LAND,
            aircraft_callsign=aircraft.callsign,
            issued_by="LC",
            runway=runway,
        )

        self.clearance_delivery.issue(clearance)
        logger.info(f"Landing clearance issued to {aircraft.callsign} runway {runway}")

        return clearance


class TRACON(ATCFacility):
    """
    Terminal Radar Approach Control.

    Handles arrivals, departures, and overflights in terminal airspace.
    """

    def __init__(
        self,
        identifier: str,
        name: str,
        airports: list[str],
        boundary: SectorBoundary,
    ):
        """
        Initialize TRACON.

        Args:
            identifier: TRACON identifier (e.g., "N90")
            name: TRACON name
            airports: List of airports served
            boundary: Airspace boundary
        """
        super().__init__()
        self.facility_type = FacilityType.TRACON
        self.identifier = identifier
        self.name = name
        self.airports_served = airports
        self._boundary = boundary

        self.separation_manager = SeparationManager(is_terminal=True)

        # Arrival/departure sequencing per airport
        self._arrival_sequencers: dict[str, ArrivalSequencer] = {}
        self._departure_sequencers: dict[str, DepartureSequencer] = {}
        self._flow_managers: dict[str, FlowManager] = {}

        # DEP sector boundaries (Phase 4: FAA 7110.65 2-1-17)
        self._dep_sectors: dict[str, SectorBoundary] = {}

        # Airport to default DEP position mapping
        self._airport_dep_default: dict[str, str] = {}

    def add_airport_sequencing(
        self,
        airport_icao: str,
        arrival_runways: list[str],
        departure_runways: list[str],
    ) -> None:
        """Set up sequencing for an airport."""
        arr_seq = ArrivalSequencer(
            airport_icao,
            arrival_runways,
            self.separation_manager,
        )
        dep_seq = DepartureSequencer(
            airport_icao,
            departure_runways,
            self.separation_manager,
        )
        flow_mgr = FlowManager(airport_icao, arr_seq, dep_seq)

        self._arrival_sequencers[airport_icao] = arr_seq
        self._departure_sequencers[airport_icao] = dep_seq
        self._flow_managers[airport_icao] = flow_mgr

    def get_arrival_sequencer(self, airport: str) -> Optional[ArrivalSequencer]:
        """Get arrival sequencer for an airport."""
        return self._arrival_sequencers.get(airport)

    def get_departure_sequencer(self, airport: str) -> Optional[DepartureSequencer]:
        """Get departure sequencer for an airport."""
        return self._departure_sequencers.get(airport)

    def get_flow_manager(self, airport: str) -> Optional[FlowManager]:
        """Get flow manager for an airport."""
        return self._flow_managers.get(airport)

    def sequence_arrival(
        self,
        aircraft: Aircraft,
        airport: str,
        runway: Optional[str] = None,
    ) -> Optional[SequenceEntry]:
        """Add aircraft to arrival sequence."""
        sequencer = self._arrival_sequencers.get(airport)
        if sequencer:
            return sequencer.add_arrival(aircraft, runway)
        return None

    def release_departure(
        self,
        aircraft: Aircraft,
        airport: str,
    ) -> Optional[SequenceEntry]:
        """Release a departure."""
        sequencer = self._departure_sequencers.get(airport)
        if sequencer:
            return sequencer.release_departure(aircraft.callsign)
        return None

    def issue_approach_clearance(
        self,
        aircraft: Aircraft,
        approach: str,
        runway: str,
    ) -> Clearance:
        """Issue approach clearance."""
        clearance = Clearance(
            clearance_type=ClearanceType.APPROACH,
            aircraft_callsign=aircraft.callsign,
            issued_by=self.identifier,
            approach=approach,
            runway=runway,
        )

        # Mark in sequence
        for seq in self._arrival_sequencers.values():
            entry = seq.get_entry(aircraft.callsign)
            if entry:
                seq.clear_for_approach(aircraft.callsign)
                break

        logger.info(f"Approach clearance: {aircraft.callsign} cleared {approach} runway {runway}")
        return clearance

    def issue_altitude(
        self,
        aircraft: Aircraft,
        altitude: int,
        climb: bool = True,
    ) -> Clearance:
        """Issue climb or descend clearance."""
        clearance = Clearance(
            clearance_type=ClearanceType.CLIMB_MAINTAIN if climb else ClearanceType.DESCEND_MAINTAIN,
            aircraft_callsign=aircraft.callsign,
            issued_by=self.identifier,
            altitude=altitude,
        )
        return clearance

    def issue_heading(
        self,
        aircraft: Aircraft,
        heading: int,
    ) -> Clearance:
        """Issue heading clearance."""
        clearance = Clearance(
            clearance_type=ClearanceType.HEADING,
            aircraft_callsign=aircraft.callsign,
            issued_by=self.identifier,
            heading=heading,
        )
        return clearance

    def issue_direct(
        self,
        aircraft: Aircraft,
        fix: str,
    ) -> Clearance:
        """Issue direct-to clearance."""
        clearance = Clearance(
            clearance_type=ClearanceType.DIRECT,
            aircraft_callsign=aircraft.callsign,
            issued_by=self.identifier,
            fix=fix,
        )
        return clearance

    # =========================================================================
    # DEP Sector Management (Phase 4: FAA 7110.65 2-1-17 Compliance)
    # =========================================================================

    def set_dep_sectors(self, sectors: dict[str, SectorBoundary]) -> None:
        """
        Configure DEP sector geographic boundaries.

        Args:
            sectors: Dict mapping DEP position IDs to their sector boundaries.
        """
        self._dep_sectors = sectors
        logger.info(
            f"{self.identifier}: Configured {len(sectors)} DEP sectors: "
            f"{list(sectors.keys())}"
        )

    def set_airport_dep_default(self, airport: str, dep_position: str) -> None:
        """
        Set the default DEP position for an airport.

        Used when geographic boundaries don't determine the DEP position
        (e.g., aircraft still on ground, heading unknown).

        Args:
            airport: Airport ICAO code.
            dep_position: Default DEP position ID for this airport.
        """
        self._airport_dep_default[airport] = dep_position

    def get_departure_position(
        self,
        airport: str,
        heading: Optional[float] = None,
        altitude: Optional[int] = None,
        position: Optional[Position3D] = None,
    ) -> Optional[str]:
        """
        Determine the appropriate DEP position for a departure.

        Per FAA 7110.65 2-1-17, departures must be handed off to the
        appropriate departure control position based on their location
        and direction of flight.

        Args:
            airport: Departure airport ICAO code.
            heading: Departure heading in degrees (optional).
            altitude: Current altitude in feet MSL (optional).
            position: Aircraft position (optional, overrides airport lookup).

        Returns:
            DEP position ID, or None if no appropriate position found.
        """
        # If we have a position, check which DEP sector contains it
        if position and self._dep_sectors:
            for dep_id, boundary in self._dep_sectors.items():
                if boundary.contains(position):
                    return dep_id

        # If no position match but we have heading, use heading-based assignment
        if heading is not None and airport:
            return self._get_dep_by_heading(airport, heading)

        # Fall back to airport default
        if airport in self._airport_dep_default:
            return self._airport_dep_default[airport]

        # Last resort: return first DEP position for airport prefix
        airport_prefix = airport.replace("K", "")  # KJFK -> JFK
        for pos_id in self.positions:
            if pos_id.startswith(airport_prefix) and pos_id.endswith("_DEP"):
                return pos_id

        return None

    def _get_dep_by_heading(self, airport: str, heading: float) -> Optional[str]:
        """
        Determine DEP position based on departure heading.

        Uses heading quadrants to assign departures:
        - N90: East/South headings -> JFK_DEP, North -> LGA_DEP, West -> EWR_DEP
        - PHL: North -> PHL_DEP_N, South -> PHL_DEP_S

        Args:
            airport: Departure airport ICAO code.
            heading: Departure heading in degrees.

        Returns:
            DEP position ID based on heading.
        """
        # Normalize heading to 0-360
        heading = heading % 360

        # N90 TRACON heading assignments
        if self.identifier == "N90":
            if airport in ("KJFK",):
                # JFK departures - all to JFK_DEP initially
                return "JFK_DEP"
            elif airport in ("KLGA",):
                # LGA departures - all to LGA_DEP initially
                return "LGA_DEP"
            elif airport in ("KEWR", "KTEB"):
                # Newark/Teterboro - all to EWR_DEP initially
                return "EWR_DEP"
            else:
                # Other airports - determine by heading
                if 45 <= heading < 135:
                    return "JFK_DEP"  # Eastbound
                elif 135 <= heading < 225:
                    return "JFK_DEP"  # Southbound
                elif 225 <= heading < 315:
                    return "EWR_DEP"  # Westbound
                else:
                    return "LGA_DEP"  # Northbound

        # PHL TRACON heading assignments
        elif self.identifier == "PHL":
            if 315 <= heading or heading < 135:
                return "PHL_DEP_N"  # Northbound (NE, N, NW quadrants)
            else:
                return "PHL_DEP_S"  # Southbound

        # Single DEP position TRACONs
        for pos_id in self.positions:
            if pos_id.endswith("_DEP"):
                return pos_id

        return None

    def get_dep_sector_for_position(
        self, position: Position3D
    ) -> Optional[tuple[str, SectorBoundary]]:
        """
        Find the DEP sector containing a position.

        Args:
            position: Aircraft position to check.

        Returns:
            Tuple of (DEP position ID, sector boundary), or None.
        """
        for dep_id, boundary in self._dep_sectors.items():
            if boundary.contains(position):
                return (dep_id, boundary)
        return None

    def get_dep_statistics(self) -> dict:
        """
        Get DEP sector statistics.

        Returns:
            Dict with DEP sector configuration and aircraft counts.
        """
        stats = {
            "tracon": self.identifier,
            "dep_sectors": list(self._dep_sectors.keys()),
            "airport_defaults": dict(self._airport_dep_default),
            "aircraft_per_dep": {},
        }

        # Count aircraft per DEP position
        for callsign, pos_id in self.aircraft_tracked.items():
            if pos_id.endswith("_DEP"):
                if pos_id not in stats["aircraft_per_dep"]:
                    stats["aircraft_per_dep"][pos_id] = 0
                stats["aircraft_per_dep"][pos_id] += 1

        return stats


class Center(ATCFacility):
    """
    Air Route Traffic Control Center (ARTCC).

    Handles enroute traffic between terminal areas.
    """

    def __init__(
        self,
        identifier: str,
        name: str,
        boundary: SectorBoundary,
    ):
        """
        Initialize ARTCC.

        Args:
            identifier: Center identifier (e.g., "ZNY")
            name: Center name
            boundary: Airspace boundary
        """
        super().__init__()
        self.facility_type = FacilityType.CENTER
        self.identifier = identifier
        self.name = name
        self._boundary = boundary

        self.separation_manager = SeparationManager(is_terminal=False)

    def create_sector(
        self,
        sector_id: str,
        name: str,
        boundary: SectorBoundary,
        floor_ft: int,
        ceiling_ft: int,
    ) -> Sector:
        """Create a sector within the center."""
        sector = Sector(
            id=sector_id,
            name=name,
            facility=self.identifier,
            boundary=boundary,
            floor_ft=floor_ft,
            ceiling_ft=ceiling_ft,
        )
        self.add_sector(sector)

        # Create position for sector
        position = ControllerPosition(
            position_id=f"R{sector_id}",
            position_type=PositionType.RADAR,
            sector=sector_id,
        )
        self.add_position(position)
        sector.assigned_position = position.position_id

        return sector


# ============================================================================
# DEP Sector Boundaries (Phase 4: FAA 7110.65 2-1-17 Compliance)
# ============================================================================


def create_n90_dep_sectors() -> dict[str, SectorBoundary]:
    """
    Create DEP sector geographic boundaries for N90 TRACON.

    Per FAA 7110.65 2-1-17, radar identification must be established
    before handoff. DEP sectors define geographic areas of responsibility
    for departure control positions.

    Boundaries based on departure corridor assignments:
    - JFK_DEP: Southeast quadrant, covers JFK departures to south/east
    - LGA_DEP: Northeast quadrant, covers LGA departures and north traffic
    - EWR_DEP: West quadrant, covers EWR/TEB departures to west/south

    Returns:
        Dict mapping DEP position IDs to their sector boundaries.
    """
    return {
        # JFK Departure: Southeast sector
        # Handles JFK departures climbing to the east (Kennedy departure fix)
        # and southbound traffic via MERIT, HAPIE, etc.
        # Ceiling 13000ft per N90 operational standards (ATC specialist review)
        # North boundary at 40.75 to avoid overlap with LGA_DEP
        "JFK_DEP": SectorBoundary(
            north_lat=40.75,
            south_lat=40.40,
            east_lon=-73.20,
            west_lon=-73.90,
            floor_ft=0,
            ceiling_ft=13000,
        ),
        # LGA Departure: Northeast sector
        # Handles LGA departures and traffic to the north (HAARP, GREKI, etc.)
        # Also covers HPN traffic transiting through
        # Ceiling 13000ft per N90 operational standards (ATC specialist review)
        "LGA_DEP": SectorBoundary(
            north_lat=41.20,
            south_lat=40.75,
            east_lon=-73.50,
            west_lon=-74.00,
            floor_ft=0,
            ceiling_ft=13000,
        ),
        # EWR Departure: West sector
        # Handles EWR/TEB departures to the west and southwest (LINDEN, COATE, etc.)
        # Ceiling 13000ft per N90 operational standards (ATC specialist review)
        "EWR_DEP": SectorBoundary(
            north_lat=41.00,
            south_lat=40.50,
            east_lon=-74.00,
            west_lon=-74.50,
            floor_ft=0,
            ceiling_ft=13000,
        ),
    }


def create_phl_dep_sectors() -> dict[str, SectorBoundary]:
    """
    Create DEP sector geographic boundaries for PHL TRACON.

    Philadelphia has split north/south departure positions to handle
    traffic to NYC area (north) and DC/south (south).

    Returns:
        Dict mapping DEP position IDs to their sector boundaries.
    """
    return {
        # PHL Departure North: Handles northbound traffic to N90
        "PHL_DEP_N": SectorBoundary(
            north_lat=40.40,
            south_lat=39.95,
            east_lon=-74.50,
            west_lon=-75.50,
            floor_ft=0,
            ceiling_ft=6000,
        ),
        # PHL Departure South: Handles southbound traffic to ZDC
        "PHL_DEP_S": SectorBoundary(
            north_lat=39.95,
            south_lat=39.40,
            east_lon=-74.50,
            west_lon=-76.00,
            floor_ft=0,
            ceiling_ft=6000,
        ),
    }


def create_midwest_dep_sectors() -> dict[str, dict[str, SectorBoundary]]:
    """
    Create DEP sector boundaries for Midwest TRACONs.

    Returns:
        Dict mapping TRACON identifier to DEP position boundaries.
    """
    return {
        # Cleveland TRACON
        "CLE": {
            "CLE_DEP": SectorBoundary(
                north_lat=42.0,
                south_lat=41.0,
                east_lon=-80.5,
                west_lon=-82.5,
                floor_ft=0,
                ceiling_ft=6000,
            ),
        },
        # Detroit TRACON
        "D21": {
            "D21_DEP": SectorBoundary(
                north_lat=42.8,
                south_lat=42.0,
                east_lon=-82.5,
                west_lon=-84.5,
                floor_ft=0,
                ceiling_ft=6000,
            ),
        },
        # Pittsburgh TRACON
        "PIT": {
            "PIT_DEP": SectorBoundary(
                north_lat=41.0,
                south_lat=40.0,
                east_lon=-79.0,
                west_lon=-81.0,
                floor_ft=0,
                ceiling_ft=6000,
            ),
        },
        # Indianapolis TRACON
        "IND": {
            "IND_DEP": SectorBoundary(
                north_lat=40.3,
                south_lat=39.4,
                east_lon=-85.5,
                west_lon=-87.0,
                floor_ft=0,
                ceiling_ft=6000,
            ),
        },
        # Columbus TRACON
        "CMH": {
            "CMH_DEP": SectorBoundary(
                north_lat=40.5,
                south_lat=39.6,
                east_lon=-82.3,
                west_lon=-83.5,
                floor_ft=0,
                ceiling_ft=6000,
            ),
        },
        # Buffalo TRACON
        "BUF": {
            "BUF_DEP": SectorBoundary(
                north_lat=43.5,
                south_lat=42.6,
                east_lon=-77.5,
                west_lon=-79.5,
                floor_ft=0,
                ceiling_ft=6000,
            ),
        },
    }


def create_n90_tracon() -> TRACON:
    """
    Create the N90 New York TRACON.

    N90 handles terminal traffic for:
    - JFK, LGA, EWR, TEB, HPN, ISP, FRG, and others
    """
    # N90 approximate boundary
    boundary = SectorBoundary(
        north_lat=41.5,
        south_lat=40.0,
        east_lon=-72.5,
        west_lon=-74.5,
        floor_ft=0,
        ceiling_ft=17000,
    )

    tracon = TRACON(
        identifier="N90",
        name="New York TRACON",
        airports=["KJFK", "KLGA", "KEWR", "KTEB"],
        boundary=boundary,
    )

    # Set up sequencing for major airports
    tracon.add_airport_sequencing(
        "KJFK",
        arrival_runways=["04L", "04R", "13L", "13R", "22L", "22R", "31L", "31R"],
        departure_runways=["04L", "13L", "22R", "31L"],
    )

    tracon.add_airport_sequencing(
        "KLGA",
        arrival_runways=["04", "13", "22", "31"],
        departure_runways=["04", "13", "22", "31"],
    )

    # KEWR runway config - NOTE: Runway 11/29 does NOT exist at EWR
    # Verified by ATC specialist review
    tracon.add_airport_sequencing(
        "KEWR",
        arrival_runways=["04L", "04R", "22L", "22R"],
        departure_runways=["04L", "04R", "22L", "22R"],
    )

    # KTEB runway config - General Aviation / Business Aviation
    # No ILS - RNAV and VOR approaches only
    tracon.add_airport_sequencing(
        "KTEB",
        arrival_runways=["01", "06", "19", "24"],
        departure_runways=["01", "06", "19", "24"],
    )

    # Create approach/departure positions
    # LGA_DEP added per ATC specialist review
    positions = [
        # JFK TRACON positions
        ("JFK_APP", PositionType.APPROACH, 127.4, "Kennedy Approach"),
        ("JFK_DEP", PositionType.DEPARTURE, 135.9, "Kennedy Departure"),
        ("FINAL_13", PositionType.FINAL, 123.9, "Kennedy Final 13"),
        ("FINAL_22", PositionType.FINAL, 123.9, "Kennedy Final 22"),
        # LGA TRACON positions
        ("LGA_APP", PositionType.APPROACH, 120.80, "LaGuardia Approach"),
        ("LGA_DEP", PositionType.DEPARTURE, 125.95, "LaGuardia Departure"),
        # EWR TRACON positions
        ("EWR_APP", PositionType.APPROACH, 127.85, "Newark Approach"),
        ("EWR_DEP", PositionType.DEPARTURE, 119.2, "Newark Departure"),
        # EWR Tower positions
        ("EWR_CD", PositionType.CLEARANCE_DELIVERY, 118.85, "Newark Clearance"),
        ("EWR_GC", PositionType.GROUND_CONTROL, 121.80, "Newark Ground"),
        ("EWR_LC", PositionType.LOCAL_CONTROL, 118.30, "Newark Tower"),
        # LGA Tower positions
        ("LGA_CD", PositionType.CLEARANCE_DELIVERY, 135.20, "LaGuardia Clearance"),
        ("LGA_GC", PositionType.GROUND_CONTROL, 121.70, "LaGuardia Ground"),
        ("LGA_LC", PositionType.LOCAL_CONTROL, 118.70, "LaGuardia Tower"),
        # TEB Tower positions (General Aviation)
        ("TEB_CD", PositionType.CLEARANCE_DELIVERY, 118.15, "Teterboro Clearance"),
        ("TEB_GC", PositionType.GROUND_CONTROL, 121.90, "Teterboro Ground"),
        ("TEB_LC", PositionType.LOCAL_CONTROL, 119.50, "Teterboro Tower"),
    ]

    for pos_id, pos_type, freq, name in positions:
        position = ControllerPosition(
            position_id=pos_id,
            position_type=pos_type,
            primary_frequency=Frequency(freq, name),
        )
        tracon.add_position(position)

    # Configure DEP sector boundaries (Phase 4)
    tracon.set_dep_sectors(create_n90_dep_sectors())

    # Set airport DEP defaults
    tracon.set_airport_dep_default("KJFK", "JFK_DEP")
    tracon.set_airport_dep_default("KLGA", "LGA_DEP")
    tracon.set_airport_dep_default("KEWR", "EWR_DEP")
    tracon.set_airport_dep_default("KTEB", "EWR_DEP")

    return tracon


def create_zny_center() -> Center:
    """
    Create the ZNY New York Center (ARTCC).

    Handles enroute traffic over the northeastern US.
    """
    boundary = SectorBoundary(
        north_lat=44.0,
        south_lat=39.0,
        east_lon=-70.0,
        west_lon=-77.0,
        floor_ft=0,
        ceiling_ft=60000,
    )

    center = Center(
        identifier="ZNY",
        name="New York Center",
        boundary=boundary,
    )

    # Create some sample high-altitude sectors
    sectors = [
        ("32", "Sparta High", 24000, 60000),
        ("56", "Kennedy High", 24000, 60000),
        ("17", "Hampton High", 24000, 60000),
    ]

    for sector_id, name, floor, ceiling in sectors:
        # Simplified sector boundaries (would be more complex in reality)
        sector_boundary = SectorBoundary(
            north_lat=42.0,
            south_lat=40.0,
            east_lon=-73.0,
            west_lon=-75.0,
            floor_ft=floor,
            ceiling_ft=ceiling,
        )
        center.create_sector(sector_id, name, sector_boundary, floor, ceiling)

    return center


def create_phl_tracon() -> TRACON:
    """
    Create the PHL Philadelphia TRACON.

    PHL TRACON handles terminal traffic for:
    - KPHL (Philadelphia International - American Airlines hub)
    - KPNE (Northeast Philadelphia)
    - KTTN (Trenton Mercer)
    - KILG (Wilmington/New Castle)
    - KLOM (Wings Field)
    - KPTW (Pottstown Limerick)
    - KOQN (Brandywine)
    - KMQS (Chester County)
    - KDYL (Doylestown)

    Adjacent facilities:
    - N90 (New York TRACON) - via JIIMS, MAZIE, PENNS
    - ZNY (New York Center) - high altitude handoffs
    - ZDC (Washington Center) - southern traffic
    """
    # PHL TRACON approximate boundary
    boundary = SectorBoundary(
        north_lat=40.4,
        south_lat=39.4,
        east_lon=-74.5,
        west_lon=-76.0,
        floor_ft=0,
        ceiling_ft=17000,
    )

    tracon = TRACON(
        identifier="PHL",
        name="Philadelphia TRACON",
        airports=["KPHL", "KPNE", "KTTN", "KILG", "KLOM", "KPTW", "KOQN", "KMQS", "KDYL"],
        boundary=boundary,
    )

    # Set up sequencing for KPHL (primary hub)
    tracon.add_airport_sequencing(
        "KPHL",
        arrival_runways=["09R", "09L", "27L", "27R", "17", "35", "08", "26"],
        departure_runways=["09R", "09L", "27L", "27R", "17", "35", "08", "26"],
    )

    # KPNE - Northeast Philadelphia
    tracon.add_airport_sequencing(
        "KPNE",
        arrival_runways=["06", "24", "15", "33"],
        departure_runways=["06", "24", "15", "33"],
    )

    # KTTN - Trenton Mercer
    tracon.add_airport_sequencing(
        "KTTN",
        arrival_runways=["06", "24", "16", "34"],
        departure_runways=["06", "24", "16", "34"],
    )

    # KILG - Wilmington/New Castle (Delaware ANG)
    tracon.add_airport_sequencing(
        "KILG",
        arrival_runways=["09", "27", "01", "19", "14", "32"],
        departure_runways=["09", "27", "01", "19", "14", "32"],
    )

    # KLOM - Wings Field (GA)
    tracon.add_airport_sequencing(
        "KLOM",
        arrival_runways=["06", "24"],
        departure_runways=["06", "24"],
    )

    # KPTW - Pottstown Limerick (GA)
    tracon.add_airport_sequencing(
        "KPTW",
        arrival_runways=["10", "28"],
        departure_runways=["10", "28"],
    )

    # KOQN - Brandywine (GA)
    tracon.add_airport_sequencing(
        "KOQN",
        arrival_runways=["09", "27"],
        departure_runways=["09", "27"],
    )

    # KMQS - Chester County (Class D)
    tracon.add_airport_sequencing(
        "KMQS",
        arrival_runways=["11", "29"],
        departure_runways=["11", "29"],
    )

    # KDYL - Doylestown (GA)
    tracon.add_airport_sequencing(
        "KDYL",
        arrival_runways=["08", "26"],
        departure_runways=["08", "26"],
    )

    # Create controller positions
    positions = [
        # PHL TRACON Approach/Departure positions
        ("PHL_APP_N", PositionType.APPROACH, 123.80, "Philadelphia Approach North"),
        ("PHL_APP_S", PositionType.APPROACH, 124.35, "Philadelphia Approach South"),
        ("PHL_APP_W", PositionType.APPROACH, 126.85, "Philadelphia Approach West"),
        ("PHL_DEP_N", PositionType.DEPARTURE, 119.75, "Philadelphia Departure North"),
        ("PHL_DEP_S", PositionType.DEPARTURE, 124.35, "Philadelphia Departure South"),
        # PHL Final positions
        ("PHL_FINAL_27", PositionType.FINAL, 128.40, "Philadelphia Final 27"),
        ("PHL_FINAL_09", PositionType.FINAL, 128.40, "Philadelphia Final 09"),
        # PHL Tower positions
        ("PHL_CD", PositionType.CLEARANCE_DELIVERY, 118.85, "Philadelphia Clearance"),
        ("PHL_GC", PositionType.GROUND_CONTROL, 121.90, "Philadelphia Ground"),
        ("PHL_LC_N", PositionType.LOCAL_CONTROL, 118.50, "Philadelphia Tower North"),
        ("PHL_LC_S", PositionType.LOCAL_CONTROL, 135.10, "Philadelphia Tower South"),
        # KPNE Tower positions (towered 0600-2300)
        ("PNE_LC", PositionType.LOCAL_CONTROL, 120.15, "Northeast Philadelphia Tower"),
        ("PNE_GC", PositionType.GROUND_CONTROL, 121.80, "Northeast Philadelphia Ground"),
        # KTTN Tower positions
        ("TTN_LC", PositionType.LOCAL_CONTROL, 120.60, "Trenton Tower"),
        ("TTN_GC", PositionType.GROUND_CONTROL, 121.90, "Trenton Ground"),
        # KILG Tower positions (Delaware ANG)
        ("ILG_LC", PositionType.LOCAL_CONTROL, 126.00, "Wilmington Tower"),
        ("ILG_GC", PositionType.GROUND_CONTROL, 121.90, "Wilmington Ground"),
        # KMQS Tower positions (Class D towered)
        ("MQS_LC", PositionType.LOCAL_CONTROL, 119.15, "Chester County Tower"),
    ]

    for pos_id, pos_type, freq, name in positions:
        position = ControllerPosition(
            position_id=pos_id,
            position_type=pos_type,
            primary_frequency=Frequency(freq, name),
        )
        tracon.add_position(position)

    # Configure DEP sector boundaries (Phase 4)
    tracon.set_dep_sectors(create_phl_dep_sectors())

    # Set airport DEP defaults
    tracon.set_airport_dep_default("KPHL", "PHL_DEP_N")  # Default to north
    tracon.set_airport_dep_default("KPNE", "PHL_DEP_N")
    tracon.set_airport_dep_default("KTTN", "PHL_DEP_N")
    tracon.set_airport_dep_default("KILG", "PHL_DEP_S")

    return tracon


def create_zdc_center() -> Center:
    """
    Create the ZDC Washington Center (ARTCC).

    Handles enroute traffic over the mid-Atlantic region.
    Adjacent to PHL TRACON to the south.
    """
    boundary = SectorBoundary(
        north_lat=40.5,
        south_lat=36.0,
        east_lon=-74.0,
        west_lon=-80.0,
        floor_ft=0,
        ceiling_ft=60000,
    )

    center = Center(
        identifier="ZDC",
        name="Washington Center",
        boundary=boundary,
    )

    # Create sample sectors for PHL/DC traffic
    sectors = [
        ("08", "Brooke High", 24000, 60000),
        ("14", "Gordonsville High", 24000, 60000),
        ("33", "Linden High", 24000, 60000),
    ]

    for sector_id, name, floor, ceiling in sectors:
        sector_boundary = SectorBoundary(
            north_lat=40.0,
            south_lat=38.0,
            east_lon=-75.0,
            west_lon=-77.0,
            floor_ft=floor,
            ceiling_ft=ceiling,
        )
        center.create_sector(sector_id, name, sector_boundary, floor, ceiling)

    return center


# ============================================================================
# Midwest TRACONs
# ============================================================================


def create_cle_tracon() -> TRACON:
    """Create Cleveland TRACON (CLE) serving Northeast Ohio."""
    boundary = SectorBoundary(
        north_lat=42.0,
        south_lat=40.8,
        east_lon=-80.5,
        west_lon=-82.5,
        floor_ft=0,
        ceiling_ft=14000,
    )

    tracon = TRACON(
        identifier="CLE",
        name="Cleveland TRACON",
        airports=["KCLE", "KBKL", "KCGF", "KLPR"],
        boundary=boundary,
    )

    # Airport sequencing
    tracon.add_airport_sequencing(
        "KCLE",
        arrival_runways=["06L", "06R", "24L", "24R"],
        departure_runways=["06L", "06R", "24L", "24R"],
    )
    tracon.add_airport_sequencing(
        "KBKL",
        arrival_runways=["06L", "06R", "24L", "24R"],
        departure_runways=["06L", "06R", "24L", "24R"],
    )
    tracon.add_airport_sequencing(
        "KCGF",
        arrival_runways=["06", "24"],
        departure_runways=["06", "24"],
    )
    tracon.add_airport_sequencing(
        "KLPR",
        arrival_runways=["07", "25"],
        departure_runways=["07", "25"],
    )

    # Controller positions
    positions = [
        ("CLE_APP", PositionType.APPROACH, 124.0, "Cleveland Approach"),
        ("CLE_DEP", PositionType.DEPARTURE, 128.25, "Cleveland Departure"),
    ]
    for pos_id, pos_type, freq, name in positions:
        position = ControllerPosition(
            position_id=pos_id,
            position_type=pos_type,
            primary_frequency=Frequency(freq, name),
        )
        tracon.add_position(position)

    return tracon


def create_d21_tracon() -> TRACON:
    """Create Detroit TRACON (D21) serving Southeast Michigan."""
    boundary = SectorBoundary(
        north_lat=43.0,
        south_lat=41.8,
        east_lon=-82.5,
        west_lon=-84.5,
        floor_ft=0,
        ceiling_ft=15000,
    )

    tracon = TRACON(
        identifier="D21",
        name="Detroit TRACON",
        airports=["KDTW", "KYIP", "KDET", "KPTK"],
        boundary=boundary,
    )

    # Airport sequencing
    tracon.add_airport_sequencing(
        "KDTW",
        arrival_runways=["04L", "04R", "22L", "22R", "03L", "03R", "21L", "21R"],
        departure_runways=["04L", "04R", "22L", "22R", "03L", "03R", "21L", "21R"],
    )
    tracon.add_airport_sequencing(
        "KYIP",
        arrival_runways=["05L", "05R", "23L", "23R"],
        departure_runways=["05L", "05R", "23L", "23R"],
    )
    tracon.add_airport_sequencing(
        "KDET",
        arrival_runways=["15", "33"],
        departure_runways=["15", "33"],
    )
    tracon.add_airport_sequencing(
        "KPTK",
        arrival_runways=["09L", "09R", "27L", "27R"],
        departure_runways=["09L", "09R", "27L", "27R"],
    )

    # Controller positions
    positions = [
        ("D21_APP", PositionType.APPROACH, 119.45, "Detroit Approach"),
        ("D21_DEP", PositionType.DEPARTURE, 118.4, "Detroit Departure"),
    ]
    for pos_id, pos_type, freq, name in positions:
        position = ControllerPosition(
            position_id=pos_id,
            position_type=pos_type,
            primary_frequency=Frequency(freq, name),
        )
        tracon.add_position(position)

    return tracon


def create_pit_tracon() -> TRACON:
    """Create Pittsburgh TRACON (PIT) serving Western Pennsylvania."""
    boundary = SectorBoundary(
        north_lat=41.0,
        south_lat=39.8,
        east_lon=-79.0,
        west_lon=-81.0,
        floor_ft=0,
        ceiling_ft=14000,
    )

    tracon = TRACON(
        identifier="PIT",
        name="Pittsburgh TRACON",
        airports=["KPIT", "KAGC", "KBVI", "KBTP"],
        boundary=boundary,
    )

    # Airport sequencing
    tracon.add_airport_sequencing(
        "KPIT",
        arrival_runways=["10L", "10R", "10C", "28L", "28R", "28C"],
        departure_runways=["10L", "10R", "10C", "28L", "28R", "28C"],
    )
    tracon.add_airport_sequencing(
        "KAGC",
        arrival_runways=["10", "28", "13", "31"],
        departure_runways=["10", "28", "13", "31"],
    )
    tracon.add_airport_sequencing(
        "KBVI",
        arrival_runways=["10", "28"],
        departure_runways=["10", "28"],
    )
    tracon.add_airport_sequencing(
        "KBTP",
        arrival_runways=["08", "26"],
        departure_runways=["08", "26"],
    )

    # Controller positions
    positions = [
        ("PIT_APP", PositionType.APPROACH, 124.15, "Pittsburgh Approach"),
        ("PIT_DEP", PositionType.DEPARTURE, 124.75, "Pittsburgh Departure"),
    ]
    for pos_id, pos_type, freq, name in positions:
        position = ControllerPosition(
            position_id=pos_id,
            position_type=pos_type,
            primary_frequency=Frequency(freq, name),
        )
        tracon.add_position(position)

    return tracon


def create_ind_tracon() -> TRACON:
    """Create Indianapolis TRACON (IND) serving Central Indiana."""
    boundary = SectorBoundary(
        north_lat=40.3,
        south_lat=39.2,
        east_lon=-85.5,
        west_lon=-87.0,
        floor_ft=0,
        ceiling_ft=14000,
    )

    tracon = TRACON(
        identifier="IND",
        name="Indianapolis TRACON",
        airports=["KIND", "KEYE", "KMQJ", "KTYQ"],
        boundary=boundary,
    )

    # Airport sequencing
    tracon.add_airport_sequencing(
        "KIND",
        arrival_runways=["05L", "05R", "23L", "23R"],
        departure_runways=["05L", "05R", "23L", "23R"],
    )
    tracon.add_airport_sequencing(
        "KEYE",
        arrival_runways=["03", "21"],
        departure_runways=["03", "21"],
    )
    tracon.add_airport_sequencing(
        "KMQJ",
        arrival_runways=["12", "30"],
        departure_runways=["12", "30"],
    )
    tracon.add_airport_sequencing(
        "KTYQ",
        arrival_runways=["18", "36"],
        departure_runways=["18", "36"],
    )

    # Controller positions
    positions = [
        ("IND_APP", PositionType.APPROACH, 124.05, "Indianapolis Approach"),
        ("IND_DEP", PositionType.DEPARTURE, 120.85, "Indianapolis Departure"),
    ]
    for pos_id, pos_type, freq, name in positions:
        position = ControllerPosition(
            position_id=pos_id,
            position_type=pos_type,
            primary_frequency=Frequency(freq, name),
        )
        tracon.add_position(position)

    return tracon


def create_cmh_tracon() -> TRACON:
    """Create Columbus TRACON (CMH) serving Central Ohio."""
    boundary = SectorBoundary(
        north_lat=40.5,
        south_lat=39.5,
        east_lon=-82.3,
        west_lon=-83.5,
        floor_ft=0,
        ceiling_ft=13000,
    )

    tracon = TRACON(
        identifier="CMH",
        name="Columbus TRACON",
        airports=["KCMH", "KOSU", "KTZR", "KLCK"],
        boundary=boundary,
    )

    # Airport sequencing
    tracon.add_airport_sequencing(
        "KCMH",
        arrival_runways=["10L", "10R", "28L", "28R"],
        departure_runways=["10L", "10R", "28L", "28R"],
    )
    tracon.add_airport_sequencing(
        "KOSU",
        arrival_runways=["09L", "09R", "27L", "27R"],
        departure_runways=["09L", "09R", "27L", "27R"],
    )
    tracon.add_airport_sequencing(
        "KTZR",
        arrival_runways=["04", "22"],
        departure_runways=["04", "22"],
    )
    tracon.add_airport_sequencing(
        "KLCK",
        arrival_runways=["05L", "05R", "23L", "23R"],
        departure_runways=["05L", "05R", "23L", "23R"],
    )

    # Controller positions
    positions = [
        ("CMH_APP", PositionType.APPROACH, 124.0, "Columbus Approach"),
        ("CMH_DEP", PositionType.DEPARTURE, 132.7, "Columbus Departure"),
    ]
    for pos_id, pos_type, freq, name in positions:
        position = ControllerPosition(
            position_id=pos_id,
            position_type=pos_type,
            primary_frequency=Frequency(freq, name),
        )
        tracon.add_position(position)

    return tracon


def create_buf_tracon() -> TRACON:
    """Create Buffalo TRACON (BUF) serving Western New York."""
    boundary = SectorBoundary(
        north_lat=43.5,
        south_lat=42.5,
        east_lon=-77.5,
        west_lon=-79.5,
        floor_ft=0,
        ceiling_ft=13000,
    )

    tracon = TRACON(
        identifier="BUF",
        name="Buffalo TRACON",
        airports=["KBUF", "KIAG", "KGVQ", "KROC"],
        boundary=boundary,
    )

    # Airport sequencing
    tracon.add_airport_sequencing(
        "KBUF",
        arrival_runways=["05", "23", "14", "32"],
        departure_runways=["05", "23", "14", "32"],
    )
    tracon.add_airport_sequencing(
        "KIAG",
        arrival_runways=["06", "24", "10L", "10R", "28L", "28R"],
        departure_runways=["06", "24", "10L", "10R", "28L", "28R"],
    )
    tracon.add_airport_sequencing(
        "KGVQ",
        arrival_runways=["10", "28"],
        departure_runways=["10", "28"],
    )
    tracon.add_airport_sequencing(
        "KROC",
        arrival_runways=["04", "22", "07", "25"],
        departure_runways=["04", "22", "07", "25"],
    )

    # Controller positions
    positions = [
        ("BUF_APP", PositionType.APPROACH, 126.15, "Buffalo Approach"),
        ("BUF_DEP", PositionType.DEPARTURE, 126.65, "Buffalo Departure"),
    ]
    for pos_id, pos_type, freq, name in positions:
        position = ControllerPosition(
            position_id=pos_id,
            position_type=pos_type,
            primary_frequency=Frequency(freq, name),
        )
        tracon.add_position(position)

    return tracon


# ============================================================================
# Boston TRACON (A90)
# ============================================================================


def create_a90_tracon() -> TRACON:
    """Create Boston TRACON (A90) serving New England."""
    boundary = SectorBoundary(
        north_lat=43.0,
        south_lat=41.5,
        east_lon=-70.0,
        west_lon=-72.0,
        floor_ft=0,
        ceiling_ft=16000,
    )

    tracon = TRACON(
        identifier="A90",
        name="Boston TRACON",
        airports=["KBOS", "KBED", "KPVD", "KMHT", "KORH", "KBVY"],
        boundary=boundary,
    )

    # Airport sequencing
    tracon.add_airport_sequencing(
        "KBOS",
        arrival_runways=["04L", "04R", "09", "15R", "22L", "22R", "27", "33L"],
        departure_runways=["04L", "04R", "09", "15R", "22L", "22R", "27", "33L"],
    )
    tracon.add_airport_sequencing(
        "KBED",
        arrival_runways=["05", "11", "23", "29"],
        departure_runways=["05", "11", "23", "29"],
    )
    tracon.add_airport_sequencing(
        "KPVD",
        arrival_runways=["05", "16", "23", "34"],
        departure_runways=["05", "16", "23", "34"],
    )
    tracon.add_airport_sequencing(
        "KMHT",
        arrival_runways=["06", "17", "24", "35"],
        departure_runways=["06", "17", "24", "35"],
    )
    tracon.add_airport_sequencing(
        "KORH",
        arrival_runways=["11", "15", "29", "33"],
        departure_runways=["11", "15", "29", "33"],
    )

    # Controller positions
    positions = [
        ("A90_APP", PositionType.APPROACH, 124.4, "Boston Approach"),
        ("A90_DEP", PositionType.DEPARTURE, 133.0, "Boston Departure"),
        ("A90_F", PositionType.FINAL, 118.25, "Boston Final"),
    ]
    for pos_id, pos_type, freq, name in positions:
        position = ControllerPosition(
            position_id=pos_id,
            position_type=pos_type,
            primary_frequency=Frequency(freq, name),
        )
        tracon.add_position(position)

    return tracon


# ============================================================================
# Potomac TRACON (PCT) - Washington DC Area
# ============================================================================


def create_pct_tracon() -> TRACON:
    """Create Potomac TRACON (PCT) serving Washington DC metro area."""
    boundary = SectorBoundary(
        north_lat=39.6,
        south_lat=38.4,
        east_lon=-76.0,
        west_lon=-78.0,
        floor_ft=0,
        ceiling_ft=17000,
    )

    tracon = TRACON(
        identifier="PCT",
        name="Potomac TRACON",
        airports=["KIAD", "KDCA", "KBWI", "KHEF", "KJYO", "KADW"],
        boundary=boundary,
    )

    # Airport sequencing
    tracon.add_airport_sequencing(
        "KIAD",
        arrival_runways=["01L", "01C", "01R", "19L", "19C", "19R", "12", "30"],
        departure_runways=["01L", "01C", "01R", "19L", "19C", "19R", "12", "30"],
    )
    tracon.add_airport_sequencing(
        "KDCA",
        arrival_runways=["01", "19", "04", "22", "15", "33"],
        departure_runways=["01", "19", "04", "22", "15", "33"],
    )
    tracon.add_airport_sequencing(
        "KBWI",
        arrival_runways=["10", "15L", "15R", "28", "33L", "33R"],
        departure_runways=["10", "15L", "15R", "28", "33L", "33R"],
    )
    tracon.add_airport_sequencing(
        "KHEF",
        arrival_runways=["16L", "16R", "34L", "34R"],
        departure_runways=["16L", "16R", "34L", "34R"],
    )

    # Controller positions
    positions = [
        ("PCT_N_APP", PositionType.APPROACH, 128.5, "Potomac Approach North"),
        ("PCT_S_APP", PositionType.APPROACH, 127.325, "Potomac Approach South"),
        ("PCT_DEP", PositionType.DEPARTURE, 125.05, "Potomac Departure"),
        ("PCT_F", PositionType.FINAL, 119.1, "Potomac Final"),
    ]
    for pos_id, pos_type, freq, name in positions:
        position = ControllerPosition(
            position_id=pos_id,
            position_type=pos_type,
            primary_frequency=Frequency(freq, name),
        )
        tracon.add_position(position)

    return tracon


# ============================================================================
# Chicago TRACON (C90)
# ============================================================================


def create_c90_tracon() -> TRACON:
    """Create Chicago TRACON (C90) serving Chicago metro area."""
    boundary = SectorBoundary(
        north_lat=42.8,
        south_lat=41.2,
        east_lon=-86.5,
        west_lon=-88.5,
        floor_ft=0,
        ceiling_ft=15000,
    )

    tracon = TRACON(
        identifier="C90",
        name="Chicago TRACON",
        airports=["KORD", "KMDW", "KPWK", "KDPA", "KARR", "KGYY"],
        boundary=boundary,
    )

    # Airport sequencing - O'Hare has complex runway configuration
    tracon.add_airport_sequencing(
        "KORD",
        arrival_runways=["10L", "10C", "10R", "09L", "09R", "28L", "28C", "28R", "27L", "27R"],
        departure_runways=["10L", "10C", "10R", "09L", "09R", "28L", "28C", "28R", "27L", "27R"],
    )
    tracon.add_airport_sequencing(
        "KMDW",
        arrival_runways=["04L", "04R", "13C", "13L", "13R", "22L", "22R", "31C", "31L", "31R"],
        departure_runways=["04L", "04R", "13C", "13L", "13R", "22L", "22R", "31C", "31L", "31R"],
    )
    tracon.add_airport_sequencing(
        "KPWK",
        arrival_runways=["16", "34", "12", "30"],
        departure_runways=["16", "34", "12", "30"],
    )
    tracon.add_airport_sequencing(
        "KDPA",
        arrival_runways=["02L", "02R", "10", "20L", "20R", "28"],
        departure_runways=["02L", "02R", "10", "20L", "20R", "28"],
    )

    # Controller positions
    positions = [
        ("C90_N_APP", PositionType.APPROACH, 125.0, "Chicago Approach North"),
        ("C90_S_APP", PositionType.APPROACH, 119.0, "Chicago Approach South"),
        ("C90_DEP", PositionType.DEPARTURE, 125.4, "Chicago Departure"),
        ("C90_F", PositionType.FINAL, 120.75, "Chicago Final"),
    ]
    for pos_id, pos_type, freq, name in positions:
        position = ControllerPosition(
            position_id=pos_id,
            position_type=pos_type,
            primary_frequency=Frequency(freq, name),
        )
        tracon.add_position(position)

    return tracon


# ============================================================================
# Atlanta TRACON (A80)
# ============================================================================


def create_a80_tracon() -> TRACON:
    """Create Atlanta TRACON (A80) serving Atlanta metro area."""
    boundary = SectorBoundary(
        north_lat=34.5,
        south_lat=33.0,
        east_lon=-83.5,
        west_lon=-85.0,
        floor_ft=0,
        ceiling_ft=17000,
    )

    tracon = TRACON(
        identifier="A80",
        name="Atlanta TRACON",
        airports=["KATL", "KPDK", "KFTY", "KRYY", "KLZU", "KMGE"],
        boundary=boundary,
    )

    # Airport sequencing - Hartsfield-Jackson has 5 runways
    tracon.add_airport_sequencing(
        "KATL",
        arrival_runways=["08L", "08R", "09L", "09R", "10", "26L", "26R", "27L", "27R", "28"],
        departure_runways=["08L", "08R", "09L", "09R", "10", "26L", "26R", "27L", "27R", "28"],
    )
    tracon.add_airport_sequencing(
        "KPDK",
        arrival_runways=["03L", "03R", "21L", "21R"],
        departure_runways=["03L", "03R", "21L", "21R"],
    )
    tracon.add_airport_sequencing(
        "KFTY",
        arrival_runways=["08", "14", "26", "32"],
        departure_runways=["08", "14", "26", "32"],
    )
    tracon.add_airport_sequencing(
        "KRYY",
        arrival_runways=["09", "27"],
        departure_runways=["09", "27"],
    )

    # Controller positions
    positions = [
        ("A80_N_APP", PositionType.APPROACH, 125.55, "Atlanta Approach North"),
        ("A80_S_APP", PositionType.APPROACH, 127.9, "Atlanta Approach South"),
        ("A80_DEP", PositionType.DEPARTURE, 125.325, "Atlanta Departure"),
        ("A80_F", PositionType.FINAL, 121.0, "Atlanta Final"),
    ]
    for pos_id, pos_type, freq, name in positions:
        position = ControllerPosition(
            position_id=pos_id,
            position_type=pos_type,
            primary_frequency=Frequency(freq, name),
        )
        tracon.add_position(position)

    return tracon


# ============================================================================
# Southern California TRACON (SCT)
# ============================================================================


def create_sct_tracon() -> TRACON:
    """Create Southern California TRACON (SCT) serving LA Basin."""
    boundary = SectorBoundary(
        north_lat=34.5,
        south_lat=33.0,
        east_lon=-116.5,
        west_lon=-119.0,
        floor_ft=0,
        ceiling_ft=17000,
    )

    tracon = TRACON(
        identifier="SCT",
        name="Southern California TRACON",
        airports=["KLAX", "KBUR", "KSNA", "KONT", "KLGB", "KVNY", "KSMO", "KSAN"],
        boundary=boundary,
    )

    # Airport sequencing
    tracon.add_airport_sequencing(
        "KLAX",
        arrival_runways=["06L", "06R", "07L", "07R", "24L", "24R", "25L", "25R"],
        departure_runways=["06L", "06R", "07L", "07R", "24L", "24R", "25L", "25R"],
    )
    tracon.add_airport_sequencing(
        "KBUR",
        arrival_runways=["08", "15", "26", "33"],
        departure_runways=["08", "15", "26", "33"],
    )
    tracon.add_airport_sequencing(
        "KSNA",
        arrival_runways=["02L", "02R", "20L", "20R"],
        departure_runways=["02L", "02R", "20L", "20R"],
    )
    tracon.add_airport_sequencing(
        "KONT",
        arrival_runways=["08L", "08R", "26L", "26R"],
        departure_runways=["08L", "08R", "26L", "26R"],
    )
    tracon.add_airport_sequencing(
        "KLGB",
        arrival_runways=["08L", "08R", "12", "26L", "26R", "30"],
        departure_runways=["08L", "08R", "12", "26L", "26R", "30"],
    )
    tracon.add_airport_sequencing(
        "KSAN",
        arrival_runways=["09", "27"],
        departure_runways=["09", "27"],
    )

    # Controller positions
    positions = [
        ("SCT_N_APP", PositionType.APPROACH, 124.5, "SoCal Approach North"),
        ("SCT_S_APP", PositionType.APPROACH, 128.5, "SoCal Approach South"),
        ("SCT_E_APP", PositionType.APPROACH, 135.4, "SoCal Approach East"),
        ("SCT_DEP", PositionType.DEPARTURE, 125.2, "SoCal Departure"),
        ("SCT_F", PositionType.FINAL, 119.15, "SoCal Final"),
    ]
    for pos_id, pos_type, freq, name in positions:
        position = ControllerPosition(
            position_id=pos_id,
            position_type=pos_type,
            primary_frequency=Frequency(freq, name),
        )
        tracon.add_position(position)

    return tracon


# ============================================================================
# Northern California TRACON (NCT)
# ============================================================================


def create_nct_tracon() -> TRACON:
    """Create Northern California TRACON (NCT) serving Bay Area."""
    boundary = SectorBoundary(
        north_lat=38.5,
        south_lat=37.0,
        east_lon=-121.0,
        west_lon=-123.0,
        floor_ft=0,
        ceiling_ft=16000,
    )

    tracon = TRACON(
        identifier="NCT",
        name="Northern California TRACON",
        airports=["KSFO", "KOAK", "KSJC", "KCCR", "KHWD", "KSQL", "KPAO"],
        boundary=boundary,
    )

    # Airport sequencing
    tracon.add_airport_sequencing(
        "KSFO",
        arrival_runways=["01L", "01R", "10L", "10R", "19L", "19R", "28L", "28R"],
        departure_runways=["01L", "01R", "10L", "10R", "19L", "19R", "28L", "28R"],
    )
    tracon.add_airport_sequencing(
        "KOAK",
        arrival_runways=["10L", "10R", "12", "28L", "28R", "30"],
        departure_runways=["10L", "10R", "12", "28L", "28R", "30"],
    )
    tracon.add_airport_sequencing(
        "KSJC",
        arrival_runways=["12L", "12R", "30L", "30R"],
        departure_runways=["12L", "12R", "30L", "30R"],
    )
    tracon.add_airport_sequencing(
        "KCCR",
        arrival_runways=["01L", "01R", "14L", "14R", "19L", "19R", "32L", "32R"],
        departure_runways=["01L", "01R", "14L", "14R", "19L", "19R", "32L", "32R"],
    )

    # Controller positions
    positions = [
        ("NCT_E_APP", PositionType.APPROACH, 135.65, "NorCal Approach East"),
        ("NCT_W_APP", PositionType.APPROACH, 134.5, "NorCal Approach West"),
        ("NCT_DEP", PositionType.DEPARTURE, 120.9, "NorCal Departure"),
        ("NCT_F", PositionType.FINAL, 127.0, "NorCal Final"),
    ]
    for pos_id, pos_type, freq, name in positions:
        position = ControllerPosition(
            position_id=pos_id,
            position_type=pos_type,
            primary_frequency=Frequency(freq, name),
        )
        tracon.add_position(position)

    return tracon


# ============================================================================
# Midwest ARTCCs
# ============================================================================


def create_zob_center() -> Center:
    """Create Cleveland Center (ZOB) covering the Great Lakes region."""
    boundary = SectorBoundary(
        north_lat=44.0,
        south_lat=38.5,
        east_lon=-77.0,
        west_lon=-86.0,
        floor_ft=0,
        ceiling_ft=60000,
    )

    center = Center(
        identifier="ZOB",
        name="Cleveland Center",
        boundary=boundary,
    )

    # High altitude sectors
    sectors = [
        ("26", "Briggs High", 24000, 60000),
        ("29", "Dryer High", 24000, 60000),
        ("38", "Lorain High", 24000, 60000),
        ("46", "Carleton High", 24000, 60000),
        ("79", "Waterville High", 24000, 60000),
    ]

    for sector_id, name, floor, ceiling in sectors:
        sector_boundary = SectorBoundary(
            north_lat=42.5,
            south_lat=40.0,
            east_lon=-80.0,
            west_lon=-83.0,
            floor_ft=floor,
            ceiling_ft=ceiling,
        )
        center.create_sector(sector_id, name, sector_boundary, floor, ceiling)

    return center


def create_zid_center() -> Center:
    """Create Indianapolis Center (ZID) covering Indiana and surrounding areas."""
    boundary = SectorBoundary(
        north_lat=42.0,
        south_lat=36.0,
        east_lon=-82.0,
        west_lon=-89.0,
        floor_ft=0,
        ceiling_ft=60000,
    )

    center = Center(
        identifier="ZID",
        name="Indianapolis Center",
        boundary=boundary,
    )

    # High altitude sectors
    sectors = [
        ("15", "Boiler High", 24000, 60000),
        ("18", "Hoosier High", 24000, 60000),
        ("25", "Pocket High", 24000, 60000),
        ("91", "Danville High", 24000, 60000),
    ]

    for sector_id, name, floor, ceiling in sectors:
        sector_boundary = SectorBoundary(
            north_lat=40.5,
            south_lat=38.5,
            east_lon=-84.0,
            west_lon=-87.0,
            floor_ft=floor,
            ceiling_ft=ceiling,
        )
        center.create_sector(sector_id, name, sector_boundary, floor, ceiling)

    return center
