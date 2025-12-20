"""
Airport entity and related models.

Defines airports, runways, gates, and taxiways for the simulation.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Optional
from uuid import uuid4

from atcsim.entities.aircraft import Position3D


class RunwaySurface(Enum):
    """Runway surface type."""

    ASPHALT = auto()
    CONCRETE = auto()
    ASPHALT_CONCRETE = auto()
    GRASS = auto()
    GRAVEL = auto()
    DIRT = auto()
    WATER = auto()  # For seaplanes


class RunwayCondition(Enum):
    """Runway surface condition."""

    DRY = auto()
    WET = auto()
    CONTAMINATED = auto()
    SNOW = auto()
    ICE = auto()
    STANDING_WATER = auto()


class AirportClass(Enum):
    """Airspace classification for the airport."""

    CLASS_A = "A"  # Not applicable to airports
    CLASS_B = "B"  # Major airports (JFK, LAX)
    CLASS_C = "C"  # Busy airports with radar
    CLASS_D = "D"  # Airports with operating control tower
    CLASS_E = "E"  # Controlled airspace
    CLASS_G = "G"  # Uncontrolled


@dataclass
class ILSData:
    """Instrument Landing System data for a runway end."""

    frequency: str  # MHz, e.g., "110.90"
    course: float  # Degrees magnetic
    glideslope_angle: float = 3.0  # Degrees
    threshold_crossing_height: float = 50.0  # Feet
    category: str = "I"  # CAT I, II, III
    has_dme: bool = True
    identifier: str = ""  # e.g., "IJFK"


@dataclass
class RunwayEnd:
    """
    One end of a runway.

    Runways are bidirectional, so a single physical runway has two ends
    (e.g., 04L and 22R).
    """

    designator: str  # e.g., "04L", "22R", "09"
    heading: float  # Magnetic heading in degrees

    # Threshold position
    threshold_position: Position3D
    threshold_elevation: float  # Feet MSL
    displaced_threshold: float = 0.0  # Feet of displaced threshold

    # Approach aids
    ils: Optional[ILSData] = None
    has_vasi: bool = False
    has_papi: bool = True

    # Lighting
    approach_lights: str = "MALSR"  # ALSF-1, ALSF-2, MALSR, MALSF, etc.
    runway_lights: str = "HIRL"  # HIRL, MIRL, LIRL
    touchdown_zone_lights: bool = True
    centerline_lights: bool = True

    @property
    def reciprocal_designator(self) -> str:
        """Calculate the reciprocal runway designator."""
        # Parse the number and suffix
        num_str = ""
        suffix = ""
        for char in self.designator:
            if char.isdigit():
                num_str += char
            else:
                suffix = char

        runway_num = int(num_str)
        reciprocal_num = (runway_num + 18) % 36
        if reciprocal_num == 0:
            reciprocal_num = 36

        # Swap L/R suffix
        if suffix == "L":
            suffix = "R"
        elif suffix == "R":
            suffix = "L"

        return f"{reciprocal_num:02d}{suffix}"

    def __repr__(self) -> str:
        ils_str = f", ILS {self.ils.frequency}" if self.ils else ""
        return f"RunwayEnd({self.designator}, HDG {self.heading:.0f}{ils_str})"


@dataclass
class Runway:
    """
    A physical runway.

    Contains data for both ends of the runway.
    """

    id: str = field(default_factory=lambda: str(uuid4()))
    identifier: str = ""  # e.g., "04L/22R"

    # Physical characteristics
    length: float = 0.0  # Feet
    width: float = 0.0  # Feet
    surface: RunwaySurface = RunwaySurface.ASPHALT_CONCRETE

    # Runway ends (always 2)
    primary_end: Optional[RunwayEnd] = None
    secondary_end: Optional[RunwayEnd] = None

    # Current state
    condition: RunwayCondition = RunwayCondition.DRY
    is_active: bool = True
    is_closed: bool = False

    # Weight limits
    weight_bearing_capacity: Optional[float] = None  # Pounds

    def get_end(self, designator: str) -> Optional[RunwayEnd]:
        """Get a specific runway end by designator."""
        if self.primary_end and self.primary_end.designator == designator:
            return self.primary_end
        if self.secondary_end and self.secondary_end.designator == designator:
            return self.secondary_end
        return None

    @property
    def available(self) -> bool:
        """Check if runway is available for operations."""
        return self.is_active and not self.is_closed

    def __repr__(self) -> str:
        return f"Runway({self.identifier}, {self.length:.0f}x{self.width:.0f}ft)"


@dataclass
class Gate:
    """
    An airport gate/stand.
    """

    id: str = field(default_factory=lambda: str(uuid4()))
    identifier: str = ""  # e.g., "A1", "B22"
    terminal: str = ""

    # Position and orientation
    position: Position3D = field(default_factory=lambda: Position3D(0, 0, 0))
    heading: float = 0.0  # Aircraft nose direction when parked

    # Capabilities
    jet_bridge: bool = True
    ground_power: bool = True
    max_aircraft_size: str = "C"  # ADG category (A-F)

    # State
    is_occupied: bool = False
    occupied_by: Optional[str] = None  # Aircraft callsign
    is_available: bool = True

    def can_accommodate(self, aircraft_category: str) -> bool:
        """Check if gate can accommodate an aircraft category."""
        categories = ["A", "B", "C", "D", "E", "F"]
        if aircraft_category not in categories:
            return False
        if self.max_aircraft_size not in categories:
            return True
        return categories.index(aircraft_category) <= categories.index(
            self.max_aircraft_size
        )

    def __repr__(self) -> str:
        status = "occupied" if self.is_occupied else "available"
        return f"Gate({self.identifier}, {self.terminal}, {status})"


@dataclass
class Taxiway:
    """
    A taxiway segment.
    """

    id: str = field(default_factory=lambda: str(uuid4()))
    identifier: str = ""  # e.g., "A", "B", "K"

    # Path definition
    centerline: list[Position3D] = field(default_factory=list)
    width: float = 75.0  # Feet

    # Restrictions
    weight_limit: Optional[float] = None  # Pounds
    wingspan_limit: Optional[float] = None  # Feet
    is_one_way: bool = False
    direction: Optional[float] = None  # If one-way, heading direction

    # Connections
    connects_to_runway: Optional[str] = None
    connects_to_gates: list[str] = field(default_factory=list)

    def __repr__(self) -> str:
        return f"Taxiway({self.identifier})"


@dataclass
class AirportFrequency:
    """Radio frequency assignment for an airport."""

    frequency: str  # e.g., "120.800"
    name: str  # e.g., "JFK Tower"
    frequency_type: str  # "ATIS", "GROUND", "TOWER", "APPROACH", "DEPARTURE", "CLEARANCE"
    sector: Optional[str] = None  # e.g., "NORTH", "SOUTH" for split frequencies

    def __repr__(self) -> str:
        return f"Frequency({self.name}: {self.frequency})"


@dataclass
class Airport:
    """
    Complete airport model.

    Contains all runways, gates, taxiways, and operational data.
    """

    id: str = field(default_factory=lambda: str(uuid4()))

    # Identifiers
    icao: str = ""  # "KJFK"
    iata: str = ""  # "JFK"
    faa_id: str = ""  # FAA identifier
    name: str = ""  # "John F. Kennedy International Airport"

    # Location
    position: Position3D = field(default_factory=lambda: Position3D(0, 0, 0))
    elevation: float = 0.0  # Feet MSL
    magnetic_variation: float = 0.0  # Degrees (positive = east)

    # Airspace
    airport_class: AirportClass = AirportClass.CLASS_B

    # Infrastructure
    runways: dict[str, Runway] = field(default_factory=dict)
    gates: dict[str, Gate] = field(default_factory=dict)
    taxiways: dict[str, Taxiway] = field(default_factory=dict)

    # Frequencies
    frequencies: list[AirportFrequency] = field(default_factory=list)

    # Operational data
    time_zone: str = "America/New_York"
    is_towered: bool = True
    operating_hours: str = "24HR"

    def get_runway(self, designator: str) -> Optional[Runway]:
        """Get runway by designator (either end)."""
        for runway in self.runways.values():
            if designator in runway.identifier:
                return runway
        return None

    def get_runway_end(self, designator: str) -> Optional[RunwayEnd]:
        """Get a specific runway end by designator."""
        for runway in self.runways.values():
            end = runway.get_end(designator)
            if end:
                return end
        return None

    def get_frequency(self, freq_type: str) -> Optional[str]:
        """Get frequency of a specific type."""
        for freq in self.frequencies:
            if freq.frequency_type == freq_type:
                return freq.frequency
        return None

    @property
    def active_runways(self) -> list[Runway]:
        """Get list of active runways."""
        return [r for r in self.runways.values() if r.available]

    @property
    def available_gates(self) -> list[Gate]:
        """Get list of available gates."""
        return [g for g in self.gates.values() if g.is_available and not g.is_occupied]

    def __repr__(self) -> str:
        return (
            f"Airport({self.icao}/{self.iata}, {self.name}, "
            f"runways={len(self.runways)}, gates={len(self.gates)})"
        )


def create_kjfk() -> Airport:
    """
    Create the JFK airport model with accurate data.

    This is a factory function that creates a complete KJFK airport
    model with all runways and key infrastructure.
    """
    # JFK reference position (airport reference point)
    jfk_arp = Position3D(
        latitude=40.6398,
        longitude=-73.7789,
        altitude_msl=13.0,
    )

    # Create runway 04L/22R
    rwy_04l_22r = Runway(
        identifier="04L/22R",
        length=12079,
        width=150,
        surface=RunwaySurface.ASPHALT_CONCRETE,
        primary_end=RunwayEnd(
            designator="04L",
            heading=44.0,
            threshold_position=Position3D(40.6253, -73.8017, 12),
            threshold_elevation=12,
            ils=ILSData(frequency="110.90", course=44.0, identifier="IJFK"),
        ),
        secondary_end=RunwayEnd(
            designator="22R",
            heading=224.0,
            threshold_position=Position3D(40.6543, -73.7561, 13),
            threshold_elevation=13,
            ils=ILSData(frequency="111.50", course=224.0, identifier="IHIQ"),
        ),
    )

    # Create runway 04R/22L
    rwy_04r_22l = Runway(
        identifier="04R/22L",
        length=8400,
        width=150,
        surface=RunwaySurface.ASPHALT_CONCRETE,
        primary_end=RunwayEnd(
            designator="04R",
            heading=44.0,
            threshold_position=Position3D(40.6286, -73.7933, 12),
            threshold_elevation=12,
            ils=ILSData(frequency="109.50", course=44.0, identifier="ICRP"),
        ),
        secondary_end=RunwayEnd(
            designator="22L",
            heading=224.0,
            threshold_position=Position3D(40.6489, -73.7617, 13),
            threshold_elevation=13,
            ils=ILSData(frequency="108.90", course=224.0, identifier="IJAQ"),
        ),
    )

    # Create runway 13L/31R
    rwy_13l_31r = Runway(
        identifier="13L/31R",
        length=10000,
        width=150,
        surface=RunwaySurface.ASPHALT_CONCRETE,
        primary_end=RunwayEnd(
            designator="13L",
            heading=134.0,
            threshold_position=Position3D(40.6556, -73.7933, 13),
            threshold_elevation=13,
            ils=ILSData(frequency="111.30", course=134.0, identifier="IZSE"),
        ),
        secondary_end=RunwayEnd(
            designator="31R",
            heading=314.0,
            threshold_position=Position3D(40.6350, -73.7600, 12),
            threshold_elevation=12,
            ils=ILSData(frequency="110.50", course=314.0, identifier="IHAH"),
        ),
    )

    # Create runway 13R/31L
    rwy_13r_31l = Runway(
        identifier="13R/31L",
        length=14511,
        width=150,
        surface=RunwaySurface.ASPHALT_CONCRETE,
        primary_end=RunwayEnd(
            designator="13R",
            heading=134.0,
            threshold_position=Position3D(40.6650, -73.8117, 13),
            threshold_elevation=13,
            ils=ILSData(frequency="109.10", course=134.0, identifier="IBED"),
        ),
        secondary_end=RunwayEnd(
            designator="31L",
            heading=314.0,
            threshold_position=Position3D(40.6289, -73.7494, 12),
            threshold_elevation=12,
            ils=ILSData(frequency="111.10", course=314.0, identifier="IKUL"),
        ),
    )

    # Frequencies
    frequencies = [
        AirportFrequency("128.725", "JFK ATIS", "ATIS"),
        AirportFrequency("135.050", "JFK Clearance Delivery", "CLEARANCE"),
        AirportFrequency("121.650", "JFK Ground", "GROUND", "NORTH"),
        AirportFrequency("121.900", "JFK Ground", "GROUND", "SOUTH"),
        AirportFrequency("123.900", "JFK Tower", "TOWER"),
        AirportFrequency("119.100", "New York Approach", "APPROACH"),
        AirportFrequency("135.900", "New York Departure", "DEPARTURE"),
    ]

    return Airport(
        icao="KJFK",
        iata="JFK",
        faa_id="JFK",
        name="John F. Kennedy International Airport",
        position=jfk_arp,
        elevation=13.0,
        magnetic_variation=-13.0,  # West
        airport_class=AirportClass.CLASS_B,
        runways={
            "04L/22R": rwy_04l_22r,
            "04R/22L": rwy_04r_22l,
            "13L/31R": rwy_13l_31r,
            "13R/31L": rwy_13r_31l,
        },
        frequencies=frequencies,
        is_towered=True,
        operating_hours="24HR",
        time_zone="America/New_York",
    )


def create_kewr() -> Airport:
    """
    Create the EWR airport model with accurate data.

    Newark Liberty International Airport - second busiest in NY metro area.
    Two parallel runway pairs (04L/22R, 04R/22L). No 11/29 runway exists.

    Data verified by airline captain and ATC specialist review.
    """
    # EWR reference position (airport reference point)
    ewr_arp = Position3D(
        latitude=40.6895,
        longitude=-74.1745,
        altitude_msl=18.0,
    )

    # Create runway 04L/22R (primary parallel - 11,000 ft)
    rwy_04l_22r = Runway(
        identifier="04L/22R",
        length=11000,
        width=150,
        surface=RunwaySurface.ASPHALT_CONCRETE,
        primary_end=RunwayEnd(
            designator="04L",
            heading=44.0,
            threshold_position=Position3D(40.6703, -74.2075, 18),
            threshold_elevation=18,
            ils=ILSData(frequency="110.75", course=44.0, identifier="IEWR"),
        ),
        secondary_end=RunwayEnd(
            designator="22R",
            heading=224.0,
            threshold_position=Position3D(40.7078, -74.1412, 17),
            threshold_elevation=17,
            ils=ILSData(frequency="108.95", course=224.0, identifier="IESS"),
        ),
    )

    # Create runway 04R/22L (secondary parallel - 10,000 ft)
    rwy_04r_22l = Runway(
        identifier="04R/22L",
        length=10000,
        width=150,
        surface=RunwaySurface.ASPHALT_CONCRETE,
        primary_end=RunwayEnd(
            designator="04R",
            heading=44.0,
            threshold_position=Position3D(40.6760, -74.2017, 18),
            threshold_elevation=18,
            ils=ILSData(frequency="111.30", course=44.0, identifier="IEQS"),
        ),
        secondary_end=RunwayEnd(
            designator="22L",
            heading=224.0,
            threshold_position=Position3D(40.7135, -74.1358, 17),
            threshold_elevation=17,
            ils=ILSData(frequency="110.30", course=224.0, identifier="IJBX"),
        ),
    )

    # Frequencies (verified by airline captain)
    frequencies = [
        AirportFrequency("115.10", "EWR ATIS", "ATIS"),
        AirportFrequency("118.85", "Newark Clearance Delivery", "CLEARANCE"),
        AirportFrequency("121.80", "Newark Ground", "GROUND"),
        AirportFrequency("118.30", "Newark Tower", "TOWER"),
        AirportFrequency("127.85", "Newark Approach", "APPROACH"),
        AirportFrequency("119.20", "Newark Departure", "DEPARTURE"),
    ]

    return Airport(
        icao="KEWR",
        iata="EWR",
        faa_id="EWR",
        name="Newark Liberty International Airport",
        position=ewr_arp,
        elevation=18.0,
        magnetic_variation=-13.0,  # West
        airport_class=AirportClass.CLASS_B,
        runways={
            "04L/22R": rwy_04l_22r,
            "04R/22L": rwy_04r_22l,
        },
        frequencies=frequencies,
        is_towered=True,
        operating_hours="24HR",
        time_zone="America/New_York",
    )


def create_klga() -> Airport:
    """
    Create the LGA airport model with accurate data.

    LaGuardia Airport - primarily serves domestic traffic.
    Two intersecting runways (04/22, 13/31). No ILS on runway 04.

    Data verified by airline captain and ATC specialist review.
    """
    # LGA reference position (airport reference point)
    lga_arp = Position3D(
        latitude=40.7769,
        longitude=-73.8740,
        altitude_msl=22.0,
    )

    # Create runway 04/22 (7,001 ft) - NO ILS on 04, ILS on 22 only
    rwy_04_22 = Runway(
        identifier="04/22",
        length=7001,
        width=150,
        surface=RunwaySurface.ASPHALT_CONCRETE,
        primary_end=RunwayEnd(
            designator="04",
            heading=44.0,
            threshold_position=Position3D(40.7672, -73.8917, 22),
            threshold_elevation=22,
            ils=None,  # No ILS on runway 04 - RNAV only
        ),
        secondary_end=RunwayEnd(
            designator="22",
            heading=224.0,
            threshold_position=Position3D(40.7865, -73.8563, 22),
            threshold_elevation=22,
            ils=ILSData(frequency="111.10", course=224.0, identifier="ILGA"),
        ),
    )

    # Create runway 13/31 (7,003 ft)
    rwy_13_31 = Runway(
        identifier="13/31",
        length=7003,
        width=150,
        surface=RunwaySurface.ASPHALT_CONCRETE,
        primary_end=RunwayEnd(
            designator="13",
            heading=134.0,
            threshold_position=Position3D(40.7892, -73.8883, 22),
            threshold_elevation=22,
            ils=ILSData(frequency="108.50", course=134.0, identifier="IBLI"),
        ),
        secondary_end=RunwayEnd(
            designator="31",
            heading=314.0,
            threshold_position=Position3D(40.7645, -73.8597, 22),
            threshold_elevation=22,
            ils=ILSData(frequency="110.90", course=314.0, identifier="IRVR"),
        ),
    )

    # Frequencies (verified by airline captain - ATIS is 127.60, not 125.95)
    frequencies = [
        AirportFrequency("127.60", "LGA ATIS", "ATIS"),
        AirportFrequency("135.20", "LaGuardia Clearance Delivery", "CLEARANCE"),
        AirportFrequency("121.70", "LaGuardia Ground", "GROUND"),
        AirportFrequency("118.70", "LaGuardia Tower", "TOWER"),
        AirportFrequency("120.80", "LaGuardia Approach", "APPROACH"),
        AirportFrequency("125.95", "LaGuardia Departure", "DEPARTURE"),
    ]

    return Airport(
        icao="KLGA",
        iata="LGA",
        faa_id="LGA",
        name="LaGuardia Airport",
        position=lga_arp,
        elevation=22.0,
        magnetic_variation=-13.0,  # West
        airport_class=AirportClass.CLASS_B,
        runways={
            "04/22": rwy_04_22,
            "13/31": rwy_13_31,
        },
        frequencies=frequencies,
        is_towered=True,
        operating_hours="24HR",
        time_zone="America/New_York",
    )


def create_kteb() -> Airport:
    """
    Create the TEB airport model with accurate data.

    Teterboro Airport - busiest general aviation airport in the US.
    Handles corporate jets, business aviation, and private aircraft.
    Two runways (01/19, 06/24). No ILS - VOR/RNAV approaches only.

    Class D airspace within Class B (NYC).
    """
    # TEB reference position (airport reference point)
    teb_arp = Position3D(
        latitude=40.8501,
        longitude=-74.0608,
        altitude_msl=9.0,
    )

    # Create runway 01/19 (7,000 ft) - primary runway
    rwy_01_19 = Runway(
        identifier="01/19",
        length=7000,
        width=150,
        surface=RunwaySurface.ASPHALT,
        primary_end=RunwayEnd(
            designator="01",
            heading=10.0,
            threshold_position=Position3D(40.8401, -74.0638, 9),
            threshold_elevation=9,
            ils=None,  # No ILS - RNAV and VOR approaches only
            has_papi=True,
            approach_lights="MALSR",
        ),
        secondary_end=RunwayEnd(
            designator="19",
            heading=190.0,
            threshold_position=Position3D(40.8601, -74.0578, 9),
            threshold_elevation=9,
            ils=None,  # No ILS
            has_papi=True,
            approach_lights="REIL",
        ),
    )

    # Create runway 06/24 (6,013 ft)
    rwy_06_24 = Runway(
        identifier="06/24",
        length=6013,
        width=150,
        surface=RunwaySurface.ASPHALT,
        primary_end=RunwayEnd(
            designator="06",
            heading=60.0,
            threshold_position=Position3D(40.8467, -74.0708, 9),
            threshold_elevation=9,
            ils=None,  # No ILS
            has_papi=True,
            approach_lights="REIL",
        ),
        secondary_end=RunwayEnd(
            designator="24",
            heading=240.0,
            threshold_position=Position3D(40.8535, -74.0508, 9),
            threshold_elevation=9,
            ils=None,  # No ILS
            has_papi=True,
            approach_lights="MALSR",
        ),
    )

    # Frequencies
    frequencies = [
        AirportFrequency("114.20", "TEB ATIS", "ATIS"),
        AirportFrequency("118.15", "Teterboro Clearance Delivery", "CLEARANCE"),
        AirportFrequency("121.90", "Teterboro Ground", "GROUND"),
        AirportFrequency("119.50", "Teterboro Tower", "TOWER"),
        AirportFrequency("120.80", "New York Approach (TEB)", "APPROACH"),
        AirportFrequency("125.05", "New York Departure (TEB)", "DEPARTURE"),
    ]

    return Airport(
        icao="KTEB",
        iata="TEB",
        faa_id="TEB",
        name="Teterboro Airport",
        position=teb_arp,
        elevation=9.0,
        magnetic_variation=-13.0,  # West
        airport_class=AirportClass.CLASS_D,  # Class D within Class B
        runways={
            "01/19": rwy_01_19,
            "06/24": rwy_06_24,
        },
        frequencies=frequencies,
        is_towered=True,
        operating_hours="24HR",
        time_zone="America/New_York",
    )
