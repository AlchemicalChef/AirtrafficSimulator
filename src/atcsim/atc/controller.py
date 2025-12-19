"""
Controller position and workload models.

Defines ATC positions, sectors, and workload management.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum, auto
from typing import Optional, Callable
from uuid import uuid4

from atcsim.entities.aircraft import Aircraft, Position3D
from atcsim.atc.constants import (
    WORKLOAD_AIRCRAFT_WEIGHT,
    WORKLOAD_CONFLICT_WEIGHT,
    WORKLOAD_HANDOFF_WEIGHT,
    WORKLOAD_COMM_WEIGHT,
    WORKLOAD_LOW_THRESHOLD,
    WORKLOAD_MODERATE_THRESHOLD,
    WORKLOAD_HIGH_THRESHOLD,
)


logger = logging.getLogger(__name__)


class PositionType(Enum):
    """Type of ATC position."""

    # Tower positions
    CLEARANCE_DELIVERY = auto()  # CD - IFR clearances
    GROUND_CONTROL = auto()  # GC - Taxi operations
    LOCAL_CONTROL = auto()  # LC - Runway operations (Tower)
    FLIGHT_DATA = auto()  # FD - Flight strips, coordination

    # TRACON positions
    APPROACH = auto()  # APP - Arrival sequencing
    DEPARTURE = auto()  # DEP - Departure handling
    FEEDER = auto()  # Feeds to final
    FINAL = auto()  # Final approach sequencing

    # Center positions
    RADAR = auto()  # R-side - Radar controller
    DATA = auto()  # D-side - Data/handoff coordinator
    TRACKER = auto()  # Flight data

    # Supervisory
    SUPERVISOR = auto()  # Operations supervisor
    TRAFFIC_MANAGER = auto()  # TMU position


class PositionStatus(Enum):
    """Operating status of a position."""

    CLOSED = auto()  # Position not staffed
    OPEN = auto()  # Position staffed and operating
    COMBINED = auto()  # Combined with another position
    TRAINING = auto()  # Training in progress
    RELIEF = auto()  # Relief briefing in progress


class WorkloadLevel(Enum):
    """Controller workload level."""

    LOW = auto()  # Light traffic, routine
    MODERATE = auto()  # Normal operations
    HIGH = auto()  # Heavy traffic, complex situations
    CRITICAL = auto()  # At capacity, need assistance


@dataclass
class Frequency:
    """A radio frequency assignment."""

    freq_mhz: float  # e.g., 124.950
    name: str  # e.g., "Kennedy Tower"
    backup_freq: Optional[float] = None

    def __str__(self) -> str:
        return f"{self.freq_mhz:.3f}"

    def to_phraseology(self) -> str:
        """Format for radio communication."""
        # Convert 124.950 to "one two four point niner five zero"
        whole = int(self.freq_mhz)
        decimal = int((self.freq_mhz - whole) * 1000)
        return f"{whole} point {decimal}"


@dataclass
class SectorBoundary:
    """Airspace boundary for a sector."""

    # Lateral bounds (simplified as rectangle)
    north_lat: float
    south_lat: float
    east_lon: float
    west_lon: float

    # Vertical bounds
    floor_ft: int
    ceiling_ft: int

    # Optional polygon vertices for complex shapes
    vertices: Optional[list[tuple[float, float]]] = None

    def contains(self, position: Position3D) -> bool:
        """Check if a position is within the sector."""
        # Check altitude
        if position.altitude_msl < self.floor_ft or position.altitude_msl > self.ceiling_ft:
            return False

        # Check lateral bounds (simplified)
        if self.vertices:
            # Use polygon containment
            return self._point_in_polygon(
                position.latitude, position.longitude
            )

        # Simple rectangle check
        return (
            self.south_lat <= position.latitude <= self.north_lat and
            self.west_lon <= position.longitude <= self.east_lon
        )

    def _point_in_polygon(self, lat: float, lon: float) -> bool:
        """Ray casting algorithm for polygon containment."""
        if not self.vertices:
            return False

        n = len(self.vertices)
        inside = False

        j = n - 1
        for i in range(n):
            xi, yi = self.vertices[i]
            xj, yj = self.vertices[j]

            if ((yi > lon) != (yj > lon)) and \
               (lat < (xj - xi) * (lon - yi) / (yj - yi) + xi):
                inside = not inside

            j = i

        return inside


@dataclass
class ControllerPosition:
    """
    An ATC controller position.

    Represents a single working position with assigned airspace,
    frequencies, and tracked aircraft.
    """

    id: str = field(default_factory=lambda: str(uuid4()))

    # Position identification
    position_id: str = ""  # e.g., "LC1", "APP", "R32"
    position_type: PositionType = PositionType.RADAR
    facility: str = ""  # Parent facility ID
    sector: Optional[str] = None  # Sector ID if applicable

    # Status
    status: PositionStatus = PositionStatus.CLOSED
    combined_with: Optional[str] = None  # ID of position combined with

    # Frequencies
    primary_frequency: Optional[Frequency] = None
    secondary_frequency: Optional[Frequency] = None

    # Airspace
    boundary: Optional[SectorBoundary] = None

    # Controller info (for simulation)
    controller_id: Optional[str] = None  # Human or AI controller ID
    controller_name: Optional[str] = None

    # Tracked aircraft
    aircraft_tracked: set[str] = field(default_factory=set)

    # Workload
    workload: WorkloadLevel = WorkloadLevel.LOW
    aircraft_count: int = 0
    pending_handoffs: int = 0
    active_conflicts: int = 0

    # Timing
    opened_at: Optional[datetime] = None
    last_transmission: Optional[datetime] = None

    def open(self, controller_id: Optional[str] = None) -> None:
        """Open the position."""
        self.status = PositionStatus.OPEN
        self.controller_id = controller_id
        self.opened_at = datetime.utcnow()
        logger.info(f"Position {self.position_id} opened at {self.facility}")

    def close(self) -> None:
        """Close the position."""
        self.status = PositionStatus.CLOSED
        self.controller_id = None
        logger.info(f"Position {self.position_id} closed at {self.facility}")

    def combine_with(self, other_position_id: str) -> None:
        """Combine this position with another."""
        self.status = PositionStatus.COMBINED
        self.combined_with = other_position_id
        logger.info(f"Position {self.position_id} combined with {other_position_id}")

    def add_aircraft(self, callsign: str) -> None:
        """Add an aircraft to this position's tracking."""
        self.aircraft_tracked.add(callsign)
        self.aircraft_count = len(self.aircraft_tracked)
        self._update_workload()

    def remove_aircraft(self, callsign: str) -> None:
        """Remove an aircraft from tracking."""
        self.aircraft_tracked.discard(callsign)
        self.aircraft_count = len(self.aircraft_tracked)
        self._update_workload()

    def has_aircraft(self, callsign: str) -> bool:
        """Check if aircraft is tracked by this position."""
        return callsign in self.aircraft_tracked

    def _update_workload(self) -> None:
        """Update workload level based on current state."""
        # Simple workload model based on aircraft count
        count = self.aircraft_count

        if count <= WORKLOAD_LOW_THRESHOLD:
            self.workload = WorkloadLevel.LOW
        elif count <= WORKLOAD_MODERATE_THRESHOLD:
            self.workload = WorkloadLevel.MODERATE
        elif count <= WORKLOAD_HIGH_THRESHOLD:
            self.workload = WorkloadLevel.HIGH
        else:
            self.workload = WorkloadLevel.CRITICAL

        # Adjust for conflicts
        if self.active_conflicts > 0:
            if self.workload.value < WorkloadLevel.HIGH.value:
                self.workload = WorkloadLevel.HIGH

    def is_responsible_for(self, position: Position3D) -> bool:
        """Check if this position is responsible for an airspace position."""
        if self.boundary:
            return self.boundary.contains(position)
        return False

    def get_statistics(self) -> dict:
        """Get position statistics."""
        return {
            "position_id": self.position_id,
            "facility": self.facility,
            "status": self.status.name,
            "aircraft_count": self.aircraft_count,
            "workload": self.workload.name,
            "pending_handoffs": self.pending_handoffs,
            "active_conflicts": self.active_conflicts,
        }


