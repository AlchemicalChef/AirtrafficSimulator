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

    # Gates - JFK has 8 terminals (1, 2, 4, 5, 7, 8 active; 3 demolished, 6 under construction)
    gates = {}
    # Terminal 1 - International (Air France, Japan Airlines, Korean Air, Lufthansa)
    for i in range(1, 13):
        gate_id = f"T1-{i}"
        gates[gate_id] = Gate(
            identifier=gate_id,
            terminal="1",
            position=Position3D(40.6425, -73.7875, 13),
            max_aircraft_size="E" if i <= 6 else "D",
            jet_bridge=True,
        )
    # Terminal 2 - Delta (Domestic)
    for i in range(20, 32):
        gate_id = f"T2-{i}"
        gates[gate_id] = Gate(
            identifier=gate_id,
            terminal="2",
            position=Position3D(40.6410, -73.7820, 13),
            max_aircraft_size="D",
            jet_bridge=True,
        )
    # Terminal 4 - International (Delta international, Virgin Atlantic, Emirates)
    for i in range(1, 16):
        gate_id = f"T4-A{i}"
        gates[gate_id] = Gate(
            identifier=gate_id,
            terminal="4",
            position=Position3D(40.6435, -73.7780, 13),
            max_aircraft_size="F" if i <= 8 else "E",
            jet_bridge=True,
        )
    for i in range(20, 40):
        gate_id = f"T4-B{i}"
        gates[gate_id] = Gate(
            identifier=gate_id,
            terminal="4",
            position=Position3D(40.6440, -73.7760, 13),
            max_aircraft_size="E",
            jet_bridge=True,
        )
    # Terminal 5 - JetBlue
    for i in range(1, 30):
        gate_id = f"T5-{i}"
        gates[gate_id] = Gate(
            identifier=gate_id,
            terminal="5",
            position=Position3D(40.6455, -73.7735, 13),
            max_aircraft_size="D",
            jet_bridge=True,
        )
    # Terminal 7 - British Airways, Iberia, other international
    for i in range(1, 13):
        gate_id = f"T7-{i}"
        gates[gate_id] = Gate(
            identifier=gate_id,
            terminal="7",
            position=Position3D(40.6475, -73.7700, 13),
            max_aircraft_size="E",
            jet_bridge=True,
        )
    # Terminal 8 - American Airlines
    for i in range(1, 50):
        gate_id = f"T8-{i}"
        gates[gate_id] = Gate(
            identifier=gate_id,
            terminal="8",
            position=Position3D(40.6490, -73.7850, 13),
            max_aircraft_size="E" if i <= 30 else "D",
            jet_bridge=True,
        )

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
        gates=gates,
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

    # Gates - EWR has 3 terminals (A, B, C) - United Airlines hub
    gates = {}
    # Terminal A - Regional/domestic airlines (Delta, Southwest, JetBlue)
    for i in range(1, 39):
        gate_id = f"A{i}"
        gates[gate_id] = Gate(
            identifier=gate_id,
            terminal="A",
            position=Position3D(40.6850, -74.1760, 18),
            max_aircraft_size="D" if i <= 20 else "C",
            jet_bridge=True,
        )
    # Terminal B - International (United international, Virgin Atlantic)
    for i in range(40, 90):
        gate_id = f"B{i}"
        gates[gate_id] = Gate(
            identifier=gate_id,
            terminal="B",
            position=Position3D(40.6900, -74.1720, 18),
            max_aircraft_size="F" if i <= 60 else "E",
            jet_bridge=True,
        )
    # Terminal C - United Airlines hub (domestic)
    for i in range(70, 140):
        gate_id = f"C{i}"
        gates[gate_id] = Gate(
            identifier=gate_id,
            terminal="C",
            position=Position3D(40.6940, -74.1680, 18),
            max_aircraft_size="E" if i <= 100 else "D",
            jet_bridge=True,
        )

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
        gates=gates,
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

    # Gates - LGA has 2 active terminals (B, C) after renovation
    gates = {}
    # Terminal B - Delta hub (newly renovated)
    for i in range(1, 33):
        gate_id = f"B{i}"
        gates[gate_id] = Gate(
            identifier=gate_id,
            terminal="B",
            position=Position3D(40.7755, -73.8750, 22),
            max_aircraft_size="D",  # LGA has perimeter rule - mostly narrowbodies
            jet_bridge=True,
        )
    # Terminal C - American, United, Southwest, JetBlue (newly renovated)
    for i in range(1, 31):
        gate_id = f"C{i}"
        gates[gate_id] = Gate(
            identifier=gate_id,
            terminal="C",
            position=Position3D(40.7780, -73.8720, 22),
            max_aircraft_size="D",  # Narrowbodies due to perimeter rule
            jet_bridge=True,
        )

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
        gates=gates,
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

    # Gates/Parking - TEB is GA/Corporate, uses FBO parking rather than terminals
    gates = {}
    # Signature Flight Support (largest FBO at TEB)
    for i in range(1, 16):
        gate_id = f"SIG-{i}"
        gates[gate_id] = Gate(
            identifier=gate_id,
            terminal="Signature",
            position=Position3D(40.8490, -74.0630, 9),
            max_aircraft_size="D" if i <= 10 else "C",  # Mix of large and mid-size jets
            jet_bridge=False,  # Ramp parking
            ground_power=True,
        )
    # Atlantic Aviation
    for i in range(1, 12):
        gate_id = f"ATL-{i}"
        gates[gate_id] = Gate(
            identifier=gate_id,
            terminal="Atlantic",
            position=Position3D(40.8510, -74.0600, 9),
            max_aircraft_size="D" if i <= 6 else "C",
            jet_bridge=False,
            ground_power=True,
        )
    # Meridian Teterboro
    for i in range(1, 10):
        gate_id = f"MER-{i}"
        gates[gate_id] = Gate(
            identifier=gate_id,
            terminal="Meridian",
            position=Position3D(40.8480, -74.0580, 9),
            max_aircraft_size="D" if i <= 4 else "C",
            jet_bridge=False,
            ground_power=True,
        )
    # Jet Aviation
    for i in range(1, 8):
        gate_id = f"JET-{i}"
        gates[gate_id] = Gate(
            identifier=gate_id,
            terminal="JetAviation",
            position=Position3D(40.8520, -74.0640, 9),
            max_aircraft_size="D",
            jet_bridge=False,
            ground_power=True,
        )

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
        gates=gates,
        frequencies=frequencies,
        is_towered=True,
        operating_hours="24HR",
        time_zone="America/New_York",
    )


