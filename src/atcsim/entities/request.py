"""
Pilot request entity and related models.

Defines requests initiated by pilots to ATC, including altitude changes,
direct routing, weather deviations, and other operational requests.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum, auto
from typing import Any, Optional
from uuid import uuid4


class RequestType(Enum):
    """Types of pilot requests to ATC."""

    # Altitude requests
    ALTITUDE_HIGHER = auto()  # Request higher altitude
    ALTITUDE_LOWER = auto()  # Request lower altitude
    ALTITUDE_BLOCK = auto()  # Request block altitude (e.g., FL350-FL370)

    # Routing requests
    DIRECT_TO = auto()  # Request direct to fix
    ROUTE_DEVIATION = auto()  # Request deviation from route
    WEATHER_DEVIATION = auto()  # Request weather deviation

    # Speed requests
    SPEED_INCREASE = auto()  # Request higher speed
    SPEED_DECREASE = auto()  # Request lower speed
    SPEED_MACH = auto()  # Request Mach number

    # Approach/runway requests
    RUNWAY_CHANGE = auto()  # Request different runway
    APPROACH_CHANGE = auto()  # Request different approach
    VISUAL_APPROACH = auto()  # Request visual approach

    # Holding
    HOLD_CLEARANCE = auto()  # Request to hold (delay arrival)
    EXIT_HOLD = auto()  # Request to exit hold early

    # Ground operations
    TAXI_ROUTE_CHANGE = auto()  # Request different taxi route
    INTERSECTION_DEPARTURE = auto()  # Request intersection departure

    # Information requests
    RIDE_REPORT = auto()  # Report and request ride information
    TRAFFIC_INFORMATION = auto()  # Request traffic information
    POSITION_REPORT = auto()  # Position report (oceanic)

    # Emergency-related (non-emergency requests)
    PRIORITY_HANDLING = auto()  # Request priority handling
    MEDICAL_PRIORITY = auto()  # Request medical priority landing

    # Other
    FREQUENCY_CHANGE = auto()  # Request to stay on frequency
    DELAY_VECTORS = auto()  # Request delay vectors (arrival sequencing)


class RequestReason(Enum):
    """Reason for the pilot request."""

    FUEL = auto()  # Fuel savings or concerns
    RIDE = auto()  # Turbulence/ride quality
    WEATHER = auto()  # Weather avoidance
    PERFORMANCE = auto()  # Aircraft performance
    PASSENGER = auto()  # Passenger comfort/needs
    MEDICAL = auto()  # Medical situation
    CREW = auto()  # Crew requirements
    TIME = auto()  # Schedule/time constraints
    PREFERRED = auto()  # Pilot/airline preference
    TRAFFIC = auto()  # Traffic avoidance
    ICING = auto()  # Icing conditions
    COMPANY = auto()  # Company/dispatch request
    OTHER = auto()  # Other reason


class RequestStatus(Enum):
    """Status of a pilot request."""

    PENDING = auto()  # Request submitted, awaiting response
    APPROVED = auto()  # Request approved as requested
    DENIED = auto()  # Request denied
    STANDBY = auto()  # Request acknowledged, decision pending
    CONDITIONAL = auto()  # Approved when condition is met (e.g., "when clear of traffic")
    ALTERNATIVE = auto()  # Different value/route offered
    UNABLE = auto()  # Unable to approve at this time (try later)
    CANCELLED = auto()  # Request cancelled by pilot
    EXPIRED = auto()  # Request expired without response


class RequestPriority(Enum):
    """Priority level for the request."""

    ROUTINE = auto()  # Normal priority
    EXPEDITE = auto()  # Request expedited handling
    URGENT = auto()  # Urgent but not emergency


@dataclass
class PilotRequest:
    """
    A request from a pilot to ATC.

    Represents pilot-initiated communications requesting clearance
    modifications or information.
    """

    id: str = field(default_factory=lambda: str(uuid4()))

    # Request identification
    callsign: str = ""  # Aircraft callsign
    controller_position: str = ""  # Controller position handling request
    frequency: str = ""  # Frequency on which request was made

    # Request details
    request_type: RequestType = RequestType.ALTITUDE_HIGHER
    reason: RequestReason = RequestReason.PREFERRED
    priority: RequestPriority = RequestPriority.ROUTINE

    # Request specifics
    requested_value: Optional[Any] = None  # Altitude, fix name, heading, etc.
    requested_value_secondary: Optional[Any] = None  # For ranges (block altitude)
    deviation_direction: Optional[str] = None  # "LEFT" or "RIGHT" for deviations
    deviation_distance_nm: Optional[float] = None  # Miles for deviation
    additional_info: str = ""  # Free text additional information

    # Response
    status: RequestStatus = RequestStatus.PENDING
    response_value: Optional[Any] = None  # Approved/alternative value
    response_text: str = ""  # Controller response
    denial_reason: str = ""  # Reason if denied
    condition: str = ""  # Condition for CONDITIONAL status (e.g., "when clear of traffic")

    # Timing
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    responded_at: Optional[datetime] = None
    expires_at: Optional[datetime] = None

    # Related clearance (if approved)
    clearance_id: Optional[str] = None

    # Radio transmission linkage
    request_transmission_id: Optional[str] = None
    response_transmission_id: Optional[str] = None

    @property
    def is_pending(self) -> bool:
        """Check if request is still awaiting response."""
        return self.status in (RequestStatus.PENDING, RequestStatus.STANDBY, RequestStatus.CONDITIONAL)

    @property
    def is_resolved(self) -> bool:
        """Check if request has been resolved."""
        return self.status in (
            RequestStatus.APPROVED,
            RequestStatus.DENIED,
            RequestStatus.ALTERNATIVE,
            RequestStatus.UNABLE,
            RequestStatus.CANCELLED,
            RequestStatus.EXPIRED,
        )

    @property
    def was_approved(self) -> bool:
        """Check if request was approved (including alternatives)."""
        return self.status in (RequestStatus.APPROVED, RequestStatus.ALTERNATIVE)

    @property
    def is_conditional(self) -> bool:
        """Check if request has conditional approval awaiting condition completion."""
        return self.status == RequestStatus.CONDITIONAL

    @property
    def response_time_seconds(self) -> Optional[float]:
        """Get response time in seconds, or None if not responded."""
        if not self.responded_at:
            return None
        return (self.responded_at - self.created_at).total_seconds()

    def approve(
        self,
        approved_value: Optional[Any] = None,
        response_text: str = "",
        clearance_id: Optional[str] = None,
    ) -> None:
        """
        Approve the request.

        Args:
            approved_value: Value approved (uses requested if None)
            response_text: Controller response text
            clearance_id: ID of associated clearance
        """
        self.status = RequestStatus.APPROVED
        self.response_value = approved_value or self.requested_value
        self.response_text = response_text
        self.clearance_id = clearance_id
        self.responded_at = datetime.now(timezone.utc)

    def approve_alternative(
        self,
        alternative_value: Any,
        response_text: str = "",
        clearance_id: Optional[str] = None,
    ) -> None:
        """
        Approve with alternative value.

        Args:
            alternative_value: Alternative value offered
            response_text: Controller response text
            clearance_id: ID of associated clearance
        """
        self.status = RequestStatus.ALTERNATIVE
        self.response_value = alternative_value
        self.response_text = response_text
        self.clearance_id = clearance_id
        self.responded_at = datetime.now(timezone.utc)

    def deny(self, reason: str = "", response_text: str = "") -> None:
        """
        Deny the request.

        Args:
            reason: Reason for denial
            response_text: Controller response text
        """
        self.status = RequestStatus.DENIED
        self.denial_reason = reason
        self.response_text = response_text
        self.responded_at = datetime.now(timezone.utc)

    def standby(self, response_text: str = "STANDBY") -> None:
        """
        Place request on standby.

        Args:
            response_text: Controller response text
        """
        self.status = RequestStatus.STANDBY
        self.response_text = response_text
        # Note: responded_at not set yet - still pending

    def unable(self, reason: str = "", response_text: str = "") -> None:
        """
        Unable to process at this time.

        Args:
            reason: Reason unable
            response_text: Controller response text
        """
        self.status = RequestStatus.UNABLE
        self.denial_reason = reason
        self.response_text = response_text
        self.responded_at = datetime.now(timezone.utc)

    def conditional_approve(
        self,
        condition: str,
        approved_value: Optional[Any] = None,
        response_text: str = "",
    ) -> None:
        """
        Conditionally approve the request.

        The request is approved but only becomes effective when a condition is met
        (e.g., "when clear of traffic", "after passing JONES").

        Args:
            condition: Description of the condition that must be met
            approved_value: Value approved (uses requested if None)
            response_text: Controller response text
        """
        self.status = RequestStatus.CONDITIONAL
        self.response_value = approved_value or self.requested_value
        self.response_text = response_text
        self.condition = condition

    def complete_conditional(self, clearance_id: Optional[str] = None) -> None:
        """
        Complete a conditional approval when condition is met.

        Transitions from CONDITIONAL to APPROVED state.

        Args:
            clearance_id: ID of associated clearance
        """
        if self.status != RequestStatus.CONDITIONAL:
            raise ValueError(f"Cannot complete conditional: request is {self.status.name}")
        self.status = RequestStatus.APPROVED
        self.clearance_id = clearance_id
        self.responded_at = datetime.now(timezone.utc)

    def cancel_conditional(self, reason: str = "") -> None:
        """
        Cancel a conditional approval.

        Used when the condition cannot be met or circumstances change.

        Args:
            reason: Reason for cancellation
        """
        if self.status != RequestStatus.CONDITIONAL:
            raise ValueError(f"Cannot cancel conditional: request is {self.status.name}")
        self.status = RequestStatus.CANCELLED
        self.denial_reason = reason
        self.responded_at = datetime.now(timezone.utc)

    def cancel(self) -> None:
        """Cancel the request (by pilot)."""
        self.status = RequestStatus.CANCELLED
        self.responded_at = datetime.now(timezone.utc)

    def expire(self) -> None:
        """Mark request as expired."""
        self.status = RequestStatus.EXPIRED
        self.responded_at = datetime.now(timezone.utc)

    def generate_request_text(self) -> str:
        """
        Generate radio phraseology for the request.

        Returns:
            Formatted request string
        """
        parts = []

        # Request type specific phraseology
        if self.request_type == RequestType.ALTITUDE_HIGHER:
            if self.requested_value:
                parts.append(f"REQUEST FLIGHT LEVEL {self.requested_value}")
            else:
                parts.append("REQUEST HIGHER")

        elif self.request_type == RequestType.ALTITUDE_LOWER:
            if self.requested_value:
                parts.append(f"REQUEST FLIGHT LEVEL {self.requested_value}")
            else:
                parts.append("REQUEST LOWER")

        elif self.request_type == RequestType.ALTITUDE_BLOCK:
            if self.requested_value and self.requested_value_secondary:
                parts.append(
                    f"REQUEST BLOCK ALTITUDE FLIGHT LEVEL {self.requested_value} "
                    f"TO FLIGHT LEVEL {self.requested_value_secondary}"
                )

        elif self.request_type == RequestType.DIRECT_TO:
            if self.requested_value:
                parts.append(f"REQUEST DIRECT {self.requested_value}")

        elif self.request_type == RequestType.WEATHER_DEVIATION:
            dir_str = self.deviation_direction or "LEFT"
            dist_str = f"{self.deviation_distance_nm:.0f} MILES" if self.deviation_distance_nm else "AS REQUIRED"
            parts.append(f"REQUEST DEVIATION {dir_str} OF COURSE {dist_str} FOR WEATHER")

        elif self.request_type == RequestType.SPEED_INCREASE:
            if self.requested_value:
                parts.append(f"REQUEST {self.requested_value} KNOTS")
            else:
                parts.append("REQUEST HIGHER SPEED")

        elif self.request_type == RequestType.SPEED_DECREASE:
            if self.requested_value:
                parts.append(f"REQUEST {self.requested_value} KNOTS")
            else:
                parts.append("REQUEST SLOWER SPEED")

        elif self.request_type == RequestType.RUNWAY_CHANGE:
            if self.requested_value:
                parts.append(f"REQUEST RUNWAY {self.requested_value}")

        elif self.request_type == RequestType.VISUAL_APPROACH:
            if self.requested_value:
                parts.append(f"REQUEST VISUAL APPROACH RUNWAY {self.requested_value}")
            else:
                parts.append("REQUEST VISUAL APPROACH")

        elif self.request_type == RequestType.RIDE_REPORT:
            parts.append("REQUESTING RIDE REPORTS")

        else:
            parts.append(f"REQUEST {self.request_type.name.replace('_', ' ')}")

        # Add reason if significant
        if self.reason in (RequestReason.WEATHER, RequestReason.RIDE, RequestReason.FUEL, RequestReason.MEDICAL):
            reason_text = {
                RequestReason.WEATHER: "DUE TO WEATHER",
                RequestReason.RIDE: "FOR RIDE",
                RequestReason.FUEL: "FOR FUEL",
                RequestReason.MEDICAL: "MEDICAL EMERGENCY ON BOARD",
            }.get(self.reason, "")
            if reason_text:
                parts.append(reason_text)

        return " ".join(parts)

    def __repr__(self) -> str:
        return (
            f"PilotRequest({self.callsign} {self.request_type.name} "
            f"-> {self.status.name})"
        )


def create_altitude_request(
    callsign: str,
    requested_altitude: int,
    higher: bool = True,
    reason: RequestReason = RequestReason.PREFERRED,
    frequency: str = "",
) -> PilotRequest:
    """
    Create an altitude change request.

    Args:
        callsign: Aircraft callsign
        requested_altitude: Requested flight level or altitude
        higher: True for higher, False for lower
        reason: Reason for request
        frequency: Frequency request made on

    Returns:
        PilotRequest instance
    """
    return PilotRequest(
        callsign=callsign,
        request_type=RequestType.ALTITUDE_HIGHER if higher else RequestType.ALTITUDE_LOWER,
        reason=reason,
        requested_value=requested_altitude,
        frequency=frequency,
    )


def create_direct_request(
    callsign: str,
    fix_name: str,
    reason: RequestReason = RequestReason.PREFERRED,
    frequency: str = "",
) -> PilotRequest:
    """
    Create a direct-to fix request.

    Args:
        callsign: Aircraft callsign
        fix_name: Fix/waypoint to go direct to
        reason: Reason for request
        frequency: Frequency request made on

    Returns:
        PilotRequest instance
    """
    return PilotRequest(
        callsign=callsign,
        request_type=RequestType.DIRECT_TO,
        reason=reason,
        requested_value=fix_name,
        frequency=frequency,
    )


def create_weather_deviation_request(
    callsign: str,
    direction: str,
    distance_nm: Optional[float] = None,
    frequency: str = "",
) -> PilotRequest:
    """
    Create a weather deviation request.

    Args:
        callsign: Aircraft callsign
        direction: "LEFT" or "RIGHT"
        distance_nm: Distance in nautical miles (or None for "as required")
        frequency: Frequency request made on

    Returns:
        PilotRequest instance
    """
    return PilotRequest(
        callsign=callsign,
        request_type=RequestType.WEATHER_DEVIATION,
        reason=RequestReason.WEATHER,
        deviation_direction=direction.upper(),
        deviation_distance_nm=distance_nm,
        frequency=frequency,
    )


def create_runway_request(
    callsign: str,
    runway: str,
    reason: RequestReason = RequestReason.PREFERRED,
    frequency: str = "",
) -> PilotRequest:
    """
    Create a runway change request.

    Args:
        callsign: Aircraft callsign
        runway: Requested runway identifier
        reason: Reason for request
        frequency: Frequency request made on

    Returns:
        PilotRequest instance
    """
    return PilotRequest(
        callsign=callsign,
        request_type=RequestType.RUNWAY_CHANGE,
        reason=reason,
        requested_value=runway,
        frequency=frequency,
    )
