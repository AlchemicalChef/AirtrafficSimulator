"""PHL (Philadelphia International Airport) Procedures."""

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


def create_phl_stars() -> dict[str, STAR]:
    """Create Philadelphia International Airport arrival procedures."""
    stars = {}

    # BUNTS THREE arrival - From Midwest/West
    bunts3 = STAR(
        identifier="BUNTS3",
        name="BUNTS THREE",
        airport_icao="KPHL",
        computer_code="BUNTS3",
        transitions=[
            # PTW (Pottstown) transition
            ProcedureTransition(
                name="PTW",
                transition_type="enroute",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.IF,
                        fix_identifier="PTW",
                        fix_position=Position3D(40.2396, -75.5567, 0),
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 10000
                        ),
                    ),
                    ProcedureLeg(
                        sequence=2,
                        leg_type=LegType.TF,
                        fix_identifier="BUNTS",
                        fix_position=Position3D(40.0833, -75.6333, 0),
                    ),
                ],
            ),
            # MXE (Modena) transition
            ProcedureTransition(
                name="MXE",
                transition_type="enroute",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.IF,
                        fix_identifier="MXE",
                        fix_position=Position3D(40.0833, -75.6667, 0),
                    ),
                    ProcedureLeg(
                        sequence=2,
                        leg_type=LegType.TF,
                        fix_identifier="BUNTS",
                        fix_position=Position3D(40.0833, -75.6333, 0),
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="BUNTS",
                fix_position=Position3D(40.0833, -75.6333, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 10000
                ),
                speed_constraint=SpeedConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 250
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="COFFY",
                fix_position=Position3D(40.0500, -75.5500, 0),
            ),
            ProcedureLeg(
                sequence=12,
                leg_type=LegType.TF,
                fix_identifier="HARIS",
                fix_position=Position3D(39.9833, -75.4833, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 8000
                ),
            ),
            ProcedureLeg(
                sequence=13,
                leg_type=LegType.TF,
                fix_identifier="DAYEL",
                fix_position=Position3D(39.9333, -75.4000, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 6000
                ),
            ),
            ProcedureLeg(
                sequence=14,
                leg_type=LegType.TF,
                fix_identifier="CYRIL",
                fix_position=Position3D(39.9000, -75.3333, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 4000
                ),
            ),
        ],
    )
    stars["BUNTS3"] = bunts3

    # BOJID FOUR (RNAV) - West arrivals
    bojid4 = STAR(
        identifier="BOJID4",
        name="BOJID FOUR",
        airport_icao="KPHL",
        computer_code="BOJID4",
        transitions=[
            ProcedureTransition(
                name="BOJID",
                transition_type="enroute",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.IF,
                        fix_identifier="BOJID",
                        fix_position=Position3D(40.0167, -75.6500, 0),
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
                fix_identifier="DEPUT",
                fix_position=Position3D(39.9667, -75.5500, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 10000
                ),
                speed_constraint=SpeedConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 250
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="SKUKY",
                fix_position=Position3D(39.9167, -75.4500, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 7000
                ),
            ),
            ProcedureLeg(
                sequence=12,
                leg_type=LegType.TF,
                fix_identifier="JORDY",
                fix_position=Position3D(39.8833, -75.3667, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 5000
                ),
            ),
        ],
    )
    stars["BOJID4"] = bojid4

    # SLATT SIX - From NYC/East
    slatt6 = STAR(
        identifier="SLATT6",
        name="SLATT SIX",
        airport_icao="KPHL",
        computer_code="SLATT6",
        transitions=[
            # MAZIE transition (from N90)
            ProcedureTransition(
                name="MAZIE",
                transition_type="enroute",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.IF,
                        fix_identifier="MAZIE",
                        fix_position=Position3D(40.1500, -74.8333, 0),
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 10000
                        ),
                    ),
                    ProcedureLeg(
                        sequence=2,
                        leg_type=LegType.TF,
                        fix_identifier="SLATT",
                        fix_position=Position3D(40.1333, -74.9000, 0),
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="SLATT",
                fix_position=Position3D(40.1333, -74.9000, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 10000
                ),
                speed_constraint=SpeedConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 250
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="DITCH",
                fix_position=Position3D(40.0667, -75.0000, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 8000
                ),
            ),
            ProcedureLeg(
                sequence=12,
                leg_type=LegType.TF,
                fix_identifier="SHARZ",
                fix_position=Position3D(40.0000, -75.0833, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 6000
                ),
            ),
            ProcedureLeg(
                sequence=13,
                leg_type=LegType.TF,
                fix_identifier="CRDNL",
                fix_position=Position3D(39.9500, -75.1500, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 4000
                ),
            ),
        ],
    )
    stars["SLATT6"] = slatt6

    # JIIMS FOUR (RNAV) - From N90/NYC
    jiims4 = STAR(
        identifier="JIIMS4",
        name="JIIMS FOUR",
        airport_icao="KPHL",
        computer_code="JIIMS4",
        transitions=[
            ProcedureTransition(
                name="JIIMS",
                transition_type="enroute",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.IF,
                        fix_identifier="JIIMS",
                        fix_position=Position3D(40.1667, -74.7667, 0),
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
                fix_identifier="ZIZZI",
                fix_position=Position3D(40.1000, -74.8500, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 10000
                ),
                speed_constraint=SpeedConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 250
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="OXMAN",
                fix_position=Position3D(40.0333, -74.9333, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 7000
                ),
            ),
            ProcedureLeg(
                sequence=12,
                leg_type=LegType.TF,
                fix_identifier="CRDNL",
                fix_position=Position3D(39.9500, -75.1500, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 4000
                ),
            ),
        ],
    )
    stars["JIIMS4"] = jiims4

    # SPUDS SEVEN (RNAV) - Southwest arrivals
    spuds7 = STAR(
        identifier="SPUDS7",
        name="SPUDS SEVEN",
        airport_icao="KPHL",
        computer_code="SPUDS7",
        transitions=[
            ProcedureTransition(
                name="SPUDS",
                transition_type="enroute",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.IF,
                        fix_identifier="SPUDS",
                        fix_position=Position3D(39.6000, -75.5000, 0),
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
                fix_identifier="MIKAH",
                fix_position=Position3D(39.6667, -75.4333, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 10000
                ),
                speed_constraint=SpeedConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 250
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="FATIR",
                fix_position=Position3D(39.7333, -75.3667, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 7000
                ),
            ),
            ProcedureLeg(
                sequence=12,
                leg_type=LegType.TF,
                fix_identifier="DREEM",
                fix_position=Position3D(39.7833, -75.3000, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 5000
                ),
            ),
        ],
    )
    stars["SPUDS7"] = spuds7

    # PAATS FOUR (RNAV) - South arrivals
    paats4 = STAR(
        identifier="PAATS4",
        name="PAATS FOUR",
        airport_icao="KPHL",
        computer_code="PAATS4",
        transitions=[
            # TERRI transition
            ProcedureTransition(
                name="TERRI",
                transition_type="enroute",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.IF,
                        fix_identifier="TERRI",
                        fix_position=Position3D(39.5000, -75.0833, 0),
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 10000
                        ),
                    ),
                    ProcedureLeg(
                        sequence=2,
                        leg_type=LegType.TF,
                        fix_identifier="PAATS",
                        fix_position=Position3D(39.5500, -75.2000, 0),
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="HEKMN",
                fix_position=Position3D(39.6167, -75.2167, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 10000
                ),
                speed_constraint=SpeedConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 250
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="JBERG",
                fix_position=Position3D(39.6833, -75.2333, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 7000
                ),
            ),
            ProcedureLeg(
                sequence=12,
                leg_type=LegType.TF,
                fix_identifier="FLAWL",
                fix_position=Position3D(39.7500, -75.2500, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 5000
                ),
            ),
        ],
    )
    stars["PAATS4"] = paats4

    return stars


