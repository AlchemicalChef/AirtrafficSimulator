"""
Tests for the EventBus module.

Tests cover:
- EventType and EventPriority enums
- SimEvent creation and ordering
- Subscription matching
- EventBus scheduling, subscription, and processing
"""

import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest

from atcsim.core.event_bus import (
    EventBus,
    EventPriority,
    EventType,
    SimEvent,
    Subscription,
)


class TestEventType:
    """Tests for EventType enum."""

    def test_simulation_lifecycle_events_exist(self):
        """Test simulation lifecycle event types exist."""
        assert EventType.SIM_START is not None
        assert EventType.SIM_PAUSE is not None
        assert EventType.SIM_RESUME is not None
        assert EventType.SIM_STOP is not None
        assert EventType.SIM_TICK is not None

    def test_aircraft_lifecycle_events_exist(self):
        """Test aircraft lifecycle event types exist."""
        assert EventType.FLIGHT_CREATED is not None
        assert EventType.FLIGHT_ACTIVATED is not None
        assert EventType.PUSHBACK_START is not None
        assert EventType.TAKEOFF_ROLL is not None
        assert EventType.LIFTOFF is not None
        assert EventType.TOUCHDOWN is not None
        assert EventType.FLIGHT_COMPLETE is not None

    def test_atc_events_exist(self):
        """Test ATC event types exist."""
        assert EventType.CLEARANCE_ISSUED is not None
        assert EventType.CLEARANCE_READBACK is not None
        assert EventType.HANDOFF_INITIATED is not None
        assert EventType.HANDOFF_ACCEPTED is not None
        assert EventType.HANDOFF_COMPLETE is not None
        assert EventType.FREQUENCY_CHANGE is not None

    def test_safety_events_exist(self):
        """Test safety event types exist."""
        assert EventType.CONFLICT_DETECTED is not None
        assert EventType.CONFLICT_RESOLVED is not None
        assert EventType.SEPARATION_WARNING is not None
        assert EventType.SEPARATION_VIOLATION is not None
        assert EventType.TCAS_RA is not None
        assert EventType.TCAS_CLEAR is not None

    def test_weather_events_exist(self):
        """Test weather event types exist."""
        assert EventType.WEATHER_UPDATE is not None
        assert EventType.SIGMET_ISSUED is not None
        assert EventType.WIND_SHIFT is not None
        assert EventType.VISIBILITY_CHANGE is not None

    def test_agent_events_exist(self):
        """Test agent event types exist."""
        assert EventType.AGENT_DECISION_REQUESTED is not None
        assert EventType.AGENT_DECISION_RECEIVED is not None
        assert EventType.AGENT_TIMEOUT is not None
        assert EventType.AGENT_ERROR is not None

    def test_user_events_exist(self):
        """Test user event types exist."""
        assert EventType.USER_TAKEOVER is not None
        assert EventType.USER_RELEASE is not None
        assert EventType.USER_COMMAND is not None
        assert EventType.USER_QUERY is not None

    def test_event_type_count(self):
        """Test total number of event types."""
        # Should have a reasonable number of event types
        assert len(EventType) >= 40


class TestEventPriority:
    """Tests for EventPriority enum."""

    def test_priority_values_ordered(self):
        """Test that priorities are correctly ordered (lower = higher priority)."""
        assert EventPriority.CRITICAL.value < EventPriority.HIGH.value
        assert EventPriority.HIGH.value < EventPriority.NORMAL.value
        assert EventPriority.NORMAL.value < EventPriority.LOW.value
        assert EventPriority.LOW.value < EventPriority.BACKGROUND.value

    def test_all_priorities_exist(self):
        """Test all priority levels exist."""
        assert EventPriority.CRITICAL is not None
        assert EventPriority.HIGH is not None
        assert EventPriority.NORMAL is not None
        assert EventPriority.LOW is not None
        assert EventPriority.BACKGROUND is not None

    def test_priority_count(self):
        """Test number of priority levels."""
        assert len(EventPriority) == 5


