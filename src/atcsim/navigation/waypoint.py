"""
Navigation waypoints, fixes, and navaids.

Defines the core navigation entities used for flight planning
and aircraft guidance.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Optional
from uuid import uuid4

from atcsim.entities.aircraft import Position3D


class NavaidType(Enum):
    """Type of navigation aid."""

    VOR = auto()  # VHF Omnidirectional Range
    VORTAC = auto()  # VOR with TACAN
    VOR_DME = auto()  # VOR with Distance Measuring Equipment
    TACAN = auto()  # Tactical Air Navigation
    NDB = auto()  # Non-Directional Beacon
    NDB_DME = auto()  # NDB with DME
    DME = auto()  # DME only
    ILS = auto()  # Instrument Landing System
    LOC = auto()  # Localizer only
    GS = auto()  # Glideslope
    OM = auto()  # Outer Marker
    MM = auto()  # Middle Marker
    IM = auto()  # Inner Marker


class NavaidClass(Enum):
    """Navaid service class/range."""

    TERMINAL = "T"  # 25 nm
    LOW = "L"  # 40 nm
    HIGH = "H"  # 130 nm (40 nm below 18,000, 100 nm 18,000-45,000, 130 nm 45,000-60,000)


class FixType(Enum):
    """Type of navigation fix."""

    RNAV = auto()  # RNAV waypoint
    NRS = auto()  # Navigation Reference System point
    CNF = auto()  # Computer Navigation Fix
    REP_PT = auto()  # Reporting point
    COORD = auto()  # Coordinate-based fix
    MIL = auto()  # Military fix
    ARTCC_BDRY = auto()  # ARTCC boundary fix


class AirwayType(Enum):
    """Type of airway."""

    JET = "J"  # Jet route (FL180+)
    VICTOR = "V"  # Victor airway (below FL180)
    TANGO = "T"  # RNAV T-route
    QUEBEC = "Q"  # RNAV Q-route
    RNAV_T = "T"  # Alias for TANGO
    RNAV_Q = "Q"  # Alias for QUEBEC
    OTHER = "X"  # Other airway types


@dataclass
class Navaid:
    """
    Navigation aid (VOR, NDB, DME, etc.).

    Provides radio navigation guidance to aircraft.
    """

    id: str = field(default_factory=lambda: str(uuid4()))
    identifier: str = ""  # 3-letter ID like "JFK"
    name: str = ""  # Full name like "Kennedy"
    navaid_type: NavaidType = NavaidType.VOR

    # Position
    position: Position3D = field(default_factory=lambda: Position3D(0, 0, 0))

    # Radio characteristics
    frequency: Optional[float] = None  # MHz for VOR, kHz for NDB
    channel: Optional[str] = None  # TACAN channel
    magnetic_variation: float = 0.0  # Degrees (positive = east)

    # Service volume
    navaid_class: NavaidClass = NavaidClass.HIGH
    range_nm: float = 130.0  # Service range in nautical miles

    # Status
    operational: bool = True
    restrictions: Optional[str] = None

    # Location info
    artcc: str = ""  # Controlling ARTCC (e.g., "ZNY")
    state: str = ""  # US state code

    def format_frequency(self) -> str:
        """Format frequency for display."""
        if self.frequency is None:
            return ""
        if self.navaid_type == NavaidType.NDB:
            return f"{self.frequency:.0f} kHz"
        return f"{self.frequency:.2f}"

    def is_in_range(self, position: Position3D) -> bool:
        """Check if a position is within the navaid's service volume."""
        distance = self.position.distance_to(position)
        return distance <= self.range_nm

    def bearing_from(self, position: Position3D) -> float:
        """Calculate radial from navaid to position."""
        return self.position.bearing_to(position)

    def __repr__(self) -> str:
        freq_str = f", {self.format_frequency()}" if self.frequency else ""
        return f"Navaid({self.identifier}, {self.navaid_type.name}{freq_str})"


@dataclass
class Fix:
    """
    Navigation fix/waypoint.

    A defined geographic point used for navigation. Can be
    a named fix (5-letter) or coordinate-based.
    """

    id: str = field(default_factory=lambda: str(uuid4()))
    identifier: str = ""  # 5-letter ID like "MERIT"
    name: str = ""  # Full name if different from identifier

    # Position
    position: Position3D = field(default_factory=lambda: Position3D(0, 0, 0))

    # Type and usage
    fix_type: FixType = FixType.RNAV
    is_compulsory_reporting: bool = False

    # Location info
    artcc: str = ""
    state: str = ""

    # Associated airways/procedures
    on_airways: list[str] = field(default_factory=list)  # Airway identifiers

    def distance_to(self, other: "Fix") -> float:
        """Calculate distance to another fix."""
        return self.position.distance_to(other.position)

    def bearing_to(self, other: "Fix") -> float:
        """Calculate bearing to another fix."""
        return self.position.bearing_to(other.position)

    def __repr__(self) -> str:
        return f"Fix({self.identifier})"

    def __hash__(self) -> int:
        return hash(self.identifier)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Fix):
            return False
        return self.identifier == other.identifier


