"""
ATC Clearance entity and related models.

Defines clearances issued by controllers to aircraft.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum, auto
from typing import Any, Optional
from uuid import uuid4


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
    issued_at: datetime = field(default_factory=datetime.utcnow)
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

    def mark_read_back(self, correct: bool = True) -> None:
        """Mark the clearance as read back."""
        self.status = ClearanceStatus.READ_BACK
        self.read_back_at = datetime.utcnow()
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
        self.completed_at = datetime.utcnow()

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


@dataclass
class ClearanceDelivery:
    """
    Manages clearance delivery for an airport/facility.

    Tracks active clearances and ensures proper sequencing.
    """

    facility: str = ""
    active_clearances: dict[str, Clearance] = field(default_factory=dict)  # By callsign
    clearance_history: list[Clearance] = field(default_factory=list)

    def issue(self, clearance: Clearance) -> str:
        """
        Issue a new clearance.

        Returns the clearance ID.
        """
        # Check for existing clearance
        existing = self.active_clearances.get(clearance.aircraft_callsign)
        if existing and existing.status not in (
            ClearanceStatus.COMPLETED,
            ClearanceStatus.CANCELLED,
        ):
            # Amend existing clearance
            clearance.amends_clearance_id = existing.id
            existing.amended_by_clearance_id = clearance.id
            existing.status = ClearanceStatus.AMENDED

        self.active_clearances[clearance.aircraft_callsign] = clearance
        self.clearance_history.append(clearance)

        return clearance.id

    def get_active(self, callsign: str) -> Optional[Clearance]:
        """Get the active clearance for an aircraft."""
        return self.active_clearances.get(callsign)

    def cancel(self, callsign: str) -> Optional[Clearance]:
        """Cancel the active clearance for an aircraft."""
        clearance = self.active_clearances.get(callsign)
        if clearance:
            clearance.cancel()
        return clearance

    def complete(self, callsign: str) -> Optional[Clearance]:
        """Mark the active clearance as completed."""
        clearance = self.active_clearances.get(callsign)
        if clearance:
            clearance.mark_completed()
        return clearance
