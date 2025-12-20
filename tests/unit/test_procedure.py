"""
Tests for instrument flight procedures.

Tests SIDs, STARs, and approach procedures following ARINC 424 conventions.
"""

import pytest
from atcsim.entities.aircraft import Position3D
from atcsim.entities.flight_plan import (
    AltitudeConstraint,
    AltitudeConstraintType,
    SpeedConstraint,
    LegType,
)
from atcsim.navigation.procedures import (
    ProcedureType,
    ApproachType,
    ProcedureLeg,
    ProcedureTransition,
    Procedure,
    SID,
    STAR,
    Approach,
    create_jfk_sids,
    create_jfk_stars,
    create_jfk_approaches,
)


class TestProcedureType:
    """Tests for ProcedureType enumeration."""

    def test_procedure_types_exist(self):
        """Test all procedure types are defined."""
        assert ProcedureType.SID is not None
        assert ProcedureType.STAR is not None
        assert ProcedureType.APPROACH is not None
        assert ProcedureType.MISSED_APPROACH is not None


class TestApproachType:
    """Tests for ApproachType enumeration."""

    def test_precision_approach_types(self):
        """Test precision approach types exist."""
        assert ApproachType.ILS is not None
        assert ApproachType.ILS_CAT_II is not None
        assert ApproachType.ILS_CAT_III is not None

    def test_non_precision_types(self):
        """Test non-precision approach types exist."""
        assert ApproachType.LOC is not None
        assert ApproachType.LOC_BC is not None
        assert ApproachType.VOR is not None
        assert ApproachType.VOR_DME is not None
        assert ApproachType.NDB is not None

    def test_rnav_types(self):
        """Test RNAV approach types exist."""
        assert ApproachType.RNAV_GPS is not None
        assert ApproachType.RNAV_RNP is not None
        assert ApproachType.LPV is not None
        assert ApproachType.LNAV is not None
        assert ApproachType.LNAV_VNAV is not None

    def test_visual_type(self):
        """Test visual approach type exists."""
        assert ApproachType.VISUAL is not None


class TestProcedureLeg:
    """Tests for ProcedureLeg class."""

    @pytest.fixture
    def tf_leg(self):
        """Create a Track-to-Fix leg."""
        return ProcedureLeg(
            sequence=1,
            leg_type=LegType.TF,
            fix_identifier="MERIT",
            fix_position=Position3D(40.5894, -73.3064, 0),
            altitude_constraint=AltitudeConstraint(
                AltitudeConstraintType.AT_OR_ABOVE, 5000
            ),
            speed_constraint=SpeedConstraint(
                AltitudeConstraintType.AT_OR_BELOW, 250
            ),
        )

    def test_leg_creation(self, tf_leg):
        """Test procedure leg basic creation."""
        assert tf_leg.sequence == 1
        assert tf_leg.leg_type == LegType.TF
        assert tf_leg.fix_identifier == "MERIT"
        assert tf_leg.altitude_constraint is not None
        assert tf_leg.speed_constraint is not None

    def test_leg_default_values(self):
        """Test procedure leg default values."""
        leg = ProcedureLeg(sequence=1)
        assert leg.leg_type == LegType.TF
        assert leg.fix_identifier is None
        assert leg.fix_position is None
        assert leg.course is None
        assert leg.distance is None
        assert leg.turn_direction is None
        assert leg.altitude_constraint is None
        assert leg.speed_constraint is None
        assert leg.flyover is False
        assert leg.initial_approach_fix is False
        assert leg.final_approach_fix is False
        assert leg.missed_approach_point is False

    def test_leg_with_course(self):
        """Test leg with course guidance."""
        leg = ProcedureLeg(
            sequence=1,
            leg_type=LegType.CF,
            course=135.0,
            fix_identifier="WAYPOINT",
        )
        assert leg.course == 135.0

    def test_leg_with_arc(self):
        """Test leg with arc data (RF leg)."""
        leg = ProcedureLeg(
            sequence=1,
            leg_type=LegType.RF,
            arc_radius=5.0,
            arc_center_lat=40.5,
            arc_center_lon=-73.5,
            turn_direction="R",
        )
        assert leg.arc_radius == 5.0
        assert leg.turn_direction == "R"

    def test_leg_special_flags(self):
        """Test leg with special flags."""
        leg = ProcedureLeg(
            sequence=1,
            flyover=True,
            initial_approach_fix=True,
            hold_in_lieu_of_pt=True,
        )
        assert leg.flyover is True
        assert leg.initial_approach_fix is True
        assert leg.hold_in_lieu_of_pt is True

    def test_leg_repr(self, tf_leg):
        """Test leg string representation."""
        repr_str = repr(tf_leg)
        assert "1:" in repr_str
        assert "TF" in repr_str
        assert "MERIT" in repr_str

    def test_leg_repr_no_fix(self):
        """Test leg repr without fix identifier."""
        leg = ProcedureLeg(sequence=1, leg_type=LegType.VA, course=180.0)
        repr_str = repr(leg)
        assert "---" in repr_str


