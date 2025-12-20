"""CDW (Essex County/Caldwell Airport) Procedures - GA Airport."""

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
