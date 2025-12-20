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


# =============================================================================
# EWR (Newark Liberty) Procedures
# =============================================================================


def create_ewr_sids() -> dict[str, SID]:
    """Create EWR departure procedures."""
    sids = {}

    # NEWARK THREE departure
    newark3 = SID(
        identifier="NEWRK3",
        name="NEWARK THREE",
        airport_icao="KEWR",
        computer_code="NEWRK3",
        transitions=[
            # Runway 04L transition
            ProcedureTransition(
                name="04L",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=44.0,
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 500
                        ),
                    ),
                    ProcedureLeg(
                        sequence=2,
                        leg_type=LegType.TF,
                        fix_identifier="LANNA",
                        fix_position=Position3D(40.8333, -74.0167, 0),
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 2000
                        ),
                    ),
                ],
            ),
            # Runway 04R transition
            ProcedureTransition(
                name="04R",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=44.0,
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 500
                        ),
                    ),
                    ProcedureLeg(
                        sequence=2,
                        leg_type=LegType.TF,
                        fix_identifier="LANNA",
                        fix_position=Position3D(40.8333, -74.0167, 0),
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 2000
                        ),
                    ),
                ],
            ),
            # Runway 22L transition
            ProcedureTransition(
                name="22L",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VA,
                        course=224.0,
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT, 500
                        ),
                    ),
                    ProcedureLeg(
                        sequence=2,
                        leg_type=LegType.TF,
                        fix_identifier="COATE",
                        fix_position=Position3D(41.2833, -74.3667, 0),
                    ),
                ],
            ),
            # Runway 22R transition
            ProcedureTransition(
                name="22R",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VA,
                        course=224.0,
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT, 500
                        ),
                    ),
                    ProcedureLeg(
                        sequence=2,
                        leg_type=LegType.TF,
                        fix_identifier="COATE",
                        fix_position=Position3D(41.2833, -74.3667, 0),
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="COATE",
                fix_position=Position3D(41.2833, -74.3667, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 3000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="ELIOT",
                fix_position=Position3D(41.4167, -74.5833, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 6000
                ),
            ),
        ],
    )
    sids["NEWRK3"] = newark3

    # LINDEN THREE departure
    linden3 = SID(
        identifier="LINDN3",
        name="LINDEN THREE",
        airport_icao="KEWR",
        computer_code="LINDN3",
        transitions=[
            ProcedureTransition(
                name="04L",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=44.0,
                    ),
                ],
            ),
            ProcedureTransition(
                name="04R",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=44.0,
                    ),
                ],
            ),
            ProcedureTransition(
                name="22L",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VA,
                        course=224.0,
                    ),
                ],
            ),
            ProcedureTransition(
                name="22R",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VA,
                        course=224.0,
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="LINDEN",
                fix_position=Position3D(40.6333, -74.2333, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 2000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="BIGGY",
                fix_position=Position3D(40.4667, -74.4333, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 5000
                ),
            ),
        ],
    )
    sids["LINDN3"] = linden3

    return sids


def create_ewr_stars() -> dict[str, STAR]:
    """Create EWR arrival procedures."""
    stars = {}

    # PHLBO FOUR arrival
    phlbo4 = STAR(
        identifier="PHLBO4",
        name="PHLBO FOUR",
        airport_icao="KEWR",
        computer_code="PHLBO4",
        transitions=[
            # From southwest
            ProcedureTransition(
                name="PHLBO",
                transition_type="enroute",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.IF,
                        fix_identifier="PHLBO",
                        fix_position=Position3D(40.0167, -74.8500, 0),
                    ),
                    ProcedureLeg(
                        sequence=2,
                        leg_type=LegType.TF,
                        fix_identifier="TERRI",
                        fix_position=Position3D(40.3000, -74.5500, 0),
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 10000
                        ),
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="STYLO",
                fix_position=Position3D(40.5000, -74.3333, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 8000
                ),
                speed_constraint=SpeedConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 250
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="DANDY",
                fix_position=Position3D(40.6167, -74.2333, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 5000
                ),
            ),
        ],
    )
    stars["PHLBO4"] = phlbo4

    # BAASS THREE arrival
    baass3 = STAR(
        identifier="BAASS3",
        name="BAASS THREE",
        airport_icao="KEWR",
        computer_code="BAASS3",
        transitions=[
            # From north
            ProcedureTransition(
                name="BAASS",
                transition_type="enroute",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.IF,
                        fix_identifier="BAASS",
                        fix_position=Position3D(41.5000, -74.0833, 0),
                    ),
                ],
            ),
            # GREKI transition
            ProcedureTransition(
                name="GREKI",
                transition_type="enroute",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.IF,
                        fix_identifier="GREKI",
                        fix_position=Position3D(41.3333, -73.9500, 0),
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="WEARD",
                fix_position=Position3D(41.1000, -74.0500, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 12000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="MUGZY",
                fix_position=Position3D(40.8500, -74.1000, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 6000
                ),
            ),
        ],
    )
    stars["BAASS3"] = baass3

    return stars


