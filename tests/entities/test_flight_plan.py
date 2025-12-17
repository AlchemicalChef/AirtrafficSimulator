"""
Tests for the FlightPlan module.

Tests cover:
- Enum types (FlightRules, FlightType, WaypointType, etc.)
- AltitudeConstraint and SpeedConstraint
- Waypoint dataclass
- FlightPlanLeg dataclass
- FlightPlan dataclass and operations
"""

import pytest

from atcsim.entities.aircraft import Position3D
from atcsim.entities.flight_plan import (
    AltitudeConstraint,
    AltitudeConstraintType,
    FlightPlan,
    FlightPlanLeg,
    FlightRules,
    FlightType,
    LegType,
    SpeedConstraint,
    Waypoint,
    WaypointType,
)


class TestFlightRules:
    """Tests for FlightRules enum."""

    def test_all_rules_exist(self):
        """Test all flight rules exist."""
        assert FlightRules.IFR is not None
        assert FlightRules.VFR is not None
        assert FlightRules.SVFR is not None
        assert FlightRules.DVFR is not None

    def test_rules_count(self):
        """Test number of flight rules."""
        assert len(FlightRules) == 4


class TestFlightType:
    """Tests for FlightType enum."""

    def test_all_types_exist(self):
        """Test all flight types exist."""
        assert FlightType.SCHEDULED is not None
        assert FlightType.CHARTER is not None
        assert FlightType.CARGO is not None
        assert FlightType.GENERAL_AVIATION is not None
        assert FlightType.MILITARY is not None
        assert FlightType.FERRY is not None
        assert FlightType.TEST is not None

    def test_types_count(self):
        """Test number of flight types."""
        assert len(FlightType) == 7


class TestWaypointType:
    """Tests for WaypointType enum."""

    def test_all_types_exist(self):
        """Test all waypoint types exist."""
        assert WaypointType.AIRPORT is not None
        assert WaypointType.VOR is not None
        assert WaypointType.NDB is not None
        assert WaypointType.FIX is not None
        assert WaypointType.DME is not None
        assert WaypointType.RNAV is not None
        assert WaypointType.LATLON is not None
        assert WaypointType.RUNWAY is not None

    def test_types_count(self):
        """Test number of waypoint types."""
        assert len(WaypointType) == 8


class TestAltitudeConstraintType:
    """Tests for AltitudeConstraintType enum."""

    def test_all_types_exist(self):
        """Test all altitude constraint types exist."""
        assert AltitudeConstraintType.AT is not None
        assert AltitudeConstraintType.AT_OR_ABOVE is not None
        assert AltitudeConstraintType.AT_OR_BELOW is not None
        assert AltitudeConstraintType.BETWEEN is not None

    def test_types_count(self):
        """Test number of altitude constraint types."""
        assert len(AltitudeConstraintType) == 4


class TestLegType:
    """Tests for LegType enum."""

    def test_common_leg_types_exist(self):
        """Test common ARINC 424 leg types exist."""
        assert LegType.IF is not None  # Initial Fix
        assert LegType.TF is not None  # Track to Fix
        assert LegType.CF is not None  # Course to Fix
        assert LegType.DF is not None  # Direct to Fix
        assert LegType.RF is not None  # Radius to Fix

    def test_holding_leg_types_exist(self):
        """Test holding leg types exist."""
        assert LegType.HA is not None  # Holding to Altitude
        assert LegType.HF is not None  # Holding to Fix
        assert LegType.HM is not None  # Holding to Manual

    def test_vector_leg_types_exist(self):
        """Test vector leg types exist."""
        assert LegType.VA is not None  # Vector to Altitude
        assert LegType.VI is not None  # Vector to Intercept
        assert LegType.VM is not None  # Vector to Manual

    def test_leg_types_count(self):
        """Test total number of leg types."""
        assert len(LegType) >= 15


