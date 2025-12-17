"""
Aircraft turnaround management.

Handles the complete turnaround process from block-in to pushback,
including all ground services, timing, and delay propagation.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum, auto
from typing import Any, Callable, Optional
from uuid import uuid4


class TurnaroundPhase(Enum):
    """Phases of an aircraft turnaround."""

    # Pre-arrival
    INBOUND = auto()  # Aircraft en route
    TAXI_IN = auto()  # Taxiing to gate

    # Gate operations
    BLOCK_IN = auto()  # Arriving at gate, setting brakes
    DEPLANING = auto()  # Passengers exiting
    SERVICING = auto()  # Ground services in progress
    BOARDING = auto()  # Passengers boarding
    DOORS_CLOSED = auto()  # Ready for pushback

    # Departure
    PUSHBACK = auto()  # Pushing back from gate
    TAXI_OUT = auto()  # Taxiing to runway

    # Terminal states
    COMPLETED = auto()  # Turnaround complete
    CANCELLED = auto()  # Turnaround cancelled


class ActivityType(Enum):
    """Types of turnaround activities."""

    # Passenger handling
    DEPLANING = auto()
    BOARDING = auto()

    # Cabin services
    CLEANING = auto()
    CATERING = auto()
    LAVATORY_SERVICE = auto()
    WATER_SERVICE = auto()

    # Ramp services
    FUELING = auto()
    CARGO_UNLOAD = auto()
    CARGO_LOAD = auto()
    BAGGAGE_UNLOAD = auto()
    BAGGAGE_LOAD = auto()

    # Technical
    GROUND_POWER = auto()
    PRECONDITIONED_AIR = auto()
    MAINTENANCE_CHECK = auto()
    CREW_CHANGE = auto()

    # Winter operations
    DEICING_TYPE_I = auto()      # De-icing only (removes contamination)
    DEICING_TYPE_IV = auto()     # Anti-icing (prevents accumulation)
    DEICING_COMBINED = auto()    # Type I + Type IV application

    # Other
    CUSTOMS_INSPECTION = auto()
    SECURITY_SCREENING = auto()


class DeicingCondition(Enum):
    """Weather conditions requiring de-icing."""

    NONE = auto()              # No de-icing required
    FROST = auto()             # Light frost on surfaces
    LIGHT_SNOW = auto()        # Light snow accumulation
    MODERATE_SNOW = auto()     # Moderate snow accumulation
    HEAVY_SNOW = auto()        # Heavy snow accumulation
    FREEZING_RAIN = auto()     # Freezing rain/drizzle
    ICE = auto()               # Ice accumulation


class ActivityStatus(Enum):
    """Status of a turnaround activity."""

    PENDING = auto()  # Not yet started
    WAITING = auto()  # Waiting for dependencies
    IN_PROGRESS = auto()  # Currently active
    COMPLETED = auto()  # Finished successfully
    DELAYED = auto()  # Behind schedule
    CANCELLED = auto()  # Activity cancelled


@dataclass
class TurnaroundActivity:
    """
    A single activity in the turnaround process.

    Activities can have dependencies on other activities and
    can run in parallel when dependencies are met.
    """

    id: str = field(default_factory=lambda: str(uuid4()))

    activity_type: ActivityType = ActivityType.DEPLANING
    status: ActivityStatus = ActivityStatus.PENDING

    # Timing
    scheduled_start: Optional[datetime] = None
    scheduled_end: Optional[datetime] = None
    actual_start: Optional[datetime] = None
    actual_end: Optional[datetime] = None

    # Duration
    planned_duration_minutes: float = 0.0
    actual_duration_minutes: float = 0.0
    minimum_duration_minutes: float = 0.0
    maximum_duration_minutes: float = 0.0

    # Dependencies (activity IDs that must complete first)
    dependencies: list[str] = field(default_factory=list)

    # Resource requirements
    requires_jetbridge: bool = False
    requires_ground_power: bool = False
    requires_air_stairs: bool = False

    # Progress tracking
    progress_percent: float = 0.0

    # Notes
    notes: str = ""
    delay_reason: str = ""

    @property
    def is_pending(self) -> bool:
        """Check if activity hasn't started."""
        return self.status in (ActivityStatus.PENDING, ActivityStatus.WAITING)

    @property
    def is_active(self) -> bool:
        """Check if activity is in progress."""
        return self.status == ActivityStatus.IN_PROGRESS

    @property
    def is_complete(self) -> bool:
        """Check if activity is finished."""
        return self.status == ActivityStatus.COMPLETED

    @property
    def is_delayed(self) -> bool:
        """Check if activity is behind schedule."""
        if self.status == ActivityStatus.DELAYED:
            return True
        if self.actual_end and self.scheduled_end:
            return self.actual_end > self.scheduled_end
        return False

    @property
    def delay_minutes(self) -> float:
        """Get delay in minutes, if any."""
        if not self.scheduled_end:
            return 0.0
        end_time = self.actual_end or datetime.now(timezone.utc)
        if end_time > self.scheduled_end:
            return (end_time - self.scheduled_end).total_seconds() / 60.0
        return 0.0

    def start(self) -> None:
        """Mark activity as started."""
        self.status = ActivityStatus.IN_PROGRESS
        self.actual_start = datetime.now(timezone.utc)

    def complete(self) -> None:
        """Mark activity as completed."""
        self.status = ActivityStatus.COMPLETED
        self.actual_end = datetime.now(timezone.utc)
        self.progress_percent = 100.0

        if self.actual_start:
            self.actual_duration_minutes = (
                self.actual_end - self.actual_start
            ).total_seconds() / 60.0

    def update_progress(self, percent: float) -> None:
        """Update activity progress."""
        self.progress_percent = min(100.0, max(0.0, percent))
        if self.progress_percent >= 100.0:
            self.complete()

    def cancel(self, reason: str = "") -> None:
        """Cancel the activity."""
        self.status = ActivityStatus.CANCELLED
        self.notes = reason


