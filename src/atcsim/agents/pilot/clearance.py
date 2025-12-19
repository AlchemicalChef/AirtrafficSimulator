"""
Clearance handling for pilot agent.

Handles receiving, reading back, and deciding compliance
for ATC clearances with probabilistic error modeling.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum, auto
from typing import List, Optional, TYPE_CHECKING
from uuid import uuid4

from atcsim.core.probabilistic import ProbabilisticSampler
from atcsim.agents.human_factors import (
    ExperienceLevel,
    FatigueLevel,
    WorkloadState,
    PilotResponseTime,
    PilotComplianceRates,
    get_adjusted_probability,
    sample_response_time,
)
from atcsim.entities.clearance import Clearance, ClearanceType

if TYPE_CHECKING:
    from atcsim.atc.tcas_model import TCASAlertType, PilotResponse
    from atcsim.agents.pilot.tcas import TCASResponse


logger = logging.getLogger(__name__)


class PilotDecision(Enum):
    """Pilot decision outcome."""

    COMPLY = auto()  # Follow instruction
    UNABLE = auto()  # Cannot comply (report unable)
    REQUEST_ALTERNATIVE = auto()  # Request different clearance
    IGNORE = auto()  # Ignore (error)
    DELAY = auto()  # Delayed compliance


@dataclass
class ReadbackResult:
    """Result of a clearance readback."""

    clearance_id: str
    was_correct: bool
    error_type: Optional[str] = None  # "altitude", "heading", "callsign", etc.
    actual_value: Optional[str] = None  # What pilot said
    expected_value: Optional[str] = None  # What was correct
    response_time_seconds: float = 0.0
    transmission_text: str = ""  # LLM-generated natural language transmission


@dataclass
class PilotAction:
    """An action taken or planned by the pilot."""

    id: str = field(default_factory=lambda: str(uuid4()))
    action_type: str = ""
    target_value: Optional[float] = None  # Altitude, heading, speed, etc.
    initiated_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    clearance_id: Optional[str] = None  # Related clearance
    was_error: bool = False  # Was this an error action
    error_type: Optional[str] = None


class ClearanceHandler:
    """
    Handles clearance processing for a pilot.

    Models:
    - Response delay (time to begin readback)
    - Readback accuracy (correct or error)
    - Compliance decision (comply, unable, delay)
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
        Initialize the clearance handler.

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

        # History
        self.readback_history: List[ReadbackResult] = []

        # Statistics
        self.total_clearances = 0
        self.total_complied = 0
        self.total_errors = 0

    def receive_clearance(
        self,
        clearance: Clearance,
        tcas_alert_active: bool = False,
        tcas_response: Optional["TCASResponse"] = None,
    ) -> tuple[PilotDecision, ReadbackResult]:
        """
        Receive and process a clearance from ATC.

        Args:
            clearance: The clearance received
            tcas_alert_active: Whether TCAS RA is active
            tcas_response: Current TCAS response if any

        Returns:
            (decision, readback_result) tuple
        """
        self.total_clearances += 1

        # Calculate response time
        base_time = PilotResponseTime.READBACK_MEAN.value
        response_time = sample_response_time(
            base_time, self.sampler, self.experience, self.fatigue, self.workload,
            min_time=0.5  # Pilot responses can be faster than controller
        )

        # Generate readback with possible error
        readback_result = self._generate_readback(clearance, response_time)
        self.readback_history.append(readback_result)

        # Determine compliance decision
        decision = self._decide_compliance(
            clearance, tcas_alert_active, tcas_response
        )

        if decision == PilotDecision.COMPLY:
            self.total_complied += 1

        return decision, readback_result

    def _generate_readback(
        self,
        clearance: Clearance,
        response_time: float,
    ) -> ReadbackResult:
        """Generate readback with possible error."""
        # Determine error probability based on clearance type
        if clearance.altitude is not None:
            correct_prob = get_adjusted_probability(
                PilotComplianceRates.ALTITUDE_READBACK_CORRECT.value,
                self.experience, self.fatigue, self.workload
            )
            error_type = "altitude"
            expected = str(clearance.altitude)
        elif clearance.heading is not None:
            correct_prob = get_adjusted_probability(
                PilotComplianceRates.HEADING_READBACK_CORRECT.value,
                self.experience, self.fatigue, self.workload
            )
            error_type = "heading"
            expected = f"{clearance.heading:03d}"
        elif clearance.clearance_type == ClearanceType.CONTACT:
            correct_prob = get_adjusted_probability(
                PilotComplianceRates.FREQ_READBACK_CORRECT.value,
                self.experience, self.fatigue, self.workload
            )
            error_type = "frequency"
            expected = clearance.frequency
        else:
            correct_prob = 0.98
            error_type = "other"
            expected = ""

        # Check for callsign confusion
        callsign_correct = self.sampler.sample_bernoulli(
            1.0 - PilotComplianceRates.CALLSIGN_CONFUSION.value
        )
        if not callsign_correct:
            return ReadbackResult(
                clearance_id=clearance.id,
                was_correct=False,
                error_type="callsign",
                expected_value=clearance.aircraft_callsign,
                actual_value=self._generate_confused_callsign(),
                response_time_seconds=response_time,
            )

        # Check for value readback error
        was_correct = self.sampler.sample_bernoulli(correct_prob)

        if was_correct:
            return ReadbackResult(
                clearance_id=clearance.id,
                was_correct=True,
                response_time_seconds=response_time,
            )
        else:
            self.total_errors += 1
            return ReadbackResult(
                clearance_id=clearance.id,
                was_correct=False,
                error_type=error_type,
                expected_value=expected,
                actual_value=self._generate_readback_error(error_type, expected),
                response_time_seconds=response_time,
            )

    def _generate_confused_callsign(self) -> str:
        """Generate a confused callsign (similar to correct one)."""
        if self.callsign and len(self.callsign) > 0:
            chars = list(self.callsign)
            if chars[-1].isdigit():
                new_digit = (int(chars[-1]) + self.sampler._rng.choice([1, -1])) % 10
                chars[-1] = str(new_digit)
            return "".join(chars)
        return self.callsign

    def _generate_readback_error(self, error_type: str, expected: str) -> str:
        """Generate a plausible readback error."""
        if not expected:
            return expected

        if error_type == "altitude":
            try:
                alt = int(expected)
                error_options = [
                    alt + 1000,
                    alt - 1000,
                    alt + 10000,  # FL transposition
                ]
                return str(self.sampler._rng.choice(error_options))
            except ValueError:
                return expected

        elif error_type == "heading":
            try:
                hdg = int(expected)
                error_options = [
                    (hdg + 10) % 360,
                    (hdg - 10) % 360,
                    (hdg + 100) % 360,  # Digit transposition
                ]
                return f"{self.sampler._rng.choice(error_options):03d}"
            except ValueError:
                return expected

        elif error_type == "frequency":
            if "." in expected:
                parts = expected.split(".")
                if len(parts) == 2:
                    decimal = parts[1]
                    if len(decimal) > 0:
                        new_decimal = str(int(decimal[-1]) + 1 % 10)
                        return f"{parts[0]}.{decimal[:-1]}{new_decimal}"
            return expected

        return expected

    def _decide_compliance(
        self,
        clearance: Clearance,
        tcas_alert_active: bool,
        tcas_response: Optional["TCASResponse"],
    ) -> PilotDecision:
        """Decide whether to comply with clearance."""
        from atcsim.atc.tcas_model import TCASAlertType

        # TCAS RA takes priority - unable if conflicting
        if tcas_alert_active:
            if tcas_response and self._clearance_conflicts_with_tcas(
                clearance, tcas_response
            ):
                logger.info(
                    f"{self.callsign}: Unable to comply - TCAS RA in progress"
                )
                return PilotDecision.UNABLE

        # Normal compliance check
        comply_prob = get_adjusted_probability(
            PilotComplianceRates.CLEARANCE_COMPLY.value,
            self.experience, self.fatigue, self.workload
        )

        if self.sampler.sample_bernoulli(comply_prob):
            return PilotDecision.COMPLY
        else:
            # Non-compliance - decide reason
            if self.sampler.sample_bernoulli(0.7):
                return PilotDecision.UNABLE
            else:
                return PilotDecision.DELAY

    def _clearance_conflicts_with_tcas(
        self,
        clearance: Clearance,
        tcas_response: "TCASResponse",
    ) -> bool:
        """Check if clearance conflicts with active TCAS RA."""
        if clearance.clearance_type in (
            ClearanceType.CLIMB_MAINTAIN,
            ClearanceType.DESCEND_MAINTAIN,
        ):
            if tcas_response.maneuver_direction == "CLIMB":
                return clearance.clearance_type == ClearanceType.DESCEND_MAINTAIN
            elif tcas_response.maneuver_direction == "DESCEND":
                return clearance.clearance_type == ClearanceType.CLIMB_MAINTAIN

        return False

    def determine_unable_reason(
        self,
        clearance: Clearance,
        tcas_alert_active: bool,
    ) -> str:
        """Determine reason for being unable to comply."""
        if tcas_alert_active:
            return "TCAS RA"
        elif clearance.clearance_type in (
            ClearanceType.CLIMB_MAINTAIN,
            ClearanceType.DESCEND_MAINTAIN,
        ):
            reasons = ["traffic", "performance", "turbulence", "weather"]
            return self.sampler._rng.choice(reasons)
        elif clearance.clearance_type == ClearanceType.TURN_HEADING:
            reasons = ["traffic", "terrain", "weather"]
            return self.sampler._rng.choice(reasons)
        else:
            return "operational"

    def get_statistics(self) -> dict:
        """Get clearance handling statistics."""
        readback_accuracy = 1.0
        if self.readback_history:
            correct = sum(1 for r in self.readback_history if r.was_correct)
            readback_accuracy = correct / len(self.readback_history)

        return {
            "total_clearances": self.total_clearances,
            "total_complied": self.total_complied,
            "compliance_rate": (
                self.total_complied / self.total_clearances
                if self.total_clearances > 0
                else 1.0
            ),
            "total_errors": self.total_errors,
            "error_rate": (
                self.total_errors / self.total_clearances
                if self.total_clearances > 0
                else 0.0
            ),
            "readback_accuracy": readback_accuracy,
        }
