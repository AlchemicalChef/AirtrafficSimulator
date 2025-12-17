"""
Tests for Flight Management System (FMS) simulation.

Tests route-following logic including lateral navigation (LNAV)
and vertical navigation (VNAV) guidance.
"""

import pytest
from atcsim.entities.aircraft import (
    Aircraft,
    AircraftState,
    AircraftCategory,
    Position3D,
    Velocity3D,
    FlightPhase,
)
from atcsim.entities.flight_plan import (
    FlightPlan,
    FlightPlanLeg,
    Waypoint,
    AltitudeConstraint,
    AltitudeConstraintType,
    SpeedConstraint,
    LegType,
)
from atcsim.navigation.waypoint import Fix, Navaid, NavaidType
from atcsim.navigation.database import NavigationDatabase
from atcsim.navigation.fms import (
    LNAVMode,
    VNAVMode,
    SpeedMode,
    FMSTarget,
    WaypointETA,
    FMSState,
    FlightManagementSystem,
)


class TestLNAVMode:
    """Tests for LNAVMode enumeration."""

    def test_lnav_modes_exist(self):
        """Test all LNAV modes are defined."""
        assert LNAVMode.HEADING is not None
        assert LNAVMode.TRACK is not None
        assert LNAVMode.NAV is not None
        assert LNAVMode.APPROACH is not None
        assert LNAVMode.HOLD is not None


class TestVNAVMode:
    """Tests for VNAVMode enumeration."""

    def test_vnav_modes_exist(self):
        """Test all VNAV modes are defined."""
        assert VNAVMode.ALT_HOLD is not None
        assert VNAVMode.VS is not None
        assert VNAVMode.VNAV_PATH is not None
        assert VNAVMode.VNAV_SPD is not None
        assert VNAVMode.GS is not None


class TestSpeedMode:
    """Tests for SpeedMode enumeration."""

    def test_speed_modes_exist(self):
        """Test all speed modes are defined."""
        assert SpeedMode.MANUAL is not None
        assert SpeedMode.SPEED is not None
        assert SpeedMode.ECON is not None
        assert SpeedMode.VNAV_SPD is not None


class TestFMSTarget:
    """Tests for FMSTarget class."""

    def test_target_default_values(self):
        """Test target default values are None."""
        target = FMSTarget()
        assert target.target_waypoint is None
        assert target.target_heading is None
        assert target.target_track is None
        assert target.target_altitude is None
        assert target.target_vs is None
        assert target.target_speed is None
        assert target.target_mach is None

    def test_target_with_values(self):
        """Test target with specific values."""
        target = FMSTarget(
            target_waypoint="MERIT",
            target_heading=135.0,
            target_altitude=35000,
            target_speed=280,
        )
        assert target.target_waypoint == "MERIT"
        assert target.target_heading == 135.0
        assert target.target_altitude == 35000
        assert target.target_speed == 280


class TestWaypointETA:
    """Tests for WaypointETA class."""

    def test_eta_creation(self):
        """Test ETA creation."""
        eta = WaypointETA(
            waypoint="MERIT",
            distance_nm=50.0,
            eta_seconds=600.0,
            altitude_estimate=35000.0,
        )
        assert eta.waypoint == "MERIT"
        assert eta.distance_nm == 50.0
        assert eta.eta_seconds == 600.0
        assert eta.altitude_estimate == 35000.0


class TestFMSState:
    """Tests for FMSState class."""

    def test_state_default_values(self):
        """Test state default values."""
        state = FMSState()
        assert state.lnav_mode == LNAVMode.HEADING
        assert state.vnav_mode == VNAVMode.ALT_HOLD
        assert state.speed_mode == SpeedMode.MANUAL
        assert state.active_leg_index == 0
        assert state.legs_completed == 0
        assert state.waypoint_sequence_armed is True
        assert state.holding is False
        assert state.approach_armed is False
        assert state.glideslope_armed is False
        assert state.glideslope_captured is False
        assert state.localizer_captured is False


