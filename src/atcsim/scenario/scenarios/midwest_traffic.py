"""
Midwest Inter-TRACON Traffic Scenario.

Defines realistic traffic patterns between Midwest TRACONs (CLE, D21, PIT, IND, CMH, BUF)
with connections to East Coast (PHL, N90) and accurate flight numbers, routes, and airlines.

Traffic flows:
- CLE ↔ DTW shuttle traffic (Detroit-Cleveland corridor)
- PIT ↔ PHL inter-TRACON connections
- Regional hub operations (CMH, IND)
- Buffalo ↔ NYC connections
- Major airline hub feeds (DTW-Delta, CLE-United)

Coordination fixes:
- ZAAPA, MOONY: PIT ↔ CLE
- KEESR, STUBY: PIT ↔ PHL
- PISTN, HARWL: CLE ↔ D21
- SLINE, FRAKL: D21 ↔ IND
- DUNKS, RAYNR: CLE ↔ BUF
- STENT, LENDY: BUF ↔ N90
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
# Flight Data Classes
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


# =============================================================================
# Detroit (DTW) - Delta Hub Traffic
# =============================================================================

DTW_HUB_FLIGHTS: list[FlightDefinition] = [
    # Delta Hub Operations - Outbound
    FlightDefinition("DAL1234", "A320", "KDTW", "KATL", "DAL", 35000, "PISTN4", None),
    FlightDefinition("DAL2345", "B739", "KDTW", "KJFK", "DAL", 33000, "HARWL3", "LENDY6"),
    FlightDefinition("DAL3456", "A321", "KDTW", "KLAX", "DAL", 39000, "SLINE5", None),
    FlightDefinition("DAL4567", "B738", "KDTW", "KMSP", "DAL", 35000, "PISTN4", None),
    FlightDefinition("DAL5678", "A319", "KDTW", "KBOS", "DAL", 33000, "HARWL3", None),
    FlightDefinition("DAL6789", "B739", "KDTW", "KMIA", "DAL", 37000, "SLINE5", None),
    FlightDefinition("DAL7890", "A320", "KDTW", "KORD", "DAL", 29000, "PISTN4", None),
    FlightDefinition("DAL8901", "B752", "KDTW", "KLGA", "DAL", 31000, "HARWL3", "TNNIS4"),

    # Delta Hub Operations - Inbound
    FlightDefinition("DAL1111", "A320", "KATL", "KDTW", "DAL", 35000, None, "CLVLN4"),
    FlightDefinition("DAL2222", "B739", "KJFK", "KDTW", "DAL", 33000, None, "CLVLN4"),
    FlightDefinition("DAL3333", "A321", "KLAX", "KDTW", "DAL", 39000, None, "SLINE4"),
    FlightDefinition("DAL4444", "B738", "KMSP", "KDTW", "DAL", 35000, None, "CLVLN4"),
    FlightDefinition("DAL5555", "A319", "KBOS", "KDTW", "DAL", 33000, None, "HARWL4"),
    FlightDefinition("DAL6666", "B739", "KMIA", "KDTW", "DAL", 37000, None, "SLINE4"),

    # Spirit Airlines (DTW Focus City)
    FlightDefinition("NKS123", "A320", "KDTW", "KFLL", "NKS", 36000, "SLINE5", None),
    FlightDefinition("NKS234", "A321", "KDTW", "KLAS", "NKS", 38000, "PISTN4", None),
    FlightDefinition("NKS345", "A320", "KFLL", "KDTW", "NKS", 36000, None, "SLINE4"),
    FlightDefinition("NKS456", "A321", "KLAS", "KDTW", "NKS", 38000, None, "CLVLN4"),

    # Southwest Airlines
    FlightDefinition("SWA567", "B738", "KDTW", "KMDW", "SWA", 29000, "PISTN4", None),
    FlightDefinition("SWA678", "B738", "KMDW", "KDTW", "SWA", 29000, None, "CLVLN4"),
    FlightDefinition("SWA789", "B738", "KDTW", "KBWI", "SWA", 31000, "HARWL3", None),
]


# =============================================================================
# Cleveland (CLE) - United Hub Traffic
# =============================================================================

CLE_HUB_FLIGHTS: list[FlightDefinition] = [
    # United Airlines CLE Operations
    FlightDefinition("UAL1234", "B738", "KCLE", "KORD", "UAL", 31000, "ZAAPA4", None),
    FlightDefinition("UAL2345", "A320", "KCLE", "KDEN", "UAL", 37000, "ZAAPA4", None),
    FlightDefinition("UAL3456", "B739", "KCLE", "KIAH", "UAL", 35000, "MOONY5", None),
    FlightDefinition("UAL4567", "A319", "KCLE", "KEWR", "UAL", 27000, "DUNKS3", None),
    FlightDefinition("UAL5678", "B738", "KORD", "KCLE", "UAL", 31000, None, "BRWNZ4"),
    FlightDefinition("UAL6789", "A320", "KDEN", "KCLE", "UAL", 37000, None, "ZAAPA4"),
    FlightDefinition("UAL7890", "B739", "KIAH", "KCLE", "UAL", 35000, None, "MOONY4"),

    # American Airlines
    FlightDefinition("AAL123", "A321", "KCLE", "KPHL", "AAL", 25000, "ZAAPA4", "BUNTS3"),
    FlightDefinition("AAL234", "A320", "KCLE", "KDFW", "AAL", 37000, "MOONY5", None),
    FlightDefinition("AAL345", "A321", "KPHL", "KCLE", "AAL", 25000, None, "BRWNZ4"),
    FlightDefinition("AAL456", "A320", "KDFW", "KCLE", "AAL", 37000, None, "MOONY4"),

    # Frontier Airlines
    FlightDefinition("FFT567", "A320", "KCLE", "KDEN", "FFT", 37000, "ZAAPA4", None),
    FlightDefinition("FFT678", "A321", "KCLE", "KMCO", "FFT", 35000, "MOONY5", None),
    FlightDefinition("FFT789", "A320", "KDEN", "KCLE", "FFT", 37000, None, "ZAAPA4"),
    FlightDefinition("FFT890", "A321", "KMCO", "KCLE", "FFT", 35000, None, "MOONY4"),

    # Spirit Airlines
    FlightDefinition("NKS567", "A320", "KCLE", "KFLL", "NKS", 36000, "MOONY5", None),
    FlightDefinition("NKS678", "A320", "KFLL", "KCLE", "NKS", 36000, None, "MOONY4"),
]


# =============================================================================
# Pittsburgh (PIT) - Regional Operations
# =============================================================================

PIT_FLIGHTS: list[FlightDefinition] = [
    # American Airlines
    FlightDefinition("AAL567", "A321", "KPIT", "KPHL", "AAL", 21000, "CLSTN4", "SLATT6"),
    FlightDefinition("AAL678", "A320", "KPIT", "KDFW", "AAL", 37000, "CLSTN4", None),
    FlightDefinition("AAL789", "A321", "KPHL", "KPIT", "AAL", 21000, None, "STBRY4"),
    FlightDefinition("AAL890", "A319", "KPIT", "KCLT", "AAL", 33000, "CLSTN4", None),

    # Southwest Airlines (Strong PIT presence)
    FlightDefinition("SWA123", "B738", "KPIT", "KMDW", "SWA", 29000, "ZAAPA4", None),
    FlightDefinition("SWA234", "B738", "KPIT", "KBWI", "SWA", 25000, "CLSTN4", None),
    FlightDefinition("SWA345", "B738", "KPIT", "KDEN", "SWA", 37000, "ZAAPA4", None),
    FlightDefinition("SWA456", "B738", "KMDW", "KPIT", "SWA", 29000, None, "STBRY4"),
    FlightDefinition("SWA567", "B738", "KBWI", "KPIT", "SWA", 25000, None, "CLSTN4"),
    FlightDefinition("SWA678", "B738", "KDEN", "KPIT", "SWA", 37000, None, "ZAAPA4"),

    # Delta Connections
    FlightDefinition("DAL901", "B738", "KPIT", "KATL", "DAL", 35000, "CLSTN4", None),
    FlightDefinition("DAL012", "B739", "KATL", "KPIT", "DAL", 35000, None, "STBRY4"),
    FlightDefinition("DAL234", "A320", "KPIT", "KDTW", "DAL", 25000, "ZAAPA4", "CLVLN4"),

    # United Connections
    FlightDefinition("UAL901", "B738", "KPIT", "KEWR", "UAL", 23000, "CLSTN4", None),
    FlightDefinition("UAL012", "B739", "KEWR", "KPIT", "UAL", 23000, None, "STBRY4"),
    FlightDefinition("UAL234", "A319", "KPIT", "KORD", "UAL", 31000, "ZAAPA4", None),

    # Spirit Airlines
    FlightDefinition("NKS901", "A320", "KPIT", "KFLL", "NKS", 36000, "CLSTN4", None),
    FlightDefinition("NKS012", "A320", "KFLL", "KPIT", "NKS", 36000, None, "STBRY4"),
]


# =============================================================================
# Indianapolis (IND) - Regional Operations
# =============================================================================

IND_FLIGHTS: list[FlightDefinition] = [
    # Delta Airlines (IND Focus)
    FlightDefinition("DAL345", "B738", "KIND", "KATL", "DAL", 35000, "BRDGE4", None),
    FlightDefinition("DAL456", "A320", "KIND", "KDTW", "DAL", 27000, "SLINE4", "CLVLN4"),
    FlightDefinition("DAL567", "B739", "KATL", "KIND", "DAL", 35000, None, "BRDGE4"),
    FlightDefinition("DAL678", "A320", "KDTW", "KIND", "DAL", 27000, None, "FRAKL4"),

    # Southwest Airlines
    FlightDefinition("SWA789", "B738", "KIND", "KMDW", "SWA", 25000, "SLINE4", None),
    FlightDefinition("SWA890", "B738", "KIND", "KBWI", "SWA", 33000, "BRDGE4", None),
    FlightDefinition("SWA901", "B738", "KMDW", "KIND", "SWA", 25000, None, "FRAKL4"),
    FlightDefinition("SWA012", "B738", "KDEN", "KIND", "SWA", 37000, None, "AMOTT4"),

    # American Airlines
    FlightDefinition("AAL901", "A320", "KIND", "KPHL", "AAL", 31000, "BRDGE4", "BUNTS3"),
    FlightDefinition("AAL012", "A320", "KIND", "KDFW", "AAL", 37000, "AMOTT4", None),
    FlightDefinition("AAL123", "A321", "KPHL", "KIND", "AAL", 31000, None, "BRDGE4"),
    FlightDefinition("AAL234", "A319", "KDFW", "KIND", "AAL", 37000, None, "AMOTT4"),

    # Allegiant Air
    FlightDefinition("AAY234", "A320", "KIND", "KFLL", "AAY", 35000, "BRDGE4", None),
    FlightDefinition("AAY345", "A320", "KIND", "KLAS", "AAY", 38000, "AMOTT4", None),
    FlightDefinition("AAY456", "A320", "KFLL", "KIND", "AAY", 35000, None, "BRDGE4"),

    # Frontier
    FlightDefinition("FFT901", "A320", "KIND", "KDEN", "FFT", 37000, "AMOTT4", None),
    FlightDefinition("FFT012", "A321", "KDEN", "KIND", "FFT", 37000, None, "AMOTT4"),
]


# =============================================================================
# Columbus (CMH) - Regional Operations
# =============================================================================

CMH_FLIGHTS: list[FlightDefinition] = [
    # American Airlines
    FlightDefinition("AAL345", "A321", "KCMH", "KPHL", "AAL", 27000, "CLMBS4", "SLATT6"),
    FlightDefinition("AAL456", "A320", "KCMH", "KDFW", "AAL", 37000, "CLMBS4", None),
    FlightDefinition("AAL567", "A321", "KPHL", "KCMH", "AAL", 27000, None, "BRWNZ4"),
    FlightDefinition("AAL678", "A319", "KCMH", "KCLT", "AAL", 33000, "CLMBS4", None),

    # Southwest Airlines
    FlightDefinition("SWA123", "B738", "KCMH", "KMDW", "SWA", 27000, "DONON4", None),
    FlightDefinition("SWA234", "B738", "KCMH", "KBWI", "SWA", 25000, "CLMBS4", None),
    FlightDefinition("SWA345", "B738", "KMDW", "KCMH", "SWA", 27000, None, "DONON4"),
    FlightDefinition("SWA456", "B738", "KBWI", "KCMH", "SWA", 25000, None, "CLMBS4"),

    # Delta Airlines
    FlightDefinition("DAL789", "B738", "KCMH", "KATL", "DAL", 35000, "CLMBS4", None),
    FlightDefinition("DAL890", "A320", "KCMH", "KDTW", "DAL", 23000, "DONON4", "CLVLN4"),
    FlightDefinition("DAL901", "B739", "KATL", "KCMH", "DAL", 35000, None, "BRWNZ4"),
    FlightDefinition("DAL012", "A320", "KDTW", "KCMH", "DAL", 23000, None, "DONON4"),

    # United Airlines
    FlightDefinition("UAL345", "B738", "KCMH", "KEWR", "UAL", 27000, "CLMBS4", None),
    FlightDefinition("UAL456", "A319", "KCMH", "KORD", "UAL", 29000, "DONON4", None),
    FlightDefinition("UAL567", "B739", "KEWR", "KCMH", "UAL", 27000, None, "BRWNZ4"),
    FlightDefinition("UAL678", "A319", "KORD", "KCMH", "UAL", 29000, None, "DONON4"),

    # Allegiant Air
    FlightDefinition("AAY567", "A320", "KCMH", "KFLL", "AAY", 35000, "CLMBS4", None),
    FlightDefinition("AAY678", "A320", "KFLL", "KCMH", "AAY", 35000, None, "BRWNZ4"),
]


# =============================================================================
# Buffalo (BUF) - Regional Operations
# =============================================================================

BUF_FLIGHTS: list[FlightDefinition] = [
    # Delta Airlines
    FlightDefinition("DAL123", "B738", "KBUF", "KATL", "DAL", 35000, "DUNKS4", None),
    FlightDefinition("DAL234", "A320", "KBUF", "KDTW", "DAL", 27000, "RAYNR3", "CLVLN4"),
    FlightDefinition("DAL345", "B739", "KATL", "KBUF", "DAL", 35000, None, "STENT4"),
    FlightDefinition("DAL456", "A320", "KDTW", "KBUF", "DAL", 27000, None, "DUNKS4"),

    # JetBlue (Strong BUF presence)
    FlightDefinition("JBU234", "A320", "KBUF", "KJFK", "JBU", 25000, "STENT4", "LENDY6"),
    FlightDefinition("JBU345", "A321", "KBUF", "KFLL", "JBU", 37000, "DUNKS4", None),
    FlightDefinition("JBU456", "A320", "KJFK", "KBUF", "JBU", 25000, None, "STENT4"),
    FlightDefinition("JBU567", "A321", "KFLL", "KBUF", "JBU", 37000, None, "STENT4"),

    # Southwest Airlines
    FlightDefinition("SWA567", "B738", "KBUF", "KMDW", "SWA", 29000, "RAYNR3", None),
    FlightDefinition("SWA678", "B738", "KBUF", "KBWI", "SWA", 27000, "DUNKS4", None),
    FlightDefinition("SWA789", "B738", "KMDW", "KBUF", "SWA", 29000, None, "DUNKS4"),
    FlightDefinition("SWA890", "B738", "KBWI", "KBUF", "SWA", 27000, None, "STENT4"),

    # United Airlines
    FlightDefinition("UAL789", "A319", "KBUF", "KEWR", "UAL", 21000, "STENT4", None),
    FlightDefinition("UAL890", "B738", "KBUF", "KORD", "UAL", 31000, "RAYNR3", None),
    FlightDefinition("UAL901", "A319", "KEWR", "KBUF", "UAL", 21000, None, "STENT4"),
    FlightDefinition("UAL012", "B738", "KORD", "KBUF", "UAL", 31000, None, "DUNKS4"),

    # American Airlines
    FlightDefinition("AAL789", "A320", "KBUF", "KPHL", "AAL", 23000, "STENT4", "SLATT6"),
    FlightDefinition("AAL890", "A321", "KPHL", "KBUF", "AAL", 23000, None, "STENT4"),
]


# =============================================================================
# Inter-TRACON Shuttle/Connector Flights
# =============================================================================

INTER_TRACON_FLIGHTS: list[FlightDefinition] = [
    # CLE ↔ DTW Corridor (Heavy traffic)
    FlightDefinition("DAL101", "A320", "KCLE", "KDTW", "DAL", 21000, "PISTN4", "CLVLN4"),
    FlightDefinition("DAL102", "A320", "KDTW", "KCLE", "DAL", 21000, "HARWL3", "BRWNZ4"),
    FlightDefinition("UAL101", "B738", "KCLE", "KDTW", "UAL", 21000, "PISTN4", "CLVLN4"),
    FlightDefinition("UAL102", "B738", "KDTW", "KCLE", "UAL", 21000, "HARWL3", "BRWNZ4"),

    # PIT ↔ CLE Corridor
    FlightDefinition("AAL101", "A319", "KPIT", "KCLE", "AAL", 17000, "ZAAPA4", "BRWNZ4"),
    FlightDefinition("AAL102", "A319", "KCLE", "KPIT", "AAL", 17000, "BOSCO3", "STBRY4"),
    FlightDefinition("SWA101", "B737", "KPIT", "KCLE", "SWA", 17000, "ZAAPA4", "BRWNZ4"),

    # CMH ↔ CLE Corridor
    FlightDefinition("UAL201", "A319", "KCMH", "KCLE", "UAL", 15000, "CLMBS4", "BRWNZ4"),
    FlightDefinition("UAL202", "A319", "KCLE", "KCMH", "UAL", 15000, "BOSCO3", "DONON4"),

    # CMH ↔ PIT Corridor
    FlightDefinition("AAL201", "A320", "KCMH", "KPIT", "AAL", 19000, "CLMBS4", "STBRY4"),
    FlightDefinition("AAL202", "A320", "KPIT", "KCMH", "AAL", 19000, "ZAAPA4", "BRWNZ4"),

    # IND ↔ DTW Corridor
    FlightDefinition("DAL201", "A319", "KIND", "KDTW", "DAL", 23000, "SLINE4", "CLVLN4"),
    FlightDefinition("DAL202", "A319", "KDTW", "KIND", "DAL", 23000, "SLINE5", "FRAKL4"),

    # IND ↔ CMH Corridor
    FlightDefinition("SWA201", "B737", "KIND", "KCMH", "SWA", 17000, "BRDGE4", "DONON4"),
    FlightDefinition("SWA202", "B737", "KCMH", "KIND", "SWA", 17000, "DONON4", "AMOTT4"),

    # BUF ↔ CLE Corridor
    FlightDefinition("JBU101", "A320", "KBUF", "KCLE", "JBU", 17000, "DUNKS4", "BRWNZ4"),
    FlightDefinition("JBU102", "A320", "KCLE", "KBUF", "JBU", 17000, "RAYNR3", "STENT4"),
]


# =============================================================================
# East Coast Connector Flights (Midwest ↔ PHL/NYC)
# =============================================================================

EAST_COAST_CONNECTORS: list[FlightDefinition] = [
    # CLE ↔ PHL/NYC
    FlightDefinition("AAL301", "A321", "KCLE", "KPHL", "AAL", 29000, "ZAAPA4", "BUNTS3"),
    FlightDefinition("AAL302", "A321", "KPHL", "KCLE", "AAL", 29000, None, "BRWNZ4"),
    FlightDefinition("UAL301", "B738", "KCLE", "KEWR", "UAL", 31000, "DUNKS3", None),
    FlightDefinition("UAL302", "B738", "KEWR", "KCLE", "UAL", 31000, None, "BRWNZ4"),
    FlightDefinition("DAL301", "B739", "KCLE", "KJFK", "DAL", 33000, "DUNKS3", "LENDY6"),

    # DTW ↔ NYC
    FlightDefinition("DAL401", "A320", "KDTW", "KJFK", "DAL", 33000, "HARWL3", "LENDY6"),
    FlightDefinition("DAL402", "A320", "KJFK", "KDTW", "DAL", 33000, None, "CLVLN4"),
    FlightDefinition("DAL403", "B738", "KDTW", "KLGA", "DAL", 31000, "HARWL3", "TNNIS4"),
    FlightDefinition("UAL401", "A319", "KDTW", "KEWR", "UAL", 31000, "HARWL3", None),
    FlightDefinition("NKS401", "A320", "KDTW", "KLGA", "NKS", 31000, "HARWL3", "TNNIS4"),

    # PIT ↔ PHL/NYC
    FlightDefinition("AAL401", "A321", "KPIT", "KPHL", "AAL", 21000, "CLSTN4", "SLATT6"),
    FlightDefinition("AAL402", "A321", "KPHL", "KPIT", "AAL", 21000, None, "STBRY4"),
    FlightDefinition("UAL501", "B738", "KPIT", "KEWR", "UAL", 25000, "CLSTN4", None),
    FlightDefinition("DAL501", "A319", "KPIT", "KJFK", "DAL", 27000, "CLSTN4", "LENDY6"),

    # IND ↔ PHL/NYC
    FlightDefinition("AAL501", "A320", "KIND", "KPHL", "AAL", 33000, "BRDGE4", "BUNTS3"),
    FlightDefinition("DAL601", "B738", "KIND", "KJFK", "DAL", 35000, "BRDGE4", "LENDY6"),
    FlightDefinition("UAL601", "A319", "KIND", "KEWR", "UAL", 33000, "BRDGE4", None),

    # CMH ↔ PHL/NYC
    FlightDefinition("AAL601", "A321", "KCMH", "KPHL", "AAL", 29000, "CLMBS4", "SLATT6"),
    FlightDefinition("UAL701", "B738", "KCMH", "KEWR", "UAL", 31000, "CLMBS4", None),
    FlightDefinition("DAL701", "A320", "KCMH", "KJFK", "DAL", 33000, "CLMBS4", "LENDY6"),

    # BUF ↔ NYC
    FlightDefinition("JBU201", "A320", "KBUF", "KJFK", "JBU", 25000, "STENT4", "LENDY6"),
    FlightDefinition("JBU202", "A320", "KJFK", "KBUF", "JBU", 25000, None, "STENT4"),
    FlightDefinition("DAL801", "A319", "KBUF", "KLGA", "DAL", 23000, "STENT4", "TNNIS4"),
    FlightDefinition("UAL801", "B738", "KBUF", "KEWR", "UAL", 25000, "STENT4", None),
]


# =============================================================================
# Scenario Factory Functions
# =============================================================================

def create_midwest_scenario(
    duration_hours: float = 3.0,
    density: TrafficDensity = TrafficDensity.MODERATE,
    include_east_coast: bool = True,
) -> ScenarioDefinition:
    """
    Create a Midwest inter-TRACON traffic scenario.

    Simulates traffic flow between Cleveland (CLE), Detroit (D21), Pittsburgh (PIT),
    Indianapolis (IND), Columbus (CMH), and Buffalo (BUF) TRACONs.

    Args:
        duration_hours: Scenario duration in hours
        density: Traffic density level
        include_east_coast: Include PHL/NYC connector flights

    Returns:
        Complete scenario definition ready for execution
    """
    duration_seconds = duration_hours * 3600.0

    # Build comprehensive flight list
    all_flights: list[FlightDefinition] = []
    all_flights.extend(INTER_TRACON_FLIGHTS)  # Always include inter-TRACON

    # Add hub traffic based on density
    if density in (TrafficDensity.MODERATE, TrafficDensity.HEAVY):
        all_flights.extend(DTW_HUB_FLIGHTS)
        all_flights.extend(CLE_HUB_FLIGHTS)
        all_flights.extend(PIT_FLIGHTS)

    if density == TrafficDensity.HEAVY:
        all_flights.extend(IND_FLIGHTS)
        all_flights.extend(CMH_FLIGHTS)
        all_flights.extend(BUF_FLIGHTS)

    if include_east_coast:
        all_flights.extend(EAST_COAST_CONNECTORS)

    # Create spawn definitions with staggered times
    spawns = []
    spawn_interval = duration_seconds / max(len(all_flights), 1)

    for i, flight in enumerate(all_flights):
        # Determine if spawning airborne (arriving flights)
        arriving = flight.destination in ["KCLE", "KDTW", "KPIT", "KIND", "KCMH", "KBUF"]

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
            spawn_airborne=arriving,
            initial_altitude=flight.cruise_altitude if arriving else None,
        )
        spawns.append(spawn)

    # Create traffic definition
    traffic = TrafficDefinition(
        aircraft_spawns=spawns,
        max_concurrent_aircraft=80,
        min_spawn_interval=45.0,
    )

    # Weather - typical VFR conditions
    weather = WeatherConditions(
        wind_direction=270,
        wind_speed=12,
        visibility_sm=10.0,
        ceiling_ft=25000,
        sky_condition="FEW",
        temperature_c=18,
        dewpoint_c=8,
    )

    scenario = ScenarioDefinition(
        name="Midwest Inter-TRACON Traffic",
        description=(
            "Realistic traffic between Midwest TRACONs (CLE, D21, PIT, IND, CMH, BUF). "
            "Includes Delta hub operations at Detroit, United operations at Cleveland, "
            "and regional traffic at Pittsburgh, Indianapolis, Columbus, and Buffalo. "
            "East Coast connections via STENT, BUNTS, and other coordination fixes."
        ),
        author="ATC Simulator",
        airports=["KCLE", "KDTW", "KPIT", "KIND", "KCMH", "KBUF"],
        center_lat=40.5,  # Central Midwest
        center_lon=-82.5,
        radius_nm=250.0,
        duration_seconds=duration_seconds,
        traffic=traffic,
        weather=weather,
        tags=["midwest", "inter-tracon", "multi-hub", "cle", "dtw", "pit", "ind", "cmh", "buf"],
    )

    return scenario


def create_dtw_hub_scenario(
    duration_hours: float = 4.0,
    morning_bank: bool = True,
) -> ScenarioDefinition:
    """
    Create a Detroit Metro (KDTW) Delta hub operations scenario.

    Simulates a typical Delta connecting bank with arrivals followed by departures.

    Args:
        duration_hours: Scenario duration in hours
        morning_bank: If True, simulate morning arrival wave; else evening

    Returns:
        Complete scenario definition for DTW hub operations
    """
    duration_seconds = duration_hours * 3600.0

    # Separate arrivals and departures
    arrivals = [f for f in DTW_HUB_FLIGHTS if f.destination == "KDTW"]
    departures = [f for f in DTW_HUB_FLIGHTS if f.departure == "KDTW"]

    spawns = []

    if morning_bank:
        arrival_window = duration_seconds * 0.4
        departure_start = duration_seconds * 0.45
        departure_window = duration_seconds * 0.4
    else:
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
        max_concurrent_aircraft=60,
        min_spawn_interval=45.0,
    )

    weather = WeatherConditions(
        wind_direction=220,
        wind_speed=10,
        visibility_sm=10.0,
        ceiling_ft=20000,
        sky_condition="SCT",
        temperature_c=16,
        dewpoint_c=8,
    )

    bank_type = "Morning" if morning_bank else "Evening"

    scenario = ScenarioDefinition(
        name=f"DTW Delta Hub - {bank_type} Bank",
        description=(
            f"Delta Airlines hub operations at Detroit Metropolitan Wayne County Airport. "
            f"Simulates a typical {bank_type.lower()} connecting bank with coordinated "
            f"arrivals and departures. Detroit is Delta's second-largest hub."
        ),
        author="ATC Simulator",
        airports=["KDTW", "KYIP", "KDET", "KPTK"],
        center_lat=42.2124,  # KDTW
        center_lon=-83.3534,
        radius_nm=60.0,
        duration_seconds=duration_seconds,
        traffic=traffic,
        weather=weather,
        tags=["hub-ops", "dtw", "delta", "bank", bank_type.lower()],
    )

    return scenario


def create_great_lakes_corridor(
    duration_hours: float = 2.0,
) -> ScenarioDefinition:
    """
    Create a Great Lakes corridor scenario focusing on CLE-DTW-BUF traffic.

    Simulates the busy Cleveland-Detroit-Buffalo triangle with connecting traffic.

    Args:
        duration_hours: Scenario duration

    Returns:
        Scenario for Great Lakes corridor operations
    """
    duration_seconds = duration_hours * 3600.0

    # Focus on the northern corridor
    corridor_flights = [
        f for f in INTER_TRACON_FLIGHTS
        if any(apt in f.departure or apt in f.destination
               for apt in ["KCLE", "KDTW", "KBUF"])
    ]
    corridor_flights.extend(BUF_FLIGHTS[:10])  # Add some BUF traffic
    corridor_flights.extend([f for f in CLE_HUB_FLIGHTS if "DTW" in f.destination or "DTW" in f.departure])

    spawns = []
    spawn_interval = duration_seconds / max(len(corridor_flights), 1)

    for i, flight in enumerate(corridor_flights):
        arriving = flight.destination in ["KCLE", "KDTW", "KBUF"]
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
            spawn_airborne=arriving,
            initial_altitude=flight.cruise_altitude if arriving else None,
        )
        spawns.append(spawn)

    traffic = TrafficDefinition(
        aircraft_spawns=spawns,
        max_concurrent_aircraft=40,
        min_spawn_interval=60.0,
    )

    weather = WeatherConditions(
        wind_direction=250,
        wind_speed=15,
        visibility_sm=10.0,
        ceiling_ft=18000,
        sky_condition="SCT",
        temperature_c=12,
        dewpoint_c=5,
    )

    scenario = ScenarioDefinition(
        name="Great Lakes Corridor Traffic",
        description=(
            "Traffic along the Great Lakes corridor connecting Cleveland, Detroit, "
            "and Buffalo. Features frequent inter-city shuttle traffic and connections "
            "between Delta (DTW), United (CLE), and JetBlue (BUF) operations."
        ),
        author="ATC Simulator",
        airports=["KCLE", "KDTW", "KBUF", "KBKL", "KYIP", "KIAG"],
        center_lat=42.0,
        center_lon=-81.5,
        radius_nm=150.0,
        duration_seconds=duration_seconds,
        traffic=traffic,
        weather=weather,
        tags=["corridor", "great-lakes", "cle", "dtw", "buf"],
    )

    return scenario
