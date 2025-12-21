"""
Controller position and workload models.

Defines ATC positions, sectors, and workload management.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum, auto
from typing import Optional, Callable
from uuid import uuid4

from atcsim.entities.aircraft import Aircraft, Position3D
from atcsim.atc.constants import (
    WORKLOAD_AIRCRAFT_WEIGHT,
    WORKLOAD_CONFLICT_WEIGHT,
    WORKLOAD_HANDOFF_WEIGHT,
    WORKLOAD_COMM_WEIGHT,
    WORKLOAD_LOW_THRESHOLD,
    WORKLOAD_MODERATE_THRESHOLD,
    WORKLOAD_HIGH_THRESHOLD,
)


logger = logging.getLogger(__name__)


class PositionType(Enum):
    """Type of ATC position."""

    # Tower positions
    CLEARANCE_DELIVERY = auto()  # CD - IFR clearances
    GROUND_CONTROL = auto()  # GC - Taxi operations
    LOCAL_CONTROL = auto()  # LC - Runway operations (Tower)
    FLIGHT_DATA = auto()  # FD - Flight strips, coordination

    # TRACON positions
    APPROACH = auto()  # APP - Arrival sequencing
    DEPARTURE = auto()  # DEP - Departure handling
    FEEDER = auto()  # Feeds to final
    FINAL = auto()  # Final approach sequencing

    # Center positions
    RADAR = auto()  # R-side - Radar controller
    DATA = auto()  # D-side - Data/handoff coordinator
    TRACKER = auto()  # Flight data

    # Supervisory
    SUPERVISOR = auto()  # Operations supervisor
    TRAFFIC_MANAGER = auto()  # TMU position


class PositionStatus(Enum):
    """Operating status of a position."""

    CLOSED = auto()  # Position not staffed
    OPEN = auto()  # Position staffed and operating
    COMBINED = auto()  # Combined with another position
    TRAINING = auto()  # Training in progress
    RELIEF = auto()  # Relief briefing in progress


class WorkloadLevel(Enum):
    """Controller workload level."""

    LOW = auto()  # Light traffic, routine
    MODERATE = auto()  # Normal operations
    HIGH = auto()  # Heavy traffic, complex situations
    CRITICAL = auto()  # At capacity, need assistance


class FacilityType(Enum):
    """Type of ATC facility (Alloy: FacilityType)."""

    TOWER = auto()  # Tower - Ground, Local, Clearance
    TRACON = auto()  # TRACON - Approach, Departure
    CENTER = auto()  # ARTCC - Enroute radar


@dataclass
class Frequency:
    """A radio frequency assignment."""

    freq_mhz: float  # e.g., 124.950
    name: str  # e.g., "Kennedy Tower"
    backup_freq: Optional[float] = None

    def __str__(self) -> str:
        return f"{self.freq_mhz:.3f}"

    def to_phraseology(self) -> str:
        """Format for radio communication."""
        # Convert 124.950 to "one two four point niner five zero"
        whole = int(self.freq_mhz)
        decimal = int((self.freq_mhz - whole) * 1000)
        return f"{whole} point {decimal}"


@dataclass
class SectorBoundary:
    """Airspace boundary for a sector."""

    # Lateral bounds (simplified as rectangle)
    north_lat: float
    south_lat: float
    east_lon: float
    west_lon: float

    # Vertical bounds
    floor_ft: int
    ceiling_ft: int

    # Optional polygon vertices for complex shapes
    vertices: Optional[list[tuple[float, float]]] = None

    def contains(self, position: Position3D) -> bool:
        """Check if a position is within the sector."""
        # Check altitude
        if position.altitude_msl < self.floor_ft or position.altitude_msl > self.ceiling_ft:
            return False

        # Check lateral bounds (simplified)
        if self.vertices:
            # Use polygon containment
            return self._point_in_polygon(
                position.latitude, position.longitude
            )

        # Simple rectangle check
        return (
            self.south_lat <= position.latitude <= self.north_lat and
            self.west_lon <= position.longitude <= self.east_lon
        )

    def _point_in_polygon(self, lat: float, lon: float) -> bool:
        """Ray casting algorithm for polygon containment."""
        if not self.vertices:
            return False

        n = len(self.vertices)
        inside = False

        j = n - 1
        for i in range(n):
            xi, yi = self.vertices[i]
            xj, yj = self.vertices[j]

            if ((yi > lon) != (yj > lon)) and \
               (lat < (xj - xi) * (lon - yi) / (yj - yi) + xi):
                inside = not inside

            j = i

        return inside


@dataclass
class ControllerPosition:
    """
    An ATC controller position.

    Represents a single working position with assigned airspace,
    frequencies, and tracked aircraft.
    """

    id: str = field(default_factory=lambda: str(uuid4()))

    # Position identification
    position_id: str = ""  # e.g., "LC1", "APP", "R32"
    position_type: PositionType = PositionType.RADAR
    facility: str = ""  # Parent facility ID
    sector: Optional[str] = None  # Sector ID if applicable

    # Status
    status: PositionStatus = PositionStatus.CLOSED
    combined_with: Optional[str] = None  # ID of position combined with

    # Frequencies
    primary_frequency: Optional[Frequency] = None
    secondary_frequency: Optional[Frequency] = None

    # Airspace
    boundary: Optional[SectorBoundary] = None

    # Controller info (for simulation)
    controller_id: Optional[str] = None  # Human or AI controller ID
    controller_name: Optional[str] = None

    # Tracked aircraft
    aircraft_tracked: set[str] = field(default_factory=set)

    # Workload
    workload: WorkloadLevel = WorkloadLevel.LOW
    aircraft_count: int = 0
    pending_handoffs: int = 0
    active_conflicts: int = 0

    # Timing
    opened_at: Optional[datetime] = None
    last_transmission: Optional[datetime] = None

    def open(self, controller_id: Optional[str] = None) -> None:
        """Open the position."""
        self.status = PositionStatus.OPEN
        self.controller_id = controller_id
        self.opened_at = datetime.now(timezone.utc)
        logger.info(f"Position {self.position_id} opened at {self.facility}")

    def close(self) -> None:
        """Close the position."""
        self.status = PositionStatus.CLOSED
        self.controller_id = None
        logger.info(f"Position {self.position_id} closed at {self.facility}")

    def combine_with(self, other_position_id: str) -> None:
        """Combine this position with another."""
        self.status = PositionStatus.COMBINED
        self.combined_with = other_position_id
        logger.info(f"Position {self.position_id} combined with {other_position_id}")

    def add_aircraft(self, callsign: str) -> None:
        """Add an aircraft to this position's tracking."""
        self.aircraft_tracked.add(callsign)
        self.aircraft_count = len(self.aircraft_tracked)
        self._update_workload()

    def remove_aircraft(self, callsign: str) -> None:
        """Remove an aircraft from tracking."""
        self.aircraft_tracked.discard(callsign)
        self.aircraft_count = len(self.aircraft_tracked)
        self._update_workload()

    def has_aircraft(self, callsign: str) -> bool:
        """Check if aircraft is tracked by this position."""
        return callsign in self.aircraft_tracked

    def _update_workload(self) -> None:
        """Update workload level based on current state."""
        # Simple workload model based on aircraft count
        count = self.aircraft_count

        if count <= WORKLOAD_LOW_THRESHOLD:
            self.workload = WorkloadLevel.LOW
        elif count <= WORKLOAD_MODERATE_THRESHOLD:
            self.workload = WorkloadLevel.MODERATE
        elif count <= WORKLOAD_HIGH_THRESHOLD:
            self.workload = WorkloadLevel.HIGH
        else:
            self.workload = WorkloadLevel.CRITICAL

        # Adjust for conflicts
        if self.active_conflicts > 0:
            if self.workload.value < WorkloadLevel.HIGH.value:
                self.workload = WorkloadLevel.HIGH

    def is_responsible_for(self, position: Position3D) -> bool:
        """Check if this position is responsible for an airspace position."""
        if self.boundary:
            return self.boundary.contains(position)
        return False

    def get_statistics(self) -> dict:
        """Get position statistics."""
        return {
            "position_id": self.position_id,
            "facility": self.facility,
            "status": self.status.name,
            "aircraft_count": self.aircraft_count,
            "workload": self.workload.name,
            "pending_handoffs": self.pending_handoffs,
            "active_conflicts": self.active_conflicts,
        }


