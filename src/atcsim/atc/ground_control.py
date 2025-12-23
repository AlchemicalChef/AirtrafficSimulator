"""Ground controller logic for taxi clearances.

Implements ground control operations per FAA 7110.65 Chapter 3-7
(Taxi and Ground Movement) and 3-9 (Runway Separation).

Key regulatory requirements:
- 7110.65 3-7-2: Runway crossing authorization must be explicit
- 7110.65 3-7-3: Taxi routes shall be specified
- 7110.65 3-7-4: Aircraft/vehicle separation
- 7110.65 3-9-4: Same runway separation
"""

from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Optional, TYPE_CHECKING
from datetime import datetime
import logging

from atcsim.ground.taxiway_network import (
    TaxiwayNetwork,
    TaxiRoute,
    TaxiConflict,
    NodeType,
)

if TYPE_CHECKING:
    from atcsim.atc.sequencing import DepartureSequencer, HoldShortEscalationAction

logger = logging.getLogger(__name__)


class ClearanceType(Enum):
    """Type of ground movement clearance."""

    PUSHBACK = auto()  # Pushback from gate
    TAXI_RUNWAY = auto()  # Taxi to runway for departure
    TAXI_GATE = auto()  # Taxi to gate after landing
    TAXI_RAMP = auto()  # Taxi to ramp/spot
    CROSS_RUNWAY = auto()  # Runway crossing only
    HOLD_POSITION = auto()  # Hold current position
    CONTINUE_TAXI = auto()  # Resume taxi after hold


class ClearanceStatus(Enum):
    """Status of a taxi clearance."""

    PENDING = auto()  # Clearance issued, not acknowledged
    ACKNOWLEDGED = auto()  # Pilot read back confirmed
    IN_PROGRESS = auto()  # Aircraft taxiing
    HELD = auto()  # Aircraft holding
    COMPLETED = auto()  # Reached destination
    AMENDED = auto()  # Clearance amended
    CANCELLED = auto()  # Clearance cancelled


@dataclass
class TaxiClearance:
    """A taxi clearance issued by ground control.

    Per 7110.65 3-7-3, clearance includes:
    - Runway assignment (if departing)
    - Taxi route
    - Hold-short instructions
    - Crossing authorization when applicable
    """

    callsign: str
    clearance_type: ClearanceType
    route: TaxiRoute
    issued_at: datetime

    # Destination
    destination_runway: Optional[str] = None  # For departures
    destination_gate: Optional[str] = None  # For arrivals

    # Hold-short instructions (7110.65 3-7-2)
    hold_short_runway: Optional[str] = None
    hold_short_point: Optional[str] = None  # Node ID

    # Explicit runway crossing authorization (7110.65 3-7-2)
    # "Cross runway XX" - must be explicitly issued
    authorized_crossings: list[str] = field(default_factory=list)

    # Status tracking
    status: ClearanceStatus = ClearanceStatus.PENDING
    amended_at: Optional[datetime] = None

    # Progressive taxi flag (for low visibility or complex areas)
    progressive: bool = False

    # Traffic advisories (per 7110.65 3-7-4)
    # "Traffic (information), (location), (direction), (aircraft type)"
    traffic_advisories: list[str] = field(default_factory=list)

    def to_phraseology(self) -> str:
        """Generate standard ATC phraseology for the clearance.

        Per 7110.65 3-7-2 and AC 90-66C.

        Examples:
        - "DAL123, Runway 13L, taxi via K, M, hold short Runway 4R"
        - "UAL456, cross Runway 4R, taxi via A, contact tower 119.1"
        """
        parts = []

        # Callsign is added by the caller
        # Start with destination runway if departing
        if self.clearance_type == ClearanceType.TAXI_RUNWAY and self.destination_runway:
            parts.append(f"Runway {self.destination_runway}")

        # Add route
        route_text = self.route.to_clearance_text()
        if route_text:
            parts.append(f"taxi via {route_text}")

        # Add hold-short instruction (7110.65 3-7-2 requires explicit)
        if self.hold_short_runway:
            parts.append(f"hold short Runway {self.hold_short_runway}")

        # Add authorized runway crossings (7110.65 3-7-2)
        # Per 7110.65 3-7-2: "Issue an explicit clearance for each runway
        # crossing required in a taxi clearance."
        # Crossings can be issued in initial clearance or separately.
        # Including in initial clearance is common at high-traffic airports.
        for runway in self.authorized_crossings:
            parts.append(self.get_crossing_phraseology(runway))

        # Add traffic advisories (per 7110.65 3-7-4)
        for advisory in self.traffic_advisories:
            parts.append(advisory)

        return ", ".join(parts)

    def get_crossing_phraseology(self, runway: str) -> str:
        """Generate phraseology for runway crossing authorization.

        Per 7110.65 3-7-2: "Issue an explicit clearance for each runway
        crossing required in a taxi clearance."
        """
        return f"cross Runway {runway}"