@dataclass
class Handoff:
    """
    A handoff between two controller positions.

    Represents the transfer of control responsibility for an aircraft.
    """

    id: str = field(default_factory=lambda: str(uuid4()))

    # Aircraft
    callsign: str = ""

    # Positions involved
    from_position: str = ""  # Position ID
    to_position: str = ""  # Position ID

    # Status
    initiated_at: Optional[datetime] = None
    accepted_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    rejected: bool = False
    rejection_reason: Optional[str] = None

    # Communication
    radar_identified: bool = True
    frequency_change_issued: bool = False

    # Data
    altitude_at_handoff: Optional[int] = None
    heading_at_handoff: Optional[int] = None
    special_instructions: Optional[str] = None

    @property
    def is_pending(self) -> bool:
        """Check if handoff is pending acceptance."""
        return self.initiated_at is not None and self.accepted_at is None

    @property
    def is_complete(self) -> bool:
        """Check if handoff is complete."""
        return self.completed_at is not None

    def initiate(self) -> None:
        """Initiate the handoff."""
        self.initiated_at = datetime.utcnow()
        logger.info(f"Handoff initiated: {self.callsign} from {self.from_position} to {self.to_position}")

    def accept(self) -> None:
        """Accept the handoff."""
        self.accepted_at = datetime.utcnow()
        logger.info(f"Handoff accepted: {self.callsign} by {self.to_position}")

    def reject(self, reason: str) -> None:
        """Reject the handoff."""
        self.rejected = True
        self.rejection_reason = reason
        logger.warning(f"Handoff rejected: {self.callsign} - {reason}")

    def complete(self) -> None:
        """Complete the handoff (pilot checked in on new freq)."""
        self.completed_at = datetime.utcnow()
        logger.info(f"Handoff complete: {self.callsign} now with {self.to_position}")


