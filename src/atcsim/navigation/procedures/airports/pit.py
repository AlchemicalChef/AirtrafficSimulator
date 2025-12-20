"""KPIT (Pittsburgh International) Procedures."""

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


def create_pit_sids() -> dict[str, SID]:
    """Create Pittsburgh International departure procedures."""
    sids = {}

    # CLMBS FOUR departure (southwest to CMH)
    clmbs4 = SID(
        identifier="CLMBS4",
        name="CLMBS FOUR",
        airport_icao="KPIT",
        computer_code="CLMBS4",
        transitions=[
            ProcedureTransition(
                name="28L",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=278.0,
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 500
                        ),
                    ),
                    ProcedureLeg(
                        sequence=2,
                        leg_type=LegType.TF,
                        fix_identifier="MONRV",
                        fix_position=Position3D(40.4500, -80.2833, 0),
                    ),
                ],
            ),
            ProcedureTransition(
                name="28R",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=278.0,
                    ),
                ],
            ),
            ProcedureTransition(
                name="28C",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=278.0,
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="PTSBG",
                fix_position=Position3D(40.4500, -80.1667, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 4000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="STUBY",
                fix_position=Position3D(40.3500, -80.5000, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 6000
                ),
            ),
            ProcedureLeg(
                sequence=12,
                leg_type=LegType.TF,
                fix_identifier="CLMBS",
                fix_position=Position3D(40.0833, -82.5000, 0),
            ),
        ],
    )
    sids["CLMBS4"] = clmbs4

    # KEESR THREE departure (northeast to PHL/N90)
    keesr3 = SID(
        identifier="KEESR3",
        name="KEESR THREE",
        airport_icao="KPIT",
        computer_code="KEESR3",
        transitions=[
            ProcedureTransition(
                name="10L",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VA,
                        course=98.0,
                    ),
                ],
            ),
            ProcedureTransition(
                name="10R",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VA,
                        course=98.0,
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="ROBNN",
                fix_position=Position3D(40.4833, -80.0167, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 5000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="KEESR",
                fix_position=Position3D(40.5500, -79.7500, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 8000
                ),
            ),
        ],
    )
    sids["KEESR3"] = keesr3

    # ZAAPA TWO departure (north to CLE)
    zaapa2 = SID(
        identifier="ZAAPA2",
        name="ZAAPA TWO",
        airport_icao="KPIT",
        computer_code="ZAAPA2",
        transitions=[
            ProcedureTransition(
                name="28L",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=278.0,
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="STELN",
                fix_position=Position3D(40.5333, -80.0500, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 4000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="NECSV",
                fix_position=Position3D(40.7333, -80.0000, 0),
            ),
            ProcedureLeg(
                sequence=12,
                leg_type=LegType.TF,
                fix_identifier="ZAAPA",
                fix_position=Position3D(40.8833, -80.0000, 0),
            ),
        ],
    )
    sids["ZAAPA2"] = zaapa2

    # BUNTS THREE departure (southeast to PHL/ZDC)
    bunts3 = SID(
        identifier="BUNTS3",
        name="BUNTS THREE",
        airport_icao="KPIT",
        computer_code="BUNTS3",
        transitions=[
            ProcedureTransition(
                name="10L",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VA,
                        course=98.0,
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="JPSTR",
                fix_position=Position3D(40.4333, -79.9500, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 5000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="BUNTS",
                fix_position=Position3D(40.3333, -79.5000, 0),
            ),
        ],
    )
    sids["BUNTS3"] = bunts3

    # MOONY ONE departure (north via Youngstown)
    moony1 = SID(
        identifier="MOONY1",
        name="MOONY ONE",
        airport_icao="KPIT",
        computer_code="MOONY1",
        transitions=[
            ProcedureTransition(
                name="28L",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=278.0,
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="AMBRG",
                fix_position=Position3D(40.6000, -80.0333, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 5000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="MOONY",
                fix_position=Position3D(40.8000, -80.0500, 0),
            ),
        ],
    )
    sids["MOONY1"] = moony1

    return sids


def create_pit_stars() -> dict[str, STAR]:
    """Create Pittsburgh International arrival procedures."""
    stars = {}

    # KEESR FOUR arrival (from east/PHL)
    keesr4 = STAR(
        identifier="KEESR4",
        name="KEESR FOUR",
        airport_icao="KPIT",
        computer_code="KEESR4",
        transitions=[
            ProcedureTransition(
                name="JST",
                transition_type="enroute",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.IF,
                        fix_identifier="JST",
                        fix_position=Position3D(40.3164, -78.8333, 0),
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="KEESR",
                fix_position=Position3D(40.5500, -79.7500, 0),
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
                fix_identifier="TRYNA",
                fix_position=Position3D(40.5333, -79.8333, 0),
            ),
            ProcedureLeg(
                sequence=12,
                leg_type=LegType.TF,
                fix_identifier="GRENV",
                fix_position=Position3D(40.5000, -79.9167, 0),
            ),
            ProcedureLeg(
                sequence=13,
                leg_type=LegType.TF,
                fix_identifier="LEMYN",
                fix_position=Position3D(40.4667, -80.0000, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 6000
                ),
            ),
        ],
    )
    stars["KEESR4"] = keesr4

    # STUBY FOUR arrival (from southwest/CMH)
    stuby4 = STAR(
        identifier="STUBY4",
        name="STUBY FOUR",
        airport_icao="KPIT",
        computer_code="STUBY4",
        transitions=[
            ProcedureTransition(
                name="ZZV",
                transition_type="enroute",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.IF,
                        fix_identifier="ZZV",
                        fix_position=Position3D(39.9436, -81.8919, 0),
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="STUBY",
                fix_position=Position3D(40.3500, -80.5000, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 10000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="CLMBS",
                fix_position=Position3D(40.4000, -80.4500, 0),
            ),
            ProcedureLeg(
                sequence=12,
                leg_type=LegType.TF,
                fix_identifier="CRNGE",
                fix_position=Position3D(40.4500, -80.3167, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 5000
                ),
            ),
        ],
    )
    stars["STUBY4"] = stuby4

    # ZAAPA THREE arrival (from north/CLE)
    zaapa3 = STAR(
        identifier="ZAAPA3",
        name="ZAAPA THREE",
        airport_icao="KPIT",
        computer_code="ZAAPA3",
        transitions=[
            ProcedureTransition(
                name="YNG",
                transition_type="enroute",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.IF,
                        fix_identifier="YNG",
                        fix_position=Position3D(41.2608, -80.6781, 0),
                    ),
                ],
            ),
            ProcedureTransition(
                name="MOONY",
                transition_type="enroute",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.IF,
                        fix_identifier="MOONY",
                        fix_position=Position3D(40.8000, -80.0500, 0),
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="ZAAPA",
                fix_position=Position3D(40.8833, -80.0000, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 11000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="BEAVR",
                fix_position=Position3D(40.7333, -80.0833, 0),
            ),
            ProcedureLeg(
                sequence=12,
                leg_type=LegType.TF,
                fix_identifier="CORAO",
                fix_position=Position3D(40.6667, -80.1167, 0),
            ),
            ProcedureLeg(
                sequence=13,
                leg_type=LegType.TF,
                fix_identifier="ALQPN",
                fix_position=Position3D(40.6000, -80.1500, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 6000
                ),
            ),
        ],
    )
    stars["ZAAPA3"] = zaapa3

    # BUNTS THREE arrival (from southeast/PHL)
    bunts3 = STAR(
        identifier="BUNTS3",
        name="BUNTS THREE",
        airport_icao="KPIT",
        computer_code="BUNTS3",
        transitions=[
            ProcedureTransition(
                name="MGW",
                transition_type="enroute",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.IF,
                        fix_identifier="MGW",
                        fix_position=Position3D(39.6428, -79.9161, 0),
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="BUNTS",
                fix_position=Position3D(40.3333, -79.5000, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 10000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="CONLL",
                fix_position=Position3D(40.3667, -79.5833, 0),
            ),
            ProcedureLeg(
                sequence=12,
                leg_type=LegType.TF,
                fix_identifier="GRNSB",
                fix_position=Position3D(40.3833, -79.6667, 0),
            ),
            ProcedureLeg(
                sequence=13,
                leg_type=LegType.TF,
                fix_identifier="SQIRL",
                fix_position=Position3D(40.4167, -79.8333, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 5000
                ),
            ),
        ],
    )
    stars["BUNTS3"] = bunts3

    return stars


def create_pit_approaches() -> dict[str, Approach]:
    """Create Pittsburgh International approach procedures."""
    approaches = {}

    # ILS RWY 28L
    ils_28l = Approach(
        identifier="I28L",
        name="ILS RWY 28L",
        airport_icao="KPIT",
        runway="28L",
        approach_type=ApproachType.ILS,
        final_approach_course=277.0,
        glideslope_angle=3.0,
        threshold_crossing_height=54,
        decision_altitude=1320,
        visibility_minimum=0.5,
        computer_code="I28L",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="MCKAN",
                fix_position=Position3D(40.4833, -80.1500, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="PITRF",
                fix_position=Position3D(40.4333, -80.2167, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 3000
                ),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="RW28L",
                fix_position=Position3D(40.4917, -80.2328, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=277.0,
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 2000
                ),
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="PITHL",
                fix_position=Position3D(40.5500, -80.3000, 0),
            ),
        ],
    )
    approaches["I28L"] = ils_28l

    # ILS RWY 28R
    ils_28r = Approach(
        identifier="I28R",
        name="ILS RWY 28R",
        airport_icao="KPIT",
        runway="28R",
        approach_type=ApproachType.ILS,
        final_approach_course=277.0,
        glideslope_angle=3.0,
        threshold_crossing_height=52,
        decision_altitude=1320,
        visibility_minimum=0.5,
        computer_code="I28R",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="BRDWN",
                fix_position=Position3D(40.5000, -80.1667, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="PITRR",
                fix_position=Position3D(40.4500, -80.2333, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="RW28R",
                fix_position=Position3D(40.4917, -80.2328, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=277.0,
            ),
        ],
    )
    approaches["I28R"] = ils_28r

    # ILS RWY 28C
    ils_28c = Approach(
        identifier="I28C",
        name="ILS RWY 28C",
        airport_icao="KPIT",
        runway="28C",
        approach_type=ApproachType.ILS,
        final_approach_course=277.0,
        glideslope_angle=3.0,
        threshold_crossing_height=53,
        decision_altitude=1320,
        visibility_minimum=0.5,
        computer_code="I28C",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="CRFTN",
                fix_position=Position3D(40.4333, -80.1000, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="PITLF",
                fix_position=Position3D(40.4833, -80.1833, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="RW28C",
                fix_position=Position3D(40.4917, -80.2328, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=277.0,
            ),
        ],
    )
    approaches["I28C"] = ils_28c

    # ILS RWY 10L
    ils_10l = Approach(
        identifier="I10L",
        name="ILS RWY 10L",
        airport_icao="KPIT",
        runway="10L",
        approach_type=ApproachType.ILS,
        final_approach_course=97.0,
        glideslope_angle=3.0,
        threshold_crossing_height=52,
        decision_altitude=1320,
        visibility_minimum=0.5,
        computer_code="I10L",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="MONRV",
                fix_position=Position3D(40.4500, -80.2833, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="PYLNN",
                fix_position=Position3D(40.4333, -80.0833, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="RW10L",
                fix_position=Position3D(40.4917, -80.2328, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=97.0,
            ),
        ],
    )
    approaches["I10L"] = ils_10l

    # ILS RWY 10R
    ils_10r = Approach(
        identifier="I10R",
        name="ILS RWY 10R",
        airport_icao="KPIT",
        runway="10R",
        approach_type=ApproachType.ILS,
        final_approach_course=97.0,
        glideslope_angle=3.0,
        threshold_crossing_height=54,
        decision_altitude=1320,
        visibility_minimum=0.5,
        computer_code="I10R",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="MONCR",
                fix_position=Position3D(40.5000, -80.4000, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="PYRNR",
                fix_position=Position3D(40.4500, -80.0667, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="RW10R",
                fix_position=Position3D(40.4917, -80.2328, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=97.0,
            ),
        ],
    )
    approaches["I10R"] = ils_10r

    # RNAV (GPS) RWY 28L
    rnav_28l = Approach(
        identifier="R28L",
        name="RNAV (GPS) RWY 28L",
        airport_icao="KPIT",
        runway="28L",
        approach_type=ApproachType.RNAV_GPS,
        final_approach_course=277.0,
        glideslope_angle=3.0,
        threshold_crossing_height=54,
        decision_altitude=1420,
        visibility_minimum=1.0,
        computer_code="R28L",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="JEANO",
                fix_position=Position3D(40.4333, -80.0833, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="MCKAN",
                fix_position=Position3D(40.4833, -80.1500, 0),
                intermediate_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="PITRF",
                fix_position=Position3D(40.4333, -80.2167, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=4,
                leg_type=LegType.TF,
                fix_identifier="RW28L",
                fix_position=Position3D(40.4917, -80.2328, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=277.0,
            ),
        ],
    )
    approaches["R28L"] = rnav_28l

    return approaches
