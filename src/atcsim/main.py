"""
Main entry point for the ATC Simulator.

Provides CLI interface and demo mode for the simulation.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import sys
from datetime import datetime, timezone, timedelta
from dataclasses import dataclass
from typing import Optional

from dotenv import load_dotenv
from rich.console import Console
from rich.live import Live
from rich.table import Table
from rich.panel import Panel
from rich.layout import Layout
from rich.text import Text

# Load environment variables from .env file
load_dotenv()

from atcsim.core.engine import SimulationEngine, SimulationConfig
from atcsim.core.time_manager import TimeManagerConfig, TimeMode
from atcsim.entities.aircraft import (
    Aircraft,
    AircraftConfiguration,
    AircraftState,
    AircraftCategory,
    FlightPhase,
    Position3D,
    Velocity3D,
)
from atcsim.entities.airport import (
    create_kjfk, create_kewr, create_klga, create_kteb,
    create_khpn, create_kfrg, create_kcdw,
)
from atcsim.agents.controller.core import ControllerAgent
from atcsim.agents.human_factors import ExperienceLevel, FatigueLevel

# MAS and demo imports (optional, graceful fallback)
MAS_DEMO_AVAILABLE = False
try:
    from atcsim.agents.integration import (
        AircraftPilot,
        AircraftCrewIntegration,
        FacilityController,
    )
    from atcsim.agents.crew_scheduling import (
        CrewScheduler, CrewDutyState, CrewBase, CrewStatus,
        create_crew_member, create_crew_base,
    )
    from atcsim.demo.event_scheduler import (
        DemoEventScheduler, DemoEvent, EventPhase, DemoEventType
    )
    from atcsim.demo.validation_collector import ValidationCollector
    from atcsim.demo.ground_demo import (
        DemoTurnaroundManager,
        create_demo_turnaround_manager,
    )
    from atcsim.demo.arrival_scheduler import ArrivalScheduler, ArrivalSchedulerConfig
    from atcsim.atc.safety_alerts import SafetyAlert, AlertType, AlertSeverity
    from atcsim.core.simulation_manager import SimulationManager
    MAS_DEMO_AVAILABLE = True
except ImportError:
    pass  # MAS_DEMO_AVAILABLE stays False


# Setup logging
logging.basicConfig(
    level=logging.WARNING,  # Reduced noise for demo
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


console = Console()


@dataclass
class GroundOperation:
    """Represents an active ground operation at a gate."""

    gate: str
    registration: str
    activity: str
    minutes_remaining: int


@dataclass
class ControllerStatus:
    """Status of a controller position."""

    position_id: str
    facility: str
    tracked_count: int
    workload: str


# Airport reference positions for controller assignment
AIRPORT_POSITIONS = {
    "JFK": (40.6398, -73.7789),
    "EWR": (40.6895, -74.1745),
    "LGA": (40.7769, -73.8740),
    "TEB": (40.8501, -74.0608),
    "HPN": (41.0670, -73.7076),
    "FRG": (40.7288, -73.4134),
    "CDW": (40.8752, -74.2814),
}


def determine_nearest_airport(aircraft: Aircraft) -> str:
    """
    Determine the nearest airport for an aircraft based on its position.

    For ground aircraft, uses position to find closest airport.
    For airborne aircraft in approach/departure phases, also uses position.

    Returns:
        Airport ICAO code without 'K' prefix (e.g., 'JFK', 'LGA', 'EWR')
    """
    import math

    pos = aircraft.state.position
    ac_lat, ac_lon = pos.latitude, pos.longitude

    min_dist = float('inf')
    nearest = "JFK"  # Default

    for airport, (apt_lat, apt_lon) in AIRPORT_POSITIONS.items():
        # Simple Euclidean distance (good enough for nearby airports)
        dist = math.sqrt((ac_lat - apt_lat) ** 2 + (ac_lon - apt_lon) ** 2)
        if dist < min_dist:
            min_dist = dist
            nearest = airport

    return nearest


def create_expanded_aircraft() -> list[Aircraft]:
    """
    Create an expanded aircraft fleet for the simulation.

    Returns 25 aircraft at various flight phases:
    - 6 departures (preflight to initial climb)
    - 6 arrivals (cruise to taxi in)
    - 2 overflights (cargo)
    - 1 holding
    - 2 emergencies (fuel emergency + engine failure on final)
    - 2 additional arrivals (final approach)
    - 6 Teterboro GA/Executive aircraft (various phases)
    """
    aircraft_list = []

    # ========== DEPARTURES (6) ==========

    # AAL123 - Preflight at gate (push in 5 min)
    aircraft_list.append(
        Aircraft(
            callsign="AAL123",
            aircraft_type="B738",
            category=AircraftCategory.LARGE,
            airline_icao="AAL",
            registration="N123AA",
            state=AircraftState(
                position=Position3D(latitude=40.6398, longitude=-73.7789, altitude_msl=13.0),
                velocity=Velocity3D(ground_speed=0, vertical_speed=0, track=134),
                heading=134.0,
                indicated_airspeed=0,
                fuel_remaining=35000,
                gross_weight=155000,
            ),
            phase=FlightPhase.PREFLIGHT,
            squawk_code="1234",
        )
    )

    # UAL201 - Pushback in progress
    aircraft_list.append(
        Aircraft(
            callsign="UAL201",
            aircraft_type="A320",
            category=AircraftCategory.LARGE,
            airline_icao="UAL",
            registration="N201UA",
            state=AircraftState(
                position=Position3D(latitude=40.6405, longitude=-73.7795, altitude_msl=13.0),
                velocity=Velocity3D(ground_speed=3, vertical_speed=0, track=314),
                heading=314.0,
                indicated_airspeed=0,
                fuel_remaining=28000,
                gross_weight=150000,
            ),
            phase=FlightPhase.PUSHBACK,
            squawk_code="1235",
        )
    )

    # DAL789 - Taxi out to runway 31L
    aircraft_list.append(
        Aircraft(
            callsign="DAL789",
            aircraft_type="B739",
            category=AircraftCategory.LARGE,
            airline_icao="DAL",
            registration="N789DL",
            state=AircraftState(
                position=Position3D(latitude=40.6420, longitude=-73.7820, altitude_msl=13.0),
                velocity=Velocity3D(ground_speed=15, vertical_speed=0, track=310),
                heading=310.0,
                indicated_airspeed=0,
                fuel_remaining=32000,
                gross_weight=158000,
            ),
            phase=FlightPhase.TAXI_OUT,
            squawk_code="1236",
        )
    )

    # JBU415 - Holding short runway 31L
    aircraft_list.append(
        Aircraft(
            callsign="JBU415",
            aircraft_type="A321",
            category=AircraftCategory.LARGE,
            airline_icao="JBU",
            registration="N415JB",
            state=AircraftState(
                position=Position3D(latitude=40.6350, longitude=-73.7700, altitude_msl=13.0),
                velocity=Velocity3D(ground_speed=0, vertical_speed=0, track=310),
                heading=310.0,
                indicated_airspeed=0,
                fuel_remaining=30000,
                gross_weight=175000,
            ),
            phase=FlightPhase.HOLDING_SHORT,
            squawk_code="1237",
        )
    )

    # SWA892 - Takeoff roll on 31L
    aircraft_list.append(
        Aircraft(
            callsign="SWA892",
            aircraft_type="B738",
            category=AircraftCategory.LARGE,
            airline_icao="SWA",
            registration="N892WN",
            state=AircraftState(
                position=Position3D(latitude=40.6380, longitude=-73.7750, altitude_msl=13.0),
                velocity=Velocity3D(ground_speed=120, vertical_speed=0, track=310),
                heading=310.0,
                indicated_airspeed=120,
                fuel_remaining=35000,
                gross_weight=155000,
            ),
            phase=FlightPhase.TAKEOFF_ROLL,
            squawk_code="1238",
        )
    )

    # FFT102 - Initial climb 3000ft
    aircraft_list.append(
        Aircraft(
            callsign="FFT102",
            aircraft_type="A320",
            category=AircraftCategory.LARGE,
            airline_icao="FFT",
            registration="N102FR",
            state=AircraftState(
                position=Position3D(latitude=40.6500, longitude=-73.8000, altitude_msl=3000),
                velocity=Velocity3D(ground_speed=200, vertical_speed=2500, track=310),
                heading=310.0,
                indicated_airspeed=200,
                fuel_remaining=28000,
                gross_weight=152000,
            ),
            phase=FlightPhase.INITIAL_CLIMB,
            squawk_code="1239",
            assigned_altitude=5000,
            cleared_altitude=5000,
        )
    )

    # ========== ARRIVALS (6) ==========

    # UAL456 - Cruise at FL350, 80nm out
    aircraft_list.append(
        Aircraft(
            callsign="UAL456",
            aircraft_type="B739",
            category=AircraftCategory.LARGE,
            airline_icao="UAL",
            registration="N456UA",
            state=AircraftState(
                position=Position3D(latitude=41.5, longitude=-73.5, altitude_msl=35000),
                velocity=Velocity3D(ground_speed=450, vertical_speed=0, track=180),
                heading=180.0,
                indicated_airspeed=280,
                true_airspeed=450,
                mach=0.78,
                fuel_remaining=25000,
                gross_weight=145000,
            ),
            phase=FlightPhase.CRUISE,
            squawk_code="2345",
            assigned_altitude=35000,
        )
    )

    # DAL567 - Descent through FL240
    aircraft_list.append(
        Aircraft(
            callsign="DAL567",
            aircraft_type="B763",
            category=AircraftCategory.HEAVY,
            airline_icao="DAL",
            registration="N567DL",
            state=AircraftState(
                position=Position3D(latitude=41.2, longitude=-73.6, altitude_msl=24000),
                velocity=Velocity3D(ground_speed=380, vertical_speed=-1800, track=200),
                heading=200.0,
                indicated_airspeed=300,
                true_airspeed=380,
                fuel_remaining=35000,
                gross_weight=280000,
            ),
            phase=FlightPhase.DESCENT,
            squawk_code="2346",
            assigned_altitude=11000,
            cleared_altitude=11000,
        )
    )

    # AAL890 - Approach 15nm final
    aircraft_list.append(
        Aircraft(
            callsign="AAL890",
            aircraft_type="B738",
            category=AircraftCategory.LARGE,
            airline_icao="AAL",
            registration="N890AA",
            state=AircraftState(
                position=Position3D(latitude=40.85, longitude=-73.6, altitude_msl=4000),
                velocity=Velocity3D(ground_speed=200, vertical_speed=-800, track=220),
                heading=220.0,
                indicated_airspeed=180,
                fuel_remaining=12000,
                gross_weight=135000,
            ),
            phase=FlightPhase.APPROACH,
            squawk_code="2347",
            assigned_altitude=2500,
            cleared_altitude=2500,
        )
    )

    # JBU234 - Final approach 5nm
    aircraft_list.append(
        Aircraft(
            callsign="JBU234",
            aircraft_type="A320",
            category=AircraftCategory.LARGE,
            airline_icao="JBU",
            registration="N234JB",
            state=AircraftState(
                position=Position3D(latitude=40.72, longitude=-73.7, altitude_msl=1500),
                velocity=Velocity3D(ground_speed=140, vertical_speed=-700, track=130),
                heading=130.0,
                indicated_airspeed=140,
                fuel_remaining=10000,
                gross_weight=140000,
            ),
            phase=FlightPhase.FINAL_APPROACH,
            squawk_code="2348",
            assigned_altitude=0,
        )
    )

    # SKW4521 - Landing roll
    aircraft_list.append(
        Aircraft(
            callsign="SKW4521",
            aircraft_type="E175",
            category=AircraftCategory.LARGE,
            airline_icao="SKW",
            registration="N521SY",
            state=AircraftState(
                position=Position3D(latitude=40.6450, longitude=-73.7850, altitude_msl=13.0),
                velocity=Velocity3D(ground_speed=80, vertical_speed=0, track=130),
                heading=130.0,
                indicated_airspeed=80,
                fuel_remaining=5000,
                gross_weight=75000,
            ),
            phase=FlightPhase.LANDING_ROLL,
            squawk_code="2349",
        )
    )

    # ENY3892 - Taxi in to gate
    aircraft_list.append(
        Aircraft(
            callsign="ENY3892",
            aircraft_type="E145",
            category=AircraftCategory.LARGE,
            airline_icao="ENY",
            registration="N892EV",
            state=AircraftState(
                position=Position3D(latitude=40.6410, longitude=-73.7800, altitude_msl=13.0),
                velocity=Velocity3D(ground_speed=12, vertical_speed=0, track=90),
                heading=90.0,
                indicated_airspeed=0,
                fuel_remaining=3000,
                gross_weight=42000,
            ),
            phase=FlightPhase.TAXI_IN,
            squawk_code="2350",
        )
    )

    # ========== OVERFLIGHTS (2) ==========

    # FDX301 - Cargo, Memphis-Boston, FL370
    aircraft_list.append(
        Aircraft(
            callsign="FDX301",
            aircraft_type="B763",
            category=AircraftCategory.HEAVY,
            airline_icao="FDX",
            registration="N301FE",
            state=AircraftState(
                position=Position3D(latitude=40.8, longitude=-74.2, altitude_msl=37000),
                velocity=Velocity3D(ground_speed=480, vertical_speed=0, track=45),
                heading=45.0,
                indicated_airspeed=290,
                true_airspeed=480,
                mach=0.82,
                fuel_remaining=45000,
                gross_weight=320000,
            ),
            phase=FlightPhase.CRUISE,
            squawk_code="3001",
            assigned_altitude=37000,
        )
    )

    # UPS892 - Cargo, Louisville-EWR, FL390
    aircraft_list.append(
        Aircraft(
            callsign="UPS892",
            aircraft_type="B748",
            category=AircraftCategory.SUPER,
            airline_icao="UPS",
            registration="N892UP",
            state=AircraftState(
                position=Position3D(latitude=40.5, longitude=-74.5, altitude_msl=39000),
                velocity=Velocity3D(ground_speed=500, vertical_speed=0, track=60),
                heading=60.0,
                indicated_airspeed=285,
                true_airspeed=500,
                mach=0.85,
                fuel_remaining=120000,
                gross_weight=750000,
            ),
            phase=FlightPhase.CRUISE,
            squawk_code="3002",
            assigned_altitude=39000,
        )
    )

    # ========== HOLDING (1) ==========

    # AWE445 - Holding at CAMRN, FL110
    aircraft_list.append(
        Aircraft(
            callsign="AWE445",
            aircraft_type="A321",
            category=AircraftCategory.LARGE,
            airline_icao="AWE",
            registration="N445US",
            state=AircraftState(
                position=Position3D(latitude=40.9, longitude=-73.3, altitude_msl=11000),
                velocity=Velocity3D(ground_speed=220, vertical_speed=0, track=270),
                heading=270.0,
                indicated_airspeed=210,
                fuel_remaining=18000,
                gross_weight=165000,
            ),
            phase=FlightPhase.HOLDING,
            squawk_code="4001",
            assigned_altitude=11000,
        )
    )

    # ========== EMERGENCY (1) ==========

    # DAL911 - Fuel emergency, priority approach
    aircraft_list.append(
        Aircraft(
            callsign="DAL911",
            aircraft_type="B738",
            category=AircraftCategory.LARGE,
            airline_icao="DAL",
            registration="N911DL",
            state=AircraftState(
                position=Position3D(latitude=40.78, longitude=-73.55, altitude_msl=3000),
                velocity=Velocity3D(ground_speed=180, vertical_speed=-500, track=250),
                heading=250.0,
                indicated_airspeed=160,
                fuel_remaining=2500,  # Low fuel!
                gross_weight=130000,
            ),
            phase=FlightPhase.APPROACH,
            squawk_code="7700",  # Emergency squawk
            assigned_altitude=2500,
            cleared_altitude=2500,
        )
    )

    # AAL1549 - ENGINE FAILURE, short final to 13L, priority landing
    # 4nm from threshold, 1200ft, descending - critical emergency
    aircraft_list.append(
        Aircraft(
            callsign="AAL1549",
            aircraft_type="A320",
            category=AircraftCategory.LARGE,
            airline_icao="AAL",
            registration="N106US",
            state=AircraftState(
                position=Position3D(
                    latitude=40.6850,   # 4nm out on 13L approach
                    longitude=-73.7200,
                    altitude_msl=1200,  # Low, on glideslope
                ),
                velocity=Velocity3D(
                    ground_speed=145,
                    vertical_speed=-700,
                    track=134,  # Runway 13L heading
                ),
                heading=134.0,
                indicated_airspeed=140,
                fuel_remaining=12000,
                gross_weight=145000,
                gear_down=True,
                configuration=AircraftConfiguration.FLAPS_FULL,
            ),
            phase=FlightPhase.FINAL_APPROACH,
            squawk_code="7700",  # EMERGENCY
            assigned_altitude=0,
            cleared_altitude=0,
            cleared_runway="13L",
        )
    )

    # ========== ADDITIONAL ARRIVALS (2) ==========
    # These are prominent arrivals on final approach, clearly visible on radar

    # DAL2024 - On final approach runway 13L, 8nm out, descending through 2500ft
    aircraft_list.append(
        Aircraft(
            callsign="DAL2024",
            aircraft_type="B739",
            category=AircraftCategory.LARGE,
            airline_icao="DAL",
            registration="N2024DL",
            state=AircraftState(
                position=Position3D(latitude=40.75, longitude=-73.88, altitude_msl=2500),
                velocity=Velocity3D(ground_speed=160, vertical_speed=-700, track=130),
                heading=130.0,
                indicated_airspeed=150,
                fuel_remaining=8000,
                gross_weight=138000,
            ),
            phase=FlightPhase.FINAL_APPROACH,
            squawk_code="2401",
            assigned_altitude=0,
            cleared_altitude=0,
        )
    )

    # UAL2025 - On final approach runway 31L, 10nm out, descending through 3000ft
    aircraft_list.append(
        Aircraft(
            callsign="UAL2025",
            aircraft_type="A320",
            category=AircraftCategory.LARGE,
            airline_icao="UAL",
            registration="N2025UA",
            state=AircraftState(
                position=Position3D(latitude=40.55, longitude=-73.65, altitude_msl=3000),
                velocity=Velocity3D(ground_speed=150, vertical_speed=-700, track=310),
                heading=310.0,
                indicated_airspeed=145,
                fuel_remaining=9000,
                gross_weight=142000,
            ),
            phase=FlightPhase.FINAL_APPROACH,
            squawk_code="2402",
            assigned_altitude=0,
            cleared_altitude=0,
        )
    )

    # ========== TETERBORO GA/EXECUTIVE AIRCRAFT (6) ==========

    # N550GV - Gulfstream G550, departing TEB, taxi out
    aircraft_list.append(
        Aircraft(
            callsign="N550GV",
            aircraft_type="GLF5",
            category=AircraftCategory.LARGE,
            airline_icao=None,  # Private operation
            registration="N550GV",
            state=AircraftState(
                position=Position3D(latitude=40.8495, longitude=-74.0620, altitude_msl=9.0),
                velocity=Velocity3D(ground_speed=12, vertical_speed=0, track=190),
                heading=190.0,
                indicated_airspeed=0,
                fuel_remaining=25000,
                gross_weight=75000,
            ),
            phase=FlightPhase.TAXI_OUT,
            squawk_code="4501",
        )
    )

    # N750XL - Citation X, climbing out of TEB, 4000ft
    aircraft_list.append(
        Aircraft(
            callsign="N750XL",
            aircraft_type="C750",
            category=AircraftCategory.LARGE,
            airline_icao=None,
            registration="N750XL",
            state=AircraftState(
                position=Position3D(latitude=40.88, longitude=-74.10, altitude_msl=4000),
                velocity=Velocity3D(ground_speed=220, vertical_speed=2000, track=280),
                heading=280.0,
                indicated_airspeed=200,
                fuel_remaining=12000,
                gross_weight=32000,
            ),
            phase=FlightPhase.CLIMB,
            squawk_code="4502",
            assigned_altitude=8000,
            cleared_altitude=8000,
        )
    )

    # N350CL - Challenger 350, inbound to TEB, descending through FL180
    aircraft_list.append(
        Aircraft(
            callsign="N350CL",
            aircraft_type="CL35",
            category=AircraftCategory.LARGE,
            airline_icao=None,
            registration="N350CL",
            state=AircraftState(
                position=Position3D(latitude=41.05, longitude=-74.20, altitude_msl=18000),
                velocity=Velocity3D(ground_speed=280, vertical_speed=-1500, track=150),
                heading=150.0,
                indicated_airspeed=250,
                fuel_remaining=8000,
                gross_weight=35000,
            ),
            phase=FlightPhase.DESCENT,
            squawk_code="4503",
            assigned_altitude=6000,
            cleared_altitude=6000,
        )
    )

    # N300EP - Phenom 300, on RNAV approach RWY 01 TEB, 5nm out
    aircraft_list.append(
        Aircraft(
            callsign="N300EP",
            aircraft_type="E55P",
            category=AircraftCategory.LARGE,
            airline_icao=None,
            registration="N300EP",
            state=AircraftState(
                position=Position3D(latitude=40.78, longitude=-74.05, altitude_msl=1800),
                velocity=Velocity3D(ground_speed=120, vertical_speed=-500, track=10),
                heading=10.0,
                indicated_airspeed=120,
                fuel_remaining=3500,
                gross_weight=16000,
            ),
            phase=FlightPhase.FINAL_APPROACH,
            squawk_code="4504",
            assigned_altitude=0,
        )
    )

    # EJA456 - NetJets Challenger 300, cruise FL400 (overflight)
    aircraft_list.append(
        Aircraft(
            callsign="EJA456",
            aircraft_type="CL30",
            category=AircraftCategory.LARGE,
            airline_icao="EJA",  # NetJets
            registration="N456QS",
            state=AircraftState(
                position=Position3D(latitude=40.75, longitude=-73.95, altitude_msl=40000),
                velocity=Velocity3D(ground_speed=460, vertical_speed=0, track=60),
                heading=60.0,
                indicated_airspeed=280,
                true_airspeed=460,
                mach=0.80,
                fuel_remaining=9000,
                gross_weight=35000,
            ),
            phase=FlightPhase.CRUISE,
            squawk_code="4505",
            assigned_altitude=40000,
        )
    )

    # N100FX - Flexjet Legacy 450, preflight at TEB gate
    aircraft_list.append(
        Aircraft(
            callsign="LXJ100",
            aircraft_type="E545",
            category=AircraftCategory.LARGE,
            airline_icao="LXJ",  # Flexjet
            registration="N100FX",
            state=AircraftState(
                position=Position3D(latitude=40.8505, longitude=-74.0595, altitude_msl=9.0),
                velocity=Velocity3D(ground_speed=0, vertical_speed=0, track=10),
                heading=10.0,
                indicated_airspeed=0,
                fuel_remaining=10000,
                gross_weight=38000,
            ),
            phase=FlightPhase.PREFLIGHT,
            squawk_code="4506",
        )
    )

    # ========== WESTCHESTER (HPN) CORPORATE AIRCRAFT (4) ==========

    # N900EJ - Embraer Legacy 600, departing HPN, taxi out
    aircraft_list.append(
        Aircraft(
            callsign="N900EJ",
            aircraft_type="E35L",
            category=AircraftCategory.LARGE,
            airline_icao=None,
            registration="N900EJ",
            state=AircraftState(
                position=Position3D(latitude=41.0665, longitude=-73.7080, altitude_msl=439.0),
                velocity=Velocity3D(ground_speed=12, vertical_speed=0, track=160),
                heading=160.0,
                indicated_airspeed=0,
                fuel_remaining=15000,
                gross_weight=42000,
            ),
            phase=FlightPhase.TAXI_OUT,
            squawk_code="5001",
        )
    )

    # N700GV - Gulfstream G700, climbing out of HPN, 6000ft
    aircraft_list.append(
        Aircraft(
            callsign="N700GV",
            aircraft_type="GLF7",
            category=AircraftCategory.LARGE,
            airline_icao=None,
            registration="N700GV",
            state=AircraftState(
                position=Position3D(latitude=41.10, longitude=-73.75, altitude_msl=6000),
                velocity=Velocity3D(ground_speed=250, vertical_speed=2500, track=180),
                heading=180.0,
                indicated_airspeed=220,
                fuel_remaining=35000,
                gross_weight=95000,
            ),
            phase=FlightPhase.CLIMB,
            squawk_code="5002",
            assigned_altitude=12000,
            cleared_altitude=12000,
        )
    )

    # JBU615 - JetBlue E190, final approach HPN runway 16
    aircraft_list.append(
        Aircraft(
            callsign="JBU615",
            aircraft_type="E190",
            category=AircraftCategory.LARGE,
            airline_icao="JBU",
            registration="N615JB",
            state=AircraftState(
                position=Position3D(latitude=41.15, longitude=-73.72, altitude_msl=2000),
                velocity=Velocity3D(ground_speed=140, vertical_speed=-700, track=160),
                heading=160.0,
                indicated_airspeed=140,
                fuel_remaining=8000,
                gross_weight=95000,
            ),
            phase=FlightPhase.FINAL_APPROACH,
            squawk_code="5003",
            assigned_altitude=0,
        )
    )

    # ENY4521 - Envoy E175, on approach to HPN
    aircraft_list.append(
        Aircraft(
            callsign="ENY4521",
            aircraft_type="E175",
            category=AircraftCategory.LARGE,
            airline_icao="ENY",
            registration="N421YX",
            state=AircraftState(
                position=Position3D(latitude=41.20, longitude=-73.65, altitude_msl=5000),
                velocity=Velocity3D(ground_speed=200, vertical_speed=-1000, track=200),
                heading=200.0,
                indicated_airspeed=180,
                fuel_remaining=6000,
                gross_weight=75000,
            ),
            phase=FlightPhase.APPROACH,
            squawk_code="5004",
            assigned_altitude=3000,
            cleared_altitude=3000,
        )
    )

    # ========== REPUBLIC (FRG) GA AIRCRAFT (4) ==========

    # N172SP - Cessna 172, training flight departing FRG
    aircraft_list.append(
        Aircraft(
            callsign="N172SP",
            aircraft_type="C172",
            category=AircraftCategory.SMALL,
            airline_icao=None,
            registration="N172SP",
            state=AircraftState(
                position=Position3D(latitude=40.7290, longitude=-73.4130, altitude_msl=82.0),
                velocity=Velocity3D(ground_speed=0, vertical_speed=0, track=10),
                heading=10.0,
                indicated_airspeed=0,
                fuel_remaining=50,
                gross_weight=2300,
            ),
            phase=FlightPhase.PREFLIGHT,
            squawk_code="6001",
        )
    )

    # N560XL - Citation Excel, climbing out of FRG
    aircraft_list.append(
        Aircraft(
            callsign="N560XL",
            aircraft_type="C56X",
            category=AircraftCategory.LARGE,
            airline_icao=None,
            registration="N560XL",
            state=AircraftState(
                position=Position3D(latitude=40.75, longitude=-73.35, altitude_msl=4500),
                velocity=Velocity3D(ground_speed=200, vertical_speed=2000, track=90),
                heading=90.0,
                indicated_airspeed=180,
                fuel_remaining=6000,
                gross_weight=18000,
            ),
            phase=FlightPhase.CLIMB,
            squawk_code="6002",
            assigned_altitude=8000,
            cleared_altitude=8000,
        )
    )

    # N28PA - Piper PA-28, pattern work at FRG
    aircraft_list.append(
        Aircraft(
            callsign="N28PA",
            aircraft_type="P28A",
            category=AircraftCategory.SMALL,
            airline_icao=None,
            registration="N28PA",
            state=AircraftState(
                position=Position3D(latitude=40.72, longitude=-73.42, altitude_msl=1000),
                velocity=Velocity3D(ground_speed=100, vertical_speed=0, track=190),
                heading=190.0,
                indicated_airspeed=95,
                fuel_remaining=40,
                gross_weight=2400,
            ),
            phase=FlightPhase.APPROACH,
            squawk_code="6003",
            assigned_altitude=1000,
        )
    )

    # N350PC - Pilatus PC-12, inbound to FRG
    aircraft_list.append(
        Aircraft(
            callsign="N350PC",
            aircraft_type="PC12",
            category=AircraftCategory.LARGE,
            airline_icao=None,
            registration="N350PC",
            state=AircraftState(
                position=Position3D(latitude=40.80, longitude=-73.30, altitude_msl=6000),
                velocity=Velocity3D(ground_speed=220, vertical_speed=-1200, track=250),
                heading=250.0,
                indicated_airspeed=200,
                fuel_remaining=2000,
                gross_weight=9000,
            ),
            phase=FlightPhase.DESCENT,
            squawk_code="6004",
            assigned_altitude=2500,
            cleared_altitude=2500,
        )
    )

    # ========== ESSEX COUNTY (CDW) SMALL GA AIRCRAFT (3) ==========

    # N182RG - Cessna 182RG, departing CDW
    aircraft_list.append(
        Aircraft(
            callsign="N182RG",
            aircraft_type="R182",
            category=AircraftCategory.SMALL,
            airline_icao=None,
            registration="N182RG",
            state=AircraftState(
                position=Position3D(latitude=40.8760, longitude=-74.2800, altitude_msl=173.0),
                velocity=Velocity3D(ground_speed=0, vertical_speed=0, track=40),
                heading=40.0,
                indicated_airspeed=0,
                fuel_remaining=60,
                gross_weight=3000,
            ),
            phase=FlightPhase.TAXI_OUT,
            squawk_code="7001",
        )
    )

    # N90KT - Beech Bonanza, climbing out of CDW
    aircraft_list.append(
        Aircraft(
            callsign="N90KT",
            aircraft_type="BE36",
            category=AircraftCategory.SMALL,
            airline_icao=None,
            registration="N90KT",
            state=AircraftState(
                position=Position3D(latitude=40.90, longitude=-74.25, altitude_msl=2500),
                velocity=Velocity3D(ground_speed=140, vertical_speed=800, track=40),
                heading=40.0,
                indicated_airspeed=130,
                fuel_remaining=70,
                gross_weight=3500,
            ),
            phase=FlightPhase.CLIMB,
            squawk_code="7002",
            assigned_altitude=5500,
            cleared_altitude=5500,
        )
    )

    # N421TW - Piper Seneca, inbound to CDW
    aircraft_list.append(
        Aircraft(
            callsign="N421TW",
            aircraft_type="PA34",
            category=AircraftCategory.SMALL,
            airline_icao=None,
            registration="N421TW",
            state=AircraftState(
                position=Position3D(latitude=40.95, longitude=-74.35, altitude_msl=3000),
                velocity=Velocity3D(ground_speed=140, vertical_speed=-500, track=120),
                heading=120.0,
                indicated_airspeed=130,
                fuel_remaining=50,
                gross_weight=4200,
            ),
            phase=FlightPhase.APPROACH,
            squawk_code="7003",
            assigned_altitude=2000,
            cleared_altitude=2000,
        )
    )

    # Add the additional 200 aircraft
    aircraft_list.extend(create_additional_fleet())

    return aircraft_list


def create_additional_fleet() -> list[Aircraft]:
    """
    Generate 200 additional aircraft distributed across all NY Metro airports.

    Distribution:
        - KJFK: 50 aircraft (major international hub)
        - KEWR: 45 aircraft (United hub, international)
        - KLGA: 35 aircraft (domestic narrowbodies - perimeter rule)
        - KTEB: 25 aircraft (busy GA/corporate)
        - KHPN: 20 aircraft (corporate/regional)
        - KFRG: 15 aircraft (GA/training)
        - KCDW: 10 aircraft (small GA)

    Returns:
        List of 200 Aircraft objects at various flight phases
    """
    import random
    random.seed(42)  # Reproducible fleet

    aircraft_list = []
    squawk_base = 10000

    # Airport reference positions and elevations
    airports = {
        "KJFK": {"lat": 40.6398, "lon": -73.7789, "elev": 13.0},
        "KEWR": {"lat": 40.6895, "lon": -74.1745, "elev": 18.0},
        "KLGA": {"lat": 40.7769, "lon": -73.8740, "elev": 22.0},
        "KTEB": {"lat": 40.8501, "lon": -74.0608, "elev": 9.0},
        "KHPN": {"lat": 41.0670, "lon": -73.7076, "elev": 439.0},
        "KFRG": {"lat": 40.7288, "lon": -73.4134, "elev": 82.0},
        "KCDW": {"lat": 40.8752, "lon": -74.2814, "elev": 173.0},
    }

    # Aircraft type definitions with category and typical weights
    aircraft_types = {
        # Domestic narrowbody
        "B738": {"cat": AircraftCategory.LARGE, "fuel": 21000, "weight": 155000},
        "A320": {"cat": AircraftCategory.LARGE, "fuel": 18000, "weight": 150000},
        "B739": {"cat": AircraftCategory.LARGE, "fuel": 21000, "weight": 158000},
        "A321": {"cat": AircraftCategory.LARGE, "fuel": 23000, "weight": 175000},
        "E175": {"cat": AircraftCategory.LARGE, "fuel": 9000, "weight": 75000},
        "CRJ9": {"cat": AircraftCategory.LARGE, "fuel": 8000, "weight": 70000},
        "E190": {"cat": AircraftCategory.LARGE, "fuel": 12000, "weight": 95000},
        # International widebody
        "B77W": {"cat": AircraftCategory.HEAVY, "fuel": 145000, "weight": 550000},
        "A359": {"cat": AircraftCategory.HEAVY, "fuel": 130000, "weight": 470000},
        "B789": {"cat": AircraftCategory.HEAVY, "fuel": 100000, "weight": 420000},
        "B788": {"cat": AircraftCategory.HEAVY, "fuel": 90000, "weight": 380000},
        "B744": {"cat": AircraftCategory.HEAVY, "fuel": 170000, "weight": 650000},
        "A388": {"cat": AircraftCategory.SUPER, "fuel": 250000, "weight": 950000},
        "B763": {"cat": AircraftCategory.HEAVY, "fuel": 60000, "weight": 280000},
        # Cargo
        "B77L": {"cat": AircraftCategory.HEAVY, "fuel": 145000, "weight": 550000},
        "MD11": {"cat": AircraftCategory.HEAVY, "fuel": 110000, "weight": 450000},
        # Corporate jets
        "GLF5": {"cat": AircraftCategory.LARGE, "fuel": 18000, "weight": 75000},
        "GLF6": {"cat": AircraftCategory.LARGE, "fuel": 18000, "weight": 80000},
        "GLF7": {"cat": AircraftCategory.LARGE, "fuel": 25000, "weight": 95000},
        "C750": {"cat": AircraftCategory.LARGE, "fuel": 10000, "weight": 32000},
        "CL35": {"cat": AircraftCategory.LARGE, "fuel": 8000, "weight": 35000},
        "CL30": {"cat": AircraftCategory.LARGE, "fuel": 8000, "weight": 35000},
        "E55P": {"cat": AircraftCategory.LARGE, "fuel": 4000, "weight": 16000},
        "E545": {"cat": AircraftCategory.LARGE, "fuel": 8000, "weight": 38000},
        "C56X": {"cat": AircraftCategory.LARGE, "fuel": 6000, "weight": 18000},
        "PC12": {"cat": AircraftCategory.LARGE, "fuel": 2800, "weight": 9000},
        # Small GA
        "C172": {"cat": AircraftCategory.SMALL, "fuel": 50, "weight": 2300},
        "C182": {"cat": AircraftCategory.SMALL, "fuel": 80, "weight": 3100},
        "BE36": {"cat": AircraftCategory.SMALL, "fuel": 70, "weight": 3500},
        "PA28": {"cat": AircraftCategory.SMALL, "fuel": 40, "weight": 2400},
        "PA34": {"cat": AircraftCategory.SMALL, "fuel": 90, "weight": 4200},
        "SR22": {"cat": AircraftCategory.SMALL, "fuel": 80, "weight": 3400},
    }

    # Airlines by type
    domestic_airlines = ["AAL", "UAL", "DAL", "SWA", "JBU", "ASA", "NKS", "FFT"]
    international_airlines = ["BAW", "DLH", "AFR", "KLM", "UAE", "SIA", "CPA", "ANA", "JAL", "QFA", "VIR", "IBE"]
    regional_airlines = ["SKW", "RPA", "ENY", "PDT", "AWI"]
    cargo_airlines = ["FDX", "UPS"]
    corporate_airlines = ["EJA", "LXJ", "XOJ"]

    def generate_registration(airline: str, idx: int) -> str:
        """Generate a realistic N-number or registration."""
        if airline is None:
            return f"N{idx:03d}{'ABCDEFGHJKLMNPQRSTUVWXYZ'[idx % 24]}{random.choice('ABCDEFGHJKLMNPQRSTUVWXYZ')}"
        return f"N{idx:03d}{airline[:2]}"

    def generate_callsign(airline: str, idx: int, is_ga: bool = False) -> str:
        """Generate a realistic callsign."""
        if is_ga or airline is None:
            return f"N{random.randint(100, 999)}{random.choice('ABCDEFGHJKLMNPQRSTUVWXYZ')}{random.choice('ABCDEFGHJKLMNPQRSTUVWXYZ')}"
        return f"{airline}{random.randint(100, 9999)}"

    def position_for_phase(apt: dict, phase: FlightPhase, bearing: float = 0) -> tuple:
        """Generate position based on airport and flight phase."""
        import math
        lat, lon, elev = apt["lat"], apt["lon"], apt["elev"]

        if phase == FlightPhase.PREFLIGHT:
            return (lat + random.uniform(-0.005, 0.005), lon + random.uniform(-0.005, 0.005), elev, 0, 0)
        elif phase == FlightPhase.PUSHBACK:
            return (lat + random.uniform(-0.003, 0.003), lon + random.uniform(-0.003, 0.003), elev, 3, 0)
        elif phase == FlightPhase.TAXI_OUT:
            return (lat + random.uniform(-0.008, 0.008), lon + random.uniform(-0.008, 0.008), elev, 15, 0)
        elif phase == FlightPhase.HOLDING_SHORT:
            return (lat + random.uniform(-0.01, 0.01), lon + random.uniform(-0.01, 0.01), elev, 0, 0)
        elif phase == FlightPhase.TAKEOFF_ROLL:
            return (lat, lon, elev, 120, 0)
        elif phase == FlightPhase.INITIAL_CLIMB:
            dist = random.uniform(3, 8) / 60  # 3-8 nm in degrees
            alt = random.randint(1500, 4000)
            return (lat + dist * math.cos(math.radians(bearing)), lon + dist * math.sin(math.radians(bearing)), alt, 200, 2500)
        elif phase == FlightPhase.CLIMB:
            dist = random.uniform(15, 40) / 60
            alt = random.randint(8000, 20000)
            return (lat + dist * math.cos(math.radians(bearing)), lon + dist * math.sin(math.radians(bearing)), alt, 280, 2000)
        elif phase == FlightPhase.CRUISE:
            dist = random.uniform(50, 120) / 60
            alt = random.randint(28000, 41000)
            return (lat + dist * math.cos(math.radians(bearing)), lon + dist * math.sin(math.radians(bearing)), alt, 450, 0)
        elif phase == FlightPhase.DESCENT:
            dist = random.uniform(30, 60) / 60
            alt = random.randint(12000, 25000)
            return (lat + dist * math.cos(math.radians(bearing + 180)), lon + dist * math.sin(math.radians(bearing + 180)), alt, 320, -1800)
        elif phase == FlightPhase.APPROACH:
            dist = random.uniform(10, 20) / 60
            alt = random.randint(3000, 6000)
            return (lat + dist * math.cos(math.radians(bearing + 180)), lon + dist * math.sin(math.radians(bearing + 180)), alt, 200, -1000)
        elif phase == FlightPhase.FINAL_APPROACH:
            dist = random.uniform(3, 8) / 60
            alt = random.randint(1000, 2500)
            return (lat + dist * math.cos(math.radians(bearing + 180)), lon + dist * math.sin(math.radians(bearing + 180)), alt, 140, -700)
        elif phase == FlightPhase.LANDING_ROLL:
            return (lat + random.uniform(-0.005, 0.005), lon + random.uniform(-0.005, 0.005), elev, 60, 0)
        elif phase == FlightPhase.TAXI_IN:
            return (lat + random.uniform(-0.008, 0.008), lon + random.uniform(-0.008, 0.008), elev, 12, 0)
        elif phase == FlightPhase.HOLDING:
            dist = random.uniform(20, 40) / 60
            alt = random.randint(8000, 14000)
            return (lat + dist * math.cos(math.radians(bearing)), lon + dist * math.sin(math.radians(bearing)), alt, 220, 0)
        else:
            return (lat, lon, elev, 0, 0)

    # ========== KJFK - 50 Aircraft ==========
    apt = airports["KJFK"]
    jfk_phases = [
        (FlightPhase.PREFLIGHT, 4), (FlightPhase.PUSHBACK, 2), (FlightPhase.TAXI_OUT, 4),
        (FlightPhase.HOLDING_SHORT, 2), (FlightPhase.TAKEOFF_ROLL, 1), (FlightPhase.INITIAL_CLIMB, 3),
        (FlightPhase.CLIMB, 4), (FlightPhase.CRUISE, 8), (FlightPhase.DESCENT, 5),
        (FlightPhase.APPROACH, 6), (FlightPhase.FINAL_APPROACH, 5), (FlightPhase.LANDING_ROLL, 2),
        (FlightPhase.TAXI_IN, 3), (FlightPhase.HOLDING, 1),
    ]
    jfk_types = ["B738", "A320", "B739", "A321", "B77W", "A359", "B789", "B788", "B744", "A388", "B763"]

    idx = 0
    for phase, count in jfk_phases:
        for _ in range(count):
            actype = random.choice(jfk_types)
            if actype in ["B77W", "A359", "B789", "B788", "B744", "A388"]:
                airline = random.choice(international_airlines)
            elif actype == "B763":
                airline = random.choice(["DAL", "UAL", "FDX"])
            else:
                airline = random.choice(domestic_airlines)

            spec = aircraft_types[actype]
            bearing = random.uniform(0, 360)
            plat, plon, alt, gs, vs = position_for_phase(apt, phase, bearing)

            aircraft_list.append(Aircraft(
                callsign=generate_callsign(airline, 1000 + idx),
                aircraft_type=actype,
                category=spec["cat"],
                airline_icao=airline,
                registration=generate_registration(airline, 1000 + idx),
                state=AircraftState(
                    position=Position3D(latitude=plat, longitude=plon, altitude_msl=alt),
                    velocity=Velocity3D(ground_speed=gs, vertical_speed=vs, track=bearing),
                    heading=bearing,
                    indicated_airspeed=gs * 0.85 if gs > 200 else gs,
                    fuel_remaining=int(spec["fuel"] * random.uniform(0.3, 0.95)),
                    gross_weight=int(spec["weight"] * random.uniform(0.7, 0.95)),
                ),
                phase=phase,
                squawk_code=str(squawk_base + idx),
                assigned_altitude=int(alt) if alt > 1000 else None,
            ))
            idx += 1

    # ========== KEWR - 45 Aircraft ==========
    apt = airports["KEWR"]
    ewr_phases = [
        (FlightPhase.PREFLIGHT, 4), (FlightPhase.PUSHBACK, 2), (FlightPhase.TAXI_OUT, 4),
        (FlightPhase.HOLDING_SHORT, 2), (FlightPhase.INITIAL_CLIMB, 3),
        (FlightPhase.CLIMB, 4), (FlightPhase.CRUISE, 7), (FlightPhase.DESCENT, 5),
        (FlightPhase.APPROACH, 5), (FlightPhase.FINAL_APPROACH, 4), (FlightPhase.LANDING_ROLL, 2),
        (FlightPhase.TAXI_IN, 3),
    ]
    ewr_types = ["B738", "A320", "B739", "A321", "E175", "B77W", "A359", "B789", "B763"]

    for phase, count in ewr_phases:
        for _ in range(count):
            actype = random.choice(ewr_types)
            if actype in ["B77W", "A359", "B789"]:
                airline = random.choice(["UAL"] * 5 + international_airlines)  # United hub
            else:
                airline = random.choice(["UAL"] * 3 + domestic_airlines)  # United heavy

            spec = aircraft_types[actype]
            bearing = random.uniform(0, 360)
            plat, plon, alt, gs, vs = position_for_phase(apt, phase, bearing)

            aircraft_list.append(Aircraft(
                callsign=generate_callsign(airline, 2000 + idx),
                aircraft_type=actype,
                category=spec["cat"],
                airline_icao=airline,
                registration=generate_registration(airline, 2000 + idx),
                state=AircraftState(
                    position=Position3D(latitude=plat, longitude=plon, altitude_msl=alt),
                    velocity=Velocity3D(ground_speed=gs, vertical_speed=vs, track=bearing),
                    heading=bearing,
                    indicated_airspeed=gs * 0.85 if gs > 200 else gs,
                    fuel_remaining=int(spec["fuel"] * random.uniform(0.3, 0.95)),
                    gross_weight=int(spec["weight"] * random.uniform(0.7, 0.95)),
                ),
                phase=phase,
                squawk_code=str(squawk_base + idx),
                assigned_altitude=int(alt) if alt > 1000 else None,
            ))
            idx += 1

    # ========== KLGA - 35 Aircraft (Narrowbodies only - Perimeter Rule) ==========
    apt = airports["KLGA"]
    lga_phases = [
        (FlightPhase.PREFLIGHT, 3), (FlightPhase.PUSHBACK, 2), (FlightPhase.TAXI_OUT, 3),
        (FlightPhase.HOLDING_SHORT, 2), (FlightPhase.INITIAL_CLIMB, 3),
        (FlightPhase.CLIMB, 4), (FlightPhase.CRUISE, 4), (FlightPhase.DESCENT, 4),
        (FlightPhase.APPROACH, 4), (FlightPhase.FINAL_APPROACH, 3), (FlightPhase.LANDING_ROLL, 1),
        (FlightPhase.TAXI_IN, 2),
    ]
    lga_types = ["B738", "A320", "B739", "A321", "E175", "CRJ9", "E190"]  # No widebodies!

    for phase, count in lga_phases:
        for _ in range(count):
            actype = random.choice(lga_types)
            if actype in ["E175", "CRJ9"]:
                airline = random.choice(regional_airlines)
            else:
                airline = random.choice(["DAL"] * 4 + ["AAL"] * 3 + domestic_airlines)  # Delta hub

            spec = aircraft_types[actype]
            bearing = random.uniform(0, 360)
            plat, plon, alt, gs, vs = position_for_phase(apt, phase, bearing)

            aircraft_list.append(Aircraft(
                callsign=generate_callsign(airline, 3000 + idx),
                aircraft_type=actype,
                category=spec["cat"],
                airline_icao=airline,
                registration=generate_registration(airline, 3000 + idx),
                state=AircraftState(
                    position=Position3D(latitude=plat, longitude=plon, altitude_msl=alt),
                    velocity=Velocity3D(ground_speed=gs, vertical_speed=vs, track=bearing),
                    heading=bearing,
                    indicated_airspeed=gs * 0.85 if gs > 200 else gs,
                    fuel_remaining=int(spec["fuel"] * random.uniform(0.3, 0.95)),
                    gross_weight=int(spec["weight"] * random.uniform(0.7, 0.95)),
                ),
                phase=phase,
                squawk_code=str(squawk_base + idx),
                assigned_altitude=int(alt) if alt > 1000 else None,
            ))
            idx += 1

    # ========== KTEB - 25 Aircraft (Corporate/Business Aviation) ==========
    apt = airports["KTEB"]
    teb_phases = [
        (FlightPhase.PREFLIGHT, 3), (FlightPhase.TAXI_OUT, 3),
        (FlightPhase.INITIAL_CLIMB, 2), (FlightPhase.CLIMB, 4),
        (FlightPhase.CRUISE, 4), (FlightPhase.DESCENT, 3),
        (FlightPhase.APPROACH, 3), (FlightPhase.FINAL_APPROACH, 2),
        (FlightPhase.TAXI_IN, 1),
    ]
    teb_types = ["GLF5", "GLF6", "GLF7", "C750", "CL35", "CL30", "E55P", "E545", "C56X"]

    for phase, count in teb_phases:
        for _ in range(count):
            actype = random.choice(teb_types)
            airline = random.choice([None] * 5 + corporate_airlines)  # Mostly private

            spec = aircraft_types[actype]
            bearing = random.uniform(0, 360)
            plat, plon, alt, gs, vs = position_for_phase(apt, phase, bearing)

            aircraft_list.append(Aircraft(
                callsign=generate_callsign(airline, 4000 + idx, is_ga=(airline is None)),
                aircraft_type=actype,
                category=spec["cat"],
                airline_icao=airline,
                registration=generate_registration(airline, 4000 + idx),
                state=AircraftState(
                    position=Position3D(latitude=plat, longitude=plon, altitude_msl=alt),
                    velocity=Velocity3D(ground_speed=gs, vertical_speed=vs, track=bearing),
                    heading=bearing,
                    indicated_airspeed=gs * 0.85 if gs > 200 else gs,
                    fuel_remaining=int(spec["fuel"] * random.uniform(0.3, 0.95)),
                    gross_weight=int(spec["weight"] * random.uniform(0.7, 0.95)),
                ),
                phase=phase,
                squawk_code=str(squawk_base + idx),
                assigned_altitude=int(alt) if alt > 1000 else None,
            ))
            idx += 1

    # ========== KHPN - 20 Aircraft (Corporate + Regional) ==========
    apt = airports["KHPN"]
    hpn_phases = [
        (FlightPhase.PREFLIGHT, 2), (FlightPhase.TAXI_OUT, 2),
        (FlightPhase.INITIAL_CLIMB, 2), (FlightPhase.CLIMB, 3),
        (FlightPhase.CRUISE, 3), (FlightPhase.DESCENT, 2),
        (FlightPhase.APPROACH, 3), (FlightPhase.FINAL_APPROACH, 2),
        (FlightPhase.TAXI_IN, 1),
    ]
    hpn_types = ["GLF5", "CL35", "C750", "E55P", "E175", "E190", "C56X"]

    for phase, count in hpn_phases:
        for _ in range(count):
            actype = random.choice(hpn_types)
            if actype in ["E175", "E190"]:
                airline = random.choice(["JBU", "ENY", "RPA"])
            else:
                airline = random.choice([None] * 4 + corporate_airlines)

            spec = aircraft_types[actype]
            bearing = random.uniform(0, 360)
            plat, plon, alt, gs, vs = position_for_phase(apt, phase, bearing)

            aircraft_list.append(Aircraft(
                callsign=generate_callsign(airline, 5000 + idx, is_ga=(airline is None)),
                aircraft_type=actype,
                category=spec["cat"],
                airline_icao=airline,
                registration=generate_registration(airline, 5000 + idx),
                state=AircraftState(
                    position=Position3D(latitude=plat, longitude=plon, altitude_msl=alt),
                    velocity=Velocity3D(ground_speed=gs, vertical_speed=vs, track=bearing),
                    heading=bearing,
                    indicated_airspeed=gs * 0.85 if gs > 200 else gs,
                    fuel_remaining=int(spec["fuel"] * random.uniform(0.3, 0.95)),
                    gross_weight=int(spec["weight"] * random.uniform(0.7, 0.95)),
                ),
                phase=phase,
                squawk_code=str(squawk_base + idx),
                assigned_altitude=int(alt) if alt > 1000 else None,
            ))
            idx += 1

    # ========== KFRG - 15 Aircraft (GA + Training) ==========
    apt = airports["KFRG"]
    frg_phases = [
        (FlightPhase.PREFLIGHT, 2), (FlightPhase.TAXI_OUT, 2),
        (FlightPhase.INITIAL_CLIMB, 2), (FlightPhase.CLIMB, 2),
        (FlightPhase.CRUISE, 2), (FlightPhase.DESCENT, 1),
        (FlightPhase.APPROACH, 2), (FlightPhase.FINAL_APPROACH, 1),
        (FlightPhase.TAXI_IN, 1),
    ]
    frg_types = ["C172", "C182", "PA28", "SR22", "BE36", "C56X", "PC12"]

    for phase, count in frg_phases:
        for _ in range(count):
            actype = random.choice(frg_types)
            airline = None  # All GA

            spec = aircraft_types[actype]
            bearing = random.uniform(0, 360)
            plat, plon, alt, gs, vs = position_for_phase(apt, phase, bearing)
            # Scale down for small aircraft
            if spec["cat"] == AircraftCategory.SMALL:
                gs = min(gs, 140)
                vs = min(abs(vs), 500) * (-1 if vs < 0 else 1)
                alt = min(alt, 8000)

            aircraft_list.append(Aircraft(
                callsign=generate_callsign(None, 6000 + idx, is_ga=True),
                aircraft_type=actype,
                category=spec["cat"],
                airline_icao=None,
                registration=generate_registration(None, 6000 + idx),
                state=AircraftState(
                    position=Position3D(latitude=plat, longitude=plon, altitude_msl=alt),
                    velocity=Velocity3D(ground_speed=gs, vertical_speed=vs, track=bearing),
                    heading=bearing,
                    indicated_airspeed=gs,
                    fuel_remaining=int(spec["fuel"] * random.uniform(0.3, 0.95)),
                    gross_weight=int(spec["weight"] * random.uniform(0.7, 0.95)),
                ),
                phase=phase,
                squawk_code=str(squawk_base + idx),
                assigned_altitude=int(alt) if alt > 1000 else None,
            ))
            idx += 1

    # ========== KCDW - 10 Aircraft (Small GA) ==========
    apt = airports["KCDW"]
    cdw_phases = [
        (FlightPhase.PREFLIGHT, 1), (FlightPhase.TAXI_OUT, 2),
        (FlightPhase.INITIAL_CLIMB, 1), (FlightPhase.CLIMB, 2),
        (FlightPhase.APPROACH, 2), (FlightPhase.FINAL_APPROACH, 1),
        (FlightPhase.TAXI_IN, 1),
    ]
    cdw_types = ["C172", "C182", "PA28", "PA34", "BE36", "SR22"]

    for phase, count in cdw_phases:
        for _ in range(count):
            actype = random.choice(cdw_types)

            spec = aircraft_types[actype]
            bearing = random.uniform(0, 360)
            plat, plon, alt, gs, vs = position_for_phase(apt, phase, bearing)
            # Scale down for small aircraft
            gs = min(gs, 130)
            vs = min(abs(vs), 500) * (-1 if vs < 0 else 1)
            alt = min(alt, 6000)

            aircraft_list.append(Aircraft(
                callsign=generate_callsign(None, 7000 + idx, is_ga=True),
                aircraft_type=actype,
                category=spec["cat"],
                airline_icao=None,
                registration=generate_registration(None, 7000 + idx),
                state=AircraftState(
                    position=Position3D(latitude=plat, longitude=plon, altitude_msl=alt),
                    velocity=Velocity3D(ground_speed=gs, vertical_speed=vs, track=bearing),
                    heading=bearing,
                    indicated_airspeed=gs,
                    fuel_remaining=int(spec["fuel"] * random.uniform(0.3, 0.95)),
                    gross_weight=int(spec["weight"] * random.uniform(0.7, 0.95)),
                ),
                phase=phase,
                squawk_code=str(squawk_base + idx),
                assigned_altitude=int(alt) if alt > 1000 else None,
            ))
            idx += 1

    return aircraft_list


def create_crew_for_area(
    crew_scheduler: "CrewScheduler",
    area: str = "N90",
    crew_per_aircraft: int = 2,
    extra_reserve_ratio: float = 0.2,
) -> int:
    """
    Create crew members for all airports in the specified area.

    Args:
        crew_scheduler: The crew scheduler to register crews with
        area: Area to create crews for ("N90", "PHL", "MIDWEST", "NORTHEAST", "ALL")
        crew_per_aircraft: Crew members per aircraft (typically 2 for commercial)
        extra_reserve_ratio: Extra reserve crew as a ratio (0.2 = 20% more)

    Returns:
        Number of crew members created
    """
    # Define crew configurations by airport
    # Format: (airport, crew_pairs, base_name, timezone_offset, part_117_fdp, flight_time)
    AIRPORT_CREW_CONFIG = {
        # N90 Area
        "JFK": (12, "New York JFK", -5.0, 600, 480, CrewStatus.ON_DUTY),
        "EWR": (10, "Newark Liberty", -5.0, 540, 420, CrewStatus.ON_DUTY),
        "LGA": (10, "LaGuardia", -5.0, 480, 360, CrewStatus.ON_DUTY),
        "TEB": (4, "Teterboro", -5.0, 720, 600, CrewStatus.ON_DUTY),
        "HPN": (4, "Westchester", -5.0, 660, 540, CrewStatus.ON_DUTY),
        "FRG": (4, "Republic", -5.0, 600, 480, CrewStatus.RESTING),
        "CDW": (2, "Caldwell", -5.0, 600, 480, CrewStatus.ON_DUTY),
        # PHL Area
        "PHL": (12, "Philadelphia Intl", -5.0, 600, 480, CrewStatus.ON_DUTY),
        "TTN": (4, "Trenton-Mercer", -5.0, 540, 420, CrewStatus.ON_DUTY),
        "PNE": (2, "Northeast Philadelphia", -5.0, 600, 480, CrewStatus.RESTING),
        "ILG": (2, "Wilmington", -5.0, 540, 420, CrewStatus.RESTING),
        # MIDWEST Area
        "DTW": (14, "Detroit Metro", -5.0, 600, 480, CrewStatus.ON_DUTY),
        "CLE": (8, "Cleveland Hopkins", -5.0, 540, 420, CrewStatus.ON_DUTY),
        "PIT": (8, "Pittsburgh Intl", -5.0, 540, 420, CrewStatus.ON_DUTY),
        "IND": (6, "Indianapolis Intl", -5.0, 540, 420, CrewStatus.ON_DUTY),
        "CMH": (6, "Columbus Intl", -5.0, 540, 420, CrewStatus.ON_DUTY),
        "BUF": (6, "Buffalo Niagara", -5.0, 480, 360, CrewStatus.ON_DUTY),
        "DAY": (4, "Dayton Intl", -5.0, 480, 360, CrewStatus.RESTING),
        "CVG": (6, "Cincinnati/Northern KY", -5.0, 540, 420, CrewStatus.ON_DUTY),
    }

    # Airports by area
    AIRPORTS_BY_AREA = {
        "N90": ["JFK", "EWR", "LGA", "TEB", "HPN", "FRG", "CDW"],
        "PHL": ["PHL", "TTN", "PNE", "ILG"],
        "MIDWEST": ["DTW", "CLE", "PIT", "IND", "CMH", "BUF", "DAY", "CVG"],
        "NORTHEAST": ["JFK", "EWR", "LGA", "TEB", "HPN", "FRG", "CDW", "PHL", "TTN", "PNE", "ILG"],
        "ALL": list(AIRPORT_CREW_CONFIG.keys()),
    }

    airports_to_process = AIRPORTS_BY_AREA.get(area, AIRPORTS_BY_AREA["N90"])
    total_crew = 0

    for airport in airports_to_process:
        if airport not in AIRPORT_CREW_CONFIG:
            continue

        crew_pairs, base_name, tz_offset, fdp, flight_time, default_status = AIRPORT_CREW_CONFIG[airport]

        # Create base
        base = create_crew_base(airport, base_name, tz_offset)
        crew_scheduler.register_base(base)

        # Add extra reserve
        total_pairs = int(crew_pairs * (1 + extra_reserve_ratio))

        # Create crew members
        for i in range(total_pairs * crew_per_aircraft):
            # Vary FDP slightly for realism
            fdp_variation = fdp + (i % 5) * 30 - 60  # ±60 minutes variation
            flight_time_variation = flight_time + (i % 3) * 20 - 30

            # Determine status (first 2/3 on duty, rest reserve/resting)
            if i < (total_pairs * crew_per_aircraft * 2 // 3):
                status = default_status
            else:
                status = CrewStatus.RESTING

            crew = create_crew_member(
                name=f"{airport}_Crew_{i:02d}",
                position="CAPTAIN" if i % 2 == 0 else "FIRST_OFFICER",
                base=base,
                crew_id=f"{airport.lower()}_crew_{i:02d}",
            )
            crew.status = status
            crew.fdp_remaining_minutes = max(300, fdp_variation)
            crew.flight_time_remaining_minutes = max(240, flight_time_variation)

            crew_scheduler.register_crew(crew)
            total_crew += 1

    return total_crew


def assign_crew_to_aircraft(
    crew_scheduler: "CrewScheduler",
    aircraft_list: list[Aircraft],
) -> int:
    """
    Assign crews to aircraft based on their current flight phase.

    This function should be called AFTER creating both aircraft and crews,
    during simulation initialization. It ensures that:
    - All non-parked aircraft have crew assigned at startup
    - Crew status matches aircraft phase (FLYING for airborne, ON_DUTY for ground)

    For each aircraft, assigns 2 crew members (Captain + First Officer).
    Sets crew status appropriately:
    - Ground phases: ON_DUTY with assigned_flight
    - Airborne phases: FLYING with assigned_flight
    - PARKED: No assignment (turnaround complete)

    Args:
        crew_scheduler: The crew scheduler with registered crews
        aircraft_list: List of aircraft to assign crews to

    Returns:
        Number of crew members assigned to flights
    """
    from atcsim.agents.crew_scheduling import CrewStatus

    GROUND_PHASES = (
        FlightPhase.PREFLIGHT, FlightPhase.PUSHBACK, FlightPhase.TAXI_OUT,
        FlightPhase.HOLDING_SHORT,
    )
    AIRBORNE_PHASES = (
        FlightPhase.TAKEOFF_ROLL, FlightPhase.INITIAL_CLIMB, FlightPhase.CLIMB,
        FlightPhase.CRUISE, FlightPhase.DESCENT, FlightPhase.APPROACH,
        FlightPhase.FINAL_APPROACH, FlightPhase.HOLDING,
    )
    ARRIVAL_GROUND_PHASES = (
        FlightPhase.LANDING_ROLL, FlightPhase.TAXI_IN,
    )

    assigned_count = 0

    # Get available crew (ON_DUTY with no assignment)
    available_crew = [
        c for c in crew_scheduler.get_all_crew()
        if c.status == CrewStatus.ON_DUTY and c.assigned_flight is None
    ]

    for aircraft in aircraft_list:
        # Skip parked aircraft - no crew needed
        if aircraft.phase == FlightPhase.PARKED:
            continue

        # Need 2 crew members per aircraft
        if len(available_crew) < 2:
            break  # Not enough crew available

        crew_pair = available_crew[:2]
        available_crew = available_crew[2:]

        for crew in crew_pair:
            # Assign crew to flight
            crew_scheduler.assign_to_flight(crew.crew_id, aircraft.callsign, 180)

            # Set crew to FLYING if aircraft is airborne or on arrival ground roll
            if aircraft.phase in AIRBORNE_PHASES or aircraft.phase in ARRIVAL_GROUND_PHASES:
                crew_scheduler.begin_flight(crew.crew_id)

            assigned_count += 1

    return assigned_count


def create_controllers(area: str = "N90") -> list[ControllerAgent]:
    """
    Create controller agents for the simulation.

    Args:
        area: Area to create controllers for. Options:
            - "N90": NY TRACON (JFK/LGA/EWR/TEB/HPN/FRG/CDW)
            - "PHL": Philadelphia TRACON (PHL/PNE/TTN/ILG)
            - "MIDWEST": Great Lakes region (DTW/CLE/PIT/IND/CMH/BUF)
            - "NORTHEAST": Combined N90 + PHL
            - "ALL": All areas

    Returns:
        List of controller agents for the specified area
    """
    controllers = []

    # =========================================================================
    # N90 TRACON CONTROLLERS (NY Metro)
    # =========================================================================
    if area in ("N90", "NORTHEAST", "ALL"):
        # JFK Tower - Local Control
        controllers.append(ControllerAgent(
            position_id="JFK_LC",
            facility="JFK",
            experience=ExperienceLevel.SENIOR,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=15,
        ))

        # JFK Tower - Ground Control
        controllers.append(ControllerAgent(
            position_id="JFK_GC",
            facility="JFK",
            experience=ExperienceLevel.STANDARD,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=20,
        ))

        # EWR Tower - Local Control
        controllers.append(ControllerAgent(
            position_id="EWR_LC",
            facility="EWR",
            experience=ExperienceLevel.SENIOR,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=15,
        ))

        # EWR Tower - Ground Control
        controllers.append(ControllerAgent(
            position_id="EWR_GC",
            facility="EWR",
            experience=ExperienceLevel.STANDARD,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=18,
        ))

        # LGA Tower - Local Control
        controllers.append(ControllerAgent(
            position_id="LGA_LC",
            facility="LGA",
            experience=ExperienceLevel.SENIOR,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=12,
        ))

        # LGA Tower - Ground Control
        controllers.append(ControllerAgent(
            position_id="LGA_GC",
            facility="LGA",
            experience=ExperienceLevel.STANDARD,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=15,
        ))

        # TEB Tower (Combined LC/GC for smaller airport)
        controllers.append(ControllerAgent(
            position_id="TEB_TWR",
            facility="TEB",
            experience=ExperienceLevel.STANDARD,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=10,
        ))

        # N90 TRACON - Approach (multiple sectors)
        controllers.append(ControllerAgent(
            position_id="N90_APP_E",
            facility="N90",
            experience=ExperienceLevel.SENIOR,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=18,
        ))

        controllers.append(ControllerAgent(
            position_id="N90_APP_W",
            facility="N90",
            experience=ExperienceLevel.SENIOR,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=18,
        ))

        # N90 TRACON - Departure
        controllers.append(ControllerAgent(
            position_id="N90_DEP",
            facility="N90",
            experience=ExperienceLevel.STANDARD,
            fatigue=FatigueLevel.RESTED,
            max_aircraft=20,
        ))

    # =========================================================================
    # PHL TRACON CONTROLLERS
    # =========================================================================
    if area in ("PHL", "NORTHEAST", "ALL"):
        # PHL Tower - Local Control
        controllers.append(ControllerAgent(
            position_id="PHL_LC",
            facility="PHL",
            experience=ExperienceLevel.SENIOR,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=15,
        ))

        # PHL Tower - Ground Control
        controllers.append(ControllerAgent(
            position_id="PHL_GC",
            facility="PHL",
            experience=ExperienceLevel.STANDARD,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=18,
        ))

        # TTN Tower (Trenton-Mercer)
        controllers.append(ControllerAgent(
            position_id="TTN_TWR",
            facility="TTN",
            experience=ExperienceLevel.STANDARD,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=8,
        ))

        # PHL TRACON - Approach
        controllers.append(ControllerAgent(
            position_id="PHL_APP",
            facility="PHL_TRACON",
            experience=ExperienceLevel.SENIOR,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=16,
        ))

        # PHL TRACON - Departure
        controllers.append(ControllerAgent(
            position_id="PHL_DEP",
            facility="PHL_TRACON",
            experience=ExperienceLevel.STANDARD,
            fatigue=FatigueLevel.RESTED,
            max_aircraft=16,
        ))

    # =========================================================================
    # MIDWEST CONTROLLERS (Great Lakes)
    # =========================================================================
    if area in ("MIDWEST", "ALL"):
        # DTW Tower - Local Control (Delta hub)
        controllers.append(ControllerAgent(
            position_id="DTW_LC",
            facility="DTW",
            experience=ExperienceLevel.SENIOR,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=18,
        ))

        # DTW Tower - Ground Control
        controllers.append(ControllerAgent(
            position_id="DTW_GC",
            facility="DTW",
            experience=ExperienceLevel.STANDARD,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=20,
        ))

        # D21 TRACON (Detroit) - Approach
        controllers.append(ControllerAgent(
            position_id="D21_APP",
            facility="D21",
            experience=ExperienceLevel.SENIOR,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=18,
        ))

        # D21 TRACON - Departure
        controllers.append(ControllerAgent(
            position_id="D21_DEP",
            facility="D21",
            experience=ExperienceLevel.STANDARD,
            fatigue=FatigueLevel.RESTED,
            max_aircraft=16,
        ))

        # CLE Tower - Local Control
        controllers.append(ControllerAgent(
            position_id="CLE_LC",
            facility="CLE",
            experience=ExperienceLevel.SENIOR,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=12,
        ))

        # CLE Tower - Ground Control
        controllers.append(ControllerAgent(
            position_id="CLE_GC",
            facility="CLE",
            experience=ExperienceLevel.STANDARD,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=15,
        ))

        # CLE TRACON - Combined Approach/Departure
        controllers.append(ControllerAgent(
            position_id="CLE_APP",
            facility="CLE_TRACON",
            experience=ExperienceLevel.SENIOR,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=14,
        ))

        # PIT Tower - Local Control
        controllers.append(ControllerAgent(
            position_id="PIT_LC",
            facility="PIT",
            experience=ExperienceLevel.SENIOR,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=12,
        ))

        # PIT Tower - Ground Control
        controllers.append(ControllerAgent(
            position_id="PIT_GC",
            facility="PIT",
            experience=ExperienceLevel.STANDARD,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=15,
        ))

        # PIT TRACON - Combined Approach/Departure
        controllers.append(ControllerAgent(
            position_id="PIT_APP",
            facility="PIT_TRACON",
            experience=ExperienceLevel.SENIOR,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=14,
        ))

        # IND Tower - Local Control
        controllers.append(ControllerAgent(
            position_id="IND_LC",
            facility="IND",
            experience=ExperienceLevel.SENIOR,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=12,
        ))

        # IND Tower - Ground Control
        controllers.append(ControllerAgent(
            position_id="IND_GC",
            facility="IND",
            experience=ExperienceLevel.STANDARD,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=14,
        ))

        # IND TRACON - Combined Approach/Departure
        controllers.append(ControllerAgent(
            position_id="IND_APP",
            facility="IND_TRACON",
            experience=ExperienceLevel.SENIOR,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=14,
        ))

        # CMH Tower - Local Control
        controllers.append(ControllerAgent(
            position_id="CMH_LC",
            facility="CMH",
            experience=ExperienceLevel.SENIOR,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=10,
        ))

        # CMH Tower - Ground Control
        controllers.append(ControllerAgent(
            position_id="CMH_GC",
            facility="CMH",
            experience=ExperienceLevel.STANDARD,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=12,
        ))

        # CMH TRACON - Combined Approach/Departure
        controllers.append(ControllerAgent(
            position_id="CMH_APP",
            facility="CMH_TRACON",
            experience=ExperienceLevel.SENIOR,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=12,
        ))

        # BUF Tower - Local Control
        controllers.append(ControllerAgent(
            position_id="BUF_LC",
            facility="BUF",
            experience=ExperienceLevel.STANDARD,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=10,
        ))

        # BUF Tower - Ground Control
        controllers.append(ControllerAgent(
            position_id="BUF_GC",
            facility="BUF",
            experience=ExperienceLevel.STANDARD,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=12,
        ))

        # BUF TRACON - Combined Approach/Departure
        controllers.append(ControllerAgent(
            position_id="BUF_APP",
            facility="BUF_TRACON",
            experience=ExperienceLevel.STANDARD,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=10,
        ))

        # CVG Tower - Local Control
        controllers.append(ControllerAgent(
            position_id="CVG_LC",
            facility="CVG",
            experience=ExperienceLevel.SENIOR,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=12,
        ))

        # CVG Tower - Ground Control
        controllers.append(ControllerAgent(
            position_id="CVG_GC",
            facility="CVG",
            experience=ExperienceLevel.STANDARD,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=14,
        ))

        # CVG TRACON - Combined Approach/Departure
        controllers.append(ControllerAgent(
            position_id="CVG_APP",
            facility="CVG_TRACON",
            experience=ExperienceLevel.SENIOR,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=14,
        ))

    return controllers


def create_ground_operations() -> list[GroundOperation]:
    """Create active ground operations for display."""
    return [
        # JFK Operations (Terminal B)
        GroundOperation(
            gate="JFK-B32",
            registration="N789DL",
            activity="Deplaning",
            minutes_remaining=8,
        ),
        GroundOperation(
            gate="JFK-B28",
            registration="N456UA",
            activity="Fueling + Catering",
            minutes_remaining=15,
        ),
        GroundOperation(
            gate="JFK-B24",
            registration="N123AA",
            activity="Boarding complete",
            minutes_remaining=2,
        ),
        # EWR Operations (Terminal C)
        GroundOperation(
            gate="EWR-C71",
            registration="N301UA",
            activity="Deplaning",
            minutes_remaining=12,
        ),
        GroundOperation(
            gate="EWR-C85",
            registration="N892UP",
            activity="Cargo loading",
            minutes_remaining=20,
        ),
        # LGA Operations (Terminal B)
        GroundOperation(
            gate="LGA-B12",
            registration="N234JB",
            activity="Boarding",
            minutes_remaining=8,
        ),
        GroundOperation(
            gate="LGA-B18",
            registration="N415WN",
            activity="Fueling",
            minutes_remaining=6,
        ),
        # Teterboro GA Operations (FBO)
        GroundOperation(
            gate="TEB-FBO1",
            registration="N550GV",
            activity="Fueling",
            minutes_remaining=10,
        ),
        GroundOperation(
            gate="TEB-FBO2",
            registration="N100FX",
            activity="Pax boarding",
            minutes_remaining=5,
        ),
        # Westchester (HPN) Corporate Operations
        GroundOperation(
            gate="HPN-SIG-1",
            registration="N900EJ",
            activity="Fueling + Catering",
            minutes_remaining=12,
        ),
        GroundOperation(
            gate="HPN-T-2",
            registration="N615JB",
            activity="Deplaning",
            minutes_remaining=8,
        ),
        # Republic (FRG) GA Operations
        GroundOperation(
            gate="FRG-TRN-5",
            registration="N172SP",
            activity="Preflight",
            minutes_remaining=15,
        ),
        GroundOperation(
            gate="FRG-SHL-1",
            registration="N560XL",
            activity="Fueling",
            minutes_remaining=10,
        ),
        # Essex County (CDW) GA Operations
        GroundOperation(
            gate="CDW-ECA-1",
            registration="N182RG",
            activity="Preflight",
            minutes_remaining=8,
        ),
        GroundOperation(
            gate="CDW-ABA-2",
            registration="N90KT",
            activity="Tiedown",
            minutes_remaining=5,
        ),
    ]


def create_demo_aircraft() -> list[Aircraft]:
    """Create demo aircraft for the simulation."""
    aircraft_list = []

    # AAL123 - Departing JFK
    aal123 = Aircraft(
        callsign="AAL123",
        aircraft_type="B738",
        category=AircraftCategory.LARGE,
        airline_icao="AAL",
        registration="N123AA",
        state=AircraftState(
            position=Position3D(
                latitude=40.6398,
                longitude=-73.7789,
                altitude_msl=13.0,
            ),
            velocity=Velocity3D(ground_speed=0, vertical_speed=0, track=134),
            heading=134.0,
            indicated_airspeed=0,
            fuel_remaining=35000,
            gross_weight=155000,
        ),
        phase=FlightPhase.PREFLIGHT,
        squawk_code="1234",
    )
    aircraft_list.append(aal123)

    # UAL456 - Inbound to JFK at FL350
    ual456 = Aircraft(
        callsign="UAL456",
        aircraft_type="B739",
        category=AircraftCategory.LARGE,
        airline_icao="UAL",
        registration="N456UA",
        state=AircraftState(
            position=Position3D(
                latitude=41.5,  # North of JFK
                longitude=-73.5,
                altitude_msl=35000,
            ),
            velocity=Velocity3D(ground_speed=450, vertical_speed=0, track=180),
            heading=180.0,
            indicated_airspeed=280,
            true_airspeed=450,
            mach=0.78,
            fuel_remaining=25000,
            gross_weight=145000,
        ),
        phase=FlightPhase.CRUISE,
        squawk_code="2345",
        assigned_altitude=35000,
    )
    aircraft_list.append(ual456)

    # DAL789 - Climbing out of JFK
    dal789 = Aircraft(
        callsign="DAL789",
        aircraft_type="A320",
        category=AircraftCategory.LARGE,
        airline_icao="DAL",
        registration="N789DL",
        state=AircraftState(
            position=Position3D(
                latitude=40.7,
                longitude=-73.9,
                altitude_msl=8000,
            ),
            velocity=Velocity3D(ground_speed=280, vertical_speed=2500, track=45),
            heading=45.0,
            indicated_airspeed=250,
            true_airspeed=280,
            fuel_remaining=30000,
            gross_weight=160000,
        ),
        phase=FlightPhase.CLIMB,
        squawk_code="3456",
        assigned_altitude=15000,
        cleared_altitude=15000,
    )
    aircraft_list.append(dal789)

    return aircraft_list


def create_status_table(engine: SimulationEngine) -> Table:
    """Create a status table for display."""
    table = Table(title="Aircraft Status")

    table.add_column("Callsign", style="cyan", no_wrap=True)
    table.add_column("Type", style="magenta")
    table.add_column("Phase", style="green")
    table.add_column("Altitude", justify="right", style="yellow")
    table.add_column("Speed", justify="right")
    table.add_column("Heading", justify="right")
    table.add_column("Position", style="dim")

    for aircraft in engine.get_all_aircraft():
        state = aircraft.state
        table.add_row(
            aircraft.callsign,
            aircraft.aircraft_type,
            aircraft.phase.name,
            f"{state.position.altitude_msl:,.0f} ft",
            f"{state.velocity.ground_speed:.0f} kt",
            f"{state.heading:.0f}",
            f"{state.position.latitude:.3f}N, {state.position.longitude:.3f}W",
        )

    return table


def create_expanded_status_table(engine: SimulationEngine) -> Table:
    """Create an expanded status table with emergency highlighting."""
    table = Table(title="Aircraft Status", show_lines=False)

    table.add_column("Callsign", style="cyan", no_wrap=True, width=10)
    table.add_column("Type", style="magenta", width=5)
    table.add_column("Phase", style="green", width=14)
    table.add_column("Alt", justify="right", style="yellow", width=10)
    table.add_column("Spd", justify="right", width=6)
    table.add_column("VS", justify="right", width=7)
    table.add_column("Hdg", justify="right", width=4)

    for aircraft in sorted(engine.get_all_aircraft(), key=lambda a: a.callsign):
        state = aircraft.state

        # Highlight emergencies
        callsign_style = "bold red" if aircraft.squawk_code == "7700" else "cyan"
        emergency_marker = " [red]![/red]" if aircraft.squawk_code == "7700" else ""

        # Format vertical speed
        vs = state.velocity.vertical_speed
        if vs > 100:
            vs_str = f"[green]+{vs:.0f}[/green]"
        elif vs < -100:
            vs_str = f"[red]{vs:.0f}[/red]"
        else:
            vs_str = "0"

        table.add_row(
            f"[{callsign_style}]{aircraft.callsign}{emergency_marker}[/{callsign_style}]",
            aircraft.aircraft_type,
            aircraft.phase.name,
            f"{state.position.altitude_msl:,.0f}",
            f"{state.velocity.ground_speed:.0f}",
            vs_str,
            f"{state.heading:.0f}",
        )

    return table


def create_controller_table(controllers: list[ControllerAgent]) -> Table:
    """Create a controller status table."""
    table = Table(title="Controller Status", show_lines=False)

    table.add_column("Position", style="cyan", width=10)
    table.add_column("Facility", style="magenta", width=6)
    table.add_column("Aircraft", justify="right", width=8)
    table.add_column("Workload", style="yellow", width=12)

    for controller in controllers:
        tracked = len(controller.tracked_aircraft)
        max_ac = controller._max_aircraft if hasattr(controller, '_max_aircraft') else 20

        # Determine workload indicator
        ratio = tracked / max_ac if max_ac > 0 else 0
        if ratio < 0.3:
            workload = "[green]NORMAL[/green]"
        elif ratio < 0.6:
            workload = "[yellow]MODERATE[/yellow]"
        elif ratio < 0.8:
            workload = "[orange1]HIGH[/orange1]"
        else:
            workload = "[red]OVERLOAD[/red]"

        table.add_row(
            controller.position_id,
            controller.facility,
            f"{tracked}/{max_ac}",
            workload,
        )

    return table


def create_ground_ops_table(operations: list[GroundOperation], elapsed_minutes: int) -> Table:
    """Create a ground operations status table."""
    table = Table(title="Ground Operations", show_lines=False)

    table.add_column("Gate", style="cyan", width=6)
    table.add_column("Aircraft", style="magenta", width=8)
    table.add_column("Activity", style="green", width=18)
    table.add_column("Remaining", justify="right", style="yellow", width=10)

    for op in operations:
        # Simulate time passing
        remaining = max(0, op.minutes_remaining - elapsed_minutes)
        if remaining == 0:
            status = "[green]Complete[/green]"
        elif remaining <= 2:
            status = f"[yellow]{remaining} min[/yellow]"
        else:
            status = f"{remaining} min"

        table.add_row(
            op.gate,
            op.registration,
            op.activity,
            status,
        )

    return table


def create_simulation_panel(engine: SimulationEngine) -> Panel:
    """Create a simulation status panel."""
    stats = engine.get_statistics()

    content = f"""
