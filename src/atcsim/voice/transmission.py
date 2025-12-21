"""Radio transmission simulation for aviation communications.

Simulates realistic radio communication including:
- Transmission timing and blocking
- Signal quality and interference
- Simultaneous transmission (heterodyne)
- Push-to-talk timing

Communication Flow:
1. Transmitter keys microphone (PTT)
2. Brief delay before audio starts (~100ms)
3. Transmission sent
4. Squelch tail on release
5. Other stations can respond

References:
    - FAA 7110.65 Chapter 2 - General Control
    - ICAO Doc 9432 - Manual of Radiotelephony
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from typing import Optional, Callable
import random


class TransmissionType(Enum):
    """Type of radio transmission."""

    INITIAL_CONTACT = "initial_contact"
    CLEARANCE = "clearance"
    READBACK = "readback"
    INSTRUCTION = "instruction"
    REQUEST = "request"
    ADVISORY = "advisory"
    ACKNOWLEDGMENT = "acknowledgment"
    POSITION_REPORT = "position_report"
    EMERGENCY = "emergency"
    BROADCAST = "broadcast"  # ATIS, etc.


class TransmissionStatus(Enum):
    """Status of a transmission."""

    PENDING = "pending"  # Waiting to transmit
    IN_PROGRESS = "in_progress"  # Currently transmitting
    COMPLETED = "completed"  # Successfully sent
    BLOCKED = "blocked"  # Blocked by another transmission
    STEPPED_ON = "stepped_on"  # Partially blocked (heterodyne)
    FAILED = "failed"  # Transmission failed


class SignalQuality(Enum):
    """Radio signal quality."""

    EXCELLENT = "5"  # Loud and clear
    GOOD = "4"  # Readable
    FAIR = "3"  # Readable with difficulty
    POOR = "2"  # Barely readable
    UNREADABLE = "1"  # Unreadable


@dataclass
class Transmission:
    """A radio transmission.

    Attributes:
        transmission_id: Unique identifier
        sender: Sender callsign or identifier
        recipient: Intended recipient (or "ALL" for broadcast)
        frequency_mhz: Transmission frequency
        message: Message content
        transmission_type: Type of transmission
        priority: Priority (higher = more urgent)
    """

    transmission_id: str
    sender: str
    recipient: str
    frequency_mhz: float
    message: str
    transmission_type: TransmissionType

    # Timing
    created_time: datetime = field(default_factory=datetime.now)
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    duration_sec: float = 0.0

    # Status
    status: TransmissionStatus = TransmissionStatus.PENDING
    priority: int = 5  # 1=highest, 10=lowest

    # Quality
    signal_quality: SignalQuality = SignalQuality.EXCELLENT

    # Response tracking
    requires_readback: bool = False
    readback_received: bool = False
    readback_correct: bool = False

    def __post_init__(self):
        """Calculate duration from message length."""
        if self.duration_sec == 0:
            # Approximate: 150 words per minute, 5 chars per word
            words = len(self.message.split())
            self.duration_sec = max(1.0, words / 2.5)

    @property
    def is_active(self) -> bool:
        """Check if transmission is currently active."""
        return self.status == TransmissionStatus.IN_PROGRESS

    @property
    def is_complete(self) -> bool:
        """Check if transmission is complete."""
        return self.status in (
            TransmissionStatus.COMPLETED,
            TransmissionStatus.BLOCKED,
            TransmissionStatus.STEPPED_ON,
            TransmissionStatus.FAILED,
        )


@dataclass
class TransmissionQueue:
    """Queue of pending transmissions."""

    frequency_mhz: float
    _queue: list[Transmission] = field(default_factory=list)

    def add(self, transmission: Transmission) -> None:
        """Add transmission to queue.

        Args:
            transmission: Transmission to add
        """
        self._queue.append(transmission)
        # Sort by priority (lower number = higher priority)
        self._queue.sort(key=lambda t: (t.priority, t.created_time))

    def remove(self, transmission_id: str) -> Optional[Transmission]:
        """Remove transmission from queue.

        Args:
            transmission_id: ID of transmission to remove

        Returns:
            Removed transmission if found
        """
        for i, t in enumerate(self._queue):
            if t.transmission_id == transmission_id:
                return self._queue.pop(i)
        return None

    def peek(self) -> Optional[Transmission]:
        """Get next transmission without removing.

        Returns:
            Next transmission in queue
        """
        return self._queue[0] if self._queue else None

    def pop(self) -> Optional[Transmission]:
        """Get and remove next transmission.

        Returns:
            Next transmission
        """
        return self._queue.pop(0) if self._queue else None

    def __len__(self) -> int:
        return len(self._queue)

    def __iter__(self):
        return iter(self._queue)


class RadioChannel:
    """Simulates a radio channel/frequency.

    Handles transmission timing, blocking, and interference
    for a single frequency.
    """

    # Timing constants (seconds)
    PTT_DELAY = 0.1  # Delay before audio starts
    SQUELCH_TAIL = 0.3  # Tail after transmission ends
    MIN_GAP = 0.5  # Minimum gap between transmissions
    STEP_ON_THRESHOLD = 0.2  # Time threshold for step-on detection

    def __init__(self, frequency_mhz: float, name: str = ""):
        """Initialize radio channel.

        Args:
            frequency_mhz: Channel frequency
            name: Channel name
        """
        self.frequency_mhz = frequency_mhz
        self.name = name or f"{frequency_mhz:.3f}"

        self._active_transmission: Optional[Transmission] = None
        self._queue = TransmissionQueue(frequency_mhz)
        self._transmission_history: list[Transmission] = []
        self._transmission_counter = 0
        self._last_transmission_end: Optional[datetime] = None

        # Callbacks
        self._on_transmission_start: Optional[Callable] = None
        self._on_transmission_end: Optional[Callable] = None
        self._on_step_on: Optional[Callable] = None

    @property
    def is_busy(self) -> bool:
        """Check if channel is currently busy."""
        if self._active_transmission is not None:
            return True

        if self._last_transmission_end is not None:
            gap = (datetime.now() - self._last_transmission_end).total_seconds()
            if gap < self.SQUELCH_TAIL:
                return True

        return False

    @property
    def active_transmission(self) -> Optional[Transmission]:
        """Get currently active transmission."""
        return self._active_transmission

    def queue_transmission(
        self,
        sender: str,
        recipient: str,
        message: str,
        transmission_type: TransmissionType,
        priority: int = 5,
        requires_readback: bool = False,
    ) -> Transmission:
        """Queue a transmission.

        Args:
            sender: Sender callsign
            recipient: Recipient callsign
            message: Message content
            transmission_type: Type of transmission
            priority: Priority level
            requires_readback: Whether readback is required

        Returns:
            Queued transmission
        """
        self._transmission_counter += 1
        transmission_id = f"TX{self._transmission_counter:06d}"

        transmission = Transmission(
            transmission_id=transmission_id,
            sender=sender,
            recipient=recipient,
            frequency_mhz=self.frequency_mhz,
            message=message,
            transmission_type=transmission_type,
            priority=priority,
            requires_readback=requires_readback,
        )

        self._queue.add(transmission)
        return transmission

    def transmit_immediate(
        self,
        sender: str,
        recipient: str,
        message: str,
        transmission_type: TransmissionType,
        now: Optional[datetime] = None,
    ) -> Transmission:
        """Attempt immediate transmission (may step on existing).

        Args:
            sender: Sender callsign
            recipient: Recipient callsign
            message: Message content
            transmission_type: Type of transmission
            now: Current time

        Returns:
            Transmission with status
        """
        if now is None:
            now = datetime.now()

        self._transmission_counter += 1
        transmission_id = f"TX{self._transmission_counter:06d}"

        transmission = Transmission(
            transmission_id=transmission_id,
            sender=sender,
            recipient=recipient,
            frequency_mhz=self.frequency_mhz,
            message=message,
            transmission_type=transmission_type,
            priority=1,  # Immediate = highest priority
        )

        if self._active_transmission is not None:
            # Step-on situation
            self._handle_step_on(transmission, now)
        else:
            # Start transmission
            self._start_transmission(transmission, now)

        return transmission

    def process(self, now: Optional[datetime] = None) -> Optional[Transmission]:
        """Process channel (call periodically).

        Handles transmission timing and queue processing.

        Args:
            now: Current time

        Returns:
            Completed transmission if any
        """
        if now is None:
            now = datetime.now()

        completed = None

        # Check if active transmission is complete
        if self._active_transmission is not None:
            end_time = self._active_transmission.start_time + timedelta(
                seconds=self._active_transmission.duration_sec
            )
            if now >= end_time:
                completed = self._complete_transmission(now)

        # Process queue if channel is free
        if not self.is_busy and len(self._queue) > 0:
            # Check minimum gap
            if self._last_transmission_end is not None:
                gap = (now - self._last_transmission_end).total_seconds()
                if gap < self.MIN_GAP:
                    return completed

            next_tx = self._queue.pop()
            if next_tx:
                self._start_transmission(next_tx, now)

        return completed

    def _start_transmission(
        self,
        transmission: Transmission,
        now: datetime
    ) -> None:
        """Start a transmission.

        Args:
            transmission: Transmission to start
            now: Current time
        """
        transmission.start_time = now + timedelta(seconds=self.PTT_DELAY)
        transmission.status = TransmissionStatus.IN_PROGRESS
        self._active_transmission = transmission

        if self._on_transmission_start:
            self._on_transmission_start(transmission)

    def _complete_transmission(self, now: datetime) -> Transmission:
        """Complete current transmission.

        Args:
            now: Current time

        Returns:
            Completed transmission
        """
        transmission = self._active_transmission
        transmission.end_time = now
        transmission.status = TransmissionStatus.COMPLETED

        self._active_transmission = None
        self._last_transmission_end = now
        self._transmission_history.append(transmission)

        # Keep history limited
        if len(self._transmission_history) > 100:
            self._transmission_history.pop(0)

        if self._on_transmission_end:
            self._on_transmission_end(transmission)

        return transmission

    def _handle_step_on(
        self,
        new_transmission: Transmission,
        now: datetime
    ) -> None:
        """Handle step-on (simultaneous transmission).

        Args:
            new_transmission: New transmission attempting to start
            now: Current time
        """
        # Both transmissions are degraded
        self._active_transmission.status = TransmissionStatus.STEPPED_ON
        self._active_transmission.signal_quality = SignalQuality.POOR

        new_transmission.status = TransmissionStatus.STEPPED_ON
        new_transmission.signal_quality = SignalQuality.POOR
        new_transmission.start_time = now

        if self._on_step_on:
            self._on_step_on(self._active_transmission, new_transmission)

    def cancel_transmission(self, transmission_id: str) -> bool:
        """Cancel a queued transmission.

        Args:
            transmission_id: ID of transmission to cancel

        Returns:
            True if cancelled
        """
        removed = self._queue.remove(transmission_id)
        if removed:
            removed.status = TransmissionStatus.FAILED
            return True
        return False

    def get_queue_length(self) -> int:
        """Get number of queued transmissions.

        Returns:
            Queue length
        """
        return len(self._queue)

    def get_transmission_history(
        self,
        limit: int = 10,
        sender: Optional[str] = None,
    ) -> list[Transmission]:
        """Get recent transmission history.

        Args:
            limit: Maximum number to return
            sender: Filter by sender

        Returns:
            List of recent transmissions
        """
        history = self._transmission_history[-limit:]
        if sender:
            history = [t for t in history if t.sender == sender]
        return history

    def set_callbacks(
        self,
        on_start: Optional[Callable] = None,
        on_end: Optional[Callable] = None,
        on_step_on: Optional[Callable] = None,
    ) -> None:
        """Set event callbacks.

        Args:
            on_start: Called when transmission starts
            on_end: Called when transmission ends
            on_step_on: Called on step-on event
        """
        self._on_transmission_start = on_start
        self._on_transmission_end = on_end
        self._on_step_on = on_step_on

    def get_statistics(self) -> dict:
        """Get channel statistics.

        Returns:
            Dictionary with statistics
        """
        history = self._transmission_history[-50:]

        completed = [t for t in history if t.status == TransmissionStatus.COMPLETED]
        stepped_on = [t for t in history if t.status == TransmissionStatus.STEPPED_ON]

        avg_duration = 0.0
        if completed:
            avg_duration = sum(t.duration_sec for t in completed) / len(completed)

        return {
            "frequency": self.frequency_mhz,
            "name": self.name,
            "is_busy": self.is_busy,
            "queue_length": len(self._queue),
            "total_transmissions": len(self._transmission_history),
            "step_on_count": len(stepped_on),
            "step_on_rate": len(stepped_on) / max(1, len(history)),
            "avg_duration_sec": avg_duration,
        }


class RadioSimulator:
    """Manages multiple radio channels.

    Coordinates transmissions across multiple frequencies
    and tracks overall radio activity.
    """

    def __init__(self):
        """Initialize radio simulator."""
        self._channels: dict[float, RadioChannel] = {}
        self._aircraft_frequencies: dict[str, float] = {}  # callsign -> freq

    def add_channel(self, frequency_mhz: float, name: str = "") -> RadioChannel:
        """Add a radio channel.

        Args:
            frequency_mhz: Channel frequency
            name: Channel name

        Returns:
            Created channel
        """
        channel = RadioChannel(frequency_mhz, name)
        self._channels[frequency_mhz] = channel
        return channel

    def remove_channel(self, frequency_mhz: float) -> bool:
        """Remove a radio channel.

        Args:
            frequency_mhz: Channel frequency

        Returns:
            True if removed
        """
        if frequency_mhz in self._channels:
            del self._channels[frequency_mhz]
            return True
        return False

    def get_channel(self, frequency_mhz: float) -> Optional[RadioChannel]:
        """Get channel by frequency.

        Args:
            frequency_mhz: Channel frequency

        Returns:
            Channel if found
        """
        return self._channels.get(frequency_mhz)

    def tune_aircraft(self, callsign: str, frequency_mhz: float) -> bool:
        """Tune aircraft to a frequency.

        Args:
            callsign: Aircraft callsign
            frequency_mhz: Frequency to tune

        Returns:
            True if successful
        """
        if frequency_mhz not in self._channels:
            return False

        self._aircraft_frequencies[callsign] = frequency_mhz
        return True

    def get_aircraft_frequency(self, callsign: str) -> Optional[float]:
        """Get frequency aircraft is tuned to.

        Args:
            callsign: Aircraft callsign

        Returns:
            Frequency if tuned
        """
        return self._aircraft_frequencies.get(callsign)

    def transmit(
        self,
        sender: str,
        recipient: str,
        message: str,
        transmission_type: TransmissionType,
        frequency_mhz: Optional[float] = None,
        priority: int = 5,
        requires_readback: bool = False,
    ) -> Optional[Transmission]:
        """Queue a transmission.

        Args:
            sender: Sender callsign
            recipient: Recipient callsign
            message: Message content
            transmission_type: Type of transmission
            frequency_mhz: Frequency (or use sender's tuned freq)
            priority: Priority level
            requires_readback: Whether readback is required

        Returns:
            Queued transmission or None if channel not found
        """
        if frequency_mhz is None:
            frequency_mhz = self._aircraft_frequencies.get(sender)

        if frequency_mhz is None or frequency_mhz not in self._channels:
            return None

        channel = self._channels[frequency_mhz]
        return channel.queue_transmission(
            sender, recipient, message, transmission_type,
            priority, requires_readback
        )

    def process_all(self, now: Optional[datetime] = None) -> list[Transmission]:
        """Process all channels.

        Args:
            now: Current time

        Returns:
            List of completed transmissions
        """
        completed = []
        for channel in self._channels.values():
            result = channel.process(now)
            if result:
                completed.append(result)
        return completed

    def get_busy_channels(self) -> list[RadioChannel]:
        """Get all currently busy channels.

        Returns:
            List of busy channels
        """
        return [c for c in self._channels.values() if c.is_busy]

    def get_statistics(self) -> dict:
        """Get overall statistics.

        Returns:
            Dictionary with statistics
        """
        return {
            "total_channels": len(self._channels),
            "busy_channels": len(self.get_busy_channels()),
            "tuned_aircraft": len(self._aircraft_frequencies),
            "channels": {
                freq: ch.get_statistics()
                for freq, ch in self._channels.items()
            },
        }


# Factory functions

def create_radio_channel(
    frequency_mhz: float,
    name: str = "",
) -> RadioChannel:
    """Create a radio channel.

    Args:
        frequency_mhz: Channel frequency
        name: Channel name

    Returns:
        Configured RadioChannel
    """
    return RadioChannel(frequency_mhz, name)


def create_radio_simulator() -> RadioSimulator:
    """Create a radio simulator.

    Returns:
        Configured RadioSimulator
    """
    return RadioSimulator()


def estimate_transmission_duration(message: str) -> float:
    """Estimate transmission duration from message.

    Based on average speaking rate of ~150 words per minute
    in aviation communications.

    Args:
        message: Message text

    Returns:
        Estimated duration in seconds
    """
    words = len(message.split())
    # Aviation speech is typically ~120-150 wpm
    return max(1.0, words / 2.5)
