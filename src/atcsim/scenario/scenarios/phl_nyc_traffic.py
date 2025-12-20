"""
Philadelphia-New York Inter-TRACON Traffic Scenario.

Defines realistic traffic patterns between PHL TRACON and N90 (NY TRACON)
with accurate flight numbers, routes, and airline distributions.

Traffic flows:
- PHL ↔ JFK/LGA/EWR shuttles and connecting flights
- American Airlines hub operations at PHL
- Regional/commuter traffic via American Eagle
- Domestic routes from major hubs

Handoff coordination via:
- JIIMS: Primary PHL→N90 northbound handoff
- MAZIE: Primary N90→PHL southbound handoff
- PENNS: Alternate bidirectional coordination
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from atcsim.scenario.definition import (
    ScenarioDefinition,
    TrafficDefinition,
    TrafficPattern,
    TrafficDensity,
    TrafficType,
    AircraftMix,
    WeatherConditions,
    AircraftSpawnDefinition,
)


# =============================================================================
# Flight Data: PHL ↔ NYC Inter-TRACON Routes
# =============================================================================

@dataclass
class FlightDefinition:
    """A flight definition for scenario building."""
    callsign: str
    aircraft_type: str
    departure: str
    destination: str
    airline_icao: str
    cruise_altitude: int
    sid: Optional[str] = None
    star: Optional[str] = None


# PHL ↔ NYC Shuttle/Hub Connection Flights
PHL_NYC_FLIGHTS: list[FlightDefinition] = [
    # American Airlines PHL → NYC
    FlightDefinition("AAL1234", "A321", "KPHL", "KJFK", "AAL", 18000, "JIIMS4_DEP", "LENDY6"),
    FlightDefinition("AAL567", "A320", "KPHL", "KLGA", "AAL", 15000, "JIIMS4_DEP", "TNNIS4"),
    FlightDefinition("AAL890", "A321", "KPHL", "KEWR", "AAL", 16000, "JIIMS4_DEP", "STAR1"),
    FlightDefinition("AAL2345", "A319", "KPHL", "KJFK", "AAL", 17000, "JIIMS4_DEP", "LENDY6"),
    FlightDefinition("AAL3456", "A321", "KPHL", "KLGA", "AAL", 14000, "JIIMS4_DEP", "TNNIS4"),

    # American Airlines NYC → PHL
    FlightDefinition("AAL1111", "A321", "KJFK", "KPHL", "AAL", 17000, None, "SLATT6"),
    FlightDefinition("AAL2222", "A320", "KLGA", "KPHL", "AAL", 15000, None, "JIIMS4"),
    FlightDefinition("AAL3333", "A319", "KEWR", "KPHL", "AAL", 16000, None, "JIIMS4"),

    # Delta NYC Connections
    FlightDefinition("DAL456", "B738", "KJFK", "KPHL", "DAL", 18000, None, "SLATT6"),
    FlightDefinition("DAL789", "A320", "KPHL", "KJFK", "DAL", 17000, "JIIMS4_DEP", "LENDY6"),
    FlightDefinition("DAL123", "B739", "KLGA", "KPHL", "DAL", 15000, None, "JIIMS4"),

    # United EWR Connections
    FlightDefinition("UAL234", "B738", "KEWR", "KPHL", "UAL", 16000, None, "JIIMS4"),
    FlightDefinition("UAL567", "B739", "KPHL", "KEWR", "UAL", 16000, "JIIMS4_DEP", None),

    # JetBlue
    FlightDefinition("JBU123", "A320", "KJFK", "KPHL", "JBU", 17000, None, "SLATT6"),
    FlightDefinition("JBU456", "A321", "KPHL", "KJFK", "JBU", 18000, "JIIMS4_DEP", "LENDY6"),
]

# PHL Domestic Hub Routes (American Airlines dominant)
PHL_DOMESTIC_FLIGHTS: list[FlightDefinition] = [
    # American Airlines Hub Routes - Major Hubs
    FlightDefinition("AAL1001", "A321", "KPHL", "KATL", "AAL", 35000, "SPUDS7_DEP", None),
    FlightDefinition("AAL1245", "B738", "KPHL", "KDFW", "AAL", 37000, "BOJID4_DEP", None),
    FlightDefinition("AAL1589", "A321", "KPHL", "KMIA", "AAL", 36000, "SPUDS7_DEP", None),
    FlightDefinition("AAL2034", "A320", "KPHL", "KORD", "AAL", 35000, "BOJID4_DEP", None),
    FlightDefinition("AAL2567", "B789", "KPHL", "KLAX", "AAL", 39000, "BOJID4_DEP", None),
    FlightDefinition("AAL3012", "A321", "KPHL", "KPHX", "AAL", 38000, "BOJID4_DEP", None),
    FlightDefinition("AAL3456", "A319", "KPHL", "KCLT", "AAL", 33000, "SPUDS7_DEP", None),
    FlightDefinition("AAL4567", "B738", "KPHL", "KDCA", "AAL", 15000, "PHILA4", None),
    FlightDefinition("AAL5678", "A320", "KPHL", "KBOS", "AAL", 25000, "JIIMS4_DEP", None),

    # American Airlines Inbound from Major Hubs
    FlightDefinition("AAL6001", "A321", "KATL", "KPHL", "AAL", 35000, None, "PAATS4"),
    FlightDefinition("AAL6245", "B738", "KDFW", "KPHL", "AAL", 37000, None, "BUNTS3"),
    FlightDefinition("AAL6589", "A321", "KMIA", "KPHL", "AAL", 36000, None, "PAATS4"),
    FlightDefinition("AAL6034", "A320", "KORD", "KPHL", "AAL", 35000, None, "BUNTS3"),
    FlightDefinition("AAL6567", "B789", "KLAX", "KPHL", "AAL", 39000, None, "BUNTS3"),
    FlightDefinition("AAL6012", "A321", "KPHX", "KPHL", "AAL", 38000, None, "BUNTS3"),
    FlightDefinition("AAL6456", "A319", "KCLT", "KPHL", "AAL", 33000, None, "PAATS4"),

    # Frontier Airlines (PHL Focus City)
    FlightDefinition("FFT234", "A320", "KPHL", "KDEN", "FFT", 37000, "BOJID4_DEP", None),
    FlightDefinition("FFT567", "A321", "KPHL", "KMCO", "FFT", 35000, "SPUDS7_DEP", None),
    FlightDefinition("FFT890", "A320", "KPHL", "KLAS", "FFT", 38000, "BOJID4_DEP", None),
    FlightDefinition("FFT345", "A321", "KDEN", "KPHL", "FFT", 37000, None, "BUNTS3"),
    FlightDefinition("FFT678", "A320", "KMCO", "KPHL", "FFT", 35000, None, "PAATS4"),

    # Southwest Airlines
    FlightDefinition("SWA123", "B738", "KPHL", "KMDW", "SWA", 35000, "BOJID4_DEP", None),
    FlightDefinition("SWA456", "B738", "KPHL", "KBWI", "SWA", 18000, "PHILA4", None),
    FlightDefinition("SWA789", "B738", "KMDW", "KPHL", "SWA", 35000, None, "BUNTS3"),

    # Spirit Airlines
    FlightDefinition("NKS234", "A320", "KPHL", "KFLL", "NKS", 36000, "SPUDS7_DEP", None),
    FlightDefinition("NKS567", "A321", "KPHL", "KDTW", "NKS", 33000, "BOJID4_DEP", None),
    FlightDefinition("NKS890", "A320", "KFLL", "KPHL", "NKS", 36000, None, "PAATS4"),

    # Delta Connections
    FlightDefinition("DAL234", "B738", "KPHL", "KATL", "DAL", 35000, "SPUDS7_DEP", None),
    FlightDefinition("DAL567", "A320", "KATL", "KPHL", "DAL", 35000, None, "PAATS4"),
    FlightDefinition("DAL890", "B739", "KPHL", "KDTW", "DAL", 33000, "BOJID4_DEP", None),

    # United Connections
    FlightDefinition("UAL345", "B738", "KPHL", "KORD", "UAL", 35000, "BOJID4_DEP", None),
    FlightDefinition("UAL678", "B739", "KORD", "KPHL", "UAL", 35000, None, "BUNTS3"),
    FlightDefinition("UAL901", "B738", "KPHL", "KDEN", "UAL", 37000, "BOJID4_DEP", None),
]

# American Eagle Regional Flights
REGIONAL_FLIGHTS: list[FlightDefinition] = [
    # Envoy Air (American Eagle)
    FlightDefinition("ENY3456", "E175", "KPHL", "KBOS", "ENY", 28000, "JIIMS4_DEP", None),
    FlightDefinition("ENY3789", "E175", "KPHL", "KDCA", "ENY", 15000, "PHILA4", None),
    FlightDefinition("ENY4012", "CRJ7", "KPHL", "KPVD", "ENY", 24000, "JIIMS4_DEP", None),
    FlightDefinition("ENY4345", "E175", "KBOS", "KPHL", "ENY", 28000, None, "SLATT6"),
    FlightDefinition("ENY4678", "E175", "KDCA", "KPHL", "ENY", 15000, None, "PAATS4"),

    # Republic Airways (American Eagle)
    FlightDefinition("RPA4567", "E175", "KPHL", "KORD", "RPA", 33000, "BOJID4_DEP", None),
    FlightDefinition("RPA4890", "E175", "KPHL", "KCLT", "RPA", 31000, "SPUDS7_DEP", None),
    FlightDefinition("RPA5123", "E175", "KORD", "KPHL", "RPA", 33000, None, "BUNTS3"),
    FlightDefinition("RPA5456", "E175", "KCLT", "KPHL", "RPA", 31000, None, "PAATS4"),

    # Piedmont Airlines (American Eagle)
    FlightDefinition("PDT5678", "E145", "KPHL", "KPIT", "PDT", 27000, "BOJID4_DEP", None),
    FlightDefinition("PDT5901", "DH8D", "KPHL", "KBUF", "PDT", 22000, "BOJID4_DEP", None),
    FlightDefinition("PDT6234", "E145", "KPHL", "KSYR", "PDT", 25000, "JIIMS4_DEP", None),
    FlightDefinition("PDT6567", "E145", "KPIT", "KPHL", "PDT", 27000, None, "BUNTS3"),
    FlightDefinition("PDT6890", "DH8D", "KBUF", "KPHL", "PDT", 22000, None, "BUNTS3"),
]

# Satellite Airport Traffic (PNE, TTN, ILG)
SATELLITE_FLIGHTS: list[FlightDefinition] = [
    # KPNE (Northeast Philadelphia) - GA/Charter
    FlightDefinition("N12345", "C172", "KPNE", "KACY", "N/A", 5500, None, None),
    FlightDefinition("N23456", "C182", "KACY", "KPNE", "N/A", 6500, None, None),
    FlightDefinition("N34567", "PA28", "KPNE", "KVKX", "N/A", 4500, None, None),

    # KTTN (Trenton Mercer)
    FlightDefinition("FFT111", "A320", "KTTN", "KMCO", "FFT", 35000, None, None),
    FlightDefinition("FFT222", "A320", "KMCO", "KTTN", "FFT", 35000, None, None),

    # KILG (Wilmington) - Delaware ANG and GA
    FlightDefinition("N45678", "C560", "KILG", "KTEB", "N/A", 28000, None, None),
    FlightDefinition("N56789", "C560", "KTEB", "KILG", "N/A", 28000, None, None),
    FlightDefinition("RCH123", "C17", "KILG", "KDOV", "RCH", 25000, None, None),
]


# =============================================================================
# Scenario Factory Functions
# =============================================================================

def create_phl_nyc_scenario(
    duration_hours: float = 2.0,
    density: TrafficDensity = TrafficDensity.MODERATE,
    include_regionals: bool = True,
    include_satellites: bool = False,
) -> ScenarioDefinition:
    """
    Create a PHL-NYC inter-TRACON scenario.

    Simulates traffic flow between Philadelphia TRACON and New York TRACON
    with realistic handoff coordination via JIIMS/MAZIE/PENNS fixes.

    Args:
        duration_hours: Scenario duration in hours
        density: Traffic density level
        include_regionals: Include American Eagle regional flights
        include_satellites: Include KPNE/KTTN/KILG satellite traffic

    Returns:
        Complete scenario definition ready for execution
    """
    duration_seconds = duration_hours * 3600.0

    # Build flight list
    all_flights = list(PHL_NYC_FLIGHTS)
    if include_regionals:
        all_flights.extend(REGIONAL_FLIGHTS)
    if include_satellites:
        all_flights.extend(SATELLITE_FLIGHTS)

    # Create spawn definitions with staggered times
    spawns = []
    spawn_interval = duration_seconds / len(all_flights)

    for i, flight in enumerate(all_flights):
        spawn = AircraftSpawnDefinition(
            callsign=flight.callsign,
            aircraft_type=flight.aircraft_type,
            airline_icao=flight.airline_icao,
            departure_airport=flight.departure,
            destination_airport=flight.destination,
            cruise_altitude=flight.cruise_altitude,
            sid=flight.sid,
            star=flight.star,
            spawn_time=i * spawn_interval,
            # Spawn arriving traffic airborne
            spawn_airborne=flight.destination == "KPHL",
            initial_altitude=flight.cruise_altitude if flight.destination == "KPHL" else None,
        )
        spawns.append(spawn)

    # Create traffic definition
    traffic = TrafficDefinition(
        aircraft_spawns=spawns,
        max_concurrent_aircraft=50,
        min_spawn_interval=60.0,
    )

    # Weather - typical VFR day
    weather = WeatherConditions(
        wind_direction=270,  # Westerly for 27L/R config
        wind_speed=12,
        visibility_sm=10.0,
        ceiling_ft=25000,
        sky_condition="FEW",
        temperature_c=18,
        dewpoint_c=10,
    )

    scenario = ScenarioDefinition(
        name="PHL-NYC Inter-TRACON Traffic",
        description=(
            "Realistic traffic between Philadelphia TRACON and New York TRACON. "
            "Includes American Airlines hub operations, inter-city shuttles, "
            "and regional connections. Handoffs via JIIMS, MAZIE, and PENNS."
        ),
        author="ATC Simulator",
        airports=["KPHL", "KJFK", "KLGA", "KEWR", "KPNE", "KTTN", "KILG"],
        center_lat=40.0,  # Between PHL and NYC
        center_lon=-74.5,
        radius_nm=100.0,
        duration_seconds=duration_seconds,
        traffic=traffic,
        weather=weather,
        tags=["inter-tracon", "phl", "nyc", "hub-ops", "handoffs"],
    )

    return scenario


def create_phl_hub_scenario(
    duration_hours: float = 4.0,
    morning_bank: bool = True,
) -> ScenarioDefinition:
    """
    Create a PHL American Airlines hub operations scenario.

    Simulates a typical hub bank with arrivals followed by departures,
    representing American Airlines' connecting hub at Philadelphia.

    Args:
        duration_hours: Scenario duration in hours
        morning_bank: If True, simulate morning arrival wave; else evening

    Returns:
        Complete scenario definition for hub operations
    """
    duration_seconds = duration_hours * 3600.0

    # Combine all PHL-based flights
    hub_flights = [f for f in PHL_DOMESTIC_FLIGHTS if "AAL" in f.callsign]
    hub_flights.extend(REGIONAL_FLIGHTS)

    # Separate arrivals and departures
    arrivals = [f for f in hub_flights if f.destination == "KPHL"]
    departures = [f for f in hub_flights if f.departure == "KPHL"]

    spawns = []

    if morning_bank:
        # Morning bank: arrivals first half, departures second half
        arrival_window = duration_seconds * 0.4  # First 40%
        departure_start = duration_seconds * 0.45  # Start at 45%
        departure_window = duration_seconds * 0.4  # 40% duration
    else:
        # Evening: departures first, arrivals later
        departure_start = 0
        departure_window = duration_seconds * 0.4
        arrival_window = duration_seconds * 0.4

    # Schedule arrivals
    if arrivals:
        arr_interval = arrival_window / len(arrivals)
        for i, flight in enumerate(arrivals):
            spawn = AircraftSpawnDefinition(
                callsign=flight.callsign,
                aircraft_type=flight.aircraft_type,
                airline_icao=flight.airline_icao,
                departure_airport=flight.departure,
                destination_airport=flight.destination,
                cruise_altitude=flight.cruise_altitude,
                star=flight.star,
                spawn_time=i * arr_interval,
                spawn_airborne=True,
                initial_altitude=flight.cruise_altitude,
            )
            spawns.append(spawn)

    # Schedule departures
    if departures:
        dep_interval = departure_window / len(departures)
        for i, flight in enumerate(departures):
            spawn = AircraftSpawnDefinition(
                callsign=flight.callsign,
                aircraft_type=flight.aircraft_type,
                airline_icao=flight.airline_icao,
                departure_airport=flight.departure,
                destination_airport=flight.destination,
                cruise_altitude=flight.cruise_altitude,
                sid=flight.sid,
                spawn_time=departure_start + (i * dep_interval),
                spawn_airborne=False,
            )
            spawns.append(spawn)

    traffic = TrafficDefinition(
        aircraft_spawns=spawns,
        max_concurrent_aircraft=75,
        min_spawn_interval=45.0,
    )

    # Add traffic patterns for additional background traffic
    traffic.add_pattern(TrafficPattern(
        traffic_type=TrafficType.BALANCED,
        start_time=0,
        end_time=duration_seconds,
        density=TrafficDensity.MODERATE,
        aircraft_mix=AircraftMix.DOMESTIC,
        airports=["KPHL"],
    ))

    weather = WeatherConditions(
        wind_direction=270,
        wind_speed=10,
        visibility_sm=10.0,
        ceiling_ft=20000,
        sky_condition="SCT",
        temperature_c=20 if morning_bank else 22,
        dewpoint_c=12,
    )

    bank_type = "Morning" if morning_bank else "Evening"

    scenario = ScenarioDefinition(
        name=f"PHL Hub Operations - {bank_type} Bank",
        description=(
            f"American Airlines hub operations at Philadelphia International. "
            f"Simulates a typical {bank_type.lower()} connecting bank with "
            f"coordinated arrivals and departures. Includes regional feed "
            f"from American Eagle partners (Envoy, Republic, Piedmont)."
        ),
        author="ATC Simulator",
        airports=["KPHL", "KPNE", "KTTN", "KILG"],
        center_lat=39.8719,  # KPHL
        center_lon=-75.2411,
        radius_nm=60.0,
        duration_seconds=duration_seconds,
        traffic=traffic,
        weather=weather,
        tags=["hub-ops", "phl", "american", "bank", bank_type.lower()],
    )

    return scenario


def create_phl_satellite_scenario(
    duration_hours: float = 2.0,
) -> ScenarioDefinition:
    """
    Create a scenario focused on PHL satellite airport operations.

    Includes traffic at KPNE, KTTN, KILG and GA airports in the
    Philadelphia TRACON area.

    Args:
        duration_hours: Scenario duration

    Returns:
        Scenario focusing on satellite airport traffic
    """
    duration_seconds = duration_hours * 3600.0

    spawns = []
    all_flights = list(SATELLITE_FLIGHTS)

    spawn_interval = duration_seconds / max(len(all_flights), 1)
    for i, flight in enumerate(all_flights):
        spawn = AircraftSpawnDefinition(
            callsign=flight.callsign,
            aircraft_type=flight.aircraft_type,
            airline_icao=flight.airline_icao if flight.airline_icao != "N/A" else None,
            departure_airport=flight.departure,
            destination_airport=flight.destination,
            cruise_altitude=flight.cruise_altitude,
            spawn_time=i * spawn_interval,
            spawn_airborne=flight.departure not in ["KPNE", "KTTN", "KILG", "KLOM", "KPTW"],
        )
        spawns.append(spawn)

    # Add GA traffic pattern
    traffic = TrafficDefinition(
        aircraft_spawns=spawns,
        max_concurrent_aircraft=25,
    )

    traffic.add_pattern(TrafficPattern(
        traffic_type=TrafficType.BALANCED,
        start_time=0,
        end_time=duration_seconds,
        density=TrafficDensity.LIGHT,
        aircraft_mix=AircraftMix.GENERAL_AVIATION,
        airports=["KPNE", "KLOM", "KPTW", "KOQN", "KDYL"],
    ))

    weather = WeatherConditions(
        wind_direction=220,
        wind_speed=8,
        visibility_sm=10.0,
        sky_condition="CLR",
        temperature_c=22,
    )

    scenario = ScenarioDefinition(
        name="PHL Satellite Airport Operations",
        description=(
            "Traffic at Philadelphia area satellite airports including "
            "Northeast Philadelphia (KPNE), Trenton Mercer (KTTN), "
            "Wilmington (KILG), and GA fields. Mix of charter, regional, "
            "and general aviation traffic."
        ),
        author="ATC Simulator",
        airports=["KPNE", "KTTN", "KILG", "KLOM", "KPTW", "KOQN", "KMQS", "KDYL"],
        center_lat=40.0,
        center_lon=-75.2,
        radius_nm=40.0,
        duration_seconds=duration_seconds,
        traffic=traffic,
        weather=weather,
        tags=["satellite", "ga", "regional", "phl-area"],
    )

    return scenario