class TestSimEvent:
    """Tests for SimEvent dataclass."""

    def test_create_basic_event(self):
        """Test basic event creation."""
        event = SimEvent.create(
            event_type=EventType.LIFTOFF,
            scheduled_time=100.0,
            source="AAL123",
        )
        assert event.event_type == EventType.LIFTOFF
        assert event.scheduled_time == 100.0
        assert event.source == "AAL123"
        assert event.target is None
        assert event.data == {}
        assert event.event_id is not None

    def test_create_event_with_target(self):
        """Test event creation with target."""
        event = SimEvent.create(
            event_type=EventType.CLEARANCE_ISSUED,
            scheduled_time=50.0,
            source="N90_APP",
            target="DAL456",
        )
        assert event.source == "N90_APP"
        assert event.target == "DAL456"

    def test_create_event_with_data(self):
        """Test event creation with data payload."""
        data = {"altitude": 35000, "heading": 270}
        event = SimEvent.create(
            event_type=EventType.CLEARANCE_ISSUED,
            scheduled_time=50.0,
            source="controller",
            data=data,
        )
        assert event.data == data
        assert event.data["altitude"] == 35000

    def test_create_event_with_priority(self):
        """Test event creation with specific priority."""
        event = SimEvent.create(
            event_type=EventType.SEPARATION_VIOLATION,
            scheduled_time=0.0,
            source="conflict_detector",
            priority=EventPriority.CRITICAL,
        )
        assert event.priority == EventPriority.CRITICAL.value

    def test_event_ordering_by_time(self):
        """Test events are ordered by scheduled time."""
        event1 = SimEvent.create(EventType.SIM_TICK, 100.0, "sim", sequence=0)
        event2 = SimEvent.create(EventType.SIM_TICK, 50.0, "sim", sequence=0)
        assert event2 < event1

    def test_event_ordering_by_priority(self):
        """Test events at same time are ordered by priority."""
        event1 = SimEvent.create(
            EventType.SIM_TICK, 100.0, "sim",
            priority=EventPriority.NORMAL, sequence=0
        )
        event2 = SimEvent.create(
            EventType.SEPARATION_VIOLATION, 100.0, "detector",
            priority=EventPriority.CRITICAL, sequence=0
        )
        assert event2 < event1  # Critical comes first

    def test_event_ordering_by_sequence(self):
        """Test events at same time/priority are ordered by sequence."""
        event1 = SimEvent.create(EventType.SIM_TICK, 100.0, "sim", sequence=5)
        event2 = SimEvent.create(EventType.SIM_TICK, 100.0, "sim", sequence=3)
        # Manually set sequence since create() doesn't set it
        event1.sequence = 5
        event2.sequence = 3
        assert event2 < event1

    def test_event_id_uniqueness(self):
        """Test that event IDs are unique."""
        event1 = SimEvent.create(EventType.SIM_TICK, 0.0, "sim")
        event2 = SimEvent.create(EventType.SIM_TICK, 0.0, "sim")
        assert event1.event_id != event2.event_id

    def test_event_repr(self):
        """Test event string representation."""
        event = SimEvent.create(
            EventType.LIFTOFF, 100.0, "AAL123", target="KJFK"
        )
        repr_str = repr(event)
        assert "LIFTOFF" in repr_str
        assert "100.00" in repr_str
        assert "AAL123" in repr_str
        assert "KJFK" in repr_str


class TestSubscription:
    """Tests for Subscription dataclass."""

    @pytest.fixture
    def mock_handler(self):
        """Create a mock async handler."""
        return AsyncMock()

    def test_subscription_matches_event_type(self, mock_handler):
        """Test subscription matches correct event types."""
        sub = Subscription(
            subscription_id="sub1",
            event_types={EventType.LIFTOFF, EventType.TOUCHDOWN},
            handler=mock_handler,
        )
        event_match = SimEvent.create(EventType.LIFTOFF, 0.0, "test")
        event_no_match = SimEvent.create(EventType.SIM_TICK, 0.0, "test")

        assert sub.matches(event_match) is True
        assert sub.matches(event_no_match) is False

    def test_subscription_with_filter_function(self, mock_handler):
        """Test subscription with custom filter function."""
        def filter_by_source(event: SimEvent) -> bool:
            return event.source.startswith("AAL")

        sub = Subscription(
            subscription_id="sub1",
            event_types={EventType.LIFTOFF},
            handler=mock_handler,
            filter_fn=filter_by_source,
        )

        event_aal = SimEvent.create(EventType.LIFTOFF, 0.0, "AAL123")
        event_dal = SimEvent.create(EventType.LIFTOFF, 0.0, "DAL456")

        assert sub.matches(event_aal) is True
        assert sub.matches(event_dal) is False

    def test_subscription_filter_requires_type_match(self, mock_handler):
        """Test filter function is only checked if type matches."""
        filter_called = []

        def tracking_filter(event: SimEvent) -> bool:
            filter_called.append(event)
            return True

        sub = Subscription(
            subscription_id="sub1",
            event_types={EventType.LIFTOFF},
            handler=mock_handler,
            filter_fn=tracking_filter,
        )

        # Event type doesn't match - filter shouldn't be called
        wrong_type = SimEvent.create(EventType.SIM_TICK, 0.0, "test")
        sub.matches(wrong_type)
        assert len(filter_called) == 0

        # Event type matches - filter should be called
        right_type = SimEvent.create(EventType.LIFTOFF, 0.0, "test")
        sub.matches(right_type)
        assert len(filter_called) == 1


