"""
Airport Agent - Autonomous Airport Resource Management.

Transforms the Airport entity from a passive data structure into an
autonomous agent that makes decisions about resource allocation,
flow control, and delay management.

Responsibilities:
- Gate allocation optimization
- Runway configuration management
- Ground crew scheduling
- Delay propagation decisions
- Capacity management and flow control
- Ground delay program (GDP) implementation

TLA+ Correspondence:
    specs/tla/AgentProtocol.tla - AirportSafety invariants
    specs/tla/GateAllocation.tla - Gate assignment properties

MAS Architecture:
    The AirportAgent is a key component in the multi-agent simulation,
    representing the airport as an autonomous entity that coordinates
    with FlightAgents and ControllerAgents.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum, auto
from typing import Any, Callable, Dict, List, Optional, Set, Tuple, TYPE_CHECKING
from uuid import uuid4

from atcsim.agents.base import (
    Agent,
    AgentState,
    AgentType,
    AgentMessage,
    MessageType,
    Action,
    ActionType,
    ActionResult,
    ActionOutcome,
    Percepts,
    Percept,
    Goal,
    Belief,
)
from atcsim.agents.messaging import (
    DelayNotificationContent,
    GateAssignmentContent,
    create_delay_notification,
    create_gate_assignment_message,
)
from atcsim.ground.coordinators import (
    GroundOperationsCoordinator,
    create_ground_operations_coordinator,
)
from atcsim.ground.passenger_scaling import PassengerManifest, create_manifest
from atcsim.ground.services import (
    GroundServicesManager,
    create_ground_services_manager,
    create_default_service_provider,
)

if TYPE_CHECKING:
    from atcsim.entities.airport import Airport, Runway, Gate


logger = logging.getLogger(__name__)


# =============================================================================
# Airport States
# =============================================================================

class AirportState(Enum):
    """Operational state of the airport."""

    NORMAL = auto()             # Standard operations
    BUSY = auto()               # High traffic, normal flow
    CONGESTED = auto()          # Near capacity, delays expected
    GROUND_STOP = auto()        # No departures
    GDP_ACTIVE = auto()         # Ground delay program active
    GROUND_DELAY = auto()       # Arrivals being delayed
    LOW_VISIBILITY = auto()     # Reduced operations
    EMERGENCY = auto()          # Emergency in progress
    CLOSED = auto()             # Airport closed


class FlowControlAction(Enum):
    """Flow control measures available."""

    NONE = auto()
    MIT = auto()                # Miles-in-trail
    MINIT = auto()              # Minutes-in-trail
    GROUND_STOP = auto()        # Ground stop
    GDP = auto()                # Ground delay program
    GROUND_DELAY = auto()       # Ground delay (arrivals)
    RUNWAY_RATE = auto()        # Reduced arrival/departure rate


# =============================================================================
# Resource Status Tracking
# =============================================================================

class GateStatus(Enum):
    """Status of a gate."""

    AVAILABLE = auto()
    OCCUPIED = auto()
    RESERVED = auto()           # Reserved for incoming flight
    MAINTENANCE = auto()
    BLOCKED = auto()            # Blocked by equipment/aircraft


class RunwayStatus(Enum):
    """Status of a runway."""

    ACTIVE_ARRIVAL = auto()
    ACTIVE_DEPARTURE = auto()
    ACTIVE_MIXED = auto()
    CLOSED = auto()
    MAINTENANCE = auto()


@dataclass
class GateAllocation:
    """Tracks gate allocation to a flight."""

    gate_id: str
    flight_id: str
    callsign: str
    aircraft_type: str
    scheduled_arrival: datetime
    scheduled_departure: datetime
    actual_arrival: Optional[datetime] = None
    actual_departure: Optional[datetime] = None
    status: GateStatus = GateStatus.RESERVED


@dataclass
class RunwayConfiguration:
    """Active runway configuration."""

    arrival_runways: List[str]
    departure_runways: List[str]
    mixed_runways: List[str]
    arrival_rate: int           # Operations per hour
    departure_rate: int         # Operations per hour
    reason: str = "default"     # Why this config is selected


@dataclass
class FlightInfo:
    """Information about a flight for airport operations."""

    flight_id: str
    callsign: str
    aircraft_type: str
    origin: str
    destination: str
    scheduled_departure: Optional[datetime] = None
    scheduled_arrival: Optional[datetime] = None
    estimated_departure: Optional[datetime] = None
    estimated_arrival: Optional[datetime] = None
    actual_departure: Optional[datetime] = None
    actual_arrival: Optional[datetime] = None
    assigned_gate: Optional[str] = None
    delay_minutes: int = 0
    is_inbound: bool = True
    connecting_flights: List[str] = field(default_factory=list)


@dataclass
class CapacityState:
    """Current capacity state of the airport."""

    current_arrival_rate: int
    current_departure_rate: int
    max_arrival_rate: int
    max_departure_rate: int
    gates_available: int
    gates_total: int
    runways_active: int
    runways_total: int
    pending_arrivals: int
    pending_departures: int

    @property
    def arrival_utilization(self) -> float:
        """Arrival rate utilization (0-1)."""
        if self.max_arrival_rate == 0:
            return 0.0
        return self.current_arrival_rate / self.max_arrival_rate

    @property
    def departure_utilization(self) -> float:
        """Departure rate utilization (0-1)."""
        if self.max_departure_rate == 0:
            return 0.0
        return self.current_departure_rate / self.max_departure_rate

    @property
    def gate_utilization(self) -> float:
        """Gate utilization (0-1)."""
        if self.gates_total == 0:
            return 0.0
        return 1 - (self.gates_available / self.gates_total)


# =============================================================================
# Airport Agent
# =============================================================================

class AirportAgent(Agent[AirportState]):
    """
    Autonomous airport agent managing local resources.

    This agent wraps an Airport entity and adds autonomous decision-making
    for resource allocation, flow control, and delay management.

    Perception:
        - Inbound/outbound flight schedules
        - Weather conditions
        - Current resource utilization
        - Delay notifications from other airports

    Deliberation:
        - Gate allocation optimization
        - Runway configuration selection
        - Flow control decisions
        - Delay propagation decisions

    Action:
        - Assign gates to flights
        - Change runway configuration
        - Implement flow control measures
        - Notify flights of delays/assignments
    """

    # Flow control thresholds
    CONGESTION_THRESHOLD = 0.85  # 85% utilization
    GROUND_STOP_THRESHOLD = 0.98  # 98% utilization

    # Gate allocation look-ahead
    GATE_RESERVATION_MINUTES = 60  # Reserve gate 60 min before arrival

    # Delay thresholds
    MINOR_DELAY_MINUTES = 15
    SIGNIFICANT_DELAY_MINUTES = 30
    MAJOR_DELAY_MINUTES = 60

    def __init__(
        self,
        airport: "Airport",
        agent_id: Optional[str] = None,
    ):
        """
        Initialize the airport agent.

        Args:
            airport: The Airport entity this agent manages
            agent_id: Optional agent ID (defaults to airport ICAO code)
        """
        agent_id = agent_id or f"AIRPORT_{airport.icao}"
        super().__init__(
            agent_id=agent_id,
            agent_type=AgentType.AIRPORT,
            initial_state=AirportState.NORMAL,
        )

        # The managed airport entity
        self.airport = airport

        # Resource tracking
        self.gate_allocations: Dict[str, GateAllocation] = {}
        self.runway_config: Optional[RunwayConfiguration] = None

        # Flight tracking
        self.inbound_flights: Dict[str, FlightInfo] = {}
        self.outbound_flights: Dict[str, FlightInfo] = {}
        self.on_ground_flights: Set[str] = set()

        # Flow control state
        self.active_flow_control: FlowControlAction = FlowControlAction.NONE
        self.gdp_end_time: Optional[datetime] = None

        # Weather state
        self.current_visibility_nm: float = 10.0  # statute miles
        self.current_ceiling_ft: int = 10000      # feet AGL
        self.current_winds_kts: int = 0
        self.current_wind_direction: int = 0

        # Capacity tracking
        self._capacity_state: Optional[CapacityState] = None

        # Ground operations integration
        self._init_ground_operations()

        # Initialize runway configuration
        self._initialize_runway_config()

        # Initialize goals
        self._initialize_goals()

        # Event callbacks
        self._on_gate_reassignment: Optional[Callable[[str, str, str, str], None]] = None

        logger.info(f"AirportAgent initialized for {airport.icao}")

    def on_gate_reassignment(
        self, callback: Callable[[str, str, str, str], None]
    ) -> None:
        """
        Register callback for gate reassignment events.

        Args:
            callback: Function called with (callsign, old_gate, new_gate, airport_icao)
        """
        self._on_gate_reassignment = callback

    def _init_ground_operations(self) -> None:
        """Initialize ground services and operations coordinator."""
        # Create ground services manager
        self.ground_services = create_ground_services_manager(
            airport_icao=self.airport.icao,
        )

        # Add a default service provider with equipment
        default_provider = create_default_service_provider(
            name=f"{self.airport.icao}_Ground_Services",
            num_belt_loaders=max(3, len(self.airport.gates) // 5),
            num_fuel_trucks=max(2, len(self.airport.gates) // 10),
            num_tugs=max(3, len(self.airport.gates) // 5),
        )
        self.ground_services.add_provider(default_provider)

        # Add gates to services manager
        for gate_id in self.airport.gates.keys():
            self.ground_services.add_gate(gate_id)

        # Create ground operations coordinator
        self.ground_ops = create_ground_operations_coordinator(
            airport_icao=self.airport.icao,
            services_manager=self.ground_services,
        )

        # Register callbacks for delay propagation
        self.ground_ops.on_turnaround_delayed(self._handle_turnaround_delay)
        self.ground_ops.on_turnaround_complete(self._handle_turnaround_complete)

        # Turnaround tracking by flight_id
        self._active_turnarounds: Dict[str, str] = {}  # flight_id -> turnaround_id

        logger.info(f"Ground operations initialized for {self.airport.icao}")

    def _handle_turnaround_delay(
        self,
        callsign: str,
        delay_minutes: float,
        reason: str,
    ) -> None:
        """Handle turnaround delay notification from ground ops."""
        logger.warning(
            f"Turnaround delay at {self.airport.icao}: {callsign} "
            f"delayed {delay_minutes:.1f} min ({reason})"
        )
        # Could propagate delay to downstream flights here

    def _handle_turnaround_complete(self, callsign: str) -> None:
        """Handle turnaround completion notification."""
        logger.info(f"Turnaround complete for {callsign} at {self.airport.icao}")

    def _initialize_runway_config(self) -> None:
        """Initialize default runway configuration."""
        runways = list(self.airport.runways.keys())
        if runways:
            # Simple default: first runway for arrivals, second for departures
            # Real implementation would consider winds
            self.runway_config = RunwayConfiguration(
                arrival_runways=runways[:1],
                departure_runways=runways[1:2] if len(runways) > 1 else runways[:1],
                mixed_runways=[],
                arrival_rate=40,
                departure_rate=40,
                reason="default_configuration",
            )

    def _initialize_goals(self) -> None:
        """Initialize airport operational goals."""
        # Safety always highest priority
        self.adopt_goal(Goal(
            name="maintain_safety",
            description="Ensure safe operations at all times",
            priority=100,
        ))

        # Efficiency goals
        self.adopt_goal(Goal(
            name="minimize_delays",
            description="Minimize flight delays",
            priority=50,
        ))

        self.adopt_goal(Goal(
            name="maximize_throughput",
            description="Maximize airport throughput",
            priority=40,
        ))

        self.adopt_goal(Goal(
            name="optimize_gates",
            description="Optimize gate utilization",
            priority=30,
        ))

    # -------------------------------------------------------------------------
    # Perception
    # -------------------------------------------------------------------------

    async def perceive(self) -> Percepts:
        """
        Perceive the airport's operational environment.

        Gathers information about:
        - Scheduled and inbound flights
        - Current weather conditions
        - Resource utilization
        - Messages from other agents
        """
        percepts = Percepts()

        # Get pending messages
        messages = await self.get_pending_messages()
        for msg in messages:
            percepts.add(Percept(
                type="message",
                data={"message": msg},
                source=msg.sender_id,
            ))

        # Calculate current capacity
        capacity = self._calculate_capacity_state()
        percepts.add(Percept(
            type="capacity",
            data=vars(capacity),
            source=self.agent_id,
        ))
        self._capacity_state = capacity

        # Add weather perception
        percepts.add(Percept(
            type="weather",
            data={
                "visibility_nm": self.current_visibility_nm,
                "ceiling_ft": self.current_ceiling_ft,
                "wind_speed_kts": self.current_winds_kts,
                "wind_direction": self.current_wind_direction,
            },
            source="weather_service",
        ))

        # Add flight schedule perception
        percepts.add(Percept(
            type="flight_schedule",
            data={
                "inbound_count": len(self.inbound_flights),
                "outbound_count": len(self.outbound_flights),
                "on_ground_count": len(self.on_ground_flights),
            },
            source=self.agent_id,
        ))

        return percepts

    def _calculate_capacity_state(self) -> CapacityState:
        """Calculate current capacity utilization."""
        gates_available = len([
            g for g in self.airport.gates.values()
            if g.is_available and g.id not in self.gate_allocations
        ])

        runways_active = len(self.runway_config.arrival_runways) + \
                        len(self.runway_config.departure_runways) + \
                        len(self.runway_config.mixed_runways) if self.runway_config else 0

        return CapacityState(
            current_arrival_rate=len(self.inbound_flights),
            current_departure_rate=len(self.outbound_flights),
            max_arrival_rate=self.runway_config.arrival_rate if self.runway_config else 40,
            max_departure_rate=self.runway_config.departure_rate if self.runway_config else 40,
            gates_available=gates_available,
            gates_total=len(self.airport.gates),
            runways_active=runways_active,
            runways_total=len(self.airport.runways),
            pending_arrivals=len([f for f in self.inbound_flights.values() if f.actual_arrival is None]),
            pending_departures=len([f for f in self.outbound_flights.values() if f.actual_departure is None]),
        )

    # -------------------------------------------------------------------------
    # Belief Update
    # -------------------------------------------------------------------------

    async def update_beliefs(self, percepts: Percepts) -> None:
        """Update beliefs based on percepts."""
        await super().update_beliefs(percepts)

        # Process messages
        for percept in percepts.by_type("message"):
            msg = percept.data.get("message")
            if msg:
                await self._process_message(msg)

        # Update capacity beliefs
        for percept in percepts.by_type("capacity"):
            self.add_belief(
                key="capacity_state",
                value=percept.data,
                source="self_observation",
            )

        # Determine congestion state
        if self._capacity_state:
            utilization = max(
                self._capacity_state.arrival_utilization,
                self._capacity_state.departure_utilization,
                self._capacity_state.gate_utilization,
            )
            self.add_belief(
                key="congestion_level",
                value=utilization,
                source="self_calculation",
            )

    async def _process_message(self, msg: AgentMessage) -> None:
        """Process an incoming message."""
        content = msg.content

        if content.get("notification_type") == "DELAY":
            # Delay notification from another airport
            await self._handle_delay_notification(msg)

        elif msg.message_type == MessageType.REQUEST:
            # Request (e.g., gate request)
            await self._handle_request(msg)

    async def _handle_delay_notification(self, msg: AgentMessage) -> None:
        """Handle incoming delay notification."""
        content = msg.content
        flight_id = content.get("flight_id")
        delay_minutes = content.get("delay_minutes", 0)

        logger.info(
            f"Airport {self.airport.icao} received delay notification: "
            f"Flight {content.get('callsign')} delayed {delay_minutes} min"
        )

        # Update flight info if we have it
        if flight_id in self.inbound_flights:
            flight = self.inbound_flights[flight_id]
            flight.delay_minutes = delay_minutes
            if flight.scheduled_arrival:
                flight.estimated_arrival = flight.scheduled_arrival + timedelta(minutes=delay_minutes)

            # Check if we need to update gate allocation
            await self._check_gate_conflict(flight)

    async def _handle_request(self, msg: AgentMessage) -> None:
        """Handle a request from another agent."""
        request_type = msg.content.get("request_type")

        if request_type == "gate_assignment":
            await self._handle_gate_request(msg)

    async def _handle_gate_request(self, msg: AgentMessage) -> None:
        """Handle gate assignment request."""
        content = msg.content
        flight_id = content.get("flight_id")

        # Try to assign a gate
        gate = await self._allocate_gate(
            flight_id=flight_id,
            callsign=content.get("callsign", ""),
            aircraft_type=content.get("aircraft_type", ""),
            arrival_time=datetime.fromisoformat(content["arrival_time"]),
            departure_time=datetime.fromisoformat(content["departure_time"]),
        )

        if gate:
            # Send gate assignment notification
            assignment = GateAssignmentContent(
                flight_id=flight_id,
                callsign=content.get("callsign", ""),
                gate=gate,
                terminal=self._get_gate_terminal(gate),
                expected_arrival=datetime.fromisoformat(content["arrival_time"]),
            )
            reply = create_gate_assignment_message(
                airport_id=self.agent_id,
                pilot_id=msg.sender_id,
                assignment=assignment,
            )
            await self.send_message(reply)

    # -------------------------------------------------------------------------
    # Deliberation
    # -------------------------------------------------------------------------

    async def deliberate(self, percepts: Percepts) -> Action:
        """
        Decide what action to take based on current state.

        Decision hierarchy:
        1. Safety actions (emergency, weather)
        2. Flow control (congestion management)
        3. Resource optimization (gates, runways)
        4. Routine monitoring
        """
        # Check for emergency conditions
        if self._has_emergency():
            return self._create_emergency_action()

        # Check weather conditions
        weather_action = self._check_weather_conditions()
        if weather_action:
            return weather_action

        # Check congestion and flow control
        flow_action = self._check_flow_control()
        if flow_action:
            return flow_action

        # Check for gate conflicts
        gate_action = await self._check_gate_optimization()
        if gate_action:
            return gate_action

        # Check runway configuration
        runway_action = self._check_runway_config()
        if runway_action:
            return runway_action

        # Default: monitoring
        return Action(
            type=ActionType.NO_OP,
            parameters={"reason": "normal_operations"},
        )

    def _has_emergency(self) -> bool:
        """Check if there's an active emergency."""
        return self._specific_state == AirportState.EMERGENCY

    def _create_emergency_action(self) -> Action:
        """Create action for emergency handling."""
        return Action(
            type=ActionType.BROADCAST,
            parameters={
                "message_type": "EMERGENCY",
                "content": {"airport": self.airport.icao},
            },
            priority=100,
        )

    def _check_weather_conditions(self) -> Optional[Action]:
        """Check if weather requires action."""
        # Low visibility operations
        if self.current_visibility_nm < 1.0 or self.current_ceiling_ft < 200:
            if self._specific_state != AirportState.LOW_VISIBILITY:
                return Action(
                    type=ActionType.UPDATE_BELIEFS,
                    parameters={
                        "new_state": AirportState.LOW_VISIBILITY,
                        "reason": "low_visibility",
                    },
                    priority=80,
                )
        return None

    def _check_flow_control(self) -> Optional[Action]:
        """Check if flow control measures are needed."""
        if not self._capacity_state:
            return None

        utilization = max(
            self._capacity_state.arrival_utilization,
            self._capacity_state.departure_utilization,
        )

        # Ground stop threshold
        if utilization >= self.GROUND_STOP_THRESHOLD:
            if self.active_flow_control != FlowControlAction.GROUND_STOP:
                return Action(
                    type=ActionType.IMPLEMENT_GDP,
                    parameters={
                        "action": FlowControlAction.GROUND_STOP,
                        "reason": "capacity_exceeded",
                    },
                    priority=70,
                )

        # Congestion threshold
        elif utilization >= self.CONGESTION_THRESHOLD:
            if self.active_flow_control == FlowControlAction.NONE:
                return Action(
                    type=ActionType.IMPLEMENT_GDP,
                    parameters={
                        "action": FlowControlAction.MIT,
                        "miles": 10,
                        "reason": "congestion",
                    },
                    priority=50,
                )

        # Release flow control if conditions improve
        elif utilization < self.CONGESTION_THRESHOLD - 0.1:
            if self.active_flow_control != FlowControlAction.NONE:
                return Action(
                    type=ActionType.IMPLEMENT_GDP,
                    parameters={
                        "action": FlowControlAction.NONE,
                        "reason": "congestion_cleared",
                    },
                    priority=40,
                )

        return None

    async def _check_gate_optimization(self) -> Optional[Action]:
        """Check if gate optimization is needed."""
        # Check for flights needing gates
        for flight_id, flight in self.inbound_flights.items():
            if not flight.assigned_gate and flight.estimated_arrival:
                # Check if arrival is soon
                time_to_arrival = (
                    flight.estimated_arrival - datetime.now(timezone.utc)
                ).total_seconds() / 60

                if time_to_arrival <= self.GATE_RESERVATION_MINUTES:
                    return Action(
                        type=ActionType.ASSIGN_GATE,
                        parameters={
                            "flight_id": flight_id,
                            "callsign": flight.callsign,
                            "aircraft_type": flight.aircraft_type,
                        },
                        priority=30,
                    )

        return None

    def _check_runway_config(self) -> Optional[Action]:
        """Check if runway configuration change is needed."""
        # Wind-based runway selection
        if self.current_winds_kts >= 10:
            optimal_runways = self._get_optimal_runways_for_wind(
                self.current_wind_direction,
                self.current_winds_kts,
            )

            if self.runway_config and optimal_runways != set(self.runway_config.arrival_runways):
                return Action(
                    type=ActionType.ASSIGN_RUNWAY,
                    parameters={
                        "new_config": list(optimal_runways),
                        "reason": "wind_change",
                    },
                    priority=25,
                )

        return None

    def _get_optimal_runways_for_wind(
        self,
        wind_direction: int,
        wind_speed: int,
    ) -> Set[str]:
        """Determine optimal runways based on wind."""
        optimal = set()

        for runway in self.airport.runways.values():
            # Get runway heading from primary end
            if runway.primary_end:
                heading = runway.primary_end.heading
                # Calculate headwind component
                wind_diff = abs(heading - wind_direction)
                if wind_diff > 180:
                    wind_diff = 360 - wind_diff

                # Prefer runways with headwind < 90 degrees
                if wind_diff < 90:
                    optimal.add(runway.primary_end.designator)
                elif wind_diff > 90:
                    # Use opposite end
                    if runway.secondary_end:
                        optimal.add(runway.secondary_end.designator)

        return optimal if optimal else {list(self.airport.runways.keys())[0]}

    # -------------------------------------------------------------------------
    # Action Execution
    # -------------------------------------------------------------------------

    async def act(self, action: Action) -> ActionResult:
        """Execute the decided action."""
        try:
            if action.type == ActionType.ASSIGN_GATE:
                return await self._execute_gate_assignment(action)

            elif action.type == ActionType.ASSIGN_RUNWAY:
                return await self._execute_runway_change(action)

            elif action.type == ActionType.IMPLEMENT_GDP:
                return await self._execute_flow_control(action)

            elif action.type == ActionType.UPDATE_BELIEFS:
                return await self._execute_state_change(action)

            elif action.type == ActionType.BROADCAST:
                return await self._execute_broadcast(action)

            elif action.type == ActionType.NO_OP:
                return ActionResult(
                    action_id=action.id,
                    outcome=ActionOutcome.SUCCESS,
                )

            else:
                return ActionResult(
                    action_id=action.id,
                    outcome=ActionOutcome.FAILURE,
                    error_message=f"Unknown action type: {action.type}",
                )

        except Exception as e:
            logger.error(f"Action execution failed: {e}")
            return ActionResult(
                action_id=action.id,
                outcome=ActionOutcome.FAILURE,
                error_message=str(e),
            )

    async def _execute_gate_assignment(self, action: Action) -> ActionResult:
        """Execute gate assignment action."""
        params = action.parameters
        flight_id = params["flight_id"]

        # Get flight info
        flight = self.inbound_flights.get(flight_id)
        if not flight:
            return ActionResult(
                action_id=action.id,
                outcome=ActionOutcome.FAILURE,
                error_message=f"Flight {flight_id} not found",
            )

        # Allocate gate
        gate_id = await self._allocate_gate(
            flight_id=flight_id,
            callsign=flight.callsign,
            aircraft_type=flight.aircraft_type,
            arrival_time=flight.estimated_arrival or datetime.now(timezone.utc),
            departure_time=flight.scheduled_departure,
        )

        if gate_id:
            flight.assigned_gate = gate_id
            logger.info(f"Assigned gate {gate_id} to {flight.callsign}")
            return ActionResult(
                action_id=action.id,
                outcome=ActionOutcome.SUCCESS,
                data={"gate": gate_id, "flight": flight_id},
            )
        else:
            return ActionResult(
                action_id=action.id,
                outcome=ActionOutcome.FAILURE,
                error_message="No suitable gate available",
            )

    async def _allocate_gate(
        self,
        flight_id: str,
        callsign: str,
        aircraft_type: str,
        arrival_time: datetime,
        departure_time: Optional[datetime],
    ) -> Optional[str]:
        """Allocate a gate to a flight."""
        available_gates = [
            g for g in self.airport.gates.values()
            if g.is_available and g.id not in self.gate_allocations
        ]

        if not available_gates:
            return None

        # Score gates based on various factors
        scored_gates = []
        for gate in available_gates:
            score = self._score_gate(gate, aircraft_type, arrival_time)
            scored_gates.append((gate.id, score))

        # Select best gate
        scored_gates.sort(key=lambda x: -x[1])
        best_gate_id = scored_gates[0][0]

        # Create allocation
        self.gate_allocations[best_gate_id] = GateAllocation(
            gate_id=best_gate_id,
            flight_id=flight_id,
            callsign=callsign,
            aircraft_type=aircraft_type,
            scheduled_arrival=arrival_time,
            scheduled_departure=departure_time or (arrival_time + timedelta(hours=1)),
            status=GateStatus.RESERVED,
        )

        return best_gate_id

    def _score_gate(
        self,
        gate: "Gate",
        aircraft_type: str,
        arrival_time: datetime,
    ) -> float:
        """Score a gate for allocation suitability."""
        score = 100.0

        # Aircraft type compatibility
        if hasattr(gate, 'aircraft_classes') and gate.aircraft_classes:
            if aircraft_type not in gate.aircraft_classes:
                score -= 50

        # Prefer gates that haven't been used recently
        if gate.id in self.gate_allocations:
            alloc = self.gate_allocations[gate.id]
            if alloc.actual_departure:
                time_since_departure = (
                    arrival_time - alloc.actual_departure
                ).total_seconds() / 60
                if time_since_departure < 30:
                    score -= 20  # Too soon after last aircraft

        return score

    def _get_gate_terminal(self, gate_id: str) -> str:
        """Get terminal for a gate."""
        # Simple heuristic: first letter/number indicates terminal
        if gate_id:
            return gate_id[0].upper()
        return "A"

    async def _reassign_gate(self, allocation: GateAllocation) -> bool:
        """
        Reassign a flight to a different gate due to conflict.

        Args:
            allocation: The current gate allocation to reassign

        Returns:
            True if reassignment was successful, False otherwise
        """
        old_gate = allocation.gate_id

        # Find an alternative gate
        new_gate = await self._allocate_gate(
            flight_id=allocation.flight_id,
            callsign=allocation.callsign,
            aircraft_type=allocation.aircraft_type,
            arrival_time=allocation.scheduled_arrival,
            departure_time=allocation.scheduled_departure,
        )

        if new_gate and new_gate != old_gate:
            # Remove old allocation
            if old_gate in self.gate_allocations:
                del self.gate_allocations[old_gate]

            # Update flight info if tracked
            if allocation.flight_id in self.inbound_flights:
                self.inbound_flights[allocation.flight_id].assigned_gate = new_gate

            logger.info(
                f"Reassigned {allocation.callsign} from gate {old_gate} to {new_gate}"
            )

            # Trigger callback for TUI/event logging
            if self._on_gate_reassignment:
                self._on_gate_reassignment(
                    allocation.callsign, old_gate, new_gate, self.airport.icao
                )

            # Notify the flight of the gate change
            assignment = GateAssignmentContent(
                flight_id=allocation.flight_id,
                callsign=allocation.callsign,
                gate=new_gate,
                terminal=self._get_gate_terminal(new_gate),
                expected_arrival=allocation.scheduled_arrival,
            )
            message = create_gate_assignment_message(
                airport_id=self.agent_id,
                pilot_id=allocation.flight_id,
                assignment=assignment,
            )
            await self.send_message(message)

            return True
        else:
            logger.warning(
                f"Unable to reassign {allocation.callsign} - no alternative gates available"
            )
            return False

    async def _execute_runway_change(self, action: Action) -> ActionResult:
        """Execute runway configuration change."""
        params = action.parameters
        new_config = params.get("new_config", [])

        if self.runway_config:
            old_config = self.runway_config.arrival_runways
            self.runway_config.arrival_runways = new_config
            self.runway_config.departure_runways = new_config
            self.runway_config.reason = params.get("reason", "manual")

            logger.info(
                f"Runway config changed: {old_config} -> {new_config} "
                f"({params.get('reason', 'unknown')})"
            )

        return ActionResult(
            action_id=action.id,
            outcome=ActionOutcome.SUCCESS,
            data={"new_config": new_config},
        )

    async def _execute_flow_control(self, action: Action) -> ActionResult:
        """Execute flow control measure."""
        params = action.parameters
        new_action = params.get("action", FlowControlAction.NONE)

        old_action = self.active_flow_control
        self.active_flow_control = new_action

        # Update airport state
        if new_action == FlowControlAction.GROUND_STOP:
            self._specific_state = AirportState.GROUND_STOP
        elif new_action == FlowControlAction.GDP:
            self._specific_state = AirportState.GDP_ACTIVE
        elif new_action == FlowControlAction.NONE:
            self._specific_state = AirportState.NORMAL

        logger.info(
            f"Flow control changed: {old_action.name} -> {new_action.name} "
            f"({params.get('reason', 'unknown')})"
        )

        return ActionResult(
            action_id=action.id,
            outcome=ActionOutcome.SUCCESS,
            data={"old_action": old_action.name, "new_action": new_action.name},
        )

    async def _execute_state_change(self, action: Action) -> ActionResult:
        """Execute state change action."""
        params = action.parameters
        new_state = params.get("new_state")

        if new_state:
            old_state = self._specific_state
            self._specific_state = new_state
            logger.info(f"Airport state changed: {old_state.name} -> {new_state.name}")

        return ActionResult(
            action_id=action.id,
            outcome=ActionOutcome.SUCCESS,
            data={"new_state": new_state.name if new_state else None},
        )

    async def _execute_broadcast(self, action: Action) -> ActionResult:
        """Execute broadcast message action."""
        params = action.parameters
        # Broadcast will be handled by scheduler
        return ActionResult(
            action_id=action.id,
            outcome=ActionOutcome.SUCCESS,
            data={"broadcast_type": params.get("message_type")},
        )

    async def _check_gate_conflict(self, flight: FlightInfo) -> None:
        """Check if delay causes gate conflict and resolve."""
        if not flight.assigned_gate:
            return

        gate_id = flight.assigned_gate
        allocation = self.gate_allocations.get(gate_id)

        if allocation and flight.estimated_arrival:
            # Check for conflict with next scheduled aircraft
            for other_alloc in self.gate_allocations.values():
                if other_alloc.gate_id == gate_id and other_alloc.flight_id != flight.flight_id:
                    if other_alloc.scheduled_arrival and flight.estimated_arrival:
                        if flight.estimated_arrival >= other_alloc.scheduled_arrival:
                            # Conflict detected - need to reassign
                            logger.warning(
                                f"Gate conflict detected at {gate_id}: "
                                f"{flight.callsign} delayed arrival conflicts with {other_alloc.callsign}"
                            )
                            # Reassign the other flight to a different gate
                            await self._reassign_gate(other_alloc)

    # -------------------------------------------------------------------------
    # Public Interface
    # -------------------------------------------------------------------------

    def register_inbound_flight(self, flight: FlightInfo) -> None:
        """Register an inbound flight with the airport."""
        self.inbound_flights[flight.flight_id] = flight
        logger.debug(f"Registered inbound: {flight.callsign} to {self.airport.icao}")

    def register_outbound_flight(self, flight: FlightInfo) -> None:
        """Register an outbound flight."""
        self.outbound_flights[flight.flight_id] = flight
        logger.debug(f"Registered outbound: {flight.callsign} from {self.airport.icao}")

    def flight_arrived(
        self,
        flight_id: str,
        passenger_count: int = 0,
        checked_bags: int = 0,
        route_distance_nm: float = 1000.0,
        is_international: bool = False,
    ) -> None:
        """
        Mark a flight as arrived and start turnaround.

        Args:
            flight_id: Flight identifier
            passenger_count: Number of passengers (0 = estimate)
            checked_bags: Number of checked bags (0 = estimate)
            route_distance_nm: Outbound route distance for fuel planning
            is_international: International flight flag
        """
        if flight_id in self.inbound_flights:
            flight = self.inbound_flights[flight_id]
            flight.actual_arrival = datetime.now(timezone.utc)
            self.on_ground_flights.add(flight_id)

            if flight.assigned_gate:
                alloc = self.gate_allocations.get(flight.assigned_gate)
                if alloc:
                    alloc.actual_arrival = flight.actual_arrival
                    alloc.status = GateStatus.OCCUPIED

                # Start turnaround with ground operations coordinator
                manifest = create_manifest(
                    total_passengers=passenger_count if passenger_count > 0 else 150,
                    checked_bags=checked_bags if checked_bags > 0 else None,
                )

                turnaround = self.ground_ops.start_turnaround(
                    flight_id=flight_id,
                    callsign=flight.callsign,
                    gate=flight.assigned_gate,
                    aircraft_type=flight.aircraft_type,
                    manifest=manifest,
                    arrival_time=flight.actual_arrival,
                    route_distance_nm=route_distance_nm,
                    is_international=is_international,
                )

                self._active_turnarounds[flight_id] = turnaround.id
                logger.info(
                    f"Started turnaround {turnaround.id} for {flight.callsign} "
                    f"at gate {flight.assigned_gate}"
                )

            logger.info(f"Flight {flight.callsign} arrived at {self.airport.icao}")

    def flight_departed(self, flight_id: str) -> None:
        """Mark a flight as departed."""
        if flight_id in self.outbound_flights:
            flight = self.outbound_flights[flight_id]
            flight.actual_departure = datetime.now(timezone.utc)
            self.on_ground_flights.discard(flight_id)

            # Release gate
            for gate_id, alloc in list(self.gate_allocations.items()):
                if alloc.flight_id == flight_id:
                    alloc.actual_departure = flight.actual_departure
                    alloc.status = GateStatus.AVAILABLE
                    del self.gate_allocations[gate_id]
                    break

            # Clean up turnaround tracking
            if flight_id in self._active_turnarounds:
                del self._active_turnarounds[flight_id]

            logger.info(f"Flight {flight.callsign} departed {self.airport.icao}")

    def advance_turnarounds(self, dt_seconds: float) -> List[str]:
        """
        Advance all active turnarounds by a time step.

        Should be called periodically during simulation to progress
        ground operations activities.

        Args:
            dt_seconds: Time step in seconds

        Returns:
            List of actions taken
        """
        all_actions = []
        for flight_id, turnaround_id in list(self._active_turnarounds.items()):
            actions = self.ground_ops.advance_turnaround(turnaround_id, dt_seconds)
            all_actions.extend(actions)
        return all_actions

    def get_turnaround_status(self, flight_id: str) -> Optional[Dict[str, Any]]:
        """
        Get turnaround status for a flight.

        Args:
            flight_id: Flight identifier

        Returns:
            Status dictionary or None if no turnaround exists
        """
        turnaround_id = self._active_turnarounds.get(flight_id)
        if turnaround_id:
            return self.ground_ops.get_turnaround_status(turnaround_id)
        return None

    def get_all_turnaround_status(self) -> List[Dict[str, Any]]:
        """Get status of all active turnarounds."""
        return [
            status for turnaround in self.ground_ops.get_all_active_turnarounds()
            if (status := turnaround.get_status_summary())
        ]

    def update_weather(
        self,
        visibility_nm: float,
        ceiling_ft: int,
        wind_speed_kts: int,
        wind_direction: int,
    ) -> None:
        """Update weather conditions."""
        self.current_visibility_nm = visibility_nm
        self.current_ceiling_ft = ceiling_ft
        self.current_winds_kts = wind_speed_kts
        self.current_wind_direction = wind_direction

    def get_status(self) -> Dict[str, Any]:
        """Get current airport status."""
        return {
            "airport": self.airport.icao,
            "state": self._specific_state.name,
            "flow_control": self.active_flow_control.name,
            "gates_available": self._capacity_state.gates_available if self._capacity_state else 0,
            "gates_total": self._capacity_state.gates_total if self._capacity_state else 0,
            "inbound_flights": len(self.inbound_flights),
            "outbound_flights": len(self.outbound_flights),
            "on_ground": len(self.on_ground_flights),
            "runway_config": {
                "arrivals": self.runway_config.arrival_runways if self.runway_config else [],
                "departures": self.runway_config.departure_runways if self.runway_config else [],
            },
            "weather": {
                "visibility_nm": self.current_visibility_nm,
                "ceiling_ft": self.current_ceiling_ft,
                "wind_kts": self.current_winds_kts,
                "wind_dir": self.current_wind_direction,
            },
            "ground_operations": {
                "active_turnarounds": len(self._active_turnarounds),
                "equipment_availability": self.ground_services.get_equipment_availability(),
            },
        }


# =============================================================================
# Factory Function
# =============================================================================

def create_airport_agent(airport: "Airport") -> AirportAgent:
    """Create an airport agent from an Airport entity."""
    return AirportAgent(airport=airport)
