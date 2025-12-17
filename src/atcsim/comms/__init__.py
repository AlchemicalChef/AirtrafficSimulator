"""
Radio communication systems.

This module provides radio communication functionality including:
- Transmission management with priority queuing
- Channel state machines (SingleSpeaker safety property)
- Heterodyne detection (simultaneous transmission interference)
- Readback tracking for clearance confirmation
- Standard aviation phraseology formatting
- Multi-channel coordination
"""

from atcsim.comms.channel import (
    ChannelState,
    PrioritizedTransmission,
    RadioChannel,
    TransmissionRecord,
)
from atcsim.comms.manager import (
    AgentRadioState,
    RadioManager,
    RadioStatistics,
)
from atcsim.comms.phraseology import (
    PhoneticAlphabet,
    Phraseology,
    TransmissionBuilder,
    format_altitude,
    format_frequency,
    format_heading,
    format_runway,
    format_squawk,
    spell_phonetic,
)
from atcsim.comms.readback import (
    PendingReadback,
    ReadbackResult,
    ReadbackStatus,
    ReadbackTracker,
)
from atcsim.comms.transmission import (
    Transmission,
    TransmissionPriority,
    TransmissionResult,
    TransmissionState,
    TransmissionType,
    create_emergency_transmission,
    create_readback,
    create_transmission,
)

__all__ = [
    # Transmission types
    "Transmission",
    "TransmissionPriority",
    "TransmissionResult",
    "TransmissionState",
    "TransmissionType",
    "create_transmission",
    "create_emergency_transmission",
    "create_readback",
    # Channel
    "ChannelState",
    "PrioritizedTransmission",
    "RadioChannel",
    "TransmissionRecord",
    # Readback
    "PendingReadback",
    "ReadbackResult",
    "ReadbackStatus",
    "ReadbackTracker",
    # Phraseology
    "PhoneticAlphabet",
    "Phraseology",
    "TransmissionBuilder",
    "format_altitude",
    "format_frequency",
    "format_heading",
    "format_runway",
    "format_squawk",
    "spell_phonetic",
    # Manager
    "AgentRadioState",
    "RadioManager",
    "RadioStatistics",
]
