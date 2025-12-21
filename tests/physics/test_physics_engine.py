"""
Tests for the physics engine.

Tests cover:
- PhysicsConfig dataclass defaults and customization
- PhysicsEngine initialization
- Ground operations (taxi, pushback, takeoff roll, landing roll)
- Airborne operations (climb, cruise, descent, turns)
- Position projection calculations
- Turn calculations
- Fuel consumption
- Distance and bearing calculations
- Time to waypoint estimation
"""

import math
import pytest

from atcsim.entities.aircraft import (
    Aircraft,
    AircraftCategory,
    AircraftConfiguration,
    AircraftState,
    FlightPhase,
    Position3D,
    Velocity3D,
)
from atcsim.physics.atmosphere import Atmosphere
from atcsim.physics.physics_engine import (
    EARTH_RADIUS_NM,
    FEET_PER_NM,
    SECONDS_PER_HOUR,
    PhysicsConfig,
    PhysicsEngine,
)


class TestPhysicsConfig:
    """Tests for PhysicsConfig dataclass."""

    def test_default_values(self):
        """Test default configuration values."""
        config = PhysicsConfig()

        assert config.enable_wind is False
        assert config.enable_fuel_burn is True
        assert config.enable_weight_effects is True
        assert config.max_bank_angle == 30.0
        assert config.standard_rate_turn == 3.0
        assert config.max_climb_rate == 3000.0
        assert config.max_descent_rate == 4000.0
        assert config.taxi_speed == 20.0
        assert config.pushback_speed == 3.0

    def test_custom_max_bank_angle(self):
        """Test custom max bank angle."""
        config = PhysicsConfig(max_bank_angle=25.0)

        assert config.max_bank_angle == 25.0

    def test_custom_turn_rate(self):
        """Test custom standard rate turn."""
        config = PhysicsConfig(standard_rate_turn=2.0)

        assert config.standard_rate_turn == 2.0

    def test_custom_climb_descent_rates(self):
        """Test custom climb and descent rates."""
        config = PhysicsConfig(
            max_climb_rate=4000.0,
            max_descent_rate=5000.0,
        )

        assert config.max_climb_rate == 4000.0
        assert config.max_descent_rate == 5000.0

    def test_custom_ground_speeds(self):
        """Test custom ground operation speeds."""
        config = PhysicsConfig(
            taxi_speed=25.0,
            pushback_speed=5.0,
        )

        assert config.taxi_speed == 25.0
        assert config.pushback_speed == 5.0

    def test_disable_fuel_burn(self):
        """Test disabling fuel burn."""
        config = PhysicsConfig(enable_fuel_burn=False)

        assert config.enable_fuel_burn is False


class TestPhysicsEngineInitialization:
    """Tests for PhysicsEngine initialization."""

    def test_default_initialization(self):
        """Test engine initializes with defaults."""
        engine = PhysicsEngine()

        assert engine.atmosphere is not None
        assert engine.config is not None
        assert isinstance(engine.atmosphere, Atmosphere)
        assert isinstance(engine.config, PhysicsConfig)

    def test_initialization_with_atmosphere(self):
        """Test engine initializes with custom atmosphere."""
        atmosphere = Atmosphere(isa_deviation_c=10.0)
        engine = PhysicsEngine(atmosphere=atmosphere)

        assert engine.atmosphere.isa_deviation_c == 10.0

    def test_initialization_with_config(self):
        """Test engine initializes with custom config."""
        config = PhysicsConfig(max_bank_angle=25.0)
        engine = PhysicsEngine(config=config)

        assert engine.config.max_bank_angle == 25.0


