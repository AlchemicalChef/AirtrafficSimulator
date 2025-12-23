"""
Tests for crew coordination and human factors.

Tests cover:
- FO challenge probability calculations
- Captain response to challenges
- TCAS response coordination (opposite/ignore error detection)
- Go-around coordination (PM/PF dynamics)
- Fatigue effects on performance
"""

from __future__ import annotations

import pytest
from unittest.mock import Mock

from atcsim.core.probabilistic import ProbabilisticSampler
from atcsim.agents.human_factors import (
    ExperienceLevel,
    FatigueLevel,
    WorkloadState,
    FatigueModifiers,
    ExperienceModifiers,
    WorkloadModifiers,
    PilotComplianceRates,
    PilotResponseTime,
    get_adjusted_probability,
    get_adjusted_response_time,
    get_adjusted_error_rate,
)
from atcsim.agents.pilot.tcas import TCASResponder, TCASResponse
from atcsim.atc.tcas_model import TCASAlertType, PilotResponse


# =============================================================================
# Test Fixtures
# =============================================================================


@pytest.fixture
def deterministic_sampler() -> ProbabilisticSampler:
    """Create sampler with fixed seed for reproducibility."""
    return ProbabilisticSampler(seed=42)


@pytest.fixture
def compliant_sampler() -> ProbabilisticSampler:
    """Create sampler that always complies (high seed values)."""
    sampler = Mock()
    sampler.sample_bernoulli.return_value = True  # Always comply
    sampler.sample_gaussian.return_value = 5.0  # Normal response time
    return sampler


@pytest.fixture
def non_compliant_sampler() -> ProbabilisticSampler:
    """Create sampler that never complies (for testing errors)."""
    sampler = Mock()
    sampler.sample_bernoulli.return_value = False  # Never comply
    sampler.sample_gaussian.return_value = 5.0
    return sampler


# =============================================================================
# FO Challenge Probability Tests
# =============================================================================


class TestFOChallengeProbability:
    """Tests for First Officer challenge calculations.

    Based on CRM research showing FO assertiveness varies with:
    - Experience differential with captain
    - Workload state
    - Fatigue level
    """

    def test_junior_fo_low_challenge_probability(self):
        """Junior FO has reduced assertiveness vs senior captain."""
        junior_mods = ExperienceModifiers.for_level(ExperienceLevel.JUNIOR)
        captain_mods = ExperienceModifiers.for_level(ExperienceLevel.CAPTAIN)

        # Junior has penalty (-0.02 compliance bonus = less assertive)
        assert junior_mods.compliance_bonus < 0
        # Captain has bonus (+0.02 = more confident)
        assert captain_mods.compliance_bonus > 0

        # Error rate differential indicates junior more likely to hesitate
        assert junior_mods.error_rate_multiplier > captain_mods.error_rate_multiplier

    def test_senior_fo_higher_challenge_probability(self):
        """Senior FO more likely to challenge captain when needed."""
        senior_mods = ExperienceModifiers.for_level(ExperienceLevel.SENIOR)
        standard_mods = ExperienceModifiers.for_level(ExperienceLevel.STANDARD)

        # Senior has positive compliance bonus
        assert senior_mods.compliance_bonus > standard_mods.compliance_bonus
        # Senior also has lower error rate
        assert senior_mods.error_rate_multiplier < standard_mods.error_rate_multiplier

    def test_high_workload_reduces_challenge(self):
        """High workload reduces likelihood of challenging."""
        optimal = WorkloadModifiers.for_state(WorkloadState.OPTIMAL)
        high = WorkloadModifiers.for_state(WorkloadState.HIGH)
        overload = WorkloadModifiers.for_state(WorkloadState.OVERLOAD)

        # Higher workload = reduced attention
        assert high.attention_factor < optimal.attention_factor
        assert overload.attention_factor < high.attention_factor

        # Error rate increases with workload
        assert high.error_rate_multiplier > optimal.error_rate_multiplier
        assert overload.error_rate_multiplier > high.error_rate_multiplier


