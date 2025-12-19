"""
Tests for geometric conflict detection integration with controller agent.

Tests verify:
- Controller deliberate() uses ConflictState for priority discrimination
- Controller handle_conflict_alert() uses CPA geometry for maneuver selection
- Tau/RA status influences urgency determination
- SafetyAlert carries ConflictResult data
"""

import pytest
from unittest.mock import MagicMock, patch
from dataclasses import dataclass

from atcsim.atc.geometric_cd import (
    ConflictState,
    ConflictResult,
    CPAResult,
    TauResult,
)
from atcsim.atc.safety_alerts import (
    SafetyAlert,
    AlertType,
    AlertSeverity,
    AlertPosition,
)
from atcsim.agents.controller import (
    ControllerAgent,
    ControllerState,
)
from atcsim.agents.base import Percept, Percepts


# =============================================================================
# FIXTURES
# =============================================================================


@pytest.fixture
def controller():
    """Create a controller agent for testing."""
    return ControllerAgent(
        position_id="APP1",
        facility="N90",
    )


@pytest.fixture
def critical_conflict_result():
    """ConflictResult in CRITICAL state (NMAC zone)."""
    return ConflictResult(
        aircraft1="AAL100",
        aircraft2="UAL200",
        state=ConflictState.CRITICAL,
        cpa=CPAResult(
            time_to_cpa_sec=15.0,
            horizontal_miss_nm=0.3,
            vertical_miss_ft=200,
            horizontal_closure_kts=800,
            vertical_closure_fpm=2000,
        ),
        tau=TauResult(
            tau_horizontal_sec=12.0,
            tau_vertical_sec=10.0,
            slant_range_nm=0.5,
            sensitivity_level=6,
            ta_triggered=True,
            ra_triggered=True,
        ),
        required_lateral_nm=3.0,
        required_vertical_ft=1000,
    )


@pytest.fixture
def predicted_conflict_result():
    """ConflictResult in PREDICTED state (conflict in >2 min)."""
    return ConflictResult(
        aircraft1="AAL100",
        aircraft2="UAL200",
        state=ConflictState.PREDICTED,
        cpa=CPAResult(
            time_to_cpa_sec=180.0,
            horizontal_miss_nm=1.5,
            vertical_miss_ft=500,
            horizontal_closure_kts=400,
            vertical_closure_fpm=500,
        ),
        tau=TauResult(
            tau_horizontal_sec=180.0,
            tau_vertical_sec=200.0,
            slant_range_nm=5.0,
            sensitivity_level=5,
            ta_triggered=False,
            ra_triggered=False,
        ),
        required_lateral_nm=5.0,
        required_vertical_ft=1000,
    )


@pytest.fixture
def active_conflict_result():
    """ConflictResult in ACTIVE state (current loss of separation)."""
    return ConflictResult(
        aircraft1="AAL100",
        aircraft2="UAL200",
        state=ConflictState.ACTIVE,
        cpa=CPAResult(
            time_to_cpa_sec=30.0,
            horizontal_miss_nm=0.8,
            vertical_miss_ft=400,
            horizontal_closure_kts=600,
            vertical_closure_fpm=1500,
        ),
        tau=TauResult(
            tau_horizontal_sec=25.0,
            tau_vertical_sec=20.0,
            slant_range_nm=1.5,
            sensitivity_level=5,
            ta_triggered=True,
            ra_triggered=False,
        ),
        required_lateral_nm=3.0,
        required_vertical_ft=1000,
    )


def create_safety_alert(
    callsign: str = "AAL100",
    conflict_result: ConflictResult = None,
    tau_ra_triggered: bool = False,
    horizontal_distance_nm: float = 2.0,
    vertical_distance_ft: float = 500,
) -> SafetyAlert:
    """Create a SafetyAlert with optional conflict result."""
    alert = SafetyAlert(
        alert_type=AlertType.CA,
        severity=AlertSeverity.WARNING,
        callsign=callsign,
        aircraft_id="ac1",
        conflict_callsign="UAL200",
        conflict_aircraft_id="ac2",
        horizontal_distance_nm=horizontal_distance_nm,
        vertical_distance_ft=vertical_distance_ft,
        position=AlertPosition(
            latitude=40.0,
            longitude=-74.0,
            altitude_ft=10000,
            ground_speed_kts=400,
            track_degrees=90,
            vertical_rate_fpm=0,
        ),
        message="Conflict Alert",
        phraseology="TRAFFIC ALERT",
        recommended_action="TURN",
        conflict_result=conflict_result,
        tau_ra_triggered=tau_ra_triggered,
    )
    if conflict_result:
        alert.cpa_time_sec = conflict_result.cpa.time_to_cpa_sec
        alert.cpa_horizontal_nm = conflict_result.cpa.horizontal_miss_nm
        alert.cpa_vertical_ft = conflict_result.cpa.vertical_miss_ft
    return alert


