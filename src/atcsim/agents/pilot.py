"""
Pilot Agent with Probabilistic Behavior.

Models pilot decision-making, clearance compliance, TCAS response,
and human factors effects using probabilistic models.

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

import asyncio
import logging
import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum, auto
from typing import Any, Callable, Dict, List, Optional, TYPE_CHECKING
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
        PILOT_READBACK,
        PILOT_UNABLE,
        PILOT_TCAS_CALLOUT,
        validate_atc_text,
    )
    LLM_AVAILABLE = True
except ImportError:
    LLM_AVAILABLE = False

from atcsim.core.probabilistic import (
    ProbabilisticSampler,
    TCASConstants,
    get_sampler,
)
from atcsim.agents.human_factors import (
    ExperienceLevel,
    FatigueLevel,
    WorkloadState,
    PilotResponseTime,
    PilotComplianceRates,
    PilotErrorRates,
    SituationalAwareness,
    get_adjusted_probability,
    get_adjusted_response_time,
    get_adjusted_error_rate,
    FatigueModifiers,
    ExperienceModifiers,
)
from atcsim.entities.clearance import Clearance, ClearanceType, ClearanceStatus
from atcsim.atc.tcas_model import TCASState, TCASAlertType, PilotResponse

if TYPE_CHECKING:
    from atcsim.entities.aircraft import Aircraft
    from atcsim.data.weather_transitions import WeatherState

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


class PilotDecision(Enum):
    """Pilot decision outcome."""

    COMPLY = auto()  # Follow instruction
    UNABLE = auto()  # Cannot comply (report unable)
    REQUEST_ALTERNATIVE = auto()  # Request different clearance
    IGNORE = auto()  # Ignore (error)
    DELAY = auto()  # Delayed compliance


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
class TCASResponse:
    """Pilot's response to a TCAS alert."""

    alert_type: TCASAlertType
    response: PilotResponse
    response_time_seconds: float
    maneuver_direction: Optional[str] = None  # "CLIMB" or "DESCEND"
    was_correct: bool = True
    callout_text: str = ""  # LLM-generated cockpit callout