class TestAltitudeConstraint:
    """Tests for AltitudeConstraint dataclass."""

    def test_at_constraint_creation(self):
        """Test creating AT constraint."""
        constraint = AltitudeConstraint(
            constraint_type=AltitudeConstraintType.AT,
            altitude1=10000,
        )
        assert constraint.constraint_type == AltitudeConstraintType.AT
        assert constraint.altitude1 == 10000

    def test_at_constraint_satisfied_exact(self):
        """Test AT constraint satisfied at exact altitude."""
        constraint = AltitudeConstraint(
            constraint_type=AltitudeConstraintType.AT,
            altitude1=10000,
        )
        assert constraint.is_satisfied(10000) is True

    def test_at_constraint_satisfied_within_tolerance(self):
        """Test AT constraint satisfied within 100ft tolerance."""
        constraint = AltitudeConstraint(
            constraint_type=AltitudeConstraintType.AT,
            altitude1=10000,
        )
        assert constraint.is_satisfied(10050) is True
        assert constraint.is_satisfied(9950) is True
        assert constraint.is_satisfied(10100) is True

    def test_at_constraint_not_satisfied(self):
        """Test AT constraint not satisfied outside tolerance."""
        constraint = AltitudeConstraint(
            constraint_type=AltitudeConstraintType.AT,
            altitude1=10000,
        )
        assert constraint.is_satisfied(10200) is False
        assert constraint.is_satisfied(9800) is False

    def test_at_or_above_satisfied(self):
        """Test AT_OR_ABOVE constraint satisfaction."""
        constraint = AltitudeConstraint(
            constraint_type=AltitudeConstraintType.AT_OR_ABOVE,
            altitude1=10000,
        )
        assert constraint.is_satisfied(10000) is True
        assert constraint.is_satisfied(12000) is True
        assert constraint.is_satisfied(9950) is True  # Within tolerance

    def test_at_or_above_not_satisfied(self):
        """Test AT_OR_ABOVE constraint not satisfied."""
        constraint = AltitudeConstraint(
            constraint_type=AltitudeConstraintType.AT_OR_ABOVE,
            altitude1=10000,
        )
        assert constraint.is_satisfied(9800) is False

    def test_at_or_below_satisfied(self):
        """Test AT_OR_BELOW constraint satisfaction."""
        constraint = AltitudeConstraint(
            constraint_type=AltitudeConstraintType.AT_OR_BELOW,
            altitude1=10000,
        )
        assert constraint.is_satisfied(10000) is True
        assert constraint.is_satisfied(8000) is True
        assert constraint.is_satisfied(10050) is True  # Within tolerance

    def test_at_or_below_not_satisfied(self):
        """Test AT_OR_BELOW constraint not satisfied."""
        constraint = AltitudeConstraint(
            constraint_type=AltitudeConstraintType.AT_OR_BELOW,
            altitude1=10000,
        )
        assert constraint.is_satisfied(10200) is False

    def test_between_constraint_satisfied(self):
        """Test BETWEEN constraint satisfaction."""
        constraint = AltitudeConstraint(
            constraint_type=AltitudeConstraintType.BETWEEN,
            altitude1=12000,  # Upper
            altitude2=10000,  # Lower
        )
        assert constraint.is_satisfied(11000) is True
        assert constraint.is_satisfied(10000) is True
        assert constraint.is_satisfied(12000) is True

    def test_between_constraint_not_satisfied(self):
        """Test BETWEEN constraint not satisfied."""
        constraint = AltitudeConstraint(
            constraint_type=AltitudeConstraintType.BETWEEN,
            altitude1=12000,
            altitude2=10000,
        )
        assert constraint.is_satisfied(9800) is False
        assert constraint.is_satisfied(12200) is False

    def test_str_at(self):
        """Test string representation for AT."""
        constraint = AltitudeConstraint(
            constraint_type=AltitudeConstraintType.AT,
            altitude1=10000,
        )
        assert str(constraint) == "@10000"

    def test_str_at_or_above(self):
        """Test string representation for AT_OR_ABOVE."""
        constraint = AltitudeConstraint(
            constraint_type=AltitudeConstraintType.AT_OR_ABOVE,
            altitude1=5000,
        )
        assert str(constraint) == "+5000"

    def test_str_at_or_below(self):
        """Test string representation for AT_OR_BELOW."""
        constraint = AltitudeConstraint(
            constraint_type=AltitudeConstraintType.AT_OR_BELOW,
            altitude1=15000,
        )
        assert str(constraint) == "-15000"

    def test_str_between(self):
        """Test string representation for BETWEEN."""
        constraint = AltitudeConstraint(
            constraint_type=AltitudeConstraintType.BETWEEN,
            altitude1=12000,
            altitude2=10000,
        )
        assert str(constraint) == "10000-12000"