class TestProcedureTransition:
    """Tests for ProcedureTransition class."""

    @pytest.fixture
    def runway_transition(self):
        """Create a runway transition."""
        return ProcedureTransition(
            name="13L",
            transition_type="runway",
            legs=[
                ProcedureLeg(
                    sequence=1,
                    leg_type=LegType.VI,
                    course=135.0,
                ),
                ProcedureLeg(
                    sequence=2,
                    leg_type=LegType.TF,
                    fix_identifier="SKORR",
                    fix_position=Position3D(40.5333, -73.6667, 0),
                ),
            ],
        )

    def test_transition_creation(self, runway_transition):
        """Test transition basic creation."""
        assert runway_transition.name == "13L"
        assert runway_transition.transition_type == "runway"
        assert len(runway_transition.legs) == 2

    def test_transition_default_values(self):
        """Test transition default values."""
        trans = ProcedureTransition(name="TEST")
        assert trans.transition_type == "common"
        assert trans.legs == []

    def test_first_fix(self, runway_transition):
        """Test getting first fix of transition."""
        # First leg has no fix, second does
        assert runway_transition.first_fix == "SKORR"

    def test_first_fix_none(self):
        """Test first_fix when no legs have fixes."""
        trans = ProcedureTransition(
            name="TEST",
            legs=[ProcedureLeg(sequence=1, leg_type=LegType.VA)],
        )
        assert trans.first_fix is None

    def test_last_fix(self, runway_transition):
        """Test getting last fix of transition."""
        assert runway_transition.last_fix == "SKORR"

    def test_last_fix_none(self):
        """Test last_fix when no legs have fixes."""
        trans = ProcedureTransition(name="TEST", legs=[])
        assert trans.last_fix is None

    def test_transition_repr(self, runway_transition):
        """Test transition string representation."""
        repr_str = repr(runway_transition)
        assert "13L" in repr_str
        assert "2 legs" in repr_str