class PilotAgent(Agent[PilotState]):
    """
    Probabilistic pilot agent with BDI architecture.

    Extends the MAS Agent base class for integration with AgentScheduler.
    Models realistic pilot behavior including:
    - Clearance readback with possible errors
    - Compliance decisions (comply, unable, delay)
    - TCAS response (comply, ignore, opposite)
    - Weather awareness and deviation requests
    - Fatigue and experience effects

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

    PRISM Correspondence:
        Uses probabilities from tcas_performance.pm for TCAS response
        and human_factors constants for other decisions.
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
        self.experience = experience
        self.fatigue = fatigue
        self.workload = workload

        # Current state (pilot-specific, separate from Agent state)
        self.pilot_state = PilotState.IDLE
        self.current_clearance: Optional[Clearance] = None
        self.pending_actions: List[PilotAction] = []

        # TCAS state
        self.tcas_alert_active = False
        self.tcas_alert_type = TCASAlertType.NONE
        self.tcas_response_data: Optional[TCASResponse] = None

        # Weather awareness
        self.weather_deviation_requested = False
        self.last_weather_check: Optional[datetime] = None

        # History
        self.action_history: List[PilotAction] = []
        self.readback_history: List[ReadbackResult] = []
        self.tcas_history: List[TCASResponse] = []

        # Statistics
        self.total_clearances = 0
        self.total_complied = 0
        self.total_errors = 0

        # Sampler
        self.sampler = sampler if sampler is not None else get_sampler()

        # LLM client for natural language generation (optional)
        self.llm_client = llm_client
        self.last_explanation = ""  # Last "unable" explanation text

        # Callbacks
        self.on_readback = on_readback
        self.on_tcas_response = on_tcas_response
        self.on_error = on_error
        self.on_request = on_request

        # Pending inputs from environment (for MAS perceive/deliberate/act cycle)
        self._pending_clearances: List[Clearance] = []
        self._pending_tcas_alerts: List[tuple[TCASAlertType, str]] = []
        self._pending_weather: Optional["WeatherState"] = None

    # =========================================================================
    # PROPERTY FOR BACKWARD COMPATIBILITY
    # =========================================================================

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
        return self.tcas_response_data

    @tcas_response.setter
    def tcas_response(self, value: Optional[TCASResponse]) -> None:
        """Set current TCAS response (backward compatibility)."""
        self.tcas_response_data = value

    # =========================================================================
    # MAS AGENT INTERFACE (BDI Architecture)
    # =========================================================================

    async def perceive(self) -> Percepts:
        """
        Gather information from the environment.

        In the MAS architecture, this method collects:
        - Pending clearances from ATC
        - TCAS alerts
        - Weather information
        - Aircraft state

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
                priority=10,  # Highest priority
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
                # Handle TCAS response
                alert_type = params["alert_type"]
                maneuver = params.get("recommended_maneuver", "CLIMB")
                response = self.receive_tcas_alert(alert_type, maneuver)
                return ActionResult(
                    action_id=action.id,
                    outcome=ActionOutcome.SUCCESS if response.was_correct else ActionOutcome.PARTIAL_SUCCESS,
                    data={"tcas_response": response},
                )

            elif action_name == "process_clearance":
                # Handle clearance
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
                # Handle weather assessment
                weather_state = params["weather_state"]
                request = self.assess_weather(weather_state)
                return ActionResult(
                    action_id=action.id,
                    outcome=ActionOutcome.SUCCESS,
                    data={"request": request},
                )

            else:
                # Idle/monitor action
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
    # MAS INPUT METHODS (for environment to queue inputs)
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

    async def _generate_readback_text(
        self,
        clearance: Clearance,
        was_correct: bool,
    ) -> str:
        """Generate natural language readback using LLM."""
        if not LLM_AVAILABLE or self.llm_client is None:
            return self._template_readback(clearance, was_correct)

        try:
            # Determine clearance type and value for prompt
            if clearance.altitude is not None:
                clearance_type = "ALTITUDE"
                value = f"flight level {clearance.altitude // 100}"
            elif clearance.heading is not None:
                clearance_type = "HEADING"
                value = f"heading {clearance.heading:03d}"
            elif clearance.clearance_type == ClearanceType.CONTACT:
                clearance_type = "CONTACT"
                value = f"contact {clearance.frequency}"
            else:
                clearance_type = clearance.clearance_type.name
                value = str(clearance)

            response = await self.llm_client.generate(
                PILOT_READBACK.template,
                context={
                    "callsign": self.callsign,
                    "clearance_type": clearance_type,
                    "value": value,
                }
            )

            if response.success:
                result = validate_atc_text(response.text, expected_callsign=self.callsign)
                if result.is_valid:
                    return result.sanitized_text or response.text

            # Fallback to template
            return self._template_readback(clearance, was_correct)

        except Exception as e:
            logger.debug(f"LLM readback generation failed: {e}")
            return self._template_readback(clearance, was_correct)

    def _template_readback(self, clearance: Clearance, was_correct: bool) -> str:
        """Generate template-based readback (fallback)."""
        if clearance.altitude is not None:
            value = f"flight level {clearance.altitude // 100}"
        elif clearance.heading is not None:
            value = f"heading {clearance.heading:03d}"
        elif clearance.clearance_type == ClearanceType.CONTACT:
            value = f"contact {clearance.frequency}"
        else:
            value = "roger"

        return f"{value}, {self.callsign}"

    async def _generate_unable_explanation(
        self,
        clearance: Clearance,
        reason: str,
    ) -> str:
        """Generate natural language 'unable' explanation using LLM."""
        if not LLM_AVAILABLE or self.llm_client is None:
            return self._template_unable(clearance, reason)

        try:
            response = await self.llm_client.generate(
                PILOT_UNABLE.template,
                context={
                    "callsign": self.callsign,
                    "clearance_type": clearance.clearance_type.name,
                    "reason": reason,
                    "experience": self.experience.name,
                }
            )

            if response.success:
                result = validate_atc_text(response.text, expected_callsign=self.callsign)
                if result.is_valid:
                    return result.sanitized_text or response.text

            return self._template_unable(clearance, reason)

        except Exception as e:
            logger.debug(f"LLM unable generation failed: {e}")
            return self._template_unable(clearance, reason)

    def _template_unable(self, clearance: Clearance, reason: str) -> str:
        """Generate template-based unable response (fallback)."""
        return f"Unable {clearance.clearance_type.name.lower().replace('_', ' ')}, {reason}, {self.callsign}"

    async def _generate_tcas_callout(
        self,
        alert_type: TCASAlertType,
        maneuver: Optional[str],
        response_type: PilotResponse,
    ) -> str:
        """Generate natural language TCAS callout using LLM."""
        if not LLM_AVAILABLE or self.llm_client is None:
            return self._template_tcas_callout(alert_type, maneuver, response_type)

        try:
            # Determine action and urgency
            if response_type == PilotResponse.COMPLY and maneuver:
                action = maneuver.upper()
                urgency = "HIGH"
            elif response_type == PilotResponse.IGNORE:
                action = "IGNORE"
                urgency = "LOW"
            else:
                action = "UNKNOWN"
                urgency = "MEDIUM"

            response = await self.llm_client.generate(
                PILOT_TCAS_CALLOUT.template,
                context={
                    "alert_type": alert_type.name,
                    "action": action,
                    "urgency": urgency,
                }
            )

            if response.success:
                result = validate_atc_text(response.text, category="pilot_tcas_callout")
                if result.is_valid:
                    return result.sanitized_text or response.text

            return self._template_tcas_callout(alert_type, maneuver, response_type)

        except Exception as e:
            logger.debug(f"LLM TCAS callout generation failed: {e}")
            return self._template_tcas_callout(alert_type, maneuver, response_type)

    def _template_tcas_callout(
        self,
        alert_type: TCASAlertType,
        maneuver: Optional[str],
        response_type: PilotResponse,
    ) -> str:
        """Generate template-based TCAS callout (fallback)."""
        if alert_type == TCASAlertType.TRAFFIC_ADVISORY:
            return "Traffic, traffic"
        elif response_type == PilotResponse.COMPLY and maneuver:
            return f"Traffic! {maneuver}! {maneuver}!"
        elif response_type == PilotResponse.IGNORE:
            return "Traffic"
        else:
            return "TCAS"

    def _determine_unable_reason(self, clearance: Clearance) -> str:
        """Determine reason for being unable to comply."""
        if self.tcas_alert_active:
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

    # =========================================================================
    # CLEARANCE HANDLING
    # =========================================================================

    def receive_clearance(
        self,
        clearance: Clearance,
    ) -> tuple[PilotDecision, ReadbackResult]:
        """
        Receive and process a clearance from ATC.

        Models:
        1. Response delay (time to begin readback)
        2. Readback accuracy (correct or error)
        3. Compliance decision (comply, unable, delay)

        Args:
            clearance: The clearance received

        Returns:
            (decision, readback_result) tuple
        """
        self.total_clearances += 1
        self.state = PilotState.READING_BACK

        # Calculate response time
        base_time = PilotResponseTime.READBACK_MEAN.value
        response_time = self._sample_response_time(base_time)

        # Determine readback accuracy
        readback_result = self._generate_readback(clearance, response_time)
        self.readback_history.append(readback_result)

        if self.on_readback:
            self.on_readback(readback_result)

        # Determine compliance decision
        decision = self._decide_compliance(clearance)

        if decision == PilotDecision.COMPLY:
            self.current_clearance = clearance
            self.total_complied += 1
            self.state = PilotState.EXECUTING
        elif decision == PilotDecision.UNABLE:
            self.state = PilotState.REQUESTING
        else:
            self.state = PilotState.IDLE

        return decision, readback_result

    async def receive_clearance_async(
        self,
        clearance: Clearance,
    ) -> tuple[PilotDecision, ReadbackResult, str]:
        """
        Receive clearance with LLM-enhanced natural language transmission.

        This async version generates natural ATC phraseology for the
        readback and any "unable" explanations using the LLM.

        Args:
            clearance: The clearance received

        Returns:
            (decision, readback_result, transmission_text) tuple
            transmission_text contains natural language for radio transmission
        """
        # First do the standard probabilistic processing
        decision, readback_result = self.receive_clearance(clearance)

        # Generate natural language transmission
        if decision == PilotDecision.COMPLY:
            # Generate readback text
            transmission_text = await self._generate_readback_text(
                clearance, readback_result.was_correct
            )
        elif decision == PilotDecision.UNABLE:
            # Generate "unable" explanation
            reason = self._determine_unable_reason(clearance)
            transmission_text = await self._generate_unable_explanation(clearance, reason)
            self.last_explanation = transmission_text
        else:
            # Delayed or other - use template
            transmission_text = self._template_readback(clearance, readback_result.was_correct)

        # Update result with transmission text
        readback_result.transmission_text = transmission_text

        return decision, readback_result, transmission_text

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
        # Modify last digit or letter
        if self.callsign and len(self.callsign) > 0:
            chars = list(self.callsign)
            if chars[-1].isdigit():
                # Change digit
                new_digit = (int(chars[-1]) + self.sampler._rng.choice([1, -1])) % 10
                chars[-1] = str(new_digit)
            return "".join(chars)
        return self.callsign

    def _generate_readback_error(self, error_type: str, expected: str) -> str:
        """Generate a plausible readback error."""
        if not expected:
            return expected

        if error_type == "altitude":
            # Common altitude errors: 1000 ft off, transposition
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
            # Common heading errors: 10 degrees off, reciprocal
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
            # Frequency errors: last digit wrong
            if "." in expected:
                parts = expected.split(".")
                if len(parts) == 2:
                    decimal = parts[1]
                    if len(decimal) > 0:
                        new_decimal = str(int(decimal[-1]) + 1 % 10)
                        return f"{parts[0]}.{decimal[:-1]}{new_decimal}"
            return expected

        return expected

    def _decide_compliance(self, clearance: Clearance) -> PilotDecision:
        """Decide whether to comply with clearance."""
        # TCAS RA takes priority - unable if conflicting
        if self.tcas_alert_active and self.tcas_alert_type == TCASAlertType.RESOLUTION_ADVISORY:
            if self._clearance_conflicts_with_tcas(clearance):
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

    def _clearance_conflicts_with_tcas(self, clearance: Clearance) -> bool:
        """Check if clearance conflicts with active TCAS RA."""
        if not self.tcas_response:
            return False

        # Altitude clearance opposite to TCAS maneuver
        if clearance.clearance_type in (
            ClearanceType.CLIMB_MAINTAIN,
            ClearanceType.DESCEND_MAINTAIN,
        ):
            if self.tcas_response.maneuver_direction == "CLIMB":
                return clearance.clearance_type == ClearanceType.DESCEND_MAINTAIN
            elif self.tcas_response.maneuver_direction == "DESCEND":
                return clearance.clearance_type == ClearanceType.CLIMB_MAINTAIN

        return False

    # =========================================================================
    # TCAS RESPONSE
    # =========================================================================

    def receive_tcas_alert(
        self,
        alert_type: TCASAlertType,
        recommended_maneuver: str = "CLIMB",
    ) -> TCASResponse:
        """
        Process a TCAS alert and generate response.

        Uses probabilities from PRISM tcas_performance.pm:
        - P_COMPLY = 0.95
        - P_OPPOSITE = 0.02

        Args:
            alert_type: TCAS alert type (TA or RA)
            recommended_maneuver: "CLIMB" or "DESCEND"

        Returns:
            TCASResponse with pilot's action
        """
        self.tcas_alert_active = True
        self.tcas_alert_type = alert_type

        if alert_type == TCASAlertType.TRAFFIC_ADVISORY:
            # TA - just awareness, no required action
            response = TCASResponse(
                alert_type=alert_type,
                response=PilotResponse.COMPLY,  # Acknowledged
                response_time_seconds=0.0,
                was_correct=True,
            )
            self.tcas_response = response
            self.tcas_history.append(response)
            return response

        # RA - requires action
        self.state = PilotState.TCAS_RESPONSE

        # Sample response time
        base_time = PilotResponseTime.TCAS_RA_MEAN.value
        response_time = self._sample_response_time(base_time)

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

        self.tcas_response = response
        self.tcas_history.append(response)

        logger.info(
            f"{self.callsign}: TCAS RA response: {pilot_response.name} "
            f"({maneuver or 'no maneuver'}) in {response_time:.1f}s"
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

        This async version generates natural cockpit callouts like
        "Traffic! Climb! Climb!" using the LLM.

        Args:
            alert_type: TCAS alert type (TA or RA)
            recommended_maneuver: "CLIMB" or "DESCEND"

        Returns:
            TCASResponse with callout_text populated
        """
        # First do the standard probabilistic processing
        response = self.receive_tcas_alert(alert_type, recommended_maneuver)

        # Generate natural language callout
        callout_text = await self._generate_tcas_callout(
            alert_type,
            response.maneuver_direction,
            response.response,
        )

        # Update response with callout text
        response.callout_text = callout_text

        logger.info(
            f"{self.callsign}: TCAS callout: '{callout_text}'"
        )

        return response

    def clear_tcas_alert(self) -> None:
        """Clear active TCAS alert after resolution."""
        self.tcas_alert_active = False
        self.tcas_alert_type = TCASAlertType.NONE
        self.tcas_response = None
        if self.state == PilotState.TCAS_RESPONSE:
            self.state = PilotState.IDLE

    # =========================================================================
    # WEATHER AWARENESS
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
        self.last_weather_check = datetime.now(timezone.utc)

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
            self.weather_deviation_requested = True
            return "weather_deviation"
        elif weather_state.is_severe:
            self.weather_deviation_requested = True
            return "altitude_change"
        elif weather_state.icing and not weather_state.is_vmc:
            self.weather_deviation_requested = True
            return "altitude_change"

        return None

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

    # =========================================================================
    # APPROACH AND LANDING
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
        std = adjusted_base * 0.3  # 30% coefficient of variation
        time = self.sampler._rng.gauss(adjusted_base, std)
        return max(0.5, time)  # Minimum 0.5 seconds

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
        readback_accuracy = 1.0
        if self.readback_history:
            correct = sum(1 for r in self.readback_history if r.was_correct)
            readback_accuracy = correct / len(self.readback_history)

        tcas_compliance = 1.0
        if self.tcas_history:
            complied = sum(
                1 for t in self.tcas_history
                if t.response == PilotResponse.COMPLY
            )
            tcas_compliance = complied / len(self.tcas_history)

        return {
            "callsign": self.callsign,
            "experience": self.experience.name,
            "fatigue": self.fatigue.name,
            "workload": self.workload.name,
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
            "tcas_compliance": tcas_compliance,
            "tcas_events": len(self.tcas_history),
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

    Automatically initializes an LLM client for natural language
    generation of readbacks, unable explanations, and TCAS callouts.

    Args:
        callsign: Aircraft callsign
        experience: Pilot experience level
        seed: Random seed for reproducibility

    Returns:
        PilotAgent with LLM client configured
    """
    llm_client = None
    if LLM_AVAILABLE:
        from atcsim.llm import LocalLLMClient
        llm_client = LocalLLMClient()

    return create_pilot(
        callsign=callsign,
        experience=experience,
        seed=seed,
        llm_client=llm_client,
    )
