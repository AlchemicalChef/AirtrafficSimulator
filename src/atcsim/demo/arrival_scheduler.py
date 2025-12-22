"""
Arrival Scheduler for staggered aircraft spawning.

Creates new arrivals at configurable intervals to maintain
dynamic traffic flow during the demo simulation.
"""

from __future__ import annotations

import logging
import random
from dataclasses import dataclass, field
from typing import Optional, Callable, TYPE_CHECKING

from atcsim.entities.aircraft import (
    Aircraft,
    AircraftState,
    AircraftCategory,
    FlightPhase,
    Position3D,
    Velocity3D,
)

if TYPE_CHECKING:
    from atcsim.core.engine import SimulationEngine

logger = logging.getLogger(__name__)


# =============================================================================
# Airport Reference Points
# =============================================================================

# NY TRACON (N90)
JFK_POSITION = Position3D(latitude=40.6413, longitude=-73.7781, altitude_msl=13.0)
LGA_POSITION = Position3D(latitude=40.7769, longitude=-73.8740, altitude_msl=22.0)
EWR_POSITION = Position3D(latitude=40.6895, longitude=-74.1745, altitude_msl=18.0)
TEB_POSITION = Position3D(latitude=40.8501, longitude=-74.0608, altitude_msl=9.0)
HPN_POSITION = Position3D(latitude=41.0670, longitude=-73.7076, altitude_msl=439.0)
FRG_POSITION = Position3D(latitude=40.7288, longitude=-73.4134, altitude_msl=82.0)
CDW_POSITION = Position3D(latitude=40.8752, longitude=-74.2814, altitude_msl=173.0)

# Philadelphia TRACON
PHL_POSITION = Position3D(latitude=39.8721, longitude=-75.2411, altitude_msl=36.0)
PNE_POSITION = Position3D(latitude=40.0819, longitude=-75.0105, altitude_msl=120.0)
TTN_POSITION = Position3D(latitude=40.2767, longitude=-74.8135, altitude_msl=213.0)
ILG_POSITION = Position3D(latitude=39.6787, longitude=-75.6065, altitude_msl=79.0)

# Midwest / Great Lakes
DTW_POSITION = Position3D(latitude=42.2124, longitude=-83.3534, altitude_msl=645.0)
CLE_POSITION = Position3D(latitude=41.4117, longitude=-81.8498, altitude_msl=791.0)
PIT_POSITION = Position3D(latitude=40.4915, longitude=-80.2329, altitude_msl=1204.0)
IND_POSITION = Position3D(latitude=39.7173, longitude=-86.2944, altitude_msl=797.0)
CMH_POSITION = Position3D(latitude=39.9980, longitude=-82.8919, altitude_msl=815.0)
BUF_POSITION = Position3D(latitude=42.9405, longitude=-78.7322, altitude_msl=728.0)
DAY_POSITION = Position3D(latitude=39.9024, longitude=-84.2194, altitude_msl=1009.0)
CVG_POSITION = Position3D(latitude=39.0489, longitude=-84.6678, altitude_msl=896.0)

# All airport positions for lookup
AIRPORT_POSITIONS: dict[str, Position3D] = {
    # N90
    "JFK": JFK_POSITION, "LGA": LGA_POSITION, "EWR": EWR_POSITION,
    "TEB": TEB_POSITION, "HPN": HPN_POSITION, "FRG": FRG_POSITION, "CDW": CDW_POSITION,
    # PHL TRACON
    "PHL": PHL_POSITION, "PNE": PNE_POSITION, "TTN": TTN_POSITION, "ILG": ILG_POSITION,
    # Midwest
    "DTW": DTW_POSITION, "CLE": CLE_POSITION, "PIT": PIT_POSITION, "IND": IND_POSITION,
    "CMH": CMH_POSITION, "BUF": BUF_POSITION, "DAY": DAY_POSITION, "CVG": CVG_POSITION,
}


@dataclass
class ArrivalRoute:
    """Definition of an arrival route."""

    name: str
    initial_bearing: float  # Degrees - direction FROM which aircraft arrives
    initial_distance: float  # nm from destination
    initial_altitude: float  # feet MSL
    destination: str  # Airport code (JFK, LGA, EWR, PHL, DTW, etc.)

    def get_destination_position(self) -> Position3D:
        """Get the destination airport position."""
        return AIRPORT_POSITIONS.get(self.destination, JFK_POSITION)