[bold]Simulation Time:[/bold] {stats['sim_time']}
[bold]Time Scale:[/bold] {stats['time_scale']}x
[bold]State:[/bold] {stats['state']}
[bold]Ticks:[/bold] {stats['tick_count']:,}

[bold]Flights:[/bold]
  Active: {stats['active_flights']}
  Completed: {stats['completed_flights']}
  Total: {stats['total_flights']}

[bold]Events:[/bold]
  Processed: {stats['events_processed']:,}
  Pending: {stats['events_pending']}
"""
    return Panel(content, title="Simulation Status", border_style="blue")


def create_expanded_simulation_panel(
    engine: SimulationEngine,
    elapsed_sim_seconds: float,
    duration_seconds: float,
) -> Panel:
    """Create an expanded simulation status panel with progress."""
    stats = engine.get_statistics()

    # Calculate progress
    progress_pct = min(100, (elapsed_sim_seconds / duration_seconds) * 100)
    elapsed_min = int(elapsed_sim_seconds // 60)
    elapsed_sec = int(elapsed_sim_seconds % 60)
    total_min = int(duration_seconds // 60)

    # Count aircraft by category
    departures = arrivals = overflights = ground = 0
    emergency = False
    for ac in engine.get_all_aircraft():
        if ac.squawk_code == "7700":
            emergency = True
        phase = ac.phase
        if phase in (FlightPhase.PREFLIGHT, FlightPhase.PUSHBACK, FlightPhase.TAXI_OUT,
                     FlightPhase.HOLDING_SHORT, FlightPhase.TAKEOFF_ROLL,
                     FlightPhase.INITIAL_CLIMB, FlightPhase.CLIMB):
            departures += 1
        elif phase in (FlightPhase.DESCENT, FlightPhase.APPROACH,
                       FlightPhase.FINAL_APPROACH, FlightPhase.LANDING_ROLL,
                       FlightPhase.TAXI_IN):
            arrivals += 1
        elif phase == FlightPhase.CRUISE:
            overflights += 1
        elif phase in (FlightPhase.PARKED, FlightPhase.HOLDING):
            ground += 1

    emergency_str = "[bold red] EMERGENCY ACTIVE[/bold red]" if emergency else ""

    content = f"""[bold]Time:[/bold] {elapsed_min:02d}:{elapsed_sec:02d} / {total_min:02d}:00  [dim]({progress_pct:.0f}%)[/dim]{emergency_str}
