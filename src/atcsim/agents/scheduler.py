"""
Agent Scheduler with Parallel Execution.

Manages the execution of all agents in the simulation with support
for parallel processing using multiprocessing for CPU-bound decisions
and asyncio for I/O-bound operations.

Architecture:
    AgentScheduler
    ├── register_agent()     - Add agent to scheduler
    ├── step_all_agents()    - Execute all agents (parallel)
    └── process_messages()   - Route inter-agent messages

Execution Strategy:
    Phase 1: Perceive    - Fully parallel (read-only)
    Phase 2: Deliberate  - Parallel (pure computation)
    Phase 3: Act         - Synchronized (state modifications)

TLA+ Correspondence:
    specs/tla/AgentProtocol.tla - AgentSafety, NoDeadlock invariants
"""

from __future__ import annotations

import asyncio
import logging
import multiprocessing as mp
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum, auto
from typing import Any, Callable, Dict, List, Optional, Set, Tuple, Type
from uuid import uuid4

from atcsim.agents.base import (
    Agent,
    AgentState,
    AgentType,
    AgentMessage,
    MessageType,
    Action,
    ActionResult,
    ActionOutcome,
    Percepts,
    Environment,
)

# Avoid circular import - SimulationEnvironment imported at runtime if needed
_SimulationEnvironment = None


logger = logging.getLogger(__name__)


# =============================================================================
# Scheduler Configuration
# =============================================================================

@dataclass
class SchedulerConfig:
    """Configuration for the agent scheduler."""

    # Parallelism
    max_workers: Optional[int] = None  # None = CPU count
    use_multiprocessing: bool = True   # False = use threading
    parallel_perception: bool = True
    parallel_deliberation: bool = True

    # Timeouts (seconds)
    perception_timeout: float = 1.0
    deliberation_timeout: float = 2.0
    action_timeout: float = 1.0

    # Scheduling
    execution_order: str = "priority"  # "priority", "round_robin", "random"
    max_iterations_per_step: int = 1000

    # Safety
    deadlock_detection: bool = True
    deadlock_timeout: float = 10.0


class SchedulerState(Enum):
    """Scheduler execution state."""

    IDLE = auto()
    RUNNING = auto()
    PAUSED = auto()
    STOPPED = auto()


class ExecutionPhase(Enum):
    """Current execution phase."""

    PERCEPTION = auto()
    DELIBERATION = auto()
    ACTION = auto()
    MESSAGE_ROUTING = auto()


# =============================================================================
# Agent Registry
# =============================================================================

@dataclass
class RegisteredAgent:
    """Metadata for a registered agent."""

    agent: Agent
    priority: int = 0           # Execution priority
    group: str = "default"      # Agent group for batch processing
    enabled: bool = True
    step_count: int = 0
    total_step_time_ms: float = 0.0
    last_result: Optional[ActionResult] = None


# =============================================================================
# Message Broker
# =============================================================================

