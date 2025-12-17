"""
Scenario loading and traffic generation.

This module provides functionality for defining, loading, and executing
simulation scenarios with realistic air traffic patterns.
"""

from atcsim.scenario.definition import (
    AircraftMix,
    AircraftSpawnDefinition,
    ScenarioDefinition,
    ScenarioMetadata,
    ScenarioPhase,
    TrafficDefinition,
    TrafficDensity,
    TrafficPattern,
    TrafficType,
    WeatherConditions,
)
from atcsim.scenario.execution import (
    ExecutionProgress,
    ScenarioExecution,
    SpawnSchedule,
)
from atcsim.scenario.generator import (
    AircraftTypeProfile,
    CallsignGenerator,
    GeneratedSpawns,
    TrafficGenerator,
)
from atcsim.scenario.loader import (
    ScenarioConfig,
    ScenarioLoader,
    ScenarioLoadError,
)
from atcsim.scenario.replay import (
    AircraftSnapshot,
    Checkpoint,
    EventRecord,
    Recording,
    ScenarioRecorder,
    ScenarioReplayer,
)
from atcsim.scenario.statistics import (
    ConflictRecord,
    FlightOutcome,
    FlightStatistics,
    HandoffRecord,
    ScenarioStatistics,
    StatisticsCollector,
)

__all__ = [
    # Definition types
    "AircraftMix",
    "AircraftSpawnDefinition",
    "ScenarioDefinition",
    "ScenarioMetadata",
    "ScenarioPhase",
    "TrafficDefinition",
    "TrafficDensity",
    "TrafficPattern",
    "TrafficType",
    "WeatherConditions",
    # Loader
    "ScenarioConfig",
    "ScenarioLoader",
    "ScenarioLoadError",
    # Generator
    "AircraftTypeProfile",
    "CallsignGenerator",
    "GeneratedSpawns",
    "TrafficGenerator",
    # Execution
    "ExecutionProgress",
    "ScenarioExecution",
    "SpawnSchedule",
    # Statistics
    "ConflictRecord",
    "FlightOutcome",
    "FlightStatistics",
    "HandoffRecord",
    "ScenarioStatistics",
    "StatisticsCollector",
    # Replay
    "AircraftSnapshot",
    "Checkpoint",
    "EventRecord",
    "Recording",
    "ScenarioRecorder",
    "ScenarioReplayer",
]
