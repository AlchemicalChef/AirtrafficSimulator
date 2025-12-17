"""
Traffic generation algorithms.

Generates realistic air traffic patterns based on scenario definitions,
using statistical distributions for timing and aircraft characteristics.
"""

from __future__ import annotations

import random
import string
from dataclasses import dataclass, field
from typing import Optional

from atcsim.scenario.definition import (
    AircraftMix,
    AircraftSpawnDefinition,
    ScenarioDefinition,
    TrafficDensity,
    TrafficPattern,
    TrafficType,
)


@dataclass
class AircraftTypeProfile:
    """Profile for generating aircraft of a specific type."""

    icao_type: str
    cruise_altitude_min: int
    cruise_altitude_max: int
    cruise_speed_min: int
    cruise_speed_max: int
    weight: float  # Relative probability weight


# Standard aircraft profiles by mix type
DOMESTIC_AIRCRAFT = [
    AircraftTypeProfile("B738", 30000, 39000, 440, 470, 35.0),
    AircraftTypeProfile("A320", 30000, 39000, 440, 470, 30.0),
    AircraftTypeProfile("B739", 32000, 41000, 440, 470, 15.0),
    AircraftTypeProfile("A321", 32000, 41000, 440, 470, 10.0),
    AircraftTypeProfile("E175", 28000, 37000, 400, 440, 5.0),
    AircraftTypeProfile("CRJ9", 28000, 37000, 400, 440, 5.0),
]

INTERNATIONAL_AIRCRAFT = [
    AircraftTypeProfile("B77W", 35000, 43000, 480, 520, 30.0),
    AircraftTypeProfile("A359", 35000, 43000, 480, 520, 25.0),
    AircraftTypeProfile("B789", 35000, 43000, 480, 520, 20.0),
    AircraftTypeProfile("B744", 33000, 41000, 460, 500, 10.0),
    AircraftTypeProfile("A388", 35000, 43000, 480, 510, 5.0),
    AircraftTypeProfile("B788", 35000, 43000, 480, 520, 10.0),
]

MIXED_AIRCRAFT = DOMESTIC_AIRCRAFT + [
    AircraftTypeProfile("B77W", 35000, 43000, 480, 520, 10.0),
    AircraftTypeProfile("B789", 35000, 43000, 480, 520, 8.0),
    AircraftTypeProfile("A359", 35000, 43000, 480, 520, 7.0),
]

CARGO_AIRCRAFT = [
    AircraftTypeProfile("B763", 33000, 41000, 450, 480, 30.0),
    AircraftTypeProfile("B77L", 35000, 43000, 480, 510, 25.0),
    AircraftTypeProfile("B744", 33000, 41000, 460, 500, 20.0),
    AircraftTypeProfile("A306", 31000, 39000, 440, 470, 15.0),
    AircraftTypeProfile("MD11", 33000, 41000, 460, 490, 10.0),
]

REGIONAL_AIRCRAFT = [
    AircraftTypeProfile("E175", 28000, 37000, 400, 440, 35.0),
    AircraftTypeProfile("E190", 28000, 37000, 420, 450, 25.0),
    AircraftTypeProfile("CRJ9", 28000, 37000, 400, 440, 20.0),
    AircraftTypeProfile("CRJ7", 26000, 35000, 380, 420, 10.0),
    AircraftTypeProfile("DH8D", 20000, 28000, 320, 360, 10.0),
]

GENERAL_AVIATION_AIRCRAFT = [
    AircraftTypeProfile("C172", 8000, 12000, 100, 130, 25.0),
    AircraftTypeProfile("C182", 10000, 14000, 130, 160, 20.0),
    AircraftTypeProfile("BE36", 12000, 18000, 160, 200, 15.0),
    AircraftTypeProfile("C208", 15000, 25000, 180, 220, 15.0),
    AircraftTypeProfile("C510", 30000, 41000, 380, 420, 15.0),
    AircraftTypeProfile("C525", 30000, 43000, 400, 450, 10.0),
]