class TestFlightManagementSystem:
    """Tests for FlightManagementSystem class."""

    @pytest.fixture
    def aircraft(self):
        """Create test aircraft."""
        return Aircraft(
            callsign="AAL123",
            aircraft_type="B738",
            category=AircraftCategory.LARGE,
            state=AircraftState(
                position=Position3D(40.6397, -73.7789, 10000),
                velocity=Velocity3D(
                    ground_speed=300,
                    vertical_speed=0,
                    track=90,
                ),
                heading=90.0,
            ),
            phase=FlightPhase.CRUISE,
        )

    @pytest.fixture
    def navdb(self):
        """Create navigation database with test data."""
        navdb = NavigationDatabase()
        navdb.add_fix(Fix(identifier="MERIT", position=Position3D(40.5894, -73.3064, 0)))
        navdb.add_fix(Fix(identifier="COATE", position=Position3D(41.2833, -74.3667, 0)))
        navdb.add_fix(Fix(identifier="LENDY", position=Position3D(41.0167, -73.8000, 0)))
        navdb.add_navaid(Navaid(
            identifier="JFK",
            navaid_type=NavaidType.VOR_DME,
            position=Position3D(40.6397, -73.7789, 0),
        ))
        return navdb

    @pytest.fixture
    def fms(self, aircraft, navdb):
        """Create FMS for testing."""
        return FlightManagementSystem(aircraft, navdb)

    @pytest.fixture
    def flight_plan(self):
        """Create a test flight plan."""
        return FlightPlan(
            callsign="AAL123",
            departure_airport="KJFK",
            destination_airport="KBOS",
            route=[
                FlightPlanLeg(
                    sequence=1,
                    waypoint=Waypoint(
                        identifier="MERIT",
                        position=Position3D(40.5894, -73.3064, 0),
                    ),
                    leg_type=LegType.TF,
                ),
                FlightPlanLeg(
                    sequence=2,
                    waypoint=Waypoint(
                        identifier="CCC",
                        position=Position3D(41.0611, -72.7922, 0),
                    ),
                    leg_type=LegType.TF,
                ),
                FlightPlanLeg(
                    sequence=3,
                    waypoint=Waypoint(
                        identifier="BOS",
                        position=Position3D(42.3629, -71.0064, 0),
                    ),
                    leg_type=LegType.TF,
                ),
            ],
        )

    def test_fms_creation(self, fms, aircraft, navdb):
        """Test FMS basic creation."""
        assert fms.aircraft == aircraft
        assert fms.navdb == navdb
        assert fms.flight_plan is None
        assert fms.state.lnav_mode == LNAVMode.HEADING
        assert fms.state.vnav_mode == VNAVMode.ALT_HOLD

    def test_fms_creation_without_navdb(self, aircraft):
        """Test FMS creation without navigation database."""
        fms = FlightManagementSystem(aircraft)
        assert fms.navdb is None

    def test_fms_default_performance_params(self, fms):
        """Test FMS default performance parameters."""
        assert fms.climb_rate == 2000
        assert fms.descent_rate == 1800
        assert fms.cruise_speed == 280
        assert fms.descent_speed == 290
        assert fms.approach_speed == 180

    def test_load_flight_plan(self, fms, flight_plan):
        """Test loading flight plan."""
        fms.load_flight_plan(flight_plan)
        assert fms.flight_plan == flight_plan
        assert fms.state.active_leg_index == 0
        assert fms.state.legs_completed == 0

    def test_set_direct_to_valid(self, fms):
        """Test direct-to a valid fix."""
        result = fms.set_direct_to("MERIT")
        assert result is True
        assert fms.target.target_waypoint == "MERIT"
        assert fms.state.lnav_mode == LNAVMode.TRACK

    def test_set_direct_to_invalid(self, fms):
        """Test direct-to an invalid fix."""
        result = fms.set_direct_to("INVALID")
        assert result is False

    def test_set_direct_to_without_navdb(self, aircraft):
        """Test direct-to without navigation database."""
        fms = FlightManagementSystem(aircraft)
        result = fms.set_direct_to("MERIT")
        assert result is False

    def test_set_heading(self, fms):
        """Test setting heading mode."""
        fms.set_heading(180.0)
        assert fms.target.target_heading == 180.0
        assert fms.state.lnav_mode == LNAVMode.HEADING

    def test_set_heading_wraps(self, fms):
        """Test heading wraps at 360."""
        fms.set_heading(450.0)
        assert fms.target.target_heading == 90.0

    def test_set_altitude_climb(self, fms):
        """Test setting altitude above current."""
        fms.aircraft.state.position.altitude_msl = 10000
        fms.set_altitude(20000)
        assert fms.target.target_altitude == 20000
        assert fms.state.vnav_mode == VNAVMode.VS
        assert fms.target.target_vs == fms.climb_rate

    def test_set_altitude_descent(self, fms):
        """Test setting altitude below current."""
        fms.aircraft.state.position.altitude_msl = 20000
        fms.set_altitude(10000)
        assert fms.target.target_altitude == 10000
        assert fms.state.vnav_mode == VNAVMode.VS
        assert fms.target.target_vs == -fms.descent_rate

    def test_set_altitude_level(self, fms):
        """Test setting altitude near current."""
        fms.aircraft.state.position.altitude_msl = 10000
        fms.set_altitude(10050)  # Within 100 ft
        assert fms.state.vnav_mode == VNAVMode.ALT_HOLD

    def test_set_speed(self, fms):
        """Test setting target speed."""
        fms.set_speed(250)
        assert fms.target.target_speed == 250
        assert fms.state.speed_mode == SpeedMode.SPEED

    def test_engage_lnav(self, fms, flight_plan):
        """Test engaging LNAV mode."""
        fms.load_flight_plan(flight_plan)
        fms.engage_lnav()
        assert fms.state.lnav_mode == LNAVMode.NAV

    def test_engage_lnav_no_plan(self, fms):
        """Test engaging LNAV without flight plan."""
        fms.engage_lnav()
        # Should not change mode without flight plan
        assert fms.state.lnav_mode == LNAVMode.HEADING

    def test_engage_vnav(self, fms, flight_plan):
        """Test engaging VNAV mode."""
        fms.load_flight_plan(flight_plan)
        fms.engage_vnav()
        assert fms.state.vnav_mode == VNAVMode.VNAV_PATH

    def test_engage_vnav_no_plan(self, fms):
        """Test engaging VNAV without flight plan."""
        fms.engage_vnav()
        # Should not change mode without flight plan
        assert fms.state.vnav_mode == VNAVMode.ALT_HOLD

    def test_update_no_flight_plan(self, fms):
        """Test update does nothing without flight plan."""
        fms.update(1.0)
        # Should complete without error
        assert fms.state.active_leg_index == 0

    def test_update_heading_mode(self, fms, flight_plan):
        """Test update in heading mode."""
        fms.load_flight_plan(flight_plan)
        fms.set_heading(180.0)
        fms.update(1.0)
        # Should maintain heading mode
        assert fms.state.lnav_mode == LNAVMode.HEADING

    def test_update_track_mode(self, fms, flight_plan):
        """Test update in track mode."""
        # Need flight plan for update to process
        fms.load_flight_plan(flight_plan)
        fms.set_direct_to("MERIT")
        fms.update(1.0)
        # Should update track to waypoint
        assert fms.target.target_track is not None

    def test_update_nav_mode(self, fms, flight_plan):
        """Test update in NAV mode."""
        fms.load_flight_plan(flight_plan)
        fms.engage_lnav()
        fms.update(1.0)
        # Should have target waypoint and track
        assert fms.target.target_waypoint == "MERIT"
        assert fms.target.target_track is not None

    def test_waypoint_sequencing(self, fms, aircraft, flight_plan):
        """Test waypoint sequencing when close to waypoint."""
        fms.load_flight_plan(flight_plan)
        fms.engage_lnav()

        # Move aircraft very close to first waypoint
        aircraft.state.position = Position3D(40.5894, -73.3064, 10000)

        fms.update(1.0)
        # Should sequence to next waypoint
        assert fms.state.legs_completed >= 1

    def test_altitude_capture(self, fms, flight_plan):
        """Test altitude capture in VS mode."""
        fms.load_flight_plan(flight_plan)
        fms.set_altitude(11000)
        fms.aircraft.state.position.altitude_msl = 10900  # Near target

        fms.update(1.0)
        # VS should be reduced for smooth capture
        assert fms.target.target_vs is not None
        assert abs(fms.target.target_vs) < fms.climb_rate

    def test_altitude_reached(self, fms, flight_plan):
        """Test when altitude is reached."""
        fms.load_flight_plan(flight_plan)
        fms.set_altitude(10000)
        fms.aircraft.state.position.altitude_msl = 10050  # At target

        fms.update(1.0)
        # Should switch to ALT_HOLD
        assert fms.state.vnav_mode == VNAVMode.ALT_HOLD

    def test_apply_guidance_heading(self, fms, flight_plan):
        """Test guidance application in heading mode."""
        fms.load_flight_plan(flight_plan)
        fms.set_heading(270)
        fms.update(1.0)
        assert fms.aircraft.assigned_heading == 270

    def test_apply_guidance_altitude(self, fms, flight_plan):
        """Test guidance application for altitude."""
        fms.load_flight_plan(flight_plan)
        fms.set_altitude(25000)
        fms.update(1.0)
        assert fms.aircraft.assigned_altitude == 25000
        assert fms.aircraft.cleared_altitude == 25000

    def test_apply_guidance_speed(self, fms, flight_plan):
        """Test guidance application for speed."""
        fms.load_flight_plan(flight_plan)
        fms.set_speed(250)
        fms.update(1.0)
        assert fms.aircraft.assigned_speed == 250

    def test_get_progress(self, fms, flight_plan):
        """Test getting FMS progress."""
        fms.load_flight_plan(flight_plan)
        fms.engage_lnav()
        fms.set_altitude(20000)
        fms.set_speed(280)
        fms.update(1.0)

        progress = fms.get_progress()
        assert progress["lnav_mode"] == "NAV"
        assert progress["target_altitude"] == 20000
        assert progress["target_speed"] == 280
        assert progress["total_legs"] == 3

    def test_get_progress_no_flight_plan(self, fms):
        """Test getting progress without flight plan."""
        progress = fms.get_progress()
        assert progress["total_legs"] == 0

    def test_get_eta_to_waypoint(self, fms):
        """Test ETA calculation to waypoint."""
        fms.aircraft.state.velocity.ground_speed = 300
        eta = fms.get_eta_to_waypoint("MERIT")
        assert eta is not None
        assert eta.waypoint == "MERIT"
        assert eta.distance_nm > 0
        assert eta.eta_seconds > 0

    def test_get_eta_invalid_waypoint(self, fms):
        """Test ETA to invalid waypoint."""
        eta = fms.get_eta_to_waypoint("INVALID")
        assert eta is None

    def test_get_eta_no_navdb(self, aircraft):
        """Test ETA without navigation database."""
        fms = FlightManagementSystem(aircraft)
        eta = fms.get_eta_to_waypoint("MERIT")
        assert eta is None

    def test_get_eta_slow_speed(self, fms):
        """Test ETA when speed is too slow."""
        fms.aircraft.state.velocity.ground_speed = 5  # Very slow
        eta = fms.get_eta_to_waypoint("MERIT")
        assert eta is None

    def test_get_eta_with_vertical_speed(self, fms):
        """Test ETA includes altitude estimate."""
        fms.aircraft.state.velocity.ground_speed = 300
        fms.aircraft.state.position.altitude_msl = 10000
        fms.target.target_vs = 2000  # Climbing
        eta = fms.get_eta_to_waypoint("MERIT")
        assert eta is not None
        # Altitude estimate should be higher than current
        assert eta.altitude_estimate > 10000

    def test_repr(self, fms):
        """Test FMS string representation."""
        repr_str = repr(fms)
        assert "FMS" in repr_str
        assert "AAL123" in repr_str
        assert "LNAV" in repr_str
        assert "VNAV" in repr_str


