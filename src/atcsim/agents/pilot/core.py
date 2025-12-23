"""
Core Pilot Agent with Probabilistic Behavior.

Models pilot decision-making using composition of focused handlers
for clearance, TCAS, weather, and approach operations.

MAS Architecture:
    Extends the Agent base class with BDI (Beliefs-Desires-Intentions)
    architecture for integration with the AgentScheduler.

PRISM Correspondence:
    specs/prism/dtmc/tcas_performance.pm - TCAS response probabilities

TLA+ Correspondence:
    specs/tla/RadioProtocol.tla - Readback protocol
    specs/tla/StabilizedApproach.tla - Approach decisions
    specs/tla/FMSNavigation.tla - Navigation modes
    specs/tla/AgentProtocol.tla - MAS safety invariants

LLM Integration:
    Uses local LLM (Ollama) for natural ATC phraseology generation.
    Provides realistic readbacks, "unable" explanations, and TCAS callouts.
    Falls back to templates when LLM unavailable.
"""

from __future__ import annotations

import logging
from dataclasses import field
from datetime import datetime
from enum import Enum, auto
from typing import Any, Callable, Dict, List, Optional, TYPE_CHECKING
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
)
from atcsim.entities.clearance import Clearance
from atcsim.atc.tcas_model import TCASAlertType

# Handler imports
from atcsim.agents.pilot.clearance import (
    ClearanceHandler,
    PilotDecision,
    ReadbackResult,
    PilotAction,
)
from atcsim.agents.pilot.tcas import TCASResponder, TCASResponse
from atcsim.agents.pilot.weather import WeatherAssessor
from atcsim.agents.pilot.approach import ApproachHandler
from atcsim.agents.pilot.phraseology import PhraseologyGenerator
from atcsim.agents.pilot.emergency import (
    PilotEmergencyHandler,
    EmergencyDeclaration,
    ATCEmergencyInstruction,
    EmergencyPhase,
    EmergencyType as PilotEmergencyType,
    EmergencySeverity as PilotEmergencySeverity,
)
from atcsim.agents.pilot.fuel import PilotFuelManager, create_pilot_fuel_manager

from atcsim.agents.proactive_behavior import (
    ProactivePilotManager,
    ProactiveBehaviorConfig,
    PendingRequest,
    RequestType,
)

if TYPE_CHECKING:
    from atcsim.data.weather_transitions import WeatherState
    from atcsim.llm import LocalLLMClient
    from atcsim.entities.aircraft import Aircraft


logger = logging.getLogger(__name__)


class PilotState(Enum):
    """Current pilot operational state."""

    IDLE = auto()  # No active task
    LISTENING = auto()  # Monitoring frequency
    READING_BACK = auto()  # Reading back clearance
    EXECUTING = auto()  # Executing clearance
    TCAS_RESPONSE = auto()  # Responding to TCAS
    EMERGENCY = auto()  # Handling emergency
    REQUESTING = auto()  # Making request to ATC


