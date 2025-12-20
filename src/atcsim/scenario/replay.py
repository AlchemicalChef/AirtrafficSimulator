"""
Scenario recording and replay.

Provides checkpointing and deterministic replay capabilities for
scenario executions.
"""

from __future__ import annotations

import gzip
import json
import logging
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional, TYPE_CHECKING

from atcsim.core.event_bus import EventBus, EventType, SimEvent
from atcsim.entities.aircraft import (
    Aircraft,
    AircraftCategory,
    AircraftConfiguration,
    AircraftState,
    FlightPhase,
    Position3D,
    Velocity3D,
)
from atcsim.scenario.definition import ScenarioDefinition

if TYPE_CHECKING:
    from atcsim.core.engine import SimulationEngine

logger = logging.getLogger(__name__)


@dataclass
class AircraftSnapshot:
    """Snapshot of an aircraft's state at a point in time."""

    callsign: str
    aircraft_type: str
    category: str
    phase: str

    # Position
    latitude: float
    longitude: float
    altitude_msl: float

    # Velocity
    ground_speed: float
    vertical_speed: float
    track: float
    heading: float

    # Flight plan info
    flight_plan_id: Optional[str] = None
    departure_airport: Optional[str] = None
    destination_airport: Optional[str] = None

    # ATC assignments
    squawk_code: str = "1200"
    assigned_altitude: Optional[int] = None
    assigned_heading: Optional[int] = None
    assigned_speed: Optional[int] = None

    @classmethod
    def from_aircraft(cls, aircraft: Aircraft) -> "AircraftSnapshot":
        """Create snapshot from an Aircraft entity."""
        return cls(
            callsign=aircraft.callsign,
            aircraft_type=aircraft.aircraft_type,
            category=aircraft.category.name,
            phase=aircraft.phase.name,
            latitude=aircraft.state.position.latitude,
            longitude=aircraft.state.position.longitude,
            altitude_msl=aircraft.state.position.altitude_msl,
            ground_speed=aircraft.state.velocity.ground_speed,
            vertical_speed=aircraft.state.velocity.vertical_speed,
            track=aircraft.state.velocity.track,
            heading=aircraft.state.heading,
            flight_plan_id=aircraft.flight_plan_id,
            squawk_code=aircraft.squawk_code,
            assigned_altitude=aircraft.assigned_altitude,
            assigned_heading=aircraft.assigned_heading,
            assigned_speed=aircraft.assigned_speed,
        )

    def to_aircraft(self) -> Aircraft:
        """Restore Aircraft from snapshot."""
        position = Position3D(
            latitude=self.latitude,
            longitude=self.longitude,
            altitude_msl=self.altitude_msl,
        )
        velocity = Velocity3D(
            ground_speed=self.ground_speed,
            vertical_speed=self.vertical_speed,
            track=self.track,
        )
        state = AircraftState(
            position=position,
            velocity=velocity,
            heading=self.heading,
        )

        aircraft = Aircraft(
            callsign=self.callsign,
            aircraft_type=self.aircraft_type,
            category=AircraftCategory[self.category],
            state=state,
            phase=FlightPhase[self.phase],
            flight_plan_id=self.flight_plan_id,
            squawk_code=self.squawk_code,
            assigned_altitude=self.assigned_altitude,
            assigned_heading=self.assigned_heading,
            assigned_speed=self.assigned_speed,
        )
        return aircraft


@dataclass
class EventRecord:
    """Recorded event for replay."""

    time: float
    event_type: str
    source: str
    target: Optional[str]
    data: dict[str, Any]
    priority: int