class MessageBroker:
    """
    Central message broker for inter-agent communication.

    Features:
    - Async message delivery
    - Priority queues per agent
    - Broadcast support
    - Message acknowledgment
    """

    def __init__(self):
        self._agent_queues: Dict[str, asyncio.Queue[AgentMessage]] = {}
        self._pending_acks: Dict[str, AgentMessage] = {}
        self._message_count = 0
        self._delivered_count = 0

    def register_agent(self, agent_id: str) -> None:
        """Register an agent for message delivery."""
        if agent_id not in self._agent_queues:
            self._agent_queues[agent_id] = asyncio.Queue()

    def unregister_agent(self, agent_id: str) -> None:
        """Unregister an agent."""
        self._agent_queues.pop(agent_id, None)

    async def send(self, message: AgentMessage) -> bool:
        """
        Send a message to a specific agent.

        Args:
            message: Message to send

        Returns:
            True if message was queued successfully
        """
        if message.receiver_id not in self._agent_queues:
            logger.warning(f"Unknown receiver: {message.receiver_id}")
            return False

        await self._agent_queues[message.receiver_id].put(message)
        self._message_count += 1

        if message.requires_ack:
            self._pending_acks[message.id] = message

        logger.debug(f"Message {message.id} queued for {message.receiver_id}")
        return True

    async def broadcast(
        self,
        sender_id: str,
        message_type: MessageType,
        content: Dict[str, Any],
        target_type: Optional[AgentType] = None,
        agent_filter: Optional[Callable[[str], bool]] = None,
    ) -> int:
        """
        Broadcast a message to multiple agents.

        Args:
            sender_id: Sending agent ID
            message_type: Type of message
            content: Message content
            target_type: Only send to agents of this type (optional)
            agent_filter: Custom filter function (optional)

        Returns:
            Number of agents message was sent to
        """
        sent_count = 0
        for agent_id in self._agent_queues:
            if agent_id == sender_id:
                continue

            if agent_filter and not agent_filter(agent_id):
                continue

            message = AgentMessage(
                sender_id=sender_id,
                receiver_id=agent_id,
                message_type=message_type,
                content=content,
            )
            await self._agent_queues[agent_id].put(message)
            sent_count += 1

        self._message_count += sent_count
        return sent_count

    async def deliver_to_agent(self, agent: Agent) -> List[AgentMessage]:
        """
        Deliver all pending messages to an agent.

        Args:
            agent: Target agent

        Returns:
            List of delivered messages
        """
        messages = []
        queue = self._agent_queues.get(agent.agent_id)
        if not queue:
            return messages

        while not queue.empty():
            try:
                msg = queue.get_nowait()
                await agent.receive_message(msg)
                messages.append(msg)
                self._delivered_count += 1
            except asyncio.QueueEmpty:
                break

        return messages

    def acknowledge(self, message_id: str) -> None:
        """Acknowledge receipt of a message."""
        self._pending_acks.pop(message_id, None)

    def get_metrics(self) -> Dict[str, Any]:
        """Get broker metrics."""
        return {
            "registered_agents": len(self._agent_queues),
            "messages_sent": self._message_count,
            "messages_delivered": self._delivered_count,
            "pending_acks": len(self._pending_acks),
        }


# =============================================================================
# Agent Scheduler
# =============================================================================

