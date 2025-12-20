"""HPN (Westchester County Airport) Procedures - Corporate/Business Aviation."""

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


def create_hpn_sids() -> dict[str, SID]:
    """Create HPN departure procedures for corporate/business traffic."""
    sids = {}

    # WESTCHESTER ONE departure
    hpn1 = SID(
        identifier="HPN1",
        name="WESTCHESTER ONE",
        airport_icao="KHPN",
        computer_code="HPN1",
        transitions=[
            # Runway 16 transition
            ProcedureTransition(
                name="16",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=160.0,
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 1000
                        ),
                    ),
                    ProcedureLeg(
                        sequence=2,
                        leg_type=LegType.TF,
                        fix_identifier="HAAYS",
                        fix_position=Position3D(41.1167, -73.8333, 0),
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 2000
                        ),
                    ),
                ],
            ),
            # Runway 34 transition
            ProcedureTransition(
                name="34",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=340.0,
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 1000
                        ),
                    ),
                ],
            ),
            # Runway 11 transition
            ProcedureTransition(
                name="11",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=110.0,
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 1000
                        ),
                    ),
                ],
            ),
            # Runway 29 transition
            ProcedureTransition(
                name="29",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=290.0,
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 1000
                        ),
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="HAAYS",
                fix_position=Position3D(41.1167, -73.8333, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 3000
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
    sids["HPN1"] = hpn1

    # CLOWD TWO departure (south/west)
    clowd2 = SID(
        identifier="CLOWD2",
        name="CLOWD TWO",
        airport_icao="KHPN",
        computer_code="CLOWD2",
        transitions=[
            ProcedureTransition(
                name="16",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=160.0,
                    ),
                ],
            ),
            ProcedureTransition(
                name="34",
                transition_type="runway",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.VI,
                        course=340.0,
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="CLOWD",
                fix_position=Position3D(40.9500, -73.8000, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 2000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="LANNA",
                fix_position=Position3D(40.8333, -73.9000, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 4000
                ),
            ),
        ],
    )
    sids["CLOWD2"] = clowd2

    return sids


def create_hpn_stars() -> dict[str, STAR]:
    """Create HPN arrival procedures."""
    stars = {}

    # DANBY THREE arrival (from south)
    danby3 = STAR(
        identifier="DANBY3",
        name="DANBY THREE",
        airport_icao="KHPN",
        computer_code="DANBY3",
        transitions=[
            ProcedureTransition(
                name="DANBY",
                transition_type="enroute",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.IF,
                        fix_identifier="DANBY",
                        fix_position=Position3D(40.8500, -73.7000, 0),
                    ),
                    ProcedureLeg(
                        sequence=2,
                        leg_type=LegType.TF,
                        fix_identifier="VALRE",
                        fix_position=Position3D(40.9500, -73.7500, 0),
                        altitude_constraint=AltitudeConstraint(
                            AltitudeConstraintType.AT_OR_ABOVE, 4000
                        ),
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="HPNER",
                fix_position=Position3D(41.0333, -73.7333, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 4000
                ),
                speed_constraint=SpeedConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 200
                ),
            ),
        ],
    )
    stars["DANBY3"] = danby3

    # JUDDS TWO arrival (from north)
    judds2 = STAR(
        identifier="JUDDS2",
        name="JUDDS TWO",
        airport_icao="KHPN",
        computer_code="JUDDS2",
        transitions=[
            ProcedureTransition(
                name="JUDDS",
                transition_type="enroute",
                legs=[
                    ProcedureLeg(
                        sequence=1,
                        leg_type=LegType.IF,
                        fix_identifier="JUDDS",
                        fix_position=Position3D(41.4500, -73.7500, 0),
                    ),
                ],
            ),
        ],
        common_route=[
            ProcedureLeg(
                sequence=10,
                leg_type=LegType.TF,
                fix_identifier="KORRY",
                fix_position=Position3D(41.3500, -73.8500, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 6000
                ),
            ),
            ProcedureLeg(
                sequence=11,
                leg_type=LegType.TF,
                fix_identifier="HPNER",
                fix_position=Position3D(41.0333, -73.7333, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 3000
                ),
            ),
        ],
    )
    stars["JUDDS2"] = judds2

    return stars


def create_hpn_approaches() -> dict[str, Approach]:
    """Create HPN approach procedures."""
    approaches = {}

    # ILS RWY 16 (only ILS at HPN)
    ils_16 = Approach(
        identifier="I16",
        name="ILS RWY 16",
        airport_icao="KHPN",
        runway="16",
        approach_type=ApproachType.ILS,
        final_approach_course=160.0,
        glideslope_angle=3.0,
        threshold_crossing_height=55,
        decision_altitude=639,  # 200ft AGL + 439ft elevation
        visibility_minimum=0.5,
        computer_code="I16",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="HPNER",
                fix_position=Position3D(41.0333, -73.7333, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="COPLY",
                fix_position=Position3D(41.1167, -73.6833, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 2500
                ),
                intermediate_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="DREEM",
                fix_position=Position3D(41.0900, -73.7000, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=4,
                leg_type=LegType.TF,
                fix_identifier="RW16",
                fix_position=Position3D(41.0570, -73.7127, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=160.0,
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 2000
                ),
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="HAAYS",
                fix_position=Position3D(41.1167, -73.8333, 0),
            ),
        ],
    )
    approaches["I16"] = ils_16

    # RNAV (GPS) RWY 34
    rnav_34 = Approach(
        identifier="R34",
        name="RNAV (GPS) RWY 34",
        airport_icao="KHPN",
        runway="34",
        approach_type=ApproachType.RNAV_GPS,
        final_approach_course=340.0,
        glideslope_angle=3.0,
        threshold_crossing_height=50,
        decision_altitude=None,
        minimum_descent_altitude=980,
        visibility_minimum=1.0,
        computer_code="R34",
        common_route=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.IF,
                fix_identifier="CLOWD",
                fix_position=Position3D(40.9500, -73.8000, 0),
                initial_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=2,
                leg_type=LegType.TF,
                fix_identifier="YANNI",
                fix_position=Position3D(41.0167, -73.7500, 0),
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 2500
                ),
                intermediate_fix=True,
            ),
            ProcedureLeg(
                sequence=3,
                leg_type=LegType.TF,
                fix_identifier="BUZRD",
                fix_position=Position3D(41.0400, -73.7200, 0),
                final_approach_fix=True,
            ),
            ProcedureLeg(
                sequence=4,
                leg_type=LegType.TF,
                fix_identifier="RW34",
                fix_position=Position3D(41.0770, -73.7025, 0),
                missed_approach_point=True,
            ),
        ],
        missed_approach=[
            ProcedureLeg(
                sequence=1,
                leg_type=LegType.VA,
                course=340.0,
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 2000
                ),
            ),
        ],
    )
    approaches["R34"] = rnav_34

    return approaches