# =============================================================================
# DELIBERATE PRIORITY TESTS
# =============================================================================


class TestDeliberatePriority:
    """Tests for ConflictState-based priority in deliberate()."""

    @pytest.mark.asyncio
    async def test_critical_gets_priority_12(self, controller, critical_conflict_result):
        """CRITICAL conflict should get priority 12."""
        alert = create_safety_alert(conflict_result=critical_conflict_result)

        percept = Percept(
            type="safety_alert",
            data={"alert": alert},
            timestamp=0.0,
        )
        percepts = Percepts([percept])

        action = await controller.deliberate(percepts)

        assert action is not None
        assert action.priority == 12

    @pytest.mark.asyncio
    async def test_predicted_gets_priority_8(self, controller, predicted_conflict_result):
        """PREDICTED conflict should get priority 8."""
        alert = create_safety_alert(conflict_result=predicted_conflict_result)

        percept = Percept(
            type="safety_alert",
            data={"alert": alert},
            timestamp=0.0,
        )
        percepts = Percepts([percept])

        action = await controller.deliberate(percepts)

        assert action is not None
        assert action.priority == 8

    @pytest.mark.asyncio
    async def test_active_gets_priority_11(self, controller, active_conflict_result):
        """ACTIVE conflict should get priority 11."""
        alert = create_safety_alert(conflict_result=active_conflict_result)

        percept = Percept(
            type="safety_alert",
            data={"alert": alert},
            timestamp=0.0,
        )
        percepts = Percepts([percept])

        action = await controller.deliberate(percepts)

        assert action is not None
        assert action.priority == 11

    @pytest.mark.asyncio
    async def test_no_conflict_result_gets_priority_10(self, controller):
        """Alert without conflict_result should get default priority 10."""
        alert = create_safety_alert(conflict_result=None)

        percept = Percept(
            type="safety_alert",
            data={"alert": alert},
            timestamp=0.0,
        )
        percepts = Percepts([percept])

        action = await controller.deliberate(percepts)

        assert action is not None
        assert action.priority == 10

    @pytest.mark.asyncio
    async def test_critical_prioritized_over_predicted(
        self, controller, critical_conflict_result, predicted_conflict_result
    ):
        """When both exist, CRITICAL priority (12) > PREDICTED priority (8)."""
        critical_alert = create_safety_alert(
            callsign="AAL100", conflict_result=critical_conflict_result
        )
        predicted_alert = create_safety_alert(
            callsign="UAL200", conflict_result=predicted_conflict_result
        )

        # Test CRITICAL alert
        percept_critical = Percept(
            type="safety_alert",
            data={"alert": critical_alert},
            timestamp=0.0,
        )
        action_critical = await controller.deliberate(Percepts([percept_critical]))

        # Test PREDICTED alert
        percept_predicted = Percept(
            type="safety_alert",
            data={"alert": predicted_alert},
            timestamp=0.0,
        )
        action_predicted = await controller.deliberate(Percepts([percept_predicted]))

        # CRITICAL should have higher priority
        assert action_critical.priority > action_predicted.priority
        assert action_critical.priority == 12
        assert action_predicted.priority == 8


# =============================================================================
# HANDLE_CONFLICT_ALERT GEOMETRY TESTS
# =============================================================================


