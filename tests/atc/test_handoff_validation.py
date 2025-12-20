"""
Tests for HandoffValidator - Alloy specification compliance.

Verifies that handoff validation enforces the invariants from ControllerHandoff.als:
- NoSelfHandoff: Cannot handoff to same position
- ValidHandoffPairs: Handoffs only between adjacent facilities
- ValidFacilityTransition: Tower↔TRACON↔Center only
- UniqueOwnership: Each aircraft has at most one controller
- IFRAircraftAlwaysTracked: IFR aircraft must have controller
"""

import pytest

from atcsim.atc.controller import (
    ControllerPosition,
    FacilityType,
    HandoffManager,
    HandoffValidator,
    HandoffValidationError,
    PositionType,
)


class TestNoSelfHandoff:
    """Test self-handoff rejection (Alloy: NoSelfHandoff)."""

    @pytest.fixture
    def validator(self):
        return HandoffValidator()

    @pytest.fixture
    def tower_position(self):
        return ControllerPosition(
            position_id="KJFK_TWR_E",
            position_type=PositionType.LOCAL_CONTROL,
            facility="KJFK_TWR",
        )

    def test_self_handoff_rejected_by_position_id(self, validator, tower_position):
        """Handoff to same position ID should be rejected."""
        is_valid, error = validator.validate(
            tower_position, tower_position, "AAL123"
        )
        assert not is_valid
        assert "same position" in error.lower()

    def test_self_handoff_rejected_by_id(self, validator):
        """Handoff to same position (by internal ID) should be rejected."""
        pos = ControllerPosition(
            position_id="KJFK_TWR",
            facility="KJFK_TWR",
        )
        is_valid, error = validator.validate(pos, pos, "AAL123")
        assert not is_valid
        assert "same position" in error.lower()


class TestValidHandoffPairs:
    """Test facility adjacency (Alloy: ValidHandoffPairs)."""

    @pytest.fixture
    def validator(self):
        return HandoffValidator()

    def test_same_facility_allowed(self, validator):
        """Handoff within same facility should be allowed."""
        pos1 = ControllerPosition(
            position_id="KJFK_TWR_E",
            facility="KJFK_TWR",
        )
        pos2 = ControllerPosition(
            position_id="KJFK_TWR_W",
            facility="KJFK_TWR",
        )
        is_valid, error = validator.validate(pos1, pos2, "AAL123")
        assert is_valid
        assert error is None

    def test_adjacent_facilities_allowed(self, validator):
        """Handoff between adjacent facilities should be allowed."""
        tower = ControllerPosition(
            position_id="KJFK_TWR",
            facility="KJFK_TWR",
        )
        tracon = ControllerPosition(
            position_id="N90_DEP",
            facility="N90",
        )
        is_valid, error = validator.validate(tower, tracon, "AAL123")
        assert is_valid

    def test_non_adjacent_facilities_rejected(self, validator):
        """Handoff between non-adjacent facilities should be rejected."""
        jfk_tower = ControllerPosition(
            position_id="KJFK_TWR",
            facility="KJFK_TWR",
        )
        # ZOB is not adjacent to KJFK_TWR
        center = ControllerPosition(
            position_id="ZOB_R32",
            facility="ZOB",
        )
        is_valid, error = validator.validate(jfk_tower, center, "AAL123")
        assert not is_valid
        assert "not adjacent" in error.lower()

    def test_tower_to_tracon_adjacent(self, validator):
        """Tower to N90 TRACON should be valid."""
        tower = ControllerPosition(
            position_id="KLGA_TWR",
            facility="KLGA_TWR",
        )
        tracon = ControllerPosition(
            position_id="N90_APP",
            facility="N90",
        )
        is_valid, error = validator.validate(tower, tracon, "DAL456")
        assert is_valid

    def test_tracon_to_center_adjacent(self, validator):
        """N90 TRACON to ZNY Center should be valid."""
        tracon = ControllerPosition(
            position_id="N90_DEP",
            facility="N90",
        )
        center = ControllerPosition(
            position_id="ZNY_R42",
            facility="ZNY",
        )
        is_valid, error = validator.validate(tracon, center, "AAL123")
        assert is_valid

    def test_ground_to_tower_adjacent(self, validator):
        """Ground to Tower should be valid (same airport)."""
        ground = ControllerPosition(
            position_id="KJFK_GND",
            facility="KJFK_GND",
        )
        tower = ControllerPosition(
            position_id="KJFK_TWR",
            facility="KJFK_TWR",
        )
        is_valid, error = validator.validate(ground, tower, "AAL123")
        assert is_valid


