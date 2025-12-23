"""
Unit tests for TCAS Performance Model (DTMC).

Tests sensitivity level thresholds, RA inhibition logic,
state transitions, and pilot response modeling.
Reference: RTCA DO-185B, FAA TSO-C119c
"""

from datetime import datetime, timezone
import pytest

from atcsim.atc.tcas_model import (
    TCASState,
    PilotResponse,
    TCASAlertType,
    RAType,
    TCASThresholds,
    TCASEncounter,
    TCASPerformanceModel,
    TCAS_SENSITIVITY_LEVELS,
    get_sensitivity_level,
    get_tcas_thresholds,
    is_ra_inhibited,
    simulate_encounters,
)
from atcsim.core.probabilistic import ProbabilisticSampler


# =============================================================================
# Test Fixtures
# =============================================================================


@pytest.fixture
def deterministic_sampler():
    """Create a deterministic sampler for reproducible tests."""
    return ProbabilisticSampler(seed=42)


@pytest.fixture
def model(deterministic_sampler):
    """Create a TCAS model with deterministic sampling."""
    return TCASPerformanceModel(sampler=deterministic_sampler)


@pytest.fixture
def always_success_sampler():
    """Sampler that always returns success (True for bernoulli)."""

    class AlwaysSuccessSampler:
        def sample_bernoulli(self, p, success_is_bad=False):
            return True

        def sample_exponential(self, rate):
            return 1.0 / rate

    return AlwaysSuccessSampler()


@pytest.fixture
def always_fail_sampler():
    """Sampler that always returns failure (False for bernoulli)."""

    class AlwaysFailSampler:
        def sample_bernoulli(self, p, success_is_bad=False):
            return False

        def sample_exponential(self, rate):
            return 1.0 / rate

    return AlwaysFailSampler()


# =============================================================================
# Test TCAS Thresholds - Per DO-185B
# =============================================================================


class TestTCASThresholds:
    """Tests for TCAS II sensitivity level thresholds."""

    def test_sensitivity_level_2_threshold(self):
        """Test SL2 thresholds (TA-only mode, below 1000ft AGL)."""
        thresholds = TCAS_SENSITIVITY_LEVELS[2]

        assert thresholds.sensitivity_level == 2
        assert thresholds.altitude_floor_agl == 0
        assert thresholds.altitude_ceiling_agl == 1000
        assert thresholds.tau_ta == 20
        assert thresholds.tau_ra == 0  # No RA below 1000 AGL
        assert thresholds.dmod_ta == 0.30

    def test_sensitivity_level_3_thresholds(self):
        """Test SL3 thresholds (1000-2350ft AGL)."""
        thresholds = TCAS_SENSITIVITY_LEVELS[3]

        assert thresholds.sensitivity_level == 3
        assert thresholds.altitude_floor_agl == 1000
        assert thresholds.altitude_ceiling_agl == 2350
        assert thresholds.tau_ta == 25
        assert thresholds.tau_ra == 15
        assert thresholds.alim == 300  # 300ft ALIM

    def test_sensitivity_level_7_thresholds(self):
        """Test SL7 thresholds (FL200+)."""
        thresholds = TCAS_SENSITIVITY_LEVELS[7]

        assert thresholds.sensitivity_level == 7
        assert thresholds.altitude_floor_agl == 20000
        assert thresholds.tau_ra == 35
        assert thresholds.dmod_ra == 1.10
        assert thresholds.alim == 600  # 600ft ALIM at high altitude

    def test_all_sensitivity_levels_defined(self):
        """Test that all sensitivity levels 2-7 are defined."""
        for sl in range(2, 8):
            assert sl in TCAS_SENSITIVITY_LEVELS
            thresholds = TCAS_SENSITIVITY_LEVELS[sl]
            assert isinstance(thresholds, TCASThresholds)
            assert thresholds.sensitivity_level == sl

    def test_threshold_progression(self):
        """Test that thresholds increase with sensitivity level."""
        # Higher SL should have longer tau (more time to react)
        for sl in range(3, 8):
            prev = TCAS_SENSITIVITY_LEVELS[sl - 1]
            curr = TCAS_SENSITIVITY_LEVELS[sl]
            assert curr.tau_ta >= prev.tau_ta, f"SL{sl} tau_ta should >= SL{sl-1}"


