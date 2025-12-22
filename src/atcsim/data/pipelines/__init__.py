"""Data ingestion pipelines."""

from atcsim.data.pipelines.weather import (
    AWCClient,
    WeatherCache,
    WeatherService,
    METARParser,
    TAFParser,
    PIREPParser,
)
from atcsim.data.pipelines.notams import (
    NOTAMService,
    NOTAMCache,
    NOTAMParser,
    NOTAMBriefing,
)
from atcsim.data.pipelines.flights import (
    OpenSkyClient,
    FlightDataService,
    RealFlightData,
    FlightType,
    FlightDataCache,
    create_flight_data_service,
    # Individual airport fetch functions
    fetch_airport_flights,
    fetch_lga_flights,
    fetch_jfk_flights,
    fetch_ewr_flights,
    fetch_teb_flights,
    fetch_hpn_flights,
    fetch_frg_flights,
    fetch_cdw_flights,
    # N90 aggregate functions
    fetch_n90_flights,
    fetch_n90_summary,
    # Airport mappings
    AIRPORT_ICAO_MAP,
    ICAO_TO_LOCAL,
)

__all__ = [
    # Weather
    "AWCClient",
    "WeatherCache",
    "WeatherService",
    "METARParser",
    "TAFParser",
    "PIREPParser",
    # NOTAMs
    "NOTAMService",
    "NOTAMCache",
    "NOTAMParser",
    "NOTAMBriefing",
    # Flights (OpenSky Network)
    "OpenSkyClient",
    "FlightDataService",
    "RealFlightData",
    "FlightType",
    "FlightDataCache",
    "create_flight_data_service",
    "fetch_lga_flights",
    "AIRPORT_ICAO_MAP",
    "ICAO_TO_LOCAL",
]