[bold]Scale:[/bold] {stats['time_scale']}x  [bold]Ticks:[/bold] {stats['tick_count']:,}

[bold]Aircraft:[/bold] {stats['active_flights']} active
  Departures: {departures}  Arrivals: {arrivals}
  Overflights: {overflights}  Ground/Hold: {ground}
"""
    return Panel(content, title="Simulation Status", border_style="blue")


async def run_demo(duration_seconds: float = 60.0, time_scale: float = 10.0) -> None:
    """
    Run a demo simulation.

    Args:
        duration_seconds: How long to run (in simulation time)
        time_scale: Time acceleration factor
    """
    console.print("[bold green]ATC Simulator Demo[/bold green]")
    console.print(f"Running for {duration_seconds}s simulation time at {time_scale}x speed\n")

    # Create simulation config
    config = SimulationConfig(
        time_config=TimeManagerConfig(
            initial_time=datetime.now(timezone.utc),
            time_scale=time_scale,
            mode=TimeMode.ACCELERATED,
        ),
    )

    # Create engine
    engine = SimulationEngine(config)

    # Add NY Metro airports (7 airports)
    jfk = create_kjfk()
    engine.add_airport(jfk)
    console.print(f"[green]Added airport:[/green] {jfk.icao} - {jfk.name}")

    ewr = create_kewr()
    engine.add_airport(ewr)
    console.print(f"[green]Added airport:[/green] {ewr.icao} - {ewr.name}")

    lga = create_klga()
    engine.add_airport(lga)
    console.print(f"[green]Added airport:[/green] {lga.icao} - {lga.name}")

    teb = create_kteb()
    engine.add_airport(teb)
    console.print(f"[green]Added airport:[/green] {teb.icao} - {teb.name}")

    hpn = create_khpn()
    engine.add_airport(hpn)
    console.print(f"[green]Added airport:[/green] {hpn.icao} - {hpn.name}")

    frg = create_kfrg()
    engine.add_airport(frg)
    console.print(f"[green]Added airport:[/green] {frg.icao} - {frg.name}")

    cdw = create_kcdw()
    engine.add_airport(cdw)
    console.print(f"[green]Added airport:[/green] {cdw.icao} - {cdw.name}")

    # Add demo aircraft
    for aircraft in create_demo_aircraft():
        engine.add_aircraft(aircraft)
        console.print(f"[green]Added aircraft:[/green] {aircraft.callsign} ({aircraft.aircraft_type})")

    console.print()

    # Run simulation with live display
    await engine.start()

    start_time = engine.sim_time.epoch_seconds
    end_time = start_time + duration_seconds

    with Live(console=console, refresh_per_second=4) as live:
        while engine.sim_time.epoch_seconds < end_time:
            await engine.tick()

            # Update display
            layout = Layout()
            layout.split_column(
                Layout(create_simulation_panel(engine), name="status", size=15),
                Layout(create_status_table(engine), name="aircraft"),
            )
            live.update(layout)

            # Yield to allow display updates
            await asyncio.sleep(0.05)

    await engine.stop()

    console.print("\n[bold green]Simulation complete![/bold green]")
    console.print(f"Final statistics: {engine.get_statistics()}")


async def run_expanded_demo(
    duration_seconds: float = 3600.0,
    time_scale: float = 60.0,
) -> None:
    """
    Run an expanded demo simulation with multiple actor types.

    Args:
        duration_seconds: How long to run (in simulation time) - default 1 hour
        time_scale: Time acceleration factor - default 60x (~1 minute real time)
    """
    console.print("[bold green]ATC Simulator - Expanded Demo[/bold green]")
    console.print(f"Duration: {duration_seconds/60:.0f} minutes simulation time")
    console.print(f"Speed: {time_scale}x (real time: ~{duration_seconds/time_scale:.0f}s)\n")

    # Create simulation config
    config = SimulationConfig(
        time_config=TimeManagerConfig(
            initial_time=datetime.now(timezone.utc),
            time_scale=time_scale,
            mode=TimeMode.ACCELERATED,
        ),
    )

    # Create engine
    engine = SimulationEngine(config)

    # Add NY Metro airports (7 airports)
    jfk = create_kjfk()
    engine.add_airport(jfk)
    console.print(f"[green]+ Airport:[/green] {jfk.icao} - {jfk.name}")

    ewr = create_kewr()
    engine.add_airport(ewr)
    console.print(f"[green]+ Airport:[/green] {ewr.icao} - {ewr.name}")

    lga = create_klga()
    engine.add_airport(lga)
    console.print(f"[green]+ Airport:[/green] {lga.icao} - {lga.name}")

    teb = create_kteb()
    engine.add_airport(teb)
    console.print(f"[green]+ Airport:[/green] {teb.icao} - {teb.name}")

    hpn = create_khpn()
    engine.add_airport(hpn)
    console.print(f"[green]+ Airport:[/green] {hpn.icao} - {hpn.name}")

    frg = create_kfrg()
    engine.add_airport(frg)
    console.print(f"[green]+ Airport:[/green] {frg.icao} - {frg.name}")

    cdw = create_kcdw()
    engine.add_airport(cdw)
    console.print(f"[green]+ Airport:[/green] {cdw.icao} - {cdw.name}")

    # Create and add expanded aircraft fleet
    aircraft_list = create_expanded_aircraft()
    for aircraft in aircraft_list:
        engine.add_aircraft(aircraft)

    console.print(f"[green]+ Aircraft:[/green] {len(aircraft_list)} active")

    # Count by category
    deps = sum(1 for a in aircraft_list if a.phase in (
        FlightPhase.PREFLIGHT, FlightPhase.PUSHBACK, FlightPhase.TAXI_OUT,
        FlightPhase.HOLDING_SHORT, FlightPhase.TAKEOFF_ROLL,
        FlightPhase.INITIAL_CLIMB, FlightPhase.CLIMB
    ))
    arrs = sum(1 for a in aircraft_list if a.phase in (
        FlightPhase.DESCENT, FlightPhase.APPROACH, FlightPhase.FINAL_APPROACH,
        FlightPhase.LANDING_ROLL, FlightPhase.TAXI_IN
    ))
    ovfl = sum(1 for a in aircraft_list if a.phase == FlightPhase.CRUISE)
    hold = sum(1 for a in aircraft_list if a.phase == FlightPhase.HOLDING)
    emrg = sum(1 for a in aircraft_list if a.squawk_code == "7700")

    console.print(f"  [dim]Departures: {deps}, Arrivals: {arrs}, Overflights: {ovfl}[/dim]")
    console.print(f"  [dim]Holding: {hold}, Emergency: {emrg}[/dim]")

    # Create controllers
    controllers = create_controllers()
    console.print(f"[green]+ Controllers:[/green] {len(controllers)} positions")
    for ctrl in controllers:
        console.print(f"  [dim]{ctrl.position_id} ({ctrl.facility})[/dim]")

    # Assign aircraft to controllers based on phase
    for aircraft in aircraft_list:
        phase = aircraft.phase
        if phase in (FlightPhase.TAXI_OUT, FlightPhase.PUSHBACK, FlightPhase.TAXI_IN):
            # Ground control
            controllers[1].tracked_aircraft.add(aircraft.callsign)
        elif phase in (FlightPhase.HOLDING_SHORT, FlightPhase.TAKEOFF_ROLL,
                       FlightPhase.LANDING_ROLL, FlightPhase.FINAL_APPROACH):
            # Local control
            controllers[0].tracked_aircraft.add(aircraft.callsign)
        elif phase in (FlightPhase.INITIAL_CLIMB, FlightPhase.CLIMB):
            # Departure control
            controllers[3].tracked_aircraft.add(aircraft.callsign)
        elif phase in (FlightPhase.DESCENT, FlightPhase.APPROACH, FlightPhase.HOLDING):
            # Approach control
            controllers[2].tracked_aircraft.add(aircraft.callsign)

    # Create ground operations
    ground_ops = create_ground_operations()
    console.print(f"[green]+ Ground Ops:[/green] {len(ground_ops)} active turnarounds")

    console.print()

    # Run simulation with live display
    await engine.start()

    start_time = engine.sim_time.epoch_seconds
    end_time = start_time + duration_seconds

    with Live(console=console, refresh_per_second=4) as live:
        while engine.sim_time.epoch_seconds < end_time:
            await engine.tick()

            # Calculate elapsed simulation time
            elapsed = engine.sim_time.epoch_seconds - start_time
            elapsed_minutes = int(elapsed // 60)

            # Build the display layout
            layout = Layout()

            # Top row: simulation panel and controller status
            top_row = Layout()
            top_row.split_row(
                Layout(create_expanded_simulation_panel(engine, elapsed, duration_seconds), name="sim", ratio=2),
                Layout(create_controller_table(controllers), name="ctrl", ratio=1),
            )

            # Bottom row: aircraft status and ground ops
            bottom_row = Layout()
            bottom_row.split_row(
                Layout(create_expanded_status_table(engine), name="aircraft", ratio=2),
                Layout(create_ground_ops_table(ground_ops, elapsed_minutes), name="ground", ratio=1),
            )

            layout.split_column(
                Layout(top_row, name="top", size=12),
                Layout(bottom_row, name="bottom"),
            )

            live.update(layout)

            # Yield to allow display updates
            await asyncio.sleep(0.05)

    await engine.stop()

    # Final summary
    console.print("\n[bold green]Simulation complete![/bold green]")
    stats = engine.get_statistics()
    console.print(f"Duration: {duration_seconds/60:.0f} minutes simulation time")
    console.print(f"Ticks: {stats['tick_count']:,}")
    console.print(f"Events processed: {stats['events_processed']:,}")


# =============================================================================
# 4-HOUR MAS DEMO
# =============================================================================


def create_mas_display_panel(
    engine: SimulationEngine,
    event_scheduler: "DemoEventScheduler",
    validation: "ValidationCollector",
    turnaround_manager: "DemoTurnaroundManager",
    crew_scheduler: "CrewScheduler",
    elapsed_sim_seconds: float,
    duration_seconds: float,
) -> Panel:
    """Create the MAS demo status panel with all systems."""
    stats = engine.get_statistics()
    agent_metrics = engine.get_agent_metrics()

    # Calculate progress
    progress_pct = min(100, (elapsed_sim_seconds / duration_seconds) * 100)
    elapsed_hours = elapsed_sim_seconds / 3600
    elapsed_min = int((elapsed_sim_seconds % 3600) // 60)
    elapsed_sec = int(elapsed_sim_seconds % 60)
    total_hours = int(duration_seconds // 3600)

    # Current phase
    phase = event_scheduler.current_phase
    phase_colors = {
        "NORMAL_OPS": "green",
        "WEATHER": "yellow",
        "IROPS": "red",
        "RECOVERY": "cyan",
    }
    phase_color = phase_colors.get(phase.name, "white")

    # Get upcoming events
    upcoming = event_scheduler.get_upcoming(elapsed_sim_seconds, count=2)
    upcoming_str = ""
    for event in upcoming:
        mins_until = (event.scheduled_time_seconds - elapsed_sim_seconds) / 60
        upcoming_str += f"\n  [{phase_color}]{event.event_type.name}[/{phase_color}] in {mins_until:.0f}m"

    # Crew metrics
    crew_metrics = crew_scheduler.get_metrics()
    flying = crew_metrics['status_counts'].get('FLYING', 0)
    on_duty = crew_metrics['status_counts'].get('ON_DUTY', 0)
    resting = crew_metrics['status_counts'].get('RESTING', 0)

    # Turnaround metrics
    turn_metrics = turnaround_manager.get_metrics()

    # Agent count
    agent_count = agent_metrics.get('agent_count', 0) if agent_metrics.get('mas_available') else 0

    content = f"""[bold]Time:[/bold] {int(elapsed_hours)}:{elapsed_min:02d}:{elapsed_sec:02d} / {total_hours}:00:00  [dim]({progress_pct:.0f}%)[/dim]
