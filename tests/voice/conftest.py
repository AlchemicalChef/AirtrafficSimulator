"""Fixtures for voice communications tests."""

import pytest

from atcsim.voice.frequency import (
    RadioFrequency,
    FrequencyType,
    FrequencyManager,
    create_frequency,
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
    ReadbackItem,
    create_readback_validator,
)
from atcsim.voice.comm_failures import (
    StuckMicDetector,
    NORDOHandler,
    CommFailureManager,
    create_stuck_mic_detector,
    create_nordo_handler,
    create_comm_failure_manager,
)
from atcsim.voice.manager import (
    VoiceManager,
    create_voice_manager,
)


@pytest.fixture
def frequency_manager() -> FrequencyManager:
    """Create a frequency manager for testing."""
    return create_frequency_manager("KJFK_TWR")


@pytest.fixture
def radio_channel() -> RadioChannel:
    """Create a radio channel for testing."""
    return create_radio_channel(
        frequency_mhz=119.1,
        name="KJFK_LC1",
    )


@pytest.fixture
def readback_validator() -> ReadbackValidator:
    """Create a readback validator for testing."""
    return create_readback_validator()


@pytest.fixture
def stuck_mic_detector() -> StuckMicDetector:
    """Create a stuck mic detector for testing."""
    return create_stuck_mic_detector()


@pytest.fixture
def nordo_handler() -> NORDOHandler:
    """Create a NORDO handler for testing."""
    return create_nordo_handler()


@pytest.fixture
def comm_failure_manager() -> CommFailureManager:
    """Create a comm failure manager for testing."""
    return create_comm_failure_manager()


@pytest.fixture
def voice_manager() -> VoiceManager:
    """Create a voice manager for testing."""
    return create_voice_manager(
        facility_id="KJFK_TWR",
        default_frequencies=[119.1, 123.9],
    )


@pytest.fixture
def sample_readback_items() -> list[ReadbackItem]:
    """Create sample readback items for testing."""
    return [
        ReadbackItem(item_type="RUNWAY", expected_value="4L"),
        ReadbackItem(item_type="CLEARANCE", expected_value="TAKEOFF"),
    ]
