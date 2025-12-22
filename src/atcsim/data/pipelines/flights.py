"""
Real-time flight data ingestion from OpenSky Network.

Fetches actual flight data for airports to create realistic traffic scenarios.
Uses the OpenSky Network REST API (https://opensky-network.org/).

Rate Limits:
    - Anonymous: 400 credits/day, 10s resolution, current data only
    - Authenticated: 4000 credits/day, 5s resolution, 1hr historical

Airport ICAO codes used: KJFK, KLGA, KEWR, KTEB, KHPN, KFRG, KCDW
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from typing import Optional, Any
from enum import Enum
import json

try:
    import httpx
    HTTPX_AVAILABLE = True
except ImportError:
    HTTPX_AVAILABLE = False

logger = logging.getLogger(__name__)


# Mapping of local airport codes to ICAO codes
AIRPORT_ICAO_MAP = {
    "JFK": "KJFK",
    "LGA": "KLGA",
    "EWR": "KEWR",
    "TEB": "KTEB",
    "HPN": "KHPN",
    "FRG": "KFRG",
    "CDW": "KCDW",
    "PHL": "KPHL",
    "BOS": "KBOS",
    "DCA": "KDCA",
    "IAD": "KIAD",
    "BWI": "KBWI",
    "ORD": "KORD",
    "ATL": "KATL",
    "LAX": "KLAX",
    "SFO": "KSFO",
    "DFW": "KDFW",
    "DEN": "KDEN",
    "MIA": "KMIA",
    "SEA": "KSEA",
    "DTW": "KDTW",
    "MSP": "KMSP",
    "CLT": "KCLT",
    "PHX": "KPHX",
}

# Reverse mapping
ICAO_TO_LOCAL = {v: k for k, v in AIRPORT_ICAO_MAP.items()}


class FlightType(Enum):
    """Type of flight operation."""
    ARRIVAL = "arrival"
    DEPARTURE = "departure"


@dataclass
class RealFlightData:
    """
    Real flight data from OpenSky Network.

    Represents a single flight operation (arrival or departure).
    """
    icao24: str  # ICAO 24-bit aircraft address
    callsign: str  # Flight callsign (e.g., "UAL123")
    flight_type: FlightType
    origin: Optional[str] = None  # Origin airport ICAO
    destination: Optional[str] = None  # Destination airport ICAO
    departure_time: Optional[datetime] = None
    arrival_time: Optional[datetime] = None

    # State vector data (if available)
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    altitude_ft: Optional[float] = None  # Barometric altitude in feet
    ground_speed_kt: Optional[float] = None
    track: Optional[float] = None  # Track angle in degrees
    vertical_speed_fpm: Optional[float] = None
    on_ground: bool = False

    # Aircraft info
    aircraft_type: Optional[str] = None  # ICAO type designator

    def __post_init__(self):
        """Clean up callsign."""
        if self.callsign:
            self.callsign = self.callsign.strip()


@dataclass
class FlightDataCache:
    """Cache for flight data with TTL."""

    data: dict[str, list[RealFlightData]] = field(default_factory=dict)
    timestamps: dict[str, datetime] = field(default_factory=dict)
    ttl_seconds: int = 300  # 5 minute cache

    def get(self, key: str) -> Optional[list[RealFlightData]]:
        """Get cached data if not expired."""
        if key not in self.data:
            return None

        timestamp = self.timestamps.get(key)
        if timestamp is None:
            return None

        age = (datetime.now(timezone.utc) - timestamp).total_seconds()
        if age > self.ttl_seconds:
            # Expired
            del self.data[key]
            del self.timestamps[key]
            return None

        return self.data[key]

    def set(self, key: str, data: list[RealFlightData]) -> None:
        """Cache data with current timestamp."""
        self.data[key] = data
        self.timestamps[key] = datetime.now(timezone.utc)

    def clear(self) -> None:
        """Clear all cached data."""
        self.data.clear()
        self.timestamps.clear()


class OpenSkyClient:
    """
    Client for the OpenSky Network REST API.

    API Documentation: https://openskynetwork.github.io/opensky-api/

    Endpoints used:
        - /flights/arrival - Get arrivals at an airport
        - /flights/departure - Get departures from an airport
        - /states/all - Get current state vectors (live positions)
    """

    BASE_URL = "https://opensky-network.org/api"

    def __init__(
        self,
        username: Optional[str] = None,
        password: Optional[str] = None,
        timeout: float = 30.0,
    ):
        """
        Initialize OpenSky client.

        Args:
            username: OpenSky username (optional, for higher rate limits)
            password: OpenSky password
            timeout: Request timeout in seconds
        """
        if not HTTPX_AVAILABLE:
            raise ImportError(
                "httpx is required for OpenSky integration. "
                "Install with: pip install httpx"
            )

        self.username = username
        self.password = password
        self.timeout = timeout
        self._cache = FlightDataCache()
        self._last_request_time = 0.0
        self._min_request_interval = 1.0  # Rate limit: 1 request per second

        # Create client with optional authentication
        auth = None
        if username and password:
            auth = (username, password)
            logger.info("OpenSky client initialized with authentication")
        else:
            logger.info("OpenSky client initialized (anonymous - limited rate)")

        self._client = httpx.Client(
            base_url=self.BASE_URL,
            auth=auth,
            timeout=timeout,
            headers={"User-Agent": "ATCSimulator/1.0"},
        )

    def _rate_limit(self) -> None:
        """Enforce rate limiting between requests."""
        elapsed = time.time() - self._last_request_time
        if elapsed < self._min_request_interval:
            time.sleep(self._min_request_interval - elapsed)
        self._last_request_time = time.time()

    def _make_request(self, endpoint: str, params: dict[str, Any]) -> Optional[Any]:
        """Make a rate-limited API request."""
        self._rate_limit()

        try:
            response = self._client.get(endpoint, params=params)
            response.raise_for_status()
            return response.json()
        except httpx.HTTPStatusError as e:
            logger.error(f"OpenSky API error: {e.response.status_code} - {e.response.text}")
            return None
        except httpx.RequestError as e:
            logger.error(f"OpenSky request failed: {e}")
            return None
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse OpenSky response: {e}")
            return None

    def get_arrivals(
        self,
        airport: str,
        begin: Optional[datetime] = None,
        end: Optional[datetime] = None,
    ) -> list[RealFlightData]:
        """
        Get arrivals at an airport.

        Args:
            airport: Airport code (local or ICAO, e.g., "LGA" or "KLGA")
            begin: Start time (default: 2 hours ago)
            end: End time (default: now)

        Returns:
            List of flight data for arrivals
        """
        # Convert to ICAO if needed
        icao = AIRPORT_ICAO_MAP.get(airport.upper(), airport.upper())

        # Default time window: last 2 hours
        if end is None:
            end = datetime.now(timezone.utc)
        if begin is None:
            begin = end - timedelta(hours=2)

        # Check cache
        cache_key = f"arrivals_{icao}_{begin.timestamp()}_{end.timestamp()}"
        cached = self._cache.get(cache_key)
        if cached is not None:
            logger.debug(f"Using cached arrivals for {icao}")
            return cached

        # Make API request
        params = {
            "airport": icao,
            "begin": int(begin.timestamp()),
            "end": int(end.timestamp()),
        }

        data = self._make_request("/flights/arrival", params)
        if data is None:
            return []

        # Parse response
        flights = self._parse_flights(data, FlightType.ARRIVAL)

        # Cache results
        self._cache.set(cache_key, flights)

        logger.info(f"Fetched {len(flights)} arrivals for {icao}")
        return flights

    def get_departures(
        self,
        airport: str,
        begin: Optional[datetime] = None,
        end: Optional[datetime] = None,
    ) -> list[RealFlightData]:
        """
        Get departures from an airport.

        Args:
            airport: Airport code (local or ICAO, e.g., "LGA" or "KLGA")
            begin: Start time (default: 2 hours ago)
            end: End time (default: now)

        Returns:
            List of flight data for departures
        """
        # Convert to ICAO if needed
        icao = AIRPORT_ICAO_MAP.get(airport.upper(), airport.upper())

        # Default time window: last 2 hours
        if end is None:
            end = datetime.now(timezone.utc)
        if begin is None:
            begin = end - timedelta(hours=2)

        # Check cache
        cache_key = f"departures_{icao}_{begin.timestamp()}_{end.timestamp()}"
        cached = self._cache.get(cache_key)
        if cached is not None:
            logger.debug(f"Using cached departures for {icao}")
            return cached

        # Make API request
        params = {
            "airport": icao,
            "begin": int(begin.timestamp()),
            "end": int(end.timestamp()),
        }

        data = self._make_request("/flights/departure", params)
        if data is None:
            return []

        # Parse response
        flights = self._parse_flights(data, FlightType.DEPARTURE)

        # Cache results
        self._cache.set(cache_key, flights)

        logger.info(f"Fetched {len(flights)} departures for {icao}")
        return flights

    def get_flights_between(
        self,
        origin: str,
        destination: str,
        begin: Optional[datetime] = None,
        end: Optional[datetime] = None,
    ) -> list[RealFlightData]:
        """
        Get flights between two airports.

        Fetches departures from origin and filters for destination.

        Args:
            origin: Origin airport code
            destination: Destination airport code
            begin: Start time
            end: End time

        Returns:
            List of flights from origin to destination
        """
        origin_icao = AIRPORT_ICAO_MAP.get(origin.upper(), origin.upper())
        dest_icao = AIRPORT_ICAO_MAP.get(destination.upper(), destination.upper())

        departures = self.get_departures(origin, begin, end)

        # Filter for flights to destination
        flights = [
            f for f in departures
            if f.destination and f.destination.upper() == dest_icao
        ]

        logger.info(f"Found {len(flights)} flights from {origin} to {destination}")
        return flights

    def get_current_state_vectors(
        self,
        bounds: Optional[tuple[float, float, float, float]] = None,
    ) -> list[RealFlightData]:
        """
        Get current state vectors (live aircraft positions).

        Args:
            bounds: Optional (lat_min, lat_max, lon_min, lon_max) bounding box

        Returns:
            List of current aircraft states
        """
        params: dict[str, Any] = {}

        if bounds:
            lat_min, lat_max, lon_min, lon_max = bounds
            params["lamin"] = lat_min
            params["lamax"] = lat_max
            params["lomin"] = lon_min
            params["lomax"] = lon_max

        data = self._make_request("/states/all", params)
        if data is None or "states" not in data:
            return []

        flights = []
        for state in data.get("states", []):
            if state is None or len(state) < 17:
                continue

            flight = RealFlightData(
                icao24=state[0] or "",
                callsign=state[1] or "",
                flight_type=FlightType.ARRIVAL,  # Unknown, default to arrival
                latitude=state[6],
                longitude=state[5],
                altitude_ft=state[7] * 3.28084 if state[7] else None,  # meters to feet
                ground_speed_kt=state[9] * 1.94384 if state[9] else None,  # m/s to knots
                track=state[10],
                vertical_speed_fpm=state[11] * 196.85 if state[11] else None,  # m/s to fpm
                on_ground=state[8] or False,
                origin=state[13],  # Origin country (not airport)
            )
            flights.append(flight)

        logger.info(f"Fetched {len(flights)} current state vectors")
        return flights

    def _parse_flights(
        self,
        data: list[dict[str, Any]],
        flight_type: FlightType,
    ) -> list[RealFlightData]:
        """Parse API response into RealFlightData objects."""
        flights = []

        for item in data:
            if not item:
                continue

            flight = RealFlightData(
                icao24=item.get("icao24", ""),
                callsign=item.get("callsign", ""),
                flight_type=flight_type,
                origin=item.get("estDepartureAirport"),
                destination=item.get("estArrivalAirport"),
                departure_time=self._parse_timestamp(item.get("firstSeen")),
                arrival_time=self._parse_timestamp(item.get("lastSeen")),
            )

            # Only include flights with valid callsigns
            if flight.callsign:
                flights.append(flight)

        return flights

    def _parse_timestamp(self, ts: Optional[int]) -> Optional[datetime]:
        """Parse Unix timestamp to datetime."""
        if ts is None:
            return None
        try:
            return datetime.fromtimestamp(ts, tz=timezone.utc)
        except (ValueError, OSError):
            return None

    def close(self) -> None:
        """Close the HTTP client."""
        self._client.close()

    def __enter__(self) -> "OpenSkyClient":
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()


class FlightDataService:
    """
    High-level service for fetching flight data for the simulator.

    Provides methods to get realistic flight schedules between
    implemented airports.
    """

    # NY Metro area airports
    NY_METRO_AIRPORTS = ["JFK", "LGA", "EWR", "TEB", "HPN", "FRG", "CDW"]

    # Major destination airports from LGA
    LGA_DESTINATIONS = [
        "ORD", "ATL", "DFW", "DEN", "LAX", "SFO", "MIA", "BOS",
        "DCA", "CLT", "DTW", "MSP", "PHX", "SEA", "PHL"
    ]

    def __init__(
        self,
        username: Optional[str] = None,
        password: Optional[str] = None,
    ):
        """Initialize flight data service."""
        self._client: Optional[OpenSkyClient] = None
        self._username = username
        self._password = password

    def _get_client(self) -> OpenSkyClient:
        """Get or create OpenSky client."""
        if self._client is None:
            self._client = OpenSkyClient(
                username=self._username,
                password=self._password,
            )
        return self._client

    def get_airport_traffic(
        self,
        airport: str,
        hours: int = 2,
    ) -> dict[str, list[RealFlightData]]:
        """
        Get all traffic to/from a specific airport.

        Args:
            airport: Airport code (e.g., "LGA", "JFK", "EWR")
            hours: Number of hours of historical data

        Returns:
            Dict with 'arrivals' and 'departures' lists
        """
        client = self._get_client()

        end = datetime.now(timezone.utc)
        begin = end - timedelta(hours=hours)

        return {
            "arrivals": client.get_arrivals(airport, begin, end),
            "departures": client.get_departures(airport, begin, end),
        }

    def get_lga_traffic(
        self,
        hours: int = 2,
    ) -> dict[str, list[RealFlightData]]:
        """
        Get all traffic to/from LGA.

        Args:
            hours: Number of hours of historical data

        Returns:
            Dict with 'arrivals' and 'departures' lists
        """
        return self.get_airport_traffic("LGA", hours)

    def get_jfk_traffic(
        self,
        hours: int = 2,
    ) -> dict[str, list[RealFlightData]]:
        """Get all traffic to/from JFK."""
        return self.get_airport_traffic("JFK", hours)

    def get_ewr_traffic(
        self,
        hours: int = 2,
    ) -> dict[str, list[RealFlightData]]:
        """Get all traffic to/from EWR."""
        return self.get_airport_traffic("EWR", hours)

    def get_teb_traffic(
        self,
        hours: int = 2,
    ) -> dict[str, list[RealFlightData]]:
        """Get all traffic to/from TEB (Teterboro)."""
        return self.get_airport_traffic("TEB", hours)

    def get_hpn_traffic(
        self,
        hours: int = 2,
    ) -> dict[str, list[RealFlightData]]:
        """Get all traffic to/from HPN (Westchester)."""
        return self.get_airport_traffic("HPN", hours)

    def get_frg_traffic(
        self,
        hours: int = 2,
    ) -> dict[str, list[RealFlightData]]:
        """Get all traffic to/from FRG (Republic)."""
        return self.get_airport_traffic("FRG", hours)

    def get_cdw_traffic(
        self,
        hours: int = 2,
    ) -> dict[str, list[RealFlightData]]:
        """Get all traffic to/from CDW (Caldwell)."""
        return self.get_airport_traffic("CDW", hours)

    def get_n90_traffic(
        self,
        hours: int = 2,
    ) -> dict[str, dict[str, list[RealFlightData]]]:
        """
        Get traffic for all N90 (NY TRACON) airports.

        Fetches arrivals and departures for JFK, LGA, EWR, TEB, HPN, FRG, CDW.

        Args:
            hours: Number of hours of historical data

        Returns:
            Dict mapping airport code to {'arrivals': [...], 'departures': [...]}
        """
        result = {}
        for airport in self.NY_METRO_AIRPORTS:
            result[airport] = self.get_airport_traffic(airport, hours)
        return result

    def get_n90_summary(
        self,
        hours: int = 2,
    ) -> dict[str, dict[str, int]]:
        """
        Get traffic summary for all N90 airports.

        Args:
            hours: Number of hours of historical data

        Returns:
            Dict with airport stats: {airport: {'arrivals': n, 'departures': n}}
        """
        traffic = self.get_n90_traffic(hours)
        summary = {}
        for airport, data in traffic.items():
            summary[airport] = {
                "arrivals": len(data["arrivals"]),
                "departures": len(data["departures"]),
                "total": len(data["arrivals"]) + len(data["departures"]),
            }
        return summary

    def get_flights_between_ny_airports(
        self,
        hours: int = 2,
    ) -> list[RealFlightData]:
        """
        Get flights between NY Metro airports.

        Returns flights between JFK, LGA, EWR, TEB, HPN.
        """
        client = self._get_client()

        end = datetime.now(timezone.utc)
        begin = end - timedelta(hours=hours)

        all_flights = []

        for origin in self.NY_METRO_AIRPORTS:
            departures = client.get_departures(origin, begin, end)
            for flight in departures:
                if flight.destination:
                    dest_local = ICAO_TO_LOCAL.get(
                        flight.destination.upper(),
                        flight.destination
                    )
                    if dest_local in self.NY_METRO_AIRPORTS:
                        all_flights.append(flight)

        logger.info(f"Found {len(all_flights)} flights between NY Metro airports")
        return all_flights

    def get_lga_routes_summary(
        self,
        hours: int = 4,
    ) -> dict[str, dict[str, int]]:
        """
        Get summary of routes to/from LGA.

        Returns:
            Dict with 'from_lga' and 'to_lga' route counts
        """
        traffic = self.get_lga_traffic(hours)

        from_lga: dict[str, int] = {}
        to_lga: dict[str, int] = {}

        for flight in traffic["departures"]:
            if flight.destination:
                dest = ICAO_TO_LOCAL.get(flight.destination, flight.destination)
                from_lga[dest] = from_lga.get(dest, 0) + 1

        for flight in traffic["arrivals"]:
            if flight.origin:
                origin = ICAO_TO_LOCAL.get(flight.origin, flight.origin)
                to_lga[origin] = to_lga.get(origin, 0) + 1

        return {
            "from_lga": dict(sorted(from_lga.items(), key=lambda x: -x[1])),
            "to_lga": dict(sorted(to_lga.items(), key=lambda x: -x[1])),
        }

    def close(self) -> None:
        """Close the client."""
        if self._client:
            self._client.close()
            self._client = None


def create_flight_data_service(
    username: Optional[str] = None,
    password: Optional[str] = None,
) -> FlightDataService:
    """Create a flight data service instance."""
    return FlightDataService(username=username, password=password)


# =============================================================================
# CONVENIENCE FUNCTIONS FOR QUICK DATA FETCH
# =============================================================================

def fetch_airport_flights(airport: str, hours: int = 2) -> dict[str, list[RealFlightData]]:
    """
    Quick fetch of traffic data for any airport.

    Args:
        airport: Airport code (e.g., "JFK", "LGA", "EWR")
        hours: Number of hours of historical data

    Returns:
        Dict with 'arrivals' and 'departures' lists
    """
    service = create_flight_data_service()
    try:
        return service.get_airport_traffic(airport, hours)
    finally:
        service.close()


def fetch_lga_flights(hours: int = 2) -> dict[str, list[RealFlightData]]:
    """Quick fetch of LGA (LaGuardia) traffic data."""
    return fetch_airport_flights("LGA", hours)


def fetch_jfk_flights(hours: int = 2) -> dict[str, list[RealFlightData]]:
    """Quick fetch of JFK (John F. Kennedy) traffic data."""
    return fetch_airport_flights("JFK", hours)


def fetch_ewr_flights(hours: int = 2) -> dict[str, list[RealFlightData]]:
    """Quick fetch of EWR (Newark) traffic data."""
    return fetch_airport_flights("EWR", hours)


def fetch_teb_flights(hours: int = 2) -> dict[str, list[RealFlightData]]:
    """Quick fetch of TEB (Teterboro) traffic data."""
    return fetch_airport_flights("TEB", hours)


def fetch_hpn_flights(hours: int = 2) -> dict[str, list[RealFlightData]]:
    """Quick fetch of HPN (Westchester County) traffic data."""
    return fetch_airport_flights("HPN", hours)


def fetch_frg_flights(hours: int = 2) -> dict[str, list[RealFlightData]]:
    """Quick fetch of FRG (Republic) traffic data."""
    return fetch_airport_flights("FRG", hours)


def fetch_cdw_flights(hours: int = 2) -> dict[str, list[RealFlightData]]:
    """Quick fetch of CDW (Essex County/Caldwell) traffic data."""
    return fetch_airport_flights("CDW", hours)


def fetch_n90_flights(hours: int = 2) -> dict[str, dict[str, list[RealFlightData]]]:
    """
    Quick fetch of traffic data for all N90 (NY TRACON) airports.

    Fetches data for: JFK, LGA, EWR, TEB, HPN, FRG, CDW

    Args:
        hours: Number of hours of historical data

    Returns:
        Dict mapping airport code to {'arrivals': [...], 'departures': [...]}

    Usage:
        from atcsim.data.pipelines.flights import fetch_n90_flights
        traffic = fetch_n90_flights(hours=2)
        for airport, data in traffic.items():
            print(f"{airport}: {len(data['arrivals'])} arr, {len(data['departures'])} dep")
    """
    service = create_flight_data_service()
    try:
        return service.get_n90_traffic(hours)
    finally:
        service.close()


def fetch_n90_summary(hours: int = 2) -> dict[str, dict[str, int]]:
    """
    Quick fetch of traffic summary for all N90 airports.

    Returns:
        Dict with counts: {airport: {'arrivals': n, 'departures': n, 'total': n}}

    Usage:
        from atcsim.data.pipelines.flights import fetch_n90_summary
        summary = fetch_n90_summary(hours=2)
        for airport, stats in summary.items():
            print(f"{airport}: {stats['total']} total operations")
    """
    service = create_flight_data_service()
    try:
        return service.get_n90_summary(hours)
    finally:
        service.close()
