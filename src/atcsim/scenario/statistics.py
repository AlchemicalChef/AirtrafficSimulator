"""
Scenario statistics collection.

Tracks and aggregates statistics during scenario execution,
including flight metrics, delays, conflicts, and throughput.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum, auto
from typing import Any, Optional

from atcsim.core.event_bus import EventBus, EventType, SimEvent


class FlightOutcome(Enum):
    """Outcome of a flight in the scenario."""

    COMPLETED = auto()  # Normal completion
    DIVERTED = auto()  # Diverted to alternate
    CANCELLED = auto()  # Cancelled before departure
    GO_AROUND = auto()  # Completed after go-around
    ONGOING = auto()  # Still in progress


@dataclass
class FlightStatistics:
    """Statistics for a single flight."""

    callsign: str
    aircraft_type: str
    departure_airport: str
    destination_airport: str

    # Timing
    spawn_time: float = 0.0
    pushback_time: Optional[float] = None
    takeoff_time: Optional[float] = None
    cruise_start_time: Optional[float] = None
    descent_start_time: Optional[float] = None
    landing_time: Optional[float] = None
    gate_arrival_time: Optional[float] = None

    # Delays
    departure_delay: float = 0.0  # Minutes
    arrival_delay: float = 0.0  # Minutes
    ground_hold_time: float = 0.0  # Minutes (holding before takeoff)
    airborne_hold_time: float = 0.0  # Minutes (holding patterns)

    # Performance
    max_altitude: float = 0.0  # Feet
    total_distance: float = 0.0  # Nautical miles
    fuel_used: float = 0.0  # Pounds

    # Events
    conflict_count: int = 0
    clearance_count: int = 0
    handoff_count: int = 0
    go_around_count: int = 0

    # Outcome
    outcome: FlightOutcome = FlightOutcome.ONGOING

    @property
    def taxi_out_time(self) -> Optional[float]:
        """Time from pushback to takeoff in minutes."""
        if self.pushback_time is None or self.takeoff_time is None:
            return None
        return (self.takeoff_time - self.pushback_time) / 60.0

    @property
    def flight_time(self) -> Optional[float]:
        """Airborne time in minutes."""
        if self.takeoff_time is None or self.landing_time is None:
            return None
        return (self.landing_time - self.takeoff_time) / 60.0

    @property
    def taxi_in_time(self) -> Optional[float]:
        """Time from landing to gate in minutes."""
        if self.landing_time is None or self.gate_arrival_time is None:
            return None
        return (self.gate_arrival_time - self.landing_time) / 60.0

    @property
    def total_time(self) -> Optional[float]:
        """Total time from pushback to gate in minutes."""
        if self.pushback_time is None or self.gate_arrival_time is None:
            return None
        return (self.gate_arrival_time - self.pushback_time) / 60.0

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for export."""
        return {
            "callsign": self.callsign,
            "aircraft_type": self.aircraft_type,
            "departure_airport": self.departure_airport,
            "destination_airport": self.destination_airport,
            "spawn_time": self.spawn_time,
            "pushback_time": self.pushback_time,
            "takeoff_time": self.takeoff_time,
            "landing_time": self.landing_time,
            "gate_arrival_time": self.gate_arrival_time,
            "departure_delay": self.departure_delay,
            "arrival_delay": self.arrival_delay,
            "taxi_out_time": self.taxi_out_time,
            "flight_time": self.flight_time,
            "taxi_in_time": self.taxi_in_time,
            "total_time": self.total_time,
            "max_altitude": self.max_altitude,
            "total_distance": self.total_distance,
            "conflict_count": self.conflict_count,
            "go_around_count": self.go_around_count,
            "outcome": self.outcome.name,
        }


@dataclass
class ConflictRecord:
    """Record of a detected conflict."""

    time: float
    aircraft1: str
    aircraft2: str
    horizontal_distance: float  # Nautical miles
    vertical_distance: float  # Feet
    severity: str  # "warning", "violation"
    duration: float = 0.0  # Seconds
    resolved: bool = False


@dataclass
class HandoffRecord:
    """Record of a controller handoff."""

    time: float
    callsign: str
    from_controller: str
    to_controller: str
    from_frequency: str
    to_frequency: str


