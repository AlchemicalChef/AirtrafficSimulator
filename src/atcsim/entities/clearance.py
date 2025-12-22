"""
ATC Clearance entity and related models.

Defines clearances issued by controllers to aircraft.

Implements invariants from Clearances.als:
- Clearance dependencies (takeoff requires IFR, landing requires approach)
- Clearance conflicts (no simultaneous takeoff/landing, unique altitude/heading/speed)
- Clearance authority (only controlling position can issue)
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from enum import Enum, auto
from typing import Any, Optional, TYPE_CHECKING
from uuid import uuid4

if TYPE_CHECKING:
    from atcsim.entities.aircraft import Aircraft

logger = logging.getLogger(__name__)


class ClearanceType(Enum):
    """Types of ATC clearances."""

    # IFR clearances
    IFR_CLEARANCE = auto()  # Full route clearance
    IFR_RELEASE = auto()  # Release for departure

    # Ground movement
    PUSHBACK = auto()  # Cleared to push back
    TAXI = auto()  # Taxi clearance
    HOLD_SHORT = auto()  # Hold short of runway
    CROSS_RUNWAY = auto()  # Cleared to cross runway
    LINE_UP_WAIT = auto()  # Line up and wait (position and hold)

    # Takeoff/landing
    TAKEOFF = auto()  # Cleared for takeoff
    LAND = auto()  # Cleared to land
    TOUCH_AND_GO = auto()  # Cleared touch and go
    STOP_AND_GO = auto()  # Cleared stop and go
    LOW_APPROACH = auto()  # Cleared low approach
    OPTION = auto()  # Cleared for the option

    # Altitude
    CLIMB_MAINTAIN = auto()  # Climb and maintain altitude
    DESCEND_MAINTAIN = auto()  # Descend and maintain altitude
    CROSS_AT = auto()  # Cross fix at altitude
    MAINTAIN = auto()  # Maintain altitude

    # Heading/routing
    HEADING = auto()  # Fly heading
    TURN = auto()  # Turn left/right heading
    DIRECT = auto()  # Proceed direct to fix
    RESUME_NAVIGATION = auto()  # Resume own navigation

    # Speed
    SPEED = auto()  # Maintain speed
    REDUCE_SPEED = auto()  # Reduce speed
    INCREASE_SPEED = auto()  # Increase speed
    RESUME_SPEED = auto()  # Resume normal speed

    # Approach
    APPROACH = auto()  # Cleared approach
    VISUAL_APPROACH = auto()  # Cleared visual approach
    CONTACT_APPROACH = auto()  # Cleared contact approach
    CIRCLE_TO_LAND = auto()  # Circle to land (FAA 7110.65 5-4-24)

    # Special VFR (FAA 7110.65 5-4-8)
    SPECIAL_VFR = auto()  # Special VFR clearance

    # Holding
    HOLD = auto()  # Hold at fix
    CANCEL_HOLD = auto()  # Cancel hold, proceed

    # Frequency
    CONTACT = auto()  # Contact frequency
    MONITOR = auto()  # Monitor frequency

    # Miscellaneous
    SQUAWK = auto()  # Squawk code
    IDENT = auto()  # Ident
    ALTITUDE_RESTRICTION_CANCEL = auto()  # Cancel altitude restriction
    SPEED_RESTRICTION_CANCEL = auto()  # Cancel speed restriction


class ClearanceStatus(Enum):
    """Status of a clearance."""

    ISSUED = auto()  # Clearance issued, awaiting readback
    READ_BACK = auto()  # Pilot has read back correctly
    ACKNOWLEDGED = auto()  # Controller acknowledged readback
    IN_PROGRESS = auto()  # Aircraft is complying
    COMPLETED = auto()  # Clearance fully complied with
    AMENDED = auto()  # Clearance was amended
    CANCELLED = auto()  # Clearance was cancelled
    REJECTED = auto()  # Pilot unable to comply


@dataclass
class Clearance:
    """
    An ATC clearance issued to an aircraft.

    Clearances are the primary mechanism for controllers to direct traffic.
    """

    id: str = field(default_factory=lambda: str(uuid4()))

    # Clearance details
    clearance_type: ClearanceType = ClearanceType.IFR_CLEARANCE
    status: ClearanceStatus = ClearanceStatus.ISSUED

    # Parties
    aircraft_callsign: str = ""
    issued_by: str = ""  # Controller position ID
    frequency: str = ""  # Frequency issued on

    # Timing
    issued_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    read_back_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None

    # Clearance content (varies by type)
    altitude: Optional[int] = None  # Feet
    heading: Optional[int] = None  # Degrees magnetic
    speed: Optional[int] = None  # Knots IAS
    mach: Optional[float] = None  # Mach number

    # Route elements
    fix: Optional[str] = None  # Direct to / cross at fix
    route: Optional[list[str]] = None  # Full route
    runway: Optional[str] = None  # Runway assignment
    approach: Optional[str] = None  # Approach procedure

    # Holding
    hold_fix: Optional[str] = None
    hold_direction: Optional[str] = None  # "LEFT" or "RIGHT"
    hold_inbound_course: Optional[int] = None
    hold_leg_length: Optional[str] = None  # "1 MIN" or "5 NM"
    expect_further_clearance: Optional[datetime] = None

    # Taxi route
    taxi_route: Optional[list[str]] = None  # ["A", "K", "Hold short 13R"]
    taxi_restrictions: Optional[list[str]] = None

    # Runway crossing per FAA 7110.65 3-10-9
    crossing_runway: Optional[str] = None  # Runway being crossed
    crossing_point: Optional[str] = None  # Taxiway/intersection for crossing

    # Squawk
    squawk_code: Optional[str] = None

    # Restrictions
    restrictions: list[str] = field(default_factory=list)

    # Readback verification
    expected_readback: Optional[str] = None
    actual_readback: Optional[str] = None
    readback_correct: bool = False

    # Amendments
    amends_clearance_id: Optional[str] = None
    amended_by_clearance_id: Optional[str] = None

    # Additional clearance data per FAA 7110.65 3-1-2
    void_time: Optional[datetime] = None  # Clearance void if not airborne by this time
    flight_plan_id: Optional[str] = None  # Associated flight plan reference
    departure_frequency: Optional[str] = None  # Departure control frequency

    def validate_speed_restriction(
        self, current_altitude_ft: int = 0, in_class_b_c_d: bool = False
    ) -> tuple[bool, Optional[str]]:
        """
        Validate speed restriction per FAR 91.117.

        Per FAR 91.117:
        - Maximum 250 KIAS below 10,000 feet MSL
        - Maximum 200 KIAS in Class B/C/D airspace below 2,500 feet AGL
          within 4 nautical miles of primary airport

        Args:
            current_altitude_ft: Current altitude in feet MSL
            in_class_b_c_d: Whether in Class B, C, or D airspace

        Returns:
            Tuple of (is_valid, violation_message)
        """
        if self.speed is None:
            return True, None

        # Check 250kt limit below 10,000ft MSL
        if current_altitude_ft < 10000 and self.speed > 250:
            return False, (
                f"Speed {self.speed}kt exceeds 250kt limit below 10,000ft "
                f"(FAR 91.117)"
            )

        # Check 200kt limit in Class B/C/D below 2,500ft AGL
        if in_class_b_c_d and current_altitude_ft < 2500 and self.speed > 200:
            return False, (
                f"Speed {self.speed}kt exceeds 200kt limit in Class B/C/D "
                f"airspace below 2,500ft AGL (FAR 91.117)"
            )

        return True, None

    def check_void_time(self) -> tuple[bool, Optional[str]]:
        """
        Check if clearance is still valid per void time (FAA 7110.65 3-1-5).

        IFR clearances may include a void time - if the aircraft is not
        airborne by this time, the clearance is automatically cancelled.

        Returns:
            Tuple of (is_valid, reason_if_expired)
        """
        if self.void_time is None:
            return True, None

        now = datetime.now(timezone.utc)
        if now > self.void_time:
            return False, (
                f"Clearance void time {self.void_time.strftime('%H%MZ')} "
                f"has expired. Clearance is cancelled per FAA 7110.65 3-1-5."
            )

        return True, None

    def check_efc_time(self) -> tuple[bool, Optional[str]]:
        """
        Check Expect Further Clearance (EFC) time for holds (FAA 7110.65 4-6).

        When aircraft is in holding, the EFC time represents when they should
        expect to receive further clearance. If past EFC without new clearance,
        this indicates a potential issue.

        Returns:
            Tuple of (efc_passed, message)
        """
        if self.clearance_type != ClearanceType.HOLD:
            return False, None

        if self.expect_further_clearance is None:
            return False, "No EFC time assigned for hold - required per FAA 7110.65 4-6"

        now = datetime.now(timezone.utc)
        if now > self.expect_further_clearance:
            return True, (
                f"EFC time {self.expect_further_clearance.strftime('%H%MZ')} "
                f"has passed. Controller must issue new clearance."
            )

        return False, None

    def validate_craft_components(self) -> tuple[bool, list[str]]:
        """
        Validate CRAFT components for IFR clearance per FAA 7110.65 3-1-2.

        CRAFT = Clearance limit, Route, Altitude, Frequency, Transponder

        This validation only applies to IFR_CLEARANCE type. Other clearance
        types have different required components.

        Returns:
            Tuple of (is_valid, list of missing components)
        """
        # CRAFT validation only applies to full IFR clearances
        if self.clearance_type != ClearanceType.IFR_CLEARANCE:
            return True, []

        missing = []

        # C - Clearance limit (destination or fix)
        if not self.fix and not self.route:
            missing.append("Clearance limit (destination/fix)")

        # R - Route (can be "as filed" if route exists, or explicit route)
        # Having either a fix (direct) or a route satisfies this
        if not self.route and not self.fix:
            missing.append("Route")

        # A - Altitude (initial or expected)
        if self.altitude is None or self.altitude == 0:
            missing.append("Altitude assignment")

        # F - Frequency (departure frequency)
        # Can be in departure_frequency field or general frequency field
        if not self.departure_frequency and not self.frequency:
            missing.append("Departure frequency")

        # T - Transponder (squawk code)
        if not self.squawk_code:
            missing.append("Transponder code (squawk)")

        is_valid = len(missing) == 0

        if not is_valid:
            logger.debug(
                f"CRAFT validation failed for {self.aircraft_callsign}: "
                f"missing {missing}"
            )

        return is_valid, missing

    def issue_with_craft_validation(self) -> tuple[bool, list[str]]:
        """
        Validate CRAFT components before issuing clearance.

        Per FAA 7110.65 3-1-2, IFR clearances must contain all CRAFT
        components. This method validates and logs any issues.

        Returns:
            Tuple of (is_valid, list of missing components)
        """
        is_valid, missing = self.validate_craft_components()

        if not is_valid:
            logger.warning(
                f"IFR clearance for {self.aircraft_callsign} missing CRAFT "
                f"components: {', '.join(missing)}"
            )

        return is_valid, missing

    def mark_read_back(self, correct: bool = True) -> None:
        """Mark the clearance as read back."""
        self.status = ClearanceStatus.READ_BACK
        self.read_back_at = datetime.now(timezone.utc)
        self.readback_correct = correct

    def mark_acknowledged(self) -> None:
        """Mark the clearance as acknowledged by controller."""
        self.status = ClearanceStatus.ACKNOWLEDGED

    def mark_in_progress(self) -> None:
        """Mark the clearance as being complied with."""
        self.status = ClearanceStatus.IN_PROGRESS

    def mark_completed(self) -> None:
        """Mark the clearance as completed."""
        self.status = ClearanceStatus.COMPLETED
        self.completed_at = datetime.now(timezone.utc)

    def cancel(self) -> None:
        """Cancel this clearance."""
        self.status = ClearanceStatus.CANCELLED

    def to_phraseology(self) -> str:
        """
        Convert clearance to standard ATC phraseology.

        This generates the controller's transmission for this clearance.
        """
        parts = [self.aircraft_callsign]

        if self.clearance_type == ClearanceType.TAKEOFF:
            parts.append(f"runway {self.runway}")
            if self.heading:
                parts.append(f"fly heading {self.heading:03d}")
            parts.append("cleared for takeoff")

        elif self.clearance_type == ClearanceType.LAND:
            parts.append(f"runway {self.runway}")
            parts.append("cleared to land")

        elif self.clearance_type == ClearanceType.CLIMB_MAINTAIN:
            parts.append(f"climb and maintain {self._format_altitude(self.altitude)}")

        elif self.clearance_type == ClearanceType.DESCEND_MAINTAIN:
            parts.append(f"descend and maintain {self._format_altitude(self.altitude)}")

        elif self.clearance_type == ClearanceType.HEADING:
            direction = ""
            if self.heading:
                parts.append(f"fly heading {self.heading:03d}")

        elif self.clearance_type == ClearanceType.TURN:
            direction = "left" if self.heading and self.heading < 180 else "right"
            parts.append(f"turn {direction} heading {self.heading:03d}")

        elif self.clearance_type == ClearanceType.DIRECT:
            parts.append(f"proceed direct {self.fix}")

        elif self.clearance_type == ClearanceType.SPEED:
            parts.append(f"maintain {self.speed} knots")

        elif self.clearance_type == ClearanceType.APPROACH:
            parts.append(f"cleared {self.approach} approach")
            if self.runway:
                parts.append(f"runway {self.runway}")

        elif self.clearance_type == ClearanceType.VISUAL_APPROACH:
            # FAA 7110.65 5-4-23: Visual approach clearance
            parts.append("cleared visual approach")
            if self.runway:
                parts.append(f"runway {self.runway}")
            # If following traffic
            if hasattr(self, 'preceding_traffic') and self.preceding_traffic:
                parts.append(f"follow {self.preceding_traffic}")

        elif self.clearance_type == ClearanceType.CIRCLE_TO_LAND:
            # FAA 7110.65 5-4-24: Circle-to-land approach
            parts.append(f"cleared {self.approach} approach")
            if self.runway:
                parts.append(f"circle to land runway {self.runway}")
            else:
                parts.append("circle to land")

        elif self.clearance_type == ClearanceType.SPECIAL_VFR:
            # FAA 7110.65 5-4-8: Special VFR clearance
            parts.append("cleared to operate special VFR")
            if hasattr(self, 'special_vfr_destination') and self.special_vfr_destination:
                parts.append(f"to {self.special_vfr_destination}")
            if self.altitude:
                parts.append(f"maintain special VFR at or below {self._format_altitude(self.altitude)}")
            # Night SVFR requires instrument rating
            if hasattr(self, 'is_night_svfr') and self.is_night_svfr:
                parts.append("night operations require instrument rating")

        elif self.clearance_type == ClearanceType.HOLD:
            parts.append(f"hold {self.hold_direction} at {self.hold_fix}")
            parts.append(f"as published" if not self.hold_inbound_course else
                        f"{self.hold_inbound_course:03d} inbound")
            if self.expect_further_clearance:
                parts.append(f"expect further clearance at {self.expect_further_clearance.strftime('%H%M')}")

        elif self.clearance_type == ClearanceType.TAXI:
            if self.taxi_route:
                route_str = " ".join(self.taxi_route)
                parts.append(f"taxi to {self.runway} via {route_str}")
            else:
                parts.append(f"taxi to {self.runway}")

        elif self.clearance_type == ClearanceType.CROSS_RUNWAY:
            # FAA 7110.65 3-10-9: Runway crossing clearance
            rwy = self.crossing_runway or self.runway
            if self.crossing_point:
                parts.append(f"cross runway {rwy} at {self.crossing_point}")
            else:
                parts.append(f"cross runway {rwy}")
            # Add altitude restriction if applicable (for intersection departures)
            if self.altitude:
                parts.append(f"maintain {self._format_altitude(self.altitude)} or below until past")

        elif self.clearance_type == ClearanceType.HOLD_SHORT:
            # Hold short of runway
            rwy = self.crossing_runway or self.runway
            parts.append(f"hold short of runway {rwy}")

        elif self.clearance_type == ClearanceType.CONTACT:
            parts.append(f"contact {self.issued_by} {self.frequency}")

        elif self.clearance_type == ClearanceType.SQUAWK:
            parts.append(f"squawk {self.squawk_code}")

        elif self.clearance_type == ClearanceType.IFR_CLEARANCE:
            parts.append("cleared to")
            parts.append(self.fix or "destination")
            if self.route:
                parts.append(f"as filed" if len(self.route) > 3 else " ".join(self.route))
            if self.altitude:
                parts.append(f"climb via SID")
                parts.append(f"expect {self._format_altitude(self.altitude)}")
            if self.squawk_code:
                parts.append(f"squawk {self.squawk_code}")

        # Add any restrictions
        for restriction in self.restrictions:
            parts.append(restriction)

        return " ".join(parts)

    def _format_altitude(self, altitude: Optional[int]) -> str:
        """Format altitude for phraseology."""
        if altitude is None:
            return ""
        if altitude >= 18000:
            return f"flight level {altitude // 100}"
        return f"{altitude}"

    def __repr__(self) -> str:
        return (
            f"Clearance({self.clearance_type.name} to {self.aircraft_callsign}, "
            f"status={self.status.name})"
        )


class ClearanceValidationError(Exception):
    """Raised when a clearance fails validation."""

    def __init__(self, message: str, clearance_type: ClearanceType, reason: str):
        super().__init__(message)
        self.clearance_type = clearance_type
        self.reason = reason


@dataclass
class ClearanceValidator:
    """
    Validates clearances against Alloy specification invariants.

    Implements the safety constraints from Clearances.als:
    - Dependency checking (e.g., takeoff requires IFR clearance)
    - Conflict detection (e.g., no simultaneous takeoff/landing)
    - Authority validation (only controlling position can issue)

    Per FAA 7110.65, clearances must be properly sequenced.
    """

    # Clearance dependency graph: child -> required parents
    DEPENDENCIES: dict[ClearanceType, set[ClearanceType]] = field(default_factory=lambda: {
        # Ground movement dependencies
        ClearanceType.PUSHBACK: {ClearanceType.IFR_CLEARANCE},
        ClearanceType.TAXI: {ClearanceType.PUSHBACK},
        ClearanceType.LINE_UP_WAIT: {ClearanceType.TAXI},
        ClearanceType.TAKEOFF: {ClearanceType.IFR_CLEARANCE},

        # Arrival dependencies
        ClearanceType.LAND: {ClearanceType.APPROACH},
        ClearanceType.TOUCH_AND_GO: {ClearanceType.APPROACH},
        ClearanceType.STOP_AND_GO: {ClearanceType.APPROACH},
        ClearanceType.LOW_APPROACH: {ClearanceType.APPROACH},
        ClearanceType.OPTION: {ClearanceType.APPROACH},

        # Visual/contact approach dependencies (IFR flight)
        ClearanceType.CONTACT_APPROACH: {ClearanceType.IFR_CLEARANCE},

        # Cancellation dependencies
        ClearanceType.CANCEL_HOLD: {ClearanceType.HOLD},
        ClearanceType.RESUME_NAVIGATION: {ClearanceType.HEADING},
        ClearanceType.RESUME_SPEED: {ClearanceType.SPEED},
        ClearanceType.ALTITUDE_RESTRICTION_CANCEL: {ClearanceType.CLIMB_MAINTAIN, ClearanceType.DESCEND_MAINTAIN},
        ClearanceType.SPEED_RESTRICTION_CANCEL: {ClearanceType.SPEED},
    })

    # Mutually exclusive clearance sets
    CONFLICTS: list[set[ClearanceType]] = field(default_factory=lambda: [
        # Takeoff and landing are mutually exclusive
        {ClearanceType.TAKEOFF, ClearanceType.LAND},
        # Takeoff conflicts with all landing-type operations
        {ClearanceType.TAKEOFF, ClearanceType.TOUCH_AND_GO},
        {ClearanceType.TAKEOFF, ClearanceType.STOP_AND_GO},
        {ClearanceType.TAKEOFF, ClearanceType.LOW_APPROACH},
        {ClearanceType.TAKEOFF, ClearanceType.OPTION},
        # Visual and contact approach are mutually exclusive
        {ClearanceType.VISUAL_APPROACH, ClearanceType.CONTACT_APPROACH},
    ])

    # Unique clearance types (only one allowed at a time)
    UNIQUE_TYPES: set[ClearanceType] = field(default_factory=lambda: {
        ClearanceType.CLIMB_MAINTAIN,
        ClearanceType.DESCEND_MAINTAIN,
        ClearanceType.MAINTAIN,
        ClearanceType.HEADING,
        ClearanceType.TURN,
        ClearanceType.SPEED,
        ClearanceType.REDUCE_SPEED,
        ClearanceType.INCREASE_SPEED,
    })

    # Runway operation types (only one allowed at a time)
    RUNWAY_OPERATIONS: set[ClearanceType] = field(default_factory=lambda: {
        ClearanceType.LAND,
        ClearanceType.TOUCH_AND_GO,
        ClearanceType.STOP_AND_GO,
        ClearanceType.LOW_APPROACH,
        ClearanceType.OPTION,
    })

    def validate(
        self,
        new_clearance: Clearance,
        active_clearances: dict[str, Clearance] | list[Clearance],
        controlling_position: Optional[str] = None,
    ) -> tuple[bool, Optional[str]]:
        """
        Validate a clearance against all invariants.

        Args:
            new_clearance: The clearance to validate
            active_clearances: Currently active clearances (dict by callsign or list)
            controlling_position: The position ID that controls this aircraft

        Returns:
            Tuple of (is_valid, error_message)
        """
        callsign = new_clearance.aircraft_callsign
        clearance_type = new_clearance.clearance_type

        # Normalize to list for internal processing
        if isinstance(active_clearances, dict):
            clearance_list = list(active_clearances.values())
        else:
            clearance_list = active_clearances

        # 1. Check clearance authority (Alloy: ClearanceFromController)
        if controlling_position and new_clearance.issued_by != controlling_position:
            return False, f"Clearance must be issued by controlling position ({controlling_position})"

        # 2. Check dependencies (Alloy: TakeoffRequiresIFR, LandingRequiresApproach, etc.)
        dep_result = self._check_dependencies(clearance_type, clearance_list, callsign)
        if not dep_result[0]:
            return dep_result

        # 3. Check conflicts (Alloy: NoTakeoffAndLanding, MutuallyExclusiveRunwayOperations)
        conflict_result = self._check_conflicts(clearance_type, clearance_list, callsign)
        if not conflict_result[0]:
            return conflict_result

        # 4. Check uniqueness (Alloy: SingleAltitude, SingleHeading, SingleSpeed)
        unique_result = self._check_uniqueness(clearance_type, clearance_list, callsign)
        if not unique_result[0]:
            return unique_result

        return True, None

    def _check_dependencies(
        self,
        clearance_type: ClearanceType,
        clearance_list: list[Clearance],
        callsign: str,
    ) -> tuple[bool, Optional[str]]:
        """Check that required prerequisite clearances exist."""
        required = self.DEPENDENCIES.get(clearance_type, set())
        if not required:
            return True, None

        # Get all active clearance types for this aircraft
        aircraft_clearances = self._get_aircraft_clearances(clearance_list, callsign)
        active_types = {c.clearance_type for c in aircraft_clearances}

        # For ALTITUDE_RESTRICTION_CANCEL, need either climb or descend
        if clearance_type == ClearanceType.ALTITUDE_RESTRICTION_CANCEL:
            if ClearanceType.CLIMB_MAINTAIN in active_types or ClearanceType.DESCEND_MAINTAIN in active_types:
                return True, None
            return False, "Altitude restriction cancel requires prior altitude clearance"

        # Check if any required clearance is present
        missing = required - active_types
        if missing:
            missing_names = [ct.name for ct in missing]
            return False, f"{clearance_type.name} requires: {', '.join(missing_names)}"

        return True, None

    def _check_conflicts(
        self,
        clearance_type: ClearanceType,
        clearance_list: list[Clearance],
        callsign: str,
    ) -> tuple[bool, Optional[str]]:
        """Check for mutually exclusive clearance conflicts."""
        aircraft_clearances = self._get_aircraft_clearances(clearance_list, callsign)
        active_types = {c.clearance_type for c in aircraft_clearances}

        # Check each conflict set
        for conflict_set in self.CONFLICTS:
            if clearance_type in conflict_set:
                conflicting = conflict_set.intersection(active_types) - {clearance_type}
                if conflicting:
                    conflict_names = [ct.name for ct in conflicting]
                    return False, f"{clearance_type.name} conflicts with: {', '.join(conflict_names)}"

        # Check runway operations (only one at a time)
        if clearance_type in self.RUNWAY_OPERATIONS:
            existing_runway_ops = active_types.intersection(self.RUNWAY_OPERATIONS)
            if existing_runway_ops:
                op_names = [ct.name for ct in existing_runway_ops]
                return False, f"Only one runway operation allowed; existing: {', '.join(op_names)}"

        return True, None

    def _check_uniqueness(
        self,
        clearance_type: ClearanceType,
        clearance_list: list[Clearance],
        callsign: str,
    ) -> tuple[bool, Optional[str]]:
        """Check that only one of unique-type clearances exists."""
        if clearance_type not in self.UNIQUE_TYPES:
            return True, None

        aircraft_clearances = self._get_aircraft_clearances(clearance_list, callsign)

        # Group unique types by category
        altitude_types = {ClearanceType.CLIMB_MAINTAIN, ClearanceType.DESCEND_MAINTAIN, ClearanceType.MAINTAIN}
        heading_types = {ClearanceType.HEADING, ClearanceType.TURN}
        speed_types = {ClearanceType.SPEED, ClearanceType.REDUCE_SPEED, ClearanceType.INCREASE_SPEED}

        for clearance in aircraft_clearances:
            existing_type = clearance.clearance_type

            # Check altitude conflict
            if clearance_type in altitude_types and existing_type in altitude_types:
                return False, f"Only one altitude clearance allowed; existing: {existing_type.name}"

            # Check heading conflict
            if clearance_type in heading_types and existing_type in heading_types:
                return False, f"Only one heading clearance allowed; existing: {existing_type.name}"

            # Check speed conflict
            if clearance_type in speed_types and existing_type in speed_types:
                return False, f"Only one speed clearance allowed; existing: {existing_type.name}"

        return True, None

    def _get_aircraft_clearances(
        self,
        clearance_list: list[Clearance],
        callsign: str,
    ) -> list[Clearance]:
        """Get all active clearances for a specific aircraft from a list."""
        result = []
        for clearance in clearance_list:
            if (clearance.aircraft_callsign == callsign and
                clearance.status not in (ClearanceStatus.COMPLETED, ClearanceStatus.CANCELLED)):
                result.append(clearance)
        return result

    def has_prerequisite(
        self,
        clearance_type: ClearanceType,
        clearances: dict[str, Clearance] | list[Clearance],
        callsign: str,
    ) -> bool:
        """Check if prerequisites for a clearance type are met."""
        if isinstance(clearances, dict):
            clearance_list = list(clearances.values())
        else:
            clearance_list = clearances
        result, _ = self._check_dependencies(clearance_type, clearance_list, callsign)
        return result

    def check_runway_conflicts(
        self,
        runway: str,
        clearance_type: ClearanceType,
        all_clearances: dict[str, Clearance],
    ) -> tuple[bool, Optional[str]]:
        """
        Check for runway conflicts across all aircraft.

        Per Alloy NoTakeoffAndLanding: Cannot have both takeoff and landing
        on the same runway simultaneously.

        Args:
            runway: The runway identifier
            clearance_type: The proposed clearance type
            all_clearances: All active clearances across all aircraft

        Returns:
            Tuple of (is_valid, error_message)
        """
        if clearance_type not in (
            ClearanceType.TAKEOFF,
            ClearanceType.LAND,
            ClearanceType.TOUCH_AND_GO,
            ClearanceType.STOP_AND_GO,
            ClearanceType.LOW_APPROACH,
            ClearanceType.OPTION,
        ):
            return True, None

        takeoff_types = {ClearanceType.TAKEOFF}
        landing_types = {ClearanceType.LAND, ClearanceType.TOUCH_AND_GO,
                        ClearanceType.STOP_AND_GO, ClearanceType.LOW_APPROACH,
                        ClearanceType.OPTION}

        for callsign, clearance in all_clearances.items():
            if clearance.runway != runway:
                continue
            if clearance.status in (ClearanceStatus.COMPLETED, ClearanceStatus.CANCELLED):
                continue

            existing_type = clearance.clearance_type

            # Takeoff conflicts with any landing operation on same runway
            if clearance_type in takeoff_types and existing_type in landing_types:
                return False, f"Cannot issue takeoff: {callsign} has {existing_type.name} on {runway}"

            if clearance_type in landing_types and existing_type in takeoff_types:
                return False, f"Cannot issue {clearance_type.name}: {callsign} has takeoff on {runway}"

        return True, None


# =============================================================================
# CLEARANCE MANAGER - FAA 7110.65 COMPLIANCE ENHANCEMENTS
# =============================================================================


class ClearanceSequenceViolation(Exception):
    """Raised when clearance sequencing is violated per FAA 7110.65."""

    def __init__(self, message: str, required_sequence: list[ClearanceType]):
        super().__init__(message)
        self.required_sequence = required_sequence


class HoldShortViolation(Exception):
    """
    Critical safety violation per FAA 7110.65 3-7-2.

    Hold-short violations are runway incursion risks and require
    immediate escalation to safety management.
    """

    def __init__(
        self,
        callsign: str,
        runway: str,
        violation_type: str,
        message: str,
    ):
        super().__init__(message)
        self.callsign = callsign
        self.runway = runway
        self.violation_type = violation_type


@dataclass
class ClearanceManager:
    """
    Enhanced clearance management with FAA 7110.65 compliance.

    Handles:
    - Clearance supersession (3-1-2): Cancels old clearances before issuing new
    - Void time auto-cancellation (3-1-5): Automatically cancels expired clearances
    - IFR release sequencing (3-5): Enforces PUSHBACK→TAXI→TAKEOFF order
    - EFC time enforcement (4-6): Issues missed approach at EFC expiry
    - Hold-short escalation (2-1-20): Escalates readback errors
    """

    facility: str = ""

    # Active clearances by (callsign, clearance_type)
    active_clearances: dict[tuple[str, ClearanceType], Clearance] = field(
        default_factory=dict
    )

    # Clearance history for audit
    clearance_history: list[Clearance] = field(default_factory=list)

    # Void time tracking
    void_time_clearances: dict[str, Clearance] = field(default_factory=dict)

    # Hold clearances with EFC
    hold_clearances: dict[str, Clearance] = field(default_factory=dict)

    # Hold-short violations (for safety reporting)
    hold_short_violations: list[HoldShortViolation] = field(default_factory=list)

    # Callbacks for safety events
    on_void_time_expired: Optional[Any] = None
    on_efc_expired: Optional[Any] = None
    on_hold_short_violation: Optional[Any] = None

    # Required sequence per FAA 7110.65
    IFR_DEPARTURE_SEQUENCE: list[ClearanceType] = field(
        default_factory=lambda: [
            ClearanceType.IFR_CLEARANCE,
            ClearanceType.PUSHBACK,
            ClearanceType.TAXI,
            ClearanceType.TAKEOFF,
        ]
    )

    def issue_clearance(
        self,
        clearance: Clearance,
        supersede_existing: bool = True,
        enforce_sequence: bool = True,
    ) -> tuple[bool, Optional[str]]:
        """
        Issue a clearance with FAA 7110.65 compliance.

        Per FAA 7110.65 3-1-2, when issuing a new clearance that supersedes
        an existing clearance, the old clearance must be explicitly cancelled.

        Args:
            clearance: The clearance to issue
            supersede_existing: Whether to supersede existing clearances of same type
            enforce_sequence: Whether to enforce IFR departure sequencing

        Returns:
            Tuple of (success, error_message)
        """
        callsign = clearance.aircraft_callsign
        clearance_type = clearance.clearance_type
        key = (callsign, clearance_type)

        # Check IFR departure sequence if applicable
        if enforce_sequence:
            valid, error = self._check_departure_sequence(callsign, clearance_type)
            if not valid:
                return False, error

        # Supersede existing clearance of same type per 7110.65 3-1-2
        if supersede_existing:
            existing = self.active_clearances.get(key)
            if existing and existing.status not in (
                ClearanceStatus.COMPLETED,
                ClearanceStatus.CANCELLED,
            ):
                # Explicitly cancel the old clearance
                existing.cancel()
                clearance.amends_clearance_id = existing.id
                logger.info(
                    f"Superseded {clearance_type.name} for {callsign} "
                    f"(old: {existing.id})"
                )

        # Store the new clearance
        self.active_clearances[key] = clearance
        self.clearance_history.append(clearance)

        # Track void time clearances
        if clearance.void_time:
            self.void_time_clearances[callsign] = clearance

        # Track hold clearances with EFC
        if clearance_type == ClearanceType.HOLD and clearance.expect_further_clearance:
            self.hold_clearances[callsign] = clearance

        logger.info(f"Issued {clearance_type.name} to {callsign}")
        return True, None

    def _check_departure_sequence(
        self,
        callsign: str,
        clearance_type: ClearanceType,
    ) -> tuple[bool, Optional[str]]:
        """
        Enforce IFR departure clearance sequencing per FAA 7110.65.

        Sequence: IFR_CLEARANCE → PUSHBACK → TAXI → TAKEOFF

        Args:
            callsign: Aircraft callsign
            clearance_type: Proposed clearance type

        Returns:
            Tuple of (is_valid, error_message)
        """
        if clearance_type not in self.IFR_DEPARTURE_SEQUENCE:
            return True, None

        # Get index in sequence
        target_idx = self.IFR_DEPARTURE_SEQUENCE.index(clearance_type)

        # Check all preceding clearances are present and not cancelled
        for i in range(target_idx):
            required_type = self.IFR_DEPARTURE_SEQUENCE[i]
            key = (callsign, required_type)
            existing = self.active_clearances.get(key)

            if not existing or existing.status == ClearanceStatus.CANCELLED:
                return False, (
                    f"Cannot issue {clearance_type.name}: "
                    f"requires {required_type.name} first "
                    f"(FAA 7110.65 clearance sequencing)"
                )

        return True, None

    def check_void_times(self, current_time: Optional[datetime] = None) -> list[str]:
        """
        Check and auto-cancel expired void time clearances per FAA 7110.65 3-1-5.

        Args:
            current_time: Current time (defaults to now)

        Returns:
            List of callsigns with cancelled clearances
        """
        if current_time is None:
            current_time = datetime.now(timezone.utc)

        cancelled = []

        for callsign, clearance in list(self.void_time_clearances.items()):
            if clearance.void_time and current_time > clearance.void_time:
                # Auto-cancel the clearance
                clearance.cancel()
                clearance.status = ClearanceStatus.CANCELLED
                cancelled.append(callsign)

                logger.warning(
                    f"Void time expired for {callsign}: clearance cancelled "
                    f"per FAA 7110.65 3-1-5"
                )

                # Callback for notification
                if self.on_void_time_expired:
                    self.on_void_time_expired(callsign, clearance)

                # Remove from tracking
                del self.void_time_clearances[callsign]

        return cancelled

    def check_efc_times(self, current_time: Optional[datetime] = None) -> list[str]:
        """
        Check EFC times and trigger missed approach per FAA 7110.65 4-6.

        When EFC time expires without further clearance, controller must
        immediately issue further clearance or missed approach.

        Args:
            current_time: Current time (defaults to now)

        Returns:
            List of callsigns with expired EFC
        """
        if current_time is None:
            current_time = datetime.now(timezone.utc)

        expired = []

        for callsign, clearance in list(self.hold_clearances.items()):
            if (
                clearance.expect_further_clearance
                and current_time > clearance.expect_further_clearance
            ):
                expired.append(callsign)

                logger.warning(
                    f"EFC time expired for {callsign} at {clearance.hold_fix}: "
                    f"controller must issue further clearance (FAA 7110.65 4-6)"
                )

                # Callback for missed approach/further clearance
                if self.on_efc_expired:
                    self.on_efc_expired(callsign, clearance)

        return expired

    def report_hold_short_violation(
        self,
        callsign: str,
        runway: str,
        violation_type: str,
        details: str = "",
    ) -> HoldShortViolation:
        """
        Report a hold-short violation per FAA 7110.65 2-1-20.

        Hold-short violations are critical safety events (runway incursion risk)
        and must be escalated to safety management.

        Args:
            callsign: Aircraft callsign
            runway: Runway involved
            violation_type: "READBACK_ERROR", "INCURSION", "NON_COMPLIANCE"
            details: Additional details

        Returns:
            HoldShortViolation record
        """
        message = (
            f"HOLD SHORT VIOLATION: {callsign} runway {runway} - "
            f"{violation_type}: {details}"
        )

        violation = HoldShortViolation(
            callsign=callsign,
            runway=runway,
            violation_type=violation_type,
            message=message,
        )

        self.hold_short_violations.append(violation)

        logger.error(message)

        # Critical safety callback
        if self.on_hold_short_violation:
            self.on_hold_short_violation(violation)

        return violation

    def validate_hold_short_readback(
        self,
        callsign: str,
        runway: str,
        pilot_readback: str,
        expected_runway: str,
    ) -> tuple[bool, Optional[HoldShortViolation]]:
        """
        Validate hold-short readback per FAA 7110.65 2-1-20.

        Critical readback element - pilot must read back the correct runway.

        Args:
            callsign: Aircraft callsign
            runway: Expected runway in hold-short clearance
            pilot_readback: What the pilot said
            expected_runway: The runway they should hold short of

        Returns:
            Tuple of (is_correct, violation if incorrect)
        """
        # Normalize runway identifiers
        readback_runway = pilot_readback.upper().replace("RUNWAY", "").strip()
        expected_normalized = expected_runway.upper().strip()

        if readback_runway != expected_normalized:
            violation = self.report_hold_short_violation(
                callsign=callsign,
                runway=expected_runway,
                violation_type="READBACK_ERROR",
                details=f"Pilot read back '{pilot_readback}' instead of '{expected_runway}'",
            )
            return False, violation

        return True, None

    def cancel_all_clearances(
        self,
        callsign: str,
        reason: str = "",
    ) -> list[Clearance]:
        """
        Cancel all active clearances for an aircraft.

        Used when aircraft experiences emergency, goes around, or
        clearance must be completely re-issued.

        Args:
            callsign: Aircraft callsign
            reason: Reason for cancellation

        Returns:
            List of cancelled clearances
        """
        cancelled = []

        for key, clearance in list(self.active_clearances.items()):
            if key[0] == callsign and clearance.status not in (
                ClearanceStatus.COMPLETED,
                ClearanceStatus.CANCELLED,
            ):
                clearance.cancel()
                cancelled.append(clearance)

        if reason:
            logger.info(f"Cancelled all clearances for {callsign}: {reason}")
        else:
            logger.info(f"Cancelled all clearances for {callsign}")

        # Clean up tracking
        self.void_time_clearances.pop(callsign, None)
        self.hold_clearances.pop(callsign, None)

        return cancelled

    def get_active_clearance(
        self,
        callsign: str,
        clearance_type: ClearanceType,
    ) -> Optional[Clearance]:
        """Get active clearance of specific type for an aircraft."""
        key = (callsign, clearance_type)
        clearance = self.active_clearances.get(key)
        if clearance and clearance.status not in (
            ClearanceStatus.COMPLETED,
            ClearanceStatus.CANCELLED,
        ):
            return clearance
        return None

    def get_all_active_clearances(self, callsign: str) -> list[Clearance]:
        """Get all active clearances for an aircraft."""
        result = []
        for key, clearance in self.active_clearances.items():
            if key[0] == callsign and clearance.status not in (
                ClearanceStatus.COMPLETED,
                ClearanceStatus.CANCELLED,
            ):
                result.append(clearance)
        return result

    def get_statistics(self) -> dict:
        """Get clearance manager statistics."""
        active_count = sum(
            1
            for c in self.active_clearances.values()
            if c.status not in (ClearanceStatus.COMPLETED, ClearanceStatus.CANCELLED)
        )

        return {
            "facility": self.facility,
            "total_issued": len(self.clearance_history),
            "active_clearances": active_count,
            "void_time_pending": len(self.void_time_clearances),
            "holds_with_efc": len(self.hold_clearances),
            "hold_short_violations": len(self.hold_short_violations),
        }


@dataclass
class ClearanceDelivery:
    """
    Manages clearance delivery for an airport/facility.

    Tracks active clearances and ensures proper sequencing.
    Validates clearances against Alloy specification invariants.
    """

    facility: str = ""
    # All active clearances by (callsign, clearance_type) for multi-clearance tracking
    active_clearances: dict[str, Clearance] = field(default_factory=dict)  # By callsign (primary)
    active_clearances_by_type: dict[tuple[str, ClearanceType], Clearance] = field(default_factory=dict)
    clearance_history: list[Clearance] = field(default_factory=list)

    # Validator for enforcing Alloy invariants
    validator: ClearanceValidator = field(default_factory=ClearanceValidator)

    # Controller tracking for authority validation
    aircraft_controllers: dict[str, str] = field(default_factory=dict)  # callsign -> controller_id

    def set_controller(self, callsign: str, controller_id: str) -> None:
        """Set the controlling position for an aircraft."""
        self.aircraft_controllers[callsign] = controller_id

    def issue(
        self,
        clearance: Clearance,
        validate: bool = True,
    ) -> tuple[str, Optional[str]]:
        """
        Issue a new clearance with validation.

        Args:
            clearance: The clearance to issue
            validate: Whether to validate against Alloy invariants (default True)

        Returns:
            Tuple of (clearance_id, error_message). Error is None on success.
        """
        callsign = clearance.aircraft_callsign

        if validate:
            # Get controlling position for authority check
            controlling_position = self.aircraft_controllers.get(callsign)

            # Get all active clearances for this aircraft
            aircraft_clearances = self.get_all_active(callsign)

            # Validate against Alloy invariants
            is_valid, error = self.validator.validate(
                clearance,
                aircraft_clearances,  # Pass list directly
                controlling_position,
            )

            if not is_valid:
                logger.warning(
                    f"Clearance validation failed for {callsign}: {error}"
                )
                return "", error

            # Check runway conflicts if applicable
            if clearance.runway:
                runway_valid, runway_error = self.validator.check_runway_conflicts(
                    clearance.runway,
                    clearance.clearance_type,
                    self.active_clearances,
                )
                if not runway_valid:
                    logger.warning(
                        f"Runway conflict for {callsign}: {runway_error}"
                    )
                    return "", runway_error

        # Check for existing clearance of same type
        key = (callsign, clearance.clearance_type)
        existing = self.active_clearances_by_type.get(key)
        if existing and existing.status not in (
            ClearanceStatus.COMPLETED,
            ClearanceStatus.CANCELLED,
        ):
            # Amend existing clearance (supersession per Alloy)
            clearance.amends_clearance_id = existing.id
            existing.amended_by_clearance_id = clearance.id
            existing.status = ClearanceStatus.AMENDED

        # Store clearance
        self.active_clearances[callsign] = clearance
        self.active_clearances_by_type[key] = clearance
        self.clearance_history.append(clearance)

        logger.info(
            f"Issued {clearance.clearance_type.name} to {callsign}"
        )
        return clearance.id, None

    def get_active(self, callsign: str) -> Optional[Clearance]:
        """Get the most recent active clearance for an aircraft."""
        return self.active_clearances.get(callsign)

    def get_active_by_type(
        self, callsign: str, clearance_type: ClearanceType
    ) -> Optional[Clearance]:
        """Get a specific type of active clearance for an aircraft."""
        key = (callsign, clearance_type)
        clearance = self.active_clearances_by_type.get(key)
        if clearance and clearance.status not in (
            ClearanceStatus.COMPLETED,
            ClearanceStatus.CANCELLED,
        ):
            return clearance
        return None

    def get_all_active(self, callsign: str) -> list[Clearance]:
        """Get all active clearances for an aircraft."""
        result = []
        for key, clearance in self.active_clearances_by_type.items():
            if key[0] == callsign and clearance.status not in (
                ClearanceStatus.COMPLETED,
                ClearanceStatus.CANCELLED,
            ):
                result.append(clearance)
        return result

    def has_clearance(self, callsign: str, clearance_type: ClearanceType) -> bool:
        """Check if an aircraft has a specific type of active clearance."""
        return self.get_active_by_type(callsign, clearance_type) is not None

    def cancel(self, callsign: str, clearance_type: Optional[ClearanceType] = None) -> Optional[Clearance]:
        """
        Cancel active clearance(s) for an aircraft.

        Args:
            callsign: Aircraft callsign
            clearance_type: Specific type to cancel, or None for most recent

        Returns:
            The cancelled clearance, or None if not found
        """
        if clearance_type:
            key = (callsign, clearance_type)
            clearance = self.active_clearances_by_type.get(key)
            if clearance:
                clearance.cancel()
            return clearance
        else:
            clearance = self.active_clearances.get(callsign)
            if clearance:
                clearance.cancel()
            return clearance

    def complete(self, callsign: str, clearance_type: Optional[ClearanceType] = None) -> Optional[Clearance]:
        """
        Mark active clearance(s) as completed.

        Args:
            callsign: Aircraft callsign
            clearance_type: Specific type to complete, or None for most recent

        Returns:
            The completed clearance, or None if not found
        """
        if clearance_type:
            key = (callsign, clearance_type)
            clearance = self.active_clearances_by_type.get(key)
            if clearance:
                clearance.mark_completed()
            return clearance
        else:
            clearance = self.active_clearances.get(callsign)
            if clearance:
                clearance.mark_completed()
            return clearance

    # =========================================================================
    # Holding Clearance per FAA 7110.65 4-6-1
    # =========================================================================

    def create_holding_clearance(
        self,
        callsign: str,
        fix: str,
        direction: str,
        leg_length_min: float,
        efc_time: datetime,
        inbound_course: Optional[int] = None,
    ) -> Clearance:
        """
        Create a holding clearance per FAA 7110.65 4-6-1.

        Per 7110.65 4-6-1:
        - Must specify holding fix
        - Must specify hold direction (left/right)
        - Must include Expect Further Clearance (EFC) time

        Args:
            callsign: Aircraft callsign
            fix: Holding fix
            direction: Hold direction ("north", "south", "left", "right")
            leg_length_min: Leg length in minutes
            efc_time: Expect Further Clearance time
            inbound_course: Inbound course to fix (optional)

        Returns:
            Holding clearance
        """
        clearance = Clearance(
            clearance_type=ClearanceType.HOLD,
            aircraft_callsign=callsign,
            hold_fix=fix,
            hold_direction=direction.upper(),
            hold_leg_length=f"{leg_length_min} MIN",
            expect_further_clearance=efc_time,
            issued_by=self.facility,
        )

        if inbound_course:
            clearance.hold_inbound_course = inbound_course

        # Store attributes for test access
        clearance.holding_fix = fix
        clearance.holding_direction = direction
        clearance.efc_time = efc_time

        self.issue(clearance)
        return clearance

    def create_void_time_clearance(
        self,
        callsign: str,
        void_time: datetime,
    ) -> Clearance:
        """
        Create a void time clearance per FAA 7110.65 3-2-1.

        Per 7110.65 3-2-1:
        - Void time clearances expire if not airborne by specified time
        - Maximum 30 minutes from issue time

        Args:
            callsign: Aircraft callsign
            void_time: Time by which clearance is void

        Returns:
            Clearance with void time

        Raises:
            ValueError: If void time exceeds 30 minutes
        """
        now = datetime.now(timezone.utc)
        max_void = now + timedelta(minutes=30)

        if void_time > max_void:
            raise ValueError(
                "Void time cannot exceed 30 minutes per FAA 7110.65 3-2-1"
            )

        clearance = Clearance(
            clearance_type=ClearanceType.IFR_RELEASE,
            aircraft_callsign=callsign,
            void_time=void_time,
            issued_by=self.facility,
        )

        self.issue(clearance)
        return clearance

    def create_taxi_clearance(
        self,
        callsign: str,
        runway: str,
        taxi_route: str,
        cross_runways: Optional[list[str]] = None,
    ) -> Clearance:
        """
        Create a taxi clearance per FAA 7110.65 3-7-1.

        Per 7110.65 3-7-1:
        - Must specify runway
        - Must specify taxi route
        - Runway crossings require explicit clearance (3-7-2)

        Args:
            callsign: Aircraft callsign
            runway: Departure/arrival runway
            taxi_route: Taxi route (e.g., "A B C")
            cross_runways: Runways cleared to cross (if any)

        Returns:
            Taxi clearance
        """
        clearance = Clearance(
            clearance_type=ClearanceType.TAXI,
            aircraft_callsign=callsign,
            runway=runway,
            taxi_route=taxi_route,
            issued_by=self.facility,
        )

        # Track runway crossings for test access
        clearance.runway_crossings = cross_runways or []

        self.issue(clearance)
        return clearance

    def create_approach_clearance(
        self,
        callsign: str,
        approach_type: str,
        runway: str,
        circle_to: Optional[str] = None,
        circle_direction: Optional[str] = None,
    ) -> Clearance:
        """
        Create an approach clearance per FAA 7110.65 4-8-1.

        Per 7110.65 4-8-1:
        - Must specify approach type (ILS, VOR, RNAV, etc.)
        - Must specify runway

        Args:
            callsign: Aircraft callsign
            approach_type: Type of approach (ILS, VOR, RNAV, etc.)
            runway: Approach runway
            circle_to: Circle-to-land runway (if applicable)
            circle_direction: Circle direction (left/right)

        Returns:
            Approach clearance
        """
        if circle_to:
            clearance_type = ClearanceType.CIRCLE_TO_LAND
        else:
            clearance_type = ClearanceType.APPROACH

        clearance = Clearance(
            clearance_type=clearance_type,
            aircraft_callsign=callsign,
            approach=approach_type,
            runway=runway,
            issued_by=self.facility,
        )

        # Store for test access
        clearance.approach_type = approach_type
        if circle_to:
            clearance.circle_to = circle_to
            clearance.circle_direction = circle_direction

        self.issue(clearance)
        return clearance

    def get_readback_required_items(
        self,
        instruction_type: str,
    ) -> list[str]:
        """
        Get items requiring readback per FAA 7110.65 2-1-20.

        Per 7110.65 2-1-20, critical items requiring readback include:
        - Altitude assignments
        - Heading assignments
        - Runway assignments
        - Hold short instructions
        - Frequency changes

        Args:
            instruction_type: Type of instruction

        Returns:
            List of elements requiring readback
        """
        # All these instruction types require readback per 7110.65 2-1-20
        readback_required = {
            "altitude": ["altitude"],
            "heading": ["heading"],
            "runway": ["runway"],
            "hold_short": ["hold_short", "runway"],
            "frequency": ["frequency"],
            "speed": ["speed"],
            "squawk": ["squawk"],
            "clearance": ["altitude", "runway", "squawk", "frequency"],
        }

        return readback_required.get(instruction_type, [instruction_type])


# =============================================================================
# HOLD-SHORT ESCALATION ENFORCEMENT (FAA 7110.65 2-1-20)
# =============================================================================


class HoldShortEscalationLevel(Enum):
    """Escalation levels for hold-short readback errors per FAA 7110.65 2-1-20."""

    NONE = auto()  # No errors
    FIRST_ERROR = auto()  # First readback error - re-issue
    SECOND_ERROR = auto()  # Second error - re-issue with emphasis
    ESCALATED = auto()  # Escalated to supervisor
    CRITICAL = auto()  # Critical - ground stop pending


@dataclass
class HoldShortEscalationRecord:
    """Record of hold-short escalation per FAA 7110.65 2-1-20."""

    callsign: str
    runway: str
    timestamp: datetime
    level: HoldShortEscalationLevel

    # Error details
    first_error_readback: Optional[str] = None
    second_error_readback: Optional[str] = None
    correct_runway: str = ""

    # Escalation actions
    clearance_re_issued: bool = False
    supervisor_notified: bool = False
    ground_stop_issued: bool = False

    # Resolution
    resolved: bool = False
    resolved_at: Optional[datetime] = None
    resolution_method: str = ""


@dataclass
class HoldShortEscalationManager:
    """
    Manages hold-short escalation per FAA 7110.65 2-1-20.

    Per 7110.65 2-1-20:
    - Pilots must read back hold-short clearances
    - Controller must verify correct runway is read back
    - If incorrect, re-issue and verify again
    - Escalate to supervisor if continued errors

    This is a CRITICAL safety function - runway incursions
    are among the most dangerous aviation incidents.
    """

    # Active escalations (callsign -> record)
    active_escalations: dict[str, HoldShortEscalationRecord] = field(
        default_factory=dict
    )

    # History
    escalation_history: list[HoldShortEscalationRecord] = field(default_factory=list)

    # Statistics
    total_errors: int = 0
    first_attempt_success: int = 0
    required_re_issue: int = 0
    escalated_to_supervisor: int = 0
    ground_stops_issued: int = 0

    # Callbacks
    on_escalation: Optional[Any] = None
    on_supervisor_notify: Optional[Any] = None
    on_ground_stop: Optional[Any] = None

    def record_readback_error(
        self,
        callsign: str,
        runway: str,
        pilot_readback: str,
        correct_runway: str,
    ) -> HoldShortEscalationRecord:
        """
        Record a hold-short readback error per FAA 7110.65 2-1-20.

        Per 2-1-20, when pilot reads back incorrect runway:
        1. First error: Re-issue clearance with emphasis
        2. Second error: Escalate to supervisor

        Args:
            callsign: Aircraft callsign
            runway: Runway aircraft should hold short of
            pilot_readback: What pilot actually said
            correct_runway: Correct runway identifier

        Returns:
            HoldShortEscalationRecord with current level
        """
        self.total_errors += 1
        now = datetime.now(timezone.utc)

        # Check for existing escalation
        existing = self.active_escalations.get(callsign)

        if existing and existing.runway == runway:
            # This is a repeated error - escalate
            existing.second_error_readback = pilot_readback
            existing.level = HoldShortEscalationLevel.SECOND_ERROR
            self.required_re_issue += 1

            logger.error(
                f"7110.65 2-1-20 CRITICAL: {callsign} second hold-short error "
                f"for {runway} (said '{pilot_readback}') - ESCALATING"
            )

            # Automatic escalation to supervisor on second error
            self._escalate_to_supervisor(existing)

            return existing

        # First error for this clearance
        record = HoldShortEscalationRecord(
            callsign=callsign,
            runway=runway,
            timestamp=now,
            level=HoldShortEscalationLevel.FIRST_ERROR,
            first_error_readback=pilot_readback,
            correct_runway=correct_runway,
        )

        self.active_escalations[callsign] = record

        logger.warning(
            f"7110.65 2-1-20: {callsign} hold-short readback error "
            f"for {runway} (said '{pilot_readback}') - RE-ISSUE REQUIRED"
        )

        if self.on_escalation:
            self.on_escalation(record)

        return record

    def record_correct_readback(
        self,
        callsign: str,
        runway: str,
    ) -> Optional[HoldShortEscalationRecord]:
        """
        Record a correct hold-short readback, resolving any escalation.

        Args:
            callsign: Aircraft callsign
            runway: Runway correctly read back

        Returns:
            Resolved escalation record, if any was active
        """
        existing = self.active_escalations.pop(callsign, None)

        if existing:
            existing.resolved = True
            existing.resolved_at = datetime.now(timezone.utc)
            existing.resolution_method = "CORRECT_READBACK"
            self.escalation_history.append(existing)

            logger.info(
                f"7110.65 2-1-20: {callsign} hold-short escalation RESOLVED "
                f"(correct readback for {runway})"
            )

        self.first_attempt_success += 1
        return existing

    def _escalate_to_supervisor(
        self,
        record: HoldShortEscalationRecord,
    ) -> None:
        """
        Escalate to supervisor per FAA 7110.65 2-1-20.

        Per 2-1-20, repeated readback errors require supervisor notification.
        """
        record.level = HoldShortEscalationLevel.ESCALATED
        record.supervisor_notified = True
        self.escalated_to_supervisor += 1

        logger.error(
            f"7110.65 2-1-20 SUPERVISOR ALERT: {record.callsign} "
            f"repeated hold-short readback errors for {record.runway}"
        )

        if self.on_supervisor_notify:
            self.on_supervisor_notify(record)

    def issue_ground_stop(
        self,
        callsign: str,
        runway: str,
        reason: str = "HOLD-SHORT CONFUSION",
    ) -> Optional[HoldShortEscalationRecord]:
        """
        Issue ground stop due to hold-short confusion.

        In extreme cases, controller may need to stop all
        ground movement to prevent runway incursion.

        Args:
            callsign: Aircraft involved
            runway: Affected runway
            reason: Reason for ground stop

        Returns:
            Updated escalation record
        """
        record = self.active_escalations.get(callsign)

        if record:
            record.level = HoldShortEscalationLevel.CRITICAL
            record.ground_stop_issued = True
            self.ground_stops_issued += 1

            logger.critical(
                f"7110.65 2-1-20 GROUND STOP: {runway} - "
                f"{callsign} hold-short confusion"
            )

            if self.on_ground_stop:
                self.on_ground_stop(record)

            return record

        return None

    def generate_reissue_phraseology(
        self,
        callsign: str,
        runway: str,
        first_attempt: bool = True,
    ) -> str:
        """
        Generate hold-short clearance re-issue phraseology per 7110.65 2-1-20.

        Args:
            callsign: Aircraft callsign
            runway: Runway to hold short of
            first_attempt: Whether this is first re-issue

        Returns:
            Phraseology for re-issuing hold-short clearance
        """
        if first_attempt:
            return (
                f"{callsign} NEGATIVE, "
                f"HOLD SHORT OF RUNWAY {runway}, "
                f"READ BACK HOLD SHORT INSTRUCTIONS"
            )
        else:
            # Second attempt - more emphatic
            return (
                f"{callsign} ATTENTION, "
                f"YOU ARE TO HOLD SHORT OF RUNWAY {runway}, "
                f"ACKNOWLEDGE HOLD SHORT RUNWAY {runway}"
            )

    def get_active_escalations(self) -> list[HoldShortEscalationRecord]:
        """Get all active escalations."""
        return list(self.active_escalations.values())

    def get_critical_escalations(self) -> list[HoldShortEscalationRecord]:
        """Get escalations at ESCALATED or CRITICAL level."""
        return [
            r for r in self.active_escalations.values()
            if r.level in (
                HoldShortEscalationLevel.ESCALATED,
                HoldShortEscalationLevel.CRITICAL,
            )
        ]

    def get_statistics(self) -> dict:
        """Get hold-short escalation statistics."""
        total_attempts = self.first_attempt_success + self.total_errors
        success_rate = (
            self.first_attempt_success / total_attempts * 100
            if total_attempts > 0
            else 100.0
        )

        return {
            "total_attempts": total_attempts,
            "first_attempt_success": self.first_attempt_success,
            "total_errors": self.total_errors,
            "required_re_issue": self.required_re_issue,
            "escalated_to_supervisor": self.escalated_to_supervisor,
            "ground_stops_issued": self.ground_stops_issued,
            "success_rate_percent": success_rate,
            "active_escalations": len(self.active_escalations),
            "escalation_history_count": len(self.escalation_history),
        }
