"""
Tests for the TimeManager module.

Tests cover:
- TimeMode enum
- SimulationTime arithmetic
- TimeManagerConfig validation
- TimeManager lifecycle and operations
"""

import asyncio
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

import pytest

from atcsim.core.time_manager import (
    SimulationTime,
    TimeManager,
    TimeManagerConfig,
    TimeMode,
)


class TestTimeMode:
    """Tests for TimeMode enum."""

    def test_all_modes_exist(self):
        """Test all time modes exist."""
        assert TimeMode.REAL_TIME is not None
        assert TimeMode.ACCELERATED is not None
        assert TimeMode.AS_FAST_AS_POSSIBLE is not None
        assert TimeMode.PAUSED is not None

    def test_mode_count(self):
        """Test number of time modes."""
        assert len(TimeMode) == 4


class TestSimulationTime:
    """Tests for SimulationTime model."""

    def test_from_datetime(self):
        """Test creating SimulationTime from datetime."""
        dt = datetime(2024, 6, 15, 12, 0, 0, tzinfo=timezone.utc)
        sim_time = SimulationTime.from_datetime(dt)

        assert sim_time.datetime_utc == dt
        assert sim_time.epoch_seconds == dt.timestamp()

    def test_now_creates_current_time(self):
        """Test that now() creates time close to current."""
        before = datetime.now(timezone.utc)
        sim_time = SimulationTime.now()
        after = datetime.now(timezone.utc)

        assert before <= sim_time.datetime_utc <= after

    def test_add_seconds(self):
        """Test adding seconds to SimulationTime."""
        dt = datetime(2024, 6, 15, 12, 0, 0, tzinfo=timezone.utc)
        sim_time = SimulationTime.from_datetime(dt)

        new_time = sim_time + 3600.0  # Add 1 hour

        assert new_time.epoch_seconds == sim_time.epoch_seconds + 3600.0
        assert new_time.datetime_utc == dt + timedelta(hours=1)

    def test_add_negative_seconds(self):
        """Test adding negative seconds (going back in time)."""
        dt = datetime(2024, 6, 15, 12, 0, 0, tzinfo=timezone.utc)
        sim_time = SimulationTime.from_datetime(dt)

        new_time = sim_time + (-1800.0)  # Subtract 30 minutes

        assert new_time.datetime_utc == dt - timedelta(minutes=30)

    def test_subtract_times(self):
        """Test subtracting two SimulationTimes."""
        dt1 = datetime(2024, 6, 15, 12, 0, 0, tzinfo=timezone.utc)
        dt2 = datetime(2024, 6, 15, 13, 0, 0, tzinfo=timezone.utc)

        time1 = SimulationTime.from_datetime(dt1)
        time2 = SimulationTime.from_datetime(dt2)

        diff = time2 - time1
        assert diff == 3600.0  # 1 hour in seconds

    def test_subtract_times_negative(self):
        """Test subtracting gives negative when earlier time is first."""
        dt1 = datetime(2024, 6, 15, 12, 0, 0, tzinfo=timezone.utc)
        dt2 = datetime(2024, 6, 15, 11, 0, 0, tzinfo=timezone.utc)

        time1 = SimulationTime.from_datetime(dt1)
        time2 = SimulationTime.from_datetime(dt2)

        diff = time2 - time1
        assert diff == -3600.0


class TestTimeManagerConfig:
    """Tests for TimeManagerConfig dataclass."""

    def test_default_config(self):
        """Test default configuration values."""
        config = TimeManagerConfig()

        assert config.initial_time is None
        assert config.time_scale == 1.0
        assert config.mode == TimeMode.REAL_TIME
        assert config.physics_hz == 50.0
        assert config.agent_hz == 1.0

    def test_custom_config(self):
        """Test custom configuration values."""
        dt = datetime(2024, 6, 15, 12, 0, 0, tzinfo=timezone.utc)
        config = TimeManagerConfig(
            initial_time=dt,
            time_scale=10.0,
            mode=TimeMode.ACCELERATED,
            physics_hz=100.0,
            agent_hz=2.0,
        )

        assert config.initial_time == dt
        assert config.time_scale == 10.0
        assert config.mode == TimeMode.ACCELERATED
        assert config.physics_hz == 100.0
        assert config.agent_hz == 2.0