def create_ewr_approaches() -> dict[str, Approach]:
    """Create EWR approach procedures."""
    approaches = {}

    # ILS 04L
    ils_04l = Approach(
        identifier="I04L",
        name="ILS RWY 04L",
        airport_icao="KEWR",
        runway="04L",
        approach_type=ApproachType.ILS,
        final_approach_course=44.0,
        glideslope_angle=3.0,
        threshold_crossing_height=54,
        decision_altitude=218,
        visibility_minimum=0.5,
        computer_code="I04L",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="TORBY",
                fix_position=Position3D(40.5500, -74.3333, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="DANDY",
                fix_position=Position3D(40.6167, -74.2833, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 2500
                ),
                intermediate_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="ZIGGI",
                fix_position=Position3D(40.6500, -74.2333, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=4,
                leg_type=LegType.TF,
                fix_identifier="RW04L",
                fix_position=Position3D(40.6821, -74.1857, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=44.0,
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 2000
                ),
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="DANDY",
                fix_position=Position3D(40.6167, -74.2833, 0),
            ),
        ],
    )
    approaches["I04L"] = ils_04l

    # ILS 04R
    ils_04r = Approach(
        identifier="I04R",
        name="ILS RWY 04R",
        airport_icao="KEWR",
        runway="04R",
        approach_type=ApproachType.ILS,
        final_approach_course=44.0,
        glideslope_angle=3.0,
        threshold_crossing_height=57,
        decision_altitude=218,
        visibility_minimum=0.5,
        computer_code="I04R",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="TORBY",
                fix_position=Position3D(40.5500, -74.3333, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="GREKO",
                fix_position=Position3D(40.6000, -74.2833, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 2500
                ),
                intermediate_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="JIMBO",
                fix_position=Position3D(40.6333, -74.2333, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=4,
                leg_type=LegType.TF,
                fix_identifier="RW04R",
                fix_position=Position3D(40.6724, -74.1774, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=44.0,
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 2000
                ),
            ),
        ],
    )
    approaches["I04R"] = ils_04r

    # ILS 22L
    ils_22l = Approach(
        identifier="I22L",
        name="ILS RWY 22L",
        airport_icao="KEWR",
        runway="22L",
        approach_type=ApproachType.ILS,
        final_approach_course=224.0,
        glideslope_angle=3.0,
        threshold_crossing_height=56,
        decision_altitude=248,
        visibility_minimum=0.5,
        computer_code="I22L",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="ROZES",
                fix_position=Position3D(40.8500, -74.0167, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="MUGZY",
                fix_position=Position3D(40.7833, -74.0833, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 3000
                ),
                intermediate_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="SOKLE",
                fix_position=Position3D(40.7333, -74.1333, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=4,
                leg_type=LegType.TF,
                fix_identifier="RW22L",
                fix_position=Position3D(40.6963, -74.1676, 0),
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
        ],
    )
    approaches["I22L"] = ils_22l

    # ILS 22R
    ils_22r = Approach(
        identifier="I22R",
        name="ILS RWY 22R",
        airport_icao="KEWR",
        runway="22R",
        approach_type=ApproachType.ILS,
        final_approach_course=224.0,
        glideslope_angle=3.0,
        threshold_crossing_height=58,
        decision_altitude=280,
        visibility_minimum=0.5,
        computer_code="I22R",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="ROZES",
                fix_position=Position3D(40.8500, -74.0167, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="HEDLY",
                fix_position=Position3D(40.7833, -74.0833, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 3000
                ),
                intermediate_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="SALTY",
                fix_position=Position3D(40.7500, -74.1167, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=4,
                leg_type=LegType.TF,
                fix_identifier="RW22R",
                fix_position=Position3D(40.7058, -74.1545, 0),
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
        ],
    )
    approaches["I22R"] = ils_22r

    return approaches


# =============================================================================
# LGA (LaGuardia) Procedures
# =============================================================================


def create_lga_sids() -> dict[str, SID]:
    """Create LGA departure procedures."""
    sids = {}

    # FLUSHING NINE departure
    flushing9 = SID(
        identifier="FLUSH9",
        name="FLUSHING NINE",
        airport_icao="KLGA",
        computer_code="FLUSH9",
        transitions=[
            # Runway 04 transition
            ProcedureTransition(
                name="04",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=44.0,
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 500
                        ),
                    ),
                    ProcedureLeg(
                        sequence=2,
                        leg_type=LegType.TF,
                        fix_identifier="LANNA",
                        fix_position=Position3D(40.8333, -73.9000, 0),
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 2000
                        ),
                    ),
                ],
            ),
            # Runway 13 transition
            ProcedureTransition(
                name="13",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=130.0,
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 500
                        ),
                    ),
                    ProcedureLeg(
                        sequence=2,
                        leg_type=LegType.TF,
                        fix_identifier="GLDMN",
                        fix_position=Position3D(40.7333, -73.7833, 0),
                    ),
                ],
            ),
            # Runway 22 transition
            ProcedureTransition(
                name="22",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VA,
                        course=224.0,
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT, 500
                        ),
                    ),
                ],
            ),
            # Runway 31 transition
            ProcedureTransition(
                name="31",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VA,
                        course=310.0,
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT, 500
                        ),
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="LANNA",
                fix_position=Position3D(40.8333, -73.9000, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 2000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="FLUSHING",
                fix_position=Position3D(40.8500, -73.8333, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 3000
                ),
            ),
        ],
    )
    sids["FLUSH9"] = flushing9

    # WHITESTONE SIX departure
    whitestone6 = SID(
        identifier="WHTSN6",
        name="WHITESTONE SIX",
        airport_icao="KLGA",
        computer_code="WHTSN6",
        transitions=[
            ProcedureTransition(
                name="04",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=44.0,
                    ),
                ],
            ),
            ProcedureTransition(
                name="13",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=130.0,
                    ),
                ],
            ),
            ProcedureTransition(
                name="22",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VA,
                        course=224.0,
                    ),
                ],
            ),
            ProcedureTransition(
                name="31",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VA,
                        course=310.0,
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="WHITESTONE",
                fix_position=Position3D(40.8167, -73.8167, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 2000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="GREKI",
                fix_position=Position3D(41.3333, -73.9500, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 5000
                ),
            ),
        ],
    )
    sids["WHTSN6"] = whitestone6

    return sids


