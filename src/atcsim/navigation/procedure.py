"""
Instrument flight procedures.

Defines SIDs, STARs, and approach procedures following ARINC 424 conventions.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Optional
from uuid import uuid4

from atcsim.entities.aircraft import Position3D
from atcsim.entities.flight_plan import (
    AltitudeConstraint,
    AltitudeConstraintType,
    SpeedConstraint,
    LegType,
)


class ProcedureType(Enum):
    """Type of instrument procedure."""

    SID = auto()  # Standard Instrument Departure
    STAR = auto()  # Standard Terminal Arrival Route
    APPROACH = auto()  # Instrument Approach Procedure
    MISSED_APPROACH = auto()  # Missed Approach Procedure


class ApproachType(Enum):
    """Type of approach procedure."""

    ILS = auto()  # ILS or ILS/DME
    ILS_CAT_II = auto()  # Category II ILS
    ILS_CAT_III = auto()  # Category III ILS
    LOC = auto()  # Localizer only
    LOC_BC = auto()  # Localizer back course
    LDA = auto()  # Localizer-type Directional Aid
    VOR = auto()  # VOR approach
    VOR_DME = auto()  # VOR/DME approach
    NDB = auto()  # NDB approach
    RNAV_GPS = auto()  # RNAV (GPS)
    RNAV_RNP = auto()  # RNAV (RNP)
    LPV = auto()  # Localizer Performance with Vertical
    LNAV = auto()  # Lateral Navigation
    LNAV_VNAV = auto()  # LNAV/VNAV
    VISUAL = auto()  # Visual approach


@dataclass
class ProcedureLeg:
    """
    A single leg of an instrument procedure.

    Based on ARINC 424 path terminator definitions.
    """

    sequence: int  # Order in the procedure
    leg_type: LegType = LegType.TF

    # Waypoint/fix
    fix_identifier: Optional[str] = None
    fix_position: Optional[Position3D] = None

    # Course guidance
    course: Optional[float] = None  # Magnetic course
    distance: Optional[float] = None  # Distance in nm
    turn_direction: Optional[str] = None  # "L" or "R"

    # Altitude constraints
    altitude_constraint: Optional[AltitudeConstraint] = None

    # Speed constraints
    speed_constraint: Optional[SpeedConstraint] = None

    # Navaid reference (for CF, AF legs)
    navaid_identifier: Optional[str] = None
    theta: Optional[float] = None  # Bearing from navaid (degrees)
    rho: Optional[float] = None  # Distance from navaid (nm)

    # Arc data (for RF legs)
    arc_radius: Optional[float] = None  # nm
    arc_center_lat: Optional[float] = None
    arc_center_lon: Optional[float] = None

    # Flags
    flyover: bool = False  # Must overfly (vs fly-by)
    hold_in_lieu_of_pt: bool = False  # Hold pattern in lieu of procedure turn
    initial_approach_fix: bool = False  # IAF
    intermediate_fix: bool = False  # IF
    final_approach_fix: bool = False  # FAF
    missed_approach_point: bool = False  # MAP
    final_approach_course_fix: bool = False  # FACF

    def __repr__(self) -> str:
        fix = self.fix_identifier or "---"
        leg = self.leg_type.name
        alt = f" {self.altitude_constraint}" if self.altitude_constraint else ""
        return f"Leg({self.sequence}: {leg} {fix}{alt})"


@dataclass
class ProcedureTransition:
    """
    A transition within a procedure.

    For SIDs: runway transition or enroute transition
    For STARs: enroute transition or runway transition
    For Approaches: transition from STAR or vectors
    """

    name: str  # Transition name (runway, fix, or "ALL")
    transition_type: str = "common"  # "runway", "enroute", "common"
    legs: list[ProcedureLeg] = field(default_factory=list)

    @property
    def first_fix(self) -> Optional[str]:
        """Get the first fix of the transition."""
        for leg in self.legs:
            if leg.fix_identifier:
                return leg.fix_identifier
        return None

    @property
    def last_fix(self) -> Optional[str]:
        """Get the last fix of the transition."""
        for leg in reversed(self.legs):
            if leg.fix_identifier:
                return leg.fix_identifier
        return None

    def __repr__(self) -> str:
        return f"Transition({self.name}, {len(self.legs)} legs)"


@dataclass
class Procedure:
    """
    Base class for instrument flight procedures (SID, STAR, Approach).
    """

    id: str = field(default_factory=lambda: str(uuid4()))
    identifier: str = ""  # e.g., "RNGRR6", "ILS22L"
    name: str = ""  # Full name, e.g., "RNGRR SIX"
    procedure_type: ProcedureType = ProcedureType.SID

    # Airport and runway
    airport_icao: str = ""
    runway: Optional[str] = None  # Primary runway (or None for multiple)

    # Computer code (ARINC 424)
    computer_code: str = ""

    # Transitions
    transitions: list[ProcedureTransition] = field(default_factory=list)

    # Common route (shared by all transitions)
    common_route: list[ProcedureLeg] = field(default_factory=list)

    def get_transition(self, name: str) -> Optional[ProcedureTransition]:
        """Get a transition by name."""
        for trans in self.transitions:
            if trans.name.upper() == name.upper():
                return trans
        return None

    def get_runway_transitions(self) -> list[ProcedureTransition]:
        """Get all runway transitions."""
        return [t for t in self.transitions if t.transition_type == "runway"]

    def get_enroute_transitions(self) -> list[ProcedureTransition]:
        """Get all enroute transitions."""
        return [t for t in self.transitions if t.transition_type == "enroute"]

    def get_full_route(
        self, runway_trans: Optional[str] = None, enroute_trans: Optional[str] = None
    ) -> list[ProcedureLeg]:
        """
        Get the full procedure route with specified transitions.

        For SIDs: runway_trans -> common_route -> enroute_trans
        For STARs: enroute_trans -> common_route -> runway_trans
        """
        legs = []

        if self.procedure_type == ProcedureType.SID:
            # SID: runway -> common -> enroute
            if runway_trans:
                trans = self.get_transition(runway_trans)
                if trans:
                    legs.extend(trans.legs)
            legs.extend(self.common_route)
            if enroute_trans:
                trans = self.get_transition(enroute_trans)
                if trans:
                    legs.extend(trans.legs)
        else:
            # STAR/Approach: enroute -> common -> runway
            if enroute_trans:
                trans = self.get_transition(enroute_trans)
                if trans:
                    legs.extend(trans.legs)
            legs.extend(self.common_route)
            if runway_trans:
                trans = self.get_transition(runway_trans)
                if trans:
                    legs.extend(trans.legs)

        # Renumber sequences
        for i, leg in enumerate(legs):
            leg.sequence = i + 1

        return legs

    def __repr__(self) -> str:
        return f"{self.procedure_type.name}({self.identifier}, {self.airport_icao})"


@dataclass
class SID(Procedure):
    """Standard Instrument Departure procedure."""

    def __post_init__(self):
        self.procedure_type = ProcedureType.SID

    @property
    def departure_end(self) -> Optional[str]:
        """Get the final fix of the SID."""
        if self.common_route:
            for leg in reversed(self.common_route):
                if leg.fix_identifier:
                    return leg.fix_identifier
        return None


@dataclass
class STAR(Procedure):
    """Standard Terminal Arrival Route."""

    def __post_init__(self):
        self.procedure_type = ProcedureType.STAR

    @property
    def entry_points(self) -> list[str]:
        """Get all entry points (first fixes of enroute transitions)."""
        points = []
        for trans in self.get_enroute_transitions():
            if trans.first_fix:
                points.append(trans.first_fix)
        return points


@dataclass
class Approach(Procedure):
    """Instrument Approach Procedure."""

    approach_type: ApproachType = ApproachType.ILS

    # Approach-specific data
    final_approach_course: float = 0.0  # Magnetic
    glideslope_angle: float = 3.0  # Degrees
    threshold_crossing_height: float = 50.0  # Feet
    decision_altitude: Optional[int] = None  # DA for precision
    minimum_descent_altitude: Optional[int] = None  # MDA for non-precision
    visibility_minimum: float = 0.5  # Statute miles

    # Missed approach
    missed_approach: list[ProcedureLeg] = field(default_factory=list)

    def __post_init__(self):
        self.procedure_type = ProcedureType.APPROACH

    @property
    def is_precision(self) -> bool:
        """Check if this is a precision approach."""
        return self.approach_type in (
            ApproachType.ILS,
            ApproachType.ILS_CAT_II,
            ApproachType.ILS_CAT_III,
        )


# Sample JFK SIDs
def create_jfk_sids() -> dict[str, SID]:
    """Create sample JFK departure procedures."""
    sids = {}

    # KENNEDY TWO departure
    kennedy2 = SID(
        identifier="KENNDY2",
        name="KENNEDY TWO",
        airport_icao="KJFK",
        computer_code="KENNDY2",
        transitions=[
            # Runway 13L transition
            ProcedureTransition(
                name="13L",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=135.0,
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 500
                        ),
                    ),
                    ProcedureLeg(
                        sequence=2,
                        leg_type=LegType.TF,
                        fix_identifier="SKORR",
                        fix_position=Position3D(40.5333, -73.6667, 0),
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 2000
                        ),
                    ),
                ],
            ),
            # Runway 13R transition
            ProcedureTransition(
                name="13R",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=135.0,
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 500
                        ),
                    ),
                    ProcedureLeg(
                        sequence=2,
                        leg_type=LegType.TF,
                        fix_identifier="SKORR",
                        fix_position=Position3D(40.5333, -73.6667, 0),
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 2000
                        ),
                    ),
                ],
            ),
            # Runway 31L/31R transitions
            ProcedureTransition(
                name="31L",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VA,
                        course=314.0,
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT, 500
                        ),
                    ),
                    ProcedureLeg(
                        sequence=2,
                        leg_type=LegType.TF,
                        fix_identifier="HAPIE",
                        fix_position=Position3D(40.5333, -73.6167, 0),
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="HAPIE",
                fix_position=Position3D(40.5333, -73.6167, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 3000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="MERIT",
                fix_position=Position3D(40.5894, -73.3064, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 5000
                ),
            ),
        ],
    )
    sids["KENNDY2"] = kennedy2

    # DEEZZ FOUR departure (simplified)
    deezz4 = SID(
        identifier="DEEZZ4",
        name="DEEZZ FOUR",
        airport_icao="KJFK",
        computer_code="DEEZZ4",
        transitions=[
            ProcedureTransition(
                name="13L",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=135.0,
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="DEEZZ",
                fix_position=Position3D(40.4167, -73.8500, 0),
            ),
        ],
    )
    sids["DEEZZ4"] = deezz4

    return sids


def create_jfk_stars() -> dict[str, STAR]:
    """Create sample JFK arrival procedures."""
    stars = {}

    # LENDY SIX arrival
    lendy6 = STAR(
        identifier="LENDY6",
        name="LENDY SIX",
        airport_icao="KJFK",
        computer_code="LENDY6",
        transitions=[
            # COATE transition (from west)
            ProcedureTransition(
                name="COATE",
                transition_type="enroute",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.IF,
                        fix_identifier="COATE",
                        fix_position=Position3D(41.2833, -74.3667, 0),
                    ),
                    ProcedureLeg(
                        sequence=2,
                        leg_type=LegType.TF,
                        fix_identifier="HAAYS",
                        fix_position=Position3D(41.1167, -74.0500, 0),
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 11000
                        ),
                    ),
                ],
            ),
            # JUDDS transition (from north)
            ProcedureTransition(
                name="JUDDS",
                transition_type="enroute",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.IF,
                        fix_identifier="JUDDS",
                        fix_position=Position3D(41.4500, -73.7500, 0),
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="LENDY",
                fix_position=Position3D(41.0167, -73.8000, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 11000
                ),
                speed_constraint=SpeedConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 250
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="CAMRN",
                fix_position=Position3D(40.7833, -73.9833, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 7000
                ),
            ),
            ProcedureLeg(
                sequence=12,
                leg_type=LegType.TF,
                fix_identifier="ROBER",
                fix_position=Position3D(40.6500, -74.0000, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 4000
                ),
            ),
        ],
    )
    stars["LENDY6"] = lendy6

    # CAMRN FOUR arrival
    camrn4 = STAR(
        identifier="CAMRN4",
        name="CAMRN FOUR",
        airport_icao="KJFK",
        computer_code="CAMRN4",
        transitions=[
            ProcedureTransition(
                name="MERIT",
                transition_type="enroute",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.IF,
                        fix_identifier="MERIT",
                        fix_position=Position3D(40.5894, -73.3064, 0),
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="CAMRN",
                fix_position=Position3D(40.7833, -73.9833, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 10000
                ),
            ),
        ],
    )
    stars["CAMRN4"] = camrn4

    return stars


def create_jfk_approaches() -> dict[str, Approach]:
    """Create sample JFK approach procedures."""
    approaches = {}

    # ILS 22L
    ils_22l = Approach(
        identifier="I22L",
        name="ILS RWY 22L",
        airport_icao="KJFK",
        runway="22L",
        approach_type=ApproachType.ILS,
        final_approach_course=224.0,
        glideslope_angle=3.0,
        threshold_crossing_height=58,
        decision_altitude=200,
        visibility_minimum=0.5,
        computer_code="I22L",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="ZALPO",
                fix_position=Position3D(40.7833, -73.6333, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="CATOD",
                fix_position=Position3D(40.7333, -73.6833, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 2000
                ),
                intermediate_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="AROKE",
                fix_position=Position3D(40.6833, -73.7333, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=4,
                leg_type=LegType.TF,
                fix_identifier="RW22L",  # Runway threshold
                fix_position=Position3D(40.6489, -73.7617, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=224.0,
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 2000
                ),
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="KRSTL",
                fix_position=Position3D(40.5833, -73.8500, 0),
            ),
        ],
    )
    approaches["I22L"] = ils_22l

    # ILS 13L
    ils_13l = Approach(
        identifier="I13L",
        name="ILS RWY 13L",
        airport_icao="KJFK",
        runway="13L",
        approach_type=ApproachType.ILS,
        final_approach_course=134.0,
        glideslope_angle=3.0,
        threshold_crossing_height=54,
        decision_altitude=200,
        visibility_minimum=0.5,
        computer_code="I13L",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="CNRSE",
                fix_position=Position3D(40.7667, -73.6333, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="ZALPO",
                fix_position=Position3D(40.7333, -73.7000, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 2000
                ),
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="ASALT",
                fix_position=Position3D(40.6833, -73.7667, 0),
                final_approach_fix=True,
            ),
        ],
    )
    approaches["I13L"] = ils_13l

    return approaches
