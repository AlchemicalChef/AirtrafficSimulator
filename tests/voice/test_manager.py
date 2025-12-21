"""Tests for VoiceManager.

Tests voice communications management per:
- FAA 7110.65 Chapter 2: General Control
- AIM Chapter 4: Air Traffic Control
- ICAO Doc 9432: Manual of Radiotelephony
"""

import pytest

from atcsim.voice.manager import (
    VoiceManager,
    VoiceCommData,
    VoiceCommStats,
    create_voice_manager,
)
from atcsim.voice.readback import ReadbackStatus


class TestVoiceManagerCreation:
    """Tests for VoiceManager initialization."""

    def test_create_with_defaults(self):
        """Test creating manager with default configuration."""
        manager = create_voice_manager("KJFK_TWR")
        assert manager is not None
        assert manager.facility_id == "KJFK_TWR"

    def test_create_with_frequencies(self):
        """Test creating manager with default frequencies."""
        manager = create_voice_manager(
            facility_id="KJFK_TWR",
            default_frequencies=[119.1, 123.9],
        )
        frequencies = manager.get_active_frequencies()
        assert 119.1 in frequencies
        assert 123.9 in frequencies

    def test_components_initialized(self):
        """Test that all components are initialized."""
        manager = create_voice_manager("KJFK_TWR")
        assert manager.frequency_manager is not None
        assert manager.readback_validator is not None
        assert manager.stuck_mic_detector is not None
        assert manager.nordo_handler is not None


class TestFrequencyManagement:
    """Tests for frequency assignment and management."""

    @pytest.fixture
    def manager(self) -> VoiceManager:
        return create_voice_manager(
            facility_id="KJFK_TWR",
            default_frequencies=[119.1],
        )

    def test_add_frequency(self, manager):
        """Test adding a frequency."""
        channel = manager.add_frequency(123.9)
        assert channel is not None
        assert 123.9 in manager.get_active_frequencies()

    def test_assign_aircraft_to_frequency(self, manager):
        """Test assigning aircraft to frequency."""
        result = manager.assign_frequency("AAL123", 119.1)
        assert result is True
        assert manager.get_assigned_frequency("AAL123") == 119.1

    def test_get_unassigned_frequency(self, manager):
        """Test getting frequency for unassigned aircraft."""
        freq = manager.get_assigned_frequency("UNKNOWN")
        assert freq is None

    def test_assign_creates_channel_if_needed(self, manager):
        """Test that assignment creates channel if needed."""
        # Assign to non-existent frequency
        result = manager.assign_frequency("AAL123", 125.0)
        assert result is True
        assert 125.0 in manager.get_active_frequencies()


class TestClearanceIssuance:
    """Tests for clearance issuance via voice."""

    @pytest.fixture
    def manager(self) -> VoiceManager:
        mgr = create_voice_manager("KJFK_TWR", [119.1])
        mgr.assign_frequency("AAL123", 119.1)
        return mgr

    def test_issue_clearance_success(self, manager):
        """Test issuing a clearance."""
        tx = manager.issue_clearance(
            controller="LC1",
            callsign="AAL123",
            message="AAL123 cleared for takeoff runway 4L",
        )
        assert tx is not None
        assert tx.recipient == "AAL123"

    def test_issue_clearance_no_frequency(self, manager):
        """Test issuing clearance to aircraft without frequency."""
        tx = manager.issue_clearance(
            controller="LC1",
            callsign="UNASSIGNED",
            message="Test message",
        )
        assert tx is None

    def test_clearance_increments_stats(self, manager):
        """Test that issuing clearance updates statistics."""
        initial = manager._stats.transmissions_sent
        manager.issue_clearance(
            controller="LC1",
            callsign="AAL123",
            message="Test clearance",
        )
        assert manager._stats.transmissions_sent == initial + 1


class TestNORDOHandling:
    """Tests for NORDO (no radio) handling."""

    @pytest.fixture
    def manager(self) -> VoiceManager:
        return create_voice_manager("KJFK_TWR", [119.1])

    def test_nordo_list_empty_initially(self, manager):
        """Test that NORDO list is empty initially."""
        assert len(manager.get_nordo_list()) == 0

    def test_clear_nordo(self, manager):
        """Test clearing NORDO status."""
        manager.clear_nordo("AAL123")  # Should not error even if not NORDO
        assert "AAL123" not in manager.get_nordo_list()


class TestStuckMicDetection:
    """Tests for stuck microphone detection."""

    @pytest.fixture
    def manager(self) -> VoiceManager:
        return create_voice_manager("KJFK_TWR", [119.1])

    def test_check_stuck_mic_normal(self, manager):
        """Test checking for stuck mic on normal frequency."""
        is_stuck = manager.check_stuck_mic(119.1)
        assert is_stuck is False


class TestVoiceCommData:
    """Tests for voice communications data retrieval."""

    @pytest.fixture
    def manager(self) -> VoiceManager:
        return create_voice_manager("KJFK_TWR", [119.1, 123.9])

    def test_get_data(self, manager):
        """Test getting voice comm data."""
        data = manager.get_data()
        assert isinstance(data, VoiceCommData)

    def test_data_includes_frequencies(self, manager):
        """Test that data includes active frequencies."""
        data = manager.get_data()
        assert len(data.active_frequencies) == 2
        assert 119.1 in data.active_frequencies
        assert 123.9 in data.active_frequencies

    def test_data_includes_stats(self, manager):
        """Test that data includes statistics."""
        data = manager.get_data()
        assert isinstance(data.stats, VoiceCommStats)


class TestAircraftRelease:
    """Tests for releasing aircraft from voice tracking."""

    @pytest.fixture
    def manager(self) -> VoiceManager:
        mgr = create_voice_manager("KJFK_TWR", [119.1])
        mgr.assign_frequency("AAL123", 119.1)
        return mgr

    def test_release_aircraft(self, manager):
        """Test releasing aircraft from tracking."""
        manager.release_aircraft("AAL123")
        assert manager.get_assigned_frequency("AAL123") is None

    def test_release_unknown_aircraft(self, manager):
        """Test releasing unknown aircraft doesn't error."""
        manager.release_aircraft("UNKNOWN")  # Should not raise