class TestFMSTurnAnticipation:
    """Tests for FMS turn anticipation calculation."""

    @pytest.fixture
    def aircraft(self):
        """Create test aircraft."""
        return Aircraft(
            callsign="AAL123",
            aircraft_type="B738",
            category=AircraftCategory.LARGE,
            state=AircraftState(
                position=Position3D(40.6, -73.8, 10000),
                velocity=Velocity3D(
                    ground_speed=300,
                    vertical_speed=0,
                    track=90,
                ),
                heading=90.0,
            ),
            phase=FlightPhase.CRUISE,
        )

    @pytest.fixture
    def fms(self, aircraft):
        """Create FMS for testing."""
        navdb = NavigationDatabase()
        return FlightManagementSystem(aircraft, navdb)

    def test_turn_anticipation_no_plan(self, fms):
        """Test turn anticipation without flight plan."""
        result = fms._calculate_turn_anticipation()
        assert result == 0.0

    def test_turn_anticipation_empty_route(self, fms):
        """Test turn anticipation with empty route."""
        fms.flight_plan = FlightPlan(
            callsign="AAL123",
            departure_airport="KJFK",
            destination_airport="KBOS",
            route=[],
        )
        result = fms._calculate_turn_anticipation()
        assert result == 0.0

    def test_turn_anticipation_last_leg(self, fms):
        """Test turn anticipation on last leg."""
        fms.flight_plan = FlightPlan(
            callsign="AAL123",
            departure_airport="KJFK",
            destination_airport="KBOS",
            route=[
                FlightPlanLeg(
                    sequence=1,
                    waypoint=Waypoint(identifier="WP1", position=Position3D(40.7, -73.7, 0)),
                ),
            ],
        )
        fms.state.active_leg_index = 0
        result = fms._calculate_turn_anticipation()
        assert result == 0.0

    def test_turn_anticipation_slow_speed(self, fms, aircraft):
        """Test turn anticipation at slow speed."""
        aircraft.state.velocity.ground_speed = 30  # Very slow
        fms.flight_plan = FlightPlan(
            callsign="AAL123",
            departure_airport="KJFK",
            destination_airport="KBOS",
            route=[
                FlightPlanLeg(
                    sequence=1,
                    waypoint=Waypoint(identifier="WP1", position=Position3D(40.7, -73.7, 0)),
                ),
                FlightPlanLeg(
                    sequence=2,
                    waypoint=Waypoint(identifier="WP2", position=Position3D(40.8, -73.6, 0)),
                ),
            ],
        )
        result = fms._calculate_turn_anticipation()
        assert result == 0.0

    def test_turn_anticipation_normal(self, fms, aircraft):
        """Test turn anticipation with normal conditions."""
        fms.flight_plan = FlightPlan(
            callsign="AAL123",
            departure_airport="KJFK",
            destination_airport="KBOS",
            route=[
                FlightPlanLeg(
                    sequence=1,
                    waypoint=Waypoint(identifier="WP1", position=Position3D(40.7, -73.7, 0)),
                ),
                FlightPlanLeg(
                    sequence=2,
                    waypoint=Waypoint(identifier="WP2", position=Position3D(41.0, -73.4, 0)),
                ),
            ],
        )
        fms.state.active_leg_index = 0
        result = fms._calculate_turn_anticipation()
        # Should be positive based on speed and turn angle
        assert result >= 0


