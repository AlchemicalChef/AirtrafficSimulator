"""
Scenario execution management.

Manages the lifecycle of scenario execution, including aircraft spawning,
progress tracking, and engine integration.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Callable, Optional, TYPE_CHECKING

from atcsim.core.event_bus import EventBus, EventType, EventPriority, SimEvent
from atcsim.entities.aircraft import (
    Aircraft,
    AircraftCategory,
    AircraftConfiguration,
    AircraftState,
    FlightPhase,
    Position3D,
    Velocity3D,
)
from atcsim.entities.flight_plan import FlightPlan, FlightRules, FlightType
from atcsim.scenario.definition import (
    AircraftSpawnDefinition,
    ScenarioDefinition,
    ScenarioPhase,
)
from atcsim.scenario.generator import GeneratedSpawns, TrafficGenerator
from atcsim.scenario.statistics import ScenarioStatistics, StatisticsCollector

if TYPE_CHECKING:
    from atcsim.core.engine import SimulationEngine

logger = logging.getLogger(__name__)


# Aircraft category lookup by type code
AIRCRAFT_CATEGORIES: dict[str, AircraftCategory] = {
    # Super
    "A388": AircraftCategory.SUPER,
    # Heavy
    "B744": AircraftCategory.HEAVY,
    "B748": AircraftCategory.HEAVY,
    "B77L": AircraftCategory.HEAVY,
    "B77W": AircraftCategory.HEAVY,
    "B788": AircraftCategory.HEAVY,
    "B789": AircraftCategory.HEAVY,
    "A333": AircraftCategory.HEAVY,
    "A339": AircraftCategory.HEAVY,
    "A343": AircraftCategory.HEAVY,
    "A346": AircraftCategory.HEAVY,
    "A359": AircraftCategory.HEAVY,
    "MD11": AircraftCategory.HEAVY,
    # Large
    "B738": AircraftCategory.LARGE,
    "B739": AircraftCategory.LARGE,
    "B737": AircraftCategory.LARGE,
    "B752": AircraftCategory.LARGE,
    "B753": AircraftCategory.LARGE,
    "B763": AircraftCategory.LARGE,
    "B764": AircraftCategory.LARGE,
    "A319": AircraftCategory.LARGE,
    "A320": AircraftCategory.LARGE,
    "A321": AircraftCategory.LARGE,
    "A306": AircraftCategory.LARGE,
    "E190": AircraftCategory.LARGE,
    "E195": AircraftCategory.LARGE,
    # Small
    "E170": AircraftCategory.SMALL,
    "E175": AircraftCategory.SMALL,
    "CRJ7": AircraftCategory.SMALL,
    "CRJ9": AircraftCategory.SMALL,
    "DH8D": AircraftCategory.SMALL,
    "C510": AircraftCategory.SMALL,
    "C525": AircraftCategory.SMALL,
    "C56X": AircraftCategory.SMALL,
    # Light
    "C172": AircraftCategory.LIGHT,
    "C182": AircraftCategory.LIGHT,
    "C208": AircraftCategory.LIGHT,
    "BE36": AircraftCategory.LIGHT,
    "PA28": AircraftCategory.LIGHT,
}


@dataclass
class SpawnSchedule:
    """Scheduled aircraft spawn."""

    spawn: AircraftSpawnDefinition
    event_id: str
    scheduled: bool = False
    executed: bool = False


@dataclass
class ExecutionProgress:
    """Tracks scenario execution progress."""

    total_spawns: int = 0
    spawns_scheduled: int = 0
    spawns_executed: int = 0
    current_sim_time: float = 0.0
    duration: float = 0.0

    @property
    def progress_percent(self) -> float:
        """Execution progress as percentage."""
        if self.duration <= 0:
            return 0.0
        return min(100.0, (self.current_sim_time / self.duration) * 100.0)

    @property
    def spawn_percent(self) -> float:
        """Spawn progress as percentage."""
        if self.total_spawns <= 0:
            return 100.0
        return (self.spawns_executed / self.total_spawns) * 100.0


class ScenarioExecution:
    """
    Manages execution of a scenario on a simulation engine.

    Handles:
    - Traffic generation and spawn scheduling
    - Aircraft creation from spawn definitions
    - Statistics collection
    - Progress tracking
    """

    def __init__(
        self,
        scenario: ScenarioDefinition,
        engine: "SimulationEngine",
    ):
        """
        Initialize scenario execution.

        Args:
            scenario: The scenario to execute
            engine: The simulation engine to run on
        """
        self._scenario = scenario
        self._engine = engine
        self._event_bus = engine.event_bus

        # Phase tracking
        self._phase = ScenarioPhase.CREATED
        self._start_time: Optional[datetime] = None
        self._end_time: Optional[datetime] = None

        # Spawn management
        self._generator = TrafficGenerator(scenario.random_seed)
        self._spawns: GeneratedSpawns = GeneratedSpawns()
        self._schedule: dict[str, SpawnSchedule] = {}

        # Statistics
        self._stats_collector: Optional[StatisticsCollector] = None

        # Progress
        self._progress = ExecutionProgress(duration=scenario.duration_seconds)

        # Callbacks
        self._on_phase_change: list[Callable[[ScenarioPhase], None]] = []
        self._on_spawn: list[Callable[[Aircraft], None]] = []

        # Event subscription
        self._subscription_ids: list[str] = []

    @property
    def scenario(self) -> ScenarioDefinition:
        """The scenario being executed."""
        return self._scenario

    @property
    def phase(self) -> ScenarioPhase:
        """Current execution phase."""
        return self._phase

    @property
    def progress(self) -> ExecutionProgress:
        """Current execution progress."""
        return self._progress

    @property
    def statistics(self) -> Optional[ScenarioStatistics]:
        """Scenario statistics (available after start)."""
        if self._stats_collector:
            return self._stats_collector.stats
        return None

    def on_phase_change(self, callback: Callable[[ScenarioPhase], None]) -> None:
        """Register callback for phase changes."""
        self._on_phase_change.append(callback)

    def on_spawn(self, callback: Callable[[Aircraft], None]) -> None:
        """Register callback for aircraft spawns."""
        self._on_spawn.append(callback)

    async def initialize(self) -> None:
        """
        Initialize the scenario for execution.

        Generates traffic and schedules spawns.
        """
        if self._phase != ScenarioPhase.CREATED:
            raise RuntimeError(f"Cannot initialize from phase {self._phase.name}")

        self._set_phase(ScenarioPhase.INITIALIZING)

        try:
            # Validate scenario
            errors = self._scenario.validate()
            if errors:
                raise ValueError(f"Invalid scenario: {'; '.join(errors)}")

            # Generate traffic
            self._spawns = self._generator.generate(self._scenario)
            self._progress.total_spawns = len(self._spawns.spawns)

            logger.info(
                f"Generated {len(self._spawns.spawns)} aircraft for scenario "
                f"'{self._scenario.name}'"
            )

            # Set engine time scale
            self._engine.set_time_scale(self._scenario.time_scale)

            # Initialize statistics collector
            self._stats_collector = StatisticsCollector(
                self._event_bus,
                self._scenario.id,
                self._scenario.name,
            )

            self._set_phase(ScenarioPhase.CREATED)

        except Exception as e:
            self._set_phase(ScenarioPhase.FAILED)
            raise

    async def start(self) -> None:
        """
        Start scenario execution.

        Schedules all aircraft spawns and begins statistics collection.
        """
        if self._phase not in (ScenarioPhase.CREATED, ScenarioPhase.PAUSED):
            raise RuntimeError(f"Cannot start from phase {self._phase.name}")

        # Initialize if not done
        if self._progress.total_spawns == 0:
            await self.initialize()

        self._set_phase(ScenarioPhase.RUNNING)
        self._start_time = datetime.now(timezone.utc)

        # Start statistics collection
        if self._stats_collector:
            self._stats_collector.start()

        # Subscribe to simulation events
        self._subscribe_events()

        # Schedule all spawns
        self._schedule_spawns()

        # Start the engine if not running
        await self._engine.start()

        logger.info(f"Started scenario '{self._scenario.name}'")

    async def stop(self) -> None:
        """Stop scenario execution."""
        if self._phase not in (ScenarioPhase.RUNNING, ScenarioPhase.PAUSED):
            return

        self._set_phase(ScenarioPhase.CANCELLED)
        self._end_time = datetime.now(timezone.utc)

        # Stop statistics collection
        if self._stats_collector:
            self._stats_collector.stop()

        # Unsubscribe from events
        self._unsubscribe_events()

        # Cancel pending spawn events
        self._cancel_pending_spawns()

        logger.info(f"Stopped scenario '{self._scenario.name}'")

    def pause(self) -> None:
        """Pause scenario execution."""
        if self._phase == ScenarioPhase.RUNNING:
            self._engine.pause()
            self._set_phase(ScenarioPhase.PAUSED)

    def resume(self) -> None:
        """Resume scenario execution."""
        if self._phase == ScenarioPhase.PAUSED:
            self._engine.resume()
            self._set_phase(ScenarioPhase.RUNNING)

    def _set_phase(self, phase: ScenarioPhase) -> None:
        """Update phase and notify callbacks."""
        old_phase = self._phase
        self._phase = phase
        logger.debug(f"Scenario phase: {old_phase.name} -> {phase.name}")

        for callback in self._on_phase_change:
            try:
                callback(phase)
            except Exception as e:
                logger.error(f"Error in phase change callback: {e}")

    def _subscribe_events(self) -> None:
        """Subscribe to simulation events."""

        async def on_tick(event: SimEvent) -> None:
            self._on_tick(event)

        async def on_flight_complete(event: SimEvent) -> None:
            self._on_flight_complete(event)

        sub_id = self._event_bus.subscribe([EventType.SIM_TICK], on_tick)
        self._subscription_ids.append(sub_id)

        sub_id = self._event_bus.subscribe([EventType.FLIGHT_COMPLETE], on_flight_complete)
        self._subscription_ids.append(sub_id)

    def _unsubscribe_events(self) -> None:
        """Unsubscribe from all events."""
        for sub_id in self._subscription_ids:
            self._event_bus.unsubscribe(sub_id)
        self._subscription_ids.clear()

    def _schedule_spawns(self) -> None:
        """Schedule all aircraft spawns via the event bus."""
        base_time = self._engine.sim_time.epoch_seconds

        for spawn in self._spawns.spawns:
            event_id = self._event_bus.schedule_delayed(
                event_type=EventType.FLIGHT_CREATED,
                current_time=base_time,
                delay=spawn.spawn_time,
                source="scenario",
                data={"spawn_id": spawn.id},
                priority=EventPriority.NORMAL,
            )

            self._schedule[spawn.id] = SpawnSchedule(
                spawn=spawn,
                event_id=event_id,
                scheduled=True,
            )
            self._progress.spawns_scheduled += 1

        logger.info(f"Scheduled {self._progress.spawns_scheduled} aircraft spawns")

        # Subscribe to spawn events
        async def on_spawn_event(event: SimEvent) -> None:
            spawn_id = event.data.get("spawn_id")
            if spawn_id and spawn_id in self._schedule:
                await self._execute_spawn(spawn_id)

        sub_id = self._event_bus.subscribe(
            [EventType.FLIGHT_CREATED],
            on_spawn_event,
            filter_fn=lambda e: e.source == "scenario",
        )
        self._subscription_ids.append(sub_id)

    def _cancel_pending_spawns(self) -> None:
        """Cancel pending spawn events."""
        for schedule in self._schedule.values():
            if schedule.scheduled and not schedule.executed:
                self._event_bus.cancel(schedule.event_id)

    async def _execute_spawn(self, spawn_id: str) -> None:
        """Execute an aircraft spawn."""
        schedule = self._schedule.get(spawn_id)
        if not schedule or schedule.executed:
            return

        spawn = schedule.spawn
        schedule.executed = True
        self._progress.spawns_executed += 1

        # Create the aircraft
        aircraft = self._create_aircraft(spawn)

        # Add to engine
        try:
            self._engine.add_aircraft(aircraft)

            # Notify callbacks
            for callback in self._on_spawn:
                try:
                    callback(aircraft)
                except Exception as e:
                    logger.error(f"Error in spawn callback: {e}")

            logger.debug(f"Spawned aircraft {aircraft.callsign}")

        except ValueError as e:
            logger.warning(f"Failed to spawn {spawn.callsign}: {e}")

    def _create_aircraft(self, spawn: AircraftSpawnDefinition) -> Aircraft:
        """Create an Aircraft entity from a spawn definition."""
        # Determine category
        category = AIRCRAFT_CATEGORIES.get(spawn.aircraft_type, AircraftCategory.LARGE)

        # Create initial state
        if spawn.spawn_airborne and spawn.initial_position:
            # Airborne spawn
            position = Position3D(
                latitude=spawn.initial_position[0],
                longitude=spawn.initial_position[1],
                altitude_msl=float(spawn.initial_altitude or spawn.cruise_altitude),
            )
            velocity = Velocity3D(
                ground_speed=float(spawn.initial_speed or spawn.cruise_speed),
                vertical_speed=0.0,
                track=float(spawn.initial_heading or 0),
            )
            phase = FlightPhase.CRUISE
            configuration = AircraftConfiguration.CLEAN
        else:
            # Ground spawn - at departure airport
            # Use placeholder position (should be from airport data)
            position = Position3D(
                latitude=self._scenario.center_lat,
                longitude=self._scenario.center_lon,
                altitude_msl=0.0,
            )
            velocity = Velocity3D(
                ground_speed=0.0,
                vertical_speed=0.0,
                track=0.0,
            )
            phase = FlightPhase.PREFLIGHT
            configuration = AircraftConfiguration.CLEAN

        state = AircraftState(
            position=position,
            velocity=velocity,
            heading=float(spawn.initial_heading or 0),
            configuration=configuration,
        )

        # Create flight plan
        flight_plan = FlightPlan(
            callsign=spawn.callsign,
            aircraft_type=spawn.aircraft_type,
            flight_rules=FlightRules.IFR,
            flight_type=FlightType.SCHEDULED,
            departure_airport=spawn.departure_airport,
            destination_airport=spawn.destination_airport,
            alternate_airport=spawn.alternate_airport,
            sid=spawn.sid,
            star=spawn.star,
            approach=spawn.approach,
            departure_runway=spawn.departure_runway,
            arrival_runway=spawn.arrival_runway,
            cruise_altitude=spawn.cruise_altitude,
            cruise_speed=spawn.cruise_speed,
        )

        # Create aircraft
        aircraft = Aircraft(
            callsign=spawn.callsign,
            aircraft_type=spawn.aircraft_type,
            category=category,
            airline_icao=spawn.airline_icao,
            state=state,
            phase=phase,
            flight_plan_id=flight_plan.id,
        )

        return aircraft

    def _on_tick(self, event: SimEvent) -> None:
        """Handle simulation tick for progress tracking."""
        self._progress.current_sim_time = event.scheduled_time - self._engine.sim_time.epoch_seconds + self._progress.current_sim_time

        # Check if scenario is complete
        if self._progress.current_sim_time >= self._scenario.duration_seconds:
            if self._phase == ScenarioPhase.RUNNING:
                self._complete()

    def _on_flight_complete(self, event: SimEvent) -> None:
        """Handle flight completion."""
        # Check if all flights are done
        if (
            self._progress.spawns_executed >= self._progress.total_spawns
            and self._engine.world.active_flights == 0
            and self._phase == ScenarioPhase.RUNNING
        ):
            self._complete()

    def _complete(self) -> None:
        """Mark scenario as completed."""
        self._set_phase(ScenarioPhase.COMPLETED)
        self._end_time = datetime.now(timezone.utc)

        # Stop statistics collection
        if self._stats_collector:
            self._stats_collector.stop()

        self._unsubscribe_events()

        logger.info(
            f"Scenario '{self._scenario.name}' completed. "
            f"Spawned {self._progress.spawns_executed}/{self._progress.total_spawns} aircraft."
        )

    def get_summary(self) -> dict:
        """Get execution summary."""
        return {
            "scenario_id": self._scenario.id,
            "scenario_name": self._scenario.name,
            "phase": self._phase.name,
            "progress_percent": self._progress.progress_percent,
            "spawn_percent": self._progress.spawn_percent,
            "total_spawns": self._progress.total_spawns,
            "spawns_executed": self._progress.spawns_executed,
            "current_sim_time": self._progress.current_sim_time,
            "duration": self._scenario.duration_seconds,
            "start_time": self._start_time.isoformat() if self._start_time else None,
            "end_time": self._end_time.isoformat() if self._end_time else None,
        }

    def __repr__(self) -> str:
        return (
            f"ScenarioExecution({self._scenario.name!r}, "
            f"phase={self._phase.name}, "
            f"spawned={self._progress.spawns_executed}/{self._progress.total_spawns})"
        )