def create_lga_stars() -> dict[str, STAR]:
    """Create LGA arrival procedures."""
    stars = {}

    # TNNIS THREE arrival
    tnnis3 = STAR(
        identifier="TNNIS3",
        name="TNNIS THREE",
        airport_icao="KLGA",
        computer_code="TNNIS3",
        transitions=[
            # From southwest
            ProcedureTransition(
                name="TNNIS",
                transition_type="enroute",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.IF,
                        fix_identifier="TNNIS",
                        fix_position=Position3D(40.5000, -74.1500, 0),
                    ),
                    ProcedureLeg(
                        sequence=2,
                        leg_type=LegType.TF,
                        fix_identifier="ROBER",
                        fix_position=Position3D(40.6500, -74.0000, 0),
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 8000
                        ),
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="HAARP",
                fix_position=Position3D(40.7167, -73.9333, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 7000
                ),
                speed_constraint=SpeedConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 210
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="CNRSE",
                fix_position=Position3D(40.7500, -73.9000, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 4000
                ),
            ),
        ],
    )
    stars["TNNIS3"] = tnnis3

    # KORRY FOUR arrival
    korry4 = STAR(
        identifier="KORRY4",
        name="KORRY FOUR",
        airport_icao="KLGA",
        computer_code="KORRY4",
        transitions=[
            # From north
            ProcedureTransition(
                name="KORRY",
                transition_type="enroute",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.IF,
                        fix_identifier="KORRY",
                        fix_position=Position3D(41.3500, -73.8500, 0),
                    ),
                ],
            ),
            # HAAYS transition
            ProcedureTransition(
                name="HAAYS",
                transition_type="enroute",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.IF,
                        fix_identifier="HAAYS",
                        fix_position=Position3D(41.1167, -74.0500, 0),
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="VALRE",
                fix_position=Position3D(40.9500, -73.9000, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 10000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="CIMBL",
                fix_position=Position3D(40.8333, -73.8667, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 5000
                ),
            ),
        ],
    )
    stars["KORRY4"] = korry4

    return stars


def create_lga_approaches() -> dict[str, Approach]:
    """Create LGA approach procedures."""
    approaches = {}

    # ILS 22 (ILS available on runway 22)
    ils_22 = Approach(
        identifier="I22",
        name="ILS RWY 22",
        airport_icao="KLGA",
        runway="22",
        approach_type=ApproachType.ILS,
        final_approach_course=224.0,
        glideslope_angle=3.0,
        threshold_crossing_height=54,
        decision_altitude=222,
        visibility_minimum=0.5,
        computer_code="I22",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="CIMBL",
                fix_position=Position3D(40.8333, -73.8667, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="HAARP",
                fix_position=Position3D(40.8167, -73.8500, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 2000
                ),
                intermediate_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="CUTTA",
                fix_position=Position3D(40.8000, -73.8667, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=4,
                leg_type=LegType.TF,
                fix_identifier="RW22",
                fix_position=Position3D(40.7796, -73.8711, 0),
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
                fix_identifier="WNNSB",
                fix_position=Position3D(40.7333, -73.9500, 0),
            ),
        ],
    )
    approaches["I22"] = ils_22

    # ILS 13
    ils_13 = Approach(
        identifier="I13",
        name="ILS RWY 13",
        airport_icao="KLGA",
        runway="13",
        approach_type=ApproachType.ILS,
        final_approach_course=130.0,
        glideslope_angle=3.0,
        threshold_crossing_height=52,
        decision_altitude=222,
        visibility_minimum=0.5,
        computer_code="I13",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="CNRSE",
                fix_position=Position3D(40.7667, -73.8000, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="GLDMN",
                fix_position=Position3D(40.8000, -73.8333, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 2000
                ),
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="ZELMA",
                fix_position=Position3D(40.8167, -73.8500, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=4,
                leg_type=LegType.TF,
                fix_identifier="RW13",
                fix_position=Position3D(40.7831, -73.8681, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=130.0,
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 2000
                ),
            ),
        ],
    )
    approaches["I13"] = ils_13

    # ILS 31
    ils_31 = Approach(
        identifier="I31",
        name="ILS RWY 31",
        airport_icao="KLGA",
        runway="31",
        approach_type=ApproachType.ILS,
        final_approach_course=310.0,
        glideslope_angle=3.0,
        threshold_crossing_height=50,
        decision_altitude=222,
        visibility_minimum=0.5,
        computer_code="I31",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="RNGRR",
                fix_position=Position3D(40.7167, -73.8000, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="CLAWW",
                fix_position=Position3D(40.7333, -73.8333, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 2000
                ),
                intermediate_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="HABRB",
                fix_position=Position3D(40.7500, -73.8500, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=4,
                leg_type=LegType.TF,
                fix_identifier="RW31",
                fix_position=Position3D(40.7702, -73.8787, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=310.0,
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 2000
                ),
            ),
        ],
    )
    approaches["I31"] = ils_31

    # RNAV 04 (No ILS on runway 04)
    rnav_04 = Approach(
        identifier="R04",
        name="RNAV (GPS) RWY 04",
        airport_icao="KLGA",
        runway="04",
        approach_type=ApproachType.RNAV_GPS,
        final_approach_course=44.0,
        glideslope_angle=3.0,
        threshold_crossing_height=50,
        decision_altitude=None,  # Non-precision approach
        minimum_descent_altitude=580,  # MDA for LNAV
        visibility_minimum=1.0,  # Higher viz minimum for RNAV
        computer_code="R04",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="DEFNE",
                fix_position=Position3D(40.7000, -73.9500, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="MINKS",
                fix_position=Position3D(40.7333, -73.9167, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 2000
                ),
                intermediate_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="FRAKL",
                fix_position=Position3D(40.7500, -73.9000, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=4,
                leg_type=LegType.TF,
                fix_identifier="RW04",
                fix_position=Position3D(40.7739, -73.8758, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=44.0,
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 2000
                ),
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="LANNA",
                fix_position=Position3D(40.8333, -73.9000, 0),
            ),
        ],
    )
    approaches["R04"] = rnav_04

    return approaches