def create_khpn() -> Airport:
    """
    Create the HPN airport model with accurate data.

    Westchester County Airport - Major corporate/business aviation hub.
    Serves Westchester County and southwestern Connecticut.
    Two runways (16/34, 11/29). ILS on runway 16.

    Class D airspace within Class B (NYC).
    """
    # HPN reference position (airport reference point)
    hpn_arp = Position3D(
        latitude=41.0670,
        longitude=-73.7076,
        altitude_msl=439.0,
    )

    # Create runway 16/34 (6,549 ft) - primary runway with ILS
    rwy_16_34 = Runway(
        identifier="16/34",
        length=6549,
        width=150,
        surface=RunwaySurface.ASPHALT,
        primary_end=RunwayEnd(
            designator="16",
            heading=160.0,
            threshold_position=Position3D(41.0770, -73.7025, 439),
            threshold_elevation=439,
            ils=ILSData(frequency="109.30", course=160.0, identifier="IHPN"),
            has_papi=True,
            approach_lights="MALSR",
        ),
        secondary_end=RunwayEnd(
            designator="34",
            heading=340.0,
            threshold_position=Position3D(41.0570, -73.7127, 439),
            threshold_elevation=439,
            ils=None,  # No ILS - RNAV only
            has_papi=True,
            approach_lights="REIL",
        ),
    )

    # Create runway 11/29 (4,451 ft) - secondary runway
    rwy_11_29 = Runway(
        identifier="11/29",
        length=4451,
        width=100,
        surface=RunwaySurface.ASPHALT,
        primary_end=RunwayEnd(
            designator="11",
            heading=110.0,
            threshold_position=Position3D(41.0690, -73.7180, 439),
            threshold_elevation=439,
            ils=None,  # No ILS
            has_papi=True,
            approach_lights="REIL",
        ),
        secondary_end=RunwayEnd(
            designator="29",
            heading=290.0,
            threshold_position=Position3D(41.0650, -73.6970, 439),
            threshold_elevation=439,
            ils=None,  # No ILS
            has_papi=True,
            approach_lights="REIL",
        ),
    )

    # Frequencies
    frequencies = [
        AirportFrequency("124.45", "HPN ATIS", "ATIS"),
        AirportFrequency("121.00", "Westchester Clearance Delivery", "CLEARANCE"),
        AirportFrequency("121.60", "Westchester Ground", "GROUND"),
        AirportFrequency("118.50", "Westchester Tower", "TOWER"),
        AirportFrequency("127.45", "New York Approach (HPN)", "APPROACH"),
        AirportFrequency("127.45", "New York Departure (HPN)", "DEPARTURE"),
    ]

    # Gates/Parking - HPN has commercial terminal + FBOs
    gates = {}
    # Main Terminal (JetBlue, American Eagle, United Express)
    for i in range(1, 9):
        gate_id = f"T-{i}"
        gates[gate_id] = Gate(
            identifier=gate_id,
            terminal="Main",
            position=Position3D(41.0660, -73.7080, 439),
            max_aircraft_size="C",  # Regional jets (E175, CRJ)
            jet_bridge=True,
            ground_power=True,
        )
    # Signature Flight Support
    for i in range(1, 12):
        gate_id = f"SIG-{i}"
        gates[gate_id] = Gate(
            identifier=gate_id,
            terminal="Signature",
            position=Position3D(41.0680, -73.7050, 439),
            max_aircraft_size="D" if i <= 6 else "C",
            jet_bridge=False,
            ground_power=True,
        )
    # Million Air
    for i in range(1, 8):
        gate_id = f"MIL-{i}"
        gates[gate_id] = Gate(
            identifier=gate_id,
            terminal="MillionAir",
            position=Position3D(41.0650, -73.7100, 439),
            max_aircraft_size="D" if i <= 3 else "C",
            jet_bridge=False,
            ground_power=True,
        )

    return Airport(
        icao="KHPN",
        iata="HPN",
        faa_id="HPN",
        name="Westchester County Airport",
        position=hpn_arp,
        elevation=439.0,
        magnetic_variation=-13.0,  # West
        airport_class=AirportClass.CLASS_D,  # Class D within Class B
        runways={
            "16/34": rwy_16_34,
            "11/29": rwy_11_29,
        },
        gates=gates,
        frequencies=frequencies,
        is_towered=True,
        operating_hours="24HR",
        time_zone="America/New_York",
    )