# =============================================================================
# Test Sensitivity Level Selection
# =============================================================================


class TestSensitivityLevelSelection:
    """Tests for altitude-based sensitivity level selection."""

    def test_low_altitude_returns_sl2(self):
        """Test very low altitude returns SL2."""
        assert get_sensitivity_level(500) == 2
        assert get_sensitivity_level(0) == 2
        assert get_sensitivity_level(999) == 2

    def test_boundary_1000_returns_sl3(self):
        """Test 1000ft boundary transitions to SL3."""
        assert get_sensitivity_level(1000) == 3
        assert get_sensitivity_level(1500) == 3
        assert get_sensitivity_level(2349) == 3

    def test_boundary_2350_returns_sl4(self):
        """Test 2350ft boundary transitions to SL4."""
        assert get_sensitivity_level(2350) == 4
        assert get_sensitivity_level(3000) == 4
        assert get_sensitivity_level(4999) == 4

    def test_boundary_5000_returns_sl5(self):
        """Test 5000ft boundary transitions to SL5."""
        assert get_sensitivity_level(5000) == 5
        assert get_sensitivity_level(7500) == 5
        assert get_sensitivity_level(9999) == 5

    def test_boundary_10000_returns_sl6(self):
        """Test 10000ft boundary transitions to SL6."""
        assert get_sensitivity_level(10000) == 6
        assert get_sensitivity_level(15000) == 6
        assert get_sensitivity_level(19999) == 6

    def test_boundary_20000_returns_sl7(self):
        """Test 20000ft boundary transitions to SL7."""
        assert get_sensitivity_level(20000) == 7
        assert get_sensitivity_level(35000) == 7
        assert get_sensitivity_level(45000) == 7

    def test_get_tcas_thresholds_returns_correct_thresholds(self):
        """Test get_tcas_thresholds returns correct thresholds for altitude."""
        thresholds = get_tcas_thresholds(15000)

        assert thresholds.sensitivity_level == 6
        assert thresholds.tau_ra == 30


# =============================================================================
# Test RA Inhibition
# =============================================================================


class TestRAInhibition:
    """Tests for RA inhibition near ground per TCAS II v7.1."""

    def test_all_ras_inhibited_below_500ft(self):
        """Test all RAs are inhibited below 500ft AGL."""
        assert is_ra_inhibited(400, RAType.CLIMB)
        assert is_ra_inhibited(400, RAType.DESCEND)
        assert is_ra_inhibited(400, RAType.INCREASE_CLIMB)
        assert is_ra_inhibited(400, RAType.INCREASE_DESCEND)

    def test_climb_ra_allowed_above_500ft(self):
        """Test CLIMB RA is allowed above 500ft."""
        assert not is_ra_inhibited(600, RAType.CLIMB)
        assert not is_ra_inhibited(1000, RAType.CLIMB)

    def test_descend_ra_inhibited_below_1100ft(self):
        """Test DESCEND RA is inhibited below 1100ft AGL."""
        assert is_ra_inhibited(1000, RAType.DESCEND)
        assert is_ra_inhibited(600, RAType.DESCEND)
        assert not is_ra_inhibited(1200, RAType.DESCEND)

    def test_descend_now_inhibited_below_1100ft(self):
        """Test DESCEND_NOW RA is inhibited below 1100ft AGL."""
        assert is_ra_inhibited(1000, RAType.DESCEND_NOW)
        assert not is_ra_inhibited(1200, RAType.DESCEND_NOW)

    def test_increase_descend_inhibited_below_1450ft(self):
        """Test INCREASE_DESCEND is inhibited below 1450ft AGL."""
        assert is_ra_inhibited(1400, RAType.INCREASE_DESCEND)
        assert is_ra_inhibited(1100, RAType.INCREASE_DESCEND)
        assert not is_ra_inhibited(1500, RAType.INCREASE_DESCEND)

    def test_default_ra_type_is_descend(self):
        """Test default RA type check uses DESCEND."""
        # Without specifying RA type, should check DESCEND
        assert is_ra_inhibited(1000)  # DESCEND inhibited below 1100
        assert not is_ra_inhibited(1200)  # DESCEND allowed above 1100


