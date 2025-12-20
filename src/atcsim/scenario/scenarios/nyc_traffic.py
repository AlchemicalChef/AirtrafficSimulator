"""
New York TRACON (N90) Traffic Scenario.

Defines realistic traffic patterns for N90 - the busiest TRACON in the world,
handling traffic for JFK, LGA, EWR, TEB, HPN, FRG, ISP, and other airports.

Traffic flows:
- JFK: Delta hub, major international gateway, widebody traffic
- LGA: Delta focus city, AA/Delta shuttles, slot-controlled
- EWR: United hub, international traffic
- TEB: Business aviation, GA jets
- HPN: Westchester County, regional/corporate
- FRG: Long Island GA, practice traffic

Coordination fixes:
- LENDY, CAMRN: JFK arrivals from west/south
- TNNIS, KORRY: LGA arrivals
- PHLBO, BAASS: EWR arrivals
- JIIMS, MAZIE: PHL handoffs
- STENT, LENDY: BUF handoffs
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
# JFK - Delta Hub & International Gateway
# =============================================================================

JFK_HUB_FLIGHTS: list[FlightDefinition] = [
    # Delta Hub Operations - Domestic Departures
    FlightDefinition("DAL1", "B763", "KJFK", "KLAX", "DAL", 39000, "KENNDY2", None),
    FlightDefinition("DAL23", "A321", "KJFK", "KSFO", "DAL", 39000, "KENNDY2", None),
    FlightDefinition("DAL45", "B739", "KJFK", "KATL", "DAL", 35000, "DEEZZ4", None),
    FlightDefinition("DAL67", "A320", "KJFK", "KMIA", "DAL", 37000, "DEEZZ4", None),
    FlightDefinition("DAL89", "A321", "KJFK", "KORD", "DAL", 35000, "KENNDY2", None),
    FlightDefinition("DAL111", "B738", "KJFK", "KBOS", "DAL", 27000, "KENNDY2", None),
    FlightDefinition("DAL133", "A319", "KJFK", "KMSP", "DAL", 37000, "KENNDY2", None),
    FlightDefinition("DAL155", "B739", "KJFK", "KDEN", "DAL", 39000, "DEEZZ4", None),
    FlightDefinition("DAL177", "A321", "KJFK", "KSLC", "DAL", 39000, "KENNDY2", None),
    FlightDefinition("DAL199", "B738", "KJFK", "KSEA", "DAL", 39000, "DEEZZ4", None),

    # Delta Hub Operations - Domestic Arrivals
    FlightDefinition("DAL2", "B763", "KLAX", "KJFK", "DAL", 39000, None, "LENDY6"),
    FlightDefinition("DAL24", "A321", "KSFO", "KJFK", "DAL", 39000, None, "LENDY6"),
    FlightDefinition("DAL46", "B739", "KATL", "KJFK", "DAL", 35000, None, "CAMRN4"),
    FlightDefinition("DAL68", "A320", "KMIA", "KJFK", "DAL", 37000, None, "CAMRN4"),
    FlightDefinition("DAL90", "A321", "KORD", "KJFK", "DAL", 35000, None, "LENDY6"),
    FlightDefinition("DAL112", "B738", "KBOS", "KJFK", "DAL", 27000, None, "CAMRN4"),
    FlightDefinition("DAL134", "A319", "KMSP", "KJFK", "DAL", 37000, None, "LENDY6"),
    FlightDefinition("DAL156", "B739", "KDEN", "KJFK", "DAL", 39000, None, "LENDY6"),

    # Delta International Departures
    FlightDefinition("DAL401", "A333", "KJFK", "LFPG", "DAL", 41000, "KENNDY2", None),  # Paris
    FlightDefinition("DAL403", "B764", "KJFK", "EGLL", "DAL", 39000, "KENNDY2", None),  # London
    FlightDefinition("DAL405", "A350", "KJFK", "EHAM", "DAL", 41000, "DEEZZ4", None),   # Amsterdam
    FlightDefinition("DAL407", "A333", "KJFK", "LEMD", "DAL", 39000, "KENNDY2", None),  # Madrid
    FlightDefinition("DAL409", "A359", "KJFK", "RJTT", "DAL", 43000, "DEEZZ4", None),   # Tokyo

    # Delta International Arrivals
    FlightDefinition("DAL402", "A333", "LFPG", "KJFK", "DAL", 41000, None, "LENDY6"),
    FlightDefinition("DAL404", "B764", "EGLL", "KJFK", "DAL", 39000, None, "LENDY6"),
    FlightDefinition("DAL406", "A350", "EHAM", "KJFK", "DAL", 41000, None, "CAMRN4"),

    # JetBlue (Major JFK presence)
    FlightDefinition("JBU501", "A320", "KJFK", "KFLL", "JBU", 36000, "DEEZZ4", None),
    FlightDefinition("JBU503", "A321", "KJFK", "KBOS", "JBU", 27000, "KENNDY2", None),
    FlightDefinition("JBU505", "A320", "KJFK", "KMCO", "JBU", 35000, "DEEZZ4", None),
    FlightDefinition("JBU507", "E190", "KJFK", "KBUF", "JBU", 31000, "KENNDY2", None),
    FlightDefinition("JBU509", "A321", "KJFK", "KLAS", "JBU", 39000, "DEEZZ4", None),
    FlightDefinition("JBU502", "A320", "KFLL", "KJFK", "JBU", 36000, None, "CAMRN4"),
    FlightDefinition("JBU504", "A321", "KBOS", "KJFK", "JBU", 27000, None, "LENDY6"),
    FlightDefinition("JBU506", "A320", "KMCO", "KJFK", "JBU", 35000, None, "CAMRN4"),
    FlightDefinition("JBU508", "E190", "KBUF", "KJFK", "JBU", 31000, None, "LENDY6"),

    # American Airlines JFK
    FlightDefinition("AAL1", "B772", "KJFK", "KLAX", "AAL", 41000, "KENNDY2", None),
    FlightDefinition("AAL3", "A321", "KJFK", "KMIA", "AAL", 37000, "DEEZZ4", None),
    FlightDefinition("AAL5", "B789", "KJFK", "EGLL", "AAL", 41000, "KENNDY2", None),
    FlightDefinition("AAL2", "B772", "KLAX", "KJFK", "AAL", 41000, None, "LENDY6"),
    FlightDefinition("AAL4", "A321", "KMIA", "KJFK", "AAL", 37000, None, "CAMRN4"),
    FlightDefinition("AAL6", "B789", "EGLL", "KJFK", "AAL", 41000, None, "LENDY6"),
]

# =============================================================================
# LGA - Delta Focus City & Shuttle Operations
# =============================================================================

LGA_FLIGHTS: list[FlightDefinition] = [
    # Delta Shuttle (hourly DCA/BOS service)
    FlightDefinition("DAL2100", "A319", "KLGA", "KDCA", "DAL", 15000, "FLUSH9", None),
    FlightDefinition("DAL2102", "A319", "KLGA", "KDCA", "DAL", 15000, "FLUSH9", None),
    FlightDefinition("DAL2104", "A319", "KLGA", "KDCA", "DAL", 15000, "FLUSH9", None),
    FlightDefinition("DAL2200", "A319", "KLGA", "KBOS", "DAL", 23000, "WHTSN6", None),
    FlightDefinition("DAL2202", "A319", "KLGA", "KBOS", "DAL", 23000, "WHTSN6", None),
    FlightDefinition("DAL2101", "A319", "KDCA", "KLGA", "DAL", 15000, None, "TNNIS3"),
    FlightDefinition("DAL2103", "A319", "KDCA", "KLGA", "DAL", 15000, None, "TNNIS3"),
    FlightDefinition("DAL2201", "A319", "KBOS", "KLGA", "DAL", 23000, None, "KORRY4"),
    FlightDefinition("DAL2203", "A319", "KBOS", "KLGA", "DAL", 23000, None, "KORRY4"),

    # American Shuttle
    FlightDefinition("AAL2100", "A319", "KLGA", "KDCA", "AAL", 15000, "FLUSH9", None),
    FlightDefinition("AAL2102", "A319", "KLGA", "KDCA", "AAL", 15000, "FLUSH9", None),
    FlightDefinition("AAL2200", "A319", "KLGA", "KBOS", "AAL", 23000, "WHTSN6", None),
    FlightDefinition("AAL2101", "A319", "KDCA", "KLGA", "AAL", 15000, None, "TNNIS3"),
    FlightDefinition("AAL2201", "A319", "KBOS", "KLGA", "AAL", 23000, None, "KORRY4"),

    # Delta LGA Domestic
    FlightDefinition("DAL1500", "B738", "KLGA", "KATL", "DAL", 35000, "WHTSN6", None),
    FlightDefinition("DAL1502", "A320", "KLGA", "KORD", "DAL", 33000, "FLUSH9", None),
    FlightDefinition("DAL1504", "B739", "KLGA", "KMIA", "DAL", 37000, "WHTSN6", None),
    FlightDefinition("DAL1506", "A321", "KLGA", "KDTW", "DAL", 31000, "FLUSH9", None),
    FlightDefinition("DAL1508", "B738", "KLGA", "KMSP", "DAL", 35000, "WHTSN6", None),
    FlightDefinition("DAL1501", "B738", "KATL", "KLGA", "DAL", 35000, None, "TNNIS3"),
    FlightDefinition("DAL1503", "A320", "KORD", "KLGA", "DAL", 33000, None, "KORRY4"),
    FlightDefinition("DAL1505", "B739", "KMIA", "KLGA", "DAL", 37000, None, "TNNIS3"),
    FlightDefinition("DAL1507", "A321", "KDTW", "KLGA", "DAL", 31000, None, "KORRY4"),

    # American LGA Operations
    FlightDefinition("AAL1600", "A321", "KLGA", "KORD", "AAL", 33000, "FLUSH9", None),
    FlightDefinition("AAL1602", "A320", "KLGA", "KDFW", "AAL", 37000, "WHTSN6", None),
    FlightDefinition("AAL1604", "A319", "KLGA", "KCLT", "AAL", 33000, "FLUSH9", None),
    FlightDefinition("AAL1601", "A321", "KORD", "KLGA", "AAL", 33000, None, "KORRY4"),
    FlightDefinition("AAL1603", "A320", "KDFW", "KLGA", "AAL", 37000, None, "TNNIS3"),
    FlightDefinition("AAL1605", "A319", "KCLT", "KLGA", "AAL", 33000, None, "TNNIS3"),

    # United LGA (Limited presence)
    FlightDefinition("UAL1700", "A319", "KLGA", "KORD", "UAL", 33000, "FLUSH9", None),
    FlightDefinition("UAL1702", "B738", "KLGA", "KDEN", "UAL", 37000, "WHTSN6", None),
    FlightDefinition("UAL1701", "A319", "KORD", "KLGA", "UAL", 33000, None, "KORRY4"),
    FlightDefinition("UAL1703", "B738", "KDEN", "KLGA", "UAL", 37000, None, "KORRY4"),

    # Southwest LGA
    FlightDefinition("SWA1800", "B738", "KLGA", "KMDW", "SWA", 33000, "FLUSH9", None),
    FlightDefinition("SWA1802", "B738", "KLGA", "KBWI", "SWA", 23000, "WHTSN6", None),
    FlightDefinition("SWA1804", "B738", "KLGA", "KDEN", "SWA", 37000, "FLUSH9", None),
    FlightDefinition("SWA1801", "B738", "KMDW", "KLGA", "SWA", 33000, None, "KORRY4"),
    FlightDefinition("SWA1803", "B738", "KBWI", "KLGA", "SWA", 23000, None, "TNNIS3"),

    # Spirit LGA
    FlightDefinition("NKS1900", "A320", "KLGA", "KFLL", "NKS", 36000, "WHTSN6", None),
    FlightDefinition("NKS1902", "A321", "KLGA", "KMCO", "NKS", 35000, "FLUSH9", None),
    FlightDefinition("NKS1901", "A320", "KFLL", "KLGA", "NKS", 36000, None, "TNNIS3"),
    FlightDefinition("NKS1903", "A321", "KMCO", "KLGA", "NKS", 35000, None, "TNNIS3"),
]

# =============================================================================
# EWR - United Hub
# =============================================================================

EWR_HUB_FLIGHTS: list[FlightDefinition] = [
    # United Hub - Domestic Departures
    FlightDefinition("UAL1", "B772", "KEWR", "KLAX", "UAL", 41000, "NEWRK3", None),
    FlightDefinition("UAL23", "B739", "KEWR", "KSFO", "UAL", 39000, "LINDN3", None),
    FlightDefinition("UAL45", "A320", "KEWR", "KORD", "UAL", 33000, "NEWRK3", None),
    FlightDefinition("UAL67", "B738", "KEWR", "KDEN", "UAL", 37000, "LINDN3", None),
    FlightDefinition("UAL89", "A319", "KEWR", "KIAH", "UAL", 37000, "NEWRK3", None),
    FlightDefinition("UAL111", "B739", "KEWR", "KSEA", "UAL", 39000, "LINDN3", None),
    FlightDefinition("UAL133", "A320", "KEWR", "KBOS", "UAL", 25000, "NEWRK3", None),
    FlightDefinition("UAL155", "B738", "KEWR", "KMIA", "UAL", 37000, "LINDN3", None),
    FlightDefinition("UAL177", "A321", "KEWR", "KPHX", "UAL", 39000, "NEWRK3", None),
    FlightDefinition("UAL199", "B739", "KEWR", "KLAS", "UAL", 39000, "LINDN3", None),

    # United Hub - Domestic Arrivals
    FlightDefinition("UAL2", "B772", "KLAX", "KEWR", "UAL", 41000, None, "PHLBO4"),
    FlightDefinition("UAL24", "B739", "KSFO", "KEWR", "UAL", 39000, None, "PHLBO4"),
    FlightDefinition("UAL46", "A320", "KORD", "KEWR", "UAL", 33000, None, "BAASS3"),
    FlightDefinition("UAL68", "B738", "KDEN", "KEWR", "UAL", 37000, None, "PHLBO4"),
    FlightDefinition("UAL90", "A319", "KIAH", "KEWR", "UAL", 37000, None, "BAASS3"),
    FlightDefinition("UAL112", "B739", "KSEA", "KEWR", "UAL", 39000, None, "PHLBO4"),
    FlightDefinition("UAL134", "A320", "KBOS", "KEWR", "UAL", 25000, None, "BAASS3"),
    FlightDefinition("UAL156", "B738", "KMIA", "KEWR", "UAL", 37000, None, "BAASS3"),

    # United International Departures
    FlightDefinition("UAL901", "B789", "KEWR", "EGLL", "UAL", 41000, "NEWRK3", None),  # London
    FlightDefinition("UAL903", "B772", "KEWR", "EDDF", "UAL", 41000, "LINDN3", None),  # Frankfurt
    FlightDefinition("UAL905", "B789", "KEWR", "LFPG", "UAL", 41000, "NEWRK3", None),  # Paris
    FlightDefinition("UAL907", "B77W", "KEWR", "RJTT", "UAL", 43000, "LINDN3", None),  # Tokyo
    FlightDefinition("UAL909", "B789", "KEWR", "ZBAA", "UAL", 43000, "NEWRK3", None),  # Beijing

    # United International Arrivals
    FlightDefinition("UAL902", "B789", "EGLL", "KEWR", "UAL", 41000, None, "PHLBO4"),
    FlightDefinition("UAL904", "B772", "EDDF", "KEWR", "UAL", 41000, None, "BAASS3"),
    FlightDefinition("UAL906", "B789", "LFPG", "KEWR", "UAL", 41000, None, "PHLBO4"),

    # United Express (Republic, Mesa, CommutAir)
    FlightDefinition("UAL3700", "E175", "KEWR", "KCLE", "UAL", 33000, "NEWRK3", None),
    FlightDefinition("UAL3702", "E175", "KEWR", "KPIT", "UAL", 29000, "LINDN3", None),
    FlightDefinition("UAL3704", "CRJ7", "KEWR", "KBUF", "UAL", 27000, "NEWRK3", None),
    FlightDefinition("UAL3706", "E175", "KEWR", "KCMH", "UAL", 31000, "LINDN3", None),
    FlightDefinition("UAL3701", "E175", "KCLE", "KEWR", "UAL", 33000, None, "BAASS3"),
    FlightDefinition("UAL3703", "E175", "KPIT", "KEWR", "UAL", 29000, None, "PHLBO4"),
    FlightDefinition("UAL3705", "CRJ7", "KBUF", "KEWR", "UAL", 27000, None, "BAASS3"),
    FlightDefinition("UAL3707", "E175", "KCMH", "KEWR", "UAL", 31000, None, "PHLBO4"),

    # Other EWR Airlines
    FlightDefinition("DAL500", "B738", "KEWR", "KATL", "DAL", 35000, "NEWRK3", None),
    FlightDefinition("DAL501", "B738", "KATL", "KEWR", "DAL", 35000, None, "BAASS3"),
    FlightDefinition("AAL600", "A321", "KEWR", "KMIA", "AAL", 37000, "LINDN3", None),
    FlightDefinition("AAL601", "A321", "KMIA", "KEWR", "AAL", 37000, None, "BAASS3"),
    FlightDefinition("SWA700", "B738", "KEWR", "KBWI", "SWA", 21000, "NEWRK3", None),
    FlightDefinition("SWA701", "B738", "KBWI", "KEWR", "SWA", 21000, None, "PHLBO4"),
]

# =============================================================================
# TEB - Business Aviation
# =============================================================================

TEB_FLIGHTS: list[FlightDefinition] = [
    # Business Jet Traffic
    FlightDefinition("EJA123", "C680", "KTEB", "KPBI", "EJA", 43000, None, None),
    FlightDefinition("EJA234", "CL35", "KTEB", "KMIA", "EJA", 41000, None, None),
    FlightDefinition("EJA345", "G550", "KTEB", "KLAX", "EJA", 45000, None, None),
    FlightDefinition("EJA456", "C750", "KTEB", "KSFO", "EJA", 45000, None, None),
    FlightDefinition("EJA124", "C680", "KPBI", "KTEB", "EJA", 43000, None, None),
    FlightDefinition("EJA235", "CL35", "KMIA", "KTEB", "EJA", 41000, None, None),
    FlightDefinition("EJA346", "G550", "KLAX", "KTEB", "EJA", 45000, None, None),

    FlightDefinition("XOJ100", "CL35", "KTEB", "KLAS", "XOJ", 43000, None, None),
    FlightDefinition("XOJ101", "CL35", "KLAS", "KTEB", "XOJ", 43000, None, None),
    FlightDefinition("XOJ102", "G450", "KTEB", "KORD", "XOJ", 41000, None, None),
    FlightDefinition("XOJ103", "G450", "KORD", "KTEB", "XOJ", 41000, None, None),

    FlightDefinition("TVS200", "G280", "KTEB", "KATL", "TVS", 41000, None, None),
    FlightDefinition("TVS201", "G280", "KATL", "KTEB", "TVS", 41000, None, None),
    FlightDefinition("TVS202", "C560", "KTEB", "KDCA", "TVS", 35000, None, None),
    FlightDefinition("TVS203", "C560", "KDCA", "KTEB", "TVS", 35000, None, None),

    # Private/Charter
    FlightDefinition("N100AB", "G650", "KTEB", "KPBI", "N/A", 45000, None, None),
    FlightDefinition("N200CD", "CL60", "KTEB", "KDEN", "N/A", 43000, None, None),
    FlightDefinition("N300EF", "FA7X", "KTEB", "KJAC", "N/A", 45000, None, None),
    FlightDefinition("N101AB", "G650", "KPBI", "KTEB", "N/A", 45000, None, None),
    FlightDefinition("N201CD", "CL60", "KDEN", "KTEB", "N/A", 43000, None, None),
]

# =============================================================================
# Satellite Airports (HPN, FRG, CDW)
# =============================================================================

SATELLITE_FLIGHTS: list[FlightDefinition] = [
    # HPN - Westchester County
    FlightDefinition("JBU1001", "E190", "KHPN", "KFLL", "JBU", 36000, None, None),
    FlightDefinition("JBU1002", "E190", "KFLL", "KHPN", "JBU", 36000, None, None),
    FlightDefinition("UAL5001", "E175", "KHPN", "KORD", "UAL", 33000, None, None),
    FlightDefinition("UAL5002", "E175", "KORD", "KHPN", "UAL", 33000, None, None),
    FlightDefinition("AAL5001", "E175", "KHPN", "KCLT", "AAL", 33000, None, None),
    FlightDefinition("AAL5002", "E175", "KCLT", "KHPN", "AAL", 33000, None, None),

    # FRG - Republic (Long Island)
    FlightDefinition("N500GA", "C172", "KFRG", "KHTO", "N/A", 4500, None, None),
    FlightDefinition("N501GA", "PA28", "KFRG", "KGON", "N/A", 5500, None, None),
    FlightDefinition("N502GA", "C182", "KFRG", "KMVY", "N/A", 6500, None, None),
    FlightDefinition("N503GA", "C172", "KHTO", "KFRG", "N/A", 4500, None, None),
    FlightDefinition("N504GA", "PA28", "KGON", "KFRG", "N/A", 5500, None, None),

    # CDW - Essex County (Caldwell)
    FlightDefinition("N600CD", "C182", "KCDW", "KACK", "N/A", 7500, None, None),
    FlightDefinition("N601CD", "PA46", "KCDW", "KMVY", "N/A", 12000, None, None),
    FlightDefinition("N602CD", "C206", "KCDW", "KPHL", "N/A", 6500, None, None),
    FlightDefinition("N603CD", "C182", "KACK", "KCDW", "N/A", 7500, None, None),
    FlightDefinition("N604CD", "PA46", "KMVY", "KCDW", "N/A", 12000, None, None),
]

# =============================================================================
# Inter-TRACON Connections (N90 ↔ PHL, BUF, Midwest)
# =============================================================================

INTER_TRACON_FLIGHTS: list[FlightDefinition] = [
    # N90 ↔ PHL Corridor
    FlightDefinition("AAL8001", "A321", "KJFK", "KPHL", "AAL", 15000, "DEEZZ4", "JIIMS4"),
    FlightDefinition("AAL8002", "A321", "KPHL", "KJFK", "AAL", 15000, None, "LENDY6"),
    FlightDefinition("AAL8003", "A320", "KLGA", "KPHL", "AAL", 13000, "FLUSH9", "JIIMS4"),
    FlightDefinition("AAL8004", "A320", "KPHL", "KLGA", "AAL", 13000, None, "TNNIS3"),
    FlightDefinition("UAL8001", "B738", "KEWR", "KPHL", "UAL", 11000, "LINDN3", "JIIMS4"),
    FlightDefinition("UAL8002", "B738", "KPHL", "KEWR", "UAL", 11000, None, "PHLBO4"),

    # N90 ↔ BUF Corridor
    FlightDefinition("JBU8101", "A320", "KJFK", "KBUF", "JBU", 31000, "KENNDY2", None),
    FlightDefinition("JBU8102", "A320", "KBUF", "KJFK", "JBU", 31000, None, "LENDY6"),
    FlightDefinition("DAL8101", "A319", "KLGA", "KBUF", "DAL", 29000, "WHTSN6", None),
    FlightDefinition("DAL8102", "A319", "KBUF", "KLGA", "DAL", 29000, None, "KORRY4"),
    FlightDefinition("UAL8101", "E175", "KEWR", "KBUF", "UAL", 27000, "NEWRK3", None),
    FlightDefinition("UAL8102", "E175", "KBUF", "KEWR", "UAL", 27000, None, "BAASS3"),

    # N90 ↔ Midwest (CLE, DTW, PIT)
    FlightDefinition("DAL8201", "A320", "KJFK", "KCLE", "DAL", 33000, "DEEZZ4", None),
    FlightDefinition("DAL8202", "A320", "KCLE", "KJFK", "DAL", 33000, None, "LENDY6"),
    FlightDefinition("DAL8203", "B738", "KJFK", "KDTW", "DAL", 33000, "KENNDY2", None),
    FlightDefinition("DAL8204", "B738", "KDTW", "KJFK", "DAL", 33000, None, "LENDY6"),
    FlightDefinition("UAL8201", "B739", "KEWR", "KCLE", "UAL", 33000, "LINDN3", None),
    FlightDefinition("UAL8202", "B739", "KCLE", "KEWR", "UAL", 33000, None, "PHLBO4"),
    FlightDefinition("UAL8203", "A320", "KEWR", "KPIT", "UAL", 29000, "NEWRK3", None),
    FlightDefinition("UAL8204", "A320", "KPIT", "KEWR", "UAL", 29000, None, "BAASS3"),
    FlightDefinition("SWA8201", "B738", "KLGA", "KPIT", "SWA", 31000, "FLUSH9", None),
    FlightDefinition("SWA8202", "B738", "KPIT", "KLGA", "SWA", 31000, None, "TNNIS3"),
]


# =============================================================================
# Scenario Factory Functions
# =============================================================================

def create_n90_scenario(
    duration_hours: float = 3.0,
    density: TrafficDensity = TrafficDensity.MODERATE,
    include_satellites: bool = True,
    include_inter_tracon: bool = True,
) -> ScenarioDefinition:
    """
    Create a New York TRACON (N90) scenario.

    Simulates traffic at the busiest TRACON in the world, handling
    JFK, LGA, EWR, TEB, and satellite airports.

    Args:
        duration_hours: Scenario duration in hours
        density: Traffic density level
        include_satellites: Include HPN, FRG, CDW traffic
        include_inter_tracon: Include PHL/BUF/Midwest connections

    Returns:
        Complete scenario definition ready for execution
    """
    duration_seconds = duration_hours * 3600.0

    # Build comprehensive flight list
    all_flights: list[FlightDefinition] = []

    # Always include core traffic
    all_flights.extend(JFK_HUB_FLIGHTS)
    all_flights.extend(LGA_FLIGHTS)
    all_flights.extend(EWR_HUB_FLIGHTS)

    # Add TEB business aviation (always heavy at N90)
    all_flights.extend(TEB_FLIGHTS)

    if include_satellites:
        all_flights.extend(SATELLITE_FLIGHTS)

    if include_inter_tracon:
        all_flights.extend(INTER_TRACON_FLIGHTS)

    # Create spawn definitions with staggered times
    spawns = []
    spawn_interval = duration_seconds / max(len(all_flights), 1)

    for i, flight in enumerate(all_flights):
        # Determine if spawning airborne (arriving flights)
        n90_airports = ["KJFK", "KLGA", "KEWR", "KTEB", "KHPN", "KFRG", "KCDW", "KISP"]
        arriving = flight.destination in n90_airports

        spawn = AircraftSpawnDefinition(
            callsign=flight.callsign,
            aircraft_type=flight.aircraft_type,
            airline_icao=flight.airline_icao if flight.airline_icao != "N/A" else None,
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
        max_concurrent_aircraft=120,  # N90 handles massive traffic
        min_spawn_interval=30.0,
    )

    # Weather - typical VFR conditions
    weather = WeatherConditions(
        wind_direction=310,  # Northwest flow (common for ILS 4s at JFK)
        wind_speed=12,
        visibility_sm=10.0,
        ceiling_ft=25000,
        sky_condition="FEW",
        temperature_c=18,
        dewpoint_c=8,
    )

    scenario = ScenarioDefinition(
        name="New York TRACON (N90) Traffic",
        description=(
            "Traffic at the busiest TRACON in the world. Includes Delta hub operations "
            "at JFK, United hub at EWR, shuttle services at LGA, business aviation at TEB, "
            "and satellite airport operations. Inter-TRACON coordination with PHL, BUF, "
            "and Midwest TRACONs via coordination fixes."
        ),
        author="ATC Simulator",
        airports=["KJFK", "KLGA", "KEWR", "KTEB", "KHPN", "KFRG", "KCDW", "KISP"],
        center_lat=40.6413,  # Central to N90 airspace
        center_lon=-73.7781,
        radius_nm=80.0,
        duration_seconds=duration_seconds,
        traffic=traffic,
        weather=weather,
        tags=["n90", "nyc", "hub-ops", "jfk", "lga", "ewr", "heavy-traffic"],
    )

    return scenario


def create_jfk_hub_scenario(
    duration_hours: float = 4.0,
    morning_bank: bool = True,
) -> ScenarioDefinition:
    """
    Create a JFK Delta hub operations scenario.

    Simulates a typical Delta connecting bank with arrivals followed by departures.
    JFK is Delta's primary international gateway and domestic hub.

    Args:
        duration_hours: Scenario duration in hours
        morning_bank: If True, simulate morning arrival wave; else evening

    Returns:
        Complete scenario definition for JFK hub operations
    """
    duration_seconds = duration_hours * 3600.0

    # Separate arrivals and departures
    arrivals = [f for f in JFK_HUB_FLIGHTS if f.destination == "KJFK"]
    departures = [f for f in JFK_HUB_FLIGHTS if f.departure == "KJFK"]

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
        max_concurrent_aircraft=80,
        min_spawn_interval=45.0,
    )

    weather = WeatherConditions(
        wind_direction=320,  # Favor 31s or 4s
        wind_speed=10,
        visibility_sm=10.0,
        ceiling_ft=20000,
        sky_condition="SCT",
        temperature_c=16,
        dewpoint_c=8,
    )

    bank_type = "Morning" if morning_bank else "Evening"

    scenario = ScenarioDefinition(
        name=f"JFK Delta Hub - {bank_type} Bank",
        description=(
            f"Delta Airlines hub operations at John F. Kennedy International Airport. "
            f"Simulates a typical {bank_type.lower()} connecting bank with coordinated "
            f"arrivals and departures. JFK is Delta's primary international gateway."
        ),
        author="ATC Simulator",
        airports=["KJFK"],
        center_lat=40.6413,  # KJFK
        center_lon=-73.7781,
        radius_nm=40.0,
        duration_seconds=duration_seconds,
        traffic=traffic,
        weather=weather,
        tags=["hub-ops", "jfk", "delta", "bank", bank_type.lower(), "international"],
    )

    return scenario


def create_ewr_hub_scenario(
    duration_hours: float = 4.0,
    morning_bank: bool = True,
) -> ScenarioDefinition:
    """
    Create an EWR United hub operations scenario.

    Simulates a typical United connecting bank with arrivals followed by departures.
    EWR is United's primary East Coast hub.

    Args:
        duration_hours: Scenario duration in hours
        morning_bank: If True, simulate morning arrival wave; else evening

    Returns:
        Complete scenario definition for EWR hub operations
    """
    duration_seconds = duration_hours * 3600.0

    # Separate arrivals and departures
    arrivals = [f for f in EWR_HUB_FLIGHTS if f.destination == "KEWR"]
    departures = [f for f in EWR_HUB_FLIGHTS if f.departure == "KEWR"]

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
        max_concurrent_aircraft=70,
        min_spawn_interval=45.0,
    )

    weather = WeatherConditions(
        wind_direction=220,  # Favor 22s
        wind_speed=12,
        visibility_sm=10.0,
        ceiling_ft=18000,
        sky_condition="SCT",
        temperature_c=18,
        dewpoint_c=10,
    )

    bank_type = "Morning" if morning_bank else "Evening"

    scenario = ScenarioDefinition(
        name=f"EWR United Hub - {bank_type} Bank",
        description=(
            f"United Airlines hub operations at Newark Liberty International Airport. "
            f"Simulates a typical {bank_type.lower()} connecting bank with coordinated "
            f"arrivals and departures. EWR is United's primary East Coast hub."
        ),
        author="ATC Simulator",
        airports=["KEWR"],
        center_lat=40.6895,  # KEWR
        center_lon=-74.1745,
        radius_nm=40.0,
        duration_seconds=duration_seconds,
        traffic=traffic,
        weather=weather,
        tags=["hub-ops", "ewr", "united", "bank", bank_type.lower()],
    )

    return scenario


def create_lga_shuttle_scenario(
    duration_hours: float = 2.0,
) -> ScenarioDefinition:
    """
    Create an LGA shuttle and focus city scenario.

    Simulates the busy shuttle operations between LGA-DCA and LGA-BOS,
    along with Delta's focus city operations.

    Args:
        duration_hours: Scenario duration in hours

    Returns:
        Scenario for LGA shuttle operations
    """
    duration_seconds = duration_hours * 3600.0

    # Focus on shuttle and LGA-specific traffic
    shuttle_flights = [f for f in LGA_FLIGHTS if "DCA" in f.destination or "DCA" in f.departure
                       or "BOS" in f.destination or "BOS" in f.departure]
    other_lga = [f for f in LGA_FLIGHTS if f not in shuttle_flights][:15]  # Limit other traffic

    all_flights = shuttle_flights + other_lga

    spawns = []
    spawn_interval = duration_seconds / max(len(all_flights), 1)

    for i, flight in enumerate(all_flights):
        arriving = flight.destination == "KLGA"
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
        wind_direction=360,  # North wind for 31s
        wind_speed=8,
        visibility_sm=10.0,
        ceiling_ft=25000,
        sky_condition="FEW",
        temperature_c=20,
        dewpoint_c=10,
    )

    scenario = ScenarioDefinition(
        name="LGA Shuttle Operations",
        description=(
            "Hourly shuttle operations between LaGuardia and Washington DCA/Boston Logan. "
            "Features Delta and American shuttles plus Delta focus city operations. "
            "LGA is slot-controlled with primarily narrowbody and regional jet traffic."
        ),
        author="ATC Simulator",
        airports=["KLGA", "KDCA", "KBOS"],
        center_lat=40.7769,  # KLGA
        center_lon=-73.8740,
        radius_nm=60.0,
        duration_seconds=duration_seconds,
        traffic=traffic,
        weather=weather,
        tags=["shuttle", "lga", "delta", "american", "slot-controlled"],
    )

    return scenario
