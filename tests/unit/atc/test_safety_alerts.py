"""
Unit tests for safety alert systems.

Tests MSAW, Conflict Alert, and TCAS alert generation,
lifecycle management, and TCAS RA non-interference rules.
"""

from datetime import datetime, timedelta, timezone
from dataclasses import dataclass, field
from typing import Optional
import pytest

from atcsim.atc.safety_alerts import (
    AlertType,
    AlertSeverity,
    AlertStatus,
    AlertPosition,
    SafetyAlert,
    SafetyAlertManager,
    create_safety_alert_manager,
    generate_msaw_phraseology,
    generate_ca_phraseology,
    generate_tcas_acknowledgment,
)


# =============================================================================
# Test Fixtures
# =============================================================================


@dataclass
class MockVelocity:
    """Mock velocity for testing."""

    ground_speed: float = 250.0
    track: float = 90.0
    vertical_speed: float = 0.0


@dataclass
class MockPosition:
    """Mock position for testing."""

    latitude: float = 40.6413
    longitude: float = -73.7781
    altitude_msl: float = 10000.0


@dataclass
class MockState:
    """Mock aircraft state for testing."""

    position: MockPosition = field(default_factory=MockPosition)
    velocity: MockVelocity = field(default_factory=MockVelocity)


@dataclass
class MockAircraft:
    """Mock aircraft for testing."""

    id: str = "AC001"
    callsign: str = "AAL123"
    state: MockState = field(default_factory=MockState)


@pytest.fixture
def alert_manager():
    """Create a fresh SafetyAlertManager for testing."""
    return create_safety_alert_manager(facility_id="KJFK_APP")


@pytest.fixture
def aircraft1():
    """Create first mock aircraft."""
    return MockAircraft(
        id="AC001",
        callsign="AAL123",
        state=MockState(
            position=MockPosition(latitude=40.6413, longitude=-73.7781, altitude_msl=10000.0),
            velocity=MockVelocity(ground_speed=250.0, track=90.0, vertical_speed=0.0),
        ),
    )


@pytest.fixture
def aircraft2():
    """Create second mock aircraft."""
    return MockAircraft(
        id="AC002",
        callsign="UAL456",
        state=MockState(
            position=MockPosition(latitude=40.6500, longitude=-73.7700, altitude_msl=10500.0),
            velocity=MockVelocity(ground_speed=260.0, track=270.0, vertical_speed=-500.0),
        ),
    )


@pytest.fixture
def low_aircraft():
    """Create aircraft at low altitude for MSAW testing."""
    return MockAircraft(
        id="AC003",
        callsign="DAL789",
        state=MockState(
            position=MockPosition(latitude=40.6413, longitude=-73.7781, altitude_msl=1500.0),
            velocity=MockVelocity(ground_speed=180.0, track=180.0, vertical_speed=-500.0),
        ),
    )


# =============================================================================
# Test MSAW Generation
# =============================================================================


