"""
Weather assessment for pilot agent.

Handles weather awareness and deviation requests
with probabilistic situational awareness modeling.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Callable, Optional, TYPE_CHECKING

from atcsim.core.probabilistic import ProbabilisticSampler
from atcsim.agents.human_factors import (
    ExperienceLevel,
    FatigueLevel,
    WorkloadState,
    SituationalAwareness,
    get_adjusted_probability,
)

if TYPE_CHECKING:
    from atcsim.data.weather_transitions import WeatherState


logger = logging.getLogger(__name__)


class WeatherAssessor:
    """
    Handles weather awareness and deviation requests for a pilot.

    Models situational awareness probabilities for weather detection
    and appropriate deviation requests.
    """

    def __init__(
        self,
        callsign: str,
        sampler: ProbabilisticSampler,
        experience: ExperienceLevel = ExperienceLevel.STANDARD,
        fatigue: FatigueLevel = FatigueLevel.NORMAL,
        workload: WorkloadState = WorkloadState.OPTIMAL,
        on_request: Optional[Callable[[str, dict], None]] = None,
    ):
        """
        Initialize the weather assessor.

        Args:
            callsign: Aircraft callsign
            sampler: Probabilistic sampler for decisions
            experience: Pilot experience level
            fatigue: Current fatigue level
            workload: Current workload state
            on_request: Callback when pilot makes a request
        """
        self.callsign = callsign
        self.sampler = sampler
        self.experience = experience
        self.fatigue = fatigue
        self.workload = workload
        self.on_request = on_request

        # State
        self.deviation_requested = False
        self.last_check: Optional[datetime] = None

    def assess(
        self,
        weather_state: "WeatherState",
    ) -> Optional[str]:
        """
        Assess weather and potentially request deviation.

        Args:
            weather_state: Current weather state

        Returns:
            Request type if deviation needed, None otherwise
        """
        self.last_check = datetime.now(timezone.utc)

        # Check awareness probability
        aware_prob = get_adjusted_probability(
            SituationalAwareness.WEATHER_AWARE.value,
            self.experience, self.fatigue, self.workload
        )

        if not self.sampler.sample_bernoulli(aware_prob):
            # Didn't notice weather change
            return None

        # Assess if deviation needed
        if weather_state.thunderstorm:
            self.deviation_requested = True
            return "weather_deviation"
        elif weather_state.is_severe:
            self.deviation_requested = True
            return "altitude_change"
        elif weather_state.icing and not weather_state.is_vmc:
            self.deviation_requested = True
            return "altitude_change"

        return None

    def request_deviation(
        self,
        deviation_type: str,
        direction: Optional[str] = None,
        distance_nm: Optional[float] = None,
    ) -> dict:
        """
        Generate a weather deviation request.

        Args:
            deviation_type: Type of deviation requested
            direction: Direction if lateral deviation
            distance_nm: Distance in NM if applicable

        Returns:
            Request parameters
        """
        request = {
            "type": deviation_type,
            "reason": "weather",
            "direction": direction,
            "distance_nm": distance_nm,
            "callsign": self.callsign,
            "timestamp": datetime.now(timezone.utc),
        }

        if self.on_request:
            self.on_request("weather_deviation", request)

        return request