class TestFMSVNAVPath:
    """Tests for FMS VNAV path following."""

    @pytest.fixture
    def aircraft(self):
        """Create test aircraft."""
        return Aircraft(
            callsign="AAL123",
            aircraft_type="B738",
            category=AircraftCategory.LARGE,
            state=AircraftState(
                position=Position3D(40.6397, -73.7789, 15000),
                velocity=Velocity3D(
                    ground_speed=300,
                    vertical_speed=0,
                    track=90,
                ),
                heading=90.0,
            ),
            phase=FlightPhase.DESCENT,
        )

    @pytest.fixture
    def navdb(self):
        """Create navigation database."""
        navdb = NavigationDatabase()
        navdb.add_fix(Fix(identifier="MERIT", position=Position3D(40.5894, -73.3064, 0)))
        return navdb

    @pytest.fixture
    def fms(self, aircraft, navdb):
        """Create FMS for testing."""
        return FlightManagementSystem(aircraft, navdb)

    def test_vnav_path_no_plan(self, fms):
        """Test VNAV path without flight plan."""
        fms.state.vnav_mode = VNAVMode.VNAV_PATH
        fms._update_vnav_path()
        # Should complete without error
        assert fms.target.target_altitude is None

    def test_vnav_path_at_constraint(self, fms):
        """Test VNAV path with AT altitude constraint."""
        fms.flight_plan = FlightPlan(
            callsign="AAL123",
            departure_airport="KJFK",
            destination_airport="KBOS",
            route=[
                FlightPlanLeg(
                    sequence=1,
                    waypoint=Waypoint(identifier="MERIT", position=Position3D(40.5894, -73.3064, 0)),
                    altitude_constraint=AltitudeConstraint(
                        AltitudeConstraintType.AT, 10000
                    ),
                ),
            ],
        )
        fms.state.vnav_mode = VNAVMode.VNAV_PATH
        fms._update_vnav_path()
        # Should set target altitude
        assert fms.target.target_altitude == 10000

    def test_vnav_path_at_or_above(self, fms):
        """Test VNAV path with AT_OR_ABOVE constraint."""
        fms.aircraft.state.position.altitude_msl = 8000  # Below constraint
        fms.flight_plan = FlightPlan(
            callsign="AAL123",
            departure_airport="KJFK",
            destination_airport="KBOS",
            route=[
                FlightPlanLeg(
                    sequence=1,
                    waypoint=Waypoint(identifier="MERIT", position=Position3D(40.5894, -73.3064, 0)),
                    altitude_constraint=AltitudeConstraint(
                        AltitudeConstraintType.AT_OR_ABOVE, 10000
                    ),
                ),
            ],
        )
        fms.state.vnav_mode = VNAVMode.VNAV_PATH
        fms._update_vnav_path()
        assert fms.target.target_altitude == 10000
        assert fms.target.target_vs > 0  # Should be climbing

    def test_vnav_path_at_or_below(self, fms):
        """Test VNAV path with AT_OR_BELOW constraint."""
        fms.aircraft.state.position.altitude_msl = 15000  # Above constraint
        fms.flight_plan = FlightPlan(
            callsign="AAL123",
            departure_airport="KJFK",
            destination_airport="KBOS",
            route=[
                FlightPlanLeg(
                    sequence=1,
                    waypoint=Waypoint(identifier="MERIT", position=Position3D(40.5894, -73.3064, 0)),
                    altitude_constraint=AltitudeConstraint(
                        AltitudeConstraintType.AT_OR_BELOW, 10000
                    ),
                ),
            ],
        )
        fms.state.vnav_mode = VNAVMode.VNAV_PATH
        fms._update_vnav_path()
        assert fms.target.target_altitude == 10000
        assert fms.target.target_vs < 0  # Should be descending


