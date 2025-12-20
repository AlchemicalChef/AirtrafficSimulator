"""
Tests for clearance-gated phase transitions.

Verifies that FlightProgressionManager enforces TLA+ state machine properties:
- HOLDING_SHORT → TAKEOFF_ROLL requires TAKEOFF clearance
- APPROACH → FINAL_APPROACH requires LAND/APPROACH clearance
- HOLDING → exit requires CANCEL_HOLD or release clearance
"""

import pytest
from unittest.mock import MagicMock

from atcsim.core.flight_progression import FlightProgressionManager, ProgressionConfig
from atcsim.entities.aircraft import Aircraft, FlightPhase, AircraftState, Position3D, Velocity3D
from atcsim.entities.clearance import ClearanceDelivery, Clearance, ClearanceType, ClearanceStatus


@pytest.fixture
def config():
    """Progression configuration."""
    return ProgressionConfig()


@pytest.fixture
def clearance_manager():
    """Mock clearance delivery."""
    return ClearanceDelivery(facility="KJFK")


@pytest.fixture
def aircraft_holding_short():
    """Aircraft in HOLDING_SHORT phase."""
    ac = Aircraft(callsign="AAL123")
    ac.phase = FlightPhase.HOLDING_SHORT
    ac.state = AircraftState(
        position=Position3D(latitude=40.64, longitude=-73.78, altitude_msl=13.0),
        velocity=Velocity3D(ground_speed=0, vertical_speed=0, track=130),
        heading=130,
    )
    return ac


@pytest.fixture
def aircraft_on_approach():
    """Aircraft in APPROACH phase near final approach altitude."""
    ac = Aircraft(callsign="DAL456")
    ac.phase = FlightPhase.APPROACH
    ac.state = AircraftState(
        position=Position3D(latitude=40.65, longitude=-73.90, altitude_msl=2400.0),
        velocity=Velocity3D(ground_speed=140, vertical_speed=-700, track=130),
        heading=130,
    )
    return ac


@pytest.fixture
def aircraft_in_holding():
    """Aircraft in HOLDING phase."""
    ac = Aircraft(callsign="UAL789")
    ac.phase = FlightPhase.HOLDING
    ac.state = AircraftState(
        position=Position3D(latitude=40.70, longitude=-73.90, altitude_msl=8000.0),
        velocity=Velocity3D(ground_speed=200, vertical_speed=0, track=180),
        heading=180,
    )
    return ac


class TestHoldingShortRequiresTakeoffClearance:
    """Test HOLDING_SHORT → TAKEOFF_ROLL requires TAKEOFF clearance."""

    def test_no_transition_without_clearance(self, config, clearance_manager, aircraft_holding_short):
        """Should not transition to takeoff without clearance."""
        manager = FlightProgressionManager(
            config=config,
            clearance_manager=clearance_manager,
            require_clearances=True,
        )

        # Simulate being at hold short for 60 seconds (> 30s threshold)
        manager._phase_start_times[aircraft_holding_short.callsign] = 0.0
        result = manager.update(aircraft_holding_short, 60.0)

        # Should NOT transition - no takeoff clearance
        assert result is None
        assert aircraft_holding_short.phase == FlightPhase.HOLDING_SHORT

    def test_transition_with_takeoff_clearance(self, config, clearance_manager, aircraft_holding_short):
        """Should transition to takeoff with clearance."""
        manager = FlightProgressionManager(
            config=config,
            clearance_manager=clearance_manager,
            require_clearances=True,
        )

        # Issue takeoff clearance
        takeoff_clearance = Clearance(
            clearance_type=ClearanceType.TAKEOFF,
            aircraft_callsign="AAL123",
            issued_by="KJFK_TWR",
            runway="13L",
            status=ClearanceStatus.ACKNOWLEDGED,
        )
        clearance_manager.issue(takeoff_clearance, validate=False)

        # Simulate being at hold short for 60 seconds
        manager._phase_start_times[aircraft_holding_short.callsign] = 0.0
        result = manager.update(aircraft_holding_short, 60.0)

        # Should transition with clearance
        assert result == FlightPhase.TAKEOFF_ROLL
        assert aircraft_holding_short.phase == FlightPhase.TAKEOFF_ROLL

    def test_transition_allowed_when_clearances_disabled(self, config, aircraft_holding_short):
        """Should transition without clearance when require_clearances=False."""
        manager = FlightProgressionManager(
            config=config,
            clearance_manager=None,
            require_clearances=False,
        )

        manager._phase_start_times[aircraft_holding_short.callsign] = 0.0
        result = manager.update(aircraft_holding_short, 60.0)

        # Should transition when clearances not required
        assert result == FlightPhase.TAKEOFF_ROLL


