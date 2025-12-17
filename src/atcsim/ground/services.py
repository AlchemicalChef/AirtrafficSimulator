"""
Ground services management.

Handles ground service equipment (GSE), service providers,
and resource allocation for aircraft turnarounds.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum, auto
from typing import Any, Callable, Optional
from uuid import uuid4


class EquipmentType(Enum):
    """Types of ground service equipment."""

    # Passenger handling
    JETBRIDGE = auto()
    AIR_STAIRS = auto()
    PASSENGER_BUS = auto()
    WHEELCHAIR_LIFT = auto()

    # Baggage/cargo
    BELT_LOADER = auto()
    CONTAINER_LOADER = auto()
    BAGGAGE_CART = auto()
    CARGO_LOADER = auto()
    ULD_DOLLY = auto()

    # Fuel
    FUEL_TRUCK = auto()
    FUEL_HYDRANT_CART = auto()

    # Servicing
    LAVATORY_TRUCK = auto()
    WATER_TRUCK = auto()
    CATERING_TRUCK = auto()
    CATERING_HIGH_LOADER = auto()

    # Power/air
    GROUND_POWER_UNIT = auto()
    AIR_START_UNIT = auto()
    PRECONDITIONED_AIR = auto()

    # Aircraft movement
    PUSHBACK_TUG = auto()
    TOW_BAR = auto()
    TOWBARLESS_TUG = auto()

    # De-icing
    DEICE_TRUCK = auto()
    ANTI_ICE_TRUCK = auto()

    # Support
    CREW_BUS = auto()
    MAINTENANCE_VEHICLE = auto()


class EquipmentStatus(Enum):
    """Status of ground equipment."""

    AVAILABLE = auto()  # Ready for assignment
    ASSIGNED = auto()  # Assigned to aircraft
    IN_USE = auto()  # Currently servicing
    EN_ROUTE = auto()  # Moving to/from assignment
    MAINTENANCE = auto()  # Out of service
    REFUELING = auto()  # Being refueled (fuel trucks)


@dataclass
class GroundEquipment:
    """
    A piece of ground service equipment.

    Represents vehicles, loaders, and other GSE.
    """

    id: str = field(default_factory=lambda: str(uuid4()))

    equipment_type: EquipmentType = EquipmentType.BELT_LOADER
    status: EquipmentStatus = EquipmentStatus.AVAILABLE

    # Identification
    equipment_number: str = ""  # Fleet number
    operator: str = ""  # Operating company

    # Location
    current_location: str = ""  # Gate, ramp area, etc.
    home_base: str = ""  # Where it returns when idle

    # Assignment
    assigned_to: Optional[str] = None  # Aircraft callsign
    assigned_at: Optional[datetime] = None
    expected_release: Optional[datetime] = None

    # Operational data
    fuel_level_percent: float = 100.0  # For self-propelled equipment
    operating_hours: float = 0.0
    last_maintenance: Optional[datetime] = None
    next_maintenance: Optional[datetime] = None

    @property
    def is_available(self) -> bool:
        """Check if equipment is available for assignment."""
        return self.status == EquipmentStatus.AVAILABLE

    @property
    def needs_fuel(self) -> bool:
        """Check if equipment needs refueling."""
        return self.fuel_level_percent < 25.0

    @property
    def needs_maintenance(self) -> bool:
        """Check if maintenance is overdue."""
        if not self.next_maintenance:
            return False
        return datetime.now(timezone.utc) > self.next_maintenance

    def assign(self, callsign: str, location: str) -> None:
        """Assign equipment to an aircraft."""
        self.status = EquipmentStatus.ASSIGNED
        self.assigned_to = callsign
        self.assigned_at = datetime.now(timezone.utc)
        self.current_location = location

    def start_service(self) -> None:
        """Mark equipment as in use."""
        self.status = EquipmentStatus.IN_USE

    def release(self) -> None:
        """Release equipment from assignment."""
        self.status = EquipmentStatus.AVAILABLE
        self.assigned_to = None
        self.assigned_at = None
        self.expected_release = None

    def send_to_maintenance(self, reason: str = "") -> None:
        """Send equipment to maintenance."""
        self.status = EquipmentStatus.MAINTENANCE
        self.assigned_to = None


@dataclass
class ServiceProvider:
    """
    A ground handling service provider.

    Represents companies that provide ground services.
    """

    id: str = field(default_factory=lambda: str(uuid4()))

    # Identity
    name: str = ""
    icao_code: str = ""  # e.g., "SITA" for Swissport

    # Services provided
    provides_fueling: bool = False
    provides_catering: bool = False
    provides_cleaning: bool = False
    provides_ramp: bool = False  # Baggage, cargo, pushback
    provides_passenger: bool = False  # Jetbridge, buses

    # Equipment inventory
    equipment: dict[str, GroundEquipment] = field(default_factory=dict)

    # Stations served
    airports: list[str] = field(default_factory=list)

    # Performance metrics
    on_time_performance: float = 0.95  # 95% on time
    average_delay_minutes: float = 5.0

    def add_equipment(self, equipment: GroundEquipment) -> None:
        """Add equipment to provider's fleet."""
        equipment.operator = self.name
        self.equipment[equipment.id] = equipment

    def get_available_equipment(
        self, equipment_type: EquipmentType
    ) -> list[GroundEquipment]:
        """Get available equipment of specified type."""
        return [
            e for e in self.equipment.values()
            if e.equipment_type == equipment_type and e.is_available
        ]

    def request_equipment(
        self,
        equipment_type: EquipmentType,
        callsign: str,
        location: str,
    ) -> Optional[GroundEquipment]:
        """
        Request equipment for an aircraft.

        Args:
            equipment_type: Type of equipment needed
            callsign: Aircraft callsign
            location: Gate/ramp location

        Returns:
            Assigned equipment or None if unavailable
        """
        available = self.get_available_equipment(equipment_type)
        if not available:
            return None

        # Assign first available
        equipment = available[0]
        equipment.assign(callsign, location)
        return equipment


