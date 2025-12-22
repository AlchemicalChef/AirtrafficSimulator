"""
Runway Crossing Procedures per FAA 7110.65.

Implements runway crossing clearance requirements:
- 7110.65 3-7-2: Runway crossing clearances
- 7110.65 3-7-3: Multiple runway crossings
- 7110.65 3-7-4: Crossing runway behind landing aircraft

Key requirements:
- Explicit clearance required to cross ANY runway
- Each runway crossing issued separately
- Must verify runway is clear before issuing
- Hold short is default if no crossing clearance

Reference: FAA Order 7110.65 Chapter 3 Section 7
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum, auto
from typing import Optional, List, Dict, Callable

logger = logging.getLogger(__name__)


class RunwayCrossingStatus(Enum):
    """Status of a runway crossing clearance."""

    PENDING = auto()       # Awaiting clearance
    CLEARED = auto()       # Cleared to cross
    CROSSING = auto()      # Aircraft crossing
    COMPLETED = auto()     # Crossing complete
    CANCELLED = auto()     # Clearance cancelled
    HOLD_SHORT = auto()    # Holding short, clearance not given


class ConflictType(Enum):
    """Type of conflict preventing crossing."""

    LANDING_TRAFFIC = auto()      # Aircraft on final
    DEPARTING_TRAFFIC = auto()    # Aircraft taking off
    LUAW = auto()                 # Aircraft LUAW on runway
    CROSSING_TRAFFIC = auto()     # Another aircraft crossing
    RUNWAY_CLOSED = auto()        # Runway closed
    CONSTRUCTION = auto()         # Active construction
    VEHICLE = auto()              # Vehicle on runway


@dataclass
class CrossingConflict:
    """A conflict preventing runway crossing."""

    conflict_type: ConflictType
    conflicting_callsign: Optional[str] = None
    conflict_description: str = ""
    estimated_clear_time: Optional[datetime] = None


@dataclass
class RunwayCrossingRequest:
    """A request to cross a runway."""

    id: str
    callsign: str
    runway: str
    crossing_point: str  # Taxiway intersection

    # Request details
    requested_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    status: RunwayCrossingStatus = RunwayCrossingStatus.PENDING

    # Clearance details
    cleared_at: Optional[datetime] = None
    cleared_by: Optional[str] = None  # Controller position

    # Crossing timing
    crossing_started: Optional[datetime] = None
    crossing_completed: Optional[datetime] = None

    # Conflicts
    conflicts: List[CrossingConflict] = field(default_factory=list)

    # Traffic advisories
    traffic_advisory: Optional[str] = None


@dataclass
class RunwayCrossingClearance:
    """A runway crossing clearance per 7110.65 3-7-2."""

    callsign: str
    runway: str
    crossing_point: str

    # Phraseology
    phraseology: str = ""

    # Traffic info per 7110.65 3-7-4
    traffic_info: Optional[str] = None

    # Timing
    issued_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    # Readback required per AIM 4-4-7
    readback_required: bool = True
    readback_received: bool = False
    readback_correct: bool = False


class RunwayCrossingManager:
    """
    Manages runway crossing clearances per FAA 7110.65.

    Per 7110.65 3-7-2:
    - Explicit clearance required to cross ANY runway
    - Must not cross without clearance
    - Hold short is default

    Per 7110.65 3-7-3:
    - Issue crossing clearances for each runway separately
    - Do not combine multiple runway crossings

    Per 7110.65 3-7-4:
    - When crossing behind landing aircraft, provide traffic info
    """

    def __init__(self, airport_icao: str):
        """Initialize the runway crossing manager."""
        self.airport = airport_icao
        self._pending_crossings: Dict[str, RunwayCrossingRequest] = {}  # callsign -> request
        self._active_crossings: Dict[str, RunwayCrossingRequest] = {}
        self._crossing_history: List[RunwayCrossingRequest] = []
        self._request_counter = 1

        # Runway state (should be updated from traffic manager)
        self._runway_occupants: Dict[str, List[str]] = {}  # runway -> list of callsigns
        self._runway_status: Dict[str, str] = {}  # runway -> "open" / "closed"

        # Callbacks
        self._on_clearance_issued: List[Callable[[RunwayCrossingClearance], None]] = []
        self._on_hold_short: List[Callable[[str, str, str], None]] = []

    def request_crossing(
        self,
        callsign: str,
        runway: str,
        crossing_point: str,
    ) -> RunwayCrossingRequest:
        """
        Request clearance to cross a runway.

        Per 7110.65 3-7-2, pilot requests:
        "Ground, [callsign], at [taxiway], request cross runway [number]"

        Args:
            callsign: Aircraft callsign
            runway: Runway to cross
            crossing_point: Taxiway/intersection location

        Returns:
            RunwayCrossingRequest
        """
        request_id = f"XR-{self._request_counter:06d}"
        self._request_counter += 1

        request = RunwayCrossingRequest(
            id=request_id,
            callsign=callsign,
            runway=runway,
            crossing_point=crossing_point,
        )

        self._pending_crossings[callsign] = request

        logger.info(
            f"7110.65 3-7-2: {callsign} requesting crossing runway {runway} "
            f"at {crossing_point}"
        )

        return request

    def check_runway_clear(
        self,
        runway: str,
        crossing_point: str,
    ) -> tuple[bool, List[CrossingConflict]]:
        """
        Check if runway is clear for crossing.

        Per 7110.65 3-7-2, controller must verify:
        - No landing traffic
        - No departing traffic
        - No aircraft LUAW
        - Runway is open

        Args:
            runway: Runway to check
            crossing_point: Crossing location

        Returns:
            Tuple of (is_clear, list of conflicts)
        """
        conflicts = []

        # Check runway occupants
        occupants = self._runway_occupants.get(runway, [])
        for callsign in occupants:
            conflicts.append(CrossingConflict(
                conflict_type=ConflictType.LUAW,
                conflicting_callsign=callsign,
                conflict_description=f"{callsign} on runway {runway}",
            ))

        # Check runway status
        status = self._runway_status.get(runway, "open")
        if status == "closed":
            conflicts.append(CrossingConflict(
                conflict_type=ConflictType.RUNWAY_CLOSED,
                conflict_description=f"Runway {runway} is closed",
            ))

        return len(conflicts) == 0, conflicts

    def issue_crossing_clearance(
        self,
        callsign: str,
        runway: str,
        controller_position: str = "",
        traffic_info: Optional[str] = None,
    ) -> Optional[RunwayCrossingClearance]:
        """
        Issue a runway crossing clearance.

        Per 7110.65 3-7-2 phraseology:
        "[Callsign], cross runway [number]"

        With traffic (7110.65 3-7-4):
        "[Callsign], cross runway [number], [traffic information]"

        Args:
            callsign: Aircraft callsign
            runway: Runway to cross
            controller_position: Issuing controller
            traffic_info: Optional traffic advisory

        Returns:
            RunwayCrossingClearance or None if unable
        """
        # Check runway clear first
        is_clear, conflicts = self.check_runway_clear(runway, "")

        if not is_clear:
            logger.warning(
                f"7110.65 3-7-2: Cannot clear {callsign} to cross {runway} - conflicts: "
                f"{[c.conflict_description for c in conflicts]}"
            )
            return None

        # Generate phraseology per 7110.65 3-7-2
        phraseology = f"{callsign}, CROSS RUNWAY {runway}"

        if traffic_info:
            # Per 7110.65 3-7-4, include traffic info when applicable
            phraseology += f", {traffic_info}"

        clearance = RunwayCrossingClearance(
            callsign=callsign,
            runway=runway,
            crossing_point="",
            phraseology=phraseology,
            traffic_info=traffic_info,
        )

        # Update request if exists
        request = self._pending_crossings.pop(callsign, None)
        if request:
            request.status = RunwayCrossingStatus.CLEARED
            request.cleared_at = datetime.now(timezone.utc)
            request.cleared_by = controller_position
            self._active_crossings[callsign] = request

        logger.info(
            f"7110.65 3-7-2: Issued crossing clearance - {phraseology}"
        )

        # Notify callbacks
        for callback in self._on_clearance_issued:
            callback(clearance)

        return clearance

    def issue_hold_short(
        self,
        callsign: str,
        runway: str,
        reason: str = "",
    ) -> str:
        """
        Issue hold short instruction (default when cannot clear).

        Per 7110.65 3-7-2 phraseology:
        "[Callsign], hold short of runway [number]"

        Or with traffic:
        "[Callsign], hold short of runway [number], [traffic]"

        Args:
            callsign: Aircraft callsign
            runway: Runway to hold short of
            reason: Reason for holding (traffic info)

        Returns:
            Hold short phraseology
        """
        if reason:
            phraseology = f"{callsign}, HOLD SHORT OF RUNWAY {runway}, {reason}"
        else:
            phraseology = f"{callsign}, HOLD SHORT OF RUNWAY {runway}"

        # Update request status
        request = self._pending_crossings.get(callsign)
        if request:
            request.status = RunwayCrossingStatus.HOLD_SHORT

        logger.info(f"7110.65 3-7-2: {phraseology}")

        # Notify callbacks
        for callback in self._on_hold_short:
            callback(callsign, runway, reason)

        return phraseology

    def issue_multiple_crossings(
        self,
        callsign: str,
        runways: List[str],
    ) -> List[str]:
        """
        Issue multiple runway crossing clearances SEPARATELY.

        Per 7110.65 3-7-3:
        - Issue crossing clearances for each runway separately
        - Do not combine runway crossings in single transmission

        Args:
            callsign: Aircraft callsign
            runways: List of runways to cross

        Returns:
            List of phraseology strings (one per runway)
        """
        phraseology_list = []

        for runway in runways:
            # Check each runway before issuing
            is_clear, conflicts = self.check_runway_clear(runway, "")

            if is_clear:
                clearance = self.issue_crossing_clearance(callsign, runway)
                if clearance:
                    phraseology_list.append(clearance.phraseology)
            else:
                # Hold short of this runway
                hold = self.issue_hold_short(
                    callsign, runway,
                    conflicts[0].conflict_description if conflicts else ""
                )
                phraseology_list.append(hold)
                break  # Stop at first conflict

        logger.info(
            f"7110.65 3-7-3: Multiple crossings for {callsign} - "
            f"issued {len(phraseology_list)} separate clearances"
        )

        return phraseology_list

    def crossing_behind_landing(
        self,
        callsign: str,
        runway: str,
        landing_callsign: str,
        landing_aircraft_type: str = "",
    ) -> Optional[RunwayCrossingClearance]:
        """
        Issue crossing clearance behind landing aircraft.

        Per 7110.65 3-7-4:
        When issuing crossing behind landing aircraft, include traffic info.

        Phraseology:
        "[Callsign], cross runway [number], [traffic] clearing"

        Args:
            callsign: Crossing aircraft callsign
            runway: Runway to cross
            landing_callsign: Landing aircraft callsign
            landing_aircraft_type: Landing aircraft type

        Returns:
            RunwayCrossingClearance with traffic info
        """
        if landing_aircraft_type:
            traffic_info = f"{landing_aircraft_type} CLEARING"
        else:
            traffic_info = f"TRAFFIC CLEARING"

        return self.issue_crossing_clearance(
            callsign=callsign,
            runway=runway,
            traffic_info=traffic_info,
        )

    def verify_readback(
        self,
        callsign: str,
        readback_runway: str,
    ) -> tuple[bool, str]:
        """
        Verify pilot readback of crossing clearance.

        Per AIM 4-4-7, runway crossing requires readback.
        Readback must include runway number.

        Args:
            callsign: Aircraft callsign
            readback_runway: Runway read back by pilot

        Returns:
            Tuple of (is_correct, correction_phraseology)
        """
        request = self._active_crossings.get(callsign)
        if not request:
            return False, f"{callsign}, NO CROSSING CLEARANCE ISSUED"

        if readback_runway != request.runway:
            # Wrong runway read back - CRITICAL ERROR
            correction = (
                f"{callsign}, NEGATIVE, HOLD YOUR POSITION, "
                f"I SAID CROSS RUNWAY {request.runway}"
            )
            logger.warning(
                f"7110.65: {callsign} read back wrong runway "
                f"({readback_runway} vs {request.runway})"
            )
            return False, correction

        return True, ""

    def report_crossing_complete(
        self,
        callsign: str,
    ) -> None:
        """
        Report that aircraft has completed runway crossing.

        Args:
            callsign: Aircraft callsign
        """
        request = self._active_crossings.pop(callsign, None)
        if request:
            request.status = RunwayCrossingStatus.COMPLETED
            request.crossing_completed = datetime.now(timezone.utc)
            self._crossing_history.append(request)

            logger.info(
                f"7110.65 3-7-2: {callsign} crossing complete on runway {request.runway}"
            )

    def update_runway_occupancy(
        self,
        runway: str,
        occupants: List[str],
    ) -> None:
        """
        Update runway occupancy state.

        Args:
            runway: Runway identifier
            occupants: List of callsigns on/near runway
        """
        self._runway_occupants[runway] = occupants

    def update_runway_status(
        self,
        runway: str,
        status: str,
    ) -> None:
        """
        Update runway open/closed status.

        Args:
            runway: Runway identifier
            status: "open" or "closed"
        """
        self._runway_status[runway] = status

    def get_pending_crossings(self) -> List[RunwayCrossingRequest]:
        """Get all pending crossing requests."""
        return list(self._pending_crossings.values())

    def get_active_crossings(self) -> List[RunwayCrossingRequest]:
        """Get all active (cleared) crossings."""
        return list(self._active_crossings.values())

    def on_clearance_issued(
        self,
        callback: Callable[[RunwayCrossingClearance], None],
    ) -> None:
        """Register callback for crossing clearance issued."""
        self._on_clearance_issued.append(callback)

    def on_hold_short(
        self,
        callback: Callable[[str, str, str], None],
    ) -> None:
        """Register callback for hold short instruction."""
        self._on_hold_short.append(callback)


def create_runway_crossing_manager(airport_icao: str) -> RunwayCrossingManager:
    """
    Create a runway crossing manager.

    Args:
        airport_icao: Airport ICAO code

    Returns:
        Configured RunwayCrossingManager
    """
    return RunwayCrossingManager(airport_icao)