@dataclass
class Turnaround:
    """
    Complete aircraft turnaround at a gate.

    Manages all activities from arrival to departure, including
    timing, dependencies, and delay propagation.
    """

    id: str = field(default_factory=lambda: str(uuid4()))

    # Aircraft identification
    callsign: str = ""
    aircraft_id: str = ""
    aircraft_type: str = ""

    # Gate assignment
    gate: str = ""
    terminal: str = ""

    # Phase tracking
    phase: TurnaroundPhase = TurnaroundPhase.INBOUND

    # Flight information
    arriving_flight: str = ""  # e.g., "AA123"
    departing_flight: str = ""  # e.g., "AA456"
    origin: str = ""  # Arriving from
    destination: str = ""  # Departing to

    # Scheduled times
    scheduled_arrival: Optional[datetime] = None  # STA
    scheduled_departure: Optional[datetime] = None  # STD
    estimated_arrival: Optional[datetime] = None  # ETA
    estimated_departure: Optional[datetime] = None  # ETD

    # Actual times
    actual_arrival: Optional[datetime] = None  # ATA (block-in)
    actual_departure: Optional[datetime] = None  # ATD (block-out)

    # Turnaround planning
    minimum_ground_time_minutes: float = 45.0
    planned_ground_time_minutes: float = 60.0

    # Activities
    activities: dict[str, TurnaroundActivity] = field(default_factory=dict)
    activity_order: list[str] = field(default_factory=list)

    # Status
    is_delayed: bool = False
    delay_minutes: float = 0.0
    delay_reason: str = ""

    # Connections
    connecting_passengers: int = 0
    minimum_connect_time_minutes: float = 45.0

    @property
    def is_active(self) -> bool:
        """Check if turnaround is in progress."""
        return self.phase in (
            TurnaroundPhase.BLOCK_IN,
            TurnaroundPhase.DEPLANING,
            TurnaroundPhase.SERVICING,
            TurnaroundPhase.BOARDING,
            TurnaroundPhase.DOORS_CLOSED,
        )

    @property
    def is_complete(self) -> bool:
        """Check if turnaround is complete."""
        return self.phase == TurnaroundPhase.COMPLETED

    @property
    def progress_percent(self) -> float:
        """Get overall turnaround progress."""
        if not self.activities:
            return 0.0

        total_progress = sum(a.progress_percent for a in self.activities.values())
        return total_progress / len(self.activities)

    @property
    def activities_remaining(self) -> list[TurnaroundActivity]:
        """Get list of incomplete activities."""
        return [a for a in self.activities.values() if not a.is_complete]

    @property
    def critical_path_delay(self) -> float:
        """Calculate delay on critical path."""
        max_delay = 0.0
        for activity in self.activities.values():
            if activity.is_delayed:
                max_delay = max(max_delay, activity.delay_minutes)
        return max_delay

    def add_activity(self, activity: TurnaroundActivity) -> None:
        """Add an activity to the turnaround."""
        self.activities[activity.id] = activity
        self.activity_order.append(activity.id)

    def get_activity(self, activity_id: str) -> Optional[TurnaroundActivity]:
        """Get an activity by ID."""
        return self.activities.get(activity_id)

    def get_activities_by_type(
        self, activity_type: ActivityType
    ) -> list[TurnaroundActivity]:
        """Get all activities of a specific type."""
        return [
            a for a in self.activities.values()
            if a.activity_type == activity_type
        ]

    def get_ready_activities(self) -> list[TurnaroundActivity]:
        """Get activities that are ready to start (dependencies met)."""
        ready = []
        for activity in self.activities.values():
            if activity.status != ActivityStatus.PENDING:
                continue

            # Check dependencies
            deps_met = all(
                self.activities.get(dep_id, TurnaroundActivity()).is_complete
                for dep_id in activity.dependencies
            )

            if deps_met:
                ready.append(activity)

        return ready

    def start_activity(self, activity_id: str) -> bool:
        """Start an activity if dependencies are met."""
        activity = self.activities.get(activity_id)
        if not activity:
            return False

        # Check dependencies
        for dep_id in activity.dependencies:
            dep = self.activities.get(dep_id)
            if dep and not dep.is_complete:
                activity.status = ActivityStatus.WAITING
                return False

        activity.start()
        return True

    def complete_activity(self, activity_id: str) -> bool:
        """Complete an activity."""
        activity = self.activities.get(activity_id)
        if not activity:
            return False

        activity.complete()

        # Check if all activities complete
        if all(a.is_complete for a in self.activities.values()):
            self.phase = TurnaroundPhase.DOORS_CLOSED

        return True

    def block_in(self) -> None:
        """Record aircraft block-in (arrival at gate)."""
        self.actual_arrival = datetime.now(timezone.utc)
        self.phase = TurnaroundPhase.BLOCK_IN

        # Calculate arrival delay
        if self.scheduled_arrival and self.actual_arrival > self.scheduled_arrival:
            arrival_delay = (
                self.actual_arrival - self.scheduled_arrival
            ).total_seconds() / 60.0
            self.delay_minutes = arrival_delay
            self.is_delayed = arrival_delay > 15  # 15 min threshold

    def block_out(self) -> None:
        """Record aircraft block-out (departure from gate)."""
        self.actual_departure = datetime.now(timezone.utc)
        self.phase = TurnaroundPhase.PUSHBACK

    def update_phase(self, phase: TurnaroundPhase) -> None:
        """Update turnaround phase."""
        self.phase = phase

    def calculate_estimated_departure(self) -> Optional[datetime]:
        """Calculate estimated departure based on current progress."""
        if not self.actual_arrival:
            return self.estimated_departure

        # Find the longest remaining activity chain
        remaining_time = 0.0
        for activity in self.activities_remaining:
            remaining = activity.planned_duration_minutes * (
                1 - activity.progress_percent / 100.0
            )
            remaining_time = max(remaining_time, remaining)

        return datetime.now(timezone.utc) + timedelta(minutes=remaining_time)

    def get_status_summary(self) -> dict[str, Any]:
        """Get summary of turnaround status."""
        return {
            "callsign": self.callsign,
            "gate": self.gate,
            "phase": self.phase.name,
            "progress_percent": round(self.progress_percent, 1),
            "activities_total": len(self.activities),
            "activities_complete": sum(
                1 for a in self.activities.values() if a.is_complete
            ),
            "activities_in_progress": sum(
                1 for a in self.activities.values() if a.is_active
            ),
            "is_delayed": self.is_delayed,
            "delay_minutes": round(self.delay_minutes, 1),
            "estimated_departure": self.estimated_departure.isoformat()
            if self.estimated_departure
            else None,
        }


