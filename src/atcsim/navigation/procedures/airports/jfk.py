"""JFK (John F. Kennedy International) Procedures."""

from atcsim.entities.aircraft import Position3D
from atcsim.entities.flight_plan import (
    AltitudeConstraint,
    AltitudeConstraintType,
    SpeedConstraint,
    LegType,
)
from atcsim.navigation.procedures.core import (
    SID,
    STAR,
    Approach,
    ApproachType,
    ProcedureLeg,
    ProcedureTransition,
)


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