@dataclass
class AirwaySegment:
    """
    A segment of an airway between two fixes.
    """

    from_fix: str  # Fix identifier
    to_fix: str  # Fix identifier

    # Altitudes
    minimum_enroute_altitude: int = 0  # MEA in feet
    minimum_obstruction_clearance: Optional[int] = None  # MOCA
    maximum_authorized_altitude: Optional[int] = None  # MAA

    # Distance and course
    distance_nm: float = 0.0
    course_magnetic: float = 0.0
    course_true: float = 0.0

    # Direction restriction
    direction: Optional[str] = None  # "E", "W", or None for bidirectional

    def __repr__(self) -> str:
        return f"Segment({self.from_fix}->{self.to_fix}, {self.distance_nm:.1f}nm)"


@dataclass
class Airway:
    """
    Published airway (Victor, Jet, or RNAV route).

    A defined route between navaids/fixes for IFR flight.
    """

    id: str = field(default_factory=lambda: str(uuid4()))
    identifier: str = ""  # e.g., "J80", "V16", "Q436"
    airway_type: AirwayType = AirwayType.JET

    # Altitude limits
    base_altitude: int = 0  # Lowest usable altitude
    top_altitude: int = 60000  # Highest usable altitude

    # Route segments
    segments: list[AirwaySegment] = field(default_factory=list)

    # All fixes on this airway (ordered)
    fixes: list[str] = field(default_factory=list)

    @property
    def total_distance(self) -> float:
        """Total airway distance in nautical miles."""
        return sum(seg.distance_nm for seg in self.segments)

    def get_fixes_between(self, from_fix: str, to_fix: str) -> list[str]:
        """Get all fixes between two points on the airway."""
        if from_fix not in self.fixes or to_fix not in self.fixes:
            return []

        from_idx = self.fixes.index(from_fix)
        to_idx = self.fixes.index(to_fix)

        if from_idx < to_idx:
            return self.fixes[from_idx : to_idx + 1]
        else:
            # Reverse direction
            return self.fixes[to_idx : from_idx + 1][::-1]

    def contains_fix(self, fix_id: str) -> bool:
        """Check if airway contains a fix."""
        return fix_id in self.fixes

    def __repr__(self) -> str:
        return f"Airway({self.identifier}, {len(self.fixes)} fixes, {self.total_distance:.0f}nm)"


@dataclass
class Intersection:
    """
    An intersection of two or more airways or radials.

    Intersections are often used as reporting points.
    """

    fix: Fix
    airways: list[str] = field(default_factory=list)  # Airways passing through
    defined_by: list[tuple[str, float]] = field(default_factory=list)  # (navaid, radial) pairs

    def __repr__(self) -> str:
        return f"Intersection({self.fix.identifier}, airways={self.airways})"


# Common NYC area fixes (for initial data)
NYC_FIXES: dict[str, tuple[float, float]] = {
    # Kennedy arrivals
    "MERIT": (40.5894, -73.3064),
    "ROBER": (40.9667, -73.3333),
    "CAMRN": (40.7833, -73.9833),
    "LENDY": (41.0167, -73.8000),
    "CCC": (41.0611, -72.7922),  # Cambridge
    # Kennedy departures
    "BETTE": (40.5000, -73.9500),
    "HAPIE": (40.5333, -73.6167),
    "DIXIE": (39.8833, -74.1000),
    "WHITE": (41.2333, -73.6833),
    # LaGuardia
    "RNGRR": (40.9333, -73.5833),
    "KORRY": (40.8667, -73.6833),
    "GLDMN": (40.8500, -73.9167),
    "TNNIS": (40.6667, -73.7500),
    # Common enroute
    "COATE": (41.2833, -74.3667),
    "NEION": (40.8500, -73.1500),
    "BAYYS": (40.5833, -73.1333),
    "WAVEY": (39.8500, -73.2000),
    "SHIPP": (40.3333, -73.7000),
    "PARCH": (40.9500, -72.8333),
    "JUDDS": (41.4500, -73.7500),
}


def create_nyc_fixes() -> dict[str, Fix]:
    """Create NYC area navigation fixes."""
    fixes = {}
    for identifier, (lat, lon) in NYC_FIXES.items():
        fixes[identifier] = Fix(
            identifier=identifier,
            position=Position3D(lat, lon, 0),
            fix_type=FixType.RNAV,
            artcc="ZNY",
        )
    return fixes