@dataclass
class ScenarioStatistics:
    """
    Aggregated statistics for a scenario execution.

    Provides summary metrics and access to individual flight data.
    """

    scenario_id: str
    scenario_name: str
    start_time: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    end_time: Optional[datetime] = None

    # Flight tracking
    flights: dict[str, FlightStatistics] = field(default_factory=dict)

    # Events
    conflicts: list[ConflictRecord] = field(default_factory=list)
    handoffs: list[HandoffRecord] = field(default_factory=list)

    # Counters
    total_spawned: int = 0
    total_departed: int = 0
    total_landed: int = 0
    total_completed: int = 0
    total_diverted: int = 0
    total_cancelled: int = 0
    total_go_arounds: int = 0

    # Peak metrics
    peak_airborne: int = 0
    peak_ground: int = 0

    # Throughput (per hour)
    departures_per_hour: float = 0.0
    arrivals_per_hour: float = 0.0

    @property
    def duration_seconds(self) -> float:
        """Duration of the scenario in seconds."""
        if self.end_time is None:
            return (datetime.now(timezone.utc) - self.start_time).total_seconds()
        return (self.end_time - self.start_time).total_seconds()

    @property
    def completion_rate(self) -> float:
        """Percentage of flights that completed successfully."""
        if self.total_spawned == 0:
            return 0.0
        return (self.total_completed / self.total_spawned) * 100.0

    @property
    def average_delay(self) -> float:
        """Average arrival delay in minutes."""
        delays = [f.arrival_delay for f in self.flights.values() if f.outcome == FlightOutcome.COMPLETED]
        if not delays:
            return 0.0
        return sum(delays) / len(delays)

    @property
    def conflict_rate(self) -> float:
        """Conflicts per hour."""
        hours = self.duration_seconds / 3600.0
        if hours == 0:
            return 0.0
        return len(self.conflicts) / hours

    @property
    def separation_violations(self) -> int:
        """Count of separation violations."""
        return sum(1 for c in self.conflicts if c.severity == "violation")

    def get_flight_stats(self, callsign: str) -> Optional[FlightStatistics]:
        """Get statistics for a specific flight."""
        return self.flights.get(callsign)

    def get_active_flights(self) -> list[FlightStatistics]:
        """Get all flights still in progress."""
        return [f for f in self.flights.values() if f.outcome == FlightOutcome.ONGOING]

    def get_completed_flights(self) -> list[FlightStatistics]:
        """Get all completed flights."""
        return [f for f in self.flights.values() if f.outcome == FlightOutcome.COMPLETED]

    def get_flights_by_airport(self, airport: str, role: str = "both") -> list[FlightStatistics]:
        """
        Get flights involving an airport.

        Args:
            airport: Airport code
            role: "departure", "arrival", or "both"
        """
        result = []
        for flight in self.flights.values():
            if role in ("departure", "both") and flight.departure_airport == airport:
                result.append(flight)
            elif role == "arrival" and flight.destination_airport == airport:
                result.append(flight)
            elif role == "both" and flight.destination_airport == airport:
                if flight not in result:
                    result.append(flight)
        return result

    def summary(self) -> dict[str, Any]:
        """Generate summary statistics."""
        return {
            "scenario_id": self.scenario_id,
            "scenario_name": self.scenario_name,
            "duration_seconds": self.duration_seconds,
            "total_flights": self.total_spawned,
            "completed": self.total_completed,
            "diverted": self.total_diverted,
            "cancelled": self.total_cancelled,
            "go_arounds": self.total_go_arounds,
            "completion_rate": self.completion_rate,
            "average_delay_min": self.average_delay,
            "peak_airborne": self.peak_airborne,
            "peak_ground": self.peak_ground,
            "departures_per_hour": self.departures_per_hour,
            "arrivals_per_hour": self.arrivals_per_hour,
            "total_conflicts": len(self.conflicts),
            "separation_violations": self.separation_violations,
            "conflict_rate_per_hour": self.conflict_rate,
        }

    def to_dict(self) -> dict[str, Any]:
        """Export all statistics to dictionary."""
        return {
            "summary": self.summary(),
            "flights": {cs: f.to_dict() for cs, f in self.flights.items()},
            "conflicts": [
                {
                    "time": c.time,
                    "aircraft1": c.aircraft1,
                    "aircraft2": c.aircraft2,
                    "horizontal_distance": c.horizontal_distance,
                    "vertical_distance": c.vertical_distance,
                    "severity": c.severity,
                    "duration": c.duration,
                    "resolved": c.resolved,
                }
                for c in self.conflicts
            ],
            "handoffs": [
                {
                    "time": h.time,
                    "callsign": h.callsign,
                    "from_controller": h.from_controller,
                    "to_controller": h.to_controller,
                }
                for h in self.handoffs
            ],
        }