class TestSpeedConstraint:
    """Tests for SpeedConstraint dataclass."""

    def test_at_constraint_satisfied(self):
        """Test AT speed constraint satisfaction."""
        constraint = SpeedConstraint(
            constraint_type=AltitudeConstraintType.AT,
            speed=250,
        )
        assert constraint.is_satisfied(250) is True
        assert constraint.is_satisfied(255) is True  # Within 10kt tolerance
        assert constraint.is_satisfied(245) is True

    def test_at_constraint_not_satisfied(self):
        """Test AT speed constraint not satisfied."""
        constraint = SpeedConstraint(
            constraint_type=AltitudeConstraintType.AT,
            speed=250,
        )
        assert constraint.is_satisfied(270) is False
        assert constraint.is_satisfied(230) is False

    def test_at_or_above_satisfied(self):
        """Test AT_OR_ABOVE speed constraint."""
        constraint = SpeedConstraint(
            constraint_type=AltitudeConstraintType.AT_OR_ABOVE,
            speed=200,
        )
        assert constraint.is_satisfied(200) is True
        assert constraint.is_satisfied(250) is True

    def test_at_or_below_satisfied(self):
        """Test AT_OR_BELOW speed constraint."""
        constraint = SpeedConstraint(
            constraint_type=AltitudeConstraintType.AT_OR_BELOW,
            speed=250,
        )
        assert constraint.is_satisfied(250) is True
        assert constraint.is_satisfied(200) is True
        assert constraint.is_satisfied(260) is True  # Within tolerance

    def test_str_at(self):
        """Test string representation for AT speed."""
        constraint = SpeedConstraint(
            constraint_type=AltitudeConstraintType.AT,
            speed=250,
        )
        assert str(constraint) == "@250kt"

    def test_str_at_or_below(self):
        """Test string representation for AT_OR_BELOW speed."""
        constraint = SpeedConstraint(
            constraint_type=AltitudeConstraintType.AT_OR_BELOW,
            speed=250,
        )
        assert str(constraint) == "-250kt"


class TestWaypoint:
    """Tests for Waypoint dataclass."""

    @pytest.fixture
    def jfk_position(self):
        """JFK airport position."""
        return Position3D(latitude=40.6413, longitude=-73.7781, altitude_msl=13)

    @pytest.fixture
    def lga_position(self):
        """LGA airport position."""
        return Position3D(latitude=40.7769, longitude=-73.8740, altitude_msl=22)

    def test_waypoint_creation(self, jfk_position):
        """Test creating a waypoint."""
        wp = Waypoint(
            identifier="KJFK",
            position=jfk_position,
            waypoint_type=WaypointType.AIRPORT,
        )
        assert wp.identifier == "KJFK"
        assert wp.waypoint_type == WaypointType.AIRPORT

    def test_waypoint_with_navaid_data(self, jfk_position):
        """Test waypoint with navaid data."""
        wp = Waypoint(
            identifier="JFK",
            position=jfk_position,
            waypoint_type=WaypointType.VOR,
            frequency="115.9",
            magnetic_variation=-13.0,
        )
        assert wp.frequency == "115.9"
        assert wp.magnetic_variation == -13.0

    def test_distance_to(self, jfk_position, lga_position):
        """Test calculating distance between waypoints."""
        jfk = Waypoint("KJFK", jfk_position, WaypointType.AIRPORT)
        lga = Waypoint("KLGA", lga_position, WaypointType.AIRPORT)

        distance = jfk.distance_to(lga)

        # JFK to LGA is approximately 10nm
        assert 5 < distance < 15

    def test_bearing_to(self, jfk_position, lga_position):
        """Test calculating bearing between waypoints."""
        jfk = Waypoint("KJFK", jfk_position, WaypointType.AIRPORT)
        lga = Waypoint("KLGA", lga_position, WaypointType.AIRPORT)

        bearing = jfk.bearing_to(lga)

        # LGA is roughly north-northwest of JFK
        assert 0 <= bearing < 360

    def test_repr(self):
        """Test waypoint string representation."""
        pos = Position3D(latitude=40.5, longitude=-73.5, altitude_msl=0)
        wp = Waypoint("MERIT", pos, WaypointType.FIX)
        repr_str = repr(wp)
        assert "MERIT" in repr_str
        assert "FIX" in repr_str


