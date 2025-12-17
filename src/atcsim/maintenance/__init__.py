"""
Aircraft maintenance scheduling and compliance module.

This module provides comprehensive maintenance tracking, scheduling, and
regulatory compliance functionality per 14 CFR Parts 43, 91, 121 and EASA Part-M.

Key components:
- CheckType: Maintenance check definitions (A, B, C, D)
- MaintenanceRecord: Aircraft maintenance status tracking
- MaintenanceTracker: Flight hours/cycles tracking
- MaintenanceScheduler: Check due date calculations
- MELItem: Minimum Equipment List deferral tracking
- AirworthinessDirective: AD compliance tracking
- ServiceBulletin: SB compliance tracking
- MROFacility: Maintenance facility modeling
"""

from atcsim.maintenance.check_types import (
    CheckType,
    CheckInterval,
    AIRCRAFT_CHECK_INTERVALS,
    get_check_interval,
)
from atcsim.maintenance.tracker import (
    MaintenanceRecord,
    DispatchStatus,
    MaintenanceTracker,
)
from atcsim.maintenance.scheduler import (
    MaintenanceScheduler,
    ScheduledCheck,
    CheckDueStatus,
    CheckPriority,
)
from atcsim.maintenance.mel import (
    MELCategory,
    MELItem,
    MELTracker,
)
from atcsim.maintenance.airworthiness import (
    AirworthinessDirective,
    ADComplianceStatus,
    ADPriority,
    ServiceBulletin,
    SBCategory,
    SBStatus,
    ComplianceTracker,
)
from atcsim.maintenance.mro import (
    MROFacility,
    MROCapability,
    WorkPackage,
    MROScheduler,
)
from atcsim.maintenance.boeing_systems import (
    B737MAXSystemStatus,
    B787BatteryMonitor,
    PW4000EngineMonitor,
    BoeingFleetStatus,
    MCASStatus,
    AOASensorStatus,
    BatteryStatus,
)
from atcsim.maintenance.airbus_systems import (
    FlightControlLaw,
    ECAMSystemStatus,
    ECAMWarningLevel,
    AirbusEngineMonitor,
    AirbusEngineType,
    CompositeStructureStatus,
    AirbusFleetStatus,
    HydraulicSystem,
    HydraulicStatus,
)
from atcsim.maintenance.compliance_checker import (
    ComplianceChecker,
    SafetyViolation,
    SafetyViolationType,
    CheckStatus,
)
from atcsim.maintenance.state_machine import (
    MaintenanceStateMachine,
    ActionResult,
    ActionOutcome,
)

__all__ = [
    # Check types
    "CheckType",
    "CheckInterval",
    "AIRCRAFT_CHECK_INTERVALS",
    "get_check_interval",
    # Tracking
    "MaintenanceRecord",
    "DispatchStatus",
    "MaintenanceTracker",
    # Scheduling
    "MaintenanceScheduler",
    "ScheduledCheck",
    "CheckDueStatus",
    "CheckPriority",
    # MEL
    "MELCategory",
    "MELItem",
    "MELTracker",
    # Airworthiness
    "AirworthinessDirective",
    "ADComplianceStatus",
    "ADPriority",
    "ServiceBulletin",
    "SBCategory",
    "SBStatus",
    "ComplianceTracker",
    # MRO
    "MROFacility",
    "MROCapability",
    "WorkPackage",
    "MROScheduler",
    # Boeing-specific
    "B737MAXSystemStatus",
    "B787BatteryMonitor",
    "PW4000EngineMonitor",
    "BoeingFleetStatus",
    "MCASStatus",
    "AOASensorStatus",
    "BatteryStatus",
    # Airbus-specific
    "FlightControlLaw",
    "ECAMSystemStatus",
    "ECAMWarningLevel",
    "AirbusEngineMonitor",
    "AirbusEngineType",
    "CompositeStructureStatus",
    "AirbusFleetStatus",
    "HydraulicSystem",
    "HydraulicStatus",
    # Compliance checker (TLA+ safety invariants)
    "ComplianceChecker",
    "SafetyViolation",
    "SafetyViolationType",
    "CheckStatus",
    # State machine (TLA+ actions)
    "MaintenanceStateMachine",
    "ActionResult",
    "ActionOutcome",
]
