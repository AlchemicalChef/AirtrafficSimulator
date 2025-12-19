"""
Approach and landing handling for pilot agent.

Handles approach stability assessment and go-around decisions
with probabilistic error modeling.
"""

from __future__ import annotations

import logging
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


class ApproachHandler:
    """
    Handles approach stability assessment and go-around decisions.

    Models the probability of continuing an unstable approach,
    which should be zero per SOP but realistically is non-zero.
    """

    def __init__(
        self,
        callsign: str,
        sampler: ProbabilisticSampler,
        experience: ExperienceLevel = ExperienceLevel.STANDARD,
        fatigue: FatigueLevel = FatigueLevel.NORMAL,
        workload: WorkloadState = WorkloadState.OPTIMAL,
        on_error: Optional[Callable[["PilotAction"], None]] = None,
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
        """
        self.callsign = callsign
        self.sampler = sampler
        self.experience = experience
        self.fatigue = fatigue
        self.workload = workload
        self.on_error = on_error

        # Statistics
        self.total_errors = 0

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

        if abs(airspeed_deviation) > 10:
            unstable_reasons.append("speed")
        if abs(glideslope_deviation) > 1.0:
            unstable_reasons.append("glideslope")
        if abs(localizer_deviation) > 1.0:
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