@dataclass
class GroundMovementEntry:
    """Tracks an aircraft's ground movement state."""

    callsign: str
    current_clearance: Optional[TaxiClearance] = None
    current_node_id: Optional[str] = None
    next_node_id: Optional[str] = None

    # Timing
    taxi_started: Optional[datetime] = None
    expected_completion: Optional[datetime] = None

    # Runway crossing status
    awaiting_crossing: Optional[str] = None  # Runway waiting to cross
    crossing_cleared: bool = False

    # Hold status
    holding: bool = False
    hold_reason: Optional[str] = None


class GroundController:
    """ATC Ground Control position.

    Manages taxi clearances and ground movement per FAA 7110.65
    Chapter 3-7. Coordinates with:
    - Clearance Delivery (pre-taxi)
    - Tower (runway crossings and handoffs)
    - Ramp Control (movement area boundary)
    """

    def __init__(self, network: TaxiwayNetwork):
        """Initialize ground controller.

        Args:
            network: Taxiway network for the airport
        """
        self.network = network

        # Active ground movements
        self._movements: dict[str, GroundMovementEntry] = {}

        # Queue for departures waiting for pushback/taxi
        self._departure_queue: list[str] = []

        # Queue for arrivals waiting for gate
        self._arrival_queue: list[str] = []

        # Runway crossing queue: runway -> list of callsigns waiting
        self._crossing_queues: dict[str, list[str]] = {}

        # Active runway operations (coordinate with Tower)
        self._active_runways: set[str] = set()

        # Departure sequencer for hold short escalation (FAA 7110.65 3-7-2)
        self._departure_sequencer: Optional["DepartureSequencer"] = None

    def request_taxi_departure(
        self,
        callsign: str,
        gate: str,
        runway: str,
        current_time: datetime,
        wingspan_ft: float = 0.0
    ) -> Optional[TaxiClearance]:
        """Process request for taxi to departure runway.

        Per 7110.65 3-7-3, route must be specified.

        Args:
            callsign: Aircraft callsign
            gate: Origin gate/spot
            runway: Assigned departure runway
            current_time: Current simulation time
            wingspan_ft: Aircraft wingspan for routing

        Returns:
            TaxiClearance if route found, None otherwise
        """
        # Find gate node
        gate_node_id = self._find_gate_node(gate)
        if not gate_node_id:
            return None

        # Find runway entry node
        runway_node_id = self._find_runway_entry_node(runway)
        if not runway_node_id:
            return None

        # Find route avoiding active runways if possible
        avoid = [r for r in self._active_runways if r != runway]
        route = self.network.find_route(
            gate_node_id, runway_node_id, wingspan_ft, avoid_runways=avoid
        )

        if not route:
            return None

        # Check for conflicts (per 7110.65 3-7-4)
        conflicts = self.network.check_route_conflicts(callsign, route, current_time)
        traffic_advisories: list[str] = []

        if conflicts:
            # Categorize conflicts by severity
            blocking_conflicts = [
                c for c in conflicts if c.severity in ("critical", "urgent")
            ]
            advisory_conflicts = [
                c for c in conflicts if c.severity == "warning"
            ]

            # For blocking conflicts, try to find an alternate route
            if blocking_conflicts:
                # Try to avoid the conflict locations
                conflict_nodes = [c.location_node_id for c in blocking_conflicts]
                alt_route = self._find_alternate_route(
                    gate_node_id, runway_node_id, wingspan_ft, avoid, conflict_nodes
                )
                if alt_route:
                    route = alt_route
                else:
                    # No alternate route available - cannot issue clearance
                    return None

            # For advisory conflicts, add traffic advisories
            for conflict in advisory_conflicts:
                # Per 7110.65 3-7-4(c): Include direction and position
                node = self.network.nodes.get(conflict.location_node_id)
                location = node.name if node else conflict.location_node_id
                # Map conflict type to direction per 7110.65
                direction = {
                    "head_on": "opposite direction",
                    "intersection": "crossing",
                    "following": "ahead",
                }.get(conflict.conflict_type, "")
                if direction:
                    advisory = f"traffic {conflict.callsign_2} {direction}, {location}"
                else:
                    advisory = f"traffic {conflict.callsign_2}, {location}"
                traffic_advisories.append(advisory)

        # Determine hold-short points
        hold_short = None
        hold_short_point = None

        # Per 7110.65 3-7-2: Issue hold-short for any runway crossings
        if route.hold_short_points:
            # Hold short at first runway crossing point
            for node_id, rwy in route.hold_short_points:
                if rwy != runway:  # Don't hold short of assigned runway
                    hold_short = rwy
                    hold_short_point = node_id
                    break

        # Create clearance
        clearance = TaxiClearance(
            callsign=callsign,
            clearance_type=ClearanceType.TAXI_RUNWAY,
            route=route,
            issued_at=current_time,
            destination_runway=runway,
            hold_short_runway=hold_short,
            hold_short_point=hold_short_point,
            traffic_advisories=traffic_advisories,
        )

        # Track movement
        self._movements[callsign] = GroundMovementEntry(
            callsign=callsign,
            current_clearance=clearance,
            current_node_id=gate_node_id,
            taxi_started=current_time
        )

        self.network.update_aircraft_position(callsign, gate_node_id)

        return clearance

    def request_taxi_gate(
        self,
        callsign: str,
        runway: str,
        gate: str,
        current_time: datetime,
        wingspan_ft: float = 0.0
    ) -> Optional[TaxiClearance]:
        """Process request for taxi to gate after landing.

        Args:
            callsign: Aircraft callsign
            runway: Runway aircraft exited from
            gate: Assigned gate
            current_time: Current simulation time
            wingspan_ft: Aircraft wingspan for routing

        Returns:
            TaxiClearance if route found, None otherwise
        """
        # Find runway exit node (simplified - would normally track actual exit)
        runway_node_id = self._find_runway_exit_node(runway)
        if not runway_node_id:
            return None

        # Find gate node
        gate_node_id = self._find_gate_node(gate)
        if not gate_node_id:
            return None

        # Find route
        route = self.network.find_route(
            runway_node_id, gate_node_id, wingspan_ft
        )

        if not route:
            return None

        # Check for conflicts (per 7110.65 3-7-4)
        conflicts = self.network.check_route_conflicts(callsign, route, current_time)
        traffic_advisories: list[str] = []

        if conflicts:
            # Categorize conflicts by severity
            blocking_conflicts = [
                c for c in conflicts if c.severity in ("critical", "urgent")
            ]
            advisory_conflicts = [
                c for c in conflicts if c.severity == "warning"
            ]

            # For blocking conflicts, try to find an alternate route
            if blocking_conflicts:
                conflict_nodes = [c.location_node_id for c in blocking_conflicts]
                alt_route = self._find_alternate_route(
                    runway_node_id, gate_node_id, wingspan_ft, [], conflict_nodes
                )
                if alt_route:
                    route = alt_route
                else:
                    return None

            # For advisory conflicts, add traffic advisories
            for conflict in advisory_conflicts:
                # Per 7110.65 3-7-4(c): Include direction and position
                node = self.network.nodes.get(conflict.location_node_id)
                location = node.name if node else conflict.location_node_id
                # Map conflict type to direction per 7110.65
                direction = {
                    "head_on": "opposite direction",
                    "intersection": "crossing",
                    "following": "ahead",
                }.get(conflict.conflict_type, "")
                if direction:
                    advisory = f"traffic {conflict.callsign_2} {direction}, {location}"
                else:
                    advisory = f"traffic {conflict.callsign_2}, {location}"
                traffic_advisories.append(advisory)

        # Create clearance
        clearance = TaxiClearance(
            callsign=callsign,
            clearance_type=ClearanceType.TAXI_GATE,
            route=route,
            issued_at=current_time,
            destination_gate=gate,
            traffic_advisories=traffic_advisories,
        )

        # Track movement
        self._movements[callsign] = GroundMovementEntry(
            callsign=callsign,
            current_clearance=clearance,
            current_node_id=runway_node_id,
            taxi_started=current_time
        )

        self.network.update_aircraft_position(callsign, runway_node_id)

        return clearance

    def authorize_runway_crossing(
        self,
        callsign: str,
        runway: str,
        current_time: datetime
    ) -> bool:
        """Authorize aircraft to cross a runway.

        Per 7110.65 3-7-2: "Issue an explicit clearance for each
        runway crossing required in a taxi clearance."

        Args:
            callsign: Aircraft callsign
            runway: Runway to cross
            current_time: Current simulation time

        Returns:
            True if crossing authorized, False otherwise
        """
        movement = self._movements.get(callsign)
        if not movement or not movement.current_clearance:
            return False

        # Check runway is not active for takeoff/landing
        if runway in self._active_runways:
            # Would need to coordinate with tower
            # For now, queue the request
            if runway not in self._crossing_queues:
                self._crossing_queues[runway] = []
            if callsign not in self._crossing_queues[runway]:
                self._crossing_queues[runway].append(callsign)
            movement.awaiting_crossing = runway
            movement.crossing_cleared = False
            return False

        # Authorize the crossing
        movement.current_clearance.authorized_crossings.append(runway)
        movement.awaiting_crossing = None
        movement.crossing_cleared = True

        return True

    def issue_hold_position(
        self,
        callsign: str,
        reason: str,
        current_time: datetime
    ) -> bool:
        """Issue hold position instruction.

        Per 7110.65 3-7-4.

        Args:
            callsign: Aircraft callsign
            reason: Reason for hold
            current_time: Current simulation time

        Returns:
            True if hold issued successfully
        """
        movement = self._movements.get(callsign)
        if not movement:
            return False

        movement.holding = True
        movement.hold_reason = reason

        if movement.current_clearance:
            movement.current_clearance.status = ClearanceStatus.HELD

        return True

    def issue_continue_taxi(
        self,
        callsign: str,
        current_time: datetime
    ) -> bool:
        """Issue continue taxi instruction after hold.

        Args:
            callsign: Aircraft callsign
            current_time: Current simulation time

        Returns:
            True if continue issued successfully
        """
        movement = self._movements.get(callsign)
        if not movement:
            return False

        movement.holding = False
        movement.hold_reason = None

        if movement.current_clearance:
            movement.current_clearance.status = ClearanceStatus.IN_PROGRESS

        return True

    def amend_clearance(
        self,
        callsign: str,
        new_route: TaxiRoute,
        current_time: datetime
    ) -> Optional[TaxiClearance]:
        """Amend an existing taxi clearance with new route.

        Per 7110.65 3-7-3, amended routes must be specified.

        Args:
            callsign: Aircraft callsign
            new_route: New taxi route
            current_time: Current simulation time

        Returns:
            Amended TaxiClearance if successful
        """
        movement = self._movements.get(callsign)
        if not movement or not movement.current_clearance:
            return None

        old_clearance = movement.current_clearance

        # Create amended clearance
        new_clearance = TaxiClearance(
            callsign=callsign,
            clearance_type=old_clearance.clearance_type,
            route=new_route,
            issued_at=old_clearance.issued_at,
            destination_runway=old_clearance.destination_runway,
            destination_gate=old_clearance.destination_gate,
            status=ClearanceStatus.PENDING,
            amended_at=current_time
        )

        # Mark old clearance as amended
        old_clearance.status = ClearanceStatus.AMENDED

        movement.current_clearance = new_clearance

        return new_clearance

    def update_position(
        self,
        callsign: str,
        node_id: str,
        current_time: datetime
    ) -> None:
        """Update aircraft position during taxi.

        Args:
            callsign: Aircraft callsign
            node_id: Current taxiway node
            current_time: Current simulation time
        """
        movement = self._movements.get(callsign)
        if movement:
            movement.current_node_id = node_id

        self.network.update_aircraft_position(callsign, node_id)

    def complete_taxi(self, callsign: str) -> None:
        """Mark taxi as complete and remove from active movements.

        Args:
            callsign: Aircraft callsign
        """
        movement = self._movements.get(callsign)
        if movement and movement.current_clearance:
            movement.current_clearance.status = ClearanceStatus.COMPLETED

        self.network.remove_aircraft(callsign)
        self._movements.pop(callsign, None)

    def set_runway_active(self, runway: str, active: bool = True) -> None:
        """Mark runway as active for operations.

        Used to coordinate crossing clearances.

        Args:
            runway: Runway designator
            active: Whether runway is active
        """
        if active:
            self._active_runways.add(runway)
        else:
            self._active_runways.discard(runway)

            # Process any waiting crossings
            if runway in self._crossing_queues:
                # Clear the queue
                self._crossing_queues[runway].clear()

    def get_departure_sequence(self) -> list[str]:
        """Get current departure taxi sequence.

        Returns:
            List of callsigns in departure order
        """
        departures = []
        for callsign, movement in self._movements.items():
            if movement.current_clearance:
                if movement.current_clearance.clearance_type == ClearanceType.TAXI_RUNWAY:
                    departures.append(callsign)
        return departures

    def get_arrival_sequence(self) -> list[str]:
        """Get current arrival taxi sequence.

        Returns:
            List of callsigns in arrival order
        """
        arrivals = []
        for callsign, movement in self._movements.items():
            if movement.current_clearance:
                if movement.current_clearance.clearance_type == ClearanceType.TAXI_GATE:
                    arrivals.append(callsign)
        return arrivals

    def detect_conflicts(self, current_time: datetime) -> list[TaxiConflict]:
        """Detect all current ground conflicts.

        Per 7110.65 3-7-4.

        Returns:
            List of active conflicts
        """
        conflicts = []

        for callsign, movement in self._movements.items():
            if movement.current_clearance and movement.current_clearance.status == ClearanceStatus.IN_PROGRESS:
                route_conflicts = self.network.check_route_conflicts(
                    callsign,
                    movement.current_clearance.route,
                    current_time
                )
                conflicts.extend(route_conflicts)

        return conflicts

    def _find_gate_node(self, gate: str) -> Optional[str]:
        """Find node ID for a gate designation."""
        for node in self.network.nodes.values():
            if node.node_type == NodeType.GATE and node.gate == gate:
                return node.id
        # Fallback: try by name
        for node in self.network.nodes.values():
            if gate in node.name:
                return node.id
        return None

    def _find_runway_entry_node(self, runway: str) -> Optional[str]:
        """Find runway entry node for departure."""
        for node in self.network.nodes.values():
            if node.node_type == NodeType.RUNWAY_ENTRY and node.runway == runway:
                return node.id
        return None

    def _find_runway_exit_node(self, runway: str) -> Optional[str]:
        """Find runway exit node for arrivals."""
        for node in self.network.nodes.values():
            if node.node_type == NodeType.RUNWAY_EXIT and node.runway == runway:
                return node.id
        # If no exit defined, use entry as fallback
        return self._find_runway_entry_node(runway)

    def _find_alternate_route(
        self,
        origin_id: str,
        destination_id: str,
        wingspan_ft: float,
        avoid_runways: list[str],
        avoid_nodes: list[str],
    ) -> Optional[TaxiRoute]:
        """Find an alternate route avoiding specific nodes.

        Used when conflicts are detected along the primary route.
        Per 7110.65 3-7-4, ensure aircraft don't enter occupied areas.

        Args:
            origin_id: Origin node ID
            destination_id: Destination node ID
            wingspan_ft: Aircraft wingspan for restriction checking
            avoid_runways: Runways to avoid crossing
            avoid_nodes: Node IDs to avoid (conflict locations)

        Returns:
            Alternate TaxiRoute if found, None otherwise
        """
        # Try to find a route that avoids the conflict nodes
        # This uses the standard A* but with higher costs for conflict nodes
        from atcsim.ground.taxiway_network import TaxiRoute

        if not hasattr(self.network, 'find_route_avoiding'):
            # Fallback: Try standard routing with the conflict nodes marked as blocked
            # by temporarily increasing their weights
            original_congestion = {}
            for node_id in avoid_nodes:
                node = self.network.nodes.get(node_id)
                if node:
                    original_congestion[node_id] = node.congestion_factor
                    node.congestion_factor = 100.0  # Very high cost

            try:
                alt_route = self.network.find_route(
                    origin_id, destination_id, wingspan_ft, avoid_runways=avoid_runways
                )
            finally:
                # Restore original congestion factors
                for node_id, factor in original_congestion.items():
                    node = self.network.nodes.get(node_id)
                    if node:
                        node.congestion_factor = factor

            # Only accept the alternate route if it actually avoids all conflict nodes
            if alt_route:
                route_nodes = set(alt_route.node_ids)
                conflict_nodes = set(avoid_nodes)
                if not route_nodes.intersection(conflict_nodes):
                    return alt_route

            return None

        # Use dedicated method if available
        return self.network.find_route_avoiding(
            origin_id, destination_id, wingspan_ft, avoid_runways, avoid_nodes
        )

    def generate_progressive_taxi(
        self,
        callsign: str,
        current_time: datetime
    ) -> Optional[str]:
        """Generate next progressive taxi instruction.

        Per 7110.65 3-7-3(d), progressive taxi provides
        step-by-step instructions.

        Args:
            callsign: Aircraft callsign
            current_time: Current simulation time

        Returns:
            Next instruction text, or None if complete
        """
        movement = self._movements.get(callsign)
        if not movement or not movement.current_clearance:
            return None

        route = movement.current_clearance.route
        current_idx = 0

        # Find current position in route
        if movement.current_node_id:
            try:
                current_idx = route.node_ids.index(movement.current_node_id)
            except ValueError:
                current_idx = 0

        if current_idx >= len(route.node_ids) - 1:
            return None  # Already at destination

        next_idx = current_idx + 1
        next_node_id = route.node_ids[next_idx]
        next_node = self.network.nodes.get(next_node_id)

        if not next_node:
            return None

        # Generate instruction based on next node type
        if next_node.node_type == NodeType.HOLD_SHORT:
            return f"taxi to hold short Runway {next_node.runway}"
        elif next_node.node_type == NodeType.RUNWAY_CROSSING:
            return f"taxi to cross Runway {next_node.runway}"
        elif next_node.node_type == NodeType.INTERSECTION:
            return f"taxi to {next_node.name}"
        elif next_node.node_type == NodeType.GATE:
            return f"taxi to Gate {next_node.gate}"
        else:
            # Use taxiway name from segment
            if next_idx > 0 and next_idx <= len(route.segment_names):
                taxiway = route.segment_names[next_idx - 1]
                return f"continue on {taxiway}"

        return None

    # =========================================================================
    # HOLD SHORT ESCALATION (FAA 7110.65 3-7-2)
    # =========================================================================

    def set_departure_sequencer(self, sequencer: "DepartureSequencer") -> None:
        """
        Set departure sequencer for hold short escalation tracking.

        Args:
            sequencer: DepartureSequencer with hold short escalation methods
        """
        self._departure_sequencer = sequencer
        logger.info("Ground control: Departure sequencer configured for hold short escalation")

    def issue_hold_short_runway(
        self,
        callsign: str,
        runway: str,
        repeat: bool = False,
    ) -> str:
        """
        Issue hold short instruction per FAA 7110.65 3-7-2.

        Uses the departure sequencer for escalation tracking.
        Three-level escalation:
        - Level 1: Standard instruction
        - Level 2: Emphasized with readback request
        - Level 3: Attention with acknowledgment required

        Args:
            callsign: Aircraft callsign
            runway: Runway to hold short of
            repeat: Whether this is a repeat instruction

        Returns:
            Phraseology for the hold short instruction
        """
        if self._departure_sequencer:
            phraseology = self._departure_sequencer.issue_hold_short(
                callsign=callsign,
                runway=runway,
                repeat=repeat,
            )
            logger.info(f"Ground: Hold short issued to {callsign} for runway {runway}")
            return phraseology

        # Fallback if no sequencer configured
        if repeat:
            return f"{callsign}, HOLD SHORT OF RUNWAY {runway}, READ BACK HOLD SHORT INSTRUCTIONS"
        return f"{callsign}, HOLD SHORT OF RUNWAY {runway}"

    def escalate_hold_short(
        self,
        callsign: str,
    ) -> Optional["HoldShortEscalationAction"]:
        """
        Escalate hold short situation after repeated non-compliance.

        Per FAA 7110.65 3-7-2, after repeated instructions without
        compliance, escalate to offer progressive taxi and notify supervisor.

        Args:
            callsign: Aircraft callsign

        Returns:
            HoldShortEscalationAction with escalation details, or None if
            no sequencer configured
        """
        if not self._departure_sequencer:
            logger.warning("Cannot escalate hold short: no departure sequencer")
            return None

        action = self._departure_sequencer.escalate_hold_short(callsign)

        if action.notify_supervisor:
            logger.warning(
                f"Ground: Hold short escalation for {callsign} - "
                f"supervisor notification required"
            )

        if action.offer_progressive:
            logger.info(
                f"Ground: Offering progressive taxi to {callsign}"
            )

        return action

    def clear_hold_short_status(self, callsign: str) -> None:
        """
        Clear hold short escalation tracking after aircraft complies.

        Args:
            callsign: Aircraft callsign
        """
        if self._departure_sequencer:
            self._departure_sequencer.clear_hold_short_escalation(callsign)
            logger.debug(f"Ground: Cleared hold short status for {callsign}")


def create_ground_controller(network: TaxiwayNetwork) -> GroundController:
    """Factory function to create ground controller.

    Args:
        network: Taxiway network for the airport

    Returns:
        Configured GroundController instance
    """
    return GroundController(network)
