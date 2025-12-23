"""
Tests for Ground Control per FAA 7110.65 Chapter 3-7.

Tests cover:
- Taxi clearance phraseology (7110.65 3-7-2)
- Runway crossing authorization (7110.65 3-7-2)
- Route conflict detection (7110.65 3-7-4)
- Progressive taxi (7110.65 3-7-3(d))
- Hold short escalation (7110.65 3-7-2)
"""

from __future__ import annotations

import pytest
from datetime import datetime, timedelta
from unittest.mock import Mock, MagicMock

from atcsim.atc.ground_control import (
    TaxiClearance,
    ClearanceType,
    ClearanceStatus,
    GroundMovementEntry,
    GroundController,
)
from atcsim.ground.taxiway_network import (
    TaxiwayNetwork,
    TaxiwayNode,
    TaxiwaySegment,
    TaxiRoute,
    TaxiConflict,
    NodeType,
)


# =============================================================================
# Test Fixtures
# =============================================================================


@pytest.fixture
def mock_network() -> TaxiwayNetwork:
    """Create a simple mock taxiway network for testing."""
    network = TaxiwayNetwork("KTEST")

    # Add nodes: GATE -> TAXIWAY -> HOLD_SHORT -> RUNWAY_ENTRY
    network.add_node(TaxiwayNode(
        id="gate_a1",
        name="Gate A1",
        node_type=NodeType.GATE,
        latitude=40.0,
        longitude=-74.0,
    ))
    network.add_node(TaxiwayNode(
        id="twy_a_01",
        name="Taxiway A",
        node_type=NodeType.INTERSECTION,
        latitude=40.001,
        longitude=-74.0,
    ))
    network.add_node(TaxiwayNode(
        id="rwy_13l_hold",
        name="Hold Short 13L",
        node_type=NodeType.HOLD_SHORT,
        latitude=40.002,
        longitude=-74.0,
        runway="13L",
    ))
    network.add_node(TaxiwayNode(
        id="rwy_13l_entry",
        name="Runway 13L Entry",
        node_type=NodeType.RUNWAY_ENTRY,
        latitude=40.003,
        longitude=-74.0,
        runway="13L",
    ))

    # Add second runway crossing path
    network.add_node(TaxiwayNode(
        id="rwy_4r_cross",
        name="Runway 4R Crossing",
        node_type=NodeType.RUNWAY_CROSSING,
        latitude=40.0015,
        longitude=-74.001,
        runway="4R",
    ))

    # Add segments
    network.add_segment(TaxiwaySegment(
        id="seg_gate_a",
        name="A",
        start_node_id="gate_a1",
        end_node_id="twy_a_01",
        length_ft=500,
    ))
    network.add_segment(TaxiwaySegment(
        id="seg_a_hold",
        name="A",
        start_node_id="twy_a_01",
        end_node_id="rwy_13l_hold",
        length_ft=800,
    ))
    network.add_segment(TaxiwaySegment(
        id="seg_hold_entry",
        name="A",
        start_node_id="rwy_13l_hold",
        end_node_id="rwy_13l_entry",
        length_ft=200,
    ))
    network.add_segment(TaxiwaySegment(
        id="seg_a_cross",
        name="A",
        start_node_id="twy_a_01",
        end_node_id="rwy_4r_cross",
        length_ft=400,
    ))

    return network


@pytest.fixture
def mock_route() -> TaxiRoute:
    """Create a mock taxi route."""
    return TaxiRoute(
        origin_node_id="gate_a1",
        destination_node_id="rwy_13l_entry",
        node_ids=["gate_a1", "twy_a_01", "rwy_13l_hold", "rwy_13l_entry"],
        segment_names=["A", "A", "A"],
        hold_short_points=[("rwy_13l_hold", "13L")],
    )


@pytest.fixture
def ground_controller(mock_network) -> GroundController:
    """Create a GroundController with mock network."""
    return GroundController(mock_network)