class TestMSAWGeneration:
    """Tests for Minimum Safe Altitude Warning generation."""

    def test_generate_msaw_basic(self, alert_manager, low_aircraft):
        """Test basic MSAW generation."""
        alert = alert_manager.generate_msaw(
            aircraft=low_aircraft,
            terrain_elevation_ft=1200,
            minimum_safe_altitude_ft=2000,
        )

        assert alert is not None
        assert alert.alert_type == AlertType.MSAW
        assert alert.callsign == "DAL789"
        assert alert.terrain_elevation_ft == 1200
        assert alert.minimum_safe_altitude_ft == 2000
        assert alert.is_active
        assert "LOW ALTITUDE" in alert.phraseology

    def test_msaw_severity_critical(self, alert_manager, low_aircraft):
        """Test MSAW critical severity when very close to terrain."""
        low_aircraft.state.position.altitude_msl = 1250.0  # Only 50ft above terrain

        alert = alert_manager.generate_msaw(
            aircraft=low_aircraft,
            terrain_elevation_ft=1200,
            minimum_safe_altitude_ft=2000,
        )

        assert alert.severity == AlertSeverity.CRITICAL

    def test_msaw_severity_warning(self, alert_manager, low_aircraft):
        """Test MSAW warning severity when moderately close."""
        low_aircraft.state.position.altitude_msl = 1350.0  # 150ft above terrain

        alert = alert_manager.generate_msaw(
            aircraft=low_aircraft,
            terrain_elevation_ft=1200,
            minimum_safe_altitude_ft=2000,
        )

        assert alert.severity == AlertSeverity.WARNING

    def test_msaw_severity_caution(self, alert_manager, low_aircraft):
        """Test MSAW caution severity when further from terrain."""
        low_aircraft.state.position.altitude_msl = 1600.0  # 400ft above terrain

        alert = alert_manager.generate_msaw(
            aircraft=low_aircraft,
            terrain_elevation_ft=1200,
            minimum_safe_altitude_ft=2000,
        )

        assert alert.severity == AlertSeverity.CAUTION

    def test_msaw_position_tracking(self, alert_manager, low_aircraft):
        """Test that MSAW alert captures aircraft position."""
        alert = alert_manager.generate_msaw(
            aircraft=low_aircraft,
            terrain_elevation_ft=1200,
            minimum_safe_altitude_ft=2000,
        )

        assert alert.position.latitude == low_aircraft.state.position.latitude
        assert alert.position.longitude == low_aircraft.state.position.longitude
        assert alert.position.altitude_ft == int(low_aircraft.state.position.altitude_msl)
        assert alert.position.ground_speed_kts == low_aircraft.state.velocity.ground_speed

    def test_msaw_recommended_action(self, alert_manager, low_aircraft):
        """Test MSAW recommended action is climb."""
        alert = alert_manager.generate_msaw(
            aircraft=low_aircraft,
            terrain_elevation_ft=1200,
            minimum_safe_altitude_ft=2000,
        )

        assert "CLIMB" in alert.recommended_action.upper()


# =============================================================================
# Test Conflict Alert Generation
# =============================================================================


class TestConflictAlertGeneration:
    """Tests for Conflict Alert generation."""

    def test_generate_conflict_alert_basic(self, alert_manager, aircraft1, aircraft2):
        """Test basic conflict alert generation."""
        alert = alert_manager.generate_conflict_alert(
            aircraft1=aircraft1,
            aircraft2=aircraft2,
            horizontal_distance_nm=4.0,
            vertical_distance_ft=500.0,
            time_to_conflict_seconds=90.0,
        )

        assert alert is not None
        assert alert.alert_type in (AlertType.CA, AlertType.CA_LOSS_SEP)
        assert alert.callsign == "AAL123"
        assert alert.conflict_callsign == "UAL456"
        assert alert.horizontal_distance_nm == 4.0
        assert alert.vertical_distance_ft == 500.0
        assert alert.time_to_conflict_seconds == 90.0

    def test_conflict_alert_critical_severity(self, alert_manager, aircraft1, aircraft2):
        """Test critical severity for imminent conflicts."""
        alert = alert_manager.generate_conflict_alert(
            aircraft1=aircraft1,
            aircraft2=aircraft2,
            horizontal_distance_nm=1.5,  # Less than 2nm
            vertical_distance_ft=300.0,
            time_to_conflict_seconds=20.0,  # Less than 30 seconds
        )

        assert alert.severity == AlertSeverity.CRITICAL
        assert alert.alert_type == AlertType.CA_LOSS_SEP

    def test_conflict_alert_warning_severity(self, alert_manager, aircraft1, aircraft2):
        """Test warning severity for approaching conflicts."""
        alert = alert_manager.generate_conflict_alert(
            aircraft1=aircraft1,
            aircraft2=aircraft2,
            horizontal_distance_nm=3.0,
            vertical_distance_ft=500.0,
            time_to_conflict_seconds=45.0,  # Between 30-60 seconds
        )

        assert alert.severity == AlertSeverity.WARNING
        assert alert.alert_type == AlertType.CA

    def test_conflict_alert_caution_severity(self, alert_manager, aircraft1, aircraft2):
        """Test caution severity for distant conflicts."""
        alert = alert_manager.generate_conflict_alert(
            aircraft1=aircraft1,
            aircraft2=aircraft2,
            horizontal_distance_nm=4.5,
            vertical_distance_ft=800.0,
            time_to_conflict_seconds=90.0,  # More than 60 seconds
        )

        assert alert.severity == AlertSeverity.CAUTION
        assert alert.alert_type == AlertType.CA

    def test_conflict_alert_recommended_action_higher_climbs(
        self, alert_manager, aircraft1, aircraft2
    ):
        """Test that higher aircraft is told to climb."""
        # Make aircraft1 higher
        aircraft1.state.position.altitude_msl = 11000.0
        aircraft2.state.position.altitude_msl = 10000.0

        alert = alert_manager.generate_conflict_alert(
            aircraft1=aircraft1,
            aircraft2=aircraft2,
            horizontal_distance_nm=3.0,
            vertical_distance_ft=1000.0,
            time_to_conflict_seconds=60.0,
        )

        # Higher aircraft (aircraft1) should climb
        assert "CLIMB" in alert.recommended_action.upper()

    def test_conflict_alert_phraseology_format(self, alert_manager, aircraft1, aircraft2):
        """Test conflict alert phraseology format."""
        alert = alert_manager.generate_conflict_alert(
            aircraft1=aircraft1,
            aircraft2=aircraft2,
            horizontal_distance_nm=3.0,
            vertical_distance_ft=500.0,
            time_to_conflict_seconds=60.0,
        )

        assert "TRAFFIC ALERT" in alert.phraseology
        assert aircraft1.callsign in alert.phraseology
        assert "IMMEDIATELY" in alert.phraseology