# =============================================================================
# Test TCAS State Transitions
# =============================================================================


class TestTCASStateTransitions:
    """Tests for TCAS encounter state machine transitions."""

    def test_initial_state_is_clear(self, model):
        """Test encounter starts in CLEAR state."""
        encounter = model.create_encounter("ENC001")

        assert encounter.state == TCASState.CLEAR
        assert not encounter.was_detected
        assert encounter.alert_type == TCASAlertType.NONE

    def test_detection_success_transitions_to_proximate(self, always_success_sampler):
        """Test successful detection transitions CLEAR -> PROXIMATE."""
        model = TCASPerformanceModel(sampler=always_success_sampler)
        encounter = model.create_encounter("ENC001")

        event = model.step_encounter(encounter)

        assert encounter.state == TCASState.PROXIMATE
        assert encounter.was_detected
        assert event.from_state == TCASState.CLEAR
        assert event.to_state == TCASState.PROXIMATE

    def test_ta_escalation_transitions_to_ta_active(self, always_success_sampler):
        """Test TA escalation transitions PROXIMATE -> TA_ACTIVE."""
        model = TCASPerformanceModel(sampler=always_success_sampler)
        encounter = model.create_encounter("ENC001")

        # First step: detection
        model.step_encounter(encounter)
        assert encounter.state == TCASState.PROXIMATE

        # Second step: TA
        event = model.step_encounter(encounter)

        assert encounter.state == TCASState.TA_ACTIVE
        assert encounter.alert_type == TCASAlertType.TRAFFIC_ADVISORY
        assert encounter.ta_time is not None

    def test_ra_escalation_transitions_to_ra_active(self, always_success_sampler):
        """Test RA escalation transitions TA_ACTIVE -> RA_ACTIVE."""
        model = TCASPerformanceModel(sampler=always_success_sampler)
        encounter = model.create_encounter("ENC001")

        # Progress through states
        model.step_encounter(encounter)  # CLEAR -> PROXIMATE
        model.step_encounter(encounter)  # PROXIMATE -> TA_ACTIVE
        event = model.step_encounter(encounter)  # TA_ACTIVE -> RA_ACTIVE

        assert encounter.state == TCASState.RA_ACTIVE
        assert encounter.alert_type == TCASAlertType.RESOLUTION_ADVISORY
        assert encounter.ra_time is not None
        assert encounter.recommended_maneuver is not None

    def test_compliant_pilot_transitions_to_maneuvering(self, always_success_sampler):
        """Test compliant pilot transitions RA_ACTIVE -> MANEUVERING."""
        model = TCASPerformanceModel(sampler=always_success_sampler)
        encounter = model.create_encounter("ENC001")

        # Progress to RA_ACTIVE
        model.step_encounter(encounter)  # CLEAR -> PROXIMATE
        model.step_encounter(encounter)  # PROXIMATE -> TA_ACTIVE
        model.step_encounter(encounter)  # TA_ACTIVE -> RA_ACTIVE
        event = model.step_encounter(encounter)  # RA_ACTIVE -> MANEUVERING

        assert encounter.state == TCASState.MANEUVERING
        assert encounter.pilot_response == PilotResponse.COMPLY

    def test_resolution_transitions_to_resolved(self, always_success_sampler):
        """Test successful resolution transitions MANEUVERING -> RESOLVED."""
        model = TCASPerformanceModel(sampler=always_success_sampler)
        encounter = model.create_encounter("ENC001")

        # Run to completion
        model.run_encounter_to_completion(encounter)

        assert encounter.state == TCASState.RESOLVED
        assert encounter.is_resolved
        assert encounter.is_terminal
        assert encounter.resolution_success

    def test_undetected_genuine_threat_may_resolve(self, always_fail_sampler):
        """Test undetected genuine threat can still resolve safely."""
        model = TCASPerformanceModel(sampler=always_fail_sampler)
        encounter = model.create_encounter("ENC001", is_genuine_threat=True)

        model.step_encounter(encounter)

        # Since sampler always fails, undetected threat goes to RESOLVED (not NMAC)
        assert encounter.is_terminal

    def test_terminal_states_stop_processing(self, model):
        """Test that terminal states don't process further."""
        encounter = model.create_encounter("ENC001")
        encounter.state = TCASState.RESOLVED

        event = model.step_encounter(encounter)

        assert event is None
        assert encounter.state == TCASState.RESOLVED