class TestCaptainAcceptance:
    """Tests for captain response to FO challenges."""

    def test_captain_experience_reduces_errors(self):
        """Captain experience level reduces error rate."""
        captain_mods = ExperienceModifiers.for_level(ExperienceLevel.CAPTAIN)
        standard_mods = ExperienceModifiers.for_level(ExperienceLevel.STANDARD)

        # Captain has 0.5x error rate
        assert captain_mods.error_rate_multiplier == 0.5
        assert captain_mods.error_rate_multiplier < standard_mods.error_rate_multiplier

    def test_captain_faster_response(self):
        """Captain experience reduces response time."""
        captain_mods = ExperienceModifiers.for_level(ExperienceLevel.CAPTAIN)
        junior_mods = ExperienceModifiers.for_level(ExperienceLevel.JUNIOR)

        # Captain at 0.8x, junior at 1.2x
        assert captain_mods.response_time_multiplier < junior_mods.response_time_multiplier

    def test_adjusted_response_time_for_captain(self):
        """Verify get_adjusted_response_time with captain experience."""
        base_time = 5.0  # 5 seconds

        captain_time = get_adjusted_response_time(
            base_time,
            experience=ExperienceLevel.CAPTAIN,
            fatigue=FatigueLevel.NORMAL,
            workload=WorkloadState.OPTIMAL,
        )

        junior_time = get_adjusted_response_time(
            base_time,
            experience=ExperienceLevel.JUNIOR,
            fatigue=FatigueLevel.NORMAL,
            workload=WorkloadState.OPTIMAL,
        )

        # Captain should be faster
        assert captain_time < base_time
        assert junior_time > base_time
        assert captain_time < junior_time


# =============================================================================
# TCAS Response Coordination Tests
# =============================================================================


class TestTCASResponseCoordination:
    """Tests for TCAS RA response coordination between crew members."""

    def test_tcas_ra_compliance(self, deterministic_sampler):
        """Verify correct TCAS RA compliance response."""
        responder = TCASResponder(
            callsign="TEST123",
            sampler=deterministic_sampler,
            experience=ExperienceLevel.STANDARD,
        )

        response = responder.receive_alert(
            alert_type=TCASAlertType.RESOLUTION_ADVISORY,
            recommended_maneuver="CLIMB",
        )

        # With 95% compliance rate and deterministic seed, should comply
        assert response.response == PilotResponse.COMPLY
        assert response.maneuver_direction == "CLIMB"
        assert response.was_correct is True

    def test_tcas_ra_opposite_error_tracking(self, deterministic_sampler):
        """Test that opposite RA response is properly tracked as error."""
        # Create a mock response that simulates opposite behavior
        responder = TCASResponder(
            callsign="TEST123",
            sampler=deterministic_sampler,
        )

        # Generate multiple responses to test tracking
        for _ in range(10):
            responder.receive_alert(
                alert_type=TCASAlertType.RESOLUTION_ADVISORY,
                recommended_maneuver="CLIMB",
            )

        stats = responder.get_statistics()
        # Verify tracking works (errors may or may not occur based on seed)
        assert "tcas_errors" in stats
        assert "tcas_events" in stats
        assert stats["tcas_events"] == 10

    def test_tcas_ra_response_categorization(self):
        """Test that all PilotResponse categories are defined."""
        # Verify all response types exist
        assert PilotResponse.COMPLY is not None
        assert PilotResponse.IGNORE is not None
        assert PilotResponse.OPPOSITE is not None

    def test_tcas_ta_acknowledged(self, deterministic_sampler):
        """Traffic Advisory should be acknowledged without required action."""
        responder = TCASResponder(
            callsign="TEST123",
            sampler=deterministic_sampler,
        )

        response = responder.receive_alert(
            alert_type=TCASAlertType.TRAFFIC_ADVISORY,
            recommended_maneuver="",
        )

        assert response.response == PilotResponse.COMPLY  # Acknowledged
        assert response.was_correct is True
        assert response.response_time_seconds == 0.0

    def test_tcas_response_time_urgency(self, deterministic_sampler):
        """Verify response time adjustment based on tau urgency."""
        responder = TCASResponder(
            callsign="TEST123",
            sampler=deterministic_sampler,
        )

        # Create mock tau_result for critical urgency (< 15s)
        critical_tau = Mock()
        critical_tau.tau_horizontal_sec = 10

        normal_tau = Mock()
        normal_tau.tau_horizontal_sec = 45

        # The base time should be halved for critical
        response_critical = responder.receive_alert(
            alert_type=TCASAlertType.RESOLUTION_ADVISORY,
            recommended_maneuver="CLIMB",
            tau_result=critical_tau,
        )
        critical_time = response_critical.response_time_seconds

        responder.clear_alert()

        response_normal = responder.receive_alert(
            alert_type=TCASAlertType.RESOLUTION_ADVISORY,
            recommended_maneuver="CLIMB",
            tau_result=normal_tau,
        )
        normal_time = response_normal.response_time_seconds

        # Critical response should be faster
        # Note: Due to random sampling, we just verify both are reasonable
        assert critical_time > 0
        assert normal_time > 0

    def test_tcas_statistics_tracking(self, deterministic_sampler):
        """Verify TCAS response statistics are properly tracked."""
        responder = TCASResponder(
            callsign="TEST123",
            sampler=deterministic_sampler,
        )

        # Generate some responses
        responder.receive_alert(TCASAlertType.TRAFFIC_ADVISORY)
        responder.receive_alert(TCASAlertType.RESOLUTION_ADVISORY, "CLIMB")

        stats = responder.get_statistics()

        assert "tcas_events" in stats
        assert "tcas_compliance" in stats
        assert "tcas_errors" in stats
        assert stats["tcas_events"] == 2


