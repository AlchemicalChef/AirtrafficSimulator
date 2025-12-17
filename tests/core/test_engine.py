"""
Tests for the simulation engine.

Tests cover:
- SimulationState enum values and transitions
- SimulationConfig dataclass defaults and customization
- WorldState entity management
- SimulationEngine lifecycle operations
- Event scheduling and processing
- Tick execution and callbacks
"""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from atcsim.core.engine import (
    SimulationConfig,
    SimulationEngine,
    SimulationState,
    WorldState,
)
from atcsim.core.event_bus import EventType
from atcsim.core.time_manager import TimeManagerConfig, SimulationTime
from atcsim.entities.aircraft import Aircraft, Position3D, Velocity3D, AircraftState
from atcsim.entities.airport import Airport
from atcsim.physics.physics_engine import PhysicsConfig


class TestSimulationState:
    """Tests for SimulationState enum."""

    def test_initialized_state_exists(self):
        """Test INITIALIZED state exists."""
        assert SimulationState.INITIALIZED is not None

    def test_running_state_exists(self):
        """Test RUNNING state exists."""
        assert SimulationState.RUNNING is not None

    def test_paused_state_exists(self):
        """Test PAUSED state exists."""
        assert SimulationState.PAUSED is not None

    def test_stopped_state_exists(self):
        """Test STOPPED state exists."""
        assert SimulationState.STOPPED is not None

    def test_error_state_exists(self):
        """Test ERROR state exists."""
        assert SimulationState.ERROR is not None

    def test_all_states_unique(self):
        """Test all states have unique values."""
        states = [
            SimulationState.INITIALIZED,
            SimulationState.RUNNING,
            SimulationState.PAUSED,
            SimulationState.STOPPED,
            SimulationState.ERROR,
        ]
        values = [s.value for s in states]
        assert len(values) == len(set(values))


class TestSimulationConfig:
    """Tests for SimulationConfig dataclass."""

    def test_default_initialization(self):
        """Test default configuration values."""
        config = SimulationConfig()

        assert isinstance(config.time_config, TimeManagerConfig)
        assert isinstance(config.physics_config, PhysicsConfig)
        assert config.physics_updates_per_second == 50.0
        assert config.agent_updates_per_second == 1.0
        assert config.max_aircraft == 100
        assert config.max_events_per_tick == 1000

    def test_custom_physics_rate(self):
        """Test custom physics update rate."""
        config = SimulationConfig(physics_updates_per_second=100.0)

        assert config.physics_updates_per_second == 100.0

    def test_custom_agent_rate(self):
        """Test custom agent update rate."""
        config = SimulationConfig(agent_updates_per_second=2.0)

        assert config.agent_updates_per_second == 2.0

    def test_custom_max_aircraft(self):
        """Test custom max aircraft limit."""
        config = SimulationConfig(max_aircraft=50)

        assert config.max_aircraft == 50

    def test_custom_max_events(self):
        """Test custom max events per tick."""
        config = SimulationConfig(max_events_per_tick=500)

        assert config.max_events_per_tick == 500


