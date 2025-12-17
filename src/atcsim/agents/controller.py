"""
Controller Agent with Workload-Dependent Behavior.

Models ATC controller decision-making, prioritization, error rates,
and workload effects using probabilistic models.

PRISM Correspondence:
    specs/prism/ctmc/controller_workload.pm (planned)

TLA+ Correspondence:
    specs/tla/HandoffProtocol.tla - Handoff decisions
    specs/tla/SeparationRules.tla - Separation management
    specs/tla/RadioProtocol.tla - Communication protocol

LLM Integration:
    Uses local LLM (Ollama) for natural ATC phraseology generation.
    Provides realistic clearances, denials, and traffic advisories.
    Falls back to templates when LLM unavailable.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum, auto
from typing import Any, Callable, Dict, List, Optional, Set, TYPE_CHECKING
from uuid import uuid4

# MAS imports
from atcsim.agents.base import (
    Agent,
    AgentType,
    AgentMessage,
    MessageType,
    Action,
    ActionType,
    ActionResult,
    ActionOutcome,
    Percept,
    Percepts,
    Goal,
)

# LLM integration (optional)
try:
    from atcsim.llm import (
        LocalLLMClient,
        CONTROLLER_CLEARANCE,
        CONTROLLER_DENIAL,
        CONTROLLER_TRAFFIC_ADVISORY,
        validate_atc_text,
    )
    LLM_AVAILABLE = True
except ImportError:
    LLM_AVAILABLE = False

from atcsim.core.probabilistic import (
    ProbabilisticSampler,
    get_sampler,
)
from atcsim.agents.human_factors import (
    ExperienceLevel,
    FatigueLevel,
    WorkloadState,
    ControllerResponseTime,
    ControllerErrorRates,
    ControllerDecisionFactors,
    get_adjusted_probability,
    get_adjusted_response_time,
    get_adjusted_error_rate,
)
from atcsim.entities.clearance import Clearance, ClearanceType, ClearanceStatus

if TYPE_CHECKING:
    from atcsim.atc.safety_alerts import SafetyAlert
    from atcsim.atc.equipment_reliability import EquipmentState

logger = logging.getLogger(__name__)


class ControllerState(Enum):
    """Current controller operational state."""

    MONITORING = auto()  # Routine monitoring
    ISSUING_CLEARANCE = auto()  # Issuing a clearance
    HANDLING_REQUEST = auto()  # Processing pilot request
    CONFLICT_RESOLUTION = auto()  # Resolving conflict
    HANDOFF = auto()  # Performing handoff
    EMERGENCY = auto()  # Handling emergency
    BREAK = auto()  # On break / position relief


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

    id: str = field(default_factory=lambda: str(uuid4()))
    callsign: str = ""
    request_type: str = ""  # "altitude", "direct", "deviation", etc.
    requested_value: Optional[str] = None  # The specific request
    priority: RequestPriority = RequestPriority.ROUTINE
    received_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    processed_at: Optional[datetime] = None
    decision: Optional[RequestDecision] = None
    reason: str = ""
    response_text: str = ""  # LLM-generated controller response


@dataclass
class ControllerAction:
    """An action taken by the controller."""

    id: str = field(default_factory=lambda: str(uuid4()))
    action_type: str = ""
    target_callsign: str = ""
    clearance_issued: Optional[Clearance] = None
    was_error: bool = False
    error_type: Optional[str] = None
    response_time_seconds: float = 0.0
    initiated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    transmission_text: str = ""  # LLM-generated transmission text


class ControllerAgent(Agent[ControllerState]):
    """
    Probabilistic controller agent with BDI architecture.

    Extends the MAS Agent base class for integration with AgentScheduler.
    Models realistic controller behavior including:
    - Workload-dependent response times
    - Error rates that increase with workload
    - Request prioritization (emergency > urgent > routine)
    - Readback verification with possible misses
    - Conflict resolution timing
    - Handoff coordination

    MAS Architecture:
        - Perceive: Gather pilot requests, safety alerts, radar data
        - Deliberate: Prioritize requests, evaluate conflicts, decide actions
        - Act: Issue clearances, process requests, coordinate handoffs

    Usage:
        controller = ControllerAgent(position_id="N90_APP")
        controller.add_aircraft("DAL123")
        decision = controller.process_request(request)

        # Or use MAS step loop:
        result = await controller.step(dt=1.0)

    Human Factors:
        - Response time increases with workload
        - Error rate increases with workload/fatigue
        - Experienced controllers are faster and more accurate
    """

    def __init__(
        self,
        position_id: str = "",
        controller_id: Optional[str] = None,
        facility: str = "",
        experience: ExperienceLevel = ExperienceLevel.STANDARD,
        fatigue: FatigueLevel = FatigueLevel.NORMAL,
        max_aircraft: int = 20,
        sampler: Optional[ProbabilisticSampler] = None,
        llm_client: Optional["LocalLLMClient"] = None,
        on_clearance_issued: Optional[Callable[[Clearance], None]] = None,
        on_request_processed: Optional[Callable[[PilotRequest], None]] = None,
        on_error: Optional[Callable[[ControllerAction], None]] = None,
        on_conflict_alert: Optional[Callable[[str, str], None]] = None,
    ):
        """
        Initialize the controller agent.

        Args:
            position_id: Controller position identifier (e.g., "N90_APP")
            controller_id: Unique controller identifier (auto-generated if not provided)
            facility: Facility identifier (e.g., "N90")
            experience: Controller experience level
            fatigue: Current fatigue level
            max_aircraft: Maximum aircraft before overload
            sampler: Probabilistic sampler for decisions
            llm_client: Optional LLM client for natural language generation
            on_clearance_issued: Callback when clearance is issued
            on_request_processed: Callback when request is processed
            on_error: Callback when controller error occurs
            on_conflict_alert: Callback when conflict alert occurs
        """
        # Initialize Agent base class
        agent_id = controller_id or str(uuid4())
        super().__init__(
            agent_id=agent_id,
            agent_type=AgentType.CONTROLLER,
            initial_state=ControllerState.MONITORING,
        )

        # Identity
        self.position_id = position_id
        self.controller_id = agent_id
        self.facility = facility

        # Human factors
        self.experience = experience
        self.fatigue = fatigue

        # Current state (controller-specific, separate from Agent state)
        self.controller_state = ControllerState.MONITORING
        self.workload = WorkloadState.OPTIMAL

        # Aircraft being controlled
        self.tracked_aircraft: Set[str] = set()
        self.max_aircraft = max_aircraft

        # Pending requests (priority queue)
        self.pending_requests: List[PilotRequest] = []
        self.current_request: Optional[PilotRequest] = None

        # Active clearances awaiting readback
        self.awaiting_readback: Dict[str, Clearance] = {}

        # Equipment status reference
        self.equipment_degraded = False

        # History
        self.action_history: List[ControllerAction] = []
        self.request_history: List[PilotRequest] = []

        # Statistics
        self.total_clearances = 0
        self.total_requests = 0
        self.total_errors = 0
        self.total_readback_misses = 0

        # Timing
        self.duty_start = datetime.now(timezone.utc)
        self.last_action: Optional[datetime] = None

        # Sampler
        self.sampler = sampler if sampler is not None else get_sampler()

        # LLM client for natural language generation (optional)
        self.llm_client = llm_client

        # Callbacks
        self.on_clearance_issued = on_clearance_issued
        self.on_request_processed = on_request_processed
        self.on_error = on_error
        self.on_conflict_alert = on_conflict_alert

        # Pending inputs from environment (for MAS perceive/deliberate/act cycle)
        self._pending_pilot_requests: List[PilotRequest] = []
        self._pending_safety_alerts: List["SafetyAlert"] = []
        self._pending_handoffs: List[tuple[str, str]] = []  # (callsign, from_controller)
        self._pending_readbacks: List[tuple[str, bool]] = []  # (callsign, was_correct)

        # Initialize workload
        self._update_workload()

    # =========================================================================
    # PROPERTY FOR BACKWARD COMPATIBILITY
    # =========================================================================

    @property
    def state(self) -> ControllerState:
        """Get current controller state (backward compatibility)."""
        return self.controller_state

    @state.setter
    def state(self, value: ControllerState) -> None:
        """Set current controller state (backward compatibility)."""
        self.controller_state = value

    # =========================================================================
    # MAS AGENT INTERFACE (BDI Architecture)
    # =========================================================================

    async def perceive(self) -> Percepts:
        """
        Gather information from the environment.

        In the MAS architecture, this method collects:
        - Pending pilot requests
        - Safety alerts
        - Handoff requests
        - Readback verifications
        - Current workload status

        Returns:
            Percepts containing gathered information
        """
        percepts = Percepts()

        # Add pending pilot requests as percepts
        for request in self._pending_pilot_requests:
            percepts.add(Percept(
                type="pilot_request",
                source=request.callsign,
                data={"request": request},
            ))

        # Add pending safety alerts
        for alert in self._pending_safety_alerts:
            percepts.add(Percept(
                type="safety_alert",
                source="safety_system",
                data={"alert": alert},
            ))

        # Add pending handoffs
        for callsign, from_controller in self._pending_handoffs:
            percepts.add(Percept(
                type="handoff_request",
                source=from_controller,
                data={"callsign": callsign, "from_controller": from_controller},
            ))

        # Add pending readbacks
        for callsign, was_correct in self._pending_readbacks:
            percepts.add(Percept(
                type="readback",
                source=callsign,
                data={"callsign": callsign, "was_correct": was_correct},
            ))

        # Add current controller status
        percepts.add(Percept(
            type="status",
            source="self",
            data={
                "controller_state": self.controller_state,
                "workload": self.workload,
                "tracked_aircraft": len(self.tracked_aircraft),
                "pending_requests": len(self.pending_requests),
                "equipment_degraded": self.equipment_degraded,
            },
        ))

        return percepts

    async def deliberate(self, percepts: Percepts) -> Action:
        """
        Decide what action to take based on percepts.

        Decision priorities:
        1. Safety alerts (highest priority)
        2. Emergency requests
        3. Handoff requests
        4. Pilot requests (by priority)
        5. Readback verification
        6. Routine monitoring

        Args:
            percepts: Gathered information from perceive()

        Returns:
            Action to execute
        """
        # Priority 1: Safety alerts
        safety_percepts = percepts.by_type("safety_alert")
        if safety_percepts:
            alert = safety_percepts[0].data["alert"]
            return Action(
                type=ActionType.ISSUE_CLEARANCE,
                target_agent="safety",
                parameters={
                    "action": "handle_conflict",
                    "alert": alert,
                },
                priority=10,  # Highest priority
            )

        # Priority 2: Emergency/urgent pilot requests
        request_percepts = percepts.by_type("pilot_request")
        emergency_requests = [
            p for p in request_percepts
            if p.data["request"].priority in (RequestPriority.EMERGENCY, RequestPriority.URGENT)
        ]
        if emergency_requests:
            request = emergency_requests[0].data["request"]
            return Action(
                type=ActionType.APPROVE_REQUEST,
                target_agent=request.callsign,
                parameters={
                    "action": "process_request",
                    "request": request,
                },
                priority=9,
            )

        # Priority 3: Handoff requests
        handoff_percepts = percepts.by_type("handoff_request")
        if handoff_percepts:
            data = handoff_percepts[0].data
            return Action(
                type=ActionType.SEND_MESSAGE,
                target_agent=data["from_controller"],
                parameters={
                    "action": "accept_handoff",
                    "callsign": data["callsign"],
                    "from_controller": data["from_controller"],
                },
                priority=7,
            )

        # Priority 4: Regular pilot requests
        if request_percepts:
            request = request_percepts[0].data["request"]
            return Action(
                type=ActionType.APPROVE_REQUEST,
                target_agent=request.callsign,
                parameters={
                    "action": "process_request",
                    "request": request,
                },
                priority=6,
            )

        # Priority 5: Readback verification
        readback_percepts = percepts.by_type("readback")
        if readback_percepts:
            data = readback_percepts[0].data
            return Action(
                type=ActionType.ACKNOWLEDGE,
                target_agent=data["callsign"],
                parameters={
                    "action": "verify_readback",
                    "callsign": data["callsign"],
                    "was_correct": data["was_correct"],
                },
                priority=5,
            )

        # Default: monitor
        return Action(
            type=ActionType.NO_OP,
            target_agent="self",
            parameters={"action": "monitor"},
            priority=1,
        )

    async def act(self, action: Action) -> ActionResult:
        """
        Execute the chosen action.

        Args:
            action: Action to execute from deliberate()

        Returns:
            Result of the action
        """
        try:
            params = action.parameters or {}
            action_name = params.get("action", "unknown")

            if action_name == "handle_conflict":
                # Handle safety alert
                alert = params["alert"]
                clearance = self.handle_conflict_alert(alert)
                return ActionResult(
                    action_id=action.id,
                    outcome=ActionOutcome.SUCCESS if clearance else ActionOutcome.PARTIAL_SUCCESS,
                    data={"clearance": clearance},
                )

            elif action_name == "process_request":
                # Process pilot request
                request = params["request"]
                self.receive_request(request)
                result = self.process_next_request()
                if result:
                    processed_request, decision = result
                    return ActionResult(
                        action_id=action.id,
                        outcome=ActionOutcome.SUCCESS,
                        data={
                            "request": processed_request,
                            "decision": decision,
                        },
                    )
                return ActionResult(
                    action_id=action.id,
                    outcome=ActionOutcome.PARTIAL_SUCCESS,
                    data={},
                )

            elif action_name == "accept_handoff":
                # Accept handoff
                callsign = params["callsign"]
                from_controller = params["from_controller"]
                accepted = self.accept_handoff(callsign, from_controller)
                return ActionResult(
                    action_id=action.id,
                    outcome=ActionOutcome.SUCCESS if accepted else ActionOutcome.FAILURE,
                    data={"accepted": accepted},
                )

            elif action_name == "verify_readback":
                # Verify readback
                callsign = params["callsign"]
                was_correct = params["was_correct"]
                verified = self.verify_readback(callsign, was_correct)
                return ActionResult(
                    action_id=action.id,
                    outcome=ActionOutcome.SUCCESS,
                    data={"verified": verified},
                )

            else:
                # Monitor action
                return ActionResult(
                    action_id=action.id,
                    outcome=ActionOutcome.SUCCESS,
                    data={},
                )

        except Exception as e:
            logger.error(f"{self.position_id}: Action failed: {e}")
            return ActionResult(
                action_id=action.id if action else str(uuid4()),
                outcome=ActionOutcome.FAILURE,
                error_message=str(e),
            )

    # =========================================================================
    # MAS INPUT METHODS (for environment to queue inputs)
    # =========================================================================

    def queue_pilot_request(self, request: PilotRequest) -> None:
        """Queue a pilot request for processing in the next step cycle."""
        self._pending_pilot_requests.append(request)

    def queue_safety_alert(self, alert: "SafetyAlert") -> None:
        """Queue a safety alert for processing in the next step cycle."""
        self._pending_safety_alerts.append(alert)

    def queue_handoff(self, callsign: str, from_controller: str) -> None:
        """Queue a handoff request for processing in the next step cycle."""
        self._pending_handoffs.append((callsign, from_controller))

    def queue_readback(self, callsign: str, was_correct: bool) -> None:
        """Queue a readback verification for processing in the next step cycle."""
        self._pending_readbacks.append((callsign, was_correct))

    def clear_pending_inputs(self) -> None:
        """Clear all pending inputs after processing."""
        self._pending_pilot_requests.clear()
        self._pending_safety_alerts.clear()
        self._pending_handoffs.clear()
        self._pending_readbacks.clear()

    async def step(self, dt: float = 0.0) -> ActionResult:
        """
        Execute one agent step cycle: perceive → deliberate → act.

        Overrides base class to clear pending inputs after processing.

        Args:
            dt: Time delta since last step (seconds)

        Returns:
            Result of the action taken
        """
        result = await super().step(dt)
        self.clear_pending_inputs()
        return result

    # =========================================================================
    # LLM GENERATION HELPERS
    # =========================================================================

    async def _generate_clearance_text(
        self,
        callsign: str,
        clearance: Clearance,
        reason: str = "",
    ) -> str:
        """Generate natural language clearance using LLM."""
        if not LLM_AVAILABLE or self.llm_client is None:
            return self._template_clearance(callsign, clearance, reason)

        try:
            # Determine clearance type and value
            if clearance.altitude is not None:
                clearance_type = "ALTITUDE"
                value = f"flight level {clearance.altitude // 100}"
            elif clearance.heading is not None:
                clearance_type = "HEADING"
                value = f"heading {clearance.heading:03d}"
            elif clearance.speed is not None:
                clearance_type = "SPEED"
                value = f"{clearance.speed} knots"
            else:
                clearance_type = clearance.clearance_type.name
                value = str(clearance)

            response = await self.llm_client.generate(
                CONTROLLER_CLEARANCE.template,
                context={
                    "callsign": callsign,
                    "clearance_type": clearance_type,
                    "value": value,
                    "reason": reason or "traffic",
                }
            )

            if response.success:
                result = validate_atc_text(response.text, expected_callsign=callsign)
                if result.is_valid:
                    return result.sanitized_text or response.text

            return self._template_clearance(callsign, clearance, reason)

        except Exception as e:
            logger.debug(f"LLM clearance generation failed: {e}")
            return self._template_clearance(callsign, clearance, reason)

    def _template_clearance(
        self,
        callsign: str,
        clearance: Clearance,
        reason: str = "",
    ) -> str:
        """Generate template-based clearance (fallback)."""
        if clearance.altitude is not None:
            action = "climb and maintain" if clearance.clearance_type == ClearanceType.CLIMB_MAINTAIN else "descend and maintain"
            value = f"flight level {clearance.altitude // 100}"
        elif clearance.heading is not None:
            action = "turn left" if clearance.heading < 180 else "turn right"
            value = f"heading {clearance.heading:03d}"
        elif clearance.speed is not None:
            action = "maintain"
            value = f"{clearance.speed} knots"
        else:
            action = clearance.clearance_type.name.lower().replace("_", " ")
            value = ""

        text = f"{callsign}, {action} {value}".strip()
        if reason:
            text += f", {reason}"
        return text

    async def _generate_denial_text(
        self,
        callsign: str,
        request: PilotRequest,
        decision: RequestDecision,
        alternative: str = "",
    ) -> str:
        """Generate natural language denial using LLM."""
        if not LLM_AVAILABLE or self.llm_client is None:
            return self._template_denial(callsign, request, decision, alternative)

        try:
            # Determine reason based on workload/state
            if self.workload == WorkloadState.OVERLOAD:
                reason = "high traffic volume"
            elif self.equipment_degraded:
                reason = "equipment limitations"
            else:
                reason = "traffic"

            response = await self.llm_client.generate(
                CONTROLLER_DENIAL.template,
                context={
                    "callsign": callsign,
                    "request": f"{request.request_type} {request.requested_value or ''}".strip(),
                    "reason": reason,
                    "alternative": alternative or "standby",
                }
            )

            if response.success:
                result = validate_atc_text(response.text, expected_callsign=callsign)
                if result.is_valid:
                    return result.sanitized_text or response.text

            return self._template_denial(callsign, request, decision, alternative)

        except Exception as e:
            logger.debug(f"LLM denial generation failed: {e}")
            return self._template_denial(callsign, request, decision, alternative)

    def _template_denial(
        self,
        callsign: str,
        request: PilotRequest,
        decision: RequestDecision,
        alternative: str = "",
    ) -> str:
        """Generate template-based denial (fallback)."""
        if decision == RequestDecision.STANDBY:
            return f"{callsign}, standby"
        elif decision == RequestDecision.UNABLE:
            return f"{callsign}, unable"
        elif decision == RequestDecision.DENIED_WITH_ALTERNATIVE:
            return f"{callsign}, unable {request.request_type}, {alternative or 'standby for options'}"
        else:
            return f"{callsign}, unable {request.request_type}, traffic"

    async def _generate_approval_text(
        self,
        callsign: str,
        request: PilotRequest,
        restriction: str = "",
    ) -> str:
        """Generate natural language approval using LLM."""
        if not LLM_AVAILABLE or self.llm_client is None:
            return self._template_approval(callsign, request, restriction)

        try:
            clearance_type = request.request_type.upper()
            value = request.requested_value or "as requested"
            reason = "approved" if not restriction else restriction

            response = await self.llm_client.generate(
                CONTROLLER_CLEARANCE.template,
                context={
                    "callsign": callsign,
                    "clearance_type": clearance_type,
                    "value": value,
                    "reason": reason,
                }
            )

            if response.success:
                result = validate_atc_text(response.text, expected_callsign=callsign)
                if result.is_valid:
                    return result.sanitized_text or response.text

            return self._template_approval(callsign, request, restriction)

        except Exception as e:
            logger.debug(f"LLM approval generation failed: {e}")
            return self._template_approval(callsign, request, restriction)

    def _template_approval(
        self,
        callsign: str,
        request: PilotRequest,
        restriction: str = "",
    ) -> str:
        """Generate template-based approval (fallback)."""
        if restriction:
            return f"{callsign}, {request.request_type} approved, {restriction}"
        return f"{callsign}, {request.request_type} approved"

    # =========================================================================
    # AIRCRAFT MANAGEMENT
    # =========================================================================

    def add_aircraft(self, callsign: str) -> None:
        """Add an aircraft to controller's track."""
        self.tracked_aircraft.add(callsign)
        self._update_workload()
        logger.debug(f"{self.position_id}: Now tracking {callsign}")

    def remove_aircraft(self, callsign: str) -> None:
        """Remove an aircraft from controller's track."""
        self.tracked_aircraft.discard(callsign)
        if callsign in self.awaiting_readback:
            del self.awaiting_readback[callsign]
        self._update_workload()
        logger.debug(f"{self.position_id}: No longer tracking {callsign}")

    def _update_workload(self) -> None:
        """Update workload state based on current load."""
        count = len(self.tracked_aircraft)
        pending = len(self.pending_requests)

        # Factor in pending requests
        effective_load = count + pending * 0.5

        if effective_load <= 5:
            self.workload = WorkloadState.UNDERLOAD
        elif effective_load <= 12:
            self.workload = WorkloadState.OPTIMAL
        elif effective_load <= 18:
            self.workload = WorkloadState.HIGH
        else:
            self.workload = WorkloadState.OVERLOAD

    # =========================================================================
    # REQUEST HANDLING
    # =========================================================================

    def receive_request(self, request: PilotRequest) -> None:
        """
        Receive a pilot request and queue for processing.

        Requests are prioritized: EMERGENCY > URGENT > OPERATIONAL > ROUTINE
        """
        self.total_requests += 1
        self.pending_requests.append(request)
        # Sort by priority (lower value = higher priority)
        self.pending_requests.sort(key=lambda r: r.priority.value)
        self._update_workload()

        logger.debug(
            f"{self.position_id}: Received {request.priority.name} request "
            f"from {request.callsign}: {request.request_type}"
        )

    def process_next_request(self) -> Optional[tuple[PilotRequest, RequestDecision]]:
        """
        Process the highest priority pending request.

        Returns:
            (request, decision) tuple or None if no pending requests
        """
        if not self.pending_requests:
            return None

        request = self.pending_requests.pop(0)
        self.current_request = request
        self.state = ControllerState.HANDLING_REQUEST

        # Calculate response time based on workload
        base_time = ControllerResponseTime.REQUEST_RESPONSE_MEAN.value
        response_time = self._sample_response_time(base_time)

        # Make decision
        decision = self._evaluate_request(request)
        request.decision = decision
        request.processed_at = datetime.now(timezone.utc)

        # Record action
        action = ControllerAction(
            action_type="process_request",
            target_callsign=request.callsign,
            response_time_seconds=response_time,
        )
        self.action_history.append(action)
        self.request_history.append(request)

        self.current_request = None
        self.state = ControllerState.MONITORING
        self._update_workload()

        if self.on_request_processed:
            self.on_request_processed(request)

        logger.info(
            f"{self.position_id}: {request.callsign} request {request.request_type} "
            f"-> {decision.name} ({response_time:.1f}s)"
        )

        return request, decision

    async def process_next_request_async(
        self,
    ) -> Optional[tuple[PilotRequest, RequestDecision, str]]:
        """
        Process request with LLM-enhanced natural language response.

        This async version generates natural ATC phraseology for the
        approval or denial using the LLM.

        Returns:
            (request, decision, response_text) tuple or None if no pending requests
        """
        result = self.process_next_request()
        if result is None:
            return None

        request, decision = result

        # Generate natural language response
        if decision in (RequestDecision.APPROVED, RequestDecision.APPROVED_WITH_RESTRICTION):
            restriction = "when ready" if decision == RequestDecision.APPROVED_WITH_RESTRICTION else ""
            response_text = await self._generate_approval_text(
                request.callsign, request, restriction
            )
        else:
            alternative = "expect later" if decision == RequestDecision.STANDBY else ""
            response_text = await self._generate_denial_text(
                request.callsign, request, decision, alternative
            )

        # Update request with response text
        request.response_text = response_text

        return request, decision, response_text

    def _evaluate_request(self, request: PilotRequest) -> RequestDecision:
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

        # Check for error (approval when shouldn't, or denial when should approve)
        error_rate = get_adjusted_error_rate(
            ControllerErrorRates.BASE_ERROR_RATE.value,
            self.experience, self.fatigue, self.workload
        )

        if self.sampler.sample_bernoulli(error_rate):
            # Error occurred - make wrong decision
            self.total_errors += 1
            logger.warning(
                f"{self.position_id}: Error evaluating {request.callsign} request"
            )
            # Could be approval when should deny or vice versa
            if self.sampler.sample_bernoulli(0.5):
                return RequestDecision.APPROVED  # Shouldn't have approved
            else:
                return RequestDecision.DENIED  # Shouldn't have denied

        # Normal evaluation
        if request.request_type == "altitude":
            return self._evaluate_altitude_request(request)
        elif request.request_type == "direct":
            return self._evaluate_direct_request(request)
        elif request.request_type in ("deviation", "weather_deviation"):
            return self._evaluate_deviation_request(request)
        else:
            # Default: approve with probability based on workload
            approve_prob = get_adjusted_probability(
                ControllerDecisionFactors.APPROVE_MARGINAL.value,
                self.experience, self.fatigue, self.workload
            )
            if self.sampler.sample_bernoulli(approve_prob):
                return RequestDecision.APPROVED
            else:
                # Check if alternative offered
                alt_prob = ControllerDecisionFactors.OFFER_ALTERNATIVE.value
                if self.sampler.sample_bernoulli(alt_prob):
                    return RequestDecision.DENIED_WITH_ALTERNATIVE
                return RequestDecision.DENIED

    def _evaluate_altitude_request(self, request: PilotRequest) -> RequestDecision:
        """Evaluate altitude change request."""
        # Simplified - in real implementation would check traffic
        if self.workload == WorkloadState.OVERLOAD:
            return RequestDecision.STANDBY

        if self.sampler.sample_bernoulli(0.85):
            return RequestDecision.APPROVED
        elif self.sampler.sample_bernoulli(0.7):
            return RequestDecision.APPROVED_WITH_RESTRICTION
        else:
            return RequestDecision.DENIED_WITH_ALTERNATIVE

    def _evaluate_direct_request(self, request: PilotRequest) -> RequestDecision:
        """Evaluate direct routing request."""
        if self.workload == WorkloadState.OVERLOAD:
            return RequestDecision.STANDBY

        if self.sampler.sample_bernoulli(0.9):
            return RequestDecision.APPROVED
        else:
            return RequestDecision.UNABLE

    def _evaluate_deviation_request(self, request: PilotRequest) -> RequestDecision:
        """Evaluate weather/lateral deviation request."""
        # Weather deviations usually approved (safety)
        if self.sampler.sample_bernoulli(0.95):
            return RequestDecision.APPROVED
        else:
            return RequestDecision.APPROVED_WITH_RESTRICTION

    # =========================================================================
    # CLEARANCE ISSUANCE
    # =========================================================================

    def issue_clearance(
        self,
        callsign: str,
        clearance: Clearance,
    ) -> tuple[Clearance, float]:
        """
        Issue a clearance to an aircraft.

        Returns:
            (clearance, response_time) tuple
        """
        self.state = ControllerState.ISSUING_CLEARANCE
        self.total_clearances += 1

        # Calculate response time
        base_time = 2.0  # Base time to formulate clearance
        response_time = self._sample_response_time(base_time)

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

        self.state = ControllerState.MONITORING

        if self.on_clearance_issued:
            self.on_clearance_issued(clearance)

        if was_error and self.on_error:
            self.on_error(action)

        return clearance, response_time

    async def issue_clearance_async(
        self,
        callsign: str,
        clearance: Clearance,
        reason: str = "",
    ) -> tuple[Clearance, float, str]:
        """
        Issue clearance with LLM-enhanced natural language transmission.

        This async version generates natural ATC phraseology for the
        clearance using the LLM.

        Args:
            callsign: Aircraft callsign
            clearance: Clearance to issue
            reason: Optional reason for clearance

        Returns:
            (clearance, response_time, transmission_text) tuple
        """
        # First do the standard probabilistic processing
        result_clearance, response_time = self.issue_clearance(callsign, clearance)

        # Generate natural language transmission
        transmission_text = await self._generate_clearance_text(
            callsign, clearance, reason
        )

        # Update the last action with transmission text
        if self.action_history:
            self.action_history[-1].transmission_text = transmission_text

        logger.info(f"{self.position_id}: '{transmission_text}'")

        return result_clearance, response_time, transmission_text

    def verify_readback(
        self,
        callsign: str,
        readback_correct: bool,
    ) -> bool:
        """
        Verify pilot's readback of clearance.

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

    # =========================================================================
    # CONFLICT HANDLING
    # =========================================================================

    def handle_conflict_alert(
        self,
        alert: "SafetyAlert",
    ) -> Optional[Clearance]:
        """
        Handle a safety/conflict alert.

        Args:
            alert: The safety alert to handle

        Returns:
            Resolution clearance if issued, None if still assessing
        """
        self.state = ControllerState.CONFLICT_RESOLUTION

        # Response time for conflict alerts
        base_time = ControllerResponseTime.CONFLICT_RESPONSE_MEAN.value
        response_time = self._sample_response_time(base_time)

        # Log the response
        logger.info(
            f"{self.position_id}: Handling {alert.alert_type.name} for "
            f"{alert.callsign} (response: {response_time:.1f}s)"
        )

        if self.on_conflict_alert:
            self.on_conflict_alert(
                alert.callsign,
                alert.conflict_callsign or ""
            )

        # Generate resolution clearance
        # (Simplified - real implementation would calculate proper resolution)
        if alert.horizontal_distance_nm and alert.horizontal_distance_nm < 3.0:
            # Issue turn
            clearance = Clearance(
                clearance_type=ClearanceType.TURN,
                aircraft_callsign=alert.callsign,
                heading=(alert.position.track_degrees + 30) % 360
                if alert.position else 0,
                issued_by=self.position_id,
            )
        else:
            # Issue altitude
            clearance = Clearance(
                clearance_type=ClearanceType.CLIMB_MAINTAIN,
                aircraft_callsign=alert.callsign,
                altitude=(alert.position.altitude_ft + 1000)
                if alert.position else 10000,
                issued_by=self.position_id,
            )

        self.state = ControllerState.MONITORING
        return clearance

    # =========================================================================
    # HANDOFF MANAGEMENT
    # =========================================================================

    def initiate_handoff(
        self,
        callsign: str,
        receiving_controller: str,
    ) -> float:
        """
        Initiate handoff to another controller.

        Args:
            callsign: Aircraft to hand off
            receiving_controller: Receiving controller position

        Returns:
            Time to initiate handoff
        """
        self.state = ControllerState.HANDOFF

        base_time = ControllerResponseTime.HANDOFF_INITIATION_MEAN.value
        handoff_time = self._sample_response_time(base_time)

        action = ControllerAction(
            action_type="initiate_handoff",
            target_callsign=callsign,
            response_time_seconds=handoff_time,
        )
        self.action_history.append(action)

        logger.info(
            f"{self.position_id}: Initiating handoff of {callsign} to "
            f"{receiving_controller}"
        )

        self.state = ControllerState.MONITORING
        return handoff_time

    def accept_handoff(self, callsign: str, from_controller: str) -> bool:
        """
        Accept a handoff from another controller.

        Returns:
            True if accepted, False if unable (overloaded)
        """
        if self.workload == WorkloadState.OVERLOAD:
            # May refuse if overloaded
            if self.sampler.sample_bernoulli(0.3):
                logger.warning(
                    f"{self.position_id}: Unable to accept handoff of "
                    f"{callsign} - overloaded"
                )
                return False

        self.add_aircraft(callsign)
        logger.info(
            f"{self.position_id}: Accepted handoff of {callsign} from "
            f"{from_controller}"
        )
        return True

    # =========================================================================
    # UTILITY METHODS
    # =========================================================================

    def _sample_response_time(self, base_time: float) -> float:
        """Sample response time with human factors adjustment."""
        adjusted_base = get_adjusted_response_time(
            base_time,
            self.experience, self.fatigue, self.workload
        )
        # Add variability
        std = adjusted_base * 0.3
        time = self.sampler._rng.gauss(adjusted_base, std)
        return max(1.0, time)

    def update_fatigue(self) -> None:
        """Update fatigue based on time on position."""
        duty_hours = (
            datetime.now(timezone.utc) - self.duty_start
        ).total_seconds() / 3600

        if duty_hours < 2:
            self.fatigue = FatigueLevel.RESTED
        elif duty_hours < 4:
            self.fatigue = FatigueLevel.NORMAL
        elif duty_hours < 6:
            self.fatigue = FatigueLevel.FATIGUED
        else:
            self.fatigue = FatigueLevel.EXHAUSTED

    def set_equipment_status(self, degraded: bool) -> None:
        """Update equipment degradation status."""
        self.equipment_degraded = degraded
        if degraded:
            logger.warning(f"{self.position_id}: Operating with degraded equipment")

    def take_break(self) -> None:
        """Controller takes a break (position relief)."""
        self.state = ControllerState.BREAK
        logger.info(f"{self.position_id}: Taking break")

    def resume_position(self) -> None:
        """Controller resumes position after break."""
        self.state = ControllerState.MONITORING
        self.fatigue = FatigueLevel.RESTED  # Refreshed after break
        logger.info(f"{self.position_id}: Resumed position")

    def get_statistics(self) -> dict:
        """Get controller performance statistics."""
        duty_hours = (
            datetime.now(timezone.utc) - self.duty_start
        ).total_seconds() / 3600

        return {
            "position_id": self.position_id,
            "experience": self.experience.name,
            "fatigue": self.fatigue.name,
            "workload": self.workload.name,
            "tracked_aircraft": len(self.tracked_aircraft),
            "pending_requests": len(self.pending_requests),
            "total_clearances": self.total_clearances,
            "total_requests": self.total_requests,
            "total_errors": self.total_errors,
            "error_rate": (
                self.total_errors / self.total_clearances
                if self.total_clearances > 0
                else 0.0
            ),
            "readback_misses": self.total_readback_misses,
            "duty_hours": duty_hours,
            "equipment_degraded": self.equipment_degraded,
        }


def create_controller(
    position_id: str,
    facility: str = "",
    experience: ExperienceLevel = ExperienceLevel.STANDARD,
    seed: Optional[int] = None,
    llm_client: Optional["LocalLLMClient"] = None,
) -> ControllerAgent:
    """
    Create a controller agent with specified characteristics.

    Args:
        position_id: Controller position identifier
        facility: Facility identifier
        experience: Controller experience level
        seed: Random seed for reproducibility
        llm_client: Optional LLM client for natural language generation

    Returns:
        Configured ControllerAgent
    """
    sampler = ProbabilisticSampler(seed=seed) if seed else None

    return ControllerAgent(
        position_id=position_id,
        facility=facility,
        experience=experience,
        sampler=sampler,
        llm_client=llm_client,
    )


def create_controller_with_llm(
    position_id: str,
    facility: str = "",
    experience: ExperienceLevel = ExperienceLevel.STANDARD,
    seed: Optional[int] = None,
) -> ControllerAgent:
    """
    Create a controller agent with LLM support enabled.

    Automatically initializes an LLM client for natural language
    generation of clearances, denials, and traffic advisories.

    Args:
        position_id: Controller position identifier
        facility: Facility identifier
        experience: Controller experience level
        seed: Random seed for reproducibility

    Returns:
        ControllerAgent with LLM client configured
    """
    llm_client = None
    if LLM_AVAILABLE:
        from atcsim.llm import LocalLLMClient
        llm_client = LocalLLMClient()

    return create_controller(
        position_id=position_id,
        facility=facility,
        experience=experience,
        seed=seed,
        llm_client=llm_client,
    )