# =============================================================================
# TEB (Teterboro) Procedures - General Aviation / Business Aviation
# =============================================================================


def create_teb_sids() -> dict[str, SID]:
    """Create TEB departure procedures for corporate/GA traffic."""
    sids = {}

    # TETERBORO ONE departure
    teb1 = SID(
        identifier="TEB1",
        name="TETERBORO ONE",
        airport_icao="KTEB",
        computer_code="TEB1",
        transitions=[
            # Runway 01 transition
            ProcedureTransition(
                name="01",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=10.0,
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 500
                        ),
                    ),
                    ProcedureLeg(
                        sequence=2,
                        leg_type=LegType.TF,
                        fix_identifier="DANDY",
                        fix_position=Position3D(40.9000, -74.0500, 0),
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 2000
                        ),
                    ),
                ],
            ),
            # Runway 06 transition
            ProcedureTransition(
                name="06",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=60.0,
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 500
                        ),
                    ),
                ],
            ),
            # Runway 19 transition
            ProcedureTransition(
                name="19",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VA,
                        course=190.0,
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT, 500
                        ),
                    ),
                ],
            ),
            # Runway 24 transition
            ProcedureTransition(
                name="24",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VA,
                        course=240.0,
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT, 500
                        ),
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="WENTZ",
                fix_position=Position3D(40.9500, -74.0833, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 2000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="COATE",
                fix_position=Position3D(41.2833, -74.3667, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 4000
                ),
            ),
        ],
    )
    sids["TEB1"] = teb1

    # RUUDY TWO departure (south/west departures)
    ruudy2 = SID(
        identifier="RUUDY2",
        name="RUUDY TWO",
        airport_icao="KTEB",
        computer_code="RUUDY2",
        transitions=[
            ProcedureTransition(
                name="01",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=10.0,
                    ),
                ],
            ),
            ProcedureTransition(
                name="06",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=60.0,
                    ),
                ],
            ),
            ProcedureTransition(
                name="19",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VA,
                        course=190.0,
                    ),
                ],
            ),
            ProcedureTransition(
                name="24",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VA,
                        course=240.0,
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="RUUDY",
                fix_position=Position3D(40.7667, -74.1667, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 2000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="BIGGY",
                fix_position=Position3D(40.4667, -74.4333, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 5000
                ),
            ),
        ],
    )
    sids["RUUDY2"] = ruudy2

    return sids


def create_teb_stars() -> dict[str, STAR]:
    """Create TEB arrival procedures."""
    stars = {}

    # GAYEL THREE arrival (from south/west)
    gayel3 = STAR(
        identifier="GAYEL3",
        name="GAYEL THREE",
        airport_icao="KTEB",
        computer_code="GAYEL3",
        transitions=[
            # From southwest
            ProcedureTransition(
                name="GAYEL",
                transition_type="enroute",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.IF,
                        fix_identifier="GAYEL",
                        fix_position=Position3D(40.4500, -74.5000, 0),
                    ),
                    ProcedureLeg(
                        sequence=2,
                        leg_type=LegType.TF,
                        fix_identifier="RUUDY",
                        fix_position=Position3D(40.7667, -74.1667, 0),
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 6000
                        ),
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="TEBOR",
                fix_position=Position3D(40.8333, -74.1000, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 5000
                ),
                speed_constraint=SpeedConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 200
                ),
            ),
        ],
    )
    stars["GAYEL3"] = gayel3

    # PARKE TWO arrival (from north)
    parke2 = STAR(
        identifier="PARKE2",
        name="PARKE TWO",
        airport_icao="KTEB",
        computer_code="PARKE2",
        transitions=[
            # From north
            ProcedureTransition(
                name="PARKE",
                transition_type="enroute",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.IF,
                        fix_identifier="PARKE",
                        fix_position=Position3D(41.2000, -74.0000, 0),
                    ),
                ],
            ),
            # GREKI transition
            ProcedureTransition(
                name="GREKI",
                transition_type="enroute",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.IF,
                        fix_identifier="GREKI",
                        fix_position=Position3D(41.3333, -73.9500, 0),
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="WENTZ",
                fix_position=Position3D(40.9500, -74.0833, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 7000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="TEBOR",
                fix_position=Position3D(40.8333, -74.1000, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 4000
                ),
            ),
        ],
    )
    stars["PARKE2"] = parke2

    return stars