@dataclass
class Checkpoint:
    """
    Complete simulation state checkpoint.

    Captures all state necessary to restore and continue simulation.
    """

    # Metadata
    checkpoint_id: str
    scenario_id: str
    scenario_name: str
    created_at: str
    sim_time: float

    # Random state
    random_seed: Optional[int]

    # World state
    aircraft: list[AircraftSnapshot] = field(default_factory=list)

    # Statistics snapshot
    total_flights: int = 0
    completed_flights: int = 0

    def to_dict(self) -> dict[str, Any]:
        """Convert to serializable dictionary."""
        return {
            "checkpoint_id": self.checkpoint_id,
            "scenario_id": self.scenario_id,
            "scenario_name": self.scenario_name,
            "created_at": self.created_at,
            "sim_time": self.sim_time,
            "random_seed": self.random_seed,
            "aircraft": [asdict(ac) for ac in self.aircraft],
            "total_flights": self.total_flights,
            "completed_flights": self.completed_flights,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Checkpoint":
        """Create from dictionary."""
        aircraft = [
            AircraftSnapshot(**ac_data) for ac_data in data.get("aircraft", [])
        ]
        return cls(
            checkpoint_id=data["checkpoint_id"],
            scenario_id=data["scenario_id"],
            scenario_name=data["scenario_name"],
            created_at=data["created_at"],
            sim_time=data["sim_time"],
            random_seed=data.get("random_seed"),
            aircraft=aircraft,
            total_flights=data.get("total_flights", 0),
            completed_flights=data.get("completed_flights", 0),
        )


@dataclass
class Recording:
    """
    Complete scenario recording.

    Contains event history and periodic checkpoints for replay.
    """

    # Metadata
    recording_id: str
    scenario_id: str
    scenario_name: str
    started_at: str
    finished_at: Optional[str] = None

    # Configuration
    random_seed: Optional[int] = None
    checkpoint_interval: float = 60.0  # Seconds between checkpoints

    # Content
    events: list[EventRecord] = field(default_factory=list)
    checkpoints: list[Checkpoint] = field(default_factory=list)

    @property
    def duration(self) -> float:
        """Recording duration in simulation seconds."""
        if not self.events:
            return 0.0
        return self.events[-1].time - self.events[0].time

    @property
    def event_count(self) -> int:
        """Total number of recorded events."""
        return len(self.events)

    def save(self, path: Path | str, compress: bool = True) -> None:
        """
        Save recording to file.

        Args:
            path: Output file path
            compress: Whether to gzip compress
        """
        path = Path(path)
        data = {
            "recording_id": self.recording_id,
            "scenario_id": self.scenario_id,
            "scenario_name": self.scenario_name,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "random_seed": self.random_seed,
            "checkpoint_interval": self.checkpoint_interval,
            "events": [asdict(e) for e in self.events],
            "checkpoints": [c.to_dict() for c in self.checkpoints],
        }

        content = json.dumps(data, indent=None, separators=(",", ":"))

        if compress:
            with gzip.open(path, "wt", encoding="utf-8") as f:
                f.write(content)
        else:
            path.write_text(content, encoding="utf-8")

        logger.info(f"Saved recording to {path} ({len(self.events)} events)")

    @classmethod
    def load(cls, path: Path | str) -> "Recording":
        """
        Load recording from file.

        Args:
            path: Input file path

        Returns:
            Loaded Recording
        """
        path = Path(path)

        try:
            with gzip.open(path, "rt", encoding="utf-8") as f:
                content = f.read()
        except gzip.BadGzipFile:
            content = path.read_text(encoding="utf-8")

        data = json.loads(content)

        events = [EventRecord(**e) for e in data.get("events", [])]
        checkpoints = [Checkpoint.from_dict(c) for c in data.get("checkpoints", [])]

        return cls(
            recording_id=data["recording_id"],
            scenario_id=data["scenario_id"],
            scenario_name=data["scenario_name"],
            started_at=data["started_at"],
            finished_at=data.get("finished_at"),
            random_seed=data.get("random_seed"),
            checkpoint_interval=data.get("checkpoint_interval", 60.0),
            events=events,
            checkpoints=checkpoints,
        )


class ScenarioRecorder:
    """
    Records scenario execution for later replay.

    Captures events and periodic checkpoints during simulation.
    """

    def __init__(
        self,
        scenario: ScenarioDefinition,
        event_bus: EventBus,
        checkpoint_interval: float = 60.0,
    ):
        """
        Initialize recorder.

        Args:
            scenario: The scenario being recorded
            event_bus: Event bus to record from
            checkpoint_interval: Seconds between checkpoints
        """
        self._scenario = scenario
        self._event_bus = event_bus
        self._checkpoint_interval = checkpoint_interval

        self._recording = Recording(
            recording_id=f"rec_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}",
            scenario_id=scenario.id,
            scenario_name=scenario.name,
            started_at=datetime.now(timezone.utc).isoformat(),
            random_seed=scenario.random_seed,
            checkpoint_interval=checkpoint_interval,
        )

        self._subscription_id: Optional[str] = None
        self._last_checkpoint_time = 0.0
        self._engine: Optional["SimulationEngine"] = None
        self._recording_active = False

    @property
    def recording(self) -> Recording:
        """The current recording."""
        return self._recording

    def start(self, engine: "SimulationEngine") -> None:
        """
        Start recording.

        Args:
            engine: The simulation engine to record
        """
        if self._recording_active:
            return

        self._engine = engine
        self._recording_active = True

        # Subscribe to all events
        async def on_event(event: SimEvent) -> None:
            self._record_event(event)

        self._subscription_id = self._event_bus.subscribe(
            list(EventType),  # All event types
            on_event,
        )

        logger.info(f"Started recording scenario '{self._scenario.name}'")

    def stop(self) -> Recording:
        """
        Stop recording and return the result.

        Returns:
            The completed Recording
        """
        if not self._recording_active:
            return self._recording

        self._recording_active = False
        self._recording.finished_at = datetime.now(timezone.utc).isoformat()

        # Unsubscribe
        if self._subscription_id:
            self._event_bus.unsubscribe(self._subscription_id)
            self._subscription_id = None

        # Create final checkpoint
        if self._engine:
            self._create_checkpoint(self._engine.sim_time.epoch_seconds)

        logger.info(
            f"Stopped recording. Captured {len(self._recording.events)} events, "
            f"{len(self._recording.checkpoints)} checkpoints"
        )

        return self._recording

    def _record_event(self, event: SimEvent) -> None:
        """Record a single event."""
        self._recording.events.append(
            EventRecord(
                time=event.scheduled_time,
                event_type=event.event_type.name,
                source=event.source,
                target=event.target,
                data=self._sanitize_data(event.data),
                priority=event.priority,
            )
        )

        # Check for checkpoint
        if (
            self._engine
            and event.scheduled_time - self._last_checkpoint_time >= self._checkpoint_interval
        ):
            self._create_checkpoint(event.scheduled_time)

    def _create_checkpoint(self, sim_time: float) -> None:
        """Create a checkpoint at current state."""
        if not self._engine:
            return

        aircraft_snapshots = [
            AircraftSnapshot.from_aircraft(ac)
            for ac in self._engine.world.aircraft.values()
        ]

        checkpoint = Checkpoint(
            checkpoint_id=f"cp_{len(self._recording.checkpoints)}",
            scenario_id=self._scenario.id,
            scenario_name=self._scenario.name,
            created_at=datetime.now(timezone.utc).isoformat(),
            sim_time=sim_time,
            random_seed=self._scenario.random_seed,
            aircraft=aircraft_snapshots,
            total_flights=self._engine.world.total_flights,
            completed_flights=self._engine.world.completed_flights,
        )

        self._recording.checkpoints.append(checkpoint)
        self._last_checkpoint_time = sim_time

        logger.debug(f"Created checkpoint at t={sim_time:.1f}s")

    def _sanitize_data(self, data: dict[str, Any]) -> dict[str, Any]:
        """Sanitize event data for serialization."""
        result = {}
        for key, value in data.items():
            if isinstance(value, (str, int, float, bool, type(None))):
                result[key] = value
            elif isinstance(value, (list, tuple)):
                result[key] = list(value)
            elif isinstance(value, dict):
                result[key] = self._sanitize_data(value)
            else:
                result[key] = str(value)
        return result


class ScenarioReplayer:
    """
    Replays a recorded scenario.

    Supports:
    - Full replay from start
    - Replay from checkpoint
    - Seeking to specific time
    """

    def __init__(
        self,
        recording: Recording,
        engine: "SimulationEngine",
    ):
        """
        Initialize replayer.

        Args:
            recording: The recording to replay
            engine: The simulation engine to replay on
        """
        self._recording = recording
        self._engine = engine
        self._event_bus = engine.event_bus

        self._current_index = 0
        self._current_time = 0.0
        self._is_replaying = False

    @property
    def recording(self) -> Recording:
        """The recording being replayed."""
        return self._recording

    @property
    def current_time(self) -> float:
        """Current replay time in simulation seconds."""
        return self._current_time

    @property
    def progress(self) -> float:
        """Replay progress as percentage."""
        duration = self._recording.duration
        if duration <= 0:
            return 100.0
        return min(100.0, (self._current_time / duration) * 100.0)

    def start(self) -> None:
        """Start replay from the beginning."""
        self._current_index = 0
        self._current_time = 0.0
        self._is_replaying = True

        # Clear engine state
        self._engine.world.aircraft.clear()
        self._engine.event_bus.clear()

        logger.info(f"Starting replay of {self._recording.scenario_name}")

    def seek(self, target_time: float) -> None:
        """
        Seek to a specific time.

        Uses checkpoints for efficient seeking.

        Args:
            target_time: Target time in simulation seconds
        """
        # Find nearest checkpoint before target
        checkpoint = None
        for cp in self._recording.checkpoints:
            if cp.sim_time <= target_time:
                checkpoint = cp
            else:
                break

        # Restore from checkpoint
        if checkpoint:
            self._restore_checkpoint(checkpoint)
            self._current_time = checkpoint.sim_time
        else:
            # Start from beginning
            self._current_index = 0
            self._current_time = 0.0
            self._engine.world.aircraft.clear()

        # Find event index for current time
        self._current_index = 0
        for i, event in enumerate(self._recording.events):
            if event.time >= self._current_time:
                self._current_index = i
                break

        logger.info(f"Seeked to t={self._current_time:.1f}s (target: {target_time:.1f}s)")

    def step(self) -> Optional[EventRecord]:
        """
        Replay the next event.

        Returns:
            The replayed event, or None if replay is complete
        """
        if not self._is_replaying:
            return None

        if self._current_index >= len(self._recording.events):
            self._is_replaying = False
            return None

        event = self._recording.events[self._current_index]
        self._replay_event(event)

        self._current_index += 1
        self._current_time = event.time

        return event

    def replay_until(self, target_time: float) -> int:
        """
        Replay events until a target time.

        Args:
            target_time: Target time in simulation seconds

        Returns:
            Number of events replayed
        """
        count = 0
        while self._is_replaying:
            if self._current_index >= len(self._recording.events):
                break

            event = self._recording.events[self._current_index]
            if event.time > target_time:
                break

            self._replay_event(event)
            self._current_index += 1
            self._current_time = event.time
            count += 1

        return count

    def stop(self) -> None:
        """Stop replay."""
        self._is_replaying = False
        logger.info("Replay stopped")

    def _restore_checkpoint(self, checkpoint: Checkpoint) -> None:
        """Restore simulation state from checkpoint."""
        # Clear current state
        self._engine.world.aircraft.clear()

        # Restore aircraft
        for snapshot in checkpoint.aircraft:
            aircraft = snapshot.to_aircraft()
            self._engine.world.aircraft[aircraft.callsign] = aircraft

        # Restore statistics
        self._engine.world.total_flights = checkpoint.total_flights
        self._engine.world.completed_flights = checkpoint.completed_flights
        self._engine.world.active_flights = len(checkpoint.aircraft)

        logger.debug(
            f"Restored checkpoint at t={checkpoint.sim_time:.1f}s "
            f"({len(checkpoint.aircraft)} aircraft)"
        )

    def _replay_event(self, record: EventRecord) -> None:
        """Replay a recorded event."""
        try:
            event_type = EventType[record.event_type]
        except KeyError:
            logger.warning(f"Unknown event type: {record.event_type}")
            return

        # Schedule the event
        self._event_bus.schedule_immediate(
            event_type=event_type,
            current_time=record.time,
            source=record.source,
            target=record.target,
            data=record.data,
        )

    def get_checkpoint_at(self, time: float) -> Optional[Checkpoint]:
        """Get the checkpoint nearest to a given time."""
        best = None
        for cp in self._recording.checkpoints:
            if cp.sim_time <= time:
                best = cp
            else:
                break
        return best

    def list_checkpoints(self) -> list[tuple[float, str]]:
        """List all checkpoints with their times."""
        return [(cp.sim_time, cp.checkpoint_id) for cp in self._recording.checkpoints]

    def __repr__(self) -> str:
        return (
            f"ScenarioReplayer({self._recording.scenario_name!r}, "
            f"t={self._current_time:.1f}s, "
            f"progress={self.progress:.1f}%)"
        )