# =============================================================================
# Test TCAS Alert Generation
# =============================================================================


class TestTCASAlertGeneration:
    """Tests for TCAS alert generation."""

    def test_generate_tcas_ta(self, alert_manager, aircraft1):
        """Test TCAS Traffic Advisory generation."""
        alert = alert_manager.generate_tcas_alert(
            aircraft=aircraft1,
            intruder_callsign="UAL456",
            is_ra=False,
        )

        assert alert.alert_type == AlertType.TCAS_TA
        assert alert.severity == AlertSeverity.WARNING
        assert alert.callsign == "AAL123"
        assert alert.conflict_callsign == "UAL456"
        assert "TRAFFIC ALERT" in alert.phraseology

    def test_generate_tcas_ra_climb(self, alert_manager, aircraft1):
        """Test TCAS Resolution Advisory - Climb."""
        alert = alert_manager.generate_tcas_alert(
            aircraft=aircraft1,
            intruder_callsign="UAL456",
            is_ra=True,
            sense="CLIMB",
        )

        assert alert.alert_type == AlertType.TCAS_RA
        assert alert.severity == AlertSeverity.CRITICAL
        assert "TCAS RA" in alert.phraseology
        assert "CLIMB" in alert.phraseology

    def test_generate_tcas_ra_descend(self, alert_manager, aircraft1):
        """Test TCAS Resolution Advisory - Descend."""
        alert = alert_manager.generate_tcas_alert(
            aircraft=aircraft1,
            intruder_callsign="UAL456",
            is_ra=True,
            sense="DESCEND",
        )

        assert alert.alert_type == AlertType.TCAS_RA
        assert "DESCEND" in alert.phraseology

    def test_tcas_ra_recommended_action(self, alert_manager, aircraft1):
        """Test TCAS RA recommended action is non-interference."""
        alert = alert_manager.generate_tcas_alert(
            aircraft=aircraft1,
            intruder_callsign="UAL456",
            is_ra=True,
            sense="CLIMB",
        )

        assert "DO NOT INTERFERE" in alert.recommended_action.upper()

    def test_tcas_ta_recommended_action(self, alert_manager, aircraft1):
        """Test TCAS TA recommended action is monitor."""
        alert = alert_manager.generate_tcas_alert(
            aircraft=aircraft1,
            intruder_callsign="UAL456",
            is_ra=False,
        )

        assert "MONITOR" in alert.recommended_action.upper()


# =============================================================================
# Test TCAS RA Non-Interference Rule
# =============================================================================


