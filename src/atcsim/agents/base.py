"""
Multi-Agent System Base Classes.

Provides the foundational BDI (Beliefs-Desires-Intentions) architecture
for all agents in the air traffic simulation.

Architecture:
    Agent
    ├── perceive()  - Gather information from environment
    ├── deliberate() - Decide what action to take
    └── act()       - Execute the chosen action

Agent Types:
    - FlightAgent (PilotAgent): Represents pilot decision-making
    - ControllerAgent: Represents ATC controller decisions
    - AirportAgent: Represents airport resource management

TLA+ Correspondence:
    specs/tla/AgentProtocol.tla - Safety invariants for agent execution
"""

from __future__ import annotations

import asyncio
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum, auto
from typing import Any, Callable, Dict, Generic, List, Optional, Set, TypeVar
from uuid import uuid4


logger = logging.getLogger(__name__)


# =============================================================================
# Agent State
# =============================================================================

class AgentState(Enum):
    """
    Base state for all agents.

    Agents cycle through these states during execution:
    IDLE → PERCEIVING → DELIBERATING → ACTING → IDLE
    """

    IDLE = auto()           # Waiting for next cycle
    PERCEIVING = auto()     # Gathering information
    DELIBERATING = auto()   # Making decisions
    ACTING = auto()         # Executing actions
    SUSPENDED = auto()      # Temporarily paused
    TERMINATED = auto()     # Agent shutdown


class AgentType(Enum):
    """Types of agents in the simulation."""

    FLIGHT = auto()         # Flight/Pilot agent
    CONTROLLER = auto()     # ATC Controller agent
    AIRPORT = auto()        # Airport agent
    AIRLINE_OPS = auto()    # Airline operations agent (future)
    WEATHER = auto()        # Weather service agent (future)


# =============================================================================
# Beliefs, Goals, and Plans (BDI Architecture)
# =============================================================================

@dataclass
class Belief:
    """
    A belief held by an agent about the world.

    Beliefs are the agent's internal model of the environment,
    which may be incomplete or outdated.
    """

    key: str                    # Belief identifier
    value: Any                  # Belief content
    confidence: float = 1.0     # Confidence level (0-1)
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    source: str = ""            # Where belief came from

    def is_stale(self, max_age_seconds: float) -> bool:
        """Check if belief is older than max_age_seconds."""
        age = (datetime.now(timezone.utc) - self.timestamp).total_seconds()
        return age > max_age_seconds


@dataclass
class Goal:
    """
    A goal the agent is trying to achieve.

    Goals are desires with a specific target state.
    They can be prioritized and have success/failure conditions.
    """

    id: str = field(default_factory=lambda: str(uuid4()))
    name: str = ""
    description: str = ""
    priority: int = 0           # Higher = more important
    target_state: Dict[str, Any] = field(default_factory=dict)
    deadline: Optional[datetime] = None
    is_achieved: bool = False
    is_abandoned: bool = False

    def __lt__(self, other: "Goal") -> bool:
        """Compare by priority (for priority queue)."""
        return self.priority > other.priority  # Higher priority first


@dataclass
class Plan:
    """
    A plan to achieve a goal.

    Plans consist of a sequence of actions and conditions
    for when the plan is applicable.
    """

    id: str = field(default_factory=lambda: str(uuid4()))
    goal_id: str = ""
    actions: List["Action"] = field(default_factory=list)
    preconditions: Dict[str, Any] = field(default_factory=dict)
    current_step: int = 0
    is_complete: bool = False
    is_failed: bool = False

    @property
    def next_action(self) -> Optional["Action"]:
        """Get the next action to execute."""
        if self.current_step < len(self.actions):
            return self.actions[self.current_step]
        return None

    def advance(self) -> None:
        """Move to next action in plan."""
        self.current_step += 1
        if self.current_step >= len(self.actions):
            self.is_complete = True


# =============================================================================
# Percepts and Actions
# =============================================================================

@dataclass
class Percept:
    """
    A single perception from the environment.

    Percepts are raw observations that the agent can use
    to update its beliefs.
    """

    type: str                   # Percept type identifier
    data: Dict[str, Any] = field(default_factory=dict)
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    source: str = ""            # What generated this percept