class TestFMSSpeedManagement:
    """Tests for FMS speed management."""

    @pytest.fixture
    def aircraft(self):
        """Create test aircraft."""
        return Aircraft(
            callsign="AAL123",
            aircraft_type="B738",
            category=AircraftCategory.LARGE,
            state=AircraftState(
                position=Position3D(40.6397, -73.7789, 10000),
                velocity=Velocity3D(ground_speed=300, vertical_speed=0, track=90),
                heading=90.0,
            ),
            phase=FlightPhase.CRUISE,
        )

    @pytest.fixture
    def fms(self, aircraft):
        """Create FMS for testing."""
        return FlightManagementSystem(aircraft)

    def test_vnav_speed_climb(self, fms, aircraft):
        """Test VNAV speed in climb phase."""
        aircraft.phase = FlightPhase.CLIMB
        fms.state.speed_mode = SpeedMode.VNAV_SPD
        fms._update_speed(1.0)
        assert fms.target.target_speed == 280

    def test_vnav_speed_cruise(self, fms, aircraft):
        """Test VNAV speed in cruise phase."""
        aircraft.phase = FlightPhase.CRUISE
        fms.state.speed_mode = SpeedMode.VNAV_SPD
        fms._update_speed(1.0)
        assert fms.target.target_speed == fms.cruise_speed

    def test_vnav_speed_descent(self, fms, aircraft):
        """Test VNAV speed in descent phase."""
        aircraft.phase = FlightPhase.DESCENT
        fms.state.speed_mode = SpeedMode.VNAV_SPD
        fms._update_speed(1.0)
        assert fms.target.target_speed == fms.descent_speed

    def test_vnav_speed_approach(self, fms, aircraft):
        """Test VNAV speed in approach phase."""
        aircraft.phase = FlightPhase.APPROACH
        fms.state.speed_mode = SpeedMode.VNAV_SPD
        fms._update_speed(1.0)
        assert fms.target.target_speed == fms.approach_speed

    def test_vnav_speed_final_approach(self, fms, aircraft):
        """Test VNAV speed in final approach phase."""
        aircraft.phase = FlightPhase.FINAL_APPROACH
        fms.state.speed_mode = SpeedMode.VNAV_SPD
        fms._update_speed(1.0)
        assert fms.target.target_speed == fms.approach_speed
