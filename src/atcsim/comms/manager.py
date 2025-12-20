"""
Radio communication manager.

Coordinates multiple radio channels and integrates with the simulation
event bus for event-driven communication handling.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Optional, TYPE_CHECKING

from atcsim.comms.channel import ChannelState, RadioChannel
from atcsim.comms.readback import PendingReadback, ReadbackResult, ReadbackTracker
from atcsim.comms.transmission import (
    Transmission,
    TransmissionPriority,
    TransmissionResult,
    TransmissionState,
    TransmissionType,
)

if TYPE_CHECKING:
    from atcsim.core.event_bus import EventBus, EventType, EventPriority

logger = logging.getLogger(__name__)


@dataclass
class AgentRadioState:
    """Tracks an agent's radio state across all frequencies."""

    callsign: str
    tuned_frequency: Optional[str] = None  # Primary frequency
    monitoring_frequencies: list[str] = field(default_factory=list)
    transmitting_on: Optional[str] = None
    last_transmission_time: Optional[datetime] = None


@dataclass
class RadioStatistics:
    """Aggregate statistics across all channels."""

    total_transmissions: int = 0
    total_blocked: int = 0
    total_heterodyne: int = 0
    total_emergency: int = 0
    transmissions_by_type: dict[str, int] = field(default_factory=dict)
    transmissions_by_frequency: dict[str, int] = field(default_factory=dict)