@dataclass
class GateAssignment:
    """
    Assignment of an aircraft to a gate.

    Tracks gate occupancy and conflicts.
    """

    id: str = field(default_factory=lambda: str(uuid4()))

    gate: str = ""
    terminal: str = ""

    # Aircraft assignment
    callsign: str = ""
    aircraft_id: str = ""
    aircraft_type: str = ""

    # Timing
    scheduled_arrival: Optional[datetime] = None
    scheduled_departure: Optional[datetime] = None
    actual_arrival: Optional[datetime] = None
    actual_departure: Optional[datetime] = None

    # Status
    is_occupied: bool = False
    has_conflict: bool = False
    conflict_with: Optional[str] = None  # Conflicting assignment ID

    @property
    def duration_minutes(self) -> float:
        """Get planned gate occupancy duration."""
        if not self.scheduled_arrival or not self.scheduled_departure:
            return 0.0
        return (
            self.scheduled_departure - self.scheduled_arrival
        ).total_seconds() / 60.0

    @property
    def is_overdue(self) -> bool:
        """Check if aircraft is overstaying scheduled departure."""
        if not self.scheduled_departure:
            return False
        return datetime.now(timezone.utc) > self.scheduled_departure and self.is_occupied

    def occupy(self) -> None:
        """Mark gate as occupied."""
        self.is_occupied = True
        self.actual_arrival = datetime.now(timezone.utc)

    def vacate(self) -> None:
        """Mark gate as vacated."""
        self.is_occupied = False
        self.actual_departure = datetime.now(timezone.utc)


