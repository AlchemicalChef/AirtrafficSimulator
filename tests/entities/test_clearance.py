"""
Tests for the Clearance module.

Tests cover:
- ClearanceType enum
- ClearanceStatus enum
- Clearance dataclass and operations
- ClearanceDelivery manager
"""

from datetime import datetime, timedelta

import pytest

from atcsim.entities.clearance import (
    Clearance,
    ClearanceDelivery,
    ClearanceStatus,
    ClearanceType,
)


class TestClearanceType:
    """Tests for ClearanceType enum."""

    def test_ifr_clearances_exist(self):
        """Test IFR clearance types exist."""
        assert ClearanceType.IFR_CLEARANCE is not None
        assert ClearanceType.IFR_RELEASE is not None

    def test_ground_movement_clearances_exist(self):
        """Test ground movement clearance types exist."""
        assert ClearanceType.PUSHBACK is not None
        assert ClearanceType.TAXI is not None
        assert ClearanceType.HOLD_SHORT is not None
        assert ClearanceType.CROSS_RUNWAY is not None
        assert ClearanceType.LINE_UP_WAIT is not None

    def test_takeoff_landing_clearances_exist(self):
        """Test takeoff/landing clearance types exist."""
        assert ClearanceType.TAKEOFF is not None
        assert ClearanceType.LAND is not None
        assert ClearanceType.TOUCH_AND_GO is not None
        assert ClearanceType.STOP_AND_GO is not None
        assert ClearanceType.LOW_APPROACH is not None
        assert ClearanceType.OPTION is not None

    def test_altitude_clearances_exist(self):
        """Test altitude clearance types exist."""
        assert ClearanceType.CLIMB_MAINTAIN is not None
        assert ClearanceType.DESCEND_MAINTAIN is not None
        assert ClearanceType.CROSS_AT is not None
        assert ClearanceType.MAINTAIN is not None

    def test_heading_routing_clearances_exist(self):
        """Test heading/routing clearance types exist."""
        assert ClearanceType.HEADING is not None
        assert ClearanceType.TURN is not None
        assert ClearanceType.DIRECT is not None
        assert ClearanceType.RESUME_NAVIGATION is not None

    def test_speed_clearances_exist(self):
        """Test speed clearance types exist."""
        assert ClearanceType.SPEED is not None
        assert ClearanceType.REDUCE_SPEED is not None
        assert ClearanceType.INCREASE_SPEED is not None
        assert ClearanceType.RESUME_SPEED is not None

    def test_approach_clearances_exist(self):
        """Test approach clearance types exist."""
        assert ClearanceType.APPROACH is not None
        assert ClearanceType.VISUAL_APPROACH is not None
        assert ClearanceType.CONTACT_APPROACH is not None

    def test_holding_clearances_exist(self):
        """Test holding clearance types exist."""
        assert ClearanceType.HOLD is not None
        assert ClearanceType.CANCEL_HOLD is not None

    def test_frequency_clearances_exist(self):
        """Test frequency clearance types exist."""
        assert ClearanceType.CONTACT is not None
        assert ClearanceType.MONITOR is not None

    def test_misc_clearances_exist(self):
        """Test miscellaneous clearance types exist."""
        assert ClearanceType.SQUAWK is not None
        assert ClearanceType.IDENT is not None
        assert ClearanceType.ALTITUDE_RESTRICTION_CANCEL is not None
        assert ClearanceType.SPEED_RESTRICTION_CANCEL is not None

    def test_clearance_type_count(self):
        """Test total number of clearance types."""
        assert len(ClearanceType) >= 30


