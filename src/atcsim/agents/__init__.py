"""
Agent behavior modeling with probabilistic human factors.

Multi-Agent System (MAS) architecture for air traffic simulation:
- Agent base class with BDI (Beliefs-Desires-Intentions) architecture
- AgentScheduler for parallel agent execution
- AirportAgent for autonomous airport resource management
- PilotAgent for flight decision-making
- ControllerAgent for ATC controller behavior
"""

from atcsim.agents.base import (
    # Core classes
    Agent,
    AgentState,
    AgentType,
    AgentMessage,
    MessageType,
    # BDI components
    Belief,
    Goal,
    Plan,
    # Percepts and actions
    Percept,
    Percepts,
    Action,
    ActionType,
    ActionResult,
    ActionOutcome,
    # Environment interface
    Environment,
)
from atcsim.agents.environment import (
    # Concrete environment
    SimulationEnvironment,
    PerceptType,
    create_simulation_environment,
)
from atcsim.agents.scheduler import (
    AgentScheduler,
    SchedulerConfig,
    SchedulerState,
    MessageBroker,
    create_scheduler,
    create_parallel_scheduler,
    create_sequential_scheduler,
)
from atcsim.agents.messaging import (
    # Content types
    ClearanceContent,
    ReadbackContent,
    HandoffContent,
    DelayNotificationContent,
    GateAssignmentContent,
    # Utilities
    MessageBuilder,
    MessagePattern,
    Conversation,
    ConversationTracker,
    MessageFilter,
    # Factory functions
    create_clearance_message,
    create_readback_message,
    create_handoff_message,
    create_delay_notification,
    create_gate_assignment_message,
)
from atcsim.agents.airport import (
    AirportAgent,
    AirportState,
    FlowControlAction,
    GateStatus,
    RunwayStatus,
    GateAllocation,
    RunwayConfiguration,
    FlightInfo,
    CapacityState,
    create_airport_agent,
)
from atcsim.agents.human_factors import (
    # Enums
    ExperienceLevel,
    FatigueLevel,
    WorkloadState,
    # Pilot constants
    PilotResponseTime,
    PilotComplianceRates,
    PilotErrorRates,
    # Controller constants
    ControllerResponseTime,
    ControllerErrorRates,
    ControllerDecisionFactors,
    # Modifiers
    FatigueModifiers,
    ExperienceModifiers,
    WorkloadModifiers,
    # Situational factors
    CommunicationFactors,
    SituationalAwareness,
    # Utility functions
    get_adjusted_probability,
    get_adjusted_response_time,
    get_adjusted_error_rate,
)
from atcsim.agents.pilot import (
    # Enums
    PilotState,
    PilotDecision,
    # Data classes
    PilotAction,
    ReadbackResult,
    TCASResponse,
    # Agent
    PilotAgent,
    create_pilot,
    create_pilot_with_llm,
)
from atcsim.agents.controller import (
    # Enums
    ControllerState,
    RequestPriority,
    RequestDecision,
    # Data classes
    PilotRequest,
    ControllerAction,
    # Agent
    ControllerAgent,
    create_controller,
    create_controller_with_llm,
)
from atcsim.agents.integration import (
    AircraftPilot,
    FacilityController,
    SimulationCoordinator,
    create_simulation,
)
from atcsim.agents.crew_scheduling import (
    # Enums
    CrewStatus,
    RestFacilityClass,
    FatigueRiskLevel,
    # Data classes
    CrewBase,
    CrewDutyState,
    LegalityCheckResult,
    # Scheduler
    CrewScheduler,
    # Factory functions
    create_crew_member,
    create_crew_base,
    create_scheduler as create_crew_scheduler,
    # Utilities
    calculate_required_rest,
    validate_crew_pairing,
    # FDP helpers
    get_max_fdp_minutes,
    get_augmented_extension_minutes,
)
from atcsim.agents.aircraft_scheduler import (
    # Enums
    AircraftAvailability,
    MaintenanceType,
    # Data classes
    AircraftFleet,
    FlightLeg,
    Rotation,
    AssignmentResult,
    SwapRequest,
    # Scheduler
    AircraftScheduler,
    # Factory functions
    create_aircraft,
    create_flight_leg,
    create_aircraft_scheduler,
)
from atcsim.agents.proactive_behavior import (
    # Enums
    RequestType,
    # Data classes
    PendingRequest,
    ProactiveBehaviorConfig,
    # Manager
    ProactivePilotManager,
    # Factory functions
    create_pilot_request_from_pending,
)