class TestEventBus:
    """Tests for EventBus class."""

    @pytest.fixture
    def bus(self):
        """Create a fresh EventBus for each test."""
        return EventBus()

    def test_initialization(self, bus):
        """Test EventBus initializes correctly."""
        assert bus.pending_count == 0
        assert bus.processed_count == 0
        assert repr(bus) == "EventBus(pending=0, processed=0, subscriptions=0)"

    def test_schedule_event(self, bus):
        """Test scheduling an event."""
        event = SimEvent.create(EventType.SIM_TICK, 100.0, "sim")
        event_id = bus.schedule(event)

        assert event_id == event.event_id
        assert bus.pending_count == 1

    def test_schedule_multiple_events(self, bus):
        """Test scheduling multiple events."""
        bus.schedule(SimEvent.create(EventType.SIM_TICK, 100.0, "sim"))
        bus.schedule(SimEvent.create(EventType.SIM_TICK, 200.0, "sim"))
        bus.schedule(SimEvent.create(EventType.SIM_TICK, 50.0, "sim"))

        assert bus.pending_count == 3

    def test_schedule_immediate(self, bus):
        """Test schedule_immediate convenience method."""
        event_id = bus.schedule_immediate(
            EventType.LIFTOFF,
            current_time=100.0,
            source="AAL123",
            target="KJFK",
            data={"runway": "31L"},
        )

        assert bus.pending_count == 1
        event = bus.peek_next()
        assert event.scheduled_time == 100.0
        assert event.source == "AAL123"
        assert event.data["runway"] == "31L"

    def test_schedule_delayed(self, bus):
        """Test schedule_delayed convenience method."""
        event_id = bus.schedule_delayed(
            EventType.TOUCHDOWN,
            current_time=100.0,
            delay=30.0,
            source="AAL123",
        )

        event = bus.peek_next()
        assert event.scheduled_time == 130.0

    def test_cancel_event(self, bus):
        """Test cancelling a scheduled event."""
        event = SimEvent.create(EventType.SIM_TICK, 100.0, "sim")
        event_id = bus.schedule(event)

        assert bus.pending_count == 1
        result = bus.cancel(event_id)

        assert result is True
        assert bus.pending_count == 0

    def test_cancel_nonexistent_event(self, bus):
        """Test cancelling an event that doesn't exist."""
        result = bus.cancel("nonexistent-id")
        assert result is False

    def test_peek_next_empty_queue(self, bus):
        """Test peeking at empty queue."""
        assert bus.peek_next() is None

    def test_peek_next_returns_earliest(self, bus):
        """Test peek_next returns the earliest event."""
        bus.schedule(SimEvent.create(EventType.SIM_TICK, 200.0, "sim"))
        bus.schedule(SimEvent.create(EventType.LIFTOFF, 100.0, "aircraft"))
        bus.schedule(SimEvent.create(EventType.TOUCHDOWN, 150.0, "aircraft"))

        next_event = bus.peek_next()
        assert next_event.scheduled_time == 100.0
        assert next_event.event_type == EventType.LIFTOFF
        # Peek shouldn't remove from queue
        assert bus.pending_count == 3

    def test_time_until_next_empty(self, bus):
        """Test time_until_next with empty queue."""
        assert bus.time_until_next(0.0) is None

    def test_time_until_next(self, bus):
        """Test time_until_next calculation."""
        bus.schedule(SimEvent.create(EventType.SIM_TICK, 100.0, "sim"))

        assert bus.time_until_next(50.0) == 50.0
        assert bus.time_until_next(100.0) == 0.0
        assert bus.time_until_next(150.0) == 0.0  # Already past

    def test_subscribe(self, bus):
        """Test subscribing to events."""
        handler = AsyncMock()
        sub_id = bus.subscribe([EventType.LIFTOFF], handler)

        assert sub_id is not None
        assert "subscriptions=1" in repr(bus)

    def test_subscribe_multiple_types(self, bus):
        """Test subscribing to multiple event types."""
        handler = AsyncMock()
        sub_id = bus.subscribe(
            [EventType.LIFTOFF, EventType.TOUCHDOWN, EventType.TAXI_OUT_START],
            handler,
        )

        assert sub_id is not None

    def test_unsubscribe(self, bus):
        """Test unsubscribing from events."""
        handler = AsyncMock()
        sub_id = bus.subscribe([EventType.LIFTOFF], handler)

        result = bus.unsubscribe(sub_id)
        assert result is True
        assert "subscriptions=0" in repr(bus)

    def test_unsubscribe_nonexistent(self, bus):
        """Test unsubscribing with invalid ID."""
        result = bus.unsubscribe("nonexistent-id")
        assert result is False

    @pytest.mark.asyncio
    async def test_process_next_empty(self, bus):
        """Test processing from empty queue."""
        result = await bus.process_next()
        assert result is None

    @pytest.mark.asyncio
    async def test_process_next_returns_event(self, bus):
        """Test process_next returns the processed event."""
        bus.schedule(SimEvent.create(EventType.SIM_TICK, 100.0, "sim"))

        event = await bus.process_next()
        assert event is not None
        assert event.event_type == EventType.SIM_TICK
        assert bus.pending_count == 0
        assert bus.processed_count == 1

    @pytest.mark.asyncio
    async def test_process_next_calls_handlers(self, bus):
        """Test that processing calls subscribed handlers."""
        handler = AsyncMock()
        bus.subscribe([EventType.LIFTOFF], handler)
        bus.schedule(SimEvent.create(EventType.LIFTOFF, 0.0, "AAL123"))

        await bus.process_next()

        handler.assert_called_once()
        call_args = handler.call_args[0][0]
        assert call_args.event_type == EventType.LIFTOFF

    @pytest.mark.asyncio
    async def test_process_next_calls_multiple_handlers(self, bus):
        """Test multiple handlers are called for same event."""
        handler1 = AsyncMock()
        handler2 = AsyncMock()
        bus.subscribe([EventType.LIFTOFF], handler1)
        bus.subscribe([EventType.LIFTOFF], handler2)
        bus.schedule(SimEvent.create(EventType.LIFTOFF, 0.0, "AAL123"))

        await bus.process_next()

        handler1.assert_called_once()
        handler2.assert_called_once()

    @pytest.mark.asyncio
    async def test_process_next_handler_filter(self, bus):
        """Test handler with filter only receives matching events."""
        handler = AsyncMock()
        bus.subscribe(
            [EventType.LIFTOFF],
            handler,
            filter_fn=lambda e: e.source.startswith("AAL"),
        )

        bus.schedule(SimEvent.create(EventType.LIFTOFF, 0.0, "DAL456"))
        await bus.process_next()
        handler.assert_not_called()

        bus.schedule(SimEvent.create(EventType.LIFTOFF, 0.0, "AAL123"))
        await bus.process_next()
        handler.assert_called_once()

    @pytest.mark.asyncio
    async def test_process_until(self, bus):
        """Test processing events up to a time."""
        bus.schedule(SimEvent.create(EventType.SIM_TICK, 10.0, "sim"))
        bus.schedule(SimEvent.create(EventType.SIM_TICK, 20.0, "sim"))
        bus.schedule(SimEvent.create(EventType.SIM_TICK, 30.0, "sim"))
        bus.schedule(SimEvent.create(EventType.SIM_TICK, 40.0, "sim"))

        count = await bus.process_until(25.0)

        assert count == 2  # Events at 10.0 and 20.0
        assert bus.pending_count == 2  # Events at 30.0 and 40.0 remain
        assert bus.processed_count == 2

    @pytest.mark.asyncio
    async def test_process_until_includes_boundary(self, bus):
        """Test process_until includes events exactly at the time."""
        bus.schedule(SimEvent.create(EventType.SIM_TICK, 100.0, "sim"))

        count = await bus.process_until(100.0)
        assert count == 1

    @pytest.mark.asyncio
    async def test_handler_error_isolation(self, bus):
        """Test that handler errors don't break processing."""
        error_handler = AsyncMock(side_effect=Exception("Handler error"))
        good_handler = AsyncMock()

        bus.subscribe([EventType.LIFTOFF], error_handler)
        bus.subscribe([EventType.LIFTOFF], good_handler)
        bus.schedule(SimEvent.create(EventType.LIFTOFF, 0.0, "test"))

        # Should not raise despite error in one handler
        event = await bus.process_next()
        assert event is not None
        # Both handlers should have been called
        error_handler.assert_called_once()
        good_handler.assert_called_once()

    def test_get_history_empty(self, bus):
        """Test getting history when no events processed."""
        history = bus.get_history()
        assert history == []

    @pytest.mark.asyncio
    async def test_get_history_after_processing(self, bus):
        """Test getting history after processing events."""
        bus.schedule(SimEvent.create(EventType.SIM_TICK, 0.0, "sim"))
        bus.schedule(SimEvent.create(EventType.LIFTOFF, 1.0, "AAL123"))

        await bus.process_until(10.0)

        history = bus.get_history()
        assert len(history) == 2
        # History should be in chronological order
        assert history[0].event_type == EventType.SIM_TICK
        assert history[1].event_type == EventType.LIFTOFF

    @pytest.mark.asyncio
    async def test_get_history_filter_by_type(self, bus):
        """Test filtering history by event type."""
        bus.schedule(SimEvent.create(EventType.SIM_TICK, 0.0, "sim"))
        bus.schedule(SimEvent.create(EventType.LIFTOFF, 1.0, "AAL123"))
        bus.schedule(SimEvent.create(EventType.SIM_TICK, 2.0, "sim"))

        await bus.process_until(10.0)

        history = bus.get_history(event_types=[EventType.LIFTOFF])
        assert len(history) == 1
        assert history[0].event_type == EventType.LIFTOFF

    @pytest.mark.asyncio
    async def test_get_history_filter_by_source(self, bus):
        """Test filtering history by source."""
        bus.schedule(SimEvent.create(EventType.LIFTOFF, 0.0, "AAL123"))
        bus.schedule(SimEvent.create(EventType.LIFTOFF, 1.0, "DAL456"))
        bus.schedule(SimEvent.create(EventType.TOUCHDOWN, 2.0, "AAL123"))

        await bus.process_until(10.0)

        history = bus.get_history(source="AAL123")
        assert len(history) == 2
        assert all(e.source == "AAL123" for e in history)

    @pytest.mark.asyncio
    async def test_get_history_limit(self, bus):
        """Test history limit parameter."""
        for i in range(10):
            bus.schedule(SimEvent.create(EventType.SIM_TICK, float(i), "sim"))

        await bus.process_until(100.0)

        history = bus.get_history(limit=5)
        assert len(history) == 5

    def test_clear_queue(self, bus):
        """Test clearing the event queue."""
        bus.schedule(SimEvent.create(EventType.SIM_TICK, 100.0, "sim"))
        bus.schedule(SimEvent.create(EventType.SIM_TICK, 200.0, "sim"))

        bus.clear()

        assert bus.pending_count == 0

    @pytest.mark.asyncio
    async def test_clear_history(self, bus):
        """Test clearing event history."""
        bus.schedule(SimEvent.create(EventType.SIM_TICK, 0.0, "sim"))
        await bus.process_next()

        assert len(bus.get_history()) == 1

        bus.clear_history()

        assert len(bus.get_history()) == 0

    @pytest.mark.asyncio
    async def test_history_limit_enforced(self, bus):
        """Test that history doesn't exceed limit."""
        bus._history_limit = 10

        for i in range(20):
            bus.schedule(SimEvent.create(EventType.SIM_TICK, float(i), "sim"))

        await bus.process_until(100.0)

        # Internal history should be limited
        assert len(bus._event_history) == 10

    def test_sequence_counter_increments(self, bus):
        """Test that sequence counter increments with each schedule."""
        event1 = SimEvent.create(EventType.SIM_TICK, 100.0, "sim")
        event2 = SimEvent.create(EventType.SIM_TICK, 100.0, "sim")

        bus.schedule(event1)
        bus.schedule(event2)

        assert event1.sequence == 0
        assert event2.sequence == 1

    @pytest.mark.asyncio
    async def test_priority_ordering_in_processing(self, bus):
        """Test events are processed in priority order at same time."""
        processed_order = []

        async def track_handler(event: SimEvent):
            processed_order.append(event.event_type)

        bus.subscribe(list(EventType), track_handler)

        # Schedule at same time but different priorities
        bus.schedule(SimEvent.create(
            EventType.SIM_TICK, 100.0, "sim", priority=EventPriority.LOW
        ))
        bus.schedule(SimEvent.create(
            EventType.SEPARATION_VIOLATION, 100.0, "safety",
            priority=EventPriority.CRITICAL
        ))
        bus.schedule(SimEvent.create(
            EventType.CLEARANCE_ISSUED, 100.0, "atc",
            priority=EventPriority.NORMAL
        ))

        await bus.process_until(100.0)

        # Critical should come first, then Normal, then Low
        assert processed_order[0] == EventType.SEPARATION_VIOLATION
        assert processed_order[1] == EventType.CLEARANCE_ISSUED
        assert processed_order[2] == EventType.SIM_TICK


