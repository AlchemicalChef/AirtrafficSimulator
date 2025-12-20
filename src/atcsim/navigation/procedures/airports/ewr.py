"""EWR (Newark Liberty International) Procedures."""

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


def create_ewr_sids() -> dict[str, SID]:
    """Create EWR departure procedures."""
    sids = {}

    # NEWARK THREE departure
    newark3 = SID(
        identifier="NEWRK3",
        name="NEWARK THREE",
        airport_icao="KEWR",
        computer_code="NEWRK3",
        transitions=[
            # Runway 04L transition
            ProcedureTransition(
                name="04L",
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
                        fix_position=Position3D(40.8333, -74.0167, 0),
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 2000
                        ),
                    ),
                ],
            ),
            # Runway 04R transition
            ProcedureTransition(
                name="04R",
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
                        fix_position=Position3D(40.8333, -74.0167, 0),
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 2000
                        ),
                    ),
                ],
            ),
            # Runway 22L transition
            ProcedureTransition(
                name="22L",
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
                    ProcedureLeg(
                        sequence=2,
                        leg_type=LegType.TF,
                        fix_identifier="COATE",
                        fix_position=Position3D(41.2833, -74.3667, 0),
                    ),
                ],
            ),
            # Runway 22R transition
            ProcedureTransition(
                name="22R",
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
                    ProcedureLeg(
                        sequence=2,
                        leg_type=LegType.TF,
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
                fix_identifier="COATE",
                fix_position=Position3D(41.2833, -74.3667, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 3000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="ELIOT",
                fix_position=Position3D(41.4167, -74.5833, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 6000
                ),
            ),
        ],
    )
    sids["NEWRK3"] = newark3

    # LINDEN THREE departure
    linden3 = SID(
        identifier="LINDN3",
        name="LINDEN THREE",
        airport_icao="KEWR",
        computer_code="LINDN3",
        transitions=[
            ProcedureTransition(
                name="04L",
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
                name="04R",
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
                name="22L",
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
                name="22R",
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
                fix_identifier="LINDEN",
                fix_position=Position3D(40.6333, -74.2333, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 2000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="BIGGY",
                fix_position=Position3D(40.4667, -74.4333, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 5000
                ),
            ),
        ],
    )
    sids["LINDN3"] = linden3

    return sids


def create_ewr_stars() -> dict[str, STAR]:
    """Create EWR arrival procedures."""
    stars = {}

    # PHLBO FOUR arrival
    phlbo4 = STAR(
        identifier="PHLBO4",
        name="PHLBO FOUR",
        airport_icao="KEWR",
        computer_code="PHLBO4",
        transitions=[
            # From southwest
            ProcedureTransition(
                name="PHLBO",
                transition_type="enroute",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.IF,
                        fix_identifier="PHLBO",
                        fix_position=Position3D(40.0167, -74.8500, 0),
                    ),
                    ProcedureLeg(
                        sequence=2,
                        leg_type=LegType.TF,
                        fix_identifier="TERRI",
                        fix_position=Position3D(40.3000, -74.5500, 0),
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
                fix_identifier="STYLO",
                fix_position=Position3D(40.5000, -74.3333, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 8000
                ),
                speed_constraint=SpeedConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 250
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="DANDY",
                fix_position=Position3D(40.6167, -74.2333, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 5000
                ),
            ),
        ],
    )
    stars["PHLBO4"] = phlbo4

    # BAASS THREE arrival
    baass3 = STAR(
        identifier="BAASS3",
        name="BAASS THREE",
        airport_icao="KEWR",
        computer_code="BAASS3",
        transitions=[
            # From north
            ProcedureTransition(
                name="BAASS",
                transition_type="enroute",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.IF,
                        fix_identifier="BAASS",
                        fix_position=Position3D(41.5000, -74.0833, 0),
                    ),
                ],
            ),
            # GREKI transition
            ProcedureTransition(
                name="GREKI",
                transition_type="enroute",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.IF,
                        fix_identifier="GREKI",
                        fix_position=Position3D(41.3333, -73.9500, 0),
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="WEARD",
                fix_position=Position3D(41.1000, -74.0500, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 12000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="MUGZY",
                fix_position=Position3D(40.8500, -74.1000, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 6000
                ),
            ),
        ],
    )
    stars["BAASS3"] = baass3

    return stars