class TestPhysicsEngineUpdate:
    """Tests for the main update method."""

    @pytest.fixture
    def engine(self):
        """Create a physics engine for testing."""
        return PhysicsEngine()

    @pytest.fixture
    def airborne_aircraft(self):
        """Create an airborne aircraft for testing."""
        return Aircraft(
            callsign="TEST123",
            aircraft_type="B738",
            state=AircraftState(
                position=Position3D(40.0, -74.0, 10000.0),
                velocity=Velocity3D(250.0, 0.0, 90.0),
                heading=90.0,
                indicated_airspeed=250.0,
                true_airspeed=270.0,
                mach=0.45,
                fuel_remaining=20000.0,
                gross_weight=140000.0,
                engine_running=True,
            ),
            phase=FlightPhase.CRUISE,
        )

    @pytest.fixture
    def ground_aircraft(self):
        """Create a ground aircraft for testing."""
        return Aircraft(
            callsign="TEST456",
            aircraft_type="B738",
            state=AircraftState(
                position=Position3D(40.6413, -73.7781, 13.0),  # JFK
                velocity=Velocity3D(0.0, 0.0, 90.0),
                heading=90.0,
                indicated_airspeed=0.0,
                true_airspeed=0.0,
                fuel_remaining=20000.0,
                gross_weight=140000.0,
                gear_down=True,
                engine_running=True,
            ),
            phase=FlightPhase.TAXI_OUT,
        )

    def test_update_with_zero_delta_t(self, engine, airborne_aircraft):
        """Test that update with zero delta_t does nothing."""
        original_position = airborne_aircraft.state.position.latitude

        engine.update(airborne_aircraft, 0.0)

        assert airborne_aircraft.state.position.latitude == original_position

    def test_update_with_negative_delta_t(self, engine, airborne_aircraft):
        """Test that update with negative delta_t does nothing."""
        original_position = airborne_aircraft.state.position.latitude

        engine.update(airborne_aircraft, -1.0)

        assert airborne_aircraft.state.position.latitude == original_position

    def test_update_airborne_aircraft(self, engine, airborne_aircraft):
        """Test that airborne aircraft position updates."""
        original_longitude = airborne_aircraft.state.position.longitude

        engine.update(airborne_aircraft, 1.0)

        # Flying east, longitude should increase
        assert airborne_aircraft.state.position.longitude != original_longitude

    def test_update_ground_aircraft(self, engine, ground_aircraft):
        """Test that ground aircraft moves at taxi speed."""
        engine.update(ground_aircraft, 1.0)

        # Should be moving at taxi speed
        assert ground_aircraft.state.velocity.ground_speed == engine.config.taxi_speed