class TestClearanceStatus:
    """Tests for ClearanceStatus enum."""

    def test_all_statuses_exist(self):
        """Test all clearance statuses exist."""
        assert ClearanceStatus.ISSUED is not None
        assert ClearanceStatus.READ_BACK is not None
        assert ClearanceStatus.ACKNOWLEDGED is not None
        assert ClearanceStatus.IN_PROGRESS is not None
        assert ClearanceStatus.COMPLETED is not None
        assert ClearanceStatus.AMENDED is not None
        assert ClearanceStatus.CANCELLED is not None
        assert ClearanceStatus.REJECTED is not None

    def test_status_count(self):
        """Test number of clearance statuses."""
        assert len(ClearanceStatus) == 8


class TestClearance:
    """Tests for Clearance dataclass."""

    def test_default_clearance(self):
        """Test clearance with defaults."""
        clearance = Clearance()

        assert clearance.id is not None
        assert clearance.clearance_type == ClearanceType.IFR_CLEARANCE
        assert clearance.status == ClearanceStatus.ISSUED
        assert clearance.aircraft_callsign == ""
        assert clearance.restrictions == []

    def test_clearance_with_values(self):
        """Test clearance with specified values."""
        clearance = Clearance(
            clearance_type=ClearanceType.TAKEOFF,
            aircraft_callsign="AAL123",
            issued_by="KJFK_TWR",
            runway="31L",
            heading=330,
        )

        assert clearance.clearance_type == ClearanceType.TAKEOFF
        assert clearance.aircraft_callsign == "AAL123"
        assert clearance.issued_by == "KJFK_TWR"
        assert clearance.runway == "31L"
        assert clearance.heading == 330

    def test_clearance_unique_ids(self):
        """Test that clearances have unique IDs."""
        c1 = Clearance()
        c2 = Clearance()

        assert c1.id != c2.id

    def test_mark_read_back(self):
        """Test marking clearance as read back."""
        clearance = Clearance()
        assert clearance.status == ClearanceStatus.ISSUED
        assert clearance.read_back_at is None

        clearance.mark_read_back(correct=True)

        assert clearance.status == ClearanceStatus.READ_BACK
        assert clearance.read_back_at is not None
        assert clearance.readback_correct is True

    def test_mark_read_back_incorrect(self):
        """Test marking clearance as read back incorrectly."""
        clearance = Clearance()
        clearance.mark_read_back(correct=False)

        assert clearance.status == ClearanceStatus.READ_BACK
        assert clearance.readback_correct is False

    def test_mark_acknowledged(self):
        """Test marking clearance as acknowledged."""
        clearance = Clearance()
        clearance.mark_acknowledged()

        assert clearance.status == ClearanceStatus.ACKNOWLEDGED

    def test_mark_in_progress(self):
        """Test marking clearance as in progress."""
        clearance = Clearance()
        clearance.mark_in_progress()

        assert clearance.status == ClearanceStatus.IN_PROGRESS

    def test_mark_completed(self):
        """Test marking clearance as completed."""
        clearance = Clearance()
        assert clearance.completed_at is None

        clearance.mark_completed()

        assert clearance.status == ClearanceStatus.COMPLETED
        assert clearance.completed_at is not None

    def test_cancel(self):
        """Test cancelling clearance."""
        clearance = Clearance()
        clearance.cancel()

        assert clearance.status == ClearanceStatus.CANCELLED

    def test_repr(self):
        """Test string representation."""
        clearance = Clearance(
            clearance_type=ClearanceType.TAKEOFF,
            aircraft_callsign="AAL123",
        )

        repr_str = repr(clearance)
        assert "TAKEOFF" in repr_str
        assert "AAL123" in repr_str
        assert "ISSUED" in repr_str