def create_teb_approaches() -> dict[str, Approach]:
    """Create TEB approach procedures - all RNAV (no ILS)."""
    approaches = {}

    # RNAV (GPS) RWY 01
    rnav_01 = Approach(
        identifier="R01",
        name="RNAV (GPS) RWY 01",
        airport_icao="KTEB",
        runway="01",
        approach_type=ApproachType.RNAV_GPS,
        final_approach_course=10.0,
        glideslope_angle=3.0,
        threshold_crossing_height=50,
        decision_altitude=None,
        minimum_descent_altitude=560,
        visibility_minimum=1.0,
        computer_code="R01",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="TEBOR",
                fix_position=Position3D(40.8333, -74.1000, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="JETTT",
                fix_position=Position3D(40.8167, -74.0833, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 2000
                ),
                intermediate_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="CEEDS",
                fix_position=Position3D(40.8300, -74.0667, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=4,
                leg_type=LegType.TF,
                fix_identifier="RW01",
                fix_position=Position3D(40.8401, -74.0638, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=10.0,
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 2000
                ),
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="WENTZ",
                fix_position=Position3D(40.9500, -74.0833, 0),
            ),
        ],
    )
    approaches["R01"] = rnav_01

    # RNAV (GPS) RWY 06
    rnav_06 = Approach(
        identifier="R06",
        name="RNAV (GPS) RWY 06",
        airport_icao="KTEB",
        runway="06",
        approach_type=ApproachType.RNAV_GPS,
        final_approach_course=60.0,
        glideslope_angle=3.0,
        threshold_crossing_height=50,
        decision_altitude=None,
        minimum_descent_altitude=580,
        visibility_minimum=1.0,
        computer_code="R06",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="RUUDY",
                fix_position=Position3D(40.7667, -74.1667, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="VINGS",
                fix_position=Position3D(40.8200, -74.1200, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 2000
                ),
                intermediate_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="GIMEE",
                fix_position=Position3D(40.8350, -74.0900, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=4,
                leg_type=LegType.TF,
                fix_identifier="RW06",
                fix_position=Position3D(40.8467, -74.0708, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=60.0,
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 2000
                ),
            ),
        ],
    )
    approaches["R06"] = rnav_06

    # RNAV (GPS) RWY 19
    rnav_19 = Approach(
        identifier="R19",
        name="RNAV (GPS) RWY 19",
        airport_icao="KTEB",
        runway="19",
        approach_type=ApproachType.RNAV_GPS,
        final_approach_course=190.0,
        glideslope_angle=3.0,
        threshold_crossing_height=50,
        decision_altitude=None,
        minimum_descent_altitude=540,
        visibility_minimum=1.0,
        computer_code="R19",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="WENTZ",
                fix_position=Position3D(40.9500, -74.0833, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="HAAYS",
                fix_position=Position3D(40.9000, -74.0700, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 2500
                ),
                intermediate_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="PALEO",
                fix_position=Position3D(40.8700, -74.0620, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=4,
                leg_type=LegType.TF,
                fix_identifier="RW19",
                fix_position=Position3D(40.8601, -74.0578, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=190.0,
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 2000
                ),
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="RUUDY",
                fix_position=Position3D(40.7667, -74.1667, 0),
            ),
        ],
    )
    approaches["R19"] = rnav_19

    # RNAV (GPS) RWY 24
    rnav_24 = Approach(
        identifier="R24",
        name="RNAV (GPS) RWY 24",
        airport_icao="KTEB",
        runway="24",
        approach_type=ApproachType.RNAV_GPS,
        final_approach_course=240.0,
        glideslope_angle=3.0,
        threshold_crossing_height=50,
        decision_altitude=None,
        minimum_descent_altitude=600,
        visibility_minimum=1.0,
        computer_code="R24",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="TEBOR",
                fix_position=Position3D(40.8333, -74.1000, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="BOSCO",
                fix_position=Position3D(40.8650, -74.0300, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 2500
                ),
                intermediate_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="PLADO",
                fix_position=Position3D(40.8600, -74.0400, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=4,
                leg_type=LegType.TF,
                fix_identifier="RW24",
                fix_position=Position3D(40.8535, -74.0508, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=240.0,
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 2000
                ),
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="WENTZ",
                fix_position=Position3D(40.9500, -74.0833, 0),
            ),
        ],
    )
    approaches["R24"] = rnav_24

    return approaches


# =============================================================================
# KHPN (Westchester County) Procedures - Corporate/Business Aviation
# =============================================================================


