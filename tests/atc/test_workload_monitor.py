"""
Tests for WorkloadMonitor.

Verifies that controller workload triggers appropriate flow management
actions per FAA Order 7210.3.
"""

import pytest
from unittest.mock import Mock, MagicMock, patch

from atcsim.agents.human_factors import WorkloadState
from atcsim.atc.workload_monitor import WorkloadMonitor, WorkloadThresholds
from atcsim.atc.tfm import MITRestriction, TFMReason


class TestWorkloadMonitorInit:
    """Test WorkloadMonitor initialization."""

    def test_default_initialization(self):
        """Test default initialization values."""
        monitor = WorkloadMonitor(
            controller_id="N90_APP",
            airport="KJFK",
        )

        assert monitor.controller_id == "N90_APP"
        assert monitor.airport == "KJFK"
        assert monitor.current_workload == WorkloadState.OPTIMAL
        assert monitor.normal_aar == 30
        assert monitor.current_aar == 30

    def test_custom_thresholds(self):
        """Test custom threshold configuration."""
        thresholds = WorkloadThresholds(
            high_aar_reduction=0.25,
            overload_aar_reduction=0.50,
            high_mit_spacing=12.0,
            overload_mit_spacing=18.0,
        )

        monitor = WorkloadMonitor(
            controller_id="N90_APP",
            airport="KJFK",
            thresholds=thresholds,
        )

        assert monitor.thresholds.high_aar_reduction == 0.25
        assert monitor.thresholds.overload_aar_reduction == 0.50


class TestWorkloadStateChanges:
    """Test workload state change handling."""

    @pytest.fixture
    def monitor(self):
        """Create a monitor with mocked dependencies."""
        monitor = WorkloadMonitor(
            controller_id="N90_APP",
            airport="KJFK",
            normal_aar=30,
        )
        monitor.flow_manager = Mock()
        monitor.arrival_sequencer = Mock()
        return monitor

    def test_optimal_to_high_issues_mit(self, monitor):
        """HIGH workload should issue MIT restrictions."""
        monitor.on_workload_change(
            WorkloadState.OPTIMAL,
            WorkloadState.HIGH,
        )

        assert monitor.current_workload == WorkloadState.HIGH
        # Should have called set_miles_in_trail
        assert monitor.flow_manager.set_miles_in_trail.called

    def test_optimal_to_high_reduces_aar(self, monitor):
        """HIGH workload should reduce AAR by 20%."""
        monitor.on_workload_change(
            WorkloadState.OPTIMAL,
            WorkloadState.HIGH,
        )

        # AAR should be reduced to 80% of 30 = 24
        assert monitor.current_aar == 24

    def test_high_to_overload_increases_restrictions(self, monitor):
        """OVERLOAD should increase MIT and reduce AAR further."""
        # First go to HIGH
        monitor.on_workload_change(
            WorkloadState.OPTIMAL,
            WorkloadState.HIGH,
        )

        # Then go to OVERLOAD
        monitor.on_workload_change(
            WorkloadState.HIGH,
            WorkloadState.OVERLOAD,
        )

        assert monitor.current_workload == WorkloadState.OVERLOAD
        # AAR should be reduced to 60% of 30 = 18
        assert monitor.current_aar == 18

    def test_overload_to_optimal_restores_normal(self, monitor):
        """Returning to OPTIMAL should restore normal AAR."""
        # Go to OVERLOAD
        monitor.on_workload_change(
            WorkloadState.OPTIMAL,
            WorkloadState.OVERLOAD,
        )

        # Return to OPTIMAL
        monitor.on_workload_change(
            WorkloadState.OVERLOAD,
            WorkloadState.OPTIMAL,
        )

        assert monitor.current_workload == WorkloadState.OPTIMAL
        assert monitor.current_aar == 30

    def test_callback_notification(self, monitor):
        """Flow action callback should be notified."""
        callback = Mock()
        monitor.register_flow_action_callback(callback)

        monitor.on_workload_change(
            WorkloadState.OPTIMAL,
            WorkloadState.HIGH,
        )

        callback.assert_called_once()
        action, details = callback.call_args[0]
        assert action == "HIGH_WORKLOAD"
        assert details["controller"] == "N90_APP"