@dataclass
class Percepts:
    """
    Collection of all percepts received during perception phase.

    Organizes percepts by category for easier processing.
    """

    items: List[Percept] = field(default_factory=list)
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def by_type(self, percept_type: str) -> List[Percept]:
        """Get all percepts of a specific type."""
        return [p for p in self.items if p.type == percept_type]

    def add(self, percept: Percept) -> None:
        """Add a percept to the collection."""
        self.items.append(percept)


class ActionType(Enum):
    """Types of actions an agent can take."""

    # Generic
    NO_OP = auto()              # Do nothing
    WAIT = auto()               # Wait for specified time

    # Communication
    SEND_MESSAGE = auto()       # Send message to another agent
    BROADCAST = auto()          # Broadcast to multiple agents
    ACKNOWLEDGE = auto()        # Acknowledge receipt

    # Flight agent actions
    COMPLY_CLEARANCE = auto()   # Execute clearance
    REJECT_CLEARANCE = auto()   # Report unable
    REQUEST_CLEARANCE = auto()  # Make request to ATC
    TCAS_RESPONSE = auto()      # Respond to TCAS

    # Controller agent actions
    ISSUE_CLEARANCE = auto()    # Issue clearance to flight
    APPROVE_REQUEST = auto()    # Approve pilot request
    DENY_REQUEST = auto()       # Deny pilot request
    INITIATE_HANDOFF = auto()   # Start handoff process

    # Airport agent actions
    ASSIGN_GATE = auto()        # Assign gate to flight
    ASSIGN_RUNWAY = auto()      # Assign runway
    ALLOCATE_EQUIPMENT = auto() # Allocate ground equipment
    IMPLEMENT_GDP = auto()      # Ground delay program

    # Internal
    UPDATE_BELIEFS = auto()     # Update internal state
    ADOPT_GOAL = auto()         # Adopt new goal
    DROP_GOAL = auto()          # Abandon goal


@dataclass
class Action:
    """
    An action to be executed by the agent.

    Actions are the outputs of the deliberation phase.
    """

    id: str = field(default_factory=lambda: str(uuid4()))
    type: ActionType = ActionType.NO_OP
    parameters: Dict[str, Any] = field(default_factory=dict)
    target_agent: Optional[str] = None  # Agent ID for communication
    priority: int = 0
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def __lt__(self, other: "Action") -> bool:
        """Compare by priority."""
        return self.priority > other.priority


class ActionOutcome(Enum):
    """Outcome of executing an action."""

    SUCCESS = auto()
    PARTIAL_SUCCESS = auto()
    FAILURE = auto()
    BLOCKED = auto()        # Could not execute due to precondition
    TIMEOUT = auto()        # Execution timed out


@dataclass
class ActionResult:
    """
    Result of executing an action.

    Contains the outcome and any relevant data.
    """

    action_id: str
    outcome: ActionOutcome
    data: Dict[str, Any] = field(default_factory=dict)
    error_message: str = ""
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    @property
    def is_success(self) -> bool:
        """Check if action succeeded."""
        return self.outcome in {ActionOutcome.SUCCESS, ActionOutcome.PARTIAL_SUCCESS}


# =============================================================================
# Environment Interface
# =============================================================================

class Environment(ABC):
    """
    Abstract interface to the simulation environment.

    Agents perceive and act through this interface,
    ensuring loose coupling between agents and simulation.
    """

    @abstractmethod
    def get_current_time(self) -> datetime:
        """Get current simulation time."""
        pass

    @abstractmethod
    def get_agent_percepts(self, agent_id: str) -> Percepts:
        """Get percepts visible to a specific agent."""
        pass

    @abstractmethod
    def apply_action(self, agent_id: str, action: Action) -> ActionResult:
        """Apply an agent's action to the environment."""
        pass


# =============================================================================
# Agent Base Class
# =============================================================================

T = TypeVar('T', bound=Enum)  # Agent-specific state enum