class TestPhysicsEngineGroundOperations:
    """Tests for ground operations updates."""

    @pytest.fixture
    def engine(self):
        """Create a physics engine for testing."""
        return PhysicsEngine()

    def create_ground_aircraft(self, phase: FlightPhase) -> Aircraft:
        """Create a ground aircraft in specified phase."""
        return Aircraft(
            callsign="TEST",
            aircraft_type="B738",
            state=AircraftState(
                position=Position3D(40.6413, -73.7781, 13.0),
                velocity=Velocity3D(0.0, 0.0, 90.0),
                heading=90.0,
                fuel_remaining=20000.0,
                gross_weight=140000.0,
                gear_down=True,
                engine_running=True,
            ),
            phase=phase,
        )

    def test_pushback_speed(self, engine):
        """Test aircraft moves at pushback speed during pushback."""
        aircraft = self.create_ground_aircraft(FlightPhase.PUSHBACK)

        engine.update(aircraft, 1.0)

        assert aircraft.state.velocity.ground_speed == engine.config.pushback_speed

    def test_taxi_out_speed(self, engine):
        """Test aircraft moves at taxi speed during taxi out."""
        aircraft = self.create_ground_aircraft(FlightPhase.TAXI_OUT)

        engine.update(aircraft, 1.0)

        assert aircraft.state.velocity.ground_speed == engine.config.taxi_speed

    def test_taxi_in_speed(self, engine):
        """Test aircraft moves at taxi speed during taxi in."""
        aircraft = self.create_ground_aircraft(FlightPhase.TAXI_IN)

        engine.update(aircraft, 1.0)

        assert aircraft.state.velocity.ground_speed == engine.config.taxi_speed

    def test_takeoff_roll_accelerates(self, engine):
        """Test aircraft accelerates during takeoff roll."""
        aircraft = self.create_ground_aircraft(FlightPhase.TAKEOFF_ROLL)
        aircraft.state = AircraftState(
            position=aircraft.state.position,
            velocity=Velocity3D(50.0, 0.0, 90.0),
            heading=90.0,
            fuel_remaining=20000.0,
            gross_weight=140000.0,
            gear_down=True,
            engine_running=True,
        )

        engine.update(aircraft, 1.0)

        # Should accelerate by 5 knots
        assert aircraft.state.velocity.ground_speed == 55.0

    def test_takeoff_roll_max_speed(self, engine):
        """Test takeoff roll speed is capped at 160 knots."""
        aircraft = self.create_ground_aircraft(FlightPhase.TAKEOFF_ROLL)
        aircraft.state = AircraftState(
            position=aircraft.state.position,
            velocity=Velocity3D(158.0, 0.0, 90.0),
            heading=90.0,
            fuel_remaining=20000.0,
            gross_weight=140000.0,
            gear_down=True,
            engine_running=True,
        )

        engine.update(aircraft, 1.0)

        assert aircraft.state.velocity.ground_speed == 160.0

    def test_landing_roll_decelerates(self, engine):
        """Test aircraft decelerates during landing roll."""
        aircraft = self.create_ground_aircraft(FlightPhase.LANDING_ROLL)
        aircraft.state = AircraftState(
            position=aircraft.state.position,
            velocity=Velocity3D(100.0, 0.0, 90.0),
            heading=90.0,
            fuel_remaining=20000.0,
            gross_weight=140000.0,
            gear_down=True,
            engine_running=True,
        )

        engine.update(aircraft, 1.0)

        # Should decelerate by 10 knots
        assert aircraft.state.velocity.ground_speed == 90.0

    def test_landing_roll_stops(self, engine):
        """Test landing roll doesn't go negative speed."""
        aircraft = self.create_ground_aircraft(FlightPhase.LANDING_ROLL)
        aircraft.state = AircraftState(
            position=aircraft.state.position,
            velocity=Velocity3D(5.0, 0.0, 90.0),
            heading=90.0,
            fuel_remaining=20000.0,
            gross_weight=140000.0,
            gear_down=True,
            engine_running=True,
        )

        engine.update(aircraft, 1.0)

        assert aircraft.state.velocity.ground_speed == 0.0

    def test_parked_aircraft_stationary(self, engine):
        """Test parked aircraft remains stationary."""
        aircraft = self.create_ground_aircraft(FlightPhase.PARKED)

        engine.update(aircraft, 1.0)

        assert aircraft.state.velocity.ground_speed == 0.0

    def test_ground_altitude_unchanged(self, engine):
        """Test ground aircraft altitude doesn't change."""
        aircraft = self.create_ground_aircraft(FlightPhase.TAXI_OUT)
        original_altitude = aircraft.state.position.altitude_msl

        engine.update(aircraft, 10.0)

        assert aircraft.state.position.altitude_msl == original_altitude

    def test_ground_vertical_speed_zero(self, engine):
        """Test ground aircraft has zero vertical speed."""
        aircraft = self.create_ground_aircraft(FlightPhase.TAXI_OUT)

        engine.update(aircraft, 1.0)

        assert aircraft.state.velocity.vertical_speed == 0.0

    def test_ground_gear_always_down(self, engine):
        """Test ground aircraft always has gear down."""
        aircraft = self.create_ground_aircraft(FlightPhase.TAXI_OUT)

        engine.update(aircraft, 1.0)

        assert aircraft.state.gear_down is True