class TestTCASRANonInterference:
    """Tests for TCAS RA non-interference rule per 7110.65."""

    def test_has_active_tcas_ra(self, alert_manager, aircraft1):
        """Test detecting active TCAS RA."""
        # Initially no TCAS RA
        assert not alert_manager.has_active_tcas_ra("AAL123")

        # Generate TCAS RA
        alert_manager.generate_tcas_alert(
            aircraft=aircraft1,
            intruder_callsign="UAL456",
            is_ra=True,
            sense="CLIMB",
        )

        # Now should have active TCAS RA
        assert alert_manager.has_active_tcas_ra("AAL123")

    def test_tcas_ra_activation_time_recorded(self, alert_manager, aircraft1):
        """Test that TCAS RA activation time is recorded."""
        before = datetime.now(timezone.utc)

        alert_manager.generate_tcas_alert(
            aircraft=aircraft1,
            intruder_callsign="UAL456",
            is_ra=True,
            sense="CLIMB",
        )

        after = datetime.now(timezone.utc)
        activation_time = alert_manager.get_tcas_ra_activation_time("AAL123")

        assert activation_time is not None
        assert before <= activation_time <= after

    def test_tcas_ra_non_interference_command_before_ra(self, alert_manager, aircraft1):
        """Test command issued before TCAS RA is OK."""
        command_time = datetime.now(timezone.utc)

        # Wait a tiny bit, then generate TCAS RA
        alert_manager.generate_tcas_alert(
            aircraft=aircraft1,
            intruder_callsign="UAL456",
            is_ra=True,
            sense="CLIMB",
        )

        # Pretend command was issued slightly before
        early_command_time = command_time - timedelta(seconds=1)
        assert alert_manager.check_tcas_ra_non_interference("AAL123", early_command_time)

    def test_tcas_ra_non_interference_command_after_ra(self, alert_manager, aircraft1):
        """Test command issued after TCAS RA is violation."""
        # Generate TCAS RA
        alert_manager.generate_tcas_alert(
            aircraft=aircraft1,
            intruder_callsign="UAL456",
            is_ra=True,
            sense="CLIMB",
        )

        # Try to issue command after RA
        command_time = datetime.now(timezone.utc) + timedelta(seconds=1)
        assert not alert_manager.check_tcas_ra_non_interference("AAL123", command_time)

    def test_tcas_ra_non_interference_no_ra_is_ok(self, alert_manager):
        """Test command when no TCAS RA is always OK."""
        command_time = datetime.now(timezone.utc)
        assert alert_manager.check_tcas_ra_non_interference("AAL123", command_time)

    def test_clear_tcas_ra(self, alert_manager, aircraft1):
        """Test clearing TCAS RA tracking."""
        # Generate TCAS RA
        alert_manager.generate_tcas_alert(
            aircraft=aircraft1,
            intruder_callsign="UAL456",
            is_ra=True,
            sense="CLIMB",
        )

        assert alert_manager.has_active_tcas_ra("AAL123")

        # Clear the RA
        alert_manager.clear_tcas_ra("AAL123")

        # Activation time should be cleared
        assert alert_manager.get_tcas_ra_activation_time("AAL123") is None


# =============================================================================
# Test Alert Lifecycle
# =============================================================================


