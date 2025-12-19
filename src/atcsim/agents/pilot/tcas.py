"""
TCAS response handling for pilot agent.

Handles processing of TCAS Traffic and Resolution Advisories
with probabilistic response modeling.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import List, Optional, TYPE_CHECKING

from atcsim.core.probabilistic import ProbabilisticSampler, TCASConstants
from atcsim.agents.human_factors import (
    ExperienceLevel,
    FatigueLevel,
    WorkloadState,
    PilotResponseTime,
    get_adjusted_probability,
    sample_response_time,
)
from atcsim.atc.tcas_model import TCASAlertType, PilotResponse

if TYPE_CHECKING:
    from atcsim.atc.geometric_cd import TauResult


logger = logging.getLogger(__name__)


@dataclass
class TCASResponse:
    """Pilot's response to a TCAS alert."""

    alert_type: TCASAlertType
    response: PilotResponse
    response_time_seconds: float
    maneuver_direction: Optional[str] = None  # "CLIMB" or "DESCEND"
    was_correct: bool = True
    callout_text: str = ""  # LLM-generated cockpit callout


class TCASResponder:
    """
    Handles TCAS alert responses for a pilot.

    Uses probabilities from PRISM tcas_performance.pm:
    - P_COMPLY = 0.95
    - P_OPPOSITE = 0.02
    """

    def __init__(
        self,
        callsign: str,
        sampler: ProbabilisticSampler,
        experience: ExperienceLevel = ExperienceLevel.STANDARD,
        fatigue: FatigueLevel = FatigueLevel.NORMAL,
        workload: WorkloadState = WorkloadState.OPTIMAL,
    ):
        """
        Initialize the TCAS responder.

        Args:
            callsign: Aircraft callsign
            sampler: Probabilistic sampler for decisions
            experience: Pilot experience level
            fatigue: Current fatigue level
            workload: Current workload state
        """
        self.callsign = callsign
        self.sampler = sampler
        self.experience = experience
        self.fatigue = fatigue
        self.workload = workload

        # State
        self.alert_active = False
        self.alert_type = TCASAlertType.NONE
        self.current_response: Optional[TCASResponse] = None

        # History
        self.response_history: List[TCASResponse] = []

        # Statistics
        self.total_errors = 0

    def receive_alert(
        self,
        alert_type: TCASAlertType,
        recommended_maneuver: str = "CLIMB",
        tau_result: Optional["TauResult"] = None,
    ) -> TCASResponse:
        """
        Process a TCAS alert and generate response.

        When tau_result is provided, adjusts response time based on urgency:
        - tau < 15s: Immediate response (50% base time)
        - tau < 30s: Expedited response (75% base time)
        - tau >= 30s: Normal response time

        Args:
            alert_type: TCAS alert type (TA or RA)
            recommended_maneuver: "CLIMB" or "DESCEND"
            tau_result: Optional tau calculation from geometric CD

        Returns:
            TCASResponse with pilot's action
        """
        self.alert_active = True
        self.alert_type = alert_type

        if alert_type == TCASAlertType.TRAFFIC_ADVISORY:
            # TA - just awareness, no required action
            response = TCASResponse(
                alert_type=alert_type,
                response=PilotResponse.COMPLY,  # Acknowledged
                response_time_seconds=0.0,
                was_correct=True,
            )
            self.current_response = response
            self.response_history.append(response)
            return response

        # RA - requires action
        # Adjust response time based on tau urgency
        base_time = PilotResponseTime.TCAS_RA_MEAN.value
        urgency = "NORMAL"

        if tau_result:
            tau_sec = tau_result.tau_horizontal_sec
            if tau_sec < 15:
                # Critical - immediate response required
                base_time *= 0.5
                urgency = "IMMEDIATE"
            elif tau_sec < 30:
                # Urgent - expedited response
                base_time *= 0.75
                urgency = "EXPEDITED"

        response_time = sample_response_time(
            base_time, self.sampler, self.experience, self.fatigue, self.workload,
            min_time=0.5  # TCAS responses can be very fast
        )

        # Sample compliance using PRISM constant
        comply_prob = get_adjusted_probability(
            TCASConstants.P_COMPLY.value,
            self.experience, self.fatigue, self.workload
        )

        if self.sampler.sample_bernoulli(comply_prob):
            # Comply with RA
            pilot_response = PilotResponse.COMPLY
            maneuver = recommended_maneuver
            was_correct = True
        else:
            # Non-compliance - check for opposite
            opposite_prob = 0.02 / (1 - TCASConstants.P_COMPLY.value)  # Conditional
            if self.sampler.sample_bernoulli(opposite_prob):
                pilot_response = PilotResponse.OPPOSITE
                maneuver = "DESCEND" if recommended_maneuver == "CLIMB" else "CLIMB"
                was_correct = False
                self.total_errors += 1
            else:
                pilot_response = PilotResponse.IGNORE
                maneuver = None
                was_correct = False
                self.total_errors += 1

        response = TCASResponse(
            alert_type=alert_type,
            response=pilot_response,
            response_time_seconds=response_time,
            maneuver_direction=maneuver,
            was_correct=was_correct,
        )

        self.current_response = response
        self.response_history.append(response)

        logger.info(
            f"{self.callsign}: TCAS RA response: {pilot_response.name} "
            f"({maneuver or 'no maneuver'}) in {response_time:.1f}s"
        )

        return response

    def clear_alert(self) -> None:
        """Clear active TCAS alert after resolution."""
        self.alert_active = False
        self.alert_type = TCASAlertType.NONE
        self.current_response = None

    def get_statistics(self) -> dict:
        """Get TCAS response statistics."""
        compliance = 1.0
        if self.response_history:
            complied = sum(
                1 for t in self.response_history
                if t.response == PilotResponse.COMPLY
            )
            compliance = complied / len(self.response_history)

        return {
            "tcas_events": len(self.response_history),
            "tcas_compliance": compliance,
            "tcas_errors": self.total_errors,
        }