class TestApproachRequiresLandingClearance:
    """Test APPROACH → FINAL_APPROACH requires LAND/APPROACH clearance."""

    def test_no_transition_without_clearance(self, config, clearance_manager, aircraft_on_approach):
        """Should not transition to final without landing clearance."""
        manager = FlightProgressionManager(
            config=config,
            clearance_manager=clearance_manager,
            require_clearances=True,
        )

        manager._phase_start_times[aircraft_on_approach.callsign] = 0.0
        result = manager.update(aircraft_on_approach, 60.0)

        # Should NOT transition - no landing clearance
        assert result is None
        assert aircraft_on_approach.phase == FlightPhase.APPROACH

    def test_transition_with_landing_clearance(self, config, clearance_manager, aircraft_on_approach):
        """Should transition to final with landing clearance."""
        manager = FlightProgressionManager(
            config=config,
            clearance_manager=clearance_manager,
            require_clearances=True,
        )

        # Issue landing clearance
        landing_clearance = Clearance(
            clearance_type=ClearanceType.LAND,
            aircraft_callsign="DAL456",
            issued_by="KJFK_TWR",
            runway="13L",
            status=ClearanceStatus.ACKNOWLEDGED,
        )
        clearance_manager.issue(landing_clearance, validate=False)

        manager._phase_start_times[aircraft_on_approach.callsign] = 0.0
        result = manager.update(aircraft_on_approach, 60.0)

        # Should transition with clearance
        assert result == FlightPhase.FINAL_APPROACH
        assert aircraft_on_approach.phase == FlightPhase.FINAL_APPROACH

    def test_transition_with_approach_clearance(self, config, clearance_manager, aircraft_on_approach):
        """Should transition to final with approach clearance."""
        manager = FlightProgressionManager(
            config=config,
            clearance_manager=clearance_manager,
            require_clearances=True,
        )

        # Issue approach clearance (allows continuation to final)
        approach_clearance = Clearance(
            clearance_type=ClearanceType.APPROACH,
            aircraft_callsign="DAL456",
            issued_by="N90_APP",
            runway="13L",
            approach="ILS",
            status=ClearanceStatus.ACKNOWLEDGED,
        )
        clearance_manager.issue(approach_clearance, validate=False)

        manager._phase_start_times[aircraft_on_approach.callsign] = 0.0
        result = manager.update(aircraft_on_approach, 60.0)

        # Should transition with approach clearance
        assert result == FlightPhase.FINAL_APPROACH