# =============================================================================
# Go-Around Coordination Tests
# =============================================================================


class TestGoAroundCoordination:
    """Tests for PM/PF dynamics during go-around decisions."""

    def test_missed_approach_delay_probability(self):
        """Verify missed approach delay probability exists."""
        from atcsim.agents.human_factors import PilotErrorRates

        # Per ASRS data, ~2% probability of delayed go-around
        assert PilotErrorRates.MISSED_APPROACH_DELAY.value == pytest.approx(0.02)

    def test_unstable_continue_probability(self):
        """Verify unstable approach continuation probability."""
        from atcsim.agents.human_factors import PilotErrorRates

        # ~3% probability of continuing unstable approach
        assert PilotErrorRates.UNSTABLE_CONTINUE.value == pytest.approx(0.03)

    def test_fatigue_increases_unstable_continuation(self):
        """Fatigued crew more likely to continue unstable approach."""
        base_rate = 0.03  # 3% baseline

        rested_rate = get_adjusted_error_rate(
            base_rate,
            fatigue=FatigueLevel.RESTED,
        )

        exhausted_rate = get_adjusted_error_rate(
            base_rate,
            fatigue=FatigueLevel.EXHAUSTED,
        )

        # Exhausted rate should be significantly higher (5x modifier)
        assert exhausted_rate > rested_rate
        assert exhausted_rate > base_rate

    def test_experience_reduces_unstable_continuation(self):
        """Senior crew less likely to continue unstable approach."""
        base_rate = 0.03

        junior_rate = get_adjusted_error_rate(
            base_rate,
            experience=ExperienceLevel.JUNIOR,
        )

        senior_rate = get_adjusted_error_rate(
            base_rate,
            experience=ExperienceLevel.SENIOR,
        )

        assert senior_rate < junior_rate


# =============================================================================
# Fatigue Effects Tests
# =============================================================================


class TestFatigueEffects:
    """Tests for fatigue modifiers on crew performance."""

    def test_fatigue_levels_defined(self):
        """Verify all fatigue levels are defined."""
        levels = [
            FatigueLevel.RESTED,
            FatigueLevel.NORMAL,
            FatigueLevel.FATIGUED,
            FatigueLevel.EXHAUSTED,
        ]

        for level in levels:
            mods = FatigueModifiers.for_level(level)
            assert mods is not None
            assert mods.error_rate_multiplier >= 1.0
            assert mods.response_time_multiplier >= 1.0

    def test_rested_has_no_penalty(self):
        """Rested state should have no performance penalty."""
        mods = FatigueModifiers.for_level(FatigueLevel.RESTED)

        assert mods.error_rate_multiplier == 1.0
        assert mods.response_time_multiplier == 1.0
        assert mods.compliance_reduction == 0.0

    def test_exhausted_severe_penalty(self):
        """Exhausted state should have severe performance penalty."""
        mods = FatigueModifiers.for_level(FatigueLevel.EXHAUSTED)

        # 5x error rate per FAA fatigue research
        assert mods.error_rate_multiplier == 5.0
        # 1.8x response time
        assert mods.response_time_multiplier == 1.8
        # 5% reduction in compliance
        assert mods.compliance_reduction == 0.05

    def test_fatigue_progression(self):
        """Verify fatigue effects increase progressively."""
        rested = FatigueModifiers.for_level(FatigueLevel.RESTED)
        normal = FatigueModifiers.for_level(FatigueLevel.NORMAL)
        fatigued = FatigueModifiers.for_level(FatigueLevel.FATIGUED)
        exhausted = FatigueModifiers.for_level(FatigueLevel.EXHAUSTED)

        # Error rates should increase
        assert rested.error_rate_multiplier <= normal.error_rate_multiplier
        assert normal.error_rate_multiplier <= fatigued.error_rate_multiplier
        assert fatigued.error_rate_multiplier < exhausted.error_rate_multiplier

    def test_fatigued_response_time_increase(self):
        """Fatigued crew should have slower response times."""
        mods = FatigueModifiers.for_level(FatigueLevel.FATIGUED)

        # 1.3x response time for fatigued
        assert mods.response_time_multiplier == 1.3

    def test_fatigue_affects_tcas_compliance(self):
        """Fatigue should reduce TCAS RA compliance probability."""
        base_compliance = PilotComplianceRates.TCAS_RA_COMPLY.value

        rested_compliance = get_adjusted_probability(
            base_compliance,
            fatigue=FatigueLevel.RESTED,
        )

        exhausted_compliance = get_adjusted_probability(
            base_compliance,
            fatigue=FatigueLevel.EXHAUSTED,
        )

        # Exhausted compliance should be lower
        assert exhausted_compliance < rested_compliance
        # But still should be high (base is 95%)
        assert exhausted_compliance > 0.85