class StatisticsCollector:
    """
    Event-driven statistics collector.

    Subscribes to simulation events and updates statistics in real-time.
    """

    def __init__(
        self,
        event_bus: EventBus,
        scenario_id: str,
        scenario_name: str,
    ):
        """
        Initialize the collector.

        Args:
            event_bus: The simulation event bus
            scenario_id: ID of the scenario being tracked
            scenario_name: Name of the scenario
        """
        self._event_bus = event_bus
        self._stats = ScenarioStatistics(
            scenario_id=scenario_id,
            scenario_name=scenario_name,
        )
        self._subscription_ids: list[str] = []
        self._current_airborne: set[str] = set()
        self._current_ground: set[str] = set()

    @property
    def stats(self) -> ScenarioStatistics:
        """Get the current statistics."""
        return self._stats

    def start(self) -> None:
        """Start collecting statistics by subscribing to events."""
        # Aircraft lifecycle events
        self._subscribe([EventType.FLIGHT_CREATED], self._on_flight_created)
        self._subscribe([EventType.PUSHBACK_START], self._on_pushback)
        self._subscribe([EventType.LIFTOFF], self._on_liftoff)
        self._subscribe([EventType.CRUISE_START], self._on_cruise_start)
        self._subscribe([EventType.TOP_OF_DESCENT], self._on_descent_start)
        self._subscribe([EventType.TOUCHDOWN], self._on_touchdown)
        self._subscribe([EventType.GATE_ARRIVAL], self._on_gate_arrival)
        self._subscribe([EventType.FLIGHT_COMPLETE], self._on_flight_complete)

        # Safety events
        self._subscribe([EventType.CONFLICT_DETECTED], self._on_conflict_detected)
        self._subscribe([EventType.CONFLICT_RESOLVED], self._on_conflict_resolved)
        self._subscribe([EventType.SEPARATION_VIOLATION], self._on_separation_violation)

        # ATC events
        self._subscribe([EventType.CLEARANCE_ISSUED], self._on_clearance)
        self._subscribe([EventType.HANDOFF_COMPLETE], self._on_handoff)

        # Special events
        self._subscribe([EventType.GO_AROUND], self._on_go_around)

    def stop(self) -> None:
        """Stop collecting and finalize statistics."""
        # Unsubscribe from all events
        for sub_id in self._subscription_ids:
            self._event_bus.unsubscribe(sub_id)
        self._subscription_ids.clear()

        # Finalize timing
        self._stats.end_time = datetime.now(timezone.utc)

        # Calculate throughput
        hours = self._stats.duration_seconds / 3600.0
        if hours > 0:
            self._stats.departures_per_hour = self._stats.total_departed / hours
            self._stats.arrivals_per_hour = self._stats.total_landed / hours

    def _subscribe(self, event_types: list[EventType], handler: Any) -> None:
        """Subscribe to events with tracking."""

        async def async_handler(event: SimEvent) -> None:
            handler(event)

        sub_id = self._event_bus.subscribe(event_types, async_handler)
        self._subscription_ids.append(sub_id)

    def _on_flight_created(self, event: SimEvent) -> None:
        """Handle flight creation."""
        callsign = event.data.get("callsign", event.source)
        self._stats.total_spawned += 1

        # Create flight statistics entry
        self._stats.flights[callsign] = FlightStatistics(
            callsign=callsign,
            aircraft_type=event.data.get("aircraft_type", ""),
            departure_airport=event.data.get("departure_airport", ""),
            destination_airport=event.data.get("destination_airport", ""),
            spawn_time=event.scheduled_time,
        )

        # Track ground aircraft
        self._current_ground.add(callsign)
        self._update_peaks()

    def _on_pushback(self, event: SimEvent) -> None:
        """Handle pushback start."""
        callsign = event.source
        if callsign in self._stats.flights:
            self._stats.flights[callsign].pushback_time = event.scheduled_time

    def _on_liftoff(self, event: SimEvent) -> None:
        """Handle takeoff."""
        callsign = event.source
        if callsign in self._stats.flights:
            self._stats.flights[callsign].takeoff_time = event.scheduled_time
            self._stats.total_departed += 1

            # Move from ground to airborne
            self._current_ground.discard(callsign)
            self._current_airborne.add(callsign)
            self._update_peaks()

    def _on_cruise_start(self, event: SimEvent) -> None:
        """Handle reaching cruise altitude."""
        callsign = event.source
        if callsign in self._stats.flights:
            self._stats.flights[callsign].cruise_start_time = event.scheduled_time
            altitude = event.data.get("altitude", 0)
            if altitude > self._stats.flights[callsign].max_altitude:
                self._stats.flights[callsign].max_altitude = altitude

    def _on_descent_start(self, event: SimEvent) -> None:
        """Handle start of descent."""
        callsign = event.source
        if callsign in self._stats.flights:
            self._stats.flights[callsign].descent_start_time = event.scheduled_time

    def _on_touchdown(self, event: SimEvent) -> None:
        """Handle landing."""
        callsign = event.source
        if callsign in self._stats.flights:
            self._stats.flights[callsign].landing_time = event.scheduled_time
            self._stats.total_landed += 1

            # Move from airborne to ground
            self._current_airborne.discard(callsign)
            self._current_ground.add(callsign)
            self._update_peaks()

    def _on_gate_arrival(self, event: SimEvent) -> None:
        """Handle arrival at gate."""
        callsign = event.source
        if callsign in self._stats.flights:
            self._stats.flights[callsign].gate_arrival_time = event.scheduled_time
            self._current_ground.discard(callsign)

    def _on_flight_complete(self, event: SimEvent) -> None:
        """Handle flight completion."""
        callsign = event.source
        if callsign in self._stats.flights:
            flight = self._stats.flights[callsign]
            outcome = event.data.get("outcome", "COMPLETED")

            if outcome == "DIVERTED":
                flight.outcome = FlightOutcome.DIVERTED
                self._stats.total_diverted += 1
            elif outcome == "CANCELLED":
                flight.outcome = FlightOutcome.CANCELLED
                self._stats.total_cancelled += 1
            else:
                if flight.go_around_count > 0:
                    flight.outcome = FlightOutcome.GO_AROUND
                else:
                    flight.outcome = FlightOutcome.COMPLETED
                self._stats.total_completed += 1

            # Clean up tracking
            self._current_airborne.discard(callsign)
            self._current_ground.discard(callsign)

    def _on_conflict_detected(self, event: SimEvent) -> None:
        """Handle conflict detection."""
        self._stats.conflicts.append(
            ConflictRecord(
                time=event.scheduled_time,
                aircraft1=event.data.get("aircraft1", ""),
                aircraft2=event.data.get("aircraft2", ""),
                horizontal_distance=event.data.get("horizontal_distance", 0.0),
                vertical_distance=event.data.get("vertical_distance", 0.0),
                severity="warning",
            )
        )

        # Update flight conflict counts
        for ac in (event.data.get("aircraft1"), event.data.get("aircraft2")):
            if ac and ac in self._stats.flights:
                self._stats.flights[ac].conflict_count += 1

    def _on_conflict_resolved(self, event: SimEvent) -> None:
        """Handle conflict resolution."""
        # Find and update the conflict record
        aircraft1 = event.data.get("aircraft1", "")
        aircraft2 = event.data.get("aircraft2", "")

        for conflict in reversed(self._stats.conflicts):
            if (
                not conflict.resolved
                and conflict.aircraft1 == aircraft1
                and conflict.aircraft2 == aircraft2
            ):
                conflict.resolved = True
                conflict.duration = event.scheduled_time - conflict.time
                break

    def _on_separation_violation(self, event: SimEvent) -> None:
        """Handle separation violation."""
        self._stats.conflicts.append(
            ConflictRecord(
                time=event.scheduled_time,
                aircraft1=event.data.get("aircraft1", ""),
                aircraft2=event.data.get("aircraft2", ""),
                horizontal_distance=event.data.get("horizontal_distance", 0.0),
                vertical_distance=event.data.get("vertical_distance", 0.0),
                severity="violation",
            )
        )

    def _on_clearance(self, event: SimEvent) -> None:
        """Handle clearance issuance."""
        callsign = event.target or event.source
        if callsign in self._stats.flights:
            self._stats.flights[callsign].clearance_count += 1

    def _on_handoff(self, event: SimEvent) -> None:
        """Handle controller handoff."""
        callsign = event.data.get("callsign", event.source)

        self._stats.handoffs.append(
            HandoffRecord(
                time=event.scheduled_time,
                callsign=callsign,
                from_controller=event.data.get("from_controller", ""),
                to_controller=event.data.get("to_controller", ""),
                from_frequency=event.data.get("from_frequency", ""),
                to_frequency=event.data.get("to_frequency", ""),
            )
        )

        if callsign in self._stats.flights:
            self._stats.flights[callsign].handoff_count += 1

    def _on_go_around(self, event: SimEvent) -> None:
        """Handle go-around."""
        callsign = event.source
        if callsign in self._stats.flights:
            self._stats.flights[callsign].go_around_count += 1
            self._stats.total_go_arounds += 1

    def _update_peaks(self) -> None:
        """Update peak aircraft counts."""
        if len(self._current_airborne) > self._stats.peak_airborne:
            self._stats.peak_airborne = len(self._current_airborne)
        if len(self._current_ground) > self._stats.peak_ground:
            self._stats.peak_ground = len(self._current_ground)

    def __repr__(self) -> str:
        return f"StatisticsCollector(flights={len(self._stats.flights)}, conflicts={len(self._stats.conflicts)})"
