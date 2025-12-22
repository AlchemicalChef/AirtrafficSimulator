"""
Aircraft factory functions for demo scenarios.

Creates aircraft fleets for various airports in the NY Metro area.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

from atcsim.entities.aircraft import (
    Aircraft,
    AircraftConfiguration,
    AircraftState,
    AircraftCategory,
    FlightPhase,
    Position3D,
    Velocity3D,
)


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

    NOTE: Demo aircraft generation is disabled.
    Use real flight data from OpenSky Network instead:

        from atcsim.data.pipelines import fetch_lga_flights, OpenSkyClient

        # Get live traffic in NY Metro area
        client = OpenSkyClient()
        states = client.get_current_state_vectors(bounds=(40.4, 41.2, -74.5, -73.3))

    Returns:
        Empty list (demo flights disabled)
    """
    # Demo flights disabled - use real data instead
    return []


def _create_expanded_aircraft_legacy() -> list[Aircraft]:
    """
    LEGACY: Create an expanded aircraft fleet for the simulation.

    This function is preserved for reference but not used.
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


# Aircraft type definitions with category and typical weights
AIRCRAFT_TYPES = {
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
DOMESTIC_AIRLINES = ["AAL", "UAL", "DAL", "SWA", "JBU", "ASA", "NKS", "FFT"]
INTERNATIONAL_AIRLINES = ["BAW", "DLH", "AFR", "KLM", "UAE", "SIA", "CPA", "ANA", "JAL", "QFA", "VIR", "IBE"]
REGIONAL_AIRLINES = ["SKW", "RPA", "ENY", "PDT", "AWI"]
CARGO_AIRLINES = ["FDX", "UPS"]
CORPORATE_AIRLINES = ["EJA", "LXJ", "XOJ"]

# Airport reference positions and elevations for fleet generation
AIRPORTS = {
    "KJFK": {"lat": 40.6398, "lon": -73.7789, "elev": 13.0},
    "KEWR": {"lat": 40.6895, "lon": -74.1745, "elev": 18.0},
    "KLGA": {"lat": 40.7769, "lon": -73.8740, "elev": 22.0},
    "KTEB": {"lat": 40.8501, "lon": -74.0608, "elev": 9.0},
    "KHPN": {"lat": 41.0670, "lon": -73.7076, "elev": 439.0},
    "KFRG": {"lat": 40.7288, "lon": -73.4134, "elev": 82.0},
    "KCDW": {"lat": 40.8752, "lon": -74.2814, "elev": 173.0},
}


def _generate_registration(airline: str | None, idx: int) -> str:
    """Generate a realistic N-number or registration."""
    if airline is None:
        return f"N{idx:03d}{'ABCDEFGHJKLMNPQRSTUVWXYZ'[idx % 24]}{random.choice('ABCDEFGHJKLMNPQRSTUVWXYZ')}"
    return f"N{idx:03d}{airline[:2]}"


def _generate_callsign(airline: str | None, idx: int, is_ga: bool = False) -> str:
    """Generate a realistic callsign."""
    if is_ga or airline is None:
        return f"N{random.randint(100, 999)}{random.choice('ABCDEFGHJKLMNPQRSTUVWXYZ')}{random.choice('ABCDEFGHJKLMNPQRSTUVWXYZ')}"
    return f"{airline}{random.randint(100, 9999)}"


def _position_for_phase(apt: dict, phase: FlightPhase, bearing: float = 0) -> tuple:
    """Generate position based on airport and flight phase."""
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


def _create_aircraft_for_airport(
    airport_code: str,
    phases: list[tuple[FlightPhase, int]],
    aircraft_types_list: list[str],
    airline_selector,
    start_idx: int,
    squawk_base: int,
) -> tuple[list[Aircraft], int]:
    """Create aircraft for a specific airport with given phase distribution."""
    aircraft_list = []
    apt = AIRPORTS[airport_code]
    idx = start_idx

    for phase, count in phases:
        for _ in range(count):
            actype = random.choice(aircraft_types_list)
            airline = airline_selector(actype)

            spec = AIRCRAFT_TYPES[actype]
            bearing = random.uniform(0, 360)
            plat, plon, alt, gs, vs = _position_for_phase(apt, phase, bearing)

            # Scale down for small aircraft
            if spec["cat"] == AircraftCategory.SMALL:
                gs = min(gs, 140)
                vs = min(abs(vs), 500) * (-1 if vs < 0 else 1)
                alt = min(alt, 8000)

            aircraft_list.append(Aircraft(
                callsign=_generate_callsign(airline, start_idx + idx, is_ga=(airline is None)),
                aircraft_type=actype,
                category=spec["cat"],
                airline_icao=airline,
                registration=_generate_registration(airline, start_idx + idx),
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

    return aircraft_list, idx


def create_additional_fleet() -> list[Aircraft]:
    """
    Generate additional aircraft distributed across all NY Metro airports.

    NOTE: Demo aircraft generation is disabled.
    Use real flight data from OpenSky Network instead:

        from atcsim.data.pipelines import fetch_lga_flights, OpenSkyClient

        # Get live traffic in NY Metro area
        client = OpenSkyClient()
        states = client.get_current_state_vectors(bounds=(40.4, 41.2, -74.5, -73.3))

    Returns:
        Empty list (demo flights disabled)
    """
    # Demo flights disabled - use real data instead
    return []


def _create_additional_fleet_legacy() -> list[Aircraft]:
    """
    LEGACY: Generate 200 additional aircraft distributed across all NY Metro airports.

    This function is preserved for reference but not used.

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
    random.seed(42)  # Reproducible fleet

    aircraft_list = []
    squawk_base = 10000
    idx = 0

    # ========== KJFK - 50 Aircraft ==========
    jfk_phases = [
        (FlightPhase.PREFLIGHT, 4), (FlightPhase.PUSHBACK, 2), (FlightPhase.TAXI_OUT, 4),
        (FlightPhase.HOLDING_SHORT, 2), (FlightPhase.TAKEOFF_ROLL, 1), (FlightPhase.INITIAL_CLIMB, 3),
        (FlightPhase.CLIMB, 4), (FlightPhase.CRUISE, 8), (FlightPhase.DESCENT, 5),
        (FlightPhase.APPROACH, 6), (FlightPhase.FINAL_APPROACH, 5), (FlightPhase.LANDING_ROLL, 2),
        (FlightPhase.TAXI_IN, 3), (FlightPhase.HOLDING, 1),
    ]
    jfk_types = ["B738", "A320", "B739", "A321", "B77W", "A359", "B789", "B788", "B744", "A388", "B763"]

    def jfk_airline_selector(actype):
        if actype in ["B77W", "A359", "B789", "B788", "B744", "A388"]:
            return random.choice(INTERNATIONAL_AIRLINES)
        elif actype == "B763":
            return random.choice(["DAL", "UAL", "FDX"])
        else:
            return random.choice(DOMESTIC_AIRLINES)

    jfk_aircraft, idx = _create_aircraft_for_airport("KJFK", jfk_phases, jfk_types, jfk_airline_selector, 1000, squawk_base)
    aircraft_list.extend(jfk_aircraft)

    # ========== KEWR - 45 Aircraft ==========
    ewr_phases = [
        (FlightPhase.PREFLIGHT, 4), (FlightPhase.PUSHBACK, 2), (FlightPhase.TAXI_OUT, 4),
        (FlightPhase.HOLDING_SHORT, 2), (FlightPhase.INITIAL_CLIMB, 3),
        (FlightPhase.CLIMB, 4), (FlightPhase.CRUISE, 7), (FlightPhase.DESCENT, 5),
        (FlightPhase.APPROACH, 5), (FlightPhase.FINAL_APPROACH, 4), (FlightPhase.LANDING_ROLL, 2),
        (FlightPhase.TAXI_IN, 3),
    ]
    ewr_types = ["B738", "A320", "B739", "A321", "E175", "B77W", "A359", "B789", "B763"]

    def ewr_airline_selector(actype):
        if actype in ["B77W", "A359", "B789"]:
            return random.choice(["UAL"] * 5 + INTERNATIONAL_AIRLINES)  # United hub
        else:
            return random.choice(["UAL"] * 3 + DOMESTIC_AIRLINES)  # United heavy

    ewr_aircraft, idx = _create_aircraft_for_airport("KEWR", ewr_phases, ewr_types, ewr_airline_selector, 2000, squawk_base)
    aircraft_list.extend(ewr_aircraft)

    # ========== KLGA - 35 Aircraft (Narrowbodies only - Perimeter Rule) ==========
    lga_phases = [
        (FlightPhase.PREFLIGHT, 3), (FlightPhase.PUSHBACK, 2), (FlightPhase.TAXI_OUT, 3),
        (FlightPhase.HOLDING_SHORT, 2), (FlightPhase.INITIAL_CLIMB, 3),
        (FlightPhase.CLIMB, 4), (FlightPhase.CRUISE, 4), (FlightPhase.DESCENT, 4),
        (FlightPhase.APPROACH, 4), (FlightPhase.FINAL_APPROACH, 3), (FlightPhase.LANDING_ROLL, 1),
        (FlightPhase.TAXI_IN, 2),
    ]
    lga_types = ["B738", "A320", "B739", "A321", "E175", "CRJ9", "E190"]  # No widebodies!

    def lga_airline_selector(actype):
        if actype in ["E175", "CRJ9"]:
            return random.choice(REGIONAL_AIRLINES)
        else:
            return random.choice(["DAL"] * 4 + ["AAL"] * 3 + DOMESTIC_AIRLINES)  # Delta hub

    lga_aircraft, idx = _create_aircraft_for_airport("KLGA", lga_phases, lga_types, lga_airline_selector, 3000, squawk_base)
    aircraft_list.extend(lga_aircraft)

    # ========== KTEB - 25 Aircraft (Corporate/Business Aviation) ==========
    teb_phases = [
        (FlightPhase.PREFLIGHT, 3), (FlightPhase.TAXI_OUT, 3),
        (FlightPhase.INITIAL_CLIMB, 2), (FlightPhase.CLIMB, 4),
        (FlightPhase.CRUISE, 4), (FlightPhase.DESCENT, 3),
        (FlightPhase.APPROACH, 3), (FlightPhase.FINAL_APPROACH, 2),
        (FlightPhase.TAXI_IN, 1),
    ]
    teb_types = ["GLF5", "GLF6", "GLF7", "C750", "CL35", "CL30", "E55P", "E545", "C56X"]

    def teb_airline_selector(_actype):
        return random.choice([None] * 5 + CORPORATE_AIRLINES)  # Mostly private

    teb_aircraft, idx = _create_aircraft_for_airport("KTEB", teb_phases, teb_types, teb_airline_selector, 4000, squawk_base)
    aircraft_list.extend(teb_aircraft)

    # ========== KHPN - 20 Aircraft (Corporate + Regional) ==========
    hpn_phases = [
        (FlightPhase.PREFLIGHT, 2), (FlightPhase.TAXI_OUT, 2),
        (FlightPhase.INITIAL_CLIMB, 2), (FlightPhase.CLIMB, 3),
        (FlightPhase.CRUISE, 3), (FlightPhase.DESCENT, 2),
        (FlightPhase.APPROACH, 3), (FlightPhase.FINAL_APPROACH, 2),
        (FlightPhase.TAXI_IN, 1),
    ]
    hpn_types = ["GLF5", "CL35", "C750", "E55P", "E175", "E190", "C56X"]

    def hpn_airline_selector(actype):
        if actype in ["E175", "E190"]:
            return random.choice(["JBU", "ENY", "RPA"])
        else:
            return random.choice([None] * 4 + CORPORATE_AIRLINES)

    hpn_aircraft, idx = _create_aircraft_for_airport("KHPN", hpn_phases, hpn_types, hpn_airline_selector, 5000, squawk_base)
    aircraft_list.extend(hpn_aircraft)

    # ========== KFRG - 15 Aircraft (GA + Training) ==========
    frg_phases = [
        (FlightPhase.PREFLIGHT, 2), (FlightPhase.TAXI_OUT, 2),
        (FlightPhase.INITIAL_CLIMB, 2), (FlightPhase.CLIMB, 2),
        (FlightPhase.CRUISE, 2), (FlightPhase.DESCENT, 1),
        (FlightPhase.APPROACH, 2), (FlightPhase.FINAL_APPROACH, 1),
        (FlightPhase.TAXI_IN, 1),
    ]
    frg_types = ["C172", "C182", "PA28", "SR22", "BE36", "C56X", "PC12"]

    def frg_airline_selector(_actype):
        return None  # All GA

    frg_aircraft, idx = _create_aircraft_for_airport("KFRG", frg_phases, frg_types, frg_airline_selector, 6000, squawk_base)
    aircraft_list.extend(frg_aircraft)

    # ========== KCDW - 10 Aircraft (Small GA) ==========
    cdw_phases = [
        (FlightPhase.PREFLIGHT, 1), (FlightPhase.TAXI_OUT, 2),
        (FlightPhase.INITIAL_CLIMB, 1), (FlightPhase.CLIMB, 2),
        (FlightPhase.APPROACH, 2), (FlightPhase.FINAL_APPROACH, 1),
        (FlightPhase.TAXI_IN, 1),
    ]
    cdw_types = ["C172", "C182", "PA28", "PA34", "BE36", "SR22"]

    def cdw_airline_selector(_actype):
        return None  # All GA

    cdw_aircraft, _ = _create_aircraft_for_airport("KCDW", cdw_phases, cdw_types, cdw_airline_selector, 7000, squawk_base)
    aircraft_list.extend(cdw_aircraft)

    return aircraft_list