def create_standard_turnaround(
    callsign: str,
    gate: str,
    aircraft_type: str = "B738",
    ground_time_minutes: float = 60.0,
    is_international: bool = False,
) -> Turnaround:
    """
    Create a standard turnaround with typical activities.

    Args:
        callsign: Aircraft callsign
        gate: Gate assignment
        aircraft_type: ICAO aircraft type
        ground_time_minutes: Planned ground time
        is_international: Whether this is an international flight

    Returns:
        Configured Turnaround instance
    """
    turnaround = Turnaround(
        callsign=callsign,
        gate=gate,
        aircraft_type=aircraft_type,
        planned_ground_time_minutes=ground_time_minutes,
    )

    # Create standard activities
    deplaning = TurnaroundActivity(
        activity_type=ActivityType.DEPLANING,
        planned_duration_minutes=8.0 if aircraft_type.startswith("A32") or aircraft_type.startswith("B73") else 12.0,
        minimum_duration_minutes=5.0,
        maximum_duration_minutes=15.0,
        requires_jetbridge=True,
    )
    turnaround.add_activity(deplaning)

    # Cleaning (depends on deplaning)
    cleaning = TurnaroundActivity(
        activity_type=ActivityType.CLEANING,
        planned_duration_minutes=15.0,
        minimum_duration_minutes=10.0,
        maximum_duration_minutes=25.0,
        dependencies=[deplaning.id],
    )
    turnaround.add_activity(cleaning)

    # Catering (depends on deplaning)
    catering = TurnaroundActivity(
        activity_type=ActivityType.CATERING,
        planned_duration_minutes=20.0,
        minimum_duration_minutes=15.0,
        maximum_duration_minutes=30.0,
        dependencies=[deplaning.id],
    )
    turnaround.add_activity(catering)

    # Fueling (can start after deplaning for safety)
    fueling = TurnaroundActivity(
        activity_type=ActivityType.FUELING,
        planned_duration_minutes=15.0,
        minimum_duration_minutes=10.0,
        maximum_duration_minutes=25.0,
        dependencies=[deplaning.id],
    )
    turnaround.add_activity(fueling)

    # Baggage operations
    baggage_unload = TurnaroundActivity(
        activity_type=ActivityType.BAGGAGE_UNLOAD,
        planned_duration_minutes=12.0,
        minimum_duration_minutes=8.0,
        maximum_duration_minutes=18.0,
    )
    turnaround.add_activity(baggage_unload)

    baggage_load = TurnaroundActivity(
        activity_type=ActivityType.BAGGAGE_LOAD,
        planned_duration_minutes=15.0,
        minimum_duration_minutes=10.0,
        maximum_duration_minutes=20.0,
        dependencies=[baggage_unload.id],
    )
    turnaround.add_activity(baggage_load)

    # Lavatory and water
    lavatory = TurnaroundActivity(
        activity_type=ActivityType.LAVATORY_SERVICE,
        planned_duration_minutes=8.0,
        minimum_duration_minutes=5.0,
        maximum_duration_minutes=12.0,
    )
    turnaround.add_activity(lavatory)

    water = TurnaroundActivity(
        activity_type=ActivityType.WATER_SERVICE,
        planned_duration_minutes=8.0,
        minimum_duration_minutes=5.0,
        maximum_duration_minutes=12.0,
    )
    turnaround.add_activity(water)

    # Boarding (depends on cleaning, catering, fueling)
    boarding = TurnaroundActivity(
        activity_type=ActivityType.BOARDING,
        planned_duration_minutes=20.0,
        minimum_duration_minutes=15.0,
        maximum_duration_minutes=35.0,
        dependencies=[cleaning.id, catering.id, fueling.id],
        requires_jetbridge=True,
    )
    turnaround.add_activity(boarding)

    # Add customs inspection for international flights
    if is_international:
        customs = TurnaroundActivity(
            activity_type=ActivityType.CUSTOMS_INSPECTION,
            planned_duration_minutes=15.0,
            minimum_duration_minutes=10.0,
            maximum_duration_minutes=30.0,
            dependencies=[deplaning.id],
        )
        turnaround.add_activity(customs)

    return turnaround


