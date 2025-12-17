"""
Radio channel management.

Manages a single radio frequency with priority queue and
state machine following TLA+ RadioProtocol specification.

Key safety properties enforced:
- SingleSpeaker: At most one transmitter at any time
- NoCollision: Blocked transmissions detected and tracked
- EmergencyPriority: Emergency messages can preempt others
"""

from __future__ import annotations

import heapq
import logging
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum, auto
from typing import Callable, Optional

from atcsim.comms.transmission import (
    Transmission,
    TransmissionPriority,
    TransmissionResult,
    TransmissionState,
)

logger = logging.getLogger(__name__)


class ChannelState(Enum):
    """
    State of a radio channel.

    Corresponds to ChannelStates in TLA+ RadioProtocol.
    """

    CLEAR = auto()  # No one transmitting
    BUSY = auto()  # Someone is transmitting
    BLOCKED = auto()  # Collision detected (transmission prevented)
    HETERODYNE = auto()  # Multiple simultaneous transmitters (interference)


@dataclass(order=True)
class PrioritizedTransmission:
    """Wrapper for priority queue ordering."""

    priority: int  # Lower = higher priority
    sequence: int  # For FIFO within same priority
    transmission: Transmission = field(compare=False)


@dataclass
class TransmissionRecord:
    """Record of a completed transmission."""

    transmission: Transmission
    started_at: float  # Simulation time
    ended_at: float  # Simulation time
    was_blocked: bool = False


