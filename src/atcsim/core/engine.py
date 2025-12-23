"""
Core simulation engine.

Orchestrates the simulation loop, coordinating time management,
event processing, physics updates, and agent decisions.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Callable, Optional

from atcsim.core.event_bus import EventBus, EventType, SimEvent, EventPriority
from atcsim.core.time_manager import TimeManager, TimeManagerConfig, TimeMode, SimulationTime
from atcsim.core.fuel_thresholds import FuelThresholdStatus
from atcsim.entities.aircraft import Aircraft
from atcsim.entities.airport import Airport
from atcsim.physics.atmosphere import Atmosphere
from atcsim.physics.physics_engine import PhysicsEngine, PhysicsConfig

# MAS imports (optional, graceful fallback if not available)
try:
    from atcsim.agents.scheduler import AgentScheduler, SchedulerConfig
    from atcsim.agents.base import Agent, AgentType
    MAS_AVAILABLE = True
except ImportError:
    MAS_AVAILABLE = False
    AgentScheduler = None
    SchedulerConfig = None
    Agent = None
    AgentType = None

# Agent integration imports (optional)
try:
    from atcsim.agents.integration import (
        SimulationCoordinator,
        AircraftPilot,
        create_simulation,
    )
    from atcsim.agents.human_factors import ExperienceLevel
    AGENT_INTEGRATION_AVAILABLE = True
except ImportError:
    AGENT_INTEGRATION_AVAILABLE = False
    SimulationCoordinator = None
    AircraftPilot = None
    create_simulation = None
    ExperienceLevel = None


logger = logging.getLogger(__name__)


class SimulationState(Enum):
    """Current state of the simulation."""

    INITIALIZED = auto()
    RUNNING = auto()
    PAUSED = auto()
    STOPPED = auto()
    ERROR = auto()


@dataclass
class SimulationConfig:
    """Configuration for the simulation engine."""

    # Time settings
    time_config: TimeManagerConfig = field(default_factory=TimeManagerConfig)

    # Physics settings
    physics_config: PhysicsConfig = field(default_factory=PhysicsConfig)

    # Simulation settings
    physics_updates_per_second: float = 50.0  # Physics update rate
    agent_updates_per_second: float = 1.0  # Agent decision rate

    # Limits
    max_aircraft: int = 100
    max_events_per_tick: int = 1000


@dataclass
class WorldState:
    """
    Current state of the simulation world.

    This is the authoritative state that all components reference.
    """

    # Time
    sim_time: SimulationTime = field(default_factory=SimulationTime.now)

    # Entities
    aircraft: dict[str, Aircraft] = field(default_factory=dict)  # By callsign
    airports: dict[str, Airport] = field(default_factory=dict)  # By ICAO

    # Statistics
    total_flights: int = 0
    active_flights: int = 0
    completed_flights: int = 0

    def add_aircraft(self, aircraft: Aircraft) -> None:
        """Add an aircraft to the world."""
        self.aircraft[aircraft.callsign] = aircraft
        self.total_flights += 1
        self.active_flights += 1

    def remove_aircraft(self, callsign: str) -> Optional[Aircraft]:
        """Remove an aircraft from the world."""
        aircraft = self.aircraft.pop(callsign, None)
        if aircraft:
            self.active_flights -= 1
            self.completed_flights += 1
        return aircraft

    def get_aircraft(self, callsign: str) -> Optional[Aircraft]:
        """Get an aircraft by callsign."""
        return self.aircraft.get(callsign)

    def add_airport(self, airport: Airport) -> None:
        """Add an airport to the world."""
        self.airports[airport.icao] = airport

    def get_airport(self, icao: str) -> Optional[Airport]:
        """Get an airport by ICAO code."""
        return self.airports.get(icao)


class SimulationEngine:
    """
    Core simulation engine.

    Orchestrates all simulation components including:
    - Time management
    - Event processing
    - Physics updates
    - Agent coordination

    Example:
        config = SimulationConfig()
        engine = SimulationEngine(config)

        # Add airport
        engine.add_airport(create_kjfk())

        # Create and add aircraft
        aircraft = Aircraft(callsign="AAL123", aircraft_type="B738")
        engine.add_aircraft(aircraft)

        # Run simulation
        await engine.start()
        await engine.run_for(duration_seconds=3600)  # Run for 1 hour
        await engine.stop()
    """

    def __init__(self, config: Optional[SimulationConfig] = None):
        """
        Initialize the simulation engine.

        Args:
            config: Simulation configuration
        """
        self.config = config or SimulationConfig()

        # Core components
        self.time_manager = TimeManager(self.config.time_config)
        self.event_bus = EventBus()
        self.atmosphere = Atmosphere()
        self.physics = PhysicsEngine(self.atmosphere, self.config.physics_config)

        # World state
        self.world = WorldState()

        # Engine state
        self._state = SimulationState.INITIALIZED
        self._running = False
        self._tick_count = 0
        self._last_agent_update = 0.0
        self._agent_update_interval = 1.0 / self.config.agent_updates_per_second

        # Multi-Agent System scheduler (if available)
        if MAS_AVAILABLE:
            scheduler_config = SchedulerConfig(
                parallel_perception=True,
                parallel_deliberation=True,
                use_multiprocessing=False,  # Use threading by default for lower overhead
            )
            self.agent_scheduler: Optional[AgentScheduler] = AgentScheduler(
                config=scheduler_config,
            )
            logger.info("MAS AgentScheduler initialized")
        else:
            self.agent_scheduler = None
            logger.info("MAS not available, running without agent scheduler")

        # Agent Integration Coordinator (handles pilot behavior, TCAS, proactive requests)
        self._coordinator: Optional["SimulationCoordinator"] = None
        self._enable_proactive_behavior: bool = False
        self._aircraft_pilots: dict[str, "AircraftPilot"] = {}

        # Callbacks
        self._on_tick_callbacks: list[Callable[[float], None]] = []
        self._on_state_change_callbacks: list[Callable[[SimulationState], None]] = []

        # Fuel monitoring state (tracks last status to detect transitions)
        self._aircraft_fuel_status: dict[str, FuelThresholdStatus] = {}

        # Setup event handlers
        self._setup_event_handlers()

    @property
    def state(self) -> SimulationState:
        """Current simulation state."""
        return self._state

    @property
    def sim_time(self) -> SimulationTime:
        """Current simulation time."""
        return self.time_manager.sim_time

    @property
    def tick_count(self) -> int:
        """Number of simulation ticks executed."""
        return self._tick_count

    def _setup_event_handlers(self) -> None:
        """Set up internal event handlers."""

        async def on_sim_event(event: SimEvent) -> None:
            """Handle simulation lifecycle events."""
            if event.event_type == EventType.SIM_START:
                logger.info("Simulation started")
            elif event.event_type == EventType.SIM_STOP:
                logger.info("Simulation stopped")
            elif event.event_type == EventType.SIM_PAUSE:
                logger.info("Simulation paused")
            elif event.event_type == EventType.SIM_RESUME:
                logger.info("Simulation resumed")

        self.event_bus.subscribe(
            [EventType.SIM_START, EventType.SIM_STOP, EventType.SIM_PAUSE, EventType.SIM_RESUME],
            on_sim_event,
        )

    def _set_state(self, new_state: SimulationState) -> None:
        """Update simulation state and notify callbacks."""
        old_state = self._state
        self._state = new_state
        logger.info(f"Simulation state: {old_state.name} -> {new_state.name}")

        for callback in self._on_state_change_callbacks:
            try:
                callback(new_state)
            except Exception as e:
                logger.error(f"Error in state change callback: {e}")

    def add_airport(self, airport: Airport) -> None:
        """Add an airport to the simulation."""
        self.world.add_airport(airport)
        logger.info(f"Added airport: {airport.icao} - {airport.name}")

    def add_aircraft(self, aircraft: Aircraft) -> None:
        """Add an aircraft to the simulation."""
        if len(self.world.aircraft) >= self.config.max_aircraft:
            raise ValueError(f"Maximum aircraft limit ({self.config.max_aircraft}) reached")

        self.world.add_aircraft(aircraft)

        # Create pilot if proactive behavior is enabled
        if self._enable_proactive_behavior:
            self._create_pilot_for_aircraft(aircraft)

        # Schedule flight created event
        self.event_bus.schedule_immediate(
            EventType.FLIGHT_CREATED,
            self.time_manager.sim_time.epoch_seconds,
            source=aircraft.callsign,
            data={"aircraft_type": aircraft.aircraft_type},
        )

        logger.info(f"Added aircraft: {aircraft.callsign} ({aircraft.aircraft_type})")

    def remove_aircraft(self, callsign: str) -> Optional[Aircraft]:
        """Remove an aircraft from the simulation."""
        aircraft = self.world.remove_aircraft(callsign)
        if aircraft:
            # Clean up fuel monitoring state
            self._aircraft_fuel_status.pop(callsign, None)

            # Clean up pilot from coordinator
            if self._coordinator and callsign in self._aircraft_pilots:
                self._coordinator.remove_aircraft(callsign)
                del self._aircraft_pilots[callsign]

            self.event_bus.schedule_immediate(
                EventType.FLIGHT_COMPLETE,
                self.time_manager.sim_time.epoch_seconds,
                source=callsign,
            )
            logger.info(f"Removed aircraft: {callsign}")
        return aircraft

    def get_aircraft(self, callsign: str) -> Optional[Aircraft]:
        """Get an aircraft by callsign."""
        return self.world.get_aircraft(callsign)

    def get_all_aircraft(self) -> list[Aircraft]:
        """Get all aircraft in the simulation."""
        return list(self.world.aircraft.values())

    # -------------------------------------------------------------------------
    # Agent Integration (Proactive Pilot Behavior)
    # -------------------------------------------------------------------------

    def enable_proactive_behavior(
        self,
        seed: Optional[int] = None,
        airport_icao: str = "",
        runways: Optional[list[str]] = None,
    ) -> bool:
        """
        Enable proactive pilot behavior for the simulation.

        When enabled, pilots will automatically generate clearance requests
        based on flight phase transitions (e.g., request takeoff when holding
        short, request climb when below cruise altitude).

        Args:
            seed: Random seed for reproducibility
            airport_icao: Airport ICAO code for sequencing
            runways: List of runways for sequencing

        Returns:
            True if proactive behavior was enabled, False if not available
        """
        if not AGENT_INTEGRATION_AVAILABLE:
            logger.warning("Agent integration not available, cannot enable proactive behavior")
            return False

        # Create the coordinator
        self._coordinator = create_simulation(
            seed=seed,
            airport_icao=airport_icao,
            runways=runways,
            enable_separation=True,
            enable_sequencing=bool(airport_icao and runways),
        )
        self._enable_proactive_behavior = True

        # Create pilots for existing aircraft
        for aircraft in self.world.aircraft.values():
            self._create_pilot_for_aircraft(aircraft)

        logger.info("Proactive pilot behavior enabled")
        return True

    def _create_pilot_for_aircraft(self, aircraft: Aircraft) -> Optional["AircraftPilot"]:
        """
        Create an AircraftPilot for an aircraft and add to coordinator.

        Args:
            aircraft: Aircraft to create pilot for

        Returns:
            AircraftPilot instance or None if not available
        """
        if not AGENT_INTEGRATION_AVAILABLE or not self._coordinator:
            return None

        # Create pilot with proactive behavior enabled
        ac_pilot = AircraftPilot.create(
            aircraft=aircraft,
            experience=ExperienceLevel.STANDARD,
            enable_proactive=True,
        )

        # Add to coordinator
        self._coordinator.add_aircraft(ac_pilot)
        self._aircraft_pilots[aircraft.callsign] = ac_pilot

        logger.debug(f"Created pilot for {aircraft.callsign} with proactive behavior")
        return ac_pilot

    def get_aircraft_pilot(self, callsign: str) -> Optional["AircraftPilot"]:
        """Get the AircraftPilot for a given callsign."""
        return self._aircraft_pilots.get(callsign)

    @property
    def coordinator(self) -> Optional["SimulationCoordinator"]:
        """Get the simulation coordinator (if proactive behavior enabled)."""
        return self._coordinator

    # -------------------------------------------------------------------------
    # Agent Management (MAS)
    # -------------------------------------------------------------------------

    def register_agent(
        self,
        agent: "Agent",
        priority: int = 0,
        group: str = "default",
    ) -> bool:
        """
        Register an agent with the MAS scheduler.

        Args:
            agent: Agent to register (must implement Agent protocol)
            priority: Execution priority (higher = first)
            group: Agent group for batch processing

        Returns:
            True if registration successful, False if MAS not available
        """
        if not MAS_AVAILABLE or self.agent_scheduler is None:
            logger.warning("Cannot register agent: MAS not available")
            return False

        self.agent_scheduler.register_agent(agent, priority=priority, group=group)
        logger.info(f"Registered agent: {agent.agent_id} (type={agent.agent_type.name})")
        return True

    def unregister_agent(self, agent_id: str) -> bool:
        """
        Unregister an agent from the scheduler.

        Args:
            agent_id: ID of agent to unregister

        Returns:
            True if successful
        """
        if not MAS_AVAILABLE or self.agent_scheduler is None:
            return False

        self.agent_scheduler.unregister_agent(agent_id)
        logger.info(f"Unregistered agent: {agent_id}")
        return True

    def get_agent(self, agent_id: str) -> Optional["Agent"]:
        """Get an agent by ID."""
        if not MAS_AVAILABLE or self.agent_scheduler is None:
            return None
        return self.agent_scheduler.get_agent(agent_id)

    def get_agents_by_type(self, agent_type: "AgentType") -> list:
        """Get all agents of a specific type."""
        if not MAS_AVAILABLE or self.agent_scheduler is None:
            return []
        return self.agent_scheduler.get_agents_by_type(agent_type)

    @property
    def agent_count(self) -> int:
        """Get total number of registered agents."""
        if not MAS_AVAILABLE or self.agent_scheduler is None:
            return 0
        return self.agent_scheduler.agent_count

    def get_agent_metrics(self) -> dict:
        """Get metrics from the agent scheduler."""
        if not MAS_AVAILABLE or self.agent_scheduler is None:
            return {"mas_available": False}
        return {
            "mas_available": True,
            **self.agent_scheduler.get_metrics(),
        }

    # -------------------------------------------------------------------------
    # Callbacks
    # -------------------------------------------------------------------------

    def on_tick(self, callback: Callable[[float], None]) -> None:
        """Register a callback to be called each simulation tick."""
        self._on_tick_callbacks.append(callback)

    def on_state_change(self, callback: Callable[[SimulationState], None]) -> None:
        """Register a callback for state changes."""
        self._on_state_change_callbacks.append(callback)

    async def start(self) -> None:
        """Start the simulation."""
        if self._state == SimulationState.RUNNING:
            return

        self._running = True
        self._set_state(SimulationState.RUNNING)
        self.time_manager.start()

        self.event_bus.schedule_immediate(
            EventType.SIM_START,
            self.time_manager.sim_time.epoch_seconds,
            source="engine",
        )

    async def stop(self) -> None:
        """Stop the simulation."""
        self._running = False
        self.time_manager.stop()
        self._set_state(SimulationState.STOPPED)

        self.event_bus.schedule_immediate(
            EventType.SIM_STOP,
            self.time_manager.sim_time.epoch_seconds,
            source="engine",
        )

    def pause(self) -> None:
        """Pause the simulation."""
        if self._state == SimulationState.RUNNING:
            self.time_manager.pause()
            self._set_state(SimulationState.PAUSED)

            self.event_bus.schedule_immediate(
                EventType.SIM_PAUSE,
                self.time_manager.sim_time.epoch_seconds,
                source="engine",
            )

    def resume(self) -> None:
        """Resume the simulation from pause."""
        if self._state == SimulationState.PAUSED:
            self.time_manager.resume()
            self._set_state(SimulationState.RUNNING)

            self.event_bus.schedule_immediate(
                EventType.SIM_RESUME,
                self.time_manager.sim_time.epoch_seconds,
                source="engine",
            )

    def set_time_scale(self, scale: float) -> None:
        """Set the time scale (1.0 = real-time, 10.0 = 10x speed)."""
        self.time_manager.set_time_scale(scale)
        logger.info(f"Time scale set to {scale}x")

    async def _update_agents(self, dt: float) -> None:
        """
        Execute one step for all MAS agents.

        Called at the configured agent_updates_per_second rate.
        Runs agent perception, deliberation, and action phases.

        Args:
            dt: Time delta since last agent update (seconds)
        """
        if not MAS_AVAILABLE or self.agent_scheduler is None:
            return

        if self.agent_scheduler.agent_count == 0:
            return

        try:
            # Execute all agents in parallel
            results = await self.agent_scheduler.step_all_agents(dt)

            # Optionally log significant results
            failures = [r for r in results if not r.is_success]
            if failures:
                logger.warning(f"Agent step: {len(failures)}/{len(results)} failures")

        except Exception as e:
            logger.error(f"Error in agent update: {e}")

    def _update_fuel_systems(self, aircraft: Aircraft, current_time: float) -> None:
        """
        Update fuel management systems for an aircraft.

        Monitors tactical fuel thresholds and generates appropriate events
        when status transitions occur (NORMAL -> JOKER -> BINGO -> EMERGENCY).

        Args:
            aircraft: Aircraft to update
            current_time: Current simulation time in epoch seconds
        """
        # Skip if no tactical fuel monitor
        if aircraft.tactical_fuel_monitor is None:
            return

        # Get current fuel status
        current_status = aircraft.tactical_fuel_monitor.update_fuel(
            aircraft.state.fuel_remaining
        )

        # Get previous status (default to NORMAL for new aircraft)
        previous_status = self._aircraft_fuel_status.get(
            aircraft.callsign, FuelThresholdStatus.NORMAL
        )

        # Check for status transition (only notify on degradation)
        if current_status != previous_status:
            self._aircraft_fuel_status[aircraft.callsign] = current_status

            # Map status to event type and priority
            event_map = {
                FuelThresholdStatus.JOKER: (EventType.FUEL_LOW, EventPriority.NORMAL),
                FuelThresholdStatus.BINGO: (EventType.FUEL_MINIMUM, EventPriority.HIGH),
                FuelThresholdStatus.EMERGENCY: (EventType.FUEL_EMERGENCY, EventPriority.CRITICAL),
            }

            if current_status in event_map:
                event_type, priority = event_map[current_status]
                should_divert, reason = aircraft.tactical_fuel_monitor.should_divert()

                self.event_bus.schedule_immediate(
                    event_type,
                    current_time,
                    source=aircraft.callsign,
                    data={
                        "fuel_remaining_lbs": aircraft.state.fuel_remaining,
                        "status": current_status.name,
                        "should_divert": should_divert,
                        "reason": reason,
                        "bingo_fuel_lbs": aircraft.tactical_fuel_monitor.thresholds.bingo_fuel_lbs,
                        "joker_fuel_lbs": aircraft.tactical_fuel_monitor.thresholds.joker_fuel_lbs,
                    },
                    priority=priority,
                )

                # Log the fuel alert
                if current_status == FuelThresholdStatus.EMERGENCY:
                    logger.warning(
                        f"FUEL EMERGENCY: {aircraft.callsign} - {reason}"
                    )
                elif current_status == FuelThresholdStatus.BINGO:
                    logger.warning(
                        f"MINIMUM FUEL: {aircraft.callsign} - {reason}"
                    )
                else:
                    logger.info(
                        f"Fuel advisory: {aircraft.callsign} at {current_status.name}"
                    )

    async def tick(self) -> float:
        """
        Execute one simulation tick.

        Returns the delta time in simulation seconds.
        """
        if not self._running:
            return 0.0

        # Advance time
        delta_t = await self.time_manager.tick()

        if delta_t <= 0:
            return 0.0

        # Update world time
        self.world.sim_time = self.time_manager.sim_time
        current_time = self.world.sim_time.epoch_seconds

        # Process discrete events
        events_processed = await self.event_bus.process_until(current_time)

        # Update physics for all aircraft
        for aircraft in self.world.aircraft.values():
            self.physics.update(aircraft, delta_t)

        # Update fuel monitoring systems for all aircraft
        for aircraft in self.world.aircraft.values():
            self._update_fuel_systems(aircraft, current_time)

        # Update MAS agents (at configured interval)
        self._last_agent_update += delta_t
        if self._last_agent_update >= self._agent_update_interval:
            await self._update_agents(self._last_agent_update)
            self._last_agent_update = 0.0

        # Update agent integration coordinator (proactive behavior, TCAS, etc.)
        if self._coordinator:
            try:
                coordinator_events = self._coordinator.step(delta_t)
                # Log proactive requests for visibility
                for event in coordinator_events:
                    if event.get("type") == "proactive_request":
                        logger.info(
                            f"Proactive request: {event['callsign']} - "
                            f"{event['request_type']}"
                        )
            except Exception as e:
                logger.error(f"Error in coordinator step: {e}")

        # Schedule tick event
        self.event_bus.schedule_immediate(
            EventType.SIM_TICK,
            current_time,
            source="engine",
            data={"delta_t": delta_t, "tick": self._tick_count},
            priority=EventPriority.BACKGROUND,
        )

        # Notify tick callbacks
        for callback in self._on_tick_callbacks:
            try:
                callback(delta_t)
            except Exception as e:
                logger.error(f"Error in tick callback: {e}")

        self._tick_count += 1

        return delta_t

    async def run(self) -> None:
        """
        Run the simulation loop indefinitely.

        Use stop() to terminate.
        """
        await self.start()

        while self._running:
            await self.tick()

    async def run_for(self, duration_seconds: float) -> None:
        """
        Run the simulation for a specified duration.

        Args:
            duration_seconds: Duration in simulation seconds
        """
        await self.start()

        start_time = self.time_manager.sim_time.epoch_seconds
        end_time = start_time + duration_seconds

        while self._running and self.time_manager.sim_time.epoch_seconds < end_time:
            await self.tick()

        await self.stop()

    async def run_until(self, target_time: SimulationTime) -> None:
        """
        Run the simulation until a specific time.

        Args:
            target_time: Target simulation time
        """
        await self.start()

        while self._running and self.time_manager.sim_time.epoch_seconds < target_time.epoch_seconds:
            await self.tick()

        await self.stop()

    def get_statistics(self) -> dict:
        """Get simulation statistics."""
        return {
            "state": self._state.name,
            "sim_time": self.time_manager.format_time(),
            "time_scale": self.time_manager.time_scale,
            "tick_count": self._tick_count,
            "events_processed": self.event_bus.processed_count,
            "events_pending": self.event_bus.pending_count,
            "total_flights": self.world.total_flights,
            "active_flights": self.world.active_flights,
            "completed_flights": self.world.completed_flights,
            "airports": len(self.world.airports),
        }

    def __repr__(self) -> str:
        return (
            f"SimulationEngine(state={self._state.name}, "
            f"time={self.time_manager.format_time(False)}, "
            f"aircraft={len(self.world.aircraft)})"
        )
