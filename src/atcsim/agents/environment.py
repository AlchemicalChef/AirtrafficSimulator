"""
Simulation Environment Implementation.

Provides a concrete implementation of the Environment interface
that bridges agents with the simulation state.

Architecture:
    SimulationEnvironment
    ├── get_current_time()      - Returns simulation clock time
    ├── get_agent_percepts()    - Gathers percepts for an agent
    ├── apply_action()          - Executes agent actions
    └── route_message()         - Routes inter-agent messages

This module connects the abstract agent behavior (perceive/deliberate/act)
with the concrete simulation state (aircraft, ATC, weather, etc.).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Set, TYPE_CHECKING

from atcsim.agents.base import (
    Action,
    ActionResult,
    ActionOutcome,
    ActionType,
    AgentMessage,
    AgentType,
    Environment,
    MessageType,
    Percept,
    Percepts,
)

if TYPE_CHECKING:
    from atcsim.agents.scheduler import AgentScheduler, MessageBroker
    from atcsim.entities.aircraft import Aircraft
    from atcsim.entities.clearance import Clearance
    from atcsim.atc.safety_alerts import SafetyAlert
    from atcsim.core.time_manager import TimeManager


logger = logging.getLogger(__name__)


# =============================================================================
# Percept Types
# =============================================================================

class PerceptType:
    """Standard percept type identifiers for the simulation."""

    # Aircraft state percepts
    AIRCRAFT_STATE = "aircraft_state"
    AIRCRAFT_POSITION = "aircraft_position"
    AIRCRAFT_CLEARED_VALUES = "aircraft_cleared_values"

    # Clearance percepts
    CLEARANCE_RECEIVED = "clearance_received"
    CLEARANCE_PENDING = "clearance_pending"

    # Safety percepts
    TCAS_ALERT = "tcas_alert"
    CONFLICT_ALERT = "conflict_alert"
    SAFETY_ALERT = "safety_alert"

    # Weather percepts
    WEATHER_UPDATE = "weather_update"
    WEATHER_DEVIATION_NEEDED = "weather_deviation_needed"

    # Traffic percepts
    TRAFFIC_IN_SECTOR = "traffic_in_sector"
    TRAFFIC_PROXIMITY = "traffic_proximity"

    # Request percepts
    PILOT_REQUEST = "pilot_request"
    HANDOFF_REQUEST = "handoff_request"

    # Communication percepts
    MESSAGE_RECEIVED = "message_received"
    READBACK_RESULT = "readback_result"

    # Ground operations
    GATE_STATUS = "gate_status"
    TAXI_CLEARANCE = "taxi_clearance"

    # Sequencing
    SEQUENCE_POSITION = "sequence_position"
    DELAY_ASSIGNMENT = "delay_assignment"


# =============================================================================
# Simulation Environment
# =============================================================================

@dataclass
class SimulationEnvironment(Environment):
    """
    Concrete implementation of the Environment interface.

    Provides the bridge between agents and the simulation state.
    Agents use this to perceive the world and execute actions.

    Usage:
        env = SimulationEnvironment()
        env.set_time_source(time_manager)
        env.register_aircraft("AAL123", aircraft)

        # Agents automatically get percepts
        percepts = env.get_agent_percepts("pilot_AAL123")

        # Actions are executed through the environment
        result = env.apply_action("pilot_AAL123", action)
    """

    # Time source
    _time_source: Optional["TimeManager"] = None
    _current_time: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    # Aircraft registry (callsign -> Aircraft reference)
    _aircraft: Dict[str, Callable[[], Optional["Aircraft"]]] = field(default_factory=dict)

    # Agent registry (agent_id -> agent metadata)
    _agent_metadata: Dict[str, Dict[str, Any]] = field(default_factory=dict)

    # Clearances pending delivery (callsign -> list of clearances)
    _pending_clearances: Dict[str, List["Clearance"]] = field(default_factory=dict)

    # Safety alerts (callsign -> list of alerts)
    _pending_alerts: Dict[str, List["SafetyAlert"]] = field(default_factory=dict)

    # TCAS alerts (callsign -> alert data)
    _tcas_alerts: Dict[str, Dict[str, Any]] = field(default_factory=dict)

    # Weather state
    _weather_state: Optional[Dict[str, Any]] = None

    # Traffic data (callsign -> position data)
    _traffic_data: Dict[str, Dict[str, Any]] = field(default_factory=dict)

    # Pilot requests (controller_id -> list of requests)
    _pilot_requests: Dict[str, List[Dict[str, Any]]] = field(default_factory=dict)

    # Message broker reference for routing
    _message_broker: Optional["MessageBroker"] = None

    # Scheduler reference for agent lookup
    _scheduler: Optional["AgentScheduler"] = None

    # Action handlers (action_type -> handler function)
    _action_handlers: Dict[ActionType, Callable[[str, Action], ActionResult]] = field(
        default_factory=dict
    )

    # Callbacks
    on_action_executed: Optional[Callable[[str, Action, ActionResult], None]] = None
    on_message_routed: Optional[Callable[[AgentMessage], None]] = None

    # -------------------------------------------------------------------------
    # Setup and Configuration
    # -------------------------------------------------------------------------

    def set_time_source(self, time_manager: "TimeManager") -> None:
        """Set the time manager for simulation time."""
        self._time_source = time_manager

    def set_scheduler(self, scheduler: "AgentScheduler") -> None:
        """Set the scheduler reference for agent lookup and messaging."""
        self._scheduler = scheduler
        self._message_broker = scheduler._message_broker

    def register_aircraft(
        self,
        callsign: str,
        aircraft_ref: Callable[[], Optional["Aircraft"]],
    ) -> None:
        """
        Register an aircraft for percept generation.

        Args:
            callsign: Aircraft callsign
            aircraft_ref: Callable that returns the aircraft (avoids circular refs)
        """
        self._aircraft[callsign] = aircraft_ref
        logger.debug(f"Registered aircraft {callsign} with environment")

    def unregister_aircraft(self, callsign: str) -> None:
        """Unregister an aircraft."""
        self._aircraft.pop(callsign, None)
        self._pending_clearances.pop(callsign, None)
        self._pending_alerts.pop(callsign, None)
        self._tcas_alerts.pop(callsign, None)

    def register_agent(
        self,
        agent_id: str,
        agent_type: AgentType,
        callsign: Optional[str] = None,
        facility_id: Optional[str] = None,
    ) -> None:
        """
        Register agent metadata for percept targeting.

        Args:
            agent_id: Unique agent identifier
            agent_type: Type of agent (FLIGHT, CONTROLLER, AIRPORT)
            callsign: Associated callsign for flight agents
            facility_id: Associated facility for controller/airport agents
        """
        self._agent_metadata[agent_id] = {
            "type": agent_type,
            "callsign": callsign,
            "facility_id": facility_id,
        }

    def register_action_handler(
        self,
        action_type: ActionType,
        handler: Callable[[str, Action], ActionResult],
    ) -> None:
        """
        Register a handler for a specific action type.

        Args:
            action_type: Action type to handle
            handler: Function that executes the action
        """
        self._action_handlers[action_type] = handler

    # -------------------------------------------------------------------------
    # Environment Interface Implementation
    # -------------------------------------------------------------------------

    def get_current_time(self) -> datetime:
        """Get current simulation time."""
        if self._time_source:
            return self._time_source.current_time
        return self._current_time

    def set_current_time(self, time: datetime) -> None:
        """Manually set current time (for testing or when no time manager)."""
        self._current_time = time

    def get_agent_percepts(self, agent_id: str) -> Percepts:
        """
        Get all percepts visible to a specific agent.

        Gathers relevant percepts based on agent type and context.

        Args:
            agent_id: Agent requesting percepts

        Returns:
            Percepts collection for the agent
        """
        percepts = Percepts()
        metadata = self._agent_metadata.get(agent_id)

        if not metadata:
            logger.warning(f"Unknown agent {agent_id} requesting percepts")
            return percepts

        agent_type = metadata.get("type")

        if agent_type == AgentType.FLIGHT:
            self._gather_flight_percepts(agent_id, metadata, percepts)
        elif agent_type == AgentType.CONTROLLER:
            self._gather_controller_percepts(agent_id, metadata, percepts)
        elif agent_type == AgentType.AIRPORT:
            self._gather_airport_percepts(agent_id, metadata, percepts)

        return percepts

    def apply_action(self, agent_id: str, action: Action) -> ActionResult:
        """
        Apply an agent's action to the environment.

        Routes the action to the appropriate handler based on action type.

        Args:
            agent_id: Agent executing the action
            action: Action to execute

        Returns:
            Result of the action execution
        """
        # Check for registered handler
        handler = self._action_handlers.get(action.type)

        if handler:
            try:
                result = handler(agent_id, action)
            except Exception as e:
                logger.error(f"Action handler failed for {action.type}: {e}")
                result = ActionResult(
                    action_id=action.id,
                    outcome=ActionOutcome.FAILURE,
                    error_message=str(e),
                )
        else:
            # Use default handlers
            result = self._execute_default_action(agent_id, action)

        # Trigger callback
        if self.on_action_executed:
            self.on_action_executed(agent_id, action, result)

        return result

    # -------------------------------------------------------------------------
    # Message Routing
    # -------------------------------------------------------------------------

    async def route_message(self, message: AgentMessage) -> bool:
        """
        Route a message to its target agent.

        Args:
            message: Message to route

        Returns:
            True if message was queued successfully
        """
        if self._message_broker:
            success = await self._message_broker.send(message)
            if success and self.on_message_routed:
                self.on_message_routed(message)
            return success

        logger.warning("No message broker available for routing")
        return False

    async def broadcast_message(
        self,
        sender_id: str,
        message_type: MessageType,
        content: Dict[str, Any],
        target_type: Optional[AgentType] = None,
    ) -> int:
        """
        Broadcast a message to multiple agents.

        Args:
            sender_id: Sending agent
            message_type: Type of message
            content: Message content
            target_type: Filter by agent type (optional)

        Returns:
            Number of agents message was sent to
        """
        if self._message_broker:
            def type_filter(agent_id: str) -> bool:
                if target_type is None:
                    return True
                metadata = self._agent_metadata.get(agent_id)
                return metadata and metadata.get("type") == target_type

            return await self._message_broker.broadcast(
                sender_id=sender_id,
                message_type=message_type,
                content=content,
                agent_filter=type_filter,
            )

        return 0

    # -------------------------------------------------------------------------
    # Percept Generation
    # -------------------------------------------------------------------------

    def _gather_flight_percepts(
        self,
        agent_id: str,
        metadata: Dict[str, Any],
        percepts: Percepts,
    ) -> None:
        """Gather percepts for a flight agent (pilot)."""
        callsign = metadata.get("callsign")
        if not callsign:
            return

        # Aircraft state
        aircraft_ref = self._aircraft.get(callsign)
        if aircraft_ref:
            aircraft = aircraft_ref()
            if aircraft:
                percepts.add(Percept(
                    type=PerceptType.AIRCRAFT_STATE,
                    data={
                        "callsign": callsign,
                        "position": getattr(aircraft.state, "position", None),
                        "velocity": getattr(aircraft.state, "velocity", None),
                        "heading": getattr(aircraft.state, "heading", None),
                        "phase": getattr(aircraft, "phase", None),
                    },
                    source="aircraft",
                ))

                # Cleared values
                percepts.add(Percept(
                    type=PerceptType.AIRCRAFT_CLEARED_VALUES,
                    data={
                        "assigned_altitude": getattr(aircraft, "assigned_altitude", None),
                        "assigned_heading": getattr(aircraft, "assigned_heading", None),
                        "assigned_speed": getattr(aircraft, "assigned_speed", None),
                        "cleared_altitude": getattr(aircraft, "cleared_altitude", None),
                    },
                    source="aircraft",
                ))

        # Pending clearances
        pending = self._pending_clearances.get(callsign, [])
        for clearance in pending:
            percepts.add(Percept(
                type=PerceptType.CLEARANCE_RECEIVED,
                data={"clearance": clearance},
                source="atc",
            ))
        # Clear delivered clearances
        if callsign in self._pending_clearances:
            self._pending_clearances[callsign] = []

        # TCAS alerts
        tcas_alert = self._tcas_alerts.get(callsign)
        if tcas_alert:
            percepts.add(Percept(
                type=PerceptType.TCAS_ALERT,
                data=tcas_alert,
                source="tcas",
            ))

        # Safety alerts
        alerts = self._pending_alerts.get(callsign, [])
        for alert in alerts:
            percepts.add(Percept(
                type=PerceptType.SAFETY_ALERT,
                data={"alert": alert},
                source="safety_system",
            ))
        if callsign in self._pending_alerts:
            self._pending_alerts[callsign] = []

        # Weather
        if self._weather_state:
            percepts.add(Percept(
                type=PerceptType.WEATHER_UPDATE,
                data=self._weather_state,
                source="weather",
            ))

    def _gather_controller_percepts(
        self,
        agent_id: str,
        metadata: Dict[str, Any],
        percepts: Percepts,
    ) -> None:
        """Gather percepts for a controller agent."""
        facility_id = metadata.get("facility_id")

        # Traffic in sector
        traffic_list = []
        for callsign, data in self._traffic_data.items():
            traffic_list.append({
                "callsign": callsign,
                **data,
            })

        if traffic_list:
            percepts.add(Percept(
                type=PerceptType.TRAFFIC_IN_SECTOR,
                data={"traffic": traffic_list},
                source="radar",
            ))

        # Pilot requests
        controller_requests = self._pilot_requests.get(agent_id, [])
        for request in controller_requests:
            percepts.add(Percept(
                type=PerceptType.PILOT_REQUEST,
                data=request,
                source="pilot",
            ))
        # Clear processed requests
        if agent_id in self._pilot_requests:
            self._pilot_requests[agent_id] = []

        # Safety alerts for tracked aircraft
        for callsign in self._traffic_data:
            alerts = self._pending_alerts.get(callsign, [])
            for alert in alerts:
                percepts.add(Percept(
                    type=PerceptType.CONFLICT_ALERT,
                    data={"callsign": callsign, "alert": alert},
                    source="safety_system",
                ))

    def _gather_airport_percepts(
        self,
        agent_id: str,
        metadata: Dict[str, Any],
        percepts: Percepts,
    ) -> None:
        """Gather percepts for an airport agent."""
        facility_id = metadata.get("facility_id")

        # Airport agents get traffic data as well
        traffic_list = []
        for callsign, data in self._traffic_data.items():
            traffic_list.append({
                "callsign": callsign,
                **data,
            })

        if traffic_list:
            percepts.add(Percept(
                type=PerceptType.TRAFFIC_IN_SECTOR,
                data={"traffic": traffic_list},
                source="radar",
            ))

        # Weather for operational decisions
        if self._weather_state:
            percepts.add(Percept(
                type=PerceptType.WEATHER_UPDATE,
                data=self._weather_state,
                source="weather",
            ))

    # -------------------------------------------------------------------------
    # Default Action Handlers
    # -------------------------------------------------------------------------

    def _execute_default_action(
        self,
        agent_id: str,
        action: Action,
    ) -> ActionResult:
        """Execute an action with default handling."""

        if action.type == ActionType.NO_OP:
            return ActionResult(
                action_id=action.id,
                outcome=ActionOutcome.SUCCESS,
            )

        if action.type == ActionType.SEND_MESSAGE:
            # Message sending is async, return success if broker exists
            if self._message_broker:
                return ActionResult(
                    action_id=action.id,
                    outcome=ActionOutcome.SUCCESS,
                    data={"message_queued": True},
                )
            return ActionResult(
                action_id=action.id,
                outcome=ActionOutcome.FAILURE,
                error_message="No message broker available",
            )

        if action.type == ActionType.COMPLY_CLEARANCE:
            return ActionResult(
                action_id=action.id,
                outcome=ActionOutcome.SUCCESS,
                data={"complied": True},
            )

        if action.type == ActionType.REQUEST_CLEARANCE:
            return ActionResult(
                action_id=action.id,
                outcome=ActionOutcome.SUCCESS,
                data={"request_submitted": True},
            )

        if action.type == ActionType.ISSUE_CLEARANCE:
            return ActionResult(
                action_id=action.id,
                outcome=ActionOutcome.SUCCESS,
                data={"clearance_issued": True},
            )

        # Unknown action type
        logger.warning(f"No handler for action type {action.type}")
        return ActionResult(
            action_id=action.id,
            outcome=ActionOutcome.BLOCKED,
            error_message=f"No handler for action type {action.type}",
        )

    # -------------------------------------------------------------------------
    # State Injection (for external systems to update environment)
    # -------------------------------------------------------------------------

    def inject_clearance(self, callsign: str, clearance: "Clearance") -> None:
        """Inject a clearance for delivery to a pilot agent."""
        if callsign not in self._pending_clearances:
            self._pending_clearances[callsign] = []
        self._pending_clearances[callsign].append(clearance)

    def inject_tcas_alert(
        self,
        callsign: str,
        alert_type: str,
        recommended_maneuver: str,
        intruder_callsign: str,
    ) -> None:
        """Inject a TCAS alert for a pilot agent."""
        self._tcas_alerts[callsign] = {
            "alert_type": alert_type,
            "recommended_maneuver": recommended_maneuver,
            "intruder_callsign": intruder_callsign,
            "timestamp": self.get_current_time(),
        }

    def clear_tcas_alert(self, callsign: str) -> None:
        """Clear a TCAS alert."""
        self._tcas_alerts.pop(callsign, None)

    def inject_safety_alert(self, callsign: str, alert: "SafetyAlert") -> None:
        """Inject a safety alert for an agent."""
        if callsign not in self._pending_alerts:
            self._pending_alerts[callsign] = []
        self._pending_alerts[callsign].append(alert)

    def update_weather(self, weather_state: Dict[str, Any]) -> None:
        """Update the weather state."""
        self._weather_state = weather_state

    def update_traffic(self, callsign: str, data: Dict[str, Any]) -> None:
        """Update traffic data for an aircraft."""
        self._traffic_data[callsign] = data

    def remove_traffic(self, callsign: str) -> None:
        """Remove traffic data for an aircraft."""
        self._traffic_data.pop(callsign, None)

    def inject_pilot_request(
        self,
        controller_id: str,
        request: Dict[str, Any],
    ) -> None:
        """Inject a pilot request for a controller agent."""
        if controller_id not in self._pilot_requests:
            self._pilot_requests[controller_id] = []
        self._pilot_requests[controller_id].append(request)

    # -------------------------------------------------------------------------
    # Metrics
    # -------------------------------------------------------------------------

    def get_metrics(self) -> Dict[str, Any]:
        """Get environment metrics."""
        return {
            "registered_aircraft": len(self._aircraft),
            "registered_agents": len(self._agent_metadata),
            "pending_clearances": sum(len(c) for c in self._pending_clearances.values()),
            "pending_alerts": sum(len(a) for a in self._pending_alerts.values()),
            "active_tcas_alerts": len(self._tcas_alerts),
            "traffic_count": len(self._traffic_data),
        }


# =============================================================================
# Factory Functions
# =============================================================================

def create_simulation_environment(
    time_manager: Optional["TimeManager"] = None,
    scheduler: Optional["AgentScheduler"] = None,
) -> SimulationEnvironment:
    """
    Create a configured simulation environment.

    Args:
        time_manager: Optional time manager for simulation time
        scheduler: Optional agent scheduler for messaging

    Returns:
        Configured SimulationEnvironment
    """
    env = SimulationEnvironment()

    if time_manager:
        env.set_time_source(time_manager)

    if scheduler:
        env.set_scheduler(scheduler)

    return env
