"""
Request handling for controller agent.

Handles receiving and processing pilot requests
with probabilistic decision modeling.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum, auto
from typing import Callable, List, Optional, TYPE_CHECKING

from atcsim.core.probabilistic import ProbabilisticSampler
from atcsim.agents.human_factors import (
    ExperienceLevel,
    FatigueLevel,
    WorkloadState,
    ControllerResponseTime,
    ControllerErrorRates,
    ControllerDecisionFactors,
    get_adjusted_probability,
    get_adjusted_error_rate,
    sample_response_time,
)

if TYPE_CHECKING:
    pass


logger = logging.getLogger(__name__)


class RequestPriority(Enum):
    """Priority level for pilot requests."""

    EMERGENCY = 1  # Medical, Mayday
    URGENT = 2  # Minimum fuel, Pan-Pan
    OPERATIONAL = 3  # Weather deviation, traffic request
    ROUTINE = 4  # Altitude change, direct routing


class RequestDecision(Enum):
    """Controller decision on a pilot request."""

    APPROVED = auto()
    APPROVED_WITH_RESTRICTION = auto()
    DENIED = auto()
    DENIED_WITH_ALTERNATIVE = auto()
    STANDBY = auto()  # Unable to process now
    UNABLE = auto()  # Cannot approve due to constraints


@dataclass
class PilotRequest:
    """A request from a pilot to ATC."""

    id: str = field(default_factory=lambda: str(__import__('uuid').uuid4()))
    callsign: str = ""
    request_type: str = ""  # "altitude", "direct", "deviation", etc.
    requested_value: Optional[str] = None  # The specific request
    priority: RequestPriority = RequestPriority.ROUTINE
    received_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    processed_at: Optional[datetime] = None
    decision: Optional[RequestDecision] = None
    reason: str = ""
    response_text: str = ""  # LLM-generated controller response


class RequestHandler:
    """
    Handles pilot request processing for a controller.

    Models:
    - Request prioritization (EMERGENCY > URGENT > OPERATIONAL > ROUTINE)
    - Response time based on workload
    - Decision evaluation with error probability
    """

    def __init__(
        self,
        position_id: str,
        sampler: ProbabilisticSampler,
        experience: ExperienceLevel = ExperienceLevel.STANDARD,
        fatigue: FatigueLevel = FatigueLevel.NORMAL,
        on_request_processed: Optional[Callable[[PilotRequest], None]] = None,
    ):
        """
        Initialize the request handler.

        Args:
            position_id: Controller position identifier
            sampler: Probabilistic sampler for decisions
            experience: Controller experience level
            fatigue: Current fatigue level
            on_request_processed: Callback when request is processed
        """
        self.position_id = position_id
        self.sampler = sampler
        self.experience = experience
        self.fatigue = fatigue
        self.on_request_processed = on_request_processed

        # State
        self.pending_requests: List[PilotRequest] = []
        self.current_request: Optional[PilotRequest] = None
        self.workload = WorkloadState.OPTIMAL
        self.equipment_degraded = False

        # History
        self.request_history: List[PilotRequest] = []

        # Statistics
        self.total_requests = 0
        self.total_errors = 0

    def receive(self, request: PilotRequest) -> None:
        """
        Receive a pilot request and queue for processing.

        Requests are prioritized: EMERGENCY > URGENT > OPERATIONAL > ROUTINE
        """
        self.total_requests += 1
        self.pending_requests.append(request)
        # Sort by priority (lower value = higher priority)
        self.pending_requests.sort(key=lambda r: r.priority.value)

        logger.debug(
            f"{self.position_id}: Received {request.priority.name} request "
            f"from {request.callsign}: {request.request_type}"
        )

    def process_next(self) -> Optional[tuple[PilotRequest, RequestDecision]]:
        """
        Process the highest priority pending request.

        Returns:
            (request, decision) tuple or None if no pending requests
        """
        if not self.pending_requests:
            return None

        request = self.pending_requests.pop(0)
        self.current_request = request

        # Calculate response time based on workload
        base_time = ControllerResponseTime.REQUEST_RESPONSE_MEAN.value
        response_time = sample_response_time(
            base_time, self.sampler, self.experience, self.fatigue, self.workload
        )

        # Make decision
        decision = self._evaluate(request)
        request.decision = decision
        request.processed_at = datetime.now(timezone.utc)

        self.request_history.append(request)
        self.current_request = None

        if self.on_request_processed:
            self.on_request_processed(request)

        logger.info(
            f"{self.position_id}: {request.callsign} request {request.request_type} "
            f"-> {decision.name} ({response_time:.1f}s)"
        )

        return request, decision

    def _evaluate(self, request: PilotRequest) -> RequestDecision:
        """Evaluate a pilot request and make decision."""
        # Emergency requests always approved
        if request.priority == RequestPriority.EMERGENCY:
            return RequestDecision.APPROVED

        # Urgent requests highly likely to be approved
        if request.priority == RequestPriority.URGENT:
            if self.sampler.sample_bernoulli(0.95):
                return RequestDecision.APPROVED
            return RequestDecision.APPROVED_WITH_RESTRICTION

        # Equipment degraded - more restrictions
        if self.equipment_degraded:
            if self.sampler.sample_bernoulli(0.3):
                return RequestDecision.DENIED_WITH_ALTERNATIVE

        # Check for error
        error_rate = get_adjusted_error_rate(
            ControllerErrorRates.BASE_ERROR_RATE.value,
            self.experience, self.fatigue, self.workload
        )

        if self.sampler.sample_bernoulli(error_rate):
            self.total_errors += 1
            logger.warning(
                f"{self.position_id}: Error evaluating {request.callsign} request"
            )
            if self.sampler.sample_bernoulli(0.5):
                return RequestDecision.APPROVED
            else:
                return RequestDecision.DENIED

        # Normal evaluation by type
        if request.request_type == "altitude":
            return self._evaluate_altitude(request)
        elif request.request_type == "direct":
            return self._evaluate_direct(request)
        elif request.request_type in ("deviation", "weather_deviation"):
            return self._evaluate_deviation(request)
        else:
            return self._evaluate_default(request)

    def _evaluate_altitude(self, request: PilotRequest) -> RequestDecision:
        """Evaluate altitude change request."""
        if self.workload == WorkloadState.OVERLOAD:
            return RequestDecision.STANDBY

        if self.sampler.sample_bernoulli(0.85):
            return RequestDecision.APPROVED
        elif self.sampler.sample_bernoulli(0.7):
            return RequestDecision.APPROVED_WITH_RESTRICTION
        else:
            return RequestDecision.DENIED_WITH_ALTERNATIVE

    def _evaluate_direct(self, request: PilotRequest) -> RequestDecision:
        """Evaluate direct routing request."""
        if self.workload == WorkloadState.OVERLOAD:
            return RequestDecision.STANDBY

        if self.sampler.sample_bernoulli(0.9):
            return RequestDecision.APPROVED
        else:
            return RequestDecision.UNABLE

    def _evaluate_deviation(self, request: PilotRequest) -> RequestDecision:
        """Evaluate weather/lateral deviation request."""
        # Weather deviations usually approved (safety)
        if self.sampler.sample_bernoulli(0.95):
            return RequestDecision.APPROVED
        else:
            return RequestDecision.APPROVED_WITH_RESTRICTION

    def _evaluate_default(self, request: PilotRequest) -> RequestDecision:
        """Evaluate other request types."""
        approve_prob = get_adjusted_probability(
            ControllerDecisionFactors.APPROVE_MARGINAL.value,
            self.experience, self.fatigue, self.workload
        )
        if self.sampler.sample_bernoulli(approve_prob):
            return RequestDecision.APPROVED
        else:
            alt_prob = ControllerDecisionFactors.OFFER_ALTERNATIVE.value
            if self.sampler.sample_bernoulli(alt_prob):
                return RequestDecision.DENIED_WITH_ALTERNATIVE
            return RequestDecision.DENIED

    def get_statistics(self) -> dict:
        """Get request handling statistics."""
        return {
            "total_requests": self.total_requests,
            "pending_requests": len(self.pending_requests),
            "total_errors": self.total_errors,
        }