def create_quick_turnaround(
    callsign: str,
    gate: str,
    aircraft_type: str = "B738",
) -> Turnaround:
    """
    Create a quick turn (minimum ground time, e.g., LCCs).

    Args:
        callsign: Aircraft callsign
        gate: Gate assignment
        aircraft_type: ICAO aircraft type

    Returns:
        Configured Turnaround for quick turn
    """
    turnaround = create_standard_turnaround(
        callsign=callsign,
        gate=gate,
        aircraft_type=aircraft_type,
        ground_time_minutes=35.0,
    )

    turnaround.minimum_ground_time_minutes = 25.0

    # Reduce activity durations for quick turn
    for activity in turnaround.activities.values():
        activity.planned_duration_minutes = activity.minimum_duration_minutes

    return turnaround


# De-icing duration estimates by condition and aircraft size
# Format: (min_duration, planned_duration, max_duration) in minutes
DEICING_DURATIONS = {
    # Narrowbody aircraft (B737, A320, etc.)
    "narrowbody": {
        DeicingCondition.FROST: (3.0, 5.0, 8.0),
        DeicingCondition.LIGHT_SNOW: (5.0, 8.0, 12.0),
        DeicingCondition.MODERATE_SNOW: (8.0, 12.0, 18.0),
        DeicingCondition.HEAVY_SNOW: (12.0, 18.0, 25.0),
        DeicingCondition.FREEZING_RAIN: (10.0, 15.0, 22.0),
        DeicingCondition.ICE: (15.0, 20.0, 30.0),
    },
    # Widebody aircraft (B777, B787, A330, etc.)
    "widebody": {
        DeicingCondition.FROST: (5.0, 8.0, 12.0),
        DeicingCondition.LIGHT_SNOW: (8.0, 12.0, 18.0),
        DeicingCondition.MODERATE_SNOW: (12.0, 18.0, 25.0),
        DeicingCondition.HEAVY_SNOW: (18.0, 25.0, 35.0),
        DeicingCondition.FREEZING_RAIN: (15.0, 22.0, 30.0),
        DeicingCondition.ICE: (20.0, 28.0, 40.0),
    },
    # Super aircraft (A380)
    "super": {
        DeicingCondition.FROST: (8.0, 12.0, 18.0),
        DeicingCondition.LIGHT_SNOW: (12.0, 18.0, 25.0),
        DeicingCondition.MODERATE_SNOW: (18.0, 25.0, 35.0),
        DeicingCondition.HEAVY_SNOW: (25.0, 35.0, 50.0),
        DeicingCondition.FREEZING_RAIN: (22.0, 30.0, 40.0),
        DeicingCondition.ICE: (28.0, 38.0, 55.0),
    },
}