class PilotAgent(Agent[PilotState]):
    """
    Probabilistic pilot agent with BDI architecture.

    Uses composition pattern with focused handlers:
    - ClearanceHandler: Readback and compliance decisions
    - TCASResponder: TCAS alert responses
    - WeatherAssessor: Weather awareness and deviation requests
    - ApproachHandler: Approach stability and go-around decisions
    - PhraseologyGenerator: Natural language generation

    MAS Architecture:
        - Perceive: Gather clearances, TCAS alerts, weather from environment
        - Deliberate: Decide on compliance, responses using probabilistic models
        - Act: Execute maneuvers, transmit readbacks, make requests

    Usage:
        pilot = PilotAgent(callsign="DAL123")
        result = pilot.receive_clearance(clearance)
        if result.decision == PilotDecision.COMPLY:
            pilot.execute_clearance(clearance)

        # Or use MAS step loop:
        result = await pilot.step(dt=1.0)
    """

    def __init__(
        self,
        callsign: str = "",
        pilot_id: Optional[str] = None,
        experience: ExperienceLevel = ExperienceLevel.STANDARD,
        fatigue: FatigueLevel = FatigueLevel.NORMAL,
        workload: WorkloadState = WorkloadState.OPTIMAL,
        sampler: Optional[ProbabilisticSampler] = None,
        llm_client: Optional["LocalLLMClient"] = None,
        on_readback: Optional[Callable[[ReadbackResult], None]] = None,
        on_tcas_response: Optional[Callable[[TCASResponse], None]] = None,
        on_error: Optional[Callable[[PilotAction], None]] = None,
        on_request: Optional[Callable[[str, dict], None]] = None,
    ):
        """
        Initialize the pilot agent.

        Args:
            callsign: Aircraft callsign (e.g., "DAL123")
            pilot_id: Unique pilot identifier (auto-generated if not provided)
            experience: Pilot experience level
            fatigue: Current fatigue level
            workload: Current workload state
            sampler: Probabilistic sampler for decisions
            llm_client: Optional LLM client for natural language generation
            on_readback: Callback when readback occurs
            on_tcas_response: Callback when TCAS response occurs
            on_error: Callback when pilot error occurs
            on_request: Callback when pilot makes a request
        """
        # Initialize Agent base class
        agent_id = pilot_id or str(uuid4())
        super().__init__(
            agent_id=agent_id,
            agent_type=AgentType.FLIGHT,
            initial_state=PilotState.IDLE,
        )

        # Identity
        self.callsign = callsign
        self.pilot_id = agent_id

        # Human factors
        self._experience = experience
        self._fatigue = fatigue
        self._workload = workload

        # Sampler
        self.sampler = sampler if sampler is not None else get_sampler()

        # Current state (pilot-specific, separate from Agent state)
        self.pilot_state = PilotState.IDLE
        self.current_clearance: Optional[Clearance] = None
        self.pending_actions: List[PilotAction] = []

        # Callbacks
        self.on_readback = on_readback
        self.on_tcas_response = on_tcas_response
        self.on_error = on_error
        self.on_request = on_request

        # Initialize handlers with composition
        self._clearance_handler = ClearanceHandler(
            callsign=callsign,
            sampler=self.sampler,
            experience=experience,
            fatigue=fatigue,
            workload=workload,
        )

        self._tcas_responder = TCASResponder(
            callsign=callsign,
            sampler=self.sampler,
            experience=experience,
            fatigue=fatigue,
            workload=workload,
        )

        self._weather_assessor = WeatherAssessor(
            callsign=callsign,
            sampler=self.sampler,
            experience=experience,
            fatigue=fatigue,
            workload=workload,
            on_request=on_request,
        )

        self._approach_handler = ApproachHandler(
            callsign=callsign,
            sampler=self.sampler,
            experience=experience,
            fatigue=fatigue,
            workload=workload,
            on_error=on_error,
        )

        self._phraseology = PhraseologyGenerator(
            callsign=callsign,
            llm_client=llm_client,
        )

        # Emergency handler
        self._emergency_handler = PilotEmergencyHandler(
            callsign=callsign,
        )

        # LLM state
        self.llm_client = llm_client
        self.last_explanation = ""

        # History (references to handler histories)
        self.action_history: List[PilotAction] = []

        # Pending inputs from environment (for MAS perceive/deliberate/act cycle)
        self._pending_clearances: List[Clearance] = []
        self._pending_tcas_alerts: List[tuple[TCASAlertType, str]] = []
        self._pending_weather: Optional["WeatherState"] = None
        self._pending_emergency_instructions: List[ATCEmergencyInstruction] = []

        # Aircraft reference (for emergency state updates)
        self._aircraft: Optional["Aircraft"] = None

        # Fuel manager for delay acceptance decisions (optional, initialized on demand)
        self._fuel_manager: Optional[PilotFuelManager] = None

        # Proactive behavior manager (generates requests based on flight phase)
        self._proactive_manager: Optional[ProactivePilotManager] = None
        self._last_sim_time: float = 0.0

    # =========================================================================
    # PROPERTY ACCESSORS (with sync to handlers)
    # =========================================================================

    @property
    def experience(self) -> ExperienceLevel:
        """Get pilot experience level."""
        return self._experience

    @experience.setter
    def experience(self, value: ExperienceLevel) -> None:
        """Set pilot experience level and sync to handlers."""
        self._experience = value
        self._clearance_handler.experience = value
        self._tcas_responder.experience = value
        self._weather_assessor.experience = value
        self._approach_handler.experience = value

    @property
    def fatigue(self) -> FatigueLevel:
        """Get pilot fatigue level."""
        return self._fatigue

    @fatigue.setter
    def fatigue(self, value: FatigueLevel) -> None:
        """Set pilot fatigue level and sync to handlers."""
        self._fatigue = value
        self._clearance_handler.fatigue = value
        self._tcas_responder.fatigue = value
        self._weather_assessor.fatigue = value
        self._approach_handler.fatigue = value

    @property
    def workload(self) -> WorkloadState:
        """Get pilot workload state."""
        return self._workload

    @workload.setter
    def workload(self, value: WorkloadState) -> None:
        """Set pilot workload state and sync to handlers."""
        self._workload = value
        self._clearance_handler.workload = value
        self._tcas_responder.workload = value
        self._weather_assessor.workload = value
        self._approach_handler.workload = value

    @property
    def state(self) -> PilotState:
        """Get current pilot state (backward compatibility)."""
        return self.pilot_state

    @state.setter
    def state(self, value: PilotState) -> None:
        """Set current pilot state (backward compatibility)."""
        self.pilot_state = value

    @property
    def tcas_response(self) -> Optional[TCASResponse]:
        """Get current TCAS response (backward compatibility)."""
        return self._tcas_responder.current_response

    @tcas_response.setter
    def tcas_response(self, value: Optional[TCASResponse]) -> None:
        """Set current TCAS response (backward compatibility)."""
        self._tcas_responder.current_response = value

    @property
    def tcas_response_data(self) -> Optional[TCASResponse]:
        """Alias for tcas_response (backward compatibility)."""
        return self._tcas_responder.current_response

    @property
    def tcas_alert_active(self) -> bool:
        """Check if TCAS alert is active."""
        return self._tcas_responder.alert_active

    @tcas_alert_active.setter
    def tcas_alert_active(self, value: bool) -> None:
        """Set TCAS alert active state."""
        self._tcas_responder.alert_active = value

    @property
    def tcas_alert_type(self) -> TCASAlertType:
        """Get current TCAS alert type."""
        return self._tcas_responder.alert_type

    @tcas_alert_type.setter
    def tcas_alert_type(self, value: TCASAlertType) -> None:
        """Set TCAS alert type."""
        self._tcas_responder.alert_type = value

    @property
    def weather_deviation_requested(self) -> bool:
        """Check if weather deviation was requested."""
        return self._weather_assessor.deviation_requested

    @weather_deviation_requested.setter
    def weather_deviation_requested(self, value: bool) -> None:
        """Set weather deviation requested state."""
        self._weather_assessor.deviation_requested = value

    @property
    def last_weather_check(self) -> Optional[datetime]:
        """Get last weather check timestamp."""
        return self._weather_assessor.last_check

    # History accessors
    @property
    def readback_history(self) -> List[ReadbackResult]:
        """Get readback history from clearance handler."""
        return self._clearance_handler.readback_history

    @property
    def tcas_history(self) -> List[TCASResponse]:
        """Get TCAS response history."""
        return self._tcas_responder.response_history

    # Statistics accessors
    @property
    def total_clearances(self) -> int:
        """Get total clearances processed."""
        return self._clearance_handler.total_clearances

    @property
    def total_complied(self) -> int:
        """Get total clearances complied with."""
        return self._clearance_handler.total_complied

    @property
    def total_errors(self) -> int:
        """Get total errors across all handlers."""
        return (
            self._clearance_handler.total_errors
            + self._tcas_responder.total_errors
            + self._approach_handler.total_errors
        )

    # =========================================================================
    # MAS AGENT INTERFACE (BDI Architecture)
    # =========================================================================

    async def perceive(self) -> Percepts:
        """
        Gather information from the environment.

        Returns:
            Percepts containing gathered information
        """
        percepts = Percepts()

        # Add pending clearances as percepts
        for clearance in self._pending_clearances:
            percepts.add(Percept(
                type="clearance",
                source="atc",
                data={"clearance": clearance},
            ))

        # Add pending TCAS alerts
        for alert_type, maneuver in self._pending_tcas_alerts:
            percepts.add(Percept(
                type="alert",
                source="tcas",
                data={"alert_type": alert_type, "recommended_maneuver": maneuver},
            ))

        # Add weather if available
        if self._pending_weather is not None:
            percepts.add(Percept(
                type="conditions",
                source="weather",
                data={"weather_state": self._pending_weather},
            ))

        # Add current pilot state
        percepts.add(Percept(
            type="status",
            source="self",
            data={
                "pilot_state": self.pilot_state,
                "tcas_alert_active": self.tcas_alert_active,
                "workload": self.workload,
                "fatigue": self.fatigue,
            },
        ))

        # Check for proactive requests based on flight phase
        if self._proactive_manager is not None and self._aircraft is not None:
            pending_requests = self._proactive_manager.get_pending_requests()
            for request in pending_requests:
                percepts.add(Percept(
                    type="proactive_request",
                    source="self",
                    data={
                        "request_type": request.request_type,
                        "details": request.details,
                        "priority": request.priority,
                    },
                ))

        return percepts

    async def deliberate(self, percepts: Percepts) -> Action:
        """
        Decide what action to take based on percepts.

        Decision priorities:
        1. TCAS alerts (highest priority)
        2. ATC clearances
        3. Weather deviations
        4. Routine operations

        Args:
            percepts: Gathered information from perceive()

        Returns:
            Action to execute
        """
        # Priority 1: TCAS alerts
        tcas_percepts = percepts.by_type("alert")
        if tcas_percepts:
            alert_data = tcas_percepts[0].data
            alert_type = alert_data["alert_type"]
            maneuver = alert_data.get("recommended_maneuver", "CLIMB")
            return Action(
                type=ActionType.TCAS_RESPONSE,
                target_agent="tcas",
                parameters={
                    "action": "respond_tcas",
                    "alert_type": alert_type,
                    "recommended_maneuver": maneuver,
                },
                priority=10,
            )

        # Priority 2: ATC clearances
        clearance_percepts = percepts.by_type("clearance")
        if clearance_percepts:
            clearance = clearance_percepts[0].data["clearance"]
            return Action(
                type=ActionType.COMPLY_CLEARANCE,
                target_agent="atc",
                parameters={
                    "action": "process_clearance",
                    "clearance": clearance,
                },
                priority=8,
            )

        # Priority 3: Weather assessment
        weather_percepts = percepts.by_type("conditions")
        if weather_percepts:
            weather_state = weather_percepts[0].data["weather_state"]
            return Action(
                type=ActionType.REQUEST_CLEARANCE,
                target_agent="weather",
                parameters={
                    "action": "assess_weather",
                    "weather_state": weather_state,
                },
                priority=5,
            )

        # Default: monitor
        return Action(
            type=ActionType.NO_OP,
            target_agent="self",
            parameters={"action": "idle"},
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

            if action_name == "respond_tcas":
                alert_type = params["alert_type"]
                maneuver = params.get("recommended_maneuver", "CLIMB")
                response = self.receive_tcas_alert(alert_type, maneuver)
                return ActionResult(
                    action_id=action.id,
                    outcome=ActionOutcome.SUCCESS if response.was_correct else ActionOutcome.PARTIAL_SUCCESS,
                    data={"tcas_response": response},
                )

            elif action_name == "process_clearance":
                clearance = params["clearance"]
                decision, readback = self.receive_clearance(clearance)
                return ActionResult(
                    action_id=action.id,
                    outcome=ActionOutcome.SUCCESS if decision == PilotDecision.COMPLY else ActionOutcome.PARTIAL_SUCCESS,
                    data={
                        "decision": decision,
                        "readback": readback,
                    },
                )

            elif action_name == "assess_weather":
                weather_state = params["weather_state"]
                request = self.assess_weather(weather_state)
                return ActionResult(
                    action_id=action.id,
                    outcome=ActionOutcome.SUCCESS,
                    data={"request": request},
                )

            else:
                return ActionResult(
                    action_id=action.id,
                    outcome=ActionOutcome.SUCCESS,
                    data={},
                )

        except Exception as e:
            logger.error(f"{self.callsign}: Action failed: {e}")
            return ActionResult(
                action_id=action.id if action else str(uuid4()),
                outcome=ActionOutcome.FAILURE,
                error_message=str(e),
            )

    # =========================================================================
    # MAS INPUT METHODS
    # =========================================================================

    def queue_clearance(self, clearance: Clearance) -> None:
        """Queue a clearance for processing in the next step cycle."""
        self._pending_clearances.append(clearance)

    def queue_tcas_alert(self, alert_type: TCASAlertType, recommended_maneuver: str = "CLIMB") -> None:
        """Queue a TCAS alert for processing in the next step cycle."""
        self._pending_tcas_alerts.append((alert_type, recommended_maneuver))

    def queue_weather(self, weather_state: "WeatherState") -> None:
        """Queue weather state for assessment in the next step cycle."""
        self._pending_weather = weather_state

    def clear_pending_inputs(self) -> None:
        """Clear all pending inputs after processing."""
        self._pending_clearances.clear()
        self._pending_tcas_alerts.clear()
        self._pending_weather = None

    async def step(self, dt: float = 0.0) -> ActionResult:
        """
        Execute one agent step cycle: perceive → deliberate → act.

        Args:
            dt: Time delta since last step (seconds)

        Returns:
            Result of the action taken
        """
        result = await super().step(dt)
        self.clear_pending_inputs()
        return result

    # =========================================================================
    # CLEARANCE HANDLING (delegates to handler)
    # =========================================================================

    def receive_clearance(
        self,
        clearance: Clearance,
    ) -> tuple[PilotDecision, ReadbackResult]:
        """
        Receive and process a clearance from ATC.

        Args:
            clearance: The clearance received

        Returns:
            (decision, readback_result) tuple
        """
        self.state = PilotState.READING_BACK

        decision, readback = self._clearance_handler.receive_clearance(
            clearance,
            tcas_alert_active=self.tcas_alert_active,
            tcas_response=self._tcas_responder.current_response,
        )

        if self.on_readback:
            self.on_readback(readback)

        if decision == PilotDecision.COMPLY:
            self.current_clearance = clearance
            self.state = PilotState.EXECUTING
        elif decision == PilotDecision.UNABLE:
            self.state = PilotState.REQUESTING
        else:
            self.state = PilotState.IDLE

        return decision, readback

    async def receive_clearance_async(
        self,
        clearance: Clearance,
    ) -> tuple[PilotDecision, ReadbackResult, str]:
        """
        Receive clearance with LLM-enhanced natural language transmission.

        Args:
            clearance: The clearance received

        Returns:
            (decision, readback_result, transmission_text) tuple
        """
        decision, readback_result = self.receive_clearance(clearance)

        # Generate natural language transmission
        if decision == PilotDecision.COMPLY:
            transmission_text = await self._phraseology.generate_readback(
                clearance, readback_result.was_correct
            )
        elif decision == PilotDecision.UNABLE:
            reason = self._clearance_handler.determine_unable_reason(
                clearance, self.tcas_alert_active
            )
            transmission_text = await self._phraseology.generate_unable(
                clearance, reason, self.experience.name
            )
            self.last_explanation = transmission_text
        else:
            transmission_text = self._phraseology.template_readback(
                clearance, readback_result.was_correct
            )

        readback_result.transmission_text = transmission_text
        return decision, readback_result, transmission_text

    # =========================================================================
    # TCAS RESPONSE (delegates to handler)
    # =========================================================================

    def receive_tcas_alert(
        self,
        alert_type: TCASAlertType,
        recommended_maneuver: str = "CLIMB",
        tau_result: Optional[Any] = None,
    ) -> TCASResponse:
        """
        Process a TCAS alert and generate response.

        Args:
            alert_type: TCAS alert type (TA or RA)
            recommended_maneuver: "CLIMB" or "DESCEND"
            tau_result: Optional tau calculation from geometric CD

        Returns:
            TCASResponse with pilot's action
        """
        if alert_type == TCASAlertType.RESOLUTION_ADVISORY:
            self.state = PilotState.TCAS_RESPONSE

        response = self._tcas_responder.receive_alert(
            alert_type, recommended_maneuver, tau_result
        )

        if self.on_tcas_response:
            self.on_tcas_response(response)

        return response

    async def receive_tcas_alert_async(
        self,
        alert_type: TCASAlertType,
        recommended_maneuver: str = "CLIMB",
    ) -> TCASResponse:
        """
        Process TCAS alert with LLM-enhanced cockpit callouts.

        Args:
            alert_type: TCAS alert type (TA or RA)
            recommended_maneuver: "CLIMB" or "DESCEND"

        Returns:
            TCASResponse with callout_text populated
        """
        response = self.receive_tcas_alert(alert_type, recommended_maneuver)

        callout_text = await self._phraseology.generate_tcas_callout(
            alert_type,
            response.maneuver_direction,
            response.response,
        )
        response.callout_text = callout_text

        logger.info(f"{self.callsign}: TCAS callout: '{callout_text}'")
        return response

    def clear_tcas_alert(self) -> None:
        """Clear active TCAS alert after resolution."""
        self._tcas_responder.clear_alert()
        if self.state == PilotState.TCAS_RESPONSE:
            self.state = PilotState.IDLE

    # =========================================================================
    # WEATHER AWARENESS (delegates to handler)
    # =========================================================================

    def assess_weather(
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
        return self._weather_assessor.assess(weather_state)

    def request_weather_deviation(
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
        return self._weather_assessor.request_deviation(
            deviation_type, direction, distance_nm
        )

    # =========================================================================
    # APPROACH AND LANDING (delegates to handler)
    # =========================================================================

    def assess_approach_stability(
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
        return self._approach_handler.assess_stability(
            altitude_agl,
            airspeed_deviation,
            glideslope_deviation,
            localizer_deviation,
            configured,
        )

    # =========================================================================
    # EMERGENCY HANDLING
    # =========================================================================

    def set_aircraft(self, aircraft: "Aircraft") -> None:
        """Set the aircraft reference for emergency state updates."""
        self._aircraft = aircraft
        self._emergency_handler.aircraft = aircraft

    def enable_proactive_behavior(
        self,
        config: Optional[ProactiveBehaviorConfig] = None,
    ) -> None:
        """
        Enable proactive pilot behavior.

        When enabled, the pilot will automatically generate appropriate
        clearance requests based on flight phase transitions:
        - PREFLIGHT -> request pushback
        - HOLDING_SHORT -> request takeoff
        - CLIMB -> request higher altitude
        - CRUISE (near destination) -> request descent
        - DESCENT -> request approach clearance
        - APPROACH (low altitude) -> request landing clearance

        Args:
            config: Optional configuration for proactive behavior
        """
        self._proactive_manager = ProactivePilotManager(config=config)

        # Set callback to trigger on_request when requests are generated
        if self.on_request:
            def handle_proactive_request(request: PendingRequest) -> None:
                # Convert to ATC request format and trigger callback
                self.on_request(
                    request.request_type.name.lower(),
                    request.details,
                )
            self._proactive_manager.on_request_generated = handle_proactive_request

        logger.info(f"{self.callsign}: Proactive behavior enabled")

    def check_proactive_requests(self, sim_time: float) -> List[PendingRequest]:
        """
        Check and generate any proactive requests based on current phase.

        Should be called periodically during the simulation.

        Args:
            sim_time: Current simulation time in seconds

        Returns:
            List of newly generated requests
        """
        if self._proactive_manager is None or self._aircraft is None:
            return []

        self._last_sim_time = sim_time
        return self._proactive_manager.update([self._aircraft], sim_time)

    def initialize_fuel_manager(
        self,
        aircraft_type: str,
        trip_distance_nm: float,
        alternate_distance_nm: float = 100.0,
    ) -> None:
        """
        Initialize fuel manager for delay acceptance decisions.

        This enables the pilot to make fuel-informed decisions about
        whether to accept holding patterns or delays issued by ATC.

        Args:
            aircraft_type: Aircraft type code (e.g., "B738", "A320")
            trip_distance_nm: Planned trip distance in nautical miles
            alternate_distance_nm: Distance to alternate airport
        """
        self._fuel_manager = create_pilot_fuel_manager(
            callsign=self.callsign,
            aircraft_type=aircraft_type,
            trip_distance_nm=trip_distance_nm,
            alternate_distance_nm=alternate_distance_nm,
        )

        # Sync initial fuel state if aircraft is set
        if self._aircraft:
            self._fuel_manager.initialize_fuel(
                self._aircraft.state.fuel_remaining
            )

    def can_accept_delay(self, delay_minutes: float) -> bool:
        """
        Check if pilot can accept proposed delay based on fuel state.

        Per AIM 5-5-15, pilots should advise ATC of minimum fuel status
        when they cannot accept additional delay.

        Args:
            delay_minutes: Proposed delay in minutes

        Returns:
            True if delay is acceptable, False if would result in minimum fuel
        """
        if self._fuel_manager is None:
            # No fuel manager - default to accepting short delays
            return delay_minutes <= 15.0
        return self._fuel_manager.can_accept_delay(delay_minutes)

    def declare_emergency(
        self,
        emergency_type: PilotEmergencyType,
        severity: PilotEmergencySeverity,
        nature: str = "",
        intentions: str = "",
    ) -> EmergencyDeclaration:
        """
        Declare an emergency to ATC.

        This initiates the emergency communication protocol:
        1. Squawk 7700
        2. Transmit MAYDAY/PAN PAN
        3. Request priority handling

        Args:
            emergency_type: Type of emergency
            severity: MAYDAY or PAN_PAN
            nature: Description of the emergency
            intentions: Pilot intentions (e.g., "land at nearest airport")

        Returns:
            EmergencyDeclaration with all details
        """
        self.pilot_state = PilotState.EMERGENCY
        return self._emergency_handler.declare_emergency(
            emergency_type=emergency_type,
            severity=severity,
            nature=nature,
            intentions=intentions,
        )

    def receive_emergency_ack(self, response_text: str) -> None:
        """
        Process ATC acknowledgment of emergency.

        Args:
            response_text: ATC response text
        """
        self._emergency_handler.receive_atc_acknowledgment(response_text)

    def provide_souls_fuel(self, souls: int, fuel_minutes: float) -> str:
        """
        Provide souls and fuel information to ATC.

        Args:
            souls: Number of persons on board
            fuel_minutes: Fuel remaining in minutes

        Returns:
            Radio transmission text
        """
        return self._emergency_handler.provide_souls_fuel(souls, fuel_minutes)

    def receive_emergency_instruction(
        self,
        instruction: ATCEmergencyInstruction,
    ) -> str:
        """
        Receive and comply with ATC emergency instruction.

        Args:
            instruction: The instruction from ATC

        Returns:
            Pilot readback text
        """
        return self._emergency_handler.receive_instruction(instruction)

    def queue_emergency_instruction(
        self,
        instruction: ATCEmergencyInstruction,
    ) -> None:
        """Queue an emergency instruction for processing in the next step cycle."""
        self._pending_emergency_instructions.append(instruction)

    def notify_landing(self) -> None:
        """Notify that the aircraft has landed (resolves emergency)."""
        self._emergency_handler.notify_landing()
        if self.pilot_state == PilotState.EMERGENCY:
            self.pilot_state = PilotState.IDLE

    def cancel_emergency(self, reason: str = "") -> str:
        """
        Cancel the emergency (situation resolved).

        Args:
            reason: Reason for cancellation

        Returns:
            Radio transmission text
        """
        transmission = self._emergency_handler.cancel_emergency(reason)
        self.pilot_state = PilotState.IDLE
        return transmission

    @property
    def has_active_emergency(self) -> bool:
        """Check if there's an active emergency."""
        return self._emergency_handler.has_active_emergency()

    @property
    def emergency_phase(self) -> EmergencyPhase:
        """Get current emergency phase."""
        return self._emergency_handler.phase

    @property
    def current_emergency(self) -> Optional[EmergencyDeclaration]:
        """Get current emergency declaration."""
        return self._emergency_handler.current_emergency

    # =========================================================================
    # UTILITY METHODS
    # =========================================================================

    def update_fatigue(self, duty_hours: float) -> None:
        """Update fatigue level based on duty time."""
        if duty_hours < 4:
            self.fatigue = FatigueLevel.RESTED
        elif duty_hours < 8:
            self.fatigue = FatigueLevel.NORMAL
        elif duty_hours < 12:
            self.fatigue = FatigueLevel.FATIGUED
        else:
            self.fatigue = FatigueLevel.EXHAUSTED

    def update_workload(self, task_count: int) -> None:
        """Update workload based on concurrent tasks."""
        if task_count <= 1:
            self.workload = WorkloadState.UNDERLOAD
        elif task_count <= 3:
            self.workload = WorkloadState.OPTIMAL
        elif task_count <= 5:
            self.workload = WorkloadState.HIGH
        else:
            self.workload = WorkloadState.OVERLOAD

    def get_statistics(self) -> dict:
        """Get pilot performance statistics."""
        clearance_stats = self._clearance_handler.get_statistics()
        tcas_stats = self._tcas_responder.get_statistics()

        return {
            "callsign": self.callsign,
            "experience": self.experience.name,
            "fatigue": self.fatigue.name,
            "workload": self.workload.name,
            **clearance_stats,
            **tcas_stats,
        }


def create_pilot(
    callsign: str,
    experience: ExperienceLevel = ExperienceLevel.STANDARD,
    seed: Optional[int] = None,
    llm_client: Optional["LocalLLMClient"] = None,
) -> PilotAgent:
    """
    Create a pilot agent with specified characteristics.

    Args:
        callsign: Aircraft callsign
        experience: Pilot experience level
        seed: Random seed for reproducibility
        llm_client: Optional LLM client for natural language generation

    Returns:
        Configured PilotAgent
    """
    sampler = ProbabilisticSampler(seed=seed) if seed else None

    return PilotAgent(
        callsign=callsign,
        experience=experience,
        sampler=sampler,
        llm_client=llm_client,
    )


def create_pilot_with_llm(
    callsign: str,
    experience: ExperienceLevel = ExperienceLevel.STANDARD,
    seed: Optional[int] = None,
) -> PilotAgent:
    """
    Create a pilot agent with LLM support enabled.

    Args:
        callsign: Aircraft callsign
        experience: Pilot experience level
        seed: Random seed for reproducibility

    Returns:
        PilotAgent with LLM client configured
    """
    llm_client = None
    try:
        from atcsim.llm import LocalLLMClient
        llm_client = LocalLLMClient()
    except ImportError:
        pass

    return create_pilot(
        callsign=callsign,
        experience=experience,
        seed=seed,
        llm_client=llm_client,
    )