def create_phl_sids() -> dict[str, SID]:
    """Create Philadelphia International Airport departure procedures."""
    sids = {}

    # PHILADELPHIA FOUR - Conventional departure
    phila4 = SID(
        identifier="PHILA4",
        name="PHILADELPHIA FOUR",
        airport_icao="KPHL",
        computer_code="PHILA4",
        transitions=[
            # 09R departure
            ProcedureTransition(
                name="09R",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=91.0,
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 500
                        ),
                    ),
                    ProcedureLeg(
                        sequence=2,
                        leg_type=LegType.TF,
                        fix_identifier="PHL",
                        fix_position=Position3D(39.8719, -75.2411, 0),
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 2000
                        ),
                    ),
                ],
            ),
            # 09L departure
            ProcedureTransition(
                name="09L",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=91.0,
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 500
                        ),
                    ),
                    ProcedureLeg(
                        sequence=2,
                        leg_type=LegType.TF,
                        fix_identifier="PHL",
                        fix_position=Position3D(39.8719, -75.2411, 0),
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 2000
                        ),
                    ),
                ],
            ),
            # 27L departure
            ProcedureTransition(
                name="27L",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=271.0,
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 500
                        ),
                    ),
                    ProcedureLeg(
                        sequence=2,
                        leg_type=LegType.TF,
                        fix_identifier="PHL",
                        fix_position=Position3D(39.8719, -75.2411, 0),
                    ),
                ],
            ),
            # 27R departure
            ProcedureTransition(
                name="27R",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=271.0,
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 500
                        ),
                    ),
                    ProcedureLeg(
                        sequence=2,
                        leg_type=LegType.TF,
                        fix_identifier="PHL",
                        fix_position=Position3D(39.8719, -75.2411, 0),
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="PHL",
                fix_position=Position3D(39.8719, -75.2411, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 3000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="KRISY",
                fix_position=Position3D(39.9000, -75.1500, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 4000
                ),
            ),
            ProcedureLeg(
                sequence=12,
                leg_type=LegType.TF,
                fix_identifier="DUMMR",
                fix_position=Position3D(39.9500, -75.0500, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 5000
                ),
            ),
        ],
    )
    sids["PHILA4"] = phila4

    # JIIMS FOUR departure - To NYC area
    jiims4_dep = SID(
        identifier="JIIMS4",
        name="JIIMS FOUR",
        airport_icao="KPHL",
        computer_code="JIIMS4",
        transitions=[
            # 09R/09L departures
            ProcedureTransition(
                name="09R",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=91.0,
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 500
                        ),
                    ),
                ],
            ),
            ProcedureTransition(
                name="09L",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=91.0,
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 500
                        ),
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="GREKO",
                fix_position=Position3D(39.9333, -75.1667, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 3000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="DUNKK",
                fix_position=Position3D(39.9833, -75.0833, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 5000
                ),
            ),
            ProcedureLeg(
                sequence=12,
                leg_type=LegType.TF,
                fix_identifier="WEVOL",
                fix_position=Position3D(40.0333, -75.0000, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 7000
                ),
            ),
            ProcedureLeg(
                sequence=13,
                leg_type=LegType.TF,
                fix_identifier="JIIMS",
                fix_position=Position3D(40.1667, -74.7667, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 10000
                ),
            ),
        ],
    )
    sids["JIIMS4_DEP"] = jiims4_dep

    # BOJID FOUR departure - West departures
    bojid4_dep = SID(
        identifier="BOJID4",
        name="BOJID FOUR",
        airport_icao="KPHL",
        computer_code="BOJID4",
        transitions=[
            # 27L/27R departures
            ProcedureTransition(
                name="27L",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=271.0,
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 500
                        ),
                    ),
                ],
            ),
            ProcedureTransition(
                name="27R",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=271.0,
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 500
                        ),
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="DUTCH",
                fix_position=Position3D(39.8500, -75.3500, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 2000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="ESENT",
                fix_position=Position3D(39.8833, -75.4167, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 4000
                ),
            ),
            ProcedureLeg(
                sequence=12,
                leg_type=LegType.TF,
                fix_identifier="MEAZL",
                fix_position=Position3D(39.9167, -75.5000, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 6000
                ),
            ),
            ProcedureLeg(
                sequence=13,
                leg_type=LegType.TF,
                fix_identifier="BOJID",
                fix_position=Position3D(40.0167, -75.6500, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 10000
                ),
            ),
        ],
    )
    sids["BOJID4_DEP"] = bojid4_dep

    # SPUDS SEVEN departure - Southwest departures
    spuds7_dep = SID(
        identifier="SPUDS7",
        name="SPUDS SEVEN",
        airport_icao="KPHL",
        computer_code="SPUDS7",
        transitions=[
            # 17/35 departures
            ProcedureTransition(
                name="17",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=170.0,
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 500
                        ),
                    ),
                ],
            ),
            ProcedureTransition(
                name="27L",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=271.0,
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 500
                        ),
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="BLEWS",
                fix_position=Position3D(39.8167, -75.3000, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 2000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="GARDS",
                fix_position=Position3D(39.7500, -75.3833, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 4000
                ),
            ),
            ProcedureLeg(
                sequence=12,
                leg_type=LegType.TF,
                fix_identifier="ROBRT",
                fix_position=Position3D(39.6833, -75.4500, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 6000
                ),
            ),
            ProcedureLeg(
                sequence=13,
                leg_type=LegType.TF,
                fix_identifier="SPUDS",
                fix_position=Position3D(39.6000, -75.5000, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 10000
                ),
            ),
        ],
    )
    sids["SPUDS7_DEP"] = spuds7_dep

    return sids


