"""Voice communications manager for ATC facilities.

Orchestrates frequency management, transmission handling, readback
validation, and communication failure detection for ATC operations.

Regulatory references:
- FAA 7110.65 Chapter 2: General Control
- AIM Chapter 4: Air Traffic Control
- ICAO Doc 9432: Manual of Radiotelephony
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from atcsim.voice.frequency import (
    FrequencyManager,
    FrequencyType,
    RadioFrequency,
    create_frequency_manager,
)
from atcsim.voice.transmission import (
    Transmission,
    TransmissionType,
    TransmissionStatus,
    RadioChannel,
    create_radio_channel,
)
from atcsim.voice.readback import (
    ReadbackValidator,
    ReadbackRecord,
    ReadbackStatus,
    ReadbackItem,
    create_readback_validator,
)
from atcsim.voice.comm_failures import (
    StuckMicDetector,
    NORDOHandler,
    CommFailureManager,
    CommStatus,
    create_stuck_mic_detector,
    create_nordo_handler,
    create_comm_failure_manager,
)

logger = logging.getLogger(__name__)


@dataclass
class VoiceCommStats:
    """Statistics for voice communications."""

    transmissions_sent: int = 0
    transmissions_received: int = 0
    readbacks_correct: int = 0
    readbacks_incorrect: int = 0
    stuck_mic_events: int = 0
    nordo_aircraft: int = 0


@dataclass
class VoiceCommData:
    """Voice communications data for display/reporting."""

    active_frequencies: list[float] = field(default_factory=list)
    stuck_mic_detected: bool = False
    nordo_aircraft: list[str] = field(default_factory=list)
    pending_readbacks: int = 0
    stats: VoiceCommStats = field(default_factory=VoiceCommStats)

    @classmethod
    def empty(cls) -> "VoiceCommData":
        """Create empty voice comm data."""
        return cls()


class VoiceManager:
    """
    Manages voice communications for an ATC facility.

    Coordinates:
    - Frequency assignment and management
    - Transmission handling and timing
    - Readback/hearback validation
    - Communication failure detection (stuck mic, NORDO)

    Example:
        >>> manager = create_voice_manager("KJFK_TWR")
        >>> manager.assign_frequency("AAL123", 119.1)
        >>> tx = manager.issue_clearance(
        ...     controller="LC1",
        ...     callsign="AAL123",
        ...     message="AAL123 cleared for takeoff runway 4L"
        ... )
        >>> # Later, process pilot readback
        >>> record = manager.process_readback("AAL123", "Cleared takeoff 4L AAL123")

    Attributes:
        facility_id: Facility identifier
        frequency_manager: Manages frequency assignments
        readback_validator: Validates pilot readbacks
        stuck_mic_detector: Detects stuck microphone conditions
        nordo_handler: Handles no-radio situations
    """

    def __init__(
        self,
        facility_id: str,
        frequency_manager: Optional[FrequencyManager] = None,
        readback_validator: Optional[ReadbackValidator] = None,
        stuck_mic_detector: Optional[StuckMicDetector] = None,
        nordo_handler: Optional[NORDOHandler] = None,
    ):
        """
        Initialize voice manager.

        Args:
            facility_id: Facility identifier
            frequency_manager: Pre-configured frequency manager
            readback_validator: Pre-configured readback validator
            stuck_mic_detector: Pre-configured stuck mic detector
            nordo_handler: Pre-configured NORDO handler
        """
        self.facility_id = facility_id

        # Initialize components with defaults if not provided
        self.frequency_manager = frequency_manager or create_frequency_manager(facility_id)
        self.readback_validator = readback_validator or create_readback_validator()
        self.stuck_mic_detector = stuck_mic_detector or create_stuck_mic_detector()
        self.nordo_handler = nordo_handler or create_nordo_handler()

        # Radio channels by frequency
        self._channels: dict[float, RadioChannel] = {}

        # Aircraft frequency assignments
        self._aircraft_frequencies: dict[str, float] = {}

        # Statistics
        self._stats = VoiceCommStats()

        # Pending readbacks by callsign
        self._pending_readbacks: dict[str, list[ReadbackItem]] = {}

        logger.info(f"VoiceManager initialized for {facility_id}")

    def add_frequency(
        self,
        frequency_mhz: float,
        freq_type: FrequencyType = FrequencyType.GROUND,
        name: Optional[str] = None,
    ) -> RadioChannel:
        """
        Add a frequency to the facility.

        Args:
            frequency_mhz: Frequency in MHz
            freq_type: Type of frequency
            name: Optional frequency name

        Returns:
            RadioChannel for the frequency
        """
        if frequency_mhz not in self._channels:
            channel = create_radio_channel(
                frequency_mhz=frequency_mhz,
                name=name or f"{self.facility_id}_{frequency_mhz}",
            )
            self._channels[frequency_mhz] = channel
            logger.debug(f"Added frequency {frequency_mhz} to {self.facility_id}")
        return self._channels[frequency_mhz]

    def assign_frequency(
        self,
        callsign: str,
        frequency_mhz: float,
    ) -> bool:
        """
        Assign an aircraft to a frequency.

        Args:
            callsign: Aircraft callsign
            frequency_mhz: Frequency in MHz

        Returns:
            True if assignment successful
        """
        # Ensure channel exists
        if frequency_mhz not in self._channels:
            self.add_frequency(frequency_mhz)

        self._aircraft_frequencies[callsign] = frequency_mhz
        logger.debug(f"{callsign} assigned to {frequency_mhz}")
        return True

    def get_assigned_frequency(self, callsign: str) -> Optional[float]:
        """Get frequency assigned to an aircraft."""
        return self._aircraft_frequencies.get(callsign)

    def issue_clearance(
        self,
        controller: str,
        callsign: str,
        message: str,
        requires_readback: bool = True,
        readback_items: Optional[list[ReadbackItem]] = None,
    ) -> Optional[Transmission]:
        """
        Issue a clearance with voice simulation.

        Args:
            controller: Controller position ID
            callsign: Aircraft callsign
            message: Clearance message
            requires_readback: Whether readback is required
            readback_items: Specific items requiring readback

        Returns:
            Transmission record or None if failed
        """
        frequency = self._aircraft_frequencies.get(callsign)
        if frequency is None:
            logger.warning(f"No frequency assigned for {callsign}")
            return None

        channel = self._channels.get(frequency)
        if channel is None:
            logger.warning(f"No channel for frequency {frequency}")
            return None

        # Queue transmission on channel
        transmission = channel.queue_transmission(
            sender=controller,
            recipient=callsign,
            message=message,
            transmission_type=TransmissionType.CLEARANCE,
            requires_readback=requires_readback,
        )

        # Track readback requirements
        if requires_readback and readback_items:
            self._pending_readbacks[callsign] = readback_items
            self.readback_validator.expect_readback(callsign, readback_items)

        self._stats.transmissions_sent += 1

        logger.debug(f"{controller} -> {callsign}: {message[:50]}...")
        return transmission

    def process_readback(
        self,
        callsign: str,
        readback_text: str,
    ) -> ReadbackRecord:
        """
        Validate pilot readback.

        Args:
            callsign: Aircraft callsign
            readback_text: Pilot's readback

        Returns:
            ReadbackRecord with validation results
        """
        record = self.readback_validator.validate_readback(callsign, readback_text)

        # Update statistics
        if record.status == ReadbackStatus.CORRECT:
            self._stats.readbacks_correct += 1
        else:
            self._stats.readbacks_incorrect += 1

        # Clear pending readback
        self._pending_readbacks.pop(callsign, None)

        return record

    def check_stuck_mic(self, frequency_mhz: float) -> bool:
        """
        Check for stuck microphone on frequency.

        Args:
            frequency_mhz: Frequency to check

        Returns:
            True if stuck mic detected
        """
        is_blocked = self.stuck_mic_detector.is_frequency_blocked(frequency_mhz)
        if is_blocked:
            self._stats.stuck_mic_events += 1
        return is_blocked

    def report_nordo(self, callsign: str, frequency_mhz: float = 0.0) -> None:
        """
        Report an aircraft as NORDO (no radio).

        Args:
            callsign: Aircraft callsign
            frequency_mhz: Last known frequency
        """
        # Trigger NORDO detection by checking with handler
        event = self.nordo_handler.check_nordo(callsign, frequency_mhz)
        if event:
            self._stats.nordo_aircraft += 1
            logger.warning(f"{callsign} reported as NORDO")

    def clear_nordo(self, callsign: str) -> None:
        """
        Clear NORDO status for aircraft.

        Args:
            callsign: Aircraft callsign
        """
        # Record contact to resolve NORDO condition
        self.nordo_handler.record_contact(callsign)
        logger.info(f"{callsign} NORDO status cleared")

    def get_nordo_list(self) -> list[str]:
        """Get list of NORDO aircraft."""
        active_events = self.nordo_handler.get_active_nordo()
        return [event.callsign for event in active_events]

    def get_active_frequencies(self) -> list[float]:
        """Get list of active frequencies."""
        return list(self._channels.keys())

    def get_data(self) -> VoiceCommData:
        """Get voice communications data for display."""
        return VoiceCommData(
            active_frequencies=self.get_active_frequencies(),
            stuck_mic_detected=any(
                self.stuck_mic_detector.is_frequency_blocked(f) for f in self._channels.keys()
            ),
            nordo_aircraft=self.get_nordo_list(),
            pending_readbacks=len(self._pending_readbacks),
            stats=VoiceCommStats(
                transmissions_sent=self._stats.transmissions_sent,
                transmissions_received=self._stats.transmissions_received,
                readbacks_correct=self._stats.readbacks_correct,
                readbacks_incorrect=self._stats.readbacks_incorrect,
                stuck_mic_events=self._stats.stuck_mic_events,
                nordo_aircraft=len(self.get_nordo_list()),
            ),
        )

    def release_aircraft(self, callsign: str) -> None:
        """
        Release aircraft from voice tracking.

        Args:
            callsign: Aircraft callsign
        """
        self._aircraft_frequencies.pop(callsign, None)
        self._pending_readbacks.pop(callsign, None)
        # Clear any NORDO status by recording contact
        self.nordo_handler.record_contact(callsign)
        logger.debug(f"{callsign} released from voice tracking")


def create_voice_manager(
    facility_id: str,
    default_frequencies: Optional[list[float]] = None,
) -> VoiceManager:
    """
    Factory function to create a voice manager.

    Args:
        facility_id: Facility identifier
        default_frequencies: List of frequencies to set up

    Returns:
        Configured VoiceManager

    Example:
        >>> manager = create_voice_manager("KJFK_TWR", [119.1, 123.9])
        >>> # Manager is ready with default frequencies
    """
    manager = VoiceManager(facility_id=facility_id)

    # Add default frequencies if provided
    if default_frequencies:
        for freq in default_frequencies:
            manager.add_frequency(freq)

    return manager