class TestClearancePhaseology:
    """Tests for clearance to phraseology conversion."""

    def test_takeoff_clearance_phraseology(self):
        """Test takeoff clearance phraseology."""
        clearance = Clearance(
            clearance_type=ClearanceType.TAKEOFF,
            aircraft_callsign="AAL123",
            runway="31L",
        )

        phrase = clearance.to_phraseology()

        assert "AAL123" in phrase
        assert "runway 31L" in phrase
        assert "cleared for takeoff" in phrase

    def test_takeoff_with_heading_phraseology(self):
        """Test takeoff clearance with heading."""
        clearance = Clearance(
            clearance_type=ClearanceType.TAKEOFF,
            aircraft_callsign="DAL456",
            runway="22R",
            heading=270,
        )

        phrase = clearance.to_phraseology()

        assert "fly heading 270" in phrase
        assert "cleared for takeoff" in phrase

    def test_landing_clearance_phraseology(self):
        """Test landing clearance phraseology."""
        clearance = Clearance(
            clearance_type=ClearanceType.LAND,
            aircraft_callsign="UAL789",
            runway="13R",
        )

        phrase = clearance.to_phraseology()

        assert "UAL789" in phrase
        assert "runway 13R" in phrase
        assert "cleared to land" in phrase

    def test_climb_maintain_phraseology(self):
        """Test climb and maintain phraseology."""
        clearance = Clearance(
            clearance_type=ClearanceType.CLIMB_MAINTAIN,
            aircraft_callsign="AAL123",
            altitude=10000,
        )

        phrase = clearance.to_phraseology()

        assert "climb and maintain" in phrase
        assert "10000" in phrase

    def test_climb_maintain_flight_level(self):
        """Test climb and maintain with flight level."""
        clearance = Clearance(
            clearance_type=ClearanceType.CLIMB_MAINTAIN,
            aircraft_callsign="AAL123",
            altitude=35000,
        )

        phrase = clearance.to_phraseology()

        assert "flight level 350" in phrase

    def test_descend_maintain_phraseology(self):
        """Test descend and maintain phraseology."""
        clearance = Clearance(
            clearance_type=ClearanceType.DESCEND_MAINTAIN,
            aircraft_callsign="DAL456",
            altitude=6000,
        )

        phrase = clearance.to_phraseology()

        assert "descend and maintain" in phrase
        assert "6000" in phrase

    def test_heading_phraseology(self):
        """Test fly heading phraseology."""
        clearance = Clearance(
            clearance_type=ClearanceType.HEADING,
            aircraft_callsign="AAL123",
            heading=90,
        )

        phrase = clearance.to_phraseology()

        assert "fly heading 090" in phrase

    def test_turn_phraseology(self):
        """Test turn phraseology."""
        clearance = Clearance(
            clearance_type=ClearanceType.TURN,
            aircraft_callsign="AAL123",
            heading=270,
        )

        phrase = clearance.to_phraseology()

        assert "turn" in phrase
        assert "heading 270" in phrase

    def test_direct_phraseology(self):
        """Test proceed direct phraseology."""
        clearance = Clearance(
            clearance_type=ClearanceType.DIRECT,
            aircraft_callsign="AAL123",
            fix="CAMRN",
        )

        phrase = clearance.to_phraseology()

        assert "proceed direct CAMRN" in phrase

    def test_speed_phraseology(self):
        """Test maintain speed phraseology."""
        clearance = Clearance(
            clearance_type=ClearanceType.SPEED,
            aircraft_callsign="AAL123",
            speed=250,
        )

        phrase = clearance.to_phraseology()

        assert "maintain 250 knots" in phrase

    def test_approach_phraseology(self):
        """Test approach clearance phraseology."""
        clearance = Clearance(
            clearance_type=ClearanceType.APPROACH,
            aircraft_callsign="AAL123",
            approach="ILS RWY 31L",
            runway="31L",
        )

        phrase = clearance.to_phraseology()

        assert "cleared ILS RWY 31L approach" in phrase
        assert "runway 31L" in phrase

    def test_hold_phraseology(self):
        """Test hold clearance phraseology."""
        clearance = Clearance(
            clearance_type=ClearanceType.HOLD,
            aircraft_callsign="AAL123",
            hold_fix="CAMRN",
            hold_direction="LEFT",
            hold_inbound_course=270,
        )

        phrase = clearance.to_phraseology()

        assert "hold LEFT at CAMRN" in phrase
        assert "270 inbound" in phrase

    def test_hold_as_published(self):
        """Test hold as published phraseology."""
        clearance = Clearance(
            clearance_type=ClearanceType.HOLD,
            aircraft_callsign="AAL123",
            hold_fix="ROBER",
            hold_direction="RIGHT",
        )

        phrase = clearance.to_phraseology()

        assert "hold RIGHT at ROBER" in phrase
        assert "as published" in phrase

    def test_taxi_phraseology(self):
        """Test taxi clearance phraseology."""
        clearance = Clearance(
            clearance_type=ClearanceType.TAXI,
            aircraft_callsign="AAL123",
            runway="31L",
            taxi_route=["A", "K"],
        )

        phrase = clearance.to_phraseology()

        assert "taxi to 31L" in phrase
        assert "via A K" in phrase

    def test_taxi_no_route_phraseology(self):
        """Test taxi clearance without specific route."""
        clearance = Clearance(
            clearance_type=ClearanceType.TAXI,
            aircraft_callsign="AAL123",
            runway="22R",
        )

        phrase = clearance.to_phraseology()

        assert "taxi to 22R" in phrase

    def test_contact_phraseology(self):
        """Test contact frequency phraseology."""
        clearance = Clearance(
            clearance_type=ClearanceType.CONTACT,
            aircraft_callsign="AAL123",
            issued_by="New York Approach",
            frequency="125.9",
        )

        phrase = clearance.to_phraseology()

        assert "contact New York Approach 125.9" in phrase

    def test_squawk_phraseology(self):
        """Test squawk code phraseology."""
        clearance = Clearance(
            clearance_type=ClearanceType.SQUAWK,
            aircraft_callsign="AAL123",
            squawk_code="4523",
        )

        phrase = clearance.to_phraseology()

        assert "squawk 4523" in phrase

    def test_ifr_clearance_phraseology(self):
        """Test full IFR clearance phraseology."""
        clearance = Clearance(
            clearance_type=ClearanceType.IFR_CLEARANCE,
            aircraft_callsign="AAL123",
            fix="KLAX",
            altitude=35000,
            squawk_code="4523",
        )

        phrase = clearance.to_phraseology()

        assert "cleared to" in phrase
        assert "KLAX" in phrase or "destination" in phrase

    def test_phraseology_with_restrictions(self):
        """Test phraseology includes restrictions."""
        clearance = Clearance(
            clearance_type=ClearanceType.CLIMB_MAINTAIN,
            aircraft_callsign="AAL123",
            altitude=10000,
            restrictions=["cross BUZRD at or above 5000", "expect higher in 10 miles"],
        )

        phrase = clearance.to_phraseology()

        assert "cross BUZRD at or above 5000" in phrase
        assert "expect higher in 10 miles" in phrase

    def test_format_altitude_below_18000(self):
        """Test altitude formatting below FL180."""
        clearance = Clearance()
        result = clearance._format_altitude(10000)
        assert result == "10000"

    def test_format_altitude_at_flight_level(self):
        """Test altitude formatting at flight level."""
        clearance = Clearance()
        result = clearance._format_altitude(35000)
        assert result == "flight level 350"

    def test_format_altitude_none(self):
        """Test altitude formatting with None."""
        clearance = Clearance()
        result = clearance._format_altitude(None)
        assert result == ""


