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


class GateValidationError(Exception):
    """Exception raised when gate validation fails."""

    pass


@dataclass
class Gate:
    """
    An airport gate/stand.

    Implements GateManagement.als constraints:
    - GateSizeCompatibility: Aircraft must fit at assigned gate
    - NoDoubleBooking: Each gate has at most one occupant
    - InternationalGateRequired: International flights need CBP gates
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
    is_international: bool = False  # Gate can handle international arrivals (CBP)
    preconditioned_air: bool = False  # Has pre-conditioned air hookup

    # State
    is_occupied: bool = False
    occupied_by: Optional[str] = None  # Aircraft callsign
    is_available: bool = True

    # Size category ordering for Alloy sizeOrder comparison
    SIZE_ORDER = {"A": 1, "B": 2, "C": 3, "D": 4, "E": 5, "F": 6}

    def can_accommodate(self, aircraft_category: str) -> bool:
        """
        Check if gate can accommodate an aircraft category.

        Implements Alloy GateSizeCompatibility:
            sizeOrder[ac.sizeCategory] <= sizeOrder[g.maxSize]
        """
        categories = ["A", "B", "C", "D", "E", "F"]
        if aircraft_category not in categories:
            return False
        if self.max_aircraft_size not in categories:
            return True
        return categories.index(aircraft_category) <= categories.index(
            self.max_aircraft_size
        )

    def assign(
        self,
        callsign: str,
        aircraft_category: str = "",
        is_international_flight: bool = False,
    ) -> tuple[bool, Optional[str]]:
        """
        Assign an aircraft to this gate with validation.

        Args:
            callsign: Aircraft callsign
            aircraft_category: ADG category (A-F)
            is_international_flight: True if flight requires CBP

        Returns:
            Tuple of (success, error_message)
        """
        # Check availability (Alloy: NoDoubleBooking)
        if self.is_occupied:
            return False, f"Gate {self.identifier} is already occupied by {self.occupied_by}"

        if not self.is_available:
            return False, f"Gate {self.identifier} is not available"

        # Check size compatibility (Alloy: GateSizeCompatibility)
        if aircraft_category and not self.can_accommodate(aircraft_category):
            return False, (
                f"Gate {self.identifier} (max size {self.max_aircraft_size}) "
                f"cannot accommodate aircraft category {aircraft_category}"
            )

        # Check international requirement (Alloy: InternationalGateRequired)
        if is_international_flight and not self.is_international:
            return False, (
                f"Gate {self.identifier} is not equipped for international arrivals. "
                f"International flights require CBP-equipped gates."
            )

        # Assign
        self.is_occupied = True
        self.occupied_by = callsign
        return True, None

    def release(self) -> Optional[str]:
        """Release the gate, return the callsign that was occupying it."""
        callsign = self.occupied_by
        self.is_occupied = False
        self.occupied_by = None
        return callsign

    def __repr__(self) -> str:
        status = "occupied" if self.is_occupied else "available"
        intl = " (intl)" if self.is_international else ""
        return f"Gate({self.identifier}, {self.terminal}, {status}{intl})"


@dataclass
class GateValidator:
    """
    Validates gate assignments against Alloy specification invariants.

    Enforces GateManagement.als constraints:
    - NoDoubleBooking: Each gate has at most one occupant
    - GateSizeCompatibility: Aircraft must fit at assigned gate
    - InternationalGateRequired: International flights require CBP gates
    - A380GateRestriction: Super-heavy aircraft need specific gates

    Correspondence:
        Alloy: specs/alloy/GateManagement.als
    """

    # Super-heavy aircraft types requiring special gates
    SUPER_HEAVY_TYPES: set[str] = field(default_factory=lambda: {"A380", "A388"})

    # Aircraft type to ADG category mapping
    TYPE_TO_CATEGORY: dict[str, str] = field(default_factory=lambda: {
        # Regional jets - Category B
        "E170": "B", "E175": "B", "E190": "B", "E195": "B",
        "CRJ7": "B", "CRJ9": "B", "CRJ1": "B", "CRJ2": "B",
        # Narrow body - Category C
        "A319": "C", "A320": "C", "A321": "C", "A20N": "C", "A21N": "C",
        "B737": "C", "B738": "C", "B739": "C", "B37M": "C", "B38M": "C",
        "B39M": "C", "B752": "C", "B753": "C",
        # Wide body - Category D
        "A330": "D", "A332": "D", "A333": "D", "A339": "D",
        "B763": "D", "B764": "D", "B767": "D",
        "B787": "D", "B788": "D", "B789": "D", "B78X": "D",
        # Heavy wide body - Category E
        "A350": "E", "A359": "E", "A35K": "E",
        "B777": "E", "B772": "E", "B77W": "E", "B77L": "E",
        "B744": "E", "B747": "E", "B748": "E",
        # Super heavy - Category F
        "A380": "F", "A388": "F",
    })

    def validate_assignment(
        self,
        gate: Gate,
        callsign: str,
        aircraft_type: str = "",
        is_international: bool = False,
    ) -> tuple[bool, Optional[str]]:
        """
        Validate a gate assignment against all constraints.

        Args:
            gate: Gate to assign
            callsign: Aircraft callsign
            aircraft_type: Aircraft type code (e.g., "B738", "A380")
            is_international: Whether flight is international

        Returns:
            Tuple of (is_valid, error_message)
        """
        # Get aircraft category
        category = self.TYPE_TO_CATEGORY.get(aircraft_type, "C")

        # Check double booking (Alloy: NoDoubleBooking)
        if gate.is_occupied:
            return False, (
                f"Gate {gate.identifier} is already occupied by {gate.occupied_by}"
            )

        # Check size compatibility (Alloy: GateSizeCompatibility)
        if not gate.can_accommodate(category):
            return False, (
                f"Gate {gate.identifier} (max {gate.max_aircraft_size}) cannot "
                f"accommodate {aircraft_type} (category {category})"
            )

        # Check international requirement (Alloy: InternationalGateRequired, CBPRequired)
        if is_international and not gate.is_international:
            return False, (
                f"Gate {gate.identifier} cannot handle international arrivals. "
                f"Flight requires CBP-equipped gate."
            )

        # Check super-heavy requirement (Alloy: A380GateRestriction)
        if aircraft_type in self.SUPER_HEAVY_TYPES:
            if category == "F" and gate.max_aircraft_size != "F":
                return False, (
                    f"Super-heavy aircraft {aircraft_type} requires category F gate. "
                    f"Gate {gate.identifier} is category {gate.max_aircraft_size}."
                )
            if not gate.jet_bridge:
                return False, (
                    f"Super-heavy aircraft {aircraft_type} requires jetbridge. "
                    f"Gate {gate.identifier} has no jetbridge."
                )

        return True, None

    def find_compatible_gate(
        self,
        gates: list[Gate],
        aircraft_type: str = "",
        is_international: bool = False,
        prefer_jetbridge: bool = True,
    ) -> Optional[Gate]:
        """
        Find a compatible available gate.

        Args:
            gates: List of gates to search
            aircraft_type: Aircraft type code
            is_international: Whether flight is international
            prefer_jetbridge: Prefer gates with jetbridge

        Returns:
            Compatible gate or None
        """
        category = self.TYPE_TO_CATEGORY.get(aircraft_type, "C")
        is_super_heavy = aircraft_type in self.SUPER_HEAVY_TYPES

        compatible = []
        for gate in gates:
            if gate.is_occupied or not gate.is_available:
                continue

            if not gate.can_accommodate(category):
                continue

            if is_international and not gate.is_international:
                continue

            if is_super_heavy and (not gate.jet_bridge or gate.max_aircraft_size != "F"):
                continue

            compatible.append(gate)

        if not compatible:
            return None

        # Sort by preference: jetbridge, then smallest compatible size
        def gate_score(g: Gate) -> tuple[int, int]:
            jetbridge_score = 0 if (prefer_jetbridge and g.jet_bridge) else 1
            size_score = Gate.SIZE_ORDER.get(g.max_aircraft_size, 99)
            return (jetbridge_score, size_score)

        compatible.sort(key=gate_score)
        return compatible[0]

    def check_no_double_booking(self, gates: list[Gate]) -> list[str]:
        """
        Check that no gates are double-booked.

        Returns:
            List of gate identifiers with conflicts
        """
        conflicts = []
        for gate in gates:
            if gate.is_occupied and gate.occupied_by is None:
                conflicts.append(gate.identifier)
        return conflicts

    def get_category_for_type(self, aircraft_type: str) -> str:
        """Get ADG category for an aircraft type."""
        return self.TYPE_TO_CATEGORY.get(aircraft_type, "C")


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


# =============================================================================
# PHILADELPHIA TRACON AIRPORTS
# =============================================================================


def create_kphl() -> Airport:
    """
    Create the PHL airport model with accurate data.

    Philadelphia International Airport - American Airlines hub.
    Primary hub for American Airlines on the East Coast.
    Four runways with parallel operations capability.

    Runways:
        09R/27L: 12000x200 ft - Primary, ILS both ends
        09L/27R: 9500x150 ft - Parallel, ILS both ends
        17/35: 6500x150 ft - Crosswind, ILS Rwy 17
        08/26: 5001x150 ft - Short, ILS Rwy 26

    Class B airspace.
    """
    # PHL reference position (airport reference point)
    phl_arp = Position3D(
        latitude=39.8719,
        longitude=-75.2411,
        altitude_msl=36.0,
    )

    # Create runway 09R/27L (12,000 ft) - Primary parallel
    rwy_09r_27l = Runway(
        identifier="09R/27L",
        length=12000,
        width=200,
        surface=RunwaySurface.ASPHALT_CONCRETE,
        primary_end=RunwayEnd(
            designator="09R",
            heading=91.0,
            threshold_position=Position3D(39.8750, -75.2750, 35),
            threshold_elevation=35,
            ils=ILSData(frequency="111.75", course=91.0, identifier="IPHL"),
            has_papi=True,
            approach_lights="ALSF-2",
        ),
        secondary_end=RunwayEnd(
            designator="27L",
            heading=271.0,
            threshold_position=Position3D(39.8750, -75.2072, 36),
            threshold_elevation=36,
            ils=ILSData(frequency="109.90", course=271.0, identifier="IPHZ"),
            has_papi=True,
            approach_lights="ALSF-2",
        ),
    )

    # Create runway 09L/27R (9,500 ft) - Secondary parallel
    rwy_09l_27r = Runway(
        identifier="09L/27R",
        length=9500,
        width=150,
        surface=RunwaySurface.ASPHALT_CONCRETE,
        primary_end=RunwayEnd(
            designator="09L",
            heading=91.0,
            threshold_position=Position3D(39.8690, -75.2650, 36),
            threshold_elevation=36,
            ils=ILSData(frequency="110.15", course=91.0, identifier="IPHI"),
            has_papi=True,
            approach_lights="MALSR",
        ),
        secondary_end=RunwayEnd(
            designator="27R",
            heading=271.0,
            threshold_position=Position3D(39.8690, -75.2112, 36),
            threshold_elevation=36,
            ils=ILSData(frequency="109.10", course=271.0, identifier="IPHW"),
            has_papi=True,
            approach_lights="MALSR",
        ),
    )

    # Create runway 17/35 (6,500 ft) - Crosswind
    rwy_17_35 = Runway(
        identifier="17/35",
        length=6500,
        width=150,
        surface=RunwaySurface.ASPHALT_CONCRETE,
        primary_end=RunwayEnd(
            designator="17",
            heading=170.0,
            threshold_position=Position3D(39.8820, -75.2360, 36),
            threshold_elevation=36,
            ils=ILSData(frequency="110.75", course=170.0, identifier="IPHS"),
            has_papi=True,
            approach_lights="MALSR",
        ),
        secondary_end=RunwayEnd(
            designator="35",
            heading=350.0,
            threshold_position=Position3D(39.8720, -75.2400, 36),
            threshold_elevation=36,
            ils=None,  # No ILS on 35
            has_papi=True,
            approach_lights="REIL",
        ),
    )

    # Create runway 08/26 (5,001 ft) - Short/crosswind
    rwy_08_26 = Runway(
        identifier="08/26",
        length=5001,
        width=150,
        surface=RunwaySurface.ASPHALT_CONCRETE,
        primary_end=RunwayEnd(
            designator="08",
            heading=81.0,
            threshold_position=Position3D(39.8790, -75.2500, 36),
            threshold_elevation=36,
            ils=None,  # No ILS on 08
            has_papi=True,
            approach_lights="REIL",
        ),
        secondary_end=RunwayEnd(
            designator="26",
            heading=261.0,
            threshold_position=Position3D(39.8790, -75.2220, 36),
            threshold_elevation=36,
            ils=ILSData(frequency="108.95", course=261.0, identifier="IPHE"),
            has_papi=True,
            approach_lights="MALSR",
        ),
    )

    # Frequencies
    frequencies = [
        AirportFrequency("133.40", "PHL ATIS (Arrival)", "ATIS"),
        AirportFrequency("135.925", "PHL ATIS (Departure)", "ATIS"),
        AirportFrequency("118.85", "PHL Clearance Delivery", "CLEARANCE"),
        AirportFrequency("121.90", "PHL Ground", "GROUND"),
        AirportFrequency("118.50", "PHL Tower", "TOWER", "NORTH"),
        AirportFrequency("135.10", "PHL Tower", "TOWER", "SOUTH"),
        AirportFrequency("123.80", "Philadelphia Approach", "APPROACH"),
        AirportFrequency("124.35", "Philadelphia Approach", "APPROACH", "EAST"),
        AirportFrequency("126.85", "Philadelphia Approach", "APPROACH", "WEST"),
        AirportFrequency("119.75", "Philadelphia Departure", "DEPARTURE"),
        AirportFrequency("124.35", "Philadelphia Departure", "DEPARTURE", "EAST"),
    ]

    # Gates - PHL has 7 terminals (A-East, A-West, B, C, D, E, F)
    gates = {}

    # Terminal A-East - American Eagle / Regional (A1-A15)
    for i in range(1, 16):
        gate_id = f"A{i}"
        gates[gate_id] = Gate(
            identifier=gate_id,
            terminal="A-East",
            position=Position3D(39.8720, -75.2350, 36),
            max_aircraft_size="C",  # Regional jets (E175, CRJ)
            jet_bridge=True,
            is_international=False,
        )

    # Terminal A-West - American domestic (A16-A24)
    for i in range(16, 25):
        gate_id = f"A{i}"
        gates[gate_id] = Gate(
            identifier=gate_id,
            terminal="A-West",
            position=Position3D(39.8715, -75.2380, 36),
            max_aircraft_size="D",  # Narrowbody (A321, B738)
            jet_bridge=True,
            is_international=False,
        )

    # Terminal B - American international (B1-B17)
    for i in range(1, 18):
        gate_id = f"B{i}"
        gates[gate_id] = Gate(
            identifier=gate_id,
            terminal="B",
            position=Position3D(39.8730, -75.2420, 36),
            max_aircraft_size="E" if i <= 8 else "D",  # Wide-body capable
            jet_bridge=True,
            is_international=True,
        )

    # Terminal C - American hub operations (C1-C31)
    for i in range(1, 32):
        gate_id = f"C{i}"
        gates[gate_id] = Gate(
            identifier=gate_id,
            terminal="C",
            position=Position3D(39.8740, -75.2450, 36),
            max_aircraft_size="D",  # Narrowbody hub operations
            jet_bridge=True,
            is_international=False,
        )

    # Terminal D - Delta, United, low-cost (D1-D15)
    for i in range(1, 16):
        gate_id = f"D{i}"
        gates[gate_id] = Gate(
            identifier=gate_id,
            terminal="D",
            position=Position3D(39.8745, -75.2480, 36),
            max_aircraft_size="D",
            jet_bridge=True,
            is_international=False,
        )

    # Terminal E - Southwest, JetBlue, Spirit (E1-E17)
    for i in range(1, 18):
        gate_id = f"E{i}"
        gates[gate_id] = Gate(
            identifier=gate_id,
            terminal="E",
            position=Position3D(39.8750, -75.2500, 36),
            max_aircraft_size="D",
            jet_bridge=True,
            is_international=False,
        )

    # Terminal F - International, Frontier (F1-F39)
    for i in range(1, 40):
        gate_id = f"F{i}"
        gates[gate_id] = Gate(
            identifier=gate_id,
            terminal="F",
            position=Position3D(39.8755, -75.2530, 36),
            max_aircraft_size="E" if i <= 20 else "D",
            jet_bridge=True,
            is_international=i <= 20,  # First half CBP-equipped
        )

    return Airport(
        icao="KPHL",
        iata="PHL",
        faa_id="PHL",
        name="Philadelphia International Airport",
        position=phl_arp,
        elevation=36.0,
        magnetic_variation=-12.0,  # West
        airport_class=AirportClass.CLASS_B,
        runways={
            "09R/27L": rwy_09r_27l,
            "09L/27R": rwy_09l_27r,
            "17/35": rwy_17_35,
            "08/26": rwy_08_26,
        },
        gates=gates,
        frequencies=frequencies,
        is_towered=True,
        operating_hours="24HR",
        time_zone="America/New_York",
    )


def create_kpne() -> Airport:
    """
    Create the PNE airport model with accurate data.

    Northeast Philadelphia Airport - Satellite reliever for PHL.
    Towered 0600-2300 local. Class D airspace.
    Major general aviation hub serving northeast Philadelphia suburbs.

    Runways:
        06/24: 7000x150 ft - Primary, ILS Rwy 24
        15/33: 5000x150 ft - Secondary
    """
    # PNE reference position (airport reference point)
    pne_arp = Position3D(
        latitude=40.0819,
        longitude=-75.0106,
        altitude_msl=120.0,
    )

    # Create runway 06/24 (7,000 ft) - Primary with ILS
    rwy_06_24 = Runway(
        identifier="06/24",
        length=7000,
        width=150,
        surface=RunwaySurface.ASPHALT,
        primary_end=RunwayEnd(
            designator="06",
            heading=63.0,
            threshold_position=Position3D(40.0740, -75.0250, 120),
            threshold_elevation=120,
            ils=None,  # No ILS on 06
            has_papi=True,
            approach_lights="REIL",
        ),
        secondary_end=RunwayEnd(
            designator="24",
            heading=243.0,
            threshold_position=Position3D(40.0898, -74.9962, 120),
            threshold_elevation=120,
            ils=ILSData(frequency="109.75", course=243.0, identifier="IPNE"),
            has_papi=True,
            approach_lights="MALSR",
        ),
    )

    # Create runway 15/33 (5,000 ft) - Secondary
    rwy_15_33 = Runway(
        identifier="15/33",
        length=5000,
        width=150,
        surface=RunwaySurface.ASPHALT,
        primary_end=RunwayEnd(
            designator="15",
            heading=153.0,
            threshold_position=Position3D(40.0890, -75.0130, 120),
            threshold_elevation=120,
            ils=None,
            has_papi=True,
            approach_lights="REIL",
        ),
        secondary_end=RunwayEnd(
            designator="33",
            heading=333.0,
            threshold_position=Position3D(40.0748, -75.0082, 120),
            threshold_elevation=120,
            ils=None,
            has_papi=True,
            approach_lights="REIL",
        ),
    )

    # Frequencies
    frequencies = [
        AirportFrequency("124.00", "PNE ATIS", "ATIS"),
        AirportFrequency("121.10", "Northeast Ground", "GROUND"),
        AirportFrequency("127.35", "Northeast Tower", "TOWER"),
        AirportFrequency("123.80", "Philadelphia Approach", "APPROACH"),
        AirportFrequency("119.75", "Philadelphia Departure", "DEPARTURE"),
    ]

    # Gates/Parking - GA airport with FBOs
    gates = {}
    # Atlantic Aviation
    for i in range(1, 12):
        gate_id = f"ATL-{i}"
        gates[gate_id] = Gate(
            identifier=gate_id,
            terminal="Atlantic",
            position=Position3D(40.0820, -75.0110, 120),
            max_aircraft_size="D" if i <= 6 else "C",
            jet_bridge=False,
            ground_power=True,
        )
    # Transient parking
    for i in range(1, 20):
        gate_id = f"TST-{i}"
        gates[gate_id] = Gate(
            identifier=gate_id,
            terminal="Transient",
            position=Position3D(40.0815, -75.0095, 120),
            max_aircraft_size="C",
            jet_bridge=False,
            ground_power=True,
        )

    return Airport(
        icao="KPNE",
        iata="PNE",
        faa_id="PNE",
        name="Northeast Philadelphia Airport",
        position=pne_arp,
        elevation=120.0,
        magnetic_variation=-12.0,
        airport_class=AirportClass.CLASS_D,
        runways={
            "06/24": rwy_06_24,
            "15/33": rwy_15_33,
        },
        gates=gates,
        frequencies=frequencies,
        is_towered=True,
        operating_hours="0600-2300",
        time_zone="America/New_York",
    )


def create_kttn() -> Airport:
    """
    Create the TTN airport model with accurate data.

    Trenton Mercer Airport - Commercial and GA airport.
    Frontier Airlines seasonal service.
    Class D airspace.

    Runways:
        06/24: 6006x150 ft - Primary
        16/34: 4800x150 ft - Secondary
    """
    # TTN reference position (airport reference point)
    ttn_arp = Position3D(
        latitude=40.2767,
        longitude=-74.8135,
        altitude_msl=213.0,
    )

    # Create runway 06/24 (6,006 ft) - Primary
    rwy_06_24 = Runway(
        identifier="06/24",
        length=6006,
        width=150,
        surface=RunwaySurface.ASPHALT,
        primary_end=RunwayEnd(
            designator="06",
            heading=61.0,
            threshold_position=Position3D(40.2710, -74.8280, 213),
            threshold_elevation=213,
            ils=ILSData(frequency="111.15", course=61.0, identifier="ITTN"),
            has_papi=True,
            approach_lights="MALSR",
        ),
        secondary_end=RunwayEnd(
            designator="24",
            heading=241.0,
            threshold_position=Position3D(40.2824, -74.7990, 213),
            threshold_elevation=213,
            ils=None,
            has_papi=True,
            approach_lights="REIL",
        ),
    )

    # Create runway 16/34 (4,800 ft) - Secondary
    rwy_16_34 = Runway(
        identifier="16/34",
        length=4800,
        width=150,
        surface=RunwaySurface.ASPHALT,
        primary_end=RunwayEnd(
            designator="16",
            heading=160.0,
            threshold_position=Position3D(40.2840, -74.8150, 213),
            threshold_elevation=213,
            ils=None,
            has_papi=True,
            approach_lights="REIL",
        ),
        secondary_end=RunwayEnd(
            designator="34",
            heading=340.0,
            threshold_position=Position3D(40.2694, -74.8120, 213),
            threshold_elevation=213,
            ils=None,
            has_papi=True,
            approach_lights="REIL",
        ),
    )

    # Frequencies
    frequencies = [
        AirportFrequency("128.90", "TTN ATIS", "ATIS"),
        AirportFrequency("121.80", "Trenton Ground", "GROUND"),
        AirportFrequency("120.80", "Trenton Tower", "TOWER"),
        AirportFrequency("123.80", "Philadelphia Approach", "APPROACH"),
        AirportFrequency("119.75", "Philadelphia Departure", "DEPARTURE"),
    ]

    # Gates - Commercial terminal + GA
    gates = {}
    # Main Terminal (Frontier seasonal)
    for i in range(1, 6):
        gate_id = f"T-{i}"
        gates[gate_id] = Gate(
            identifier=gate_id,
            terminal="Main",
            position=Position3D(40.2765, -74.8140, 213),
            max_aircraft_size="D",  # A320 class for Frontier
            jet_bridge=True,
            ground_power=True,
        )
    # GA/FBO parking
    for i in range(1, 15):
        gate_id = f"GA-{i}"
        gates[gate_id] = Gate(
            identifier=gate_id,
            terminal="GA",
            position=Position3D(40.2770, -74.8120, 213),
            max_aircraft_size="C",
            jet_bridge=False,
            ground_power=True,
        )

    return Airport(
        icao="KTTN",
        iata="TTN",
        faa_id="TTN",
        name="Trenton Mercer Airport",
        position=ttn_arp,
        elevation=213.0,
        magnetic_variation=-12.0,
        airport_class=AirportClass.CLASS_D,
        runways={
            "06/24": rwy_06_24,
            "16/34": rwy_16_34,
        },
        gates=gates,
        frequencies=frequencies,
        is_towered=True,
        operating_hours="24HR",
        time_zone="America/New_York",
    )


def create_kilg() -> Airport:
    """
    Create the ILG airport model with accurate data.

    Wilmington Airport (New Castle) - Commercial and military.
    Delaware Air National Guard base.
    Class D airspace.

    Runways:
        09/27: 7275x150 ft - Primary
        01/19: 7012x150 ft - Secondary
        14/32: 4602x150 ft - Tertiary
    """
    # ILG reference position (airport reference point)
    ilg_arp = Position3D(
        latitude=39.6787,
        longitude=-75.6065,
        altitude_msl=79.0,
    )

    # Create runway 09/27 (7,275 ft) - Primary
    rwy_09_27 = Runway(
        identifier="09/27",
        length=7275,
        width=150,
        surface=RunwaySurface.ASPHALT_CONCRETE,
        primary_end=RunwayEnd(
            designator="09",
            heading=92.0,
            threshold_position=Position3D(39.6800, -75.6270, 79),
            threshold_elevation=79,
            ils=ILSData(frequency="109.35", course=92.0, identifier="IILG"),
            has_papi=True,
            approach_lights="MALSR",
        ),
        secondary_end=RunwayEnd(
            designator="27",
            heading=272.0,
            threshold_position=Position3D(39.6800, -75.5860, 79),
            threshold_elevation=79,
            ils=None,
            has_papi=True,
            approach_lights="REIL",
        ),
    )

    # Create runway 01/19 (7,012 ft) - Secondary
    rwy_01_19 = Runway(
        identifier="01/19",
        length=7012,
        width=150,
        surface=RunwaySurface.ASPHALT_CONCRETE,
        primary_end=RunwayEnd(
            designator="01",
            heading=11.0,
            threshold_position=Position3D(39.6680, -75.6090, 79),
            threshold_elevation=79,
            ils=ILSData(frequency="110.35", course=11.0, identifier="ILGN"),
            has_papi=True,
            approach_lights="MALSR",
        ),
        secondary_end=RunwayEnd(
            designator="19",
            heading=191.0,
            threshold_position=Position3D(39.6894, -75.6040, 79),
            threshold_elevation=79,
            ils=None,
            has_papi=True,
            approach_lights="REIL",
        ),
    )

    # Create runway 14/32 (4,602 ft) - Tertiary
    rwy_14_32 = Runway(
        identifier="14/32",
        length=4602,
        width=150,
        surface=RunwaySurface.ASPHALT,
        primary_end=RunwayEnd(
            designator="14",
            heading=143.0,
            threshold_position=Position3D(39.6840, -75.6130, 79),
            threshold_elevation=79,
            ils=None,
            has_papi=True,
            approach_lights="REIL",
        ),
        secondary_end=RunwayEnd(
            designator="32",
            heading=323.0,
            threshold_position=Position3D(39.6734, -75.6000, 79),
            threshold_elevation=79,
            ils=None,
            has_papi=True,
            approach_lights="REIL",
        ),
    )

    # Frequencies
    frequencies = [
        AirportFrequency("119.35", "ILG ATIS", "ATIS"),
        AirportFrequency("121.90", "Wilmington Ground", "GROUND"),
        AirportFrequency("126.00", "Wilmington Tower", "TOWER"),
        AirportFrequency("123.80", "Philadelphia Approach", "APPROACH"),
        AirportFrequency("119.75", "Philadelphia Departure", "DEPARTURE"),
    ]

    # Gates
    gates = {}
    # Main Terminal (Frontier seasonal, charters)
    for i in range(1, 8):
        gate_id = f"T-{i}"
        gates[gate_id] = Gate(
            identifier=gate_id,
            terminal="Main",
            position=Position3D(39.6785, -75.6070, 79),
            max_aircraft_size="D",
            jet_bridge=True,
            ground_power=True,
        )
    # Atlantic Aviation FBO
    for i in range(1, 12):
        gate_id = f"ATL-{i}"
        gates[gate_id] = Gate(
            identifier=gate_id,
            terminal="Atlantic",
            position=Position3D(39.6790, -75.6050, 79),
            max_aircraft_size="D" if i <= 6 else "C",
            jet_bridge=False,
            ground_power=True,
        )
    # ANG Ramp (Delaware Air National Guard)
    for i in range(1, 8):
        gate_id = f"ANG-{i}"
        gates[gate_id] = Gate(
            identifier=gate_id,
            terminal="ANG",
            position=Position3D(39.6780, -75.6100, 79),
            max_aircraft_size="E",  # C-130 capable
            jet_bridge=False,
            ground_power=True,
        )

    return Airport(
        icao="KILG",
        iata="ILG",
        faa_id="ILG",
        name="Wilmington Airport",
        position=ilg_arp,
        elevation=79.0,
        magnetic_variation=-12.0,
        airport_class=AirportClass.CLASS_D,
        runways={
            "09/27": rwy_09_27,
            "01/19": rwy_01_19,
            "14/32": rwy_14_32,
        },
        gates=gates,
        frequencies=frequencies,
        is_towered=True,
        operating_hours="24HR",
        time_zone="America/New_York",
    )


# =============================================================================
# PHILADELPHIA TRACON TIER 2 - GENERAL AVIATION SATELLITES
# =============================================================================


def create_klom() -> Airport:
    """
    Create the LOM airport model.

    Wings Field - Plymouth Meeting, PA.
    Busy GA airport in Montgomery County suburbs.
    Untowered, Class G airspace.
    """
    lom_arp = Position3D(
        latitude=40.1375,
        longitude=-75.2653,
        altitude_msl=302.0,
    )

    # Runway 06/24 (3,700 ft)
    rwy_06_24 = Runway(
        identifier="06/24",
        length=3700,
        width=60,
        surface=RunwaySurface.ASPHALT,
        primary_end=RunwayEnd(
            designator="06",
            heading=60.0,
            threshold_position=Position3D(40.1340, -75.2720, 302),
            threshold_elevation=302,
            ils=None,
            has_papi=True,
        ),
        secondary_end=RunwayEnd(
            designator="24",
            heading=240.0,
            threshold_position=Position3D(40.1410, -75.2586, 302),
            threshold_elevation=302,
            ils=None,
            has_papi=True,
        ),
    )

    frequencies = [
        AirportFrequency("123.075", "Wings CTAF", "TOWER"),
        AirportFrequency("123.80", "Philadelphia Approach", "APPROACH"),
    ]

    gates = {}
    for i in range(1, 15):
        gate_id = f"GA-{i}"
        gates[gate_id] = Gate(
            identifier=gate_id,
            terminal="FBO",
            position=Position3D(40.1375, -75.2653, 302),
            max_aircraft_size="B",
            jet_bridge=False,
        )

    return Airport(
        icao="KLOM",
        iata="",
        faa_id="LOM",
        name="Wings Field",
        position=lom_arp,
        elevation=302.0,
        magnetic_variation=-12.0,
        airport_class=AirportClass.CLASS_G,
        runways={"06/24": rwy_06_24},
        gates=gates,
        frequencies=frequencies,
        is_towered=False,
        operating_hours="DAYLIGHT",
        time_zone="America/New_York",
    )


def create_kptw() -> Airport:
    """
    Create the PTW airport model.

    Pottstown Limerick Airport - Pottstown, PA.
    PTW VOR on field. Class G airspace.
    """
    ptw_arp = Position3D(
        latitude=40.2396,
        longitude=-75.5567,
        altitude_msl=309.0,
    )

    # Runway 10/28 (3,551 ft)
    rwy_10_28 = Runway(
        identifier="10/28",
        length=3551,
        width=60,
        surface=RunwaySurface.ASPHALT,
        primary_end=RunwayEnd(
            designator="10",
            heading=100.0,
            threshold_position=Position3D(40.2400, -75.5640, 309),
            threshold_elevation=309,
            ils=None,
            has_papi=True,
        ),
        secondary_end=RunwayEnd(
            designator="28",
            heading=280.0,
            threshold_position=Position3D(40.2392, -75.5494, 309),
            threshold_elevation=309,
            ils=None,
            has_papi=True,
        ),
    )

    frequencies = [
        AirportFrequency("122.80", "Pottstown CTAF", "TOWER"),
        AirportFrequency("123.80", "Philadelphia Approach", "APPROACH"),
    ]

    gates = {}
    for i in range(1, 12):
        gate_id = f"GA-{i}"
        gates[gate_id] = Gate(
            identifier=gate_id,
            terminal="Tiedown",
            position=Position3D(40.2396, -75.5567, 309),
            max_aircraft_size="A",
            jet_bridge=False,
        )

    return Airport(
        icao="KPTW",
        iata="",
        faa_id="PTW",
        name="Pottstown Limerick Airport",
        position=ptw_arp,
        elevation=309.0,
        magnetic_variation=-12.0,
        airport_class=AirportClass.CLASS_G,
        runways={"10/28": rwy_10_28},
        gates=gates,
        frequencies=frequencies,
        is_towered=False,
        operating_hours="DAYLIGHT",
        time_zone="America/New_York",
    )


def create_koqn() -> Airport:
    """
    Create the OQN airport model.

    Brandywine Airport - West Chester, PA.
    Popular GA airport in Chester County.
    Class G airspace.
    """
    oqn_arp = Position3D(
        latitude=39.9901,
        longitude=-75.5819,
        altitude_msl=466.0,
    )

    # Runway 09/27 (3,336 ft)
    rwy_09_27 = Runway(
        identifier="09/27",
        length=3336,
        width=50,
        surface=RunwaySurface.ASPHALT,
        primary_end=RunwayEnd(
            designator="09",
            heading=90.0,
            threshold_position=Position3D(39.9901, -75.5880, 466),
            threshold_elevation=466,
            ils=None,
            has_papi=True,
        ),
        secondary_end=RunwayEnd(
            designator="27",
            heading=270.0,
            threshold_position=Position3D(39.9901, -75.5758, 466),
            threshold_elevation=466,
            ils=None,
            has_papi=True,
        ),
    )

    frequencies = [
        AirportFrequency("122.80", "Brandywine CTAF", "TOWER"),
        AirportFrequency("123.80", "Philadelphia Approach", "APPROACH"),
    ]

    gates = {}
    for i in range(1, 10):
        gate_id = f"GA-{i}"
        gates[gate_id] = Gate(
            identifier=gate_id,
            terminal="Tiedown",
            position=Position3D(39.9901, -75.5819, 466),
            max_aircraft_size="A",
            jet_bridge=False,
        )

    return Airport(
        icao="KOQN",
        iata="",
        faa_id="OQN",
        name="Brandywine Airport",
        position=oqn_arp,
        elevation=466.0,
        magnetic_variation=-12.0,
        airport_class=AirportClass.CLASS_G,
        runways={"09/27": rwy_09_27},
        gates=gates,
        frequencies=frequencies,
        is_towered=False,
        operating_hours="DAYLIGHT",
        time_zone="America/New_York",
    )


def create_kmqs() -> Airport:
    """
    Create the MQS airport model.

    Chester County G.O. Carlson Airport - Coatesville, PA.
    Class D airspace (towered).
    """
    mqs_arp = Position3D(
        latitude=39.9789,
        longitude=-75.8656,
        altitude_msl=660.0,
    )

    # Runway 11/29 (5,400 ft)
    rwy_11_29 = Runway(
        identifier="11/29",
        length=5400,
        width=100,
        surface=RunwaySurface.ASPHALT,
        primary_end=RunwayEnd(
            designator="11",
            heading=110.0,
            threshold_position=Position3D(39.9820, -75.8780, 660),
            threshold_elevation=660,
            ils=None,
            has_papi=True,
            approach_lights="REIL",
        ),
        secondary_end=RunwayEnd(
            designator="29",
            heading=290.0,
            threshold_position=Position3D(39.9758, -75.8532, 660),
            threshold_elevation=660,
            ils=ILSData(frequency="109.55", course=290.0, identifier="IMQS"),
            has_papi=True,
            approach_lights="MALSR",
        ),
    )

    frequencies = [
        AirportFrequency("125.50", "MQS ATIS", "ATIS"),
        AirportFrequency("121.30", "Chester County Ground", "GROUND"),
        AirportFrequency("118.55", "Chester County Tower", "TOWER"),
        AirportFrequency("123.80", "Philadelphia Approach", "APPROACH"),
    ]

    gates = {}
    for i in range(1, 20):
        gate_id = f"GA-{i}"
        gates[gate_id] = Gate(
            identifier=gate_id,
            terminal="FBO",
            position=Position3D(39.9789, -75.8656, 660),
            max_aircraft_size="C" if i <= 8 else "B",
            jet_bridge=False,
            ground_power=i <= 8,
        )

    return Airport(
        icao="KMQS",
        iata="",
        faa_id="MQS",
        name="Chester County G.O. Carlson Airport",
        position=mqs_arp,
        elevation=660.0,
        magnetic_variation=-12.0,
        airport_class=AirportClass.CLASS_D,
        runways={"11/29": rwy_11_29},
        gates=gates,
        frequencies=frequencies,
        is_towered=True,
        operating_hours="0700-2100",
        time_zone="America/New_York",
    )


def create_kdyl() -> Airport:
    """
    Create the DYL airport model.

    Doylestown Airport - Doylestown, PA.
    Busy GA airport in Bucks County.
    Class G airspace.
    """
    dyl_arp = Position3D(
        latitude=40.3330,
        longitude=-75.1223,
        altitude_msl=394.0,
    )

    # Runway 05/23 (3,004 ft)
    rwy_05_23 = Runway(
        identifier="05/23",
        length=3004,
        width=50,
        surface=RunwaySurface.ASPHALT,
        primary_end=RunwayEnd(
            designator="05",
            heading=55.0,
            threshold_position=Position3D(40.3290, -75.1280, 394),
            threshold_elevation=394,
            ils=None,
            has_papi=True,
        ),
        secondary_end=RunwayEnd(
            designator="23",
            heading=235.0,
            threshold_position=Position3D(40.3370, -75.1166, 394),
            threshold_elevation=394,
            ils=None,
            has_papi=True,
        ),
    )

    frequencies = [
        AirportFrequency("123.075", "Doylestown CTAF", "TOWER"),
        AirportFrequency("123.80", "Philadelphia Approach", "APPROACH"),
    ]

    gates = {}
    for i in range(1, 12):
        gate_id = f"GA-{i}"
        gates[gate_id] = Gate(
            identifier=gate_id,
            terminal="Tiedown",
            position=Position3D(40.3330, -75.1223, 394),
            max_aircraft_size="A",
            jet_bridge=False,
        )

    return Airport(
        icao="KDYL",
        iata="",
        faa_id="DYL",
        name="Doylestown Airport",
        position=dyl_arp,
        elevation=394.0,
        magnetic_variation=-12.0,
        airport_class=AirportClass.CLASS_G,
        runways={"05/23": rwy_05_23},
        gates=gates,
        frequencies=frequencies,
        is_towered=False,
        operating_hours="DAYLIGHT",
        time_zone="America/New_York",
    )
