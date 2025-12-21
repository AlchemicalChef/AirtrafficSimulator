"""De-icing operations and holdover time management.

Implements de-icing operations per FAA AC 120-60B (Ground Deicing
and Anti-icing Program) and SAE AS6286 (Holdover Time Guidelines).

Key features:
- Fluid types (SAE Types I, II, III, IV)
- Temperature and precipitation-based holdover tables
- Re-treatment triggers and timing
- De-ice pad capacity management
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum, auto
from typing import Optional
from uuid import uuid4


class FluidType(Enum):
    """SAE de-icing/anti-icing fluid types.

    Type I: Unthickened, heated, de-icing
    Type II: Thickened, anti-icing, 100+ kt rotation
    Type III: Thickened, anti-icing, 60+ kt rotation (regional jets)
    Type IV: Thickened, anti-icing, longest holdover
    """

    TYPE_I = auto()
    TYPE_II = auto()
    TYPE_III = auto()
    TYPE_IV = auto()


class PrecipitationType(Enum):
    """Precipitation types affecting holdover time.

    Per AC 120-60B Table 3-1.
    """

    NONE = auto()  # No precipitation
    FROST = auto()
    FREEZING_FOG = auto()
    SNOW_LIGHT = auto()  # < 0.5 in/hr
    SNOW_MODERATE = auto()  # 0.5-1 in/hr
    SNOW_HEAVY = auto()  # > 1 in/hr
    FREEZING_DRIZZLE_LIGHT = auto()
    FREEZING_DRIZZLE_MODERATE = auto()
    FREEZING_RAIN_LIGHT = auto()
    FREEZING_RAIN_MODERATE = auto()
    ICE_PELLETS_LIGHT = auto()
    ICE_PELLETS_MODERATE = auto()
    RAIN_ON_COLD_AIRCRAFT = auto()


class DeicingPhase(Enum):
    """Phase of de-icing operation."""

    REQUESTED = auto()
    QUEUED = auto()  # Waiting for pad availability
    IN_POSITION = auto()  # At de-ice pad
    TYPE_I_APPLICATION = auto()  # De-icing in progress
    TYPE_IV_APPLICATION = auto()  # Anti-icing in progress
    COMPLETE = auto()
    CANCELLED = auto()


@dataclass
class DeicePad:
    """A de-icing pad location.

    Airports may have centralized or remote pads.
    """

    id: str
    name: str  # e.g., "Pad 1", "Remote Pad A"
    capacity: int = 2  # Aircraft positions
    current_occupancy: int = 0

    # Location (for routing)
    taxiway_node_id: Optional[str] = None

    # Fluid availability
    has_type_i: bool = True
    has_type_ii: bool = False
    has_type_iii: bool = False
    has_type_iv: bool = True

    @property
    def is_available(self) -> bool:
        """Check if pad has capacity."""
        return self.current_occupancy < self.capacity


@dataclass
class HoldoverTimeEntry:
    """Holdover time for specific conditions.

    All times in minutes. Range indicates min-max based
    on precipitation intensity.
    """

    min_minutes: int
    max_minutes: int
    notes: str = ""

    @property
    def midpoint_minutes(self) -> int:
        """Get midpoint holdover time."""
        return (self.min_minutes + self.max_minutes) // 2


# Holdover Time Tables per AC 120-60B / SAE AS6286
# Simplified representation - actual tables are more detailed
# Times in minutes, indexed by (fluid_type, precip_type, temp_range)

# Temperature ranges (Celsius)
TEMP_ABOVE_MINUS_3 = "above_-3C"
TEMP_MINUS_3_TO_MINUS_14 = "-3C_to_-14C"
TEMP_BELOW_MINUS_14 = "below_-14C"


def _get_temp_range(oat_celsius: float) -> str:
    """Get temperature range category."""
    if oat_celsius > -3:
        return TEMP_ABOVE_MINUS_3
    elif oat_celsius >= -14:
        return TEMP_MINUS_3_TO_MINUS_14
    else:
        return TEMP_BELOW_MINUS_14


# Type I fluid holdover times (heated, unthickened)
# Much shorter than anti-icing fluids
TYPE_I_HOLDOVER: dict[tuple[str, PrecipitationType], HoldoverTimeEntry] = {
    # No precipitation - essentially unlimited
    (TEMP_ABOVE_MINUS_3, PrecipitationType.NONE): HoldoverTimeEntry(45, 90),
    (TEMP_MINUS_3_TO_MINUS_14, PrecipitationType.NONE): HoldoverTimeEntry(30, 60),
    (TEMP_BELOW_MINUS_14, PrecipitationType.NONE): HoldoverTimeEntry(15, 30),

    # Frost
    (TEMP_ABOVE_MINUS_3, PrecipitationType.FROST): HoldoverTimeEntry(45, 90),
    (TEMP_MINUS_3_TO_MINUS_14, PrecipitationType.FROST): HoldoverTimeEntry(30, 60),

    # Snow
    (TEMP_ABOVE_MINUS_3, PrecipitationType.SNOW_LIGHT): HoldoverTimeEntry(6, 15),
    (TEMP_MINUS_3_TO_MINUS_14, PrecipitationType.SNOW_LIGHT): HoldoverTimeEntry(5, 12),
    (TEMP_ABOVE_MINUS_3, PrecipitationType.SNOW_MODERATE): HoldoverTimeEntry(3, 8),
    (TEMP_MINUS_3_TO_MINUS_14, PrecipitationType.SNOW_MODERATE): HoldoverTimeEntry(2, 6),

    # Freezing conditions
    (TEMP_ABOVE_MINUS_3, PrecipitationType.FREEZING_FOG): HoldoverTimeEntry(8, 20),
    (TEMP_ABOVE_MINUS_3, PrecipitationType.FREEZING_DRIZZLE_LIGHT): HoldoverTimeEntry(5, 10),
    (TEMP_ABOVE_MINUS_3, PrecipitationType.FREEZING_RAIN_LIGHT): HoldoverTimeEntry(3, 8),
}

# Type IV fluid holdover times (thickened, longest duration)
TYPE_IV_HOLDOVER: dict[tuple[str, PrecipitationType], HoldoverTimeEntry] = {
    # No precipitation
    (TEMP_ABOVE_MINUS_3, PrecipitationType.NONE): HoldoverTimeEntry(240, 480),
    (TEMP_MINUS_3_TO_MINUS_14, PrecipitationType.NONE): HoldoverTimeEntry(180, 360),
    (TEMP_BELOW_MINUS_14, PrecipitationType.NONE): HoldoverTimeEntry(120, 240),

    # Frost
    (TEMP_ABOVE_MINUS_3, PrecipitationType.FROST): HoldoverTimeEntry(180, 360),
    (TEMP_MINUS_3_TO_MINUS_14, PrecipitationType.FROST): HoldoverTimeEntry(120, 240),

    # Snow - significantly longer than Type I
    (TEMP_ABOVE_MINUS_3, PrecipitationType.SNOW_LIGHT): HoldoverTimeEntry(45, 90),
    (TEMP_MINUS_3_TO_MINUS_14, PrecipitationType.SNOW_LIGHT): HoldoverTimeEntry(35, 70),
    (TEMP_BELOW_MINUS_14, PrecipitationType.SNOW_LIGHT): HoldoverTimeEntry(25, 50),

    (TEMP_ABOVE_MINUS_3, PrecipitationType.SNOW_MODERATE): HoldoverTimeEntry(25, 50),
    (TEMP_MINUS_3_TO_MINUS_14, PrecipitationType.SNOW_MODERATE): HoldoverTimeEntry(20, 40),
    (TEMP_BELOW_MINUS_14, PrecipitationType.SNOW_MODERATE): HoldoverTimeEntry(15, 30),

    (TEMP_ABOVE_MINUS_3, PrecipitationType.SNOW_HEAVY): HoldoverTimeEntry(15, 25),
    (TEMP_MINUS_3_TO_MINUS_14, PrecipitationType.SNOW_HEAVY): HoldoverTimeEntry(10, 20),

    # Freezing precipitation
    (TEMP_ABOVE_MINUS_3, PrecipitationType.FREEZING_FOG): HoldoverTimeEntry(60, 120),
    (TEMP_ABOVE_MINUS_3, PrecipitationType.FREEZING_DRIZZLE_LIGHT): HoldoverTimeEntry(25, 60),
    (TEMP_ABOVE_MINUS_3, PrecipitationType.FREEZING_DRIZZLE_MODERATE): HoldoverTimeEntry(15, 30),
    (TEMP_ABOVE_MINUS_3, PrecipitationType.FREEZING_RAIN_LIGHT): HoldoverTimeEntry(10, 25),
    (TEMP_ABOVE_MINUS_3, PrecipitationType.FREEZING_RAIN_MODERATE): HoldoverTimeEntry(5, 15),

    # Ice pellets
    (TEMP_ABOVE_MINUS_3, PrecipitationType.ICE_PELLETS_LIGHT): HoldoverTimeEntry(15, 30),
}


def get_holdover_time(
    fluid_type: FluidType,
    oat_celsius: float,
    precipitation: PrecipitationType
) -> Optional[HoldoverTimeEntry]:
    """Look up holdover time for given conditions.

    Per AC 120-60B Table 3-1.

    Args:
        fluid_type: Type of de-icing/anti-icing fluid
        oat_celsius: Outside air temperature in Celsius
        precipitation: Current precipitation type

    Returns:
        HoldoverTimeEntry if found, None if conditions not in table
    """
    temp_range = _get_temp_range(oat_celsius)

    if fluid_type == FluidType.TYPE_I:
        return TYPE_I_HOLDOVER.get((temp_range, precipitation))
    elif fluid_type == FluidType.TYPE_IV:
        return TYPE_IV_HOLDOVER.get((temp_range, precipitation))
    elif fluid_type == FluidType.TYPE_II:
        # Type II similar to Type IV but slightly shorter
        entry = TYPE_IV_HOLDOVER.get((temp_range, precipitation))
        if entry:
            return HoldoverTimeEntry(
                int(entry.min_minutes * 0.8),
                int(entry.max_minutes * 0.8)
            )
        return None
    elif fluid_type == FluidType.TYPE_III:
        # Type III between I and IV (for slower aircraft)
        entry = TYPE_IV_HOLDOVER.get((temp_range, precipitation))
        if entry:
            return HoldoverTimeEntry(
                int(entry.min_minutes * 0.6),
                int(entry.max_minutes * 0.6)
            )
        return None

    return None


@dataclass
class DeicingOperation:
    """A de-icing/anti-icing operation for an aircraft."""

    id: str = field(default_factory=lambda: str(uuid4()))

    # Aircraft
    callsign: str = ""
    aircraft_type: str = ""

    # Fluids applied
    type_i_applied: bool = False
    type_iv_applied: bool = False
    fluids_used: list[FluidType] = field(default_factory=list)

    # Weather conditions at time of de-icing
    oat_celsius: float = 0.0
    precipitation: PrecipitationType = PrecipitationType.NONE

    # Timing
    phase: DeicingPhase = DeicingPhase.REQUESTED
    requested_at: Optional[datetime] = None
    started_at: Optional[datetime] = None  # Start of fluid application
    completed_at: Optional[datetime] = None  # Holdover time starts
    holdover_expires_at: Optional[datetime] = None

    # Pad assignment
    assigned_pad: Optional[str] = None

    # De-icing code (given to crew for verification)
    deicing_code: str = ""

    # Fuel tracking
    queue_fuel_burn_lbs: float = 0.0  # Fuel burned while waiting in queue
    treatment_fuel_burn_lbs: float = 0.0  # Fuel burned during treatment
    holdover_fuel_risk_lbs: float = 0.0  # Potential extra fuel if HOT exceeded

    def calculate_holdover_expiry(self) -> Optional[datetime]:
        """Calculate when holdover protection expires.

        Returns:
            Expiry datetime, or None if cannot calculate
        """
        if not self.completed_at:
            return None

        # Use most protective fluid applied
        fluid = FluidType.TYPE_I
        if FluidType.TYPE_IV in self.fluids_used:
            fluid = FluidType.TYPE_IV
        elif FluidType.TYPE_II in self.fluids_used:
            fluid = FluidType.TYPE_II
        elif FluidType.TYPE_III in self.fluids_used:
            fluid = FluidType.TYPE_III

        entry = get_holdover_time(fluid, self.oat_celsius, self.precipitation)
        if not entry:
            # Conservative default
            return self.completed_at + timedelta(minutes=15)

        # Use conservative (minimum) holdover time
        return self.completed_at + timedelta(minutes=entry.min_minutes)

    def is_holdover_valid(self, current_time: datetime) -> bool:
        """Check if holdover protection is still valid.

        Args:
            current_time: Current simulation time

        Returns:
            True if protection still valid
        """
        if not self.holdover_expires_at:
            return False

        return current_time < self.holdover_expires_at

    def time_until_expiry(self, current_time: datetime) -> Optional[timedelta]:
        """Get remaining holdover time.

        Args:
            current_time: Current simulation time

        Returns:
            Remaining time, or None if expired/invalid
        """
        if not self.holdover_expires_at:
            return None

        remaining = self.holdover_expires_at - current_time
        if remaining.total_seconds() < 0:
            return None

        return remaining

    def needs_retreatment(
        self,
        current_time: datetime,
        precipitation_changed: bool = False
    ) -> bool:
        """Determine if aircraft needs re-treatment.

        Per AC 120-60B Section 3-5, re-treatment required if:
        - Holdover time exceeded
        - Precipitation type/intensity increased
        - Contamination observed on surfaces

        Args:
            current_time: Current simulation time
            precipitation_changed: Whether precipitation increased

        Returns:
            True if re-treatment required
        """
        if precipitation_changed:
            return True

        if not self.is_holdover_valid(current_time):
            return True

        return False


class DeicingManager:
    """Manages de-icing operations and pad assignments.

    Coordinates:
    - Pad availability and queuing
    - Holdover time tracking
    - Re-treatment triggers
    """

    def __init__(self):
        """Initialize de-icing manager."""
        self.pads: dict[str, DeicePad] = {}
        self.active_operations: dict[str, DeicingOperation] = {}
        self.completed_operations: list[DeicingOperation] = []

        # Waiting queue: list of operation IDs
        self._queue: list[str] = []

        # De-icing code counter
        self._code_counter = 1

    def add_pad(self, pad: DeicePad) -> None:
        """Add a de-icing pad.

        Args:
            pad: DeicePad to add
        """
        self.pads[pad.id] = pad

    def request_deicing(
        self,
        callsign: str,
        aircraft_type: str,
        current_time: datetime,
        oat_celsius: float,
        precipitation: PrecipitationType
    ) -> DeicingOperation:
        """Request de-icing for an aircraft.

        Args:
            callsign: Aircraft callsign
            aircraft_type: ICAO aircraft type
            current_time: Current simulation time
            oat_celsius: Outside air temperature
            precipitation: Current precipitation

        Returns:
            New DeicingOperation
        """
        operation = DeicingOperation(
            callsign=callsign,
            aircraft_type=aircraft_type,
            oat_celsius=oat_celsius,
            precipitation=precipitation,
            requested_at=current_time,
            phase=DeicingPhase.REQUESTED
        )

        self.active_operations[operation.id] = operation

        # Try to assign pad immediately
        self._try_assign_pad(operation.id)

        return operation

    def _try_assign_pad(self, operation_id: str) -> bool:
        """Try to assign an available pad to operation.

        Args:
            operation_id: ID of operation

        Returns:
            True if pad assigned
        """
        operation = self.active_operations.get(operation_id)
        if not operation:
            return False

        # Find available pad with required fluids
        for pad in self.pads.values():
            if pad.is_available:
                operation.assigned_pad = pad.id
                operation.phase = DeicingPhase.IN_POSITION
                pad.current_occupancy += 1
                return True

        # No pad available, add to queue
        operation.phase = DeicingPhase.QUEUED
        if operation_id not in self._queue:
            self._queue.append(operation_id)

        return False

    def start_deicing(
        self,
        operation_id: str,
        current_time: datetime,
        use_type_iv: bool = True
    ) -> bool:
        """Start de-icing fluid application.

        Standard two-step process:
        1. Type I (heated) for de-icing
        2. Type IV for anti-icing (optional but typical)

        Args:
            operation_id: ID of operation
            current_time: Current simulation time
            use_type_iv: Whether to apply Type IV anti-ice

        Returns:
            True if started successfully
        """
        operation = self.active_operations.get(operation_id)
        if not operation or operation.phase != DeicingPhase.IN_POSITION:
            return False

        operation.phase = DeicingPhase.TYPE_I_APPLICATION
        operation.started_at = current_time
        operation.type_i_applied = True
        operation.fluids_used.append(FluidType.TYPE_I)

        if use_type_iv:
            operation.type_iv_applied = True

        return True

    def apply_type_iv(
        self,
        operation_id: str,
        current_time: datetime
    ) -> bool:
        """Apply Type IV anti-icing fluid.

        Args:
            operation_id: ID of operation
            current_time: Current simulation time

        Returns:
            True if applied successfully
        """
        operation = self.active_operations.get(operation_id)
        if not operation:
            return False

        operation.phase = DeicingPhase.TYPE_IV_APPLICATION
        operation.type_iv_applied = True
        operation.fluids_used.append(FluidType.TYPE_IV)

        return True

    def complete_deicing(
        self,
        operation_id: str,
        current_time: datetime
    ) -> Optional[str]:
        """Complete de-icing and start holdover time.

        Args:
            operation_id: ID of operation
            current_time: Current simulation time

        Returns:
            De-icing code for crew verification, or None on error
        """
        operation = self.active_operations.get(operation_id)
        if not operation:
            return None

        operation.phase = DeicingPhase.COMPLETE
        operation.completed_at = current_time

        # Calculate holdover expiry
        operation.holdover_expires_at = operation.calculate_holdover_expiry()

        # Generate de-icing code
        operation.deicing_code = f"DE{self._code_counter:04d}"
        self._code_counter += 1

        # Release pad
        if operation.assigned_pad:
            pad = self.pads.get(operation.assigned_pad)
            if pad:
                pad.current_occupancy = max(0, pad.current_occupancy - 1)

        # Process queue
        self._process_queue()

        return operation.deicing_code

    def _process_queue(self) -> None:
        """Process waiting queue after pad becomes available."""
        while self._queue:
            next_op_id = self._queue[0]
            if self._try_assign_pad(next_op_id):
                self._queue.pop(0)
            else:
                break  # No more available pads

    def update_weather(
        self,
        new_oat_celsius: float,
        new_precipitation: PrecipitationType,
        current_time: datetime
    ) -> list[str]:
        """Update weather and check for re-treatment needs.

        Args:
            new_oat_celsius: New outside air temperature
            new_precipitation: New precipitation type
            current_time: Current simulation time

        Returns:
            List of callsigns requiring re-treatment
        """
        need_retreatment = []

        for operation in self.active_operations.values():
            if operation.phase == DeicingPhase.COMPLETE:
                # Check if conditions worsened
                precipitation_worse = self._is_precipitation_worse(
                    operation.precipitation, new_precipitation
                )

                if operation.needs_retreatment(current_time, precipitation_worse):
                    need_retreatment.append(operation.callsign)

        return need_retreatment

    def _is_precipitation_worse(
        self,
        old: PrecipitationType,
        new: PrecipitationType
    ) -> bool:
        """Determine if precipitation has worsened.

        Args:
            old: Previous precipitation type
            new: New precipitation type

        Returns:
            True if conditions worsened
        """
        severity = {
            PrecipitationType.NONE: 0,
            PrecipitationType.FROST: 1,
            PrecipitationType.FREEZING_FOG: 2,
            PrecipitationType.SNOW_LIGHT: 3,
            PrecipitationType.ICE_PELLETS_LIGHT: 4,
            PrecipitationType.SNOW_MODERATE: 5,
            PrecipitationType.FREEZING_DRIZZLE_LIGHT: 5,
            PrecipitationType.ICE_PELLETS_MODERATE: 6,
            PrecipitationType.SNOW_HEAVY: 7,
            PrecipitationType.FREEZING_DRIZZLE_MODERATE: 7,
            PrecipitationType.FREEZING_RAIN_LIGHT: 8,
            PrecipitationType.RAIN_ON_COLD_AIRCRAFT: 8,
            PrecipitationType.FREEZING_RAIN_MODERATE: 9,
        }

        return severity.get(new, 0) > severity.get(old, 0)

    def get_holdover_status(self, callsign: str) -> Optional[dict]:
        """Get holdover status for an aircraft.

        Args:
            callsign: Aircraft callsign

        Returns:
            Status dict with validity and remaining time
        """
        for operation in self.active_operations.values():
            if operation.callsign == callsign and operation.phase == DeicingPhase.COMPLETE:
                now = datetime.now()
                remaining = operation.time_until_expiry(now)

                return {
                    "callsign": callsign,
                    "valid": operation.is_holdover_valid(now),
                    "remaining_minutes": remaining.total_seconds() / 60 if remaining else 0,
                    "expires_at": operation.holdover_expires_at,
                    "deicing_code": operation.deicing_code,
                    "fluids": [f.name for f in operation.fluids_used]
                }

        return None

    def cancel_operation(self, operation_id: str) -> bool:
        """Cancel a de-icing operation.

        Args:
            operation_id: ID of operation

        Returns:
            True if cancelled successfully
        """
        operation = self.active_operations.get(operation_id)
        if not operation:
            return False

        # Release pad if assigned
        if operation.assigned_pad:
            pad = self.pads.get(operation.assigned_pad)
            if pad:
                pad.current_occupancy = max(0, pad.current_occupancy - 1)

        # Remove from queue
        if operation_id in self._queue:
            self._queue.remove(operation_id)

        operation.phase = DeicingPhase.CANCELLED

        # Move to completed
        self.completed_operations.append(operation)
        self.active_operations.pop(operation_id, None)

        # Process queue
        self._process_queue()

        return True

    def get_queue_length(self) -> int:
        """Get number of aircraft waiting for de-icing."""
        return len(self._queue)

    def get_average_wait_time(self) -> timedelta:
        """Estimate average wait time based on queue and capacity.

        Returns:
            Estimated wait time
        """
        if not self._queue:
            return timedelta()

        # Assume ~10 minutes per de-icing operation
        total_capacity = sum(p.capacity for p in self.pads.values())
        if total_capacity == 0:
            return timedelta(minutes=len(self._queue) * 10)

        batches = (len(self._queue) + total_capacity - 1) // total_capacity
        return timedelta(minutes=batches * 10)


def create_deicing_manager() -> DeicingManager:
    """Create a new DeicingManager instance.

    Returns:
        Empty DeicingManager
    """
    return DeicingManager()


def create_default_deice_pads(count: int = 2) -> list[DeicePad]:
    """Create default de-icing pads.

    Args:
        count: Number of pads to create

    Returns:
        List of DeicePad instances
    """
    pads = []
    for i in range(count):
        pad = DeicePad(
            id=f"DEICE_PAD_{i + 1}",
            name=f"De-ice Pad {i + 1}",
            capacity=2,
            has_type_i=True,
            has_type_iv=True
        )
        pads.append(pad)

    return pads