class HandoffValidationError(Exception):
    """Exception raised when handoff validation fails."""

    pass


@dataclass
class HandoffValidator:
    """
    Validates handoffs against Alloy specification invariants.

    Enforces ControllerHandoff.als constraints:
    - UniqueOwnership: Each aircraft has at most one controller
    - ValidHandoffPairs: Handoffs only between adjacent facilities
    - NoSelfHandoff: Cannot handoff to same position
    - IFRAircraftAlwaysTracked: IFR aircraft must have controller
    - ValidFacilityTransition: Tower↔TRACON↔Center only

    Correspondence:
        Alloy: specs/alloy/ControllerHandoff.als
        TLA+: specs/tla/HandoffProtocol.tla
    """

    # Valid facility transition pairs (from → to)
    # Per Alloy ValidFacilityTransition assertion
    VALID_TRANSITIONS: set[tuple[FacilityType, FacilityType]] = field(
        default_factory=lambda: {
            # Same type (intra-facility)
            (FacilityType.TOWER, FacilityType.TOWER),
            (FacilityType.TRACON, FacilityType.TRACON),
            (FacilityType.CENTER, FacilityType.CENTER),
            # Departure flow: Tower → TRACON → Center
            (FacilityType.TOWER, FacilityType.TRACON),
            (FacilityType.TRACON, FacilityType.CENTER),
            # Arrival flow: Center → TRACON → Tower
            (FacilityType.CENTER, FacilityType.TRACON),
            (FacilityType.TRACON, FacilityType.TOWER),
        }
    )

    # Facility adjacency graph for NY/PHL Metro (configurable)
    # Maps facility ID to list of adjacent facility IDs
    facility_adjacency: dict[str, set[str]] = field(default_factory=lambda: {
        # NY Metro TRACON (N90) is adjacent to all towers, centers, and PHL TRACON
        "N90": {"KJFK_TWR", "KLGA_TWR", "KEWR_TWR", "KTEB_TWR", "KHPN_TWR",
                "KFRG_TWR", "KCDW_TWR", "ZNY", "ZBW", "ZDC", "PHL", "BUF"},
        # JFK Tower adjacent to N90 TRACON
        "KJFK_TWR": {"N90", "KJFK_GND", "KJFK_DEL"},
        "KJFK_GND": {"KJFK_TWR", "KJFK_DEL"},
        "KJFK_DEL": {"KJFK_TWR", "KJFK_GND"},
        # LaGuardia Tower
        "KLGA_TWR": {"N90", "KLGA_GND", "KLGA_DEL"},
        "KLGA_GND": {"KLGA_TWR", "KLGA_DEL"},
        "KLGA_DEL": {"KLGA_TWR", "KLGA_GND"},
        # Newark Tower
        "KEWR_TWR": {"N90", "KEWR_GND", "KEWR_DEL"},
        "KEWR_GND": {"KEWR_TWR", "KEWR_DEL"},
        "KEWR_DEL": {"KEWR_TWR", "KEWR_GND"},
        # Teterboro Tower
        "KTEB_TWR": {"N90", "KTEB_GND"},
        "KTEB_GND": {"KTEB_TWR"},
        # Westchester Tower
        "KHPN_TWR": {"N90", "KHPN_GND"},
        "KHPN_GND": {"KHPN_TWR"},
        # Republic (Farmingdale) Tower
        "KFRG_TWR": {"N90", "KFRG_GND"},
        "KFRG_GND": {"KFRG_TWR"},
        # Caldwell Tower
        "KCDW_TWR": {"N90", "KCDW_GND"},
        "KCDW_GND": {"KCDW_TWR"},

        # Philadelphia TRACON (PHL) - adjacent to towers, centers, and N90
        # Inter-TRACON handoffs via: JIIMS, MAZIE, PENNS (N90), KEESR, STUBY (PIT)
        "PHL": {"KPHL_TWR", "KPNE_TWR", "KTTN_TWR", "KILG_TWR", "KMQS_TWR",
                "N90", "ZNY", "ZDC", "PIT"},
        # Philadelphia International Tower
        "KPHL_TWR": {"PHL", "KPHL_GND", "KPHL_DEL"},
        "KPHL_GND": {"KPHL_TWR", "KPHL_DEL"},
        "KPHL_DEL": {"KPHL_TWR", "KPHL_GND"},
        # Northeast Philadelphia Tower
        "KPNE_TWR": {"PHL", "KPNE_GND"},
        "KPNE_GND": {"KPNE_TWR"},
        # Trenton Mercer Tower
        "KTTN_TWR": {"PHL", "KTTN_GND"},
        "KTTN_GND": {"KTTN_TWR"},
        # Wilmington Tower (Delaware ANG)
        "KILG_TWR": {"PHL", "KILG_GND"},
        "KILG_GND": {"KILG_TWR"},
        # Chester County Tower
        "KMQS_TWR": {"PHL", "KMQS_GND"},
        "KMQS_GND": {"KMQS_TWR"},

        # Centers adjacent to N90 and PHL
        "ZNY": {"N90", "PHL", "ZBW", "ZDC", "ZOB", "BUF"},
        "ZBW": {"N90", "ZNY"},
        "ZDC": {"N90", "PHL", "ZNY", "PIT"},
        "ZOB": {"ZNY", "PHL", "CLE", "D21", "PIT", "CMH", "BUF"},
        "ZID": {"IND", "CMH", "D21"},

        # =========================================================================
        # Midwest TRACONs
        # =========================================================================

        # Cleveland TRACON (CLE) - adjacent to towers, centers, and other TRACONs
        # Inter-TRACON handoffs via: ZAAPA, MOONY, BOSCO (PIT), DUNKS, RAYNR (BUF)
        "CLE": {"KCLE_TWR", "KBKL_TWR", "KCGF_TWR", "KLPR_TWR",
                "ZOB", "PIT", "BUF", "D21", "CMH"},
        # Cleveland Hopkins Tower
        "KCLE_TWR": {"CLE", "KCLE_GND", "KCLE_DEL"},
        "KCLE_GND": {"KCLE_TWR", "KCLE_DEL"},
        "KCLE_DEL": {"KCLE_TWR", "KCLE_GND"},
        # Burke Lakefront Tower
        "KBKL_TWR": {"CLE", "KBKL_GND"},
        "KBKL_GND": {"KBKL_TWR"},
        # Cuyahoga County Tower
        "KCGF_TWR": {"CLE", "KCGF_GND"},
        "KCGF_GND": {"KCGF_TWR"},
        # Lorain County Tower
        "KLPR_TWR": {"CLE", "KLPR_GND"},
        "KLPR_GND": {"KLPR_TWR"},

        # Detroit TRACON (D21) - adjacent to towers, centers, and other TRACONs
        # Inter-TRACON handoffs via: PISTN, HARWL (CLE), SLINE, FRAKL (IND)
        "D21": {"KDTW_TWR", "KYIP_TWR", "KDET_TWR", "KPTK_TWR",
                "ZOB", "ZID", "CLE", "IND"},
        # Detroit Metro Tower
        "KDTW_TWR": {"D21", "KDTW_GND", "KDTW_DEL"},
        "KDTW_GND": {"KDTW_TWR", "KDTW_DEL"},
        "KDTW_DEL": {"KDTW_TWR", "KDTW_GND"},
        # Willow Run Tower
        "KYIP_TWR": {"D21", "KYIP_GND"},
        "KYIP_GND": {"KYIP_TWR"},
        # Coleman Young Tower
        "KDET_TWR": {"D21", "KDET_GND"},
        "KDET_GND": {"KDET_TWR"},
        # Oakland County Tower
        "KPTK_TWR": {"D21", "KPTK_GND"},
        "KPTK_GND": {"KPTK_TWR"},

        # Pittsburgh TRACON (PIT) - adjacent to towers, centers, and other TRACONs
        # Inter-TRACON handoffs via: KEESR, STUBY, BUNTS (PHL), ZAAPA, MOONY (CLE)
        "PIT": {"KPIT_TWR", "KAGC_TWR", "KBVI_TWR", "KBTP_TWR",
                "ZOB", "ZDC", "PHL", "CLE", "CMH"},
        # Pittsburgh International Tower
        "KPIT_TWR": {"PIT", "KPIT_GND", "KPIT_DEL"},
        "KPIT_GND": {"KPIT_TWR", "KPIT_DEL"},
        "KPIT_DEL": {"KPIT_TWR", "KPIT_GND"},
        # Allegheny County Tower
        "KAGC_TWR": {"PIT", "KAGC_GND"},
        "KAGC_GND": {"KAGC_TWR"},
        # Beaver County Tower
        "KBVI_TWR": {"PIT", "KBVI_GND"},
        "KBVI_GND": {"KBVI_TWR"},
        # Butler County Tower
        "KBTP_TWR": {"PIT", "KBTP_GND"},
        "KBTP_GND": {"KBTP_TWR"},

        # Indianapolis TRACON (IND) - adjacent to towers, centers, and other TRACONs
        # Inter-TRACON handoffs via: SLINE, FRAKL (D21), DONON, AMOTT (CMH)
        "IND": {"KIND_TWR", "KEYE_TWR", "KMQJ_TWR", "KTYQ_TWR",
                "ZID", "CMH", "D21"},
        # Indianapolis International Tower
        "KIND_TWR": {"IND", "KIND_GND", "KIND_DEL"},
        "KIND_GND": {"KIND_TWR", "KIND_DEL"},
        "KIND_DEL": {"KIND_TWR", "KIND_GND"},
        # Eagle Creek Tower
        "KEYE_TWR": {"IND", "KEYE_GND"},
        "KEYE_GND": {"KEYE_TWR"},
        # Indianapolis Regional Tower
        "KMQJ_TWR": {"IND", "KMQJ_GND"},
        "KMQJ_GND": {"KMQJ_TWR"},
        # Indianapolis Executive Tower
        "KTYQ_TWR": {"IND", "KTYQ_GND"},
        "KTYQ_GND": {"KTYQ_TWR"},

        # Columbus TRACON (CMH) - adjacent to towers, centers, and other TRACONs
        # Inter-TRACON handoffs via: CLMBS, BRWNZ (PIT), DONON, AMOTT (IND)
        "CMH": {"KCMH_TWR", "KOSU_TWR", "KTZR_TWR", "KLCK_TWR",
                "ZOB", "ZID", "PIT", "IND", "CLE"},
        # John Glenn Columbus Tower
        "KCMH_TWR": {"CMH", "KCMH_GND", "KCMH_DEL"},
        "KCMH_GND": {"KCMH_TWR", "KCMH_DEL"},
        "KCMH_DEL": {"KCMH_TWR", "KCMH_GND"},
        # Ohio State Tower
        "KOSU_TWR": {"CMH", "KOSU_GND"},
        "KOSU_GND": {"KOSU_TWR"},
        # Bolton Field Tower
        "KTZR_TWR": {"CMH", "KTZR_GND"},
        "KTZR_GND": {"KTZR_TWR"},
        # Rickenbacker Tower
        "KLCK_TWR": {"CMH", "KLCK_GND"},
        "KLCK_GND": {"KLCK_TWR"},

        # Buffalo TRACON (BUF) - adjacent to towers, centers, and other TRACONs
        # Inter-TRACON handoffs via: DUNKS, RAYNR (CLE), STENT, LENDY (N90)
        "BUF": {"KBUF_TWR", "KIAG_TWR", "KGVQ_TWR", "KROC_TWR",
                "ZOB", "ZNY", "CLE", "N90"},
        # Buffalo Niagara Tower
        "KBUF_TWR": {"BUF", "KBUF_GND", "KBUF_DEL"},
        "KBUF_GND": {"KBUF_TWR", "KBUF_DEL"},
        "KBUF_DEL": {"KBUF_TWR", "KBUF_GND"},
        # Niagara Falls Tower
        "KIAG_TWR": {"BUF", "KIAG_GND"},
        "KIAG_GND": {"KIAG_TWR"},
        # Genesee County Tower
        "KGVQ_TWR": {"BUF", "KGVQ_GND"},
        "KGVQ_GND": {"KGVQ_TWR"},
        # Rochester Tower
        "KROC_TWR": {"BUF", "KROC_GND"},
        "KROC_GND": {"KROC_TWR"},
    })

    # Facility type mapping (facility ID → FacilityType)
    facility_types: dict[str, FacilityType] = field(default_factory=lambda: {
        # NY Metro Towers
        "KJFK_TWR": FacilityType.TOWER,
        "KJFK_GND": FacilityType.TOWER,
        "KJFK_DEL": FacilityType.TOWER,
        "KLGA_TWR": FacilityType.TOWER,
        "KLGA_GND": FacilityType.TOWER,
        "KLGA_DEL": FacilityType.TOWER,
        "KEWR_TWR": FacilityType.TOWER,
        "KEWR_GND": FacilityType.TOWER,
        "KEWR_DEL": FacilityType.TOWER,
        "KTEB_TWR": FacilityType.TOWER,
        "KTEB_GND": FacilityType.TOWER,
        "KHPN_TWR": FacilityType.TOWER,
        "KHPN_GND": FacilityType.TOWER,
        "KFRG_TWR": FacilityType.TOWER,
        "KFRG_GND": FacilityType.TOWER,
        "KCDW_TWR": FacilityType.TOWER,
        "KCDW_GND": FacilityType.TOWER,
        # Philadelphia Towers
        "KPHL_TWR": FacilityType.TOWER,
        "KPHL_GND": FacilityType.TOWER,
        "KPHL_DEL": FacilityType.TOWER,
        "KPNE_TWR": FacilityType.TOWER,
        "KPNE_GND": FacilityType.TOWER,
        "KTTN_TWR": FacilityType.TOWER,
        "KTTN_GND": FacilityType.TOWER,
        "KILG_TWR": FacilityType.TOWER,
        "KILG_GND": FacilityType.TOWER,
        "KMQS_TWR": FacilityType.TOWER,
        "KMQS_GND": FacilityType.TOWER,
        # NY TRACON
        "N90": FacilityType.TRACON,
        "N90_APP": FacilityType.TRACON,
        "N90_DEP": FacilityType.TRACON,
        # PHL TRACON
        "PHL": FacilityType.TRACON,
        "PHL_APP": FacilityType.TRACON,
        "PHL_DEP": FacilityType.TRACON,
        # Cleveland TRACON
        "CLE": FacilityType.TRACON,
        "CLE_APP": FacilityType.TRACON,
        "CLE_DEP": FacilityType.TRACON,
        # Detroit TRACON
        "D21": FacilityType.TRACON,
        "D21_APP": FacilityType.TRACON,
        "D21_DEP": FacilityType.TRACON,
        # Pittsburgh TRACON
        "PIT": FacilityType.TRACON,
        "PIT_APP": FacilityType.TRACON,
        "PIT_DEP": FacilityType.TRACON,
        # Indianapolis TRACON
        "IND": FacilityType.TRACON,
        "IND_APP": FacilityType.TRACON,
        "IND_DEP": FacilityType.TRACON,
        # Columbus TRACON
        "CMH": FacilityType.TRACON,
        "CMH_APP": FacilityType.TRACON,
        "CMH_DEP": FacilityType.TRACON,
        # Buffalo TRACON
        "BUF": FacilityType.TRACON,
        "BUF_APP": FacilityType.TRACON,
        "BUF_DEP": FacilityType.TRACON,
        # Cleveland Towers
        "KCLE_TWR": FacilityType.TOWER,
        "KCLE_GND": FacilityType.TOWER,
        "KCLE_DEL": FacilityType.TOWER,
        "KBKL_TWR": FacilityType.TOWER,
        "KBKL_GND": FacilityType.TOWER,
        "KCGF_TWR": FacilityType.TOWER,
        "KCGF_GND": FacilityType.TOWER,
        "KLPR_TWR": FacilityType.TOWER,
        "KLPR_GND": FacilityType.TOWER,
        # Detroit Towers
        "KDTW_TWR": FacilityType.TOWER,
        "KDTW_GND": FacilityType.TOWER,
        "KDTW_DEL": FacilityType.TOWER,
        "KYIP_TWR": FacilityType.TOWER,
        "KYIP_GND": FacilityType.TOWER,
        "KDET_TWR": FacilityType.TOWER,
        "KDET_GND": FacilityType.TOWER,
        "KPTK_TWR": FacilityType.TOWER,
        "KPTK_GND": FacilityType.TOWER,
        # Pittsburgh Towers
        "KPIT_TWR": FacilityType.TOWER,
        "KPIT_GND": FacilityType.TOWER,
        "KPIT_DEL": FacilityType.TOWER,
        "KAGC_TWR": FacilityType.TOWER,
        "KAGC_GND": FacilityType.TOWER,
        "KBVI_TWR": FacilityType.TOWER,
        "KBVI_GND": FacilityType.TOWER,
        "KBTP_TWR": FacilityType.TOWER,
        "KBTP_GND": FacilityType.TOWER,
        # Indianapolis Towers
        "KIND_TWR": FacilityType.TOWER,
        "KIND_GND": FacilityType.TOWER,
        "KIND_DEL": FacilityType.TOWER,
        "KEYE_TWR": FacilityType.TOWER,
        "KEYE_GND": FacilityType.TOWER,
        "KMQJ_TWR": FacilityType.TOWER,
        "KMQJ_GND": FacilityType.TOWER,
        "KTYQ_TWR": FacilityType.TOWER,
        "KTYQ_GND": FacilityType.TOWER,
        # Columbus Towers
        "KCMH_TWR": FacilityType.TOWER,
        "KCMH_GND": FacilityType.TOWER,
        "KCMH_DEL": FacilityType.TOWER,
        "KOSU_TWR": FacilityType.TOWER,
        "KOSU_GND": FacilityType.TOWER,
        "KTZR_TWR": FacilityType.TOWER,
        "KTZR_GND": FacilityType.TOWER,
        "KLCK_TWR": FacilityType.TOWER,
        "KLCK_GND": FacilityType.TOWER,
        # Buffalo Towers
        "KBUF_TWR": FacilityType.TOWER,
        "KBUF_GND": FacilityType.TOWER,
        "KBUF_DEL": FacilityType.TOWER,
        "KIAG_TWR": FacilityType.TOWER,
        "KIAG_GND": FacilityType.TOWER,
        "KGVQ_TWR": FacilityType.TOWER,
        "KGVQ_GND": FacilityType.TOWER,
        "KROC_TWR": FacilityType.TOWER,
        "KROC_GND": FacilityType.TOWER,
        # Centers
        "ZNY": FacilityType.CENTER,
        "ZBW": FacilityType.CENTER,
        "ZDC": FacilityType.CENTER,
        "ZOB": FacilityType.CENTER,
        "ZID": FacilityType.CENTER,
    })

    def validate(
        self,
        from_position: "ControllerPosition",
        to_position: "ControllerPosition",
        callsign: str,
        all_positions: Optional[dict[str, "ControllerPosition"]] = None,
    ) -> tuple[bool, Optional[str]]:
        """
        Validate a handoff against all constraints.

        Args:
            from_position: Position releasing control
            to_position: Position receiving control
            callsign: Aircraft callsign
            all_positions: All positions for uniqueness check

        Returns:
            Tuple of (is_valid, error_message)
        """
        # Check self-handoff (Alloy: NoSelfHandoff)
        valid, error = self._check_self_handoff(from_position, to_position)
        if not valid:
            return False, error

        # Check facility adjacency (Alloy: ValidHandoffPairs)
        valid, error = self._check_adjacency(from_position, to_position)
        if not valid:
            return False, error

        # Check facility type transition (Alloy: ValidFacilityTransition)
        valid, error = self._check_facility_transition(from_position, to_position)
        if not valid:
            return False, error

        # Check unique ownership (Alloy: UniqueOwnership)
        if all_positions:
            valid, error = self._check_unique_ownership(
                callsign, to_position, all_positions
            )
            if not valid:
                return False, error

        return True, None

    def _check_self_handoff(
        self,
        from_position: "ControllerPosition",
        to_position: "ControllerPosition",
    ) -> tuple[bool, Optional[str]]:
        """Check that handoff is not to the same position (Alloy: NoSelfHandoff)."""
        if from_position.position_id == to_position.position_id:
            return False, f"Cannot handoff to same position: {from_position.position_id}"
        if from_position.id == to_position.id:
            return False, f"Cannot handoff to same position"
        return True, None

    def _check_adjacency(
        self,
        from_position: "ControllerPosition",
        to_position: "ControllerPosition",
    ) -> tuple[bool, Optional[str]]:
        """Check facility adjacency (Alloy: ValidHandoffPairs)."""
        from_facility = from_position.facility
        to_facility = to_position.facility

        # Same facility is always valid
        if from_facility == to_facility:
            return True, None

        # Check adjacency graph
        adjacent = self.facility_adjacency.get(from_facility, set())
        if to_facility in adjacent:
            return True, None

        # Check reverse (adjacency is symmetric)
        reverse_adjacent = self.facility_adjacency.get(to_facility, set())
        if from_facility in reverse_adjacent:
            return True, None

        return False, (
            f"Handoff not allowed: {from_facility} and {to_facility} are not adjacent. "
            f"Valid adjacent facilities for {from_facility}: {adjacent}"
        )

    def _check_facility_transition(
        self,
        from_position: "ControllerPosition",
        to_position: "ControllerPosition",
    ) -> tuple[bool, Optional[str]]:
        """Check facility type transition (Alloy: ValidFacilityTransition)."""
        from_type = self._get_facility_type(from_position.facility)
        to_type = self._get_facility_type(to_position.facility)

        if from_type is None or to_type is None:
            # Unknown facility type - allow (may be custom facility)
            return True, None

        if (from_type, to_type) in self.VALID_TRANSITIONS:
            return True, None

        return False, (
            f"Invalid facility transition: {from_type.name} → {to_type.name}. "
            f"Valid transitions: Tower↔TRACON↔Center"
        )

    def _get_facility_type(self, facility_id: str) -> Optional[FacilityType]:
        """Get facility type from ID."""
        # Direct lookup
        if facility_id in self.facility_types:
            return self.facility_types[facility_id]

        # Try prefix matching (e.g., "KJFK_TWR_E" → TOWER)
        for known_id, ftype in self.facility_types.items():
            if facility_id.startswith(known_id):
                return ftype

        # Infer from suffix
        if "_TWR" in facility_id or "_GND" in facility_id or "_DEL" in facility_id:
            return FacilityType.TOWER
        if "_APP" in facility_id or "_DEP" in facility_id:
            return FacilityType.TRACON
        if facility_id.startswith("Z"):
            return FacilityType.CENTER

        return None

    def _check_unique_ownership(
        self,
        callsign: str,
        to_position: "ControllerPosition",
        all_positions: dict[str, "ControllerPosition"],
    ) -> tuple[bool, Optional[str]]:
        """Check that aircraft won't have multiple controllers (Alloy: UniqueOwnership)."""
        tracking_positions = []
        for pos_id, pos in all_positions.items():
            if callsign in pos.aircraft_tracked and pos_id != to_position.position_id:
                tracking_positions.append(pos_id)

        # During handoff, the from_position still tracks - that's expected
        # We're checking no OTHER position tracks (besides from and to)
        if len(tracking_positions) > 1:
            return False, (
                f"Aircraft {callsign} already tracked by multiple positions: "
                f"{tracking_positions}"
            )

        return True, None

    def check_ifr_tracked(
        self,
        ifr_aircraft: set[str],
        all_positions: dict[str, "ControllerPosition"],
    ) -> list[str]:
        """
        Check that all IFR aircraft have a controller (Alloy: IFRAircraftAlwaysTracked).

        Args:
            ifr_aircraft: Set of IFR aircraft callsigns
            all_positions: All controller positions

        Returns:
            List of untracked IFR aircraft callsigns
        """
        tracked = set()
        for pos in all_positions.values():
            tracked.update(pos.aircraft_tracked)

        untracked = ifr_aircraft - tracked
        if untracked:
            logger.warning(f"IFR aircraft without controller: {untracked}")

        return list(untracked)

    def add_facility_adjacency(self, facility1: str, facility2: str) -> None:
        """Add adjacency between two facilities (symmetric)."""
        if facility1 not in self.facility_adjacency:
            self.facility_adjacency[facility1] = set()
        if facility2 not in self.facility_adjacency:
            self.facility_adjacency[facility2] = set()

        self.facility_adjacency[facility1].add(facility2)
        self.facility_adjacency[facility2].add(facility1)

    def set_facility_type(self, facility_id: str, facility_type: FacilityType) -> None:
        """Set the type for a facility."""
        self.facility_types[facility_id] = facility_type