class TestFlightPlanLeg:
    """Tests for FlightPlanLeg dataclass."""

    @pytest.fixture
    def sample_waypoint(self):
        """Create a sample waypoint."""
        return Waypoint(
            identifier="MERIT",
            position=Position3D(latitude=40.5, longitude=-73.5, altitude_msl=0),
            waypoint_type=WaypointType.FIX,
        )

    def test_leg_creation(self, sample_waypoint):
        """Test creating a flight plan leg."""
        leg = FlightPlanLeg(
            sequence=1,
            waypoint=sample_waypoint,
            leg_type=LegType.TF,
        )
        assert leg.sequence == 1
        assert leg.waypoint == sample_waypoint
        assert leg.leg_type == LegType.TF

    def test_leg_with_altitude_constraint(self, sample_waypoint):
        """Test leg with altitude constraint."""
        leg = FlightPlanLeg(
            sequence=1,
            waypoint=sample_waypoint,
            altitude_constraint=AltitudeConstraint(
                AltitudeConstraintType.AT_OR_ABOVE, 5000
            ),
        )
        assert leg.altitude_constraint is not None
        assert leg.altitude_constraint.altitude1 == 5000

    def test_leg_with_speed_constraint(self, sample_waypoint):
        """Test leg with speed constraint."""
        leg = FlightPlanLeg(
            sequence=1,
            waypoint=sample_waypoint,
            speed_constraint=SpeedConstraint(
                AltitudeConstraintType.AT_OR_BELOW, 250
            ),
        )
        assert leg.speed_constraint is not None
        assert leg.speed_constraint.speed == 250

    def test_leg_with_course(self, sample_waypoint):
        """Test leg with course guidance."""
        leg = FlightPlanLeg(
            sequence=1,
            waypoint=sample_waypoint,
            leg_type=LegType.CF,
            course=270.0,
        )
        assert leg.course == 270.0

    def test_leg_with_holding(self, sample_waypoint):
        """Test leg with holding pattern data."""
        leg = FlightPlanLeg(
            sequence=1,
            waypoint=sample_waypoint,
            leg_type=LegType.HF,
            hold_inbound_course=270.0,
            hold_turn_direction="R",
            hold_leg_time=1.0,
        )
        assert leg.hold_inbound_course == 270.0
        assert leg.hold_turn_direction == "R"
        assert leg.hold_leg_time == 1.0

    def test_leg_flags(self, sample_waypoint):
        """Test leg flags."""
        leg = FlightPlanLeg(
            sequence=1,
            waypoint=sample_waypoint,
            flyover=True,
            iaf=True,
        )
        assert leg.flyover is True
        assert leg.iaf is True
        assert leg.faf is False

    def test_repr(self, sample_waypoint):
        """Test leg string representation."""
        leg = FlightPlanLeg(
            sequence=1,
            waypoint=sample_waypoint,
            altitude_constraint=AltitudeConstraint(
                AltitudeConstraintType.AT, 10000
            ),
        )
        repr_str = repr(leg)
        assert "MERIT" in repr_str
        assert "@10000" in repr_str


