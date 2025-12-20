"""
Proactive Pilot Behavior Manager.

Generates appropriate clearance requests based on aircraft flight phase.
Makes pilots actively request clearances instead of just responding to ATC.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Optional, Callable
from enum import Enum, auto

from atcsim.entities.aircraft import Aircraft, FlightPhase
from atcsim.agents.controller import PilotRequest, RequestPriority

if TYPE_CHECKING:
    from atcsim.agents.integration import AircraftCrewIntegration, FacilityController

logger = logging.getLogger(__name__)


class RequestType(Enum):
    """Types of pilot requests."""
    PUSHBACK = auto()
    TAXI = auto()
    TAKEOFF = auto()
    ALTITUDE = auto()
    DIRECT = auto()
    DESCENT = auto()
    APPROACH = auto()
    LANDING = auto()


@dataclass
class PendingRequest:
    """A pending request from a pilot."""
    callsign: str
    request_type: RequestType
    details: dict
    priority: RequestPriority = RequestPriority.ROUTINE


@dataclass
class ProactiveBehaviorConfig:
    """Configuration for proactive behavior."""

    # Minimum time between requests (seconds)
    request_cooldown: float = 60.0

    # Altitude thresholds for descent request
    descent_request_distance: float = 100.0  # nm from destination

    # Enable/disable specific behaviors
    auto_pushback: bool = True
    auto_taxi: bool = True
    auto_takeoff: bool = True
    auto_descent: bool = True
    auto_approach: bool = True


class ProactivePilotManager:
    """
    Manages proactive pilot behavior.

    Monitors aircraft phases and generates appropriate clearance requests
    that get routed to the appropriate controller.
    """

    def __init__(
        self,
        config: Optional[ProactiveBehaviorConfig] = None,
    ):
        """
        Initialize the proactive pilot manager.

        Args:
            config: Behavior configuration
        """
        self.config = config or ProactiveBehaviorConfig()

        # Track last request time per aircraft
        self._last_request_time: dict[str, float] = {}

        # Track which phases have been requested for
        self._phase_requested: dict[str, set[FlightPhase]] = {}

        # Pending requests queue
        self._pending_requests: list[PendingRequest] = []

        # Callback for when request is generated
        self.on_request_generated: Optional[Callable[[PendingRequest], None]] = None

    def update(
        self,
        aircraft_list: list[Aircraft],
        sim_time: float,
    ) -> list[PendingRequest]:
        """
        Check all aircraft and generate proactive requests.

        Args:
            aircraft_list: List of aircraft to check
            sim_time: Current simulation time

        Returns:
            List of new requests generated
        """
        new_requests = []

        for aircraft in aircraft_list:
            callsign = aircraft.callsign
            phase = aircraft.phase

            # Initialize tracking if needed
            if callsign not in self._phase_requested:
                self._phase_requested[callsign] = set()

            # Skip if we already requested for this phase
            if phase in self._phase_requested[callsign]:
                continue

            # Check cooldown
            last_request = self._last_request_time.get(callsign, 0)
            if sim_time - last_request < self.config.request_cooldown:
                continue

            # Generate request based on phase
            request = self._generate_request(aircraft, phase, sim_time)

            if request:
                new_requests.append(request)
                self._pending_requests.append(request)
                self._last_request_time[callsign] = sim_time
                self._phase_requested[callsign].add(phase)

                logger.info(
                    f"{callsign}: Generated {request.request_type.name} request "
                    f"(phase: {phase.name})"
                )

                if self.on_request_generated:
                    self.on_request_generated(request)

        return new_requests

    def _generate_request(
        self,
        aircraft: Aircraft,
        phase: FlightPhase,
        sim_time: float,
    ) -> Optional[PendingRequest]:
        """
        Generate a request based on aircraft phase.

        Args:
            aircraft: Aircraft to generate request for
            phase: Current flight phase
            sim_time: Current simulation time

        Returns:
            PendingRequest if one should be generated, None otherwise
        """
        callsign = aircraft.callsign
        state = aircraft.state

        # PREFLIGHT -> request pushback
        if phase == FlightPhase.PREFLIGHT and self.config.auto_pushback:
            return PendingRequest(
                callsign=callsign,
                request_type=RequestType.PUSHBACK,
                details={
                    "gate": "B32",  # Could get from aircraft data
                    "direction": "tail south",
                },
                priority=RequestPriority.ROUTINE,
            )

        # PUSHBACK complete -> request taxi
        # (This is handled by phase transition, but we can request here too)

        # HOLDING_SHORT -> request takeoff clearance
        elif phase == FlightPhase.HOLDING_SHORT and self.config.auto_takeoff:
            return PendingRequest(
                callsign=callsign,
                request_type=RequestType.TAKEOFF,
                details={
                    "runway": "31L",
                    "position": "holding short",
                },
                priority=RequestPriority.ROUTINE,
            )

        # CLIMB -> request higher altitude
        elif phase == FlightPhase.CLIMB:
            current_alt = state.position.altitude_msl
            assigned_alt = aircraft.assigned_altitude or 35000

            if current_alt >= 10000 and current_alt < assigned_alt - 5000:
                return PendingRequest(
                    callsign=callsign,
                    request_type=RequestType.ALTITUDE,
                    details={
                        "current_altitude": current_alt,
                        "requested_altitude": assigned_alt,
                    },
                    priority=RequestPriority.ROUTINE,
                )

        # CRUISE approaching destination -> request descent
        elif phase == FlightPhase.CRUISE and self.config.auto_descent:
            # Check if approaching destination (simplified)
            # In real sim, would check distance to destination
            return PendingRequest(
                callsign=callsign,
                request_type=RequestType.DESCENT,
                details={
                    "current_altitude": state.position.altitude_msl,
                    "reason": "approaching destination",
                },
                priority=RequestPriority.ROUTINE,
            )

        # DESCENT -> request approach clearance
        elif phase == FlightPhase.DESCENT and self.config.auto_approach:
            current_alt = state.position.altitude_msl
            if current_alt <= 15000:
                return PendingRequest(
                    callsign=callsign,
                    request_type=RequestType.APPROACH,
                    details={
                        "approach_type": "ILS",
                        "runway": "13L",
                    },
                    priority=RequestPriority.ROUTINE,
                )

        # APPROACH -> request landing clearance
        elif phase == FlightPhase.APPROACH:
            current_alt = state.position.altitude_msl
            if current_alt <= 5000:
                return PendingRequest(
                    callsign=callsign,
                    request_type=RequestType.LANDING,
                    details={
                        "runway": "13L",
                        "position": "on approach",
                    },
                    priority=RequestPriority.ROUTINE,
                )

        return None

    def get_pending_requests(self) -> list[PendingRequest]:
        """Get all pending requests."""
        return self._pending_requests.copy()

    def clear_pending_requests(self) -> None:
        """Clear all pending requests."""
        self._pending_requests.clear()

    def mark_request_handled(self, callsign: str, request_type: RequestType) -> None:
        """Mark a request as handled."""
        self._pending_requests = [
            r for r in self._pending_requests
            if not (r.callsign == callsign and r.request_type == request_type)
        ]

    def reset_aircraft(self, callsign: str) -> None:
        """Reset tracking for an aircraft (e.g., when it completes a flight)."""
        self._phase_requested.pop(callsign, None)
        self._last_request_time.pop(callsign, None)


def create_pilot_request_from_pending(pending: PendingRequest) -> PilotRequest:
    """
    Convert a PendingRequest to a PilotRequest for controller processing.

    Args:
        pending: The pending request from proactive behavior

    Returns:
        PilotRequest that can be sent to a controller
    """
    # Map request type to controller request type
    request_type_map = {
        RequestType.PUSHBACK: "pushback",
        RequestType.TAXI: "taxi",
        RequestType.TAKEOFF: "takeoff",
        RequestType.ALTITUDE: "altitude",
        RequestType.DIRECT: "direct",
        RequestType.DESCENT: "descent",
        RequestType.APPROACH: "approach",
        RequestType.LANDING: "landing",
    }

    # Convert details dict to requested_value string
    requested_value = None
    if pending.details:
        if "requested_altitude" in pending.details:
            requested_value = str(pending.details["requested_altitude"])
        elif "runway" in pending.details:
            requested_value = pending.details["runway"]
        elif "approach_type" in pending.details:
            requested_value = f"{pending.details['approach_type']} {pending.details.get('runway', '')}"

    return PilotRequest(
        callsign=pending.callsign,
        request_type=request_type_map.get(pending.request_type, "unknown"),
        priority=pending.priority,
        requested_value=requested_value,
    )