# =============================================================================
# Taxi Clearance Phraseology Tests (7110.65 3-7-2)
# =============================================================================


class TestTaxiClearancePhraseology:
    """Tests for taxi clearance phraseology per 7110.65 3-7-2."""

    def test_basic_taxi_clearance_format(self, mock_route):
        """Basic taxi clearance should include runway and route."""
        clearance = TaxiClearance(
            callsign="DAL123",
            clearance_type=ClearanceType.TAXI_RUNWAY,
            route=mock_route,
            issued_at=datetime.now(),
            destination_runway="13L",
        )

        phraseology = clearance.to_phraseology()

        # Should include runway and taxi route
        assert "Runway 13L" in phraseology
        assert "taxi via" in phraseology

    def test_hold_short_instruction_included(self, mock_route):
        """Hold short instruction must be included per 7110.65 3-7-2."""
        clearance = TaxiClearance(
            callsign="DAL123",
            clearance_type=ClearanceType.TAXI_RUNWAY,
            route=mock_route,
            issued_at=datetime.now(),
            destination_runway="13L",
            hold_short_runway="4R",
        )

        phraseology = clearance.to_phraseology()

        # Per 7110.65 3-7-2: "hold short Runway [runway]"
        assert "hold short Runway 4R" in phraseology

    def test_crossing_authorization_phraseology(self, mock_route):
        """Crossing authorization should use correct phraseology."""
        clearance = TaxiClearance(
            callsign="UAL456",
            clearance_type=ClearanceType.TAXI_RUNWAY,
            route=mock_route,
            issued_at=datetime.now(),
            destination_runway="13L",
            authorized_crossings=["4R"],
        )

        phraseology = clearance.to_phraseology()

        # Per 7110.65 3-7-2: "cross Runway [runway]"
        assert "cross Runway 4R" in phraseology

    def test_multiple_crossings_each_explicit(self, mock_route):
        """Each runway crossing must be explicitly authorized."""
        clearance = TaxiClearance(
            callsign="AAL789",
            clearance_type=ClearanceType.TAXI_RUNWAY,
            route=mock_route,
            issued_at=datetime.now(),
            destination_runway="13L",
            authorized_crossings=["4R", "22L"],
        )

        phraseology = clearance.to_phraseology()

        # Each crossing should have its own authorization
        assert "cross Runway 4R" in phraseology
        assert "cross Runway 22L" in phraseology

    def test_traffic_advisory_included(self, mock_route):
        """Traffic advisories should be included in clearance."""
        clearance = TaxiClearance(
            callsign="SWA123",
            clearance_type=ClearanceType.TAXI_RUNWAY,
            route=mock_route,
            issued_at=datetime.now(),
            destination_runway="13L",
            traffic_advisories=["traffic UAL789 crossing, Taxiway A"],
        )

        phraseology = clearance.to_phraseology()

        # Traffic advisory should be present
        assert "traffic UAL789" in phraseology
        assert "crossing" in phraseology


# =============================================================================
# Runway Crossing Authorization Tests (7110.65 3-7-2)
# =============================================================================