def create_phl_approaches() -> dict[str, Approach]:
    """Create Philadelphia International Airport approach procedures."""
    approaches = {}

    # ILS RWY 27L
    ils_27l = Approach(
        identifier="I27L",
        name="ILS RWY 27L",
        airport_icao="KPHL",
        runway="27L",
        approach_type=ApproachType.ILS,
        final_approach_course=271.0,
        glideslope_angle=3.0,
        threshold_crossing_height=50,
        decision_altitude=200,
        visibility_minimum=0.5,
        computer_code="I27L",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="CYRIL",
                fix_position=Position3D(39.9000, -75.3333, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 4000
                ),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="JEFFY",
                fix_position=Position3D(39.8667, -75.3167, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 3000
                ),
                intermediate_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="WOODY",
                fix_position=Position3D(39.8833, -75.3333, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 2000
                ),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=4,
                leg_type=LegType.TF,
                fix_identifier="RW27L",
                fix_position=Position3D(39.8750, -75.2072, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=271.0,
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 2000
                ),
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="PHIFE",
                fix_position=Position3D(39.9000, -75.2833, 0),
            ),
        ],
    )
    approaches["I27L"] = ils_27l

    # ILS RWY 27R
    ils_27r = Approach(
        identifier="I27R",
        name="ILS RWY 27R",
        airport_icao="KPHL",
        runway="27R",
        approach_type=ApproachType.ILS,
        final_approach_course=271.0,
        glideslope_angle=3.0,
        threshold_crossing_height=50,
        decision_altitude=200,
        visibility_minimum=0.5,
        computer_code="I27R",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="CYRIL",
                fix_position=Position3D(39.9000, -75.3333, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 4000
                ),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="WOODY",
                fix_position=Position3D(39.8833, -75.3333, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 2500
                ),
                intermediate_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="STUBY",
                fix_position=Position3D(39.8167, -75.3667, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 1800
                ),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=4,
                leg_type=LegType.TF,
                fix_identifier="RW27R",
                fix_position=Position3D(39.8690, -75.2112, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=271.0,
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 2000
                ),
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="PHIFE",
                fix_position=Position3D(39.9000, -75.2833, 0),
            ),
        ],
    )
    approaches["I27R"] = ils_27r

    # ILS RWY 09R
    ils_09r = Approach(
        identifier="I09R",
        name="ILS RWY 09R",
        airport_icao="KPHL",
        runway="09R",
        approach_type=ApproachType.ILS,
        final_approach_course=91.0,
        glideslope_angle=3.0,
        threshold_crossing_height=50,
        decision_altitude=200,
        visibility_minimum=0.5,
        computer_code="I09R",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="CRDNL",
                fix_position=Position3D(39.9500, -75.1500, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 4000
                ),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="BRDGE",
                fix_position=Position3D(39.8500, -75.1500, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 2500
                ),
                intermediate_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="TRAKK",
                fix_position=Position3D(39.8333, -75.1333, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 1800
                ),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=4,
                leg_type=LegType.TF,
                fix_identifier="RW09R",
                fix_position=Position3D(39.8750, -75.2750, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=91.0,
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 2000
                ),
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="ADOCK",
                fix_position=Position3D(39.8667, -75.2000, 0),
            ),
        ],
    )
    approaches["I09R"] = ils_09r

    # ILS RWY 09L
    ils_09l = Approach(
        identifier="I09L",
        name="ILS RWY 09L",
        airport_icao="KPHL",
        runway="09L",
        approach_type=ApproachType.ILS,
        final_approach_course=91.0,
        glideslope_angle=3.0,
        threshold_crossing_height=50,
        decision_altitude=200,
        visibility_minimum=0.5,
        computer_code="I09L",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="CRDNL",
                fix_position=Position3D(39.9500, -75.1500, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 4000
                ),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="TRAKK",
                fix_position=Position3D(39.8333, -75.1333, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 2500
                ),
                intermediate_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="BRDGE",
                fix_position=Position3D(39.8500, -75.1500, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 1800
                ),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=4,
                leg_type=LegType.TF,
                fix_identifier="RW09L",
                fix_position=Position3D(39.8690, -75.2650, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=91.0,
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 2000
                ),
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="ADOCK",
                fix_position=Position3D(39.8667, -75.2000, 0),
            ),
        ],
    )
    approaches["I09L"] = ils_09l

    # ILS RWY 17
    ils_17 = Approach(
        identifier="I17",
        name="ILS RWY 17",
        airport_icao="KPHL",
        runway="17",
        approach_type=ApproachType.ILS,
        final_approach_course=170.0,
        glideslope_angle=3.0,
        threshold_crossing_height=50,
        decision_altitude=250,
        visibility_minimum=0.75,
        computer_code="I17",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="SEPTA",
                fix_position=Position3D(40.0333, -75.2333, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 4000
                ),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="BIGGS",
                fix_position=Position3D(39.9833, -75.3167, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 2500
                ),
                intermediate_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.CF,
                course=170.0,
                fix_identifier="RW17",
                fix_position=Position3D(39.8820, -75.2360, 0),
                final_approach_fix=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=170.0,
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 2000
                ),
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="PHIFE",
                fix_position=Position3D(39.9000, -75.2833, 0),
            ),
        ],
    )
    approaches["I17"] = ils_17

    return approaches