class TestWorldState:
    """Tests for WorldState dataclass."""

    @pytest.fixture
    def world_state(self):
        """Create a fresh world state."""
        return WorldState()

    @pytest.fixture
    def sample_aircraft(self):
        """Create a sample aircraft for testing."""
        return Aircraft(
            callsign="AAL123",
            aircraft_type="B738",
        )

    @pytest.fixture
    def sample_airport(self):
        """Create a sample airport for testing."""
        return Airport(
            icao="KJFK",
            name="John F. Kennedy International",
        )

    def test_default_initialization(self, world_state):
        """Test default world state values."""
        assert world_state.aircraft == {}
        assert world_state.airports == {}
        assert world_state.total_flights == 0
        assert world_state.active_flights == 0
        assert world_state.completed_flights == 0

    def test_add_aircraft(self, world_state, sample_aircraft):
        """Test adding an aircraft."""
        world_state.add_aircraft(sample_aircraft)

        assert "AAL123" in world_state.aircraft
        assert world_state.aircraft["AAL123"] == sample_aircraft
        assert world_state.total_flights == 1
        assert world_state.active_flights == 1
        assert world_state.completed_flights == 0

    def test_add_multiple_aircraft(self, world_state):
        """Test adding multiple aircraft."""
        aircraft1 = Aircraft(callsign="AAL123", aircraft_type="B738")
        aircraft2 = Aircraft(callsign="UAL456", aircraft_type="A320")

        world_state.add_aircraft(aircraft1)
        world_state.add_aircraft(aircraft2)

        assert len(world_state.aircraft) == 2
        assert world_state.total_flights == 2
        assert world_state.active_flights == 2

    def test_remove_aircraft(self, world_state, sample_aircraft):
        """Test removing an aircraft."""
        world_state.add_aircraft(sample_aircraft)
        removed = world_state.remove_aircraft("AAL123")

        assert removed == sample_aircraft
        assert "AAL123" not in world_state.aircraft
        assert world_state.active_flights == 0
        assert world_state.completed_flights == 1

    def test_remove_nonexistent_aircraft(self, world_state):
        """Test removing an aircraft that doesn't exist."""
        result = world_state.remove_aircraft("NONEXISTENT")

        assert result is None
        assert world_state.completed_flights == 0

    def test_get_aircraft(self, world_state, sample_aircraft):
        """Test getting an aircraft by callsign."""
        world_state.add_aircraft(sample_aircraft)

        result = world_state.get_aircraft("AAL123")

        assert result == sample_aircraft

    def test_get_nonexistent_aircraft(self, world_state):
        """Test getting an aircraft that doesn't exist."""
        result = world_state.get_aircraft("NONEXISTENT")

        assert result is None

    def test_add_airport(self, world_state, sample_airport):
        """Test adding an airport."""
        world_state.add_airport(sample_airport)

        assert "KJFK" in world_state.airports
        assert world_state.airports["KJFK"] == sample_airport

    def test_get_airport(self, world_state, sample_airport):
        """Test getting an airport by ICAO code."""
        world_state.add_airport(sample_airport)

        result = world_state.get_airport("KJFK")

        assert result == sample_airport

    def test_get_nonexistent_airport(self, world_state):
        """Test getting an airport that doesn't exist."""
        result = world_state.get_airport("XXXX")

        assert result is None

    def test_flight_statistics_accumulate(self, world_state):
        """Test that flight statistics accumulate correctly."""
        # Add 3 aircraft
        for i in range(3):
            ac = Aircraft(callsign=f"AAL{i}", aircraft_type="B738")
            world_state.add_aircraft(ac)

        assert world_state.total_flights == 3
        assert world_state.active_flights == 3

        # Remove 2 aircraft
        world_state.remove_aircraft("AAL0")
        world_state.remove_aircraft("AAL1")

        assert world_state.total_flights == 3
        assert world_state.active_flights == 1
        assert world_state.completed_flights == 2


class TestSimulationEngineInitialization:
    """Tests for SimulationEngine initialization."""

    def test_default_initialization(self):
        """Test engine initializes with defaults."""
        engine = SimulationEngine()

        assert engine.config is not None
        assert engine.time_manager is not None
        assert engine.event_bus is not None
        assert engine.atmosphere is not None
        assert engine.physics is not None
        assert engine.world is not None
        assert engine.state == SimulationState.INITIALIZED
        assert engine.tick_count == 0

    def test_initialization_with_config(self):
        """Test engine initializes with custom config."""
        config = SimulationConfig(max_aircraft=50)
        engine = SimulationEngine(config)

        assert engine.config.max_aircraft == 50

    def test_initial_state_is_initialized(self):
        """Test engine starts in INITIALIZED state."""
        engine = SimulationEngine()

        assert engine.state == SimulationState.INITIALIZED


class TestSimulationEngineAircraftManagement:
    """Tests for aircraft management in SimulationEngine."""

    @pytest.fixture
    def engine(self):
        """Create a simulation engine for testing."""
        return SimulationEngine()

    @pytest.fixture
    def sample_aircraft(self):
        """Create a sample aircraft."""
        return Aircraft(
            callsign="AAL123",
            aircraft_type="B738",
        )

    def test_add_aircraft(self, engine, sample_aircraft):
        """Test adding an aircraft to the simulation."""
        engine.add_aircraft(sample_aircraft)

        assert engine.get_aircraft("AAL123") == sample_aircraft
        assert len(engine.get_all_aircraft()) == 1

    def test_add_aircraft_respects_limit(self, engine):
        """Test that aircraft limit is enforced."""
        # Set a low limit for testing
        engine.config.max_aircraft = 2

        engine.add_aircraft(Aircraft(callsign="AAL1", aircraft_type="B738"))
        engine.add_aircraft(Aircraft(callsign="AAL2", aircraft_type="B738"))

        with pytest.raises(ValueError, match="Maximum aircraft limit"):
            engine.add_aircraft(Aircraft(callsign="AAL3", aircraft_type="B738"))

    def test_remove_aircraft(self, engine, sample_aircraft):
        """Test removing an aircraft from the simulation."""
        engine.add_aircraft(sample_aircraft)
        removed = engine.remove_aircraft("AAL123")

        assert removed == sample_aircraft
        assert engine.get_aircraft("AAL123") is None

    def test_remove_nonexistent_aircraft(self, engine):
        """Test removing an aircraft that doesn't exist."""
        result = engine.remove_aircraft("NONEXISTENT")

        assert result is None

    def test_get_all_aircraft(self, engine):
        """Test getting all aircraft."""
        ac1 = Aircraft(callsign="AAL1", aircraft_type="B738")
        ac2 = Aircraft(callsign="UAL2", aircraft_type="A320")

        engine.add_aircraft(ac1)
        engine.add_aircraft(ac2)

        all_aircraft = engine.get_all_aircraft()

        assert len(all_aircraft) == 2
        assert ac1 in all_aircraft
        assert ac2 in all_aircraft