# Holdover times (HOT) in minutes for Type IV fluid by precipitation type
# These are conservative estimates - actual HOT depends on fluid type, concentration, and OAT
TYPE_IV_HOLDOVER_TIMES = {
    DeicingCondition.FROST: 120,       # 2 hours
    DeicingCondition.LIGHT_SNOW: 45,   # 45 minutes
    DeicingCondition.MODERATE_SNOW: 25, # 25 minutes
    DeicingCondition.HEAVY_SNOW: 15,   # 15 minutes
    DeicingCondition.FREEZING_RAIN: 20, # 20 minutes
    DeicingCondition.ICE: 30,          # 30 minutes (clear ice conditions)
}


def get_aircraft_size_category(aircraft_type: str) -> str:
    """
    Get aircraft size category for de-icing duration lookup.

    Args:
        aircraft_type: ICAO aircraft type designator

    Returns:
        Size category: 'narrowbody', 'widebody', or 'super'
    """
    super_types = {"A380", "A388"}
    widebody_types = {
        "B744", "B748", "B772", "B77L", "B77W", "B787", "B788", "B789", "B78X",
        "A330", "A332", "A333", "A339", "A340", "A342", "A343", "A346",
        "A350", "A359", "A35K", "MD11", "DC10", "B763", "B764", "B762",
    }

    if aircraft_type.upper() in super_types:
        return "super"
    elif aircraft_type.upper()[:4] in widebody_types or aircraft_type.upper() in widebody_types:
        return "widebody"
    else:
        return "narrowbody"


