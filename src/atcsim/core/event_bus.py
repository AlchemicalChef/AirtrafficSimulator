"""
Event bus for discrete event simulation.

Provides a priority-based event queue and publish-subscribe system
for coordinating simulation events across components.
"""

from __future__ import annotations

import asyncio
import heapq
import uuid
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Any, Callable, Coroutine, Optional

from atcsim.core.time_manager import SimulationTime


class EventType(Enum):
    """Categories of simulation events."""

    # Simulation lifecycle
    SIM_START = auto()
    SIM_PAUSE = auto()
    SIM_RESUME = auto()
    SIM_STOP = auto()
    SIM_TICK = auto()

    # Aircraft lifecycle
    FLIGHT_CREATED = auto()
    FLIGHT_ACTIVATED = auto()
    PUSHBACK_START = auto()
    PUSHBACK_COMPLETE = auto()
    TAXI_OUT_START = auto()
    HOLDING_SHORT = auto()
    TAKEOFF_CLEARANCE = auto()
    TAKEOFF_ROLL = auto()
    LIFTOFF = auto()
    GEAR_UP = auto()
    TOP_OF_CLIMB = auto()
    CRUISE_START = auto()
    TOP_OF_DESCENT = auto()
    APPROACH_START = auto()
    GEAR_DOWN = auto()
    FINAL_APPROACH = auto()
    TOUCHDOWN = auto()
    LANDING_ROLL = auto()
    RUNWAY_VACATED = auto()
    TAXI_IN_START = auto()
    GATE_ARRIVAL = auto()
    FLIGHT_COMPLETE = auto()

    # ATC events
    CLEARANCE_ISSUED = auto()
    CLEARANCE_READBACK = auto()
    CLEARANCE_ACKNOWLEDGED = auto()
    HANDOFF_INITIATED = auto()
    HANDOFF_ACCEPTED = auto()
    HANDOFF_COMPLETE = auto()
    FREQUENCY_CHANGE = auto()

    # Safety events
    CONFLICT_DETECTED = auto()
    CONFLICT_RESOLVED = auto()
    SEPARATION_WARNING = auto()
    SEPARATION_VIOLATION = auto()
    TCAS_RA = auto()
    TCAS_CLEAR = auto()

    # Communication events
    RADIO_TRANSMISSION_START = auto()
    RADIO_TRANSMISSION_END = auto()
    RADIO_BLOCKED = auto()

    # Weather events
    WEATHER_UPDATE = auto()
    SIGMET_ISSUED = auto()
    SIGMET_CANCELLED = auto()
    WIND_SHIFT = auto()
    VISIBILITY_CHANGE = auto()

    # Operations events
    DELAY_ANNOUNCED = auto()
    GATE_CHANGE = auto()
    CREW_CHANGE = auto()
    MAINTENANCE_REQUIRED = auto()
    IROPS_DECLARED = auto()

    # Fuel events
    FUEL_LOW = auto()  # Below joker/divert decision fuel (advisory)
    FUEL_MINIMUM = auto()  # At bingo fuel (priority handling required)
    FUEL_EMERGENCY = auto()  # Below bingo (MAYDAY FUEL)

    # Flow Management events (workload-triggered)
    WORKLOAD_HIGH = auto()  # Controller entered HIGH workload
    WORKLOAD_OVERLOAD = auto()  # Controller entered OVERLOAD
    WORKLOAD_NORMAL = auto()  # Workload returned to OPTIMAL/UNDERLOAD
    MIT_ISSUED = auto()  # Miles-in-trail restriction issued
    MIT_CANCELLED = auto()  # Miles-in-trail restriction cancelled
    HOLDING_ISSUED = auto()  # Holding instructions issued
    AAR_REDUCED = auto()  # Airport acceptance rate reduced
    AAR_RESTORED = auto()  # Airport acceptance rate restored

    # Go-around events (safety-triggered)
    GO_AROUND_INITIATED = auto()  # Aircraft executing go-around
    GO_AROUND_COMPLETE = auto()  # Aircraft re-sequenced after go-around

    # Agent events
    AGENT_DECISION_REQUESTED = auto()
    AGENT_DECISION_RECEIVED = auto()
    AGENT_TIMEOUT = auto()
    AGENT_ERROR = auto()

    # User events
    USER_TAKEOVER = auto()
    USER_RELEASE = auto()
    USER_COMMAND = auto()
    USER_QUERY = auto()