class TestHandleConflictGeometry:
    """Tests for CPA geometry-based maneuver selection."""

    def test_horizontal_critical_selects_altitude(self, controller):
        """When horizontal miss < vertical miss (normalized), use ALTITUDE."""
        # horizontal_miss = 0.5nm, vertical_miss = 5000ft = 0.82nm
        # 0.5 < 0.82, so horizontal more critical -> ALTITUDE
        conflict_result = ConflictResult(
            aircraft1="AAL100",
            aircraft2="UAL200",
            state=ConflictState.ACTIVE,
            cpa=CPAResult(
                time_to_cpa_sec=60.0,
                horizontal_miss_nm=0.5,
                vertical_miss_ft=5000,  # ~0.82nm
                horizontal_closure_kts=500,
                vertical_closure_fpm=1000,
            ),
            tau=None,
            required_lateral_nm=3.0,
            required_vertical_ft=1000,
        )

        alert = create_safety_alert(conflict_result=conflict_result)
        clearance = controller.handle_conflict_alert(alert)

        assert clearance is not None
        from atcsim.entities.clearance import ClearanceType
        assert clearance.clearance_type == ClearanceType.CLIMB_MAINTAIN

    def test_vertical_critical_selects_turn(self, controller):
        """When vertical miss < horizontal miss (normalized), use TURN."""
        # horizontal_miss = 2.0nm, vertical_miss = 1000ft = 0.16nm
        # 2.0 > 0.16, so vertical OK -> TURN
        conflict_result = ConflictResult(
            aircraft1="AAL100",
            aircraft2="UAL200",
            state=ConflictState.ACTIVE,
            cpa=CPAResult(
                time_to_cpa_sec=60.0,
                horizontal_miss_nm=2.0,
                vertical_miss_ft=1000,  # ~0.16nm
                horizontal_closure_kts=500,
                vertical_closure_fpm=1000,
            ),
            tau=None,
            required_lateral_nm=3.0,
            required_vertical_ft=1000,
        )

        alert = create_safety_alert(conflict_result=conflict_result)
        clearance = controller.handle_conflict_alert(alert)

        assert clearance is not None
        from atcsim.entities.clearance import ClearanceType
        assert clearance.clearance_type == ClearanceType.TURN

    def test_fallback_uses_horizontal_distance(self, controller):
        """Without conflict_result, fallback to horizontal_distance_nm."""
        # horizontal_distance < 3.0 -> TURN
        alert = create_safety_alert(
            conflict_result=None,
            horizontal_distance_nm=2.5,
        )
        clearance = controller.handle_conflict_alert(alert)

        assert clearance is not None
        from atcsim.entities.clearance import ClearanceType
        assert clearance.clearance_type == ClearanceType.TURN

    def test_fallback_altitude_for_far_horizontal(self, controller):
        """Without conflict_result, horizontal >= 3.0 -> ALTITUDE."""
        alert = create_safety_alert(
            conflict_result=None,
            horizontal_distance_nm=4.0,
        )
        clearance = controller.handle_conflict_alert(alert)

        assert clearance is not None
        from atcsim.entities.clearance import ClearanceType
        assert clearance.clearance_type == ClearanceType.CLIMB_MAINTAIN


# =============================================================================
# URGENCY TESTS
# =============================================================================


class TestUrgencyDetermination:
    """Tests for tau-based urgency determination."""

    def test_ra_triggered_sets_immediate(self, controller, critical_conflict_result):
        """When tau.ra_triggered is True, urgency is IMMEDIATE."""
        alert = create_safety_alert(
            conflict_result=critical_conflict_result,
            tau_ra_triggered=True,
        )

        # Use mock to capture the logged urgency
        with patch('atcsim.agents.controller.conflict.logger') as mock_logger:
            controller.handle_conflict_alert(alert)

            # Check that IMMEDIATE was logged
            call_args = str(mock_logger.info.call_args)
            assert "IMMEDIATE" in call_args

    def test_short_cpa_sets_expedite(self, controller):
        """When CPA < 60 seconds (and no RA), urgency is EXPEDITE."""
        conflict_result = ConflictResult(
            aircraft1="AAL100",
            aircraft2="UAL200",
            state=ConflictState.IMMINENT,
            cpa=CPAResult(
                time_to_cpa_sec=45.0,  # < 60s
                horizontal_miss_nm=1.0,
                vertical_miss_ft=500,
                horizontal_closure_kts=500,
                vertical_closure_fpm=1000,
            ),
            tau=TauResult(
                tau_horizontal_sec=50.0,
                tau_vertical_sec=45.0,
                slant_range_nm=2.0,
                sensitivity_level=5,
                ta_triggered=True,
                ra_triggered=False,  # No RA
            ),
            required_lateral_nm=3.0,
            required_vertical_ft=1000,
        )

        alert = create_safety_alert(
            conflict_result=conflict_result,
            tau_ra_triggered=False,
        )

        with patch('atcsim.agents.controller.conflict.logger') as mock_logger:
            controller.handle_conflict_alert(alert)

            call_args = str(mock_logger.info.call_args)
            assert "EXPEDITE" in call_args

    def test_normal_urgency_for_distant_conflict(self, controller, predicted_conflict_result):
        """When CPA > 60 seconds and no RA, urgency is NORMAL."""
        alert = create_safety_alert(
            conflict_result=predicted_conflict_result,
            tau_ra_triggered=False,
        )

        with patch('atcsim.agents.controller.conflict.logger') as mock_logger:
            controller.handle_conflict_alert(alert)

            call_args = str(mock_logger.info.call_args)
            assert "NORMAL" in call_args