def create_kfrg() -> Airport:
    """
    Create the FRG airport model with accurate data.

    Republic Airport (Farmingdale) - Busiest GA airport on Long Island.
    Major flight training center and corporate aviation hub.
    Two runways (01/19, 14/32). ILS on runway 14.

    Class D airspace.
    """
    # FRG reference position (airport reference point)
    frg_arp = Position3D(
        latitude=40.7288,
        longitude=-73.4134,
        altitude_msl=82.0,
    )

    # Create runway 01/19 (6,827 ft) - primary runway
    rwy_01_19 = Runway(
        identifier="01/19",
        length=6827,
        width=150,
        surface=RunwaySurface.ASPHALT,
        primary_end=RunwayEnd(
            designator="01",
            heading=10.0,
            threshold_position=Position3D(40.7188, -73.4175, 82),
            threshold_elevation=82,
            ils=None,  # No ILS - RNAV only
            has_papi=True,
            approach_lights="REIL",
        ),
        secondary_end=RunwayEnd(
            designator="19",
            heading=190.0,
            threshold_position=Position3D(40.7388, -73.4093, 82),
            threshold_elevation=82,
            ils=None,  # No ILS
            has_papi=True,
            approach_lights="REIL",
        ),
    )

    # Create runway 14/32 (5,516 ft) - secondary runway with ILS
    rwy_14_32 = Runway(
        identifier="14/32",
        length=5516,
        width=150,
        surface=RunwaySurface.ASPHALT,
        primary_end=RunwayEnd(
            designator="14",
            heading=140.0,
            threshold_position=Position3D(40.7368, -73.4220, 82),
            threshold_elevation=82,
            ils=ILSData(frequency="111.30", course=140.0, identifier="IFRG"),
            has_papi=True,
            approach_lights="MALSR",
        ),
        secondary_end=RunwayEnd(
            designator="32",
            heading=320.0,
            threshold_position=Position3D(40.7208, -73.4048, 82),
            threshold_elevation=82,
            ils=None,  # No ILS
            has_papi=True,
            approach_lights="REIL",
        ),
    )

    # Frequencies
    frequencies = [
        AirportFrequency("124.80", "FRG ATIS", "ATIS"),
        AirportFrequency("121.80", "Republic Clearance Delivery", "CLEARANCE"),
        AirportFrequency("121.80", "Republic Ground", "GROUND"),
        AirportFrequency("118.80", "Republic Tower", "TOWER"),
        AirportFrequency("124.55", "New York Approach (FRG)", "APPROACH"),
        AirportFrequency("124.55", "New York Departure (FRG)", "DEPARTURE"),
    ]

    # Gates/Parking - FRG is GA/Training with multiple FBOs
    gates = {}
    # Sheltair Aviation (largest FBO)
    for i in range(1, 12):
        gate_id = f"SHL-{i}"
        gates[gate_id] = Gate(
            identifier=gate_id,
            terminal="Sheltair",
            position=Position3D(40.7280, -73.4140, 82),
            max_aircraft_size="D" if i <= 5 else "C",
            jet_bridge=False,
            ground_power=True,
        )
    # Atlantic Aviation
    for i in range(1, 8):
        gate_id = f"ATL-{i}"
        gates[gate_id] = Gate(
            identifier=gate_id,
            terminal="Atlantic",
            position=Position3D(40.7300, -73.4120, 82),
            max_aircraft_size="C",
            jet_bridge=False,
            ground_power=True,
        )
    # Flight training areas (for training aircraft)
    for i in range(1, 15):
        gate_id = f"TRN-{i}"
        gates[gate_id] = Gate(
            identifier=gate_id,
            terminal="Training",
            position=Position3D(40.7260, -73.4160, 82),
            max_aircraft_size="A",  # Training aircraft (C172, PA28)
            jet_bridge=False,
            ground_power=False,
        )
    # Transient parking
    for i in range(1, 10):
        gate_id = f"TST-{i}"
        gates[gate_id] = Gate(
            identifier=gate_id,
            terminal="Transient",
            position=Position3D(40.7290, -73.4100, 82),
            max_aircraft_size="C",
            jet_bridge=False,
            ground_power=True,
        )

    return Airport(
        icao="KFRG",
        iata="FRG",
        faa_id="FRG",
        name="Republic Airport",
        position=frg_arp,
        elevation=82.0,
        magnetic_variation=-13.0,  # West
        airport_class=AirportClass.CLASS_D,
        runways={
            "01/19": rwy_01_19,
            "14/32": rwy_14_32,
        },
        gates=gates,
        frequencies=frequencies,
        is_towered=True,
        operating_hours="24HR",
        time_zone="America/New_York",
    )


