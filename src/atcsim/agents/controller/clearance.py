"""
Clearance handling for controller agent.

Handles issuing clearances and verifying readbacks
with probabilistic error modeling.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Callable, Dict, List, Optional, TYPE_CHECKING

from atcsim.core.probabilistic import ProbabilisticSampler
from atcsim.agents.human_factors import (
    ExperienceLevel,
    FatigueLevel,
    WorkloadState,
    ControllerErrorRates,
    get_adjusted_error_rate,
    sample_response_time,
)
from atcsim.entities.clearance import Clearance

if TYPE_CHECKING:
    pass


logger = logging.getLogger(__name__)


@dataclass
class ControllerAction:
    """An action taken by the controller."""

    id: str = field(default_factory=lambda: str(__import__('uuid').uuid4()))
    action_type: str = ""
    target_callsign: str = ""
    clearance_issued: Optional[Clearance] = None
    was_error: bool = False
    error_type: Optional[str] = None
    response_time_seconds: float = 0.0
    initiated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    transmission_text: str = ""  # LLM-generated transmission text


class ClearanceManager:
    """
    Handles clearance issuance and readback verification.

    Models:
    - Response time for issuing clearances
    - Error probability when issuing
    - Probability of missing readback errors
    """

    def __init__(
        self,
        position_id: str,
        sampler: ProbabilisticSampler,
        experience: ExperienceLevel = ExperienceLevel.STANDARD,
        fatigue: FatigueLevel = FatigueLevel.NORMAL,
        on_clearance_issued: Optional[Callable[[Clearance], None]] = None,
        on_error: Optional[Callable[[ControllerAction], None]] = None,
    ):
        """
        Initialize the clearance manager.

        Args:
            position_id: Controller position identifier
            sampler: Probabilistic sampler for decisions
            experience: Controller experience level
            fatigue: Current fatigue level
            on_clearance_issued: Callback when clearance is issued
            on_error: Callback when error occurs
        """
        self.position_id = position_id
        self.sampler = sampler
        self.experience = experience
        self.fatigue = fatigue
        self.workload = WorkloadState.OPTIMAL
        self.on_clearance_issued = on_clearance_issued
        self.on_error = on_error

        # Active clearances awaiting readback
        self.awaiting_readback: Dict[str, Clearance] = {}

        # History
        self.action_history: List[ControllerAction] = []

        # Statistics
        self.total_clearances = 0
        self.total_errors = 0
        self.total_readback_misses = 0
        self.last_action: Optional[datetime] = None

    def issue(
        self,
        callsign: str,
        clearance: Clearance,
    ) -> tuple[Clearance, float, bool]:
        """
        Issue a clearance to an aircraft.

        Args:
            callsign: Aircraft callsign
            clearance: Clearance to issue

        Returns:
            (clearance, response_time, was_error) tuple
        """
        self.total_clearances += 1

        # Calculate response time
        base_time = 2.0  # Base time to formulate clearance
        response_time = sample_response_time(
            base_time, self.sampler, self.experience, self.fatigue, self.workload
        )

        # Check for error in clearance
        error_rate = get_adjusted_error_rate(
            ControllerErrorRates.BASE_ERROR_RATE.value,
            self.experience, self.fatigue, self.workload
        )

        was_error = False
        if self.sampler.sample_bernoulli(error_rate):
            was_error = True
            self.total_errors += 1
            logger.warning(f"{self.position_id}: Error issuing clearance to {callsign}")

        # Track for readback verification
        self.awaiting_readback[callsign] = clearance

        # Record action
        action = ControllerAction(
            action_type="issue_clearance",
            target_callsign=callsign,
            clearance_issued=clearance,
            response_time_seconds=response_time,
            was_error=was_error,
        )
        self.action_history.append(action)
        self.last_action = datetime.now(timezone.utc)

        if self.on_clearance_issued:
            self.on_clearance_issued(clearance)

        if was_error and self.on_error:
            self.on_error(action)

        return clearance, response_time, was_error

    def verify_readback(
        self,
        callsign: str,
        readback_correct: bool,
    ) -> bool:
        """
        Verify pilot's readback of clearance.

        Args:
            callsign: Aircraft callsign
            readback_correct: Whether the readback was correct

        Returns:
            True if readback verified (correct or error missed),
            False if incorrect readback caught
        """
        if callsign not in self.awaiting_readback:
            return True

        clearance = self.awaiting_readback[callsign]

        if readback_correct:
            # Correct readback - remove from tracking
            del self.awaiting_readback[callsign]
            clearance.mark_acknowledged()
            return True

        # Incorrect readback - check if controller catches it
        miss_prob = get_adjusted_error_rate(
            ControllerErrorRates.READBACK_MISS.value,
            self.experience, self.fatigue, self.workload
        )

        if self.sampler.sample_bernoulli(miss_prob):
            # Controller missed the error
            self.total_readback_misses += 1
            logger.warning(
                f"{self.position_id}: Missed readback error from {callsign}"
            )
            del self.awaiting_readback[callsign]
            clearance.mark_acknowledged()  # Acknowledged despite error
            return True
        else:
            # Controller caught the error - request re-read
            logger.info(
                f"{self.position_id}: Caught readback error from {callsign}"
            )
            return False

    def remove_aircraft(self, callsign: str) -> None:
        """Remove an aircraft from readback tracking."""
        if callsign in self.awaiting_readback:
            del self.awaiting_readback[callsign]

    def get_statistics(self) -> dict:
        """Get clearance handling statistics."""
        return {
            "total_clearances": self.total_clearances,
            "total_errors": self.total_errors,
            "readback_misses": self.total_readback_misses,
            "error_rate": (
                self.total_errors / self.total_clearances
                if self.total_clearances > 0
                else 0.0
            ),
        }
