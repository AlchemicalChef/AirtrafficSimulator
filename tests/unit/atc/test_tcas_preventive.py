"""
Tests for TCAS preventive RA generation per RTCA DO-185B.

Tests the selection logic for:
- Corrective RAs (require action)
- Preventive RAs (maintain current state)
- Strengthening/weakening RAs
- Reversal RAs
"""

import pytest
from datetime import datetime, timezone

from atcsim.atc.tcas_model import (
    TCASPerformanceModel,
    TCASEncounter,
    TCASState,
    RAType,
    PilotResponse,
    ProbabilisticSampler,
    is_ra_inhibited,
)


class AlwaysSuccessSampler(ProbabilisticSampler):
    """Sampler that always returns success for deterministic testing."""

    def sample_bernoulli(self, p, success_is_bad=False):
        return True

    def sample_exponential(self, rate):
        return 5.0


@pytest.fixture
def model():
    """Create TCAS model with deterministic sampler."""
    return TCASPerformanceModel(sampler=AlwaysSuccessSampler())


class TestPreventiveRASelection:
    """Test preventive RA selection based on aircraft state."""

    def test_monitor_vs_when_climbing_adequately(self, model):
        """Test MONITOR_VS selected when already climbing well."""
        encounter = model.create_encounter("TEST1")
        encounter.own_vertical_rate = 1500  # Already climbing well
        encounter.closure_rate = 1000  # Low closure
        encounter.intruder_relative_altitude = -1000  # Intruder below

        ra = model._select_ra_type(encounter, "UP")

        assert ra == RAType.MONITOR_VS

    def test_dont_descend_when_level_low_closure(self, model):
        """Test DONT_DESCEND selected for level flight with low closure."""
        encounter = model.create_encounter("TEST2")
        encounter.own_vertical_rate = 0  # Level
        encounter.closure_rate = 1000  # Low closure

        ra = model._select_ra_type(encounter, "UP")

        assert ra == RAType.DONT_DESCEND

    def test_dont_climb_when_level_need_descend(self, model):
        """Test DONT_CLIMB selected when level and need to descend."""
        encounter = model.create_encounter("TEST3")
        encounter.own_vertical_rate = 0  # Level
        encounter.closure_rate = 1000  # Low closure
        encounter.altitude_agl = 10000  # High enough for descend RA

        ra = model._select_ra_type(encounter, "DOWN")

        assert ra == RAType.DONT_CLIMB

    def test_monitor_vs_when_descending_adequately(self, model):
        """Test MONITOR_VS when already descending as needed."""
        encounter = model.create_encounter("TEST4")
        encounter.own_vertical_rate = -1500  # Already descending well
        encounter.closure_rate = 1000  # Low closure
        encounter.altitude_agl = 10000

        ra = model._select_ra_type(encounter, "DOWN")

        assert ra == RAType.MONITOR_VS


class TestCorrectiveRASelection:
    """Test corrective RA selection requiring pilot action."""

    def test_climb_when_level_high_closure(self, model):
        """Test CLIMB selected for level flight with higher closure."""
        encounter = model.create_encounter("TEST5")
        encounter.own_vertical_rate = 0  # Level
        encounter.closure_rate = 2500  # Higher closure - needs action

        ra = model._select_ra_type(encounter, "UP")

        assert ra == RAType.CLIMB

    def test_climb_now_when_descending_urgent(self, model):
        """Test CLIMB_NOW when descending wrong direction urgently."""
        encounter = model.create_encounter("TEST6")
        encounter.own_vertical_rate = -2000  # Descending (wrong direction)
        encounter.closure_rate = 5000  # High closure - urgent!

        ra = model._select_ra_type(encounter, "UP")

        assert ra == RAType.CLIMB_NOW

    def test_descend_now_when_climbing_urgent(self, model):
        """Test DESCEND_NOW when climbing wrong direction urgently."""
        encounter = model.create_encounter("TEST7")
        encounter.own_vertical_rate = 2000  # Climbing (wrong direction)
        encounter.closure_rate = 5000  # High closure - urgent!
        encounter.altitude_agl = 10000

        ra = model._select_ra_type(encounter, "DOWN")

        assert ra == RAType.DESCEND_NOW


