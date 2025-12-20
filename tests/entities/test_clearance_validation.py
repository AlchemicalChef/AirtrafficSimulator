"""
Tests for ClearanceValidator - Alloy specification compliance.

Verifies that clearance validation enforces the invariants from Clearances.als:
- Clearance dependencies (takeoff requires IFR, landing requires approach)
- Clearance conflicts (no simultaneous takeoff/landing)
- Clearance authority (only controlling position can issue)
- Clearance uniqueness (one altitude/heading/speed at a time)
"""

import pytest
from datetime import datetime

from atcsim.entities.clearance import (
    Clearance,
    ClearanceType,
    ClearanceStatus,
    ClearanceDelivery,
    ClearanceValidator,
    ClearanceValidationError,
)


class TestClearanceDependencies:
    """Test clearance dependency checking (Alloy: TakeoffRequiresIFR, etc.)."""

    @pytest.fixture
    def validator(self):
        return ClearanceValidator()

    @pytest.fixture
    def delivery(self):
        return ClearanceDelivery(facility="KJFK_DEL")

    def test_takeoff_requires_ifr_clearance(self, validator):
        """Takeoff clearance should require prior IFR clearance."""
        takeoff = Clearance(
            clearance_type=ClearanceType.TAKEOFF,
            aircraft_callsign="AAL123",
            issued_by="KJFK_TWR",
            runway="13L",
        )

        # No IFR clearance - should fail
        is_valid, error = validator.validate(takeoff, {})
        assert not is_valid
        assert "IFR_CLEARANCE" in error

    def test_takeoff_succeeds_with_ifr_clearance(self, validator):
        """Takeoff should succeed when IFR clearance is present."""
        ifr = Clearance(
            clearance_type=ClearanceType.IFR_CLEARANCE,
            aircraft_callsign="AAL123",
            issued_by="KJFK_DEL",
            status=ClearanceStatus.ACKNOWLEDGED,
        )

        takeoff = Clearance(
            clearance_type=ClearanceType.TAKEOFF,
            aircraft_callsign="AAL123",
            issued_by="KJFK_TWR",
            runway="13L",
        )

        is_valid, error = validator.validate(takeoff, {"AAL123": ifr})
        assert is_valid
        assert error is None

    def test_pushback_requires_ifr_clearance(self, validator):
        """Pushback clearance should require prior IFR clearance."""
        pushback = Clearance(
            clearance_type=ClearanceType.PUSHBACK,
            aircraft_callsign="UAL456",
            issued_by="KJFK_GND",
        )

        is_valid, error = validator.validate(pushback, {})
        assert not is_valid
        assert "IFR_CLEARANCE" in error

    def test_taxi_requires_pushback(self, validator):
        """Taxi clearance should require prior pushback clearance."""
        taxi = Clearance(
            clearance_type=ClearanceType.TAXI,
            aircraft_callsign="DAL789",
            issued_by="KJFK_GND",
        )

        is_valid, error = validator.validate(taxi, {})
        assert not is_valid
        assert "PUSHBACK" in error

    def test_landing_requires_approach_clearance(self, validator):
        """Landing clearance should require prior approach clearance."""
        landing = Clearance(
            clearance_type=ClearanceType.LAND,
            aircraft_callsign="AAL123",
            issued_by="KJFK_TWR",
            runway="13L",
        )

        is_valid, error = validator.validate(landing, {})
        assert not is_valid
        assert "APPROACH" in error

    def test_landing_succeeds_with_approach_clearance(self, validator):
        """Landing should succeed when approach clearance is present."""
        approach = Clearance(
            clearance_type=ClearanceType.APPROACH,
            aircraft_callsign="AAL123",
            issued_by="N90_APP",
            approach="ILS",
            runway="13L",
            status=ClearanceStatus.ACKNOWLEDGED,
        )

        landing = Clearance(
            clearance_type=ClearanceType.LAND,
            aircraft_callsign="AAL123",
            issued_by="KJFK_TWR",
            runway="13L",
        )

        is_valid, error = validator.validate(landing, {"AAL123": approach})
        assert is_valid

    def test_touch_and_go_requires_approach(self, validator):
        """Touch-and-go requires approach clearance."""
        tng = Clearance(
            clearance_type=ClearanceType.TOUCH_AND_GO,
            aircraft_callsign="N12345",
            issued_by="KJFK_TWR",
            runway="04L",
        )

        is_valid, error = validator.validate(tng, {})
        assert not is_valid
        assert "APPROACH" in error

    def test_cancel_hold_requires_holding_clearance(self, validator):
        """Cancel hold requires prior holding clearance."""
        cancel = Clearance(
            clearance_type=ClearanceType.CANCEL_HOLD,
            aircraft_callsign="AAL123",
            issued_by="N90_APP",
        )

        is_valid, error = validator.validate(cancel, {})
        assert not is_valid
        assert "HOLD" in error


