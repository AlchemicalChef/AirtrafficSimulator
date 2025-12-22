"""
Aircraft entity and related models.

Defines the core aircraft entity with its state, flight phase,
and associated data structures for position and velocity.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum, auto
from typing import Optional, TYPE_CHECKING
from uuid import uuid4

from pydantic import BaseModel, Field

# Type checking imports to avoid circular dependencies
if TYPE_CHECKING:
    from atcsim.maintenance.tracker import MaintenanceRecord
    from atcsim.core.fuel_tanks import FuelTankSystem
    from atcsim.core.fuel_thresholds import TacticalFuelMonitor
    from atcsim.core.taxi_fuel import TaxiFuelTracker
    from atcsim.physics.weight_balance import CGManager


class FlightPhase(Enum):
    """Aircraft flight phase state machine."""

    # Ground operations
    PREFLIGHT = auto()  # At gate, preparing for departure
    PUSHBACK = auto()  # Pushing back from gate
    TAXI_OUT = auto()  # Taxiing to runway
    HOLDING_SHORT = auto()  # Holding short of runway

    # Takeoff and climb
    TAKEOFF_ROLL = auto()  # On runway, accelerating
    ROTATION = auto()  # Rotating for liftoff
    INITIAL_CLIMB = auto()  # Below transition altitude
    CLIMB = auto()  # Climbing to cruise altitude

    # Cruise
    CRUISE = auto()  # Level flight at cruise altitude

    # Descent and approach
    DESCENT = auto()  # Descending from cruise
    APPROACH = auto()  # On arrival procedure
    FINAL_APPROACH = auto()  # On final approach course

    # Landing and arrival
    LANDING_ROLL = auto()  # On runway, decelerating
    TAXI_IN = auto()  # Taxiing to gate
    PARKED = auto()  # At gate, engines off

    # Special states
    HOLDING = auto()  # In holding pattern
    GO_AROUND = auto()  # Executing go-around
    DIVERTING = auto()  # Diverting to alternate

    @property
    def is_airborne(self) -> bool:
        """Check if aircraft is in flight."""
        return self in {
            FlightPhase.INITIAL_CLIMB,
            FlightPhase.CLIMB,
            FlightPhase.CRUISE,
            FlightPhase.DESCENT,
            FlightPhase.APPROACH,
            FlightPhase.FINAL_APPROACH,
            FlightPhase.HOLDING,
            FlightPhase.GO_AROUND,
            FlightPhase.DIVERTING,
        }

    @property
    def is_on_ground(self) -> bool:
        """Check if aircraft is on the ground."""
        return not self.is_airborne


# =============================================================================
# AIRCRAFT CONSTANTS
# =============================================================================

# Vertical speed threshold for level flight determination (fpm)
LEVEL_FLIGHT_THRESHOLD_FPM = 100


class AircraftCategory(Enum):
    """Wake turbulence category per FAA 7110.65."""

    SUPER = "J"  # A380, AN-225
    HEAVY = "H"  # B747, B777, A340, B787
    LARGE = "L"  # B737, A320, E190
    SMALL = "S"  # Light jets, turboprops
    LIGHT = "G"  # Single-engine piston


@dataclass
class Position3D:
    """
    Geographic position with altitude.

    Uses WGS84 coordinates (standard GPS datum).
    """

    latitude: float  # Decimal degrees (-90 to 90)
    longitude: float  # Decimal degrees (-180 to 180)
    altitude_msl: float  # Feet above mean sea level

    def distance_to(self, other: "Position3D") -> float:
        """
        Calculate great-circle distance to another position in nautical miles.

        Uses the Haversine formula for spherical Earth approximation.
        """
        lat1, lon1 = math.radians(self.latitude), math.radians(self.longitude)
        lat2, lon2 = math.radians(other.latitude), math.radians(other.longitude)

        dlat = lat2 - lat1
        dlon = lon2 - lon1

        a = (
            math.sin(dlat / 2) ** 2
            + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
        )
        c = 2 * math.asin(math.sqrt(a))

        # Earth radius in nautical miles
        r = 3440.065
        return r * c

    def bearing_to(self, other: "Position3D") -> float:
        """
        Calculate initial bearing to another position in degrees true.

        Returns value 0-360 where 0 = North.
        """
        lat1, lon1 = math.radians(self.latitude), math.radians(self.longitude)
        lat2, lon2 = math.radians(other.latitude), math.radians(other.longitude)

        dlon = lon2 - lon1

        x = math.sin(dlon) * math.cos(lat2)
        y = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(
            lat2
        ) * math.cos(dlon)

        bearing = math.degrees(math.atan2(x, y))
        return (bearing + 360) % 360

    def project(self, bearing: float, distance_nm: float) -> "Position3D":
        """
        Project a new position given bearing and distance.

        Args:
            bearing: True bearing in degrees
            distance_nm: Distance in nautical miles

        Returns:
            New Position3D at the projected location
        """
        lat1 = math.radians(self.latitude)
        lon1 = math.radians(self.longitude)
        bearing_rad = math.radians(bearing)

        # Earth radius in nautical miles
        r = 3440.065
        d = distance_nm / r

        lat2 = math.asin(
            math.sin(lat1) * math.cos(d)
            + math.cos(lat1) * math.sin(d) * math.cos(bearing_rad)
        )

        lon2 = lon1 + math.atan2(
            math.sin(bearing_rad) * math.sin(d) * math.cos(lat1),
            math.cos(d) - math.sin(lat1) * math.sin(lat2),
        )

        return Position3D(
            latitude=math.degrees(lat2),
            longitude=math.degrees(lon2),
            altitude_msl=self.altitude_msl,
        )

    def __repr__(self) -> str:
        lat_dir = "N" if self.latitude >= 0 else "S"
        lon_dir = "E" if self.longitude >= 0 else "W"
        return (
            f"Position3D({abs(self.latitude):.4f}{lat_dir}, "
            f"{abs(self.longitude):.4f}{lon_dir}, {self.altitude_msl:.0f}ft)"
        )


@dataclass
class Velocity3D:
    """
    Aircraft velocity vector.

    Ground-referenced for navigation purposes.
    """

    ground_speed: float  # Knots
    vertical_speed: float  # Feet per minute (positive = climbing)
    track: float  # Degrees true (0-360, ground track)

    @property
    def is_climbing(self) -> bool:
        """Check if aircraft is climbing."""
        return self.vertical_speed > LEVEL_FLIGHT_THRESHOLD_FPM

    @property
    def is_descending(self) -> bool:
        """Check if aircraft is descending."""
        return self.vertical_speed < -LEVEL_FLIGHT_THRESHOLD_FPM

    @property
    def is_level(self) -> bool:
        """Check if aircraft is in level flight."""
        return abs(self.vertical_speed) <= LEVEL_FLIGHT_THRESHOLD_FPM

    def __repr__(self) -> str:
        vs_str = f"+{self.vertical_speed:.0f}" if self.vertical_speed >= 0 else f"{self.vertical_speed:.0f}"
        return f"Velocity3D(GS={self.ground_speed:.0f}kt, VS={vs_str}fpm, TRK={self.track:.0f})"


class AircraftConfiguration(Enum):
    """Aircraft aerodynamic configuration."""

    CLEAN = auto()  # Flaps up, gear up
    FLAPS_1 = auto()  # Initial flap setting
    FLAPS_2 = auto()  # Intermediate flaps
    FLAPS_3 = auto()  # Approach flaps
    FLAPS_FULL = auto()  # Full flaps for landing
    GEAR_DOWN = auto()  # Gear extended (usually with flaps)


@dataclass
class AircraftState:
    """
    Complete aircraft state at a point in time.

    This represents the instantaneous state of an aircraft including
    position, velocity, and system states.
    """

    position: Position3D
    velocity: Velocity3D

    # Attitude and heading
    heading: float  # Degrees magnetic (0-360)
    pitch: float = 0.0  # Degrees (positive = nose up)
    bank: float = 0.0  # Degrees (positive = right bank)

    # Airspeeds
    indicated_airspeed: float = 0.0  # Knots (IAS)
    true_airspeed: float = 0.0  # Knots (TAS)
    mach: float = 0.0  # Mach number

    # Weight and fuel
    fuel_remaining: float = 0.0  # Pounds
    gross_weight: float = 0.0  # Pounds

    # Configuration
    configuration: AircraftConfiguration = AircraftConfiguration.CLEAN
    gear_down: bool = False
    speed_brake_deployed: bool = False

    # Engine state (simplified)
    engine_running: bool = True
    thrust_setting: float = 0.0  # 0.0 to 1.0 (idle to max)

    # Autopilot modes
    autopilot_engaged: bool = True
    autothrottle_engaged: bool = True

    @property
    def altitude_agl(self) -> Optional[float]:
        """
        Altitude above ground level.

        Returns None until terrain elevation data is integrated.
        TCAS functions that require AGL use altitude_msl as approximation
        or require the caller to provide terrain-corrected AGL.
        """
        return None

    def copy(self) -> "AircraftState":
        """Create a deep copy of this state."""
        return AircraftState(
            position=Position3D(
                self.position.latitude,
                self.position.longitude,
                self.position.altitude_msl,
            ),
            velocity=Velocity3D(
                self.velocity.ground_speed,
                self.velocity.vertical_speed,
                self.velocity.track,
            ),
            heading=self.heading,
            pitch=self.pitch,
            bank=self.bank,
            indicated_airspeed=self.indicated_airspeed,
            true_airspeed=self.true_airspeed,
            mach=self.mach,
            fuel_remaining=self.fuel_remaining,
            gross_weight=self.gross_weight,
            configuration=self.configuration,
            gear_down=self.gear_down,
            speed_brake_deployed=self.speed_brake_deployed,
            engine_running=self.engine_running,
            thrust_setting=self.thrust_setting,
            autopilot_engaged=self.autopilot_engaged,
            autothrottle_engaged=self.autothrottle_engaged,
        )


@dataclass
class Aircraft:
    """
    Primary aircraft entity.

    Represents a single aircraft in the simulation with its identity,
    current state, flight plan, and ATC assignments.
    """

    # Identity
    id: str = field(default_factory=lambda: str(uuid4()))
    callsign: str = ""  # "AAL123", "N12345"
    aircraft_type: str = ""  # ICAO type designator: "B738", "A320"
    category: AircraftCategory = AircraftCategory.LARGE

    # Registration and airline
    registration: str = ""  # "N12345"
    airline_icao: Optional[str] = None  # "AAL", "UAL", etc.

    # Current state
    state: AircraftState = field(default_factory=lambda: AircraftState(
        position=Position3D(0, 0, 0),
        velocity=Velocity3D(0, 0, 0),
        heading=0,
    ))
    phase: FlightPhase = FlightPhase.PREFLIGHT

    # Flight plan reference (will be set after FlightPlan is defined)
    flight_plan_id: Optional[str] = None

    # Maintenance tracking reference
    maintenance_record: Optional["MaintenanceRecord"] = None

    # ATC assignments
    squawk_code: str = "1200"  # Transponder code
    assigned_altitude: Optional[int] = None  # Feet
    assigned_heading: Optional[int] = None  # Degrees magnetic
    assigned_speed: Optional[int] = None  # Knots IAS
    assigned_mach: Optional[float] = None  # Mach number

    # Current controller
    current_frequency: Optional[str] = None  # e.g., "120.800"
    current_controller: Optional[str] = None  # Controller position ID

    # Clearance tracking
    cleared_altitude: Optional[int] = None
    cleared_direct_to: Optional[str] = None  # Fix identifier
    cleared_approach: Optional[str] = None  # Approach procedure ID
    cleared_runway: Optional[str] = None

    # Equipment capabilities
    rvsm_equipped: bool = True  # RVSM-equipped per FAA 7110.65 5-5-4c (default True for modern aircraft)
    ils_category_equipped: str = "CAT_I"  # ILS equipment: "NONE", "CAT_I", "CAT_II", "CAT_IIIA", "CAT_IIIB", "CAT_IIIC"
    max_crosswind_kt: float = 15.0  # Maximum demonstrated crosswind component (knots)

    # Fuel management (14 CFR 91.167, AIM 5-5-15)
    fuel_capacity_lbs: float = 45000.0  # Max fuel capacity
    fuel_flow_lbs_hr: float = 0.0  # Current fuel burn rate
    fuel_plan_trip_lbs: float = 0.0  # Planned trip fuel
    fuel_plan_reserve_lbs: float = 0.0  # Required reserve (45 min)
    fuel_plan_alternate_lbs: float = 0.0  # Fuel to alternate
    fuel_minimum_fuel_declared: bool = False  # MINIMUM FUEL advisory
    fuel_emergency_declared: bool = False  # MAYDAY FUEL

    # Advanced fuel management systems (initialized on demand)
    fuel_tank_system: Optional["FuelTankSystem"] = None
    tactical_fuel_monitor: Optional["TacticalFuelMonitor"] = None
    taxi_fuel_tracker: Optional["TaxiFuelTracker"] = None
    cg_manager: Optional["CGManager"] = None

    # Timing
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    last_updated: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    # Holding pattern state (for ground stop integration)
    pre_hold_phase: Optional[FlightPhase] = None  # Phase before entering HOLDING
    hold_entry_time: Optional[float] = None  # Sim time when entering hold
    holding_fix: Optional[str] = None  # Assigned holding fix

    @property
    def is_airborne(self) -> bool:
        """Check if aircraft is currently airborne."""
        return self.phase.is_airborne

    @property
    def is_on_ground(self) -> bool:
        """Check if aircraft is on the ground."""
        return self.phase.is_on_ground

    @property
    def altitude(self) -> float:
        """Current altitude in feet MSL."""
        return self.state.position.altitude_msl

    @property
    def ground_speed(self) -> float:
        """Current ground speed in knots."""
        return self.state.velocity.ground_speed

    @property
    def heading_degrees(self) -> float:
        """Current magnetic heading."""
        return self.state.heading

    def update_state(self, new_state: AircraftState) -> None:
        """Update the aircraft state."""
        self.state = new_state
        self.last_updated = datetime.now(timezone.utc)

    def set_phase(self, phase: FlightPhase, *, _internal: bool = False) -> None:
        """
        Update the flight phase.

        WARNING: Critical phases (TAKEOFF_ROLL, LANDING_ROLL) should only be
        set via FlightProgressionManager which validates clearances. Direct
        calls to this method bypass clearance checks.

        Args:
            phase: New flight phase
            _internal: If True, skip audit logging (used by FlightProgressionManager)
        """
        # Audit log for critical phase changes via direct call
        CLEARANCE_GATED_PHASES = {FlightPhase.TAKEOFF_ROLL, FlightPhase.LANDING_ROLL}
        if phase in CLEARANCE_GATED_PHASES and not _internal:
            import logging
            logger = logging.getLogger(__name__)
            logger.warning(
                f"AUDIT: {self.callsign} phase set directly to {phase.name} "
                f"(bypasses clearance checks). Use FlightProgressionManager instead."
            )

        self.phase = phase
        self.last_updated = datetime.now(timezone.utc)

    def enter_holding(self, holding_fix: str, sim_time: float) -> bool:
        """
        Enter holding pattern, preserving previous phase for resume.

        Used by ground stop integration to put aircraft into holding
        while remembering what phase to return to when ground stop lifts.

        Args:
            holding_fix: Assigned holding fix identifier
            sim_time: Current simulation time

        Returns:
            True if successfully entered holding, False if already holding or on ground
        """
        if self.phase == FlightPhase.HOLDING:
            return False  # Already holding
        if self.phase.is_on_ground:
            return False  # Cannot hold ground aircraft

        self.pre_hold_phase = self.phase
        self.hold_entry_time = sim_time
        self.holding_fix = holding_fix
        self.phase = FlightPhase.HOLDING
        self.last_updated = datetime.now(timezone.utc)
        return True

    def exit_holding(self) -> Optional[FlightPhase]:
        """
        Exit holding pattern, returning to previous phase.

        Returns:
            The phase resumed to, or None if not in holding
        """
        if self.phase != FlightPhase.HOLDING:
            return None

        resume_phase = self.pre_hold_phase or FlightPhase.APPROACH
        self.phase = resume_phase
        self.pre_hold_phase = None
        self.hold_entry_time = None
        self.holding_fix = None
        self.last_updated = datetime.now(timezone.utc)
        return resume_phase

    def assign_squawk(self, code: str) -> None:
        """Assign a new squawk code."""
        if len(code) != 4 or not all(c in "01234567" for c in code):
            raise ValueError(f"Invalid squawk code: {code}")
        self.squawk_code = code

    def distance_to(self, other: "Aircraft") -> float:
        """Calculate distance to another aircraft in nautical miles."""
        return self.state.position.distance_to(other.state.position)

    def initialize_fuel_systems(
        self,
        destination: Optional[str] = None,
        alternate: Optional[str] = None,
        distance_to_dest_nm: float = 0.0,
        distance_to_alternate_nm: float = 0.0,
    ) -> None:
        """
        Initialize advanced fuel management systems.

        Creates FuelTankSystem, TaxiFuelTracker, and CGManager instances
        for detailed fuel/weight tracking. TacticalFuelMonitor requires
        flight plan details and is created separately if provided.

        These systems provide:
        - Multi-tank fuel sequencing with crossfeed/transfer
        - Ground operations fuel tracking by phase
        - Center of gravity management as fuel burns
        - Tactical fuel threshold monitoring (if flight plan provided)

        Args:
            destination: Destination airport ICAO (for tactical monitoring)
            alternate: Alternate airport ICAO (for tactical monitoring)
            distance_to_dest_nm: Distance to destination in nm
            distance_to_alternate_nm: Distance to alternate in nm

        Should be called after aircraft is created if detailed
        fuel management is desired.
        """
        from atcsim.core import (
            create_fuel_tank_system,
            TaxiFuelTracker,
        )
        from atcsim.physics import create_cg_manager

        # Create fuel tank system with initial fuel
        self.fuel_tank_system = create_fuel_tank_system(
            self.aircraft_type,
            initial_fuel_lbs=self.state.fuel_remaining if self.state.fuel_remaining > 0 else None
        )

        # Sync fuel from tank system back to state (for consistency)
        if self.fuel_tank_system:
            self.state.fuel_remaining = self.fuel_tank_system.get_total_fuel()

        # Create taxi fuel tracker for ground operations
        self.taxi_fuel_tracker = TaxiFuelTracker(
            callsign=self.callsign,
            aircraft_type=self.aircraft_type
        )

        # Create CG manager for weight and balance
        self.cg_manager = create_cg_manager(self.aircraft_type)

        # Initialize tactical fuel monitor if we have flight plan data
        if destination and distance_to_dest_nm > 0:
            from atcsim.core import create_tactical_fuel_monitor
            self.tactical_fuel_monitor = create_tactical_fuel_monitor(
                aircraft_type=self.aircraft_type,
                destination=destination,
                alternate=alternate or "",
                distance_to_dest_nm=distance_to_dest_nm,
                distance_to_alternate_nm=distance_to_alternate_nm,
                cruise_fuel_flow_lbs_hr=self.fuel_flow_lbs_hr or 5000.0,
                reserve_fuel_lbs=self.fuel_plan_reserve_lbs or 4500.0,
                initial_fuel_lbs=self.state.fuel_remaining,
            )

    def sync_fuel_from_tank_system(self) -> None:
        """
        Synchronize fuel_remaining from FuelTankSystem.

        Call after tank system operations to update the simple
        fuel_remaining field for backward compatibility.
        """
        if self.fuel_tank_system:
            self.state.fuel_remaining = self.fuel_tank_system.get_total_fuel()

    def update_fuel_status(self) -> None:
        """
        Update fuel status flags based on tactical monitor.

        Updates fuel_minimum_fuel_declared and fuel_emergency_declared
        based on TacticalFuelMonitor thresholds.
        """
        if self.tactical_fuel_monitor:
            from atcsim.core import FuelThresholdStatus
            status = self.tactical_fuel_monitor.get_current_status()

            if status.level == FuelThresholdStatus.EMERGENCY:
                self.fuel_emergency_declared = True
                self.fuel_minimum_fuel_declared = True
            elif status.level == FuelThresholdStatus.MINIMUM:
                self.fuel_minimum_fuel_declared = True
                self.fuel_emergency_declared = False
            else:
                self.fuel_minimum_fuel_declared = False
                self.fuel_emergency_declared = False

    def vertical_separation_from(self, other: "Aircraft") -> float:
        """Calculate vertical separation from another aircraft in feet."""
        return abs(self.altitude - other.altitude)

    def can_dispatch(self) -> tuple[bool, list[str]]:
        """
        Check if aircraft can dispatch based on maintenance status.

        Returns:
            Tuple of (can_dispatch, list of blocking issues)

        Per 14 CFR 121.363: The certificate holder is responsible
        for airworthiness of each aircraft it operates.
        """
        issues = []

        if self.maintenance_record is None:
            # No maintenance record - assume dispatchable but warn
            return True, ["No maintenance record attached"]

        # Import here to avoid circular dependency at module load
        from atcsim.maintenance.tracker import DispatchStatus

        status = self.maintenance_record.dispatch_status
        if status == DispatchStatus.AVAILABLE:
            return True, []
        elif status == DispatchStatus.MEL_RESTRICTED:
            return True, ["MEL restrictions apply - review operational limitations"]
        elif status == DispatchStatus.AOG:
            issues.append("Aircraft on Ground (AOG) - awaiting parts/repair")
        elif status == DispatchStatus.IN_MAINTENANCE:
            issues.append("Aircraft currently in maintenance")
        elif status == DispatchStatus.GROUNDED_AD:
            issues.append("Grounded - Airworthiness Directive compliance required")
        elif status == DispatchStatus.GROUNDED_CHECK_DUE:
            issues.append("Grounded - Maintenance check overdue")
        elif status == DispatchStatus.FERRY_ONLY:
            issues.append("Ferry flight only - no revenue operations")

        return len(issues) == 0, issues

    @property
    def is_airworthy(self) -> bool:
        """
        Check if aircraft is airworthy per maintenance status.

        Per 14 CFR 91.403: Owner/operator responsible for maintaining
        aircraft in airworthy condition.
        """
        if self.maintenance_record is None:
            return True  # Assume airworthy if no record

        return self.maintenance_record.is_airworthy

    @property
    def hours_until_next_check(self) -> Optional[float]:
        """Get flight hours remaining until next scheduled check."""
        if self.maintenance_record is None:
            return None

        return self.maintenance_record.next_check_due_hours

    def __repr__(self) -> str:
        return (
            f"Aircraft({self.callsign}, {self.aircraft_type}, "
            f"phase={self.phase.name}, alt={self.altitude:.0f}ft)"
        )

    def __hash__(self) -> int:
        return hash(self.id)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Aircraft):
            return False
        return self.id == other.id
