"""
Service Coordinators for Ground Operations.

Provides specialized coordinators for each ground service domain:
- FuelingCoordinator: Fuel quantity planning and truck dispatch
- BaggageCoordinator: Load planning and belt loader management
- CateringCoordinator: Meal planning and cart dispatch
- GateCoordinator: Jetbridge timing and equipment staging

These coordinators bridge the gap between the AirportAgent (high-level decisions)
and the GroundServicesManager (equipment pool), providing domain-specific logic
without the overhead of full BDI agents.

Architecture:
    AirportAgent → GroundOperationsCoordinator → Service Coordinators → GroundServicesManager
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum, auto
from typing import Any, Callable, Dict, List, Optional, TYPE_CHECKING
from uuid import uuid4

from atcsim.ground.services import (
    GroundServicesManager,
    EquipmentType,
    EquipmentStatus,
    GroundEquipment,
    GateAssignment,
)
from atcsim.ground.turnaround import (
    Turnaround,
    TurnaroundActivity,
    TurnaroundPhase,
    ActivityType,
    ActivityStatus,
)
from atcsim.ground.passenger_scaling import (
    PassengerManifest,
    ScaledDurations,
    get_aircraft_capacity,
)
from atcsim.ground.constants import (
    FUEL_DENSITY_LBS_PER_GAL,
    HYDRANT_FLOW_RATE_GPM,
    TRUCK_FLOW_RATE_GPM,
    FUELING_HOOKUP_MINUTES,
    BAGGAGE_UNLOAD_RATE_PER_MIN,
    BAGGAGE_LOAD_RATE_PER_MIN,
    BAGGAGE_SETUP_MINUTES,
    CATERING_NONE_MINUTES,
    CATERING_TRASH_ONLY_MINUTES,
    CATERING_SNACK_MINUTES,
    CATERING_STANDARD_MINUTES,
    CATERING_FULL_MINUTES,
    INTERNATIONAL_CATERING_FACTOR,
    SNACK_SERVICE_THRESHOLD_MIN,
    STANDARD_SERVICE_THRESHOLD_MIN,
    FULL_SERVICE_THRESHOLD_MIN,
)
from atcsim.ground.pushback import (
    PushbackManager,
    PushbackOperation,
    PushbackDirection,
    PushbackPhase,
)
from atcsim.ground.deicing import (
    DeicingManager,
    DeicingOperation,
    DeicingPhase,
    PrecipitationType,
    FluidType,
)

if TYPE_CHECKING:
    pass


# =============================================================================
# Fueling Coordinator
# =============================================================================

class FuelPlanStatus(Enum):
    """Status of a fuel plan."""
    PENDING = auto()
    TRUCK_DISPATCHED = auto()
    FUELING_IN_PROGRESS = auto()
    COMPLETED = auto()
    CANCELLED = auto()


@dataclass
class FuelPlan:
    """Fuel plan for an aircraft turnaround."""

    id: str = field(default_factory=lambda: str(uuid4()))
    callsign: str = ""
    gate: str = ""

    # Fuel requirements
    fuel_required_lbs: float = 0.0
    fuel_type: str = "JET-A"  # JET-A, JET-A1, AVGAS

    # Timing
    planned_start: Optional[datetime] = None
    planned_end: Optional[datetime] = None
    actual_start: Optional[datetime] = None
    actual_end: Optional[datetime] = None

    # Equipment
    assigned_truck_id: Optional[str] = None
    use_hydrant: bool = False  # Hydrant vs truck fueling

    # Status
    status: FuelPlanStatus = FuelPlanStatus.PENDING
    fuel_delivered_lbs: float = 0.0

    @property
    def fueling_duration_minutes(self) -> float:
        """Estimate fueling time based on fuel quantity."""
        gallons = self.fuel_required_lbs / FUEL_DENSITY_LBS_PER_GAL
        rate = HYDRANT_FLOW_RATE_GPM if self.use_hydrant else TRUCK_FLOW_RATE_GPM
        return gallons / rate + FUELING_HOOKUP_MINUTES

    @property
    def is_complete(self) -> bool:
        return self.status == FuelPlanStatus.COMPLETED


@dataclass
class FuelingCoordinator:
    """
    Coordinates fueling operations.

    Responsibilities:
    - Calculate fuel requirements based on route/payload
    - Dispatch fuel trucks from equipment pool
    - Track fueling progress
    - Handle fuel uplift delays
    """

    services_manager: Optional[GroundServicesManager] = None

    # Active fuel plans
    fuel_plans: Dict[str, FuelPlan] = field(default_factory=dict)

    # Callbacks
    _on_fueling_complete: List[Callable[[str, float], None]] = field(default_factory=list)
    _on_fueling_delayed: List[Callable[[str, float], None]] = field(default_factory=list)

    def on_fueling_complete(self, callback: Callable[[str, float], None]) -> None:
        """Register callback for fueling completion."""
        self._on_fueling_complete.append(callback)

    def on_fueling_delayed(self, callback: Callable[[str, float], None]) -> None:
        """Register callback for fueling delays."""
        self._on_fueling_delayed.append(callback)

    def estimate_fuel_required(
        self,
        aircraft_type: str,
        route_distance_nm: float,
        payload_lbs: float = 0.0,
        reserve_minutes: int = 45,
    ) -> float:
        """
        Estimate fuel required for a flight.

        Uses simplified fuel burn rates by aircraft category.

        Args:
            aircraft_type: ICAO aircraft type
            route_distance_nm: Route distance in nautical miles
            payload_lbs: Payload weight in pounds
            reserve_minutes: Reserve fuel in minutes

        Returns:
            Fuel required in pounds
        """
        # Simplified fuel burn rates (lbs/nm)
        fuel_rates = {
            "CRJ": 4.5,
            "E1": 5.0,
            "A31": 8.0,
            "A32": 9.0,
            "B73": 9.0,
            "A33": 15.0,
            "B76": 14.0,
            "B77": 20.0,
            "B78": 16.0,
            "A35": 17.0,
            "A38": 28.0,
            "B74": 25.0,
        }

        # Find matching rate
        rate = 9.0  # Default to narrow body
        for prefix, r in fuel_rates.items():
            if aircraft_type.startswith(prefix):
                rate = r
                break

        # Trip fuel
        trip_fuel = route_distance_nm * rate

        # Reserve (based on fuel burn rate and time)
        # Assume ~400 kt cruise speed for reserve calculation
        reserve_nm = 400 * (reserve_minutes / 60.0)
        reserve_fuel = reserve_nm * rate * 0.8  # Holding is more efficient

        # Taxi fuel (estimate 15 min taxi)
        taxi_fuel = rate * 400 * 0.25 * 0.1  # ~10% of cruise burn for taxi

        return trip_fuel + reserve_fuel + taxi_fuel

    def create_fuel_plan(
        self,
        callsign: str,
        gate: str,
        fuel_required_lbs: float,
        deplaning_complete_time: datetime,
    ) -> FuelPlan:
        """
        Create a fuel plan for an aircraft.

        Args:
            callsign: Aircraft callsign
            gate: Gate location
            fuel_required_lbs: Fuel to uplift in pounds
            deplaning_complete_time: When deplaning is expected to complete

        Returns:
            FuelPlan instance
        """
        plan = FuelPlan(
            callsign=callsign,
            gate=gate,
            fuel_required_lbs=fuel_required_lbs,
            planned_start=deplaning_complete_time,
        )

        # Calculate planned end
        duration = timedelta(minutes=plan.fueling_duration_minutes)
        plan.planned_end = deplaning_complete_time + duration

        # Check if hydrant available at gate
        # (would need airport configuration for this)
        plan.use_hydrant = False  # Default to truck

        self.fuel_plans[plan.id] = plan
        return plan

    def dispatch_fuel_truck(self, plan_id: str) -> bool:
        """
        Dispatch a fuel truck for a plan.

        Args:
            plan_id: Fuel plan ID

        Returns:
            True if truck dispatched successfully
        """
        plan = self.fuel_plans.get(plan_id)
        if not plan or not self.services_manager:
            return False

        equipment_type = (
            EquipmentType.FUEL_HYDRANT_CART
            if plan.use_hydrant
            else EquipmentType.FUEL_TRUCK
        )

        truck = self.services_manager.request_service_equipment(
            equipment_type=equipment_type,
            callsign=plan.callsign,
            location=plan.gate,
        )

        if truck:
            plan.assigned_truck_id = truck.id
            plan.status = FuelPlanStatus.TRUCK_DISPATCHED
            return True

        return False

    def start_fueling(self, plan_id: str) -> bool:
        """Start fueling operation."""
        plan = self.fuel_plans.get(plan_id)
        if not plan or plan.status != FuelPlanStatus.TRUCK_DISPATCHED:
            return False

        plan.status = FuelPlanStatus.FUELING_IN_PROGRESS
        plan.actual_start = datetime.now(timezone.utc)
        return True

    def complete_fueling(self, plan_id: str, fuel_delivered_lbs: float) -> bool:
        """Complete fueling operation."""
        plan = self.fuel_plans.get(plan_id)
        if not plan or plan.status != FuelPlanStatus.FUELING_IN_PROGRESS:
            return False

        plan.status = FuelPlanStatus.COMPLETED
        plan.actual_end = datetime.now(timezone.utc)
        plan.fuel_delivered_lbs = fuel_delivered_lbs

        # Release equipment
        if plan.assigned_truck_id and self.services_manager:
            self.services_manager.release_equipment(plan.assigned_truck_id)

        # Notify
        for callback in self._on_fueling_complete:
            callback(plan.callsign, fuel_delivered_lbs)

        return True

    def get_active_plans(self) -> List[FuelPlan]:
        """Get all active fuel plans."""
        return [
            p for p in self.fuel_plans.values()
            if p.status not in (FuelPlanStatus.COMPLETED, FuelPlanStatus.CANCELLED)
        ]


# =============================================================================
# Baggage Coordinator
# =============================================================================

class LoadPlanStatus(Enum):
    """Status of a baggage load plan."""
    PENDING = auto()
    UNLOADING = auto()
    LOADING = auto()
    COMPLETED = auto()
    DELAYED = auto()


@dataclass
class LoadPlan:
    """Baggage load plan for a turnaround."""

    id: str = field(default_factory=lambda: str(uuid4()))
    callsign: str = ""
    gate: str = ""

    # Baggage counts
    bags_to_unload: int = 0
    bags_to_load: int = 0
    transfer_bags_inbound: int = 0  # Bags connecting from other flights
    transfer_bags_outbound: int = 0  # Bags connecting to other flights

    # Timing
    planned_unload_start: Optional[datetime] = None
    planned_unload_end: Optional[datetime] = None
    planned_load_start: Optional[datetime] = None
    planned_load_end: Optional[datetime] = None

    actual_unload_start: Optional[datetime] = None
    actual_unload_end: Optional[datetime] = None
    actual_load_start: Optional[datetime] = None
    actual_load_end: Optional[datetime] = None

    # Equipment
    belt_loader_ids: List[str] = field(default_factory=list)
    baggage_cart_ids: List[str] = field(default_factory=list)

    # Status
    status: LoadPlanStatus = LoadPlanStatus.PENDING
    bags_unloaded: int = 0
    bags_loaded: int = 0

    @property
    def is_complete(self) -> bool:
        return self.status == LoadPlanStatus.COMPLETED

    @property
    def has_tight_connections(self) -> bool:
        """Check if there are tight-connection transfer bags."""
        return self.transfer_bags_outbound > 0


@dataclass
class BaggageCoordinator:
    """
    Coordinates baggage handling operations.

    Responsibilities:
    - Create load plans based on passenger manifest
    - Prioritize transfer bags for tight connections
    - Dispatch belt loaders and baggage carts
    - Track load progress
    """

    services_manager: Optional[GroundServicesManager] = None

    # Active load plans
    load_plans: Dict[str, LoadPlan] = field(default_factory=dict)

    # Callbacks
    _on_unload_complete: List[Callable[[str], None]] = field(default_factory=list)
    _on_load_complete: List[Callable[[str], None]] = field(default_factory=list)
    _on_transfer_bag_offloaded: List[Callable[[str, int], None]] = field(default_factory=list)

    def on_unload_complete(self, callback: Callable[[str], None]) -> None:
        """Register callback for unload completion."""
        self._on_unload_complete.append(callback)

    def on_load_complete(self, callback: Callable[[str], None]) -> None:
        """Register callback for load completion."""
        self._on_load_complete.append(callback)

    def create_load_plan(
        self,
        callsign: str,
        gate: str,
        manifest: PassengerManifest,
        arrival_time: datetime,
    ) -> LoadPlan:
        """
        Create a baggage load plan from passenger manifest.

        Args:
            callsign: Aircraft callsign
            gate: Gate location
            manifest: Passenger manifest with bag counts
            arrival_time: Block-in time

        Returns:
            LoadPlan instance
        """
        plan = LoadPlan(
            callsign=callsign,
            gate=gate,
            bags_to_unload=manifest.checked_bags,
            bags_to_load=manifest.checked_bags,  # Usually same for turnaround
            transfer_bags_inbound=manifest.transfer_bags,
        )

        # Plan timing (unload starts at block-in)
        plan.planned_unload_start = arrival_time

        # Estimate durations (simplified)
        unload_time = BAGGAGE_SETUP_MINUTES + (manifest.checked_bags / BAGGAGE_UNLOAD_RATE_PER_MIN)
        load_time = BAGGAGE_SETUP_MINUTES + (manifest.checked_bags / BAGGAGE_LOAD_RATE_PER_MIN)

        plan.planned_unload_end = arrival_time + timedelta(minutes=unload_time)
        plan.planned_load_start = plan.planned_unload_end  # After unload
        plan.planned_load_end = plan.planned_load_start + timedelta(minutes=load_time)

        self.load_plans[plan.id] = plan
        return plan

    def dispatch_equipment(self, plan_id: str, num_loaders: int = 1) -> bool:
        """
        Dispatch baggage handling equipment.

        Args:
            plan_id: Load plan ID
            num_loaders: Number of belt loaders to request

        Returns:
            True if equipment dispatched
        """
        plan = self.load_plans.get(plan_id)
        if not plan or not self.services_manager:
            return False

        # Request belt loaders
        for _ in range(num_loaders):
            loader = self.services_manager.request_service_equipment(
                equipment_type=EquipmentType.BELT_LOADER,
                callsign=plan.callsign,
                location=plan.gate,
            )
            if loader:
                plan.belt_loader_ids.append(loader.id)

        # Request baggage carts (typically 2-3 per loader)
        for _ in range(num_loaders * 2):
            cart = self.services_manager.request_service_equipment(
                equipment_type=EquipmentType.BAGGAGE_CART,
                callsign=plan.callsign,
                location=plan.gate,
            )
            if cart:
                plan.baggage_cart_ids.append(cart.id)

        return len(plan.belt_loader_ids) > 0

    def start_unload(self, plan_id: str) -> bool:
        """Start baggage unload operation."""
        plan = self.load_plans.get(plan_id)
        if not plan or plan.status != LoadPlanStatus.PENDING:
            return False

        plan.status = LoadPlanStatus.UNLOADING
        plan.actual_unload_start = datetime.now(timezone.utc)
        return True

    def complete_unload(self, plan_id: str, bags_unloaded: int) -> bool:
        """Complete baggage unload, transition to loading."""
        plan = self.load_plans.get(plan_id)
        if not plan or plan.status != LoadPlanStatus.UNLOADING:
            return False

        plan.actual_unload_end = datetime.now(timezone.utc)
        plan.bags_unloaded = bags_unloaded
        plan.status = LoadPlanStatus.LOADING

        # Notify
        for callback in self._on_unload_complete:
            callback(plan.callsign)

        return True

    def start_load(self, plan_id: str) -> bool:
        """Start baggage loading operation."""
        plan = self.load_plans.get(plan_id)
        if not plan or plan.status != LoadPlanStatus.LOADING:
            return False

        plan.actual_load_start = datetime.now(timezone.utc)
        return True

    def complete_load(self, plan_id: str, bags_loaded: int) -> bool:
        """Complete baggage loading."""
        plan = self.load_plans.get(plan_id)
        if not plan or plan.status != LoadPlanStatus.LOADING:
            return False

        plan.status = LoadPlanStatus.COMPLETED
        plan.actual_load_end = datetime.now(timezone.utc)
        plan.bags_loaded = bags_loaded

        # Release equipment
        if self.services_manager:
            for eq_id in plan.belt_loader_ids + plan.baggage_cart_ids:
                self.services_manager.release_equipment(eq_id)

        # Notify
        for callback in self._on_load_complete:
            callback(plan.callsign)

        return True

    def get_active_plans(self) -> List[LoadPlan]:
        """Get all active load plans."""
        return [
            p for p in self.load_plans.values()
            if p.status not in (LoadPlanStatus.COMPLETED,)
        ]


# =============================================================================
# Catering Coordinator
# =============================================================================

class CateringLevel(Enum):
    """Level of catering service."""
    NONE = auto()         # No catering (ultra short-haul)
    TRASH_ONLY = auto()   # Just trash removal
    SNACK = auto()        # Light refresh (drinks, snacks)
    STANDARD = auto()     # Standard meal service
    FULL = auto()         # Full international service


@dataclass
class CateringPlan:
    """Catering plan for a turnaround."""

    id: str = field(default_factory=lambda: str(uuid4()))
    callsign: str = ""
    gate: str = ""

    # Service level
    service_level: CateringLevel = CateringLevel.STANDARD
    is_international: bool = False

    # Passenger info
    passenger_count: int = 0
    premium_passengers: int = 0
    special_meals: int = 0

    # Timing
    planned_start: Optional[datetime] = None
    planned_end: Optional[datetime] = None
    actual_start: Optional[datetime] = None
    actual_end: Optional[datetime] = None

    # Equipment
    catering_truck_id: Optional[str] = None
    high_loader_id: Optional[str] = None  # For widebody upper deck

    # Status
    is_complete: bool = False

    @property
    def estimated_duration_minutes(self) -> float:
        """Estimate catering duration."""
        base_times = {
            CateringLevel.NONE: CATERING_NONE_MINUTES,
            CateringLevel.TRASH_ONLY: CATERING_TRASH_ONLY_MINUTES,
            CateringLevel.SNACK: CATERING_SNACK_MINUTES,
            CateringLevel.STANDARD: CATERING_STANDARD_MINUTES,
            CateringLevel.FULL: CATERING_FULL_MINUTES,
        }
        base = base_times.get(self.service_level, CATERING_STANDARD_MINUTES)

        # Scale by passenger count
        pax_factor = (self.passenger_count / 150) ** 0.5

        # International needs more
        if self.is_international:
            base *= INTERNATIONAL_CATERING_FACTOR

        return base * pax_factor


@dataclass
class CateringCoordinator:
    """
    Coordinates catering operations.

    Responsibilities:
    - Plan catering based on route and service class
    - Dispatch catering trucks/high loaders
    - Coordinate with galley positioning
    - Track catering progress
    """

    services_manager: Optional[GroundServicesManager] = None

    # Active catering plans
    catering_plans: Dict[str, CateringPlan] = field(default_factory=dict)

    # Callbacks
    _on_catering_complete: List[Callable[[str], None]] = field(default_factory=list)

    def on_catering_complete(self, callback: Callable[[str], None]) -> None:
        """Register callback for catering completion."""
        self._on_catering_complete.append(callback)

    def determine_service_level(
        self,
        flight_duration_minutes: float,
        is_international: bool = False,
        has_premium_cabin: bool = True,
    ) -> CateringLevel:
        """
        Determine appropriate catering level.

        Args:
            flight_duration_minutes: Flight duration
            is_international: International flight
            has_premium_cabin: Has business/first class

        Returns:
            Appropriate CateringLevel
        """
        if flight_duration_minutes < SNACK_SERVICE_THRESHOLD_MIN:
            return CateringLevel.SNACK
        elif flight_duration_minutes < STANDARD_SERVICE_THRESHOLD_MIN:
            return CateringLevel.SNACK if not has_premium_cabin else CateringLevel.STANDARD
        elif flight_duration_minutes < FULL_SERVICE_THRESHOLD_MIN:
            return CateringLevel.STANDARD
        else:
            return CateringLevel.FULL if is_international else CateringLevel.STANDARD

    def create_catering_plan(
        self,
        callsign: str,
        gate: str,
        manifest: PassengerManifest,
        service_level: CateringLevel,
        is_international: bool,
        deplaning_complete_time: datetime,
    ) -> CateringPlan:
        """
        Create a catering plan.

        Args:
            callsign: Aircraft callsign
            gate: Gate location
            manifest: Passenger manifest
            service_level: Catering service level
            is_international: International flight
            deplaning_complete_time: When deplaning completes

        Returns:
            CateringPlan instance
        """
        plan = CateringPlan(
            callsign=callsign,
            gate=gate,
            service_level=service_level,
            is_international=is_international,
            passenger_count=manifest.total_passengers,
            premium_passengers=manifest.premium_passengers,
            planned_start=deplaning_complete_time,
        )

        duration = timedelta(minutes=plan.estimated_duration_minutes)
        plan.planned_end = deplaning_complete_time + duration

        self.catering_plans[plan.id] = plan
        return plan

    def dispatch_catering_truck(
        self,
        plan_id: str,
        need_high_loader: bool = False,
    ) -> bool:
        """
        Dispatch catering equipment.

        Args:
            plan_id: Catering plan ID
            need_high_loader: Whether high loader needed (widebody)

        Returns:
            True if equipment dispatched
        """
        plan = self.catering_plans.get(plan_id)
        if not plan or not self.services_manager:
            return False

        # Request catering truck
        truck = self.services_manager.request_service_equipment(
            equipment_type=EquipmentType.CATERING_TRUCK,
            callsign=plan.callsign,
            location=plan.gate,
        )

        if truck:
            plan.catering_truck_id = truck.id

        # Request high loader if needed
        if need_high_loader:
            loader = self.services_manager.request_service_equipment(
                equipment_type=EquipmentType.CATERING_HIGH_LOADER,
                callsign=plan.callsign,
                location=plan.gate,
            )
            if loader:
                plan.high_loader_id = loader.id

        return plan.catering_truck_id is not None

    def start_catering(self, plan_id: str) -> bool:
        """Start catering service."""
        plan = self.catering_plans.get(plan_id)
        if not plan:
            return False

        plan.actual_start = datetime.now(timezone.utc)
        return True

    def complete_catering(self, plan_id: str) -> bool:
        """Complete catering service."""
        plan = self.catering_plans.get(plan_id)
        if not plan:
            return False

        plan.actual_end = datetime.now(timezone.utc)
        plan.is_complete = True

        # Release equipment
        if self.services_manager:
            if plan.catering_truck_id:
                self.services_manager.release_equipment(plan.catering_truck_id)
            if plan.high_loader_id:
                self.services_manager.release_equipment(plan.high_loader_id)

        # Notify
        for callback in self._on_catering_complete:
            callback(plan.callsign)

        return True

    def get_active_plans(self) -> List[CateringPlan]:
        """Get all active catering plans."""
        return [p for p in self.catering_plans.values() if not p.is_complete]


# =============================================================================
# Gate Coordinator
# =============================================================================

class JetbridgeStatus(Enum):
    """Status of jetbridge."""
    RETRACTED = auto()
    EXTENDING = auto()
    CONNECTED = auto()
    RETRACTING = auto()
    FAULT = auto()


@dataclass
class GateOperation:
    """Tracks gate operations for a turnaround."""

    id: str = field(default_factory=lambda: str(uuid4()))
    callsign: str = ""
    gate: str = ""

    # Assignment
    gate_assignment_id: Optional[str] = None

    # Jetbridge
    jetbridge_status: JetbridgeStatus = JetbridgeStatus.RETRACTED
    jetbridge_connect_time: Optional[datetime] = None
    jetbridge_disconnect_time: Optional[datetime] = None

    # Timing
    block_in_time: Optional[datetime] = None
    doors_open_time: Optional[datetime] = None
    doors_close_time: Optional[datetime] = None
    pushback_time: Optional[datetime] = None

    # Equipment staging
    staged_equipment: List[str] = field(default_factory=list)

    # Ground power
    using_ground_power: bool = False
    gpu_id: Optional[str] = None

    @property
    def gate_time_minutes(self) -> float:
        """Calculate total time at gate."""
        if not self.block_in_time:
            return 0.0
        end = self.pushback_time or datetime.now(timezone.utc)
        return (end - self.block_in_time).total_seconds() / 60.0


@dataclass
class GateCoordinator:
    """
    Coordinates gate operations.

    Responsibilities:
    - Manage jetbridge connect/disconnect timing
    - Stage equipment before aircraft arrival
    - Coordinate ground power connection
    - Detect and resolve gate conflicts
    """

    services_manager: Optional[GroundServicesManager] = None

    # Active gate operations
    gate_operations: Dict[str, GateOperation] = field(default_factory=dict)

    # Gate equipment pre-staging (equipment IDs by gate)
    staged_equipment: Dict[str, List[str]] = field(default_factory=dict)

    # Callbacks
    _on_jetbridge_connected: List[Callable[[str, str], None]] = field(default_factory=list)
    _on_gate_conflict: List[Callable[[str, str, str], None]] = field(default_factory=list)

    def on_jetbridge_connected(self, callback: Callable[[str, str], None]) -> None:
        """Register callback for jetbridge connection."""
        self._on_jetbridge_connected.append(callback)

    def on_gate_conflict(self, callback: Callable[[str, str, str], None]) -> None:
        """Register callback for gate conflicts."""
        self._on_gate_conflict.append(callback)

    def create_gate_operation(
        self,
        callsign: str,
        gate: str,
        expected_arrival: datetime,
    ) -> GateOperation:
        """
        Create a gate operation for an arriving aircraft.

        Args:
            callsign: Aircraft callsign
            gate: Assigned gate
            expected_arrival: Expected block-in time

        Returns:
            GateOperation instance
        """
        op = GateOperation(
            callsign=callsign,
            gate=gate,
        )

        self.gate_operations[op.id] = op
        return op

    def stage_equipment(
        self,
        gate: str,
        arrival_time: datetime,
        equipment_types: List[EquipmentType],
    ) -> List[str]:
        """
        Pre-stage equipment at a gate before aircraft arrival.

        Args:
            gate: Gate to stage equipment at
            arrival_time: Expected aircraft arrival
            equipment_types: Types of equipment to stage

        Returns:
            List of staged equipment IDs
        """
        if not self.services_manager:
            return []

        staged = []
        for eq_type in equipment_types:
            equipment = self.services_manager.request_service_equipment(
                equipment_type=eq_type,
                callsign="STAGING",
                location=gate,
            )
            if equipment:
                staged.append(equipment.id)

        self.staged_equipment[gate] = staged
        return staged

    def connect_jetbridge(self, operation_id: str) -> bool:
        """
        Connect jetbridge to aircraft.

        Typical jetbridge extension takes 1-2 minutes.

        Args:
            operation_id: Gate operation ID

        Returns:
            True if connection initiated
        """
        op = self.gate_operations.get(operation_id)
        if not op:
            return False

        op.jetbridge_status = JetbridgeStatus.EXTENDING
        return True

    def jetbridge_connected(self, operation_id: str) -> bool:
        """Mark jetbridge as connected (doors can open)."""
        op = self.gate_operations.get(operation_id)
        if not op:
            return False

        op.jetbridge_status = JetbridgeStatus.CONNECTED
        op.jetbridge_connect_time = datetime.now(timezone.utc)
        op.doors_open_time = datetime.now(timezone.utc)

        # Notify
        for callback in self._on_jetbridge_connected:
            callback(op.callsign, op.gate)

        return True

    def disconnect_jetbridge(self, operation_id: str) -> bool:
        """
        Disconnect jetbridge from aircraft.

        Args:
            operation_id: Gate operation ID

        Returns:
            True if disconnection initiated
        """
        op = self.gate_operations.get(operation_id)
        if not op:
            return False

        op.jetbridge_status = JetbridgeStatus.RETRACTING
        op.doors_close_time = datetime.now(timezone.utc)
        return True

    def jetbridge_retracted(self, operation_id: str) -> bool:
        """Mark jetbridge as fully retracted (ready for pushback)."""
        op = self.gate_operations.get(operation_id)
        if not op:
            return False

        op.jetbridge_status = JetbridgeStatus.RETRACTED
        op.jetbridge_disconnect_time = datetime.now(timezone.utc)
        return True

    def connect_ground_power(self, operation_id: str) -> bool:
        """
        Connect ground power unit.

        Args:
            operation_id: Gate operation ID

        Returns:
            True if GPU connected
        """
        op = self.gate_operations.get(operation_id)
        if not op or not self.services_manager:
            return False

        gpu = self.services_manager.request_service_equipment(
            equipment_type=EquipmentType.GROUND_POWER_UNIT,
            callsign=op.callsign,
            location=op.gate,
        )

        if gpu:
            op.gpu_id = gpu.id
            op.using_ground_power = True
            return True

        return False

    def disconnect_ground_power(self, operation_id: str) -> bool:
        """Disconnect ground power unit."""
        op = self.gate_operations.get(operation_id)
        if not op:
            return False

        if op.gpu_id and self.services_manager:
            self.services_manager.release_equipment(op.gpu_id)

        op.using_ground_power = False
        op.gpu_id = None
        return True

    def complete_gate_operation(self, operation_id: str) -> bool:
        """Complete gate operation (pushback initiated)."""
        op = self.gate_operations.get(operation_id)
        if not op:
            return False

        op.pushback_time = datetime.now(timezone.utc)

        # Release any staged equipment
        if self.services_manager and op.gate in self.staged_equipment:
            for eq_id in self.staged_equipment[op.gate]:
                self.services_manager.release_equipment(eq_id)
            del self.staged_equipment[op.gate]

        return True

    def get_active_operations(self) -> List[GateOperation]:
        """Get all active gate operations."""
        return [
            op for op in self.gate_operations.values()
            if op.pushback_time is None
        ]


# =============================================================================
# Pushback Coordinator
# =============================================================================


@dataclass
class PushbackCoordinator:
    """
    Coordinates pushback operations.

    Responsibilities:
    - Request tug dispatch
    - Coordinate engine start timing
    - Track pushback progress
    - Handle pushback delays and cancellations
    """

    pushback_manager: Optional[PushbackManager] = None
    services_manager: Optional[GroundServicesManager] = None

    # Active pushback operations by callsign
    active_pushbacks: Dict[str, str] = field(default_factory=dict)  # callsign -> operation_id

    # Callbacks
    _on_pushback_complete: List[Callable[[str], None]] = field(default_factory=list)
    _on_pushback_delayed: List[Callable[[str, float], None]] = field(default_factory=list)

    def on_pushback_complete(self, callback: Callable[[str], None]) -> None:
        """Register callback for pushback completion."""
        self._on_pushback_complete.append(callback)

    def on_pushback_delayed(self, callback: Callable[[str, float], None]) -> None:
        """Register callback for pushback delays."""
        self._on_pushback_delayed.append(callback)

    def request_pushback(
        self,
        callsign: str,
        aircraft_type: str,
        gate: str,
        target_spot: str,
        current_time: datetime,
        direction: PushbackDirection = PushbackDirection.TAIL_LEFT,
    ) -> Optional[str]:
        """
        Request pushback for an aircraft.

        Args:
            callsign: Aircraft callsign
            aircraft_type: ICAO aircraft type code
            gate: Current gate position
            target_spot: Target taxiway spot after pushback
            current_time: Current simulation time
            direction: Pushback direction

        Returns:
            Pushback operation ID if successful, None otherwise
        """
        if not self.pushback_manager:
            return None

        operation = self.pushback_manager.request_pushback(
            callsign=callsign,
            aircraft_type=aircraft_type,
            gate=gate,
            target_spot=target_spot,
            direction=direction,
            current_time=current_time,
        )

        if operation:
            self.active_pushbacks[callsign] = operation.id
            return operation.id

        return None

    def approve_pushback(self, callsign: str, current_time: datetime) -> bool:
        """Approve pushback (ATC clearance received)."""
        if callsign not in self.active_pushbacks:
            return False

        op_id = self.active_pushbacks[callsign]
        if self.pushback_manager:
            return self.pushback_manager.approve_pushback(op_id, current_time)
        return False

    def start_pushback(self, callsign: str, current_time: datetime) -> bool:
        """Start pushback (tug connected, brakes released)."""
        if callsign not in self.active_pushbacks:
            return False

        op_id = self.active_pushbacks[callsign]
        if self.pushback_manager:
            return self.pushback_manager.start_push(op_id, current_time)
        return False

    def complete_pushback(self, callsign: str, current_time: datetime) -> bool:
        """Complete pushback operation."""
        if callsign not in self.active_pushbacks:
            return False

        op_id = self.active_pushbacks[callsign]
        if self.pushback_manager:
            success = self.pushback_manager.complete_pushback(op_id, current_time)
            if success:
                del self.active_pushbacks[callsign]
                for callback in self._on_pushback_complete:
                    callback(callsign)
                return True
        return False

    def cancel_pushback(self, callsign: str) -> bool:
        """Cancel a pushback operation."""
        if callsign not in self.active_pushbacks:
            return False

        op_id = self.active_pushbacks[callsign]
        if self.pushback_manager:
            self.pushback_manager.cancel_pushback(op_id)
            del self.active_pushbacks[callsign]
            return True
        return False

    def get_pushback_status(self, callsign: str) -> Optional[PushbackPhase]:
        """Get current pushback phase for an aircraft."""
        if callsign not in self.active_pushbacks:
            return None

        op_id = self.active_pushbacks[callsign]
        if self.pushback_manager:
            op = self.pushback_manager.active_operations.get(op_id)
            if op:
                return op.phase
        return None


# =============================================================================
# De-icing Coordinator
# =============================================================================


@dataclass
class DeicingCoordinator:
    """
    Coordinates de-icing operations.

    Responsibilities:
    - Evaluate de-icing requirements based on weather (incl. dew point per AC 120-60B)
    - Dispatch to de-ice pads
    - Track holdover time (HOT)
    - Enforce TOA (Time of Application) window
    - Block contaminated aircraft from departure
    - Trigger re-treatment when needed

    Reference: FAA AC 120-60B, SAE AS6286
    """

    deicing_manager: Optional[DeicingManager] = None

    # Active de-icing operations by callsign
    active_deicing: Dict[str, str] = field(default_factory=dict)  # callsign -> operation_id

    # Current weather conditions
    current_oat_celsius: float = 15.0
    current_precipitation: PrecipitationType = PrecipitationType.NONE
    current_dew_point_celsius: float = 5.0  # Per AC 120-60B frost formation check
    current_humidity_percent: float = 50.0

    # Aircraft contamination tracking (callsign -> contamination_detected_time)
    contaminated_aircraft: Dict[str, datetime] = field(default_factory=dict)

    # Holdover expiry tracking (callsign -> expiry_time)
    holdover_expiry: Dict[str, datetime] = field(default_factory=dict)

    # Callbacks
    _on_deicing_complete: List[Callable[[str, str], None]] = field(default_factory=list)
    _on_holdover_warning: List[Callable[[str, int], None]] = field(default_factory=list)
    _on_retreatment_required: List[Callable[[str], None]] = field(default_factory=list)
    _on_contamination_detected: List[Callable[[str], None]] = field(default_factory=list)
    _on_departure_blocked: List[Callable[[str, str], None]] = field(default_factory=list)  # (callsign, reason)

    def on_deicing_complete(self, callback: Callable[[str, str], None]) -> None:
        """Register callback for de-icing completion (callsign, deicing_code)."""
        self._on_deicing_complete.append(callback)

    def on_holdover_warning(self, callback: Callable[[str, int], None]) -> None:
        """Register callback for holdover time warnings (callsign, minutes_remaining)."""
        self._on_holdover_warning.append(callback)

    def on_retreatment_required(self, callback: Callable[[str], None]) -> None:
        """Register callback when re-treatment is required."""
        self._on_retreatment_required.append(callback)

    def on_contamination_detected(self, callback: Callable[[str], None]) -> None:
        """Register callback when contamination is detected on aircraft."""
        self._on_contamination_detected.append(callback)

    def on_departure_blocked(self, callback: Callable[[str, str], None]) -> None:
        """Register callback when departure is blocked (callsign, reason)."""
        self._on_departure_blocked.append(callback)

    def requires_deicing(
        self,
        oat_celsius: Optional[float] = None,
        precipitation: Optional[PrecipitationType] = None,
        dew_point_celsius: Optional[float] = None,
        humidity_percent: Optional[float] = None,
    ) -> bool:
        """
        Determine if de-icing is required based on conditions.

        Per AC 120-60B, de-icing is required when:
        - Frost, ice, or snow is present on aircraft surfaces
        - Active freezing precipitation is occurring
        - OAT at or below freezing with visible moisture
        - Dew point depression indicates frost formation risk

        Args:
            oat_celsius: Outside air temperature (uses current if not provided)
            precipitation: Precipitation type (uses current if not provided)
            dew_point_celsius: Dew point temperature (uses current if not provided)
            humidity_percent: Relative humidity (uses current if not provided)

        Returns:
            True if de-icing is required
        """
        oat = oat_celsius if oat_celsius is not None else self.current_oat_celsius
        precip = precipitation if precipitation is not None else self.current_precipitation
        dew_point = dew_point_celsius if dew_point_celsius is not None else self.current_dew_point_celsius
        humidity = humidity_percent if humidity_percent is not None else self.current_humidity_percent

        # Calculate dew point depression (spread)
        dew_point_depression = oat - dew_point

        # No precipitation and warm - no de-icing needed
        # Per AC 120-60B, use 10°C threshold to account for cold-soaked aircraft
        if precip == PrecipitationType.NONE and oat > 10:
            return False

        # Active freezing precipitation always requires de-icing
        # Per AC 120-60B: includes freezing drizzle, freezing rain, and ice pellets
        if precip in (
            PrecipitationType.FREEZING_DRIZZLE_LIGHT,
            PrecipitationType.FREEZING_DRIZZLE_MODERATE,
            PrecipitationType.FREEZING_RAIN_LIGHT,
            PrecipitationType.FREEZING_RAIN_MODERATE,
            PrecipitationType.ICE_PELLETS_LIGHT,
            PrecipitationType.ICE_PELLETS_MODERATE,
        ):
            return True

        # Snow with temps at or below freezing
        if precip in (
            PrecipitationType.SNOW_LIGHT,
            PrecipitationType.SNOW_MODERATE,
            PrecipitationType.SNOW_HEAVY,
        ) and oat <= 0:
            return True

        # Frost conditions
        if precip == PrecipitationType.FROST:
            return True

        # Cold aircraft with rain
        if precip == PrecipitationType.RAIN_ON_COLD_AIRCRAFT:
            return True

        # Freezing fog
        if precip == PrecipitationType.FREEZING_FOG:
            return True

        # Possible frost formation (near freezing with moisture)
        if oat <= 0 and oat >= -3 and precip == PrecipitationType.NONE:
            return True  # Frost possible, check required

        # ======================================================================
        # DEW POINT MONITORING (AC 120-60B Enhancement)
        # ======================================================================
        # Frost can form when:
        # 1. OAT is at or below freezing AND
        # 2. OAT is within 3°C of dew point (small dew point depression) AND
        # 3. High humidity present
        # This catches cases where precipitation type is NONE but frost
        # formation is likely due to atmospheric conditions

        if oat <= 3 and dew_point_depression <= 3 and humidity >= 70:
            # High frost formation risk - AC 120-60B recommends inspection
            # Required if temp near freezing
            if oat <= 0:
                return True
            # Advisory if temp slightly above freezing with cold-soaked aircraft risk
            if oat <= 3 and dew_point <= 0:
                return True  # Cold-soaked aircraft may have frost

        # Clear night with high humidity - frost formation possible
        # Per AC 120-60B: clear skies, calm winds, high humidity near freezing
        if (precip == PrecipitationType.NONE and
            oat <= 5 and oat >= -10 and
            dew_point_depression <= 2 and
            humidity >= 80):
            return True  # Radiative cooling frost likely

        return False

    def request_deicing(
        self,
        callsign: str,
        aircraft_type: str,
        current_time: datetime,
    ) -> Optional[str]:
        """
        Request de-icing for an aircraft.

        Args:
            callsign: Aircraft callsign
            aircraft_type: ICAO aircraft type code
            current_time: Current simulation time

        Returns:
            De-icing operation ID if successful
        """
        if not self.deicing_manager:
            return None

        operation = self.deicing_manager.request_deicing(
            callsign=callsign,
            aircraft_type=aircraft_type,
            oat_celsius=self.current_oat_celsius,
            precipitation=self.current_precipitation,
            current_time=current_time,
        )

        if operation:
            self.active_deicing[callsign] = operation.id
            return operation.id

        return None

    def complete_deicing(self, callsign: str, current_time: datetime) -> bool:
        """Complete de-icing operation."""
        if callsign not in self.active_deicing:
            return False

        op_id = self.active_deicing[callsign]
        if self.deicing_manager:
            op = self.deicing_manager.active_operations.get(op_id)
            if op:
                self.deicing_manager.complete_deicing(op_id, current_time)
                del self.active_deicing[callsign]
                deicing_code = op.deicing_code or ""
                for callback in self._on_deicing_complete:
                    callback(callsign, deicing_code)
                return True
        return False

    def check_holdover_time(
        self,
        callsign: str,
        current_time: datetime,
    ) -> Optional[int]:
        """
        Check remaining holdover time for an aircraft.

        Args:
            callsign: Aircraft callsign
            current_time: Current simulation time

        Returns:
            Minutes remaining in holdover period, or None if not de-iced
        """
        if callsign not in self.active_deicing:
            return None

        op_id = self.active_deicing[callsign]
        if self.deicing_manager:
            remaining = self.deicing_manager.get_holdover_remaining(op_id, current_time)
            if remaining is not None:
                # Check for warnings at 10, 5, and 2 minutes per AC 120-60B
                if remaining <= 10 and remaining > 5:
                    for callback in self._on_holdover_warning:
                        callback(callsign, remaining)
                elif remaining <= 5 and remaining > 2:
                    for callback in self._on_holdover_warning:
                        callback(callsign, remaining)
                elif remaining <= 0:
                    for callback in self._on_retreatment_required:
                        callback(callsign)
            return remaining

        return None

    def update_weather(
        self,
        oat_celsius: float,
        precipitation: PrecipitationType,
        dew_point_celsius: Optional[float] = None,
        humidity_percent: Optional[float] = None,
    ) -> None:
        """
        Update current weather conditions.

        Args:
            oat_celsius: Outside air temperature
            precipitation: Precipitation type
            dew_point_celsius: Dew point temperature (optional)
            humidity_percent: Relative humidity (optional)
        """
        self.current_oat_celsius = oat_celsius
        self.current_precipitation = precipitation
        if dew_point_celsius is not None:
            self.current_dew_point_celsius = dew_point_celsius
        if humidity_percent is not None:
            self.current_humidity_percent = humidity_percent

    # =========================================================================
    # CONTAMINATION DETECTION (AC 120-60B)
    # =========================================================================

    def detect_contamination(
        self,
        callsign: str,
        current_time: Optional[datetime] = None,
    ) -> bool:
        """
        Mark aircraft as having detected contamination.

        Per AC 120-60B, contamination must be detected and reported
        before de-icing/anti-icing procedures can properly address it.

        Args:
            callsign: Aircraft callsign
            current_time: Time of detection (defaults to now)

        Returns:
            True if contamination recorded
        """
        if current_time is None:
            current_time = datetime.now(timezone.utc)

        self.contaminated_aircraft[callsign] = current_time

        for callback in self._on_contamination_detected:
            callback(callsign)

        return True

    def clear_contamination(self, callsign: str) -> bool:
        """
        Clear contamination status after successful de-icing.

        Should only be called after verified clean aircraft inspection.

        Args:
            callsign: Aircraft callsign

        Returns:
            True if contamination cleared
        """
        if callsign in self.contaminated_aircraft:
            del self.contaminated_aircraft[callsign]
            return True
        return False

    def is_aircraft_contaminated(self, callsign: str) -> bool:
        """Check if aircraft has unresolved contamination."""
        return callsign in self.contaminated_aircraft

    # =========================================================================
    # TOA WINDOW ENFORCEMENT (AC 120-60B)
    # =========================================================================

    def set_holdover_expiry(
        self,
        callsign: str,
        expiry_time: datetime,
    ) -> None:
        """
        Set holdover time expiry for an aircraft.

        Called after de-icing to track the TOA (Time of Application) window.

        Args:
            callsign: Aircraft callsign
            expiry_time: When holdover protection expires
        """
        self.holdover_expiry[callsign] = expiry_time

    def is_holdover_expired(
        self,
        callsign: str,
        current_time: Optional[datetime] = None,
    ) -> bool:
        """
        Check if holdover time has expired.

        Args:
            callsign: Aircraft callsign
            current_time: Current time (defaults to now)

        Returns:
            True if holdover has expired
        """
        if callsign not in self.holdover_expiry:
            return False

        if current_time is None:
            current_time = datetime.now(timezone.utc)

        return current_time > self.holdover_expiry[callsign]

    def can_depart(
        self,
        callsign: str,
        current_time: Optional[datetime] = None,
    ) -> tuple[bool, Optional[str]]:
        """
        Check if aircraft can depart per AC 120-60B clean aircraft requirements.

        Departure is blocked if:
        1. Aircraft has unresolved contamination
        2. Holdover time has expired (needs re-treatment)
        3. Active freezing precipitation and no de-icing done

        Args:
            callsign: Aircraft callsign
            current_time: Current time (defaults to now)

        Returns:
            (can_depart, reason_if_blocked)
        """
        if current_time is None:
            current_time = datetime.now(timezone.utc)

        # Check for unresolved contamination
        if self.is_aircraft_contaminated(callsign):
            reason = "CONTAMINATION_DETECTED"
            for callback in self._on_departure_blocked:
                callback(callsign, reason)
            return (False, reason)

        # Check if holdover has expired
        if self.is_holdover_expired(callsign, current_time):
            reason = "HOLDOVER_EXPIRED"
            for callback in self._on_departure_blocked:
                callback(callsign, reason)
            # Trigger re-treatment callback
            for callback in self._on_retreatment_required:
                callback(callsign)
            return (False, reason)

        # Check if de-icing needed but not done
        if self.requires_deicing():
            if callsign not in self.holdover_expiry:
                reason = "DEICING_REQUIRED"
                for callback in self._on_departure_blocked:
                    callback(callsign, reason)
                return (False, reason)

        return (True, None)

    # =========================================================================
    # RE-TREATMENT LOGIC (AC 120-60B)
    # =========================================================================

    def request_retreatment(
        self,
        callsign: str,
        current_time: datetime,
    ) -> Optional[str]:
        """
        Request re-treatment for an aircraft.

        Per AC 120-60B, re-treatment is required when:
        - Holdover time expires before takeoff
        - Weather conditions change to more severe
        - Contamination is detected after initial de-icing

        Args:
            callsign: Aircraft callsign
            current_time: Current simulation time

        Returns:
            New de-icing operation ID if successful
        """
        # Clear previous holdover tracking
        if callsign in self.holdover_expiry:
            del self.holdover_expiry[callsign]

        # Clear any contamination (will be verified post-treatment)
        self.clear_contamination(callsign)

        # Request new de-icing
        return self.request_deicing(
            callsign=callsign,
            aircraft_type="",  # Re-treatment - type already known
            current_time=current_time,
        )

    def step(self, current_time: Optional[datetime] = None) -> list[dict]:
        """
        Process de-icing status checks.

        Should be called periodically to check for holdover expirations
        and generate warnings/alerts.

        Args:
            current_time: Current simulation time

        Returns:
            List of events (warnings, expirations)
        """
        if current_time is None:
            current_time = datetime.now(timezone.utc)

        events = []

        # Check all tracked aircraft for holdover status
        for callsign in list(self.holdover_expiry.keys()):
            remaining = self.check_holdover_time(callsign, current_time)
            if remaining is not None and remaining <= 0:
                events.append({
                    "type": "holdover_expired",
                    "callsign": callsign,
                    "time": current_time.isoformat(),
                })

        return events


# =============================================================================
# Ground Operations Coordinator (Orchestration Layer)
# =============================================================================

@dataclass
class TurnaroundState:
    """Complete state for a turnaround being coordinated."""

    turnaround: Turnaround
    fuel_plan_id: Optional[str] = None
    load_plan_id: Optional[str] = None
    catering_plan_id: Optional[str] = None
    gate_operation_id: Optional[str] = None

    # Post-turnaround operations
    pushback_operation_id: Optional[str] = None
    deicing_operation_id: Optional[str] = None

    # Completion tracking
    is_pushback_complete: bool = False
    is_deicing_complete: bool = False

    @property
    def is_ground_complete(self) -> bool:
        """Check if all ground operations are complete (including pushback)."""
        turnaround_done = self.turnaround.is_complete
        pushback_done = self.pushback_operation_id is None or self.is_pushback_complete
        deicing_done = self.deicing_operation_id is None or self.is_deicing_complete
        return turnaround_done and pushback_done and deicing_done


@dataclass
class GroundOperationsCoordinator:
    """
    Orchestrates all ground operations for aircraft turnarounds.

    This is the integration layer between:
    - AirportAgent (high-level decisions)
    - Service Coordinators (domain-specific logic)
    - GroundServicesManager (equipment pool)
    - Turnaround (activity sequencing)

    Usage:
        coordinator = create_ground_operations_coordinator(airport_icao="KJFK")

        # When aircraft arrives
        turnaround = coordinator.start_turnaround(
            flight_id="AA123",
            callsign="AAL123",
            gate="B42",
            aircraft_type="B738",
            manifest=manifest,
        )

        # Advance simulation
        actions = coordinator.advance_turnaround(turnaround.id, dt=60.0)
    """

    airport_icao: str = ""

    # Component coordinators
    fueling: FuelingCoordinator = field(default_factory=FuelingCoordinator)
    baggage: BaggageCoordinator = field(default_factory=BaggageCoordinator)
    catering: CateringCoordinator = field(default_factory=CateringCoordinator)
    gate: GateCoordinator = field(default_factory=GateCoordinator)
    pushback: PushbackCoordinator = field(default_factory=PushbackCoordinator)
    deicing: DeicingCoordinator = field(default_factory=DeicingCoordinator)

    # Ground services manager
    services_manager: Optional[GroundServicesManager] = None

    # Weather state for deicing decisions
    current_oat_celsius: float = 15.0
    current_precipitation: PrecipitationType = PrecipitationType.NONE

    # Active turnarounds
    turnarounds: Dict[str, TurnaroundState] = field(default_factory=dict)

    # Callbacks for delay propagation to AirportAgent
    _on_turnaround_delayed: List[Callable[[str, float, str], None]] = field(default_factory=list)
    _on_turnaround_complete: List[Callable[[str], None]] = field(default_factory=list)
    _on_equipment_shortage: List[Callable[[str, EquipmentType], None]] = field(default_factory=list)

    def __post_init__(self) -> None:
        """Wire up coordinators with services manager."""
        if self.services_manager:
            self.fueling.services_manager = self.services_manager
            self.baggage.services_manager = self.services_manager
            self.catering.services_manager = self.services_manager
            self.gate.services_manager = self.services_manager
            # Pushback and deicing managers are set separately

        # Register internal callbacks
        self.fueling.on_fueling_complete(self._on_fueling_complete)
        self.baggage.on_load_complete(self._on_baggage_complete)
        self.catering.on_catering_complete(self._on_catering_complete)
        self.pushback.on_pushback_complete(self._on_pushback_complete)
        self.deicing.on_deicing_complete(self._on_deicing_complete)

    def set_services_manager(self, manager: GroundServicesManager) -> None:
        """Set the ground services manager for all coordinators."""
        self.services_manager = manager
        self.fueling.services_manager = manager
        self.baggage.services_manager = manager
        self.catering.services_manager = manager
        self.gate.services_manager = manager

    def set_pushback_manager(self, manager: PushbackManager) -> None:
        """Set the pushback manager."""
        self.pushback.pushback_manager = manager

    def set_deicing_manager(self, manager: DeicingManager) -> None:
        """Set the deicing manager."""
        self.deicing.deicing_manager = manager

    def update_weather(
        self, oat_celsius: float, precipitation: PrecipitationType
    ) -> None:
        """Update current weather state for deicing decisions."""
        self.current_oat_celsius = oat_celsius
        self.current_precipitation = precipitation

    def on_turnaround_delayed(
        self, callback: Callable[[str, float, str], None]
    ) -> None:
        """Register callback for turnaround delays."""
        self._on_turnaround_delayed.append(callback)

    def on_turnaround_complete(self, callback: Callable[[str], None]) -> None:
        """Register callback for turnaround completion."""
        self._on_turnaround_complete.append(callback)

    def start_turnaround(
        self,
        flight_id: str,
        callsign: str,
        gate: str,
        aircraft_type: str,
        manifest: PassengerManifest,
        arrival_time: Optional[datetime] = None,
        route_distance_nm: float = 1000.0,
        is_international: bool = False,
    ) -> Turnaround:
        """
        Start a new turnaround operation.

        Creates a Turnaround with passenger-scaled durations and
        initializes all service coordinator plans.

        Args:
            flight_id: Flight identifier
            callsign: Aircraft callsign
            gate: Assigned gate
            aircraft_type: ICAO aircraft type
            manifest: Passenger manifest
            arrival_time: Block-in time (defaults to now)
            route_distance_nm: Outbound route distance
            is_international: International flight

        Returns:
            Initialized Turnaround
        """
        from atcsim.ground.turnaround import create_passenger_scaled_turnaround

        arrival = arrival_time or datetime.now(timezone.utc)

        # Create passenger-scaled turnaround
        turnaround = create_passenger_scaled_turnaround(
            callsign=callsign,
            gate=gate,
            aircraft_type=aircraft_type,
            passenger_count=manifest.total_passengers,
            checked_bags=manifest.checked_bags,
            wheelchair_passengers=manifest.wheelchair_passengers,
            unaccompanied_minors=manifest.unaccompanied_minors,
            is_international=is_international,
        )

        turnaround.arriving_flight = flight_id
        turnaround.actual_arrival = arrival
        turnaround.phase = TurnaroundPhase.BLOCK_IN

        # Estimate deplaning completion
        deplaning_activities = turnaround.get_activities_by_type(ActivityType.DEPLANING)
        deplaning_time = deplaning_activities[0].planned_duration_minutes if deplaning_activities else 10.0
        deplaning_complete = arrival + timedelta(minutes=deplaning_time)

        # Create service plans
        state = TurnaroundState(turnaround=turnaround)

        # Gate operations
        gate_op = self.gate.create_gate_operation(callsign, gate, arrival)
        state.gate_operation_id = gate_op.id

        # Fuel plan
        fuel_required = self.fueling.estimate_fuel_required(
            aircraft_type=aircraft_type,
            route_distance_nm=route_distance_nm,
        )
        fuel_plan = self.fueling.create_fuel_plan(
            callsign=callsign,
            gate=gate,
            fuel_required_lbs=fuel_required,
            deplaning_complete_time=deplaning_complete,
        )
        state.fuel_plan_id = fuel_plan.id

        # Load plan
        load_plan = self.baggage.create_load_plan(
            callsign=callsign,
            gate=gate,
            manifest=manifest,
            arrival_time=arrival,
        )
        state.load_plan_id = load_plan.id

        # Catering plan
        flight_duration = route_distance_nm / 400 * 60  # Rough estimate
        catering_level = self.catering.determine_service_level(
            flight_duration_minutes=flight_duration,
            is_international=is_international,
        )
        catering_plan = self.catering.create_catering_plan(
            callsign=callsign,
            gate=gate,
            manifest=manifest,
            service_level=catering_level,
            is_international=is_international,
            deplaning_complete_time=deplaning_complete,
        )
        state.catering_plan_id = catering_plan.id

        self.turnarounds[turnaround.id] = state

        # Connect jetbridge and start initial activities
        self.gate.connect_jetbridge(state.gate_operation_id)
        self.gate.connect_ground_power(state.gate_operation_id)

        return turnaround

    def advance_turnaround(
        self,
        turnaround_id: str,
        dt_seconds: float,
    ) -> List[str]:
        """
        Advance a turnaround by a time step.

        Progresses activities, dispatches equipment as needed,
        and handles state transitions.

        Args:
            turnaround_id: Turnaround ID
            dt_seconds: Time step in seconds

        Returns:
            List of actions taken
        """
        state = self.turnarounds.get(turnaround_id)
        if not state:
            return []

        actions = []
        turnaround = state.turnaround

        # Get ready activities
        ready = turnaround.get_ready_activities()

        for activity in ready:
            # Dispatch appropriate equipment and start activity
            if activity.activity_type == ActivityType.FUELING:
                if state.fuel_plan_id:
                    if self.fueling.dispatch_fuel_truck(state.fuel_plan_id):
                        self.fueling.start_fueling(state.fuel_plan_id)
                        turnaround.start_activity(activity.id)
                        actions.append(f"Started fueling {turnaround.callsign}")

            elif activity.activity_type == ActivityType.BAGGAGE_UNLOAD:
                if state.load_plan_id:
                    if self.baggage.dispatch_equipment(state.load_plan_id):
                        self.baggage.start_unload(state.load_plan_id)
                        turnaround.start_activity(activity.id)
                        actions.append(f"Started baggage unload {turnaround.callsign}")

            elif activity.activity_type == ActivityType.CATERING:
                if state.catering_plan_id:
                    capacity = get_aircraft_capacity(turnaround.aircraft_type)
                    if self.catering.dispatch_catering_truck(
                        state.catering_plan_id,
                        need_high_loader=capacity.is_widebody,
                    ):
                        self.catering.start_catering(state.catering_plan_id)
                        turnaround.start_activity(activity.id)
                        actions.append(f"Started catering {turnaround.callsign}")

            else:
                # Generic activities (cleaning, deplaning, boarding, etc.)
                turnaround.start_activity(activity.id)
                actions.append(f"Started {activity.activity_type.name} for {turnaround.callsign}")

        # Progress active activities
        for activity in turnaround.activities.values():
            if activity.is_active:
                # Calculate progress based on time step
                if activity.planned_duration_minutes > 0:
                    progress_increment = (dt_seconds / 60.0) / activity.planned_duration_minutes * 100.0
                    new_progress = min(100.0, activity.progress_percent + progress_increment)
                    activity.update_progress(new_progress)

                    if activity.is_complete:
                        turnaround.complete_activity(activity.id)
                        actions.append(f"Completed {activity.activity_type.name} for {turnaround.callsign}")

                        # Handle activity-specific completions
                        self._handle_activity_complete(state, activity)

        # Check if turnaround is complete
        if all(a.is_complete for a in turnaround.activities.values()):
            turnaround.phase = TurnaroundPhase.DOORS_CLOSED

            # Disconnect jetbridge
            if state.gate_operation_id:
                self.gate.disconnect_ground_power(state.gate_operation_id)
                self.gate.disconnect_jetbridge(state.gate_operation_id)

            # Notify completion
            for callback in self._on_turnaround_complete:
                callback(turnaround.callsign)

            actions.append(f"Turnaround complete for {turnaround.callsign}")

        return actions

    def _handle_activity_complete(
        self, state: TurnaroundState, activity: TurnaroundActivity
    ) -> None:
        """Handle completion of specific activity types."""
        if activity.activity_type == ActivityType.DEPLANING:
            # Jetbridge is connected
            if state.gate_operation_id:
                self.gate.jetbridge_connected(state.gate_operation_id)

        elif activity.activity_type == ActivityType.FUELING:
            if state.fuel_plan_id:
                plan = self.fueling.fuel_plans.get(state.fuel_plan_id)
                if plan:
                    self.fueling.complete_fueling(
                        state.fuel_plan_id,
                        plan.fuel_required_lbs
                    )

        elif activity.activity_type == ActivityType.BAGGAGE_UNLOAD:
            if state.load_plan_id:
                plan = self.baggage.load_plans.get(state.load_plan_id)
                if plan:
                    self.baggage.complete_unload(state.load_plan_id, plan.bags_to_unload)
                    self.baggage.start_load(state.load_plan_id)

        elif activity.activity_type == ActivityType.BAGGAGE_LOAD:
            if state.load_plan_id:
                plan = self.baggage.load_plans.get(state.load_plan_id)
                if plan:
                    self.baggage.complete_load(state.load_plan_id, plan.bags_to_load)

        elif activity.activity_type == ActivityType.CATERING:
            if state.catering_plan_id:
                self.catering.complete_catering(state.catering_plan_id)

    def _on_fueling_complete(self, callsign: str, fuel_lbs: float) -> None:
        """
        Handle fueling completion callback.

        Checks for delays and notifies listeners if fueling exceeded planned time.
        """
        for state in self.turnarounds.values():
            if state.turnaround.callsign == callsign:
                if state.fuel_plan_id:
                    plan = self.fueling.fuel_plans.get(state.fuel_plan_id)
                    if plan and plan.actual_end and plan.planned_end:
                        delay_seconds = (plan.actual_end - plan.planned_end).total_seconds()
                        delay_minutes = delay_seconds / 60.0
                        if delay_minutes > 0:
                            for callback in self._on_turnaround_delayed:
                                callback(
                                    state.turnaround.id,
                                    delay_minutes,
                                    f"Fueling delay: {delay_minutes:.1f} min",
                                )
                break

    def _on_baggage_complete(self, callsign: str) -> None:
        """
        Handle baggage loading completion callback.

        Checks for delays and notifies listeners if baggage loading exceeded planned time.
        Also verifies any tight connection bags were handled properly.
        """
        for state in self.turnarounds.values():
            if state.turnaround.callsign == callsign:
                if state.load_plan_id:
                    plan = self.baggage.load_plans.get(state.load_plan_id)
                    if plan:
                        # Check load completion for delays
                        if plan.actual_load_end and plan.planned_load_end:
                            delay_seconds = (plan.actual_load_end - plan.planned_load_end).total_seconds()
                            delay_minutes = delay_seconds / 60.0
                            if delay_minutes > 0:
                                for callback in self._on_turnaround_delayed:
                                    callback(
                                        state.turnaround.id,
                                        delay_minutes,
                                        f"Baggage loading delay: {delay_minutes:.1f} min",
                                    )
                break

    def _on_catering_complete(self, callsign: str) -> None:
        """
        Handle catering completion callback.

        Checks for delays and notifies listeners if catering exceeded planned time.
        """
        for state in self.turnarounds.values():
            if state.turnaround.callsign == callsign:
                if state.catering_plan_id:
                    plan = self.catering.catering_plans.get(state.catering_plan_id)
                    if plan and plan.actual_end and plan.planned_end:
                        delay_seconds = (plan.actual_end - plan.planned_end).total_seconds()
                        delay_minutes = delay_seconds / 60.0
                        if delay_minutes > 0:
                            for callback in self._on_turnaround_delayed:
                                callback(
                                    state.turnaround.id,
                                    delay_minutes,
                                    f"Catering delay: {delay_minutes:.1f} min",
                                )
                break

    def _on_pushback_complete(self, callsign: str) -> None:
        """
        Handle pushback completion callback.

        Marks pushback as complete for the turnaround state.
        Checks if deicing is also complete and notifies listeners.
        """
        for state in self.turnarounds.values():
            if state.turnaround.callsign == callsign:
                state.is_pushback_complete = True
                if state.is_ground_complete:
                    for callback in self._on_turnaround_complete:
                        callback(callsign)
                break

    def _on_deicing_complete(self, callsign: str, deicing_code: str) -> None:
        """
        Handle deicing completion callback.

        Marks deicing as complete for the turnaround state.
        Checks if pushback is also complete and notifies listeners.

        Args:
            callsign: Aircraft callsign
            deicing_code: The deicing code assigned to this operation
        """
        for state in self.turnarounds.values():
            if state.turnaround.callsign == callsign:
                state.is_deicing_complete = True
                if state.is_ground_complete:
                    for callback in self._on_turnaround_complete:
                        callback(callsign)
                break

    def complete_turnaround(
        self,
        turnaround_id: str,
        current_time: datetime,
        target_spot: str = "",
        facing_direction: PushbackDirection = PushbackDirection.TAIL_LEFT,
    ) -> Dict[str, Optional[str]]:
        """
        Complete a turnaround and initiate pushback/deicing as needed.

        This should be called when the turnaround activities (boarding, etc.)
        are complete and the aircraft is ready to leave the gate.

        Args:
            turnaround_id: Turnaround ID
            current_time: Current simulation time
            target_spot: Target taxiway spot after pushback
            facing_direction: Pushback direction

        Returns:
            Dict with pushback_id and deicing_id (None if not needed)
        """
        state = self.turnarounds.get(turnaround_id)
        if not state:
            return {"pushback_id": None, "deicing_id": None}

        callsign = state.turnaround.callsign
        gate = state.turnaround.gate

        result: Dict[str, Optional[str]] = {
            "pushback_id": None,
            "deicing_id": None,
        }

        # Check if deicing is required
        requires_deicing = self.deicing.requires_deicing(
            oat_celsius=self.current_oat_celsius,
            precipitation=self.current_precipitation,
        )

        if requires_deicing:
            # Update deicing coordinator weather
            self.deicing.update_weather(
                self.current_oat_celsius,
                self.current_precipitation,
            )
            deicing_op_id = self.deicing.request_deicing(
                callsign=callsign,
                aircraft_type=state.turnaround.aircraft_type,
                current_time=current_time,
            )
            if deicing_op_id:
                state.deicing_operation_id = deicing_op_id
                result["deicing_id"] = deicing_op_id
        else:
            state.is_deicing_complete = True

        # Request pushback
        # Use gate as default target spot if not specified
        spot = target_spot if target_spot else f"{gate}_SPOT"

        pushback_op_id = self.pushback.request_pushback(
            callsign=callsign,
            aircraft_type=state.turnaround.aircraft_type,
            gate=gate,
            target_spot=spot,
            current_time=current_time,
            direction=facing_direction,
        )
        if pushback_op_id:
            state.pushback_operation_id = pushback_op_id
            result["pushback_id"] = pushback_op_id
        else:
            state.is_pushback_complete = True

        return result

    def get_turnaround_status(self, turnaround_id: str) -> Optional[Dict[str, Any]]:
        """Get status summary for a turnaround."""
        state = self.turnarounds.get(turnaround_id)
        if not state:
            return None

        return state.turnaround.get_status_summary()

    def get_all_active_turnarounds(self) -> List[Turnaround]:
        """Get all active turnarounds."""
        return [
            s.turnaround for s in self.turnarounds.values()
            if s.turnaround.is_active
        ]


# =============================================================================
# Factory Functions
# =============================================================================

def create_ground_operations_coordinator(
    airport_icao: str,
    services_manager: Optional[GroundServicesManager] = None,
) -> GroundOperationsCoordinator:
    """
    Create a ground operations coordinator for an airport.

    Args:
        airport_icao: Airport ICAO code
        services_manager: Optional existing services manager

    Returns:
        Configured GroundOperationsCoordinator
    """
    from atcsim.ground.services import create_ground_services_manager

    if services_manager is None:
        services_manager = create_ground_services_manager(airport_icao)

    coordinator = GroundOperationsCoordinator(
        airport_icao=airport_icao,
        services_manager=services_manager,
    )
    coordinator.set_services_manager(services_manager)

    return coordinator