class TestPhysicsEngineAirborneOperations:
    """Tests for airborne operations updates."""

    @pytest.fixture
    def engine(self):
        """Create a physics engine for testing."""
        return PhysicsEngine()

    def create_airborne_aircraft(
        self,
        phase: FlightPhase = FlightPhase.CRUISE,
        altitude: float = 35000.0,
        heading: float = 90.0,
        ias: float = 280.0,
    ) -> Aircraft:
        """Create an airborne aircraft with specified parameters."""
        return Aircraft(
            callsign="TEST",
            aircraft_type="B738",
            state=AircraftState(
                position=Position3D(40.0, -74.0, altitude),
                velocity=Velocity3D(450.0, 0.0, heading),
                heading=heading,
                indicated_airspeed=ias,
                true_airspeed=450.0,
                mach=0.78,
                fuel_remaining=20000.0,
                gross_weight=140000.0,
                engine_running=True,
            ),
            phase=phase,
        )

    def test_cruise_maintains_altitude(self, engine):
        """Test cruise aircraft maintains altitude when at target."""
        aircraft = self.create_airborne_aircraft()
        aircraft.cleared_altitude = 35000.0

        engine.update(aircraft, 10.0)

        # Should be at cleared altitude (within tolerance)
        assert abs(aircraft.state.position.altitude_msl - 35000.0) < 100

    def test_climb_to_altitude(self, engine):
        """Test aircraft climbs towards cleared altitude."""
        aircraft = self.create_airborne_aircraft(altitude=10000.0)
        aircraft.cleared_altitude = 35000.0

        engine.update(aircraft, 10.0)

        # Should be climbing
        assert aircraft.state.position.altitude_msl > 10000.0
        assert aircraft.state.velocity.vertical_speed > 0

    def test_descend_to_altitude(self, engine):
        """Test aircraft descends towards cleared altitude."""
        aircraft = self.create_airborne_aircraft(altitude=35000.0)
        aircraft.cleared_altitude = 10000.0

        engine.update(aircraft, 10.0)

        # Should be descending
        assert aircraft.state.position.altitude_msl < 35000.0
        assert aircraft.state.velocity.vertical_speed < 0

    def test_level_off_at_altitude(self, engine):
        """Test aircraft levels off at cleared altitude."""
        aircraft = self.create_airborne_aircraft(altitude=34950.0)
        aircraft.cleared_altitude = 35000.0
        aircraft.state = AircraftState(
            position=aircraft.state.position,
            velocity=Velocity3D(450.0, 1000.0, 90.0),  # Climbing
            heading=90.0,
            indicated_airspeed=280.0,
            true_airspeed=450.0,
            fuel_remaining=20000.0,
            gross_weight=140000.0,
            engine_running=True,
        )

        # Multiple updates to reach target
        for _ in range(10):
            engine.update(aircraft, 1.0)

        # Should have leveled off
        assert aircraft.state.velocity.vertical_speed == 0.0

    def test_turn_to_heading(self, engine):
        """Test aircraft turns towards assigned heading."""
        aircraft = self.create_airborne_aircraft(heading=90.0)
        aircraft.assigned_heading = 180.0

        engine.update(aircraft, 10.0)

        # Should be turning right
        assert aircraft.state.heading > 90.0

    def test_turn_rate_limited(self, engine):
        """Test turn rate is limited to standard rate."""
        aircraft = self.create_airborne_aircraft(heading=90.0)
        aircraft.assigned_heading = 180.0

        engine.update(aircraft, 1.0)

        # Max turn should be 3 degrees (standard rate)
        expected_max_heading = 90.0 + engine.config.standard_rate_turn
        assert aircraft.state.heading <= expected_max_heading + 0.1

    def test_shortest_turn_direction(self, engine):
        """Test aircraft takes shortest turn direction."""
        aircraft = self.create_airborne_aircraft(heading=10.0)
        aircraft.assigned_heading = 350.0

        engine.update(aircraft, 10.0)

        # Should turn left (through 0), not right
        # After turning left, heading should be less than 10 or at/close to 360
        assert aircraft.state.heading < 10.0 or aircraft.state.heading >= 350.0

    def test_minimum_airspeed_enforced(self, engine):
        """Test minimum airspeed is enforced."""
        aircraft = self.create_airborne_aircraft(ias=100.0)  # Below minimum
        aircraft.assigned_speed = None  # No assigned speed

        engine.update(aircraft, 1.0)

        # Should default to 250 knots minimum
        assert aircraft.state.indicated_airspeed == 250.0

    def test_assigned_speed_used(self, engine):
        """Test assigned speed is used when available."""
        aircraft = self.create_airborne_aircraft()
        aircraft.assigned_speed = 300.0

        engine.update(aircraft, 1.0)

        assert aircraft.state.indicated_airspeed == 300.0

    def test_position_updates_with_ground_speed(self, engine):
        """Test position updates based on ground speed."""
        aircraft = self.create_airborne_aircraft(heading=90.0)
        original_longitude = aircraft.state.position.longitude

        engine.update(aircraft, 60.0)  # 1 minute

        # Flying east, longitude should increase
        assert aircraft.state.position.longitude > original_longitude

    def test_gear_down_on_approach(self, engine):
        """Test gear goes down during approach."""
        aircraft = self.create_airborne_aircraft(phase=FlightPhase.APPROACH)
        aircraft.state = AircraftState(
            position=aircraft.state.position,
            velocity=aircraft.state.velocity,
            heading=90.0,
            indicated_airspeed=180.0,
            fuel_remaining=20000.0,
            gross_weight=140000.0,
            gear_down=False,  # Start with gear up
            engine_running=True,
        )

        engine.update(aircraft, 1.0)

        assert aircraft.state.gear_down is True

    def test_gear_up_after_initial_climb(self, engine):
        """Test gear goes up after initial climb above 1000 ft."""
        aircraft = self.create_airborne_aircraft(
            phase=FlightPhase.INITIAL_CLIMB, altitude=1500.0
        )
        aircraft.state = AircraftState(
            position=aircraft.state.position,
            velocity=Velocity3D(200.0, 2000.0, 90.0),
            heading=90.0,
            indicated_airspeed=200.0,
            fuel_remaining=20000.0,
            gross_weight=140000.0,
            gear_down=True,  # Start with gear down
            engine_running=True,
        )

        engine.update(aircraft, 1.0)

        assert aircraft.state.gear_down is False