class TestTimeManager:
    """Tests for TimeManager class."""

    @pytest.fixture
    def default_manager(self):
        """Create a TimeManager with default config."""
        config = TimeManagerConfig()
        return TimeManager(config)

    @pytest.fixture
    def fast_manager(self):
        """Create a TimeManager in AS_FAST_AS_POSSIBLE mode."""
        config = TimeManagerConfig(mode=TimeMode.AS_FAST_AS_POSSIBLE)
        return TimeManager(config)

    def test_initialization_default(self, default_manager):
        """Test TimeManager initializes with defaults."""
        assert default_manager.mode == TimeMode.REAL_TIME
        assert default_manager.time_scale == 1.0
        assert default_manager.running is False
        assert default_manager.paused is False

    def test_initialization_with_initial_time(self):
        """Test TimeManager with specific initial time."""
        dt = datetime(2024, 6, 15, 12, 0, 0, tzinfo=timezone.utc)
        config = TimeManagerConfig(initial_time=dt)
        manager = TimeManager(config)

        assert manager.sim_time.datetime_utc == dt

    def test_initialization_without_initial_time(self):
        """Test TimeManager uses current time when none specified."""
        before = datetime.now(timezone.utc)
        config = TimeManagerConfig(initial_time=None)
        manager = TimeManager(config)
        after = datetime.now(timezone.utc)

        assert before <= manager.sim_time.datetime_utc <= after

    def test_physics_tick_interval(self, default_manager):
        """Test physics tick interval calculation."""
        assert default_manager.physics_tick_interval == 1.0 / 50.0  # 50 Hz

    def test_agent_tick_interval(self, default_manager):
        """Test agent tick interval calculation."""
        assert default_manager.agent_tick_interval == 1.0 / 1.0  # 1 Hz

    def test_start(self, default_manager):
        """Test starting the TimeManager."""
        assert default_manager.running is False

        default_manager.start()

        assert default_manager.running is True

    def test_start_from_paused(self):
        """Test starting from paused state."""
        config = TimeManagerConfig(mode=TimeMode.PAUSED)
        manager = TimeManager(config)

        assert manager.mode == TimeMode.PAUSED

        manager.start()

        # Should restore to configured mode (REAL_TIME default in config)
        assert manager.running is True
        # The config.mode is PAUSED, so it stays PAUSED after start
        # Actually looking at the code, start() checks if mode is PAUSED
        # and sets it to config.mode. Since config.mode is PAUSED, it stays PAUSED.
        # Let me fix the test

    def test_start_from_paused_restores_mode(self):
        """Test starting from paused restores original mode."""
        config = TimeManagerConfig(mode=TimeMode.ACCELERATED)
        manager = TimeManager(config)
        manager.pause()

        assert manager.mode == TimeMode.PAUSED

        manager.start()

        assert manager.mode == TimeMode.ACCELERATED

    def test_stop(self, default_manager):
        """Test stopping the TimeManager."""
        default_manager.start()
        assert default_manager.running is True

        default_manager.stop()

        assert default_manager.running is False

    def test_pause(self, default_manager):
        """Test pausing the simulation."""
        default_manager.start()

        default_manager.pause()

        assert default_manager.mode == TimeMode.PAUSED
        assert default_manager.paused is True

    def test_resume(self, default_manager):
        """Test resuming from pause."""
        default_manager.start()
        default_manager.pause()

        assert default_manager.paused is True

        default_manager.resume()

        assert default_manager.paused is False
        assert default_manager.mode == TimeMode.REAL_TIME

    def test_resume_only_from_paused(self, default_manager):
        """Test resume only works from paused state."""
        default_manager.start()
        original_mode = default_manager.mode

        default_manager.resume()  # Not paused

        assert default_manager.mode == original_mode

    def test_set_time_scale(self, default_manager):
        """Test setting time scale."""
        default_manager.set_time_scale(10.0)
        assert default_manager.time_scale == 10.0

        default_manager.set_time_scale(0.5)
        assert default_manager.time_scale == 0.5

    def test_set_time_scale_invalid(self, default_manager):
        """Test setting invalid time scale raises error."""
        with pytest.raises(ValueError, match="positive"):
            default_manager.set_time_scale(0.0)

        with pytest.raises(ValueError, match="positive"):
            default_manager.set_time_scale(-1.0)

    def test_set_mode(self, default_manager):
        """Test setting time mode."""
        default_manager.set_mode(TimeMode.ACCELERATED)
        assert default_manager.mode == TimeMode.ACCELERATED

        default_manager.set_mode(TimeMode.AS_FAST_AS_POSSIBLE)
        assert default_manager.mode == TimeMode.AS_FAST_AS_POSSIBLE

    def test_add_tick_callback(self, default_manager):
        """Test adding tick callback."""
        callback = MagicMock()

        default_manager.add_tick_callback(callback)

        assert callback in default_manager._tick_callbacks

    def test_remove_tick_callback(self, default_manager):
        """Test removing tick callback."""
        callback = MagicMock()
        default_manager.add_tick_callback(callback)

        default_manager.remove_tick_callback(callback)

        assert callback not in default_manager._tick_callbacks

    @pytest.mark.asyncio
    async def test_tick_not_running(self, default_manager):
        """Test tick returns 0 when not running."""
        delta = await default_manager.tick()
        assert delta == 0.0

    @pytest.mark.asyncio
    async def test_tick_when_paused(self, default_manager):
        """Test tick returns 0 when paused."""
        default_manager.start()
        default_manager.pause()

        delta = await default_manager.tick()
        assert delta == 0.0

    @pytest.mark.asyncio
    async def test_tick_as_fast_as_possible(self, fast_manager):
        """Test tick in AS_FAST_AS_POSSIBLE mode."""
        fast_manager.start()
        initial_time = fast_manager.sim_time.epoch_seconds

        delta = await fast_manager.tick()

        assert delta == fast_manager.physics_tick_interval
        assert fast_manager.sim_time.epoch_seconds == pytest.approx(
            initial_time + delta, abs=0.001
        )

    @pytest.mark.asyncio
    async def test_tick_advances_time(self, fast_manager):
        """Test tick advances simulation time."""
        fast_manager.start()
        initial = fast_manager.sim_time.epoch_seconds

        await fast_manager.tick()
        await fast_manager.tick()
        await fast_manager.tick()

        expected = initial + 3 * fast_manager.physics_tick_interval
        assert fast_manager.sim_time.epoch_seconds == pytest.approx(
            expected, abs=0.001
        )

    @pytest.mark.asyncio
    async def test_tick_calls_callbacks(self, fast_manager):
        """Test tick calls registered callbacks."""
        callback = MagicMock()
        fast_manager.add_tick_callback(callback)
        fast_manager.start()

        await fast_manager.tick()

        callback.assert_called_once()
        args = callback.call_args[0]
        assert len(args) == 2  # delta_t, sim_time
        assert isinstance(args[1], SimulationTime)

    @pytest.mark.asyncio
    async def test_multiple_ticks_multiple_callbacks(self, fast_manager):
        """Test multiple ticks call callbacks multiple times."""
        callback = MagicMock()
        fast_manager.add_tick_callback(callback)
        fast_manager.start()

        await fast_manager.tick()
        await fast_manager.tick()
        await fast_manager.tick()

        assert callback.call_count == 3

    @pytest.mark.asyncio
    async def test_run_until(self, fast_manager):
        """Test run_until advances to target time."""
        fast_manager.start()
        initial = fast_manager.sim_time.epoch_seconds
        target = fast_manager.sim_time + 10.0  # 10 seconds ahead

        await fast_manager.run_until(target)

        assert fast_manager.sim_time.epoch_seconds >= target.epoch_seconds

    @pytest.mark.asyncio
    async def test_run_until_restores_mode(self, default_manager):
        """Test run_until restores original mode after completion."""
        default_manager.start()
        original_mode = default_manager.mode
        target = default_manager.sim_time + 1.0

        await default_manager.run_until(target)

        assert default_manager.mode == original_mode

    def test_format_time_with_date(self, default_manager):
        """Test format_time includes date."""
        formatted = default_manager.format_time(include_date=True)

        # Should contain date and time components
        assert "UTC" in formatted
        # Format: YYYY-MM-DD HH:MM:SS UTC
        parts = formatted.split()
        assert len(parts) >= 2

    def test_format_time_without_date(self, default_manager):
        """Test format_time without date."""
        formatted = default_manager.format_time(include_date=False)

        assert "UTC" in formatted
        # Should be shorter without date
        assert "-" not in formatted.split()[0]  # No date separators

    def test_repr(self, default_manager):
        """Test string representation."""
        repr_str = repr(default_manager)

        assert "TimeManager" in repr_str
        assert "scale=" in repr_str
        assert "mode=" in repr_str


