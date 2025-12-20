"""KDTW (Detroit Metropolitan Wayne County) Procedures."""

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


def create_dtw_sids() -> dict[str, SID]:
    """Create Detroit Metro departure procedures."""
    sids = {}

    # SLINE THREE departure (eastbound to CLE)
    sline3 = SID(
        identifier="SLINE3",
        name="SLINE THREE",
        airport_icao="KDTW",
        computer_code="SLINE3",
        transitions=[
            ProcedureTransition(
                name="22L",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=222.0,
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 500
                        ),
                    ),
                    ProcedureLeg(
                        sequence=2,
                        leg_type=LegType.TF,
                        fix_identifier="ROMUL",
                        fix_position=Position3D(42.2167, -83.4000, 0),
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 2000
                        ),
                    ),
                ],
            ),
            ProcedureTransition(
                name="22R",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=222.0,
                    ),
                ],
            ),
            ProcedureTransition(
                name="4L",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VA,
                        course=42.0,
                    ),
                    ProcedureLeg(
                        sequence=2,
                        leg_type=LegType.TF,
                        fix_identifier="METRP",
                        fix_position=Position3D(42.2167, -83.3500, 0),
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="DXRAY",
                fix_position=Position3D(42.3333, -83.0500, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 5000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="SLINE",
                fix_position=Position3D(42.4000, -83.0000, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 7000
                ),
            ),
        ],
    )
    sids["SLINE3"] = sline3

    # KSTNO FOUR departure (southbound to IND)
    kstno4 = SID(
        identifier="KSTNO4",
        name="KSTNO FOUR",
        airport_icao="KDTW",
        computer_code="KSTNO4",
        transitions=[
            ProcedureTransition(
                name="22L",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=222.0,
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="KSTNO",
                fix_position=Position3D(41.8667, -83.5500, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 6000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="FRAKL",
                fix_position=Position3D(41.7500, -83.5000, 0),
            ),
        ],
    )
    sids["KSTNO4"] = kstno4

    # DETRT FIVE departure (northbound)
    detrt5 = SID(
        identifier="DETRT5",
        name="DETRT FIVE",
        airport_icao="KDTW",
        computer_code="DETRT5",
        transitions=[
            ProcedureTransition(
                name="4L",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VA,
                        course=42.0,
                    ),
                ],
            ),
            ProcedureTransition(
                name="4R",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VA,
                        course=42.0,
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="DETRT",
                fix_position=Position3D(42.5500, -83.1500, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 5000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="PNIAC",
                fix_position=Position3D(42.6333, -83.2000, 0),
            ),
        ],
    )
    sids["DETRT5"] = detrt5

    # LAKER TWO departure (westbound to Chicago)
    laker2 = SID(
        identifier="LAKER2",
        name="LAKER TWO",
        airport_icao="KDTW",
        computer_code="LAKER2",
        transitions=[
            ProcedureTransition(
                name="22L",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=222.0,
                    ),
                ],
            ),
            ProcedureTransition(
                name="27",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=270.0,
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="WSTLD",
                fix_position=Position3D(42.3333, -83.6500, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 5000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="LAKER",
                fix_position=Position3D(42.6000, -83.8000, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 8000
                ),
            ),
        ],
    )
    sids["LAKER2"] = laker2

    # HARWL THREE departure (eastbound to CLE direct)
    harwl3 = SID(
        identifier="HARWL3",
        name="HARWL THREE",
        airport_icao="KDTW",
        computer_code="HARWL3",
        transitions=[
            ProcedureTransition(
                name="4L",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VA,
                        course=42.0,
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="HARWL",
                fix_position=Position3D(42.0000, -82.5000, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 8000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="PISTN",
                fix_position=Position3D(41.4000, -82.0000, 0),
            ),
        ],
    )
    sids["HARWL3"] = harwl3

    # TOLDO TWO departure (Toledo area)
    toldo2 = SID(
        identifier="TOLDO2",
        name="TOLDO TWO",
        airport_icao="KDTW",
        computer_code="TOLDO2",
        transitions=[
            ProcedureTransition(
                name="22L",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=222.0,
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="TOLDO",
                fix_position=Position3D(41.8000, -83.4500, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 5000
                ),
            ),
        ],
    )
    sids["TOLDO2"] = toldo2

    return sids


def create_dtw_stars() -> dict[str, STAR]:
    """Create Detroit Metro arrival procedures."""
    stars = {}

    # SLINE FOUR arrival (from east/CLE)
    sline4 = STAR(
        identifier="SLINE4",
        name="SLINE FOUR",
        airport_icao="KDTW",
        computer_code="SLINE4",
        transitions=[
            ProcedureTransition(
                name="HARWL",
                transition_type="enroute",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.IF,
                        fix_identifier="HARWL",
                        fix_position=Position3D(42.0000, -82.5000, 0),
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
                fix_identifier="SLINE",
                fix_position=Position3D(42.4000, -83.0000, 0),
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
                fix_identifier="BELLF",
                fix_position=Position3D(42.3500, -83.1000, 0),
            ),
            ProcedureLeg(
                sequence=12,
                leg_type=LegType.TF,
                fix_identifier="MISTR",
                fix_position=Position3D(42.3000, -83.2000, 0),
            ),
            ProcedureLeg(
                sequence=13,
                leg_type=LegType.TF,
                fix_identifier="QUIKY",
                fix_position=Position3D(42.2500, -83.3000, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 6000
                ),
            ),
        ],
    )
    stars["SLINE4"] = sline4

    # FRAKL FIVE arrival (from southwest/IND)
    frakl5 = STAR(
        identifier="FRAKL5",
        name="FRAKL FIVE",
        airport_icao="KDTW",
        computer_code="FRAKL5",
        transitions=[
            ProcedureTransition(
                name="TOL",
                transition_type="enroute",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.IF,
                        fix_identifier="TOL",
                        fix_position=Position3D(41.5886, -83.8078, 0),
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="FRAKL",
                fix_position=Position3D(41.7500, -83.5000, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 10000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="TOLDO",
                fix_position=Position3D(41.8000, -83.4500, 0),
            ),
            ProcedureLeg(
                sequence=12,
                leg_type=LegType.TF,
                fix_identifier="ANNBR",
                fix_position=Position3D(42.0833, -83.7500, 0),
            ),
            ProcedureLeg(
                sequence=13,
                leg_type=LegType.TF,
                fix_identifier="YPSIL",
                fix_position=Position3D(42.2333, -83.5500, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 5000
                ),
            ),
        ],
    )
    stars["FRAKL5"] = frakl5

    # LAKER FOUR arrival (from northwest/Chicago)
    laker4 = STAR(
        identifier="LAKER4",
        name="LAKER FOUR",
        airport_icao="KDTW",
        computer_code="LAKER4",
        transitions=[
            ProcedureTransition(
                name="FNT",
                transition_type="enroute",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.IF,
                        fix_identifier="FNT",
                        fix_position=Position3D(42.9656, -83.7431, 0),
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="LAKER",
                fix_position=Position3D(42.6000, -83.8000, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 11000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="PONTI",
                fix_position=Position3D(42.6667, -83.2833, 0),
            ),
            ProcedureLeg(
                sequence=12,
                leg_type=LegType.TF,
                fix_identifier="BLMFD",
                fix_position=Position3D(42.5833, -83.3667, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 6000
                ),
            ),
        ],
    )
    stars["LAKER4"] = laker4

    # FIXXD THREE arrival
    fixxd3 = STAR(
        identifier="FIXXD3",
        name="FIXXD THREE",
        airport_icao="KDTW",
        computer_code="FIXXD3",
        transitions=[
            ProcedureTransition(
                name="SLINE",
                transition_type="enroute",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.IF,
                        fix_identifier="SLINE",
                        fix_position=Position3D(42.4000, -83.0000, 0),
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="FIXXD",
                fix_position=Position3D(42.2000, -83.4000, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 4000
                ),
            ),
        ],
    )
    stars["FIXXD3"] = fixxd3

    return stars


def create_dtw_approaches() -> dict[str, Approach]:
    """Create Detroit Metro approach procedures."""
    approaches = {}

    # ILS RWY 22L
    ils_22l = Approach(
        identifier="I22L",
        name="ILS RWY 22L",
        airport_icao="KDTW",
        runway="22L",
        approach_type=ApproachType.ILS,
        final_approach_course=222.0,
        glideslope_angle=3.0,
        threshold_crossing_height=52,
        decision_altitude=833,
        visibility_minimum=0.5,
        computer_code="I22L",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="QUIKY",
                fix_position=Position3D(42.2500, -83.3000, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="BOIRN",
                fix_position=Position3D(42.2500, -83.3667, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 2500
                ),
                intermediate_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="PETEE",
                fix_position=Position3D(42.2333, -83.3833, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=4,
                leg_type=LegType.TF,
                fix_identifier="RW22L",
                fix_position=Position3D(42.2167, -83.3500, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=222.0,
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 2000
                ),
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="DTWHL",
                fix_position=Position3D(42.2833, -83.5000, 0),
            ),
        ],
    )
    approaches["I22L"] = ils_22l

    # ILS RWY 22R
    ils_22r = Approach(
        identifier="I22R",
        name="ILS RWY 22R",
        airport_icao="KDTW",
        runway="22R",
        approach_type=ApproachType.ILS,
        final_approach_course=222.0,
        glideslope_angle=3.0,
        threshold_crossing_height=54,
        decision_altitude=833,
        visibility_minimum=0.5,
        computer_code="I22R",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="WAYNE",
                fix_position=Position3D(42.2833, -83.3833, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="PETEE",
                fix_position=Position3D(42.2333, -83.3833, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="RW22R",
                fix_position=Position3D(42.2167, -83.3500, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=222.0,
            ),
        ],
    )
    approaches["I22R"] = ils_22r

    # ILS RWY 4R
    ils_4r = Approach(
        identifier="I04R",
        name="ILS RWY 4R",
        airport_icao="KDTW",
        runway="4R",
        approach_type=ApproachType.ILS,
        final_approach_course=42.0,
        glideslope_angle=3.0,
        threshold_crossing_height=55,
        decision_altitude=833,
        visibility_minimum=0.5,
        computer_code="I04R",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="ROMUL",
                fix_position=Position3D(42.2167, -83.4000, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="BAWER",
                fix_position=Position3D(42.1667, -83.2833, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 2500
                ),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="RW04R",
                fix_position=Position3D(42.2167, -83.3500, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=42.0,
            ),
        ],
    )
    approaches["I04R"] = ils_4r

    # ILS RWY 4L
    ils_4l = Approach(
        identifier="I04L",
        name="ILS RWY 4L",
        airport_icao="KDTW",
        runway="4L",
        approach_type=ApproachType.ILS,
        final_approach_course=42.0,
        glideslope_angle=3.0,
        threshold_crossing_height=52,
        decision_altitude=833,
        visibility_minimum=0.5,
        computer_code="I04L",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="WILOH",
                fix_position=Position3D(42.2378, -83.5303, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="GRIFF",
                fix_position=Position3D(42.1833, -83.2667, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="RW04L",
                fix_position=Position3D(42.2167, -83.3500, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=42.0,
            ),
        ],
    )
    approaches["I04L"] = ils_4l

    # ILS RWY 21L/3R
    ils_21l = Approach(
        identifier="I21L",
        name="ILS RWY 21L",
        airport_icao="KDTW",
        runway="21L",
        approach_type=ApproachType.ILS,
        final_approach_course=212.0,
        glideslope_angle=3.0,
        threshold_crossing_height=54,
        decision_altitude=833,
        visibility_minimum=0.5,
        computer_code="I21L",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="CANTN",
                fix_position=Position3D(42.3000, -83.4667, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="KELTN",
                fix_position=Position3D(42.2333, -83.2333, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="RW21L",
                fix_position=Position3D(42.2167, -83.3500, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=212.0,
            ),
        ],
    )
    approaches["I21L"] = ils_21l

    # ILS RWY 27
    ils_27 = Approach(
        identifier="I27",
        name="ILS RWY 27",
        airport_icao="KDTW",
        runway="27",
        approach_type=ApproachType.ILS,
        final_approach_course=270.0,
        glideslope_angle=3.0,
        threshold_crossing_height=50,
        decision_altitude=833,
        visibility_minimum=0.5,
        computer_code="I27",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="METRP",
                fix_position=Position3D(42.2167, -83.3500, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="WYOMI",
                fix_position=Position3D(42.2000, -83.4167, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="RW27",
                fix_position=Position3D(42.2167, -83.3500, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=270.0,
            ),
        ],
    )
    approaches["I27"] = ils_27

    # RNAV (GPS) RWY 22L
    rnav_22l = Approach(
        identifier="R22L",
        name="RNAV (GPS) RWY 22L",
        airport_icao="KDTW",
        runway="22L",
        approach_type=ApproachType.RNAV_GPS,
        final_approach_course=222.0,
        glideslope_angle=3.0,
        threshold_crossing_height=52,
        decision_altitude=933,
        visibility_minimum=1.0,
        computer_code="R22L",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="FIXXD",
                fix_position=Position3D(42.2000, -83.4000, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="QUIKY",
                fix_position=Position3D(42.2500, -83.3000, 0),
                intermediate_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="BOIRN",
                fix_position=Position3D(42.2500, -83.3667, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=4,
                leg_type=LegType.TF,
                fix_identifier="RW22L",
                fix_position=Position3D(42.2167, -83.3500, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=222.0,
            ),
        ],
    )
    approaches["R22L"] = rnav_22l

    # RNAV (GPS) RWY 4R
    rnav_4r = Approach(
        identifier="R04R",
        name="RNAV (GPS) RWY 4R",
        airport_icao="KDTW",
        runway="4R",
        approach_type=ApproachType.RNAV_GPS,
        final_approach_course=42.0,
        glideslope_angle=3.0,
        threshold_crossing_height=55,
        decision_altitude=933,
        visibility_minimum=1.0,
        computer_code="R04R",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="YPSIL",
                fix_position=Position3D(42.2333, -83.5500, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="BAWER",
                fix_position=Position3D(42.1667, -83.2833, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="RW04R",
                fix_position=Position3D(42.2167, -83.3500, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=42.0,
            ),
        ],
    )
    approaches["R04R"] = rnav_4r

    return approaches