class Agent(ABC, Generic[T]):
    """
    Abstract base class for all MAS agents.

    Implements the BDI (Beliefs-Desires-Intentions) architecture:
    - Beliefs: Agent's model of the world
    - Desires (Goals): What the agent wants to achieve
    - Intentions (Plans): Committed courses of action

    Execution cycle:
        perceive → update_beliefs → deliberate → act → (repeat)

    Subclasses must implement:
        - perceive(): Gather percepts from environment
        - deliberate(): Decide what action to take
        - act(): Execute the chosen action

    Usage:
        class PilotAgent(Agent[PilotState]):
            async def perceive(self, env):
                # Get clearances, TCAS alerts, etc.

            async def deliberate(self, percepts):
                # Decide whether to comply, request, etc.

            async def act(self, action):
                # Execute readback, maneuver, etc.
    """

    def __init__(
        self,
        agent_id: str,
        agent_type: AgentType,
        initial_state: T,
    ):
        """
        Initialize the agent.

        Args:
            agent_id: Unique identifier for this agent
            agent_type: Type of agent (FLIGHT, CONTROLLER, AIRPORT)
            initial_state: Initial agent-specific state
        """
        self.agent_id = agent_id
        self.agent_type = agent_type

        # State
        self._base_state = AgentState.IDLE
        self._specific_state: T = initial_state

        # BDI components
        self.beliefs: Dict[str, Belief] = {}
        self.goals: List[Goal] = []
        self.plans: List[Plan] = []
        self.intentions: List[Action] = []  # Current committed actions

        # Message queue for inter-agent communication
        self._message_queue: asyncio.Queue["AgentMessage"] = asyncio.Queue()

        # Environment reference (set by scheduler)
        self._environment: Optional[Environment] = None

        # Callbacks
        self._on_state_change: Optional[Callable[[AgentState, AgentState], None]] = None
        self._on_action_complete: Optional[Callable[[ActionResult], None]] = None

        # Metrics
        self._action_count = 0
        self._perception_count = 0
        self._decision_count = 0
        self._last_step_time: Optional[datetime] = None

        logger.debug(f"Agent {agent_id} ({agent_type.name}) initialized")

    # -------------------------------------------------------------------------
    # Properties
    # -------------------------------------------------------------------------

    @property
    def base_state(self) -> AgentState:
        """Get the base execution state."""
        return self._base_state

    @base_state.setter
    def base_state(self, value: AgentState) -> None:
        """Set the base state and trigger callback."""
        old_state = self._base_state
        self._base_state = value
        if self._on_state_change and old_state != value:
            self._on_state_change(old_state, value)

    @property
    def state(self) -> T:
        """Get the agent-specific state."""
        return self._specific_state

    @state.setter
    def state(self, value: T) -> None:
        """Set the agent-specific state."""
        self._specific_state = value

    @property
    def environment(self) -> Optional[Environment]:
        """Get the environment reference."""
        return self._environment

    @environment.setter
    def environment(self, value: Environment) -> None:
        """Set the environment reference."""
        self._environment = value

    @property
    def is_active(self) -> bool:
        """Check if agent is active (not suspended or terminated)."""
        return self._base_state not in {AgentState.SUSPENDED, AgentState.TERMINATED}

    # -------------------------------------------------------------------------
    # Belief Management
    # -------------------------------------------------------------------------

    def add_belief(
        self,
        key: str,
        value: Any,
        confidence: float = 1.0,
        source: str = "",
    ) -> None:
        """Add or update a belief."""
        self.beliefs[key] = Belief(
            key=key,
            value=value,
            confidence=confidence,
            source=source,
        )

    def get_belief(self, key: str) -> Optional[Belief]:
        """Get a belief by key."""
        return self.beliefs.get(key)

    def get_belief_value(self, key: str, default: Any = None) -> Any:
        """Get belief value, or default if not found."""
        belief = self.beliefs.get(key)
        return belief.value if belief else default

    def remove_belief(self, key: str) -> None:
        """Remove a belief."""
        self.beliefs.pop(key, None)

    def prune_stale_beliefs(self, max_age_seconds: float) -> int:
        """Remove beliefs older than max_age_seconds. Returns count removed."""
        stale_keys = [
            k for k, v in self.beliefs.items()
            if v.is_stale(max_age_seconds)
        ]
        for key in stale_keys:
            del self.beliefs[key]
        return len(stale_keys)

    # -------------------------------------------------------------------------
    # Goal Management
    # -------------------------------------------------------------------------

    def adopt_goal(self, goal: Goal) -> None:
        """Adopt a new goal."""
        self.goals.append(goal)
        self.goals.sort()  # Sort by priority
        logger.debug(f"Agent {self.agent_id} adopted goal: {goal.name}")

    def drop_goal(self, goal_id: str, reason: str = "") -> None:
        """Drop a goal by ID."""
        for goal in self.goals:
            if goal.id == goal_id:
                goal.is_abandoned = True
                logger.debug(f"Agent {self.agent_id} dropped goal: {goal.name} ({reason})")
                break
        self.goals = [g for g in self.goals if not g.is_abandoned]

    def achieve_goal(self, goal_id: str) -> None:
        """Mark a goal as achieved."""
        for goal in self.goals:
            if goal.id == goal_id:
                goal.is_achieved = True
                logger.debug(f"Agent {self.agent_id} achieved goal: {goal.name}")
                break
        self.goals = [g for g in self.goals if not g.is_achieved]

    @property
    def highest_priority_goal(self) -> Optional[Goal]:
        """Get the highest priority goal."""
        return self.goals[0] if self.goals else None

    # -------------------------------------------------------------------------
    # Message Handling
    # -------------------------------------------------------------------------

    async def send_message(self, message: "AgentMessage") -> None:
        """
        Send a message to another agent via the environment.

        The environment routes messages through the message broker
        to ensure proper delivery and tracking.

        Args:
            message: Message to send
        """
        if self._environment and hasattr(self._environment, 'route_message'):
            await self._environment.route_message(message)
        else:
            logger.warning(
                f"Agent {self.agent_id}: Cannot send message - no environment set"
            )

    async def receive_message(self, message: "AgentMessage") -> None:
        """Receive a message from another agent."""
        await self._message_queue.put(message)

    async def get_pending_messages(self) -> List["AgentMessage"]:
        """Get all pending messages without blocking."""
        messages = []
        while not self._message_queue.empty():
            try:
                msg = self._message_queue.get_nowait()
                messages.append(msg)
            except asyncio.QueueEmpty:
                break
        return messages

    # -------------------------------------------------------------------------
    # Core Agent Methods (Abstract)
    # -------------------------------------------------------------------------

    @abstractmethod
    async def perceive(self) -> Percepts:
        """
        Perceive the environment.

        Gather all relevant information from the environment
        that this agent can sense/receive.

        Returns:
            Percepts collection containing all observations
        """
        pass

    @abstractmethod
    async def deliberate(self, percepts: Percepts) -> Action:
        """
        Decide what action to take.

        Based on current beliefs, goals, and new percepts,
        determine the best action to execute.

        Args:
            percepts: Recent observations from perceive()

        Returns:
            Action to execute
        """
        pass

    @abstractmethod
    async def act(self, action: Action) -> ActionResult:
        """
        Execute an action.

        Perform the chosen action, which may affect the
        environment or other agents.

        Args:
            action: Action to execute

        Returns:
            Result of the action execution
        """
        pass

    # -------------------------------------------------------------------------
    # Agent Execution Cycle
    # -------------------------------------------------------------------------

    async def step(self, dt: float = 0.0) -> ActionResult:
        """
        Execute one agent cycle: perceive → deliberate → act.

        This is the main entry point for the agent scheduler.

        Args:
            dt: Time delta since last step (seconds)

        Returns:
            Result of the action taken
        """
        if not self.is_active:
            return ActionResult(
                action_id="",
                outcome=ActionOutcome.BLOCKED,
                error_message=f"Agent {self.agent_id} is not active",
            )

        try:
            # Phase 1: Perceive
            self.base_state = AgentState.PERCEIVING
            percepts = await self.perceive()
            self._perception_count += 1

            # Update beliefs based on percepts
            await self.update_beliefs(percepts)

            # Phase 2: Deliberate
            self.base_state = AgentState.DELIBERATING
            action = await self.deliberate(percepts)
            self._decision_count += 1

            # Phase 3: Act
            self.base_state = AgentState.ACTING
            result = await self.act(action)
            self._action_count += 1

            # Trigger callback
            if self._on_action_complete:
                self._on_action_complete(result)

            # Return to idle
            self.base_state = AgentState.IDLE
            self._last_step_time = datetime.now(timezone.utc)

            return result

        except Exception as e:
            logger.error(f"Agent {self.agent_id} step failed: {e}")
            self.base_state = AgentState.IDLE
            return ActionResult(
                action_id="",
                outcome=ActionOutcome.FAILURE,
                error_message=str(e),
            )

    async def update_beliefs(self, percepts: Percepts) -> None:
        """
        Update beliefs based on percepts.

        Override this method to implement custom belief revision.
        Default implementation converts percepts directly to beliefs.

        Args:
            percepts: Recent observations
        """
        for percept in percepts.items:
            self.add_belief(
                key=f"{percept.type}:{percept.source}",
                value=percept.data,
                source=percept.source,
            )

    # -------------------------------------------------------------------------
    # Lifecycle
    # -------------------------------------------------------------------------

    def suspend(self) -> None:
        """Suspend agent execution."""
        self.base_state = AgentState.SUSPENDED
        logger.info(f"Agent {self.agent_id} suspended")

    def resume(self) -> None:
        """Resume agent execution."""
        if self.base_state == AgentState.SUSPENDED:
            self.base_state = AgentState.IDLE
            logger.info(f"Agent {self.agent_id} resumed")

    def terminate(self) -> None:
        """Terminate agent."""
        self.base_state = AgentState.TERMINATED
        self.goals.clear()
        self.plans.clear()
        logger.info(f"Agent {self.agent_id} terminated")

    # -------------------------------------------------------------------------
    # Metrics
    # -------------------------------------------------------------------------

    def get_metrics(self) -> Dict[str, Any]:
        """Get agent performance metrics."""
        return {
            "agent_id": self.agent_id,
            "agent_type": self.agent_type.name,
            "base_state": self._base_state.name,
            "specific_state": str(self._specific_state),
            "belief_count": len(self.beliefs),
            "goal_count": len(self.goals),
            "plan_count": len(self.plans),
            "action_count": self._action_count,
            "perception_count": self._perception_count,
            "decision_count": self._decision_count,
            "last_step_time": self._last_step_time.isoformat() if self._last_step_time else None,
        }