# Common NYC area navaids
NYC_NAVAIDS: dict[str, tuple[float, float, float, NavaidType]] = {
    "JFK": (40.6397, -73.7789, 115.9, NavaidType.VOR_DME),
    "LGA": (40.7833, -73.8833, 113.1, NavaidType.VOR_DME),
    "EWR": (40.6917, -74.1708, 108.2, NavaidType.VOR_DME),
    "TEB": (40.8583, -74.0608, 108.4, NavaidType.VOR_DME),
    "DPK": (40.7931, -73.2136, 117.7, NavaidType.VOR_DME),  # Deer Park
    "HPN": (41.0667, -73.7167, 110.8, NavaidType.VOR_DME),  # White Plains
    "CMK": (41.0611, -72.7922, 114.8, NavaidType.VOR_DME),  # Cambridge
    "BDR": (41.1500, -73.1333, 108.0, NavaidType.VOR_DME),  # Bridgeport
    "COL": (40.8833, -74.5667, 115.4, NavaidType.VOR_DME),  # Colts Neck
    "SBJ": (40.6833, -74.5000, 112.5, NavaidType.VOR_DME),  # Solberg
}


def create_nyc_navaids() -> dict[str, Navaid]:
    """Create NYC area navigation aids."""
    navaids = {}
    for identifier, (lat, lon, freq, nav_type) in NYC_NAVAIDS.items():
        navaids[identifier] = Navaid(
            identifier=identifier,
            name=identifier,
            navaid_type=nav_type,
            position=Position3D(lat, lon, 0),
            frequency=freq,
            artcc="ZNY",
            navaid_class=NavaidClass.HIGH if nav_type in (NavaidType.VOR, NavaidType.VORTAC, NavaidType.VOR_DME) else NavaidClass.TERMINAL,
        )
    return navaids


# =============================================================================
# PHILADELPHIA TRACON NAVIGATION DATA
# =============================================================================

# Philadelphia area fixes
PHL_FIXES: dict[str, tuple[float, float]] = {
    # Corner post / arrival entry fixes
    "BUNTS": (40.0833, -75.6333),  # NW - Midwest arrivals
    "MAZIE": (40.1500, -74.8333),  # NE - NYC/New England arrivals
    "TERRI": (39.5000, -75.0833),  # S - Southeast arrivals
    "PENNS": (40.1167, -74.7500),  # N90/PHL coordination fix

    # STAR waypoints - BUNTS3
    "COFFY": (40.0500, -75.5500),
    "HARIS": (39.9833, -75.4833),
    "DAYEL": (39.9333, -75.4000),
    "CYRIL": (39.9000, -75.3333),

    # STAR waypoints - BOJID4 (RNAV)
    "BOJID": (40.0167, -75.6500),
    "DEPUT": (39.9667, -75.5500),
    "SKUKY": (39.9167, -75.4500),
    "JORDY": (39.8833, -75.3667),

    # STAR waypoints - SLATT6 (from NYC)
    "SLATT": (40.1333, -74.9000),
    "DITCH": (40.0667, -75.0000),
    "SHARZ": (40.0000, -75.0833),
    "CRDNL": (39.9500, -75.1500),

    # STAR waypoints - JIIMS4 (from N90)
    "JIIMS": (40.1667, -74.7667),  # Primary NYC handoff fix
    "ZIZZI": (40.1000, -74.8500),
    "OXMAN": (40.0333, -74.9333),

    # STAR waypoints - SPUDS7 (SW arrivals)
    "SPUDS": (39.6000, -75.5000),
    "MIKAH": (39.6667, -75.4333),
    "FATIR": (39.7333, -75.3667),
    "DREEM": (39.7833, -75.3000),

    # STAR waypoints - PAATS4 (S arrivals)
    "PAATS": (39.5500, -75.2000),
    "HEKMN": (39.6167, -75.2167),
    "JBERG": (39.6833, -75.2333),
    "FLAWL": (39.7500, -75.2500),

    # SID waypoints - PHILADELPHIA4
    "KRISY": (39.9000, -75.1500),
    "DUMMR": (39.9500, -75.0500),
    "AGARD": (40.0000, -74.9500),

    # SID waypoints - JIIMS4 departure
    "GREKO": (39.9333, -75.1667),
    "DUNKK": (39.9833, -75.0833),
    "WEVOL": (40.0333, -75.0000),

    # SID waypoints - BOJID4 departure
    "DUTCH": (39.8500, -75.3500),
    "ESENT": (39.8833, -75.4167),
    "MEAZL": (39.9167, -75.5000),

    # SID waypoints - SPUDS7 departure
    "BLEWS": (39.8167, -75.3000),
    "GARDS": (39.7500, -75.3833),
    "ROBRT": (39.6833, -75.4500),

    # Final approach fixes and transitions
    "JEFFY": (39.8667, -75.3167),  # 27L final
    "WOODY": (39.8833, -75.3333),  # 27R final
    "BRDGE": (39.8500, -75.1500),  # 09R final
    "TRAKK": (39.8333, -75.1333),  # 09L final

    # Missed approach points
    "PHIFE": (39.9000, -75.2833),  # Missed approach holding
    "ADOCK": (39.8667, -75.2000),  # Alternate missed approach

    # Additional PHL area fixes
    "DANDY": (39.9500, -75.4667),
    "STUBY": (39.8167, -75.3667),
    "BIGGS": (39.9833, -75.3167),
    "ARUND": (39.7000, -75.2833),
    "SEPTA": (40.0333, -75.2333),  # Named for SEPTA transit
}