# =============================================================================
# Arrival Routes by Area
# =============================================================================

# N90 (NY TRACON) arrival routes
ARRIVAL_ROUTES_N90 = [
    # JFK arrivals
    ArrivalRoute("CAMRN", 270, 60, 18000, "JFK"),   # From west
    ArrivalRoute("ROBER", 180, 55, 16000, "JFK"),   # From south
    ArrivalRoute("PARCH", 45, 65, 17000, "JFK"),    # From northeast
    ArrivalRoute("LENDY", 315, 50, 15000, "JFK"),   # From northwest

    # LGA arrivals
    ArrivalRoute("KORRY", 90, 45, 12000, "LGA"),    # From east
    ArrivalRoute("HAARP", 270, 50, 14000, "LGA"),   # From west
    ArrivalRoute("GLDMN", 0, 55, 15000, "LGA"),     # From north

    # EWR arrivals
    ArrivalRoute("MAZIE", 180, 60, 17000, "EWR"),   # From south
    ArrivalRoute("PENNS", 270, 55, 16000, "EWR"),   # From west
    ArrivalRoute("LANNA", 45, 50, 14000, "EWR"),    # From northeast

    # TEB arrivals (GA/Corporate)
    ArrivalRoute("TEBGA", 270, 35, 8000, "TEB"),    # From west
    ArrivalRoute("TEBNE", 45, 40, 9000, "TEB"),     # From northeast

    # HPN arrivals
    ArrivalRoute("HPNSE", 180, 40, 10000, "HPN"),   # From south
    ArrivalRoute("HPNNW", 315, 45, 11000, "HPN"),   # From northwest
]

# PHL TRACON arrival routes
ARRIVAL_ROUTES_PHL = [
    # PHL arrivals
    ArrivalRoute("BUNTS", 270, 55, 16000, "PHL"),   # From west (BUNTS3)
    ArrivalRoute("PAATS", 180, 50, 15000, "PHL"),   # From south
    ArrivalRoute("SLATT", 45, 60, 17000, "PHL"),    # From northeast (N90)
    ArrivalRoute("JIIMS", 0, 55, 16000, "PHL"),     # From north (NYC direction)

    # TTN arrivals (Trenton-Mercer)
    ArrivalRoute("TTNSW", 225, 35, 8000, "TTN"),    # From southwest
    ArrivalRoute("TTNNE", 45, 40, 9000, "TTN"),     # From northeast
]

# Midwest / Great Lakes arrival routes
ARRIVAL_ROUTES_MIDWEST = [
    # DTW arrivals (Delta hub)
    ArrivalRoute("CLVLN", 90, 65, 18000, "DTW"),    # From east (Cleveland direction)
    ArrivalRoute("HARWL", 135, 60, 17000, "DTW"),   # From southeast
    ArrivalRoute("PISTN", 270, 55, 16000, "DTW"),   # From west
    ArrivalRoute("SLINE", 180, 60, 17000, "DTW"),   # From south (IND direction)

    # CLE arrivals (United legacy hub)
    ArrivalRoute("BRWNZ", 90, 55, 15000, "CLE"),    # From east (BUF direction)
    ArrivalRoute("ZAAPA", 270, 60, 16000, "CLE"),   # From west (DTW direction)
    ArrivalRoute("MOONY", 180, 55, 15000, "CLE"),   # From south (CMH/PIT direction)

    # PIT arrivals
    ArrivalRoute("STBRY", 270, 50, 14000, "PIT"),   # From west (CLE direction)
    ArrivalRoute("CLSTN", 90, 55, 15000, "PIT"),    # From east (PHL direction)

    # IND arrivals
    ArrivalRoute("BRDGE", 90, 55, 15000, "IND"),    # From east
    ArrivalRoute("AMOTT", 270, 60, 16000, "IND"),   # From west
    ArrivalRoute("FRAKL", 0, 50, 14000, "IND"),     # From north (DTW direction)

    # CMH arrivals
    ArrivalRoute("DONON", 270, 50, 14000, "CMH"),   # From west
    ArrivalRoute("CLMBS", 90, 55, 15000, "CMH"),    # From east

    # BUF arrivals
    ArrivalRoute("STENT", 180, 50, 14000, "BUF"),   # From south (NYC direction)
    ArrivalRoute("DUNKS", 270, 55, 15000, "BUF"),   # From west (CLE direction)
    ArrivalRoute("RAYNR", 90, 45, 13000, "BUF"),    # From east

    # DAY arrivals
    ArrivalRoute("DAYTN", 270, 45, 13000, "DAY"),   # From west
    ArrivalRoute("DAYNE", 45, 50, 14000, "DAY"),    # From northeast

    # CVG arrivals
    ArrivalRoute("CVGSE", 135, 55, 15000, "CVG"),   # From southeast
    ArrivalRoute("CVGNW", 315, 50, 14000, "CVG"),   # From northwest
]

