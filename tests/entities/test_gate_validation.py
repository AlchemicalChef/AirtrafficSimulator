"""
Tests for Gate and GateValidator - Alloy specification compliance.

Verifies that gate validation enforces the invariants from GateManagement.als:
- NoDoubleBooking: Each gate has at most one occupant
- GateSizeCompatibility: Aircraft must fit at assigned gate
- InternationalGateRequired: International flights require CBP gates
- A380GateRestriction: Super-heavy aircraft need specific gates
"""

import pytest

from atcsim.entities.airport import Gate, GateValidator, GateValidationError


class TestNoDoubleBooking:
    """Test no double-booking (Alloy: NoDoubleBooking)."""

    def test_cannot_assign_occupied_gate(self):
        """Should reject assignment to occupied gate."""
        gate = Gate(identifier="A1", terminal="T1")
        gate.is_occupied = True
        gate.occupied_by = "AAL123"

        success, error = gate.assign("DAL456")
        assert not success
        assert "already occupied" in error
        assert "AAL123" in error

    def test_cannot_assign_unavailable_gate(self):
        """Should reject assignment to unavailable gate."""
        gate = Gate(identifier="A1", terminal="T1")
        gate.is_available = False

        success, error = gate.assign("AAL123")
        assert not success
        assert "not available" in error

    def test_can_assign_available_gate(self):
        """Should allow assignment to available gate."""
        gate = Gate(identifier="A1", terminal="T1")

        success, error = gate.assign("AAL123")
        assert success
        assert error is None
        assert gate.is_occupied
        assert gate.occupied_by == "AAL123"

    def test_release_clears_occupancy(self):
        """Release should clear gate occupancy."""
        gate = Gate(identifier="A1", terminal="T1")
        gate.assign("AAL123")

        released = gate.release()
        assert released == "AAL123"
        assert not gate.is_occupied
        assert gate.occupied_by is None


class TestGateSizeCompatibility:
    """Test gate size compatibility (Alloy: GateSizeCompatibility)."""

    def test_small_aircraft_fits_large_gate(self):
        """Category A aircraft should fit at category E gate."""
        gate = Gate(identifier="A1", max_aircraft_size="E")
        assert gate.can_accommodate("A")
        assert gate.can_accommodate("B")
        assert gate.can_accommodate("C")
        assert gate.can_accommodate("D")
        assert gate.can_accommodate("E")
        assert not gate.can_accommodate("F")

    def test_large_aircraft_rejected_small_gate(self):
        """Category D aircraft should not fit at category B gate."""
        gate = Gate(identifier="A1", max_aircraft_size="B")
        assert gate.can_accommodate("A")
        assert gate.can_accommodate("B")
        assert not gate.can_accommodate("C")
        assert not gate.can_accommodate("D")

    def test_assignment_checks_size(self):
        """Assignment should reject oversized aircraft."""
        gate = Gate(identifier="A1", max_aircraft_size="C")

        success, error = gate.assign("AAL123", aircraft_category="D")
        assert not success
        assert "cannot accommodate" in error
        assert "category D" in error

    def test_assignment_accepts_compatible_size(self):
        """Assignment should accept compatible aircraft."""
        gate = Gate(identifier="A1", max_aircraft_size="D")

        success, error = gate.assign("AAL123", aircraft_category="C")
        assert success
        assert error is None


class TestInternationalGateRequirement:
    """Test international gate requirement (Alloy: InternationalGateRequired)."""

    def test_international_flight_rejected_domestic_gate(self):
        """International flight should be rejected at domestic gate."""
        gate = Gate(identifier="A1", max_aircraft_size="D", is_international=False)

        success, error = gate.assign(
            "BAW123", aircraft_category="D", is_international_flight=True
        )
        assert not success
        assert "international" in error.lower()
        assert "CBP" in error

    def test_international_flight_accepted_cbp_gate(self):
        """International flight should be accepted at CBP gate."""
        gate = Gate(identifier="A1", max_aircraft_size="D", is_international=True)

        success, error = gate.assign(
            "BAW123", aircraft_category="D", is_international_flight=True
        )
        assert success
        assert error is None

    def test_domestic_flight_accepted_any_gate(self):
        """Domestic flight should be accepted at any gate."""
        gate = Gate(identifier="A1", is_international=False)

        success, error = gate.assign(
            "AAL123", aircraft_category="C", is_international_flight=False
        )
        assert success


