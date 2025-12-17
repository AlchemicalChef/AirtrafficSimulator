"""
Scenario loader with validation.

Loads scenario definitions from YAML/JSON files with Pydantic validation.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

import yaml
from pydantic import BaseModel, Field, field_validator, model_validator

from atcsim.scenario.definition import (
    AircraftMix,
    AircraftSpawnDefinition,
    ScenarioDefinition,
    ScenarioMetadata,
    TrafficDefinition,
    TrafficDensity,
    TrafficPattern,
    TrafficType,
    WeatherConditions,
)


class WeatherConfig(BaseModel):
    """Pydantic model for weather configuration."""

    wind_direction: int = Field(default=0, ge=0, le=360)
    wind_speed: int = Field(default=0, ge=0, le=100)
    wind_gust: Optional[int] = Field(default=None, ge=0, le=150)
    visibility_sm: float = Field(default=10.0, ge=0.0, le=50.0)
    ceiling_ft: Optional[int] = Field(default=None, ge=0, le=50000)
    precipitation: Optional[str] = None
    sky_condition: str = Field(default="CLR")
    altimeter: float = Field(default=29.92, ge=27.0, le=32.0)
    temperature_c: int = Field(default=15, ge=-60, le=60)
    dewpoint_c: int = Field(default=10, ge=-60, le=60)

    @field_validator("sky_condition")
    @classmethod
    def validate_sky_condition(cls, v: str) -> str:
        valid = {"CLR", "FEW", "SCT", "BKN", "OVC", "VV"}
        if v not in valid:
            raise ValueError(f"sky_condition must be one of {valid}")
        return v

    @field_validator("precipitation")
    @classmethod
    def validate_precipitation(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        valid = {"RA", "SN", "DZ", "TS", "FG", "BR", "HZ", "FU", "GR", "GS"}
        if v not in valid:
            raise ValueError(f"precipitation must be one of {valid}")
        return v

    def to_weather_conditions(self) -> WeatherConditions:
        """Convert to WeatherConditions dataclass."""
        return WeatherConditions(
            wind_direction=self.wind_direction,
            wind_speed=self.wind_speed,
            wind_gust=self.wind_gust,
            visibility_sm=self.visibility_sm,
            ceiling_ft=self.ceiling_ft,
            precipitation=self.precipitation,
            sky_condition=self.sky_condition,
            altimeter=self.altimeter,
            temperature_c=self.temperature_c,
            dewpoint_c=self.dewpoint_c,
        )


class AircraftSpawnConfig(BaseModel):
    """Pydantic model for aircraft spawn configuration."""

    callsign: str = Field(min_length=2, max_length=10)
    aircraft_type: str = Field(min_length=2, max_length=4)
    airline_icao: Optional[str] = Field(default=None, min_length=2, max_length=4)
    spawn_time: float = Field(default=0.0, ge=0.0)
    departure_airport: str = Field(min_length=3, max_length=4)
    destination_airport: str = Field(min_length=3, max_length=4)
    alternate_airport: Optional[str] = Field(default=None, min_length=3, max_length=4)
    sid: Optional[str] = None
    star: Optional[str] = None
    approach: Optional[str] = None
    departure_runway: Optional[str] = None
    arrival_runway: Optional[str] = None
    cruise_altitude: int = Field(default=35000, ge=1000, le=60000)
    cruise_speed: int = Field(default=450, ge=100, le=600)
    initial_altitude: Optional[int] = Field(default=None, ge=0, le=60000)
    initial_speed: Optional[int] = Field(default=None, ge=0, le=600)
    initial_position: Optional[tuple[float, float]] = None
    initial_heading: Optional[int] = Field(default=None, ge=0, le=360)
    spawn_airborne: bool = False

    @model_validator(mode="after")
    def validate_airborne_spawn(self) -> "AircraftSpawnConfig":
        """Validate airborne spawns have required fields."""
        if self.spawn_airborne:
            if self.initial_altitude is None:
                raise ValueError("Airborne spawns require initial_altitude")
            if self.initial_position is None:
                raise ValueError("Airborne spawns require initial_position")
        return self

    def to_spawn_definition(self) -> AircraftSpawnDefinition:
        """Convert to AircraftSpawnDefinition dataclass."""
        return AircraftSpawnDefinition(
            callsign=self.callsign,
            aircraft_type=self.aircraft_type,
            airline_icao=self.airline_icao,
            spawn_time=self.spawn_time,
            departure_airport=self.departure_airport,
            destination_airport=self.destination_airport,
            alternate_airport=self.alternate_airport,
            sid=self.sid,
            star=self.star,
            approach=self.approach,
            departure_runway=self.departure_runway,
            arrival_runway=self.arrival_runway,
            cruise_altitude=self.cruise_altitude,
            cruise_speed=self.cruise_speed,
            initial_altitude=self.initial_altitude,
            initial_speed=self.initial_speed,
            initial_position=self.initial_position,
            initial_heading=self.initial_heading,
            spawn_airborne=self.spawn_airborne,
        )


class TrafficPatternConfig(BaseModel):
    """Pydantic model for traffic pattern configuration."""

    traffic_type: str = Field(default="BALANCED")
    start_time: float = Field(default=0.0, ge=0.0)
    end_time: float = Field(default=3600.0, ge=0.0)
    density: str = Field(default="MODERATE")
    aircraft_count: Optional[int] = Field(default=None, ge=1)
    aircraft_mix: str = Field(default="MIXED")
    airports: list[str] = Field(default_factory=list)
    excluded_airports: list[str] = Field(default_factory=list)
    origin_airports: list[str] = Field(default_factory=list)
    destination_airports: list[str] = Field(default_factory=list)
    min_cruise_altitude: int = Field(default=20000, ge=1000, le=60000)
    max_cruise_altitude: int = Field(default=41000, ge=1000, le=60000)
    wave_peak_offset: float = Field(default=0.5, ge=0.0, le=1.0)
    wave_spread: float = Field(default=0.3, ge=0.0, le=1.0)

    @model_validator(mode="after")
    def validate_times(self) -> "TrafficPatternConfig":
        """Validate start_time is before end_time."""
        if self.start_time >= self.end_time:
            raise ValueError("start_time must be before end_time")
        return self

    @model_validator(mode="after")
    def validate_altitudes(self) -> "TrafficPatternConfig":
        """Validate altitude range."""
        if self.min_cruise_altitude > self.max_cruise_altitude:
            raise ValueError("min_cruise_altitude must not exceed max_cruise_altitude")
        return self

    def to_traffic_pattern(self) -> TrafficPattern:
        """Convert to TrafficPattern dataclass."""
        return TrafficPattern(
            traffic_type=TrafficType[self.traffic_type],
            start_time=self.start_time,
            end_time=self.end_time,
            density=TrafficDensity[self.density],
            aircraft_count=self.aircraft_count,
            aircraft_mix=AircraftMix[self.aircraft_mix],
            airports=self.airports,
            excluded_airports=self.excluded_airports,
            origin_airports=self.origin_airports,
            destination_airports=self.destination_airports,
            min_cruise_altitude=self.min_cruise_altitude,
            max_cruise_altitude=self.max_cruise_altitude,
            wave_peak_offset=self.wave_peak_offset,
            wave_spread=self.wave_spread,
        )


class TrafficConfig(BaseModel):
    """Pydantic model for traffic configuration."""

    aircraft_spawns: list[AircraftSpawnConfig] = Field(default_factory=list)
    patterns: list[TrafficPatternConfig] = Field(default_factory=list)
    max_concurrent_aircraft: int = Field(default=100, ge=1, le=1000)
    min_spawn_interval: float = Field(default=30.0, ge=0.0)
    callsign_prefix: Optional[str] = None
    callsign_pool: list[str] = Field(default_factory=list)
    aircraft_types: list[str] = Field(default_factory=list)
    excluded_types: list[str] = Field(default_factory=list)

    def to_traffic_definition(self) -> TrafficDefinition:
        """Convert to TrafficDefinition dataclass."""
        return TrafficDefinition(
            aircraft_spawns=[s.to_spawn_definition() for s in self.aircraft_spawns],
            patterns=[p.to_traffic_pattern() for p in self.patterns],
            max_concurrent_aircraft=self.max_concurrent_aircraft,
            min_spawn_interval=self.min_spawn_interval,
            callsign_prefix=self.callsign_prefix,
            callsign_pool=self.callsign_pool,
            aircraft_types=self.aircraft_types,
            excluded_types=self.excluded_types,
        )


class ScenarioConfig(BaseModel):
    """
    Pydantic model for scenario configuration.

    This is the root model for loading scenario files.
    """

    name: str = Field(min_length=1, max_length=100)
    description: str = Field(default="")
    author: str = Field(default="")
    version: str = Field(default="1.0")
    duration_seconds: float = Field(default=3600.0, ge=60.0, le=86400.0)
    start_time_utc: Optional[datetime] = None
    airports: list[str] = Field(min_length=1)
    center_lat: float = Field(default=40.6413, ge=-90.0, le=90.0)
    center_lon: float = Field(default=-73.7781, ge=-180.0, le=180.0)
    radius_nm: float = Field(default=200.0, ge=10.0, le=1000.0)
    traffic: TrafficConfig = Field(default_factory=TrafficConfig)
    weather: WeatherConfig = Field(default_factory=WeatherConfig)
    weather_evolution: bool = False
    time_scale: float = Field(default=1.0, ge=0.1, le=100.0)
    random_seed: Optional[int] = None
    enable_conflicts: bool = True
    enable_weather_effects: bool = True
    enable_atc_agents: bool = True
    tags: list[str] = Field(default_factory=list)

    @field_validator("airports")
    @classmethod
    def validate_airports(cls, v: list[str]) -> list[str]:
        for airport in v:
            if len(airport) < 3 or len(airport) > 4:
                raise ValueError(f"Invalid airport code: {airport}")
        return v

    def to_scenario_definition(self) -> ScenarioDefinition:
        """Convert to ScenarioDefinition dataclass."""
        return ScenarioDefinition(
            name=self.name,
            description=self.description,
            author=self.author,
            version=self.version,
            duration_seconds=self.duration_seconds,
            start_time_utc=self.start_time_utc,
            airports=self.airports,
            center_lat=self.center_lat,
            center_lon=self.center_lon,
            radius_nm=self.radius_nm,
            traffic=self.traffic.to_traffic_definition(),
            weather=self.weather.to_weather_conditions(),
            weather_evolution=self.weather_evolution,
            time_scale=self.time_scale,
            random_seed=self.random_seed,
            enable_conflicts=self.enable_conflicts,
            enable_weather_effects=self.enable_weather_effects,
            enable_atc_agents=self.enable_atc_agents,
            tags=self.tags,
        )


class ScenarioLoadError(Exception):
    """Error loading a scenario file."""

    def __init__(self, message: str, path: Optional[Path] = None, errors: Optional[list[str]] = None):
        self.path = path
        self.errors = errors or []
        super().__init__(message)


class ScenarioLoader:
    """
    Loads and validates scenario definitions from files.

    Supports both YAML and JSON formats.
    """

    def __init__(self, scenario_dir: Optional[Path] = None):
        """
        Initialize the loader.

        Args:
            scenario_dir: Default directory to search for scenarios
        """
        self.scenario_dir = scenario_dir
        self._cache: dict[str, ScenarioDefinition] = {}

    def load(self, path: Path | str) -> ScenarioDefinition:
        """
        Load a scenario from a file.

        Args:
            path: Path to scenario file (YAML or JSON)

        Returns:
            Validated ScenarioDefinition

        Raises:
            ScenarioLoadError: If file cannot be loaded or validation fails
        """
        path = Path(path)

        if not path.exists():
            raise ScenarioLoadError(f"Scenario file not found: {path}", path)

        try:
            raw_data = self._read_file(path)
            config = ScenarioConfig.model_validate(raw_data)
            definition = config.to_scenario_definition()

            # Validate the definition
            errors = definition.validate()
            if errors:
                raise ScenarioLoadError(
                    f"Scenario validation failed: {'; '.join(errors)}",
                    path,
                    errors,
                )

            return definition

        except yaml.YAMLError as e:
            raise ScenarioLoadError(f"Invalid YAML: {e}", path)
        except json.JSONDecodeError as e:
            raise ScenarioLoadError(f"Invalid JSON: {e}", path)
        except ValueError as e:
            raise ScenarioLoadError(f"Validation error: {e}", path)

    def load_cached(self, path: Path | str) -> ScenarioDefinition:
        """
        Load a scenario with caching.

        Subsequent calls for the same path return the cached definition.
        """
        path = Path(path)
        cache_key = str(path.resolve())

        if cache_key not in self._cache:
            self._cache[cache_key] = self.load(path)

        return self._cache[cache_key]

    def clear_cache(self) -> None:
        """Clear the scenario cache."""
        self._cache.clear()

    def _read_file(self, path: Path) -> dict[str, Any]:
        """Read and parse a scenario file."""
        content = path.read_text(encoding="utf-8")

        if path.suffix.lower() in (".yaml", ".yml"):
            return yaml.safe_load(content)
        elif path.suffix.lower() == ".json":
            return json.loads(content)
        else:
            # Try YAML first, then JSON
            try:
                return yaml.safe_load(content)
            except yaml.YAMLError:
                return json.loads(content)

    def list_scenarios(self, directory: Optional[Path] = None) -> list[ScenarioMetadata]:
        """
        List available scenarios in a directory.

        Args:
            directory: Directory to search (uses default if not specified)

        Returns:
            List of scenario metadata (lightweight summaries)
        """
        search_dir = directory or self.scenario_dir
        if search_dir is None:
            return []

        search_dir = Path(search_dir)
        if not search_dir.exists():
            return []

        scenarios = []
        for pattern in ("*.yaml", "*.yml", "*.json"):
            for path in search_dir.glob(pattern):
                try:
                    definition = self.load(path)
                    metadata = ScenarioMetadata.from_definition(definition, str(path))
                    scenarios.append(metadata)
                except ScenarioLoadError:
                    # Skip invalid scenarios
                    continue

        return sorted(scenarios, key=lambda s: s.name)

    def save(
        self,
        definition: ScenarioDefinition,
        path: Path | str,
        format: str = "yaml",
    ) -> None:
        """
        Save a scenario definition to a file.

        Args:
            definition: The scenario to save
            path: Output file path
            format: Output format ("yaml" or "json")

        Raises:
            ValueError: If format is not supported
        """
        path = Path(path)

        # Convert definition to dict
        data = self._definition_to_dict(definition)

        if format == "yaml":
            content = yaml.dump(data, default_flow_style=False, sort_keys=False)
        elif format == "json":
            content = json.dumps(data, indent=2, default=str)
        else:
            raise ValueError(f"Unsupported format: {format}")

        path.write_text(content, encoding="utf-8")

    def _definition_to_dict(self, definition: ScenarioDefinition) -> dict[str, Any]:
        """Convert a ScenarioDefinition to a serializable dict."""
        return {
            "name": definition.name,
            "description": definition.description,
            "author": definition.author,
            "version": definition.version,
            "duration_seconds": definition.duration_seconds,
            "start_time_utc": definition.start_time_utc.isoformat() if definition.start_time_utc else None,
            "airports": definition.airports,
            "center_lat": definition.center_lat,
            "center_lon": definition.center_lon,
            "radius_nm": definition.radius_nm,
            "traffic": self._traffic_to_dict(definition.traffic),
            "weather": self._weather_to_dict(definition.weather),
            "weather_evolution": definition.weather_evolution,
            "time_scale": definition.time_scale,
            "random_seed": definition.random_seed,
            "enable_conflicts": definition.enable_conflicts,
            "enable_weather_effects": definition.enable_weather_effects,
            "enable_atc_agents": definition.enable_atc_agents,
            "tags": definition.tags,
        }

    def _traffic_to_dict(self, traffic: TrafficDefinition) -> dict[str, Any]:
        """Convert TrafficDefinition to dict."""
        return {
            "aircraft_spawns": [
                {
                    "callsign": s.callsign,
                    "aircraft_type": s.aircraft_type,
                    "airline_icao": s.airline_icao,
                    "spawn_time": s.spawn_time,
                    "departure_airport": s.departure_airport,
                    "destination_airport": s.destination_airport,
                    "alternate_airport": s.alternate_airport,
                    "sid": s.sid,
                    "star": s.star,
                    "approach": s.approach,
                    "departure_runway": s.departure_runway,
                    "arrival_runway": s.arrival_runway,
                    "cruise_altitude": s.cruise_altitude,
                    "cruise_speed": s.cruise_speed,
                    "initial_altitude": s.initial_altitude,
                    "initial_speed": s.initial_speed,
                    "initial_position": s.initial_position,
                    "initial_heading": s.initial_heading,
                    "spawn_airborne": s.spawn_airborne,
                }
                for s in traffic.aircraft_spawns
            ],
            "patterns": [
                {
                    "traffic_type": p.traffic_type.name,
                    "start_time": p.start_time,
                    "end_time": p.end_time,
                    "density": p.density.name,
                    "aircraft_count": p.aircraft_count,
                    "aircraft_mix": p.aircraft_mix.name,
                    "airports": p.airports,
                    "excluded_airports": p.excluded_airports,
                    "origin_airports": p.origin_airports,
                    "destination_airports": p.destination_airports,
                    "min_cruise_altitude": p.min_cruise_altitude,
                    "max_cruise_altitude": p.max_cruise_altitude,
                    "wave_peak_offset": p.wave_peak_offset,
                    "wave_spread": p.wave_spread,
                }
                for p in traffic.patterns
            ],
            "max_concurrent_aircraft": traffic.max_concurrent_aircraft,
            "min_spawn_interval": traffic.min_spawn_interval,
            "callsign_prefix": traffic.callsign_prefix,
            "callsign_pool": traffic.callsign_pool,
            "aircraft_types": traffic.aircraft_types,
            "excluded_types": traffic.excluded_types,
        }

    def _weather_to_dict(self, weather: WeatherConditions) -> dict[str, Any]:
        """Convert WeatherConditions to dict."""
        return {
            "wind_direction": weather.wind_direction,
            "wind_speed": weather.wind_speed,
            "wind_gust": weather.wind_gust,
            "visibility_sm": weather.visibility_sm,
            "ceiling_ft": weather.ceiling_ft,
            "precipitation": weather.precipitation,
            "sky_condition": weather.sky_condition,
            "altimeter": weather.altimeter,
            "temperature_c": weather.temperature_c,
            "dewpoint_c": weather.dewpoint_c,
        }

    def __repr__(self) -> str:
        return f"ScenarioLoader(dir={self.scenario_dir}, cached={len(self._cache)})"
