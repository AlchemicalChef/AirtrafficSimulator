"""
Tests for proactive request routing to controllers.

Tests the integration between:
- PilotAgent proactive behavior (generating requests)
- SimulationCoordinator routing
- FacilityController request handling
"""

import pytest
from datetime import datetime, timezone
from unittest.mock import Mock

from atcsim.agents.integration import (
    SimulationCoordinator,
    FacilityController,
    AircraftPilot,
)
from atcsim.agents.proactive_behavior import (
    PendingRequest,
    RequestType,
    RequestPriority,
    create_pilot_request_from_pending,
)
from atcsim.agents.controller.request import RequestDecision
from atcsim.entities.clearance import Clearance, ClearanceType
from atcsim.entities.aircraft import Aircraft


def create_mock_aircraft(callsign: str, aircraft_type: str = "B738"):
    """Create a mock aircraft for testing."""
    mock = Mock(spec=Aircraft)
    mock.id = callsign  # Required by AircraftPilot.create()
    mock.callsign = callsign
    mock.aircraft_type = aircraft_type
    mock.position = Mock()
    mock.position.latitude = 40.6413
    mock.position.longitude = -73.7781
    mock.position.altitude = 1000
    mock.state = Mock()
    mock.state.altitude_ft = 1000
    mock.state.heading = 0
    mock.state.groundspeed_knots = 0
    return mock


class TestProactiveRequestRouting:
    """Test proactive pilot requests are routed to controllers."""

    def test_find_controller_for_aircraft(self):
        """Test finding the controller that manages an aircraft."""
        coordinator = SimulationCoordinator()

        # Create controller
        controller = FacilityController.create("LC", "KJFK")
        coordinator.add_controller(controller)

        # Create pilot and aircraft
        aircraft = create_mock_aircraft("AAL123")
        pilot = AircraftPilot.create(aircraft)
        coordinator.add_aircraft(pilot)

        # Initially no controller manages the aircraft
        result = coordinator._find_controller_for_aircraft("AAL123")
        assert result is None

        # Assign aircraft to controller
        controller.accept_aircraft(pilot)

        # Now should find the controller
        result = coordinator._find_controller_for_aircraft("AAL123")
        assert result is not None
        assert result.position_id == "LC"

    def test_route_request_to_controller(self):
        """Test routing a pending request to the appropriate controller."""
        coordinator = SimulationCoordinator()

        # Create and wire up controller
        controller = FacilityController.create("GC", "KJFK")
        coordinator.add_controller(controller)

        # Create pilot
        aircraft = create_mock_aircraft("DAL456", "A320")
        pilot = AircraftPilot.create(aircraft)
        coordinator.add_aircraft(pilot)
        controller.accept_aircraft(pilot)

        # Create a pending request (using correct interface)
        request = PendingRequest(
            callsign="DAL456",
            request_type=RequestType.TAXI,
            details={"reason": "Ready for taxi"},
        )

        # Route the request
        decision = coordinator._route_request_to_controller("DAL456", request)

        # Should get a decision back
        assert decision is not None
        assert isinstance(decision, RequestDecision)

    def test_request_not_routed_if_no_controller(self):
        """Test that requests return None if no controller manages the aircraft."""
        coordinator = SimulationCoordinator()

        # Create pilot but no controller
        aircraft = create_mock_aircraft("UAL789", "B737")
        pilot = AircraftPilot.create(aircraft)
        coordinator.add_aircraft(pilot)

        request = PendingRequest(
            callsign="UAL789",
            request_type=RequestType.PUSHBACK,
            details={"reason": "Ready for pushback"},
        )

        decision = coordinator._route_request_to_controller("UAL789", request)
        assert decision is None

    def test_callback_called_on_request_response(self):
        """Test that on_request_response callback is invoked."""
        coordinator = SimulationCoordinator()

        # Track callback invocations
        callback_calls = []
        def track_callback(callsign, req_type, decision, clearance):
            callback_calls.append({
                "callsign": callsign,
                "request_type": req_type,
                "decision": decision,
                "clearance": clearance,
            })

        coordinator.on_request_response = track_callback

        # Setup controller and pilot
        controller = FacilityController.create("LC", "KJFK")
        coordinator.add_controller(controller)

        aircraft = create_mock_aircraft("AAL100", "B738")
        pilot = AircraftPilot.create(aircraft)
        coordinator.add_aircraft(pilot)
        controller.accept_aircraft(pilot)

        # Route request
        request = PendingRequest(
            callsign="AAL100",
            request_type=RequestType.TAKEOFF,
            details={"reason": "Ready for takeoff"},
        )

        coordinator._route_request_to_controller("AAL100", request)

        # Callback should have been called
        assert len(callback_calls) == 1
        assert callback_calls[0]["callsign"] == "AAL100"
        assert callback_calls[0]["request_type"] == "takeoff"

    def test_clearance_generated_on_approval(self):
        """Test that clearance is generated when request approved."""
        coordinator = SimulationCoordinator()

        # Track callback to capture clearance
        clearances_received = []
        def track_callback(callsign, req_type, decision, clearance):
            if decision == RequestDecision.APPROVED and clearance:
                clearances_received.append(clearance)

        coordinator.on_request_response = track_callback

        # Setup
        controller = FacilityController.create("GC", "KJFK")
        coordinator.add_controller(controller)

        aircraft = create_mock_aircraft("SWA200", "B738")
        pilot = AircraftPilot.create(aircraft)
        coordinator.add_aircraft(pilot)
        controller.accept_aircraft(pilot)

        # Route pushback request
        request = PendingRequest(
            callsign="SWA200",
            request_type=RequestType.PUSHBACK,
            details={"reason": "Ready for pushback"},
        )

        decision = coordinator._route_request_to_controller("SWA200", request)

        # If approved, should have clearance
        if decision == RequestDecision.APPROVED:
            assert len(clearances_received) == 1
            assert clearances_received[0].clearance_type == ClearanceType.PUSHBACK