class TestValidFacilityTransition:
    """Test facility type transitions (Alloy: ValidFacilityTransition)."""

    @pytest.fixture
    def validator(self):
        return HandoffValidator()

    def test_tower_to_tracon_valid(self, validator):
        """Tower to TRACON is valid (departure)."""
        tower = ControllerPosition(position_id="T1", facility="KJFK_TWR")
        tracon = ControllerPosition(position_id="A1", facility="N90")
        is_valid, error = validator._check_facility_transition(tower, tracon)
        assert is_valid

    def test_tracon_to_center_valid(self, validator):
        """TRACON to Center is valid (departure climb)."""
        tracon = ControllerPosition(position_id="D1", facility="N90")
        center = ControllerPosition(position_id="R1", facility="ZNY")
        is_valid, error = validator._check_facility_transition(tracon, center)
        assert is_valid

    def test_center_to_tracon_valid(self, validator):
        """Center to TRACON is valid (arrival descent)."""
        center = ControllerPosition(position_id="R1", facility="ZNY")
        tracon = ControllerPosition(position_id="A1", facility="N90")
        is_valid, error = validator._check_facility_transition(center, tracon)
        assert is_valid

    def test_tracon_to_tower_valid(self, validator):
        """TRACON to Tower is valid (arrival)."""
        tracon = ControllerPosition(position_id="F1", facility="N90")
        tower = ControllerPosition(position_id="L1", facility="KJFK_TWR")
        is_valid, error = validator._check_facility_transition(tracon, tower)
        assert is_valid

    def test_tower_to_center_invalid(self, validator):
        """Tower directly to Center is invalid (skip TRACON)."""
        tower = ControllerPosition(position_id="T1", facility="KJFK_TWR")
        center = ControllerPosition(position_id="R1", facility="ZNY")
        is_valid, error = validator._check_facility_transition(tower, center)
        assert not is_valid
        assert "Invalid facility transition" in error

    def test_center_to_tower_invalid(self, validator):
        """Center directly to Tower is invalid (skip TRACON)."""
        center = ControllerPosition(position_id="R1", facility="ZNY")
        tower = ControllerPosition(position_id="T1", facility="KJFK_TWR")
        is_valid, error = validator._check_facility_transition(center, tower)
        assert not is_valid
        assert "Invalid facility transition" in error

    def test_same_facility_type_valid(self, validator):
        """Same facility type transitions are valid."""
        # Center to Center
        c1 = ControllerPosition(position_id="R1", facility="ZNY")
        c2 = ControllerPosition(position_id="R2", facility="ZBW")
        is_valid, _ = validator._check_facility_transition(c1, c2)
        assert is_valid

        # TRACON to TRACON (would be different TRACONs)
        t1 = ControllerPosition(position_id="A1", facility="N90")
        t2 = ControllerPosition(position_id="A2", facility="N90_DEP")
        is_valid, _ = validator._check_facility_transition(t1, t2)
        assert is_valid


class TestUniqueOwnership:
    """Test unique aircraft ownership (Alloy: UniqueOwnership)."""

    @pytest.fixture
    def validator(self):
        return HandoffValidator()

    def test_single_owner_allowed(self, validator):
        """Aircraft with single owner can be handed off."""
        from_pos = ControllerPosition(
            position_id="KJFK_TWR",
            facility="KJFK_TWR",
        )
        from_pos.add_aircraft("AAL123")

        to_pos = ControllerPosition(
            position_id="N90_DEP",
            facility="N90",
        )

        all_positions = {
            "KJFK_TWR": from_pos,
            "N90_DEP": to_pos,
        }

        is_valid, error = validator._check_unique_ownership(
            "AAL123", to_pos, all_positions
        )
        assert is_valid

    def test_multiple_owners_rejected(self, validator):
        """Aircraft with multiple owners should be flagged."""
        pos1 = ControllerPosition(position_id="P1", facility="F1")
        pos1.add_aircraft("AAL123")

        pos2 = ControllerPosition(position_id="P2", facility="F2")
        pos2.add_aircraft("AAL123")

        pos3 = ControllerPosition(position_id="P3", facility="F3")

        all_positions = {"P1": pos1, "P2": pos2, "P3": pos3}

        is_valid, error = validator._check_unique_ownership(
            "AAL123", pos3, all_positions
        )
        assert not is_valid
        assert "multiple positions" in error.lower()


class TestIFRTracking:
    """Test IFR aircraft tracking (Alloy: IFRAircraftAlwaysTracked)."""

    @pytest.fixture
    def validator(self):
        return HandoffValidator()

    def test_all_ifr_tracked(self, validator):
        """All IFR aircraft tracked should return empty list."""
        pos1 = ControllerPosition(position_id="P1", facility="F1")
        pos1.add_aircraft("AAL123")
        pos1.add_aircraft("DAL456")

        pos2 = ControllerPosition(position_id="P2", facility="F2")
        pos2.add_aircraft("UAL789")

        all_positions = {"P1": pos1, "P2": pos2}
        ifr_aircraft = {"AAL123", "DAL456", "UAL789"}

        untracked = validator.check_ifr_tracked(ifr_aircraft, all_positions)
        assert len(untracked) == 0

    def test_untracked_ifr_detected(self, validator):
        """Untracked IFR aircraft should be detected."""
        pos = ControllerPosition(position_id="P1", facility="F1")
        pos.add_aircraft("AAL123")

        all_positions = {"P1": pos}
        ifr_aircraft = {"AAL123", "DAL456", "UAL789"}

        untracked = validator.check_ifr_tracked(ifr_aircraft, all_positions)
        assert "DAL456" in untracked
        assert "UAL789" in untracked
        assert "AAL123" not in untracked