class TestFlightPlan:
    """Tests for FlightPlan dataclass."""

    @pytest.fixture
    def sample_route(self):
        """Create a sample route with waypoints."""
        waypoints = [
            Waypoint("KJFK", Position3D(latitude=40.6413, longitude=-73.7781, altitude_msl=0), WaypointType.AIRPORT),
            Waypoint("MERIT", Position3D(latitude=40.5, longitude=-73.5, altitude_msl=0), WaypointType.FIX),
            Waypoint("CCC", Position3D(latitude=40.3, longitude=-73.0, altitude_msl=0), WaypointType.VOR),
            Waypoint("KLAX", Position3D(latitude=33.9425, longitude=-118.4081, altitude_msl=0), WaypointType.AIRPORT),
        ]
        return [
            FlightPlanLeg(sequence=i, waypoint=wp)
            for i, wp in enumerate(waypoints)
        ]

    def test_default_flight_plan(self):
        """Test flight plan with defaults."""
        fp = FlightPlan()
        assert fp.id is not None
        assert fp.callsign == ""
        assert fp.flight_rules == FlightRules.IFR
        assert fp.flight_type == FlightType.SCHEDULED
        assert fp.route == []

    def test_flight_plan_with_values(self, sample_route):
        """Test flight plan with specified values."""
        fp = FlightPlan(
            callsign="AAL123",
            aircraft_type="B738",
            departure_airport="KJFK",
            destination_airport="KLAX",
            route=sample_route,
        )
        assert fp.callsign == "AAL123"
        assert fp.aircraft_type == "B738"
        assert fp.departure_airport == "KJFK"
        assert fp.destination_airport == "KLAX"
        assert len(fp.route) == 4

    def test_flight_plan_unique_ids(self):
        """Test that flight plans have unique IDs."""
        fp1 = FlightPlan()
        fp2 = FlightPlan()
        assert fp1.id != fp2.id

    def test_current_leg(self, sample_route):
        """Test getting current leg."""
        fp = FlightPlan(route=sample_route)
        assert fp.current_leg == sample_route[0]

    def test_current_leg_empty_route(self):
        """Test current leg with empty route."""
        fp = FlightPlan()
        assert fp.current_leg is None

    def test_next_leg(self, sample_route):
        """Test getting next leg."""
        fp = FlightPlan(route=sample_route)
        assert fp.next_leg == sample_route[1]

    def test_next_leg_at_end(self, sample_route):
        """Test next leg at end of route."""
        fp = FlightPlan(route=sample_route)
        fp.current_leg_index = len(sample_route) - 1
        assert fp.next_leg is None

    def test_remaining_legs(self, sample_route):
        """Test getting remaining legs."""
        fp = FlightPlan(route=sample_route)
        fp.current_leg_index = 1

        remaining = fp.remaining_legs
        assert len(remaining) == 3
        assert remaining[0].waypoint.identifier == "MERIT"

    def test_total_distance(self, sample_route):
        """Test calculating total route distance."""
        fp = FlightPlan(route=sample_route)
        distance = fp.total_distance
        # JFK to LAX is about 2000nm, but our simplified route is shorter
        assert distance > 0

    def test_total_distance_empty_route(self):
        """Test total distance with empty route."""
        fp = FlightPlan()
        assert fp.total_distance == 0.0

    def test_total_distance_single_waypoint(self):
        """Test total distance with single waypoint."""
        wp = Waypoint("KJFK", Position3D(40.6413, -73.7781, 0), WaypointType.AIRPORT)
        fp = FlightPlan(route=[FlightPlanLeg(0, wp)])
        assert fp.total_distance == 0.0

    def test_remaining_distance(self, sample_route):
        """Test calculating remaining distance."""
        fp = FlightPlan(route=sample_route)
        total = fp.total_distance

        # Advance one leg
        fp.advance_leg()
        remaining = fp.remaining_distance

        # Remaining should be less than total
        assert remaining < total

    def test_advance_leg(self, sample_route):
        """Test advancing to next leg."""
        fp = FlightPlan(route=sample_route)
        assert fp.current_leg_index == 0
        assert fp.legs_completed == 0

        new_leg = fp.advance_leg()

        assert fp.current_leg_index == 1
        assert fp.legs_completed == 1
        assert new_leg.waypoint.identifier == "MERIT"

    def test_advance_leg_at_end(self, sample_route):
        """Test advancing leg at end of route."""
        fp = FlightPlan(route=sample_route)
        fp.current_leg_index = len(sample_route) - 1

        result = fp.advance_leg()

        assert result is None
        assert fp.current_leg_index == len(sample_route) - 1

    def test_get_waypoint_by_id(self, sample_route):
        """Test finding waypoint by identifier."""
        fp = FlightPlan(route=sample_route)

        wp = fp.get_waypoint_by_id("MERIT")
        assert wp is not None
        assert wp.identifier == "MERIT"

    def test_get_waypoint_by_id_not_found(self, sample_route):
        """Test finding waypoint that doesn't exist."""
        fp = FlightPlan(route=sample_route)

        wp = fp.get_waypoint_by_id("NONEXISTENT")
        assert wp is None

    def test_get_leg_to_waypoint(self, sample_route):
        """Test finding leg by waypoint identifier."""
        fp = FlightPlan(route=sample_route)

        leg = fp.get_leg_to_waypoint("CCC")
        assert leg is not None
        assert leg.waypoint.identifier == "CCC"

    def test_get_leg_to_waypoint_not_found(self, sample_route):
        """Test finding leg that doesn't exist."""
        fp = FlightPlan(route=sample_route)

        leg = fp.get_leg_to_waypoint("NONEXISTENT")
        assert leg is None

    def test_repr(self, sample_route):
        """Test string representation."""
        fp = FlightPlan(
            callsign="AAL123",
            departure_airport="KJFK",
            destination_airport="KLAX",
            route=sample_route,
        )
        repr_str = repr(fp)
        assert "AAL123" in repr_str
        assert "KJFK" in repr_str
        assert "KLAX" in repr_str
        assert "4 legs" in repr_str