def create_hpn_sids() -> dict[str, SID]:
    """Create HPN departure procedures for corporate/business traffic."""
    sids = {}

    # WESTCHESTER ONE departure
    hpn1 = SID(
        identifier="HPN1",
        name="WESTCHESTER ONE",
        airport_icao="KHPN",
        computer_code="HPN1",
        transitions=[
            # Runway 16 transition
            ProcedureTransition(
                name="16",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=160.0,
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 1000
                        ),
                    ),
                    ProcedureLeg(
                        sequence=2,
                        leg_type=LegType.TF,
                        fix_identifier="HAAYS",
                        fix_position=Position3D(41.1167, -73.8333, 0),
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 2000
                        ),
                    ),
                ],
            ),
            # Runway 34 transition
            ProcedureTransition(
                name="34",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=340.0,
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 1000
                        ),
                    ),
                ],
            ),
            # Runway 11 transition
            ProcedureTransition(
                name="11",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=110.0,
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 1000
                        ),
                    ),
                ],
            ),
            # Runway 29 transition
            ProcedureTransition(
                name="29",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=290.0,
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 1000
                        ),
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="HAAYS",
                fix_position=Position3D(41.1167, -73.8333, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 3000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="GREKI",
                fix_position=Position3D(41.3333, -73.9500, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 5000
                ),
            ),
        ],
    )
    sids["HPN1"] = hpn1

    # CLOWD TWO departure (south/west)
    clowd2 = SID(
        identifier="CLOWD2",
        name="CLOWD TWO",
        airport_icao="KHPN",
        computer_code="CLOWD2",
        transitions=[
            ProcedureTransition(
                name="16",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=160.0,
                    ),
                ],
            ),
            ProcedureTransition(
                name="34",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=340.0,
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="CLOWD",
                fix_position=Position3D(40.9500, -73.8000, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 2000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="LANNA",
                fix_position=Position3D(40.8333, -73.9000, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 4000
                ),
            ),
        ],
    )
    sids["CLOWD2"] = clowd2

    return sids


def create_hpn_stars() -> dict[str, STAR]:
    """Create HPN arrival procedures."""
    stars = {}

    # DANBY THREE arrival (from south)
    danby3 = STAR(
        identifier="DANBY3",
        name="DANBY THREE",
        airport_icao="KHPN",
        computer_code="DANBY3",
        transitions=[
            ProcedureTransition(
                name="DANBY",
                transition_type="enroute",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.IF,
                        fix_identifier="DANBY",
                        fix_position=Position3D(40.8500, -73.7000, 0),
                    ),
                    ProcedureLeg(
                        sequence=2,
                        leg_type=LegType.TF,
                        fix_identifier="VALRE",
                        fix_position=Position3D(40.9500, -73.7500, 0),
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 4000
                        ),
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="HPNER",
                fix_position=Position3D(41.0333, -73.7333, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 4000
                ),
                speed_constraint=SpeedConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 200
                ),
            ),
        ],
    )
    stars["DANBY3"] = danby3

    # JUDDS TWO arrival (from north)
    judds2 = STAR(
        identifier="JUDDS2",
        name="JUDDS TWO",
        airport_icao="KHPN",
        computer_code="JUDDS2",
        transitions=[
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
                fix_identifier="KORRY",
                fix_position=Position3D(41.3500, -73.8500, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 6000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="HPNER",
                fix_position=Position3D(41.0333, -73.7333, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 3000
                ),
            ),
        ],
    )
    stars["JUDDS2"] = judds2

    return stars


def create_hpn_approaches() -> dict[str, Approach]:
    """Create HPN approach procedures."""
    approaches = {}

    # ILS RWY 16 (only ILS at HPN)
    ils_16 = Approach(
        identifier="I16",
        name="ILS RWY 16",
        airport_icao="KHPN",
        runway="16",
        approach_type=ApproachType.ILS,
        final_approach_course=160.0,
        glideslope_angle=3.0,
        threshold_crossing_height=55,
        decision_altitude=639,  # 200ft AGL + 439ft elevation
        visibility_minimum=0.5,
        computer_code="I16",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="HPNER",
                fix_position=Position3D(41.0333, -73.7333, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="COPLY",
                fix_position=Position3D(41.1167, -73.6833, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 2500
                ),
                intermediate_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="DREEM",
                fix_position=Position3D(41.0900, -73.7000, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=4,
                leg_type=LegType.TF,
                fix_identifier="RW16",
                fix_position=Position3D(41.0570, -73.7127, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=160.0,
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 2000
                ),
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="HAAYS",
                fix_position=Position3D(41.1167, -73.8333, 0),
            ),
        ],
    )
    approaches["I16"] = ils_16

    # RNAV (GPS) RWY 34
    rnav_34 = Approach(
        identifier="R34",
        name="RNAV (GPS) RWY 34",
        airport_icao="KHPN",
        runway="34",
        approach_type=ApproachType.RNAV_GPS,
        final_approach_course=340.0,
        glideslope_angle=3.0,
        threshold_crossing_height=50,
        decision_altitude=None,
        minimum_descent_altitude=980,
        visibility_minimum=1.0,
        computer_code="R34",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="CLOWD",
                fix_position=Position3D(40.9500, -73.8000, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="YANNI",
                fix_position=Position3D(41.0167, -73.7500, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 2500
                ),
                intermediate_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="BUZRD",
                fix_position=Position3D(41.0400, -73.7200, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=4,
                leg_type=LegType.TF,
                fix_identifier="RW34",
                fix_position=Position3D(41.0770, -73.7025, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=340.0,
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 2000
                ),
            ),
        ],
    )
    approaches["R34"] = rnav_34

    return approaches


