"""Pushback and tug operations management.

Handles pushback operations including:
- Tug fleet allocation and availability
- Pushback direction (tail-facing, face-in/face-out)
- Duration calculation by aircraft type
- Engine start timing coordination

Reference: IATA Airport Handling Manual (AHM), local airport procedures.
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum, auto
from typing import Optional
from uuid import uuid4

from atcsim.ground.services import (
    GroundEquipment,
    EquipmentType,
    EquipmentStatus,
)


class PushbackDirection(Enum):
    """Direction aircraft is pushed from gate."""

    TAIL_NORTH = auto()
    TAIL_SOUTH = auto()
    TAIL_EAST = auto()
    TAIL_WEST = auto()
    TAIL_LEFT = auto()  # Relative to gate orientation
    TAIL_RIGHT = auto()


class PushbackPhase(Enum):
    """Phase of pushback operation."""

    REQUESTED = auto()  # Pushback requested by crew
    APPROVED = auto()  # ATC approved, awaiting tug
    TUG_ASSIGNED = auto()  # Tug dispatched
    TUG_CONNECTED = auto()  # Tug attached, brakes released
    PUSHING = auto()  # Active pushback in progress
    ENGINE_START = auto()  # Engines starting during push
    COMPLETE = auto()  # Pushback complete, tug disconnecting
    CANCELLED = auto()  # Pushback cancelled


class TugType(Enum):
    """Type of pushback tug."""

    CONVENTIONAL = auto()  # Uses towbar
    TOWBARLESS = auto()  # Lifts nose gear directly


@dataclass
class TugUnit:
    """A pushback tug with operational status.

    Extends GroundEquipment with tug-specific properties.
    """

    id: str = field(default_factory=lambda: str(uuid4()))
    equipment: GroundEquipment = field(default_factory=GroundEquipment)

    # Tug specifications
    tug_type: TugType = TugType.CONVENTIONAL
    max_aircraft_weight_lbs: float = 500000.0  # Max aircraft MTOW
    push_speed_kt: float = 3.0  # Ground speed during push

    # Towbar compatibility (for conventional tugs)
    compatible_towbars: list[str] = field(default_factory=list)  # Aircraft types

    # Current operation
    current_operation: Optional[str] = None  # Pushback operation ID

    @property
    def is_available(self) -> bool:
        """Check if tug is available for assignment."""
        return (
            self.equipment.status == EquipmentStatus.AVAILABLE
            and self.current_operation is None
        )

    def can_push(self, aircraft_weight_lbs: float) -> bool:
        """Check if tug can push given aircraft weight."""
        return aircraft_weight_lbs <= self.max_aircraft_weight_lbs


@dataclass
class PushbackOperation:
    """An active or completed pushback operation."""

    id: str = field(default_factory=lambda: str(uuid4()))

    # Aircraft
    callsign: str = ""
    aircraft_type: str = ""
    aircraft_weight_lbs: float = 0.0

    # Location
    gate: str = ""
    target_spot: str = ""  # Spot where pushback ends
    direction: PushbackDirection = PushbackDirection.TAIL_LEFT

    # Assigned resources
    tug_id: Optional[str] = None
    headset_connected: bool = False

    # Timing
    requested_at: Optional[datetime] = None
    approved_at: Optional[datetime] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    expected_duration: timedelta = field(default_factory=lambda: timedelta(minutes=5))

    # Phase tracking
    phase: PushbackPhase = PushbackPhase.REQUESTED

    # Engine start coordination
    engine_start_during_push: bool = True  # Most airlines start during push
    engines_started: list[int] = field(default_factory=list)  # Engine numbers started

    # Fuel tracking
    fuel_burn_lbs: float = 0.0  # Fuel burned during pushback (idle/APU)
    engine_start_fuel_lbs: float = 0.0  # Fuel used for engine start sequence

    def time_in_phase(self, current_time: datetime) -> timedelta:
        """Calculate time spent in current phase."""
        if self.phase == PushbackPhase.PUSHING and self.started_at:
            return current_time - self.started_at
        elif self.phase == PushbackPhase.APPROVED and self.approved_at:
            return current_time - self.approved_at
        elif self.requested_at:
            return current_time - self.requested_at
        return timedelta()


# Pushback duration by aircraft category (approximate, in minutes)
PUSHBACK_DURATIONS: dict[str, float] = {
    # Regional jets
    "CRJ2": 3.0,
    "CRJ7": 3.0,
    "CRJ9": 3.5,
    "E170": 3.5,
    "E175": 3.5,
    "E190": 4.0,
    "E195": 4.0,

    # Narrow-body
    "A319": 4.0,
    "A320": 4.5,
    "A321": 5.0,
    "A20N": 4.5,  # A320neo
    "A21N": 5.0,  # A321neo
    "B737": 4.0,
    "B738": 4.5,
    "B739": 5.0,
    "B37M": 4.5,  # 737 MAX 8
    "B39M": 5.0,  # 737 MAX 9

    # Wide-body
    "B763": 5.5,
    "B764": 6.0,
    "B772": 6.5,
    "B773": 7.0,
    "B77W": 7.0,  # 777-300ER
    "B788": 6.0,
    "B789": 6.5,
    "B78X": 7.0,
    "A332": 6.0,
    "A333": 6.5,
    "A339": 6.5,  # A330-900neo
    "A350": 6.5,
    "A359": 6.5,
    "A35K": 7.0,  # A350-1000
    "A388": 8.0,  # A380
}

# Default for unknown types
DEFAULT_PUSHBACK_DURATION = 5.0  # minutes


def get_pushback_duration(aircraft_type: str) -> timedelta:
    """Get expected pushback duration for aircraft type.

    Args:
        aircraft_type: ICAO aircraft type code

    Returns:
        Expected duration as timedelta
    """
    minutes = PUSHBACK_DURATIONS.get(aircraft_type, DEFAULT_PUSHBACK_DURATION)
    return timedelta(minutes=minutes)


class PushbackManager:
    """Manages pushback operations and tug fleet.

    Coordinates:
    - Tug availability and assignment
    - Pushback sequencing
    - Engine start timing
    """

    def __init__(self):
        """Initialize pushback manager."""
        # Fleet of tugs
        self.tugs: dict[str, TugUnit] = {}

        # Active pushback operations
        self.active_operations: dict[str, PushbackOperation] = {}

        # Completed operations (for statistics)
        self.completed_operations: list[PushbackOperation] = []

        # Queue of pending pushback requests
        self._request_queue: list[str] = []  # Operation IDs

    def add_tug(self, tug: TugUnit) -> None:
        """Add a tug to the fleet.

        Args:
            tug: TugUnit to add
        """
        self.tugs[tug.id] = tug

    def remove_tug(self, tug_id: str) -> None:
        """Remove a tug from the fleet.

        Args:
            tug_id: ID of tug to remove
        """
        self.tugs.pop(tug_id, None)

    def request_pushback(
        self,
        callsign: str,
        aircraft_type: str,
        gate: str,
        target_spot: str,
        direction: PushbackDirection,
        current_time: datetime,
        aircraft_weight_lbs: float = 0.0
    ) -> PushbackOperation:
        """Request pushback for an aircraft.

        Args:
            callsign: Aircraft callsign
            aircraft_type: ICAO aircraft type code
            gate: Current gate position
            target_spot: Target spot/taxiway after push
            direction: Pushback direction
            current_time: Current simulation time
            aircraft_weight_lbs: Aircraft weight (for tug selection)

        Returns:
            New PushbackOperation in REQUESTED phase
        """
        operation = PushbackOperation(
            callsign=callsign,
            aircraft_type=aircraft_type,
            aircraft_weight_lbs=aircraft_weight_lbs,
            gate=gate,
            target_spot=target_spot,
            direction=direction,
            requested_at=current_time,
            expected_duration=get_pushback_duration(aircraft_type),
            phase=PushbackPhase.REQUESTED
        )

        self.active_operations[operation.id] = operation
        self._request_queue.append(operation.id)

        return operation

    def approve_pushback(
        self,
        operation_id: str,
        current_time: datetime
    ) -> bool:
        """Approve a pushback request (ATC clearance).

        Args:
            operation_id: ID of pushback operation
            current_time: Current simulation time

        Returns:
            True if approved successfully
        """
        operation = self.active_operations.get(operation_id)
        if not operation:
            return False

        if operation.phase != PushbackPhase.REQUESTED:
            return False

        operation.phase = PushbackPhase.APPROVED
        operation.approved_at = current_time

        return True

    def assign_tug(
        self,
        operation_id: str,
        current_time: datetime,
        preferred_tug_id: Optional[str] = None
    ) -> Optional[str]:
        """Assign an available tug to a pushback operation.

        Args:
            operation_id: ID of pushback operation
            current_time: Current simulation time
            preferred_tug_id: Optional preferred tug

        Returns:
            Assigned tug ID, or None if none available
        """
        operation = self.active_operations.get(operation_id)
        if not operation:
            return None

        # Find available tug
        assigned_tug = None

        if preferred_tug_id and preferred_tug_id in self.tugs:
            tug = self.tugs[preferred_tug_id]
            if tug.is_available and tug.can_push(operation.aircraft_weight_lbs):
                assigned_tug = tug

        if not assigned_tug:
            # Find first available tug that can handle the weight
            for tug in self.tugs.values():
                if tug.is_available and tug.can_push(operation.aircraft_weight_lbs):
                    assigned_tug = tug
                    break

        if not assigned_tug:
            return None

        # Assign tug
        assigned_tug.equipment.status = EquipmentStatus.ASSIGNED
        assigned_tug.equipment.assigned_to = operation.callsign
        assigned_tug.equipment.assigned_at = current_time
        assigned_tug.current_operation = operation_id

        operation.tug_id = assigned_tug.id
        operation.phase = PushbackPhase.TUG_ASSIGNED

        return assigned_tug.id

    def connect_tug(
        self,
        operation_id: str,
        current_time: datetime
    ) -> bool:
        """Mark tug as connected and ready for pushback.

        Args:
            operation_id: ID of pushback operation
            current_time: Current simulation time

        Returns:
            True if connected successfully
        """
        operation = self.active_operations.get(operation_id)
        if not operation or not operation.tug_id:
            return False

        if operation.phase != PushbackPhase.TUG_ASSIGNED:
            return False

        tug = self.tugs.get(operation.tug_id)
        if tug:
            tug.equipment.status = EquipmentStatus.IN_USE

        operation.phase = PushbackPhase.TUG_CONNECTED
        operation.headset_connected = True

        return True

    def start_pushback(
        self,
        operation_id: str,
        current_time: datetime
    ) -> bool:
        """Begin active pushback movement.

        Args:
            operation_id: ID of pushback operation
            current_time: Current simulation time

        Returns:
            True if started successfully
        """
        operation = self.active_operations.get(operation_id)
        if not operation:
            return False

        if operation.phase != PushbackPhase.TUG_CONNECTED:
            return False

        operation.phase = PushbackPhase.PUSHING
        operation.started_at = current_time

        return True

    def start_engine(
        self,
        operation_id: str,
        engine_number: int,
        current_time: datetime
    ) -> bool:
        """Record engine start during pushback.

        Args:
            operation_id: ID of pushback operation
            engine_number: Engine number being started
            current_time: Current simulation time

        Returns:
            True if recorded successfully
        """
        operation = self.active_operations.get(operation_id)
        if not operation:
            return False

        if operation.phase not in (PushbackPhase.PUSHING, PushbackPhase.ENGINE_START):
            return False

        if engine_number not in operation.engines_started:
            operation.engines_started.append(engine_number)

        operation.phase = PushbackPhase.ENGINE_START

        return True

    def complete_pushback(
        self,
        operation_id: str,
        current_time: datetime
    ) -> bool:
        """Complete pushback operation and release tug.

        Args:
            operation_id: ID of pushback operation
            current_time: Current simulation time

        Returns:
            True if completed successfully
        """
        operation = self.active_operations.get(operation_id)
        if not operation:
            return False

        # Release tug
        if operation.tug_id:
            tug = self.tugs.get(operation.tug_id)
            if tug:
                tug.equipment.status = EquipmentStatus.AVAILABLE
                tug.equipment.assigned_to = None
                tug.equipment.assigned_at = None
                tug.current_operation = None

        operation.phase = PushbackPhase.COMPLETE
        operation.completed_at = current_time
        operation.headset_connected = False

        # Move to completed
        self.completed_operations.append(operation)
        self.active_operations.pop(operation_id, None)

        # Remove from queue
        if operation_id in self._request_queue:
            self._request_queue.remove(operation_id)

        return True

    def cancel_pushback(
        self,
        operation_id: str,
        current_time: datetime
    ) -> bool:
        """Cancel a pushback operation.

        Args:
            operation_id: ID of pushback operation
            current_time: Current simulation time

        Returns:
            True if cancelled successfully
        """
        operation = self.active_operations.get(operation_id)
        if not operation:
            return False

        # Release tug if assigned
        if operation.tug_id:
            tug = self.tugs.get(operation.tug_id)
            if tug:
                tug.equipment.status = EquipmentStatus.AVAILABLE
                tug.equipment.assigned_to = None
                tug.equipment.assigned_at = None
                tug.current_operation = None

        operation.phase = PushbackPhase.CANCELLED

        # Move to completed (for tracking)
        self.completed_operations.append(operation)
        self.active_operations.pop(operation_id, None)

        if operation_id in self._request_queue:
            self._request_queue.remove(operation_id)

        return True

    def update(self, current_time: datetime) -> list[PushbackOperation]:
        """Update all active operations and check for completions.

        Args:
            current_time: Current simulation time

        Returns:
            List of operations that completed this update
        """
        completed = []

        for op_id, operation in list(self.active_operations.items()):
            if operation.phase == PushbackPhase.PUSHING:
                if operation.started_at:
                    elapsed = current_time - operation.started_at
                    if elapsed >= operation.expected_duration:
                        self.complete_pushback(op_id, current_time)
                        completed.append(operation)

        return completed

    def get_available_tugs(self) -> list[TugUnit]:
        """Get list of currently available tugs."""
        return [tug for tug in self.tugs.values() if tug.is_available]

    def get_queue_position(self, operation_id: str) -> int:
        """Get position in pushback queue.

        Returns:
            0-based queue position, or -1 if not in queue
        """
        try:
            return self._request_queue.index(operation_id)
        except ValueError:
            return -1

    def get_operations_for_callsign(self, callsign: str) -> list[PushbackOperation]:
        """Get all operations for a specific callsign."""
        ops = []
        for operation in self.active_operations.values():
            if operation.callsign == callsign:
                ops.append(operation)
        return ops


def create_pushback_manager() -> PushbackManager:
    """Create a new PushbackManager instance.

    Returns:
        Empty PushbackManager
    """
    return PushbackManager()


def create_default_tug_fleet(count: int = 5) -> list[TugUnit]:
    """Create a default fleet of tugs.

    Args:
        count: Number of tugs to create

    Returns:
        List of TugUnit instances
    """
    tugs = []

    for i in range(count):
        # Mix of conventional and towbarless
        if i < count // 2:
            tug_type = TugType.CONVENTIONAL
            max_weight = 300000.0  # Good for narrow-body
        else:
            tug_type = TugType.TOWBARLESS
            max_weight = 600000.0  # Can handle wide-body

        equipment = GroundEquipment(
            equipment_type=EquipmentType.PUSHBACK_TUG if tug_type == TugType.CONVENTIONAL
            else EquipmentType.TOWBARLESS_TUG,
            equipment_number=f"TUG-{i + 1:02d}",
            status=EquipmentStatus.AVAILABLE
        )

        tug = TugUnit(
            equipment=equipment,
            tug_type=tug_type,
            max_aircraft_weight_lbs=max_weight
        )

        tugs.append(tug)

    return tugs
