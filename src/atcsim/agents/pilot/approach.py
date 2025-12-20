"""
Approach and landing handling for pilot agent.

Handles approach stability assessment and go-around decisions
with probabilistic error modeling.

Implements TLA+ StabilizedApproach properties:
- MeetsStabilizationCriteria: gear, flaps, speed, glidepath, localizer, sink rate
- MustGoAround: mandatory triggers for unsafe conditions
- CrosswindLimitsRespected: wind limits enforced

Correspondence: specs/tla/StabilizedApproach.tla
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Callable, Optional, TYPE_CHECKING

from atcsim.core.probabilistic import ProbabilisticSampler
from atcsim.agents.human_factors import (
    ExperienceLevel,
    FatigueLevel,
    WorkloadState,
    PilotErrorRates,
    get_adjusted_error_rate,
)

if TYPE_CHECKING:
    from atcsim.agents.pilot.clearance import PilotAction


logger = logging.getLogger(__name__)


# Stabilization criteria constants (from TLA+ spec)
DEFAULT_VREF = 135.0  # Typical Vref for narrowbody
MAX_SPEED_DEVIATION = 10.0  # Vref +/- 10 knots for stable
MAX_FINAL_SPEED_OVER = 25.0  # Vref + 25 = mandatory go-around
MAX_DESCENT_RATE_STABLE = 1000.0  # fpm - stable limit
MAX_DESCENT_RATE_MANDATORY = 1500.0  # fpm - mandatory go-around
MAX_GLIDESLOPE_DEVIATION = 1.0  # dots
MAX_LOCALIZER_DEVIATION = 1.0  # dots
MAX_CROSSWIND_IMC = 20.0  # knots
MAX_CROSSWIND_VMC = 25.0  # knots
MAX_GUST_FACTOR = 15.0  # knots above steady wind


@dataclass
class ApproachConfig:
    """
    Configuration for stabilized approach criteria.

    These values can be customized per aircraft type or airline SOP.
    """

    # Speed limits
    vref: float = DEFAULT_VREF  # Reference landing speed
    max_speed_deviation: float = MAX_SPEED_DEVIATION  # +/- for stable
    max_final_speed_over: float = MAX_FINAL_SPEED_OVER  # Mandatory go-around

    # Sink rate limits (fpm, positive values)
    max_descent_rate_stable: float = MAX_DESCENT_RATE_STABLE
    max_descent_rate_mandatory: float = MAX_DESCENT_RATE_MANDATORY

    # Glidepath/localizer
    max_glideslope_deviation: float = MAX_GLIDESLOPE_DEVIATION  # dots
    max_localizer_deviation: float = MAX_LOCALIZER_DEVIATION  # dots

    # Wind limits
    max_crosswind_imc: float = MAX_CROSSWIND_IMC  # knots
    max_crosswind_vmc: float = MAX_CROSSWIND_VMC  # knots
    max_gust_factor: float = MAX_GUST_FACTOR  # knots

    # Stabilization gates (feet AGL)
    stabilization_gate_imc: float = 1000.0
    stabilization_gate_vmc: float = 500.0

    def get_stabilization_gate(self, is_imc: bool) -> float:
        """Get stabilization gate altitude for weather conditions."""
        return self.stabilization_gate_imc if is_imc else self.stabilization_gate_vmc

    def get_max_crosswind(self, is_imc: bool) -> float:
        """Get maximum crosswind for weather conditions."""
        return self.max_crosswind_imc if is_imc else self.max_crosswind_vmc


@dataclass
class ApproachState:
    """
    Current state of aircraft on approach.

    Captures all parameters needed for stabilization assessment
    per TLA+ MeetsStabilizationCriteria.
    """

    # Configuration state
    gear_down: bool = False
    flaps_set: bool = False  # Flaps in landing configuration

    # Navigation state
    on_glidepath: bool = True  # Within glideslope tolerance
    on_localizer: bool = True  # Within localizer tolerance

    # Performance state
    airspeed: float = 140.0  # Current indicated airspeed (knots)
    vertical_speed: float = -700.0  # fpm (negative = descending)
    altitude_agl: float = 2000.0  # Altitude above ground level

    # Deviations
    glideslope_deviation: float = 0.0  # Dots (+/- 1.0 range)
    localizer_deviation: float = 0.0  # Dots (+/- 1.0 range)

    # Visual conditions
    runway_in_sight: bool = True
    is_imc: bool = False  # IMC vs VMC

    # Wind conditions
    crosswind: float = 5.0  # knots (absolute value)
    gust_factor: float = 0.0  # knots above steady wind


class ApproachHandler:
    """
    Handles approach stability assessment and go-around decisions.

    Models the probability of continuing an unstable approach,
    which should be zero per SOP but realistically is non-zero.

    Implements TLA+ StabilizedApproach criteria:
    - MeetsStabilizationCriteria: all parameters within limits
    - MustGoAround: mandatory triggers that override pilot discretion
    """

    def __init__(
        self,
        callsign: str,
        sampler: ProbabilisticSampler,
        experience: ExperienceLevel = ExperienceLevel.STANDARD,
        fatigue: FatigueLevel = FatigueLevel.NORMAL,
        workload: WorkloadState = WorkloadState.OPTIMAL,
        on_error: Optional[Callable[["PilotAction"], None]] = None,
        config: Optional[ApproachConfig] = None,
    ):
        """
        Initialize the approach handler.

        Args:
            callsign: Aircraft callsign
            sampler: Probabilistic sampler for decisions
            experience: Pilot experience level
            fatigue: Current fatigue level
            workload: Current workload state
            on_error: Callback when pilot error occurs
            config: Approach configuration (defaults to standard values)
        """
        self.callsign = callsign
        self.sampler = sampler
        self.experience = experience
        self.fatigue = fatigue
        self.workload = workload
        self.on_error = on_error
        self.config = config or ApproachConfig()

        # Statistics
        self.total_errors = 0

    def check_mandatory_go_around(
        self,
        state: ApproachState,
    ) -> tuple[bool, Optional[str]]:
        """
        Check for mandatory go-around conditions per TLA+ MustGoAround.

        These conditions override pilot discretion - a go-around is mandatory.

        Args:
            state: Current approach state

        Returns:
            (must_go_around, reason_if_mandatory)
        """
        reasons = []

        # TLA+: Excessive sink rate (> 1500 fpm)
        descent_rate = abs(state.vertical_speed)
        if descent_rate > self.config.max_descent_rate_mandatory:
            reasons.append(f"sink rate {descent_rate:.0f} fpm")

        # TLA+: Speed exceedance (Vref + 25)
        speed_over = state.airspeed - self.config.vref
        if speed_over > self.config.max_final_speed_over:
            reasons.append(f"speed +{speed_over:.0f} kts")

        # TLA+: Crosswind exceeds limits
        max_crosswind = self.config.get_max_crosswind(state.is_imc)
        if state.crosswind > max_crosswind:
            reasons.append(f"crosswind {state.crosswind:.0f} kts")

        # TLA+: Gust exceeds limits
        if state.gust_factor > self.config.max_gust_factor:
            reasons.append(f"gusts +{state.gust_factor:.0f} kts")

        # TLA+: At DA without runway in sight (IMC only)
        stabilization_gate = self.config.get_stabilization_gate(state.is_imc)
        if (state.is_imc and
            state.altitude_agl <= stabilization_gate and
            not state.runway_in_sight):
            reasons.append("no runway visual at DA")

        if reasons:
            return True, ", ".join(reasons)
        return False, None

    def meets_stabilization_criteria(
        self,
        state: ApproachState,
    ) -> tuple[bool, list[str]]:
        """
        Check if approach meets stabilization criteria per TLA+ MeetsStabilizationCriteria.

        Args:
            state: Current approach state

        Returns:
            (is_stabilized, list_of_deviations)
        """
        deviations = []

        # TLA+: gearDown[ac]
        if not state.gear_down:
            deviations.append("gear up")

        # TLA+: flapsSet[ac]
        if not state.flaps_set:
            deviations.append("flaps not set")

        # TLA+: airspeed within Vref +/- deviation
        speed_deviation = state.airspeed - self.config.vref
        if abs(speed_deviation) > self.config.max_speed_deviation:
            direction = "fast" if speed_deviation > 0 else "slow"
            deviations.append(f"speed {direction} ({abs(speed_deviation):.0f} kts)")

        # TLA+: verticalSpeed >= MaxDescentRate
        descent_rate = abs(state.vertical_speed)
        if descent_rate > self.config.max_descent_rate_stable:
            deviations.append(f"sink rate ({descent_rate:.0f} fpm)")

        # TLA+: onGlidepath[ac]
        if abs(state.glideslope_deviation) > self.config.max_glideslope_deviation:
            direction = "high" if state.glideslope_deviation > 0 else "low"
            deviations.append(f"glideslope {direction}")

        # TLA+: onLocalizer[ac]
        if abs(state.localizer_deviation) > self.config.max_localizer_deviation:
            direction = "right" if state.localizer_deviation > 0 else "left"
            deviations.append(f"localizer {direction}")

        return len(deviations) == 0, deviations

    def assess_stability_full(
        self,
        state: ApproachState,
    ) -> tuple[bool, Optional[str], bool]:
        """
        Full stability assessment using TLA+ criteria.

        Args:
            state: Current approach state

        Returns:
            (is_stable, reason_if_unstable, is_mandatory_go_around)
        """
        from atcsim.agents.pilot.clearance import PilotAction

        # First check mandatory go-around conditions
        must_go_around, mandatory_reason = self.check_mandatory_go_around(state)
        if must_go_around:
            logger.info(
                f"{self.callsign}: MANDATORY go-around ({mandatory_reason})"
            )
            return False, mandatory_reason, True

        # Then check stabilization criteria
        is_stabilized, deviations = self.meets_stabilization_criteria(state)

        if is_stabilized:
            return True, None, False

        # Unstable - check if at or below stabilization gate
        stabilization_gate = self.config.get_stabilization_gate(state.is_imc)

        if state.altitude_agl <= stabilization_gate:
            # At or below gate and unstable - should go around
            # But model pilot error (continuing unstable)
            continue_prob = get_adjusted_error_rate(
                PilotErrorRates.UNSTABLE_CONTINUE.value,
                self.experience, self.fatigue, self.workload
            )

            if self.sampler.sample_bernoulli(continue_prob):
                # Error: continuing unstable below gate
                self.total_errors += 1
                reason_str = ", ".join(deviations)
                logger.warning(
                    f"{self.callsign}: Continuing unstable approach below gate "
                    f"({reason_str})"
                )
                if self.on_error:
                    action = PilotAction(
                        action_type="unstable_continue",
                        was_error=True,
                        error_type="unstable_approach",
                    )
                    self.on_error(action)
                return False, None, False  # Continuing anyway (error)

        reason_str = ", ".join(deviations)
        return False, reason_str, False

    def assess_stability(
        self,
        altitude_agl: float,
        airspeed_deviation: float,
        glideslope_deviation: float,
        localizer_deviation: float,
        configured: bool,
    ) -> tuple[bool, Optional[str]]:
        """
        Assess approach stability and decide go-around.

        Legacy method for backward compatibility. For full TLA+ compliance,
        use assess_stability_full() with ApproachState.

        Args:
            altitude_agl: Altitude above ground level
            airspeed_deviation: Speed deviation from target (knots)
            glideslope_deviation: Glideslope deviation (dots)
            localizer_deviation: Localizer deviation (dots)
            configured: Whether aircraft is properly configured

        Returns:
            (is_stable, reason_if_unstable)
        """
        from atcsim.agents.pilot.clearance import PilotAction

        # Check stability criteria at 1000 ft AGL (or 500 ft for visual)
        stability_gate = 1000 if altitude_agl > 500 else 500

        unstable_reasons = []

        if abs(airspeed_deviation) > self.config.max_speed_deviation:
            unstable_reasons.append("speed")
        if abs(glideslope_deviation) > self.config.max_glideslope_deviation:
            unstable_reasons.append("glideslope")
        if abs(localizer_deviation) > self.config.max_localizer_deviation:
            unstable_reasons.append("localizer")
        if not configured:
            unstable_reasons.append("configuration")

        if not unstable_reasons:
            return True, None

        # Unstable - decide whether to continue or go around
        # Probability of continuing unstable approach (should be 0 per SOP!)
        continue_prob = get_adjusted_error_rate(
            PilotErrorRates.UNSTABLE_CONTINUE.value,
            self.experience, self.fatigue, self.workload
        )

        if self.sampler.sample_bernoulli(continue_prob):
            # Error: continuing unstable
            self.total_errors += 1
            logger.warning(
                f"{self.callsign}: Continuing unstable approach "
                f"({', '.join(unstable_reasons)})"
            )
            if self.on_error:
                action = PilotAction(
                    action_type="unstable_continue",
                    was_error=True,
                    error_type="unstable_approach",
                )
                self.on_error(action)
            return False, None  # Continuing anyway
        else:
            return False, ", ".join(unstable_reasons)

    @staticmethod
    def calculate_vref(aircraft_type: str, weight_kg: float) -> float:
        """
        Calculate Vref based on aircraft type and weight.

        Simplified model - real calculation would use performance tables.

        Args:
            aircraft_type: ICAO aircraft type code
            weight_kg: Current landing weight in kg

        Returns:
            Vref in knots
        """
        # Simplified Vref calculation based on aircraft category
        # Real Vref depends on weight, flap setting, and other factors
        base_vref = {
            # Regional jets
            "E170": 120, "E175": 122, "E190": 128, "E195": 130,
            "CRJ7": 125, "CRJ9": 128, "CRJ1": 130,
            # Narrowbody
            "A319": 125, "A320": 130, "A321": 135, "A20N": 130, "A21N": 135,
            "B737": 132, "B738": 134, "B739": 138, "B38M": 135, "B39M": 140,
            "B752": 135, "B753": 140,
            # Widebody
            "A332": 140, "A333": 142, "A359": 140, "A35K": 142,
            "B763": 138, "B764": 140, "B772": 145, "B77W": 150, "B77L": 148,
            "B788": 140, "B789": 142, "B78X": 145,
            "B744": 155, "B748": 155,
            # Super-heavy
            "A380": 145, "A388": 145,
        }

        # Get base Vref or default
        vref_base = base_vref.get(aircraft_type, DEFAULT_VREF)

        # Weight correction (simplified: +1 kt per 2000 kg above base weight)
        # Assume base weight is typical landing weight for the type
        base_weights = {
            "A320": 60000, "A321": 70000, "B738": 58000, "B788": 130000,
            "B77W": 190000, "A380": 390000,
        }
        base_weight = base_weights.get(aircraft_type, 65000)
        weight_correction = max(0, (weight_kg - base_weight) / 2000)

        return vref_base + weight_correction