def create_deicing_activity(
    aircraft_type: str,
    condition: DeicingCondition,
    include_anti_ice: bool = True,
    boarding_activity_id: Optional[str] = None,
) -> TurnaroundActivity:
    """
    Create a de-icing activity based on weather conditions.

    Per industry standards:
    - Type I fluid: Heated glycol-based fluid for removing contamination
    - Type IV fluid: Unheated, thickened fluid for anti-icing protection

    Args:
        aircraft_type: ICAO aircraft type designator
        condition: Weather condition requiring de-icing
        include_anti_ice: Whether to include Type IV anti-icing
        boarding_activity_id: ID of boarding activity (de-icing depends on boarding complete)

    Returns:
        TurnaroundActivity configured for de-icing
    """
    if condition == DeicingCondition.NONE:
        raise ValueError("Cannot create de-icing activity for NONE condition")

    size_category = get_aircraft_size_category(aircraft_type)
    durations = DEICING_DURATIONS[size_category][condition]

    # Determine activity type
    if include_anti_ice:
        activity_type = ActivityType.DEICING_COMBINED
        # Add time for Type IV application
        planned = durations[1] + 5.0
        max_dur = durations[2] + 8.0
    else:
        activity_type = ActivityType.DEICING_TYPE_I
        planned = durations[1]
        max_dur = durations[2]

    activity = TurnaroundActivity(
        activity_type=activity_type,
        planned_duration_minutes=planned,
        minimum_duration_minutes=durations[0],
        maximum_duration_minutes=max_dur,
        notes=f"De-icing for {condition.name} conditions on {aircraft_type}",
    )

    # De-icing typically happens after boarding is complete
    if boarding_activity_id:
        activity.dependencies = [boarding_activity_id]

    return activity


def add_deicing_to_turnaround(
    turnaround: Turnaround,
    condition: DeicingCondition,
    include_anti_ice: bool = True,
) -> Optional[TurnaroundActivity]:
    """
    Add de-icing activity to an existing turnaround.

    De-icing is added as the final activity before pushback,
    dependent on boarding completion.

    Args:
        turnaround: Existing turnaround to modify
        condition: Weather condition requiring de-icing
        include_anti_ice: Whether to include Type IV anti-icing

    Returns:
        The created de-icing activity, or None if no de-icing needed
    """
    if condition == DeicingCondition.NONE:
        return None

    # Find the boarding activity to set as dependency
    boarding_activities = turnaround.get_activities_by_type(ActivityType.BOARDING)
    boarding_id = boarding_activities[0].id if boarding_activities else None

    deicing = create_deicing_activity(
        aircraft_type=turnaround.aircraft_type,
        condition=condition,
        include_anti_ice=include_anti_ice,
        boarding_activity_id=boarding_id,
    )

    turnaround.add_activity(deicing)

    # Update minimum ground time to account for de-icing
    turnaround.minimum_ground_time_minutes += deicing.planned_duration_minutes

    return deicing