# Combined routes for default (N90)
ARRIVAL_ROUTES = ARRIVAL_ROUTES_N90

# Routes by area
ARRIVAL_ROUTES_BY_AREA = {
    "N90": ARRIVAL_ROUTES_N90,
    "PHL": ARRIVAL_ROUTES_PHL,
    "MIDWEST": ARRIVAL_ROUTES_MIDWEST,
    "NORTHEAST": ARRIVAL_ROUTES_N90 + ARRIVAL_ROUTES_PHL,
    "ALL": ARRIVAL_ROUTES_N90 + ARRIVAL_ROUTES_PHL + ARRIVAL_ROUTES_MIDWEST,
}


# =============================================================================
# Airline Definitions by Hub/Focus City
# =============================================================================

# Format: (ICAO, Name, Registration Prefix, Aircraft Types)
AIRLINES_BASE = [
    ("AAL", "American", "N", ["B738", "A321", "B77W"]),
    ("DAL", "Delta", "N", ["B739", "A320", "A333"]),
    ("UAL", "United", "N", ["B738", "A320", "B772"]),
    ("JBU", "JetBlue", "N", ["A320", "A321", "E190"]),
    ("SWA", "Southwest", "N", ["B738", "B737", "B38M"]),
    ("FFT", "Frontier", "N", ["A320", "A321"]),
    ("NKS", "Spirit", "N", ["A320", "A321"]),
    ("AAY", "Allegiant", "N", ["A320", "A319", "MD83"]),
    ("BAW", "British Airways", "G", ["B772", "A388"]),
    ("AFR", "Air France", "F", ["A359", "B77W"]),
    ("DLH", "Lufthansa", "D", ["A343", "B748"]),
]

# Regional carriers
AIRLINES_REGIONAL = [
    ("ENY", "Envoy Air", "N", ["E175", "CRJ7"]),      # American Eagle
    ("RPA", "Republic", "N", ["E175", "E170"]),       # American/Delta/United Eagle
    ("PDT", "Piedmont", "N", ["E145", "DH8D"]),       # American Eagle
    ("SKW", "SkyWest", "N", ["CRJ2", "E175"]),        # Delta/United Connection
    ("ASH", "Mesa", "N", ["E175", "CRJ9"]),           # United Express
]

# GA/Corporate
AIRLINES_GA = [
    ("N/A", "Private", "N", ["C172", "C182", "PA28", "BE36"]),
    ("EJA", "NetJets", "N", ["C56X", "C680", "GLF5"]),
    ("LXJ", "Flexjet", "N", ["LJ45", "CL35", "E55P"]),
]