def create_phl_fixes() -> dict[str, Fix]:
    """Create Philadelphia area navigation fixes."""
    fixes = {}
    for identifier, (lat, lon) in PHL_FIXES.items():
        # Determine if fix is a compulsory reporting point (corner posts)
        is_compulsory = identifier in {"BUNTS", "MAZIE", "TERRI", "JIIMS", "PENNS"}

        fixes[identifier] = Fix(
            identifier=identifier,
            position=Position3D(lat, lon, 0),
            fix_type=FixType.RNAV,
            artcc="ZDC" if lat < 39.7 else "ZNY",  # Approximate ARTCC boundary
            is_compulsory_reporting=is_compulsory,
            state="PA" if lon > -75.8 else "DE" if lon < -75.4 and lat < 39.8 else "NJ",
        )
    return fixes


# Philadelphia area navaids
PHL_NAVAIDS: dict[str, tuple[float, float, float, NavaidType]] = {
    # Primary navaids
    "PHL": (39.8719, -75.2411, 108.2, NavaidType.VOR_DME),  # Philadelphia VOR
    "PTW": (40.2396, -75.5567, 116.5, NavaidType.VORTAC),   # Pottstown VORTAC
    "VCN": (39.6167, -74.8500, 113.4, NavaidType.VOR_DME),  # Cedar Lake VOR
    "DQO": (39.9972, -75.0025, 114.0, NavaidType.VOR_DME),  # DuPont VOR
    "MXE": (40.0833, -75.6667, 113.2, NavaidType.VOR_DME),  # Modena VOR

    # Additional navaids in PHL TRACON coverage
    "OOD": (39.6500, -75.7500, 114.7, NavaidType.VOR_DME),  # Woodstown VOR
    "ENO": (39.5167, -75.3833, 117.9, NavaidType.VOR_DME),  # Smyrna VOR
    "SEG": (40.4833, -74.6000, 116.1, NavaidType.VOR_DME),  # Solberg VOR (shared with N90)

    # NDBs (legacy)
    "PNE": (40.0819, -75.0106, 391.0, NavaidType.NDB),      # Northeast Philadelphia NDB
}


def create_phl_navaids() -> dict[str, Navaid]:
    """Create Philadelphia area navigation aids."""
    navaids = {}
    for identifier, (lat, lon, freq, nav_type) in PHL_NAVAIDS.items():
        # Determine ARTCC
        if lat > 40.0:
            artcc = "ZNY"
        elif lat < 39.6:
            artcc = "ZDC"
        else:
            artcc = "ZNY"  # PHL TRACON is under ZNY

        navaids[identifier] = Navaid(
            identifier=identifier,
            name=identifier,
            navaid_type=nav_type,
            position=Position3D(lat, lon, 0),
            frequency=freq,
            artcc=artcc,
            navaid_class=(
                NavaidClass.HIGH
                if nav_type in (NavaidType.VOR, NavaidType.VORTAC, NavaidType.VOR_DME)
                else NavaidClass.TERMINAL
            ),
        )
    return navaids


# Inter-TRACON coordination fixes (PHL <-> N90)
PHL_N90_COORDINATION_FIXES: dict[str, tuple[float, float]] = {
    # Primary handoff points
    "JIIMS": (40.1667, -74.7667),  # PHL departures to NYC
    "MAZIE": (40.1500, -74.8333),  # NYC arrivals to PHL
    "PENNS": (40.1167, -74.7500),  # Alternate coordination point
    "ELIOT": (40.2000, -74.6000),  # High-altitude coordination
}


def create_phl_n90_coordination_fixes() -> dict[str, Fix]:
    """Create PHL-N90 inter-TRACON coordination fixes."""
    fixes = {}
    for identifier, (lat, lon) in PHL_N90_COORDINATION_FIXES.items():
        fixes[identifier] = Fix(
            identifier=identifier,
            position=Position3D(lat, lon, 0),
            fix_type=FixType.ARTCC_BDRY,
            artcc="ZNY",
            is_compulsory_reporting=True,
        )
    return fixes