class TestClearanceDelivery:
    """Tests for ClearanceDelivery manager."""

    @pytest.fixture
    def delivery(self):
        """Create a ClearanceDelivery instance."""
        return ClearanceDelivery(facility="KJFK_CLR")

    def test_initialization(self, delivery):
        """Test ClearanceDelivery initializes correctly."""
        assert delivery.facility == "KJFK_CLR"
        assert delivery.active_clearances == {}
        assert delivery.clearance_history == []

    def test_issue_clearance(self, delivery):
        """Test issuing a clearance."""
        clearance = Clearance(
            clearance_type=ClearanceType.IFR_CLEARANCE,
            aircraft_callsign="AAL123",
        )

        clearance_id, error = delivery.issue(clearance, validate=False)

        assert clearance_id == clearance.id
        assert error is None
        assert "AAL123" in delivery.active_clearances
        assert delivery.active_clearances["AAL123"] == clearance
        assert clearance in delivery.clearance_history

    def test_issue_multiple_clearances(self, delivery):
        """Test issuing multiple clearances to different aircraft."""
        c1 = Clearance(clearance_type=ClearanceType.IFR_CLEARANCE, aircraft_callsign="AAL123")
        c2 = Clearance(clearance_type=ClearanceType.IFR_CLEARANCE, aircraft_callsign="DAL456")

        delivery.issue(c1, validate=False)
        delivery.issue(c2, validate=False)

        assert len(delivery.active_clearances) == 2
        assert len(delivery.clearance_history) == 2

    def test_issue_amends_existing(self, delivery):
        """Test issuing clearance amends existing active clearance."""
        original = Clearance(
            clearance_type=ClearanceType.CLIMB_MAINTAIN,
            aircraft_callsign="AAL123",
            altitude=10000,
        )
        delivery.issue(original, validate=False)

        amended = Clearance(
            clearance_type=ClearanceType.CLIMB_MAINTAIN,
            aircraft_callsign="AAL123",
            altitude=15000,
        )
        delivery.issue(amended, validate=False)

        assert original.status == ClearanceStatus.AMENDED
        assert original.amended_by_clearance_id == amended.id
        assert amended.amends_clearance_id == original.id
        assert delivery.active_clearances["AAL123"] == amended

    def test_issue_after_completion(self, delivery):
        """Test issuing new clearance after previous completed."""
        original = Clearance(
            clearance_type=ClearanceType.TAKEOFF,
            aircraft_callsign="AAL123",
        )
        delivery.issue(original, validate=False)
        original.mark_completed()

        new_clearance = Clearance(
            clearance_type=ClearanceType.CLIMB_MAINTAIN,
            aircraft_callsign="AAL123",
            altitude=10000,
        )
        delivery.issue(new_clearance, validate=False)

        # Original should not be amended (it was completed)
        assert original.status == ClearanceStatus.COMPLETED
        assert new_clearance.amends_clearance_id is None

    def test_issue_after_cancellation(self, delivery):
        """Test issuing new clearance after previous cancelled."""
        original = Clearance(
            clearance_type=ClearanceType.TAXI,
            aircraft_callsign="AAL123",
        )
        delivery.issue(original, validate=False)
        original.cancel()

        new_clearance = Clearance(
            clearance_type=ClearanceType.TAXI,
            aircraft_callsign="AAL123",
        )
        delivery.issue(new_clearance, validate=False)

        # Original should not be amended (it was cancelled)
        assert original.status == ClearanceStatus.CANCELLED
        assert new_clearance.amends_clearance_id is None

    def test_get_active(self, delivery):
        """Test getting active clearance."""
        clearance = Clearance(
            clearance_type=ClearanceType.TAXI,
            aircraft_callsign="AAL123",
        )
        delivery.issue(clearance, validate=False)

        result = delivery.get_active("AAL123")

        assert result == clearance

    def test_get_active_nonexistent(self, delivery):
        """Test getting active clearance for aircraft without one."""
        result = delivery.get_active("UNKNOWN")
        assert result is None

    def test_cancel_clearance(self, delivery):
        """Test cancelling clearance via delivery."""
        clearance = Clearance(
            clearance_type=ClearanceType.TAXI,
            aircraft_callsign="AAL123",
        )
        delivery.issue(clearance, validate=False)

        result = delivery.cancel("AAL123")

        assert result == clearance
        assert clearance.status == ClearanceStatus.CANCELLED

    def test_cancel_nonexistent(self, delivery):
        """Test cancelling clearance for aircraft without one."""
        result = delivery.cancel("UNKNOWN")
        assert result is None

    def test_complete_clearance(self, delivery):
        """Test completing clearance via delivery."""
        clearance = Clearance(
            clearance_type=ClearanceType.TAKEOFF,
            aircraft_callsign="AAL123",
        )
        delivery.issue(clearance, validate=False)

        result = delivery.complete("AAL123")

        assert result == clearance
        assert clearance.status == ClearanceStatus.COMPLETED
        assert clearance.completed_at is not None

    def test_complete_nonexistent(self, delivery):
        """Test completing clearance for aircraft without one."""
        result = delivery.complete("UNKNOWN")
        assert result is None

    def test_history_preserved(self, delivery):
        """Test that clearance history is preserved."""
        c1 = Clearance(clearance_type=ClearanceType.TAXI, aircraft_callsign="AAL123")
        c2 = Clearance(clearance_type=ClearanceType.TAKEOFF, aircraft_callsign="AAL123")
        c3 = Clearance(clearance_type=ClearanceType.CLIMB_MAINTAIN, aircraft_callsign="AAL123")

        delivery.issue(c1, validate=False)
        delivery.issue(c2, validate=False)
        delivery.issue(c3, validate=False)

        assert len(delivery.clearance_history) == 3
        assert delivery.clearance_history[0] == c1
        assert delivery.clearance_history[1] == c2
        assert delivery.clearance_history[2] == c3


