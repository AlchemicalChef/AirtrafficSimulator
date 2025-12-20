"""
Tests for stabilized approach criteria.

Verifies that ApproachHandler enforces TLA+ StabilizedApproach properties:
- MeetsStabilizationCriteria: gear, flaps, speed, glidepath, localizer, sink rate
- MustGoAround: mandatory triggers for unsafe conditions
- CrosswindLimitsRespected: wind limits enforced
"""

import pytest
from unittest.mock import MagicMock

from atcsim.agents.pilot.approach import (
    ApproachHandler,
    ApproachConfig,
    ApproachState,
    DEFAULT_VREF,
    MAX_DESCENT_RATE_STABLE,
    MAX_DESCENT_RATE_MANDATORY,
    MAX_CROSSWIND_IMC,
    MAX_CROSSWIND_VMC,
    MAX_GUST_FACTOR,
)
from atcsim.core.probabilistic import ProbabilisticSampler


@pytest.fixture
def sampler():
    """Deterministic sampler for testing."""
    s = ProbabilisticSampler(seed=42)
    # Override to always return False (no errors)
    s.sample_bernoulli = MagicMock(return_value=False)
    return s


@pytest.fixture
def handler(sampler):
    """ApproachHandler with default config."""
    return ApproachHandler(callsign="AAL123", sampler=sampler)


@pytest.fixture
def stable_state():
    """Fully stable approach state."""
    return ApproachState(
        gear_down=True,
        flaps_set=True,
        on_glidepath=True,
        on_localizer=True,
        airspeed=DEFAULT_VREF,  # Exactly on target
        vertical_speed=-700.0,  # Normal descent
        altitude_agl=800.0,
        glideslope_deviation=0.0,
        localizer_deviation=0.0,
        runway_in_sight=True,
        is_imc=False,
        crosswind=5.0,
        gust_factor=0.0,
    )


class TestMeetsStabilizationCriteria:
    """Test TLA+ MeetsStabilizationCriteria property."""

    def test_stable_when_all_criteria_met(self, handler, stable_state):
        """Should be stable when all criteria are met."""
        is_stable, deviations = handler.meets_stabilization_criteria(stable_state)
        assert is_stable
        assert deviations == []

    def test_unstable_gear_up(self, handler, stable_state):
        """Should be unstable when gear is up."""
        stable_state.gear_down = False
        is_stable, deviations = handler.meets_stabilization_criteria(stable_state)
        assert not is_stable
        assert "gear up" in deviations

    def test_unstable_flaps_not_set(self, handler, stable_state):
        """Should be unstable when flaps not in landing config."""
        stable_state.flaps_set = False
        is_stable, deviations = handler.meets_stabilization_criteria(stable_state)
        assert not is_stable
        assert "flaps not set" in deviations

    def test_unstable_too_fast(self, handler, stable_state):
        """Should be unstable when too fast (Vref + 15)."""
        stable_state.airspeed = DEFAULT_VREF + 15
        is_stable, deviations = handler.meets_stabilization_criteria(stable_state)
        assert not is_stable
        assert any("speed fast" in d for d in deviations)

    def test_unstable_too_slow(self, handler, stable_state):
        """Should be unstable when too slow (Vref - 15)."""
        stable_state.airspeed = DEFAULT_VREF - 15
        is_stable, deviations = handler.meets_stabilization_criteria(stable_state)
        assert not is_stable
        assert any("speed slow" in d for d in deviations)

    def test_stable_speed_within_tolerance(self, handler, stable_state):
        """Should be stable when speed within +/- 10 knots of Vref."""
        stable_state.airspeed = DEFAULT_VREF + 9
        is_stable, _ = handler.meets_stabilization_criteria(stable_state)
        assert is_stable

        stable_state.airspeed = DEFAULT_VREF - 9
        is_stable, _ = handler.meets_stabilization_criteria(stable_state)
        assert is_stable

    def test_unstable_high_sink_rate(self, handler, stable_state):
        """Should be unstable when sink rate > 1000 fpm."""
        stable_state.vertical_speed = -1200.0  # > 1000 fpm
        is_stable, deviations = handler.meets_stabilization_criteria(stable_state)
        assert not is_stable
        assert any("sink rate" in d for d in deviations)

    def test_stable_normal_sink_rate(self, handler, stable_state):
        """Should be stable with normal sink rate."""
        stable_state.vertical_speed = -900.0  # < 1000 fpm
        is_stable, _ = handler.meets_stabilization_criteria(stable_state)
        assert is_stable

    def test_unstable_glideslope_high(self, handler, stable_state):
        """Should be unstable when above glideslope."""
        stable_state.glideslope_deviation = 1.5  # > 1 dot high
        is_stable, deviations = handler.meets_stabilization_criteria(stable_state)
        assert not is_stable
        assert any("glideslope high" in d for d in deviations)

    def test_unstable_glideslope_low(self, handler, stable_state):
        """Should be unstable when below glideslope."""
        stable_state.glideslope_deviation = -1.5  # > 1 dot low
        is_stable, deviations = handler.meets_stabilization_criteria(stable_state)
        assert not is_stable
        assert any("glideslope low" in d for d in deviations)

    def test_unstable_localizer_right(self, handler, stable_state):
        """Should be unstable when right of localizer."""
        stable_state.localizer_deviation = 1.5  # > 1 dot right
        is_stable, deviations = handler.meets_stabilization_criteria(stable_state)
        assert not is_stable
        assert any("localizer right" in d for d in deviations)

    def test_unstable_localizer_left(self, handler, stable_state):
        """Should be unstable when left of localizer."""
        stable_state.localizer_deviation = -1.5  # > 1 dot left
        is_stable, deviations = handler.meets_stabilization_criteria(stable_state)
        assert not is_stable
        assert any("localizer left" in d for d in deviations)


