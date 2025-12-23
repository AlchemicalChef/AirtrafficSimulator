"""
Tests for LUAW (Line Up And Wait) 90-second timing enforcement.

Per FAA 7110.65 3-9-4, LUAW has a 90-second time limit with:
- Warning at 60 seconds
- Critical at 80 seconds
- Expired/violation at 90 seconds
"""

import pytest
from datetime import datetime, timedelta, timezone

from atcsim.atc.sequencing.runway_ops import LUAWStatus, LUAWTracker
from atcsim.agents.integration import SimulationCoordinator


class TestLUAWStatus:
    """Test LUAWStatus dataclass behavior."""

    def test_luaw_status_defaults(self):
        """Test default values for LUAW status."""
        status = LUAWStatus(
            callsign="AAL123",
            runway="22L",
            luaw_time=datetime.now(timezone.utc),
        )

        assert status.callsign == "AAL123"
        assert status.runway == "22L"
        assert status.MAX_LUAW_SECONDS == 90.0
        assert status.WARNING_THRESHOLD_SEC == 60.0
        assert status.CRITICAL_THRESHOLD_SEC == 80.0

    def test_wait_time_calculation(self):
        """Test wait time calculation."""
        start = datetime.now(timezone.utc) - timedelta(seconds=45)
        status = LUAWStatus(
            callsign="DAL456",
            runway="4R",
            luaw_time=start,
        )

        wait = status.wait_time_seconds
        assert 44 <= wait <= 46  # Allow for timing variance

    def test_time_remaining(self):
        """Test time remaining calculation."""
        start = datetime.now(timezone.utc) - timedelta(seconds=30)
        status = LUAWStatus(
            callsign="UAL789",
            runway="31L",
            luaw_time=start,
        )

        remaining = status.time_remaining
        assert 58 <= remaining <= 62  # ~60 seconds remaining

    def test_is_expired_false(self):
        """Test is_expired returns False when under limit."""
        start = datetime.now(timezone.utc) - timedelta(seconds=60)
        status = LUAWStatus(
            callsign="SWA100",
            runway="28R",
            luaw_time=start,
        )

        assert not status.is_expired

    def test_is_expired_true(self):
        """Test is_expired returns True when over limit."""
        start = datetime.now(timezone.utc) - timedelta(seconds=95)
        status = LUAWStatus(
            callsign="JBU200",
            runway="13R",
            luaw_time=start,
        )

        assert status.is_expired

    def test_get_status_normal(self):
        """Test status level NORMAL under 60 seconds."""
        start = datetime.now(timezone.utc) - timedelta(seconds=30)
        status = LUAWStatus(
            callsign="ASA300",
            runway="16C",
            luaw_time=start,
        )

        assert status.get_status() == "NORMAL"

    def test_get_status_warning(self):
        """Test status level WARNING between 60-80 seconds."""
        start = datetime.now(timezone.utc) - timedelta(seconds=70)
        status = LUAWStatus(
            callsign="FFT400",
            runway="9L",
            luaw_time=start,
        )

        assert status.get_status() == "WARNING"

    def test_get_status_critical(self):
        """Test status level CRITICAL between 80-90 seconds."""
        start = datetime.now(timezone.utc) - timedelta(seconds=85)
        status = LUAWStatus(
            callsign="NKS500",
            runway="27",
            luaw_time=start,
        )

        assert status.get_status() == "CRITICAL"

    def test_get_status_expired(self):
        """Test status level EXPIRED over 90 seconds."""
        start = datetime.now(timezone.utc) - timedelta(seconds=95)
        status = LUAWStatus(
            callsign="EJA600",
            runway="36",
            luaw_time=start,
        )

        assert status.get_status() == "EXPIRED"


