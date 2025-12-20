"""KBUF (Buffalo Niagara International) Procedures."""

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


def create_buf_sids() -> dict[str, SID]:
    """Create Buffalo Niagara departure procedures."""
    sids = {}

    # DUNKS THREE departure (southwest to CLE)
    dunks3 = SID(
        identifier="DUNKS3",
        name="DUNKS THREE",
        airport_icao="KBUF",
        computer_code="DUNKS3",
        transitions=[
            ProcedureTransition(
                name="23",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=230.0,
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 500
                        ),
                    ),
                ],
            ),
            ProcedureTransition(
                name="32",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=320.0,
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="HAMRG",
                fix_position=Position3D(42.7167, -78.8333, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 4000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="RAYNR",
                fix_position=Position3D(42.6000, -79.3000, 0),
            ),
            ProcedureLeg(
                sequence=12,
                leg_type=LegType.TF,
                fix_identifier="DUNKS",
                fix_position=Position3D(43.0000, -78.5000, 0),
            ),
        ],
    )
    sids["DUNKS3"] = dunks3

    # STENT TWO departure (east to N90/Syracuse)
    stent2 = SID(
        identifier="STENT2",
        name="STENT TWO",
        airport_icao="KBUF",
        computer_code="STENT2",
        transitions=[
            ProcedureTransition(
                name="5",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VA,
                        course=50.0,
                    ),
                ],
            ),
            ProcedureTransition(
                name="14",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VA,
                        course=140.0,
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="DEPEW",
                fix_position=Position3D(42.9000, -78.6833, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 4000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="BTVIAN",
                fix_position=Position3D(42.9333, -78.4167, 0),
            ),
            ProcedureLeg(
                sequence=12,
                leg_type=LegType.TF,
                fix_identifier="STENT",
                fix_position=Position3D(43.2000, -77.5000, 0),
            ),
        ],
    )
    sids["STENT2"] = stent2

    # LENDY THREE departure (south to N90)
    lendy3 = SID(
        identifier="LENDY3",
        name="LENDY THREE",
        airport_icao="KBUF",
        computer_code="LENDY3",
        transitions=[
            ProcedureTransition(
                name="23",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=230.0,
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="EBENY",
                fix_position=Position3D(42.7500, -78.6500, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 4000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="CATAR",
                fix_position=Position3D(42.6167, -78.5167, 0),
            ),
            ProcedureLeg(
                sequence=12,
                leg_type=LegType.TF,
                fix_identifier="LENDY",
                fix_position=Position3D(42.5000, -78.0000, 0),
            ),
        ],
    )
    sids["LENDY3"] = lendy3

    # NIGRA TWO departure (north to Toronto)
    nigra2 = SID(
        identifier="NIGRA2",
        name="NIGRA TWO",
        airport_icao="KBUF",
        computer_code="NIGRA2",
        transitions=[
            ProcedureTransition(
                name="5",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VA,
                        course=50.0,
                    ),
                ],
            ),
            ProcedureTransition(
                name="32",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=320.0,
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="CHEKW",
                fix_position=Position3D(42.9167, -78.7333, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 4000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="LEWST",
                fix_position=Position3D(43.0000, -79.0000, 0),
            ),
            ProcedureLeg(
                sequence=12,
                leg_type=LegType.TF,
                fix_identifier="NIGRA",
                fix_position=Position3D(43.1667, -79.0500, 0),
            ),
        ],
    )
    sids["NIGRA2"] = nigra2

    return sids