[bold]Phase:[/bold] [{phase_color}]{phase.name}[/{phase_color}]  [bold]Scale:[/bold] {stats['time_scale']}x
[bold]Ticks:[/bold] {stats['tick_count']:,}  [bold]Events:[/bold] {stats['events_processed']:,}

[bold]MAS Agents:[/bold] {agent_count} registered
[bold]Aircraft:[/bold] {stats['active_flights']} active

[bold]Crew Status:[/bold]
  Flying: {flying}  On Duty: {on_duty}  Resting: {resting}

[bold]Ground Ops:[/bold] {turn_metrics['active']} active turnarounds

[bold]Upcoming Events:[/bold]{upcoming_str if upcoming_str else " None"}
"""
    return Panel(content, title="4-Hour MAS Demo", border_style="blue")


def create_validation_panel(validation: "ValidationCollector") -> Panel:
    """Create validation metrics panel."""
    metrics = validation.metrics

    # Calculate pilot averages
    pilot_count = len(metrics.pilot_metrics)
    if pilot_count > 0:
        avg_compliance = sum(
            pm.compliance_rate for pm in metrics.pilot_metrics.values()
        ) / pilot_count
        avg_readback = sum(
            pm.readback_accuracy for pm in metrics.pilot_metrics.values()
        ) / pilot_count
    else:
        avg_compliance = avg_readback = 1.0

    # Calculate controller averages
    ctrl_count = len(metrics.controller_metrics)
    if ctrl_count > 0:
        total_clearances = sum(
            cm.clearances_issued for cm in metrics.controller_metrics.values()
        )
        avg_workload = sum(
            cm.average_workload for cm in metrics.controller_metrics.values()
        ) / ctrl_count
    else:
        total_clearances = 0
        avg_workload = 0.0

    # Safety
    safety = metrics.safety

    content = f"""[bold]Pilot Performance[/bold]
  Compliance: {avg_compliance:.1%}
  Readback: {avg_readback:.1%}

