"""Shared fixtures for FAA compliance tests.

Provides common test infrastructure including:
- Aircraft with various configurations
- Controller positions
- Airport/runway configurations
- Standard test scenarios
"""

import pytest
from datetime import datetime, timezone, timedelta
from typing import Optional

from atcsim.entities.aircraft import (
    Aircraft,
    AircraftCategory,
    AircraftState,
    Position3D,
    Velocity3D,
    FlightPhase,
)
from atcsim.entities.clearance import (
    ClearanceDelivery,
    Clearance,
    ClearanceType,
    ClearanceStatus,
)
from atcsim.atc.separation import SeparationManager
from atcsim.atc.emergency import EmergencyHandler, create_emergency_handler
from atcsim.atc.sequencing import DepartureSequencer
from atcsim.core.fuel import FuelState


# =============================================================================
# AIRCRAFT FIXTURES
# =============================================================================

@pytest.fixture
def heavy_aircraft() -> Aircraft:
    """Create a heavy wake category aircraft (B777)."""
    return Aircraft(
        callsign="UAL123",
        aircraft_type="B77W",
        category=AircraftCategory.HEAVY,
        state=AircraftState(
            position=Position3D(latitude=40.6398, longitude=-73.7789, altitude_msl=0),
            velocity=Velocity3D(ground_speed=0, vertical_speed=0, track=90),
            heading=90.0,
        ),
        phase=FlightPhase.PREFLIGHT,
        squawk_code="1234",
    )


@pytest.fixture
def large_aircraft() -> Aircraft:
    """Create a large wake category aircraft (B737)."""
    return Aircraft(
        callsign="AAL456",
        aircraft_type="B738",
        category=AircraftCategory.LARGE,
        state=AircraftState(
            position=Position3D(latitude=40.6398, longitude=-73.7789, altitude_msl=0),
            velocity=Velocity3D(ground_speed=0, vertical_speed=0, track=90),
            heading=90.0,
        ),
        phase=FlightPhase.PREFLIGHT,
        squawk_code="2345",
    )


@pytest.fixture
def small_aircraft() -> Aircraft:
    """Create a small wake category aircraft (C172)."""
    return Aircraft(
        callsign="N12345",
        aircraft_type="C172",
        category=AircraftCategory.SMALL,
        state=AircraftState(
            position=Position3D(latitude=40.6398, longitude=-73.7789, altitude_msl=0),
            velocity=Velocity3D(ground_speed=0, vertical_speed=0, track=90),
            heading=90.0,
        ),
        phase=FlightPhase.PREFLIGHT,
        squawk_code="1200",
    )


@pytest.fixture
def super_aircraft() -> Aircraft:
    """Create a super wake category aircraft (A380)."""
    return Aircraft(
        callsign="UAE1",
        aircraft_type="A388",
        category=AircraftCategory.SUPER,
        state=AircraftState(
            position=Position3D(latitude=40.6398, longitude=-73.7789, altitude_msl=0),
            velocity=Velocity3D(ground_speed=0, vertical_speed=0, track=90),
            heading=90.0,
        ),
        phase=FlightPhase.PREFLIGHT,
        squawk_code="3456",
    )


# =============================================================================
# FUEL STATE FIXTURES
# =============================================================================

@pytest.fixture
def normal_fuel_state() -> FuelState:
    """Aircraft with normal fuel reserves."""
    return FuelState(
        current_lbs=50000,
        burn_rate_lbs_hr=5500,
        min_landing_lbs=5000,
        reserve_lbs=8000,
    )


@pytest.fixture
def low_fuel_state() -> FuelState:
    """Aircraft approaching minimum fuel."""
    return FuelState(
        current_lbs=15000,
        burn_rate_lbs_hr=5500,
        min_landing_lbs=5000,
        reserve_lbs=8000,
    )


@pytest.fixture
def emergency_fuel_state() -> FuelState:
    """Aircraft in fuel emergency (below minimum)."""
    return FuelState(
        current_lbs=4500,
        burn_rate_lbs_hr=5500,
        min_landing_lbs=5000,
        reserve_lbs=8000,
    )


# =============================================================================
# ATC FIXTURES
# =============================================================================

@pytest.fixture
def separation_manager() -> SeparationManager:
    """Create a separation manager."""
    return SeparationManager()


@pytest.fixture
def emergency_handler() -> EmergencyHandler:
    """Create an emergency handler."""
    return create_emergency_handler()


@pytest.fixture
def departure_sequencer() -> DepartureSequencer:
    """Create a departure sequencer for KJFK."""
    jfk_runway_list = ["4L", "4R", "13L", "13R", "22L", "22R", "31L", "31R"]
    return DepartureSequencer(airport_icao="KJFK", runways=jfk_runway_list)


# =============================================================================
# CLEARANCE FIXTURES
# =============================================================================