# Airlines by hub/focus city - realistic distributions
AIRLINES_BY_AIRPORT = {
    # N90 Airports
    "JFK": [
        ("DAL", "Delta", "N", ["B739", "A320", "A333", "B764"]),  # Focus city
        ("JBU", "JetBlue", "N", ["A320", "A321", "E190"]),        # Hub
        ("AAL", "American", "N", ["B738", "A321", "B77W"]),
        ("BAW", "British Airways", "G", ["B772", "A388"]),
        ("AFR", "Air France", "F", ["A359", "B77W"]),
        ("DLH", "Lufthansa", "D", ["A343", "B748"]),
    ],
    "LGA": [
        ("DAL", "Delta", "N", ["B739", "A320", "A321"]),          # Focus city
        ("AAL", "American", "N", ["B738", "A321", "E190"]),
        ("UAL", "United", "N", ["B738", "A319"]),
        ("SWA", "Southwest", "N", ["B738", "B737"]),
        ("FFT", "Frontier", "N", ["A320", "A321"]),
    ],
    "EWR": [
        ("UAL", "United", "N", ["B738", "A320", "B772", "B789"]), # Hub
        ("DAL", "Delta", "N", ["B739", "A320"]),
        ("JBU", "JetBlue", "N", ["A320", "E190"]),
        ("SWA", "Southwest", "N", ["B738"]),
    ],

    # PHL TRACON
    "PHL": [
        ("AAL", "American", "N", ["A321", "B738", "A320", "B77W"]),  # Hub
        ("ENY", "Envoy Air", "N", ["E175", "CRJ7"]),                  # American Eagle
        ("RPA", "Republic", "N", ["E175"]),                           # American Eagle
        ("FFT", "Frontier", "N", ["A320", "A321"]),                   # Focus city
        ("SWA", "Southwest", "N", ["B738", "B737"]),
        ("NKS", "Spirit", "N", ["A320", "A321"]),
    ],

    # Midwest Airports
    "DTW": [
        ("DAL", "Delta", "N", ["A320", "B739", "A321", "B752", "A333"]),  # Hub
        ("NKS", "Spirit", "N", ["A320", "A321"]),                          # Focus city
        ("SWA", "Southwest", "N", ["B738", "B737"]),
        ("SKW", "SkyWest", "N", ["CRJ2", "E175"]),                        # Delta Connection
    ],
    "CLE": [
        ("UAL", "United", "N", ["B738", "A320", "A319"]),             # Legacy hub
        ("FFT", "Frontier", "N", ["A320", "A321"]),                   # Focus city
        ("SWA", "Southwest", "N", ["B738", "B737"]),
        ("NKS", "Spirit", "N", ["A320"]),
        ("AAL", "American", "N", ["A321", "E175"]),
    ],
    "PIT": [
        ("SWA", "Southwest", "N", ["B738", "B737", "B38M"]),          # Focus city
        ("AAL", "American", "N", ["A321", "A320", "E175"]),
        ("DAL", "Delta", "N", ["B738", "A320"]),
        ("UAL", "United", "N", ["B738", "A319"]),
        ("NKS", "Spirit", "N", ["A320"]),
    ],
    "IND": [
        ("DAL", "Delta", "N", ["B738", "A320"]),                      # Focus city
        ("SWA", "Southwest", "N", ["B738", "B737"]),
        ("AAL", "American", "N", ["A321", "E175"]),
        ("FFT", "Frontier", "N", ["A320"]),
        ("AAY", "Allegiant", "N", ["A320", "A319"]),
    ],
    "CMH": [
        ("AAL", "American", "N", ["A321", "A320", "E175"]),
        ("SWA", "Southwest", "N", ["B738", "B737"]),
        ("DAL", "Delta", "N", ["B738", "A320"]),
        ("UAL", "United", "N", ["B738", "A319"]),
        ("AAY", "Allegiant", "N", ["A320"]),
    ],
    "BUF": [
        ("JBU", "JetBlue", "N", ["A320", "A321", "E190"]),            # Focus city
        ("SWA", "Southwest", "N", ["B738", "B737"]),
        ("DAL", "Delta", "N", ["B738", "A320"]),
        ("UAL", "United", "N", ["A319", "E175"]),
        ("AAL", "American", "N", ["E175"]),
    ],
    "DAY": [
        ("AAL", "American", "N", ["E175", "CRJ7"]),
        ("DAL", "Delta", "N", ["CRJ9", "E175"]),
        ("UAL", "United", "N", ["E175"]),
        ("AAY", "Allegiant", "N", ["A320"]),
    ],
    "CVG": [
        ("DAL", "Delta", "N", ["A320", "B738", "CRJ9"]),              # Legacy hub
        ("AAY", "Allegiant", "N", ["A320", "A319"]),                  # Focus city
        ("AAL", "American", "N", ["E175"]),
        ("FFT", "Frontier", "N", ["A320"]),
    ],
}

# Default airlines (N90 mix)
AIRLINES = AIRLINES_BASE

