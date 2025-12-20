"""LGA (LaGuardia Airport) Procedures."""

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


def create_lga_sids() -> dict[str, SID]:
    """Create LGA departure procedures."""
    sids = {}

    # FLUSHING NINE departure
    flushing9 = SID(
        identifier="FLUSH9",
        name="FLUSHING NINE",
        airport_icao="KLGA",
        computer_code="FLUSH9",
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
                            AltitudeConstraintType.AT_OR_ABOVE, 500
                        ),
                    ),
                    ProcedureLeg(
                        sequence=2,
                        leg_type=LegType.TF,
                        fix_identifier="LANNA",
                        fix_position=Position3D(40.8333, -73.9000, 0),
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 2000
                        ),
                    ),
                ],
            ),
            # Runway 13 transition
            ProcedureTransition(
                name="13",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=130.0,
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 500
                        ),
                    ),
                    ProcedureLeg(
                        sequence=2,
                        leg_type=LegType.TF,
                        fix_identifier="GLDMN",
                        fix_position=Position3D(40.7333, -73.7833, 0),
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
                            AltitudeConstraintType.AT, 500
                        ),
                    ),
                ],
            ),
            # Runway 31 transition
            ProcedureTransition(
                name="31",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VA,
                        course=310.0,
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
                fix_identifier="LANNA",
                fix_position=Position3D(40.8333, -73.9000, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 2000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="FLUSHING",
                fix_position=Position3D(40.8500, -73.8333, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 3000
                ),
            ),
        ],
    )
    sids["FLUSH9"] = flushing9

    # WHITESTONE SIX departure
    whitestone6 = SID(
        identifier="WHTSN6",
        name="WHITESTONE SIX",
        airport_icao="KLGA",
        computer_code="WHTSN6",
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
                name="13",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=130.0,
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
            ProcedureTransition(
                name="31",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VA,
                        course=310.0,
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="WHITESTONE",
                fix_position=Position3D(40.8167, -73.8167, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 2000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="GREKI",
                fix_position=Position3D(41.3333, -73.9500, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 5000
                ),
            ),
        ],
    )
    sids["WHTSN6"] = whitestone6

    return sids


def create_lga_stars() -> dict[str, STAR]:
    """Create LGA arrival procedures."""
    stars = {}

    # TNNIS THREE arrival
    tnnis3 = STAR(
        identifier="TNNIS3",
        name="TNNIS THREE",
        airport_icao="KLGA",
        computer_code="TNNIS3",
        transitions=[
            # From southwest
            ProcedureTransition(
                name="TNNIS",
                transition_type="enroute",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.IF,
                        fix_identifier="TNNIS",
                        fix_position=Position3D(40.5000, -74.1500, 0),
                    ),
                    ProcedureLeg(
                        sequence=2,
                        leg_type=LegType.TF,
                        fix_identifier="ROBER",
                        fix_position=Position3D(40.6500, -74.0000, 0),
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 8000
                        ),
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="HAARP",
                fix_position=Position3D(40.7167, -73.9333, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 7000
                ),
                speed_constraint=SpeedConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 210
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="CNRSE",
                fix_position=Position3D(40.7500, -73.9000, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 4000
                ),
            ),
        ],
    )
    stars["TNNIS3"] = tnnis3

    # KORRY FOUR arrival
    korry4 = STAR(
        identifier="KORRY4",
        name="KORRY FOUR",
        airport_icao="KLGA",
        computer_code="KORRY4",
        transitions=[
            # From north
            ProcedureTransition(
                name="KORRY",
                transition_type="enroute",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.IF,
                        fix_identifier="KORRY",
                        fix_position=Position3D(41.3500, -73.8500, 0),
                    ),
                ],
            ),
            # HAAYS transition
            ProcedureTransition(
                name="HAAYS",
                transition_type="enroute",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.IF,
                        fix_identifier="HAAYS",
                        fix_position=Position3D(41.1167, -74.0500, 0),
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="VALRE",
                fix_position=Position3D(40.9500, -73.9000, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 10000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="CIMBL",
                fix_position=Position3D(40.8333, -73.8667, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 5000
                ),
            ),
        ],
    )
    stars["KORRY4"] = korry4

    return stars