class TestClearanceIntegration:
    """Integration tests for clearance workflow."""

    def test_full_clearance_lifecycle(self):
        """Test full clearance lifecycle from issue to completion."""
        delivery = ClearanceDelivery(facility="KJFK_TWR")

        # Issue takeoff clearance (skip validation for lifecycle test)
        clearance = Clearance(
            clearance_type=ClearanceType.TAKEOFF,
            aircraft_callsign="AAL123",
            issued_by="KJFK_TWR",
            runway="31L",
            heading=330,
        )
        delivery.issue(clearance, validate=False)
        assert clearance.status == ClearanceStatus.ISSUED

        # Pilot reads back
        clearance.mark_read_back(correct=True)
        assert clearance.status == ClearanceStatus.READ_BACK

        # Controller acknowledges
        clearance.mark_acknowledged()
        assert clearance.status == ClearanceStatus.ACKNOWLEDGED

        # Aircraft begins takeoff
        clearance.mark_in_progress()
        assert clearance.status == ClearanceStatus.IN_PROGRESS

        # Aircraft completes takeoff
        delivery.complete("AAL123")
        assert clearance.status == ClearanceStatus.COMPLETED

    def test_ifr_departure_sequence(self):
        """Test typical IFR departure clearance sequence."""
        delivery = ClearanceDelivery(facility="KJFK_CLR")

        # 1. IFR Clearance
        ifr = Clearance(
            clearance_type=ClearanceType.IFR_CLEARANCE,
            aircraft_callsign="AAL123",
            fix="KLAX",
            altitude=35000,
            squawk_code="4523",
        )
        delivery.issue(ifr, validate=False)
        ifr.mark_read_back()
        delivery.complete("AAL123")

        # 2. Taxi Clearance (skip validation for lifecycle test)
        taxi = Clearance(
            clearance_type=ClearanceType.TAXI,
            aircraft_callsign="AAL123",
            runway="31L",
            taxi_route=["A", "K"],
        )
        delivery.issue(taxi, validate=False)
        taxi.mark_in_progress()
        delivery.complete("AAL123")

        # 3. Takeoff Clearance (skip validation for lifecycle test)
        takeoff = Clearance(
            clearance_type=ClearanceType.TAKEOFF,
            aircraft_callsign="AAL123",
            runway="31L",
        )
        delivery.issue(takeoff, validate=False)
        takeoff.mark_in_progress()
        delivery.complete("AAL123")

        assert len(delivery.clearance_history) == 3
        assert all(c.status == ClearanceStatus.COMPLETED for c in delivery.clearance_history)