class TestProcedure:
    """Tests for base Procedure class."""

    @pytest.fixture
    def procedure(self):
        """Create a base procedure for testing."""
        return Procedure(
            identifier="TEST1",
            name="TEST ONE",
            procedure_type=ProcedureType.SID,
            airport_icao="KJFK",
            computer_code="TEST1",
            transitions=[
                ProcedureTransition(
                    name="13L",
                    transition_type="runway",
                    legs=[
                        ProcedureLeg(sequence=1, fix_identifier="FIX1"),
                    ],
                ),
                ProcedureTransition(
                    name="COATE",
                    transition_type="enroute",
                    legs=[
                        ProcedureLeg(sequence=10, fix_identifier="COATE"),
                    ],
                ),
            ],
            common_route=[
                ProcedureLeg(sequence=5, fix_identifier="COMMON1"),
                ProcedureLeg(sequence=6, fix_identifier="COMMON2"),
            ],
        )

    def test_procedure_creation(self, procedure):
        """Test procedure basic creation."""
        assert procedure.identifier == "TEST1"
        assert procedure.name == "TEST ONE"
        assert procedure.airport_icao == "KJFK"
        assert len(procedure.transitions) == 2
        assert len(procedure.common_route) == 2

    def test_get_transition_found(self, procedure):
        """Test getting transition by name - found."""
        trans = procedure.get_transition("13L")
        assert trans is not None
        assert trans.name == "13L"

    def test_get_transition_case_insensitive(self, procedure):
        """Test transition lookup is case insensitive."""
        trans = procedure.get_transition("coate")
        assert trans is not None
        assert trans.name == "COATE"

    def test_get_transition_not_found(self, procedure):
        """Test getting transition by name - not found."""
        trans = procedure.get_transition("INVALID")
        assert trans is None

    def test_get_runway_transitions(self, procedure):
        """Test getting runway transitions."""
        runway_trans = procedure.get_runway_transitions()
        assert len(runway_trans) == 1
        assert runway_trans[0].name == "13L"

    def test_get_enroute_transitions(self, procedure):
        """Test getting enroute transitions."""
        enroute_trans = procedure.get_enroute_transitions()
        assert len(enroute_trans) == 1
        assert enroute_trans[0].name == "COATE"

    def test_get_full_route_sid(self, procedure):
        """Test getting full route for SID."""
        legs = procedure.get_full_route(runway_trans="13L", enroute_trans="COATE")
        assert len(legs) == 4  # 1 runway + 2 common + 1 enroute
        # Check sequences are renumbered
        for i, leg in enumerate(legs):
            assert leg.sequence == i + 1

    def test_get_full_route_common_only(self, procedure):
        """Test getting route with common legs only."""
        legs = procedure.get_full_route()
        assert len(legs) == 2
        assert legs[0].fix_identifier == "COMMON1"

    def test_procedure_repr(self, procedure):
        """Test procedure string representation."""
        repr_str = repr(procedure)
        assert "SID" in repr_str
        assert "TEST1" in repr_str
        assert "KJFK" in repr_str


class TestSID:
    """Tests for SID class."""

    @pytest.fixture
    def sid(self):
        """Create a SID for testing."""
        return SID(
            identifier="KENNDY2",
            name="KENNEDY TWO",
            airport_icao="KJFK",
            common_route=[
                ProcedureLeg(sequence=1, fix_identifier="HAPIE"),
                ProcedureLeg(sequence=2, fix_identifier="MERIT"),
            ],
        )

    def test_sid_creation(self, sid):
        """Test SID basic creation."""
        assert sid.identifier == "KENNDY2"
        assert sid.procedure_type == ProcedureType.SID

    def test_sid_post_init(self, sid):
        """Test SID sets procedure type correctly."""
        # Even if we try to set it wrong, post_init should fix it
        sid2 = SID(identifier="TEST")
        assert sid2.procedure_type == ProcedureType.SID

    def test_departure_end(self, sid):
        """Test getting SID departure end."""
        assert sid.departure_end == "MERIT"

    def test_departure_end_no_common_route(self):
        """Test departure_end with no common route."""
        sid = SID(identifier="TEST", common_route=[])
        assert sid.departure_end is None

    def test_departure_end_no_fixes_in_route(self):
        """Test departure_end with legs but no fixes."""
        sid = SID(
            identifier="TEST",
            common_route=[
                ProcedureLeg(sequence=1, leg_type=LegType.VA),
            ],
        )
        assert sid.departure_end is None