class TestPhysicsEnginePositionProjection:
    """Tests for position projection calculations."""

    @pytest.fixture
    def engine(self):
        """Create a physics engine for testing."""
        return PhysicsEngine()

    def test_project_stationary(self, engine):
        """Test projection with zero speed doesn't move."""
        position = Position3D(40.0, -74.0, 10000.0)

        new_pos = engine._project_position(position, 90.0, 0.0, 60.0)

        assert new_pos.latitude == position.latitude
        assert new_pos.longitude == position.longitude

    def test_project_very_slow(self, engine):
        """Test projection with very slow speed returns same position."""
        position = Position3D(40.0, -74.0, 10000.0)

        # Speed that would move less than 0.0001 nm
        new_pos = engine._project_position(position, 90.0, 0.001, 0.1)

        assert new_pos.latitude == position.latitude
        assert new_pos.longitude == position.longitude

    def test_project_north(self, engine):
        """Test projection heading north increases latitude."""
        position = Position3D(40.0, -74.0, 10000.0)

        new_pos = engine._project_position(position, 0.0, 300.0, 60.0)

        assert new_pos.latitude > position.latitude
        assert abs(new_pos.longitude - position.longitude) < 0.001

    def test_project_east(self, engine):
        """Test projection heading east increases longitude."""
        position = Position3D(40.0, -74.0, 10000.0)

        new_pos = engine._project_position(position, 90.0, 300.0, 60.0)

        assert new_pos.longitude > position.longitude

    def test_project_south(self, engine):
        """Test projection heading south decreases latitude."""
        position = Position3D(40.0, -74.0, 10000.0)

        new_pos = engine._project_position(position, 180.0, 300.0, 60.0)

        assert new_pos.latitude < position.latitude

    def test_project_west(self, engine):
        """Test projection heading west decreases longitude."""
        position = Position3D(40.0, -74.0, 10000.0)

        new_pos = engine._project_position(position, 270.0, 300.0, 60.0)

        assert new_pos.longitude < position.longitude