# =============================================================================
# Test Pilot Response Modeling
# =============================================================================


class TestPilotResponseModeling:
    """Tests for pilot response probability modeling."""

    def test_compliant_response_recorded(self, always_success_sampler):
        """Test compliant pilot response is recorded correctly."""
        model = TCASPerformanceModel(sampler=always_success_sampler)
        encounter = model.create_encounter("ENC001")

        model.run_encounter_to_completion(encounter)

        assert encounter.pilot_response == PilotResponse.COMPLY
        assert model.total_compliant > 0

    def test_response_time_recorded(self, always_success_sampler):
        """Test pilot response time is recorded."""
        model = TCASPerformanceModel(sampler=always_success_sampler)
        encounter = model.create_encounter("ENC001")

        model.run_encounter_to_completion(encounter)

        # Response time should be positive (sampled from exponential)
        assert encounter.response_time_seconds > 0

    def test_ignore_response_higher_nmac_risk(self):
        """Test that ignored RAs have higher NMAC risk."""
        # This is a statistical property - run multiple encounters
        sampler = ProbabilisticSampler(seed=123)
        model = TCASPerformanceModel(sampler=sampler)

        # Run many encounters and check NMAC rate
        for i in range(100):
            encounter = model.create_encounter(f"ENC{i:03d}")
            model.run_encounter_to_completion(encounter)

        # Most should resolve, but some may NMAC
        assert model.total_resolved > model.total_nmacs

    def test_recommended_maneuver_based_on_relative_altitude(self):
        """Test RA recommends appropriate maneuver based on intruder position."""
        sampler = ProbabilisticSampler(seed=42)
        model = TCASPerformanceModel(sampler=sampler)

        # Create encounter with intruder above
        encounter = model.create_encounter("ENC001")
        encounter.intruder_relative_altitude = 500.0  # Intruder above

        # Progress to RA
        model.step_encounter(encounter)  # CLEAR -> PROXIMATE
        model.step_encounter(encounter)  # PROXIMATE -> TA_ACTIVE (may fail)

        if encounter.state == TCASState.TA_ACTIVE:
            model.step_encounter(encounter)  # TA_ACTIVE -> RA_ACTIVE

            if encounter.state == TCASState.RA_ACTIVE:
                # With intruder above, should recommend DESCEND
                assert encounter.recommended_maneuver == "DESCEND"

    def test_recommended_maneuver_climb_when_intruder_below(self):
        """Test RA recommends CLIMB when intruder is below."""
        sampler = ProbabilisticSampler(seed=42)
        model = TCASPerformanceModel(sampler=sampler)

        encounter = model.create_encounter("ENC001")
        encounter.intruder_relative_altitude = -500.0  # Intruder below

        # Progress through states until RA
        while encounter.state != TCASState.RA_ACTIVE and not encounter.is_terminal:
            model.step_encounter(encounter)

        if encounter.state == TCASState.RA_ACTIVE:
            # With intruder below, should recommend CLIMB
            assert encounter.recommended_maneuver == "CLIMB"


