"""
Radio transmission types and messages.

Core types for radio communications following aviation standards.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum, IntEnum, auto
from typing import Any, Optional
from uuid import uuid4


class TransmissionPriority(IntEnum):
    """
    Priority levels for radio transmissions.

    Lower value = higher priority (matches TLA+ spec).
    """

    EMERGENCY = 0  # MAYDAY - life threatening
    URGENT = 1  # PAN-PAN - urgent safety
    TIME_CRITICAL = 2  # Immediate instructions
    NORMAL = 3  # Standard ATC communications
    ROUTINE = 4  # Non-urgent (ATIS, flight following)

    @classmethod
    def from_string(cls, s: str) -> "TransmissionPriority":
        """Parse priority from string."""
        mapping = {
            "EMERGENCY": cls.EMERGENCY,
            "MAYDAY": cls.EMERGENCY,
            "URGENT": cls.URGENT,
            "PAN": cls.URGENT,
            "PAN-PAN": cls.URGENT,
            "TIME_CRITICAL": cls.TIME_CRITICAL,
            "NORMAL": cls.NORMAL,
            "ROUTINE": cls.ROUTINE,
        }
        return mapping.get(s.upper(), cls.NORMAL)


class TransmissionType(Enum):
    """
    Types of radio transmissions.

    Corresponds to MessageTypes in TLA+ RadioProtocol.
    """

    # Controller clearances (require readback)
    CLEARANCE = auto()  # Full IFR clearance
    ALTITUDE = auto()  # Altitude assignment
    HEADING = auto()  # Heading assignment
    SPEED = auto()  # Speed assignment
    TAKEOFF = auto()  # Takeoff clearance
    LANDING = auto()  # Landing clearance
    HOLD_SHORT = auto()  # Hold short instruction
    TAXI = auto()  # Taxi instruction
    FREQUENCY = auto()  # Frequency change
    SQUAWK = auto()  # Transponder code

    # Information (acknowledge only)
    POSITION_REPORT = auto()  # Pilot position report
    TRAFFIC_ADVISORY = auto()  # Traffic information
    WEATHER_INFO = auto()  # Weather information
    ATIS = auto()  # ATIS broadcast

    # Acknowledgments
    READBACK = auto()  # Pilot readback of instruction
    ACKNOWLEDGMENT = auto()  # Simple acknowledgment ("roger")
    WILCO = auto()  # Will comply

    # Requests
    REQUEST = auto()  # General request
    REQUEST_CLEARANCE = auto()  # Request clearance
    REQUEST_ALTITUDE = auto()  # Request altitude change
    REQUEST_DIRECT = auto()  # Request direct routing

    # Emergency
    EMERGENCY_DECLARATION = auto()  # Declaring emergency
    EMERGENCY_CANCEL = auto()  # Cancelling emergency

    # Special
    RADIO_CHECK = auto()  # Radio check request/response
    CORRECTION = auto()  # Correction to previous transmission
    UNABLE = auto()  # Unable to comply
    STANDBY = auto()  # Stand by

    @property
    def requires_readback(self) -> bool:
        """Check if this transmission type requires a readback."""
        return self in {
            TransmissionType.CLEARANCE,
            TransmissionType.ALTITUDE,
            TransmissionType.HEADING,
            TransmissionType.SPEED,
            TransmissionType.TAKEOFF,
            TransmissionType.LANDING,
            TransmissionType.HOLD_SHORT,
            TransmissionType.TAXI,
            TransmissionType.FREQUENCY,
            TransmissionType.SQUAWK,
        }

    @property
    def is_emergency(self) -> bool:
        """Check if this is an emergency transmission."""
        return self in {
            TransmissionType.EMERGENCY_DECLARATION,
        }


class TransmissionState(Enum):
    """State of a transmission in the system."""

    QUEUED = auto()  # In queue waiting to transmit
    TRANSMITTING = auto()  # Currently being transmitted
    COMPLETED = auto()  # Successfully transmitted
    BLOCKED = auto()  # Blocked by another transmission (prevented)
    GARBLED = auto()  # Garbled by heterodyne interference (transmitted but unintelligible)
    CANCELLED = auto()  # Cancelled before transmission


@dataclass
class Transmission:
    """
    A radio transmission message.

    Represents a single radio communication between agents
    (pilots, controllers) on a frequency.
    """

    id: str = field(default_factory=lambda: str(uuid4()))

    # Parties
    sender: str = ""  # Callsign or controller position
    recipient: str = ""  # Callsign, position, or "ALL" for broadcast
    frequency: str = ""  # Frequency string (e.g., "120.800")

    # Content
    transmission_type: TransmissionType = TransmissionType.ACKNOWLEDGMENT
    priority: TransmissionPriority = TransmissionPriority.NORMAL
    content: str = ""  # The actual message text

    # Status
    state: TransmissionState = TransmissionState.QUEUED
    requires_readback: bool = False

    # Timing
    queued_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None

    # Duration (simulation time)
    duration: float = 0.0  # Calculated based on content length

    # Linkage
    in_response_to: Optional[str] = None  # ID of transmission this responds to
    clearance_id: Optional[str] = None  # Associated clearance ID

    # Heterodyne tracking
    garbled_by: list[str] = field(default_factory=list)  # IDs of interfering transmissions

    # Additional data
    data: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        """Calculate duration and set readback flag."""
        if self.duration == 0.0:
            self.duration = self._estimate_duration()
        if not self.requires_readback:
            self.requires_readback = self.transmission_type.requires_readback

    def _estimate_duration(self) -> float:
        """
        Estimate transmission duration based on content.

        Assumes approximately 5 words per second speaking rate.
        """
        if not self.content:
            return 2.0  # Minimum duration

        word_count = len(self.content.split())
        # ~5 words per second, with minimum of 2 seconds
        return max(2.0, word_count / 5.0)

    def mark_transmitting(self) -> None:
        """Mark transmission as currently transmitting."""
        self.state = TransmissionState.TRANSMITTING
        self.started_at = datetime.now(timezone.utc)

    def mark_completed(self) -> None:
        """Mark transmission as completed."""
        self.state = TransmissionState.COMPLETED
        self.completed_at = datetime.now(timezone.utc)

    def mark_blocked(self) -> None:
        """Mark transmission as blocked."""
        self.state = TransmissionState.BLOCKED

    def mark_cancelled(self) -> None:
        """Mark transmission as cancelled."""
        self.state = TransmissionState.CANCELLED

    def mark_garbled(self, interfering_id: str) -> None:
        """
        Mark transmission as garbled by heterodyne interference.

        Args:
            interfering_id: ID of the interfering transmission
        """
        self.state = TransmissionState.GARBLED
        if interfering_id not in self.garbled_by:
            self.garbled_by.append(interfering_id)

    @property
    def is_garbled(self) -> bool:
        """Check if transmission was garbled by heterodyne."""
        return self.state == TransmissionState.GARBLED or len(self.garbled_by) > 0

    @property
    def is_broadcast(self) -> bool:
        """Check if this is a broadcast transmission."""
        return self.recipient.upper() in ("ALL", "BROADCAST", "")

    @property
    def is_pending(self) -> bool:
        """Check if transmission is still pending."""
        return self.state in (TransmissionState.QUEUED, TransmissionState.BLOCKED)

    def __lt__(self, other: "Transmission") -> bool:
        """Compare transmissions by priority (for priority queue)."""
        if not isinstance(other, Transmission):
            return NotImplemented
        # Lower priority value = higher priority = should come first
        if self.priority != other.priority:
            return self.priority < other.priority
        # Same priority: earlier queued time first
        return self.queued_at < other.queued_at

    def __repr__(self) -> str:
        return (
            f"Transmission({self.sender}->{self.recipient}, "
            f"{self.transmission_type.name}, "
            f"priority={self.priority.name}, "
            f"state={self.state.name})"
        )


@dataclass
class TransmissionResult:
    """Result of attempting a transmission."""

    transmission_id: str
    success: bool
    state: TransmissionState
    blocked_by: Optional[str] = None  # ID of blocking transmission
    error: Optional[str] = None

    @classmethod
    def success_result(cls, transmission: Transmission) -> "TransmissionResult":
        """Create a successful result."""
        return cls(
            transmission_id=transmission.id,
            success=True,
            state=TransmissionState.COMPLETED,
        )

    @classmethod
    def blocked_result(
        cls, transmission: Transmission, blocked_by: str
    ) -> "TransmissionResult":
        """Create a blocked result."""
        return cls(
            transmission_id=transmission.id,
            success=False,
            state=TransmissionState.BLOCKED,
            blocked_by=blocked_by,
        )

    @classmethod
    def error_result(
        cls, transmission: Transmission, error: str
    ) -> "TransmissionResult":
        """Create an error result."""
        return cls(
            transmission_id=transmission.id,
            success=False,
            state=TransmissionState.CANCELLED,
            error=error,
        )

    @classmethod
    def garbled_result(
        cls, transmission: Transmission, interfering_ids: list[str]
    ) -> "TransmissionResult":
        """Create a garbled (heterodyne) result."""
        return cls(
            transmission_id=transmission.id,
            success=False,
            state=TransmissionState.GARBLED,
            error=f"Garbled by heterodyne with: {', '.join(interfering_ids)}",
        )


def create_transmission(
    sender: str,
    recipient: str,
    frequency: str,
    content: str,
    transmission_type: TransmissionType = TransmissionType.ACKNOWLEDGMENT,
    priority: TransmissionPriority = TransmissionPriority.NORMAL,
    clearance_id: Optional[str] = None,
    in_response_to: Optional[str] = None,
) -> Transmission:
    """
    Factory function to create a transmission.

    Args:
        sender: Sender callsign or position
        recipient: Recipient callsign or position ("ALL" for broadcast)
        frequency: Radio frequency
        content: Message text
        transmission_type: Type of transmission
        priority: Message priority
        clearance_id: Optional associated clearance
        in_response_to: Optional ID of transmission being responded to

    Returns:
        New Transmission instance
    """
    return Transmission(
        sender=sender,
        recipient=recipient,
        frequency=frequency,
        transmission_type=transmission_type,
        priority=priority,
        content=content,
        clearance_id=clearance_id,
        in_response_to=in_response_to,
    )


def create_emergency_transmission(
    sender: str,
    frequency: str,
    content: str,
) -> Transmission:
    """
    Create an emergency (MAYDAY) transmission.

    Emergency transmissions have highest priority and broadcast to all.
    """
    return Transmission(
        sender=sender,
        recipient="ALL",
        frequency=frequency,
        transmission_type=TransmissionType.EMERGENCY_DECLARATION,
        priority=TransmissionPriority.EMERGENCY,
        content=f"MAYDAY MAYDAY MAYDAY {content}",
    )


def create_readback(
    sender: str,
    recipient: str,
    frequency: str,
    content: str,
    in_response_to: str,
    clearance_id: Optional[str] = None,
) -> Transmission:
    """Create a readback transmission."""
    return Transmission(
        sender=sender,
        recipient=recipient,
        frequency=frequency,
        transmission_type=TransmissionType.READBACK,
        priority=TransmissionPriority.NORMAL,
        content=content,
        in_response_to=in_response_to,
        clearance_id=clearance_id,
    )
