"""
ATC Request Handler for processing pilot requests.

Handles evaluation and response to pilot-initiated requests for altitude,
routing, speed changes, and other operational modifications.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum, auto
from typing import Any, Callable, Optional, TYPE_CHECKING

from atcsim.entities.request import (
    PilotRequest,
    RequestType,
    RequestReason,
    RequestStatus,
    RequestPriority,
)
from atcsim.entities.clearance import Clearance, ClearanceType

if TYPE_CHECKING:
    from atcsim.entities.aircraft import Aircraft


class DenialReason(Enum):
    """Standardized reasons for denying requests."""

    TRAFFIC = auto()  # Traffic conflict
    AIRSPACE = auto()  # Airspace restriction
    FLOW_CONTROL = auto()  # TFM program active
    WEATHER = auto()  # Weather in requested area
    ALTITUDE_RESTRICTED = auto()  # Altitude not available
    RUNWAY_CONFIGURATION = auto()  # Against runway flow
    SEPARATION = auto()  # Unable to maintain separation
    NOISE_ABATEMENT = auto()  # Noise restriction
    MILITARY_AIRSPACE = auto()  # MOA/Restricted area active
    MINIMUM_FUEL = auto()  # Fuel state doesn't allow deviation


@dataclass
class RequestEvaluation:
    """Result of evaluating a pilot request."""

    can_approve: bool = False
    alternative_available: bool = False
    alternative_value: Optional[Any] = None
    denial_reason: Optional[DenialReason] = None
    response_text: str = ""
    delay_seconds: float = 0.0  # Simulated processing time


@dataclass
class RequestHandler:
    """
    Handles pilot requests for a controller position.

    Evaluates requests based on traffic, airspace, and operational constraints,
    then generates appropriate responses.
    """

    position_id: str = ""
    facility_id: str = ""

    # Pending requests by callsign
    pending_requests: dict[str, list[PilotRequest]] = field(default_factory=dict)

    # Request history for statistics
    request_history: list[PilotRequest] = field(default_factory=list)

    # Configuration
    default_expiry_seconds: float = 300.0  # 5 minute expiry for unanswered requests
    standby_timeout_seconds: float = 120.0  # Re-evaluate standby requests

    # Callbacks
    _on_request_received: list[Callable[[PilotRequest], None]] = field(
        default_factory=list
    )
    _on_request_processed: list[Callable[[PilotRequest], None]] = field(
        default_factory=list
    )

    # Evaluation functions (can be customized)
    _altitude_evaluator: Optional[
        Callable[[PilotRequest, Optional["Aircraft"]], RequestEvaluation]
    ] = None
    _routing_evaluator: Optional[
        Callable[[PilotRequest, Optional["Aircraft"]], RequestEvaluation]
    ] = None

    def on_request_received(
        self, callback: Callable[[PilotRequest], None]
    ) -> None:
        """Register callback for when a request is received."""
        self._on_request_received.append(callback)

    def on_request_processed(
        self, callback: Callable[[PilotRequest], None]
    ) -> None:
        """Register callback for when a request is processed."""
        self._on_request_processed.append(callback)

    def submit_request(self, request: PilotRequest) -> None:
        """
        Submit a new pilot request for processing.

        Args:
            request: The pilot request to process
        """
        request.controller_position = self.position_id

        # Set expiry time
        if request.expires_at is None:
            request.expires_at = datetime.now(timezone.utc) + timedelta(
                seconds=self.default_expiry_seconds
            )

        # Add to pending
        if request.callsign not in self.pending_requests:
            self.pending_requests[request.callsign] = []
        self.pending_requests[request.callsign].append(request)

        # Track history
        self.request_history.append(request)

        # Notify callbacks
        for callback in self._on_request_received:
            callback(request)

    def evaluate_request(
        self,
        request: PilotRequest,
        aircraft: Optional["Aircraft"] = None,
        traffic: Optional[list["Aircraft"]] = None,
    ) -> RequestEvaluation:
        """
        Evaluate a request to determine if it can be approved.

        Args:
            request: The request to evaluate
            aircraft: The requesting aircraft (for context)
            traffic: Other aircraft in the area (for separation check)

        Returns:
            RequestEvaluation with recommendation
        """
        # Use custom evaluator if available
        if request.request_type in (
            RequestType.ALTITUDE_HIGHER,
            RequestType.ALTITUDE_LOWER,
            RequestType.ALTITUDE_BLOCK,
        ):
            if self._altitude_evaluator:
                return self._altitude_evaluator(request, aircraft)
            return self._evaluate_altitude_request(request, aircraft, traffic)

        elif request.request_type in (
            RequestType.DIRECT_TO,
            RequestType.ROUTE_DEVIATION,
            RequestType.WEATHER_DEVIATION,
        ):
            if self._routing_evaluator:
                return self._routing_evaluator(request, aircraft)
            return self._evaluate_routing_request(request, aircraft)

        elif request.request_type in (
            RequestType.SPEED_INCREASE,
            RequestType.SPEED_DECREASE,
            RequestType.SPEED_MACH,
        ):
            return self._evaluate_speed_request(request, aircraft)

        elif request.request_type in (
            RequestType.RUNWAY_CHANGE,
            RequestType.VISUAL_APPROACH,
        ):
            return self._evaluate_runway_request(request, aircraft)

        # Default: approve routine requests
        return RequestEvaluation(
            can_approve=True,
            response_text="APPROVED",
        )

    def _evaluate_altitude_request(
        self,
        request: PilotRequest,
        aircraft: Optional["Aircraft"],
        traffic: Optional[list["Aircraft"]] = None,
    ) -> RequestEvaluation:
        """Evaluate altitude change request."""
        requested_altitude = request.requested_value

        if requested_altitude is None:
            return RequestEvaluation(
                can_approve=False,
                denial_reason=DenialReason.ALTITUDE_RESTRICTED,
                response_text="SAY REQUESTED ALTITUDE",
            )

        # Priority requests (medical, fuel) get more favorable evaluation
        if request.priority == RequestPriority.URGENT:
            return RequestEvaluation(
                can_approve=True,
                response_text=f"CLIMB AND MAINTAIN FLIGHT LEVEL {requested_altitude}",
            )

        # Check if altitude is valid (simplified - real system checks traffic)
        if traffic:
            # Check for conflicts at requested altitude
            for other in traffic:
                if other.state and hasattr(other.state, "altitude"):
                    alt_diff = abs(other.state.altitude - requested_altitude * 100)
                    if alt_diff < 1000:  # Less than 1000ft separation
                        # Offer alternative
                        alternative = (
                            requested_altitude + 2
                            if request.request_type == RequestType.ALTITUDE_HIGHER
                            else requested_altitude - 2
                        )
                        return RequestEvaluation(
                            can_approve=False,
                            alternative_available=True,
                            alternative_value=alternative,
                            denial_reason=DenialReason.TRAFFIC,
                            response_text=f"UNABLE FLIGHT LEVEL {requested_altitude} DUE TRAFFIC, "
                            f"FLIGHT LEVEL {alternative} AVAILABLE",
                        )

        # Default approve
        return RequestEvaluation(
            can_approve=True,
            response_text=f"CLIMB AND MAINTAIN FLIGHT LEVEL {requested_altitude}"
            if request.request_type == RequestType.ALTITUDE_HIGHER
            else f"DESCEND AND MAINTAIN FLIGHT LEVEL {requested_altitude}",
        )

    def _evaluate_routing_request(
        self,
        request: PilotRequest,
        aircraft: Optional["Aircraft"],
    ) -> RequestEvaluation:
        """Evaluate routing/direct-to request."""
        if request.request_type == RequestType.DIRECT_TO:
            fix_name = request.requested_value
            if not fix_name:
                return RequestEvaluation(
                    can_approve=False,
                    response_text="SAY FIX",
                )

            # Simplified - real system would check route validity, airspace
            return RequestEvaluation(
                can_approve=True,
                response_text=f"PROCEED DIRECT {fix_name}",
            )

        elif request.request_type == RequestType.WEATHER_DEVIATION:
            direction = request.deviation_direction or "LEFT"
            distance = request.deviation_distance_nm

            if distance:
                return RequestEvaluation(
                    can_approve=True,
                    response_text=f"DEVIATION {direction} OF COURSE UP TO {distance:.0f} MILES APPROVED, "
                    "ADVISE WHEN ABLE DIRECT",
                )
            else:
                return RequestEvaluation(
                    can_approve=True,
                    response_text=f"DEVIATION {direction} OF COURSE APPROVED AS REQUIRED, "
                    "ADVISE WHEN ABLE DIRECT",
                )

        return RequestEvaluation(can_approve=True, response_text="APPROVED")

    def _evaluate_speed_request(
        self,
        request: PilotRequest,
        aircraft: Optional["Aircraft"],
    ) -> RequestEvaluation:
        """Evaluate speed change request."""
        speed = request.requested_value

        if speed:
            return RequestEvaluation(
                can_approve=True,
                response_text=f"MAINTAIN {speed} KNOTS",
            )

        # No specific speed requested
        return RequestEvaluation(
            can_approve=True,
            response_text="RESUME NORMAL SPEED",
        )

    def _evaluate_runway_request(
        self,
        request: PilotRequest,
        aircraft: Optional["Aircraft"],
    ) -> RequestEvaluation:
        """Evaluate runway/approach request."""
        runway = request.requested_value

        if request.request_type == RequestType.VISUAL_APPROACH:
            if runway:
                return RequestEvaluation(
                    can_approve=True,
                    response_text=f"CLEARED VISUAL APPROACH RUNWAY {runway}",
                )
            return RequestEvaluation(
                can_approve=False,
                response_text="SAY RUNWAY",
            )

        elif request.request_type == RequestType.RUNWAY_CHANGE:
            if runway:
                # Simplified - real system would check runway availability
                return RequestEvaluation(
                    can_approve=True,
                    response_text=f"EXPECT RUNWAY {runway}",
                )

        return RequestEvaluation(can_approve=False, response_text="UNABLE")

    def process_request(
        self,
        request: PilotRequest,
        aircraft: Optional["Aircraft"] = None,
        traffic: Optional[list["Aircraft"]] = None,
        auto_respond: bool = True,
    ) -> RequestEvaluation:
        """
        Process a pilot request and optionally auto-respond.

        Args:
            request: The request to process
            aircraft: Requesting aircraft
            traffic: Nearby traffic
            auto_respond: If True, automatically update request status

        Returns:
            RequestEvaluation result
        """
        evaluation = self.evaluate_request(request, aircraft, traffic)

        if auto_respond:
            if evaluation.can_approve:
                request.approve(
                    approved_value=request.requested_value,
                    response_text=evaluation.response_text,
                )
            elif evaluation.alternative_available:
                request.approve_alternative(
                    alternative_value=evaluation.alternative_value,
                    response_text=evaluation.response_text,
                )
            else:
                request.deny(
                    reason=evaluation.denial_reason.name
                    if evaluation.denial_reason
                    else "",
                    response_text=evaluation.response_text,
                )

            # Notify callbacks
            for callback in self._on_request_processed:
                callback(request)

            # Remove from pending
            self._remove_from_pending(request)

        return evaluation

    def standby_request(self, request: PilotRequest) -> None:
        """
        Place a request on standby.

        Args:
            request: The request to standby
        """
        request.standby()

    def approve_request(
        self,
        request: PilotRequest,
        approved_value: Optional[Any] = None,
        response_text: str = "",
    ) -> Clearance:
        """
        Manually approve a request and generate clearance.

        Args:
            request: The request to approve
            approved_value: Value to approve (uses requested if None)
            response_text: Controller response

        Returns:
            Generated clearance
        """
        request.approve(
            approved_value=approved_value,
            response_text=response_text,
        )

        # Generate associated clearance
        clearance = self._create_clearance_from_request(request)
        request.clearance_id = clearance.id

        self._remove_from_pending(request)

        for callback in self._on_request_processed:
            callback(request)

        return clearance

    def deny_request(
        self,
        request: PilotRequest,
        reason: DenialReason,
        response_text: str = "",
    ) -> None:
        """
        Manually deny a request.

        Args:
            request: The request to deny
            reason: Reason for denial
            response_text: Controller response
        """
        request.deny(reason=reason.name, response_text=response_text)
        self._remove_from_pending(request)

        for callback in self._on_request_processed:
            callback(request)

    def _create_clearance_from_request(self, request: PilotRequest) -> Clearance:
        """Create a clearance based on an approved request."""
        clearance_type = ClearanceType.IFR_CLEARANCE

        # Map request types to clearance types
        if request.request_type in (
            RequestType.ALTITUDE_HIGHER,
            RequestType.ALTITUDE_BLOCK,
        ):
            clearance_type = ClearanceType.CLIMB_MAINTAIN
        elif request.request_type == RequestType.ALTITUDE_LOWER:
            clearance_type = ClearanceType.DESCEND_MAINTAIN
        elif request.request_type == RequestType.DIRECT_TO:
            clearance_type = ClearanceType.DIRECT
        elif request.request_type in (
            RequestType.SPEED_INCREASE,
            RequestType.SPEED_DECREASE,
            RequestType.SPEED_MACH,
        ):
            clearance_type = ClearanceType.SPEED
        elif request.request_type == RequestType.VISUAL_APPROACH:
            clearance_type = ClearanceType.VISUAL_APPROACH
        elif request.request_type == RequestType.RUNWAY_CHANGE:
            clearance_type = ClearanceType.APPROACH

        clearance = Clearance(
            clearance_type=clearance_type,
            aircraft_callsign=request.callsign,
            issued_by=self.position_id,
            frequency=request.frequency,
            altitude=request.response_value
            if request.request_type
            in (
                RequestType.ALTITUDE_HIGHER,
                RequestType.ALTITUDE_LOWER,
                RequestType.ALTITUDE_BLOCK,
            )
            else None,
            fix=request.response_value
            if request.request_type == RequestType.DIRECT_TO
            else None,
            speed=request.response_value
            if request.request_type
            in (
                RequestType.SPEED_INCREASE,
                RequestType.SPEED_DECREASE,
            )
            else None,
            runway=request.response_value
            if request.request_type
            in (RequestType.RUNWAY_CHANGE, RequestType.VISUAL_APPROACH)
            else None,
        )

        return clearance

    def _remove_from_pending(self, request: PilotRequest) -> None:
        """Remove a request from pending list."""
        if request.callsign in self.pending_requests:
            self.pending_requests[request.callsign] = [
                r
                for r in self.pending_requests[request.callsign]
                if r.id != request.id
            ]
            if not self.pending_requests[request.callsign]:
                del self.pending_requests[request.callsign]

    def get_pending_for_aircraft(self, callsign: str) -> list[PilotRequest]:
        """Get all pending requests for an aircraft."""
        return self.pending_requests.get(callsign, [])

    def expire_old_requests(self) -> list[PilotRequest]:
        """
        Check for and expire old unanswered requests.

        Returns:
            List of expired requests
        """
        now = datetime.now(timezone.utc)
        expired = []

        for callsign, requests in list(self.pending_requests.items()):
            for request in requests:
                if request.expires_at and request.expires_at < now:
                    request.expire()
                    expired.append(request)

            # Update pending list
            self.pending_requests[callsign] = [
                r for r in requests if r.status == RequestStatus.PENDING
            ]
            if not self.pending_requests[callsign]:
                del self.pending_requests[callsign]

        return expired

    def get_statistics(self) -> dict[str, Any]:
        """Get request handling statistics."""
        total = len(self.request_history)
        if total == 0:
            return {
                "total_requests": 0,
                "approval_rate": 0.0,
                "average_response_time": 0.0,
            }

        approved = sum(1 for r in self.request_history if r.was_approved)
        denied = sum(
            1
            for r in self.request_history
            if r.status in (RequestStatus.DENIED, RequestStatus.UNABLE)
        )
        pending = sum(1 for r in self.request_history if r.is_pending)

        response_times = [
            r.response_time_seconds
            for r in self.request_history
            if r.response_time_seconds is not None
        ]

        return {
            "total_requests": total,
            "approved": approved,
            "denied": denied,
            "pending": pending,
            "approval_rate": approved / total if total > 0 else 0.0,
            "average_response_time": sum(response_times) / len(response_times)
            if response_times
            else 0.0,
            "requests_by_type": self._count_by_type(),
        }

    def _count_by_type(self) -> dict[str, int]:
        """Count requests by type."""
        counts: dict[str, int] = {}
        for request in self.request_history:
            type_name = request.request_type.name
            counts[type_name] = counts.get(type_name, 0) + 1
        return counts

    def generate_response_phraseology(
        self,
        request: PilotRequest,
        evaluation: Optional[RequestEvaluation] = None,
    ) -> str:
        """
        Generate standard ATC phraseology for responding to a request.

        Args:
            request: The request being responded to
            evaluation: Optional evaluation result

        Returns:
            Formatted response string
        """
        parts = [request.callsign]

        if request.status == RequestStatus.APPROVED:
            if request.request_type == RequestType.ALTITUDE_HIGHER:
                parts.append(
                    f"CLIMB AND MAINTAIN FLIGHT LEVEL {request.response_value}"
                )
            elif request.request_type == RequestType.ALTITUDE_LOWER:
                parts.append(
                    f"DESCEND AND MAINTAIN FLIGHT LEVEL {request.response_value}"
                )
            elif request.request_type == RequestType.DIRECT_TO:
                parts.append(f"PROCEED DIRECT {request.response_value}")
            elif request.request_type == RequestType.WEATHER_DEVIATION:
                direction = request.deviation_direction or "LEFT"
                distance = request.deviation_distance_nm
                if distance:
                    parts.append(
                        f"DEVIATION {direction} OF COURSE "
                        f"UP TO {distance:.0f} MILES APPROVED"
                    )
                else:
                    parts.append(f"DEVIATION {direction} OF COURSE APPROVED")
                parts.append("ADVISE WHEN ABLE DIRECT")
            elif request.request_type == RequestType.VISUAL_APPROACH:
                parts.append(f"CLEARED VISUAL APPROACH RUNWAY {request.response_value}")
            else:
                parts.append("APPROVED")

        elif request.status == RequestStatus.DENIED:
            parts.append("UNABLE")
            if request.denial_reason:
                parts.append(request.denial_reason.replace("_", " "))

        elif request.status == RequestStatus.STANDBY:
            parts.append("STANDBY")

        elif request.status == RequestStatus.ALTERNATIVE:
            if request.request_type in (
                RequestType.ALTITUDE_HIGHER,
                RequestType.ALTITUDE_LOWER,
            ):
                parts.append(f"UNABLE REQUESTED ALTITUDE")
                parts.append(
                    f"FLIGHT LEVEL {request.response_value} AVAILABLE"
                )
            else:
                parts.append(f"UNABLE, {request.response_value} AVAILABLE")

        return " ".join(parts)


def create_request_handler(
    position_id: str,
    facility_id: str = "",
) -> RequestHandler:
    """
    Create a request handler for a controller position.

    Args:
        position_id: Controller position ID (e.g., "N90_APP")
        facility_id: Parent facility ID (e.g., "N90")

    Returns:
        Configured RequestHandler
    """
    return RequestHandler(
        position_id=position_id,
        facility_id=facility_id,
    )
