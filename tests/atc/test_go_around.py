"""
Tests for GoAroundManager.

Verifies that go-arounds are triggered ONLY for safety reasons,
never for controller workload per FAA regulations.
"""

import pytest
from unittest.mock import Mock, MagicMock

from atcsim.atc.go_around import (
    GoAroundManager,
    GoAroundReason,
    GoAroundEvent,
)


class TestGoAroundReasons:
    """Test that GoAroundReason enum is properly defined."""

    def test_safety_reasons_exist(self):
        """All safety-related reasons should exist."""
        assert GoAroundReason.UNSTABLE_APPROACH
        assert GoAroundReason.RUNWAY_INCURSION
        assert GoAroundReason.TRAFFIC_CONFLICT
        assert GoAroundReason.WIND_SHEAR
        assert GoAroundReason.VISIBILITY
        assert GoAroundReason.PILOT_REQUEST
        assert GoAroundReason.ATC_REQUESTED

    def test_no_workload_reason(self):
        """There should be NO controller workload reason."""
        # This is intentional - workload is handled by flow management
        reasons = [r.name for r in GoAroundReason]
        assert "CONTROLLER_OVERLOAD" not in reasons
        assert "WORKLOAD" not in reasons
        assert "OVERLOAD" not in reasons


class TestGoAroundAssessment:
    """Test go-around assessment logic."""

    @pytest.fixture
    def manager(self):
        """Create a GoAroundManager."""
        return GoAroundManager(airport="KJFK")

    @pytest.fixture
    def mock_aircraft(self):
        """Create a mock aircraft."""
        aircraft = Mock()
        aircraft.callsign = "AAL123"
        aircraft.state.position.altitude_msl = 500
        return aircraft

    def test_runway_incursion_triggers_go_around(self, manager, mock_aircraft):
        """Runway incursion should trigger go-around."""
        reason = manager.assess_for_go_around(
            aircraft=mock_aircraft,
            runway_clear=False,  # Runway NOT clear
            approach_stable=True,
            wind_shear_alert=False,
            visibility_adequate=True,
            preceding_clear=True,
        )

        assert reason == GoAroundReason.RUNWAY_INCURSION

    def test_wind_shear_triggers_go_around(self, manager, mock_aircraft):
        """Wind shear alert should trigger go-around."""
        reason = manager.assess_for_go_around(
            aircraft=mock_aircraft,
            runway_clear=True,
            approach_stable=True,
            wind_shear_alert=True,  # Wind shear!
            visibility_adequate=True,
            preceding_clear=True,
        )

        assert reason == GoAroundReason.WIND_SHEAR

    def test_low_visibility_triggers_go_around(self, manager, mock_aircraft):
        """Below minimums should trigger go-around."""
        reason = manager.assess_for_go_around(
            aircraft=mock_aircraft,
            runway_clear=True,
            approach_stable=True,
            wind_shear_alert=False,
            visibility_adequate=False,  # Below minimums
            preceding_clear=True,
        )

        assert reason == GoAroundReason.VISIBILITY

    def test_preceding_not_clear_triggers_go_around(self, manager, mock_aircraft):
        """Preceding aircraft not vacated should trigger go-around."""
        reason = manager.assess_for_go_around(
            aircraft=mock_aircraft,
            runway_clear=True,
            approach_stable=True,
            wind_shear_alert=False,
            visibility_adequate=True,
            preceding_clear=False,  # Preceding not clear
        )

        assert reason == GoAroundReason.RUNWAY_NOT_CLEAR

    def test_unstable_approach_triggers_go_around(self, manager, mock_aircraft):
        """Unstable approach should trigger go-around."""
        reason = manager.assess_for_go_around(
            aircraft=mock_aircraft,
            runway_clear=True,
            approach_stable=False,  # Unstable
            wind_shear_alert=False,
            visibility_adequate=True,
            preceding_clear=True,
        )

        assert reason == GoAroundReason.UNSTABLE_APPROACH

    def test_stable_approach_no_go_around(self, manager, mock_aircraft):
        """Stable approach with all clear should not trigger go-around."""
        reason = manager.assess_for_go_around(
            aircraft=mock_aircraft,
            runway_clear=True,
            approach_stable=True,
            wind_shear_alert=False,
            visibility_adequate=True,
            preceding_clear=True,
        )

        assert reason is None

    def test_priority_order_runway_incursion_first(self, manager, mock_aircraft):
        """Runway incursion has highest priority."""
        reason = manager.assess_for_go_around(
            aircraft=mock_aircraft,
            runway_clear=False,  # Runway incursion
            approach_stable=False,  # Also unstable
            wind_shear_alert=True,  # Also wind shear
            visibility_adequate=False,  # Also below mins
            preceding_clear=False,  # Also traffic
        )

        # Runway incursion should be the reason, not the others
        assert reason == GoAroundReason.RUNWAY_INCURSION