class EventPriority(Enum):
    """Priority levels for event processing."""

    CRITICAL = 0  # Safety-critical, process immediately
    HIGH = 1  # Time-sensitive (clearances, conflicts)
    NORMAL = 2  # Standard operations
    LOW = 3  # Non-urgent (logging, statistics)
    BACKGROUND = 4  # Can be deferred


@dataclass(order=True)
class SimEvent:
    """
    A discrete simulation event.

    Events are ordered by (scheduled_time, priority, sequence) for deterministic
    processing in the event queue.
    """

    # Ordering fields (used for priority queue)
    scheduled_time: float = field(compare=True)
    priority: int = field(compare=True)
    sequence: int = field(compare=True)  # For deterministic ordering of same-time events

    # Event data (not used for ordering)
    event_type: EventType = field(compare=False)
    event_id: str = field(compare=False)
    source: str = field(compare=False)
    target: Optional[str] = field(compare=False, default=None)
    data: dict[str, Any] = field(compare=False, default_factory=dict)
    created_at: float = field(compare=False, default=0.0)

    @classmethod
    def create(
        cls,
        event_type: EventType,
        scheduled_time: float,
        source: str,
        target: Optional[str] = None,
        data: Optional[dict[str, Any]] = None,
        priority: EventPriority = EventPriority.NORMAL,
        sequence: int = 0,
    ) -> "SimEvent":
        """Factory method to create a new event."""
        return cls(
            scheduled_time=scheduled_time,
            priority=priority.value,
            sequence=sequence,
            event_type=event_type,
            event_id=str(uuid.uuid4()),
            source=source,
            target=target,
            data=data or {},
            created_at=scheduled_time,
        )

    def __repr__(self) -> str:
        return (
            f"SimEvent({self.event_type.name}, t={self.scheduled_time:.2f}, "
            f"src={self.source}, tgt={self.target})"
        )


# Type for event handlers
EventHandler = Callable[[SimEvent], Coroutine[Any, Any, None]]
SyncEventHandler = Callable[[SimEvent], None]


@dataclass
class Subscription:
    """Represents a subscription to event types."""

    subscription_id: str
    event_types: set[EventType]
    handler: EventHandler
    filter_fn: Optional[Callable[[SimEvent], bool]] = None

    def matches(self, event: SimEvent) -> bool:
        """Check if this subscription matches an event."""
        if event.event_type not in self.event_types:
            return False
        if self.filter_fn and not self.filter_fn(event):
            return False
        return True


