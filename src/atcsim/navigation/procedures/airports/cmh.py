"""KCMH (John Glenn Columbus International) Procedures."""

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


def create_cmh_sids() -> dict[str, SID]:
    """Create John Glenn Columbus departure procedures."""
    sids = {}

    # CLMBS THREE departure (northeast to PIT/CLE)
    clmbs3 = SID(
        identifier="CLMBS3",
        name="CLMBS THREE",
        airport_icao="KCMH",
        computer_code="CLMBS3",
        transitions=[
            ProcedureTransition(
                name="28L",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=275.0,
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 500
                        ),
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
                        course=275.0,
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="BUCKE",
                fix_position=Position3D(39.9667, -82.8500, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 4000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="SNDSK",
                fix_position=Position3D(40.0000, -82.7500, 0),
            ),
            ProcedureLeg(
                sequence=12,
                leg_type=LegType.TF,
                fix_identifier="CLMBS",
                fix_position=Position3D(40.0833, -82.5000, 0),
            ),
        ],
    )
    sids["CLMBS3"] = clmbs3

    # DONON THREE departure (east to PIT)
    donon3 = SID(
        identifier="DONON3",
        name="DONON THREE",
        airport_icao="KCMH",
        computer_code="DONON3",
        transitions=[
            ProcedureTransition(
                name="10L",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VA,
                        course=95.0,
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
                        course=95.0,
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="ZINGT",
                fix_position=Position3D(39.9500, -82.8000, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 4000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="DONON",
                fix_position=Position3D(40.0000, -82.2500, 0),
            ),
        ],
    )
    sids["DONON3"] = donon3

    # BOSCO TWO departure (north to CLE)
    bosco2 = SID(
        identifier="BOSCO2",
        name="BOSCO TWO",
        airport_icao="KCMH",
        computer_code="BOSCO2",
        transitions=[
            ProcedureTransition(
                name="28L",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=275.0,
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="WORTHN",
                fix_position=Position3D(40.0333, -82.9500, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 4000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="DBLIN",
                fix_position=Position3D(40.1000, -83.1500, 0),
            ),
            ProcedureLeg(
                sequence=12,
                leg_type=LegType.TF,
                fix_identifier="BOSCO",
                fix_position=Position3D(41.3500, -82.0833, 0),
            ),
        ],
    )
    sids["BOSCO2"] = bosco2

    # BRWNZ TWO departure (southwest to IND)
    brwnz2 = SID(
        identifier="BRWNZ2",
        name="BRWNZ TWO",
        airport_icao="KCMH",
        computer_code="BRWNZ2",
        transitions=[
            ProcedureTransition(
                name="28L",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=275.0,
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="OSUVL",
                fix_position=Position3D(39.9333, -82.9667, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 4000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="DAYTN",
                fix_position=Position3D(39.8333, -83.2333, 0),
            ),
            ProcedureLeg(
                sequence=12,
                leg_type=LegType.TF,
                fix_identifier="BRWNZ",
                fix_position=Position3D(39.7500, -83.3333, 0),
            ),
        ],
    )
    sids["BRWNZ2"] = brwnz2

    # SLINE TWO departure (south to Cincinnati)
    sline2 = SID(
        identifier="SLINE2",
        name="SLINE TWO",
        airport_icao="KCMH",
        computer_code="SLINE2",
        transitions=[
            ProcedureTransition(
                name="28L",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=275.0,
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="GROVE",
                fix_position=Position3D(39.8500, -82.8833, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 4000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="SLINE",
                fix_position=Position3D(39.6667, -82.5000, 0),
            ),
        ],
    )
    sids["SLINE2"] = sline2

    return sids


def create_cmh_stars() -> dict[str, STAR]:
    """Create John Glenn Columbus arrival procedures."""
    stars = {}

    # CLMBS FOUR arrival (from northeast/PIT/CLE)
    clmbs4 = STAR(
        identifier="CLMBS4",
        name="CLMBS FOUR",
        airport_icao="KCMH",
        computer_code="CLMBS4",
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
                fix_identifier="CLMBS",
                fix_position=Position3D(40.0833, -82.5000, 0),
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
                fix_identifier="MRION",
                fix_position=Position3D(40.0500, -82.5500, 0),
            ),
            ProcedureLeg(
                sequence=12,
                leg_type=LegType.TF,
                fix_identifier="DLWRE",
                fix_position=Position3D(40.0000, -82.6000, 0),
            ),
            ProcedureLeg(
                sequence=13,
                leg_type=LegType.TF,
                fix_identifier="HILRD",
                fix_position=Position3D(39.9000, -82.7000, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 6000
                ),
            ),
        ],
    )
    stars["CLMBS4"] = clmbs4

    # BRWNZ THREE arrival (from southwest/IND)
    brwnz3 = STAR(
        identifier="BRWNZ3",
        name="BRWNZ THREE",
        airport_icao="KCMH",
        computer_code="BRWNZ3",
        transitions=[
            ProcedureTransition(
                name="DQN",
                transition_type="enroute",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.IF,
                        fix_identifier="DQN",
                        fix_position=Position3D(39.8997, -84.1906, 0),
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="BRWNZ",
                fix_position=Position3D(39.7500, -83.3333, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 10000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="SPFLD",
                fix_position=Position3D(39.8000, -83.2500, 0),
            ),
            ProcedureLeg(
                sequence=12,
                leg_type=LegType.TF,
                fix_identifier="LONDN",
                fix_position=Position3D(39.8333, -83.1667, 0),
            ),
            ProcedureLeg(
                sequence=13,
                leg_type=LegType.TF,
                fix_identifier="GRVEN",
                fix_position=Position3D(39.9000, -83.0000, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 5000
                ),
            ),
        ],
    )
    stars["BRWNZ3"] = brwnz3

    # DONON THREE arrival (from east/PIT)
    donon3 = STAR(
        identifier="DONON3",
        name="DONON THREE",
        airport_icao="KCMH",
        computer_code="DONON3",
        transitions=[
            ProcedureTransition(
                name="STUBY",
                transition_type="enroute",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.IF,
                        fix_identifier="STUBY",
                        fix_position=Position3D(40.3500, -80.5000, 0),
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="DONON",
                fix_position=Position3D(40.0000, -82.2500, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 11000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="NWARK",
                fix_position=Position3D(40.0333, -82.3500, 0),
            ),
            ProcedureLeg(
                sequence=12,
                leg_type=LegType.TF,
                fix_identifier="PATSK",
                fix_position=Position3D(40.0000, -82.5500, 0),
            ),
            ProcedureLeg(
                sequence=13,
                leg_type=LegType.TF,
                fix_identifier="BLKCK",
                fix_position=Position3D(39.9833, -82.6500, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 6000
                ),
            ),
        ],
    )
    stars["DONON3"] = donon3

    # SLINE THREE arrival (from south/Cincinnati)
    sline3 = STAR(
        identifier="SLINE3",
        name="SLINE THREE",
        airport_icao="KCMH",
        computer_code="SLINE3",
        transitions=[
            ProcedureTransition(
                name="FBC",
                transition_type="enroute",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.IF,
                        fix_identifier="FBC",
                        fix_position=Position3D(39.0500, -82.7833, 0),
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="SLINE",
                fix_position=Position3D(39.6667, -82.5000, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 10000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="CIRCV",
                fix_position=Position3D(39.7000, -82.5500, 0),
            ),
            ProcedureLeg(
                sequence=12,
                leg_type=LegType.TF,
                fix_identifier="ASHVL",
                fix_position=Position3D(39.7667, -82.6833, 0),
            ),
            ProcedureLeg(
                sequence=13,
                leg_type=LegType.TF,
                fix_identifier="GRVCY",
                fix_position=Position3D(39.8000, -82.7500, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 5000
                ),
            ),
        ],
    )
    stars["SLINE3"] = sline3

    return stars


def create_cmh_approaches() -> dict[str, Approach]:
    """Create John Glenn Columbus approach procedures."""
    approaches = {}

    # ILS RWY 28L
    ils_28l = Approach(
        identifier="I28L",
        name="ILS RWY 28L",
        airport_icao="KCMH",
        runway="28L",
        approach_type=ApproachType.ILS,
        final_approach_course=275.0,
        glideslope_angle=3.0,
        threshold_crossing_height=54,
        decision_altitude=1081,
        visibility_minimum=0.5,
        computer_code="I28L",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="UBETZ",
                fix_position=Position3D(39.9500, -82.9167, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="GRUMM",
                fix_position=Position3D(39.9833, -82.8667, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 2500
                ),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="RW28L",
                fix_position=Position3D(39.9981, -82.8917, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=275.0,
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 2000
                ),
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="CMHHL",
                fix_position=Position3D(40.0667, -82.9833, 0),
            ),
        ],
    )
    approaches["I28L"] = ils_28l

    # ILS RWY 28R
    ils_28r = Approach(
        identifier="I28R",
        name="ILS RWY 28R",
        airport_icao="KCMH",
        runway="28R",
        approach_type=ApproachType.ILS,
        final_approach_course=275.0,
        glideslope_angle=3.0,
        threshold_crossing_height=52,
        decision_altitude=1081,
        visibility_minimum=0.5,
        computer_code="I28R",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="GAHNA",
                fix_position=Position3D(40.0000, -82.8333, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="HYLND",
                fix_position=Position3D(39.9667, -82.8833, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="RW28R",
                fix_position=Position3D(39.9981, -82.8917, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=275.0,
            ),
        ],
    )
    approaches["I28R"] = ils_28r

    # ILS RWY 10L
    ils_10l = Approach(
        identifier="I10L",
        name="ILS RWY 10L",
        airport_icao="KCMH",
        runway="10L",
        approach_type=ApproachType.ILS,
        final_approach_course=95.0,
        glideslope_angle=3.0,
        threshold_crossing_height=53,
        decision_altitude=1081,
        visibility_minimum=0.5,
        computer_code="I10L",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="REYNL",
                fix_position=Position3D(39.9167, -82.9833, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="TWNCO",
                fix_position=Position3D(39.9833, -83.0667, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="RW10L",
                fix_position=Position3D(39.9981, -82.8917, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=95.0,
            ),
        ],
    )
    approaches["I10L"] = ils_10l

    # ILS RWY 10R
    ils_10r = Approach(
        identifier="I10R",
        name="ILS RWY 10R",
        airport_icao="KCMH",
        runway="10R",
        approach_type=ApproachType.ILS,
        final_approach_course=95.0,
        glideslope_angle=3.0,
        threshold_crossing_height=55,
        decision_altitude=1081,
        visibility_minimum=0.5,
        computer_code="I10R",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="PLSSR",
                fix_position=Position3D(39.9500, -83.4000, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="OHIOP",
                fix_position=Position3D(39.9667, -83.0500, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="RW10R",
                fix_position=Position3D(39.9981, -82.8917, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=95.0,
            ),
        ],
    )
    approaches["I10R"] = ils_10r

    # RNAV (GPS) RWY 28L
    rnav_28l = Approach(
        identifier="R28L",
        name="RNAV (GPS) RWY 28L",
        airport_icao="KCMH",
        runway="28L",
        approach_type=ApproachType.RNAV_GPS,
        final_approach_course=275.0,
        glideslope_angle=3.0,
        threshold_crossing_height=54,
        decision_altitude=1181,
        visibility_minimum=1.0,
        computer_code="R28L",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="HILRD",
                fix_position=Position3D(39.9000, -82.7000, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="WESTV",
                fix_position=Position3D(39.9500, -82.6500, 0),
                intermediate_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="GRUMM",
                fix_position=Position3D(39.9833, -82.8667, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=4,
                leg_type=LegType.TF,
                fix_identifier="RW28L",
                fix_position=Position3D(39.9981, -82.8917, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=275.0,
            ),
        ],
    )
    approaches["R28L"] = rnav_28l

    return approaches