@dataclass
class Handoff:
    """
    A handoff between two controller positions.

    Represents the transfer of control responsibility for an aircraft.
    """

    id: str = field(default_factory=lambda: str(uuid4()))

    # Aircraft
    callsign: str = ""

    # Positions involved
    from_position: str = ""  # Position ID
    to_position: str = ""  # Position ID

    # Status
    initiated_at: Optional[datetime] = None
    accepted_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    rejected: bool = False
    rejection_reason: Optional[str] = None

    # Communication
    radar_identified: bool = True
    frequency_change_issued: bool = False

    # Data
    altitude_at_handoff: Optional[int] = None
    heading_at_handoff: Optional[int] = None
    special_instructions: Optional[str] = None

    @property
    def is_pending(self) -> bool:
        """Check if handoff is pending acceptance."""
        return self.initiated_at is not None and self.accepted_at is None

    @property
    def is_complete(self) -> bool:
        """Check if handoff is complete."""
        return self.completed_at is not None

    def initiate(self) -> None:
        """Initiate the handoff."""
        self.initiated_at = datetime.now(timezone.utc)
        logger.info(f"Handoff initiated: {self.callsign} from {self.from_position} to {self.to_position}")

    def accept(self) -> None:
        """Accept the handoff."""
        self.accepted_at = datetime.now(timezone.utc)
        logger.info(f"Handoff accepted: {self.callsign} by {self.to_position}")

    def reject(self, reason: str) -> None:
        """Reject the handoff."""
        self.rejected = True
        self.rejection_reason = reason
        logger.warning(f"Handoff rejected: {self.callsign} - {reason}")

    def complete(self) -> None:
        """Complete the handoff (pilot checked in on new freq)."""
        self.completed_at = datetime.now(timezone.utc)
        logger.info(f"Handoff complete: {self.callsign} now with {self.to_position}")


