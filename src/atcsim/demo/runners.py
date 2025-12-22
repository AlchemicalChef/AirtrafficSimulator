"""
Demo runner helper functions.

Contains helper functions for creating demo aircraft and support utilities.
The main run_* functions remain in main.py due to their complex dependencies.
"""

from __future__ import annotations

from atcsim.entities.aircraft import (
    Aircraft,
    AircraftState,
    AircraftCategory,
    FlightPhase,
    Position3D,
    Velocity3D,
)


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