# =============================================================================
# KFRG (Republic Airport - Farmingdale) Procedures - GA/Flight Training
# =============================================================================


def create_frg_sids() -> dict[str, SID]:
    """Create FRG departure procedures."""
    sids = {}

    # REPUBLIC ONE departure
    frg1 = SID(
        identifier="FRG1",
        name="REPUBLIC ONE",
        airport_icao="KFRG",
        computer_code="FRG1",
        transitions=[
            # Runway 01 transition
            ProcedureTransition(
                name="01",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=10.0,
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 500
                        ),
                    ),
                ],
            ),
            # Runway 14 transition
            ProcedureTransition(
                name="14",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=140.0,
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 500
                        ),
                    ),
                ],
            ),
            # Runway 19 transition
            ProcedureTransition(
                name="19",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VA,
                        course=190.0,
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT, 500
                        ),
                    ),
                ],
            ),
            # Runway 32 transition
            ProcedureTransition(
                name="32",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VA,
                        course=320.0,
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT, 500
                        ),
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
                    AltitudeConstraintType.AT_OR_ABOVE, 2000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="MERIT",
                fix_position=Position3D(40.5894, -73.3064, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 4000
                ),
            ),
        ],
    )
    sids["FRG1"] = frg1

    return sids


def create_frg_stars() -> dict[str, STAR]:
    """Create FRG arrival procedures."""
    stars = {}

    # DIXIE THREE arrival (from south/west)
    dixie3 = STAR(
        identifier="DIXIE3",
        name="DIXIE THREE",
        airport_icao="KFRG",
        computer_code="DIXIE3",
        transitions=[
            ProcedureTransition(
                name="DIXIE",
                transition_type="enroute",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.IF,
                        fix_identifier="DIXIE",
                        fix_position=Position3D(40.5000, -73.6000, 0),
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="FRGER",
                fix_position=Position3D(40.6833, -73.4500, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 4000
                ),
                speed_constraint=SpeedConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 200
                ),
            ),
        ],
    )
    stars["DIXIE3"] = dixie3

    # SHIPP TWO arrival (from east)
    shipp2 = STAR(
        identifier="SHIPP2",
        name="SHIPP TWO",
        airport_icao="KFRG",
        computer_code="SHIPP2",
        transitions=[
            ProcedureTransition(
                name="SHIPP",
                transition_type="enroute",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.IF,
                        fix_identifier="SHIPP",
                        fix_position=Position3D(40.8000, -73.2000, 0),
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="LONGI",
                fix_position=Position3D(40.7667, -73.3333, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 5000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="FRGER",
                fix_position=Position3D(40.6833, -73.4500, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 3000
                ),
            ),
        ],
    )
    stars["SHIPP2"] = shipp2

    return stars


def create_frg_approaches() -> dict[str, Approach]:
    """Create FRG approach procedures."""
    approaches = {}

    # ILS RWY 14
    ils_14 = Approach(
        identifier="I14",
        name="ILS RWY 14",
        airport_icao="KFRG",
        runway="14",
        approach_type=ApproachType.ILS,
        final_approach_course=140.0,
        glideslope_angle=3.0,
        threshold_crossing_height=50,
        decision_altitude=282,  # 200ft AGL + 82ft elevation
        visibility_minimum=0.5,
        computer_code="I14",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="FRGER",
                fix_position=Position3D(40.6833, -73.4500, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="BSTER",
                fix_position=Position3D(40.7667, -73.4667, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 2000
                ),
                intermediate_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="PULLY",
                fix_position=Position3D(40.7500, -73.4333, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=4,
                leg_type=LegType.TF,
                fix_identifier="RW14",
                fix_position=Position3D(40.7208, -73.4048, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=140.0,
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 1000
                ),
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="HAPIE",
                fix_position=Position3D(40.5333, -73.6167, 0),
            ),
        ],
    )
    approaches["I14"] = ils_14

    # RNAV (GPS) RWY 01
    rnav_01 = Approach(
        identifier="R01",
        name="RNAV (GPS) RWY 01",
        airport_icao="KFRG",
        runway="01",
        approach_type=ApproachType.RNAV_GPS,
        final_approach_course=10.0,
        glideslope_angle=3.0,
        threshold_crossing_height=50,
        decision_altitude=None,
        minimum_descent_altitude=480,
        visibility_minimum=1.0,
        computer_code="R01",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="DIXIE",
                fix_position=Position3D(40.5000, -73.6000, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="WADER",
                fix_position=Position3D(40.6500, -73.4500, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 2000
                ),
                intermediate_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="FINDR",
                fix_position=Position3D(40.7000, -73.4200, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=4,
                leg_type=LegType.TF,
                fix_identifier="RW01",
                fix_position=Position3D(40.7388, -73.4093, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=10.0,
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 1000
                ),
            ),
        ],
    )
    approaches["R01"] = rnav_01

    return approaches


# =============================================================================
# KCDW (Essex County/Caldwell) Procedures - GA Airport
# =============================================================================


def create_cdw_sids() -> dict[str, SID]:
    """Create CDW departure procedures."""
    sids = {}

    # CALDWELL ONE departure
    cdw1 = SID(
        identifier="CDW1",
        name="CALDWELL ONE",
        airport_icao="KCDW",
        computer_code="CDW1",
        transitions=[
            # Runway 04 transition
            ProcedureTransition(
                name="04",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=44.0,
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 600
                        ),
                    ),
                ],
            ),
            # Runway 22 transition
            ProcedureTransition(
                name="22",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VA,
                        course=224.0,
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT, 600
                        ),
                    ),
                ],
            ),
            # Runway 10 transition
            ProcedureTransition(
                name="10",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=100.0,
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 600
                        ),
                    ),
                ],
            ),
            # Runway 28 transition
            ProcedureTransition(
                name="28",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VA,
                        course=280.0,
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT, 600
                        ),
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="COATE",
                fix_position=Position3D(41.2833, -74.3667, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 3000
                ),
            ),
        ],
    )
    sids["CDW1"] = cdw1

    # ESSEX TWO departure (south/east)
    essex2 = SID(
        identifier="ESSEX2",
        name="ESSEX TWO",
        airport_icao="KCDW",
        computer_code="ESSEX2",
        transitions=[
            ProcedureTransition(
                name="04",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=44.0,
                    ),
                ],
            ),
            ProcedureTransition(
                name="22",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VA,
                        course=224.0,
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="WENTZ",
                fix_position=Position3D(40.9500, -74.0833, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 2500
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="LANNA",
                fix_position=Position3D(40.8333, -73.9000, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 4000
                ),
            ),
        ],
    )
    sids["ESSEX2"] = essex2

    return sids