class HandoffManager:
    """
    Manages handoffs between controller positions.

    Tracks pending and completed handoffs, and ensures proper
    transfer of control. Validates handoffs against Alloy invariants.
    """

    def __init__(self, validator: Optional[HandoffValidator] = None):
        """Initialize handoff manager."""
        self._pending: dict[str, Handoff] = {}  # By callsign
        self._history: list[Handoff] = []
        self._validator = validator or HandoffValidator()
        self._all_positions: dict[str, ControllerPosition] = {}

    def register_position(self, position: ControllerPosition) -> None:
        """Register a position for tracking (used for uniqueness validation)."""
        self._all_positions[position.position_id] = position

    def unregister_position(self, position_id: str) -> None:
        """Unregister a position."""
        self._all_positions.pop(position_id, None)

    def initiate_handoff(
        self,
        callsign: str,
        from_position: ControllerPosition,
        to_position: ControllerPosition,
        aircraft: Optional[Aircraft] = None,
        validate: bool = True,
    ) -> tuple[Optional[Handoff], Optional[str]]:
        """
        Initiate a handoff between positions.

        Args:
            callsign: Aircraft callsign
            from_position: Current controlling position
            to_position: Receiving position
            aircraft: Aircraft object for state info
            validate: Whether to validate against Alloy constraints

        Returns:
            Tuple of (Handoff object or None, error message or None)
        """
        # Validate handoff if enabled
        if validate:
            is_valid, error = self._validator.validate(
                from_position, to_position, callsign, self._all_positions
            )
            if not is_valid:
                logger.warning(f"Handoff validation failed: {error}")
                return None, error

        handoff = Handoff(
            callsign=callsign,
            from_position=from_position.position_id,
            to_position=to_position.position_id,
        )

        if aircraft:
            handoff.altitude_at_handoff = int(aircraft.state.position.altitude_msl)
            handoff.heading_at_handoff = int(aircraft.state.heading)

        handoff.initiate()
        self._pending[callsign] = handoff

        # Update position pending counts
        from_position.pending_handoffs += 1
        to_position.pending_handoffs += 1

        return handoff, None

    def accept_handoff(
        self,
        callsign: str,
        from_position: ControllerPosition,
        to_position: ControllerPosition,
    ) -> Optional[Handoff]:
        """
        Accept a pending handoff.

        Args:
            callsign: Aircraft callsign
            from_position: Position releasing control
            to_position: Position accepting control

        Returns:
            Handoff object or None if not found
        """
        handoff = self._pending.get(callsign)
        if not handoff:
            logger.warning(f"No pending handoff for {callsign}")
            return None

        handoff.accept()

        # Update position pending counts
        from_position.pending_handoffs = max(0, from_position.pending_handoffs - 1)
        to_position.pending_handoffs = max(0, to_position.pending_handoffs - 1)

        return handoff

    def complete_handoff(
        self,
        callsign: str,
        from_position: ControllerPosition,
        to_position: ControllerPosition,
    ) -> Optional[Handoff]:
        """
        Complete a handoff (aircraft checked in on new frequency).

        Args:
            callsign: Aircraft callsign
            from_position: Position that released control
            to_position: Position that now has control

        Returns:
            Completed Handoff object or None
        """
        handoff = self._pending.get(callsign)
        if not handoff:
            return None

        handoff.complete()

        # Transfer aircraft tracking
        from_position.remove_aircraft(callsign)
        to_position.add_aircraft(callsign)

        # Move to history
        del self._pending[callsign]
        self._history.append(handoff)

        return handoff

    def reject_handoff(
        self,
        callsign: str,
        reason: str,
        from_position: ControllerPosition,
        to_position: ControllerPosition,
    ) -> Optional[Handoff]:
        """
        Reject a handoff.

        Args:
            callsign: Aircraft callsign
            reason: Reason for rejection
            from_position: Position that initiated
            to_position: Position that rejected

        Returns:
            Rejected Handoff object or None
        """
        handoff = self._pending.get(callsign)
        if not handoff:
            return None

        handoff.reject(reason)

        # Update pending counts
        from_position.pending_handoffs = max(0, from_position.pending_handoffs - 1)
        to_position.pending_handoffs = max(0, to_position.pending_handoffs - 1)

        # Move to history
        del self._pending[callsign]
        self._history.append(handoff)

        return handoff

    def get_pending(self, position_id: Optional[str] = None) -> list[Handoff]:
        """Get pending handoffs, optionally filtered by position."""
        if position_id:
            return [
                h for h in self._pending.values()
                if h.from_position == position_id or h.to_position == position_id
            ]
        return list(self._pending.values())

    def get_handoff(self, callsign: str) -> Optional[Handoff]:
        """Get pending handoff for an aircraft."""
        return self._pending.get(callsign)

    def cancel_handoff(self, callsign: str) -> Optional[Handoff]:
        """Cancel a pending handoff."""
        handoff = self._pending.get(callsign)
        if handoff:
            del self._pending[callsign]
            self._history.append(handoff)
            logger.info(f"Handoff cancelled: {callsign}")
        return handoff


