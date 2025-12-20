"""KCLE (Cleveland Hopkins International) Procedures."""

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


def create_cle_sids() -> dict[str, SID]:
    """Create Cleveland Hopkins departure procedures."""
    sids = {}

    # CAVVS THREE departure (eastbound)
    cavvs3 = SID(
        identifier="CAVVS3",
        name="CAVVS THREE",
        airport_icao="KCLE",
        computer_code="CAVVS3",
        transitions=[
            ProcedureTransition(
                name="24L",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=240.0,
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 500
                        ),
                    ),
                    ProcedureLeg(
                        sequence=2,
                        leg_type=LegType.TF,
                        fix_identifier="ADANE",
                        fix_position=Position3D(41.5333, -81.5833, 0),
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 2000
                        ),
                    ),
                ],
            ),
            ProcedureTransition(
                name="24R",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=240.0,
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 500
                        ),
                    ),
                    ProcedureLeg(
                        sequence=2,
                        leg_type=LegType.TF,
                        fix_identifier="ADANE",
                        fix_position=Position3D(41.5333, -81.5833, 0),
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 2000
                        ),
                    ),
                ],
            ),
            ProcedureTransition(
                name="6L",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VA,
                        course=60.0,
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 500
                        ),
                    ),
                    ProcedureLeg(
                        sequence=2,
                        leg_type=LegType.TF,
                        fix_identifier="GRDEN",
                        fix_position=Position3D(41.4833, -81.6167, 0),
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="CAVVS",
                fix_position=Position3D(41.5167, -81.2500, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 5000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="DRLLR",
                fix_position=Position3D(41.5500, -81.1667, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 7000
                ),
            ),
            ProcedureLeg(
                sequence=12,
                leg_type=LegType.TF,
                fix_identifier="HRMNY",
                fix_position=Position3D(41.5833, -81.0833, 0),
            ),
        ],
    )
    sids["CAVVS3"] = cavvs3

    # HATEE FOUR departure (southbound)
    hatee4 = SID(
        identifier="HATEE4",
        name="HATEE FOUR",
        airport_icao="KCLE",
        computer_code="HATEE4",
        transitions=[
            ProcedureTransition(
                name="24L",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=240.0,
                    ),
                ],
            ),
            ProcedureTransition(
                name="24R",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=240.0,
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="HATEE",
                fix_position=Position3D(41.3167, -81.7833, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 4000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="VIYYA",
                fix_position=Position3D(41.2500, -81.8167, 0),
            ),
            ProcedureLeg(
                sequence=12,
                leg_type=LegType.TF,
                fix_identifier="MOONY",
                fix_position=Position3D(41.2833, -81.3333, 0),
            ),
        ],
    )
    sids["HATEE4"] = hatee4

    # KAYLN FIVE departure (westbound to DTW)
    kayln5 = SID(
        identifier="KAYLN5",
        name="KAYLN FIVE",
        airport_icao="KCLE",
        computer_code="KAYLN5",
        transitions=[
            ProcedureTransition(
                name="24L",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=240.0,
                    ),
                    ProcedureLeg(
                        sequence=2,
                        leg_type=LegType.TF,
                        fix_identifier="LKWOD",
                        fix_position=Position3D(41.4833, -81.8000, 0),
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="KAYLN",
                fix_position=Position3D(41.5000, -82.0000, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 5000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="PISTN",
                fix_position=Position3D(41.4000, -82.0000, 0),
            ),
            ProcedureLeg(
                sequence=12,
                leg_type=LegType.TF,
                fix_identifier="HARWL",
                fix_position=Position3D(41.4333, -81.9167, 0),
            ),
        ],
    )
    sids["KAYLN5"] = kayln5

    # LANNS THREE departure (northbound)
    lanns3 = SID(
        identifier="LANNS3",
        name="LANNS THREE",
        airport_icao="KCLE",
        computer_code="LANNS3",
        transitions=[
            ProcedureTransition(
                name="6L",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VA,
                        course=60.0,
                    ),
                ],
            ),
            ProcedureTransition(
                name="6R",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VA,
                        course=60.0,
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="LANNS",
                fix_position=Position3D(41.7000, -81.8000, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 6000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="DUNKS",
                fix_position=Position3D(42.1000, -81.0000, 0),
            ),
        ],
    )
    sids["LANNS3"] = lanns3

    # BRWNZ TWO departure (downtown routing)
    brwnz2 = SID(
        identifier="BRWNZ2",
        name="BRWNZ TWO",
        airport_icao="KCLE",
        computer_code="BRWNZ2",
        transitions=[
            ProcedureTransition(
                name="24L",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=240.0,
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="BRWNZ",
                fix_position=Position3D(41.5234, -81.6892, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 4000
                ),
            ),
        ],
    )
    sids["BRWNZ2"] = brwnz2

    # ZAAPA ONE departure (northeast to BUF/N90)
    zaapa1 = SID(
        identifier="ZAAPA1",
        name="ZAAPA ONE",
        airport_icao="KCLE",
        computer_code="ZAAPA1",
        transitions=[
            ProcedureTransition(
                name="6L",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VA,
                        course=60.0,
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="ZAAPA",
                fix_position=Position3D(41.8833, -81.2500, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 8000
                ),
            ),
        ],
    )
    sids["ZAAPA1"] = zaapa1

    return sids


