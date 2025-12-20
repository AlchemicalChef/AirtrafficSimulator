"""
ATC Facility models.

Defines Tower, TRACON, and Center facilities with their
positions, sectors, and operations.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime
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


logger = logging.getLogger(__name__)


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

    # Aircraft tracking
    aircraft_tracked: dict[str, str] = field(default_factory=dict)  # callsign -> position_id

    # Timing
    opened_at: Optional[datetime] = None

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

        return self.handoff_manager.initiate_handoff(
            callsign, from_pos, to_pos, aircraft
        )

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