class TestAltitudeInhibits:
    """Test altitude-based RA inhibits."""

    def test_descend_inhibited_at_low_altitude(self, model):
        """Test descend RA inhibited at low altitude."""
        encounter = model.create_encounter("TEST8")
        encounter.own_vertical_rate = 0  # Level
        encounter.closure_rate = 3000  # Higher closure
        encounter.altitude_agl = 800  # Too low for descend RA

        ra = model._select_ra_type(encounter, "DOWN")

        # Should issue DONT_CLIMB instead of DESCEND
        assert ra == RAType.DONT_CLIMB

    def test_descend_allowed_at_high_altitude(self, model):
        """Test descend RA allowed at higher altitude."""
        assert not is_ra_inhibited(5000, RAType.DESCEND)
        assert not is_ra_inhibited(10000, RAType.DESCEND)

    def test_increase_descend_inhibited_low(self):
        """Test INCREASE_DESCEND inhibited at low altitude."""
        assert is_ra_inhibited(900, RAType.INCREASE_DESCEND)
        assert not is_ra_inhibited(5000, RAType.INCREASE_DESCEND)


class TestReversalRA:
    """Test RA reversal when initial RA fails."""

    def test_reversal_from_climb_to_descend(self, model):
        """Test reversal from CLIMB to DESCEND when separation decreasing."""
        encounter = model.create_encounter("REV1")
        encounter.ra_type = RAType.CLIMB
        encounter.state = TCASState.MANEUVERING
        encounter.pilot_response = PilotResponse.COMPLY
        encounter.altitude_agl = 10000
        encounter.time_in_maneuver = 6.0  # Past threshold
        encounter.closure_rate = 2000  # Still converging
        encounter.vertical_separation = 300

        new_ra = model._evaluate_ra_effectiveness(encounter)

        assert new_ra == RAType.DESCEND_NOW
        assert encounter.reversal_count == 1

    def test_reversal_from_descend_to_climb(self, model):
        """Test reversal from DESCEND to CLIMB."""
        encounter = model.create_encounter("REV2")
        encounter.ra_type = RAType.DESCEND
        encounter.state = TCASState.MANEUVERING
        encounter.pilot_response = PilotResponse.COMPLY
        encounter.altitude_agl = 10000
        encounter.time_in_maneuver = 6.0
        encounter.closure_rate = 2000

        new_ra = model._evaluate_ra_effectiveness(encounter)

        assert new_ra == RAType.CLIMB_NOW


class TestStrengtheningWeakening:
    """Test RA strengthening and weakening."""

    def test_strengthening_climb(self, model):
        """Test strengthening CLIMB to INCREASE_CLIMB."""
        encounter = model.create_encounter("STR1")
        encounter.ra_type = RAType.CLIMB
        encounter.state = TCASState.MANEUVERING
        encounter.pilot_response = PilotResponse.COMPLY
        encounter.altitude_agl = 10000
        encounter.time_in_maneuver = 3.0
        encounter.closure_rate = 3500  # High closure
        encounter.vertical_separation = 600  # More separation

        new_ra = model._evaluate_ra_effectiveness(encounter)

        assert new_ra == RAType.INCREASE_CLIMB

    def test_weakening_climb_now(self, model):
        """Test weakening CLIMB_NOW to CLIMB when threat clearing."""
        encounter = model.create_encounter("WEAK1")
        encounter.ra_type = RAType.CLIMB_NOW
        encounter.state = TCASState.MANEUVERING
        encounter.pilot_response = PilotResponse.COMPLY
        encounter.altitude_agl = 10000
        encounter.time_in_maneuver = 3.0
        encounter.closure_rate = -1000  # Diverging
        encounter.vertical_separation = 800  # Good separation

        new_ra = model._evaluate_ra_effectiveness(encounter)

        assert new_ra == RAType.CLIMB

    def test_no_change_when_effective(self, model):
        """Test no change when current RA is effective."""
        encounter = model.create_encounter("NOCHANGE")
        encounter.ra_type = RAType.CLIMB
        encounter.state = TCASState.MANEUVERING
        encounter.pilot_response = PilotResponse.COMPLY
        encounter.altitude_agl = 10000
        encounter.time_in_maneuver = 3.0
        encounter.closure_rate = 1000  # Moderate closure
        encounter.vertical_separation = 400

        new_ra = model._evaluate_ra_effectiveness(encounter)

        assert new_ra is None