[bold]Controller Performance[/bold]
  Clearances: {total_clearances}
  Avg Workload: {avg_workload:.2f}

[bold]Safety[/bold]
  Conflicts: {sum(safety.conflicts_by_severity.values())}
  Violations: {safety.separation_violations}
  TCAS RAs: {safety.tcas_ras_total}
"""
    return Panel(content, title="Validation Metrics", border_style="green")


def create_crew_table(crew_scheduler: "CrewScheduler") -> Table:
    """Create crew status table."""
    table = Table(title="Crew Status", show_lines=False)

    table.add_column("Crew ID", style="cyan", width=12)
    table.add_column("Base", style="dim", width=4)
    table.add_column("Status", style="magenta", width=10)
    table.add_column("FDP Rem", justify="right", width=7)
    table.add_column("Fatigue", style="yellow", width=10)

    # Show up to 16 crew members (mix of all airports)
    all_crew = list(crew_scheduler.get_all_crew())
    # Sort by base: JFK, EWR, LGA, TEB
    base_order = {"jfk": 0, "ewr": 1, "lga": 2, "teb": 3}
    all_crew.sort(key=lambda c: (base_order.get(c.crew_id.split("_")[0], 9), c.crew_id))

    for crew in all_crew[:16]:
        status = crew.status.name
        if status == "FLYING":
            status_str = "[green]FLYING[/green]"
        elif status == "ON_DUTY":
            status_str = "[cyan]ON_DUTY[/cyan]"
        elif status == "RESTING":
            status_str = "[dim]RESTING[/dim]"
        else:
            status_str = status

        fatigue = crew.to_fatigue_level().name
        if fatigue == "EXHAUSTED":
            fatigue_str = "[red]EXHAUSTED[/red]"
        elif fatigue == "FATIGUED":
            fatigue_str = "[yellow]FATIGUED[/yellow]"
        else:
            fatigue_str = fatigue

        fdp_str = f"{crew.fdp_remaining_minutes}m" if crew.status == CrewStatus.ON_DUTY else "-"

        # Determine base from crew ID prefix
        crew_prefix = crew.crew_id.split("_")[0].upper()
        base = crew_prefix if crew_prefix in ("JFK", "EWR", "LGA", "TEB") else "???"

        table.add_row(
            crew.crew_id[:12],
            base,
            status_str,
            fdp_str,
            fatigue_str,
        )

    return table


def create_turnaround_table(manager: "DemoTurnaroundManager") -> Table:
    """Create turnaround operations table."""
    table = Table(title="Ground Operations", show_lines=False)

    table.add_column("Gate", style="cyan", width=10)
    table.add_column("Aircraft", style="magenta", width=8)
    table.add_column("Activity", style="green", width=12)
    table.add_column("Remain", justify="right", width=6)
    table.add_column("Crew", width=6)

    # Show up to 10 operations (all airports)
    for op in manager.get_active_operations()[:10]:
        crew_str = "[green]OK[/green]" if op['crew_arrived'] else "[yellow]Wait[/yellow]"

        # Color-code by airport
        gate = op['gate']
        if gate.startswith("TEB"):
            gate_str = f"[bold magenta]{gate}[/bold magenta]"
        elif gate.startswith("EWR"):
            gate_str = f"[blue]{gate}[/blue]"
        elif gate.startswith("LGA"):
            gate_str = f"[yellow]{gate}[/yellow]"
        else:  # JFK
            gate_str = f"[green]{gate}[/green]"

        table.add_row(
            gate_str,
            op['registration'][:8],
            op['activity'][:12],
            f"{op['remaining_min']}m",
            crew_str,
        )

    return table


async def run_mas_demo(
    duration_seconds: float = 14400.0,  # 4 hours
    time_scale: float = 60.0,
    seed: Optional[int] = None,
) -> None:
    """
    Run the 4-hour fully-implemented MAS demo.

    This demo includes:
    - All agents registered with MAS scheduler
    - Crew scheduling with transfer time
    - Real turnaround operations
    - Dynamic event timeline (4 phases)
    - Validation metrics collection

    Args:
        duration_seconds: Simulation duration (default 4 hours = 14400s)
        time_scale: Time acceleration (default 60x = ~4 min real time)
        seed: Random seed for reproducibility
    """
    if not MAS_DEMO_AVAILABLE:
        console.print("[red]MAS demo components not available. Run standard demo.[/red]")
        await run_expanded_demo(duration_seconds=3600.0, time_scale=60.0)
        return

    console.print("[bold green]ATC Simulator - 4-Hour MAS Demo[/bold green]")
    console.print(f"Duration: {duration_seconds/3600:.0f} hours simulation time")
    console.print(f"Speed: {time_scale}x (real time: ~{duration_seconds/time_scale/60:.1f} min)")
    console.print()

    # =========================================================================
    # SETUP PHASE
    # =========================================================================

    # Create simulation config
    start_time = datetime.now(timezone.utc)
    config = SimulationConfig(
        time_config=TimeManagerConfig(
            initial_time=start_time,
            time_scale=time_scale,
            mode=TimeMode.ACCELERATED,
        ),
    )

    # Create engine
    engine = SimulationEngine(config)

    # Add NY Metro airports (7 airports)
    jfk = create_kjfk()
    engine.add_airport(jfk)
    console.print(f"[green]+ Airport:[/green] {jfk.icao} - {jfk.name}")

    ewr = create_kewr()
    engine.add_airport(ewr)
    console.print(f"[green]+ Airport:[/green] {ewr.icao} - {ewr.name}")

    lga = create_klga()
    engine.add_airport(lga)
    console.print(f"[green]+ Airport:[/green] {lga.icao} - {lga.name}")

    teb = create_kteb()
    engine.add_airport(teb)
    console.print(f"[green]+ Airport:[/green] {teb.icao} - {teb.name}")

    hpn = create_khpn()
    engine.add_airport(hpn)
    console.print(f"[green]+ Airport:[/green] {hpn.icao} - {hpn.name}")

    frg = create_kfrg()
    engine.add_airport(frg)
    console.print(f"[green]+ Airport:[/green] {frg.icao} - {frg.name}")

    cdw = create_kcdw()
    engine.add_airport(cdw)
    console.print(f"[green]+ Airport:[/green] {cdw.icao} - {cdw.name}")

    # Create and add expanded aircraft fleet
    aircraft_list = create_expanded_aircraft()
    for aircraft in aircraft_list:
        engine.add_aircraft(aircraft)
    console.print(f"[green]+ Aircraft:[/green] {len(aircraft_list)} active")

    # =========================================================================
    # MAS AGENT REGISTRATION
    # =========================================================================

    # Create crew scheduler and populate with crews for all areas
    crew_scheduler = CrewScheduler()
    crew_count = create_crew_for_area(crew_scheduler, area="ALL", extra_reserve_ratio=0.25)

    console.print(f"[green]+ Crew:[/green] {crew_count} members (all areas: N90/PHL/MIDWEST)")

    # Assign crews to aircraft based on their current flight phase
    # This ensures aircraft have crew BEFORE simulation starts
    assigned_crew = assign_crew_to_aircraft(crew_scheduler, aircraft_list)
    console.print(f"[green]+ Crew assigned:[/green] {assigned_crew} to active flights")

    # Create controllers and register with MAS
    controllers = create_controllers()
    facility_controllers: list[FacilityController] = []

    for ctrl in controllers:
        fc = FacilityController.create(
            position_id=ctrl.position_id,
            facility_id=ctrl.facility,
            experience=ctrl._experience if hasattr(ctrl, '_experience') else ExperienceLevel.STANDARD,
            seed=seed,
        )
        facility_controllers.append(fc)

        # Register with MAS scheduler
        if engine.agent_scheduler:
            engine.register_agent(fc.controller, priority=60, group="controllers")

    console.print(f"[green]+ Controllers:[/green] {len(controllers)} registered with MAS")

    # Create dual-pilot aircraft crews and register with MAS
    aircraft_crews: list[AircraftCrewIntegration] = []
    for aircraft in aircraft_list:
        ac_crew = AircraftCrewIntegration.create(
            aircraft=aircraft,
            captain_experience=ExperienceLevel.CAPTAIN,
            fo_experience=ExperienceLevel.STANDARD,
            seed=seed,
        )
        aircraft_crews.append(ac_crew)

        # Register BOTH Captain and FO with MAS scheduler
        if engine.agent_scheduler:
            engine.register_agent(ac_crew.captain, priority=50, group="pilots")
            engine.register_agent(ac_crew.first_officer, priority=50, group="pilots")

    console.print(f"[green]+ Crews:[/green] {len(aircraft_crews)} dual-pilot crews ({len(aircraft_crews) * 2} pilots) registered with MAS")

    # Create legacy single-pilot mapping for controller assignment
    # (Controllers still use AircraftPilot interface for now)
    aircraft_pilots_for_controllers: list[AircraftPilot] = []
    for ac_crew in aircraft_crews:
        # Create AircraftPilot wrapper using PF for controller compatibility
        ac_pilot = AircraftPilot(
            aircraft_id=ac_crew.aircraft_id,
            callsign=ac_crew.callsign,
            pilot=ac_crew.pilot_flying,
            _aircraft_ref=ac_crew._aircraft_ref,
        )
        aircraft_pilots_for_controllers.append(ac_pilot)

    # Build controller lookup by facility and position type
    # Structure: {facility: {"LC": controller, "GC": controller, "TWR": controller}}
    controller_lookup: dict[str, dict[str, "FacilityController"]] = {}
    tracon_approach: Optional["FacilityController"] = None
    tracon_departure: Optional["FacilityController"] = None

    for fc in facility_controllers:
        facility = fc.controller.facility
        pos_id = fc.position_id

        # Categorize by position type
        if "APP" in pos_id:
            if tracon_approach is None:
                tracon_approach = fc
        elif "DEP" in pos_id:
            if tracon_departure is None:
                tracon_departure = fc
        else:
            # Tower controller - categorize by LC/GC/TWR
            if facility not in controller_lookup:
                controller_lookup[facility] = {}
            if "_LC" in pos_id:
                controller_lookup[facility]["LC"] = fc
            elif "_GC" in pos_id:
                controller_lookup[facility]["GC"] = fc
            elif "_TWR" in pos_id:
                controller_lookup[facility]["TWR"] = fc

    # Assign aircraft to controllers based on phase AND airport
    GROUND_PHASES = (FlightPhase.TAXI_OUT, FlightPhase.PUSHBACK, FlightPhase.TAXI_IN, FlightPhase.PREFLIGHT)
    LOCAL_PHASES = (FlightPhase.HOLDING_SHORT, FlightPhase.TAKEOFF_ROLL, FlightPhase.LANDING_ROLL, FlightPhase.FINAL_APPROACH)
    DEPARTURE_PHASES = (FlightPhase.INITIAL_CLIMB, FlightPhase.CLIMB)
    APPROACH_PHASES = (FlightPhase.DESCENT, FlightPhase.APPROACH, FlightPhase.HOLDING, FlightPhase.CRUISE)

    for aircraft, ac_pilot in zip(aircraft_list, aircraft_pilots_for_controllers):
        phase = aircraft.phase
        airport = determine_nearest_airport(aircraft)

        fc: Optional["FacilityController"] = None

        if phase in GROUND_PHASES:
            # Assign to ground control at this airport
            fc = controller_lookup.get(airport, {}).get("GC") or controller_lookup.get(airport, {}).get("TWR")
        elif phase in LOCAL_PHASES:
            # Assign to local control at this airport
            fc = controller_lookup.get(airport, {}).get("LC") or controller_lookup.get(airport, {}).get("TWR")
        elif phase in DEPARTURE_PHASES:
            # Assign to TRACON departure
            fc = tracon_departure
        elif phase in APPROACH_PHASES:
            # Assign to TRACON approach
            fc = tracon_approach

        if fc:
            fc.accept_aircraft(ac_pilot)

    # =========================================================================
    # DEMO SYSTEMS SETUP
    # =========================================================================

    # Create event scheduler
    event_scheduler = DemoEventScheduler(
        duration_seconds=duration_seconds,
        start_time=start_time,
    )
    console.print(f"[green]+ Events:[/green] {len(event_scheduler.events)} scheduled across 4 phases")

    # Set up event handlers that cause real state changes
    # These connect the event scheduler to the simulation state

    def handle_ground_stop(event: DemoEvent) -> None:
        """Stop all departures when ground stop is implemented."""
        logger.warning(f"GROUND STOP: {event.description}")
        # Mark engine as ground-stopped (departures should check this)
        if hasattr(engine, 'ground_stop_active'):
            engine.ground_stop_active = True
        # Notify all controllers
        for fc in facility_controllers:
            fc.controller.queue_safety_alert(
                SafetyAlert(
                    alert_type=AlertType.CA,
                    severity=AlertSeverity.WARNING,
                    callsign="ALL",
                    time_to_conflict_seconds=0,
                )
            )

    def handle_ground_stop_lifted(event: DemoEvent) -> None:
        """Resume departures when ground stop is lifted."""
        logger.info(f"GROUND STOP LIFTED: {event.description}")
        if hasattr(engine, 'ground_stop_active'):
            engine.ground_stop_active = False

    def handle_weather_change(event: DemoEvent) -> None:
        """Update weather state based on event."""
        logger.info(f"WEATHER: {event.description}")
        # Log weather transition (actual weather model integration TBD)
        if event.event_type == DemoEventType.IFR_CONDITIONS:
            ceiling = event.data.get("ceiling_ft", 800)
            visibility = event.data.get("visibility_sm", 2)
            logger.warning(f"IFR CONDITIONS: Ceiling {ceiling}ft, Visibility {visibility}sm")
        elif event.event_type == DemoEventType.VFR_RESTORED:
            ceiling = event.data.get("ceiling_ft", 5000)
            visibility = event.data.get("visibility_sm", 10)
            logger.info(f"VFR RESTORED: Ceiling {ceiling}ft, Visibility {visibility}sm")

    def handle_irops(event: DemoEvent) -> None:
        """Handle irregular operations declaration."""
        logger.warning(f"IROPS DECLARED: {event.description}")
        # Could increase controller workload, trigger crew reassignments, etc.

    def handle_mechanical_return(event: DemoEvent) -> None:
        """Handle aircraft returning for mechanical issue."""
        callsign = event.data.get("callsign", "")
        reason = event.data.get("reason", "MECHANICAL")
        logger.warning(f"MECHANICAL RETURN: {callsign} - {reason}")
        # In full implementation, would find aircraft and change its flight phase

    def handle_crew_issue(event: DemoEvent) -> None:
        """Handle crew duty time approaching limits."""
        crew_id = event.data.get("crew_id", "")
        remaining = event.data.get("remaining_minutes", 0)
        logger.warning(f"CREW DUTY ISSUE: {crew_id} - {remaining}min remaining")
        # Crew scheduler will handle this via its update loop

    # Subscribe handlers to event types
    event_scheduler.subscribe(DemoEventType.GROUND_STOP, handle_ground_stop)
    event_scheduler.subscribe(DemoEventType.GROUND_STOP_LIFTED, handle_ground_stop_lifted)
    event_scheduler.subscribe(DemoEventType.WEATHER_UPDATE, handle_weather_change)
    event_scheduler.subscribe(DemoEventType.IFR_CONDITIONS, handle_weather_change)
    event_scheduler.subscribe(DemoEventType.VFR_RESTORED, handle_weather_change)
    event_scheduler.subscribe(DemoEventType.IROPS_DECLARED, handle_irops)
    event_scheduler.subscribe(DemoEventType.MECHANICAL_RETURN, handle_mechanical_return)
    event_scheduler.subscribe(DemoEventType.CREW_DUTY_ISSUE, handle_crew_issue)

    # Create validation collector
    validation = ValidationCollector()

    # Create turnaround manager (all airports)
    turnaround_manager = create_demo_turnaround_manager(
        start_time=start_time,
        include_all_airports=True,
    )
    console.print(f"[green]+ Turnarounds:[/green] {turnaround_manager.get_metrics()['active']} active (JFK/EWR/LGA/TEB)")

    # Create arrival scheduler for dynamic arrivals
    arrival_config = ArrivalSchedulerConfig(
        min_spawn_interval=90.0,   # 1.5 minutes between spawns
        max_spawn_interval=180.0,  # 3 minutes between spawns
        max_arrivals=25,           # Max concurrent arrivals
    )
    arrival_scheduler = ArrivalScheduler(config=arrival_config)
    existing_callsigns = [ac.callsign for ac in aircraft_list]
    arrival_scheduler.add_existing_callsigns(existing_callsigns)
    arrival_scheduler.pre_schedule(count=5, start_time=60.0)
    console.print(f"[green]+ Arrivals:[/green] Scheduler ready (max {arrival_config.max_arrivals} concurrent)")

    # Create simulation manager for flight progression and conflict detection
    sim_manager = SimulationManager(
        engine=engine,
        facility_controllers=facility_controllers,
        crew_scheduler=crew_scheduler,
        arrival_scheduler=arrival_scheduler,
    )

    # Issue initial clearances so aircraft can progress
    clearances_issued = sim_manager.issue_initial_clearances(aircraft_list)
    console.print(f"[green]+ Clearances:[/green] {clearances_issued} initial clearances issued")

    # Register event callback for simulation events
    def on_sim_event(event):
        if event.severity in ("WARNING", "CRITICAL"):
            logger.warning(f"SIM_EVENT: {event.description}")

    sim_manager.on_event = on_sim_event

    console.print()
    console.print(f"[bold]MAS Status:[/bold] {engine.agent_count} agents registered")
    console.print()

    # =========================================================================
    # SIMULATION LOOP
    # =========================================================================

    await engine.start()

    sim_start_time = engine.sim_time.epoch_seconds
    sim_end_time = sim_start_time + duration_seconds
    last_minute = -1

    with Live(console=console, refresh_per_second=4) as live:
        while engine.sim_time.epoch_seconds < sim_end_time:
            await engine.tick()

            # Calculate elapsed simulation time
            elapsed = engine.sim_time.epoch_seconds - sim_start_time
            elapsed_minutes = int(elapsed // 60)

            # Update crew scheduler time
            crew_scheduler.update_time(
                start_time + timedelta(seconds=elapsed)
            )

            # Update simulation manager (flight progression, conflicts, pilot requests)
            sim_manager.update(elapsed)

            # Check for triggered events
            triggered = event_scheduler.check_and_trigger(elapsed)
            for event in triggered:
                # Log significant events
                if event.event_type.name in ("GROUND_STOP", "TCAS_RA", "IROPS_DECLARED"):
                    console.print(
                        f"[yellow]EVENT:[/yellow] {event.description}"
                    )

            # Update turnarounds every simulated minute
            if elapsed_minutes > last_minute:
                last_minute = elapsed_minutes
                turnaround_manager.update(
                    start_time + timedelta(seconds=elapsed),
                    1,  # 1 minute elapsed
                )

                # Update validation metrics
                validation.update_time(elapsed)
                for ac_crew in aircraft_crews:
                    # Collect metrics from BOTH Captain and FO
                    validation.collect_pilot_metrics(ac_crew.captain)
                    validation.collect_pilot_metrics(ac_crew.first_officer)
                for fc in facility_controllers:
                    validation.collect_controller_metrics(fc.controller)

            # Build the display layout
            layout = Layout()

            # Top row: main status and validation
            top_row = Layout()
            top_row.split_row(
                Layout(
                    create_mas_display_panel(
                        engine, event_scheduler, validation,
                        turnaround_manager, crew_scheduler,
                        elapsed, duration_seconds,
                    ),
                    name="status",
                    ratio=2,
                ),
                Layout(create_validation_panel(validation), name="validation", ratio=1),
            )

            # Middle row: aircraft and controllers
            mid_row = Layout()
            mid_row.split_row(
                Layout(create_expanded_status_table(engine), name="aircraft", ratio=2),
                Layout(create_controller_table(controllers), name="controllers", ratio=1),
            )

            # Bottom row: crew and turnarounds
            bottom_row = Layout()
            bottom_row.split_row(
                Layout(create_crew_table(crew_scheduler), name="crew", ratio=1),
                Layout(create_turnaround_table(turnaround_manager), name="ground", ratio=1),
            )

            layout.split_column(
                Layout(top_row, name="top", size=16),
                Layout(mid_row, name="middle"),
                Layout(bottom_row, name="bottom", size=12),
            )

            live.update(layout)

            # Yield to allow display updates
            await asyncio.sleep(0.05)

    await engine.stop()

    # =========================================================================
    # FINAL SUMMARY
    # =========================================================================

    console.print("\n[bold green]4-Hour MAS Demo Complete![/bold green]")
    console.print()

    # Engine stats
    stats = engine.get_statistics()
    console.print(f"[bold]Simulation:[/bold]")
    console.print(f"  Duration: {duration_seconds/3600:.0f} hours")
    console.print(f"  Ticks: {stats['tick_count']:,}")
    console.print(f"  Events: {stats['events_processed']:,}")
    console.print()

    # Event scheduler stats
    event_metrics = event_scheduler.get_metrics()
    console.print(f"[bold]Demo Events:[/bold]")
    console.print(f"  Triggered: {event_metrics['triggered']}/{event_metrics['total_events']}")
    console.print()

    # Validation summary
    console.print("[bold]Validation Summary:[/bold]")
    console.print(validation.format_summary_text())


# =============================================================================
# TUI DEMO (RADAR SCOPE)
# =============================================================================


async def run_tui_demo(
    duration_seconds: float = 14400.0,  # 4 hours
    time_scale: float = 60.0,
    seed: Optional[int] = None,
) -> None:
    """
    Run the simulation with the enhanced TUI (radar scope display).

    This demo includes:
    - ASCII radar scope with aircraft positions
    - Real-time event log
    - Controller, crew, and ground ops panels
    - Status bar and metrics

    Args:
        duration_seconds: Simulation duration (default 4 hours = 14400s)
        time_scale: Time acceleration (default 60x = ~4 min real time)
        seed: Random seed for reproducibility
    """
    if not MAS_DEMO_AVAILABLE:
        console.print("[red]MAS demo components not available. Run standard demo.[/red]")
        await run_expanded_demo(duration_seconds=3600.0, time_scale=60.0)
        return

    # Import TUI
    from atcsim.tui import ATCSimTUI, RadarScopeConfig

    console.print("[bold green]ATC Simulator - TUI Demo (Radar Scope)[/bold green]")
    console.print(f"Duration: {duration_seconds/3600:.0f} hours simulation time")
    console.print(f"Speed: {time_scale}x (real time: ~{duration_seconds/time_scale/60:.1f} min)")
    console.print()

    # =========================================================================
    # SETUP PHASE (same as run_mas_demo)
    # =========================================================================

    # Create simulation config
    start_time = datetime.now(timezone.utc)
    config = SimulationConfig(
        time_config=TimeManagerConfig(
            initial_time=start_time,
            time_scale=time_scale,
            mode=TimeMode.ACCELERATED,
        ),
        max_aircraft=500,  # Higher limit for continuous arrival spawning
    )

    # Create engine
    engine = SimulationEngine(config)

    # Add NY Metro airports (7 airports)
    jfk = create_kjfk()
    engine.add_airport(jfk)
    console.print(f"[green]+ Airport:[/green] {jfk.icao} - {jfk.name}")

    ewr = create_kewr()
    engine.add_airport(ewr)
    console.print(f"[green]+ Airport:[/green] {ewr.icao} - {ewr.name}")

    lga = create_klga()
    engine.add_airport(lga)
    console.print(f"[green]+ Airport:[/green] {lga.icao} - {lga.name}")

    teb = create_kteb()
    engine.add_airport(teb)
    console.print(f"[green]+ Airport:[/green] {teb.icao} - {teb.name}")

    hpn = create_khpn()
    engine.add_airport(hpn)
    console.print(f"[green]+ Airport:[/green] {hpn.icao} - {hpn.name}")

    frg = create_kfrg()
    engine.add_airport(frg)
    console.print(f"[green]+ Airport:[/green] {frg.icao} - {frg.name}")

    cdw = create_kcdw()
    engine.add_airport(cdw)
    console.print(f"[green]+ Airport:[/green] {cdw.icao} - {cdw.name}")

    # Create and add expanded aircraft fleet
    aircraft_list = create_expanded_aircraft()
    for aircraft in aircraft_list:
        engine.add_aircraft(aircraft)
    console.print(f"[green]+ Aircraft:[/green] {len(aircraft_list)} active")

    # Create crew scheduler and populate with crews for all areas
    crew_scheduler = CrewScheduler()

    # Create crews for all areas (N90 + PHL + MIDWEST)
    # Use "ALL" to get comprehensive coverage matching aircraft
    crew_count = create_crew_for_area(crew_scheduler, area="ALL", extra_reserve_ratio=0.25)

    console.print(f"[green]+ Crew:[/green] {crew_count} members (all areas: N90/PHL/MIDWEST)")

    # Assign crews to aircraft based on their current flight phase
    # This ensures aircraft have crew BEFORE simulation starts
    assigned_crew = assign_crew_to_aircraft(crew_scheduler, aircraft_list)
    console.print(f"[green]+ Crew assigned:[/green] {assigned_crew} to active flights")

    # Create controllers and register with MAS
    controllers = create_controllers()
    facility_controllers: list[FacilityController] = []

    for ctrl in controllers:
        fc = FacilityController.create(
            position_id=ctrl.position_id,
            facility_id=ctrl.facility,
            experience=ctrl._experience if hasattr(ctrl, '_experience') else ExperienceLevel.STANDARD,
            seed=seed,
        )
        facility_controllers.append(fc)

        if engine.agent_scheduler:
            engine.register_agent(fc.controller, priority=60, group="controllers")

    console.print(f"[green]+ Controllers:[/green] {len(controllers)} registered with MAS")

    # Create dual-pilot aircraft crews and register with MAS
    aircraft_crews: list[AircraftCrewIntegration] = []
    for aircraft in aircraft_list:
        ac_crew = AircraftCrewIntegration.create(
            aircraft=aircraft,
            captain_experience=ExperienceLevel.CAPTAIN,
            fo_experience=ExperienceLevel.STANDARD,
            seed=seed,
        )
        aircraft_crews.append(ac_crew)

        if engine.agent_scheduler:
            engine.register_agent(ac_crew.captain, priority=50, group="pilots")
            engine.register_agent(ac_crew.first_officer, priority=50, group="pilots")

    console.print(f"[green]+ Crews:[/green] {len(aircraft_crews)} dual-pilot crews")

    # Create legacy single-pilot mapping for controller assignment
    aircraft_pilots_for_controllers: list[AircraftPilot] = []
    for ac_crew in aircraft_crews:
        ac_pilot = AircraftPilot(
            aircraft_id=ac_crew.aircraft_id,
            callsign=ac_crew.callsign,
            pilot=ac_crew.pilot_flying,
            _aircraft_ref=ac_crew._aircraft_ref,
        )
        aircraft_pilots_for_controllers.append(ac_pilot)

    # Build controller lookup by facility and position type
    controller_lookup: dict[str, dict[str, "FacilityController"]] = {}
    tracon_approach: Optional["FacilityController"] = None
    tracon_departure: Optional["FacilityController"] = None

    for fc in facility_controllers:
        facility = fc.controller.facility
        pos_id = fc.position_id

        if "APP" in pos_id:
            if tracon_approach is None:
                tracon_approach = fc
        elif "DEP" in pos_id:
            if tracon_departure is None:
                tracon_departure = fc
        else:
            if facility not in controller_lookup:
                controller_lookup[facility] = {}
            if "_LC" in pos_id:
                controller_lookup[facility]["LC"] = fc
            elif "_GC" in pos_id:
                controller_lookup[facility]["GC"] = fc
            elif "_TWR" in pos_id:
                controller_lookup[facility]["TWR"] = fc

    # Assign aircraft to controllers based on phase AND airport
    GROUND_PHASES = (FlightPhase.TAXI_OUT, FlightPhase.PUSHBACK, FlightPhase.TAXI_IN, FlightPhase.PREFLIGHT)
    LOCAL_PHASES = (FlightPhase.HOLDING_SHORT, FlightPhase.TAKEOFF_ROLL, FlightPhase.LANDING_ROLL, FlightPhase.FINAL_APPROACH)
    DEPARTURE_PHASES = (FlightPhase.INITIAL_CLIMB, FlightPhase.CLIMB)
    APPROACH_PHASES = (FlightPhase.DESCENT, FlightPhase.APPROACH, FlightPhase.HOLDING, FlightPhase.CRUISE)

    for aircraft, ac_pilot in zip(aircraft_list, aircraft_pilots_for_controllers):
        phase = aircraft.phase
        airport = determine_nearest_airport(aircraft)

        fc: Optional["FacilityController"] = None

        if phase in GROUND_PHASES:
            fc = controller_lookup.get(airport, {}).get("GC") or controller_lookup.get(airport, {}).get("TWR")
        elif phase in LOCAL_PHASES:
            fc = controller_lookup.get(airport, {}).get("LC") or controller_lookup.get(airport, {}).get("TWR")
        elif phase in DEPARTURE_PHASES:
            fc = tracon_departure
        elif phase in APPROACH_PHASES:
            fc = tracon_approach

        if fc:
            fc.accept_aircraft(ac_pilot)

    # Create event scheduler
    event_scheduler = DemoEventScheduler(
        duration_seconds=duration_seconds,
        start_time=start_time,
    )
    console.print(f"[green]+ Events:[/green] {len(event_scheduler.events)} scheduled")

    # Create validation collector
    validation = ValidationCollector()

    # Create turnaround manager (all airports)
    turnaround_manager = create_demo_turnaround_manager(
        start_time=start_time,
        include_all_airports=True,
    )
    console.print(f"[green]+ Turnarounds:[/green] {turnaround_manager.get_metrics()['active']} active (JFK/EWR/LGA/TEB)")

    # Create arrival scheduler for staggered arrivals
    from atcsim.demo.arrival_scheduler import ArrivalScheduler, ArrivalSchedulerConfig

    arrival_config = ArrivalSchedulerConfig(
        min_spawn_interval=90.0,   # 1.5 minutes between spawns
        max_spawn_interval=180.0,  # 3 minutes between spawns
        max_arrivals=25,           # Max concurrent arrivals
    )
    arrival_scheduler = ArrivalScheduler(config=arrival_config)

    # Add existing callsigns to avoid duplicates
    existing_callsigns = [ac.callsign for ac in aircraft_list]
    arrival_scheduler.add_existing_callsigns(existing_callsigns)

    # Pre-schedule some arrivals to start coming in immediately
    arrival_scheduler.pre_schedule(count=5, start_time=60.0)  # Start after 1 minute

    console.print(f"[green]+ Arrivals:[/green] {len(arrival_scheduler.get_scheduled())} scheduled")

    console.print()
    console.print(f"[bold]MAS Status:[/bold] {engine.agent_count} agents registered")
    console.print()
    console.print("[bold cyan]Starting TUI... Press Ctrl+C to stop[/bold cyan]")
    console.print()

    # Small delay to let user see the setup
    await asyncio.sleep(1.0)

    # =========================================================================
    # RUN TUI
    # =========================================================================

    # Use default radar config (120x34, centered on JFK/LGA/EWR)
    # The default config in tui/config.py has proper bounds for NY TRACON
    radar_config = None  # Will use DEFAULT_RADAR_CONFIG

    # Create TUI - use facility_controllers' inner controllers (they have tracked aircraft)
    # Also pass facility_controllers for simulation manager (phase progression, conflicts)
    tui = ATCSimTUI(
        engine=engine,
        controllers=[fc.controller for fc in facility_controllers],
        facility_controllers=facility_controllers,
        event_scheduler=event_scheduler,
        validation=validation,
        crew_scheduler=crew_scheduler,
        turnaround_manager=turnaround_manager,
        arrival_scheduler=arrival_scheduler,
        radar_config=radar_config,
    )

    # Run with engine control
    await engine.start()

    sim_start_time = engine.sim_time.epoch_seconds
    last_minute = -1

    try:
        await tui.run(
            duration_seconds=duration_seconds,
            start_epoch=sim_start_time,
        )
    except KeyboardInterrupt:
        console.print("\n[yellow]TUI interrupted by user[/yellow]")
    finally:
        await engine.stop()

    # =========================================================================
    # FINAL SUMMARY
    # =========================================================================

    console.print("\n[bold green]TUI Demo Complete![/bold green]")
    console.print()

    stats = engine.get_statistics()
    console.print(f"[bold]Simulation:[/bold]")
    console.print(f"  Duration: {duration_seconds/3600:.0f} hours")
    console.print(f"  Ticks: {stats['tick_count']:,}")
    console.print(f"  Events: {stats['events_processed']:,}")


def parse_args():
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="ATC Simulator - High-fidelity air traffic simulation",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  atcsim                                          # Run default demo
  atcsim --list-scenarios                         # List all scenarios
  atcsim --scenario jfk-hub --duration 4          # JFK hub, 4 hours
  atcsim --scenario n90 --density heavy           # N90 TRACON, heavy traffic
  atcsim --scenario ewr-hub --evening-bank        # EWR evening bank
  atcsim --scenario phl-nyc --include-satellites  # PHL-NYC with satellites
        """
    )

    # Scenario selection
    parser.add_argument(
        '--scenario', '-s',
        type=str,
        help='Scenario to run (use --list-scenarios to see all)',
        choices=[
            'n90', 'jfk-hub', 'ewr-hub', 'lga-shuttle',
            'phl-nyc', 'phl-hub',
            'midwest', 'dtw-hub', 'great-lakes'
        ]
    )

    parser.add_argument(
        '--list-scenarios', '-l',
        action='store_true',
        help='List all available scenarios and exit'
    )

    # Common parameters
    parser.add_argument(
        '--duration',
        type=float,
        help='Scenario duration in hours (default varies by scenario)'
    )

    parser.add_argument(
        '--density',
        type=str,
        choices=['light', 'moderate', 'heavy', 'very-heavy'],
        help='Traffic density level'
    )

    parser.add_argument(
        '--time-scale',
        type=float,
        default=60.0,
        help='Time acceleration multiplier (default: 60x)'
    )

    # Scenario-specific flags
    parser.add_argument(
        '--morning-bank',
        action='store_true',
        help='Use morning bank timing (for hub scenarios)'
    )

    parser.add_argument(
        '--evening-bank',
        action='store_true',
        help='Use evening bank timing (for hub scenarios)'
    )

    parser.add_argument(
        '--include-satellites',
        action='store_true',
        help='Include satellite airports (for N90/PHL scenarios)'
    )

    parser.add_argument(
        '--include-inter-tracon',
        action='store_true',
        help='Include inter-TRACON traffic (for N90 scenario)'
    )

    parser.add_argument(
        '--include-regionals',
        action='store_true',
        help='Include regional flights (for PHL scenarios)'
    )

    parser.add_argument(
        '--include-east-coast',
        action='store_true',
        help='Include east coast connectors (for Midwest scenario)'
    )

    return parser.parse_args()