@dataclass
class WorkloadMetrics:
    """Detailed workload metrics for a position."""

    position_id: str
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    # Aircraft counts
    aircraft_tracked: int = 0
    aircraft_in_conflict: int = 0
    aircraft_in_handoff: int = 0

    # Communication load
    transmissions_per_minute: float = 0.0
    frequency_congestion: float = 0.0  # 0-1 scale

    # Task load
    pending_clearances: int = 0
    pending_handoffs: int = 0
    pending_strips: int = 0

    # Complexity factors
    weather_factor: float = 1.0  # 1.0 = VMC, higher = more complex
    traffic_mix_factor: float = 1.0  # Complexity from mixed traffic
    airspace_complexity: float = 1.0  # Sector complexity

    # Computed workload score (0-100)
    workload_score: float = 0.0

    def compute_score(self) -> float:
        """Compute overall workload score."""
        base = (
            self.aircraft_tracked * WORKLOAD_AIRCRAFT_WEIGHT +
            self.aircraft_in_conflict * WORKLOAD_CONFLICT_WEIGHT +
            self.aircraft_in_handoff * WORKLOAD_HANDOFF_WEIGHT +
            self.transmissions_per_minute * WORKLOAD_COMM_WEIGHT
        )

        # Apply complexity factors
        complexity = (
            self.weather_factor *
            self.traffic_mix_factor *
            self.airspace_complexity
        )

        self.workload_score = min(100, base * complexity)
        return self.workload_score