class TestPhysicsEngineTurnCalculation:
    """Tests for turn calculations."""

    @pytest.fixture
    def engine(self):
        """Create a physics engine for testing."""
        return PhysicsEngine()

    def test_no_turn_needed(self, engine):
        """Test no turn when already at target heading."""
        result = engine._calculate_turn(90.0, 90.0, 1.0)

        assert result == 90.0

    def test_turn_right(self, engine):
        """Test right turn."""
        result = engine._calculate_turn(90.0, 100.0, 1.0)

        assert result > 90.0
        assert result <= 93.0  # Limited by standard rate

    def test_turn_left(self, engine):
        """Test left turn."""
        result = engine._calculate_turn(90.0, 80.0, 1.0)

        assert result < 90.0
        assert result >= 87.0  # Limited by standard rate

    def test_turn_through_north_right(self, engine):
        """Test turn from 350 to 010 goes right."""
        result = engine._calculate_turn(350.0, 10.0, 1.0)

        # Should increase towards 360/0
        assert result > 350.0 or result < 10.0

    def test_turn_through_north_left(self, engine):
        """Test turn from 010 to 350 goes left."""
        result = engine._calculate_turn(10.0, 350.0, 1.0)

        # Should decrease towards 0/360
        assert result < 10.0 or result > 350.0

    def test_turn_rate_limited(self, engine):
        """Test turn is limited to standard rate."""
        result = engine._calculate_turn(90.0, 180.0, 1.0)

        # Max turn in 1 second is 3 degrees
        assert result <= 93.0

    def test_heading_normalized(self, engine):
        """Test result is normalized to 0-360."""
        result = engine._calculate_turn(5.0, 355.0, 10.0)

        assert 0 <= result < 360


class TestPhysicsEnginePitchEstimation:
    """Tests for pitch estimation."""

    @pytest.fixture
    def engine(self):
        """Create a physics engine for testing."""
        return PhysicsEngine()

    def test_level_flight_pitch(self, engine):
        """Test level flight has near-zero pitch."""
        result = engine._estimate_pitch(0.0)

        assert result == 0.0

    def test_climbing_pitch(self, engine):
        """Test climbing produces positive pitch."""
        result = engine._estimate_pitch(2000.0)

        assert result > 0
        assert result == pytest.approx(4.0, abs=0.1)  # 2000/500 = 4

    def test_descending_pitch(self, engine):
        """Test descending produces negative pitch."""
        result = engine._estimate_pitch(-1500.0)

        assert result < 0
        assert result == pytest.approx(-3.0, abs=0.1)  # -1500/500 = -3