class TestAlertLifecycle:
    """Tests for alert lifecycle management."""

    def test_acknowledge_alert(self, alert_manager, low_aircraft):
        """Test acknowledging an alert."""
        alert = alert_manager.generate_msaw(
            aircraft=low_aircraft,
            terrain_elevation_ft=1200,
            minimum_safe_altitude_ft=2000,
        )

        assert alert.is_active
        assert not alert.is_acknowledged

        # Acknowledge
        result = alert_manager.acknowledge_alert(alert.id, controller="APP_E")

        assert result is True
        assert alert.is_acknowledged
        assert alert.status == AlertStatus.ACKNOWLEDGED
        assert alert.acknowledged_by == "APP_E"
        assert alert.acknowledged_at is not None

    def test_resolve_alert(self, alert_manager, low_aircraft):
        """Test resolving an alert."""
        alert = alert_manager.generate_msaw(
            aircraft=low_aircraft,
            terrain_elevation_ft=1200,
            minimum_safe_altitude_ft=2000,
        )

        # Resolve
        result = alert_manager.resolve_alert(alert.id, notes="Aircraft climbed to safe altitude")

        assert result is True
        assert alert.status == AlertStatus.RESOLVED
        assert "climbed" in alert.resolution_notes

        # Should be removed from active alerts
        assert len(alert_manager.get_active_alerts("DAL789")) == 0

    def test_escalate_alert(self, alert_manager, low_aircraft):
        """Test alert escalation."""
        alert = alert_manager.generate_msaw(
            aircraft=low_aircraft,
            terrain_elevation_ft=1200,
            minimum_safe_altitude_ft=2000,
        )

        # Manually escalate
        alert.escalate()

        assert alert.status == AlertStatus.ESCALATED

    def test_mark_false_alarm(self, alert_manager, low_aircraft):
        """Test marking alert as false alarm."""
        alert = alert_manager.generate_msaw(
            aircraft=low_aircraft,
            terrain_elevation_ft=1200,
            minimum_safe_altitude_ft=2000,
        )

        alert.mark_false_alarm("Incorrect terrain data")

        assert alert.status == AlertStatus.FALSE_ALARM
        assert "FALSE ALARM" in alert.resolution_notes
        assert "terrain" in alert.resolution_notes

    def test_alert_needs_escalation(self, alert_manager, low_aircraft):
        """Test escalation time checking."""
        # Create alert with short escalation time
        alert = SafetyAlert(
            alert_type=AlertType.MSAW,
            severity=AlertSeverity.WARNING,
            callsign="DAL789",
            escalation_time=datetime.now(timezone.utc) - timedelta(seconds=1),  # Already past
        )

        assert alert.needs_escalation

    def test_alert_no_escalation_when_acknowledged(self, alert_manager, low_aircraft):
        """Test no escalation needed when acknowledged."""
        alert = alert_manager.generate_msaw(
            aircraft=low_aircraft,
            terrain_elevation_ft=1200,
            minimum_safe_altitude_ft=2000,
        )

        alert.acknowledge(controller="APP_E")

        assert not alert.needs_escalation

    def test_check_escalations(self, alert_manager, low_aircraft):
        """Test bulk escalation check."""
        # Create alert with past escalation time
        alert = SafetyAlert(
            alert_type=AlertType.MSAW,
            severity=AlertSeverity.WARNING,
            callsign="DAL789",
            escalation_time=datetime.now(timezone.utc) - timedelta(seconds=1),
        )

        alert_manager.active_alerts["DAL789"] = [alert]

        escalated = alert_manager.check_escalations()

        assert len(escalated) == 1
        assert alert.status == AlertStatus.ESCALATED

    def test_recurring_alert_increment(self, alert_manager, low_aircraft):
        """Test recurring alert count increment."""
        # Generate first alert
        alert1 = alert_manager.generate_msaw(
            aircraft=low_aircraft,
            terrain_elevation_ft=1200,
            minimum_safe_altitude_ft=2000,
        )

        initial_count = alert1.alert_count
        assert not alert1.is_recurring

        # Generate same alert again - should increment existing
        alert2 = alert_manager.generate_msaw(
            aircraft=low_aircraft,
            terrain_elevation_ft=1200,
            minimum_safe_altitude_ft=2000,
        )

        # The first alert should be updated
        assert alert1.alert_count == initial_count + 1
        assert alert1.is_recurring


# =============================================================================
# Test Alert Manager Operations
# =============================================================================