class TestClearanceConflicts:
    """Test clearance conflict detection (Alloy: NoTakeoffAndLanding, etc.)."""

    @pytest.fixture
    def validator(self):
        return ClearanceValidator()

    def test_no_simultaneous_takeoff_and_landing(self, validator):
        """Cannot have both takeoff and landing clearance."""
        landing = Clearance(
            clearance_type=ClearanceType.LAND,
            aircraft_callsign="AAL123",
            issued_by="KJFK_TWR",
            runway="13L",
            status=ClearanceStatus.ACKNOWLEDGED,
        )

        takeoff = Clearance(
            clearance_type=ClearanceType.TAKEOFF,
            aircraft_callsign="AAL123",
            issued_by="KJFK_TWR",
            runway="13L",
        )

        is_valid, error = validator._check_conflicts(
            ClearanceType.TAKEOFF,
            [landing],  # Pass as list
            "AAL123",
        )
        assert not is_valid
        assert "conflicts with" in error

    def test_takeoff_conflicts_with_touch_and_go(self, validator):
        """Takeoff conflicts with touch-and-go."""
        tng = Clearance(
            clearance_type=ClearanceType.TOUCH_AND_GO,
            aircraft_callsign="AAL123",
            issued_by="KJFK_TWR",
            status=ClearanceStatus.ACKNOWLEDGED,
        )

        is_valid, error = validator._check_conflicts(
            ClearanceType.TAKEOFF,
            [tng],  # Pass as list
            "AAL123",
        )
        assert not is_valid

    def test_visual_contact_approach_mutually_exclusive(self, validator):
        """Visual and contact approach are mutually exclusive."""
        visual = Clearance(
            clearance_type=ClearanceType.VISUAL_APPROACH,
            aircraft_callsign="AAL123",
            issued_by="N90_APP",
            status=ClearanceStatus.ACKNOWLEDGED,
        )

        is_valid, error = validator._check_conflicts(
            ClearanceType.CONTACT_APPROACH,
            [visual],  # Pass as list
            "AAL123",
        )
        assert not is_valid

    def test_only_one_runway_operation(self, validator):
        """Only one runway operation clearance at a time."""
        landing = Clearance(
            clearance_type=ClearanceType.LAND,
            aircraft_callsign="AAL123",
            issued_by="KJFK_TWR",
            status=ClearanceStatus.ACKNOWLEDGED,
        )

        is_valid, error = validator._check_conflicts(
            ClearanceType.TOUCH_AND_GO,
            [landing],  # Pass as list
            "AAL123",
        )
        assert not is_valid
        assert "runway operation" in error.lower()