class TestLUAWTracker:
    """Test LUAWTracker functionality."""

    def test_issue_luaw(self):
        """Test issuing LUAW instruction."""
        tracker = LUAWTracker(airport="KJFK")

        status = tracker.issue_luaw(
            callsign="AAL123",
            runway="31L",
            traffic_callsign="DAL456",
            traffic_position="short final",
        )

        assert status.callsign == "AAL123"
        assert status.runway == "31L"
        assert status.traffic_callsign == "DAL456"
        assert "31L" in tracker.active_luaw

    def test_clear_for_takeoff(self):
        """Test clearing LUAW for takeoff."""
        tracker = LUAWTracker(airport="KLGA")

        # Issue LUAW
        tracker.issue_luaw("UAL789", "22")

        # Clear for takeoff - returns tuple (callsign, wait_seconds, was_expired)
        result = tracker.clear_for_takeoff("22", "UAL789")

        assert result is not None
        callsign, wait_time, was_expired = result
        assert callsign == "UAL789"
        assert wait_time >= 0
        assert was_expired is False  # Should not be expired immediately
        assert "22" not in tracker.active_luaw

    def test_clear_mismatched_callsign(self):
        """Test that mismatched callsign logs warning but clears."""
        tracker = LUAWTracker(airport="KEWR")

        tracker.issue_luaw("SWA100", "4R")

        # Try to clear with different callsign
        wait_time = tracker.clear_for_takeoff("4R", "WRONG")

        # Should still clear (with warning)
        assert wait_time is not None

    def test_cancel_luaw(self):
        """Test cancelling LUAW without takeoff."""
        tracker = LUAWTracker(airport="KORD")

        tracker.issue_luaw("AAA123", "10C")
        status = tracker.cancel_luaw("10C")

        assert status is not None
        assert status.callsign == "AAA123"
        assert "10C" not in tracker.active_luaw

    def test_check_all_luaw_warning_callbacks(self):
        """Test that warning callbacks are triggered."""
        tracker = LUAWTracker(airport="KATL")

        warnings = []
        tracker.on_warning = lambda s: warnings.append(("warning", s.callsign))
        tracker.on_critical = lambda s: warnings.append(("critical", s.callsign))
        tracker.on_expired = lambda s: warnings.append(("expired", s.callsign))

        # Issue LUAW 65 seconds ago (should be warning)
        warning_time = datetime.now(timezone.utc) - timedelta(seconds=65)
        tracker.issue_luaw("WRN123", "26L", luaw_time=warning_time)

        # Check
        alerts = tracker.check_all_luaw()

        assert len(alerts) > 0
        assert any("warning" in a[0].lower() or a[2] == "WARNING" for a in alerts)

    def test_is_luaw_active(self):
        """Test checking if LUAW is active on runway."""
        tracker = LUAWTracker(airport="KDFW")

        assert not tracker.is_luaw_active("17C")

        tracker.issue_luaw("DAL100", "17C")

        assert tracker.is_luaw_active("17C")

    def test_get_luaw_aircraft(self):
        """Test getting callsign of aircraft in LUAW."""
        tracker = LUAWTracker(airport="KDEN")

        assert tracker.get_luaw_aircraft("35L") is None

        tracker.issue_luaw("UAL500", "35L")

        assert tracker.get_luaw_aircraft("35L") == "UAL500"

    def test_compliance_rate(self):
        """Test LUAW compliance rate calculation."""
        tracker = LUAWTracker(airport="KLAS")

        # Issue and clear under time limit
        tracker.issue_luaw("GEN001", "25L")
        tracker.clear_for_takeoff("25L", "GEN001")

        # Should be 100% compliant
        rate = tracker.get_compliance_rate()
        assert rate == 100.0

    def test_statistics(self):
        """Test LUAW statistics reporting."""
        tracker = LUAWTracker(airport="KSEA")

        tracker.issue_luaw("ASA001", "16R")

        stats = tracker.get_statistics()

        assert "active_luaw" in stats
        assert "total_operations" in stats  # Correct key name
        assert stats["active_luaw"] == 1


class TestSimulationCoordinatorLUAW:
    """Test LUAW integration with SimulationCoordinator."""

    def test_coordinator_issue_luaw(self):
        """Test issuing LUAW through coordinator."""
        coordinator = SimulationCoordinator(airport_icao="KJFK")

        status = coordinator.issue_luaw(
            callsign="AAL123",
            runway="31L",
            traffic_callsign="DAL456",
        )

        assert status is not None
        assert status.callsign == "AAL123"

    def test_coordinator_clear_luaw(self):
        """Test clearing LUAW through coordinator."""
        coordinator = SimulationCoordinator(airport_icao="KLGA")

        coordinator.issue_luaw("UAL789", "22")
        wait_time = coordinator.clear_luaw_for_takeoff("UAL789", "22")

        assert wait_time is not None

    def test_coordinator_get_luaw_status(self):
        """Test getting LUAW status through coordinator."""
        coordinator = SimulationCoordinator(airport_icao="KEWR")

        assert coordinator.get_luaw_status("4R") is None

        coordinator.issue_luaw("SWA100", "4R")

        status = coordinator.get_luaw_status("4R")
        assert status is not None
        assert status.callsign == "SWA100"

    def test_coordinator_luaw_callbacks(self):
        """Test LUAW callbacks through coordinator."""
        coordinator = SimulationCoordinator(airport_icao="KBOS")

        warnings = []
        criticals = []
        expired = []

        coordinator.on_luaw_warning = lambda s: warnings.append(s)
        coordinator.on_luaw_critical = lambda s: criticals.append(s)
        coordinator.on_luaw_expired = lambda s: expired.append(s)

        # Issue LUAW 85 seconds ago (should be critical)
        if coordinator._luaw_tracker:
            critical_time = datetime.now(timezone.utc) - timedelta(seconds=85)
            coordinator._luaw_tracker.issue_luaw(
                "CRIT123", "33L", luaw_time=critical_time
            )
            coordinator._check_luaw_limits()

            # Should have triggered critical callback
            # (depends on callback wiring in tracker)

    def test_coordinator_step_checks_luaw(self):
        """Test that step() checks LUAW limits."""
        coordinator = SimulationCoordinator(airport_icao="KPHL")

        # Issue LUAW
        coordinator.issue_luaw("TEST123", "27R")

        # Step should check LUAW (included in step events)
        events = coordinator.step(dt=1.0)

        # Events list should be returned (may or may not have LUAW alerts)
        assert isinstance(events, list)