def get_holdover_time(condition: DeicingCondition) -> int:
    """
    Get holdover time (HOT) in minutes for Type IV fluid.

    Holdover time is the estimated time that anti-icing fluid
    remains effective. If exceeded, re-de-icing is required.

    Args:
        condition: Current precipitation condition

    Returns:
        Holdover time in minutes
    """
    return TYPE_IV_HOLDOVER_TIMES.get(condition, 30)


# =============================================================================
# Passenger-Scaled Turnaround
# =============================================================================

def create_passenger_scaled_turnaround(
    callsign: str,
    gate: str,
    aircraft_type: str = "B738",
    passenger_count: int = 0,
    checked_bags: Optional[int] = None,
    wheelchair_passengers: int = 0,
    unaccompanied_minors: int = 0,
    is_international: bool = False,
    meal_service: str = "standard",
    load_factor: float = 0.85,
) -> Turnaround:
    """
    Create a turnaround with passenger-scaled activity durations.

    This function calculates realistic activity durations based on
    actual passenger counts rather than fixed times.

    Args:
        callsign: Aircraft callsign
        gate: Gate assignment
        aircraft_type: ICAO aircraft type
        passenger_count: Actual passenger count (0 = estimate from load factor)
        checked_bags: Checked bag count (None = estimate)
        wheelchair_passengers: Passengers needing wheelchair assistance
        unaccompanied_minors: Unaccompanied minor passengers
        is_international: Whether this is an international flight
        meal_service: Level of meal service ("none", "snack", "standard", "full")
        load_factor: Load factor for estimation if passenger_count is 0

    Returns:
        Turnaround with passenger-scaled durations
    """
    # Import here to avoid circular imports
    from atcsim.ground.passenger_scaling import (
        calculate_all_scaled_durations,
        create_manifest,
        estimate_passenger_count,
        BoardingMethod,
        BoardingStrategy,
    )

    # Estimate passenger count if not provided
    if passenger_count == 0:
        passenger_count = estimate_passenger_count(aircraft_type, load_factor)

    # Estimate bags if not provided
    if checked_bags is None:
        checked_bags = int(passenger_count * 0.8)

    # Create passenger manifest
    manifest = create_manifest(
        total_passengers=passenger_count,
        checked_bags=checked_bags,
        wheelchair_passengers=wheelchair_passengers,
        unaccompanied_minors=unaccompanied_minors,
    )

    # Calculate scaled durations
    durations = calculate_all_scaled_durations(
        manifest=manifest,
        aircraft_type=aircraft_type,
        boarding_method=BoardingMethod.JETBRIDGE,
        boarding_strategy=BoardingStrategy.ZONE_BOARDING,
        is_international=is_international,
        meal_service=meal_service,
    )

    # Create base turnaround
    turnaround = Turnaround(
        callsign=callsign,
        gate=gate,
        aircraft_type=aircraft_type,
        connecting_passengers=manifest.connecting_passengers,
    )

    # Create activities with scaled durations
    deplaning = TurnaroundActivity(
        activity_type=ActivityType.DEPLANING,
        planned_duration_minutes=durations.deplaning_minutes,
        minimum_duration_minutes=durations.deplaning_minutes * 0.7,
        maximum_duration_minutes=durations.deplaning_minutes * 1.5,
        requires_jetbridge=True,
    )
    turnaround.add_activity(deplaning)

    # Cleaning (depends on deplaning)
    cleaning = TurnaroundActivity(
        activity_type=ActivityType.CLEANING,
        planned_duration_minutes=durations.cleaning_minutes,
        minimum_duration_minutes=durations.cleaning_minutes * 0.7,
        maximum_duration_minutes=durations.cleaning_minutes * 1.5,
        dependencies=[deplaning.id],
    )
    turnaround.add_activity(cleaning)

    # Catering (depends on deplaning)
    catering = TurnaroundActivity(
        activity_type=ActivityType.CATERING,
        planned_duration_minutes=durations.catering_minutes,
        minimum_duration_minutes=durations.catering_minutes * 0.7,
        maximum_duration_minutes=durations.catering_minutes * 1.5,
        dependencies=[deplaning.id],
    )
    turnaround.add_activity(catering)

    # Fueling (fixed duration - not passenger dependent)
    fueling = TurnaroundActivity(
        activity_type=ActivityType.FUELING,
        planned_duration_minutes=15.0,
        minimum_duration_minutes=10.0,
        maximum_duration_minutes=25.0,
        dependencies=[deplaning.id],
    )
    turnaround.add_activity(fueling)

    # Baggage operations with scaled durations
    baggage_unload = TurnaroundActivity(
        activity_type=ActivityType.BAGGAGE_UNLOAD,
        planned_duration_minutes=durations.baggage_unload_minutes,
        minimum_duration_minutes=durations.baggage_unload_minutes * 0.7,
        maximum_duration_minutes=durations.baggage_unload_minutes * 1.5,
    )
    turnaround.add_activity(baggage_unload)

    baggage_load = TurnaroundActivity(
        activity_type=ActivityType.BAGGAGE_LOAD,
        planned_duration_minutes=durations.baggage_load_minutes,
        minimum_duration_minutes=durations.baggage_load_minutes * 0.7,
        maximum_duration_minutes=durations.baggage_load_minutes * 1.5,
        dependencies=[baggage_unload.id],
    )
    turnaround.add_activity(baggage_load)

    # Lavatory and water (fixed - not passenger dependent)
    lavatory = TurnaroundActivity(
        activity_type=ActivityType.LAVATORY_SERVICE,
        planned_duration_minutes=8.0,
        minimum_duration_minutes=5.0,
        maximum_duration_minutes=12.0,
    )
    turnaround.add_activity(lavatory)

    water = TurnaroundActivity(
        activity_type=ActivityType.WATER_SERVICE,
        planned_duration_minutes=8.0,
        minimum_duration_minutes=5.0,
        maximum_duration_minutes=12.0,
    )
    turnaround.add_activity(water)

    # Boarding with scaled duration
    boarding = TurnaroundActivity(
        activity_type=ActivityType.BOARDING,
        planned_duration_minutes=durations.boarding_minutes,
        minimum_duration_minutes=durations.boarding_minutes * 0.7,
        maximum_duration_minutes=durations.boarding_minutes * 1.5,
        dependencies=[cleaning.id, catering.id, fueling.id, baggage_load.id],
        requires_jetbridge=True,
    )
    turnaround.add_activity(boarding)

    # Add customs inspection for international flights
    if is_international:
        # Customs time scales with passenger count
        customs_time = 10.0 + (passenger_count / 30.0)  # Base + ~2 min per 60 pax
        customs = TurnaroundActivity(
            activity_type=ActivityType.CUSTOMS_INSPECTION,
            planned_duration_minutes=customs_time,
            minimum_duration_minutes=customs_time * 0.7,
            maximum_duration_minutes=customs_time * 2.0,
            dependencies=[deplaning.id],
        )
        turnaround.add_activity(customs)

    # Calculate minimum ground time from critical path
    # Critical path: deplaning -> (cleaning OR catering OR fueling) -> boarding
    critical_path_time = (
        durations.deplaning_minutes +
        max(durations.cleaning_minutes, durations.catering_minutes, 15.0) +
        durations.boarding_minutes
    )

    turnaround.minimum_ground_time_minutes = critical_path_time
    turnaround.planned_ground_time_minutes = critical_path_time * 1.15  # 15% buffer

    return turnaround