class TestRunwayConflicts:
    """Test runway conflict detection across aircraft."""

    @pytest.fixture
    def validator(self):
        return ClearanceValidator()

    def test_no_takeoff_while_landing_on_same_runway(self, validator):
        """Cannot issue takeoff if another aircraft is landing on same runway."""
        landing = Clearance(
            clearance_type=ClearanceType.LAND,
            aircraft_callsign="AAL123",
            issued_by="KJFK_TWR",
            runway="13L",
            status=ClearanceStatus.ACKNOWLEDGED,
        )

        is_valid, error = validator.check_runway_conflicts(
            runway="13L",
            clearance_type=ClearanceType.TAKEOFF,
            all_clearances={"AAL123": landing},
        )
        assert not is_valid
        assert "AAL123" in error
        assert "13L" in error

    def test_landing_allowed_on_different_runway(self, validator):
        """Landing allowed when takeoff is on different runway."""
        takeoff = Clearance(
            clearance_type=ClearanceType.TAKEOFF,
            aircraft_callsign="AAL123",
            issued_by="KJFK_TWR",
            runway="13L",
            status=ClearanceStatus.ACKNOWLEDGED,
        )

        is_valid, error = validator.check_runway_conflicts(
            runway="31R",  # Different runway
            clearance_type=ClearanceType.LAND,
            all_clearances={"AAL123": takeoff},
        )
        assert is_valid

    def test_completed_clearance_no_conflict(self, validator):
        """Completed clearance should not cause conflict."""
        takeoff = Clearance(
            clearance_type=ClearanceType.TAKEOFF,
            aircraft_callsign="AAL123",
            issued_by="KJFK_TWR",
            runway="13L",
            status=ClearanceStatus.COMPLETED,  # Already completed
        )

        is_valid, error = validator.check_runway_conflicts(
            runway="13L",
            clearance_type=ClearanceType.LAND,
            all_clearances={"AAL123": takeoff},
        )
        assert is_valid


class TestClearanceAuthority:
    """Test clearance authority validation (Alloy: ClearanceFromController)."""

    @pytest.fixture
    def validator(self):
        return ClearanceValidator()

    def test_wrong_controller_rejected(self, validator):
        """Clearance from wrong controller should be rejected."""
        clearance = Clearance(
            clearance_type=ClearanceType.CLIMB_MAINTAIN,
            aircraft_callsign="AAL123",
            issued_by="ZNY_CTR",  # Center controller
            altitude=35000,
        )

        is_valid, error = validator.validate(
            clearance,
            {},
            controlling_position="N90_APP",  # But approach controls
        )
        assert not is_valid
        assert "controlling position" in error

    def test_correct_controller_accepted(self, validator):
        """Clearance from correct controller should be accepted."""
        clearance = Clearance(
            clearance_type=ClearanceType.CLIMB_MAINTAIN,
            aircraft_callsign="AAL123",
            issued_by="N90_APP",
            altitude=15000,
        )

        is_valid, error = validator.validate(
            clearance,
            {},
            controlling_position="N90_APP",
        )
        assert is_valid


class TestClearanceUniqueness:
    """Test clearance uniqueness (Alloy: SingleAltitude, SingleHeading, SingleSpeed)."""

    @pytest.fixture
    def validator(self):
        return ClearanceValidator()

    def test_only_one_altitude_clearance(self, validator):
        """Only one altitude clearance allowed at a time."""
        climb = Clearance(
            clearance_type=ClearanceType.CLIMB_MAINTAIN,
            aircraft_callsign="AAL123",
            issued_by="N90_APP",
            altitude=10000,
            status=ClearanceStatus.ACKNOWLEDGED,
        )

        is_valid, error = validator._check_uniqueness(
            ClearanceType.DESCEND_MAINTAIN,
            [climb],  # Pass as list
            "AAL123",
        )
        assert not is_valid
        assert "altitude" in error.lower()

    def test_only_one_heading_clearance(self, validator):
        """Only one heading clearance allowed at a time."""
        heading = Clearance(
            clearance_type=ClearanceType.HEADING,
            aircraft_callsign="AAL123",
            issued_by="N90_APP",
            heading=270,
            status=ClearanceStatus.ACKNOWLEDGED,
        )

        is_valid, error = validator._check_uniqueness(
            ClearanceType.TURN,
            [heading],  # Pass as list
            "AAL123",
        )
        assert not is_valid
        assert "heading" in error.lower()

    def test_only_one_speed_clearance(self, validator):
        """Only one speed clearance allowed at a time."""
        speed = Clearance(
            clearance_type=ClearanceType.SPEED,
            aircraft_callsign="AAL123",
            issued_by="N90_APP",
            speed=250,
            status=ClearanceStatus.ACKNOWLEDGED,
        )

        is_valid, error = validator._check_uniqueness(
            ClearanceType.REDUCE_SPEED,
            [speed],  # Pass as list
            "AAL123",
        )
        assert not is_valid
        assert "speed" in error.lower()