AIRCRAFT_MIX_PROFILES: dict[AircraftMix, list[AircraftTypeProfile]] = {
    AircraftMix.DOMESTIC: DOMESTIC_AIRCRAFT,
    AircraftMix.INTERNATIONAL: INTERNATIONAL_AIRCRAFT,
    AircraftMix.MIXED: MIXED_AIRCRAFT,
    AircraftMix.CARGO: CARGO_AIRCRAFT,
    AircraftMix.REGIONAL: REGIONAL_AIRCRAFT,
    AircraftMix.GENERAL_AVIATION: GENERAL_AVIATION_AIRCRAFT,
}

# Common airline codes for callsign generation
AIRLINE_CODES = [
    "AAL", "UAL", "DAL", "SWA", "JBU", "ASA", "NKS", "FFT",
    "SKW", "RPA", "ENY", "PDT", "AWI", "EGF", "FDX", "UPS",
    "BAW", "DLH", "AFR", "KLM", "UAE", "SIA", "CPA", "ANA",
    "JAL", "QFA", "VIR", "EZY", "RYR", "IBE", "TAP", "SAS",
]


class CallsignGenerator:
    """
    Generates realistic airline callsigns.

    Supports both airline format (AAL123) and general aviation (N12345).
    """

    def __init__(self, random_gen: Optional[random.Random] = None):
        """
        Initialize the generator.

        Args:
            random_gen: Random generator for deterministic output
        """
        self._random = random_gen or random.Random()
        self._used_callsigns: set[str] = set()
        self._airline_counters: dict[str, int] = {}

    def generate(
        self,
        airline_icao: Optional[str] = None,
        prefix: Optional[str] = None,
        pool: Optional[list[str]] = None,
    ) -> str:
        """
        Generate a unique callsign.

        Args:
            airline_icao: Specific airline code (e.g., "AAL")
            prefix: Prefix to use for all callsigns
            pool: Pool of specific callsigns to choose from

        Returns:
            Unique callsign string
        """
        # Try from pool first
        if pool:
            available = [c for c in pool if c not in self._used_callsigns]
            if available:
                callsign = self._random.choice(available)
                self._used_callsigns.add(callsign)
                return callsign

        # Generate airline callsign
        if airline_icao or prefix:
            code = airline_icao or prefix or "N"
            callsign = self._generate_airline_callsign(code)
        else:
            # Random airline or N-number
            if self._random.random() < 0.85:  # 85% airline traffic
                code = self._random.choice(AIRLINE_CODES)
                callsign = self._generate_airline_callsign(code)
            else:
                callsign = self._generate_n_number()

        self._used_callsigns.add(callsign)
        return callsign

    def _generate_airline_callsign(self, airline_code: str) -> str:
        """Generate an airline-format callsign."""
        # Initialize counter if needed
        if airline_code not in self._airline_counters:
            self._airline_counters[airline_code] = self._random.randint(1, 999)

        # Find next available flight number
        for _ in range(1000):
            self._airline_counters[airline_code] += 1
            if self._airline_counters[airline_code] > 9999:
                self._airline_counters[airline_code] = 1

            callsign = f"{airline_code}{self._airline_counters[airline_code]}"
            if callsign not in self._used_callsigns:
                return callsign

        # Fallback with random suffix
        return f"{airline_code}{self._random.randint(1, 9999)}"

    def _generate_n_number(self) -> str:
        """Generate an N-number format callsign (general aviation)."""
        for _ in range(100):
            # Format: N + 1-5 digits + optional letters
            num_part = str(self._random.randint(1, 99999))
            if len(num_part) < 5 and self._random.random() < 0.5:
                letters = "".join(self._random.choices(string.ascii_uppercase, k=2))
                callsign = f"N{num_part}{letters}"
            else:
                callsign = f"N{num_part}"

            if callsign not in self._used_callsigns:
                return callsign

        return f"N{self._random.randint(10000, 99999)}"

    def reset(self) -> None:
        """Reset used callsigns (for new scenario)."""
        self._used_callsigns.clear()
        self._airline_counters.clear()


@dataclass
class GeneratedSpawns:
    """Container for generated aircraft spawns."""

    spawns: list[AircraftSpawnDefinition] = field(default_factory=list)
    total_generated: int = 0
    by_pattern: dict[str, int] = field(default_factory=dict)

    def add(self, spawn: AircraftSpawnDefinition, pattern_id: Optional[str] = None) -> None:
        """Add a generated spawn."""
        self.spawns.append(spawn)
        self.total_generated += 1
        if pattern_id:
            self.by_pattern[pattern_id] = self.by_pattern.get(pattern_id, 0) + 1