# =============================================================================
# SAFETY ALERT DATA TESTS
# =============================================================================


class TestSafetyAlertData:
    """Tests for SafetyAlert carrying ConflictResult data."""

    def test_alert_carries_conflict_result(self, critical_conflict_result):
        """SafetyAlert should carry the ConflictResult object."""
        alert = create_safety_alert(conflict_result=critical_conflict_result)

        assert alert.conflict_result is not None
        assert alert.conflict_result.state == ConflictState.CRITICAL
        assert alert.conflict_result.cpa is not None
        assert alert.conflict_result.tau is not None

    def test_alert_carries_cpa_data(self, critical_conflict_result):
        """SafetyAlert should carry CPA convenience fields."""
        alert = create_safety_alert(conflict_result=critical_conflict_result)

        assert alert.cpa_time_sec == 15.0
        assert alert.cpa_horizontal_nm == 0.3
        assert alert.cpa_vertical_ft == 200

    def test_alert_carries_tau_ra_triggered(self, critical_conflict_result):
        """SafetyAlert should carry tau_ra_triggered flag."""
        alert = create_safety_alert(
            conflict_result=critical_conflict_result,
            tau_ra_triggered=True,
        )

        assert alert.tau_ra_triggered is True

    def test_alert_without_conflict_result(self):
        """SafetyAlert without conflict_result should have None fields."""
        alert = create_safety_alert(conflict_result=None)

        assert alert.conflict_result is None
        assert alert.cpa_time_sec is None
        assert alert.cpa_horizontal_nm is None
        assert alert.tau_ra_triggered is False


# =============================================================================
# INTEGRATION TESTS
# =============================================================================


class TestControllerCDIntegration:
    """Integration tests for controller CD-aware behavior."""

    @pytest.mark.asyncio
    async def test_full_flow_critical_conflict(self, controller, critical_conflict_result):
        """Full flow: CRITICAL conflict -> priority 12 -> IMMEDIATE response."""
        alert = create_safety_alert(
            conflict_result=critical_conflict_result,
            tau_ra_triggered=True,
        )

        # Step 1: Deliberate
        percept = Percept(
            type="safety_alert",
            data={"alert": alert},
            timestamp=0.0,
        )
        action = await controller.deliberate(Percepts([percept]))

        assert action.priority == 12  # CRITICAL priority

        # Step 2: Handle conflict
        clearance = controller.handle_conflict_alert(alert)

        assert clearance is not None
        # Verify controller entered and exited CONFLICT_RESOLUTION state
        assert controller.state == ControllerState.MONITORING

    @pytest.mark.asyncio
    async def test_full_flow_predicted_conflict(self, controller, predicted_conflict_result):
        """Full flow: PREDICTED conflict -> priority 8 -> NORMAL response."""
        alert = create_safety_alert(
            conflict_result=predicted_conflict_result,
            tau_ra_triggered=False,
        )

        # Step 1: Deliberate
        percept = Percept(
            type="safety_alert",
            data={"alert": alert},
            timestamp=0.0,
        )
        action = await controller.deliberate(Percepts([percept]))

        assert action.priority == 8  # PREDICTED priority

        # Step 2: Handle conflict
        with patch('atcsim.agents.controller.conflict.logger') as mock_logger:
            clearance = controller.handle_conflict_alert(alert)

            assert clearance is not None
            call_args = str(mock_logger.info.call_args)
            assert "NORMAL" in call_args
