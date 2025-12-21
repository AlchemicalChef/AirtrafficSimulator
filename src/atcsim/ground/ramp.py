"""Ramp equipment coordination and management.

Manages ramp operations including equipment positioning, service
sequencing, and gate utilization tracking.

Integrates with existing turnaround and services modules.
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


class RampArea(Enum):
    """Ramp area designations."""

    TERMINAL_A = auto()
    TERMINAL_B = auto()
    TERMINAL_C = auto()
    TERMINAL_D = auto()
    CARGO = auto()
    MAINTENANCE = auto()
    REMOTE = auto()
    FBO = auto()  # Fixed-base operator


class GateType(Enum):
    """Type of gate/stand."""

    JETBRIDGE = auto()  # Contact stand with jetbridge
    REMOTE = auto()  # Remote stand, bus required
    CARGO = auto()  # Cargo aircraft stand
    COMMUTER = auto()  # Regional/commuter aircraft
    INTERNATIONAL = auto()  # International gates with CBP access
    MAINTENANCE = auto()  # Maintenance hangar positions


class GateStatus(Enum):
    """Current status of a gate."""

    AVAILABLE = auto()
    OCCUPIED = auto()
    BLOCKED = auto()  # Temporarily unavailable
    MAINTENANCE = auto()
    RESERVED = auto()


@dataclass
class Gate:
    """An aircraft parking position/gate."""

    id: str
    name: str  # Display name (e.g., "A1", "B23")
    ramp_area: RampArea = RampArea.TERMINAL_A
    gate_type: GateType = GateType.JETBRIDGE

    # Physical constraints
    max_wingspan_ft: float = 150.0
    max_length_ft: float = 180.0
    max_weight_lbs: float = 500000.0

    # Equipment
    has_jetbridge: bool = True
    has_gpu: bool = True  # Ground power
    has_pca: bool = True  # Pre-conditioned air
    num_fuel_pits: int = 2

    # Status
    status: GateStatus = GateStatus.AVAILABLE
    assigned_flight: Optional[str] = None
    assignment_start: Optional[datetime] = None
    expected_release: Optional[datetime] = None

    # Location for routing
    taxiway_node_id: Optional[str] = None

    def can_accommodate(
        self,
        wingspan_ft: float,
        length_ft: float,
        weight_lbs: float
    ) -> bool:
        """Check if gate can accommodate aircraft dimensions."""
        return (
            wingspan_ft <= self.max_wingspan_ft
            and length_ft <= self.max_length_ft
            and weight_lbs <= self.max_weight_lbs
        )


@dataclass
class RampEvent:
    """An event/activity at a gate position."""

    id: str = field(default_factory=lambda: str(uuid4()))
    gate_id: str = ""
    callsign: str = ""
    event_type: str = ""  # "arrival", "departure", "tow", "maintenance"
    scheduled_time: Optional[datetime] = None
    actual_time: Optional[datetime] = None
    completed: bool = False
    notes: str = ""


@dataclass
class EquipmentRequest:
    """Request for ground equipment at a gate."""

    id: str = field(default_factory=lambda: str(uuid4()))
    callsign: str = ""
    gate_id: str = ""
    equipment_type: EquipmentType = EquipmentType.BELT_LOADER
    requested_at: Optional[datetime] = None
    needed_by: Optional[datetime] = None
    assigned_equipment: Optional[str] = None  # Equipment ID
    fulfilled_at: Optional[datetime] = None
    priority: int = 5  # 1 = highest, 10 = lowest


class RampCoordinator:
    """Coordinates ramp operations and equipment.

    Manages:
    - Gate assignments
    - Equipment dispatch and tracking
    - Service sequencing
    - Conflict resolution
    """

    def __init__(self, ramp_area: RampArea):
        """Initialize ramp coordinator for an area.

        Args:
            ramp_area: Ramp area this coordinator manages
        """
        self.ramp_area = ramp_area

        # Gates in this area
        self.gates: dict[str, Gate] = {}

        # Equipment pool
        self.equipment: dict[str, GroundEquipment] = {}

        # Active requests
        self.pending_requests: list[EquipmentRequest] = []
        self.fulfilled_requests: list[EquipmentRequest] = []

        # Event log
        self.events: list[RampEvent] = []

    def add_gate(self, gate: Gate) -> None:
        """Add a gate to this ramp area.

        Args:
            gate: Gate to add
        """
        self.gates[gate.id] = gate

    def add_equipment(self, equipment: GroundEquipment) -> None:
        """Add equipment to the pool.

        Args:
            equipment: Equipment to add
        """
        self.equipment[equipment.id] = equipment

    def assign_gate(
        self,
        callsign: str,
        wingspan_ft: float,
        length_ft: float,
        weight_lbs: float,
        current_time: datetime,
        expected_duration: timedelta,
        preferred_gate: Optional[str] = None,
        require_jetbridge: bool = True
    ) -> Optional[Gate]:
        """Assign an available gate to an aircraft.

        Args:
            callsign: Aircraft callsign
            wingspan_ft: Aircraft wingspan
            length_ft: Aircraft length
            weight_lbs: Aircraft weight
            current_time: Current simulation time
            expected_duration: Expected gate occupancy
            preferred_gate: Preferred gate if available
            require_jetbridge: Whether jetbridge required

        Returns:
            Assigned Gate, or None if none available
        """
        # Try preferred gate first
        if preferred_gate and preferred_gate in self.gates:
            gate = self.gates[preferred_gate]
            if (
                gate.status == GateStatus.AVAILABLE
                and gate.can_accommodate(wingspan_ft, length_ft, weight_lbs)
                and (not require_jetbridge or gate.has_jetbridge)
            ):
                self._assign_gate(gate, callsign, current_time, expected_duration)
                return gate

        # Find any available gate
        for gate in self.gates.values():
            if (
                gate.status == GateStatus.AVAILABLE
                and gate.can_accommodate(wingspan_ft, length_ft, weight_lbs)
                and (not require_jetbridge or gate.has_jetbridge)
            ):
                self._assign_gate(gate, callsign, current_time, expected_duration)
                return gate

        return None

    def _assign_gate(
        self,
        gate: Gate,
        callsign: str,
        current_time: datetime,
        expected_duration: timedelta
    ) -> None:
        """Internal gate assignment."""
        gate.status = GateStatus.OCCUPIED
        gate.assigned_flight = callsign
        gate.assignment_start = current_time
        gate.expected_release = current_time + expected_duration

        # Log event
        self.events.append(RampEvent(
            gate_id=gate.id,
            callsign=callsign,
            event_type="arrival",
            scheduled_time=current_time,
            actual_time=current_time
        ))

    def release_gate(
        self,
        gate_id: str,
        current_time: datetime
    ) -> bool:
        """Release a gate after aircraft departure.

        Args:
            gate_id: Gate to release
            current_time: Current simulation time

        Returns:
            True if released successfully
        """
        gate = self.gates.get(gate_id)
        if not gate:
            return False

        callsign = gate.assigned_flight

        gate.status = GateStatus.AVAILABLE
        gate.assigned_flight = None
        gate.assignment_start = None
        gate.expected_release = None

        # Log event
        if callsign:
            self.events.append(RampEvent(
                gate_id=gate_id,
                callsign=callsign,
                event_type="departure",
                actual_time=current_time,
                completed=True
            ))

        return True

    def request_equipment(
        self,
        callsign: str,
        gate_id: str,
        equipment_type: EquipmentType,
        current_time: datetime,
        needed_by: Optional[datetime] = None,
        priority: int = 5
    ) -> EquipmentRequest:
        """Request equipment for a gate.

        Args:
            callsign: Aircraft callsign
            gate_id: Gate requiring equipment
            equipment_type: Type of equipment needed
            current_time: Current simulation time
            needed_by: When equipment is needed
            priority: Priority (1=highest)

        Returns:
            EquipmentRequest for tracking
        """
        request = EquipmentRequest(
            callsign=callsign,
            gate_id=gate_id,
            equipment_type=equipment_type,
            requested_at=current_time,
            needed_by=needed_by or (current_time + timedelta(minutes=5)),
            priority=priority
        )

        self.pending_requests.append(request)

        # Try immediate fulfillment
        self._try_fulfill_request(request, current_time)

        return request

    def _try_fulfill_request(
        self,
        request: EquipmentRequest,
        current_time: datetime
    ) -> bool:
        """Try to fulfill an equipment request.

        Args:
            request: Request to fulfill
            current_time: Current simulation time

        Returns:
            True if fulfilled
        """
        # Find available equipment of the right type
        for equip in self.equipment.values():
            if (
                equip.equipment_type == request.equipment_type
                and equip.status == EquipmentStatus.AVAILABLE
            ):
                # Assign equipment
                equip.status = EquipmentStatus.ASSIGNED
                equip.assigned_to = request.callsign
                equip.assigned_at = current_time
                equip.current_location = request.gate_id

                request.assigned_equipment = equip.id
                request.fulfilled_at = current_time

                # Move to fulfilled
                if request in self.pending_requests:
                    self.pending_requests.remove(request)
                self.fulfilled_requests.append(request)

                return True

        return False

    def release_equipment(
        self,
        equipment_id: str,
        current_time: datetime
    ) -> bool:
        """Release equipment after use.

        Args:
            equipment_id: Equipment to release
            current_time: Current simulation time

        Returns:
            True if released successfully
        """
        equip = self.equipment.get(equipment_id)
        if not equip:
            return False

        equip.status = EquipmentStatus.AVAILABLE
        equip.assigned_to = None
        equip.assigned_at = None
        equip.expected_release = None

        # Check pending requests
        self._process_pending_requests(current_time)

        return True

    def _process_pending_requests(self, current_time: datetime) -> None:
        """Process pending equipment requests.

        Args:
            current_time: Current simulation time
        """
        # Sort by priority and time
        pending = sorted(
            self.pending_requests,
            key=lambda r: (r.priority, r.requested_at or current_time)
        )

        for request in pending:
            if not request.assigned_equipment:
                self._try_fulfill_request(request, current_time)

    def get_gate_status(self, gate_id: str) -> Optional[dict]:
        """Get detailed status of a gate.

        Args:
            gate_id: Gate to query

        Returns:
            Status dictionary
        """
        gate = self.gates.get(gate_id)
        if not gate:
            return None

        return {
            "gate_id": gate.id,
            "name": gate.name,
            "status": gate.status.name,
            "assigned_flight": gate.assigned_flight,
            "assignment_start": gate.assignment_start,
            "expected_release": gate.expected_release,
            "has_jetbridge": gate.has_jetbridge,
            "max_wingspan_ft": gate.max_wingspan_ft
        }

    def get_available_gates(
        self,
        wingspan_ft: float = 0.0,
        require_jetbridge: bool = False
    ) -> list[Gate]:
        """Get list of available gates matching criteria.

        Args:
            wingspan_ft: Minimum wingspan capacity (0 = any)
            require_jetbridge: Whether jetbridge required

        Returns:
            List of available gates
        """
        available = []
        for gate in self.gates.values():
            if gate.status != GateStatus.AVAILABLE:
                continue
            if wingspan_ft and gate.max_wingspan_ft < wingspan_ft:
                continue
            if require_jetbridge and not gate.has_jetbridge:
                continue
            available.append(gate)

        return available

    def get_equipment_utilization(self) -> dict[EquipmentType, dict]:
        """Get equipment utilization statistics.

        Returns:
            Dict of equipment type to utilization stats
        """
        stats: dict[EquipmentType, dict] = {}

        for equip in self.equipment.values():
            if equip.equipment_type not in stats:
                stats[equip.equipment_type] = {
                    "total": 0,
                    "available": 0,
                    "in_use": 0,
                    "maintenance": 0
                }

            stats[equip.equipment_type]["total"] += 1

            if equip.status == EquipmentStatus.AVAILABLE:
                stats[equip.equipment_type]["available"] += 1
            elif equip.status in (EquipmentStatus.IN_USE, EquipmentStatus.ASSIGNED):
                stats[equip.equipment_type]["in_use"] += 1
            elif equip.status == EquipmentStatus.MAINTENANCE:
                stats[equip.equipment_type]["maintenance"] += 1

        return stats

    def get_pending_request_count(self) -> int:
        """Get count of unfulfilled equipment requests."""
        return len([r for r in self.pending_requests if not r.assigned_equipment])


def create_ramp_coordinator(ramp_area: RampArea) -> RampCoordinator:
    """Create a ramp coordinator for an area.

    Args:
        ramp_area: Ramp area to manage

    Returns:
        RampCoordinator instance
    """
    return RampCoordinator(ramp_area)


def create_default_gates(
    ramp_area: RampArea,
    terminal_letter: str,
    count: int = 10
) -> list[Gate]:
    """Create default gates for a terminal.

    Args:
        ramp_area: Ramp area for gates
        terminal_letter: Terminal letter (A, B, C, etc.)
        count: Number of gates to create

    Returns:
        List of Gate instances
    """
    gates = []

    for i in range(1, count + 1):
        gate = Gate(
            id=f"GATE_{terminal_letter}{i}",
            name=f"{terminal_letter}{i}",
            ramp_area=ramp_area,
            gate_type=GateType.JETBRIDGE,
            has_jetbridge=True,
            max_wingspan_ft=170.0 if i <= 5 else 120.0,  # Larger gates at lower numbers
            max_length_ft=200.0 if i <= 5 else 150.0
        )
        gates.append(gate)

    return gates


def create_default_equipment_pool(count_per_type: int = 3) -> list[GroundEquipment]:
    """Create default equipment pool.

    Args:
        count_per_type: Number of each type to create

    Returns:
        List of GroundEquipment instances
    """
    equipment = []

    equipment_types = [
        EquipmentType.BELT_LOADER,
        EquipmentType.BAGGAGE_CART,
        EquipmentType.FUEL_TRUCK,
        EquipmentType.CATERING_TRUCK,
        EquipmentType.LAVATORY_TRUCK,
        EquipmentType.WATER_TRUCK,
        EquipmentType.GROUND_POWER_UNIT,
    ]

    for eq_type in equipment_types:
        for i in range(count_per_type):
            equip = GroundEquipment(
                equipment_type=eq_type,
                equipment_number=f"{eq_type.name}-{i + 1:02d}",
                status=EquipmentStatus.AVAILABLE
            )
            equipment.append(equip)

    return equipment