class TestGoAroundExecution:
    """Test go-around execution."""

    @pytest.fixture
    def manager(self):
        """Create a GoAroundManager with mocked dependencies."""
        manager = GoAroundManager(airport="KJFK")
        manager.arrival_sequencer = Mock()
        manager.flight_progression = Mock()
        return manager

    def test_execute_go_around_calls_progression(self, manager):
        """Executing go-around should notify flight progression."""
        result = manager.execute_go_around(
            callsign="AAL123",
            reason=GoAroundReason.UNSTABLE_APPROACH,
            runway="13L",
            altitude_agl=200,
        )

        assert result is True
        manager.flight_progression.trigger_go_around.assert_called_once_with(
            "AAL123", GoAroundReason.UNSTABLE_APPROACH
        )

    def test_execute_go_around_removes_from_sequence(self, manager):
        """Executing go-around should remove from arrival sequence."""
        manager.execute_go_around(
            callsign="AAL123",
            reason=GoAroundReason.RUNWAY_INCURSION,
            runway="13L",
        )

        manager.arrival_sequencer.remove_from_sequence.assert_called_once_with(
            "AAL123"
        )

    def test_execute_go_around_records_event(self, manager):
        """Executing go-around should record the event."""
        manager.execute_go_around(
            callsign="AAL123",
            reason=GoAroundReason.WIND_SHEAR,
            runway="13L",
            altitude_agl=150,
            details="LLWAS alert",
        )

        history = manager._go_around_history
        assert len(history) == 1
        assert history[0].callsign == "AAL123"
        assert history[0].reason == GoAroundReason.WIND_SHEAR
        assert history[0].altitude_agl == 150
        assert history[0].details == "LLWAS alert"

    def test_callback_notification(self, manager):
        """Callback should be notified of go-around."""
        callback = Mock()
        manager.register_go_around_callback(callback)

        manager.execute_go_around(
            callsign="AAL123",
            reason=GoAroundReason.TRAFFIC_CONFLICT,
        )

        callback.assert_called_once()
        event = callback.call_args[0][0]
        assert isinstance(event, GoAroundEvent)
        assert event.callsign == "AAL123"


class TestPilotInitiatedGoAround:
    """Test pilot-initiated go-around handling."""

    @pytest.fixture
    def manager(self):
        """Create a GoAroundManager with mocks."""
        manager = GoAroundManager(airport="KJFK")
        manager.arrival_sequencer = Mock()
        manager.flight_progression = Mock()
        return manager

    def test_pilot_initiated_go_around(self, manager):
        """Pilot-initiated go-around should use PILOT_REQUEST reason."""
        result = manager.pilot_initiated_go_around(
            callsign="DAL456",
            runway="31R",
            altitude_agl=100,
        )

        assert result is True
        event = manager._go_around_history[-1]
        assert event.reason == GoAroundReason.PILOT_REQUEST


class TestATCInitiatedGoAround:
    """Test ATC-initiated go-around (for spacing, not workload)."""

    @pytest.fixture
    def manager(self):
        """Create a GoAroundManager with mocks."""
        manager = GoAroundManager(airport="KJFK")
        manager.arrival_sequencer = Mock()
        manager.flight_progression = Mock()
        return manager

    def test_atc_initiated_for_spacing(self, manager):
        """ATC-initiated go-around for spacing should work."""
        result = manager.atc_initiated_go_around(
            callsign="UAL789",
            runway="4R",
            spacing_reason="Preceding slow to vacate",
        )

        assert result is True
        event = manager._go_around_history[-1]
        assert event.reason == GoAroundReason.ATC_REQUESTED
        assert "spacing" in event.details.lower() or "slow" in event.details.lower()


class TestGoAroundStatistics:
    """Test go-around statistics."""

    @pytest.fixture
    def manager(self):
        """Create a GoAroundManager with mocks."""
        manager = GoAroundManager(airport="KJFK")
        manager.arrival_sequencer = Mock()
        manager.flight_progression = Mock()
        return manager

    def test_statistics_counting(self, manager):
        """Statistics should count go-arounds correctly."""
        manager.execute_go_around("AAL1", GoAroundReason.UNSTABLE_APPROACH)
        manager.execute_go_around("AAL2", GoAroundReason.UNSTABLE_APPROACH)
        manager.execute_go_around("DAL1", GoAroundReason.WIND_SHEAR)

        stats = manager.get_statistics()

        assert stats["total_go_arounds"] == 3
        assert stats["by_reason"]["UNSTABLE_APPROACH"] == 2
        assert stats["by_reason"]["WIND_SHEAR"] == 1

    def test_recent_go_arounds(self, manager):
        """get_recent_go_arounds should return latest events."""
        for i in range(15):
            manager.execute_go_around(f"AC{i}", GoAroundReason.PILOT_REQUEST)

        recent = manager.get_recent_go_arounds(count=5)

        assert len(recent) == 5
        assert recent[-1].callsign == "AC14"  # Most recent


class TestNoSystemsConfigured:
    """Test graceful handling when systems not configured."""

    def test_execute_without_sequencer(self):
        """Should not crash without arrival_sequencer."""
        manager = GoAroundManager(airport="KJFK")
        # arrival_sequencer is None

        result = manager.execute_go_around(
            callsign="AAL123",
            reason=GoAroundReason.UNSTABLE_APPROACH,
        )

        assert result is True  # Should still succeed

    def test_execute_without_progression(self):
        """Should not crash without flight_progression."""
        manager = GoAroundManager(airport="KJFK")
        # flight_progression is None

        result = manager.execute_go_around(
            callsign="AAL123",
            reason=GoAroundReason.RUNWAY_INCURSION,
        )

        assert result is True  # Should still succeed