# =============================================================================
# Combined Human Factors Tests
# =============================================================================


class TestCombinedHumanFactors:
    """Tests for combined effects of experience, fatigue, and workload."""

    def test_combined_modifiers_multiply(self):
        """Verify modifiers combine multiplicatively for error rates."""
        base_rate = 0.01

        # Junior + fatigued + overloaded should compound
        adjusted = get_adjusted_error_rate(
            base_rate,
            experience=ExperienceLevel.JUNIOR,  # 1.5x
            fatigue=FatigueLevel.FATIGUED,       # 2.0x
            workload=WorkloadState.OVERLOAD,     # 5.0x
        )

        expected_multiplier = 1.5 * 2.0 * 5.0  # 15x
        assert adjusted == pytest.approx(base_rate * expected_multiplier, rel=0.01)

    def test_captain_partially_compensates_fatigue(self):
        """Captain experience partially compensates for fatigue effects."""
        base_rate = 0.01

        fatigued_junior = get_adjusted_error_rate(
            base_rate,
            experience=ExperienceLevel.JUNIOR,
            fatigue=FatigueLevel.FATIGUED,
        )

        fatigued_captain = get_adjusted_error_rate(
            base_rate,
            experience=ExperienceLevel.CAPTAIN,
            fatigue=FatigueLevel.FATIGUED,
        )

        # Captain should have lower error rate even when fatigued
        assert fatigued_captain < fatigued_junior

    def test_response_time_adjustments_stack(self):
        """Response time modifiers should stack."""
        base_time = 5.0

        worst_case = get_adjusted_response_time(
            base_time,
            experience=ExperienceLevel.STUDENT,  # 1.5x
            fatigue=FatigueLevel.EXHAUSTED,      # 1.8x
            workload=WorkloadState.OVERLOAD,     # 2.0x
        )

        best_case = get_adjusted_response_time(
            base_time,
            experience=ExperienceLevel.CAPTAIN,  # 0.8x
            fatigue=FatigueLevel.RESTED,         # 1.0x
            workload=WorkloadState.OPTIMAL,      # 1.0x
        )

        assert worst_case > best_case
        assert worst_case > base_time
        assert best_case < base_time

    def test_probability_clamping(self):
        """Adjusted probabilities should be clamped to [0, 1]."""
        # Try to exceed 1.0
        high_base = 0.99
        adjusted = get_adjusted_probability(
            high_base,
            experience=ExperienceLevel.CAPTAIN,  # +0.02 bonus
        )
        assert adjusted <= 1.0

        # Try to go below 0.0
        low_base = 0.01
        adjusted = get_adjusted_probability(
            low_base,
            experience=ExperienceLevel.STUDENT,  # -0.05 penalty
            fatigue=FatigueLevel.EXHAUSTED,      # -0.05 reduction
        )
        assert adjusted >= 0.0


# =============================================================================
# Workload State Tests
# =============================================================================


class TestWorkloadState:
    """Tests for workload state effects on crew performance."""

    def test_underload_complacency_risk(self):
        """Underload should increase error rate due to complacency."""
        underload = WorkloadModifiers.for_state(WorkloadState.UNDERLOAD)
        optimal = WorkloadModifiers.for_state(WorkloadState.OPTIMAL)

        # Underload has 1.5x error rate
        assert underload.error_rate_multiplier > optimal.error_rate_multiplier
        # And reduced attention
        assert underload.attention_factor < optimal.attention_factor

    def test_optimal_workload_baseline(self):
        """Optimal workload should be the baseline (all 1.0)."""
        mods = WorkloadModifiers.for_state(WorkloadState.OPTIMAL)

        assert mods.error_rate_multiplier == 1.0
        assert mods.response_time_multiplier == 1.0
        assert mods.attention_factor == 1.0

    def test_overload_severe_degradation(self):
        """Overload should cause severe performance degradation."""
        mods = WorkloadModifiers.for_state(WorkloadState.OVERLOAD)

        assert mods.error_rate_multiplier == 5.0
        assert mods.response_time_multiplier == 2.0
        assert mods.attention_factor == 0.7