class TestSTAR:
    """Tests for STAR class."""

    @pytest.fixture
    def star(self):
        """Create a STAR for testing."""
        return STAR(
            identifier="LENDY6",
            name="LENDY SIX",
            airport_icao="KJFK",
            transitions=[
                ProcedureTransition(
                    name="COATE",
                    transition_type="enroute",
                    legs=[
                        ProcedureLeg(sequence=1, fix_identifier="COATE"),
                        ProcedureLeg(sequence=2, fix_identifier="HAAYS"),
                    ],
                ),
                ProcedureTransition(
                    name="JUDDS",
                    transition_type="enroute",
                    legs=[
                        ProcedureLeg(sequence=1, fix_identifier="JUDDS"),
                    ],
                ),
            ],
        )

    def test_star_creation(self, star):
        """Test STAR basic creation."""
        assert star.identifier == "LENDY6"
        assert star.procedure_type == ProcedureType.STAR

    def test_star_post_init(self, star):
        """Test STAR sets procedure type correctly."""
        star2 = STAR(identifier="TEST")
        assert star2.procedure_type == ProcedureType.STAR

    def test_entry_points(self, star):
        """Test getting STAR entry points."""
        entries = star.entry_points
        assert "COATE" in entries
        assert "JUDDS" in entries
        assert len(entries) == 2

    def test_entry_points_none(self):
        """Test entry_points with no enroute transitions."""
        star = STAR(identifier="TEST")
        assert star.entry_points == []

    def test_full_route_star(self, star):
        """Test full route for STAR is enroute -> common -> runway."""
        star.common_route = [
            ProcedureLeg(sequence=10, fix_identifier="LENDY"),
        ]
        legs = star.get_full_route(enroute_trans="COATE")
        # Should be: COATE, HAAYS, LENDY
        assert len(legs) == 3
        assert legs[0].fix_identifier == "COATE"


class TestApproach:
    """Tests for Approach class."""

    @pytest.fixture
    def ils_approach(self):
        """Create an ILS approach for testing."""
        return Approach(
            identifier="I22L",
            name="ILS RWY 22L",
            airport_icao="KJFK",
            runway="22L",
            approach_type=ApproachType.ILS,
            final_approach_course=224.0,
            glideslope_angle=3.0,
            threshold_crossing_height=58.0,
            decision_altitude=200,
            visibility_minimum=0.5,
            common_route=[
                ProcedureLeg(
                    sequence=1,
                    fix_identifier="ZALPO",
                    initial_approach_fix=True,
                ),
                ProcedureLeg(
                    sequence=2,
                    fix_identifier="CATOD",
                    intermediate_fix=True,
                ),
                ProcedureLeg(
                    sequence=3,
                    fix_identifier="AROKE",
                    final_approach_fix=True,
                ),
                ProcedureLeg(
                    sequence=4,
                    fix_identifier="RW22L",
                    missed_approach_point=True,
                ),
            ],
            missed_approach=[
                ProcedureLeg(sequence=1, leg_type=LegType.VA, course=224.0),
            ],
        )

    def test_approach_creation(self, ils_approach):
        """Test approach basic creation."""
        assert ils_approach.identifier == "I22L"
        assert ils_approach.runway == "22L"
        assert ils_approach.approach_type == ApproachType.ILS
        assert ils_approach.procedure_type == ProcedureType.APPROACH

    def test_approach_post_init(self, ils_approach):
        """Test approach sets procedure type correctly."""
        app = Approach(identifier="TEST")
        assert app.procedure_type == ProcedureType.APPROACH

    def test_is_precision_ils(self, ils_approach):
        """Test ILS is precision approach."""
        assert ils_approach.is_precision is True

    def test_is_precision_cat_ii(self):
        """Test ILS CAT II is precision approach."""
        app = Approach(
            identifier="TEST",
            approach_type=ApproachType.ILS_CAT_II,
        )
        assert app.is_precision is True

    def test_is_precision_cat_iii(self):
        """Test ILS CAT III is precision approach."""
        app = Approach(
            identifier="TEST",
            approach_type=ApproachType.ILS_CAT_III,
        )
        assert app.is_precision is True

    def test_is_not_precision_vor(self):
        """Test VOR is not precision approach."""
        app = Approach(
            identifier="TEST",
            approach_type=ApproachType.VOR,
        )
        assert app.is_precision is False

    def test_is_not_precision_rnav(self):
        """Test RNAV GPS is not precision approach."""
        app = Approach(
            identifier="TEST",
            approach_type=ApproachType.RNAV_GPS,
        )
        assert app.is_precision is False

    def test_approach_minimums(self, ils_approach):
        """Test approach minimums are set."""
        assert ils_approach.decision_altitude == 200
        assert ils_approach.visibility_minimum == 0.5
        assert ils_approach.glideslope_angle == 3.0
        assert ils_approach.threshold_crossing_height == 58.0

    def test_approach_default_values(self):
        """Test approach default values."""
        app = Approach(identifier="TEST")
        assert app.approach_type == ApproachType.ILS
        assert app.final_approach_course == 0.0
        assert app.glideslope_angle == 3.0
        assert app.threshold_crossing_height == 50.0
        assert app.decision_altitude is None
        assert app.minimum_descent_altitude is None
        assert app.visibility_minimum == 0.5
        assert app.missed_approach == []

    def test_missed_approach_legs(self, ils_approach):
        """Test missed approach has legs."""
        assert len(ils_approach.missed_approach) == 1
        assert ils_approach.missed_approach[0].leg_type == LegType.VA