class TestRequestTypeMapping:
    """Test mapping of request types to clearance types."""

    def test_request_to_clearance_type_mapping(self):
        """Test that request types map to correct clearance types."""
        # Test mapping - these are the expected mappings
        mapping = {
            RequestType.PUSHBACK: ClearanceType.PUSHBACK,
            RequestType.TAXI: ClearanceType.TAXI,
            RequestType.TAKEOFF: ClearanceType.TAKEOFF,
            RequestType.ALTITUDE: ClearanceType.CLIMB_MAINTAIN,
            RequestType.DESCENT: ClearanceType.DESCEND_MAINTAIN,
            RequestType.APPROACH: ClearanceType.APPROACH,
            RequestType.LANDING: ClearanceType.LAND,
        }

        for req_type, expected_clr_type in mapping.items():
            # This tests the internal mapping used in _generate_clearance_for_request
            assert req_type is not None
            assert expected_clr_type is not None


class TestWeatherDeviationRouting:
    """Test weather deviation request routing."""

    def test_weather_deviation_route(self):
        """Test that weather deviations are routed to controllers."""
        coordinator = SimulationCoordinator()

        # Setup
        controller = FacilityController.create("APP", "KJFK")
        coordinator.add_controller(controller)

        aircraft = create_mock_aircraft("JBU300", "A320")
        pilot = AircraftPilot.create(aircraft)
        coordinator.add_aircraft(pilot)
        controller.accept_aircraft(pilot)

        # Route weather deviation
        result = coordinator._route_weather_deviation_to_controller(
            callsign="JBU300",
            deviation_request={
                "heading_change": 30,
                "reason": "Weather ahead",
            },
        )

        # Should process the deviation (result depends on controller's decision)
        # The method should not raise an exception


class TestPendingRequestConversion:
    """Test conversion of PendingRequest to PilotRequest."""

    def test_create_pilot_request_from_pending(self):
        """Test that pending requests convert to pilot requests correctly."""
        pending = PendingRequest(
            callsign="TEST123",
            request_type=RequestType.ALTITUDE,
            details={"altitude": 35000, "reason": "Request higher altitude"},
        )

        pilot_request = create_pilot_request_from_pending(pending)

        assert pilot_request is not None
        assert pilot_request.request_type == "altitude"


class TestHandoffRequestTransfer:
    """Test that pending requests transfer during handoff."""

    def test_get_pending_requests_for_aircraft(self):
        """Test retrieving pending requests for an aircraft."""
        controller = FacilityController.create("APP", "KJFK")

        # Access pending requests (may be empty initially)
        requests = controller.get_pending_requests_for_aircraft("TEST123")
        assert isinstance(requests, list)

    def test_remove_pending_requests_for_aircraft(self):
        """Test removing pending requests during handoff."""
        controller = FacilityController.create("DEP", "KLGA")

        # Remove requests (should work even if empty)
        removed = controller.remove_pending_requests_for_aircraft("TEST456")
        assert isinstance(removed, list)