class TestUpdateEncounterState:
    """Test the update_encounter_state integration method."""

    def test_update_tracks_time_in_maneuver(self, model):
        """Test that time in maneuver is tracked."""
        encounter = model.create_encounter("UPDATE1")
        encounter.ra_type = RAType.CLIMB
        encounter.state = TCASState.MANEUVERING
        encounter.pilot_response = PilotResponse.COMPLY
        encounter.altitude_agl = 10000

        model.update_encounter_state(
            encounter,
            own_vs=1500,
            intruder_vs=1000,
            vertical_separation=500,
            delta_time=1.0,
        )

        assert encounter.time_in_maneuver == 1.0

        model.update_encounter_state(
            encounter,
            own_vs=1500,
            intruder_vs=1000,
            vertical_separation=500,
            delta_time=2.0,
        )

        assert encounter.time_in_maneuver == 3.0

    def test_update_tracks_closure_rate(self, model):
        """Test that closure rate is calculated correctly."""
        encounter = model.create_encounter("UPDATE2")
        encounter.ra_type = RAType.CLIMB
        encounter.state = TCASState.MANEUVERING
        encounter.pilot_response = PilotResponse.COMPLY

        model.update_encounter_state(
            encounter,
            own_vs=1500,  # Own climbing
            intruder_vs=2000,  # Intruder climbing faster
            vertical_separation=500,
            delta_time=1.0,
        )

        # Closure rate = intruder_vs - own_vs
        assert encounter.closure_rate == 500  # Converging

    def test_ra_history_tracked(self, model):
        """Test that RA history is recorded."""
        encounter = model.create_encounter("HISTORY")
        encounter.state = TCASState.TA_ACTIVE
        encounter.intruder_relative_altitude = -500
        encounter.own_vertical_rate = 0
        encounter.closure_rate = 2000
        encounter.altitude_agl = 10000

        # Process to generate RA
        model._process_ra_escalation(encounter)

        # Should have recorded RA in history
        assert len(encounter.ra_history) >= 1
        assert encounter.ra_type != RAType.NONE


class TestRATypeToManeuverString:
    """Test conversion of RAType to legacy maneuver string."""

    def test_climb_types_to_climb(self, model):
        """Test climb-sense RAs convert to CLIMB."""
        climb_types = [
            RAType.CLIMB,
            RAType.CLIMB_NOW,
            RAType.INCREASE_CLIMB,
            RAType.DONT_DESCEND,
        ]
        for ra_type in climb_types:
            result = model._ra_type_to_maneuver_string(ra_type)
            assert result == "CLIMB", f"{ra_type} should map to CLIMB"

    def test_descend_types_to_descend(self, model):
        """Test descend-sense RAs convert to DESCEND."""
        descend_types = [
            RAType.DESCEND,
            RAType.DESCEND_NOW,
            RAType.INCREASE_DESCEND,
            RAType.DONT_CLIMB,
        ]
        for ra_type in descend_types:
            result = model._ra_type_to_maneuver_string(ra_type)
            assert result == "DESCEND", f"{ra_type} should map to DESCEND"

    def test_monitor_vs_to_monitor(self, model):
        """Test MONITOR_VS converts to MONITOR."""
        result = model._ra_type_to_maneuver_string(RAType.MONITOR_VS)
        assert result == "MONITOR"