def create_ewr_approaches() -> dict[str, Approach]:
    """Create EWR approach procedures."""
    approaches = {}

    # ILS 04L
    ils_04l = Approach(
        identifier="I04L",
        name="ILS RWY 04L",
        airport_icao="KEWR",
        runway="04L",
        approach_type=ApproachType.ILS,
        final_approach_course=44.0,
        glideslope_angle=3.0,
        threshold_crossing_height=54,
        decision_altitude=218,
        visibility_minimum=0.5,
        computer_code="I04L",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="TORBY",
                fix_position=Position3D(40.5500, -74.3333, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="DANDY",
                fix_position=Position3D(40.6167, -74.2833, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 2500
                ),
                intermediate_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="ZIGGI",
                fix_position=Position3D(40.6500, -74.2333, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=4,
                leg_type=LegType.TF,
                fix_identifier="RW04L",
                fix_position=Position3D(40.6821, -74.1857, 0),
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
                fix_identifier="DANDY",
                fix_position=Position3D(40.6167, -74.2833, 0),
            ),
        ],
    )
    approaches["I04L"] = ils_04l

    # ILS 04R
    ils_04r = Approach(
        identifier="I04R",
        name="ILS RWY 04R",
        airport_icao="KEWR",
        runway="04R",
        approach_type=ApproachType.ILS,
        final_approach_course=44.0,
        glideslope_angle=3.0,
        threshold_crossing_height=57,
        decision_altitude=218,
        visibility_minimum=0.5,
        computer_code="I04R",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="TORBY",
                fix_position=Position3D(40.5500, -74.3333, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="GREKO",
                fix_position=Position3D(40.6000, -74.2833, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 2500
                ),
                intermediate_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="JIMBO",
                fix_position=Position3D(40.6333, -74.2333, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=4,
                leg_type=LegType.TF,
                fix_identifier="RW04R",
                fix_position=Position3D(40.6724, -74.1774, 0),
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
        ],
    )
    approaches["I04R"] = ils_04r

    # ILS 22L
    ils_22l = Approach(
        identifier="I22L",
        name="ILS RWY 22L",
        airport_icao="KEWR",
        runway="22L",
        approach_type=ApproachType.ILS,
        final_approach_course=224.0,
        glideslope_angle=3.0,
        threshold_crossing_height=56,
        decision_altitude=248,
        visibility_minimum=0.5,
        computer_code="I22L",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="ROZES",
                fix_position=Position3D(40.8500, -74.0167, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="MUGZY",
                fix_position=Position3D(40.7833, -74.0833, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 3000
                ),
                intermediate_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="SOKLE",
                fix_position=Position3D(40.7333, -74.1333, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=4,
                leg_type=LegType.TF,
                fix_identifier="RW22L",
                fix_position=Position3D(40.6963, -74.1676, 0),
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
        ],
    )
    approaches["I22L"] = ils_22l

    # ILS 22R
    ils_22r = Approach(
        identifier="I22R",
        name="ILS RWY 22R",
        airport_icao="KEWR",
        runway="22R",
        approach_type=ApproachType.ILS,
        final_approach_course=224.0,
        glideslope_angle=3.0,
        threshold_crossing_height=58,
        decision_altitude=280,
        visibility_minimum=0.5,
        computer_code="I22R",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="ROZES",
                fix_position=Position3D(40.8500, -74.0167, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="HEDLY",
                fix_position=Position3D(40.7833, -74.0833, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 3000
                ),
                intermediate_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="SALTY",
                fix_position=Position3D(40.7500, -74.1167, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=4,
                leg_type=LegType.TF,
                fix_identifier="RW22R",
                fix_position=Position3D(40.7058, -74.1545, 0),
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
        ],
    )
    approaches["I22R"] = ils_22r

    return approaches