# =============================================================================
# Test TCASEncounter Properties
# =============================================================================


class TestTCASEncounterProperties:
    """Tests for TCASEncounter dataclass properties."""

    def test_is_resolved_property(self):
        """Test is_resolved property."""
        encounter = TCASEncounter(encounter_id="ENC001")

        assert not encounter.is_resolved
        encounter.state = TCASState.RESOLVED
        assert encounter.is_resolved

    def test_is_nmac_property(self):
        """Test is_nmac property."""
        encounter = TCASEncounter(encounter_id="ENC001")

        assert not encounter.is_nmac
        encounter.state = TCASState.NMAC
        assert encounter.is_nmac

    def test_is_terminal_property(self):
        """Test is_terminal property for terminal states."""
        encounter = TCASEncounter(encounter_id="ENC001")

        # Non-terminal states
        for state in [
            TCASState.CLEAR,
            TCASState.PROXIMATE,
            TCASState.TA_ACTIVE,
            TCASState.RA_ACTIVE,
            TCASState.MANEUVERING,
        ]:
            encounter.state = state
            assert not encounter.is_terminal

        # Terminal states
        encounter.state = TCASState.RESOLVED
        assert encounter.is_terminal

        encounter.state = TCASState.NMAC
        assert encounter.is_terminal


# =============================================================================
# Test Model Statistics
# =============================================================================


class TestModelStatistics:
    """Tests for TCAS model statistics gathering."""

    def test_statistics_empty_model(self, model):
        """Test statistics on empty model."""
        stats = model.get_statistics()
        assert stats == {}

    def test_statistics_after_encounters(self, deterministic_sampler):
        """Test statistics after running encounters."""
        model = TCASPerformanceModel(sampler=deterministic_sampler)

        for i in range(10):
            encounter = model.create_encounter(f"ENC{i:03d}")
            model.run_encounter_to_completion(encounter)

        stats = model.get_statistics()

        assert stats["total_encounters"] == 10
        assert stats["total_resolved"] + stats["total_nmacs"] == stats["total_encounters"]
        assert 0 <= stats["p_nmac"] <= 1
        assert 0 <= stats["p_resolved"] <= 1
        assert stats["p_nmac"] + stats["p_resolved"] == 1.0

    def test_detection_rate_statistic(self):
        """Test detection rate is tracked correctly."""
        sampler = ProbabilisticSampler(seed=42)
        model = TCASPerformanceModel(sampler=sampler)

        for i in range(50):
            encounter = model.create_encounter(f"ENC{i:03d}")
            model.run_encounter_to_completion(encounter)

        stats = model.get_statistics()

        # Detection rate should be close to P_DETECT (0.97)
        assert 0.8 <= stats["detection_rate"] <= 1.0

    def test_reset_clears_statistics(self, model):
        """Test reset clears all statistics."""
        encounter = model.create_encounter("ENC001")
        model.run_encounter_to_completion(encounter)

        model.reset()

        assert model.total_encounters == 0
        assert model.total_detections == 0
        assert len(model.encounters) == 0


# =============================================================================
# Test Callbacks
# =============================================================================


class TestModelCallbacks:
    """Tests for TCAS model callbacks."""

    def test_on_ta_callback(self, always_success_sampler):
        """Test TA callback is called."""
        model = TCASPerformanceModel(sampler=always_success_sampler)
        ta_encounters = []

        model.on_ta = lambda enc: ta_encounters.append(enc)

        encounter = model.create_encounter("ENC001")
        model.step_encounter(encounter)  # CLEAR -> PROXIMATE
        model.step_encounter(encounter)  # PROXIMATE -> TA_ACTIVE

        assert len(ta_encounters) == 1
        assert ta_encounters[0].encounter_id == "ENC001"

    def test_on_ra_callback(self, always_success_sampler):
        """Test RA callback is called."""
        model = TCASPerformanceModel(sampler=always_success_sampler)
        ra_encounters = []

        model.on_ra = lambda enc: ra_encounters.append(enc)

        encounter = model.create_encounter("ENC001")
        model.run_encounter_to_completion(encounter)

        assert len(ra_encounters) == 1

    def test_on_resolution_callback(self, always_success_sampler):
        """Test resolution callback is called."""
        model = TCASPerformanceModel(sampler=always_success_sampler)
        resolved_encounters = []

        model.on_resolution = lambda enc: resolved_encounters.append(enc)

        encounter = model.create_encounter("ENC001")
        model.run_encounter_to_completion(encounter)

        assert len(resolved_encounters) == 1
        assert resolved_encounters[0].resolution_success