class TestSimulationEngineAirportManagement:
    """Tests for airport management in SimulationEngine."""

    @pytest.fixture
    def engine(self):
        """Create a simulation engine for testing."""
        return SimulationEngine()

    @pytest.fixture
    def sample_airport(self):
        """Create a sample airport."""
        return Airport(
            icao="KJFK",
            name="John F. Kennedy International",
        )

    def test_add_airport(self, engine, sample_airport):
        """Test adding an airport to the simulation."""
        engine.add_airport(sample_airport)

        assert "KJFK" in engine.world.airports


class TestSimulationEngineStateTransitions:
    """Tests for simulation state transitions."""

    @pytest.fixture
    def engine(self):
        """Create a simulation engine for testing."""
        return SimulationEngine()

    @pytest.mark.asyncio
    async def test_start_transitions_to_running(self, engine):
        """Test that start() transitions to RUNNING state."""
        await engine.start()

        assert engine.state == SimulationState.RUNNING

    @pytest.mark.asyncio
    async def test_start_when_already_running(self, engine):
        """Test that start() is idempotent when already running."""
        await engine.start()
        await engine.start()  # Should not raise

        assert engine.state == SimulationState.RUNNING

    @pytest.mark.asyncio
    async def test_stop_transitions_to_stopped(self, engine):
        """Test that stop() transitions to STOPPED state."""
        await engine.start()
        await engine.stop()

        assert engine.state == SimulationState.STOPPED

    def test_pause_transitions_to_paused(self, engine):
        """Test that pause() transitions to PAUSED state."""
        # Manually set to running for this synchronous test
        engine._running = True
        engine._state = SimulationState.RUNNING

        engine.pause()

        assert engine.state == SimulationState.PAUSED

    def test_pause_only_when_running(self, engine):
        """Test that pause() only works when running."""
        engine.pause()  # Should do nothing

        assert engine.state == SimulationState.INITIALIZED

    def test_resume_transitions_to_running(self, engine):
        """Test that resume() transitions from PAUSED to RUNNING."""
        # Set up paused state
        engine._state = SimulationState.PAUSED

        engine.resume()

        assert engine.state == SimulationState.RUNNING

    def test_resume_only_when_paused(self, engine):
        """Test that resume() only works when paused."""
        engine.resume()  # Should do nothing

        assert engine.state == SimulationState.INITIALIZED


class TestSimulationEngineCallbacks:
    """Tests for callback registration and invocation."""

    @pytest.fixture
    def engine(self):
        """Create a simulation engine for testing."""
        return SimulationEngine()

    def test_register_tick_callback(self, engine):
        """Test registering a tick callback."""
        callback = MagicMock()
        engine.on_tick(callback)

        assert callback in engine._on_tick_callbacks

    def test_register_state_change_callback(self, engine):
        """Test registering a state change callback."""
        callback = MagicMock()
        engine.on_state_change(callback)

        assert callback in engine._on_state_change_callbacks

    def test_state_change_callback_invoked(self, engine):
        """Test that state change callbacks are invoked."""
        callback = MagicMock()
        engine.on_state_change(callback)

        # Trigger state change
        engine._set_state(SimulationState.RUNNING)

        callback.assert_called_once_with(SimulationState.RUNNING)

    def test_state_change_callback_error_handled(self, engine):
        """Test that callback errors don't crash the engine."""
        bad_callback = MagicMock(side_effect=Exception("Test error"))
        good_callback = MagicMock()

        engine.on_state_change(bad_callback)
        engine.on_state_change(good_callback)

        # Should not raise, and good callback should still be called
        engine._set_state(SimulationState.RUNNING)

        bad_callback.assert_called_once()
        good_callback.assert_called_once()