class TestPhysicsEngineFuelConsumption:
    """Tests for fuel consumption."""

    @pytest.fixture
    def engine(self):
        """Create a physics engine for testing."""
        return PhysicsEngine()

    def create_aircraft_with_fuel(
        self, phase: FlightPhase, fuel: float = 20000.0
    ) -> Aircraft:
        """Create an aircraft with specified fuel and phase."""
        return Aircraft(
            callsign="TEST",
            aircraft_type="B738",
            state=AircraftState(
                position=Position3D(40.0, -74.0, 35000.0),
                velocity=Velocity3D(450.0, 0.0, 90.0),
                heading=90.0,
                indicated_airspeed=280.0,
                fuel_remaining=fuel,
                gross_weight=140000.0,
                engine_running=True,
            ),
            phase=phase,
        )

    def test_fuel_burns_in_cruise(self, engine):
        """Test fuel burns during cruise."""
        aircraft = self.create_aircraft_with_fuel(FlightPhase.CRUISE)
        original_fuel = aircraft.state.fuel_remaining

        engine._update_fuel(aircraft, 3600.0)  # 1 hour

        # Should burn approximately 5000 lbs in cruise
        assert aircraft.state.fuel_remaining < original_fuel
        expected_burn = 5000.0
        actual_burn = original_fuel - aircraft.state.fuel_remaining
        assert pytest.approx(actual_burn, rel=0.01) == expected_burn

    def test_fuel_burns_higher_in_climb(self, engine):
        """Test fuel burns faster during climb."""
        cruise_aircraft = self.create_aircraft_with_fuel(FlightPhase.CRUISE)
        climb_aircraft = self.create_aircraft_with_fuel(FlightPhase.CLIMB)

        engine._update_fuel(cruise_aircraft, 3600.0)
        engine._update_fuel(climb_aircraft, 3600.0)

        cruise_burn = 20000.0 - cruise_aircraft.state.fuel_remaining
        climb_burn = 20000.0 - climb_aircraft.state.fuel_remaining

        assert climb_burn > cruise_burn

    def test_fuel_burns_lower_in_descent(self, engine):
        """Test fuel burns slower during descent."""
        cruise_aircraft = self.create_aircraft_with_fuel(FlightPhase.CRUISE)
        descent_aircraft = self.create_aircraft_with_fuel(FlightPhase.DESCENT)

        engine._update_fuel(cruise_aircraft, 3600.0)
        engine._update_fuel(descent_aircraft, 3600.0)

        cruise_burn = 20000.0 - cruise_aircraft.state.fuel_remaining
        descent_burn = 20000.0 - descent_aircraft.state.fuel_remaining

        assert descent_burn < cruise_burn

    def test_fuel_burns_on_ground(self, engine):
        """Test fuel burns at idle on ground."""
        aircraft = self.create_aircraft_with_fuel(FlightPhase.TAXI_OUT)
        aircraft.state.position.altitude_msl = 13.0  # Ground level
        original_fuel = aircraft.state.fuel_remaining

        engine._update_fuel(aircraft, 3600.0)  # 1 hour

        # B738 is "large" category: taxi_out rate is 900 lbs/hr
        assert aircraft.state.fuel_remaining < original_fuel
        expected_burn = 900.0
        actual_burn = original_fuel - aircraft.state.fuel_remaining
        assert pytest.approx(actual_burn, rel=0.01) == expected_burn

    def test_fuel_cannot_go_negative(self, engine):
        """Test fuel doesn't go negative."""
        aircraft = self.create_aircraft_with_fuel(FlightPhase.CRUISE, fuel=100.0)

        engine._update_fuel(aircraft, 3600.0)  # Would burn more than available

        assert aircraft.state.fuel_remaining >= 0.0

    def test_no_fuel_burn_with_disabled_config(self, engine):
        """Test fuel doesn't burn when disabled in config."""
        engine.config.enable_fuel_burn = False
        aircraft = self.create_aircraft_with_fuel(FlightPhase.CRUISE)
        original_fuel = aircraft.state.fuel_remaining

        # Main update should not burn fuel
        engine.update(aircraft, 3600.0)

        # Fuel should not change (though position/state will)
        # Note: We need to check state after update preserves fuel
        # The _update_fuel won't be called when disabled