class TestEventBusIntegration:
    """Integration tests for EventBus with realistic scenarios."""

    @pytest.mark.asyncio
    async def test_flight_lifecycle_events(self):
        """Test processing a sequence of flight lifecycle events."""
        bus = EventBus()
        events_received = []

        async def track_events(event: SimEvent):
            events_received.append(event.event_type)

        bus.subscribe([
            EventType.FLIGHT_CREATED,
            EventType.PUSHBACK_START,
            EventType.TAXI_OUT_START,
            EventType.TAKEOFF_ROLL,
            EventType.LIFTOFF,
        ], track_events)

        # Schedule flight events in sequence
        bus.schedule(SimEvent.create(EventType.FLIGHT_CREATED, 0.0, "AAL123"))
        bus.schedule(SimEvent.create(EventType.PUSHBACK_START, 10.0, "AAL123"))
        bus.schedule(SimEvent.create(EventType.TAXI_OUT_START, 15.0, "AAL123"))
        bus.schedule(SimEvent.create(EventType.TAKEOFF_ROLL, 25.0, "AAL123"))
        bus.schedule(SimEvent.create(EventType.LIFTOFF, 26.0, "AAL123"))

        await bus.process_until(30.0)

        assert events_received == [
            EventType.FLIGHT_CREATED,
            EventType.PUSHBACK_START,
            EventType.TAXI_OUT_START,
            EventType.TAKEOFF_ROLL,
            EventType.LIFTOFF,
        ]

    @pytest.mark.asyncio
    async def test_concurrent_handlers(self):
        """Test that multiple handlers run concurrently."""
        bus = EventBus()
        call_times = []

        async def slow_handler(event: SimEvent):
            call_times.append(("start", asyncio.get_event_loop().time()))
            await asyncio.sleep(0.1)
            call_times.append(("end", asyncio.get_event_loop().time()))

        # Subscribe two handlers
        bus.subscribe([EventType.SIM_TICK], slow_handler)
        bus.subscribe([EventType.SIM_TICK], slow_handler)

        bus.schedule(SimEvent.create(EventType.SIM_TICK, 0.0, "sim"))

        start = asyncio.get_event_loop().time()
        await bus.process_next()
        elapsed = asyncio.get_event_loop().time() - start

        # Should take ~0.1s (concurrent), not ~0.2s (sequential)
        assert elapsed < 0.15

    @pytest.mark.asyncio
    async def test_dynamic_subscription(self):
        """Test subscribing/unsubscribing during simulation."""
        bus = EventBus()
        received = []

        async def handler(event: SimEvent):
            received.append(event.event_type)

        # Start with no subscriptions
        bus.schedule(SimEvent.create(EventType.SIM_TICK, 0.0, "sim"))
        await bus.process_next()
        assert len(received) == 0

        # Subscribe
        sub_id = bus.subscribe([EventType.SIM_TICK], handler)
        bus.schedule(SimEvent.create(EventType.SIM_TICK, 1.0, "sim"))
        await bus.process_next()
        assert len(received) == 1

        # Unsubscribe
        bus.unsubscribe(sub_id)
        bus.schedule(SimEvent.create(EventType.SIM_TICK, 2.0, "sim"))
        await bus.process_next()
        assert len(received) == 1  # No new events received
