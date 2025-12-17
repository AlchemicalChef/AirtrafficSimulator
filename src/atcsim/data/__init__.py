"""Data ingestion and parsing for aviation data sources."""

from atcsim.data.parsers.nasr import NASRParser, NASRParseResult, download_nasr_data
from atcsim.data.parsers.cifp import CIFPParser, CIFPParseResult, download_cifp_data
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
from atcsim.data.schemas.weather import (
    FlightCategory,
    METAR,
    TAF,
    PIREP,
    SIGMET,
    AIRMET,
    WeatherSummary,
)
from atcsim.data.schemas.weather_impact import (
    WeatherImpact,
    WeatherImpactService,
    AirportCapacity,
    RunwayWeatherState,
    ApproachType,
    ApproachMinimums,
)
from atcsim.data.weather_transitions import (
    WeatherTransitionModel,
    WeatherState,
    WeatherTransitionEvent,
    WindState,
    simulate_weather,
)

__all__ = [
    # Parsers
    "NASRParser",
    "NASRParseResult",
    "download_nasr_data",
    "CIFPParser",
    "CIFPParseResult",
    "download_cifp_data",
    # Weather client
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
    # Weather schemas
    "FlightCategory",
    "METAR",
    "TAF",
    "PIREP",
    "SIGMET",
    "AIRMET",
    "WeatherSummary",
    # Weather impact
    "WeatherImpact",
    "WeatherImpactService",
    "AirportCapacity",
    "RunwayWeatherState",
    "ApproachType",
    "ApproachMinimums",
    # Weather transitions (PRISM-based)
    "WeatherTransitionModel",
    "WeatherState",
    "WeatherTransitionEvent",
    "WindState",
    "simulate_weather",
]