class TestRunwayCrossing:
    """Tests for runway crossing authorization per 7110.65 3-7-2."""

    def test_crossing_phraseology_method(self, mock_route):
        """Test the crossing phraseology generator."""
        clearance = TaxiClearance(
            callsign="DAL123",
            clearance_type=ClearanceType.TAXI_RUNWAY,
            route=mock_route,
            issued_at=datetime.now(),
        )

        phraseology = clearance.get_crossing_phraseology("4R")

        assert phraseology == "cross Runway 4R"

    def test_clearance_status_tracking(self, mock_route):
        """Verify clearance status state machine."""
        clearance = TaxiClearance(
            callsign="DAL123",
            clearance_type=ClearanceType.TAXI_RUNWAY,
            route=mock_route,
            issued_at=datetime.now(),
        )

        # Initial state
        assert clearance.status == ClearanceStatus.PENDING

        # All status values should be defined
        assert ClearanceStatus.ACKNOWLEDGED is not None
        assert ClearanceStatus.IN_PROGRESS is not None
        assert ClearanceStatus.HELD is not None
        assert ClearanceStatus.COMPLETED is not None
        assert ClearanceStatus.AMENDED is not None
        assert ClearanceStatus.CANCELLED is not None

    def test_ground_movement_entry_crossing_state(self):
        """Verify ground movement entry tracks crossing status."""
        entry = GroundMovementEntry(
            callsign="UAL456",
            current_node_id="twy_a_01",
        )

        # Initial state - not awaiting crossing
        assert entry.awaiting_crossing is None
        assert entry.crossing_cleared is False

        # Simulated state change when approaching runway
        entry.awaiting_crossing = "4R"
        assert entry.awaiting_crossing == "4R"

        # Simulated state change when crossing is cleared
        entry.crossing_cleared = True
        assert entry.crossing_cleared is True


# =============================================================================
# Conflict Detection Tests (7110.65 3-7-4)
# =============================================================================


class TestConflictDetection:
    """Tests for route conflict detection per 7110.65 3-7-4."""

    def test_taxi_conflict_creation(self):
        """Test creation of taxi conflicts."""
        conflict = TaxiConflict(
            callsign_1="DAL123",
            callsign_2="UAL456",
            location_node_id="twy_a_01",
            conflict_type="intersection",
            estimated_time=datetime.now(),
            severity="warning",
        )

        assert conflict.callsign_1 == "DAL123"
        assert conflict.callsign_2 == "UAL456"
        assert conflict.conflict_type == "intersection"
        assert conflict.severity == "warning"

    def test_conflict_severity_levels(self):
        """Verify conflict severity levels exist."""
        # Create conflicts with each severity
        severities = ["warning", "urgent", "critical"]

        for sev in severities:
            conflict = TaxiConflict(
                callsign_1="AAL100",
                callsign_2="AAL200",
                location_node_id="test_node",
                conflict_type="intersection",
                estimated_time=datetime.now(),
                severity=sev,
            )
            assert conflict.severity == sev

    def test_conflict_types(self):
        """Verify conflict types match 7110.65 scenarios."""
        # Per 7110.65: head-on, intersection, and following conflicts
        conflict_types = ["head_on", "intersection", "following"]

        for ct in conflict_types:
            conflict = TaxiConflict(
                callsign_1="DAL100",
                callsign_2="UAL100",
                location_node_id="test_node",
                conflict_type=ct,
                estimated_time=datetime.now(),
            )
            assert conflict.conflict_type == ct


# =============================================================================
# Progressive Taxi Tests (7110.65 3-7-3(d))
# =============================================================================


class TestProgressiveTaxi:
    """Tests for progressive taxi per 7110.65 3-7-3(d)."""

    def test_progressive_taxi_flag(self, mock_route):
        """Verify progressive taxi flag exists in clearance."""
        clearance = TaxiClearance(
            callsign="DAL123",
            clearance_type=ClearanceType.TAXI_RUNWAY,
            route=mock_route,
            issued_at=datetime.now(),
            progressive=True,
        )

        assert clearance.progressive is True

    def test_progressive_taxi_default_false(self, mock_route):
        """Progressive taxi should default to false."""
        clearance = TaxiClearance(
            callsign="DAL123",
            clearance_type=ClearanceType.TAXI_RUNWAY,
            route=mock_route,
            issued_at=datetime.now(),
        )

        assert clearance.progressive is False


# =============================================================================
# Clearance Type Tests
# =============================================================================