class TestHoldingRequiresReleaseClearance:
    """Test HOLDING → exit requires release clearance."""

    def test_no_transition_without_release(self, config, clearance_manager, aircraft_in_holding):
        """Should not exit holding without release clearance."""
        manager = FlightProgressionManager(
            config=config,
            clearance_manager=clearance_manager,
            require_clearances=True,
        )

        # Even after 5+ minutes, should not exit without clearance
        manager._phase_start_times[aircraft_in_holding.callsign] = 0.0
        result = manager.update(aircraft_in_holding, 600.0)

        assert result is None
        assert aircraft_in_holding.phase == FlightPhase.HOLDING

    def test_transition_with_cancel_hold_clearance(self, config, clearance_manager, aircraft_in_holding):
        """Should exit holding with CANCEL_HOLD clearance."""
        manager = FlightProgressionManager(
            config=config,
            clearance_manager=clearance_manager,
            require_clearances=True,
        )

        # Issue cancel hold clearance
        cancel_hold = Clearance(
            clearance_type=ClearanceType.CANCEL_HOLD,
            aircraft_callsign="UAL789",
            issued_by="N90_APP",
            status=ClearanceStatus.ACKNOWLEDGED,
        )
        clearance_manager.issue(cancel_hold, validate=False)

        manager._phase_start_times[aircraft_in_holding.callsign] = 0.0
        result = manager.update(aircraft_in_holding, 60.0)

        # Should exit holding - aircraft at 8000ft should go to DESCENT
        assert result == FlightPhase.DESCENT

    def test_transition_with_approach_clearance(self, config, clearance_manager):
        """Should exit holding with APPROACH clearance when below approach altitude."""
        aircraft = Aircraft(callsign="UAL789")
        aircraft.phase = FlightPhase.HOLDING
        aircraft.state = AircraftState(
            position=Position3D(latitude=40.70, longitude=-73.90, altitude_msl=5000.0),
            velocity=Velocity3D(ground_speed=200, vertical_speed=0, track=180),
            heading=180,
        )

        manager = FlightProgressionManager(
            config=config,
            clearance_manager=clearance_manager,
            require_clearances=True,
        )

        # Issue approach clearance
        approach = Clearance(
            clearance_type=ClearanceType.APPROACH,
            aircraft_callsign="UAL789",
            issued_by="N90_APP",
            runway="13L",
            status=ClearanceStatus.ACKNOWLEDGED,
        )
        clearance_manager.issue(approach, validate=False)

        manager._phase_start_times[aircraft.callsign] = 0.0
        result = manager.update(aircraft, 60.0)

        # At 5000ft (below 6000 approach altitude), should go to APPROACH
        assert result == FlightPhase.APPROACH

    def test_timeout_allowed_when_clearances_disabled(self, config, aircraft_in_holding):
        """Should exit holding on timeout when clearances disabled."""
        manager = FlightProgressionManager(
            config=config,
            clearance_manager=None,
            require_clearances=False,
        )

        manager._phase_start_times[aircraft_in_holding.callsign] = 0.0
        result = manager.update(aircraft_in_holding, 400.0)  # > 300s

        # Should exit after timeout when clearances not required
        assert result == FlightPhase.DESCENT


class TestSetClearanceManager:
    """Test dynamic clearance manager assignment."""

    def test_set_clearance_manager(self, config, clearance_manager, aircraft_holding_short):
        """Should be able to set clearance manager after construction."""
        manager = FlightProgressionManager(
            config=config,
            require_clearances=True,
        )

        # Initially no clearance manager
        assert manager.clearance_manager is None

        # Set it dynamically
        manager.set_clearance_manager(clearance_manager)
        assert manager.clearance_manager is clearance_manager

        # Issue clearance and verify it works
        takeoff = Clearance(
            clearance_type=ClearanceType.TAKEOFF,
            aircraft_callsign="AAL123",
            issued_by="KJFK_TWR",
            status=ClearanceStatus.ACKNOWLEDGED,
        )
        clearance_manager.issue(takeoff, validate=False)

        manager._phase_start_times[aircraft_holding_short.callsign] = 0.0
        result = manager.update(aircraft_holding_short, 60.0)

        assert result == FlightPhase.TAKEOFF_ROLL


class TestPhaseChangeCallbacks:
    """Test phase change callbacks are invoked."""

    def test_callback_invoked_on_transition(self, config, clearance_manager, aircraft_holding_short):
        """Callbacks should be invoked when phase changes."""
        manager = FlightProgressionManager(
            config=config,
            clearance_manager=clearance_manager,
            require_clearances=True,
        )

        callback_invoked = []

        def on_phase_change(ac, old_phase, new_phase):
            callback_invoked.append((ac.callsign, old_phase, new_phase))

        manager.register_phase_change_callback(on_phase_change)

        # Issue clearance and trigger transition
        takeoff = Clearance(
            clearance_type=ClearanceType.TAKEOFF,
            aircraft_callsign="AAL123",
            issued_by="KJFK_TWR",
            status=ClearanceStatus.ACKNOWLEDGED,
        )
        clearance_manager.issue(takeoff, validate=False)

        manager._phase_start_times[aircraft_holding_short.callsign] = 0.0
        manager.update(aircraft_holding_short, 60.0)

        assert len(callback_invoked) == 1
        assert callback_invoked[0] == (
            "AAL123", FlightPhase.HOLDING_SHORT, FlightPhase.TAKEOFF_ROLL
        )
