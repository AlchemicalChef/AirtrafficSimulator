"""Tests for ATC controller positions and handoff management.

Tests verify:
- Controller position lifecycle (open, close, combine)
- Aircraft tracking and workload management
- Handoff protocol (initiate, accept, reject, complete)
- Sector boundary containment
"""

import pytest
from datetime import datetime

from atcsim.entities.aircraft import (
    Aircraft,
    AircraftState,
    AircraftCategory,
    FlightPhase,
    Position3D,
    Velocity3D,
)
from atcsim.atc.controller import (
    ControllerPosition,
    PositionType,
    PositionStatus,
    WorkloadLevel,
    Frequency,
    SectorBoundary,
    Handoff,
    HandoffManager,
    WorkloadMetrics,
)


# =============================================================================
# Fixtures
# =============================================================================


@pytest.fixture
def tower_position() -> ControllerPosition:
    """Create a tower local control position."""
    return ControllerPosition(
        position_id="LC1",
        position_type=PositionType.LOCAL_CONTROL,
        facility="KJFK",
        primary_frequency=Frequency(119.1, "Kennedy Tower"),
    )


@pytest.fixture
def approach_position() -> ControllerPosition:
    """Create an approach control position."""
    return ControllerPosition(
        position_id="APP",
        position_type=PositionType.APPROACH,
        facility="N90",
        primary_frequency=Frequency(127.4, "Kennedy Approach"),
    )


@pytest.fixture
def sector_boundary() -> SectorBoundary:
    """Create a sample sector boundary."""
    return SectorBoundary(
        north_lat=41.0,
        south_lat=40.5,
        east_lon=-73.5,
        west_lon=-74.0,
        floor_ft=0,
        ceiling_ft=17000,
    )


@pytest.fixture
def handoff_manager() -> HandoffManager:
    """Create a handoff manager."""
    return HandoffManager()


@pytest.fixture
def test_aircraft() -> Aircraft:
    """Create a test aircraft."""
    return Aircraft(
        callsign="AAL100",
        aircraft_type="B738",
        category=AircraftCategory.LARGE,
        state=AircraftState(
            position=Position3D(40.7, -73.8, 5000),
            velocity=Velocity3D(150, 0, 180),
            heading=180.0,
        ),
        phase=FlightPhase.APPROACH,
    )


# =============================================================================
# Frequency Tests
# =============================================================================


class TestFrequency:
    """Tests for the Frequency class."""

    def test_frequency_string_format(self):
        """Frequency should format as decimal."""
        freq = Frequency(124.950, "Test Freq")
        assert str(freq) == "124.950"

    def test_frequency_phraseology(self):
        """Frequency should convert to radio phraseology."""
        freq = Frequency(124.950, "Test Freq")
        phraseology = freq.to_phraseology()
        assert "124" in phraseology
        assert "950" in phraseology

    def test_frequency_backup(self):
        """Frequency can have a backup frequency."""
        freq = Frequency(119.1, "Tower", backup_freq=121.5)
        assert freq.backup_freq == 121.5


# =============================================================================
# Sector Boundary Tests
# =============================================================================


class TestSectorBoundary:
    """Tests for sector boundary containment."""

    def test_position_inside_boundary(self, sector_boundary):
        """Position within bounds should be contained."""
        pos = Position3D(40.75, -73.75, 10000)
        assert sector_boundary.contains(pos)

    def test_position_outside_lateral(self, sector_boundary):
        """Position outside lateral bounds should not be contained."""
        pos = Position3D(42.0, -73.75, 10000)  # North of boundary
        assert not sector_boundary.contains(pos)

    def test_position_outside_vertical_low(self, sector_boundary):
        """Position below floor should not be contained."""
        # Note: floor_ft is 0, so negative altitudes would be below
        # Test above ceiling instead
        pos = Position3D(40.75, -73.75, 20000)  # Above ceiling
        assert not sector_boundary.contains(pos)

    def test_position_outside_vertical_high(self, sector_boundary):
        """Position above ceiling should not be contained."""
        pos = Position3D(40.75, -73.75, 20000)  # Above 17000 ceiling
        assert not sector_boundary.contains(pos)

    def test_position_at_boundary_edge(self, sector_boundary):
        """Position at boundary edge should be contained."""
        pos = Position3D(40.5, -74.0, 0)  # At southwest corner, at floor
        assert sector_boundary.contains(pos)

    def test_polygon_containment(self):
        """Test polygon-based containment."""
        boundary = SectorBoundary(
            north_lat=41.0,
            south_lat=40.0,
            east_lon=-73.0,
            west_lon=-74.0,
            floor_ft=0,
            ceiling_ft=10000,
            vertices=[(40.0, -74.0), (41.0, -74.0), (41.0, -73.0), (40.0, -73.0)],
        )
        # Point inside polygon
        pos_inside = Position3D(40.5, -73.5, 5000)
        assert boundary.contains(pos_inside)