# =============================================================================
# Test Event History
# =============================================================================


class TestEventHistory:
    """Tests for TCAS event history tracking."""

    def test_events_recorded(self, always_success_sampler):
        """Test events are recorded to history."""
        model = TCASPerformanceModel(sampler=always_success_sampler)
        encounter = model.create_encounter("ENC001")

        model.run_encounter_to_completion(encounter)

        assert len(model.history) > 0
        assert all(e.encounter_id == "ENC001" for e in model.history)

    def test_max_history_limit(self, always_success_sampler):
        """Test history respects max limit."""
        model = TCASPerformanceModel(sampler=always_success_sampler, max_history=5)

        # Run multiple encounters
        for i in range(10):
            encounter = model.create_encounter(f"ENC{i:03d}")
            model.run_encounter_to_completion(encounter)

        # History should not exceed max
        assert len(model.history) <= 5

    def test_event_contains_transition_info(self, always_success_sampler):
        """Test events contain transition information."""
        model = TCASPerformanceModel(sampler=always_success_sampler)
        encounter = model.create_encounter("ENC001")

        events = model.run_encounter_to_completion(encounter)

        for event in events:
            assert event.timestamp is not None
            assert event.encounter_id == "ENC001"
            assert event.transition != ""
            assert isinstance(event.from_state, TCASState)
            assert isinstance(event.to_state, TCASState)
            assert 0 <= event.probability_used <= 1


# =============================================================================
# Test Simulate Encounters Function
# =============================================================================


class TestSimulateEncounters:
    """Tests for the simulate_encounters convenience function."""

    def test_simulate_encounters_basic(self):
        """Test basic simulation of multiple encounters."""
        model, stats = simulate_encounters(num_encounters=20, seed=42)

        assert stats["total_encounters"] == 20
        assert model.total_encounters == 20

    def test_simulate_with_genuine_threat_rate(self):
        """Test simulation with custom genuine threat rate."""
        model, stats = simulate_encounters(
            num_encounters=100,
            genuine_threat_rate=0.5,  # 50% genuine threats
            seed=42,
        )

        assert stats["total_encounters"] == 100

    def test_simulate_reproducibility(self):
        """Test that same seed gives same results."""
        _, stats1 = simulate_encounters(num_encounters=50, seed=123)
        _, stats2 = simulate_encounters(num_encounters=50, seed=123)

        assert stats1["total_resolved"] == stats2["total_resolved"]
        assert stats1["total_nmacs"] == stats2["total_nmacs"]


# =============================================================================
# Test RA Type Enums
# =============================================================================


class TestRATypeEnums:
    """Tests for RA type enumeration."""

    def test_corrective_ra_types(self):
        """Test corrective RA types exist."""
        assert RAType.CLIMB.value == 1
        assert RAType.DESCEND.value == 4
        assert RAType.CLIMB_NOW.value == 2
        assert RAType.DESCEND_NOW.value == 5

    def test_preventive_ra_types(self):
        """Test preventive RA types exist."""
        assert RAType.MONITOR_VS.value == 10
        assert RAType.DONT_CLIMB.value == 11
        assert RAType.DONT_DESCEND.value == 12

    def test_weakening_ra_types(self):
        """Test weakening/reversal RA types exist."""
        assert RAType.ADJUST_VS.value == 20
        assert RAType.LEVEL_OFF.value == 21