class TestMandatoryGoAround:
    """Test TLA+ MustGoAround property."""

    def test_no_mandatory_when_stable(self, handler, stable_state):
        """Should not require mandatory go-around when stable."""
        must_go_around, reason = handler.check_mandatory_go_around(stable_state)
        assert not must_go_around
        assert reason is None

    def test_mandatory_excessive_sink_rate(self, handler, stable_state):
        """Should require go-around when sink rate > 1500 fpm."""
        stable_state.vertical_speed = -1600.0  # > 1500 fpm
        must_go_around, reason = handler.check_mandatory_go_around(stable_state)
        assert must_go_around
        assert "sink rate" in reason

    def test_mandatory_speed_exceedance(self, handler, stable_state):
        """Should require go-around when speed > Vref + 25."""
        stable_state.airspeed = DEFAULT_VREF + 30
        must_go_around, reason = handler.check_mandatory_go_around(stable_state)
        assert must_go_around
        assert "speed" in reason

    def test_mandatory_crosswind_imc(self, handler, stable_state):
        """Should require go-around when crosswind exceeds IMC limits."""
        stable_state.is_imc = True
        stable_state.crosswind = MAX_CROSSWIND_IMC + 5  # Exceed limit
        must_go_around, reason = handler.check_mandatory_go_around(stable_state)
        assert must_go_around
        assert "crosswind" in reason

    def test_mandatory_crosswind_vmc(self, handler, stable_state):
        """Should require go-around when crosswind exceeds VMC limits."""
        stable_state.is_imc = False
        stable_state.crosswind = MAX_CROSSWIND_VMC + 5  # Exceed limit
        must_go_around, reason = handler.check_mandatory_go_around(stable_state)
        assert must_go_around
        assert "crosswind" in reason

    def test_mandatory_excessive_gusts(self, handler, stable_state):
        """Should require go-around when gusts exceed limits."""
        stable_state.gust_factor = MAX_GUST_FACTOR + 5
        must_go_around, reason = handler.check_mandatory_go_around(stable_state)
        assert must_go_around
        assert "gusts" in reason

    def test_mandatory_no_visual_at_da_imc(self, handler, stable_state):
        """Should require go-around when no visual at DA in IMC."""
        stable_state.is_imc = True
        stable_state.altitude_agl = 500.0  # Below 1000 ft gate
        stable_state.runway_in_sight = False
        must_go_around, reason = handler.check_mandatory_go_around(stable_state)
        assert must_go_around
        assert "no runway visual" in reason

    def test_no_mandatory_visual_at_da_vmc(self, handler, stable_state):
        """Should not require go-around in VMC even without visual."""
        stable_state.is_imc = False
        stable_state.altitude_agl = 400.0  # Below 500 ft gate
        stable_state.runway_in_sight = False
        # This is unusual but not mandatory go-around in pure VMC
        must_go_around, _ = handler.check_mandatory_go_around(stable_state)
        assert not must_go_around


class TestFullStabilityAssessment:
    """Test assess_stability_full with combined criteria."""

    def test_stable_approach(self, handler, stable_state):
        """Should report stable when all criteria met."""
        is_stable, reason, is_mandatory = handler.assess_stability_full(stable_state)
        assert is_stable
        assert reason is None
        assert not is_mandatory

    def test_mandatory_overrides_stability(self, handler, stable_state):
        """Mandatory conditions should override stable parameters."""
        stable_state.vertical_speed = -1700.0  # Mandatory go-around
        is_stable, reason, is_mandatory = handler.assess_stability_full(stable_state)
        assert not is_stable
        assert is_mandatory
        assert "sink rate" in reason

    def test_unstable_not_mandatory_above_gate(self, handler, stable_state):
        """Unstable but above gate should not be mandatory."""
        stable_state.altitude_agl = 1500.0  # Above 1000 ft gate
        stable_state.gear_down = False  # Unstable
        is_stable, reason, is_mandatory = handler.assess_stability_full(stable_state)
        assert not is_stable
        assert not is_mandatory
        assert "gear up" in reason

    def test_unstable_at_gate_triggers_go_around(self, handler, stable_state):
        """Unstable at gate should trigger go-around (with pilot decision)."""
        stable_state.altitude_agl = 800.0  # Below 1000 ft IMC gate
        stable_state.is_imc = True
        stable_state.gear_down = False  # Unstable
        is_stable, reason, is_mandatory = handler.assess_stability_full(stable_state)
        assert not is_stable
        # Note: reason is returned because sampler returns False (no error)
        assert "gear up" in reason