# =============================================================================
# Agent Message
# =============================================================================

class MessageType(Enum):
    """Types of inter-agent messages."""

    # General
    INFORM = auto()             # Share information
    REQUEST = auto()            # Request action
    CONFIRM = auto()            # Confirm receipt/action
    REFUSE = auto()             # Refuse request
    QUERY = auto()              # Ask for information

    # ATC specific
    CLEARANCE = auto()          # ATC clearance
    READBACK = auto()           # Pilot readback
    HANDOFF = auto()            # Handoff request/accept

    # Airport specific
    GATE_ASSIGNMENT = auto()    # Gate assignment notification
    DELAY_NOTIFICATION = auto() # Delay propagation
    GROUND_STOP = auto()        # Ground stop order


@dataclass
class AgentMessage:
    """
    Message between agents.

    Supports both point-to-point and broadcast communication.
    """

    id: str = field(default_factory=lambda: str(uuid4()))
    sender_id: str = ""
    receiver_id: str = ""           # Empty for broadcast
    message_type: MessageType = MessageType.INFORM
    content: Dict[str, Any] = field(default_factory=dict)
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    priority: int = 0
    requires_ack: bool = False
    in_reply_to: Optional[str] = None  # Message ID this is replying to

    def create_reply(
        self,
        message_type: MessageType,
        content: Dict[str, Any],
    ) -> "AgentMessage":
        """Create a reply to this message."""
        return AgentMessage(
            sender_id=self.receiver_id,
            receiver_id=self.sender_id,
            message_type=message_type,
            content=content,
            in_reply_to=self.id,
        )
