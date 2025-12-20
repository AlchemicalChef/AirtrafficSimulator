"""KIND (Indianapolis International) Procedures."""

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


def create_ind_sids() -> dict[str, SID]:
    """Create Indianapolis International departure procedures."""
    sids = {}

    # SLINE THREE departure (eastbound to CMH)
    sline3 = SID(
        identifier="SLINE3",
        name="SLINE THREE",
        airport_icao="KIND",
        computer_code="SLINE3",
        transitions=[
            ProcedureTransition(
                name="5L",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VA,
                        course=50.0,
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 500
                        ),
                    ),
                ],
            ),
            ProcedureTransition(
                name="5R",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VA,
                        course=50.0,
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="DELPF",
                fix_position=Position3D(39.8000, -85.8833, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 5000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="SLINE",
                fix_position=Position3D(39.7500, -85.2500, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 7000
                ),
            ),
        ],
    )
    sids["SLINE3"] = sline3

    # DONON FOUR departure (northeast to CMH/PIT)
    donon4 = SID(
        identifier="DONON4",
        name="DONON FOUR",
        airport_icao="KIND",
        computer_code="DONON4",
        transitions=[
            ProcedureTransition(
                name="5L",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VA,
                        course=50.0,
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="INDPO",
                fix_position=Position3D(39.8167, -86.0333, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 4000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="NBLSV",
                fix_position=Position3D(39.8833, -85.8667, 0),
            ),
            ProcedureLeg(
                sequence=12,
                leg_type=LegType.TF,
                fix_identifier="DONON",
                fix_position=Position3D(40.0000, -85.5000, 0),
            ),
        ],
    )
    sids["DONON4"] = donon4

    # FRAKL TWO departure (northbound to DTW)
    frakl2 = SID(
        identifier="FRAKL2",
        name="FRAKL TWO",
        airport_icao="KIND",
        computer_code="FRAKL2",
        transitions=[
            ProcedureTransition(
                name="5L",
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
                name="23L",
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
                fix_identifier="BRYEN",
                fix_position=Position3D(40.2500, -86.5000, 0),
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
    sids["FRAKL2"] = frakl2

    # AMOTT THREE departure (southwest to STL)
    amott3 = SID(
        identifier="AMOTT3",
        name="AMOTT THREE",
        airport_icao="KIND",
        computer_code="AMOTT3",
        transitions=[
            ProcedureTransition(
                name="23L",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=230.0,
                    ),
                ],
            ),
            ProcedureTransition(
                name="23R",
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
                fix_identifier="PLNFLD",
                fix_position=Position3D(39.6833, -86.3500, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 4000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="AMOTT",
                fix_position=Position3D(39.4000, -86.5000, 0),
            ),
        ],
    )
    sids["AMOTT3"] = amott3

    # BRYEN TWO departure (northwest to Chicago)
    bryen2 = SID(
        identifier="BRYEN2",
        name="BRYEN TWO",
        airport_icao="KIND",
        computer_code="BRYEN2",
        transitions=[
            ProcedureTransition(
                name="23L",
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
                fix_identifier="ZIONV",
                fix_position=Position3D(39.8667, -86.2500, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 5000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="BRYEN",
                fix_position=Position3D(40.2500, -86.5000, 0),
            ),
        ],
    )
    sids["BRYEN2"] = bryen2

    return sids


def create_ind_stars() -> dict[str, STAR]:
    """Create Indianapolis International arrival procedures."""
    stars = {}

    # DONON FOUR arrival (from northeast/CMH/PIT)
    donon4 = STAR(
        identifier="DONON4",
        name="DONON FOUR",
        airport_icao="KIND",
        computer_code="DONON4",
        transitions=[
            ProcedureTransition(
                name="MIE",
                transition_type="enroute",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.IF,
                        fix_identifier="MIE",
                        fix_position=Position3D(40.2389, -85.3972, 0),
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="DONON",
                fix_position=Position3D(40.0000, -85.5000, 0),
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
                fix_identifier="INDEE",
                fix_position=Position3D(39.9500, -85.5500, 0),
            ),
            ProcedureLeg(
                sequence=12,
                leg_type=LegType.TF,
                fix_identifier="FISHH",
                fix_position=Position3D(39.9000, -85.6000, 0),
            ),
            ProcedureLeg(
                sequence=13,
                leg_type=LegType.TF,
                fix_identifier="NOBLS",
                fix_position=Position3D(39.8500, -85.6500, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 6000
                ),
            ),
        ],
    )
    stars["DONON4"] = donon4

    # AMOTT THREE arrival (from southwest/STL)
    amott3 = STAR(
        identifier="AMOTT3",
        name="AMOTT THREE",
        airport_icao="KIND",
        computer_code="AMOTT3",
        transitions=[
            ProcedureTransition(
                name="HUF",
                transition_type="enroute",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.IF,
                        fix_identifier="HUF",
                        fix_position=Position3D(39.4511, -87.3064, 0),
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="AMOTT",
                fix_position=Position3D(39.4000, -86.5000, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 10000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="BLMTN",
                fix_position=Position3D(39.4500, -86.4500, 0),
            ),
            ProcedureLeg(
                sequence=12,
                leg_type=LegType.TF,
                fix_identifier="GRCSV",
                fix_position=Position3D(39.5500, -86.2500, 0),
            ),
            ProcedureLeg(
                sequence=13,
                leg_type=LegType.TF,
                fix_identifier="AVONP",
                fix_position=Position3D(39.6000, -86.1500, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 5000
                ),
            ),
        ],
    )
    stars["AMOTT3"] = amott3

    # SLINE FOUR arrival (from east/CMH)
    sline4 = STAR(
        identifier="SLINE4",
        name="SLINE FOUR",
        airport_icao="KIND",
        computer_code="SLINE4",
        transitions=[
            ProcedureTransition(
                name="ROD",
                transition_type="enroute",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.IF,
                        fix_identifier="ROD",
                        fix_position=Position3D(40.0500, -84.0667, 0),
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="SLINE",
                fix_position=Position3D(39.7500, -85.2500, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 11000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="GRFLD",
                fix_position=Position3D(39.7833, -85.3333, 0),
            ),
            ProcedureLeg(
                sequence=12,
                leg_type=LegType.TF,
                fix_identifier="HNCOK",
                fix_position=Position3D(39.7833, -85.5000, 0),
            ),
            ProcedureLeg(
                sequence=13,
                leg_type=LegType.TF,
                fix_identifier="LAWRC",
                fix_position=Position3D(39.7833, -85.8333, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 5000
                ),
            ),
        ],
    )
    stars["SLINE4"] = sline4

    # BRYEN THREE arrival (from northwest/Chicago)
    bryen3 = STAR(
        identifier="BRYEN3",
        name="BRYEN THREE",
        airport_icao="KIND",
        computer_code="BRYEN3",
        transitions=[
            ProcedureTransition(
                name="BCK",
                transition_type="enroute",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.IF,
                        fix_identifier="BCK",
                        fix_position=Position3D(40.1869, -86.9572, 0),
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="BRYEN",
                fix_position=Position3D(40.2500, -86.5000, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 11000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="KKMMO",
                fix_position=Position3D(40.2000, -86.4500, 0),
            ),
            ProcedureLeg(
                sequence=12,
                leg_type=LegType.TF,
                fix_identifier="CRMLL",
                fix_position=Position3D(40.1000, -86.2500, 0),
            ),
            ProcedureLeg(
                sequence=13,
                leg_type=LegType.TF,
                fix_identifier="ZIONV",
                fix_position=Position3D(40.0500, -86.1500, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 6000
                ),
            ),
        ],
    )
    stars["BRYEN3"] = bryen3

    return stars


def create_ind_approaches() -> dict[str, Approach]:
    """Create Indianapolis International approach procedures."""
    approaches = {}

    # ILS RWY 5L
    ils_5l = Approach(
        identifier="I05L",
        name="ILS RWY 5L",
        airport_icao="KIND",
        runway="5L",
        approach_type=ApproachType.ILS,
        final_approach_course=50.0,
        glideslope_angle=3.0,
        threshold_crossing_height=53,
        decision_altitude=893,
        visibility_minimum=0.5,
        computer_code="I05L",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="PLNFL",
                fix_position=Position3D(39.7000, -86.4000, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="RAIIN",
                fix_position=Position3D(39.7167, -86.1833, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 2500
                ),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="RW05L",
                fix_position=Position3D(39.7167, -86.2942, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=50.0,
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 2000
                ),
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="INDHL",
                fix_position=Position3D(39.8667, -86.4000, 0),
            ),
        ],
    )
    approaches["I05L"] = ils_5l

    # ILS RWY 5R
    ils_5r = Approach(
        identifier="I05R",
        name="ILS RWY 5R",
        airport_icao="KIND",
        runway="5R",
        approach_type=ApproachType.ILS,
        final_approach_course=50.0,
        glideslope_angle=3.0,
        threshold_crossing_height=55,
        decision_altitude=893,
        visibility_minimum=0.5,
        computer_code="I05R",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="AVONP",
                fix_position=Position3D(39.6000, -86.1500, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="WINND",
                fix_position=Position3D(39.7333, -86.2000, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="RW05R",
                fix_position=Position3D(39.7167, -86.2942, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=50.0,
            ),
        ],
    )
    approaches["I05R"] = ils_5r

    # ILS RWY 23L
    ils_23l = Approach(
        identifier="I23L",
        name="ILS RWY 23L",
        airport_icao="KIND",
        runway="23L",
        approach_type=ApproachType.ILS,
        final_approach_course=230.0,
        glideslope_angle=3.0,
        threshold_crossing_height=54,
        decision_altitude=893,
        visibility_minimum=0.5,
        computer_code="I23L",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="CARVL",
                fix_position=Position3D(39.8333, -86.1667, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="NAPLS",
                fix_position=Position3D(39.7833, -86.3167, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="RW23L",
                fix_position=Position3D(39.7167, -86.2942, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=230.0,
            ),
        ],
    )
    approaches["I23L"] = ils_23l

    # ILS RWY 23R
    ils_23r = Approach(
        identifier="I23R",
        name="ILS RWY 23R",
        airport_icao="KIND",
        runway="23R",
        approach_type=ApproachType.ILS,
        final_approach_course=230.0,
        glideslope_angle=3.0,
        threshold_crossing_height=52,
        decision_altitude=893,
        visibility_minimum=0.5,
        computer_code="I23R",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="NOBLS",
                fix_position=Position3D(39.8500, -85.6500, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="SPLND",
                fix_position=Position3D(39.7667, -86.3000, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="RW23R",
                fix_position=Position3D(39.7167, -86.2942, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=230.0,
            ),
        ],
    )
    approaches["I23R"] = ils_23r

    # RNAV (GPS) RWY 5L
    rnav_5l = Approach(
        identifier="R05L",
        name="RNAV (GPS) RWY 5L",
        airport_icao="KIND",
        runway="5L",
        approach_type=ApproachType.RNAV_GPS,
        final_approach_course=50.0,
        glideslope_angle=3.0,
        threshold_crossing_height=53,
        decision_altitude=993,
        visibility_minimum=1.0,
        computer_code="R05L",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="BRWBG",
                fix_position=Position3D(39.8000, -85.7000, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="BRDLW",
                fix_position=Position3D(39.7500, -86.1333, 0),
                intermediate_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="RAIIN",
                fix_position=Position3D(39.7167, -86.1833, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=4,
                leg_type=LegType.TF,
                fix_identifier="RW05L",
                fix_position=Position3D(39.7167, -86.2942, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=50.0,
            ),
        ],
    )
    approaches["R05L"] = rnav_5l

    # RNAV (GPS) RWY 23L
    rnav_23l = Approach(
        identifier="R23L",
        name="RNAV (GPS) RWY 23L",
        airport_icao="KIND",
        runway="23L",
        approach_type=ApproachType.RNAV_GPS,
        final_approach_course=230.0,
        glideslope_angle=3.0,
        threshold_crossing_height=54,
        decision_altitude=993,
        visibility_minimum=1.0,
        computer_code="R23L",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="ZIONV",
                fix_position=Position3D(40.0500, -86.1500, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="SPWAY",
                fix_position=Position3D(39.7833, -86.2500, 0),
                intermediate_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="NAPLS",
                fix_position=Position3D(39.7833, -86.3167, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=4,
                leg_type=LegType.TF,
                fix_identifier="RW23L",
                fix_position=Position3D(39.7167, -86.2942, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=230.0,
            ),
        ],
    )
    approaches["R23L"] = rnav_23l

    return approaches