def create_buf_stars() -> dict[str, STAR]:
    """Create Buffalo Niagara arrival procedures."""
    stars = {}

    # DUNKS FOUR arrival (from southwest/CLE)
    dunks4 = STAR(
        identifier="DUNKS4",
        name="DUNKS FOUR",
        airport_icao="KBUF",
        computer_code="DUNKS4",
        transitions=[
            ProcedureTransition(
                name="ERI",
                transition_type="enroute",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.IF,
                        fix_identifier="ERI",
                        fix_position=Position3D(42.0833, -80.1767, 0),
                    ),
                ],
            ),
            ProcedureTransition(
                name="RAYNR",
                transition_type="enroute",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.IF,
                        fix_identifier="RAYNR",
                        fix_position=Position3D(42.6000, -79.3000, 0),
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="DUNKS",
                fix_position=Position3D(43.0000, -78.5000, 0),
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
                fix_identifier="LOCKS",
                fix_position=Position3D(42.9500, -78.5500, 0),
            ),
            ProcedureLeg(
                sequence=12,
                leg_type=LegType.TF,
                fix_identifier="NGARA",
                fix_position=Position3D(42.9000, -78.6000, 0),
            ),
            ProcedureLeg(
                sequence=13,
                leg_type=LegType.TF,
                fix_identifier="TONWD",
                fix_position=Position3D(42.8000, -78.7000, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 5000
                ),
            ),
        ],
    )
    stars["DUNKS4"] = dunks4

    # STENT THREE arrival (from east/N90/Syracuse)
    stent3 = STAR(
        identifier="STENT3",
        name="STENT THREE",
        airport_icao="KBUF",
        computer_code="STENT3",
        transitions=[
            ProcedureTransition(
                name="ROC",
                transition_type="enroute",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.IF,
                        fix_identifier="ROC",
                        fix_position=Position3D(43.1189, -77.6724, 0),
                    ),
                ],
            ),
            ProcedureTransition(
                name="SYR",
                transition_type="enroute",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.IF,
                        fix_identifier="SYR",
                        fix_position=Position3D(43.1608, -76.1994, 0),
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="STENT",
                fix_position=Position3D(43.2000, -77.5000, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 11000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="RCHST",
                fix_position=Position3D(43.1667, -77.6000, 0),
            ),
            ProcedureLeg(
                sequence=12,
                leg_type=LegType.TF,
                fix_identifier="BTVIA",
                fix_position=Position3D(43.0833, -77.8500, 0),
            ),
            ProcedureLeg(
                sequence=13,
                leg_type=LegType.TF,
                fix_identifier="ATRCA",
                fix_position=Position3D(42.9167, -78.3500, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 6000
                ),
            ),
        ],
    )
    stars["STENT3"] = stent3

    # LENDY THREE arrival (from south/N90)
    lendy3 = STAR(
        identifier="LENDY3",
        name="LENDY THREE",
        airport_icao="KBUF",
        computer_code="LENDY3",
        transitions=[
            ProcedureTransition(
                name="JHW",
                transition_type="enroute",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.IF,
                        fix_identifier="JHW",
                        fix_position=Position3D(42.1528, -79.2581, 0),
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="LENDY",
                fix_position=Position3D(42.5000, -78.0000, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 10000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="OLEAN",
                fix_position=Position3D(42.5500, -78.1000, 0),
            ),
            ProcedureLeg(
                sequence=12,
                leg_type=LegType.TF,
                fix_identifier="MACHK",
                fix_position=Position3D(42.6500, -78.5000, 0),
            ),
            ProcedureLeg(
                sequence=13,
                leg_type=LegType.TF,
                fix_identifier="LANCS",
                fix_position=Position3D(42.7000, -78.7000, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 5000
                ),
            ),
        ],
    )
    stars["LENDY3"] = lendy3

    return stars


def create_buf_approaches() -> dict[str, Approach]:
    """Create Buffalo Niagara approach procedures."""
    approaches = {}

    # ILS RWY 23
    ils_23 = Approach(
        identifier="I23",
        name="ILS RWY 23",
        airport_icao="KBUF",
        runway="23",
        approach_type=ApproachType.ILS,
        final_approach_course=228.0,
        glideslope_angle=3.0,
        threshold_crossing_height=53,
        decision_altitude=824,
        visibility_minimum=0.5,
        computer_code="I23",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="WILLM",
                fix_position=Position3D(42.9000, -78.8000, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="BUFAL",
                fix_position=Position3D(42.9333, -78.7333, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 2000
                ),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="RW23",
                fix_position=Position3D(42.9406, -78.7319, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=228.0,
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 2000
                ),
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="BUFHL",
                fix_position=Position3D(43.0333, -78.8500, 0),
            ),
        ],
    )
    approaches["I23"] = ils_23

    # ILS RWY 32
    ils_32 = Approach(
        identifier="I32",
        name="ILS RWY 32",
        airport_icao="KBUF",
        runway="32",
        approach_type=ApproachType.ILS,
        final_approach_course=320.0,
        glideslope_angle=3.0,
        threshold_crossing_height=55,
        decision_altitude=824,
        visibility_minimum=0.5,
        computer_code="I32",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="CHKTW",
                fix_position=Position3D(42.8667, -78.7667, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="KENMO",
                fix_position=Position3D(42.9167, -78.7500, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="RW32",
                fix_position=Position3D(42.9406, -78.7319, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=320.0,
            ),
        ],
    )
    approaches["I32"] = ils_32

    # ILS RWY 5
    ils_5 = Approach(
        identifier="I05",
        name="ILS RWY 5",
        airport_icao="KBUF",
        runway="5",
        approach_type=ApproachType.ILS,
        final_approach_course=48.0,
        glideslope_angle=3.0,
        threshold_crossing_height=52,
        decision_altitude=824,
        visibility_minimum=0.5,
        computer_code="I05",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="LANCS",
                fix_position=Position3D(42.7000, -78.7000, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="BUFRL",
                fix_position=Position3D(42.9500, -78.6667, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="RW05",
                fix_position=Position3D(42.9406, -78.7319, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=48.0,
            ),
        ],
    )
    approaches["I05"] = ils_5

    # ILS RWY 14
    ils_14 = Approach(
        identifier="I14",
        name="ILS RWY 14",
        airport_icao="KBUF",
        runway="14",
        approach_type=ApproachType.ILS,
        final_approach_course=140.0,
        glideslope_angle=3.0,
        threshold_crossing_height=54,
        decision_altitude=824,
        visibility_minimum=0.5,
        computer_code="I14",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="GRDNI",
                fix_position=Position3D(42.9833, -78.6833, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="BUFNW",
                fix_position=Position3D(42.9833, -78.7167, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="RW14",
                fix_position=Position3D(42.9406, -78.7319, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=140.0,
            ),
        ],
    )
    approaches["I14"] = ils_14

    # RNAV (GPS) RWY 23
    rnav_23 = Approach(
        identifier="R23",
        name="RNAV (GPS) RWY 23",
        airport_icao="KBUF",
        runway="23",
        approach_type=ApproachType.RNAV_GPS,
        final_approach_course=228.0,
        glideslope_angle=3.0,
        threshold_crossing_height=53,
        decision_altitude=924,
        visibility_minimum=1.0,
        computer_code="R23",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="TONWD",
                fix_position=Position3D(42.8000, -78.7000, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="AMHST",
                fix_position=Position3D(42.8500, -78.6500, 0),
                intermediate_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="BUFAL",
                fix_position=Position3D(42.9333, -78.7333, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=4,
                leg_type=LegType.TF,
                fix_identifier="RW23",
                fix_position=Position3D(42.9406, -78.7319, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=228.0,
            ),
        ],
    )
    approaches["R23"] = rnav_23

    # RNAV (GPS) RWY 5
    rnav_5 = Approach(
        identifier="R05",
        name="RNAV (GPS) RWY 5",
        airport_icao="KBUF",
        runway="5",
        approach_type=ApproachType.RNAV_GPS,
        final_approach_course=48.0,
        glideslope_angle=3.0,
        threshold_crossing_height=52,
        decision_altitude=924,
        visibility_minimum=1.0,
        computer_code="R05",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="EDEN",
                fix_position=Position3D(42.8000, -78.9500, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="AERON",
                fix_position=Position3D(42.9167, -78.6333, 0),
                intermediate_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="BUFRL",
                fix_position=Position3D(42.9500, -78.6667, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=4,
                leg_type=LegType.TF,
                fix_identifier="RW05",
                fix_position=Position3D(42.9406, -78.7319, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=48.0,
            ),
        ],
    )
    approaches["R05"] = rnav_5

    return approaches
