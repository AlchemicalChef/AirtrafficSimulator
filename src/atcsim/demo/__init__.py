"""
Demo module for 4-hour ATC simulation demonstrations.

This module provides components for running comprehensive simulations:
- DemoEventScheduler: Dynamic event timeline (weather, IROPS, etc.)
- ValidationCollector: Agent performance metrics
- DemoTurnaroundManager: Realistic ground operations with crew
- ArrivalScheduler: Staggered arrival spawning for dynamic traffic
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

__all__ = [
    "DemoEventScheduler",
    "DemoEvent",
    "EventPhase",
    "ValidationCollector",
    "ValidationMetrics",
    "DemoTurnaroundManager",
    "TurnaroundWithCrew",
    "CrewRotation",
    "ArrivalScheduler",
    "ArrivalSchedulerConfig",
    "ArrivalRoute",
    "ScheduledArrival",
]