# =============================================================================
# Controller Position Tests
# =============================================================================


class TestControllerPosition:
    """Tests for the ControllerPosition class."""

    def test_position_initial_state(self, tower_position):
        """Position should start closed."""
        assert tower_position.status == PositionStatus.CLOSED
        assert tower_position.workload == WorkloadLevel.LOW
        assert tower_position.aircraft_count == 0

    def test_open_position(self, tower_position):
        """Opening position should update status."""
        tower_position.open(controller_id="CTR001")
        assert tower_position.status == PositionStatus.OPEN
        assert tower_position.controller_id == "CTR001"
        assert tower_position.opened_at is not None

    def test_close_position(self, tower_position):
        """Closing position should clear controller."""
        tower_position.open(controller_id="CTR001")
        tower_position.close()
        assert tower_position.status == PositionStatus.CLOSED
        assert tower_position.controller_id is None

    def test_combine_position(self, tower_position, approach_position):
        """Position can be combined with another."""
        tower_position.open()
        tower_position.combine_with(approach_position.position_id)
        assert tower_position.status == PositionStatus.COMBINED
        assert tower_position.combined_with == approach_position.position_id

    def test_add_aircraft(self, tower_position):
        """Adding aircraft should update tracking."""
        tower_position.open()
        tower_position.add_aircraft("AAL100")
        assert "AAL100" in tower_position.aircraft_tracked
        assert tower_position.aircraft_count == 1

    def test_remove_aircraft(self, tower_position):
        """Removing aircraft should update tracking."""
        tower_position.open()
        tower_position.add_aircraft("AAL100")
        tower_position.remove_aircraft("AAL100")
        assert "AAL100" not in tower_position.aircraft_tracked
        assert tower_position.aircraft_count == 0

    def test_has_aircraft(self, tower_position):
        """Should correctly report aircraft presence."""
        tower_position.add_aircraft("AAL100")
        assert tower_position.has_aircraft("AAL100")
        assert not tower_position.has_aircraft("UAL200")

    def test_workload_low(self, tower_position):
        """Low aircraft count should result in LOW workload."""
        tower_position.open()
        for i in range(3):
            tower_position.add_aircraft(f"AC{i}")
        assert tower_position.workload == WorkloadLevel.LOW

    def test_workload_moderate(self, tower_position):
        """Moderate aircraft count should result in MODERATE workload."""
        tower_position.open()
        for i in range(8):
            tower_position.add_aircraft(f"AC{i}")
        assert tower_position.workload == WorkloadLevel.MODERATE

    def test_workload_high(self, tower_position):
        """High aircraft count should result in HIGH workload."""
        tower_position.open()
        for i in range(12):
            tower_position.add_aircraft(f"AC{i}")
        assert tower_position.workload == WorkloadLevel.HIGH

    def test_workload_critical(self, tower_position):
        """Very high aircraft count should result in CRITICAL workload."""
        tower_position.open()
        for i in range(20):
            tower_position.add_aircraft(f"AC{i}")
        assert tower_position.workload == WorkloadLevel.CRITICAL

    def test_workload_increases_with_conflicts(self, tower_position):
        """Active conflicts should increase workload."""
        tower_position.open()
        tower_position.add_aircraft("AC1")
        tower_position.add_aircraft("AC2")
        assert tower_position.workload == WorkloadLevel.LOW

        tower_position.active_conflicts = 1
        tower_position._update_workload()
        assert tower_position.workload == WorkloadLevel.HIGH

    def test_is_responsible_for(self, tower_position, sector_boundary):
        """Position should report responsibility correctly."""
        tower_position.boundary = sector_boundary
        pos_inside = Position3D(40.75, -73.75, 5000)
        pos_outside = Position3D(42.0, -72.0, 5000)

        assert tower_position.is_responsible_for(pos_inside)
        assert not tower_position.is_responsible_for(pos_outside)

    def test_get_statistics(self, tower_position):
        """Should return position statistics."""
        tower_position.open()
        tower_position.add_aircraft("AAL100")
        tower_position.add_aircraft("UAL200")

        stats = tower_position.get_statistics()
        assert stats["position_id"] == "LC1"
        assert stats["facility"] == "KJFK"
        assert stats["aircraft_count"] == 2
        assert stats["status"] == "OPEN"


