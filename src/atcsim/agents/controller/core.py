"""
Core Controller Agent with Workload-Dependent Behavior.

Models ATC controller decision-making using composition of focused handlers
for requests, clearances, conflicts, and handoffs.

PRISM Correspondence:
    specs/prism/ctmc/controller_workload.pm (planned)

TLA+ Correspondence:
    specs/tla/HandoffProtocol.tla - Handoff decisions
    specs/tla/SeparationRules.tla - Separation management
    specs/tla/RadioProtocol.tla - Communication protocol

LLM Integration:
    Uses local LLM (Ollama) for natural ATC phraseology generation.
    Falls back to templates when LLM unavailable.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from enum import Enum, auto
from typing import Any, Callable, Dict, List, Optional, Set, TYPE_CHECKING
from uuid import uuid4

# MAS imports
from atcsim.agents.base import (
    Agent,
    AgentType,
    Action,
    ActionType,
    ActionResult,
    ActionOutcome,
    Percept,
    Percepts,
)

from atcsim.core.probabilistic import ProbabilisticSampler, get_sampler
from atcsim.agents.human_factors import (
    ExperienceLevel,
    FatigueLevel,
    WorkloadState,
    ControllerResponseTime,
    sample_response_time,
)
from atcsim.entities.clearance import Clearance

# Handler imports
from atcsim.agents.controller.request import (
    RequestHandler,
    PilotRequest,
    RequestPriority,
    RequestDecision,
)
from atcsim.agents.controller.clearance import ClearanceManager, ControllerAction
from atcsim.agents.controller.conflict import ConflictHandler
from atcsim.agents.controller.phraseology import ControllerPhraseologyGenerator
from atcsim.agents.controller.emergency import (
    ControllerEmergencyHandler,
    ControllerEmergencyPhase,
    EmergencyTrafficAction,
)

if TYPE_CHECKING:
    from atcsim.atc.safety_alerts import SafetyAlert
    from atcsim.atc.workload_monitor import WorkloadMonitor
    from atcsim.llm import LocalLLMClient
    from atcsim.entities.aircraft import Aircraft
    from atcsim.entities.clearance import ClearanceDelivery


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


class ControllerAgent(Agent[ControllerState]):
    """
    Probabilistic controller agent with BDI architecture.

    Uses composition pattern with focused handlers:
    - RequestHandler: Pilot request processing
    - ClearanceManager: Clearance issuance and readback
    - ConflictHandler: Safety alert processing
    - ControllerPhraseologyGenerator: Natural language generation

    MAS Architecture:
        - Perceive: Gather pilot requests, safety alerts, radar data
        - Deliberate: Prioritize requests, evaluate conflicts, decide actions
        - Act: Issue clearances, process requests, coordinate handoffs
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
        self._experience = experience
        self._fatigue = fatigue

        # Sampler
        self.sampler = sampler if sampler is not None else get_sampler()

        # Current state
        self.controller_state = ControllerState.MONITORING
        self._workload = WorkloadState.OPTIMAL

        # Workload monitoring for TFM integration (optional)
        self._workload_monitor: Optional["WorkloadMonitor"] = None

        # Aircraft being controlled
        self.tracked_aircraft: Set[str] = set()
        self.max_aircraft = max_aircraft

        # Callbacks
        self.on_clearance_issued = on_clearance_issued
        self.on_request_processed = on_request_processed
        self.on_error = on_error
        self.on_conflict_alert = on_conflict_alert

        # Initialize handlers
        self._request_handler = RequestHandler(
            position_id=position_id,
            sampler=self.sampler,
            experience=experience,
            fatigue=fatigue,
            on_request_processed=on_request_processed,
        )

        self._clearance_manager = ClearanceManager(
            position_id=position_id,
            sampler=self.sampler,
            experience=experience,
            fatigue=fatigue,
            on_clearance_issued=on_clearance_issued,
            on_error=on_error,
        )

        self._conflict_handler = ConflictHandler(
            position_id=position_id,
            sampler=self.sampler,
            experience=experience,
            fatigue=fatigue,
            on_conflict_alert=on_conflict_alert,
        )

        self._phraseology = ControllerPhraseologyGenerator(
            position_id=position_id,
            llm_client=llm_client,
        )

        # Emergency handler
        self._emergency_handler = ControllerEmergencyHandler(
            position_id=position_id,
            facility=facility,
        )

        # LLM client
        self.llm_client = llm_client

        # Clearance delivery reference (set externally)
        self._clearance_delivery: Optional["ClearanceDelivery"] = None

        # Equipment status
        self.equipment_degraded = False

        # Timing
        self.duty_start = datetime.now(timezone.utc)

        # Pending inputs for MAS cycle
        self._pending_pilot_requests: List[PilotRequest] = []
        self._pending_safety_alerts: List["SafetyAlert"] = []
        self._pending_handoffs: List[tuple[str, str]] = []
        self._pending_readbacks: List[tuple[str, bool]] = []
        self._pending_sequence_updates: List[tuple[str, Any]] = []
        self._pending_emergencies: List[tuple["Aircraft", Optional[str]]] = []

        # Initialize workload
        self._update_workload()

    # =========================================================================
    # PROPERTY ACCESSORS
    # =========================================================================

    @property
    def experience(self) -> ExperienceLevel:
        """Get controller experience level."""
        return self._experience

    @experience.setter
    def experience(self, value: ExperienceLevel) -> None:
        """Set experience and sync to handlers."""
        self._experience = value
        self._request_handler.experience = value
        self._clearance_manager.experience = value
        self._conflict_handler.experience = value

    @property
    def fatigue(self) -> FatigueLevel:
        """Get controller fatigue level."""
        return self._fatigue

    @fatigue.setter
    def fatigue(self, value: FatigueLevel) -> None:
        """Set fatigue and sync to handlers."""
        self._fatigue = value
        self._request_handler.fatigue = value
        self._clearance_manager.fatigue = value
        self._conflict_handler.fatigue = value

    @property
    def workload(self) -> WorkloadState:
        """Get controller workload state."""
        return self._workload

    @workload.setter
    def workload(self, value: WorkloadState) -> None:
        """Set workload and sync to handlers."""
        old_workload = self._workload
        self._workload = value
        self._request_handler.workload = value
        self._clearance_manager.workload = value
        self._conflict_handler.workload = value

        # Notify workload monitor of state change for TFM integration
        if old_workload != value and self._workload_monitor is not None:
            self._workload_monitor.on_workload_change(old_workload, value)

    @property
    def state(self) -> ControllerState:
        """Get current controller state (backward compatibility)."""
        return self.controller_state

    @state.setter
    def state(self, value: ControllerState) -> None:
        """Set current controller state."""
        self.controller_state = value

    def set_workload_monitor(self, monitor: "WorkloadMonitor") -> None:
        """
        Attach a workload monitor for TFM integration.

        The monitor will be notified when workload state changes,
        allowing proactive flow management per FAA Order 7210.3.

        Args:
            monitor: WorkloadMonitor instance to attach
        """
        self._workload_monitor = monitor

    # Handler property accessors for backward compatibility
    @property
    def pending_requests(self) -> List[PilotRequest]:
        """Get pending requests from handler."""
        return self._request_handler.pending_requests

    @property
    def current_request(self) -> Optional[PilotRequest]:
        """Get current request from handler."""
        return self._request_handler.current_request

    @property
    def awaiting_readback(self) -> Dict[str, Clearance]:
        """Get awaiting readback dict from clearance manager."""
        return self._clearance_manager.awaiting_readback

    @property
    def action_history(self) -> List[ControllerAction]:
        """Get action history from clearance manager."""
        return self._clearance_manager.action_history

    @property
    def request_history(self) -> List[PilotRequest]:
        """Get request history from handler."""
        return self._request_handler.request_history

    @property
    def total_clearances(self) -> int:
        """Get total clearances from manager."""
        return self._clearance_manager.total_clearances

    @property
    def total_requests(self) -> int:
        """Get total requests from handler."""
        return self._request_handler.total_requests

    @property
    def total_errors(self) -> int:
        """Get total errors from all handlers."""
        return (
            self._request_handler.total_errors
            + self._clearance_manager.total_errors
        )

    @property
    def total_readback_misses(self) -> int:
        """Get readback misses from clearance manager."""
        return self._clearance_manager.total_readback_misses

    @property
    def last_action(self) -> Optional[datetime]:
        """Get last action time from clearance manager."""
        return self._clearance_manager.last_action

    # =========================================================================
    # MAS AGENT INTERFACE
    # =========================================================================

    async def perceive(self) -> Percepts:
        """Gather information from the environment."""
        percepts = Percepts()

        for request in self._pending_pilot_requests:
            percepts.add(Percept(
                type="pilot_request",
                source=request.callsign,
                data={"request": request},
            ))

        for alert in self._pending_safety_alerts:
            percepts.add(Percept(
                type="safety_alert",
                source="safety_system",
                data={"alert": alert},
            ))

        for callsign, from_controller in self._pending_handoffs:
            percepts.add(Percept(
                type="handoff_request",
                source=from_controller,
                data={"callsign": callsign, "from_controller": from_controller},
            ))

        for callsign, was_correct in self._pending_readbacks:
            percepts.add(Percept(
                type="readback",
                source=callsign,
                data={"callsign": callsign, "was_correct": was_correct},
            ))

        for callsign, entry in self._pending_sequence_updates:
            percepts.add(Percept(
                type="sequence_update",
                source="sequencer",
                data={"callsign": callsign, "entry": entry},
            ))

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
        """Decide what action to take based on percepts."""
        # Priority 1: Safety alerts
        safety_percepts = percepts.by_type("safety_alert")
        if safety_percepts:
            alert = safety_percepts[0].data["alert"]
            priority = 10
            conflict_result = getattr(alert, "conflict_result", None)
            if conflict_result:
                from atcsim.atc.geometric_cd import ConflictState
                priority_map = {
                    ConflictState.CRITICAL: 12,
                    ConflictState.ACTIVE: 11,
                    ConflictState.IMMINENT: 10,
                    ConflictState.PREDICTED: 8,
                    ConflictState.MONITORING: 6,
                    ConflictState.CLEAR: 5,
                }
                priority = priority_map.get(conflict_result.state, 10)

            return Action(
                type=ActionType.ISSUE_CLEARANCE,
                target_agent="safety",
                parameters={"action": "handle_conflict", "alert": alert},
                priority=priority,
            )

        # Priority 2: Emergency/urgent requests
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
                parameters={"action": "process_request", "request": request},
                priority=9,
            )

        # Priority 3: Handoffs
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

        # Priority 4: Regular requests
        if request_percepts:
            request = request_percepts[0].data["request"]
            return Action(
                type=ActionType.APPROVE_REQUEST,
                target_agent=request.callsign,
                parameters={"action": "process_request", "request": request},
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

        return Action(
            type=ActionType.NO_OP,
            target_agent="self",
            parameters={"action": "monitor"},
            priority=1,
        )

    async def act(self, action: Action) -> ActionResult:
        """Execute the chosen action."""
        try:
            params = action.parameters or {}
            action_name = params.get("action", "unknown")

            if action_name == "handle_conflict":
                alert = params["alert"]
                self.state = ControllerState.CONFLICT_RESOLUTION
                clearance = self._conflict_handler.handle_alert(alert)
                self.state = ControllerState.MONITORING
                return ActionResult(
                    action_id=action.id,
                    outcome=ActionOutcome.SUCCESS if clearance else ActionOutcome.PARTIAL_SUCCESS,
                    data={"clearance": clearance},
                )

            elif action_name == "process_request":
                request = params["request"]
                self.state = ControllerState.HANDLING_REQUEST
                self.receive_request(request)
                result = self.process_next_request()
                self.state = ControllerState.MONITORING
                if result:
                    return ActionResult(
                        action_id=action.id,
                        outcome=ActionOutcome.SUCCESS,
                        data={"request": result[0], "decision": result[1]},
                    )
                return ActionResult(
                    action_id=action.id,
                    outcome=ActionOutcome.PARTIAL_SUCCESS,
                    data={},
                )

            elif action_name == "accept_handoff":
                callsign = params["callsign"]
                from_controller = params["from_controller"]
                accepted = self.accept_handoff(callsign, from_controller)
                return ActionResult(
                    action_id=action.id,
                    outcome=ActionOutcome.SUCCESS if accepted else ActionOutcome.FAILURE,
                    data={"accepted": accepted},
                )

            elif action_name == "verify_readback":
                callsign = params["callsign"]
                was_correct = params["was_correct"]
                verified = self.verify_readback(callsign, was_correct)
                return ActionResult(
                    action_id=action.id,
                    outcome=ActionOutcome.SUCCESS,
                    data={"verified": verified},
                )

            else:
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
    # MAS INPUT METHODS
    # =========================================================================

    def queue_pilot_request(self, request: PilotRequest) -> None:
        """Queue a pilot request for processing."""
        self._pending_pilot_requests.append(request)

    def queue_safety_alert(self, alert: "SafetyAlert") -> None:
        """Queue a safety alert for processing."""
        self._pending_safety_alerts.append(alert)

    def queue_handoff(self, callsign: str, from_controller: str) -> None:
        """Queue a handoff request for processing."""
        self._pending_handoffs.append((callsign, from_controller))

    def queue_readback(self, callsign: str, was_correct: bool) -> None:
        """Queue a readback verification for processing."""
        self._pending_readbacks.append((callsign, was_correct))

    def queue_sequence_update(self, callsign: str, entry: Any) -> None:
        """Queue a sequence update notification."""
        self._pending_sequence_updates.append((callsign, entry))

    def clear_pending_inputs(self) -> None:
        """Clear all pending inputs after processing."""
        self._pending_pilot_requests.clear()
        self._pending_safety_alerts.clear()
        self._pending_handoffs.clear()
        self._pending_readbacks.clear()
        self._pending_sequence_updates.clear()

    async def step(self, dt: float = 0.0) -> ActionResult:
        """Execute one agent step cycle."""
        result = await super().step(dt)
        self.clear_pending_inputs()
        return result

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
        self._clearance_manager.remove_aircraft(callsign)
        self._update_workload()
        logger.debug(f"{self.position_id}: No longer tracking {callsign}")

    def _update_workload(self) -> None:
        """Update workload state based on current load."""
        count = len(self.tracked_aircraft)
        pending = len(self.pending_requests)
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
    # REQUEST HANDLING (delegates to handler)
    # =========================================================================

    def receive_request(self, request: PilotRequest) -> None:
        """Receive a pilot request and queue for processing."""
        self._request_handler.receive(request)
        self._update_workload()

    def process_next_request(self) -> Optional[tuple[PilotRequest, RequestDecision]]:
        """Process the highest priority pending request."""
        result = self._request_handler.process_next()
        self._update_workload()
        return result

    async def process_next_request_async(
        self,
    ) -> Optional[tuple[PilotRequest, RequestDecision, str]]:
        """Process request with LLM-enhanced response."""
        result = self.process_next_request()
        if result is None:
            return None

        request, decision = result

        if decision in (RequestDecision.APPROVED, RequestDecision.APPROVED_WITH_RESTRICTION):
            restriction = "when ready" if decision == RequestDecision.APPROVED_WITH_RESTRICTION else ""
            response_text = await self._phraseology.generate_approval(
                request.callsign, request, restriction
            )
        else:
            alternative = "expect later" if decision == RequestDecision.STANDBY else ""
            response_text = await self._phraseology.generate_denial(
                request.callsign, request, decision, alternative,
                self.workload, self.equipment_degraded
            )

        request.response_text = response_text
        return request, decision, response_text

    # =========================================================================
    # CLEARANCE ISSUANCE (delegates to manager)
    # =========================================================================

    def issue_clearance(
        self,
        callsign: str,
        clearance: Clearance,
    ) -> tuple[Clearance, float]:
        """Issue a clearance to an aircraft."""
        self.state = ControllerState.ISSUING_CLEARANCE
        result_clearance, response_time, _ = self._clearance_manager.issue(
            callsign, clearance
        )
        self.state = ControllerState.MONITORING
        return result_clearance, response_time

    async def issue_clearance_async(
        self,
        callsign: str,
        clearance: Clearance,
        reason: str = "",
    ) -> tuple[Clearance, float, str]:
        """Issue clearance with LLM-enhanced transmission."""
        result_clearance, response_time = self.issue_clearance(callsign, clearance)
        transmission_text = await self._phraseology.generate_clearance(
            callsign, clearance, reason
        )
        if self.action_history:
            self.action_history[-1].transmission_text = transmission_text
        logger.info(f"{self.position_id}: '{transmission_text}'")
        return result_clearance, response_time, transmission_text

    def verify_readback(
        self,
        callsign: str,
        readback_correct: bool,
    ) -> bool:
        """Verify pilot's readback of clearance."""
        return self._clearance_manager.verify_readback(callsign, readback_correct)

    def set_clearance_delivery(self, delivery: "ClearanceDelivery") -> None:
        """Set the clearance delivery system for issuing clearances."""
        self._clearance_delivery = delivery
        logger.info(f"{self.position_id}: Clearance delivery configured")

    def issue_holding_clearance(
        self,
        callsign: str,
        fix: str,
        direction: str,
        leg_length_min: float,
        efc_time: datetime,
        inbound_course: Optional[int] = None,
    ) -> tuple[Clearance, float]:
        """
        Issue holding clearance per FAA 7110.65 4-6-1.

        Args:
            callsign: Aircraft callsign
            fix: Holding fix
            direction: Hold direction (left/right/north/south)
            leg_length_min: Leg length in minutes
            efc_time: Expect Further Clearance time
            inbound_course: Optional inbound course

        Returns:
            Tuple of (clearance, response_time)
        """
        if self._clearance_delivery is None:
            raise ValueError("ClearanceDelivery not configured")

        clearance = self._clearance_delivery.create_holding_clearance(
            callsign=callsign,
            fix=fix,
            direction=direction,
            leg_length_min=leg_length_min,
            efc_time=efc_time,
            inbound_course=inbound_course,
        )
        return self.issue_clearance(callsign, clearance)

    def issue_taxi_clearance(
        self,
        callsign: str,
        runway: str,
        taxi_route: str,
        cross_runways: Optional[list[str]] = None,
    ) -> tuple[Clearance, float]:
        """
        Issue taxi clearance per FAA 7110.65 3-7-1.

        Args:
            callsign: Aircraft callsign
            runway: Departure/arrival runway
            taxi_route: Taxi route (e.g., "A B C")
            cross_runways: Runways cleared to cross

        Returns:
            Tuple of (clearance, response_time)
        """
        if self._clearance_delivery is None:
            raise ValueError("ClearanceDelivery not configured")

        clearance = self._clearance_delivery.create_taxi_clearance(
            callsign=callsign,
            runway=runway,
            taxi_route=taxi_route,
            cross_runways=cross_runways,
        )
        return self.issue_clearance(callsign, clearance)

    def issue_approach_clearance(
        self,
        callsign: str,
        approach_type: str,
        runway: str,
        circle_to: Optional[str] = None,
        circle_direction: Optional[str] = None,
    ) -> tuple[Clearance, float]:
        """
        Issue approach clearance per FAA 7110.65 4-8-1.

        Args:
            callsign: Aircraft callsign
            approach_type: Approach type (ILS, VOR, RNAV, etc.)
            runway: Approach runway
            circle_to: Circle-to-land runway (if applicable)
            circle_direction: Circle direction (left/right)

        Returns:
            Tuple of (clearance, response_time)
        """
        if self._clearance_delivery is None:
            raise ValueError("ClearanceDelivery not configured")

        clearance = self._clearance_delivery.create_approach_clearance(
            callsign=callsign,
            approach_type=approach_type,
            runway=runway,
            circle_to=circle_to,
            circle_direction=circle_direction,
        )
        return self.issue_clearance(callsign, clearance)

    # =========================================================================
    # CONFLICT HANDLING (delegates to handler)
    # =========================================================================

    def handle_conflict_alert(
        self,
        alert: "SafetyAlert",
    ) -> Optional[Clearance]:
        """Handle a safety/conflict alert."""
        self.state = ControllerState.CONFLICT_RESOLUTION
        clearance = self._conflict_handler.handle_alert(alert)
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
        """Initiate handoff to another controller."""
        self.state = ControllerState.HANDOFF

        base_time = ControllerResponseTime.HANDOFF_INITIATION_MEAN.value
        handoff_time = sample_response_time(
            base_time, self.sampler, self.experience, self.fatigue, self.workload
        )

        action = ControllerAction(
            action_type="initiate_handoff",
            target_callsign=callsign,
            response_time_seconds=handoff_time,
        )
        self._clearance_manager.action_history.append(action)

        logger.info(
            f"{self.position_id}: Initiating handoff of {callsign} to "
            f"{receiving_controller}"
        )

        self.state = ControllerState.MONITORING
        return handoff_time

    def accept_handoff(self, callsign: str, from_controller: str) -> bool:
        """Accept a handoff from another controller."""
        if self.workload == WorkloadState.OVERLOAD:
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
    # EMERGENCY HANDLING
    # =========================================================================

    def set_clearance_delivery(self, cd: "ClearanceDelivery") -> None:
        """Set the clearance delivery system for issuing clearances."""
        self._clearance_delivery = cd
        self._emergency_handler.set_clearance_delivery(cd)

    def detect_emergency(
        self,
        aircraft: "Aircraft",
        declaration_text: Optional[str] = None,
    ) -> Optional[str]:
        """
        Detect and process an emergency from an aircraft.

        Follows FAA 7110.65 Chapter 10 procedures:
        1. Acknowledge the emergency
        2. Obtain necessary information
        3. Provide assistance

        Args:
            aircraft: The aircraft with emergency
            declaration_text: Optional pilot's radio transmission

        Returns:
            ATC acknowledgment text
        """
        self.state = ControllerState.EMERGENCY

        response = self._emergency_handler.detect_emergency(
            aircraft, declaration_text
        )

        if response:
            return response.response_text

        return None

    def queue_emergency(
        self,
        aircraft: "Aircraft",
        declaration_text: Optional[str] = None,
    ) -> None:
        """Queue an emergency for processing in the next step cycle."""
        self._pending_emergencies.append((aircraft, declaration_text))

    def request_souls_fuel(self, callsign: str) -> str:
        """
        Request souls and fuel information from pilot.

        Args:
            callsign: Aircraft callsign

        Returns:
            Radio transmission text
        """
        return self._emergency_handler.request_souls_fuel(callsign)

    def update_souls_fuel(
        self,
        callsign: str,
        souls: int,
        fuel_minutes: Optional[float] = None,
        fuel_lbs: Optional[float] = None,
    ) -> None:
        """
        Update emergency record with souls/fuel information.

        Args:
            callsign: Aircraft callsign
            souls: Souls on board
            fuel_minutes: Fuel remaining in minutes
            fuel_lbs: Fuel remaining in pounds
        """
        self._emergency_handler.update_souls_fuel(
            callsign, souls, fuel_minutes, fuel_lbs
        )

    def provide_emergency_vectors(
        self,
        callsign: str,
        heading: int,
        altitude: int,
        airport: str,
        runway: str,
    ) -> str:
        """
        Provide vectors to emergency aircraft.

        Args:
            callsign: Aircraft callsign
            heading: Heading to fly
            altitude: Altitude to maintain
            airport: Destination airport
            runway: Expected runway

        Returns:
            Radio transmission text
        """
        return self._emergency_handler.provide_vectors(
            callsign, heading, altitude, airport, runway
        )

    def issue_emergency_approach_clearance(
        self,
        callsign: str,
        approach: str,
        runway: str,
    ) -> tuple[str, Optional[Clearance]]:
        """
        Issue approach clearance to emergency aircraft.

        Args:
            callsign: Aircraft callsign
            approach: Approach type (e.g., "ILS", "VISUAL")
            runway: Runway identifier

        Returns:
            (transmission_text, clearance) tuple
        """
        self.state = ControllerState.EMERGENCY
        transmission, clearance = self._emergency_handler.issue_approach_clearance(
            callsign, approach, runway
        )
        return transmission, clearance

    def issue_emergency_landing_clearance(
        self,
        callsign: str,
        runway: str,
        wind: str = "calm",
    ) -> tuple[str, Optional[Clearance]]:
        """
        Issue landing clearance to emergency aircraft.

        Args:
            callsign: Aircraft callsign
            runway: Runway identifier
            wind: Wind information

        Returns:
            (transmission_text, clearance) tuple
        """
        transmission, clearance = self._emergency_handler.issue_landing_clearance(
            callsign, runway, wind
        )
        return transmission, clearance

    def issue_priority_clearances(self, callsign: str, runway: str) -> None:
        """
        Issue both APPROACH and LAND clearances for emergency aircraft.

        This bypasses normal sequencing for priority handling.

        Args:
            callsign: Aircraft callsign
            runway: Runway identifier
        """
        self._emergency_handler.issue_priority_clearances(callsign, runway)

    def divert_traffic(
        self,
        callsign: str,
        reason: str,
        heading: Optional[int] = None,
        hold_fix: Optional[str] = None,
    ) -> str:
        """
        Divert traffic to clear path for emergency aircraft.

        Args:
            callsign: Aircraft to divert
            reason: Reason for diversion
            heading: New heading
            hold_fix: Fix to hold at

        Returns:
            Radio transmission text
        """
        return self._emergency_handler.divert_traffic(
            callsign, reason, heading, hold_fix
        )

    def issue_ground_stop(self, airport: str, reason: str) -> str:
        """
        Issue ground stop for an airport.

        Args:
            airport: Airport identifier
            reason: Reason for ground stop

        Returns:
            Notification text
        """
        return self._emergency_handler.issue_ground_stop(airport, reason)

    def resolve_emergency(
        self,
        callsign: str,
        notes: str = "Aircraft landed safely",
    ) -> None:
        """
        Resolve an emergency after aircraft lands.

        Args:
            callsign: Aircraft callsign
            notes: Resolution notes
        """
        self._emergency_handler.resolve_emergency(callsign, notes)
        self.state = ControllerState.MONITORING

    @property
    def has_active_emergency(self) -> bool:
        """Check if there's an active emergency."""
        return self._emergency_handler.has_active_emergency()

    @property
    def emergency_phase(self) -> ControllerEmergencyPhase:
        """Get current emergency phase."""
        return self._emergency_handler.phase

    @property
    def ground_stop_active(self) -> bool:
        """Check if ground stop is active."""
        return self._emergency_handler.ground_stop_active

    # =========================================================================
    # UTILITY METHODS
    # =========================================================================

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
        self._request_handler.equipment_degraded = degraded
        if degraded:
            logger.warning(f"{self.position_id}: Operating with degraded equipment")

    def take_break(self) -> None:
        """Controller takes a break (position relief)."""
        self.state = ControllerState.BREAK
        logger.info(f"{self.position_id}: Taking break")

    def resume_position(self) -> None:
        """Controller resumes position after break."""
        self.state = ControllerState.MONITORING
        self.fatigue = FatigueLevel.RESTED
        logger.info(f"{self.position_id}: Resumed position")

    def get_statistics(self) -> dict:
        """Get controller performance statistics."""
        duty_hours = (
            datetime.now(timezone.utc) - self.duty_start
        ).total_seconds() / 3600

        clearance_stats = self._clearance_manager.get_statistics()
        request_stats = self._request_handler.get_statistics()

        return {
            "position_id": self.position_id,
            "experience": self.experience.name,
            "fatigue": self.fatigue.name,
            "workload": self.workload.name,
            "tracked_aircraft": len(self.tracked_aircraft),
            "duty_hours": duty_hours,
            "equipment_degraded": self.equipment_degraded,
            **clearance_stats,
            **request_stats,
        }


def create_controller(
    position_id: str,
    facility: str = "",
    experience: ExperienceLevel = ExperienceLevel.STANDARD,
    seed: Optional[int] = None,
    llm_client: Optional["LocalLLMClient"] = None,
) -> ControllerAgent:
    """Create a controller agent with specified characteristics."""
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
    """Create a controller agent with LLM support enabled."""
    llm_client = None
    try:
        from atcsim.llm import LocalLLMClient
        llm_client = LocalLLMClient()
    except ImportError:
        pass

    return create_controller(
        position_id=position_id,
        facility=facility,
        experience=experience,
        seed=seed,
        llm_client=llm_client,
    )