# =============================================================================
# HANDOFF ACCEPTANCE VERIFICATION (FAA 7110.65 2-1-17)
# =============================================================================


class HandoffAcceptanceStatus(Enum):
    """Status of handoff acceptance per FAA 7110.65 2-1-17."""

    PENDING = auto()  # Handoff initiated, awaiting acceptance
    ACCEPTED = auto()  # Receiving controller accepted
    REJECTED = auto()  # Receiving controller rejected
    TIMEOUT = auto()  # Acceptance timeout exceeded
    COMPLETED = auto()  # Aircraft on new frequency


class HandoffRejectionReason(Enum):
    """Reasons for rejecting a handoff per FAA 7110.65 2-1-17."""

    WORKLOAD = auto()  # Unable due to workload
    CONFLICT = auto()  # Potential conflict in receiving sector
    ALTITUDE = auto()  # Aircraft not at expected altitude
    POSITION = auto()  # Aircraft not at expected position
    COMMUNICATION = auto()  # Communication issues
    RADAR = auto()  # Radar identification issues
    OTHER = auto()  # Other reason


@dataclass
class HandoffAcceptanceRecord:
    """Record of handoff acceptance per FAA 7110.65 2-1-17."""

    callsign: str
    from_position: str
    to_position: str
    initiated_at: datetime

    status: HandoffAcceptanceStatus = HandoffAcceptanceStatus.PENDING
    accepted_at: Optional[datetime] = None
    rejected_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None

    rejection_reason: Optional[HandoffRejectionReason] = None
    rejection_notes: str = ""

    # Verification per 2-1-17
    radar_identified: bool = False
    altitude_verified: bool = False
    position_verified: bool = False

    # Timing
    acceptance_time_sec: Optional[float] = None

    def get_status_duration_sec(self) -> float:
        """Get duration since initiation in seconds."""
        now = datetime.now(timezone.utc)
        return (now - self.initiated_at).total_seconds()