def list_scenarios():
    """Print all available scenarios."""
    console.print("\n[bold cyan]Available Scenarios:[/bold cyan]\n")

    scenarios = [
        ("n90", "New York TRACON (N90)", "JFK/LGA/EWR/TEB + satellites", "3h", "120"),
        ("jfk-hub", "JFK Delta Hub", "Hub bank operations", "4h", "80"),
        ("ewr-hub", "EWR United Hub", "Hub bank operations", "4h", "70"),
        ("lga-shuttle", "LGA Shuttle", "DCA/BOS shuttles", "2h", "40"),
        ("phl-nyc", "PHL-NYC Corridor", "Inter-TRACON coordination", "2h", "Variable"),
        ("phl-hub", "PHL American Hub", "Hub bank operations", "4h", "Variable"),
        ("midwest", "Midwest Inter-TRACON", "CLE/DTW/PIT/IND/CMH/BUF", "3h", "Variable"),
        ("dtw-hub", "DTW Delta Hub", "Hub bank operations", "4h", "Variable"),
        ("great-lakes", "Great Lakes Corridor", "CLE/DTW/BUF triangle", "2h", "Variable"),
    ]

    table = Table(show_header=True, header_style="bold magenta")
    table.add_column("Code", style="cyan", no_wrap=True)
    table.add_column("Name", style="green")
    table.add_column("Description", style="white")
    table.add_column("Default Duration", justify="right", style="yellow")
    table.add_column("Max Aircraft", justify="right", style="blue")

    for code, name, desc, duration, aircraft in scenarios:
        table.add_row(code, name, desc, duration, aircraft)

    console.print(table)
    console.print("\n[dim]Use: atcsim --scenario <code> [options][/dim]\n")