@dataclass
class GroundServicesManager:
    """
    Manages ground services for an airport/terminal.

    Coordinates equipment, providers, and gate assignments.
    """

    airport_icao: str = ""
    terminal: str = ""

    # Service providers
    providers: dict[str, ServiceProvider] = field(default_factory=dict)

    # Gate assignments
    gate_assignments: dict[str, GateAssignment] = field(default_factory=dict)
    gate_schedule: dict[str, list[GateAssignment]] = field(default_factory=dict)

    # Equipment pool (for shared equipment)
    shared_equipment: dict[str, GroundEquipment] = field(default_factory=dict)

    # Gate configuration
    gates: list[str] = field(default_factory=list)
    gate_aircraft_restrictions: dict[str, list[str]] = field(default_factory=dict)

    # Callbacks
    _on_gate_conflict: list[Callable[[GateAssignment, GateAssignment], None]] = field(
        default_factory=list
    )
    _on_equipment_unavailable: list[Callable[[EquipmentType, str], None]] = field(
        default_factory=list
    )

    def on_gate_conflict(
        self, callback: Callable[[GateAssignment, GateAssignment], None]
    ) -> None:
        """Register callback for gate conflicts."""
        self._on_gate_conflict.append(callback)

    def add_provider(self, provider: ServiceProvider) -> None:
        """Add a service provider."""
        self.providers[provider.id] = provider

    def add_gate(
        self,
        gate: str,
        aircraft_restrictions: Optional[list[str]] = None,
    ) -> None:
        """
        Add a gate to the system.

        Args:
            gate: Gate identifier
            aircraft_restrictions: List of allowed aircraft types (None = all)
        """
        self.gates.append(gate)
        if aircraft_restrictions:
            self.gate_aircraft_restrictions[gate] = aircraft_restrictions
        self.gate_schedule[gate] = []

    def assign_gate(
        self,
        gate: str,
        callsign: str,
        arrival: datetime,
        departure: datetime,
        aircraft_type: str = "",
    ) -> Optional[GateAssignment]:
        """
        Assign an aircraft to a gate.

        Args:
            gate: Gate identifier
            callsign: Aircraft callsign
            arrival: Scheduled arrival time
            departure: Scheduled departure time
            aircraft_type: Aircraft type code

        Returns:
            GateAssignment or None if conflict
        """
        # Check aircraft type restriction
        if gate in self.gate_aircraft_restrictions:
            allowed = self.gate_aircraft_restrictions[gate]
            if aircraft_type and aircraft_type not in allowed:
                return None

        # Check for conflicts
        conflict = self._check_gate_conflict(gate, arrival, departure)
        if conflict:
            for callback in self._on_gate_conflict:
                callback(
                    GateAssignment(
                        gate=gate,
                        callsign=callsign,
                        scheduled_arrival=arrival,
                        scheduled_departure=departure,
                    ),
                    conflict,
                )
            return None

        # Create assignment
        assignment = GateAssignment(
            gate=gate,
            callsign=callsign,
            aircraft_type=aircraft_type,
            scheduled_arrival=arrival,
            scheduled_departure=departure,
        )

        self.gate_assignments[assignment.id] = assignment
        self.gate_schedule[gate].append(assignment)

        return assignment

    def _check_gate_conflict(
        self,
        gate: str,
        arrival: datetime,
        departure: datetime,
        buffer_minutes: float = 10.0,
    ) -> Optional[GateAssignment]:
        """Check for scheduling conflict at a gate."""
        buffer = timedelta(minutes=buffer_minutes)

        for existing in self.gate_schedule.get(gate, []):
            if not existing.scheduled_arrival or not existing.scheduled_departure:
                continue

            # Check overlap (with buffer)
            existing_start = existing.scheduled_arrival - buffer
            existing_end = existing.scheduled_departure + buffer

            if arrival < existing_end and departure > existing_start:
                return existing

        return None

    def find_available_gate(
        self,
        arrival: datetime,
        departure: datetime,
        aircraft_type: str = "",
        preferred_terminal: str = "",
    ) -> Optional[str]:
        """
        Find an available gate for a time window.

        Args:
            arrival: Scheduled arrival time
            departure: Scheduled departure time
            aircraft_type: Aircraft type for compatibility check
            preferred_terminal: Preferred terminal if any

        Returns:
            Gate identifier or None if none available
        """
        for gate in self.gates:
            # Check terminal preference
            if preferred_terminal and not gate.startswith(preferred_terminal):
                continue

            # Check aircraft restriction
            if gate in self.gate_aircraft_restrictions:
                if aircraft_type and aircraft_type not in self.gate_aircraft_restrictions[gate]:
                    continue

            # Check availability
            if not self._check_gate_conflict(gate, arrival, departure):
                return gate

        return None

    def request_service_equipment(
        self,
        equipment_type: EquipmentType,
        callsign: str,
        location: str,
    ) -> Optional[GroundEquipment]:
        """
        Request equipment from any available provider.

        Args:
            equipment_type: Type of equipment needed
            callsign: Aircraft callsign
            location: Gate location

        Returns:
            Assigned equipment or None
        """
        # Try each provider
        for provider in self.providers.values():
            equipment = provider.request_equipment(
                equipment_type, callsign, location
            )
            if equipment:
                return equipment

        # Try shared pool
        for equipment in self.shared_equipment.values():
            if equipment.equipment_type == equipment_type and equipment.is_available:
                equipment.assign(callsign, location)
                return equipment

        # Notify unavailable
        for callback in self._on_equipment_unavailable:
            callback(equipment_type, callsign)

        return None

    def release_equipment(self, equipment_id: str) -> bool:
        """Release equipment back to pool."""
        # Check providers
        for provider in self.providers.values():
            if equipment_id in provider.equipment:
                provider.equipment[equipment_id].release()
                return True

        # Check shared pool
        if equipment_id in self.shared_equipment:
            self.shared_equipment[equipment_id].release()
            return True

        return False

    def get_gate_status(self) -> dict[str, dict[str, Any]]:
        """Get status of all gates."""
        status = {}
        for gate in self.gates:
            current = None
            for assignment in self.gate_schedule.get(gate, []):
                if assignment.is_occupied:
                    current = assignment
                    break

            status[gate] = {
                "occupied": current is not None,
                "aircraft": current.callsign if current else None,
                "departure": current.scheduled_departure.isoformat()
                if current and current.scheduled_departure
                else None,
            }
        return status

    def get_equipment_availability(self) -> dict[str, int]:
        """Get count of available equipment by type."""
        availability: dict[str, int] = {}

        for equipment_type in EquipmentType:
            count = 0

            # Count from providers
            for provider in self.providers.values():
                count += len(provider.get_available_equipment(equipment_type))

            # Count from shared pool
            count += sum(
                1 for e in self.shared_equipment.values()
                if e.equipment_type == equipment_type and e.is_available
            )

            availability[equipment_type.name] = count

        return availability