__all__ = [
    # MAS Base Classes
    "Agent",
    "AgentState",
    "AgentType",
    "AgentMessage",
    "MessageType",
    # BDI Components
    "Belief",
    "Goal",
    "Plan",
    # Percepts and Actions
    "Percept",
    "Percepts",
    "Action",
    "ActionType",
    "ActionResult",
    "ActionOutcome",
    # Environment
    "Environment",
    "SimulationEnvironment",
    "PerceptType",
    "create_simulation_environment",
    # Scheduler
    "AgentScheduler",
    "SchedulerConfig",
    "SchedulerState",
    "MessageBroker",
    "create_scheduler",
    "create_parallel_scheduler",
    "create_sequential_scheduler",
    # Messaging
    "ClearanceContent",
    "ReadbackContent",
    "HandoffContent",
    "DelayNotificationContent",
    "GateAssignmentContent",
    "MessageBuilder",
    "MessagePattern",
    "Conversation",
    "ConversationTracker",
    "MessageFilter",
    "create_clearance_message",
    "create_readback_message",
    "create_handoff_message",
    "create_delay_notification",
    "create_gate_assignment_message",
    # Airport Agent
    "AirportAgent",
    "AirportState",
    "FlowControlAction",
    "GateStatus",
    "RunwayStatus",
    "GateAllocation",
    "RunwayConfiguration",
    "FlightInfo",
    "CapacityState",
    "create_airport_agent",
    # Human Factors - Enums
    "ExperienceLevel",
    "FatigueLevel",
    "WorkloadState",
    # Human Factors - Pilot Constants
    "PilotResponseTime",
    "PilotComplianceRates",
    "PilotErrorRates",
    # Human Factors - Controller Constants
    "ControllerResponseTime",
    "ControllerErrorRates",
    "ControllerDecisionFactors",
    # Human Factors - Modifiers
    "FatigueModifiers",
    "ExperienceModifiers",
    "WorkloadModifiers",
    # Human Factors - Situational
    "CommunicationFactors",
    "SituationalAwareness",
    # Human Factors - Functions
    "get_adjusted_probability",
    "get_adjusted_response_time",
    "get_adjusted_error_rate",
    # Pilot Agent - Enums
    "PilotState",
    "PilotDecision",
    # Pilot Agent - Data Classes
    "PilotAction",
    "ReadbackResult",
    "TCASResponse",
    # Pilot Agent - Agent
    "PilotAgent",
    "create_pilot",
    "create_pilot_with_llm",
    # Controller Agent - Enums
    "ControllerState",
    "RequestPriority",
    "RequestDecision",
    # Controller Agent - Data Classes
    "PilotRequest",
    "ControllerAction",
    # Controller Agent - Agent
    "ControllerAgent",
    "create_controller",
    "create_controller_with_llm",
    # Integration
    "AircraftPilot",
    "FacilityController",
    "SimulationCoordinator",
    "create_simulation",
    # Crew Scheduling - Enums
    "CrewStatus",
    "RestFacilityClass",
    "FatigueRiskLevel",
    # Crew Scheduling - Data Classes
    "CrewBase",
    "CrewDutyState",
    "LegalityCheckResult",
    # Crew Scheduling - Scheduler
    "CrewScheduler",
    # Crew Scheduling - Factory Functions
    "create_crew_member",
    "create_crew_base",
    "create_crew_scheduler",
    # Crew Scheduling - Utilities
    "calculate_required_rest",
    "validate_crew_pairing",
    "get_max_fdp_minutes",
    "get_augmented_extension_minutes",
    # Aircraft Scheduler - Enums
    "AircraftAvailability",
    "MaintenanceType",
    # Aircraft Scheduler - Data Classes
    "AircraftFleet",
    "FlightLeg",
    "Rotation",
    "AssignmentResult",
    "SwapRequest",
    # Aircraft Scheduler - Scheduler
    "AircraftScheduler",
    # Aircraft Scheduler - Factory Functions
    "create_aircraft",
    "create_flight_leg",
    "create_aircraft_scheduler",
    # Proactive Behavior - Enums
    "RequestType",
    # Proactive Behavior - Data Classes
    "PendingRequest",
    "ProactiveBehaviorConfig",
    # Proactive Behavior - Manager
    "ProactivePilotManager",
    # Proactive Behavior - Factory Functions
    "create_pilot_request_from_pending",
]