# Wake turbulence categories by aircraft type
AIRCRAFT_CATEGORIES = {
    # Narrowbody / Large
    "B738": AircraftCategory.LARGE,
    "B739": AircraftCategory.LARGE,
    "B737": AircraftCategory.LARGE,
    "B38M": AircraftCategory.LARGE,  # 737 MAX 8
    "A319": AircraftCategory.LARGE,
    "A320": AircraftCategory.LARGE,
    "A321": AircraftCategory.LARGE,
    "A20N": AircraftCategory.LARGE,  # A320neo

    # Regional jets / Large
    "E175": AircraftCategory.LARGE,
    "E170": AircraftCategory.LARGE,
    "E190": AircraftCategory.LARGE,
    "E145": AircraftCategory.LARGE,
    "CRJ2": AircraftCategory.LARGE,
    "CRJ7": AircraftCategory.LARGE,
    "CRJ9": AircraftCategory.LARGE,

    # Turboprops / Small-Large
    "DH8D": AircraftCategory.LARGE,
    "AT76": AircraftCategory.LARGE,
    "AT72": AircraftCategory.LARGE,

    # Widebody / Heavy
    "B752": AircraftCategory.HEAVY,
    "B753": AircraftCategory.HEAVY,
    "B764": AircraftCategory.HEAVY,
    "B772": AircraftCategory.HEAVY,
    "B77W": AircraftCategory.HEAVY,
    "B789": AircraftCategory.HEAVY,
    "B78X": AircraftCategory.HEAVY,
    "B748": AircraftCategory.HEAVY,
    "A333": AircraftCategory.HEAVY,
    "A343": AircraftCategory.HEAVY,
    "A359": AircraftCategory.HEAVY,
    "A35K": AircraftCategory.HEAVY,

    # Super
    "A388": AircraftCategory.SUPER,
    "A380": AircraftCategory.SUPER,

    # Legacy (Spirit, Allegiant)
    "MD83": AircraftCategory.LARGE,
    "MD88": AircraftCategory.LARGE,

    # GA / Light
    "C172": AircraftCategory.LIGHT,
    "C182": AircraftCategory.LIGHT,
    "PA28": AircraftCategory.LIGHT,
    "BE36": AircraftCategory.LIGHT,

    # Corporate / Small
    "C56X": AircraftCategory.SMALL,
    "C680": AircraftCategory.SMALL,
    "GLF5": AircraftCategory.SMALL,
    "LJ45": AircraftCategory.SMALL,
    "CL35": AircraftCategory.SMALL,
    "E55P": AircraftCategory.SMALL,
    "C560": AircraftCategory.SMALL,

    # Military
    "C17": AircraftCategory.HEAVY,
}


@dataclass
class ScheduledArrival:
    """A scheduled arrival to be spawned."""

    spawn_time_seconds: float
    callsign: str
    aircraft_type: str
    category: AircraftCategory
    airline_icao: str
    registration: str
    route: ArrivalRoute
    spawned: bool = False


@dataclass
class ArrivalSchedulerConfig:
    """Configuration for the arrival scheduler."""

    # Spawn interval range (seconds)
    min_spawn_interval: float = 60.0   # Minimum 1 minute between spawns
    max_spawn_interval: float = 180.0  # Maximum 3 minutes between spawns

    # Maximum concurrent arrivals
    max_arrivals: int = 30

    # Pre-schedule this many arrivals ahead
    schedule_horizon: float = 600.0  # 10 minutes

    # Flight number range
    min_flight_number: int = 100
    max_flight_number: int = 999

    # Altitude variation
    altitude_variation: float = 2000.0  # +/- feet

    # Speed range for arrivals (knots)
    min_speed: float = 280.0
    max_speed: float = 340.0

    # Area selection - determines which routes and airlines to use
    area: str = "N90"  # "N90", "PHL", "MIDWEST", "NORTHEAST", or "ALL"

    # Use airport-specific airlines (realistic hub distributions)
    use_airport_airlines: bool = True

    @classmethod
    def for_area(cls, area: str, **kwargs) -> "ArrivalSchedulerConfig":
        """Create config for a specific area."""
        # Adjust max arrivals based on area size
        max_arrivals = {
            "N90": 30,
            "PHL": 20,
            "MIDWEST": 40,
            "NORTHEAST": 45,
            "ALL": 60,
        }.get(area, 30)

        return cls(area=area, max_arrivals=max_arrivals, **kwargs)