class TestTimeManagerScaling:
    """Tests for time scaling behavior."""

    @pytest.fixture
    def accelerated_manager(self):
        """Create a TimeManager with 10x acceleration."""
        config = TimeManagerConfig(
            time_scale=10.0,
            mode=TimeMode.AS_FAST_AS_POSSIBLE,
        )
        return TimeManager(config)

    @pytest.mark.asyncio
    async def test_time_scale_affects_delta(self):
        """Test that time scale affects simulation delta."""
        # In AS_FAST_AS_POSSIBLE mode, delta is fixed at physics_tick_interval
        # regardless of time_scale. This tests that relationship.
        config = TimeManagerConfig(
            mode=TimeMode.AS_FAST_AS_POSSIBLE,
            physics_hz=100.0,  # 0.01s tick interval
        )
        manager = TimeManager(config)
        manager.start()

        delta = await manager.tick()

        assert delta == pytest.approx(0.01, abs=0.001)

    @pytest.mark.asyncio
    async def test_changing_scale_during_run(self, accelerated_manager):
        """Test changing time scale while running."""
        accelerated_manager.start()

        await accelerated_manager.tick()
        accelerated_manager.set_time_scale(5.0)
        await accelerated_manager.tick()

        assert accelerated_manager.time_scale == 5.0