@pytest.fixture
def clearance_delivery() -> ClearanceDelivery:
    """Create a clearance delivery system."""
    return ClearanceDelivery(facility="KJFK")


@pytest.fixture
def ifr_clearance() -> Clearance:
    """Create a standard IFR clearance with all CRAFT components.

    CRAFT = Cleared-to, Route, Altitude, Frequency, Transponder
    """
    return Clearance(
        clearance_type=ClearanceType.IFR_CLEARANCE,
        aircraft_callsign="AAL123",
        issued_by="KJFK_CLR",
        # C - Cleared to (stored in fix for destination)
        fix="KLAX",
        # R - Route
        route=["DEEZZ5", "MERIT", "J584", "GRAMM"],
        # A - Altitude (initial)
        altitude=5000,
        # F - Frequency
        departure_frequency="135.9",
        frequency="121.9",
        # T - Transponder
        squawk_code="4521",
    )


# =============================================================================
# AIRPORT FIXTURES
# =============================================================================

@pytest.fixture
def jfk_runways() -> dict:
    """JFK runway configurations."""
    return {
        "4L": {"heading": 40, "length_ft": 12079, "width_ft": 150, "ils": True},
        "4R": {"heading": 40, "length_ft": 8400, "width_ft": 200, "ils": True},
        "13L": {"heading": 130, "length_ft": 14572, "width_ft": 150, "ils": True},
        "13R": {"heading": 130, "length_ft": 14511, "width_ft": 200, "ils": True},
        "22L": {"heading": 220, "length_ft": 11351, "width_ft": 200, "ils": True},
        "22R": {"heading": 220, "length_ft": 8400, "width_ft": 200, "ils": True},
        "31L": {"heading": 310, "length_ft": 14511, "width_ft": 200, "ils": True},
        "31R": {"heading": 310, "length_ft": 14572, "width_ft": 150, "ils": True},
    }


# =============================================================================
# TIME HELPERS
# =============================================================================

@pytest.fixture
def current_time() -> datetime:
    """Get current UTC time."""
    return datetime.now(timezone.utc)


@pytest.fixture
def sim_time() -> datetime:
    """Get simulated time (noon UTC)."""
    return datetime.now(timezone.utc).replace(hour=12, minute=0, second=0, microsecond=0)


# =============================================================================
# WAKE TURBULENCE INTERVAL CONSTANTS (7110.65 7-4-4)
# =============================================================================

WAKE_INTERVALS_DEPARTURE_SEC = {
    # (Leader, Follower): Interval in seconds
    (AircraftCategory.SUPER, AircraftCategory.SUPER): 120,  # 2 min
    (AircraftCategory.SUPER, AircraftCategory.HEAVY): 120,  # 2 min
    (AircraftCategory.SUPER, AircraftCategory.LARGE): 180,  # 3 min
    (AircraftCategory.SUPER, AircraftCategory.SMALL): 180,  # 3 min
    (AircraftCategory.HEAVY, AircraftCategory.HEAVY): 120,  # 2 min
    (AircraftCategory.HEAVY, AircraftCategory.LARGE): 120,  # 2 min
    (AircraftCategory.HEAVY, AircraftCategory.SMALL): 180,  # 3 min
}

WAKE_INTERVALS_ARRIVAL_NM = {
    # (Leader, Follower): Distance in NM
    (AircraftCategory.SUPER, AircraftCategory.HEAVY): 6,
    (AircraftCategory.SUPER, AircraftCategory.LARGE): 7,
    (AircraftCategory.SUPER, AircraftCategory.SMALL): 8,
    (AircraftCategory.HEAVY, AircraftCategory.HEAVY): 4,
    (AircraftCategory.HEAVY, AircraftCategory.LARGE): 5,
    (AircraftCategory.HEAVY, AircraftCategory.SMALL): 6,
}


# =============================================================================
# RVSM CONSTANTS (7110.65 5-1-1)
# =============================================================================

RVSM_FLOOR_FT = 29000  # FL290
RVSM_CEILING_FT = 41000  # FL410
RVSM_VERTICAL_SEPARATION_FT = 1000
NON_RVSM_VERTICAL_SEPARATION_FT = 2000


# =============================================================================
# SPEED LIMITS (14 CFR 91.117)
# =============================================================================

SPEED_LIMIT_BELOW_10000_KTS = 250
SPEED_LIMIT_CLASS_B_KTS = 200  # Below Class B ceiling
SPEED_LIMIT_CLASS_C_D_KTS = 200  # Within 4NM of primary airport


# =============================================================================
# FUEL REQUIREMENTS (14 CFR 91.167)
# =============================================================================

IFR_FUEL_RESERVE_MINUTES = 45  # 45 minutes at normal cruise
VFR_DAY_FUEL_RESERVE_MINUTES = 30
VFR_NIGHT_FUEL_RESERVE_MINUTES = 45