class TestSimulationEngineTick:
    """Tests for simulation tick execution."""

    @pytest.fixture
    def engine(self):
        """Create a simulation engine for testing."""
        return SimulationEngine()

    @pytest.mark.asyncio
    async def test_tick_returns_zero_when_not_running(self, engine):
        """Test that tick returns 0 when not running."""
        delta_t = await engine.tick()

        assert delta_t == 0.0

    @pytest.mark.asyncio
    async def test_tick_increments_tick_count(self, engine):
        """Test that tick increments the tick counter."""
        await engine.start()

        initial_count = engine.tick_count
        await engine.tick()

        assert engine.tick_count == initial_count + 1

    @pytest.mark.asyncio
    async def test_tick_invokes_callbacks(self, engine):
        """Test that tick invokes tick callbacks."""
        callback = MagicMock()
        engine.on_tick(callback)

        await engine.start()
        await engine.tick()

        callback.assert_called_once()

    @pytest.mark.asyncio
    async def test_tick_callback_error_handled(self, engine):
        """Test that callback errors don't crash the engine."""
        bad_callback = MagicMock(side_effect=Exception("Test error"))
        engine.on_tick(bad_callback)

        await engine.start()
        # Should not raise
        await engine.tick()

        bad_callback.assert_called_once()


class TestSimulationEngineRun:
    """Tests for simulation run methods."""

    @pytest.fixture
    def engine(self):
        """Create a simulation engine for testing."""
        return SimulationEngine()

    @pytest.mark.asyncio
    async def test_run_for_duration(self, engine):
        """Test running for a specific duration."""
        # Use a very short duration for testing
        await engine.run_for(duration_seconds=0.1)

        assert engine.state == SimulationState.STOPPED
        assert engine.tick_count > 0

    @pytest.mark.asyncio
    async def test_run_until_time(self, engine):
        """Test running until a specific time."""
        # Use the + operator to properly create a SimulationTime
        target_time = engine.time_manager.sim_time + 0.1

        await engine.run_until(target_time)

        assert engine.state == SimulationState.STOPPED


class TestSimulationEngineTimeScale:
    """Tests for time scale management."""

    @pytest.fixture
    def engine(self):
        """Create a simulation engine for testing."""
        return SimulationEngine()

    def test_set_time_scale(self, engine):
        """Test setting time scale."""
        engine.set_time_scale(10.0)

        assert engine.time_manager.time_scale == 10.0

    def test_set_time_scale_zero_raises(self, engine):
        """Test setting time scale to zero raises ValueError."""
        with pytest.raises(ValueError, match="Time scale must be positive"):
            engine.set_time_scale(0.0)


class TestSimulationEngineStatistics:
    """Tests for simulation statistics."""

    @pytest.fixture
    def engine(self):
        """Create a simulation engine for testing."""
        return SimulationEngine()

    def test_get_statistics(self, engine):
        """Test getting simulation statistics."""
        stats = engine.get_statistics()

        assert "state" in stats
        assert "sim_time" in stats
        assert "time_scale" in stats
        assert "tick_count" in stats
        assert "events_processed" in stats
        assert "events_pending" in stats
        assert "total_flights" in stats
        assert "active_flights" in stats
        assert "completed_flights" in stats
        assert "airports" in stats

    def test_statistics_reflect_state(self, engine):
        """Test that statistics reflect current state."""
        engine.add_aircraft(Aircraft(callsign="AAL1", aircraft_type="B738"))

        stats = engine.get_statistics()

        assert stats["state"] == "INITIALIZED"
        assert stats["total_flights"] == 1
        assert stats["active_flights"] == 1


class TestSimulationEngineRepr:
    """Tests for SimulationEngine string representation."""

    def test_repr(self):
        """Test engine repr."""
        engine = SimulationEngine()

        result = repr(engine)

        assert "SimulationEngine" in result
        assert "INITIALIZED" in result


class TestSimulationEngineProperties:
    """Tests for SimulationEngine properties."""

    @pytest.fixture
    def engine(self):
        """Create a simulation engine for testing."""
        return SimulationEngine()

    def test_state_property(self, engine):
        """Test state property."""
        assert engine.state == SimulationState.INITIALIZED

    def test_sim_time_property(self, engine):
        """Test sim_time property returns TimeManager's time."""
        assert engine.sim_time == engine.time_manager.sim_time

    def test_tick_count_property(self, engine):
        """Test tick_count property."""
        assert engine.tick_count == 0