class TestHandoffManagerValidation:
    """Test HandoffManager with validation enabled."""

    @pytest.fixture
    def manager(self):
        return HandoffManager()

    def test_valid_handoff_succeeds(self, manager):
        """Valid handoff should succeed."""
        from_pos = ControllerPosition(
            position_id="KJFK_TWR",
            facility="KJFK_TWR",
        )
        to_pos = ControllerPosition(
            position_id="N90_DEP",
            facility="N90",
        )
        from_pos.add_aircraft("AAL123")

        handoff, error = manager.initiate_handoff(
            "AAL123", from_pos, to_pos
        )
        assert handoff is not None
        assert error is None
        assert handoff.callsign == "AAL123"

    def test_self_handoff_fails(self, manager):
        """Self-handoff should fail validation."""
        pos = ControllerPosition(
            position_id="KJFK_TWR",
            facility="KJFK_TWR",
        )
        pos.add_aircraft("AAL123")

        handoff, error = manager.initiate_handoff("AAL123", pos, pos)
        assert handoff is None
        assert error is not None
        assert "same position" in error.lower()

    def test_invalid_transition_fails(self, manager):
        """Invalid facility transition should fail."""
        tower = ControllerPosition(
            position_id="KJFK_TWR",
            facility="KJFK_TWR",
        )
        center = ControllerPosition(
            position_id="ZOB_R32",
            facility="ZOB",
        )
        tower.add_aircraft("AAL123")

        handoff, error = manager.initiate_handoff("AAL123", tower, center)
        assert handoff is None
        # Either adjacency or transition error
        assert error is not None

    def test_validation_can_be_disabled(self, manager):
        """Validation can be disabled for testing."""
        tower = ControllerPosition(
            position_id="KJFK_TWR",
            facility="KJFK_TWR",
        )
        center = ControllerPosition(
            position_id="ZOB_R32",
            facility="ZOB",
        )
        tower.add_aircraft("AAL123")

        # Normally invalid, but validation disabled
        handoff, error = manager.initiate_handoff(
            "AAL123", tower, center, validate=False
        )
        assert handoff is not None
        assert error is None


class TestFacilityTypeInference:
    """Test facility type inference from ID."""

    @pytest.fixture
    def validator(self):
        return HandoffValidator()

    def test_tower_suffix_inference(self, validator):
        """_TWR suffix should infer TOWER type."""
        assert validator._get_facility_type("KORD_TWR") == FacilityType.TOWER

    def test_ground_suffix_inference(self, validator):
        """_GND suffix should infer TOWER type."""
        assert validator._get_facility_type("KORD_GND") == FacilityType.TOWER

    def test_del_suffix_inference(self, validator):
        """_DEL suffix should infer TOWER type."""
        assert validator._get_facility_type("KORD_DEL") == FacilityType.TOWER

    def test_app_suffix_inference(self, validator):
        """_APP suffix should infer TRACON type."""
        assert validator._get_facility_type("C90_APP") == FacilityType.TRACON

    def test_dep_suffix_inference(self, validator):
        """_DEP suffix should infer TRACON type."""
        assert validator._get_facility_type("C90_DEP") == FacilityType.TRACON

    def test_center_prefix_inference(self, validator):
        """Z prefix should infer CENTER type."""
        assert validator._get_facility_type("ZLA") == FacilityType.CENTER
        assert validator._get_facility_type("ZAU") == FacilityType.CENTER

    def test_unknown_returns_none(self, validator):
        """Unknown facility ID should return None."""
        assert validator._get_facility_type("UNKNOWN") is None


class TestCustomAdjacency:
    """Test adding custom facility adjacency."""

    def test_add_adjacency(self):
        """Custom adjacency can be added."""
        validator = HandoffValidator()

        # Add custom adjacency
        validator.add_facility_adjacency("CUSTOM_TWR", "CUSTOM_APP")

        # Verify symmetric
        assert "CUSTOM_APP" in validator.facility_adjacency["CUSTOM_TWR"]
        assert "CUSTOM_TWR" in validator.facility_adjacency["CUSTOM_APP"]

    def test_set_facility_type(self):
        """Custom facility type can be set."""
        validator = HandoffValidator()

        validator.set_facility_type("CUSTOM_FAC", FacilityType.TRACON)

        assert validator._get_facility_type("CUSTOM_FAC") == FacilityType.TRACON