def run_scenario_from_cli(args):
    """Run a scenario based on CLI arguments."""
    from atcsim.scenario.scenarios import (
        create_n90_scenario,
        create_jfk_hub_scenario,
        create_ewr_hub_scenario,
        create_lga_shuttle_scenario,
        create_phl_nyc_scenario,
        create_phl_hub_scenario,
        create_midwest_scenario,
        create_dtw_hub_scenario,
        create_great_lakes_corridor,
    )
    from atcsim.scenario.definition import TrafficDensity
    from atcsim.scenario.execution import ScenarioExecution

    # Map density strings to enum
    density_map = {
        'light': TrafficDensity.LIGHT,
        'moderate': TrafficDensity.MODERATE,
        'heavy': TrafficDensity.HEAVY,
        'very-heavy': TrafficDensity.VERY_HEAVY,
    }

    # Determine morning/evening bank
    morning_bank = True
    if args.evening_bank:
        morning_bank = False
    elif args.morning_bank:
        morning_bank = True

    # Create scenario based on selection
    scenario = None

    if args.scenario == 'n90':
        kwargs = {}
        if args.duration:
            kwargs['duration_hours'] = args.duration
        if args.density:
            kwargs['density'] = density_map[args.density]
        if args.include_satellites:
            kwargs['include_satellites'] = True
        if args.include_inter_tracon:
            kwargs['include_inter_tracon'] = True
        scenario = create_n90_scenario(**kwargs)

    elif args.scenario == 'jfk-hub':
        kwargs = {'morning_bank': morning_bank}
        if args.duration:
            kwargs['duration_hours'] = args.duration
        scenario = create_jfk_hub_scenario(**kwargs)

    elif args.scenario == 'ewr-hub':
        kwargs = {'morning_bank': morning_bank}
        if args.duration:
            kwargs['duration_hours'] = args.duration
        scenario = create_ewr_hub_scenario(**kwargs)

    elif args.scenario == 'lga-shuttle':
        kwargs = {}
        if args.duration:
            kwargs['duration_hours'] = args.duration
        scenario = create_lga_shuttle_scenario(**kwargs)

    elif args.scenario == 'phl-nyc':
        kwargs = {}
        if args.duration:
            kwargs['duration_hours'] = args.duration
        if args.density:
            kwargs['density'] = density_map[args.density]
        if args.include_regionals:
            kwargs['include_regionals'] = True
        if args.include_satellites:
            kwargs['include_satellites'] = True
        scenario = create_phl_nyc_scenario(**kwargs)

    elif args.scenario == 'phl-hub':
        kwargs = {'morning_bank': morning_bank}
        if args.duration:
            kwargs['duration_hours'] = args.duration
        scenario = create_phl_hub_scenario(**kwargs)

    elif args.scenario == 'midwest':
        kwargs = {}
        if args.duration:
            kwargs['duration_hours'] = args.duration
        if args.density:
            kwargs['density'] = density_map[args.density]
        if args.include_east_coast:
            kwargs['include_east_coast'] = True
        scenario = create_midwest_scenario(**kwargs)

    elif args.scenario == 'dtw-hub':
        kwargs = {'morning_bank': morning_bank}
        if args.duration:
            kwargs['duration_hours'] = args.duration
        scenario = create_dtw_hub_scenario(**kwargs)

    elif args.scenario == 'great-lakes':
        kwargs = {}
        if args.duration:
            kwargs['duration_hours'] = args.duration
        scenario = create_great_lakes_corridor(**kwargs)

    if scenario:
        console.print(f"\n[bold green]Scenario created:[/bold green] {scenario.name}")
        console.print(f"[dim]Duration: {scenario.duration_seconds/3600:.1f} hours[/dim]")
        console.print(f"[dim]Airports: {', '.join(scenario.airports)}[/dim]")
        console.print(f"[dim]Aircraft spawns: {len(scenario.traffic.aircraft_spawns)}[/dim]\n")

        console.print("[yellow]Note: Full scenario execution system is under development.[/yellow]")
        console.print("[yellow]For now, running default demo with similar parameters...[/yellow]\n")

        # Run TUI demo with adjusted parameters based on scenario
        duration_seconds = scenario.duration_seconds
        asyncio.run(run_tui_demo(duration_seconds=duration_seconds, time_scale=args.time_scale))
    else:
        console.print("[red]Error: No scenario selected[/red]")
        return 1

    return 0


def main() -> int:
    """Main entry point."""
    try:
        args = parse_args()

        # List scenarios and exit
        if args.list_scenarios:
            list_scenarios()
            return 0

        # Run specific scenario if requested
        if args.scenario:
            return run_scenario_from_cli(args)

        # Default: Run TUI demo
        console.print("[dim]No scenario specified. Running default demo...[/dim]")
        console.print("[dim]Use --help to see available scenarios[/dim]\n")

        if MAS_DEMO_AVAILABLE:
            asyncio.run(run_tui_demo(duration_seconds=14400.0, time_scale=60.0))
        else:
            asyncio.run(run_expanded_demo(duration_seconds=3600.0, time_scale=60.0))
        return 0

    except KeyboardInterrupt:
        console.print("\n[yellow]Simulation interrupted by user[/yellow]")
        return 1
    except Exception as e:
        console.print(f"\n[red]Error: {e}[/red]")
        logger.exception("Simulation error")
        return 1


if __name__ == "__main__":
    sys.exit(main())