class TestMITRestrictions:
    """Test MIT restriction handling."""

    @pytest.fixture
    def monitor(self):
        """Create a monitor with mocked flow manager."""
        monitor = WorkloadMonitor(
            controller_id="N90_APP",
            airport="KJFK",
        )
        monitor.flow_manager = Mock()
        return monitor

    def test_mit_issued_for_high_workload(self, monitor):
        """MIT should be issued at HIGH workload."""
        monitor.on_workload_change(
            WorkloadState.OPTIMAL,
            WorkloadState.HIGH,
        )

        # Should have issued MIT at standard fixes
        calls = monitor.flow_manager.set_miles_in_trail.call_args_list
        assert len(calls) > 0

        # Check MIT value (10nm for HIGH)
        for call in calls:
            fix, miles = call[0]
            assert miles == 10.0

    def test_mit_increased_for_overload(self, monitor):
        """MIT should increase at OVERLOAD."""
        monitor.on_workload_change(
            WorkloadState.OPTIMAL,
            WorkloadState.OVERLOAD,
        )

        calls = monitor.flow_manager.set_miles_in_trail.call_args_list
        assert len(calls) > 0

        # Check MIT value (15nm for OVERLOAD)
        for call in calls:
            fix, miles = call[0]
            assert miles == 15.0

    def test_mit_cancelled_on_relief(self, monitor):
        """MIT should be cancelled when workload returns to normal."""
        # Go to HIGH
        monitor.on_workload_change(
            WorkloadState.OPTIMAL,
            WorkloadState.HIGH,
        )

        # Return to OPTIMAL
        monitor.on_workload_change(
            WorkloadState.HIGH,
            WorkloadState.OPTIMAL,
        )

        # Should have called with 0 to cancel
        calls = monitor.flow_manager.set_miles_in_trail.call_args_list
        # Last calls should be cancellations (0.0)
        cancellation_calls = [c for c in calls if c[0][1] == 0.0]
        assert len(cancellation_calls) > 0


class TestArrivalFixes:
    """Test arrival fix configuration."""

    def test_jfk_arrival_fixes(self):
        """JFK should have correct arrival fixes."""
        monitor = WorkloadMonitor(
            controller_id="N90_APP",
            airport="KJFK",
        )

        fixes = monitor._get_arrival_fixes()
        assert "CAMRN" in fixes
        assert len(fixes) >= 2

    def test_lga_arrival_fixes(self):
        """LGA should have correct arrival fixes."""
        monitor = WorkloadMonitor(
            controller_id="N90_APP",
            airport="KLGA",
        )

        fixes = monitor._get_arrival_fixes()
        assert "KORRY" in fixes or "TNNIS" in fixes

    def test_primary_holding_fix(self):
        """Each airport should have a primary holding fix."""
        for airport in ["KJFK", "KLGA", "KEWR", "KTEB"]:
            monitor = WorkloadMonitor(
                controller_id="N90_APP",
                airport=airport,
            )
            fix = monitor._get_primary_holding_fix()
            assert fix is not None
            assert len(fix) >= 4


class TestNoFlowManagerHandling:
    """Test graceful handling when flow manager is not configured."""

    def test_no_crash_without_flow_manager(self):
        """Should not crash if flow_manager is None."""
        monitor = WorkloadMonitor(
            controller_id="N90_APP",
            airport="KJFK",
        )
        # flow_manager is None by default

        # Should not raise
        monitor.on_workload_change(
            WorkloadState.OPTIMAL,
            WorkloadState.HIGH,
        )

        assert monitor.current_workload == WorkloadState.HIGH

    def test_aar_still_tracked_without_flow_manager(self):
        """AAR should still be tracked internally."""
        monitor = WorkloadMonitor(
            controller_id="N90_APP",
            airport="KJFK",
        )

        monitor.on_workload_change(
            WorkloadState.OPTIMAL,
            WorkloadState.HIGH,
        )

        # AAR should still be calculated
        assert monitor.current_aar == 24  # 80% of 30


class TestStatusReporting:
    """Test status reporting."""

    def test_get_status(self):
        """get_status should return current state."""
        monitor = WorkloadMonitor(
            controller_id="N90_APP",
            airport="KJFK",
        )
        monitor.flow_manager = Mock()

        monitor.on_workload_change(
            WorkloadState.OPTIMAL,
            WorkloadState.HIGH,
        )

        status = monitor.get_status()

        assert status["controller_id"] == "N90_APP"
        assert status["airport"] == "KJFK"
        assert status["workload"] == "HIGH"
        assert status["normal_aar"] == 30
        assert status["current_aar"] == 24
        assert status["active_mit_count"] > 0