class TestCrosswindLimits:
    """Test TLA+ CrosswindLimitsRespected property."""

    def test_crosswind_within_imc_limits(self, handler, stable_state):
        """Should accept crosswind within IMC limits."""
        stable_state.is_imc = True
        stable_state.crosswind = 15.0  # Within 20 kt limit
        must_go_around, _ = handler.check_mandatory_go_around(stable_state)
        assert not must_go_around

    def test_crosswind_within_vmc_limits(self, handler, stable_state):
        """Should accept crosswind within VMC limits."""
        stable_state.is_imc = False
        stable_state.crosswind = 22.0  # Within 25 kt limit
        must_go_around, _ = handler.check_mandatory_go_around(stable_state)
        assert not must_go_around

    def test_crosswind_at_imc_limit(self, handler, stable_state):
        """Should accept crosswind exactly at IMC limit."""
        stable_state.is_imc = True
        stable_state.crosswind = MAX_CROSSWIND_IMC
        must_go_around, _ = handler.check_mandatory_go_around(stable_state)
        assert not must_go_around


class TestVrefCalculation:
    """Test Vref calculation for different aircraft."""

    def test_narrowbody_vref(self):
        """Narrowbody should have lower Vref."""
        vref = ApproachHandler.calculate_vref("A320", 60000)
        assert 125 <= vref <= 140

    def test_widebody_vref(self):
        """Widebody should have higher Vref."""
        vref = ApproachHandler.calculate_vref("B788", 130000)
        assert 135 <= vref <= 150

    def test_superheavy_vref(self):
        """Super-heavy should have highest Vref."""
        vref = ApproachHandler.calculate_vref("A380", 390000)
        assert 140 <= vref <= 160

    def test_unknown_type_uses_default(self):
        """Unknown aircraft type should use default Vref."""
        vref = ApproachHandler.calculate_vref("UNKNOWN", 65000)
        assert vref == DEFAULT_VREF

    def test_weight_correction(self):
        """Heavier weight should increase Vref."""
        light_vref = ApproachHandler.calculate_vref("A320", 55000)
        heavy_vref = ApproachHandler.calculate_vref("A320", 70000)
        assert heavy_vref > light_vref


class TestCustomConfig:
    """Test ApproachHandler with custom configuration."""

    def test_custom_vref(self, sampler):
        """Should use custom Vref from config."""
        config = ApproachConfig(vref=150.0)
        handler = ApproachHandler("TEST", sampler, config=config)

        state = ApproachState(
            gear_down=True, flaps_set=True,
            airspeed=155.0,  # Within 10 of custom Vref
            vertical_speed=-700.0,
        )
        is_stable, deviations = handler.meets_stabilization_criteria(state)
        assert is_stable

    def test_custom_crosswind_limits(self, sampler):
        """Should use custom crosswind limits."""
        config = ApproachConfig(
            max_crosswind_imc=30.0,  # Higher than default
            max_crosswind_vmc=35.0,
        )
        handler = ApproachHandler("TEST", sampler, config=config)

        state = ApproachState(
            gear_down=True, flaps_set=True,
            airspeed=135.0, vertical_speed=-700.0,
            is_imc=True, crosswind=25.0,  # Would exceed default but within custom
        )
        must_go_around, _ = handler.check_mandatory_go_around(state)
        assert not must_go_around

    def test_custom_stabilization_gate(self, sampler):
        """Should use custom stabilization gate."""
        config = ApproachConfig(
            stabilization_gate_imc=1500.0,  # Higher than default 1000
        )
        handler = ApproachHandler("TEST", sampler, config=config)

        assert config.get_stabilization_gate(is_imc=True) == 1500.0
        assert config.get_stabilization_gate(is_imc=False) == 500.0


class TestLegacyAssessStability:
    """Test backward-compatible assess_stability method."""

    def test_stable_approach(self, handler):
        """Should report stable with good parameters."""
        is_stable, reason = handler.assess_stability(
            altitude_agl=800.0,
            airspeed_deviation=5.0,
            glideslope_deviation=0.5,
            localizer_deviation=0.3,
            configured=True,
        )
        assert is_stable
        assert reason is None

    def test_unstable_speed(self, handler):
        """Should report unstable with speed deviation."""
        is_stable, reason = handler.assess_stability(
            altitude_agl=800.0,
            airspeed_deviation=15.0,  # > 10 knots
            glideslope_deviation=0.5,
            localizer_deviation=0.3,
            configured=True,
        )
        assert not is_stable
        assert "speed" in reason

    def test_unstable_not_configured(self, handler):
        """Should report unstable when not configured."""
        is_stable, reason = handler.assess_stability(
            altitude_agl=800.0,
            airspeed_deviation=5.0,
            glideslope_deviation=0.5,
            localizer_deviation=0.3,
            configured=False,
        )
        assert not is_stable
        assert "configuration" in reason