class TestJFKSIDFactory:
    """Tests for create_jfk_sids factory function."""

    @pytest.fixture
    def jfk_sids(self):
        """Create JFK SIDs."""
        return create_jfk_sids()

    def test_factory_returns_dict(self, jfk_sids):
        """Test factory returns dictionary."""
        assert isinstance(jfk_sids, dict)

    def test_factory_creates_sids(self, jfk_sids):
        """Test factory creates expected SIDs."""
        assert "KENNDY2" in jfk_sids
        assert "DEEZZ4" in jfk_sids

    def test_kennedy2_sid(self, jfk_sids):
        """Test KENNEDY TWO SID structure."""
        kennedy2 = jfk_sids["KENNDY2"]
        assert kennedy2.identifier == "KENNDY2"
        assert kennedy2.name == "KENNEDY TWO"
        assert kennedy2.airport_icao == "KJFK"

        # Should have runway transitions
        runway_trans = kennedy2.get_runway_transitions()
        assert len(runway_trans) >= 2
        trans_names = [t.name for t in runway_trans]
        assert "13L" in trans_names
        assert "13R" in trans_names

    def test_kennedy2_has_common_route(self, jfk_sids):
        """Test KENNEDY TWO has common route."""
        kennedy2 = jfk_sids["KENNDY2"]
        assert len(kennedy2.common_route) >= 2

        # Check for expected fixes
        fix_ids = [leg.fix_identifier for leg in kennedy2.common_route if leg.fix_identifier]
        assert "HAPIE" in fix_ids
        assert "MERIT" in fix_ids

    def test_kennedy2_altitude_constraints(self, jfk_sids):
        """Test KENNEDY TWO has altitude constraints."""
        kennedy2 = jfk_sids["KENNDY2"]
        has_altitude_constraint = False
        for leg in kennedy2.common_route:
            if leg.altitude_constraint is not None:
                has_altitude_constraint = True
                break
        assert has_altitude_constraint

    def test_deezz4_sid(self, jfk_sids):
        """Test DEEZZ FOUR SID structure."""
        deezz4 = jfk_sids["DEEZZ4"]
        assert deezz4.identifier == "DEEZZ4"
        assert deezz4.name == "DEEZZ FOUR"


