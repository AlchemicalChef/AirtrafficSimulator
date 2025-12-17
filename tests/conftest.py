"""Pytest configuration and fixtures."""

import pytest
from datetime import datetime, timezone

from atcsim.core.engine import SimulationEngine, SimulationConfig
from atcsim.core.time_manager import TimeManagerConfig, TimeMode
from atcsim.entities.aircraft import (
    Aircraft,
    AircraftState,
    AircraftCategory,
    FlightPhase,
    Position3D,
    Velocity3D,
)
from atcsim.entities.airport import create_kjfk


@pytest.fixture
def simulation_config() -> SimulationConfig:
    """Create a test simulation configuration."""
    return SimulationConfig(
        time_config=TimeManagerConfig(
            initial_time=datetime(2025, 1, 15, 12, 0, 0, tzinfo=timezone.utc),
            time_scale=100.0,  # Fast for testing
            mode=TimeMode.AS_FAST_AS_POSSIBLE,
        ),
    )


@pytest.fixture
def engine(simulation_config: SimulationConfig) -> SimulationEngine:
    """Create a test simulation engine."""
    return SimulationEngine(simulation_config)


@pytest.fixture
def jfk_airport():
    """Create JFK airport fixture."""
    return create_kjfk()


@pytest.fixture
def sample_aircraft() -> Aircraft:
    """Create a sample aircraft for testing."""
    return Aircraft(
        callsign="TEST123",
        aircraft_type="B738",
        category=AircraftCategory.LARGE,
        state=AircraftState(
            position=Position3D(40.6398, -73.7789, 35000),
            velocity=Velocity3D(450, 0, 90),
            heading=90.0,
            indicated_airspeed=280,
            true_airspeed=450,
            mach=0.78,
            fuel_remaining=30000,
            gross_weight=150000,
        ),
        phase=FlightPhase.CRUISE,
    )


@pytest.fixture
def departing_aircraft() -> Aircraft:
    """Create an aircraft ready for departure."""
    return Aircraft(
        callsign="DEP001",
        aircraft_type="A320",
        category=AircraftCategory.LARGE,
        state=AircraftState(
            position=Position3D(40.6398, -73.7789, 13),
            velocity=Velocity3D(0, 0, 134),
            heading=134.0,
            fuel_remaining=25000,
            gross_weight=160000,
            gear_down=True,
        ),
        phase=FlightPhase.PREFLIGHT,
    )