class TestClearanceDeliveryIntegration:
    """Test ClearanceDelivery integration with validation."""

    @pytest.fixture
    def delivery(self):
        return ClearanceDelivery(facility="KJFK")

    def test_issue_with_validation(self, delivery):
        """Issue should validate by default."""
        # Try to issue takeoff without IFR - should fail
        takeoff = Clearance(
            clearance_type=ClearanceType.TAKEOFF,
            aircraft_callsign="AAL123",
            issued_by="KJFK_TWR",
            runway="13L",
        )

        clearance_id, error = delivery.issue(takeoff)
        assert clearance_id == ""
        assert error is not None
        assert "IFR_CLEARANCE" in error

    def test_issue_without_validation(self, delivery):
        """Issue can skip validation if needed."""
        takeoff = Clearance(
            clearance_type=ClearanceType.TAKEOFF,
            aircraft_callsign="AAL123",
            issued_by="KJFK_TWR",
            runway="13L",
        )

        clearance_id, error = delivery.issue(takeoff, validate=False)
        assert clearance_id != ""
        assert error is None

    def test_proper_clearance_sequence(self, delivery):
        """Proper sequence of clearances should succeed."""
        # 1. IFR clearance
        ifr = Clearance(
            clearance_type=ClearanceType.IFR_CLEARANCE,
            aircraft_callsign="AAL123",
            issued_by="KJFK_DEL",
        )
        cid, err = delivery.issue(ifr, validate=False)  # No prereqs
        assert err is None

        # 2. Pushback (requires IFR)
        pushback = Clearance(
            clearance_type=ClearanceType.PUSHBACK,
            aircraft_callsign="AAL123",
            issued_by="KJFK_GND",
        )
        cid, err = delivery.issue(pushback)
        assert err is None

        # 3. Taxi (requires pushback)
        taxi = Clearance(
            clearance_type=ClearanceType.TAXI,
            aircraft_callsign="AAL123",
            issued_by="KJFK_GND",
            runway="13L",
        )
        cid, err = delivery.issue(taxi)
        assert err is None

        # 4. Takeoff (requires IFR)
        takeoff = Clearance(
            clearance_type=ClearanceType.TAKEOFF,
            aircraft_callsign="AAL123",
            issued_by="KJFK_TWR",
            runway="13L",
        )
        cid, err = delivery.issue(takeoff)
        assert err is None

    def test_has_clearance(self, delivery):
        """has_clearance should correctly check for active clearances."""
        ifr = Clearance(
            clearance_type=ClearanceType.IFR_CLEARANCE,
            aircraft_callsign="AAL123",
            issued_by="KJFK_DEL",
        )
        delivery.issue(ifr, validate=False)

        assert delivery.has_clearance("AAL123", ClearanceType.IFR_CLEARANCE)
        assert not delivery.has_clearance("AAL123", ClearanceType.TAKEOFF)
        assert not delivery.has_clearance("UAL456", ClearanceType.IFR_CLEARANCE)

    def test_get_all_active(self, delivery):
        """get_all_active should return all active clearances for aircraft."""
        ifr = Clearance(
            clearance_type=ClearanceType.IFR_CLEARANCE,
            aircraft_callsign="AAL123",
            issued_by="KJFK_DEL",
        )
        pushback = Clearance(
            clearance_type=ClearanceType.PUSHBACK,
            aircraft_callsign="AAL123",
            issued_by="KJFK_GND",
        )

        delivery.issue(ifr, validate=False)
        delivery.issue(pushback, validate=False)

        active = delivery.get_all_active("AAL123")
        assert len(active) == 2
        types = {c.clearance_type for c in active}
        assert ClearanceType.IFR_CLEARANCE in types
        assert ClearanceType.PUSHBACK in types

    def test_controller_authority_validation(self, delivery):
        """Controller authority should be checked when set."""
        delivery.set_controller("AAL123", "N90_APP")

        # Issue from wrong controller
        clearance = Clearance(
            clearance_type=ClearanceType.HEADING,
            aircraft_callsign="AAL123",
            issued_by="ZNY_CTR",  # Wrong controller
            heading=270,
        )

        cid, err = delivery.issue(clearance)
        assert cid == ""
        assert "controlling position" in err
