"""
Arrival and departure sequencing package.

Manages the sequence of aircraft for runway operations,
including arrival metering, departure release, and flow control.

This package provides modular components for:
- Core types (SequenceEntry, SequenceStatus, etc.)
- Runway operations (occupancy tracking, LUAW, immediate takeoff)
- Anticipated separation clearances
- Arrival and departure sequencing

For backward compatibility, all classes are re-exported from this module.
"""

# Core types
from atcsim.atc.sequencing.core import (
    SequenceStatus,
    SequencePriority,
    SequenceEntry,
    RunwayCapacity,
    MeteringPoint,
    SIDValidationResult,
    OperationType,
    RunwayOccupancy,
    RunwayClosure,
    LAHSOResult,
)

# Runway operations
from atcsim.atc.sequencing.runway_ops import (
    RunwayOccupancyTracker,
    LUAWStatus,
    LUAWTracker,
    ImmediateTakeoffStatus,
    ImmediateTakeoffTracker,
)

# Anticipated separation
from atcsim.atc.sequencing.anticipated_separation import (
    AnticipatedSeparationType,
    AnticipatedSeparationClearance,
    AnticipatedSeparationTracker,
)

# Import remaining classes from the legacy monolithic module
# These will be split into separate modules incrementally
from atcsim.atc.sequencing._legacy import (
    RunwayOperation,
    MixedModeCoordinator,
    SimultaneousOperationType,
    SimultaneousOperation,
    SimultaneousOperationsLogger,
    ReducedRunwaySeparationCriteria,
    ReducedRunwaySeparationTracker,
    VisualReferencePoint,
    EnhancedRRSCriteria,
    PatternOperationType,
    PatternOperation,
    PatternWorkTracker,
    DepartureMeteringPoint,
    SIDValidator,
    ArrivalSequencer,
    DepartureSequencer,
    HoldShortEscalationAction,
    FlowManager,
)

__all__ = [
    # Core types
    "SequenceStatus",
    "SequencePriority",
    "SequenceEntry",
    "RunwayCapacity",
    "MeteringPoint",
    "SIDValidationResult",
    "OperationType",
    "RunwayOccupancy",
    "RunwayClosure",
    "LAHSOResult",
    # Runway operations
    "RunwayOccupancyTracker",
    "LUAWStatus",
    "LUAWTracker",
    "ImmediateTakeoffStatus",
    "ImmediateTakeoffTracker",
    # Anticipated separation
    "AnticipatedSeparationType",
    "AnticipatedSeparationClearance",
    "AnticipatedSeparationTracker",
    # Mixed mode / simultaneous ops
    "RunwayOperation",
    "MixedModeCoordinator",
    "SimultaneousOperationType",
    "SimultaneousOperation",
    "SimultaneousOperationsLogger",
    # Reduced separation
    "ReducedRunwaySeparationCriteria",
    "ReducedRunwaySeparationTracker",
    # Pattern work
    "VisualReferencePoint",
    "EnhancedRRSCriteria",
    "PatternOperationType",
    "PatternOperation",
    "PatternWorkTracker",
    # Departure metering
    "DepartureMeteringPoint",
    "SIDValidator",
    # Sequencers
    "ArrivalSequencer",
    "DepartureSequencer",
    # Flow management
    "HoldShortEscalationAction",
    "FlowManager",
]