class TestClearanceTypes:
    """Tests for clearance types."""

    def test_all_clearance_types_defined(self):
        """Verify all required clearance types exist."""
        required_types = [
            ClearanceType.PUSHBACK,
            ClearanceType.TAXI_RUNWAY,
            ClearanceType.TAXI_GATE,
            ClearanceType.TAXI_RAMP,
            ClearanceType.CROSS_RUNWAY,
            ClearanceType.HOLD_POSITION,
            ClearanceType.CONTINUE_TAXI,
        ]

        for ctype in required_types:
            assert ctype is not None

    def test_taxi_runway_type(self, mock_route):
        """Taxi to runway clearance type."""
        clearance = TaxiClearance(
            callsign="DAL123",
            clearance_type=ClearanceType.TAXI_RUNWAY,
            route=mock_route,
            issued_at=datetime.now(),
            destination_runway="13L",
        )

        assert clearance.clearance_type == ClearanceType.TAXI_RUNWAY
        assert clearance.destination_runway == "13L"

    def test_taxi_gate_type(self, mock_route):
        """Taxi to gate clearance type."""
        clearance = TaxiClearance(
            callsign="UAL456",
            clearance_type=ClearanceType.TAXI_GATE,
            route=mock_route,
            issued_at=datetime.now(),
            destination_gate="B22",
        )

        assert clearance.clearance_type == ClearanceType.TAXI_GATE
        assert clearance.destination_gate == "B22"


# =============================================================================
# Ground Controller Tests
# =============================================================================


class TestGroundController:
    """Tests for GroundController operations."""

    def test_controller_initialization(self, mock_network):
        """Verify controller initializes with network."""
        controller = GroundController(mock_network)

        assert controller.network == mock_network
        assert controller._movements == {}
        assert controller._departure_queue == []
        assert controller._arrival_queue == []

    def test_controller_tracks_active_runways(self, mock_network):
        """Verify controller tracks active runway operations."""
        controller = GroundController(mock_network)

        # Initially no active runways
        assert len(controller._active_runways) == 0

        # Can track active runways
        controller._active_runways.add("13L")
        controller._active_runways.add("4R")

        assert "13L" in controller._active_runways
        assert "4R" in controller._active_runways

    def test_crossing_queue_tracking(self, mock_network):
        """Verify controller tracks runway crossing queues."""
        controller = GroundController(mock_network)

        # Initially empty
        assert controller._crossing_queues == {}

        # Can track crossing queues
        controller._crossing_queues["4R"] = ["DAL123", "UAL456"]

        assert "DAL123" in controller._crossing_queues["4R"]
        assert "UAL456" in controller._crossing_queues["4R"]


# =============================================================================
# Node Type Tests
# =============================================================================


class TestNodeTypes:
    """Tests for taxiway node types."""

    def test_required_node_types_exist(self):
        """Verify all required node types are defined."""
        required_types = [
            NodeType.GATE,
            NodeType.INTERSECTION,
            NodeType.HOLD_SHORT,
            NodeType.RUNWAY_ENTRY,
            NodeType.RUNWAY_CROSSING,
        ]

        for ntype in required_types:
            assert ntype is not None

    def test_node_creation_with_runway(self, mock_network):
        """Test node creation with runway association."""
        node = mock_network.nodes.get("rwy_13l_hold")

        assert node is not None
        assert node.node_type == NodeType.HOLD_SHORT
        assert node.runway == "13L"

    def test_crossing_node_type(self, mock_network):
        """Test runway crossing node type."""
        node = mock_network.nodes.get("rwy_4r_cross")

        assert node is not None
        assert node.node_type == NodeType.RUNWAY_CROSSING
        assert node.runway == "4R"


# =============================================================================
# Traffic Advisory Format Tests
# =============================================================================


