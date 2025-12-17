"""Tests for the physics engine."""

import pytest
import math
from atcsim.entities.aircraft import Position3D, Velocity3D, Aircraft, AircraftState, FlightPhase
from atcsim.physics.atmosphere import Atmosphere
from atcsim.physics.physics_engine import PhysicsEngine


class TestPosition3D:
    """Tests for Position3D."""

    def test_distance_same_point(self):
        """Distance to same point is zero."""
        pos = Position3D(40.0, -74.0, 1000)
        assert pos.distance_to(pos) == pytest.approx(0.0, abs=0.01)

    def test_distance_known_points(self):
        """Test distance calculation with known points."""
        # JFK to LAX is approximately 2145 nm
        jfk = Position3D(40.6398, -73.7789, 0)
        lax = Position3D(33.9425, -118.4081, 0)
        distance = jfk.distance_to(lax)
        assert 2100 < distance < 2200

    def test_bearing_north(self):
        """Test bearing calculation due north."""
        pos1 = Position3D(40.0, -74.0, 0)
        pos2 = Position3D(41.0, -74.0, 0)  # Due north
        bearing = pos1.bearing_to(pos2)
        assert bearing == pytest.approx(0.0, abs=1.0)

    def test_bearing_east(self):
        """Test bearing calculation due east."""
        pos1 = Position3D(40.0, -74.0, 0)
        pos2 = Position3D(40.0, -73.0, 0)  # Due east
        bearing = pos1.bearing_to(pos2)
        assert bearing == pytest.approx(90.0, abs=1.0)

    def test_project_north(self):
        """Test position projection due north."""
        pos = Position3D(40.0, -74.0, 1000)
        new_pos = pos.project(0, 60)  # 60 nm north ≈ 1 degree
        assert new_pos.latitude > pos.latitude
        assert new_pos.longitude == pytest.approx(pos.longitude, abs=0.01)

    def test_project_east(self):
        """Test position projection due east."""
        pos = Position3D(40.0, -74.0, 1000)
        new_pos = pos.project(90, 50)  # 50 nm east
        assert new_pos.latitude == pytest.approx(pos.latitude, abs=0.1)
        assert new_pos.longitude > pos.longitude


class TestAtmosphere:
    """Tests for Atmosphere model."""

    def test_sea_level_conditions(self):
        """Test standard sea level conditions."""
        atm = Atmosphere()
        conditions = atm.at_altitude(0)

        assert conditions.temperature_c == pytest.approx(15.0, abs=1.0)
        assert conditions.pressure_pa == pytest.approx(101325, rel=0.01)

    def test_temperature_decreases_with_altitude(self):
        """Temperature should decrease with altitude in troposphere."""
        atm = Atmosphere()

        cond_low = atm.at_altitude(10000)
        cond_high = atm.at_altitude(30000)

        assert cond_high.temperature_k < cond_low.temperature_k

    def test_pressure_decreases_with_altitude(self):
        """Pressure should decrease with altitude."""
        atm = Atmosphere()

        cond_low = atm.at_altitude(10000)
        cond_high = atm.at_altitude(30000)

        assert cond_high.pressure_pa < cond_low.pressure_pa

    def test_tas_greater_than_cas_at_altitude(self):
        """TAS should be greater than CAS at altitude."""
        atm = Atmosphere()

        cas = 250  # knots
        tas = atm.cas_to_tas(cas, 35000)

        assert tas > cas

    def test_mach_conversion(self):
        """Test Mach to TAS conversion."""
        atm = Atmosphere()

        tas = atm.mach_to_tas(0.78, 35000)
        mach_back = atm.tas_to_mach(tas, 35000)

        assert mach_back == pytest.approx(0.78, abs=0.01)


class TestPhysicsEngine:
    """Tests for PhysicsEngine."""

    def test_aircraft_position_updates(self):
        """Test that aircraft position updates over time."""
        physics = PhysicsEngine()

        aircraft = Aircraft(
            callsign="TEST",
            aircraft_type="B738",
            state=AircraftState(
                position=Position3D(40.0, -74.0, 35000),
                velocity=Velocity3D(450, 0, 90),  # 450 kts heading east
                heading=90.0,
                indicated_airspeed=280,
                true_airspeed=450,
            ),
            phase=FlightPhase.CRUISE,
        )

        initial_lon = aircraft.state.position.longitude

        # Update for 60 seconds
        physics.update(aircraft, 60.0)

        # Position should have moved east
        assert aircraft.state.position.longitude > initial_lon

    def test_aircraft_climbs_to_assigned_altitude(self):
        """Test that aircraft climbs to assigned altitude."""
        physics = PhysicsEngine()

        aircraft = Aircraft(
            callsign="TEST",
            aircraft_type="B738",
            state=AircraftState(
                position=Position3D(40.0, -74.0, 10000),
                velocity=Velocity3D(300, 0, 90),
                heading=90.0,
                indicated_airspeed=280,
            ),
            phase=FlightPhase.CLIMB,
            assigned_altitude=15000,
            cleared_altitude=15000,
        )

        # Update multiple times
        for _ in range(60):
            physics.update(aircraft, 1.0)

        # Should have climbed
        assert aircraft.state.position.altitude_msl > 10000

    def test_aircraft_descends_to_assigned_altitude(self):
        """Test that aircraft descends to assigned altitude."""
        physics = PhysicsEngine()

        aircraft = Aircraft(
            callsign="TEST",
            aircraft_type="B738",
            state=AircraftState(
                position=Position3D(40.0, -74.0, 35000),
                velocity=Velocity3D(400, 0, 90),
                heading=90.0,
                indicated_airspeed=280,
                true_airspeed=400,
            ),
            phase=FlightPhase.DESCENT,
            assigned_altitude=25000,
            cleared_altitude=25000,
        )

        initial_alt = aircraft.state.position.altitude_msl

        # Update multiple times
        for _ in range(60):
            physics.update(aircraft, 1.0)

        # Should have descended
        assert aircraft.state.position.altitude_msl < initial_alt

    def test_aircraft_turns_to_assigned_heading(self):
        """Test that aircraft turns to assigned heading."""
        physics = PhysicsEngine()

        aircraft = Aircraft(
            callsign="TEST",
            aircraft_type="B738",
            state=AircraftState(
                position=Position3D(40.0, -74.0, 35000),
                velocity=Velocity3D(450, 0, 90),
                heading=90.0,
                indicated_airspeed=280,
            ),
            phase=FlightPhase.CRUISE,
            assigned_heading=180,
        )

        # Update for 60 seconds (should be enough for a 90 degree turn)
        for _ in range(60):
            physics.update(aircraft, 1.0)

        # Heading should have changed towards 180
        assert aircraft.state.heading != 90.0

    def test_fuel_consumption(self):
        """Test that fuel is consumed during flight."""
        physics = PhysicsEngine()

        aircraft = Aircraft(
            callsign="TEST",
            aircraft_type="B738",
            state=AircraftState(
                position=Position3D(40.0, -74.0, 35000),
                velocity=Velocity3D(450, 0, 90),
                heading=90.0,
                fuel_remaining=30000,
                gross_weight=150000,
                engine_running=True,
            ),
            phase=FlightPhase.CRUISE,
        )

        initial_fuel = aircraft.state.fuel_remaining

        # Update for 60 seconds
        physics.update(aircraft, 60.0)

        # Fuel should have decreased
        assert aircraft.state.fuel_remaining < initial_fuel