def create_kcdw() -> Airport:
    """
    Create the CDW airport model with accurate data.

    Essex County Airport (Caldwell) - Busy GA airport in northern NJ.
    Close proximity to TEB creates realistic traffic conflicts.
    Two runways (04/22, 10/28). No ILS - RNAV approaches only.

    Class D airspace.
    """
    # CDW reference position (airport reference point)
    cdw_arp = Position3D(
        latitude=40.8752,
        longitude=-74.2814,
        altitude_msl=173.0,
    )

    # Create runway 04/22 (4,553 ft) - primary runway
    rwy_04_22 = Runway(
        identifier="04/22",
        length=4553,
        width=80,
        surface=RunwaySurface.ASPHALT,
        primary_end=RunwayEnd(
            designator="04",
            heading=44.0,
            threshold_position=Position3D(40.8682, -74.2894, 173),
            threshold_elevation=173,
            ils=None,  # No ILS - RNAV only
            has_papi=True,
            approach_lights="REIL",
        ),
        secondary_end=RunwayEnd(
            designator="22",
            heading=224.0,
            threshold_position=Position3D(40.8822, -74.2734, 173),
            threshold_elevation=173,
            ils=None,  # No ILS
            has_papi=True,
            approach_lights="REIL",
        ),
    )

    # Create runway 10/28 (3,717 ft) - secondary runway
    rwy_10_28 = Runway(
        identifier="10/28",
        length=3717,
        width=75,
        surface=RunwaySurface.ASPHALT,
        primary_end=RunwayEnd(
            designator="10",
            heading=100.0,
            threshold_position=Position3D(40.8760, -74.2900, 173),
            threshold_elevation=173,
            ils=None,  # No ILS
            has_papi=True,
            approach_lights="REIL",
        ),
        secondary_end=RunwayEnd(
            designator="28",
            heading=280.0,
            threshold_position=Position3D(40.8744, -74.2728, 173),
            threshold_elevation=173,
            ils=None,  # No ILS
            has_papi=True,
            approach_lights="REIL",
        ),
    )

    # Frequencies
    frequencies = [
        AirportFrequency("118.30", "CDW ATIS", "ATIS"),
        AirportFrequency("121.60", "Caldwell Clearance Delivery", "CLEARANCE"),
        AirportFrequency("121.60", "Caldwell Ground", "GROUND"),
        AirportFrequency("119.00", "Caldwell Tower", "TOWER"),
        AirportFrequency("127.45", "New York Approach (CDW)", "APPROACH"),
        AirportFrequency("127.45", "New York Departure (CDW)", "DEPARTURE"),
    ]

    # Gates/Parking - CDW is a smaller GA airport
    gates = {}
    # Essex County Aviation (main FBO)
    for i in range(1, 10):
        gate_id = f"ECA-{i}"
        gates[gate_id] = Gate(
            identifier=gate_id,
            terminal="EssexCountyAviation",
            position=Position3D(40.8750, -74.2810, 173),
            max_aircraft_size="C" if i <= 4 else "B",
            jet_bridge=False,
            ground_power=True,
        )
    # Air Bound Aviation
    for i in range(1, 6):
        gate_id = f"ABA-{i}"
        gates[gate_id] = Gate(
            identifier=gate_id,
            terminal="AirBound",
            position=Position3D(40.8760, -74.2800, 173),
            max_aircraft_size="B",  # Smaller props and light twins
            jet_bridge=False,
            ground_power=True,
        )
    # Transient/tiedown parking
    for i in range(1, 20):
        gate_id = f"TD-{i}"
        gates[gate_id] = Gate(
            identifier=gate_id,
            terminal="Tiedown",
            position=Position3D(40.8745, -74.2820, 173),
            max_aircraft_size="A",  # Small GA aircraft
            jet_bridge=False,
            ground_power=False,
        )

    return Airport(
        icao="KCDW",
        iata="CDW",
        faa_id="CDW",
        name="Essex County Airport",
        position=cdw_arp,
        elevation=173.0,
        magnetic_variation=-13.0,  # West
        airport_class=AirportClass.CLASS_D,
        runways={
            "04/22": rwy_04_22,
            "10/28": rwy_10_28,
        },
        gates=gates,
        frequencies=frequencies,
        is_towered=True,
        operating_hours="24HR",
        time_zone="America/New_York",
    )