class TestAlertManagerOperations:
    """Tests for SafetyAlertManager operations."""

    def test_get_active_alerts(self, alert_manager, low_aircraft, aircraft1):
        """Test getting active alerts for specific aircraft."""
        # Generate alerts for different aircraft
        alert_manager.generate_msaw(
            aircraft=low_aircraft,
            terrain_elevation_ft=1200,
            minimum_safe_altitude_ft=2000,
        )
        alert_manager.generate_tcas_alert(
            aircraft=aircraft1,
            intruder_callsign="UAL456",
            is_ra=False,
        )

        # Get alerts for specific aircraft
        dal_alerts = alert_manager.get_active_alerts("DAL789")
        aal_alerts = alert_manager.get_active_alerts("AAL123")

        assert len(dal_alerts) == 1
        assert len(aal_alerts) == 1
        assert dal_alerts[0].alert_type == AlertType.MSAW
        assert aal_alerts[0].alert_type == AlertType.TCAS_TA

    def test_get_all_active_alerts(self, alert_manager, low_aircraft, aircraft1):
        """Test getting all active alerts."""
        alert_manager.generate_msaw(
            aircraft=low_aircraft,
            terrain_elevation_ft=1200,
            minimum_safe_altitude_ft=2000,
        )
        alert_manager.generate_tcas_alert(
            aircraft=aircraft1,
            intruder_callsign="UAL456",
            is_ra=False,
        )

        all_alerts = alert_manager.get_all_active_alerts()

        assert len(all_alerts) == 2

    def test_get_critical_alerts(self, alert_manager, low_aircraft, aircraft1):
        """Test getting only critical alerts."""
        # Generate caution MSAW
        low_aircraft.state.position.altitude_msl = 1600.0
        alert_manager.generate_msaw(
            aircraft=low_aircraft,
            terrain_elevation_ft=1200,
            minimum_safe_altitude_ft=2000,
        )

        # Generate critical TCAS RA
        alert_manager.generate_tcas_alert(
            aircraft=aircraft1,
            intruder_callsign="UAL456",
            is_ra=True,
            sense="CLIMB",
        )

        critical = alert_manager.get_critical_alerts()

        assert len(critical) == 1
        assert critical[0].severity == AlertSeverity.CRITICAL

    def test_clear_alerts_for_aircraft(self, alert_manager, low_aircraft):
        """Test clearing all alerts for an aircraft."""
        # Generate multiple alerts
        alert_manager.generate_msaw(
            aircraft=low_aircraft,
            terrain_elevation_ft=1200,
            minimum_safe_altitude_ft=2000,
        )

        assert len(alert_manager.get_active_alerts("DAL789")) == 1

        # Clear alerts
        count = alert_manager.clear_alerts_for_aircraft("DAL789")

        assert count == 1
        assert len(alert_manager.get_active_alerts("DAL789")) == 0

    def test_statistics(self, alert_manager, low_aircraft, aircraft1):
        """Test alert statistics."""
        # Generate various alerts
        alert_manager.generate_msaw(
            aircraft=low_aircraft,
            terrain_elevation_ft=1200,
            minimum_safe_altitude_ft=2000,
        )
        alert_manager.generate_tcas_alert(
            aircraft=aircraft1,
            intruder_callsign="UAL456",
            is_ra=True,
            sense="CLIMB",
        )

        stats = alert_manager.get_statistics()

        assert stats["total_alerts"] == 2
        assert stats["active_count"] == 2
        assert stats["msaw_count"] == 1
        assert stats["by_severity"]["CRITICAL"] >= 1


# =============================================================================
# Test Callback Registration
# =============================================================================


class TestAlertCallbacks:
    """Tests for alert callback registration."""

    def test_on_alert_generated_callback(self, alert_manager, low_aircraft):
        """Test callback is called when alert generated."""
        callback_alerts = []

        def on_generated(alert):
            callback_alerts.append(alert)

        alert_manager.on_alert_generated(on_generated)

        alert_manager.generate_msaw(
            aircraft=low_aircraft,
            terrain_elevation_ft=1200,
            minimum_safe_altitude_ft=2000,
        )

        assert len(callback_alerts) == 1

    def test_on_alert_acknowledged_callback(self, alert_manager, low_aircraft):
        """Test callback is called when alert acknowledged."""
        callback_alerts = []

        def on_acked(alert):
            callback_alerts.append(alert)

        alert_manager.on_alert_acknowledged(on_acked)

        alert = alert_manager.generate_msaw(
            aircraft=low_aircraft,
            terrain_elevation_ft=1200,
            minimum_safe_altitude_ft=2000,
        )
        alert_manager.acknowledge_alert(alert.id, controller="APP_E")

        assert len(callback_alerts) == 1

    def test_on_alert_escalated_callback(self, alert_manager, low_aircraft):
        """Test callback is called when alert escalated."""
        callback_alerts = []

        def on_escalated(alert):
            callback_alerts.append(alert)

        alert_manager.on_alert_escalated(on_escalated)

        # Create alert with past escalation time
        alert = SafetyAlert(
            alert_type=AlertType.MSAW,
            severity=AlertSeverity.WARNING,
            callsign="DAL789",
            escalation_time=datetime.now(timezone.utc) - timedelta(seconds=1),
        )
        alert_manager.active_alerts["DAL789"] = [alert]

        alert_manager.check_escalations()

        assert len(callback_alerts) == 1