class HandoffManager:
    """
    Manages handoffs between controller positions.

    Tracks pending and completed handoffs, and ensures proper
    transfer of control.
    """

    def __init__(self):
        """Initialize handoff manager."""
        self._pending: dict[str, Handoff] = {}  # By callsign
        self._history: list[Handoff] = []

    def initiate_handoff(
        self,
        callsign: str,
        from_position: ControllerPosition,
        to_position: ControllerPosition,
        aircraft: Optional[Aircraft] = None,
    ) -> Handoff:
        """
        Initiate a handoff between positions.

        Args:
            callsign: Aircraft callsign
            from_position: Current controlling position
            to_position: Receiving position
            aircraft: Aircraft object for state info

        Returns:
            Handoff object
        """
        handoff = Handoff(
            callsign=callsign,
            from_position=from_position.position_id,
            to_position=to_position.position_id,
        )

        if aircraft:
            handoff.altitude_at_handoff = int(aircraft.state.position.altitude_msl)
            handoff.heading_at_handoff = int(aircraft.state.heading)

        handoff.initiate()
        self._pending[callsign] = handoff

        # Update position pending counts
        from_position.pending_handoffs += 1
        to_position.pending_handoffs += 1

        return handoff

    def accept_handoff(
        self,
        callsign: str,
        from_position: ControllerPosition,
        to_position: ControllerPosition,
    ) -> Optional[Handoff]:
        """
        Accept a pending handoff.

        Args:
            callsign: Aircraft callsign
            from_position: Position releasing control
            to_position: Position accepting control

        Returns:
            Handoff object or None if not found
        """
        handoff = self._pending.get(callsign)
        if not handoff:
            logger.warning(f"No pending handoff for {callsign}")
            return None

        handoff.accept()

        # Update position pending counts
        from_position.pending_handoffs = max(0, from_position.pending_handoffs - 1)
        to_position.pending_handoffs = max(0, to_position.pending_handoffs - 1)

        return handoff

    def complete_handoff(
        self,
        callsign: str,
        from_position: ControllerPosition,
        to_position: ControllerPosition,
    ) -> Optional[Handoff]:
        """
        Complete a handoff (aircraft checked in on new frequency).

        Args:
            callsign: Aircraft callsign
            from_position: Position that released control
            to_position: Position that now has control

        Returns:
            Completed Handoff object or None
        """
        handoff = self._pending.get(callsign)
        if not handoff:
            return None

        handoff.complete()

        # Transfer aircraft tracking
        from_position.remove_aircraft(callsign)
        to_position.add_aircraft(callsign)

        # Move to history
        del self._pending[callsign]
        self._history.append(handoff)

        return handoff

    def reject_handoff(
        self,
        callsign: str,
        reason: str,
        from_position: ControllerPosition,
        to_position: ControllerPosition,
    ) -> Optional[Handoff]:
        """
        Reject a handoff.

        Args:
            callsign: Aircraft callsign
            reason: Reason for rejection
            from_position: Position that initiated
            to_position: Position that rejected

        Returns:
            Rejected Handoff object or None
        """
        handoff = self._pending.get(callsign)
        if not handoff:
            return None

        handoff.reject(reason)

        # Update pending counts
        from_position.pending_handoffs = max(0, from_position.pending_handoffs - 1)
        to_position.pending_handoffs = max(0, to_position.pending_handoffs - 1)

        # Move to history
        del self._pending[callsign]
        self._history.append(handoff)

        return handoff

    def get_pending(self, position_id: Optional[str] = None) -> list[Handoff]:
        """Get pending handoffs, optionally filtered by position."""
        if position_id:
            return [
                h for h in self._pending.values()
                if h.from_position == position_id or h.to_position == position_id
            ]
        return list(self._pending.values())

    def get_handoff(self, callsign: str) -> Optional[Handoff]:
        """Get pending handoff for an aircraft."""
        return self._pending.get(callsign)

    def cancel_handoff(self, callsign: str) -> Optional[Handoff]:
        """Cancel a pending handoff."""
        handoff = self._pending.get(callsign)
        if handoff:
            del self._pending[callsign]
            self._history.append(handoff)
            logger.info(f"Handoff cancelled: {callsign}")
        return handoff