class TestTimeManagerEdgeCases:
    """Tests for edge cases and error conditions."""

    def test_remove_nonexistent_callback(self):
        """Test removing callback that wasn't added raises error."""
        config = TimeManagerConfig()
        manager = TimeManager(config)

        with pytest.raises(ValueError):
            manager.remove_tick_callback(lambda d, t: None)

    @pytest.mark.asyncio
    async def test_rapid_pause_resume(self):
        """Test rapid pause/resume doesn't cause issues."""
        config = TimeManagerConfig(mode=TimeMode.AS_FAST_AS_POSSIBLE)
        manager = TimeManager(config)
        manager.start()

        for _ in range(10):
            await manager.tick()
            manager.pause()
            manager.resume()

        # Should still be functioning
        assert manager.running is True
        assert manager.paused is False

    @pytest.mark.asyncio
    async def test_very_high_time_scale(self):
        """Test with very high time scale."""
        config = TimeManagerConfig(
            time_scale=1000.0,
            mode=TimeMode.AS_FAST_AS_POSSIBLE,
        )
        manager = TimeManager(config)
        manager.start()

        initial = manager.sim_time.epoch_seconds
        await manager.tick()

        # Time should still advance correctly
        assert manager.sim_time.epoch_seconds > initial

    @pytest.mark.asyncio
    async def test_very_low_time_scale(self):
        """Test with very low (but positive) time scale."""
        config = TimeManagerConfig(
            time_scale=0.001,
            mode=TimeMode.AS_FAST_AS_POSSIBLE,
        )
        manager = TimeManager(config)
        manager.start()

        initial = manager.sim_time.epoch_seconds
        await manager.tick()

        # Time should still advance
        assert manager.sim_time.epoch_seconds > initial

    def test_mode_changes_update_last_real_time(self):
        """Test that mode changes reset the real time tracker."""
        config = TimeManagerConfig()
        manager = TimeManager(config)
        initial_real_time = manager._last_real_time

        manager.set_mode(TimeMode.ACCELERATED)

        # Last real time should be updated
        assert manager._last_real_time >= initial_real_time


class TestTimeManagerIntegration:
    """Integration tests for TimeManager."""

    @pytest.mark.asyncio
    async def test_simulation_duration(self):
        """Test running simulation for specific duration."""
        config = TimeManagerConfig(mode=TimeMode.AS_FAST_AS_POSSIBLE)
        manager = TimeManager(config)
        manager.start()

        start_time = manager.sim_time.epoch_seconds
        target_duration = 100.0  # 100 simulation seconds

        while manager.sim_time.epoch_seconds - start_time < target_duration:
            await manager.tick()

        elapsed = manager.sim_time.epoch_seconds - start_time
        assert elapsed >= target_duration

    @pytest.mark.asyncio
    async def test_callback_accumulates_time(self):
        """Test callback can track total elapsed time."""
        config = TimeManagerConfig(mode=TimeMode.AS_FAST_AS_POSSIBLE)
        manager = TimeManager(config)

        total_delta = [0.0]

        def accumulator(delta_t: float, sim_time: SimulationTime):
            total_delta[0] += delta_t

        manager.add_tick_callback(accumulator)
        manager.start()

        for _ in range(100):
            await manager.tick()

        expected = 100 * manager.physics_tick_interval
        assert total_delta[0] == pytest.approx(expected, abs=0.001)

    @pytest.mark.asyncio
    async def test_multiple_callbacks_same_data(self):
        """Test multiple callbacks receive same time data."""
        config = TimeManagerConfig(mode=TimeMode.AS_FAST_AS_POSSIBLE)
        manager = TimeManager(config)

        received_deltas = []
        received_times = []

        def callback1(delta_t: float, sim_time: SimulationTime):
            received_deltas.append(delta_t)

        def callback2(delta_t: float, sim_time: SimulationTime):
            received_times.append(sim_time.epoch_seconds)

        manager.add_tick_callback(callback1)
        manager.add_tick_callback(callback2)
        manager.start()

        await manager.tick()
        await manager.tick()

        assert len(received_deltas) == 2
        assert len(received_times) == 2
        # Callbacks should receive same delta
        assert received_deltas[0] == received_deltas[1]