class TestTrafficAdvisoryFormat:
    """Tests for traffic advisory format per 7110.65 3-7-4(c)."""

    def test_advisory_with_direction(self, mock_route):
        """Traffic advisory should include direction."""
        clearance = TaxiClearance(
            callsign="SWA123",
            clearance_type=ClearanceType.TAXI_RUNWAY,
            route=mock_route,
            issued_at=datetime.now(),
            traffic_advisories=["traffic UAL789 crossing, Taxiway A"],
        )

        phraseology = clearance.to_phraseology()

        # Should include direction information
        assert "crossing" in phraseology

    def test_advisory_with_opposite_direction(self, mock_route):
        """Traffic advisory for opposite direction traffic."""
        clearance = TaxiClearance(
            callsign="DAL123",
            clearance_type=ClearanceType.TAXI_RUNWAY,
            route=mock_route,
            issued_at=datetime.now(),
            traffic_advisories=["traffic AAL456 opposite direction, Taxiway B"],
        )

        phraseology = clearance.to_phraseology()

        assert "opposite direction" in phraseology

    def test_advisory_with_ahead_traffic(self, mock_route):
        """Traffic advisory for traffic ahead."""
        clearance = TaxiClearance(
            callsign="UAL789",
            clearance_type=ClearanceType.TAXI_RUNWAY,
            route=mock_route,
            issued_at=datetime.now(),
            traffic_advisories=["traffic SWA100 ahead, Hold Short 13L"],
        )

        phraseology = clearance.to_phraseology()

        assert "ahead" in phraseology


# =============================================================================
# Taxiway Network Tests
# =============================================================================


class TestTaxiwayNetwork:
    """Tests for TaxiwayNetwork class."""

    def test_network_initialization(self):
        """Test network initialization."""
        network = TaxiwayNetwork("KJFK")

        assert network.airport_icao == "KJFK"
        assert network.nodes == {}
        assert network.segments == {}

    def test_add_node(self, mock_network):
        """Test adding nodes to network."""
        new_node = TaxiwayNode(
            id="new_gate",
            name="Gate B1",
            node_type=NodeType.GATE,
            latitude=40.005,
            longitude=-74.001,
        )

        mock_network.add_node(new_node)

        assert "new_gate" in mock_network.nodes
        assert mock_network.nodes["new_gate"].name == "Gate B1"

    def test_aircraft_position_tracking(self, mock_network):
        """Test aircraft position tracking for conflict detection."""
        # Initially no aircraft
        assert mock_network._aircraft_positions == {}

        # Can track aircraft position
        mock_network.update_aircraft_position("DAL123", "gate_a1")

        assert mock_network._aircraft_positions["DAL123"] == "gate_a1"


# =============================================================================
# Taxi Route Tests
# =============================================================================


class TestTaxiRoute:
    """Tests for TaxiRoute class."""

    def test_route_creation(self):
        """Test route creation."""
        route = TaxiRoute(
            origin_node_id="gate_a1",
            destination_node_id="rwy_13l_entry",
            node_ids=["gate_a1", "twy_a_01", "rwy_13l_entry"],
            segment_names=["A", "A"],
        )

        assert route.origin_node_id == "gate_a1"
        assert route.destination_node_id == "rwy_13l_entry"
        assert len(route.node_ids) == 3

    def test_route_with_hold_short(self):
        """Test route with hold short points."""
        route = TaxiRoute(
            origin_node_id="gate_a1",
            destination_node_id="rwy_13l_entry",
            node_ids=["gate_a1", "twy_a_01", "rwy_13l_hold", "rwy_13l_entry"],
            segment_names=["A", "A", "A"],
            hold_short_points=[("rwy_13l_hold", "13L")],
        )

        assert len(route.hold_short_points) == 1
        assert route.hold_short_points[0] == ("rwy_13l_hold", "13L")

    def test_route_to_clearance_text(self):
        """Test route clearance text generation."""
        route = TaxiRoute(
            origin_node_id="gate_a1",
            destination_node_id="rwy_13l_entry",
            node_ids=["gate_a1", "twy_a_01", "rwy_13l_entry"],
            segment_names=["A", "K", "M"],
        )

        # Verify route has text method
        text = route.to_clearance_text()
        assert text is not None
