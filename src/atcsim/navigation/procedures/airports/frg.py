"""FRG (Republic Airport - Farmingdale) Procedures - GA/Flight Training."""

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