class TestJFKSTARFactory:
    """Tests for create_jfk_stars factory function."""

    @pytest.fixture
    def jfk_stars(self):
        """Create JFK STARs."""
        return create_jfk_stars()

    def test_factory_returns_dict(self, jfk_stars):
        """Test factory returns dictionary."""
        assert isinstance(jfk_stars, dict)

    def test_factory_creates_stars(self, jfk_stars):
        """Test factory creates expected STARs."""
        assert "LENDY6" in jfk_stars
        assert "CAMRN4" in jfk_stars

    def test_lendy6_star(self, jfk_stars):
        """Test LENDY SIX STAR structure."""
        lendy6 = jfk_stars["LENDY6"]
        assert lendy6.identifier == "LENDY6"
        assert lendy6.name == "LENDY SIX"
        assert lendy6.airport_icao == "KJFK"

        # Should have enroute transitions
        enroute_trans = lendy6.get_enroute_transitions()
        assert len(enroute_trans) >= 2
        trans_names = [t.name for t in enroute_trans]
        assert "COATE" in trans_names
        assert "JUDDS" in trans_names

    def test_lendy6_entry_points(self, jfk_stars):
        """Test LENDY SIX entry points."""
        lendy6 = jfk_stars["LENDY6"]
        entries = lendy6.entry_points
        assert "COATE" in entries
        assert "JUDDS" in entries

    def test_lendy6_common_route(self, jfk_stars):
        """Test LENDY SIX common route."""
        lendy6 = jfk_stars["LENDY6"]
        assert len(lendy6.common_route) >= 3

        # Check for expected fixes
        fix_ids = [leg.fix_identifier for leg in lendy6.common_route if leg.fix_identifier]
        assert "LENDY" in fix_ids
        assert "CAMRN" in fix_ids

    def test_lendy6_has_constraints(self, jfk_stars):
        """Test LENDY SIX has altitude and speed constraints."""
        lendy6 = jfk_stars["LENDY6"]
        has_altitude = False
        has_speed = False
        for leg in lendy6.common_route:
            if leg.altitude_constraint:
                has_altitude = True
            if leg.speed_constraint:
                has_speed = True
        assert has_altitude
        assert has_speed


class TestJFKApproachFactory:
    """Tests for create_jfk_approaches factory function."""

    @pytest.fixture
    def jfk_approaches(self):
        """Create JFK approaches."""
        return create_jfk_approaches()

    def test_factory_returns_dict(self, jfk_approaches):
        """Test factory returns dictionary."""
        assert isinstance(jfk_approaches, dict)

    def test_factory_creates_approaches(self, jfk_approaches):
        """Test factory creates expected approaches."""
        assert "I22L" in jfk_approaches
        assert "I13L" in jfk_approaches

    def test_ils_22l_approach(self, jfk_approaches):
        """Test ILS 22L approach structure."""
        ils_22l = jfk_approaches["I22L"]
        assert ils_22l.identifier == "I22L"
        assert ils_22l.runway == "22L"
        assert ils_22l.approach_type == ApproachType.ILS
        assert ils_22l.is_precision is True

    def test_ils_22l_minimums(self, jfk_approaches):
        """Test ILS 22L has proper minimums."""
        ils_22l = jfk_approaches["I22L"]
        assert ils_22l.decision_altitude == 200
        assert ils_22l.visibility_minimum == 0.5
        assert ils_22l.glideslope_angle == 3.0

    def test_ils_22l_course(self, jfk_approaches):
        """Test ILS 22L final approach course is correct."""
        ils_22l = jfk_approaches["I22L"]
        # Runway 22L should have course around 224 degrees
        assert 220 <= ils_22l.final_approach_course <= 230

    def test_ils_22l_fixes(self, jfk_approaches):
        """Test ILS 22L has required fixes."""
        ils_22l = jfk_approaches["I22L"]

        has_iaf = False
        has_if = False
        has_faf = False
        has_map = False

        for leg in ils_22l.common_route:
            if leg.initial_approach_fix:
                has_iaf = True
            if leg.intermediate_fix:
                has_if = True
            if leg.final_approach_fix:
                has_faf = True
            if leg.missed_approach_point:
                has_map = True

        assert has_iaf, "Missing IAF"
        assert has_if, "Missing IF"
        assert has_faf, "Missing FAF"
        assert has_map, "Missing MAP"

    def test_ils_22l_missed_approach(self, jfk_approaches):
        """Test ILS 22L has missed approach procedure."""
        ils_22l = jfk_approaches["I22L"]
        assert len(ils_22l.missed_approach) > 0

    def test_ils_13l_approach(self, jfk_approaches):
        """Test ILS 13L approach structure."""
        ils_13l = jfk_approaches["I13L"]
        assert ils_13l.identifier == "I13L"
        assert ils_13l.runway == "13L"
        assert ils_13l.approach_type == ApproachType.ILS
        # Runway 13L should have course around 134 degrees
        assert 130 <= ils_13l.final_approach_course <= 140