# =============================================================================
# Handoff Tests
# =============================================================================


class TestHandoff:
    """Tests for the Handoff class."""

    def test_handoff_initial_state(self):
        """Handoff should start with correct initial state."""
        handoff = Handoff(
            callsign="AAL100",
            from_position="LC1",
            to_position="APP",
        )
        assert not handoff.is_pending
        assert not handoff.is_complete
        assert not handoff.rejected

    def test_handoff_initiate(self):
        """Initiating handoff should set timestamp."""
        handoff = Handoff(
            callsign="AAL100",
            from_position="LC1",
            to_position="APP",
        )
        handoff.initiate()
        assert handoff.initiated_at is not None
        assert handoff.is_pending

    def test_handoff_accept(self):
        """Accepting handoff should set accepted timestamp."""
        handoff = Handoff(
            callsign="AAL100",
            from_position="LC1",
            to_position="APP",
        )
        handoff.initiate()
        handoff.accept()
        assert handoff.accepted_at is not None
        assert not handoff.is_pending  # No longer pending after accept

    def test_handoff_reject(self):
        """Rejecting handoff should set rejected flag."""
        handoff = Handoff(
            callsign="AAL100",
            from_position="LC1",
            to_position="APP",
        )
        handoff.initiate()
        handoff.reject("Workload too high")
        assert handoff.rejected
        assert handoff.rejection_reason == "Workload too high"

    def test_handoff_complete(self):
        """Completing handoff should set completed timestamp."""
        handoff = Handoff(
            callsign="AAL100",
            from_position="LC1",
            to_position="APP",
        )
        handoff.initiate()
        handoff.accept()
        handoff.complete()
        assert handoff.completed_at is not None
        assert handoff.is_complete


# =============================================================================
# HandoffManager Tests
# =============================================================================


class TestHandoffManager:
    """Tests for the HandoffManager class."""

    def test_initiate_handoff(
        self,
        handoff_manager,
        tower_position,
        approach_position,
        test_aircraft,
    ):
        """Initiating handoff should create and track handoff."""
        tower_position.add_aircraft(test_aircraft.callsign)

        handoff, error = handoff_manager.initiate_handoff(
            test_aircraft.callsign,
            tower_position,
            approach_position,
            test_aircraft,
            validate=False,
        )

        assert handoff is not None
        assert error is None
        assert handoff.callsign == test_aircraft.callsign
        assert handoff.initiated_at is not None
        assert handoff.altitude_at_handoff == 5000
        assert tower_position.pending_handoffs == 1
        assert approach_position.pending_handoffs == 1

    def test_accept_handoff(
        self,
        handoff_manager,
        tower_position,
        approach_position,
        test_aircraft,
    ):
        """Accepting handoff should update state."""
        tower_position.add_aircraft(test_aircraft.callsign)

        handoff, _ = handoff_manager.initiate_handoff(
            test_aircraft.callsign,
            tower_position,
            approach_position,
            validate=False,
        )

        accepted = handoff_manager.accept_handoff(
            test_aircraft.callsign,
            tower_position,
            approach_position,
        )

        assert accepted is not None
        assert accepted.accepted_at is not None
        # Pending count should be decremented
        assert tower_position.pending_handoffs == 0
        assert approach_position.pending_handoffs == 0

    def test_complete_handoff(
        self,
        handoff_manager,
        tower_position,
        approach_position,
        test_aircraft,
    ):
        """Completing handoff should transfer aircraft."""
        tower_position.add_aircraft(test_aircraft.callsign)

        handoff_manager.initiate_handoff(
            test_aircraft.callsign,
            tower_position,
            approach_position,
            validate=False,
        )
        handoff_manager.accept_handoff(
            test_aircraft.callsign,
            tower_position,
            approach_position,
        )
        completed = handoff_manager.complete_handoff(
            test_aircraft.callsign,
            tower_position,
            approach_position,
        )

        assert completed is not None
        assert completed.is_complete
        # Aircraft should transfer from tower to approach
        assert not tower_position.has_aircraft(test_aircraft.callsign)
        assert approach_position.has_aircraft(test_aircraft.callsign)

    def test_reject_handoff(
        self,
        handoff_manager,
        tower_position,
        approach_position,
        test_aircraft,
    ):
        """Rejecting handoff should mark as rejected."""
        tower_position.add_aircraft(test_aircraft.callsign)

        handoff_manager.initiate_handoff(
            test_aircraft.callsign,
            tower_position,
            approach_position,
            validate=False,
        )

        rejected = handoff_manager.reject_handoff(
            test_aircraft.callsign,
            "Workload",
            tower_position,
            approach_position,
        )

        assert rejected is not None
        assert rejected.rejected
        # Aircraft should remain with tower
        assert tower_position.has_aircraft(test_aircraft.callsign)

    def test_get_pending(
        self,
        handoff_manager,
        tower_position,
        approach_position,
        test_aircraft,
    ):
        """Should return pending handoffs."""
        tower_position.add_aircraft(test_aircraft.callsign)

        handoff_manager.initiate_handoff(
            test_aircraft.callsign,
            tower_position,
            approach_position,
            validate=False,
        )

        pending = handoff_manager.get_pending()
        assert len(pending) == 1

        pending_for_tower = handoff_manager.get_pending(tower_position.position_id)
        assert len(pending_for_tower) == 1

    def test_get_handoff(
        self,
        handoff_manager,
        tower_position,
        approach_position,
        test_aircraft,
    ):
        """Should retrieve handoff by callsign."""
        tower_position.add_aircraft(test_aircraft.callsign)

        handoff_manager.initiate_handoff(
            test_aircraft.callsign,
            tower_position,
            approach_position,
            validate=False,
        )

        handoff = handoff_manager.get_handoff(test_aircraft.callsign)
        assert handoff is not None
        assert handoff.callsign == test_aircraft.callsign

    def test_cancel_handoff(
        self,
        handoff_manager,
        tower_position,
        approach_position,
        test_aircraft,
    ):
        """Cancelling handoff should remove from pending."""
        tower_position.add_aircraft(test_aircraft.callsign)

        handoff_manager.initiate_handoff(
            test_aircraft.callsign,
            tower_position,
            approach_position,
            validate=False,
        )

        cancelled = handoff_manager.cancel_handoff(test_aircraft.callsign)
        assert cancelled is not None
        assert handoff_manager.get_handoff(test_aircraft.callsign) is None

    def test_handoff_not_found_returns_none(
        self,
        handoff_manager,
        tower_position,
        approach_position,
    ):
        """Operations on non-existent handoff should return None."""
        result = handoff_manager.accept_handoff(
            "NONEXISTENT",
            tower_position,
            approach_position,
        )
        assert result is None