@dataclass
class HandoffAcceptanceVerifier:
    """
    Verifies handoff acceptance per FAA 7110.65 2-1-17.

    Per 7110.65 2-1-17 (Accepting/Initiating Handoffs):
    - Receiving controller must accept handoff before transfer
    - Receiving controller must verify radar identification
    - Transfer of control occurs when receiving controller accepts

    This verifier tracks handoff acceptance and enforces compliance.
    """

    # Timeout thresholds
    ACCEPTANCE_TIMEOUT_SEC: float = 60.0  # Time to accept handoff
    WARNING_THRESHOLD_SEC: float = 30.0  # Warning before timeout

    # Active handoffs
    active_handoffs: dict[str, HandoffAcceptanceRecord] = field(default_factory=dict)

    # History
    handoff_history: list[HandoffAcceptanceRecord] = field(default_factory=list)

    # Statistics
    total_handoffs: int = 0
    accepted_count: int = 0
    rejected_count: int = 0
    timeout_count: int = 0
    avg_acceptance_time_sec: float = 0.0

    def initiate_handoff(
        self,
        callsign: str,
        from_position: str,
        to_position: str,
    ) -> HandoffAcceptanceRecord:
        """
        Record handoff initiation per FAA 7110.65 2-1-17.

        Per 2-1-17, the receiving controller must be notified
        and must accept the handoff before control is transferred.

        Args:
            callsign: Aircraft callsign
            from_position: Initiating controller position
            to_position: Receiving controller position

        Returns:
            HandoffAcceptanceRecord
        """
        record = HandoffAcceptanceRecord(
            callsign=callsign,
            from_position=from_position,
            to_position=to_position,
            initiated_at=datetime.now(timezone.utc),
        )

        self.active_handoffs[callsign] = record
        self.total_handoffs += 1

        logger.info(
            f"7110.65 2-1-17: Handoff initiated {callsign} "
            f"{from_position} -> {to_position}"
        )

        return record

    def accept_handoff(
        self,
        callsign: str,
        radar_identified: bool = True,
        altitude_verified: bool = True,
        position_verified: bool = True,
    ) -> tuple[bool, Optional[str]]:
        """
        Accept handoff per FAA 7110.65 2-1-17.

        Per 2-1-17:
        - Receiving controller accepts the handoff
        - Radar identification must be verified
        - Transfer of control occurs upon acceptance

        Args:
            callsign: Aircraft callsign
            radar_identified: Whether radar contact verified
            altitude_verified: Whether altitude is as expected
            position_verified: Whether position is as expected

        Returns:
            (success, reason_if_failed)
        """
        record = self.active_handoffs.get(callsign)
        if not record:
            return False, "No pending handoff for this aircraft"

        # Verify identification per 2-1-17
        if not radar_identified:
            logger.warning(
                f"7110.65 2-1-17: {callsign} handoff acceptance "
                f"without radar identification"
            )
            # Can still accept but flag the issue

        record.status = HandoffAcceptanceStatus.ACCEPTED
        record.accepted_at = datetime.now(timezone.utc)
        record.radar_identified = radar_identified
        record.altitude_verified = altitude_verified
        record.position_verified = position_verified

        # Calculate acceptance time
        record.acceptance_time_sec = (
            record.accepted_at - record.initiated_at
        ).total_seconds()

        self.accepted_count += 1

        # Update average
        total_time = self.avg_acceptance_time_sec * (self.accepted_count - 1)
        self.avg_acceptance_time_sec = (
            total_time + record.acceptance_time_sec
        ) / self.accepted_count

        logger.info(
            f"7110.65 2-1-17: {callsign} handoff ACCEPTED "
            f"({record.acceptance_time_sec:.1f}s)"
        )

        return True, None

    def reject_handoff(
        self,
        callsign: str,
        reason: HandoffRejectionReason,
        notes: str = "",
    ) -> tuple[bool, Optional[str]]:
        """
        Reject handoff per FAA 7110.65 2-1-17.

        Per 2-1-17, receiving controller may reject if unable
        to accept the aircraft due to workload, conflict, etc.

        Args:
            callsign: Aircraft callsign
            reason: Reason for rejection
            notes: Additional notes

        Returns:
            (success, reason_if_failed)
        """
        record = self.active_handoffs.get(callsign)
        if not record:
            return False, "No pending handoff for this aircraft"

        record.status = HandoffAcceptanceStatus.REJECTED
        record.rejected_at = datetime.now(timezone.utc)
        record.rejection_reason = reason
        record.rejection_notes = notes

        self.rejected_count += 1

        # Move to history
        del self.active_handoffs[callsign]
        self.handoff_history.append(record)

        logger.warning(
            f"7110.65 2-1-17: {callsign} handoff REJECTED "
            f"({reason.name}: {notes})"
        )

        return True, None

    def complete_handoff(
        self,
        callsign: str,
    ) -> tuple[bool, Optional[str]]:
        """
        Complete handoff (aircraft on new frequency).

        Args:
            callsign: Aircraft callsign

        Returns:
            (success, reason_if_failed)
        """
        record = self.active_handoffs.get(callsign)
        if not record:
            return False, "No pending handoff for this aircraft"

        if record.status != HandoffAcceptanceStatus.ACCEPTED:
            return False, "Handoff not yet accepted"

        record.status = HandoffAcceptanceStatus.COMPLETED
        record.completed_at = datetime.now(timezone.utc)

        # Move to history
        del self.active_handoffs[callsign]
        self.handoff_history.append(record)

        logger.info(f"7110.65 2-1-17: {callsign} handoff COMPLETE")

        return True, None

    def check_timeouts(self) -> list[str]:
        """
        Check for handoff acceptance timeouts per 7110.65 2-1-17.

        Returns:
            List of callsigns that timed out
        """
        now = datetime.now(timezone.utc)
        timed_out = []

        for callsign, record in list(self.active_handoffs.items()):
            if record.status != HandoffAcceptanceStatus.PENDING:
                continue

            duration = (now - record.initiated_at).total_seconds()

            if duration > self.ACCEPTANCE_TIMEOUT_SEC:
                record.status = HandoffAcceptanceStatus.TIMEOUT
                timed_out.append(callsign)
                self.timeout_count += 1

                # Move to history
                del self.active_handoffs[callsign]
                self.handoff_history.append(record)

                logger.error(
                    f"7110.65 2-1-17: {callsign} handoff TIMEOUT "
                    f"(no acceptance after {duration:.0f}s)"
                )

            elif duration > self.WARNING_THRESHOLD_SEC:
                logger.warning(
                    f"7110.65 2-1-17: {callsign} handoff pending "
                    f"{duration:.0f}s - approaching timeout"
                )

        return timed_out

    def get_pending_handoffs(self) -> list[HandoffAcceptanceRecord]:
        """Get all pending handoffs awaiting acceptance."""
        return [
            r for r in self.active_handoffs.values()
            if r.status == HandoffAcceptanceStatus.PENDING
        ]

    def get_statistics(self) -> dict:
        """Get handoff acceptance statistics."""
        acceptance_rate = (
            self.accepted_count / self.total_handoffs * 100
            if self.total_handoffs > 0
            else 100.0
        )

        return {
            "total_handoffs": self.total_handoffs,
            "accepted": self.accepted_count,
            "rejected": self.rejected_count,
            "timeouts": self.timeout_count,
            "pending": len(self.get_pending_handoffs()),
            "acceptance_rate_percent": acceptance_rate,
            "avg_acceptance_time_sec": self.avg_acceptance_time_sec,
            "rejection_reasons": self._count_rejection_reasons(),
        }

    def _count_rejection_reasons(self) -> dict[str, int]:
        """Count handoff rejections by reason."""
        counts: dict[str, int] = {}
        for record in self.handoff_history:
            if record.rejection_reason:
                reason = record.rejection_reason.name
                counts[reason] = counts.get(reason, 0) + 1
        return counts
