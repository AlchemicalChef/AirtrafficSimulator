"""TEB (Teterboro Airport) Procedures - General Aviation / Business Aviation."""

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


def create_teb_sids() -> dict[str, SID]:
    """Create TEB departure procedures for corporate/GA traffic."""
    sids = {}

    # TETERBORO ONE departure
    teb1 = SID(
        identifier="TEB1",
        name="TETERBORO ONE",
        airport_icao="KTEB",
        computer_code="TEB1",
        transitions=[
            # Runway 01 transition
            ProcedureTransition(
                name="01",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=10.0,
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 500
                        ),
                    ),
                    ProcedureLeg(
                        sequence=2,
                        leg_type=LegType.TF,
                        fix_identifier="DANDY",
                        fix_position=Position3D(40.9000, -74.0500, 0),
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 2000
                        ),
                    ),
                ],
            ),
            # Runway 06 transition
            ProcedureTransition(
                name="06",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=60.0,
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 500
                        ),
                    ),
                ],
            ),
            # Runway 19 transition
            ProcedureTransition(
                name="19",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VA,
                        course=190.0,
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT, 500
                        ),
                    ),
                ],
            ),
            # Runway 24 transition
            ProcedureTransition(
                name="24",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VA,
                        course=240.0,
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
                fix_identifier="WENTZ",
                fix_position=Position3D(40.9500, -74.0833, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 2000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="COATE",
                fix_position=Position3D(41.2833, -74.3667, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 4000
                ),
            ),
        ],
    )
    sids["TEB1"] = teb1

    # RUUDY TWO departure (south/west departures)
    ruudy2 = SID(
        identifier="RUUDY2",
        name="RUUDY TWO",
        airport_icao="KTEB",
        computer_code="RUUDY2",
        transitions=[
            ProcedureTransition(
                name="01",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=10.0,
                    ),
                ],
            ),
            ProcedureTransition(
                name="06",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=60.0,
                    ),
                ],
            ),
            ProcedureTransition(
                name="19",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VA,
                        course=190.0,
                    ),
                ],
            ),
            ProcedureTransition(
                name="24",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VA,
                        course=240.0,
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="RUUDY",
                fix_position=Position3D(40.7667, -74.1667, 0),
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
    sids["RUUDY2"] = ruudy2

    return sids


def create_teb_stars() -> dict[str, STAR]:
    """Create TEB arrival procedures."""
    stars = {}

    # GAYEL THREE arrival (from south/west)
    gayel3 = STAR(
        identifier="GAYEL3",
        name="GAYEL THREE",
        airport_icao="KTEB",
        computer_code="GAYEL3",
        transitions=[
            # From southwest
            ProcedureTransition(
                name="GAYEL",
                transition_type="enroute",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.IF,
                        fix_identifier="GAYEL",
                        fix_position=Position3D(40.4500, -74.5000, 0),
                    ),
                    ProcedureLeg(
                        sequence=2,
                        leg_type=LegType.TF,
                        fix_identifier="RUUDY",
                        fix_position=Position3D(40.7667, -74.1667, 0),
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 6000
                        ),
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="TEBOR",
                fix_position=Position3D(40.8333, -74.1000, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 5000
                ),
                speed_constraint=SpeedConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 200
                ),
            ),
        ],
    )
    stars["GAYEL3"] = gayel3

    # PARKE TWO arrival (from north)
    parke2 = STAR(
        identifier="PARKE2",
        name="PARKE TWO",
        airport_icao="KTEB",
        computer_code="PARKE2",
        transitions=[
            # From north
            ProcedureTransition(
                name="PARKE",
                transition_type="enroute",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.IF,
                        fix_identifier="PARKE",
                        fix_position=Position3D(41.2000, -74.0000, 0),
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
                fix_identifier="WENTZ",
                fix_position=Position3D(40.9500, -74.0833, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 7000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="TEBOR",
                fix_position=Position3D(40.8333, -74.1000, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 4000
                ),
            ),
        ],
    )
    stars["PARKE2"] = parke2

    return stars


def create_teb_approaches() -> dict[str, Approach]:
    """Create TEB approach procedures - all RNAV (no ILS)."""
    approaches = {}

    # RNAV (GPS) RWY 01
    rnav_01 = Approach(
        identifier="R01",
        name="RNAV (GPS) RWY 01",
        airport_icao="KTEB",
        runway="01",
        approach_type=ApproachType.RNAV_GPS,
        final_approach_course=10.0,
        glideslope_angle=3.0,
        threshold_crossing_height=50,
        decision_altitude=None,
        minimum_descent_altitude=560,
        visibility_minimum=1.0,
        computer_code="R01",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="TEBOR",
                fix_position=Position3D(40.8333, -74.1000, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="JETTT",
                fix_position=Position3D(40.8167, -74.0833, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 2000
                ),
                intermediate_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="CEEDS",
                fix_position=Position3D(40.8300, -74.0667, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=4,
                leg_type=LegType.TF,
                fix_identifier="RW01",
                fix_position=Position3D(40.8401, -74.0638, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=10.0,
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 2000
                ),
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="WENTZ",
                fix_position=Position3D(40.9500, -74.0833, 0),
            ),
        ],
    )
    approaches["R01"] = rnav_01

    # RNAV (GPS) RWY 06
    rnav_06 = Approach(
        identifier="R06",
        name="RNAV (GPS) RWY 06",
        airport_icao="KTEB",
        runway="06",
        approach_type=ApproachType.RNAV_GPS,
        final_approach_course=60.0,
        glideslope_angle=3.0,
        threshold_crossing_height=50,
        decision_altitude=None,
        minimum_descent_altitude=580,
        visibility_minimum=1.0,
        computer_code="R06",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="RUUDY",
                fix_position=Position3D(40.7667, -74.1667, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="VINGS",
                fix_position=Position3D(40.8200, -74.1200, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 2000
                ),
                intermediate_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="GIMEE",
                fix_position=Position3D(40.8350, -74.0900, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=4,
                leg_type=LegType.TF,
                fix_identifier="RW06",
                fix_position=Position3D(40.8467, -74.0708, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=60.0,
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 2000
                ),
            ),
        ],
    )
    approaches["R06"] = rnav_06

    # RNAV (GPS) RWY 19
    rnav_19 = Approach(
        identifier="R19",
        name="RNAV (GPS) RWY 19",
        airport_icao="KTEB",
        runway="19",
        approach_type=ApproachType.RNAV_GPS,
        final_approach_course=190.0,
        glideslope_angle=3.0,
        threshold_crossing_height=50,
        decision_altitude=None,
        minimum_descent_altitude=540,
        visibility_minimum=1.0,
        computer_code="R19",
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
                fix_identifier="HAAYS",
                fix_position=Position3D(40.9000, -74.0700, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 2500
                ),
                intermediate_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="PALEO",
                fix_position=Position3D(40.8700, -74.0620, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=4,
                leg_type=LegType.TF,
                fix_identifier="RW19",
                fix_position=Position3D(40.8601, -74.0578, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=190.0,
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 2000
                ),
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="RUUDY",
                fix_position=Position3D(40.7667, -74.1667, 0),
            ),
        ],
    )
    approaches["R19"] = rnav_19

    # RNAV (GPS) RWY 24
    rnav_24 = Approach(
        identifier="R24",
        name="RNAV (GPS) RWY 24",
        airport_icao="KTEB",
        runway="24",
        approach_type=ApproachType.RNAV_GPS,
        final_approach_course=240.0,
        glideslope_angle=3.0,
        threshold_crossing_height=50,
        decision_altitude=None,
        minimum_descent_altitude=600,
        visibility_minimum=1.0,
        computer_code="R24",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="TEBOR",
                fix_position=Position3D(40.8333, -74.1000, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="BOSCO",
                fix_position=Position3D(40.8650, -74.0300, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 2500
                ),
                intermediate_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="PLADO",
                fix_position=Position3D(40.8600, -74.0400, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=4,
                leg_type=LegType.TF,
                fix_identifier="RW24",
                fix_position=Position3D(40.8535, -74.0508, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=240.0,
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 2000
                ),
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="WENTZ",
                fix_position=Position3D(40.9500, -74.0833, 0),
            ),
        ],
    )
    approaches["R24"] = rnav_24

    return approaches