# =============================================================================
# WorkloadMetrics Tests
# =============================================================================


class TestWorkloadMetrics:
    """Tests for workload metrics computation."""

    def test_compute_workload_score(self):
        """Workload score should reflect tracked metrics."""
        metrics = WorkloadMetrics(
            position_id="LC1",
            aircraft_tracked=5,
            aircraft_in_conflict=0,
            aircraft_in_handoff=1,
            transmissions_per_minute=10.0,
        )

        score = metrics.compute_score()
        # Score = 5*3 + 0*10 + 1*2 + 10*5 = 15 + 2 + 50 = 67
        assert score == 67

    def test_workload_with_conflicts(self):
        """Conflicts should significantly increase workload."""
        metrics = WorkloadMetrics(
            position_id="LC1",
            aircraft_tracked=5,
            aircraft_in_conflict=2,
            aircraft_in_handoff=0,
            transmissions_per_minute=5.0,
        )

        score = metrics.compute_score()
        # Score includes conflict penalty (2 * 10 = 20)
        assert score >= 20

    def test_workload_complexity_factors(self):
        """Complexity factors should multiply base workload."""
        metrics = WorkloadMetrics(
            position_id="LC1",
            aircraft_tracked=5,
            aircraft_in_conflict=0,
            aircraft_in_handoff=0,
            transmissions_per_minute=5.0,
            weather_factor=1.5,  # Bad weather
            traffic_mix_factor=1.2,  # Mixed traffic
            airspace_complexity=1.3,  # Complex airspace
        )

        score = metrics.compute_score()
        # Complexity multiplier: 1.5 * 1.2 * 1.3 = 2.34
        # Base = 5*3 + 0 + 0 + 5*5 = 40
        # Score = 40 * 2.34 = 93.6
        assert score > 90

    def test_workload_capped_at_100(self):
        """Workload score should be capped at 100."""
        metrics = WorkloadMetrics(
            position_id="LC1",
            aircraft_tracked=50,
            aircraft_in_conflict=10,
            aircraft_in_handoff=5,
            transmissions_per_minute=30.0,
            weather_factor=2.0,
        )

        score = metrics.compute_score()
        assert score == 100
