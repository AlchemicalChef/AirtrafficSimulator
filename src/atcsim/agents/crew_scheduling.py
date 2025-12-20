"""
Crew Scheduling and Duty Time Management.

Implements FAR Part 117 crew fatigue and duty time requirements for
flight crew scheduling and legality checking.

TLA+ Correspondence:
    specs/tla/CrewScheduling.tla - Formal specification of crew duty rules

Safety Properties (from TLA+ spec):
    - FDPNotExceeded: Flight duty period within limits
    - FlightTimeNotExceeded: Cumulative flight time within limits
    - RestRequirementsMet: Required rest periods observed
    - FatigueCallRespected: Fatigue declarations honored

Regulatory References:
    - 14 CFR Part 117: Flight and Duty Limitations
    - FAA AC 117-1: Flightcrew Member Rest and Fatigue Management
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from enum import Enum, auto
from typing import Dict, List, Optional, Any, TYPE_CHECKING
from uuid import uuid4

from atcsim.agents.human_factors import FatigueLevel, FatigueModifiers

if TYPE_CHECKING:
    pass

logger = logging.getLogger(__name__)


# =============================================================================
# Constants from TLA+ Specification
# =============================================================================

# Part 117.25 - Rest requirements
MIN_REST_PERIOD_MINUTES = 600  # 10 hours minimum rest (117.25(b))
REDUCED_REST_PERIOD_MINUTES = 540  # 9 hours reduced rest (117.25(e))
MIN_REST_PRIOR_TO_FDP = 480  # 8 hours continuous sleep opportunity

# Part 117.23 - Cumulative flight time limits
MAX_FLIGHT_TIME_7_DAY = 4200  # 70 hours in 7 consecutive days
MAX_FLIGHT_TIME_28_DAY = 6000  # 100 hours in 28 consecutive days
MAX_FLIGHT_TIME_365_DAY = 72000  # 1200 hours in 365 consecutive days

# Part 117.19 - Flight time limits per FDP
MAX_FLIGHT_TIME_UNAUGMENTED = 540  # 9 hours unaugmented crew
MAX_FLIGHT_TIME_AUGMENTED_CLASS_1 = 780  # 13 hours with Class 1 rest
MAX_FLIGHT_TIME_AUGMENTED_CLASS_2 = 720  # 12 hours with Class 2 rest
MAX_FLIGHT_TIME_AUGMENTED_CLASS_3 = 660  # 11 hours with Class 3 rest


class CrewStatus(Enum):
    """Crew member duty status (from TLA+ spec)."""

    RESTING = auto()      # Off duty, accumulating rest
    ON_DUTY = auto()      # On duty, not currently flying
    FLYING = auto()       # Actively flying
    RESERVE = auto()      # On reserve/standby duty
    OFF_DUTY = auto()     # Off duty, not resting (travel, etc.)


class RestFacilityClass(Enum):
    """Rest facility class for augmented crew operations (14 CFR 117.3)."""

    NONE = auto()         # No rest facility
    CLASS_3 = auto()      # Seat that reclines 40° with leg/foot rest
    CLASS_2 = auto()      # Lie-flat seat or bunk with privacy
    CLASS_1 = auto()      # Bunk in separate compartment


class FatigueRiskLevel(Enum):
    """Fatigue risk assessment level."""

    LOW = auto()
    MEDIUM = auto()
    HIGH = auto()


@dataclass
class CrewBase:
    """Represents a crew base/domicile."""

    code: str              # Base code (e.g., "JFK", "LAX")
    timezone_offset: int   # UTC offset in minutes
    name: str = ""

    def local_time(self, utc_time: datetime) -> datetime:
        """Convert UTC time to local time at this base."""
        return utc_time + timedelta(minutes=self.timezone_offset)

    def local_hour(self, utc_time: datetime) -> int:
        """Get local hour (0-23) at this base."""
        local = self.local_time(utc_time)
        return local.hour


# =============================================================================
# FDP Limits (Part 117 Table B)
# =============================================================================

def get_max_fdp_minutes(start_hour: int, segments: int) -> int:
    """
    Get maximum FDP in minutes based on report time and segments.

    Implements Part 117 Table B - Maximum Flight Duty Period.

    Args:
        start_hour: Local hour (0-23) when duty starts
        segments: Number of flight segments planned

    Returns:
        Maximum FDP in minutes
    """
    # Early morning starts (0000-0459): most restrictive
    if 0 <= start_hour < 5:
        fdp_by_segments = {
            1: 540,   # 9 hours
            2: 540,   # 9 hours
            3: 510,   # 8.5 hours
        }
        return fdp_by_segments.get(segments, 480)  # 8 hours for 4+

    # Morning starts (0500-1259): moderate
    elif 5 <= start_hour < 13:
        fdp_by_segments = {
            1: 780,   # 13 hours
            2: 750,   # 12.5 hours
            3: 720,   # 12 hours
        }
        return fdp_by_segments.get(segments, 690)  # 11.5 hours for 4+

    # Afternoon starts (1300-1659): moderate
    elif 13 <= start_hour < 17:
        fdp_by_segments = {
            1: 720,   # 12 hours
            2: 690,   # 11.5 hours
            3: 660,   # 11 hours
        }
        return fdp_by_segments.get(segments, 630)  # 10.5 hours for 4+

    # Late evening starts (1700-2359): restrictive
    else:
        fdp_by_segments = {
            1: 660,   # 11 hours
            2: 630,   # 10.5 hours
            3: 600,   # 10 hours
        }
        return fdp_by_segments.get(segments, 570)  # 9.5 hours for 4+


def get_augmented_extension_minutes(facility_class: RestFacilityClass) -> int:
    """
    Get FDP extension for augmented crew operations.

    Per 14 CFR 117.17 - Flight Duty Period Extensions.

    Args:
        facility_class: Class of onboard rest facility

    Returns:
        Additional FDP minutes allowed
    """
    extensions = {
        RestFacilityClass.CLASS_1: 180,  # +3 hours
        RestFacilityClass.CLASS_2: 120,  # +2 hours
        RestFacilityClass.CLASS_3: 60,   # +1 hour
        RestFacilityClass.NONE: 0,
    }
    return extensions.get(facility_class, 0)


# =============================================================================
# Crew Member State
# =============================================================================

@dataclass
class CrewDutyState:
    """
    Complete duty and rest state for a crew member.

    Tracks all values needed for Part 117 compliance checking.
    """

    # Identity
    crew_id: str = field(default_factory=lambda: str(uuid4()))
    name: str = ""
    position: str = "PILOT"  # PILOT, FIRST_OFFICER, CAPTAIN

    # Current status
    status: CrewStatus = CrewStatus.RESTING
    current_base: Optional[CrewBase] = None
    is_acclimated: bool = True  # Acclimated to local time

    # Current duty period tracking
    duty_start_time: Optional[datetime] = None
    flight_time_today_minutes: int = 0  # Flight time in current FDP
    fdp_remaining_minutes: int = 0
    flight_time_remaining_minutes: int = MAX_FLIGHT_TIME_UNAUGMENTED
    segments_today: int = 0

    # Rest tracking
    last_rest_end: Optional[datetime] = None
    rest_duration_minutes: int = MIN_REST_PERIOD_MINUTES + 60  # Start well-rested
    consecutive_days_off: int = 2

    # Cumulative limits (rolling windows)
    flight_time_7_day: int = 0
    flight_time_28_day: int = 0
    flight_time_365_day: int = 0

    # Augmentation
    is_augmented: bool = False
    rest_facility_class: RestFacilityClass = RestFacilityClass.NONE

    # Fatigue management
    has_declared_fatigue: bool = False
    fatigue_risk_level: FatigueRiskLevel = FatigueRiskLevel.LOW

    # Current assignment
    assigned_flight: Optional[str] = None  # Flight ID
    assigned_flight_duration_minutes: int = 0

    # History tracking
    duty_periods_this_week: int = 0
    flights_completed: int = 0
    total_flight_time_minutes: int = 0

    def to_fatigue_level(self) -> FatigueLevel:
        """Convert current state to FatigueLevel for human_factors integration."""
        if self.rest_duration_minutes >= MIN_REST_PERIOD_MINUTES:
            return FatigueLevel.RESTED
        elif self.fdp_remaining_minutes > 240:  # >4 hours remaining
            return FatigueLevel.NORMAL
        elif self.fdp_remaining_minutes > 60:   # >1 hour remaining
            return FatigueLevel.FATIGUED
        else:
            return FatigueLevel.EXHAUSTED


@dataclass
class LegalityCheckResult:
    """Result of a crew legality check."""

    is_legal: bool
    violations: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    fdp_remaining_minutes: int = 0
    flight_time_remaining_minutes: int = 0

    def __bool__(self) -> bool:
        return self.is_legal


# =============================================================================
# Crew Scheduler
# =============================================================================

class CrewScheduler:
    """
    Manages crew scheduling and Part 117 compliance.

    Provides methods to:
    - Check crew legality for flight assignments
    - Track duty time as flights are flown
    - Manage rest periods
    - Handle fatigue declarations

    TLA+ Correspondence:
        Implements the state machine and invariants from CrewScheduling.tla
    """

    def __init__(self):
        """Initialize the crew scheduler."""
        self._crew: Dict[str, CrewDutyState] = {}
        self._bases: Dict[str, CrewBase] = {}
        self._current_time: datetime = datetime.now(timezone.utc)
        self._last_update_time: Optional[datetime] = None

        # Metrics
        self._legality_checks: int = 0
        self._assignments_blocked: int = 0
        self._fatigue_declarations: int = 0

    # -------------------------------------------------------------------------
    # Crew Management
    # -------------------------------------------------------------------------

    def register_crew(self, crew: CrewDutyState) -> None:
        """Register a crew member."""
        self._crew[crew.crew_id] = crew
        logger.info(f"Registered crew member: {crew.crew_id} ({crew.name})")

    def unregister_crew(self, crew_id: str) -> Optional[CrewDutyState]:
        """Unregister a crew member."""
        return self._crew.pop(crew_id, None)

    def get_crew(self, crew_id: str) -> Optional[CrewDutyState]:
        """Get crew member by ID."""
        return self._crew.get(crew_id)

    def get_all_crew(self) -> List[CrewDutyState]:
        """Get all registered crew."""
        return list(self._crew.values())

    def register_base(self, base: CrewBase) -> None:
        """Register a crew base."""
        self._bases[base.code] = base

    def get_base(self, code: str) -> Optional[CrewBase]:
        """Get base by code."""
        return self._bases.get(code)

    # -------------------------------------------------------------------------
    # Time Management
    # -------------------------------------------------------------------------

    def update_time(self, current_time: datetime) -> None:
        """
        Update current simulation time and crew duty/flight times.

        This method should be called periodically (e.g., every simulated minute)
        to properly decrement FDP and flight time for on-duty and flying crew.
        """
        # Calculate elapsed minutes since last update
        elapsed_minutes = 0
        if self._last_update_time:
            delta_seconds = (current_time - self._last_update_time).total_seconds()
            elapsed_minutes = int(delta_seconds / 60)

        self._last_update_time = current_time
        self._current_time = current_time

        # Skip if no time has elapsed
        if elapsed_minutes <= 0:
            return

        for crew in self._crew.values():
            if crew.status == CrewStatus.RESTING:
                # Update rest accumulation for resting crew
                if crew.last_rest_end:
                    delta = (current_time - crew.last_rest_end).total_seconds() / 60
                    crew.rest_duration_minutes = int(delta)

            elif crew.status == CrewStatus.ON_DUTY:
                # Decrement FDP for on-duty crew (FDP counts from report time)
                crew.fdp_remaining_minutes = max(0, crew.fdp_remaining_minutes - elapsed_minutes)

            elif crew.status == CrewStatus.FLYING:
                # Decrement both FDP and flight time for flying crew
                crew.fdp_remaining_minutes = max(0, crew.fdp_remaining_minutes - elapsed_minutes)
                crew.flight_time_remaining_minutes = max(0, crew.flight_time_remaining_minutes - elapsed_minutes)

    # -------------------------------------------------------------------------
    # Legality Checking (Safety Invariants)
    # -------------------------------------------------------------------------

    def check_legality(
        self,
        crew_id: str,
        flight_duration_minutes: int,
        planned_segments: int = 1,
    ) -> LegalityCheckResult:
        """
        Check if crew member is legal to fly a specific flight.

        Implements safety invariants from TLA+ spec:
        - FDPNotExceeded
        - FlightTimeNotExceeded
        - RestRequirementsMet
        - FatigueCallRespected

        Args:
            crew_id: Crew member ID
            flight_duration_minutes: Duration of proposed flight
            planned_segments: Total segments in duty period

        Returns:
            LegalityCheckResult with pass/fail and details
        """
        self._legality_checks += 1

        crew = self._crew.get(crew_id)
        if not crew:
            return LegalityCheckResult(
                is_legal=False,
                violations=["Crew member not found"],
            )

        violations = []
        warnings = []

        # Check 1: Status must be ON_DUTY or RESERVE (not RESTING, FLYING, etc.)
        if crew.status not in {CrewStatus.ON_DUTY, CrewStatus.RESERVE}:
            violations.append(f"Invalid status for flight: {crew.status.name}")

        # Check 2: No fatigue declaration (FatigueCallRespected)
        if crew.has_declared_fatigue:
            violations.append("Crew has declared fatigue - cannot fly")

        # Check 3: FDP remaining (FDPNotExceeded)
        if flight_duration_minutes > crew.fdp_remaining_minutes:
            violations.append(
                f"FDP exceeded: flight {flight_duration_minutes}min > "
                f"remaining {crew.fdp_remaining_minutes}min"
            )

        # Check 4: Flight time remaining in FDP
        if flight_duration_minutes > crew.flight_time_remaining_minutes:
            violations.append(
                f"Flight time exceeded: {flight_duration_minutes}min > "
                f"remaining {crew.flight_time_remaining_minutes}min"
            )

        # Check 5: Rest requirement met (RestRequirementsMet)
        if crew.rest_duration_minutes < MIN_REST_PERIOD_MINUTES:
            violations.append(
                f"Insufficient rest: {crew.rest_duration_minutes}min < "
                f"required {MIN_REST_PERIOD_MINUTES}min"
            )

        # Check 6: Cumulative limits (FlightTimeNotExceeded)
        new_7_day = crew.flight_time_7_day + flight_duration_minutes
        new_28_day = crew.flight_time_28_day + flight_duration_minutes
        new_365_day = crew.flight_time_365_day + flight_duration_minutes

        if new_7_day > MAX_FLIGHT_TIME_7_DAY:
            violations.append(
                f"7-day limit exceeded: {new_7_day}min > {MAX_FLIGHT_TIME_7_DAY}min"
            )
        if new_28_day > MAX_FLIGHT_TIME_28_DAY:
            violations.append(
                f"28-day limit exceeded: {new_28_day}min > {MAX_FLIGHT_TIME_28_DAY}min"
            )
        if new_365_day > MAX_FLIGHT_TIME_365_DAY:
            violations.append(
                f"365-day limit exceeded: {new_365_day}min > {MAX_FLIGHT_TIME_365_DAY}min"
            )

        # Warnings (not violations, but should be monitored)
        if crew.fdp_remaining_minutes < flight_duration_minutes + 30:
            warnings.append("Less than 30 minutes FDP buffer")

        if crew.fatigue_risk_level == FatigueRiskLevel.MEDIUM:
            warnings.append("Elevated fatigue risk")
        elif crew.fatigue_risk_level == FatigueRiskLevel.HIGH:
            warnings.append("High fatigue risk - consider reassignment")

        if new_7_day > MAX_FLIGHT_TIME_7_DAY * 0.9:
            warnings.append(f"Approaching 7-day limit: {new_7_day}/{MAX_FLIGHT_TIME_7_DAY}")

        is_legal = len(violations) == 0

        if not is_legal:
            self._assignments_blocked += 1

        return LegalityCheckResult(
            is_legal=is_legal,
            violations=violations,
            warnings=warnings,
            fdp_remaining_minutes=crew.fdp_remaining_minutes,
            flight_time_remaining_minutes=crew.flight_time_remaining_minutes,
        )

    def is_legal_to_fly(self, crew_id: str, flight_duration_minutes: int) -> bool:
        """Simple boolean check if crew can fly."""
        return self.check_legality(crew_id, flight_duration_minutes).is_legal

    # -------------------------------------------------------------------------
    # Duty Actions (State Transitions)
    # -------------------------------------------------------------------------

    def report_for_duty(
        self,
        crew_id: str,
        planned_segments: int = 1,
    ) -> bool:
        """
        Crew member reports for duty.

        TLA+ Action: ReportForDuty(c)
        Preconditions: RESTING, adequate rest, no fatigue declaration

        Args:
            crew_id: Crew member ID
            planned_segments: Number of planned flight segments

        Returns:
            True if successful
        """
        crew = self._crew.get(crew_id)
        if not crew:
            return False

        # Preconditions
        if crew.status != CrewStatus.RESTING:
            logger.warning(f"Crew {crew_id} cannot report: not resting")
            return False

        if crew.rest_duration_minutes < MIN_REST_PERIOD_MINUTES:
            logger.warning(f"Crew {crew_id} cannot report: insufficient rest")
            return False

        if crew.has_declared_fatigue:
            logger.warning(f"Crew {crew_id} cannot report: fatigue declaration active")
            return False

        # Check cumulative limits
        if crew.flight_time_7_day >= MAX_FLIGHT_TIME_7_DAY:
            logger.warning(f"Crew {crew_id} cannot report: 7-day limit reached")
            return False

        # Transition to ON_DUTY
        crew.status = CrewStatus.ON_DUTY
        crew.duty_start_time = self._current_time
        crew.segments_today = 0
        crew.flight_time_today_minutes = 0

        # Calculate FDP limit based on report time
        if crew.current_base:
            local_hour = crew.current_base.local_hour(self._current_time)
        else:
            local_hour = self._current_time.hour

        base_fdp = get_max_fdp_minutes(local_hour, planned_segments)

        # Apply augmentation extension if applicable
        if crew.is_augmented:
            extension = get_augmented_extension_minutes(crew.rest_facility_class)
            base_fdp += extension

        crew.fdp_remaining_minutes = base_fdp

        # Set flight time limit based on augmentation
        if crew.is_augmented:
            if crew.rest_facility_class == RestFacilityClass.CLASS_1:
                crew.flight_time_remaining_minutes = MAX_FLIGHT_TIME_AUGMENTED_CLASS_1
            elif crew.rest_facility_class == RestFacilityClass.CLASS_2:
                crew.flight_time_remaining_minutes = MAX_FLIGHT_TIME_AUGMENTED_CLASS_2
            elif crew.rest_facility_class == RestFacilityClass.CLASS_3:
                crew.flight_time_remaining_minutes = MAX_FLIGHT_TIME_AUGMENTED_CLASS_3
            else:
                crew.flight_time_remaining_minutes = MAX_FLIGHT_TIME_UNAUGMENTED
        else:
            crew.flight_time_remaining_minutes = MAX_FLIGHT_TIME_UNAUGMENTED

        logger.info(
            f"Crew {crew_id} reported for duty: FDP={base_fdp}min, "
            f"flight_time_limit={crew.flight_time_remaining_minutes}min"
        )

        crew.duty_periods_this_week += 1
        return True

    def assign_to_flight(
        self,
        crew_id: str,
        flight_id: str,
        flight_duration_minutes: int,
    ) -> bool:
        """
        Assign crew member to a flight.

        TLA+ Action: AssignToFlight(c, f)
        Preconditions: ON_DUTY, no current assignment, legal to fly

        Args:
            crew_id: Crew member ID
            flight_id: Flight identifier
            flight_duration_minutes: Expected flight duration

        Returns:
            True if assignment successful
        """
        crew = self._crew.get(crew_id)
        if not crew:
            return False

        # Preconditions
        if crew.status != CrewStatus.ON_DUTY:
            logger.warning(f"Crew {crew_id} not on duty for assignment")
            return False

        if crew.assigned_flight is not None:
            logger.warning(f"Crew {crew_id} already assigned to {crew.assigned_flight}")
            return False

        # Legality check
        legality = self.check_legality(crew_id, flight_duration_minutes)
        if not legality.is_legal:
            logger.warning(
                f"Crew {crew_id} not legal for flight: {legality.violations}"
            )
            return False

        # Make assignment
        crew.assigned_flight = flight_id
        crew.assigned_flight_duration_minutes = flight_duration_minutes

        logger.info(f"Crew {crew_id} assigned to flight {flight_id}")
        return True

    def begin_flight(self, crew_id: str) -> bool:
        """
        Crew begins flying.

        TLA+ Action: BeginFlight(c)
        Preconditions: ON_DUTY, has flight assignment

        Args:
            crew_id: Crew member ID

        Returns:
            True if successful
        """
        crew = self._crew.get(crew_id)
        if not crew:
            return False

        if crew.status != CrewStatus.ON_DUTY:
            return False

        if crew.assigned_flight is None:
            return False

        crew.status = CrewStatus.FLYING
        logger.debug(f"Crew {crew_id} began flying {crew.assigned_flight}")
        return True

    def complete_flight(self, crew_id: str) -> bool:
        """
        Crew completes a flight.

        TLA+ Action: CompleteFlight(c)
        Updates all cumulative time tracking.

        Args:
            crew_id: Crew member ID

        Returns:
            True if successful
        """
        crew = self._crew.get(crew_id)
        if not crew:
            return False

        if crew.status != CrewStatus.FLYING:
            return False

        if crew.assigned_flight is None:
            return False

        duration = crew.assigned_flight_duration_minutes

        # Update time tracking
        crew.flight_time_today_minutes += duration
        crew.fdp_remaining_minutes -= duration
        crew.flight_time_remaining_minutes -= duration
        crew.flight_time_7_day += duration
        crew.flight_time_28_day += duration
        crew.flight_time_365_day += duration
        crew.total_flight_time_minutes += duration
        crew.segments_today += 1
        crew.flights_completed += 1

        # Clear assignment
        flight_id = crew.assigned_flight
        crew.assigned_flight = None
        crew.assigned_flight_duration_minutes = 0

        # Return to ON_DUTY
        crew.status = CrewStatus.ON_DUTY

        # Update fatigue risk based on remaining FDP
        if crew.fdp_remaining_minutes < 60:
            crew.fatigue_risk_level = FatigueRiskLevel.HIGH
        elif crew.fdp_remaining_minutes < 180:
            crew.fatigue_risk_level = FatigueRiskLevel.MEDIUM
        else:
            crew.fatigue_risk_level = FatigueRiskLevel.LOW

        logger.info(
            f"Crew {crew_id} completed flight {flight_id}: "
            f"FDP remaining={crew.fdp_remaining_minutes}min"
        )
        return True

    def end_duty(self, crew_id: str) -> bool:
        """
        End duty and begin rest period.

        TLA+ Action: EndDuty(c)
        Preconditions: ON_DUTY, no flight assignment

        Args:
            crew_id: Crew member ID

        Returns:
            True if successful
        """
        crew = self._crew.get(crew_id)
        if not crew:
            return False

        if crew.status != CrewStatus.ON_DUTY:
            return False

        if crew.assigned_flight is not None:
            logger.warning(f"Crew {crew_id} cannot end duty: has flight assignment")
            return False

        # Transition to RESTING
        crew.status = CrewStatus.RESTING
        crew.last_rest_end = self._current_time
        crew.rest_duration_minutes = 0
        crew.fatigue_risk_level = FatigueRiskLevel.LOW

        # Reset augmentation for next duty period
        crew.is_augmented = False
        crew.rest_facility_class = RestFacilityClass.NONE

        logger.info(f"Crew {crew_id} ended duty, beginning rest")
        return True

    # -------------------------------------------------------------------------
    # Fatigue Management
    # -------------------------------------------------------------------------

    def declare_fatigue(self, crew_id: str, reason: str = "") -> bool:
        """
        Crew declares fatigue (cannot safely operate).

        TLA+ Action: DeclareFatigue(c)
        Per 14 CFR 117.5 - Fitness for duty

        Note: Pilot has final authority on fitness for duty.

        Args:
            crew_id: Crew member ID
            reason: Optional reason for declaration

        Returns:
            True if successful
        """
        crew = self._crew.get(crew_id)
        if not crew:
            return False

        if crew.status not in {CrewStatus.ON_DUTY, CrewStatus.RESERVE}:
            return False

        if crew.has_declared_fatigue:
            return False  # Already declared

        crew.has_declared_fatigue = True
        crew.fatigue_risk_level = FatigueRiskLevel.HIGH
        self._fatigue_declarations += 1

        logger.warning(
            f"Crew {crew_id} declared fatigue: {reason or 'no reason given'}"
        )
        return True

    def remove_from_duty(self, crew_id: str) -> bool:
        """
        Remove fatigued crew from duty.

        TLA+ Action: RemoveFromDuty(c)

        Args:
            crew_id: Crew member ID

        Returns:
            True if successful
        """
        crew = self._crew.get(crew_id)
        if not crew:
            return False

        if not crew.has_declared_fatigue:
            return False

        if crew.status == CrewStatus.RESTING:
            return False  # Already resting

        # Clear any assignment
        crew.assigned_flight = None
        crew.assigned_flight_duration_minutes = 0

        # Begin rest
        crew.status = CrewStatus.RESTING
        crew.last_rest_end = self._current_time
        crew.rest_duration_minutes = 0
        crew.has_declared_fatigue = False

        logger.info(f"Crew {crew_id} removed from duty after fatigue declaration")
        return True

    # -------------------------------------------------------------------------
    # Augmentation Configuration
    # -------------------------------------------------------------------------

    def configure_augmented(
        self,
        crew_id: str,
        facility_class: RestFacilityClass,
    ) -> bool:
        """
        Configure augmented crew operation.

        TLA+ Action: ConfigureAugmented(c, facilityClass)

        Args:
            crew_id: Crew member ID
            facility_class: Class of onboard rest facility

        Returns:
            True if successful
        """
        crew = self._crew.get(crew_id)
        if not crew:
            return False

        if crew.status != CrewStatus.ON_DUTY:
            return False

        if crew.is_augmented:
            return False  # Already configured

        if facility_class == RestFacilityClass.NONE:
            return False  # Need actual facility for augmentation

        # Configure augmentation
        crew.is_augmented = True
        crew.rest_facility_class = facility_class

        # Extend FDP
        extension = get_augmented_extension_minutes(facility_class)
        crew.fdp_remaining_minutes += extension

        # Extend flight time limit
        if facility_class == RestFacilityClass.CLASS_1:
            crew.flight_time_remaining_minutes = MAX_FLIGHT_TIME_AUGMENTED_CLASS_1
        elif facility_class == RestFacilityClass.CLASS_2:
            crew.flight_time_remaining_minutes = MAX_FLIGHT_TIME_AUGMENTED_CLASS_2
        else:
            crew.flight_time_remaining_minutes = MAX_FLIGHT_TIME_AUGMENTED_CLASS_3

        logger.info(
            f"Crew {crew_id} configured for augmented ops: "
            f"{facility_class.name}, +{extension}min FDP"
        )
        return True

    # -------------------------------------------------------------------------
    # Rolling Window Maintenance
    # -------------------------------------------------------------------------

    def decay_cumulative_times(self, hours_elapsed: int) -> None:
        """
        Decay rolling window cumulative times.

        Call this periodically (e.g., every simulated day) to properly
        maintain the 7/28/365 day rolling windows.

        Args:
            hours_elapsed: Hours of simulation time elapsed
        """
        # Simplified decay - proper implementation would track daily totals
        # and remove them as they fall outside the window

        daily_decay_7 = hours_elapsed // 168  # Days outside 7-day window
        daily_decay_28 = hours_elapsed // 672  # Days outside 28-day window
        daily_decay_365 = hours_elapsed // 8760  # Days outside 365-day window

        for crew in self._crew.values():
            # Rough decay based on average daily flight time
            avg_daily = crew.flight_time_7_day / 7 if crew.flight_time_7_day > 0 else 0

            if daily_decay_7 > 0:
                decay = int(avg_daily * daily_decay_7)
                crew.flight_time_7_day = max(0, crew.flight_time_7_day - decay)

            if daily_decay_28 > 0:
                decay = int(avg_daily * daily_decay_28)
                crew.flight_time_28_day = max(0, crew.flight_time_28_day - decay)

            if daily_decay_365 > 0:
                decay = int(avg_daily * daily_decay_365)
                crew.flight_time_365_day = max(0, crew.flight_time_365_day - decay)

    # -------------------------------------------------------------------------
    # Query Methods
    # -------------------------------------------------------------------------

    def get_available_crew(
        self,
        flight_duration_minutes: int,
        base_code: Optional[str] = None,
    ) -> List[CrewDutyState]:
        """
        Get all crew members available for a flight.

        Args:
            flight_duration_minutes: Duration of flight
            base_code: Optional base filter

        Returns:
            List of available crew members
        """
        available = []

        for crew in self._crew.values():
            # Base filter
            if base_code and crew.current_base:
                if crew.current_base.code != base_code:
                    continue

            # Must be on duty
            if crew.status not in {CrewStatus.ON_DUTY, CrewStatus.RESERVE}:
                continue

            # Must be legal
            if self.is_legal_to_fly(crew.crew_id, flight_duration_minutes):
                available.append(crew)

        return available

    def get_crew_needing_rest(self) -> List[CrewDutyState]:
        """Get crew members approaching FDP limits."""
        return [
            crew for crew in self._crew.values()
            if crew.status in {CrewStatus.ON_DUTY, CrewStatus.FLYING}
            and crew.fdp_remaining_minutes < 120  # Less than 2 hours
        ]

    def get_resting_crew(self) -> List[CrewDutyState]:
        """Get all resting crew members."""
        return [
            crew for crew in self._crew.values()
            if crew.status == CrewStatus.RESTING
        ]

    def get_crew_by_base(self, base_code: str) -> List[CrewDutyState]:
        """Get all crew at a specific base."""
        return [
            crew for crew in self._crew.values()
            if crew.current_base and crew.current_base.code == base_code
        ]

    # -------------------------------------------------------------------------
    # Metrics
    # -------------------------------------------------------------------------

    def get_metrics(self) -> Dict[str, Any]:
        """Get scheduler metrics."""
        status_counts = {}
        for status in CrewStatus:
            status_counts[status.name] = sum(
                1 for c in self._crew.values() if c.status == status
            )

        return {
            "total_crew": len(self._crew),
            "bases": len(self._bases),
            "status_counts": status_counts,
            "legality_checks": self._legality_checks,
            "assignments_blocked": self._assignments_blocked,
            "fatigue_declarations": self._fatigue_declarations,
        }


# =============================================================================
# Factory Functions
# =============================================================================

def create_crew_member(
    name: str,
    position: str = "PILOT",
    base: Optional[CrewBase] = None,
    crew_id: Optional[str] = None,
) -> CrewDutyState:
    """
    Create a new crew member.

    Args:
        name: Crew member name
        position: Position (PILOT, FIRST_OFFICER, CAPTAIN)
        base: Home base
        crew_id: Optional ID (generated if not provided)

    Returns:
        New CrewDutyState instance
    """
    return CrewDutyState(
        crew_id=crew_id or str(uuid4()),
        name=name,
        position=position,
        current_base=base,
        status=CrewStatus.RESTING,
        rest_duration_minutes=MIN_REST_PERIOD_MINUTES + 120,  # Start well-rested
    )


def create_crew_base(
    code: str,
    name: str = "",
    timezone_offset_hours: float = 0,
) -> CrewBase:
    """
    Create a crew base.

    Args:
        code: ICAO code (e.g., "JFK")
        name: Full name
        timezone_offset_hours: UTC offset in hours

    Returns:
        New CrewBase instance
    """
    return CrewBase(
        code=code,
        name=name or code,
        timezone_offset=int(timezone_offset_hours * 60),
    )


def create_scheduler() -> CrewScheduler:
    """Create a new crew scheduler instance."""
    return CrewScheduler()


# =============================================================================
# Utility Functions for Integration
# =============================================================================

def calculate_required_rest(
    fdp_duration_minutes: int,
    crossed_time_zones: int = 0,
) -> int:
    """
    Calculate required rest period after a duty period.

    Per 14 CFR 117.25 rest requirements.

    Args:
        fdp_duration_minutes: Duration of completed FDP
        crossed_time_zones: Number of time zones crossed

    Returns:
        Required rest in minutes
    """
    base_rest = MIN_REST_PERIOD_MINUTES

    # Additional rest for long duty periods
    if fdp_duration_minutes > 720:  # > 12 hours
        base_rest += 60

    # Additional rest for significant time zone changes
    if crossed_time_zones >= 4:
        base_rest += 120  # Extra 2 hours for major time zone changes

    return base_rest


def validate_crew_pairing(
    crew_list: List[CrewDutyState],
    scheduler: CrewScheduler,
    flights: List[Dict[str, Any]],
) -> LegalityCheckResult:
    """
    Validate an entire crew pairing (sequence of flights).

    Args:
        crew_list: Crew members in the pairing
        scheduler: Crew scheduler instance
        flights: List of flights with duration_minutes

    Returns:
        Combined legality check result
    """
    all_violations = []
    all_warnings = []

    for crew in crew_list:
        cumulative_time = 0
        for flight in flights:
            duration = flight.get("duration_minutes", 60)
            cumulative_time += duration

            result = scheduler.check_legality(
                crew.crew_id,
                cumulative_time,
                planned_segments=len(flights),
            )

            if not result.is_legal:
                all_violations.extend(
                    f"[{crew.name}] {v}" for v in result.violations
                )
            all_warnings.extend(
                f"[{crew.name}] {w}" for w in result.warnings
            )

    return LegalityCheckResult(
        is_legal=len(all_violations) == 0,
        violations=all_violations,
        warnings=all_warnings,
    )
