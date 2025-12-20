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


# Airport reference points
JFK_POSITION = Position3D(latitude=40.6413, longitude=-73.7781, altitude_msl=13.0)
LGA_POSITION = Position3D(latitude=40.7769, longitude=-73.8740, altitude_msl=22.0)
EWR_POSITION = Position3D(latitude=40.6895, longitude=-74.1745, altitude_msl=18.0)


@dataclass
class ArrivalRoute:
    """Definition of an arrival route."""

    name: str
    initial_bearing: float  # Degrees - direction FROM which aircraft arrives
    initial_distance: float  # nm from destination
    initial_altitude: float  # feet MSL
    destination: str  # JFK, LGA, or EWR

    def get_destination_position(self) -> Position3D:
        """Get the destination airport position."""
        if self.destination == "LGA":
            return LGA_POSITION
        elif self.destination == "EWR":
            return EWR_POSITION
        else:
            return JFK_POSITION


# Pre-defined arrival routes
ARRIVAL_ROUTES = [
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
]


# Airline flight patterns
AIRLINES = [
    ("AAL", "American", "N", ["B738", "A321", "B77W"]),
    ("DAL", "Delta", "N", ["B739", "A320", "A333"]),
    ("UAL", "United", "N", ["B738", "A320", "B772"]),
    ("JBU", "JetBlue", "N", ["A320", "A321", "E190"]),
    ("SWA", "Southwest", "N", ["B738", "B737"]),
    ("FFT", "Frontier", "N", ["A320", "A321"]),
    ("NKS", "Spirit", "N", ["A320", "A321"]),
    ("BAW", "British Airways", "G", ["B772", "A388"]),
    ("AFR", "Air France", "F", ["A359", "B77W"]),
    ("DLH", "Lufthansa", "D", ["A343", "B748"]),
]

# Wake turbulence categories by aircraft type
AIRCRAFT_CATEGORIES = {
    "B738": AircraftCategory.LARGE,
    "B739": AircraftCategory.LARGE,
    "B737": AircraftCategory.LARGE,
    "A320": AircraftCategory.LARGE,
    "A321": AircraftCategory.LARGE,
    "E190": AircraftCategory.LARGE,
    "B772": AircraftCategory.HEAVY,
    "B77W": AircraftCategory.HEAVY,
    "B748": AircraftCategory.HEAVY,
    "A333": AircraftCategory.HEAVY,
    "A343": AircraftCategory.HEAVY,
    "A359": AircraftCategory.HEAVY,
    "A388": AircraftCategory.SUPER,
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


class ArrivalScheduler:
    """
    Schedules and spawns arrivals at staggered intervals.

    Creates realistic traffic flow by spawning new arrivals
    from various directions at configurable rates.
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
        """Create a scheduled arrival."""
        # Pick a random airline
        airline = random.choice(AIRLINES)
        airline_icao, _, reg_prefix, aircraft_types = airline

        # Generate unique callsign
        callsign = self._generate_callsign(airline_icao)

        # Pick aircraft type
        aircraft_type = random.choice(aircraft_types)
        category = AIRCRAFT_CATEGORIES.get(aircraft_type, AircraftCategory.LARGE)

        # Generate registration
        registration = self._generate_registration(reg_prefix)

        # Pick arrival route
        route = random.choice(ARRIVAL_ROUTES)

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