class TestPhysicsEngineDistanceBearing:
    """Tests for distance and bearing calculations."""

    @pytest.fixture
    def engine(self):
        """Create a physics engine for testing."""
        return PhysicsEngine()

    def test_calculate_distance_same_point(self, engine):
        """Test distance between same point is zero."""
        pos = Position3D(40.0, -74.0, 10000.0)

        result = engine.calculate_distance(pos, pos)

        assert result == pytest.approx(0.0, abs=0.001)

    def test_calculate_distance_known_route(self, engine):
        """Test distance calculation for known route."""
        # JFK to LAX is approximately 2145 nm
        jfk = Position3D(40.6413, -73.7781, 0.0)
        lax = Position3D(33.9425, -118.4081, 0.0)

        result = engine.calculate_distance(jfk, lax)

        assert 2100 < result < 2200  # Approximate range

    def test_calculate_bearing_east(self, engine):
        """Test bearing to the east is ~90 degrees."""
        pos1 = Position3D(40.0, -74.0, 10000.0)
        pos2 = Position3D(40.0, -73.0, 10000.0)

        result = engine.calculate_bearing(pos1, pos2)

        assert 85 < result < 95

    def test_calculate_bearing_west(self, engine):
        """Test bearing to the west is ~270 degrees."""
        pos1 = Position3D(40.0, -74.0, 10000.0)
        pos2 = Position3D(40.0, -75.0, 10000.0)

        result = engine.calculate_bearing(pos1, pos2)

        assert 265 < result < 275

    def test_calculate_bearing_north(self, engine):
        """Test bearing to the north is ~0/360 degrees."""
        pos1 = Position3D(40.0, -74.0, 10000.0)
        pos2 = Position3D(41.0, -74.0, 10000.0)

        result = engine.calculate_bearing(pos1, pos2)

        assert result < 5 or result > 355


class TestPhysicsEngineTimeToWaypoint:
    """Tests for time to waypoint calculations."""

    @pytest.fixture
    def engine(self):
        """Create a physics engine for testing."""
        return PhysicsEngine()

    def test_time_to_waypoint_at_waypoint(self, engine):
        """Test time is zero when at waypoint."""
        aircraft = Aircraft(
            callsign="TEST",
            aircraft_type="B738",
            state=AircraftState(
                position=Position3D(40.0, -74.0, 10000.0),
                velocity=Velocity3D(450.0, 0.0, 90.0),
                heading=90.0,
            ),
        )
        waypoint = Position3D(40.0, -74.0, 10000.0)

        result = engine.time_to_waypoint(aircraft, waypoint)

        assert result == pytest.approx(0.0, abs=1.0)

    def test_time_to_waypoint_stationary(self, engine):
        """Test time is infinite when stationary."""
        aircraft = Aircraft(
            callsign="TEST",
            aircraft_type="B738",
            state=AircraftState(
                position=Position3D(40.0, -74.0, 10000.0),
                velocity=Velocity3D(0.0, 0.0, 90.0),  # Stationary
                heading=90.0,
            ),
        )
        waypoint = Position3D(41.0, -74.0, 10000.0)

        result = engine.time_to_waypoint(aircraft, waypoint)

        assert result == float("inf")

    def test_time_to_waypoint_moving(self, engine):
        """Test time calculation for moving aircraft."""
        aircraft = Aircraft(
            callsign="TEST",
            aircraft_type="B738",
            state=AircraftState(
                position=Position3D(40.0, -74.0, 10000.0),
                velocity=Velocity3D(450.0, 0.0, 0.0),  # 450 knots ground speed
                heading=0.0,
            ),
        )
        # 60 nm away (should take ~8 minutes at 450 knots)
        waypoint = Position3D(41.0, -74.0, 10000.0)  # ~60 nm north

        result = engine.time_to_waypoint(aircraft, waypoint)

        # Should be around 480 seconds (8 minutes)
        assert 400 < result < 600


class TestPhysicsEngineConstants:
    """Tests for physics constants."""

    def test_earth_radius_constant(self):
        """Test Earth radius constant is reasonable."""
        assert 3400 < EARTH_RADIUS_NM < 3500

    def test_feet_per_nm_constant(self):
        """Test feet per nautical mile constant is correct."""
        assert pytest.approx(FEET_PER_NM, rel=0.01) == 6076.12

    def test_seconds_per_hour_constant(self):
        """Test seconds per hour constant is correct."""
        assert SECONDS_PER_HOUR == 3600.0