class EventBus:
    """
    Central event distribution system for the simulation.

    The EventBus provides:
    - A priority queue for scheduled events
    - Publish-subscribe pattern for event distribution
    - Support for both sync and async handlers
    - Event filtering capabilities

    Example:
        bus = EventBus()

        async def on_takeoff(event: SimEvent):
            print(f"Aircraft {event.source} took off!")

        bus.subscribe([EventType.LIFTOFF], on_takeoff)
        bus.schedule(SimEvent.create(EventType.LIFTOFF, 100.0, "AAL123"))

        await bus.process_until(100.0)
    """

    def __init__(self) -> None:
        self._queue: list[SimEvent] = []
        self._subscriptions: dict[str, Subscription] = {}
        self._sequence_counter: int = 0
        self._processed_count: int = 0
        self._event_history: list[SimEvent] = []
        self._history_limit: int = 1000

    @property
    def pending_count(self) -> int:
        """Number of events waiting in the queue."""
        return len(self._queue)

    @property
    def processed_count(self) -> int:
        """Total number of events processed."""
        return self._processed_count

    def schedule(self, event: SimEvent) -> str:
        """
        Schedule an event for future processing.

        Args:
            event: The event to schedule

        Returns:
            The event ID
        """
        # Assign sequence number for deterministic ordering
        event.sequence = self._sequence_counter
        self._sequence_counter += 1

        heapq.heappush(self._queue, event)
        return event.event_id

    def schedule_immediate(
        self,
        event_type: EventType,
        current_time: float,
        source: str,
        target: Optional[str] = None,
        data: Optional[dict[str, Any]] = None,
        priority: EventPriority = EventPriority.NORMAL,
    ) -> str:
        """
        Convenience method to schedule an event at the current time.

        Args:
            event_type: Type of event
            current_time: Current simulation time
            source: Source entity ID
            target: Optional target entity ID
            data: Optional event data
            priority: Event priority

        Returns:
            The event ID
        """
        event = SimEvent.create(
            event_type=event_type,
            scheduled_time=current_time,
            source=source,
            target=target,
            data=data,
            priority=priority,
        )
        return self.schedule(event)

    def schedule_delayed(
        self,
        event_type: EventType,
        current_time: float,
        delay: float,
        source: str,
        target: Optional[str] = None,
        data: Optional[dict[str, Any]] = None,
        priority: EventPriority = EventPriority.NORMAL,
    ) -> str:
        """
        Schedule an event after a delay.

        Args:
            event_type: Type of event
            current_time: Current simulation time
            delay: Delay in simulation seconds
            source: Source entity ID
            target: Optional target entity ID
            data: Optional event data
            priority: Event priority

        Returns:
            The event ID
        """
        event = SimEvent.create(
            event_type=event_type,
            scheduled_time=current_time + delay,
            source=source,
            target=target,
            data=data,
            priority=priority,
        )
        return self.schedule(event)

    def cancel(self, event_id: str) -> bool:
        """
        Cancel a scheduled event.

        Note: This is O(n) - for frequent cancellations, consider using
        a different data structure.

        Args:
            event_id: ID of the event to cancel

        Returns:
            True if event was found and cancelled
        """
        for i, event in enumerate(self._queue):
            if event.event_id == event_id:
                self._queue.pop(i)
                heapq.heapify(self._queue)
                return True
        return False

    def peek_next(self) -> Optional[SimEvent]:
        """Get the next event without removing it from the queue."""
        if self._queue:
            return self._queue[0]
        return None

    def time_until_next(self, current_time: float) -> Optional[float]:
        """Get the time until the next scheduled event."""
        if self._queue:
            return max(0.0, self._queue[0].scheduled_time - current_time)
        return None

    def subscribe(
        self,
        event_types: list[EventType],
        handler: EventHandler,
        filter_fn: Optional[Callable[[SimEvent], bool]] = None,
    ) -> str:
        """
        Subscribe to event types.

        Args:
            event_types: List of event types to subscribe to
            handler: Async function to call when matching event occurs
            filter_fn: Optional filter function for additional filtering

        Returns:
            Subscription ID (for unsubscribing)
        """
        sub_id = str(uuid.uuid4())
        self._subscriptions[sub_id] = Subscription(
            subscription_id=sub_id,
            event_types=set(event_types),
            handler=handler,
            filter_fn=filter_fn,
        )
        return sub_id

    def unsubscribe(self, subscription_id: str) -> bool:
        """
        Remove a subscription.

        Args:
            subscription_id: ID returned from subscribe()

        Returns:
            True if subscription was found and removed
        """
        if subscription_id in self._subscriptions:
            del self._subscriptions[subscription_id]
            return True
        return False

    async def process_next(self) -> Optional[SimEvent]:
        """
        Process the next event in the queue.

        Returns:
            The processed event, or None if queue is empty
        """
        if not self._queue:
            return None

        event = heapq.heappop(self._queue)
        await self._dispatch(event)
        self._record_history(event)
        self._processed_count += 1

        return event

    async def process_until(self, sim_time: float) -> int:
        """
        Process all events up to the given simulation time.

        Args:
            sim_time: Process events scheduled at or before this time

        Returns:
            Number of events processed
        """
        count = 0
        while self._queue and self._queue[0].scheduled_time <= sim_time:
            await self.process_next()
            count += 1
        return count

    async def _dispatch(self, event: SimEvent) -> None:
        """Dispatch an event to all matching subscribers."""
        tasks = []
        for sub in self._subscriptions.values():
            if sub.matches(event):
                tasks.append(sub.handler(event))

        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    def _record_history(self, event: SimEvent) -> None:
        """Record event in history, maintaining size limit."""
        self._event_history.append(event)
        if len(self._event_history) > self._history_limit:
            self._event_history = self._event_history[-self._history_limit :]

    def get_history(
        self,
        event_types: Optional[list[EventType]] = None,
        source: Optional[str] = None,
        limit: int = 100,
    ) -> list[SimEvent]:
        """
        Get recent event history with optional filtering.

        Args:
            event_types: Filter by event types
            source: Filter by source entity
            limit: Maximum events to return

        Returns:
            List of matching events (most recent last)
        """
        result = []
        for event in reversed(self._event_history):
            if event_types and event.event_type not in event_types:
                continue
            if source and event.source != source:
                continue
            result.append(event)
            if len(result) >= limit:
                break
        return list(reversed(result))

    def clear(self) -> None:
        """Clear the event queue (does not clear history)."""
        self._queue.clear()
        self._sequence_counter = 0

    def clear_history(self) -> None:
        """Clear the event history."""
        self._event_history.clear()

    def __repr__(self) -> str:
        return (
            f"EventBus(pending={self.pending_count}, "
            f"processed={self.processed_count}, "
            f"subscriptions={len(self._subscriptions)})"
        )