def create_lga_approaches() -> dict[str, Approach]:
    """Create LGA approach procedures."""
    approaches = {}

    # ILS 22 (ILS available on runway 22)
    ils_22 = Approach(
        identifier="I22",
        name="ILS RWY 22",
        airport_icao="KLGA",
        runway="22",
        approach_type=ApproachType.ILS,
        final_approach_course=224.0,
        glideslope_angle=3.0,
        threshold_crossing_height=54,
        decision_altitude=222,
        visibility_minimum=0.5,
        computer_code="I22",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="CIMBL",
                fix_position=Position3D(40.8333, -73.8667, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="HAARP",
                fix_position=Position3D(40.8167, -73.8500, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 2000
                ),
                intermediate_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="CUTTA",
                fix_position=Position3D(40.8000, -73.8667, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=4,
                leg_type=LegType.TF,
                fix_identifier="RW22",
                fix_position=Position3D(40.7796, -73.8711, 0),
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
                fix_identifier="WNNSB",
                fix_position=Position3D(40.7333, -73.9500, 0),
            ),
        ],
    )
    approaches["I22"] = ils_22

    # ILS 13
    ils_13 = Approach(
        identifier="I13",
        name="ILS RWY 13",
        airport_icao="KLGA",
        runway="13",
        approach_type=ApproachType.ILS,
        final_approach_course=130.0,
        glideslope_angle=3.0,
        threshold_crossing_height=52,
        decision_altitude=222,
        visibility_minimum=0.5,
        computer_code="I13",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="CNRSE",
                fix_position=Position3D(40.7667, -73.8000, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="GLDMN",
                fix_position=Position3D(40.8000, -73.8333, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 2000
                ),
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="ZELMA",
                fix_position=Position3D(40.8167, -73.8500, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=4,
                leg_type=LegType.TF,
                fix_identifier="RW13",
                fix_position=Position3D(40.7831, -73.8681, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=130.0,
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 2000
                ),
            ),
        ],
    )
    approaches["I13"] = ils_13

    # ILS 31
    ils_31 = Approach(
        identifier="I31",
        name="ILS RWY 31",
        airport_icao="KLGA",
        runway="31",
        approach_type=ApproachType.ILS,
        final_approach_course=310.0,
        glideslope_angle=3.0,
        threshold_crossing_height=50,
        decision_altitude=222,
        visibility_minimum=0.5,
        computer_code="I31",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="RNGRR",
                fix_position=Position3D(40.7167, -73.8000, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="CLAWW",
                fix_position=Position3D(40.7333, -73.8333, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 2000
                ),
                intermediate_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="HABRB",
                fix_position=Position3D(40.7500, -73.8500, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=4,
                leg_type=LegType.TF,
                fix_identifier="RW31",
                fix_position=Position3D(40.7702, -73.8787, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=310.0,
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 2000
                ),
            ),
        ],
    )
    approaches["I31"] = ils_31

    # RNAV 04 (No ILS on runway 04)
    rnav_04 = Approach(
        identifier="R04",
        name="RNAV (GPS) RWY 04",
        airport_icao="KLGA",
        runway="04",
        approach_type=ApproachType.RNAV_GPS,
        final_approach_course=44.0,
        glideslope_angle=3.0,
        threshold_crossing_height=50,
        decision_altitude=None,  # Non-precision approach
        minimum_descent_altitude=580,  # MDA for LNAV
        visibility_minimum=1.0,  # Higher viz minimum for RNAV
        computer_code="R04",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="DEFNE",
                fix_position=Position3D(40.7000, -73.9500, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="MINKS",
                fix_position=Position3D(40.7333, -73.9167, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 2000
                ),
                intermediate_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="FRAKL",
                fix_position=Position3D(40.7500, -73.9000, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=4,
                leg_type=LegType.TF,
                fix_identifier="RW04",
                fix_position=Position3D(40.7739, -73.8758, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=44.0,
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 2000
                ),
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="LANNA",
                fix_position=Position3D(40.8333, -73.9000, 0),
            ),
        ],
    )
    approaches["R04"] = rnav_04

    return approaches