def create_cle_stars() -> dict[str, STAR]:
    """Create Cleveland Hopkins arrival procedures."""
    stars = {}

    # ZAAPA FOUR arrival (from east/BUF/N90)
    zaapa4 = STAR(
        identifier="ZAAPA4",
        name="ZAAPA FOUR",
        airport_icao="KCLE",
        computer_code="ZAAPA4",
        transitions=[
            ProcedureTransition(
                name="DUNKS",
                transition_type="enroute",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.IF,
                        fix_identifier="DUNKS",
                        fix_position=Position3D(42.1000, -81.0000, 0),
                    ),
                    ProcedureLeg(
                        sequence=2,
                        leg_type=LegType.TF,
                        fix_identifier="RAYNR",
                        fix_position=Position3D(42.0500, -81.2000, 0),
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 11000
                        ),
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="ZAAPA",
                fix_position=Position3D(41.8833, -81.2500, 0),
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
                fix_identifier="DRYER",
                fix_position=Position3D(41.8000, -81.3500, 0),
            ),
            ProcedureLeg(
                sequence=12,
                leg_type=LegType.TF,
                fix_identifier="SPRIW",
                fix_position=Position3D(41.7167, -81.4333, 0),
            ),
            ProcedureLeg(
                sequence=13,
                leg_type=LegType.TF,
                fix_identifier="JEBBY",
                fix_position=Position3D(41.6333, -81.5167, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 6000
                ),
            ),
        ],
    )
    stars["ZAAPA4"] = zaapa4

    # MOONY THREE arrival (from south/PIT)
    moony3 = STAR(
        identifier="MOONY3",
        name="MOONY THREE",
        airport_icao="KCLE",
        computer_code="MOONY3",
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
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="MOONY",
                fix_position=Position3D(41.2833, -81.3333, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 10000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="GANEY",
                fix_position=Position3D(41.3333, -81.3833, 0),
            ),
            ProcedureLeg(
                sequence=12,
                leg_type=LegType.TF,
                fix_identifier="FURGS",
                fix_position=Position3D(41.3833, -81.4500, 0),
            ),
            ProcedureLeg(
                sequence=13,
                leg_type=LegType.TF,
                fix_identifier="PABOB",
                fix_position=Position3D(41.4333, -81.5167, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 5000
                ),
            ),
        ],
    )
    stars["MOONY3"] = moony3

    # BOSCO FIVE arrival (from west/DTW)
    bosco5 = STAR(
        identifier="BOSCO5",
        name="BOSCO FIVE",
        airport_icao="KCLE",
        computer_code="BOSCO5",
        transitions=[
            ProcedureTransition(
                name="HARWL",
                transition_type="enroute",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.IF,
                        fix_identifier="HARWL",
                        fix_position=Position3D(41.4333, -81.9167, 0),
                    ),
                ],
            ),
            ProcedureTransition(
                name="PISTN",
                transition_type="enroute",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.IF,
                        fix_identifier="PISTN",
                        fix_position=Position3D(41.4000, -82.0000, 0),
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="BOSCO",
                fix_position=Position3D(41.3500, -82.0833, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 10000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="JMACK",
                fix_position=Position3D(41.4667, -81.8333, 0),
            ),
            ProcedureLeg(
                sequence=12,
                leg_type=LegType.TF,
                fix_identifier="WYNDE",
                fix_position=Position3D(41.5000, -81.7500, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 6000
                ),
            ),
        ],
    )
    stars["BOSCO5"] = bosco5

    # BRWNZ FOUR arrival (downtown routing)
    brwnz4 = STAR(
        identifier="BRWNZ4",
        name="BRWNZ FOUR",
        airport_icao="KCLE",
        computer_code="BRWNZ4",
        transitions=[
            ProcedureTransition(
                name="BKL",
                transition_type="enroute",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.IF,
                        fix_identifier="BKL",
                        fix_position=Position3D(41.5175, -81.6833, 0),
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="BRWNZ",
                fix_position=Position3D(41.5234, -81.6892, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 8000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="OZZZI",
                fix_position=Position3D(41.5500, -81.6000, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 5000
                ),
            ),
        ],
    )
    stars["BRWNZ4"] = brwnz4

    # Additional STARs for CMH traffic
    cutta3 = STAR(
        identifier="CUTTA3",
        name="CUTTA THREE",
        airport_icao="KCLE",
        computer_code="CUTTA3",
        transitions=[
            ProcedureTransition(
                name="MFD",
                transition_type="enroute",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.IF,
                        fix_identifier="MFD",
                        fix_position=Position3D(40.8214, -82.5164, 0),
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="CUTTA",
                fix_position=Position3D(41.4833, -81.5833, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 4000
                ),
            ),
        ],
    )
    stars["CUTTA3"] = cutta3

    return stars


def create_cle_approaches() -> dict[str, Approach]:
    """Create Cleveland Hopkins approach procedures."""
    approaches = {}

    # ILS RWY 24L
    ils_24l = Approach(
        identifier="I24L",
        name="ILS RWY 24L",
        airport_icao="KCLE",
        runway="24L",
        approach_type=ApproachType.ILS,
        final_approach_course=238.0,
        glideslope_angle=3.0,
        threshold_crossing_height=54,
        decision_altitude=799,
        visibility_minimum=0.5,
        computer_code="I24L",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="GRDEN",
                fix_position=Position3D(41.4833, -81.6167, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="TYKES",
                fix_position=Position3D(41.4667, -81.6500, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 2500
                ),
                intermediate_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="BRDMN",
                fix_position=Position3D(41.4833, -81.6667, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=4,
                leg_type=LegType.TF,
                fix_identifier="RW24L",
                fix_position=Position3D(41.4097, -81.8478, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=238.0,
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 2000
                ),
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="CLELN",
                fix_position=Position3D(41.4500, -81.9333, 0),
            ),
        ],
    )
    approaches["I24L"] = ils_24l

    # ILS RWY 24R
    ils_24r = Approach(
        identifier="I24R",
        name="ILS RWY 24R",
        airport_icao="KCLE",
        runway="24R",
        approach_type=ApproachType.ILS,
        final_approach_course=238.0,
        glideslope_angle=3.0,
        threshold_crossing_height=56,
        decision_altitude=799,
        visibility_minimum=0.5,
        computer_code="I24R",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="ADANE",
                fix_position=Position3D(41.5333, -81.5833, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="BRDMN",
                fix_position=Position3D(41.4833, -81.6667, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 2500
                ),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="RW24R",
                fix_position=Position3D(41.4139, -81.8478, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=238.0,
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 2000
                ),
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="ERRCA",
                fix_position=Position3D(41.5167, -81.8667, 0),
            ),
        ],
    )
    approaches["I24R"] = ils_24r

    # ILS RWY 6L
    ils_6l = Approach(
        identifier="I06L",
        name="ILS RWY 6L",
        airport_icao="KCLE",
        runway="6L",
        approach_type=ApproachType.ILS,
        final_approach_course=58.0,
        glideslope_angle=3.0,
        threshold_crossing_height=52,
        decision_altitude=880,
        visibility_minimum=0.5,
        computer_code="I06L",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="LKWOD",
                fix_position=Position3D(41.4833, -81.8000, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="CRILE",
                fix_position=Position3D(41.4000, -81.7833, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 2500
                ),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="RW06L",
                fix_position=Position3D(41.4097, -81.8061, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=58.0,
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 2500
                ),
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="CLELN",
                fix_position=Position3D(41.4500, -81.9333, 0),
            ),
        ],
    )
    approaches["I06L"] = ils_6l

    # ILS RWY 6R
    ils_6r = Approach(
        identifier="I06R",
        name="ILS RWY 6R",
        airport_icao="KCLE",
        runway="6R",
        approach_type=ApproachType.ILS,
        final_approach_course=58.0,
        glideslope_angle=3.0,
        threshold_crossing_height=54,
        decision_altitude=880,
        visibility_minimum=0.5,
        computer_code="I06R",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="BEREA",
                fix_position=Position3D(41.3667, -81.8500, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="AUBRN",
                fix_position=Position3D(41.3833, -81.7667, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 2500
                ),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="RW06R",
                fix_position=Position3D(41.4139, -81.8061, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=58.0,
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 2500
                ),
            ),
        ],
    )
    approaches["I06R"] = ils_6r

    # RNAV (GPS) RWY 24L
    rnav_24l = Approach(
        identifier="R24L",
        name="RNAV (GPS) RWY 24L",
        airport_icao="KCLE",
        runway="24L",
        approach_type=ApproachType.RNAV_GPS,
        final_approach_course=238.0,
        glideslope_angle=3.0,
        threshold_crossing_height=54,
        decision_altitude=899,
        visibility_minimum=1.0,
        computer_code="R24L",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="JEBBY",
                fix_position=Position3D(41.6333, -81.5167, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="OZZZI",
                fix_position=Position3D(41.5500, -81.6000, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 3000
                ),
                intermediate_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="TYKES",
                fix_position=Position3D(41.4667, -81.6500, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=4,
                leg_type=LegType.TF,
                fix_identifier="RW24L",
                fix_position=Position3D(41.4097, -81.8478, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=238.0,
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 2000
                ),
            ),
        ],
    )
    approaches["R24L"] = rnav_24l

    # RNAV (GPS) RWY 6L
    rnav_6l = Approach(
        identifier="R06L",
        name="RNAV (GPS) RWY 6L",
        airport_icao="KCLE",
        runway="6L",
        approach_type=ApproachType.RNAV_GPS,
        final_approach_course=58.0,
        glideslope_angle=3.0,
        threshold_crossing_height=52,
        decision_altitude=980,
        visibility_minimum=1.0,
        computer_code="R06L",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="BEREA",
                fix_position=Position3D(41.3667, -81.8500, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="CRILE",
                fix_position=Position3D(41.4000, -81.7833, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="RW06L",
                fix_position=Position3D(41.4097, -81.8061, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=58.0,
            ),
        ],
    )
    approaches["R06L"] = rnav_6l

    return approaches
