"""
Scenario definition data structures.

Core dataclasses for defining simulation scenarios, traffic patterns,
aircraft spawns, and weather conditions.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum, auto
from typing import Optional
from uuid import uuid4


class TrafficDensity(Enum):
    """Traffic density levels for scenario generation."""

    LIGHT = auto()  # ~10 aircraft/hour
    MODERATE = auto()  # ~25 aircraft/hour
    HEAVY = auto()  # ~45 aircraft/hour
    VERY_HEAVY = auto()  # ~60 aircraft/hour


class TrafficType(Enum):
    """Types of traffic patterns."""

    ARRIVAL_WAVE = auto()  # Concentrated arrival push
    DEPARTURE_WAVE = auto()  # Concentrated departure push
    BALANCED = auto()  # Even mix of arrivals/departures
    ARRIVAL_HEAVY = auto()  # More arrivals than departures
    DEPARTURE_HEAVY = auto()  # More departures than arrivals
    OVERNIGHT = auto()  # Minimal traffic, cargo/freight
    CUSTOM = auto()  # User-defined pattern


class AircraftMix(Enum):
    """Aircraft type mix profiles."""

    DOMESTIC = auto()  # B737, A320, regional jets
    INTERNATIONAL = auto()  # B777, B787, A350, wide-bodies
    MIXED = auto()  # Typical hub mix
    CARGO = auto()  # B767F, B777F, A300F
    REGIONAL = auto()  # CRJ, ERJ, turboprops
    GENERAL_AVIATION = auto()  # Light aircraft, business jets


class ScenarioPhase(Enum):
    """Lifecycle phases of a scenario execution."""

    CREATED = auto()  # Definition loaded, not started
    INITIALIZING = auto()  # Setting up world state
    RUNNING = auto()  # Active simulation
    PAUSED = auto()  # Temporarily suspended
    COMPLETED = auto()  # Normal completion
    FAILED = auto()  # Error occurred
    CANCELLED = auto()  # User cancelled


@dataclass
class WeatherConditions:
    """
    Weather conditions for scenario.

    Defines meteorological conditions affecting operations.
    """

    # Wind
    wind_direction: int = 0  # Degrees magnetic (0-360)
    wind_speed: int = 0  # Knots
    wind_gust: Optional[int] = None  # Knots

    # Visibility
    visibility_sm: float = 10.0  # Statute miles
    ceiling_ft: Optional[int] = None  # Feet AGL

    # Conditions
    precipitation: Optional[str] = None  # "RA", "SN", "TS", etc.
    sky_condition: str = "CLR"  # "CLR", "FEW", "SCT", "BKN", "OVC"

    # Pressure
    altimeter: float = 29.92  # Inches Hg

    # Temperature
    temperature_c: int = 15  # Celsius
    dewpoint_c: int = 10  # Celsius

    @property
    def is_ifr(self) -> bool:
        """Check if conditions are IFR (Instrument Flight Rules)."""
        if self.visibility_sm < 3.0:
            return True
        if self.ceiling_ft is not None and self.ceiling_ft < 1000:
            return True
        return False

    @property
    def is_vfr(self) -> bool:
        """Check if conditions are VFR (Visual Flight Rules)."""
        return not self.is_ifr

    @property
    def is_low_visibility(self) -> bool:
        """Check if conditions meet low visibility criteria."""
        if self.visibility_sm < 1.0:
            return True
        if self.ceiling_ft is not None and self.ceiling_ft < 200:
            return True
        return False

    def get_active_runways(self, available_runways: list[str]) -> list[str]:
        """
        Determine active runways based on wind direction.

        Simple implementation - returns runways roughly aligned with wind.
        In real scenarios, this would consider more factors.
        """
        # This is a placeholder - real implementation would need
        # runway heading data to properly align with wind
        return available_runways


@dataclass
class AircraftSpawnDefinition:
    """
    Definition for spawning a specific aircraft.

    Used for deterministic spawns or pre-planned traffic.
    """

    id: str = field(default_factory=lambda: str(uuid4()))

    # Identity
    callsign: str = ""
    aircraft_type: str = ""  # ICAO type: "B738", "A320"
    airline_icao: Optional[str] = None  # "AAL", "UAL"

    # Timing
    spawn_time: float = 0.0  # Simulation seconds from start
    scheduled_departure: Optional[datetime] = None
    scheduled_arrival: Optional[datetime] = None

    # Route
    departure_airport: str = ""
    destination_airport: str = ""
    alternate_airport: Optional[str] = None

    # Procedures
    sid: Optional[str] = None
    star: Optional[str] = None
    approach: Optional[str] = None
    departure_runway: Optional[str] = None
    arrival_runway: Optional[str] = None

    # Performance
    cruise_altitude: int = 35000  # Feet
    cruise_speed: int = 450  # Knots TAS

    # Initial state (for airborne spawns)
    initial_altitude: Optional[int] = None  # Feet
    initial_speed: Optional[int] = None  # Knots
    initial_position: Optional[tuple[float, float]] = None  # (lat, lon)
    initial_heading: Optional[int] = None  # Degrees

    # Spawn type
    spawn_airborne: bool = False  # True to spawn already in flight

    def __repr__(self) -> str:
        return (
            f"AircraftSpawn({self.callsign} {self.aircraft_type}, "
            f"t={self.spawn_time:.0f}s, {self.departure_airport}->{self.destination_airport})"
        )


@dataclass
class TrafficPattern:
    """
    Definition of a traffic pattern over time.

    Describes how aircraft should be generated during a time window.
    """

    id: str = field(default_factory=lambda: str(uuid4()))

    # Pattern type and timing
    traffic_type: TrafficType = TrafficType.BALANCED
    start_time: float = 0.0  # Simulation seconds from start
    end_time: float = 3600.0  # Default 1 hour

    # Volume
    density: TrafficDensity = TrafficDensity.MODERATE
    aircraft_count: Optional[int] = None  # Override for exact count

    # Aircraft mix
    aircraft_mix: AircraftMix = AircraftMix.MIXED

    # Airports (if not specified, use scenario airports)
    airports: list[str] = field(default_factory=list)
    excluded_airports: list[str] = field(default_factory=list)

    # Route constraints
    origin_airports: list[str] = field(default_factory=list)  # For arrivals
    destination_airports: list[str] = field(default_factory=list)  # For departures

    # Altitude constraints
    min_cruise_altitude: int = 20000
    max_cruise_altitude: int = 41000

    # Distribution (for wave patterns)
    wave_peak_offset: float = 0.5  # 0-1, when peak occurs in window
    wave_spread: float = 0.3  # 0-1, how spread out the wave is

    @property
    def duration(self) -> float:
        """Duration of this pattern in seconds."""
        return self.end_time - self.start_time

    def get_target_count(self) -> int:
        """Calculate target aircraft count based on density and duration."""
        if self.aircraft_count is not None:
            return self.aircraft_count

        # Aircraft per hour based on density
        hourly_rates = {
            TrafficDensity.LIGHT: 10,
            TrafficDensity.MODERATE: 25,
            TrafficDensity.HEAVY: 45,
            TrafficDensity.VERY_HEAVY: 60,
        }
        rate = hourly_rates.get(self.density, 25)
        return int(rate * self.duration / 3600.0)

    def __repr__(self) -> str:
        return (
            f"TrafficPattern({self.traffic_type.name}, "
            f"{self.start_time:.0f}-{self.end_time:.0f}s, "
            f"density={self.density.name})"
        )


@dataclass
class TrafficDefinition:
    """
    Complete traffic definition for a scenario.

    Combines static spawns with dynamic patterns.
    """

    # Pre-defined aircraft (deterministic spawns)
    aircraft_spawns: list[AircraftSpawnDefinition] = field(default_factory=list)

    # Traffic patterns (stochastic generation)
    patterns: list[TrafficPattern] = field(default_factory=list)

    # Global constraints
    max_concurrent_aircraft: int = 100
    min_spawn_interval: float = 30.0  # Minimum seconds between spawns

    # Callsign generation
    callsign_prefix: Optional[str] = None  # e.g., "AAL" for all American
    callsign_pool: list[str] = field(default_factory=list)  # Explicit callsigns

    # Fleet constraints
    aircraft_types: list[str] = field(default_factory=list)  # Allowed types
    excluded_types: list[str] = field(default_factory=list)

    @property
    def total_planned_spawns(self) -> int:
        """Total number of planned aircraft spawns."""
        pattern_spawns = sum(p.get_target_count() for p in self.patterns)
        return len(self.aircraft_spawns) + pattern_spawns

    def add_spawn(self, spawn: AircraftSpawnDefinition) -> None:
        """Add a pre-defined aircraft spawn."""
        self.aircraft_spawns.append(spawn)

    def add_pattern(self, pattern: TrafficPattern) -> None:
        """Add a traffic pattern."""
        self.patterns.append(pattern)

    def __repr__(self) -> str:
        return (
            f"TrafficDefinition(spawns={len(self.aircraft_spawns)}, "
            f"patterns={len(self.patterns)}, "
            f"planned={self.total_planned_spawns})"
        )


@dataclass
class ScenarioDefinition:
    """
    Complete scenario definition.

    Top-level container defining all aspects of a simulation scenario.
    """

    id: str = field(default_factory=lambda: str(uuid4()))

    # Metadata
    name: str = ""
    description: str = ""
    author: str = ""
    version: str = "1.0"
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    # Timing
    duration_seconds: float = 3600.0  # Default 1 hour
    start_time_utc: Optional[datetime] = None

    # Geography
    airports: list[str] = field(default_factory=list)  # Primary airports
    center_lat: float = 40.6413  # Default: JFK area
    center_lon: float = -73.7781
    radius_nm: float = 200.0  # Scenario coverage radius

    # Traffic
    traffic: TrafficDefinition = field(default_factory=TrafficDefinition)

    # Weather
    weather: WeatherConditions = field(default_factory=WeatherConditions)
    weather_evolution: bool = False  # Enable weather changes over time

    # Simulation parameters
    time_scale: float = 1.0  # 1.0 = real-time
    random_seed: Optional[int] = None  # For deterministic replay

    # Features
    enable_conflicts: bool = True
    enable_weather_effects: bool = True
    enable_atc_agents: bool = True

    # Tags for categorization
    tags: list[str] = field(default_factory=list)

    @property
    def is_deterministic(self) -> bool:
        """Check if scenario can be replayed deterministically."""
        return self.random_seed is not None

    @property
    def total_aircraft(self) -> int:
        """Total number of aircraft planned for scenario."""
        return self.traffic.total_planned_spawns

    def validate(self) -> list[str]:
        """
        Validate the scenario definition.

        Returns:
            List of validation errors (empty if valid)
        """
        errors = []

        if not self.name:
            errors.append("Scenario must have a name")

        if self.duration_seconds <= 0:
            errors.append("Duration must be positive")

        if not self.airports:
            errors.append("Scenario must include at least one airport")

        if self.time_scale <= 0:
            errors.append("Time scale must be positive")

        # Validate traffic patterns don't exceed scenario duration
        for pattern in self.traffic.patterns:
            if pattern.end_time > self.duration_seconds:
                errors.append(
                    f"Pattern {pattern.id} end time ({pattern.end_time}s) "
                    f"exceeds scenario duration ({self.duration_seconds}s)"
                )
            if pattern.start_time >= pattern.end_time:
                errors.append(
                    f"Pattern {pattern.id} start time must be before end time"
                )

        # Validate aircraft spawns
        for spawn in self.traffic.aircraft_spawns:
            if spawn.spawn_time > self.duration_seconds:
                errors.append(
                    f"Spawn {spawn.callsign} at {spawn.spawn_time}s "
                    f"exceeds scenario duration"
                )
            if not spawn.callsign:
                errors.append("All aircraft spawns must have callsigns")

        return errors

    def __repr__(self) -> str:
        return (
            f"ScenarioDefinition({self.name!r}, "
            f"duration={self.duration_seconds}s, "
            f"aircraft={self.total_aircraft})"
        )


@dataclass
class ScenarioMetadata:
    """
    Lightweight metadata about a scenario.

    Used for listing/browsing scenarios without loading full definitions.
    """

    id: str
    name: str
    description: str
    duration_seconds: float
    airports: list[str]
    aircraft_count: int
    tags: list[str]
    version: str
    created_at: datetime
    file_path: Optional[str] = None

    @classmethod
    def from_definition(
        cls, definition: ScenarioDefinition, file_path: Optional[str] = None
    ) -> "ScenarioMetadata":
        """Create metadata from a full definition."""
        return cls(
            id=definition.id,
            name=definition.name,
            description=definition.description,
            duration_seconds=definition.duration_seconds,
            airports=definition.airports,
            aircraft_count=definition.total_aircraft,
            tags=definition.tags,
            version=definition.version,
            created_at=definition.created_at,
            file_path=file_path,
        )

    def __repr__(self) -> str:
        return f"ScenarioMetadata({self.name!r}, {len(self.airports)} airports)"