class TrafficGenerator:
    """
    Generates aircraft spawns based on traffic patterns.

    Uses beta distributions for wave patterns to create realistic
    arrival/departure rushes with concentrated peaks.
    """

    def __init__(self, random_seed: Optional[int] = None):
        """
        Initialize the generator.

        Args:
            random_seed: Seed for deterministic generation
        """
        self._seed = random_seed
        self._random = random.Random(random_seed)
        self._callsign_gen = CallsignGenerator(self._random)

    def generate(self, scenario: ScenarioDefinition) -> GeneratedSpawns:
        """
        Generate all aircraft spawns for a scenario.

        Args:
            scenario: The scenario definition

        Returns:
            GeneratedSpawns containing all generated aircraft
        """
        result = GeneratedSpawns()

        # Include pre-defined spawns
        for spawn in scenario.traffic.aircraft_spawns:
            result.add(spawn)

        # Generate spawns from patterns
        for pattern in scenario.traffic.patterns:
            self._generate_pattern_spawns(pattern, scenario, result)

        # Sort by spawn time
        result.spawns.sort(key=lambda s: s.spawn_time)

        return result

    def _generate_pattern_spawns(
        self,
        pattern: TrafficPattern,
        scenario: ScenarioDefinition,
        result: GeneratedSpawns,
    ) -> None:
        """Generate spawns for a single traffic pattern."""
        target_count = pattern.get_target_count()
        spawn_times = self._generate_spawn_times(pattern, target_count)

        # Get aircraft profiles for this mix
        profiles = AIRCRAFT_MIX_PROFILES.get(pattern.aircraft_mix, MIXED_AIRCRAFT)
        if scenario.traffic.aircraft_types:
            profiles = [p for p in profiles if p.icao_type in scenario.traffic.aircraft_types]
        if scenario.traffic.excluded_types:
            profiles = [p for p in profiles if p.icao_type not in scenario.traffic.excluded_types]

        # Determine airports
        airports = pattern.airports or scenario.airports
        origin_airports = pattern.origin_airports or airports
        destination_airports = pattern.destination_airports or airports

        for spawn_time in spawn_times:
            spawn = self._generate_single_spawn(
                pattern=pattern,
                scenario=scenario,
                spawn_time=spawn_time,
                profiles=profiles,
                origin_airports=origin_airports,
                destination_airports=destination_airports,
            )
            if spawn:
                result.add(spawn, pattern.id)

    def _generate_spawn_times(self, pattern: TrafficPattern, count: int) -> list[float]:
        """
        Generate spawn times using appropriate distribution.

        Uses beta distribution for wave patterns to create realistic
        traffic concentration around peak times.
        """
        if count <= 0:
            return []

        duration = pattern.duration
        times: list[float] = []

        if pattern.traffic_type in (TrafficType.ARRIVAL_WAVE, TrafficType.DEPARTURE_WAVE):
            # Beta distribution for wave patterns
            # Shape parameters control the peak location and spread
            alpha = pattern.wave_peak_offset * 5 + 1
            beta = (1 - pattern.wave_peak_offset) * 5 + 1

            for _ in range(count):
                # Generate beta-distributed value (0-1)
                raw = self._random.betavariate(alpha, beta)
                # Add some noise based on spread
                noise = self._random.gauss(0, pattern.wave_spread * 0.1)
                normalized = max(0.0, min(1.0, raw + noise))
                time = pattern.start_time + normalized * duration
                times.append(time)

        elif pattern.traffic_type == TrafficType.BALANCED:
            # Uniform distribution for balanced traffic
            for _ in range(count):
                time = pattern.start_time + self._random.uniform(0, duration)
                times.append(time)

        elif pattern.traffic_type in (TrafficType.ARRIVAL_HEAVY, TrafficType.DEPARTURE_HEAVY):
            # Slightly weighted toward start or end of window
            for _ in range(count):
                base = self._random.uniform(0, duration)
                # Bias toward arrivals (earlier) or departures (later)
                if pattern.traffic_type == TrafficType.ARRIVAL_HEAVY:
                    base = base ** 1.3  # Slight bias toward start
                else:
                    base = 1 - (1 - base) ** 1.3  # Slight bias toward end
                time = pattern.start_time + base * duration
                times.append(time)

        elif pattern.traffic_type == TrafficType.OVERNIGHT:
            # Very sparse, random timing
            for _ in range(count):
                time = pattern.start_time + self._random.uniform(0, duration)
                times.append(time)

        else:  # CUSTOM or unknown
            # Default to uniform
            for _ in range(count):
                time = pattern.start_time + self._random.uniform(0, duration)
                times.append(time)

        return sorted(times)

    def _generate_single_spawn(
        self,
        pattern: TrafficPattern,
        scenario: ScenarioDefinition,
        spawn_time: float,
        profiles: list[AircraftTypeProfile],
        origin_airports: list[str],
        destination_airports: list[str],
    ) -> Optional[AircraftSpawnDefinition]:
        """Generate a single aircraft spawn."""
        if not profiles or not origin_airports or not destination_airports:
            return None

        # Select aircraft type by weight
        profile = self._select_weighted_profile(profiles)

        # Generate callsign
        airline_icao = None
        if pattern.aircraft_mix not in (AircraftMix.GENERAL_AVIATION,):
            airline_icao = self._random.choice(AIRLINE_CODES)

        callsign = self._callsign_gen.generate(
            airline_icao=airline_icao,
            prefix=scenario.traffic.callsign_prefix,
            pool=scenario.traffic.callsign_pool,
        )

        # Select airports
        if pattern.traffic_type in (TrafficType.ARRIVAL_WAVE, TrafficType.ARRIVAL_HEAVY):
            # Arrivals: destination is one of pattern airports
            departure = self._random.choice(origin_airports)
            destination = self._random.choice(destination_airports)
            # Avoid same airport
            if departure == destination and len(origin_airports) > 1:
                departure = self._random.choice([a for a in origin_airports if a != destination])
        elif pattern.traffic_type in (TrafficType.DEPARTURE_WAVE, TrafficType.DEPARTURE_HEAVY):
            # Departures: departure is one of pattern airports
            departure = self._random.choice(origin_airports)
            destination = self._random.choice(destination_airports)
            if departure == destination and len(destination_airports) > 1:
                destination = self._random.choice([a for a in destination_airports if a != departure])
        else:
            # Balanced: random pairing
            departure = self._random.choice(origin_airports)
            destination = self._random.choice(destination_airports)
            if departure == destination:
                # Try to find different airports
                all_airports = list(set(origin_airports) | set(destination_airports))
                if len(all_airports) > 1:
                    destination = self._random.choice([a for a in all_airports if a != departure])

        # Select cruise altitude within constraints
        alt_min = max(profile.cruise_altitude_min, pattern.min_cruise_altitude)
        alt_max = min(profile.cruise_altitude_max, pattern.max_cruise_altitude)
        if alt_min > alt_max:
            alt_min, alt_max = profile.cruise_altitude_min, profile.cruise_altitude_max
        cruise_altitude = self._random.randint(alt_min // 1000, alt_max // 1000) * 1000

        # Select cruise speed
        cruise_speed = self._random.randint(profile.cruise_speed_min, profile.cruise_speed_max)

        return AircraftSpawnDefinition(
            callsign=callsign,
            aircraft_type=profile.icao_type,
            airline_icao=airline_icao,
            spawn_time=spawn_time,
            departure_airport=departure,
            destination_airport=destination,
            cruise_altitude=cruise_altitude,
            cruise_speed=cruise_speed,
            spawn_airborne=False,  # Ground spawns by default
        )

    def _select_weighted_profile(self, profiles: list[AircraftTypeProfile]) -> AircraftTypeProfile:
        """Select an aircraft profile by weight."""
        total_weight = sum(p.weight for p in profiles)
        r = self._random.uniform(0, total_weight)

        cumulative = 0.0
        for profile in profiles:
            cumulative += profile.weight
            if r <= cumulative:
                return profile

        return profiles[-1]  # Fallback

    def reset(self) -> None:
        """Reset generator state for a new scenario."""
        self._random = random.Random(self._seed)
        self._callsign_gen = CallsignGenerator(self._random)

    def __repr__(self) -> str:
        return f"TrafficGenerator(seed={self._seed})"