# =============================================================================
# Test Phraseology Generation
# =============================================================================


class TestPhraseologyGeneration:
    """Tests for standard ATC phraseology generation."""

    def test_generate_msaw_phraseology(self):
        """Test MSAW phraseology format."""
        phraseology = generate_msaw_phraseology("AAL123")

        assert "AAL123" in phraseology
        assert "LOW ALTITUDE ALERT" in phraseology
        assert "CHECK YOUR ALTITUDE" in phraseology

    def test_generate_ca_phraseology_basic(self):
        """Test basic CA phraseology."""
        phraseology = generate_ca_phraseology("AAL123", action="TURN")

        assert "TRAFFIC ALERT" in phraseology
        assert "AAL123" in phraseology
        assert "TURN" in phraseology
        assert "IMMEDIATELY" in phraseology

    def test_generate_ca_phraseology_with_heading(self):
        """Test CA phraseology with heading."""
        phraseology = generate_ca_phraseology("AAL123", action="TURN", heading=270)

        assert "HEADING 270" in phraseology

    def test_generate_tcas_acknowledgment(self):
        """Test TCAS RA acknowledgment phraseology."""
        phraseology = generate_tcas_acknowledgment("AAL123", "CLIMB")

        assert "AAL123" in phraseology
        assert "ROGER" in phraseology
        assert "TCAS" in phraseology
        assert "CLIMB" in phraseology


# =============================================================================
# Test SafetyAlert Properties
# =============================================================================


class TestSafetyAlertProperties:
    """Tests for SafetyAlert property methods."""

    def test_is_traffic_alert(self):
        """Test is_traffic_alert property."""
        tcas_ta = SafetyAlert(alert_type=AlertType.TCAS_TA)
        tcas_ra = SafetyAlert(alert_type=AlertType.TCAS_RA)
        ca = SafetyAlert(alert_type=AlertType.CA)
        ca_loss = SafetyAlert(alert_type=AlertType.CA_LOSS_SEP)
        msaw = SafetyAlert(alert_type=AlertType.MSAW)

        assert tcas_ta.is_traffic_alert
        assert tcas_ra.is_traffic_alert
        assert ca.is_traffic_alert
        assert ca_loss.is_traffic_alert
        assert not msaw.is_traffic_alert

    def test_is_terrain_alert(self):
        """Test is_terrain_alert property."""
        msaw = SafetyAlert(alert_type=AlertType.MSAW)
        msaw_terrain = SafetyAlert(alert_type=AlertType.MSAW_TERRAIN)
        msaw_obstacle = SafetyAlert(alert_type=AlertType.MSAW_OBSTACLE)
        tcas = SafetyAlert(alert_type=AlertType.TCAS_TA)

        assert msaw.is_terrain_alert
        assert msaw_terrain.is_terrain_alert
        assert msaw_obstacle.is_terrain_alert
        assert not tcas.is_terrain_alert

    def test_response_time_seconds(self):
        """Test response time calculation."""
        triggered = datetime.now(timezone.utc)
        alert = SafetyAlert(triggered_at=triggered)

        # Not acknowledged yet
        assert alert.response_time_seconds is None

        # Acknowledge after 5 seconds
        alert.acknowledge(controller="APP_E")

        assert alert.response_time_seconds is not None
        # Should be a positive number (might be very small since both happen immediately)
        assert alert.response_time_seconds >= 0

    def test_record_atc_command(self):
        """Test recording ATC command for TCAS RA tracking."""
        alert = SafetyAlert(alert_type=AlertType.TCAS_RA)

        assert not alert.atc_command_issued
        assert alert.atc_command_issued_at is None

        alert.record_atc_command()

        assert alert.atc_command_issued
        assert alert.atc_command_issued_at is not None