class RadioChannel:
    """
    Manages a single radio frequency.

    Implements the core radio protocol with:
    - Priority queue for pending transmissions
    - State machine (CLEAR -> BUSY -> CLEAR)
    - Collision detection
    - Emergency preemption

    Safety Invariant: At most one transmission active at any time.
    """

    def __init__(
        self,
        frequency: str,
        name: Optional[str] = None,
        max_queue_size: int = 100,
    ):
        """
        Initialize a radio channel.

        Args:
            frequency: Frequency string (e.g., "120.800")
            name: Human-readable name (e.g., "JFK Tower")
            max_queue_size: Maximum queued transmissions per agent
        """
        self._frequency = frequency
        self._name = name or frequency
        self._max_queue_size = max_queue_size

        # State
        self._state = ChannelState.CLEAR
        self._current_transmission: Optional[Transmission] = None
        self._current_transmitter: Optional[str] = None

        # Active transmitters for heterodyne tracking
        self._active_transmitters: list[Transmission] = []

        # Priority queue: (priority, sequence, transmission)
        self._queue: list[PrioritizedTransmission] = []
        self._sequence_counter = 0

        # Agent queues for per-agent limits
        self._agent_queues: dict[str, int] = {}  # agent -> count

        # History
        self._history: list[TransmissionRecord] = []
        self._history_limit = 100
        self._blocked_count = 0
        self._heterodyne_count = 0

        # Callbacks
        self._on_transmission_start: list[Callable[[Transmission], None]] = []
        self._on_transmission_end: list[Callable[[Transmission], None]] = []
        self._on_collision: list[Callable[[Transmission, Transmission], None]] = []
        self._on_heterodyne: list[Callable[[list[Transmission]], None]] = []

    @property
    def frequency(self) -> str:
        """The frequency string."""
        return self._frequency

    @property
    def name(self) -> str:
        """Human-readable channel name."""
        return self._name

    @property
    def state(self) -> ChannelState:
        """Current channel state."""
        return self._state

    @property
    def is_clear(self) -> bool:
        """Check if channel is clear for transmission."""
        return self._state == ChannelState.CLEAR

    @property
    def is_busy(self) -> bool:
        """Check if channel is busy."""
        return self._state == ChannelState.BUSY

    @property
    def current_transmission(self) -> Optional[Transmission]:
        """The currently active transmission, if any."""
        return self._current_transmission

    @property
    def current_transmitter(self) -> Optional[str]:
        """The current transmitter's callsign, if any."""
        return self._current_transmitter

    @property
    def queue_size(self) -> int:
        """Number of queued transmissions."""
        return len(self._queue)

    @property
    def blocked_count(self) -> int:
        """Number of blocked transmissions."""
        return self._blocked_count

    @property
    def heterodyne_count(self) -> int:
        """Number of heterodyne (interference) events."""
        return self._heterodyne_count

    @property
    def active_transmitters(self) -> list[Transmission]:
        """Currently active transmissions (for heterodyne scenarios)."""
        return list(self._active_transmitters)

    @property
    def is_heterodyne(self) -> bool:
        """Check if channel is in heterodyne (multiple transmitters) state."""
        return self._state == ChannelState.HETERODYNE

    def on_transmission_start(self, callback: Callable[[Transmission], None]) -> None:
        """Register callback for transmission start."""
        self._on_transmission_start.append(callback)

    def on_transmission_end(self, callback: Callable[[Transmission], None]) -> None:
        """Register callback for transmission end."""
        self._on_transmission_end.append(callback)

    def on_collision(
        self, callback: Callable[[Transmission, Transmission], None]
    ) -> None:
        """Register callback for collision detection."""
        self._on_collision.append(callback)

    def on_heterodyne(
        self, callback: Callable[[list[Transmission]], None]
    ) -> None:
        """
        Register callback for heterodyne (interference) detection.

        Callback receives the list of all active transmissions that are
        interfering with each other.
        """
        self._on_heterodyne.append(callback)

    def queue_transmission(self, transmission: Transmission) -> TransmissionResult:
        """
        Queue a transmission for this channel.

        Transmissions are ordered by priority (emergency first).

        Args:
            transmission: The transmission to queue

        Returns:
            TransmissionResult indicating success or error
        """
        sender = transmission.sender

        # Check per-agent queue limit
        current_count = self._agent_queues.get(sender, 0)
        if current_count >= self._max_queue_size:
            return TransmissionResult.error_result(
                transmission,
                f"Agent {sender} queue full ({self._max_queue_size} messages)",
            )

        # Add to priority queue
        self._sequence_counter += 1
        entry = PrioritizedTransmission(
            priority=transmission.priority.value,
            sequence=self._sequence_counter,
            transmission=transmission,
        )
        heapq.heappush(self._queue, entry)

        # Update agent count
        self._agent_queues[sender] = current_count + 1

        logger.debug(
            f"Queued transmission from {sender} on {self._frequency} "
            f"(priority={transmission.priority.name}, queue_size={len(self._queue)})"
        )

        return TransmissionResult(
            transmission_id=transmission.id,
            success=True,
            state=TransmissionState.QUEUED,
        )

    def begin_transmission(self, sender: str) -> Optional[TransmissionResult]:
        """
        Begin transmitting the next queued message for an agent.

        Safety: Only succeeds if channel is CLEAR.

        Args:
            sender: The agent wanting to transmit

        Returns:
            TransmissionResult or None if no message to send
        """
        # Find sender's next message
        transmission = self._find_next_for_sender(sender)
        if not transmission:
            return None

        # Check channel state
        if self._state != ChannelState.CLEAR:
            # Channel is busy - mark as blocked
            transmission.mark_blocked()
            self._blocked_count += 1

            # Notify collision callbacks
            if self._current_transmission:
                for callback in self._on_collision:
                    try:
                        callback(transmission, self._current_transmission)
                    except Exception as e:
                        logger.error(f"Error in collision callback: {e}")

            logger.debug(
                f"Transmission from {sender} blocked on {self._frequency} "
                f"(current transmitter: {self._current_transmitter})"
            )

            return TransmissionResult.blocked_result(
                transmission,
                self._current_transmission.id if self._current_transmission else "unknown",
            )

        # Begin transmission
        self._remove_from_queue(transmission)
        transmission.mark_transmitting()

        self._current_transmission = transmission
        self._current_transmitter = sender
        self._active_transmitters.append(transmission)  # Track for heterodyne
        self._state = ChannelState.BUSY

        # Notify callbacks
        for callback in self._on_transmission_start:
            try:
                callback(transmission)
            except Exception as e:
                logger.error(f"Error in transmission start callback: {e}")

        logger.debug(f"Transmission started from {sender} on {self._frequency}")

        return TransmissionResult(
            transmission_id=transmission.id,
            success=True,
            state=TransmissionState.TRANSMITTING,
        )

    def force_transmission(self, transmission: Transmission) -> TransmissionResult:
        """
        Force start a transmission regardless of channel state (heterodyne).

        This simulates real radio behavior where an agent cannot always
        hear that someone else is already transmitting and "steps on"
        their transmission. Both transmissions become garbled.

        Args:
            transmission: The transmission to force onto the channel

        Returns:
            TransmissionResult indicating the outcome
        """
        sender = transmission.sender

        # Remove from queue if it was queued
        self._remove_from_queue(transmission)

        # If channel is clear, this is a normal transmission
        if self._state == ChannelState.CLEAR:
            transmission.mark_transmitting()
            self._current_transmission = transmission
            self._current_transmitter = sender
            self._active_transmitters.append(transmission)
            self._state = ChannelState.BUSY

            # Notify callbacks
            for callback in self._on_transmission_start:
                try:
                    callback(transmission)
                except Exception as e:
                    logger.error(f"Error in transmission start callback: {e}")

            logger.debug(f"Transmission started from {sender} on {self._frequency}")

            return TransmissionResult(
                transmission_id=transmission.id,
                success=True,
                state=TransmissionState.TRANSMITTING,
            )

        # Channel is busy or already heterodyne - create/extend heterodyne
        transmission.mark_transmitting()
        self._active_transmitters.append(transmission)

        # Mark all active transmissions as garbled by each other
        for active in self._active_transmitters:
            for other in self._active_transmitters:
                if active.id != other.id:
                    active.mark_garbled(other.id)

        # Transition to heterodyne state if not already
        if self._state != ChannelState.HETERODYNE:
            self._state = ChannelState.HETERODYNE
            self._heterodyne_count += 1

            logger.warning(
                f"Heterodyne detected on {self._frequency}: "
                f"{[t.sender for t in self._active_transmitters]} transmitting simultaneously"
            )

        # Notify heterodyne callbacks
        for callback in self._on_heterodyne:
            try:
                callback(list(self._active_transmitters))
            except Exception as e:
                logger.error(f"Error in heterodyne callback: {e}")

        # Also notify transmission start callbacks
        for callback in self._on_transmission_start:
            try:
                callback(transmission)
            except Exception as e:
                logger.error(f"Error in transmission start callback: {e}")

        return TransmissionResult.garbled_result(
            transmission,
            [t.id for t in self._active_transmitters if t.id != transmission.id],
        )

    def end_transmission_by_id(
        self, transmission_id: str, sim_time: float = 0.0
    ) -> Optional[Transmission]:
        """
        End a specific transmission by ID (for heterodyne scenarios).

        Args:
            transmission_id: ID of the transmission to end
            sim_time: Current simulation time for history

        Returns:
            The ended transmission, or None if not found
        """
        # Find the transmission in active list
        transmission = None
        for t in self._active_transmitters:
            if t.id == transmission_id:
                transmission = t
                break

        if not transmission:
            # Fall back to current transmission for backwards compatibility
            if (
                self._current_transmission
                and self._current_transmission.id == transmission_id
            ):
                return self.end_transmission(sim_time)
            return None

        # Remove from active list
        self._active_transmitters.remove(transmission)

        # Mark as completed (even if garbled - it was transmitted)
        if not transmission.is_garbled:
            transmission.mark_completed()
        else:
            # Keep GARBLED state but set completed time
            transmission.completed_at = transmission.started_at

        # Record in history
        self._record_history(
            TransmissionRecord(
                transmission=transmission,
                started_at=sim_time - transmission.duration,
                ended_at=sim_time,
                was_blocked=transmission.is_garbled,
            )
        )

        # Update channel state based on remaining transmitters
        if len(self._active_transmitters) == 0:
            # No more transmitters
            self._state = ChannelState.CLEAR
            self._current_transmission = None
            self._current_transmitter = None
        elif len(self._active_transmitters) == 1:
            # Back to single transmitter
            self._state = ChannelState.BUSY
            self._current_transmission = self._active_transmitters[0]
            self._current_transmitter = self._active_transmitters[0].sender
        # else: still HETERODYNE with multiple transmitters

        # Notify callbacks
        for callback in self._on_transmission_end:
            try:
                callback(transmission)
            except Exception as e:
                logger.error(f"Error in transmission end callback: {e}")

        logger.debug(
            f"Transmission {transmission_id} ended on {self._frequency}, "
            f"remaining: {len(self._active_transmitters)}"
        )

        return transmission

    def end_transmission(self, sim_time: float = 0.0) -> Optional[Transmission]:
        """
        End the current transmission.

        For heterodyne scenarios with multiple transmitters, this ends
        the "primary" current transmission. Use end_transmission_by_id()
        for more precise control.

        Args:
            sim_time: Current simulation time for history

        Returns:
            The completed transmission, or None
        """
        if not self._current_transmission:
            # Check if we have active transmitters in heterodyne mode
            if self._active_transmitters:
                return self.end_transmission_by_id(
                    self._active_transmitters[0].id, sim_time
                )
            return None

        transmission = self._current_transmission

        # Remove from active transmitters if present
        if transmission in self._active_transmitters:
            self._active_transmitters.remove(transmission)

        # Mark completed only if not garbled
        if not transmission.is_garbled:
            transmission.mark_completed()
        else:
            transmission.completed_at = transmission.started_at

        # Record in history
        self._record_history(
            TransmissionRecord(
                transmission=transmission,
                started_at=sim_time - transmission.duration,
                ended_at=sim_time,
                was_blocked=transmission.is_garbled,
            )
        )

        # Update state based on remaining transmitters
        if len(self._active_transmitters) == 0:
            self._current_transmission = None
            self._current_transmitter = None
            self._state = ChannelState.CLEAR
        elif len(self._active_transmitters) == 1:
            self._current_transmission = self._active_transmitters[0]
            self._current_transmitter = self._active_transmitters[0].sender
            self._state = ChannelState.BUSY
        else:
            # Still heterodyne, update current to first remaining
            self._current_transmission = self._active_transmitters[0]
            self._current_transmitter = self._active_transmitters[0].sender

        # Notify callbacks
        for callback in self._on_transmission_end:
            try:
                callback(transmission)
            except Exception as e:
                logger.error(f"Error in transmission end callback: {e}")

        logger.debug(f"Transmission ended on {self._frequency}")

        return transmission

    def emergency_preempt(self, emergency_transmission: Transmission) -> Optional[Transmission]:
        """
        Emergency preemption - interrupt current transmission.

        This implements the EmergencyPreempt action from TLA+ spec.
        Emergency transmissions can interrupt any current transmission.

        Args:
            emergency_transmission: The emergency transmission

        Returns:
            The interrupted transmission, or None
        """
        if emergency_transmission.priority != TransmissionPriority.EMERGENCY:
            raise ValueError("Only EMERGENCY priority can preempt")

        interrupted = None

        # If someone is transmitting, interrupt them
        if self._current_transmission:
            interrupted = self._current_transmission
            # Note: The interrupted transmission stays in their queue
            # (not completed, just interrupted)
            interrupted.state = TransmissionState.QUEUED

            logger.warning(
                f"Emergency preemption on {self._frequency}: "
                f"{self._current_transmitter} interrupted by {emergency_transmission.sender}"
            )

        # Begin emergency transmission
        self._remove_from_queue(emergency_transmission)
        emergency_transmission.mark_transmitting()

        self._current_transmission = emergency_transmission
        self._current_transmitter = emergency_transmission.sender
        self._state = ChannelState.BUSY

        # Notify callbacks
        for callback in self._on_transmission_start:
            try:
                callback(emergency_transmission)
            except Exception as e:
                logger.error(f"Error in transmission start callback: {e}")

        return interrupted

    def clear_blocked(self) -> None:
        """Clear blocked state if no one is transmitting."""
        if self._state == ChannelState.BLOCKED and not self._current_transmission:
            self._state = ChannelState.CLEAR
            logger.debug(f"Cleared blocked state on {self._frequency}")

    def cancel_transmission(self, transmission_id: str) -> bool:
        """
        Cancel a queued transmission.

        Args:
            transmission_id: ID of transmission to cancel

        Returns:
            True if found and cancelled
        """
        for i, entry in enumerate(self._queue):
            if entry.transmission.id == transmission_id:
                entry.transmission.mark_cancelled()
                self._queue.pop(i)
                heapq.heapify(self._queue)

                # Update agent count
                sender = entry.transmission.sender
                if sender in self._agent_queues:
                    self._agent_queues[sender] = max(0, self._agent_queues[sender] - 1)

                return True

        return False

    def get_queue_for_agent(self, agent: str) -> list[Transmission]:
        """Get all queued transmissions for an agent."""
        return [
            entry.transmission
            for entry in self._queue
            if entry.transmission.sender == agent
        ]

    def peek_next(self) -> Optional[Transmission]:
        """Peek at the next transmission without removing it."""
        if self._queue:
            return self._queue[0].transmission
        return None

    def get_last_transmission(self) -> Optional[Transmission]:
        """Get the most recent completed transmission."""
        if self._history:
            return self._history[-1].transmission
        return None

    def get_history(self, limit: int = 10) -> list[Transmission]:
        """Get recent transmission history."""
        return [r.transmission for r in self._history[-limit:]]

    def _find_next_for_sender(self, sender: str) -> Optional[Transmission]:
        """Find the highest priority message for a sender."""
        for entry in self._queue:
            if entry.transmission.sender == sender:
                return entry.transmission
        return None

    def _remove_from_queue(self, transmission: Transmission) -> None:
        """Remove a transmission from the queue."""
        for i, entry in enumerate(self._queue):
            if entry.transmission.id == transmission.id:
                self._queue.pop(i)
                heapq.heapify(self._queue)

                # Update agent count
                sender = transmission.sender
                if sender in self._agent_queues:
                    self._agent_queues[sender] = max(0, self._agent_queues[sender] - 1)
                break

    def _record_history(self, record: TransmissionRecord) -> None:
        """Record transmission in history with limit."""
        self._history.append(record)
        if len(self._history) > self._history_limit:
            self._history = self._history[-self._history_limit:]

    def get_statistics(self) -> dict:
        """Get channel statistics."""
        return {
            "frequency": self._frequency,
            "name": self._name,
            "state": self._state.name,
            "queue_size": len(self._queue),
            "blocked_count": self._blocked_count,
            "heterodyne_count": self._heterodyne_count,
            "active_transmitters": len(self._active_transmitters),
            "history_size": len(self._history),
            "current_transmitter": self._current_transmitter,
            "agents_with_queued": len(self._agent_queues),
        }

    def __repr__(self) -> str:
        return (
            f"RadioChannel({self._frequency}, "
            f"state={self._state.name}, "
            f"queue={len(self._queue)})"
        )