def create_cdw_stars() -> dict[str, STAR]:
    """Create CDW arrival procedures."""
    stars = {}

    # COATE TWO arrival (from north/west)
    coate2 = STAR(
        identifier="COATE2",
        name="COATE TWO",
        airport_icao="KCDW",
        computer_code="COATE2",
        transitions=[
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
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="MORRS",
                fix_position=Position3D(41.0000, -74.3000, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 5000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="CDWER",
                fix_position=Position3D(40.9000, -74.2833, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 3000
                ),
                speed_constraint=SpeedConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 180
                ),
            ),
        ],
    )
    stars["COATE2"] = coate2

    # WENTZ TWO arrival (from east)
    wentz2 = STAR(
        identifier="WENTZ2",
        name="WENTZ TWO",
        airport_icao="KCDW",
        computer_code="WENTZ2",
        transitions=[
            ProcedureTransition(
                name="WENTZ",
                transition_type="enroute",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.IF,
                        fix_identifier="WENTZ",
                        fix_position=Position3D(40.9500, -74.0833, 0),
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="CDWER",
                fix_position=Position3D(40.9000, -74.2833, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 4000
                ),
                speed_constraint=SpeedConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 180
                ),
            ),
        ],
    )
    stars["WENTZ2"] = wentz2

    return stars


def create_cdw_approaches() -> dict[str, Approach]:
    """Create CDW approach procedures - all RNAV (no ILS)."""
    approaches = {}

    # RNAV (GPS) RWY 04
    rnav_04 = Approach(
        identifier="R04",
        name="RNAV (GPS) RWY 04",
        airport_icao="KCDW",
        runway="04",
        approach_type=ApproachType.RNAV_GPS,
        final_approach_course=44.0,
        glideslope_angle=3.0,
        threshold_crossing_height=50,
        decision_altitude=None,
        minimum_descent_altitude=620,
        visibility_minimum=1.0,
        computer_code="R04",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="CDWER",
                fix_position=Position3D(40.9000, -74.2833, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="SKUNK",
                fix_position=Position3D(40.8500, -74.3167, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 2000
                ),
                intermediate_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="BADGR",
                fix_position=Position3D(40.8600, -74.3000, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=4,
                leg_type=LegType.TF,
                fix_identifier="RW04",
                fix_position=Position3D(40.8822, -74.2734, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=44.0,
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 1500
                ),
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="COATE",
                fix_position=Position3D(41.2833, -74.3667, 0),
            ),
        ],
    )
    approaches["R04"] = rnav_04

    # RNAV (GPS) RWY 22
    rnav_22 = Approach(
        identifier="R22",
        name="RNAV (GPS) RWY 22",
        airport_icao="KCDW",
        runway="22",
        approach_type=ApproachType.RNAV_GPS,
        final_approach_course=224.0,
        glideslope_angle=3.0,
        threshold_crossing_height=50,
        decision_altitude=None,
        minimum_descent_altitude=600,
        visibility_minimum=1.0,
        computer_code="R22",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="WENTZ",
                fix_position=Position3D(40.9500, -74.0833, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="CDWER",
                fix_position=Position3D(40.9000, -74.2833, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 2500
                ),
                intermediate_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="RACCN",
                fix_position=Position3D(40.8900, -74.2700, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=4,
                leg_type=LegType.TF,
                fix_identifier="RW22",
                fix_position=Position3D(40.8682, -74.2894, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=224.0,
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 1500
                ),
            ),
        ],
    )
    approaches["R22"] = rnav_22

    return approaches