class TestFlightPlanIntegration:
    """Integration tests for flight plan operations."""

    def test_complete_route_traversal(self):
        """Test traversing an entire route."""
        waypoints = [
            Waypoint(f"WP{i}", Position3D(latitude=40.0 + i*0.5, longitude=-73.0, altitude_msl=0), WaypointType.FIX)
            for i in range(5)
        ]
        route = [FlightPlanLeg(i, wp) for i, wp in enumerate(waypoints)]
        fp = FlightPlan(route=route)

        visited = []
        while fp.current_leg:
            visited.append(fp.current_leg.waypoint.identifier)
            if not fp.advance_leg():
                break

        # Should have visited all but the last (advance returns None at end)
        assert len(visited) == 5
        assert visited == ["WP0", "WP1", "WP2", "WP3", "WP4"]

    def test_route_with_constraints(self):
        """Test route with various constraints."""
        wp1 = Waypoint("DEPRT", Position3D(latitude=40.6, longitude=-73.8, altitude_msl=0), WaypointType.FIX)
        wp2 = Waypoint("CLIMB", Position3D(latitude=40.8, longitude=-73.5, altitude_msl=0), WaypointType.FIX)
        wp3 = Waypoint("CRUISE", Position3D(latitude=41.0, longitude=-73.0, altitude_msl=0), WaypointType.FIX)

        route = [
            FlightPlanLeg(
                sequence=0,
                waypoint=wp1,
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT_OR_ABOVE, 3000
                ),
            ),
            FlightPlanLeg(
                sequence=1,
                waypoint=wp2,
                altitude_constraint=AltitudeConstraint(
                    AltitudeConstraintType.AT, 10000
                ),
                speed_constraint=SpeedConstraint(
                    AltitudeConstraintType.AT_OR_BELOW, 250
                ),
            ),
            FlightPlanLeg(
                sequence=2,
                waypoint=wp3,
            ),
        ]

        fp = FlightPlan(route=route)

        # Verify constraints on legs
        assert fp.route[0].altitude_constraint.is_satisfied(4000) is True
        assert fp.route[1].altitude_constraint.is_satisfied(10000) is True
        assert fp.route[1].speed_constraint.is_satisfied(240) is True

    def test_sid_star_approach_structure(self):
        """Test flight plan with SID, STAR, and approach."""
        fp = FlightPlan(
            callsign="AAL123",
            departure_airport="KJFK",
            destination_airport="KLAX",
            sid="KENNEDY2",
            sid_transition="MERIT",
            star="RIIVR2",
            star_transition="SEAVU",
            approach="ILS25L",
            departure_runway="13R",
            arrival_runway="25L",
            cruise_altitude=35000,
            cruise_speed=460,
            cruise_mach=0.78,
        )

        assert fp.sid == "KENNEDY2"
        assert fp.star == "RIIVR2"
        assert fp.approach == "ILS25L"
        assert fp.cruise_altitude == 35000
        assert fp.cruise_mach == 0.78