class RadioManager:
    """
    Manages multiple radio channels and coordinates communications.

    Provides:
    - Multi-channel management
    - Agent frequency tracking
    - EventBus integration for simulation events
    - Readback tracking coordination
    - Statistics aggregation
    """

    def __init__(
        self,
        event_bus: Optional["EventBus"] = None,
        readback_timeout: float = 30.0,
    ):
        """
        Initialize the radio manager.

        Args:
            event_bus: Optional event bus for simulation integration
            readback_timeout: Timeout for pending readbacks in seconds
        """
        self._event_bus = event_bus
        self._channels: dict[str, RadioChannel] = {}
        self._agents: dict[str, AgentRadioState] = {}
        self._readback_tracker = ReadbackTracker(timeout_seconds=readback_timeout)

        # Statistics
        self._stats = RadioStatistics()

        # Callbacks
        self._on_transmission_complete: list[Callable[[Transmission], None]] = []
        self._on_emergency: list[Callable[[Transmission], None]] = []
        self._on_heterodyne: list[Callable[[str, list[Transmission]], None]] = []

        # Setup readback callbacks
        self._readback_tracker.on_readback_verified(self._on_readback_verified)
        self._readback_tracker.on_timeout(self._on_readback_timeout)

    @property
    def channels(self) -> dict[str, RadioChannel]:
        """All managed channels."""
        return self._channels

    @property
    def readback_tracker(self) -> ReadbackTracker:
        """The readback tracker."""
        return self._readback_tracker

    def add_channel(
        self,
        frequency: str,
        name: Optional[str] = None,
        max_queue_size: int = 100,
    ) -> RadioChannel:
        """
        Add a radio channel.

        Args:
            frequency: Frequency string (e.g., "120.800")
            name: Human-readable name (e.g., "JFK Tower")
            max_queue_size: Max queued transmissions per agent

        Returns:
            The created RadioChannel
        """
        if frequency in self._channels:
            return self._channels[frequency]

        channel = RadioChannel(frequency, name, max_queue_size)

        # Setup channel callbacks
        channel.on_transmission_start(self._on_channel_transmission_start)
        channel.on_transmission_end(self._on_channel_transmission_end)
        channel.on_collision(self._on_channel_collision)
        channel.on_heterodyne(
            lambda txns, freq=frequency: self._on_channel_heterodyne(freq, txns)
        )

        self._channels[frequency] = channel
        logger.info(f"Added radio channel: {frequency} ({name or 'unnamed'})")

        return channel

    def remove_channel(self, frequency: str) -> bool:
        """
        Remove a radio channel.

        Args:
            frequency: Frequency to remove

        Returns:
            True if removed
        """
        if frequency in self._channels:
            del self._channels[frequency]
            logger.info(f"Removed radio channel: {frequency}")
            return True
        return False

    def get_channel(self, frequency: str) -> Optional[RadioChannel]:
        """Get a channel by frequency."""
        return self._channels.get(frequency)

    def register_agent(
        self,
        callsign: str,
        initial_frequency: Optional[str] = None,
    ) -> AgentRadioState:
        """
        Register an agent (pilot or controller) with the radio system.

        Args:
            callsign: Agent callsign
            initial_frequency: Optional initial frequency to tune

        Returns:
            AgentRadioState for the agent
        """
        if callsign in self._agents:
            return self._agents[callsign]

        state = AgentRadioState(
            callsign=callsign,
            tuned_frequency=initial_frequency,
        )
        self._agents[callsign] = state

        logger.debug(f"Registered agent: {callsign}")
        return state

    def unregister_agent(self, callsign: str) -> bool:
        """
        Unregister an agent.

        Args:
            callsign: Agent to unregister

        Returns:
            True if removed
        """
        if callsign in self._agents:
            # Cancel any pending readbacks
            self._readback_tracker.cancel_pending(callsign)
            del self._agents[callsign]
            return True
        return False

    def tune_frequency(self, callsign: str, frequency: str) -> bool:
        """
        Tune an agent to a frequency.

        Args:
            callsign: Agent callsign
            frequency: Frequency to tune

        Returns:
            True if successful
        """
        if callsign not in self._agents:
            self.register_agent(callsign)

        if frequency not in self._channels:
            logger.warning(f"Cannot tune {callsign} to unknown frequency {frequency}")
            return False

        self._agents[callsign].tuned_frequency = frequency
        logger.debug(f"{callsign} tuned to {frequency}")
        return True

    def queue_transmission(
        self,
        transmission: Transmission,
        clearance_id: Optional[str] = None,
    ) -> TransmissionResult:
        """
        Queue a transmission on the appropriate channel.

        Args:
            transmission: The transmission to queue
            clearance_id: Optional clearance ID for readback tracking

        Returns:
            TransmissionResult
        """
        frequency = transmission.frequency

        # Get or create channel
        channel = self._channels.get(frequency)
        if not channel:
            channel = self.add_channel(frequency)

        # Ensure agent is registered
        if transmission.sender not in self._agents:
            self.register_agent(transmission.sender, frequency)

        # Track readback if required
        if transmission.requires_readback and clearance_id:
            self._readback_tracker.track_clearance(
                transmission,
                clearance_id,
            )

        # Queue on channel
        result = channel.queue_transmission(transmission)

        # Update statistics
        if result.success:
            self._stats.total_transmissions += 1
            type_name = transmission.transmission_type.name
            self._stats.transmissions_by_type[type_name] = (
                self._stats.transmissions_by_type.get(type_name, 0) + 1
            )
            self._stats.transmissions_by_frequency[frequency] = (
                self._stats.transmissions_by_frequency.get(frequency, 0) + 1
            )

            if transmission.priority == TransmissionPriority.EMERGENCY:
                self._stats.total_emergency += 1
                # Notify emergency callbacks
                for callback in self._on_emergency:
                    try:
                        callback(transmission)
                    except Exception as e:
                        logger.error(f"Error in emergency callback: {e}")

        return result

    def transmit(
        self,
        sender: str,
        frequency: Optional[str] = None,
    ) -> Optional[TransmissionResult]:
        """
        Begin transmission for an agent on their tuned frequency.

        Args:
            sender: Agent callsign
            frequency: Optional frequency override

        Returns:
            TransmissionResult or None
        """
        # Get agent's frequency
        if frequency is None:
            agent = self._agents.get(sender)
            if not agent or not agent.tuned_frequency:
                logger.warning(f"Agent {sender} has no tuned frequency")
                return None
            frequency = agent.tuned_frequency

        channel = self._channels.get(frequency)
        if not channel:
            logger.warning(f"No channel for frequency {frequency}")
            return None

        result = channel.begin_transmission(sender)

        if result and result.success:
            if sender in self._agents:
                self._agents[sender].transmitting_on = frequency
                self._agents[sender].last_transmission_time = datetime.now(timezone.utc)

        return result

    def force_transmit(
        self,
        transmission: Transmission,
    ) -> TransmissionResult:
        """
        Force start a transmission regardless of channel state (heterodyne).

        This simulates real radio behavior where an agent cannot always
        hear that someone else is transmitting. If the channel is busy,
        this creates a heterodyne condition where both transmissions
        become garbled.

        Use this for simulating:
        - Simultaneous key-up (both start at same time)
        - "Stepping on" another transmission (didn't hear them)
        - Poor radio discipline

        Args:
            transmission: The transmission to force

        Returns:
            TransmissionResult indicating outcome (success or garbled)
        """
        frequency = transmission.frequency
        sender = transmission.sender

        # Get or create channel
        channel = self._channels.get(frequency)
        if not channel:
            channel = self.add_channel(frequency)

        # Ensure agent is registered
        if sender not in self._agents:
            self.register_agent(sender, frequency)

        # Force transmission (may cause heterodyne)
        result = channel.force_transmission(transmission)

        # Update agent state
        if sender in self._agents:
            self._agents[sender].transmitting_on = frequency
            self._agents[sender].last_transmission_time = datetime.now(timezone.utc)

        # Update statistics
        self._stats.total_transmissions += 1
        type_name = transmission.transmission_type.name
        self._stats.transmissions_by_type[type_name] = (
            self._stats.transmissions_by_type.get(type_name, 0) + 1
        )
        self._stats.transmissions_by_frequency[frequency] = (
            self._stats.transmissions_by_frequency.get(frequency, 0) + 1
        )

        return result

    def end_transmission(
        self,
        frequency: str,
        sim_time: float = 0.0,
    ) -> Optional[Transmission]:
        """
        End the current transmission on a frequency.

        Args:
            frequency: The frequency
            sim_time: Current simulation time

        Returns:
            The completed transmission or None
        """
        channel = self._channels.get(frequency)
        if not channel:
            return None

        transmission = channel.end_transmission(sim_time)

        if transmission:
            sender = transmission.sender
            if sender in self._agents:
                self._agents[sender].transmitting_on = None

        return transmission

    def process_readback(
        self,
        pilot: str,
        readback_transmission: Transmission,
    ) -> Optional[ReadbackResult]:
        """
        Process a pilot's readback transmission.

        Args:
            pilot: Pilot callsign
            readback_transmission: The readback transmission

        Returns:
            ReadbackResult or None
        """
        return self._readback_tracker.receive_readback(pilot, readback_transmission)

    def check_timeouts(self, sim_time: float = 0.0) -> list[PendingReadback]:
        """
        Check for and handle timed out readbacks.

        Args:
            sim_time: Current simulation time

        Returns:
            List of timed out readbacks
        """
        return self._readback_tracker.check_timeouts(sim_time)

    def update(self, sim_time: float, delta_t: float) -> None:
        """
        Update the radio manager (called each simulation tick).

        Handles:
        - Transmission timing
        - Readback timeouts
        - Channel state cleanup

        Args:
            sim_time: Current simulation time
            delta_t: Time step
        """
        # Check for readback timeouts
        self.check_timeouts(sim_time)

        # Clear blocked channels
        for channel in self._channels.values():
            channel.clear_blocked()

    def on_transmission_complete(
        self, callback: Callable[[Transmission], None]
    ) -> None:
        """Register callback for completed transmissions."""
        self._on_transmission_complete.append(callback)

    def on_emergency(self, callback: Callable[[Transmission], None]) -> None:
        """Register callback for emergency transmissions."""
        self._on_emergency.append(callback)

    def on_heterodyne(
        self, callback: Callable[[str, list[Transmission]], None]
    ) -> None:
        """
        Register callback for heterodyne (interference) events.

        Callback receives (frequency, list of interfering transmissions).
        """
        self._on_heterodyne.append(callback)

    def _on_channel_transmission_start(self, transmission: Transmission) -> None:
        """Handle transmission start on a channel."""
        if self._event_bus:
            self._publish_event(
                "RADIO_TRANSMISSION_START",
                transmission.sender,
                data={
                    "transmission_id": transmission.id,
                    "frequency": transmission.frequency,
                    "recipient": transmission.recipient,
                    "type": transmission.transmission_type.name,
                    "priority": transmission.priority.name,
                },
            )

    def _on_channel_transmission_end(self, transmission: Transmission) -> None:
        """Handle transmission end on a channel."""
        # Notify callbacks
        for callback in self._on_transmission_complete:
            try:
                callback(transmission)
            except Exception as e:
                logger.error(f"Error in transmission complete callback: {e}")

        if self._event_bus:
            self._publish_event(
                "RADIO_TRANSMISSION_END",
                transmission.sender,
                data={
                    "transmission_id": transmission.id,
                    "frequency": transmission.frequency,
                    "recipient": transmission.recipient,
                    "content": transmission.content,
                    "requires_readback": transmission.requires_readback,
                },
            )

    def _on_channel_collision(
        self, blocked: Transmission, current: Transmission
    ) -> None:
        """Handle collision on a channel."""
        self._stats.total_blocked += 1

        if self._event_bus:
            self._publish_event(
                "RADIO_BLOCKED",
                blocked.sender,
                data={
                    "blocked_id": blocked.id,
                    "current_id": current.id,
                    "frequency": blocked.frequency,
                    "blocked_sender": blocked.sender,
                    "current_sender": current.sender,
                },
            )

    def _on_channel_heterodyne(
        self, frequency: str, transmissions: list[Transmission]
    ) -> None:
        """Handle heterodyne (interference) on a channel."""
        self._stats.total_heterodyne += 1

        # Notify callbacks
        for callback in self._on_heterodyne:
            try:
                callback(frequency, transmissions)
            except Exception as e:
                logger.error(f"Error in heterodyne callback: {e}")

        if self._event_bus:
            self._publish_event(
                "RADIO_HETERODYNE",
                transmissions[0].sender if transmissions else "unknown",
                data={
                    "frequency": frequency,
                    "transmitter_count": len(transmissions),
                    "transmitters": [t.sender for t in transmissions],
                    "transmission_ids": [t.id for t in transmissions],
                },
            )

        logger.warning(
            f"Heterodyne on {frequency}: {[t.sender for t in transmissions]} "
            "transmitting simultaneously - all messages garbled"
        )

    def _on_readback_verified(
        self, pending: PendingReadback, correct: bool
    ) -> None:
        """Handle readback verification."""
        if self._event_bus:
            self._publish_event(
                "CLEARANCE_READBACK",
                pending.pilot,
                target=pending.controller,
                data={
                    "clearance_id": pending.clearance_id,
                    "correct": correct,
                    "missing_elements": pending.missing_elements,
                },
            )

    def _on_readback_timeout(self, pending: PendingReadback) -> None:
        """Handle readback timeout."""
        logger.warning(
            f"Readback timeout: {pending.pilot} did not respond to "
            f"{pending.transmission.transmission_type.name}"
        )

    def _publish_event(
        self,
        event_type_name: str,
        source: str,
        target: Optional[str] = None,
        data: Optional[dict[str, Any]] = None,
    ) -> None:
        """Publish an event to the event bus."""
        if not self._event_bus:
            return

        try:
            from atcsim.core.event_bus import EventType, EventPriority

            event_type = EventType[event_type_name]
            self._event_bus.schedule_immediate(
                event_type=event_type,
                current_time=0.0,  # Will be set by event bus
                source=source,
                target=target,
                data=data or {},
                priority=EventPriority.NORMAL,
            )
        except (KeyError, ImportError) as e:
            logger.debug(f"Could not publish event {event_type_name}: {e}")

    def get_channel_status(self) -> dict[str, dict]:
        """Get status of all channels."""
        return {
            freq: {
                "name": ch.name,
                "state": ch.state.name,
                "queue_size": ch.queue_size,
                "current_transmitter": ch.current_transmitter,
            }
            for freq, ch in self._channels.items()
        }

    def get_agent_status(self, callsign: str) -> Optional[dict]:
        """Get status of an agent."""
        agent = self._agents.get(callsign)
        if not agent:
            return None

        return {
            "callsign": agent.callsign,
            "tuned_frequency": agent.tuned_frequency,
            "monitoring": agent.monitoring_frequencies,
            "transmitting_on": agent.transmitting_on,
            "pending_readback": self._readback_tracker.get_pending(callsign) is not None,
        }

    def get_statistics(self) -> dict:
        """Get aggregated statistics."""
        channel_stats = {
            freq: ch.get_statistics() for freq, ch in self._channels.items()
        }
        readback_stats = self._readback_tracker.get_statistics()

        return {
            "total_transmissions": self._stats.total_transmissions,
            "total_blocked": self._stats.total_blocked,
            "total_heterodyne": self._stats.total_heterodyne,
            "total_emergency": self._stats.total_emergency,
            "transmissions_by_type": self._stats.transmissions_by_type,
            "transmissions_by_frequency": self._stats.transmissions_by_frequency,
            "channel_count": len(self._channels),
            "agent_count": len(self._agents),
            "channels": channel_stats,
            "readback": readback_stats,
        }

    def __repr__(self) -> str:
        return (
            f"RadioManager(channels={len(self._channels)}, "
            f"agents={len(self._agents)}, "
            f"transmissions={self._stats.total_transmissions})"
        )