class TestGateValidator:
    """Test GateValidator class."""

    @pytest.fixture
    def validator(self):
        return GateValidator()

    def test_validate_occupied_gate_rejected(self, validator):
        """Validator should reject occupied gate."""
        gate = Gate(identifier="A1")
        gate.is_occupied = True
        gate.occupied_by = "AAL123"

        is_valid, error = validator.validate_assignment(gate, "DAL456")
        assert not is_valid
        assert "occupied" in error

    def test_validate_size_incompatibility_rejected(self, validator):
        """Validator should reject size incompatibility."""
        gate = Gate(identifier="A1", max_aircraft_size="C")

        is_valid, error = validator.validate_assignment(gate, "AAL123", "A380")
        assert not is_valid
        assert "cannot accommodate" in error

    def test_validate_international_at_domestic_rejected(self, validator):
        """Validator should reject international at domestic gate."""
        gate = Gate(identifier="A1", max_aircraft_size="E", is_international=False)

        is_valid, error = validator.validate_assignment(
            gate, "BAW123", "B777", is_international=True
        )
        assert not is_valid
        assert "international" in error.lower()

    def test_validate_a380_requirements(self, validator):
        """Validator should check A380 special requirements."""
        # Too small gate
        small_gate = Gate(identifier="A1", max_aircraft_size="E", jet_bridge=True)
        is_valid, error = validator.validate_assignment(small_gate, "UAE1", "A380")
        assert not is_valid
        assert "category F" in error

        # No jetbridge
        no_jb_gate = Gate(identifier="A2", max_aircraft_size="F", jet_bridge=False)
        is_valid, error = validator.validate_assignment(no_jb_gate, "UAE1", "A380")
        assert not is_valid
        assert "jetbridge" in error

        # Proper A380 gate
        a380_gate = Gate(identifier="A3", max_aircraft_size="F", jet_bridge=True)
        is_valid, error = validator.validate_assignment(a380_gate, "UAE1", "A380")
        assert is_valid

    def test_validate_valid_assignment(self, validator):
        """Validator should accept valid assignment."""
        gate = Gate(identifier="A1", max_aircraft_size="D", is_international=True)

        is_valid, error = validator.validate_assignment(
            gate, "BAW123", "B788", is_international=True
        )
        assert is_valid
        assert error is None


class TestFindCompatibleGate:
    """Test GateValidator.find_compatible_gate."""

    @pytest.fixture
    def validator(self):
        return GateValidator()

    @pytest.fixture
    def gates(self):
        return [
            Gate(identifier="A1", max_aircraft_size="B", jet_bridge=True),
            Gate(identifier="A2", max_aircraft_size="C", jet_bridge=True),
            Gate(identifier="A3", max_aircraft_size="D", jet_bridge=True, is_international=True),
            Gate(identifier="A4", max_aircraft_size="E", jet_bridge=True, is_international=True),
            Gate(identifier="A5", max_aircraft_size="C", jet_bridge=False),  # No jetbridge
        ]

    def test_find_smallest_compatible(self, validator, gates):
        """Should find smallest compatible gate."""
        gate = validator.find_compatible_gate(gates, "A320")
        # A320 is category C, should get A2 (smallest compatible)
        assert gate.identifier == "A2"

    def test_find_international_gate(self, validator, gates):
        """Should find international-capable gate."""
        gate = validator.find_compatible_gate(gates, "B777", is_international=True)
        # B777 is category E, international, should get A4
        assert gate.identifier == "A4"

    def test_no_compatible_gate(self, validator, gates):
        """Should return None when no compatible gate."""
        # Occupy all international gates
        gates[2].is_occupied = True
        gates[3].is_occupied = True

        gate = validator.find_compatible_gate(gates, "B777", is_international=True)
        assert gate is None

    def test_prefer_jetbridge(self, validator, gates):
        """Should prefer gates with jetbridge."""
        gate = validator.find_compatible_gate(gates, "A320", prefer_jetbridge=True)
        assert gate.jet_bridge

    def test_skip_occupied_gates(self, validator, gates):
        """Should skip occupied gates."""
        gates[1].is_occupied = True  # Occupy A2

        gate = validator.find_compatible_gate(gates, "A320")
        # Should get A3 (next smallest compatible)
        assert gate.identifier == "A3"


class TestCategoryMapping:
    """Test aircraft type to category mapping."""

    @pytest.fixture
    def validator(self):
        return GateValidator()

    def test_regional_jets_category_b(self, validator):
        """Regional jets should be category B."""
        assert validator.get_category_for_type("E175") == "B"
        assert validator.get_category_for_type("CRJ9") == "B"

    def test_narrowbody_category_c(self, validator):
        """Narrowbody aircraft should be category C."""
        assert validator.get_category_for_type("A320") == "C"
        assert validator.get_category_for_type("B738") == "C"
        assert validator.get_category_for_type("B752") == "C"

    def test_widebody_category_d(self, validator):
        """Widebody aircraft should be category D."""
        assert validator.get_category_for_type("A333") == "D"
        assert validator.get_category_for_type("B788") == "D"
        assert validator.get_category_for_type("B767") == "D"

    def test_heavy_category_e(self, validator):
        """Heavy widebody aircraft should be category E."""
        assert validator.get_category_for_type("B77W") == "E"
        assert validator.get_category_for_type("A359") == "E"
        assert validator.get_category_for_type("B744") == "E"

    def test_superheavy_category_f(self, validator):
        """Super-heavy aircraft should be category F."""
        assert validator.get_category_for_type("A380") == "F"
        assert validator.get_category_for_type("A388") == "F"

    def test_unknown_defaults_to_c(self, validator):
        """Unknown type should default to category C."""
        assert validator.get_category_for_type("UNKNOWN") == "C"


class TestGateRepr:
    """Test Gate string representation."""

    def test_repr_available(self):
        """Repr should show available status."""
        gate = Gate(identifier="A1", terminal="T1")
        assert "A1" in repr(gate)
        assert "T1" in repr(gate)
        assert "available" in repr(gate)

    def test_repr_occupied(self):
        """Repr should show occupied status."""
        gate = Gate(identifier="A1", terminal="T1")
        gate.is_occupied = True
        assert "occupied" in repr(gate)

    def test_repr_international(self):
        """Repr should show international status."""
        gate = Gate(identifier="A1", terminal="T1", is_international=True)
        assert "intl" in repr(gate)