def create_ground_services_manager(
    airport_icao: str,
    terminal: str = "",
) -> GroundServicesManager:
    """
    Create a ground services manager for an airport.

    Args:
        airport_icao: Airport ICAO code
        terminal: Terminal identifier (if managing specific terminal)

    Returns:
        Configured GroundServicesManager
    """
    return GroundServicesManager(
        airport_icao=airport_icao,
        terminal=terminal,
    )


def create_default_service_provider(
    name: str,
    num_belt_loaders: int = 5,
    num_fuel_trucks: int = 3,
    num_tugs: int = 4,
) -> ServiceProvider:
    """
    Create a default service provider with basic equipment.

    Args:
        name: Provider name
        num_belt_loaders: Number of belt loaders
        num_fuel_trucks: Number of fuel trucks
        num_tugs: Number of pushback tugs

    Returns:
        Configured ServiceProvider
    """
    provider = ServiceProvider(
        name=name,
        provides_ramp=True,
        provides_fueling=True,
    )

    # Add belt loaders
    for i in range(num_belt_loaders):
        equipment = GroundEquipment(
            equipment_type=EquipmentType.BELT_LOADER,
            equipment_number=f"BL-{i+1:02d}",
        )
        provider.add_equipment(equipment)

    # Add fuel trucks
    for i in range(num_fuel_trucks):
        equipment = GroundEquipment(
            equipment_type=EquipmentType.FUEL_TRUCK,
            equipment_number=f"FT-{i+1:02d}",
        )
        provider.add_equipment(equipment)

    # Add pushback tugs
    for i in range(num_tugs):
        equipment = GroundEquipment(
            equipment_type=EquipmentType.PUSHBACK_TUG,
            equipment_number=f"TUG-{i+1:02d}",
        )
        provider.add_equipment(equipment)

    return provider