@dataclass
class WorkloadMetrics:
    """Detailed workload metrics for a position."""

    position_id: str
    timestamp: datetime = field(default_factory=datetime.utcnow)

    # Aircraft counts
    aircraft_tracked: int = 0
    aircraft_in_conflict: int = 0
    aircraft_in_handoff: int = 0

    # Communication load
    transmissions_per_minute: float = 0.0
    frequency_congestion: float = 0.0  # 0-1 scale

    # Task load
    pending_clearances: int = 0
    pending_handoffs: int = 0
    pending_strips: int = 0

    # Complexity factors
    weather_factor: float = 1.0  # 1.0 = VMC, higher = more complex
    traffic_mix_factor: float = 1.0  # Complexity from mixed traffic
    airspace_complexity: float = 1.0  # Sector complexity

    # Computed workload score (0-100)
    workload_score: float = 0.0

    def compute_score(self) -> float:
        """Compute overall workload score."""
        base = (
            self.aircraft_tracked * WORKLOAD_AIRCRAFT_WEIGHT +
            self.aircraft_in_conflict * WORKLOAD_CONFLICT_WEIGHT +
            self.aircraft_in_handoff * WORKLOAD_HANDOFF_WEIGHT +
            self.transmissions_per_minute * WORKLOAD_COMM_WEIGHT
        )

        # Apply complexity factors
        complexity = (
            self.weather_factor *
            self.traffic_mix_factor *
            self.airspace_complexity
        )

        self.workload_score = min(100, base * complexity)
        return self.workload_score