class ArrivalScheduler:
    """
    Schedules and spawns arrivals at staggered intervals.

    Creates realistic traffic flow by spawning new arrivals
    from various directions at configurable rates.

    Supports multiple areas:
    - N90: NY TRACON (JFK, LGA, EWR, TEB, HPN)
    - PHL: Philadelphia TRACON (PHL, TTN)
    - MIDWEST: Great Lakes (DTW, CLE, PIT, IND, CMH, BUF, DAY, CVG)
    - NORTHEAST: Combined N90 + PHL
    - ALL: All supported airports
    """

    def __init__(
        self,
        config: Optional[ArrivalSchedulerConfig] = None,
    ):
        """
        Initialize the arrival scheduler.

        Args:
            config: Scheduler configuration
        """
        self.config = config or ArrivalSchedulerConfig()

        # Get routes for the configured area
        self._routes = ARRIVAL_ROUTES_BY_AREA.get(
            self.config.area, ARRIVAL_ROUTES_N90
        )

        # Scheduled arrivals
        self._scheduled: list[ScheduledArrival] = []

        # Used callsigns to avoid duplicates
        self._used_callsigns: set[str] = set()

        # Used registration numbers
        self._used_registrations: set[str] = set()

        # Next spawn time
        self._next_spawn_time: float = 0.0

        # Callback when aircraft spawns
        self.on_aircraft_spawned: Optional[Callable[[Aircraft], None]] = None

        # Metrics
        self._total_spawned: int = 0
        self._route_usage: dict[str, int] = {}

        logger.info(
            f"ArrivalScheduler initialized for area={self.config.area} "
            f"with {len(self._routes)} routes"
        )

    def update(
        self,
        sim_time: float,
        current_aircraft: list[Aircraft],
    ) -> list[Aircraft]:
        """
        Update the scheduler and spawn any due aircraft.

        Args:
            sim_time: Current simulation time in seconds
            current_aircraft: List of current aircraft in simulation

        Returns:
            List of newly spawned aircraft
        """
        spawned = []

        # Count current arrivals (in-flight aircraft heading to destinations)
        arrival_count = sum(
            1 for ac in current_aircraft
            if ac.phase.is_airborne and ac.phase in (
                FlightPhase.DESCENT,
                FlightPhase.APPROACH,
                FlightPhase.FINAL_APPROACH,
                FlightPhase.CRUISE,  # Could be approaching
            )
        )

        # Schedule more arrivals if needed
        self._ensure_scheduled(sim_time, arrival_count)

        # Spawn any due arrivals
        for scheduled in self._scheduled:
            if scheduled.spawned:
                continue

            if sim_time >= scheduled.spawn_time_seconds:
                # Don't exceed max arrivals
                if arrival_count >= self.config.max_arrivals:
                    continue

                aircraft = self._spawn_arrival(scheduled)
                scheduled.spawned = True
                spawned.append(aircraft)
                arrival_count += 1
                self._total_spawned += 1

                # Track route usage
                route_name = scheduled.route.name
                self._route_usage[route_name] = self._route_usage.get(route_name, 0) + 1

                logger.info(
                    f"Spawned arrival: {scheduled.callsign} "
                    f"({scheduled.aircraft_type}) via {route_name} "
                    f"→ {scheduled.route.destination}"
                )

                if self.on_aircraft_spawned:
                    self.on_aircraft_spawned(aircraft)

        # Clean up old scheduled arrivals
        self._scheduled = [s for s in self._scheduled if not s.spawned]

        return spawned

    def _ensure_scheduled(self, sim_time: float, current_count: int) -> None:
        """Ensure we have enough arrivals scheduled."""
        # Calculate how many more we should schedule
        pending = len([s for s in self._scheduled if not s.spawned])
        horizon_end = sim_time + self.config.schedule_horizon

        # Schedule until we have enough or reach the horizon
        while pending < 10 and self._next_spawn_time < horizon_end:
            if current_count + pending >= self.config.max_arrivals:
                break

            arrival = self._create_scheduled_arrival(self._next_spawn_time)
            self._scheduled.append(arrival)
            pending += 1

            # Calculate next spawn time with some randomness
            interval = random.uniform(
                self.config.min_spawn_interval,
                self.config.max_spawn_interval,
            )
            self._next_spawn_time += interval

    def _create_scheduled_arrival(self, spawn_time: float) -> ScheduledArrival:
        """Create a scheduled arrival with appropriate airline for destination."""
        # Pick arrival route from the area's routes
        route = random.choice(self._routes)
        destination = route.destination

        # Get airline based on destination airport if using airport-specific airlines
        if self.config.use_airport_airlines and destination in AIRLINES_BY_AIRPORT:
            airline = random.choice(AIRLINES_BY_AIRPORT[destination])
        else:
            airline = random.choice(AIRLINES)

        airline_icao, _, reg_prefix, aircraft_types = airline

        # Generate unique callsign
        callsign = self._generate_callsign(airline_icao)

        # Pick aircraft type
        aircraft_type = random.choice(aircraft_types)
        category = AIRCRAFT_CATEGORIES.get(aircraft_type, AircraftCategory.LARGE)

        # Generate registration
        registration = self._generate_registration(reg_prefix)

        # Route was already selected at the start of this method

        return ScheduledArrival(
            spawn_time_seconds=spawn_time,
            callsign=callsign,
            aircraft_type=aircraft_type,
            category=category,
            airline_icao=airline_icao,
            registration=registration,
            route=route,
        )

    def _generate_callsign(self, airline_icao: str) -> str:
        """Generate a unique callsign."""
        for _ in range(100):  # Prevent infinite loop
            flight_num = random.randint(
                self.config.min_flight_number,
                self.config.max_flight_number,
            )
            callsign = f"{airline_icao}{flight_num}"
            if callsign not in self._used_callsigns:
                self._used_callsigns.add(callsign)
                return callsign

        # Fallback with suffix
        return f"{airline_icao}{random.randint(1000, 9999)}"

    def _generate_registration(self, prefix: str) -> str:
        """Generate a unique registration."""
        for _ in range(100):
            suffix = "".join(random.choices("ABCDEFGHJKLMNPRSTUVWXYZ", k=4))
            reg = f"{prefix}-{suffix}" if prefix != "N" else f"N{suffix}"
            if reg not in self._used_registrations:
                self._used_registrations.add(reg)
                return reg
        return f"{prefix}{random.randint(10000, 99999)}"

    def _spawn_arrival(self, scheduled: ScheduledArrival) -> Aircraft:
        """Create an Aircraft from a scheduled arrival."""
        route = scheduled.route
        dest_pos = route.get_destination_position()

        # Calculate initial position
        # The bearing is the direction FROM which the aircraft comes,
        # so we project from destination in that direction
        initial_pos = dest_pos.project(
            bearing=route.initial_bearing,
            distance_nm=route.initial_distance,
        )

        # Add altitude with some variation
        altitude = route.initial_altitude + random.uniform(
            -self.config.altitude_variation / 2,
            self.config.altitude_variation / 2,
        )
        initial_pos = Position3D(
            latitude=initial_pos.latitude,
            longitude=initial_pos.longitude,
            altitude_msl=altitude,
        )

        # Calculate heading toward destination
        heading = initial_pos.bearing_to(dest_pos)

        # Random speed within range
        speed = random.uniform(self.config.min_speed, self.config.max_speed)

        # Create aircraft in DESCENT or CRUISE phase depending on distance
        phase = FlightPhase.CRUISE if route.initial_distance > 50 else FlightPhase.DESCENT

        # Assign target altitude (destination field elevation + approach)
        assigned_altitude = 3000.0 if phase == FlightPhase.DESCENT else altitude

        return Aircraft(
            callsign=scheduled.callsign,
            aircraft_type=scheduled.aircraft_type,
            category=scheduled.category,
            airline_icao=scheduled.airline_icao,
            registration=scheduled.registration,
            state=AircraftState(
                position=initial_pos,
                velocity=Velocity3D(
                    ground_speed=speed,
                    vertical_speed=-1500 if phase == FlightPhase.DESCENT else 0,
                    track=heading,
                ),
                heading=heading,
                indicated_airspeed=speed - 30,  # TAS to IAS approximation
                fuel_remaining=random.randint(15000, 40000),
                gross_weight=random.randint(120000, 180000),
            ),
            phase=phase,
            squawk_code=self._generate_squawk(),
            assigned_altitude=assigned_altitude,
        )

    def _generate_squawk(self) -> str:
        """Generate a unique squawk code."""
        # Avoid special codes
        while True:
            code = f"{random.randint(0, 7)}{random.randint(0, 7)}{random.randint(0, 7)}{random.randint(0, 7)}"
            if code not in ("7500", "7600", "7700", "0000", "1200"):
                return code

    def pre_schedule(self, count: int, start_time: float = 0.0) -> None:
        """
        Pre-schedule a number of arrivals.

        Args:
            count: Number of arrivals to schedule
            start_time: Time to start scheduling from
        """
        self._next_spawn_time = start_time
        for _ in range(count):
            arrival = self._create_scheduled_arrival(self._next_spawn_time)
            self._scheduled.append(arrival)

            interval = random.uniform(
                self.config.min_spawn_interval,
                self.config.max_spawn_interval,
            )
            self._next_spawn_time += interval

    def add_existing_callsigns(self, callsigns: list[str]) -> None:
        """Add existing callsigns to avoid duplicates."""
        self._used_callsigns.update(callsigns)

    def get_scheduled(self) -> list[ScheduledArrival]:
        """Get list of scheduled arrivals."""
        return self._scheduled.copy()

    def get_metrics(self) -> dict:
        """Get scheduler metrics."""
        return {
            "total_spawned": self._total_spawned,
            "pending": len([s for s in self._scheduled if not s.spawned]),
            "route_usage": self._route_usage.copy(),
            "unique_callsigns": len(self._used_callsigns),
        }

    def inject_arrival(
        self,
        destination: str = "JFK",
        route_name: Optional[str] = None,
        airline_icao: Optional[str] = None,
        aircraft_type: Optional[str] = None,
    ) -> Optional[Aircraft]:
        """
        Inject a specific arrival immediately.

        Creates and spawns an arrival aircraft without waiting for
        the normal scheduling cycle. Useful for interactive control.

        Args:
            destination: Destination airport code (e.g., "JFK", "EWR")
            route_name: Optional specific arrival route name
            airline_icao: Optional airline ICAO code to use
            aircraft_type: Optional aircraft type to use

        Returns:
            The spawned Aircraft, or None if destination has no routes
        """
        # Find routes for this destination
        dest_routes = [r for r in self._routes if r.destination == destination]
        if not dest_routes:
            logger.warning(f"No routes found for destination: {destination}")
            return None

        # Select route
        if route_name:
            route = next((r for r in dest_routes if r.name == route_name), None)
            if not route:
                route = random.choice(dest_routes)
        else:
            route = random.choice(dest_routes)

        # Get airline based on destination airport
        if airline_icao:
            # Find airline with matching ICAO
            airline = None
            if destination in AIRLINES_BY_AIRPORT:
                airline = next(
                    (a for a in AIRLINES_BY_AIRPORT[destination] if a[0] == airline_icao),
                    None
                )
            if not airline:
                airline = next(
                    (a for a in AIRLINES if a[0] == airline_icao),
                    AIRLINES[0]
                )
        elif self.config.use_airport_airlines and destination in AIRLINES_BY_AIRPORT:
            airline = random.choice(AIRLINES_BY_AIRPORT[destination])
        else:
            airline = random.choice(AIRLINES)

        icao, _, reg_prefix, aircraft_types = airline

        # Generate unique callsign
        callsign = self._generate_callsign(icao)

        # Pick aircraft type
        if aircraft_type and aircraft_type in AIRCRAFT_CATEGORIES:
            ac_type = aircraft_type
        else:
            ac_type = random.choice(aircraft_types)

        category = AIRCRAFT_CATEGORIES.get(ac_type, AircraftCategory.LARGE)

        # Generate registration
        registration = self._generate_registration(reg_prefix)

        # Create scheduled arrival at time 0 (immediate spawn)
        scheduled = ScheduledArrival(
            spawn_time_seconds=0.0,
            callsign=callsign,
            aircraft_type=ac_type,
            category=category,
            airline_icao=icao,
            registration=registration,
            route=route,
        )

        # Spawn the aircraft
        aircraft = self._spawn_arrival(scheduled)
        self._total_spawned += 1

        # Track route usage
        self._route_usage[route.name] = self._route_usage.get(route.name, 0) + 1

        logger.info(
            f"Injected arrival: {callsign} ({ac_type}) via {route.name} -> {destination}"
        )

        if self.on_aircraft_spawned:
            self.on_aircraft_spawned(aircraft)

        return aircraft
