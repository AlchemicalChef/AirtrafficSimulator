"""Fixtures for surveillance system tests."""

import pytest
from datetime import datetime

from atcsim.entities.aircraft import Position3D
from atcsim.surveillance.radar import (
    SurveillanceRadar,
    RadarConfig,
    RadarType,
    create_terminal_radar,
    create_enroute_radar,
)
from atcsim.surveillance.ads_b import (
    ADSBTransponder,
    ADSBReceiver,
    create_adsb_transponder,
    create_adsb_receiver,
)
from atcsim.surveillance.mlat import (
    MLATSystem,
    create_surface_mlat_system,
)
from atcsim.surveillance.fusion import (
    SensorFusion,
    create_sensor_fusion,
)
from atcsim.surveillance.manager import (
    SurveillanceManager,
    create_surveillance_manager,
)


@pytest.fixture
def sample_position() -> Position3D:
    """Create a sample aircraft position."""
    return Position3D(
        latitude=40.6413,
        longitude=-73.7781,
        altitude_msl=5000.0,
    )


@pytest.fixture
def sample_positions() -> dict[str, Position3D]:
    """Create sample aircraft positions for testing."""
    return {
        "AAL123": Position3D(latitude=40.6413, longitude=-73.7781, altitude_msl=5000.0),
        "UAL456": Position3D(latitude=40.6500, longitude=-73.8000, altitude_msl=8000.0),
        "DAL789": Position3D(latitude=40.6200, longitude=-73.7500, altitude_msl=3000.0),
    }


@pytest.fixture
def terminal_radar() -> SurveillanceRadar:
    """Create a terminal radar for testing."""
    return create_terminal_radar(
        name="JFK_ASR",
        latitude=40.6413,
        longitude=-73.7781,
        elevation_ft=100,
    )


@pytest.fixture
def enroute_radar() -> SurveillanceRadar:
    """Create an enroute radar for testing."""
    return create_enroute_radar(
        name="ZNY_ARSR",
        latitude=41.0,
        longitude=-74.0,
        elevation_ft=500,
    )


@pytest.fixture
def adsb_receiver() -> ADSBReceiver:
    """Create an ADS-B receiver for testing."""
    return create_adsb_receiver(
        latitude=40.6413,
        longitude=-73.7781,
        altitude_ft=100,
    )


@pytest.fixture
def mlat_system() -> MLATSystem:
    """Create an MLAT system for testing."""
    return create_surface_mlat_system(
        system_id="JFK_MLAT",
    )


@pytest.fixture
def sensor_fusion() -> SensorFusion:
    """Create a sensor fusion engine for testing."""
    return create_sensor_fusion()


@pytest.fixture
def surveillance_manager() -> SurveillanceManager:
    """Create a surveillance manager for testing."""
    return create_surveillance_manager(
        facility_id="KJFK",
        latitude=40.6413,
        longitude=-73.7781,
        elevation_ft=100,
    )
