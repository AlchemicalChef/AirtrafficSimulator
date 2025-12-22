"""
Demo module for 4-hour ATC simulation demonstrations.

This module provides components for running comprehensive simulations:
- DemoEventScheduler: Dynamic event timeline (weather, IROPS, etc.)
- ValidationCollector: Agent performance metrics
- DemoTurnaroundManager: Realistic ground operations with crew
- ArrivalScheduler: Staggered arrival spawning for dynamic traffic
- Aircraft/Crew/Controller factories: Demo scenario setup
- Display functions: Rich tables and panels for TUI
"""

from atcsim.demo.event_scheduler import DemoEventScheduler, DemoEvent, EventPhase
from atcsim.demo.validation_collector import ValidationCollector, ValidationMetrics
from atcsim.demo.ground_demo import (
    DemoTurnaroundManager,
    TurnaroundWithCrew,
    CrewRotation,
)
from atcsim.demo.arrival_scheduler import (
    ArrivalScheduler,
    ArrivalSchedulerConfig,
    ArrivalRoute,
    ScheduledArrival,
)
from atcsim.demo.aircraft_factory import (
    GroundOperation,
    ControllerStatus,
    AIRPORT_POSITIONS,
    determine_nearest_airport,
    create_expanded_aircraft,
    create_additional_fleet,
)
from atcsim.demo.crew_factory import (
    create_crew_for_area,
    assign_crew_to_aircraft,
)
from atcsim.demo.controller_factory import create_controllers
from atcsim.demo.display import (
    create_ground_operations,
    create_status_table,
    create_expanded_status_table,
    create_controller_table,
    create_ground_ops_table,
    create_simulation_panel,
    create_expanded_simulation_panel,
)
from atcsim.demo.runners import create_demo_aircraft
from atcsim.demo.environment_controller import (
    EnvironmentController,
    SimulationWeatherState,
    EnvironmentMenuState,
)

__all__ = [
    # Event scheduler
    "DemoEventScheduler",
    "DemoEvent",
    "EventPhase",
    # Validation
    "ValidationCollector",
    "ValidationMetrics",
    # Ground ops
    "DemoTurnaroundManager",
    "TurnaroundWithCrew",
    "CrewRotation",
    # Arrival scheduler
    "ArrivalScheduler",
    "ArrivalSchedulerConfig",
    "ArrivalRoute",
    "ScheduledArrival",
    # Aircraft factory
    "GroundOperation",
    "ControllerStatus",
    "AIRPORT_POSITIONS",
    "determine_nearest_airport",
    "create_expanded_aircraft",
    "create_additional_fleet",
    # Crew factory
    "create_crew_for_area",
    "assign_crew_to_aircraft",
    # Controller factory
    "create_controllers",
    # Display
    "create_ground_operations",
    "create_status_table",
    "create_expanded_status_table",
    "create_controller_table",
    "create_ground_ops_table",
    "create_simulation_panel",
    "create_expanded_simulation_panel",
    # Runners
    "create_demo_aircraft",
    # Environment controller
    "EnvironmentController",
    "SimulationWeatherState",
    "EnvironmentMenuState",
]