class AgentScheduler:
    """
    Parallel agent execution scheduler.

    Manages agent registration, execution, and inter-agent communication.
    Supports parallel execution of agent perception and deliberation phases.

    Usage:
        scheduler = AgentScheduler()
        scheduler.register_agent(pilot_agent)
        scheduler.register_agent(controller_agent)
        scheduler.register_agent(airport_agent)

        # In simulation loop:
        results = await scheduler.step_all_agents(dt)
    """

    def __init__(
        self,
        config: Optional[SchedulerConfig] = None,
        environment: Optional[Environment] = None,
    ):
        """
        Initialize the scheduler.

        Args:
            config: Scheduler configuration
            environment: Environment interface for agents (auto-created if not provided)
        """
        self.config = config or SchedulerConfig()

        # Create default SimulationEnvironment if not provided
        if environment is None:
            global _SimulationEnvironment
            if _SimulationEnvironment is None:
                from atcsim.agents.environment import SimulationEnvironment
                _SimulationEnvironment = SimulationEnvironment
            environment = _SimulationEnvironment()

        self.environment = environment

        # Agent registry
        self._agents: Dict[str, RegisteredAgent] = {}
        self._agent_groups: Dict[str, Set[str]] = {"default": set()}

        # Message broker
        self._message_broker = MessageBroker()

        # State
        self._state = SchedulerState.IDLE
        self._current_phase = ExecutionPhase.PERCEPTION
        self._step_count = 0

        # Executors (lazy initialization)
        self._executor: Optional[ProcessPoolExecutor | ThreadPoolExecutor] = None

        # Metrics
        self._total_step_time_ms = 0.0
        self._phase_times: Dict[ExecutionPhase, float] = {
            phase: 0.0 for phase in ExecutionPhase
        }

        # Synchronization
        self._barrier: Optional[asyncio.Barrier] = None
        self._lock = asyncio.Lock()

        # Wire environment to scheduler for message routing
        if hasattr(self.environment, 'set_scheduler'):
            self.environment.set_scheduler(self)

    # -------------------------------------------------------------------------
    # Agent Registration
    # -------------------------------------------------------------------------

    def register_agent(
        self,
        agent: Agent,
        priority: int = 0,
        group: str = "default",
    ) -> None:
        """
        Register an agent with the scheduler.

        Args:
            agent: Agent to register
            priority: Execution priority (higher = first)
            group: Agent group for batch processing
        """
        if agent.agent_id in self._agents:
            logger.warning(f"Agent {agent.agent_id} already registered")
            return

        # Set environment reference
        if self.environment:
            agent.environment = self.environment

        # Register in agent registry
        self._agents[agent.agent_id] = RegisteredAgent(
            agent=agent,
            priority=priority,
            group=group,
        )

        # Add to group
        if group not in self._agent_groups:
            self._agent_groups[group] = set()
        self._agent_groups[group].add(agent.agent_id)

        # Register with message broker
        self._message_broker.register_agent(agent.agent_id)

        # Register with environment for percept targeting
        if hasattr(self.environment, 'register_agent'):
            self.environment.register_agent(
                agent_id=agent.agent_id,
                agent_type=agent.agent_type,
            )

        logger.info(f"Registered agent {agent.agent_id} (priority={priority}, group={group})")

    def unregister_agent(self, agent_id: str) -> None:
        """Unregister an agent."""
        if agent_id not in self._agents:
            return

        reg = self._agents.pop(agent_id)
        self._agent_groups[reg.group].discard(agent_id)
        self._message_broker.unregister_agent(agent_id)

        logger.info(f"Unregistered agent {agent_id}")

    def get_agent(self, agent_id: str) -> Optional[Agent]:
        """Get an agent by ID."""
        reg = self._agents.get(agent_id)
        return reg.agent if reg else None

    def get_agents_by_type(self, agent_type: AgentType) -> List[Agent]:
        """Get all agents of a specific type."""
        return [
            reg.agent for reg in self._agents.values()
            if reg.agent.agent_type == agent_type
        ]

    def get_agents_in_group(self, group: str) -> List[Agent]:
        """Get all agents in a group."""
        agent_ids = self._agent_groups.get(group, set())
        return [self._agents[aid].agent for aid in agent_ids if aid in self._agents]

    @property
    def agent_count(self) -> int:
        """Get total number of registered agents."""
        return len(self._agents)

    # -------------------------------------------------------------------------
    # Execution Control
    # -------------------------------------------------------------------------

    async def start(self) -> None:
        """Start the scheduler."""
        if self._state == SchedulerState.RUNNING:
            return

        # Initialize executor
        if self.config.use_multiprocessing:
            self._executor = ProcessPoolExecutor(max_workers=self.config.max_workers)
        else:
            self._executor = ThreadPoolExecutor(max_workers=self.config.max_workers)

        self._state = SchedulerState.RUNNING
        logger.info(f"AgentScheduler started with {self.agent_count} agents")

    async def stop(self) -> None:
        """Stop the scheduler."""
        self._state = SchedulerState.STOPPED

        if self._executor:
            self._executor.shutdown(wait=True)
            self._executor = None

        logger.info("AgentScheduler stopped")

    def pause(self) -> None:
        """Pause execution."""
        if self._state == SchedulerState.RUNNING:
            self._state = SchedulerState.PAUSED
            logger.info("AgentScheduler paused")

    def resume(self) -> None:
        """Resume execution."""
        if self._state == SchedulerState.PAUSED:
            self._state = SchedulerState.RUNNING
            logger.info("AgentScheduler resumed")

    # -------------------------------------------------------------------------
    # Main Execution Loop
    # -------------------------------------------------------------------------

    async def step_all_agents(self, dt: float = 0.0) -> List[ActionResult]:
        """
        Execute one step for all agents.

        This is the main entry point called by the simulation engine.
        Executes all agents with the following strategy:
        1. Perception phase (parallel)
        2. Deliberation phase (parallel)
        3. Action phase (synchronized)
        4. Message routing

        Args:
            dt: Time delta since last step (seconds)

        Returns:
            List of action results from all agents
        """
        if self._state != SchedulerState.RUNNING:
            if self._state == SchedulerState.IDLE:
                await self.start()
            else:
                return []

        start_time = datetime.now(timezone.utc)
        results: List[ActionResult] = []

        async with self._lock:
            try:
                # Get active agents sorted by priority
                active_agents = self._get_execution_order()

                if not active_agents:
                    return results

                # Deliver pending messages to agents
                self._current_phase = ExecutionPhase.MESSAGE_ROUTING
                await self._deliver_messages(active_agents)

                if self.config.parallel_perception and self.config.parallel_deliberation:
                    # Full parallel execution
                    results = await self._execute_parallel_full(active_agents, dt)
                elif self.config.parallel_perception:
                    # Only perception parallel
                    results = await self._execute_parallel_perception(active_agents, dt)
                else:
                    # Sequential execution
                    results = await self._execute_sequential(active_agents, dt)

                # Update metrics
                self._step_count += 1

            except Exception as e:
                logger.error(f"AgentScheduler step failed: {e}")
                raise

        elapsed_ms = (datetime.now(timezone.utc) - start_time).total_seconds() * 1000
        self._total_step_time_ms += elapsed_ms

        return results

    def _get_execution_order(self) -> List[RegisteredAgent]:
        """Get agents in execution order based on config."""
        active = [
            reg for reg in self._agents.values()
            if reg.enabled and reg.agent.is_active
        ]

        if self.config.execution_order == "priority":
            return sorted(active, key=lambda r: -r.priority)
        elif self.config.execution_order == "round_robin":
            # Simple round-robin by step count
            return sorted(active, key=lambda r: r.step_count)
        else:
            # Random (for testing)
            import random
            random.shuffle(active)
            return active

    async def _deliver_messages(self, agents: List[RegisteredAgent]) -> None:
        """Deliver pending messages to all agents."""
        phase_start = datetime.now(timezone.utc)

        for reg in agents:
            await self._message_broker.deliver_to_agent(reg.agent)

        elapsed = (datetime.now(timezone.utc) - phase_start).total_seconds() * 1000
        self._phase_times[ExecutionPhase.MESSAGE_ROUTING] += elapsed

    # -------------------------------------------------------------------------
    # Parallel Execution Strategies
    # -------------------------------------------------------------------------

    async def _execute_parallel_full(
        self,
        agents: List[RegisteredAgent],
        dt: float,
    ) -> List[ActionResult]:
        """
        Execute with full parallelism for perception and deliberation.

        Phase 1 (Parallel): All agents perceive
        Phase 2 (Parallel): All agents deliberate
        Phase 3 (Sequential): All agents act (to ensure consistency)
        """
        results: List[ActionResult] = []

        # Phase 1: Parallel perception
        self._current_phase = ExecutionPhase.PERCEPTION
        phase_start = datetime.now(timezone.utc)

        percepts_list: List[Percepts] = await asyncio.gather(*[
            asyncio.wait_for(
                reg.agent.perceive(),
                timeout=self.config.perception_timeout,
            )
            for reg in agents
        ], return_exceptions=True)

        # Handle perception errors
        valid_percepts: List[Tuple[RegisteredAgent, Percepts]] = []
        for reg, percepts in zip(agents, percepts_list):
            if isinstance(percepts, Exception):
                logger.error(f"Agent {reg.agent.agent_id} perception failed: {percepts}")
                percepts = Percepts()  # Empty percepts on error
            valid_percepts.append((reg, percepts))

        elapsed = (datetime.now(timezone.utc) - phase_start).total_seconds() * 1000
        self._phase_times[ExecutionPhase.PERCEPTION] += elapsed

        # Update beliefs from percepts
        for reg, percepts in valid_percepts:
            await reg.agent.update_beliefs(percepts)

        # Phase 2: Parallel deliberation
        self._current_phase = ExecutionPhase.DELIBERATION
        phase_start = datetime.now(timezone.utc)

        actions_list: List[Action] = await asyncio.gather(*[
            asyncio.wait_for(
                reg.agent.deliberate(percepts),
                timeout=self.config.deliberation_timeout,
            )
            for reg, percepts in valid_percepts
        ], return_exceptions=True)

        # Handle deliberation errors
        valid_actions: List[Tuple[RegisteredAgent, Action]] = []
        for (reg, percepts), action in zip(valid_percepts, actions_list):
            if isinstance(action, Exception):
                logger.error(f"Agent {reg.agent.agent_id} deliberation failed: {action}")
                action = Action()  # NO_OP on error
            valid_actions.append((reg, action))

        elapsed = (datetime.now(timezone.utc) - phase_start).total_seconds() * 1000
        self._phase_times[ExecutionPhase.DELIBERATION] += elapsed

        # Phase 3: Sequential action (for consistency)
        self._current_phase = ExecutionPhase.ACTION
        phase_start = datetime.now(timezone.utc)

        for reg, action in valid_actions:
            try:
                result = await asyncio.wait_for(
                    reg.agent.act(action),
                    timeout=self.config.action_timeout,
                )
                results.append(result)
                reg.last_result = result
                reg.step_count += 1

                # Route any outgoing messages
                if action.target_agent:
                    message = AgentMessage(
                        sender_id=reg.agent.agent_id,
                        receiver_id=action.target_agent,
                        message_type=MessageType.INFORM,
                        content=action.parameters,
                    )
                    await self._message_broker.send(message)

            except asyncio.TimeoutError:
                logger.error(f"Agent {reg.agent.agent_id} action timed out")
                results.append(ActionResult(
                    action_id=action.id,
                    outcome=ActionOutcome.TIMEOUT,
                    error_message="Action timed out",
                ))
            except Exception as e:
                logger.error(f"Agent {reg.agent.agent_id} action failed: {e}")
                results.append(ActionResult(
                    action_id=action.id,
                    outcome=ActionOutcome.FAILURE,
                    error_message=str(e),
                ))

        elapsed = (datetime.now(timezone.utc) - phase_start).total_seconds() * 1000
        self._phase_times[ExecutionPhase.ACTION] += elapsed

        return results

    async def _execute_parallel_perception(
        self,
        agents: List[RegisteredAgent],
        dt: float,
    ) -> List[ActionResult]:
        """
        Execute with only perception parallelized.
        Deliberation and action are sequential per agent.
        """
        results: List[ActionResult] = []

        # Phase 1: Parallel perception
        self._current_phase = ExecutionPhase.PERCEPTION
        phase_start = datetime.now(timezone.utc)

        percepts_list: List[Percepts] = await asyncio.gather(*[
            asyncio.wait_for(
                reg.agent.perceive(),
                timeout=self.config.perception_timeout,
            )
            for reg in agents
        ], return_exceptions=True)

        elapsed = (datetime.now(timezone.utc) - phase_start).total_seconds() * 1000
        self._phase_times[ExecutionPhase.PERCEPTION] += elapsed

        # Phases 2-3: Sequential deliberation and action per agent
        for reg, percepts in zip(agents, percepts_list):
            if isinstance(percepts, Exception):
                logger.error(f"Agent {reg.agent.agent_id} perception failed: {percepts}")
                percepts = Percepts()

            try:
                await reg.agent.update_beliefs(percepts)

                # Deliberate
                self._current_phase = ExecutionPhase.DELIBERATION
                action = await asyncio.wait_for(
                    reg.agent.deliberate(percepts),
                    timeout=self.config.deliberation_timeout,
                )

                # Act
                self._current_phase = ExecutionPhase.ACTION
                result = await asyncio.wait_for(
                    reg.agent.act(action),
                    timeout=self.config.action_timeout,
                )

                results.append(result)
                reg.last_result = result
                reg.step_count += 1

            except Exception as e:
                logger.error(f"Agent {reg.agent.agent_id} step failed: {e}")
                results.append(ActionResult(
                    action_id="",
                    outcome=ActionOutcome.FAILURE,
                    error_message=str(e),
                ))

        return results

    async def _execute_sequential(
        self,
        agents: List[RegisteredAgent],
        dt: float,
    ) -> List[ActionResult]:
        """Execute all agents sequentially (no parallelism)."""
        results: List[ActionResult] = []

        for reg in agents:
            try:
                result = await reg.agent.step(dt)
                results.append(result)
                reg.last_result = result
                reg.step_count += 1
            except Exception as e:
                logger.error(f"Agent {reg.agent.agent_id} step failed: {e}")
                results.append(ActionResult(
                    action_id="",
                    outcome=ActionOutcome.FAILURE,
                    error_message=str(e),
                ))

        return results

    # -------------------------------------------------------------------------
    # Message Routing
    # -------------------------------------------------------------------------

    async def send_message(self, message: AgentMessage) -> bool:
        """Send a message through the broker."""
        return await self._message_broker.send(message)

    async def broadcast_message(
        self,
        sender_id: str,
        message_type: MessageType,
        content: Dict[str, Any],
        target_type: Optional[AgentType] = None,
    ) -> int:
        """Broadcast a message to agents."""
        def type_filter(agent_id: str) -> bool:
            if target_type is None:
                return True
            reg = self._agents.get(agent_id)
            return reg and reg.agent.agent_type == target_type

        return await self._message_broker.broadcast(
            sender_id=sender_id,
            message_type=message_type,
            content=content,
            agent_filter=type_filter,
        )

    # -------------------------------------------------------------------------
    # Metrics and Debugging
    # -------------------------------------------------------------------------

    def get_metrics(self) -> Dict[str, Any]:
        """Get scheduler metrics."""
        return {
            "state": self._state.name,
            "agent_count": self.agent_count,
            "step_count": self._step_count,
            "total_step_time_ms": self._total_step_time_ms,
            "avg_step_time_ms": (
                self._total_step_time_ms / self._step_count
                if self._step_count > 0 else 0
            ),
            "phase_times_ms": {
                phase.name: time_ms
                for phase, time_ms in self._phase_times.items()
            },
            "message_broker": self._message_broker.get_metrics(),
            "agents": {
                agent_id: {
                    "type": reg.agent.agent_type.name,
                    "state": reg.agent.base_state.name,
                    "priority": reg.priority,
                    "group": reg.group,
                    "step_count": reg.step_count,
                    "enabled": reg.enabled,
                }
                for agent_id, reg in self._agents.items()
            },
        }

    def get_agent_metrics(self, agent_id: str) -> Optional[Dict[str, Any]]:
        """Get metrics for a specific agent."""
        reg = self._agents.get(agent_id)
        if not reg:
            return None
        return reg.agent.get_metrics()


# =============================================================================
# Convenience Functions
# =============================================================================

def create_scheduler(
    config: Optional[SchedulerConfig] = None,
    environment: Optional[Environment] = None,
) -> AgentScheduler:
    """Create an agent scheduler with default configuration."""
    return AgentScheduler(config=config, environment=environment)


def create_parallel_scheduler(
    max_workers: Optional[int] = None,
    environment: Optional[Environment] = None,
) -> AgentScheduler:
    """Create a scheduler optimized for parallel execution."""
    config = SchedulerConfig(
        max_workers=max_workers,
        use_multiprocessing=True,
        parallel_perception=True,
        parallel_deliberation=True,
    )
    return AgentScheduler(config=config, environment=environment)


def create_sequential_scheduler(
    environment: Optional[Environment] = None,
) -> AgentScheduler:
    """Create a scheduler with sequential execution (for debugging)."""
    config = SchedulerConfig(
        use_multiprocessing=False,
        parallel_perception=False,
        parallel_deliberation=False,
    )
    return AgentScheduler(config=config, environment=environment)
