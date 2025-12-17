"""
Time management for the simulation.

Handles simulation time progression, time scaling, and synchronization
between real-time and accelerated modes.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum, auto
from typing import Callable, Optional

from pydantic import BaseModel, Field


class TimeMode(Enum):
    """Simulation time progression modes."""

    REAL_TIME = auto()  # Sync with wall clock (1:1)
    ACCELERATED = auto()  # Run faster than real-time
    AS_FAST_AS_POSSIBLE = auto()  # No wall-clock sync, run at max speed
    PAUSED = auto()  # Time frozen


class SimulationTime(BaseModel):
    """Represents a point in simulation time."""

    epoch_seconds: float = Field(description="Seconds since simulation epoch")
    datetime_utc: datetime = Field(description="Corresponding UTC datetime")

    @classmethod
    def from_datetime(cls, dt: datetime) -> "SimulationTime":
        """Create SimulationTime from a datetime."""
        epoch = dt.timestamp()
        return cls(epoch_seconds=epoch, datetime_utc=dt)

    @classmethod
    def now(cls) -> "SimulationTime":
        """Create SimulationTime for current real-world time."""
        now = datetime.now(timezone.utc)
        return cls.from_datetime(now)

    def __add__(self, seconds: float) -> "SimulationTime":
        """Add seconds to this time."""
        from datetime import timedelta

        new_epoch = self.epoch_seconds + seconds
        new_dt = self.datetime_utc + timedelta(seconds=seconds)
        return SimulationTime(epoch_seconds=new_epoch, datetime_utc=new_dt)

    def __sub__(self, other: "SimulationTime") -> float:
        """Get difference in seconds between two times."""
        return self.epoch_seconds - other.epoch_seconds


@dataclass
class TimeManagerConfig:
    """Configuration for the TimeManager."""

    initial_time: Optional[datetime] = None  # None = use current real time
    time_scale: float = 1.0  # 1.0 = real-time, 2.0 = 2x speed, etc.
    mode: TimeMode = TimeMode.REAL_TIME
    physics_hz: float = 50.0  # Physics updates per simulation second
    agent_hz: float = 1.0  # Agent decision cycles per simulation second


@dataclass
class TimeManager:
    """
    Manages simulation time with configurable scaling and modes.

    The TimeManager is the central clock for the entire simulation. It supports:
    - Real-time mode (1:1 with wall clock)
    - Accelerated mode (faster than real-time)
    - As-fast-as-possible mode (no wall-clock sync)
    - Pause/resume functionality

    Example:
        config = TimeManagerConfig(time_scale=10.0)  # 10x speed
        tm = TimeManager(config)
        tm.start()

        while tm.running:
            delta_t = await tm.tick()
            # Update simulation with delta_t seconds of sim time
    """

    config: TimeManagerConfig
    _sim_time: SimulationTime = field(init=False)
    _mode: TimeMode = field(init=False)
    _time_scale: float = field(init=False)
    _last_real_time: float = field(init=False)
    _running: bool = field(default=False, init=False)
    _tick_callbacks: list[Callable[[float, SimulationTime], None]] = field(
        default_factory=list, init=False
    )

    def __post_init__(self) -> None:
        """Initialize time manager state."""
        if self.config.initial_time:
            self._sim_time = SimulationTime.from_datetime(self.config.initial_time)
        else:
            self._sim_time = SimulationTime.now()

        self._mode = self.config.mode
        self._time_scale = self.config.time_scale
        self._last_real_time = time.monotonic()

    @property
    def sim_time(self) -> SimulationTime:
        """Current simulation time."""
        return self._sim_time

    @property
    def mode(self) -> TimeMode:
        """Current time mode."""
        return self._mode

    @property
    def time_scale(self) -> float:
        """Current time scale factor."""
        return self._time_scale

    @property
    def running(self) -> bool:
        """Whether the time manager is running."""
        return self._running

    @property
    def paused(self) -> bool:
        """Whether simulation is paused."""
        return self._mode == TimeMode.PAUSED

    @property
    def physics_tick_interval(self) -> float:
        """Interval between physics ticks in simulation seconds."""
        return 1.0 / self.config.physics_hz

    @property
    def agent_tick_interval(self) -> float:
        """Interval between agent decision cycles in simulation seconds."""
        return 1.0 / self.config.agent_hz

    def start(self) -> None:
        """Start the time manager."""
        self._running = True
        self._last_real_time = time.monotonic()
        if self._mode == TimeMode.PAUSED:
            self._mode = self.config.mode

    def stop(self) -> None:
        """Stop the time manager."""
        self._running = False

    def pause(self) -> None:
        """Pause time progression."""
        self._mode = TimeMode.PAUSED

    def resume(self) -> None:
        """Resume from pause."""
        if self._mode == TimeMode.PAUSED:
            self._mode = self.config.mode
            self._last_real_time = time.monotonic()

    def set_time_scale(self, scale: float) -> None:
        """
        Set the time scale factor.

        Args:
            scale: New time scale (1.0 = real-time, 10.0 = 10x speed)
        """
        if scale <= 0:
            raise ValueError("Time scale must be positive")
        self._time_scale = scale

    def set_mode(self, mode: TimeMode) -> None:
        """Set the time progression mode."""
        self._mode = mode
        if mode != TimeMode.PAUSED:
            self._last_real_time = time.monotonic()

    def add_tick_callback(
        self, callback: Callable[[float, SimulationTime], None]
    ) -> None:
        """
        Register a callback to be called on each tick.

        Args:
            callback: Function taking (delta_t, current_sim_time)
        """
        self._tick_callbacks.append(callback)

    def remove_tick_callback(
        self, callback: Callable[[float, SimulationTime], None]
    ) -> None:
        """Remove a previously registered tick callback."""
        self._tick_callbacks.remove(callback)

    async def tick(self) -> float:
        """
        Advance simulation time by one tick.

        Returns the delta time in simulation seconds.

        In REAL_TIME and ACCELERATED modes, this method will sleep to maintain
        proper timing. In AS_FAST_AS_POSSIBLE mode, it returns immediately.
        """
        if not self._running:
            return 0.0

        if self._mode == TimeMode.PAUSED:
            # When paused, just wait a bit and return 0 delta
            await asyncio.sleep(0.01)
            return 0.0

        now = time.monotonic()
        real_delta = now - self._last_real_time
        self._last_real_time = now

        # Calculate simulation time delta based on mode
        if self._mode == TimeMode.AS_FAST_AS_POSSIBLE:
            # Fixed tick size for consistency
            sim_delta = self.physics_tick_interval
        else:
            # Scale real time by time_scale
            sim_delta = real_delta * self._time_scale

        # Advance simulation time
        self._sim_time = self._sim_time + sim_delta

        # Notify callbacks
        for callback in self._tick_callbacks:
            callback(sim_delta, self._sim_time)

        # In real-time or accelerated mode, sleep to maintain proper pacing
        if self._mode in (TimeMode.REAL_TIME, TimeMode.ACCELERATED):
            # Target real-time interval for physics updates
            target_real_interval = self.physics_tick_interval / self._time_scale
            elapsed = time.monotonic() - now
            sleep_time = target_real_interval - elapsed

            if sleep_time > 0:
                await asyncio.sleep(sleep_time)

        return sim_delta

    async def run_until(self, target_time: SimulationTime) -> None:
        """
        Run simulation until reaching target time.

        Useful for fast-forwarding or running scenarios to a specific point.
        """
        original_mode = self._mode
        self._mode = TimeMode.AS_FAST_AS_POSSIBLE

        while self._sim_time.epoch_seconds < target_time.epoch_seconds:
            await self.tick()

        self._mode = original_mode

    def format_time(self, include_date: bool = True) -> str:
        """Format current simulation time for display."""
        dt = self._sim_time.datetime_utc
        if include_date:
            return dt.strftime("%Y-%m-%d %H:%M:%S UTC")
        return dt.strftime("%H:%M:%S UTC")

    def __repr__(self) -> str:
        return (
            f"TimeManager(time={self.format_time()}, "
            f"scale={self._time_scale}x, mode={self._mode.name})"
        )
