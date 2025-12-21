"""
Demo Ground Operations with Crew Integration.

Provides realistic turnaround operations linked to crew scheduling,
including crew transfer time between aircraft and rotation tracking.
Includes progressive taxi instructions per FAA 7110.65 3-7-2.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum, auto
from typing import Optional, Any
from uuid import uuid4

from atcsim.comms.phraseology import (
    generate_progressive_taxi,
    generate_progressive_taxi_step,
)

logger = logging.getLogger(__name__)


# =============================================================================
# Crew Transfer Time Constants
# =============================================================================

# Transfer time in minutes based on gate proximity
SAME_GATE_TRANSFER_MIN = 5       # Crew stays at same gate (same aircraft)
ADJACENT_GATE_TRANSFER_MIN = 10  # Adjacent gates in same terminal
SAME_TERMINAL_TRANSFER_MIN = 15  # Different gates, same terminal
INTER_TERMINAL_TRANSFER_MIN = 30 # Different terminals


# =============================================================================
# Progressive Taxi Routes (FAA 7110.65 3-7-2)
# =============================================================================

@dataclass
class TaxiRoute:
    """A taxi route from gate to runway or vice versa."""

    start: str  # Gate or runway
    end: str  # Runway or gate
    taxiways: list[str]  # List of taxiway segments
    hold_short_points: list[str] = field(default_factory=list)  # Runways to hold short
    expected_time_min: int = 5  # Expected taxi time


# Sample taxi routes for major airports
TAXI_ROUTES = {
    # JFK Routes
    "JFK-B24-04L": TaxiRoute(
        start="B24",
        end="04L",
        taxiways=["B", "M", "A"],
        hold_short_points=["31R"],
        expected_time_min=8,
    ),
    "JFK-B28-13L": TaxiRoute(
        start="B28",
        end="13L",
        taxiways=["B", "A", "K"],
        hold_short_points=[],
        expected_time_min=6,
    ),
    "JFK-B32-22L": TaxiRoute(
        start="B32",
        end="22L",
        taxiways=["B", "N", "P"],
        hold_short_points=["13R"],
        expected_time_min=7,
    ),
    "JFK-04L-B20": TaxiRoute(
        start="04L",
        end="B20",
        taxiways=["A", "M", "B"],
        hold_short_points=[],
        expected_time_min=7,
    ),
    # EWR Routes
    "EWR-C71-04L": TaxiRoute(
        start="C71",
        end="04L",
        taxiways=["T", "W", "A"],
        hold_short_points=["11"],
        expected_time_min=10,
    ),
    "EWR-C85-22R": TaxiRoute(
        start="C85",
        end="22R",
        taxiways=["T", "Z", "H"],
        hold_short_points=["22L"],
        expected_time_min=8,
    ),
    # LGA Routes
    "LGA-B12-04": TaxiRoute(
        start="B12",
        end="04",
        taxiways=["A", "B"],
        hold_short_points=[],
        expected_time_min=5,
    ),
    "LGA-B18-13": TaxiRoute(
        start="B18",
        end="13",
        taxiways=["A", "E", "D"],
        hold_short_points=["22"],
        expected_time_min=6,
    ),
    # Generic fallback route
    "DEFAULT": TaxiRoute(
        start="GATE",
        end="RUNWAY",
        taxiways=["A", "B"],
        hold_short_points=[],
        expected_time_min=5,
    ),
}


def get_taxi_route(gate: str, runway: str) -> TaxiRoute:
    """
    Get the taxi route from gate to runway.

    Args:
        gate: Gate designation
        runway: Runway designation

    Returns:
        TaxiRoute for the given gate-runway pair
    """
    # Extract airport code from gate (e.g., "JFK-B24" -> "JFK")
    airport = gate.split("-")[0] if "-" in gate else "JFK"
    gate_num = gate.split("-")[-1] if "-" in gate else gate

    # Look up specific route
    route_key = f"{airport}-{gate_num}-{runway}"
    if route_key in TAXI_ROUTES:
        return TAXI_ROUTES[route_key]

    # Return default route
    default = TAXI_ROUTES["DEFAULT"]
    return TaxiRoute(
        start=gate,
        end=runway,
        taxiways=default.taxiways,
        hold_short_points=default.hold_short_points,
        expected_time_min=default.expected_time_min,
    )


@dataclass
class ProgressiveTaxiState:
    """
    Tracks progressive taxi instruction state per FAA 7110.65 3-7-2.

    Progressive taxi is used when:
    - Pilot is unfamiliar with airport
    - Complex taxi route
    - Low visibility operations
    - Controller request
    """

    callsign: str = ""
    route: Optional[TaxiRoute] = None
    current_step: int = 0
    instructions_issued: list[str] = field(default_factory=list)
    is_complete: bool = False

    @property
    def current_taxiway(self) -> Optional[str]:
        """Get current taxiway segment."""
        if self.route and self.current_step < len(self.route.taxiways):
            return self.route.taxiways[self.current_step]
        return None

    @property
    def next_taxiway(self) -> Optional[str]:
        """Get next taxiway segment."""
        if self.route and self.current_step + 1 < len(self.route.taxiways):
            return self.route.taxiways[self.current_step + 1]
        return None

    def advance(self) -> Optional[str]:
        """
        Advance to next taxiway and return progressive instruction.

        Returns:
            Next progressive taxi instruction or None if complete
        """
        if not self.route or self.is_complete:
            return None

        self.current_step += 1

        if self.current_step >= len(self.route.taxiways):
            self.is_complete = True
            # Final instruction to runway
            instruction = generate_progressive_taxi_step(
                callsign=self.callsign,
                step_number=self.current_step,
                instruction=f"continue to runway {self.route.end}",
                is_final=True,
            )
        else:
            # Next taxiway instruction
            next_tw = self.route.taxiways[self.current_step]
            instruction = generate_progressive_taxi_step(
                callsign=self.callsign,
                step_number=self.current_step,
                instruction=f"turn right taxiway {next_tw}",
                is_final=False,
            )

        self.instructions_issued.append(instruction)
        return instruction

    def get_full_clearance(self) -> str:
        """Get full progressive taxi clearance."""
        if not self.route:
            return ""

        hold_short_str = ""
        if self.route.hold_short_points:
            hold_short_str = f", hold short runway {', '.join(self.route.hold_short_points)}"

        return generate_progressive_taxi(
            self.callsign,
            [
                f"taxi via {tw}"
                for tw in self.route.taxiways
            ] + [f"to runway {self.route.end}{hold_short_str}"],
        )


class GateProximity(Enum):
    """Classification of gate-to-gate proximity."""

    SAME_GATE = auto()
    ADJACENT = auto()
    SAME_TERMINAL = auto()
    DIFFERENT_TERMINAL = auto()


def calculate_gate_proximity(from_gate: str, to_gate: str) -> GateProximity:
    """
    Calculate proximity between two gates.

    Args:
        from_gate: Origin gate (e.g., "B24")
        to_gate: Destination gate (e.g., "B28")

    Returns:
        GateProximity classification
    """
    if from_gate == to_gate:
        return GateProximity.SAME_GATE

    # Extract terminal letter
    from_terminal = from_gate[0] if from_gate else ""
    to_terminal = to_gate[0] if to_gate else ""

    if from_terminal != to_terminal:
        return GateProximity.DIFFERENT_TERMINAL

    # Same terminal - check if adjacent
    try:
        from_num = int(from_gate[1:])
        to_num = int(to_gate[1:])
        if abs(from_num - to_num) <= 2:
            return GateProximity.ADJACENT
    except (ValueError, IndexError):
        pass

    return GateProximity.SAME_TERMINAL


def calculate_crew_transfer_time(from_gate: str, to_gate: str) -> int:
    """
    Calculate crew transfer time between gates in minutes.

    Args:
        from_gate: Origin gate
        to_gate: Destination gate

    Returns:
        Transfer time in minutes
    """
    proximity = calculate_gate_proximity(from_gate, to_gate)

    transfer_times = {
        GateProximity.SAME_GATE: SAME_GATE_TRANSFER_MIN,
        GateProximity.ADJACENT: ADJACENT_GATE_TRANSFER_MIN,
        GateProximity.SAME_TERMINAL: SAME_TERMINAL_TRANSFER_MIN,
        GateProximity.DIFFERENT_TERMINAL: INTER_TERMINAL_TRANSFER_MIN,
    }

    return transfer_times.get(proximity, SAME_TERMINAL_TRANSFER_MIN)


# =============================================================================
# Crew Transfer Tracking
# =============================================================================


@dataclass
class CrewTransfer:
    """Represents a crew transfer between aircraft."""

    transfer_id: str = field(default_factory=lambda: str(uuid4()))
    crew_ids: list[str] = field(default_factory=list)  # [Captain, FO]
    from_gate: str = ""
    to_gate: str = ""
    from_flight: str = ""
    to_flight: str = ""
    transfer_minutes: int = 0
    transfer_start: Optional[datetime] = None
    transfer_end: Optional[datetime] = None
    completed: bool = False

    @property
    def is_in_progress(self) -> bool:
        """Check if transfer is currently in progress."""
        if self.completed:
            return False
        if self.transfer_start is None:
            return False
        return True


@dataclass
class CrewPairing:
    """
    A crew pairing (sequence of flights for a crew).

    Tracks a Captain/FO pair through multiple flight legs
    with proper duty time and transfer time accounting.
    """

    pairing_id: str = field(default_factory=lambda: str(uuid4()))
    crew_ids: list[str] = field(default_factory=list)  # [Captain ID, FO ID]
    crew_names: list[str] = field(default_factory=list)  # [Captain Name, FO Name]
    flight_ids: list[str] = field(default_factory=list)
    gates: list[str] = field(default_factory=list)
    base: str = "JFK"
    duty_start: Optional[datetime] = None
    duty_end: Optional[datetime] = None
    current_leg: int = 0
    total_block_minutes: int = 0
    total_transfer_minutes: int = 0

    @property
    def remaining_legs(self) -> int:
        """Get number of remaining flight legs."""
        return len(self.flight_ids) - self.current_leg

    @property
    def current_flight(self) -> Optional[str]:
        """Get current flight ID."""
        if self.current_leg < len(self.flight_ids):
            return self.flight_ids[self.current_leg]
        return None

    @property
    def current_gate(self) -> Optional[str]:
        """Get current gate."""
        if self.current_leg < len(self.gates):
            return self.gates[self.current_leg]
        return None


@dataclass
class CrewRotation:
    """
    Crew rotation for the demo simulation.

    Contains multiple pairings and tracks crew positions
    throughout the 4-hour demo.
    """

    pairings: list[CrewPairing] = field(default_factory=list)
    transfers: list[CrewTransfer] = field(default_factory=list)
    crew_positions: dict[str, str] = field(default_factory=dict)  # crew_id -> gate

    def add_pairing(self, pairing: CrewPairing) -> None:
        """Add a pairing to the rotation."""
        self.pairings.append(pairing)
        # Initialize crew positions
        for crew_id in pairing.crew_ids:
            if crew_id not in self.crew_positions:
                self.crew_positions[crew_id] = pairing.gates[0] if pairing.gates else ""

    def get_pairing_for_flight(self, flight_id: str) -> Optional[CrewPairing]:
        """Get the pairing assigned to a flight."""
        for pairing in self.pairings:
            if flight_id in pairing.flight_ids:
                return pairing
        return None


# =============================================================================
# Turnaround with Crew Integration
# =============================================================================


class TurnaroundActivity(Enum):
    """Activities during aircraft turnaround."""

    ARRIVAL = auto()      # Block-in, jetway connect
    DEPLANING = auto()    # Passengers deplaning
    CLEANING = auto()     # Cabin cleaning
    CATERING = auto()     # Catering service
    FUELING = auto()      # Fuel service
    CARGO = auto()        # Baggage/cargo handling
    CREW_CHANGE = auto()  # Crew swap (if applicable)
    BOARDING = auto()     # Passenger boarding
    DEPARTURE = auto()    # Door close, pushback


@dataclass
class TurnaroundWithCrew:
    """
    Turnaround operation with crew tracking.

    Extends basic turnaround to include:
    - Inbound and outbound crew tracking
    - Crew transfer time blocking boarding
    - Part 117 considerations for rest requirements
    """

    turnaround_id: str = field(default_factory=lambda: str(uuid4()))
    gate: str = ""
    registration: str = ""  # Aircraft tail number
    inbound_flight: str = ""
    outbound_flight: str = ""

    # Crew assignment
    inbound_crew_ids: list[str] = field(default_factory=list)
    outbound_crew_ids: list[str] = field(default_factory=list)

    # Crew transfer (if different crews)
    crew_transfer: Optional[CrewTransfer] = None

    # Timing
    arrival_time: Optional[datetime] = None
    scheduled_departure: Optional[datetime] = None
    estimated_departure: Optional[datetime] = None
    block_in_time: Optional[datetime] = None
    block_out_time: Optional[datetime] = None

    # Activity tracking
    current_activity: TurnaroundActivity = TurnaroundActivity.ARRIVAL
    activity_progress: float = 0.0  # 0.0 to 1.0
    activity_remaining_minutes: int = 0

    # Status flags
    crew_arrived: bool = False
    boarding_blocked: bool = True
    is_complete: bool = False
    delay_minutes: int = 0

    @property
    def outbound_crew_different(self) -> bool:
        """Check if outbound crew is different from inbound."""
        if not self.inbound_crew_ids or not self.outbound_crew_ids:
            return False
        return set(self.inbound_crew_ids) != set(self.outbound_crew_ids)

    @property
    def can_begin_boarding(self) -> bool:
        """
        Check if boarding can begin.

        Boarding is blocked until:
        - Prior activities complete
        - Outbound crew has arrived (if different from inbound)
        """
        # Must have completed cleaning/servicing
        if self.current_activity in (
            TurnaroundActivity.ARRIVAL,
            TurnaroundActivity.DEPLANING,
            TurnaroundActivity.CLEANING,
        ):
            return False

        # If same crew, no transfer needed
        if not self.outbound_crew_different:
            return True

        # If different crew, they must have arrived
        return self.crew_arrived

    @property
    def minimum_connection_minutes(self) -> int:
        """Calculate minimum connection time for this turnaround."""
        base_time = 45  # Standard domestic turnaround

        # Add crew transfer time if applicable
        if self.crew_transfer:
            base_time += self.crew_transfer.transfer_minutes

        return base_time

    def update(self, current_time: datetime, elapsed_minutes: int) -> None:
        """
        Update turnaround progress.

        Args:
            current_time: Current simulation time
            elapsed_minutes: Minutes elapsed since last update
        """
        if self.is_complete:
            return

        # Update activity progress
        self.activity_remaining_minutes = max(
            0, self.activity_remaining_minutes - elapsed_minutes
        )

        if self.activity_remaining_minutes == 0:
            self._advance_activity(current_time)

        # Check crew transfer completion
        if self.crew_transfer and not self.crew_arrived:
            if self.crew_transfer.transfer_end:
                if current_time >= self.crew_transfer.transfer_end:
                    self.crew_arrived = True
                    self.boarding_blocked = False
                    logger.info(
                        f"Crew arrived for {self.outbound_flight} at {self.gate}"
                    )

    def _advance_activity(self, current_time: datetime) -> None:
        """Advance to the next turnaround activity."""
        activity_sequence = [
            (TurnaroundActivity.ARRIVAL, 5),
            (TurnaroundActivity.DEPLANING, 10),
            (TurnaroundActivity.CLEANING, 8),
            (TurnaroundActivity.CATERING, 10),
            (TurnaroundActivity.FUELING, 12),
            (TurnaroundActivity.CARGO, 15),
        ]

        if self.outbound_crew_different:
            activity_sequence.append((TurnaroundActivity.CREW_CHANGE, 5))

        activity_sequence.extend([
            (TurnaroundActivity.BOARDING, 20),
            (TurnaroundActivity.DEPARTURE, 5),
        ])

        # Find current position and advance
        for i, (activity, duration) in enumerate(activity_sequence):
            if activity == self.current_activity:
                if i + 1 < len(activity_sequence):
                    next_activity, next_duration = activity_sequence[i + 1]

                    # Check if boarding and crew hasn't arrived
                    if next_activity == TurnaroundActivity.BOARDING:
                        if not self.can_begin_boarding:
                            self.boarding_blocked = True
                            # Wait for crew
                            return

                    self.current_activity = next_activity
                    self.activity_remaining_minutes = next_duration
                    self.activity_progress = 0.0
                    logger.debug(
                        f"{self.gate}: Advanced to {next_activity.name} "
                        f"({next_duration} min)"
                    )
                else:
                    self.is_complete = True
                    self.block_out_time = current_time
                    logger.info(f"{self.registration} pushed back from {self.gate}")
                break


# =============================================================================
# Demo Turnaround Manager
# =============================================================================


class DemoTurnaroundManager:
    """
    Manages turnarounds for the demo simulation.

    Creates realistic aircraft rotations with crew assignments
    and tracks turnaround progress throughout the demo.
    Includes progressive taxi instructions per FAA 7110.65 3-7-2.
    """

    def __init__(
        self,
        start_time: datetime,
        crew_rotation: Optional[CrewRotation] = None,
    ):
        """
        Initialize the turnaround manager.

        Args:
            start_time: Demo start time
            crew_rotation: Optional crew rotation (generated if not provided)
        """
        self.start_time = start_time
        self.crew_rotation = crew_rotation or CrewRotation()
        self.turnarounds: dict[str, TurnaroundWithCrew] = {}  # By gate
        self.completed_turnarounds: list[TurnaroundWithCrew] = []

        # Progressive taxi tracking (FAA 7110.65 3-7-2)
        self.progressive_taxi_states: dict[str, ProgressiveTaxiState] = {}

        # Metrics
        self._turnarounds_started = 0
        self._turnarounds_completed = 0
        self._total_delay_minutes = 0
        self._progressive_taxi_count = 0

    def create_demo_turnarounds(self, aircraft_list: list) -> None:
        """
        Create turnarounds for demo aircraft based on their phases.

        Args:
            aircraft_list: List of Aircraft objects
        """
        # Map aircraft to gates based on phase
        gates = ["B20", "B22", "B24", "B26", "B28", "B30", "B32", "B34"]
        gate_idx = 0

        for aircraft in aircraft_list:
            # Only create turnarounds for parked/arriving aircraft
            if hasattr(aircraft, 'phase'):
                phase_name = aircraft.phase.name if hasattr(aircraft.phase, 'name') else str(aircraft.phase)

                if phase_name in ("TAXI_IN", "PARKED", "PREFLIGHT", "PUSHBACK"):
                    gate = gates[gate_idx % len(gates)]
                    self.create_turnaround(
                        gate=gate,
                        registration=aircraft.registration if hasattr(aircraft, 'registration') else aircraft.callsign,
                        inbound_flight=f"{aircraft.callsign}_IN",
                        outbound_flight=aircraft.callsign,
                    )
                    gate_idx += 1

    def create_turnaround(
        self,
        gate: str,
        registration: str,
        inbound_flight: str,
        outbound_flight: str,
        inbound_crew: Optional[list[str]] = None,
        outbound_crew: Optional[list[str]] = None,
    ) -> TurnaroundWithCrew:
        """
        Create a new turnaround operation.

        Args:
            gate: Gate assignment
            registration: Aircraft registration
            inbound_flight: Inbound flight ID
            outbound_flight: Outbound flight ID
            inbound_crew: Inbound crew IDs (optional)
            outbound_crew: Outbound crew IDs (optional)

        Returns:
            New TurnaroundWithCrew instance
        """
        # Generate crew if not provided
        if not inbound_crew:
            inbound_crew = [f"crew_{self._turnarounds_started * 2:02d}",
                          f"crew_{self._turnarounds_started * 2 + 1:02d}"]
        if not outbound_crew:
            # 50% chance of crew change in demo
            if self._turnarounds_started % 2 == 0:
                outbound_crew = inbound_crew.copy()
            else:
                base = (self._turnarounds_started + 4) * 2
                outbound_crew = [f"crew_{base:02d}", f"crew_{base + 1:02d}"]

        # Create crew transfer if different crews
        crew_transfer = None
        if set(inbound_crew) != set(outbound_crew):
            # Get previous gate for outbound crew (simplified)
            from_gate = gates_for_crew.get(outbound_crew[0], gate) if 'gates_for_crew' in dir() else gate
            transfer_time = calculate_crew_transfer_time(from_gate, gate)

            crew_transfer = CrewTransfer(
                crew_ids=outbound_crew,
                from_gate=from_gate,
                to_gate=gate,
                from_flight="PREVIOUS",
                to_flight=outbound_flight,
                transfer_minutes=transfer_time,
                transfer_start=self.start_time,
                transfer_end=self.start_time + timedelta(minutes=transfer_time),
            )

        turnaround = TurnaroundWithCrew(
            gate=gate,
            registration=registration,
            inbound_flight=inbound_flight,
            outbound_flight=outbound_flight,
            inbound_crew_ids=inbound_crew,
            outbound_crew_ids=outbound_crew,
            crew_transfer=crew_transfer,
            arrival_time=self.start_time,
            crew_arrived=not bool(crew_transfer),
            boarding_blocked=bool(crew_transfer),
        )

        # Start with appropriate activity
        turnaround.activity_remaining_minutes = 10  # Deplaning time

        self.turnarounds[gate] = turnaround
        self._turnarounds_started += 1

        logger.info(
            f"Created turnaround at {gate}: {registration} "
            f"({inbound_flight} -> {outbound_flight})"
        )

        return turnaround

    def update(self, current_time: datetime, elapsed_minutes: int) -> list[str]:
        """
        Update all turnarounds.

        Args:
            current_time: Current simulation time
            elapsed_minutes: Minutes elapsed since last update

        Returns:
            List of completed turnaround gates
        """
        completed_gates = []

        for gate, turnaround in list(self.turnarounds.items()):
            turnaround.update(current_time, elapsed_minutes)

            if turnaround.is_complete:
                completed_gates.append(gate)
                self.completed_turnarounds.append(turnaround)
                del self.turnarounds[gate]
                self._turnarounds_completed += 1

        return completed_gates

    def get_active_operations(self) -> list[dict[str, Any]]:
        """Get summary of active turnaround operations."""
        return [
            {
                "gate": t.gate,
                "registration": t.registration,
                "activity": t.current_activity.name,
                "remaining_min": t.activity_remaining_minutes,
                "crew_arrived": t.crew_arrived,
                "boarding_blocked": t.boarding_blocked,
            }
            for t in self.turnarounds.values()
        ]

    def get_metrics(self) -> dict[str, Any]:
        """Get turnaround metrics."""
        avg_delay = (
            self._total_delay_minutes / self._turnarounds_completed
            if self._turnarounds_completed > 0
            else 0
        )

        return {
            "active": len(self.turnarounds),
            "started": self._turnarounds_started,
            "completed": self._turnarounds_completed,
            "average_delay_min": avg_delay,
            "progressive_taxi_count": self._progressive_taxi_count,
            "active_progressive_taxi": len(self.progressive_taxi_states),
        }

    # =========================================================================
    # PROGRESSIVE TAXI (FAA 7110.65 3-7-2)
    # =========================================================================

    def start_progressive_taxi(
        self,
        callsign: str,
        gate: str,
        runway: str,
    ) -> ProgressiveTaxiState:
        """
        Start progressive taxi instructions for an aircraft per FAA 7110.65 3-7-2.

        Progressive taxi is used when:
        - Pilot is unfamiliar with airport
        - Complex taxi route
        - Low visibility operations
        - Controller request

        Args:
            callsign: Aircraft callsign
            gate: Departure gate
            runway: Departure runway

        Returns:
            ProgressiveTaxiState for tracking progress
        """
        route = get_taxi_route(gate, runway)

        state = ProgressiveTaxiState(
            callsign=callsign,
            route=route,
            current_step=0,
        )

        # Generate initial clearance
        initial_clearance = state.get_full_clearance()
        state.instructions_issued.append(initial_clearance)

        self.progressive_taxi_states[callsign] = state
        self._progressive_taxi_count += 1

        logger.info(
            f"Progressive taxi started: {callsign} from {gate} to runway {runway}"
        )

        return state

    def advance_progressive_taxi(self, callsign: str) -> Optional[str]:
        """
        Advance progressive taxi to next instruction.

        Call this when aircraft reaches a taxi waypoint.

        Args:
            callsign: Aircraft callsign

        Returns:
            Next instruction or None if complete
        """
        state = self.progressive_taxi_states.get(callsign)
        if not state:
            return None

        instruction = state.advance()

        if state.is_complete:
            del self.progressive_taxi_states[callsign]
            logger.info(f"Progressive taxi complete: {callsign}")

        return instruction

    def get_progressive_taxi_state(
        self,
        callsign: str,
    ) -> Optional[ProgressiveTaxiState]:
        """Get progressive taxi state for an aircraft."""
        return self.progressive_taxi_states.get(callsign)

    def is_on_progressive_taxi(self, callsign: str) -> bool:
        """Check if aircraft is currently on progressive taxi."""
        return callsign in self.progressive_taxi_states


# =============================================================================
# Factory Functions
# =============================================================================


def create_demo_crew_rotation(
    include_all_airports: bool = True,
    area: str = "N90",
) -> CrewRotation:
    """
    Create a demo crew rotation for specified area airports.

    Args:
        include_all_airports: Include all airports in the area
        area: Area to generate rotations for ("N90", "PHL", "MIDWEST", "ALL")

    Returns:
        CrewRotation with generated pairings
    """
    rotation = CrewRotation()

    # JFK pairings (Delta, JetBlue)
    jfk_gates = ["JFK-B24", "JFK-B28", "JFK-B32", "JFK-B20"]
    jfk_airlines = ["DAL", "JBU", "AAL", "DAL"]
    for i in range(4):
        pairing = CrewPairing(
            crew_ids=[f"jfk_crew_{i * 2:02d}", f"jfk_crew_{i * 2 + 1:02d}"],
            crew_names=[f"JFK_Captain_{i + 1}", f"JFK_FO_{i + 1}"],
            flight_ids=[
                f"{jfk_airlines[i]}{100 + i * 10}",
                f"{jfk_airlines[i]}{100 + i * 10 + 1}",
            ],
            gates=[jfk_gates[i], jfk_gates[(i + 1) % len(jfk_gates)]],
            base="JFK",
        )
        rotation.add_pairing(pairing)

    if include_all_airports:
        # EWR pairings (United hub)
        ewr_gates = ["EWR-C71", "EWR-C85", "EWR-C93"]
        for i in range(3):
            pairing = CrewPairing(
                crew_ids=[f"ewr_crew_{i * 2:02d}", f"ewr_crew_{i * 2 + 1:02d}"],
                crew_names=[f"EWR_Captain_{i + 1}", f"EWR_FO_{i + 1}"],
                flight_ids=[f"UAL{200 + i * 10}", f"UAL{200 + i * 10 + 1}"],
                gates=[ewr_gates[i], ewr_gates[(i + 1) % len(ewr_gates)]],
                base="EWR",
            )
            rotation.add_pairing(pairing)

        # LGA pairings (Delta, American)
        lga_gates = ["LGA-B12", "LGA-B18", "LGA-C22"]
        lga_airlines = ["DAL", "AAL", "SWA"]
        for i in range(3):
            pairing = CrewPairing(
                crew_ids=[f"lga_crew_{i * 2:02d}", f"lga_crew_{i * 2 + 1:02d}"],
                crew_names=[f"LGA_Captain_{i + 1}", f"LGA_FO_{i + 1}"],
                flight_ids=[
                    f"{lga_airlines[i]}{300 + i * 10}",
                    f"{lga_airlines[i]}{300 + i * 10 + 1}",
                ],
                gates=[lga_gates[i], lga_gates[(i + 1) % len(lga_gates)]],
                base="LGA",
            )
            rotation.add_pairing(pairing)

        # TEB GA/Executive pairings
        teb_gates = ["TEB-FBO1", "TEB-FBO2"]
        teb_callsigns = ["N550GV", "LXJ100"]
        for i in range(2):
            pairing = CrewPairing(
                crew_ids=[f"teb_crew_{i * 2:02d}", f"teb_crew_{i * 2 + 1:02d}"],
                crew_names=[f"TEB_Captain_{i + 1}", f"TEB_FO_{i + 1}"],
                flight_ids=[teb_callsigns[i], f"{teb_callsigns[i]}_RET"],
                gates=[teb_gates[i], teb_gates[i]],
                base="TEB",
            )
            rotation.add_pairing(pairing)

        # HPN Corporate/Regional pairings
        hpn_gates = ["HPN-SIG-1", "HPN-SIG-3", "HPN-T-2"]
        hpn_callsigns = ["N900EJ", "N700GV", "JBU700"]
        for i in range(3):
            pairing = CrewPairing(
                crew_ids=[f"hpn_crew_{i * 2:02d}", f"hpn_crew_{i * 2 + 1:02d}"],
                crew_names=[f"HPN_Captain_{i + 1}", f"HPN_FO_{i + 1}"],
                flight_ids=[hpn_callsigns[i], f"{hpn_callsigns[i]}_RET"],
                gates=[hpn_gates[i], hpn_gates[i]],
                base="HPN",
            )
            rotation.add_pairing(pairing)

        # FRG GA/Training pairings
        frg_gates = ["FRG-SHL-1", "FRG-ATL-2", "FRG-TRN-5"]
        frg_callsigns = ["N172SP", "N28PA", "N560XL"]
        for i in range(3):
            pairing = CrewPairing(
                crew_ids=[f"frg_crew_{i * 2:02d}", f"frg_crew_{i * 2 + 1:02d}"],
                crew_names=[f"FRG_Captain_{i + 1}", f"FRG_FO_{i + 1}"],
                flight_ids=[frg_callsigns[i], f"{frg_callsigns[i]}_RET"],
                gates=[frg_gates[i], frg_gates[i]],
                base="FRG",
            )
            rotation.add_pairing(pairing)

        # CDW Small GA pairings
        cdw_gates = ["CDW-ECA-1", "CDW-ABA-2"]
        cdw_callsigns = ["N182RG", "N90KT"]
        for i in range(2):
            pairing = CrewPairing(
                crew_ids=[f"cdw_crew_{i * 2:02d}", f"cdw_crew_{i * 2 + 1:02d}"],
                crew_names=[f"CDW_Captain_{i + 1}", f"CDW_FO_{i + 1}"],
                flight_ids=[cdw_callsigns[i], f"{cdw_callsigns[i]}_RET"],
                gates=[cdw_gates[i], cdw_gates[i]],
                base="CDW",
            )
            rotation.add_pairing(pairing)

    # PHL TRACON airports
    if area in ("PHL", "NORTHEAST", "ALL") and include_all_airports:
        # PHL pairings (American hub)
        phl_gates = ["PHL-A14", "PHL-A18", "PHL-B8", "PHL-B12", "PHL-C22"]
        phl_airlines = ["AAL", "AAL", "ENY", "AAL", "FFT"]
        for i in range(5):
            pairing = CrewPairing(
                crew_ids=[f"phl_crew_{i * 2:02d}", f"phl_crew_{i * 2 + 1:02d}"],
                crew_names=[f"PHL_Captain_{i + 1}", f"PHL_FO_{i + 1}"],
                flight_ids=[
                    f"{phl_airlines[i]}{500 + i * 10}",
                    f"{phl_airlines[i]}{500 + i * 10 + 1}",
                ],
                gates=[phl_gates[i], phl_gates[(i + 1) % len(phl_gates)]],
                base="PHL",
            )
            rotation.add_pairing(pairing)

        # TTN (Trenton-Mercer) pairings
        ttn_gates = ["TTN-1", "TTN-2"]
        for i in range(2):
            pairing = CrewPairing(
                crew_ids=[f"ttn_crew_{i * 2:02d}", f"ttn_crew_{i * 2 + 1:02d}"],
                crew_names=[f"TTN_Captain_{i + 1}", f"TTN_FO_{i + 1}"],
                flight_ids=[f"FFT{600 + i * 10}", f"FFT{600 + i * 10 + 1}"],
                gates=[ttn_gates[i], ttn_gates[(i + 1) % len(ttn_gates)]],
                base="TTN",
            )
            rotation.add_pairing(pairing)

    # Midwest / Great Lakes airports
    if area in ("MIDWEST", "ALL") and include_all_airports:
        # DTW pairings (Delta hub)
        dtw_gates = ["DTW-A32", "DTW-A40", "DTW-B8", "DTW-B14"]
        dtw_airlines = ["DAL", "DAL", "NKS", "DAL"]
        for i in range(4):
            pairing = CrewPairing(
                crew_ids=[f"dtw_crew_{i * 2:02d}", f"dtw_crew_{i * 2 + 1:02d}"],
                crew_names=[f"DTW_Captain_{i + 1}", f"DTW_FO_{i + 1}"],
                flight_ids=[
                    f"{dtw_airlines[i]}{700 + i * 10}",
                    f"{dtw_airlines[i]}{700 + i * 10 + 1}",
                ],
                gates=[dtw_gates[i], dtw_gates[(i + 1) % len(dtw_gates)]],
                base="DTW",
            )
            rotation.add_pairing(pairing)

        # CLE pairings (United legacy hub)
        cle_gates = ["CLE-C4", "CLE-C8", "CLE-D2"]
        cle_airlines = ["UAL", "FFT", "SWA"]
        for i in range(3):
            pairing = CrewPairing(
                crew_ids=[f"cle_crew_{i * 2:02d}", f"cle_crew_{i * 2 + 1:02d}"],
                crew_names=[f"CLE_Captain_{i + 1}", f"CLE_FO_{i + 1}"],
                flight_ids=[
                    f"{cle_airlines[i]}{800 + i * 10}",
                    f"{cle_airlines[i]}{800 + i * 10 + 1}",
                ],
                gates=[cle_gates[i], cle_gates[(i + 1) % len(cle_gates)]],
                base="CLE",
            )
            rotation.add_pairing(pairing)

        # PIT pairings (Southwest focus)
        pit_gates = ["PIT-A7", "PIT-B3", "PIT-C2"]
        pit_airlines = ["SWA", "AAL", "DAL"]
        for i in range(3):
            pairing = CrewPairing(
                crew_ids=[f"pit_crew_{i * 2:02d}", f"pit_crew_{i * 2 + 1:02d}"],
                crew_names=[f"PIT_Captain_{i + 1}", f"PIT_FO_{i + 1}"],
                flight_ids=[
                    f"{pit_airlines[i]}{900 + i * 10}",
                    f"{pit_airlines[i]}{900 + i * 10 + 1}",
                ],
                gates=[pit_gates[i], pit_gates[(i + 1) % len(pit_gates)]],
                base="PIT",
            )
            rotation.add_pairing(pairing)

        # IND pairings (Delta/Southwest focus)
        ind_gates = ["IND-A4", "IND-B6"]
        ind_airlines = ["DAL", "SWA"]
        for i in range(2):
            pairing = CrewPairing(
                crew_ids=[f"ind_crew_{i * 2:02d}", f"ind_crew_{i * 2 + 1:02d}"],
                crew_names=[f"IND_Captain_{i + 1}", f"IND_FO_{i + 1}"],
                flight_ids=[
                    f"{ind_airlines[i]}{1000 + i * 10}",
                    f"{ind_airlines[i]}{1000 + i * 10 + 1}",
                ],
                gates=[ind_gates[i], ind_gates[(i + 1) % len(ind_gates)]],
                base="IND",
            )
            rotation.add_pairing(pairing)

        # CMH pairings
        cmh_gates = ["CMH-A2", "CMH-B4"]
        cmh_airlines = ["SWA", "AAL"]
        for i in range(2):
            pairing = CrewPairing(
                crew_ids=[f"cmh_crew_{i * 2:02d}", f"cmh_crew_{i * 2 + 1:02d}"],
                crew_names=[f"CMH_Captain_{i + 1}", f"CMH_FO_{i + 1}"],
                flight_ids=[
                    f"{cmh_airlines[i]}{1100 + i * 10}",
                    f"{cmh_airlines[i]}{1100 + i * 10 + 1}",
                ],
                gates=[cmh_gates[i], cmh_gates[(i + 1) % len(cmh_gates)]],
                base="CMH",
            )
            rotation.add_pairing(pairing)

        # BUF pairings (JetBlue focus)
        buf_gates = ["BUF-10", "BUF-14"]
        buf_airlines = ["JBU", "SWA"]
        for i in range(2):
            pairing = CrewPairing(
                crew_ids=[f"buf_crew_{i * 2:02d}", f"buf_crew_{i * 2 + 1:02d}"],
                crew_names=[f"BUF_Captain_{i + 1}", f"BUF_FO_{i + 1}"],
                flight_ids=[
                    f"{buf_airlines[i]}{1200 + i * 10}",
                    f"{buf_airlines[i]}{1200 + i * 10 + 1}",
                ],
                gates=[buf_gates[i], buf_gates[(i + 1) % len(buf_gates)]],
                base="BUF",
            )
            rotation.add_pairing(pairing)

        # CVG pairings (Delta legacy, Allegiant focus)
        cvg_gates = ["CVG-A3", "CVG-B5"]
        cvg_airlines = ["DAL", "AAY"]
        for i in range(2):
            pairing = CrewPairing(
                crew_ids=[f"cvg_crew_{i * 2:02d}", f"cvg_crew_{i * 2 + 1:02d}"],
                crew_names=[f"CVG_Captain_{i + 1}", f"CVG_FO_{i + 1}"],
                flight_ids=[
                    f"{cvg_airlines[i]}{1300 + i * 10}",
                    f"{cvg_airlines[i]}{1300 + i * 10 + 1}",
                ],
                gates=[cvg_gates[i], cvg_gates[(i + 1) % len(cvg_gates)]],
                base="CVG",
            )
            rotation.add_pairing(pairing)

    return rotation


def create_demo_turnaround_manager(
    start_time: datetime,
    include_all_airports: bool = True,
    area: str = "N90",
) -> DemoTurnaroundManager:
    """
    Create a demo turnaround manager with sample turnarounds for specified area.

    Args:
        start_time: Demo start time
        include_all_airports: Include all airports in the area
        area: Area to generate turnarounds for ("N90", "PHL", "MIDWEST", "ALL")

    Returns:
        Configured DemoTurnaroundManager
    """
    crew_rotation = create_demo_crew_rotation(
        include_all_airports=include_all_airports, area=area
    )
    manager = DemoTurnaroundManager(start_time, crew_rotation)

    # JFK turnarounds
    jfk_ops = [
        ("JFK-B24", "N123AA", "AAL123"),
        ("JFK-B28", "N456UA", "UAL456"),
        ("JFK-B32", "N789DL", "DAL789"),
    ]
    for gate, registration, callsign in jfk_ops:
        manager.create_turnaround(
            gate=gate,
            registration=registration,
            inbound_flight=f"{callsign}_IN",
            outbound_flight=callsign,
        )

    if include_all_airports:
        # EWR turnarounds (United hub)
        ewr_ops = [
            ("EWR-C71", "N301UA", "UAL301"),
            ("EWR-C85", "N892UP", "UPS892"),
        ]
        for gate, registration, callsign in ewr_ops:
            manager.create_turnaround(
                gate=gate,
                registration=registration,
                inbound_flight=f"{callsign}_IN",
                outbound_flight=callsign,
            )

        # LGA turnarounds (Delta, American, Southwest)
        lga_ops = [
            ("LGA-B12", "N234JB", "JBU234"),
            ("LGA-B18", "N415WN", "SWA415"),
        ]
        for gate, registration, callsign in lga_ops:
            manager.create_turnaround(
                gate=gate,
                registration=registration,
                inbound_flight=f"{callsign}_IN",
                outbound_flight=callsign,
            )

        # TEB GA/Executive turnarounds
        teb_ops = [
            ("TEB-FBO1", "N550GV", "N550GV"),  # Gulfstream G550
            ("TEB-FBO2", "N100FX", "LXJ100"),  # Flexjet Legacy
        ]
        for gate, registration, callsign in teb_ops:
            manager.create_turnaround(
                gate=gate,
                registration=registration,
                inbound_flight=f"{callsign}_IN",
                outbound_flight=callsign,
            )

        # HPN Corporate/Regional turnarounds
        hpn_ops = [
            ("HPN-SIG-1", "N900EJ", "N900EJ"),   # Embraer Legacy 600
            ("HPN-SIG-3", "N700GV", "N700GV"),   # Gulfstream G700
            ("HPN-T-2", "N615JB", "JBU615"),     # JetBlue E190
        ]
        for gate, registration, callsign in hpn_ops:
            manager.create_turnaround(
                gate=gate,
                registration=registration,
                inbound_flight=f"{callsign}_IN",
                outbound_flight=callsign,
            )

        # FRG GA/Training turnarounds
        frg_ops = [
            ("FRG-SHL-1", "N560XL", "N560XL"),   # Citation Excel
            ("FRG-ATL-2", "N350PC", "N350PC"),   # Pilatus PC-12
            ("FRG-TRN-5", "N172SP", "N172SP"),   # Cessna 172 (training)
        ]
        for gate, registration, callsign in frg_ops:
            manager.create_turnaround(
                gate=gate,
                registration=registration,
                inbound_flight=f"{callsign}_IN",
                outbound_flight=callsign,
            )

        # CDW Small GA turnarounds
        cdw_ops = [
            ("CDW-ECA-1", "N182RG", "N182RG"),   # Cessna 182RG
            ("CDW-ABA-2", "N90KT", "N90KT"),     # Beech Bonanza
        ]
        for gate, registration, callsign in cdw_ops:
            manager.create_turnaround(
                gate=gate,
                registration=registration,
                inbound_flight=f"{callsign}_IN",
                outbound_flight=callsign,
            )

    # PHL TRACON turnarounds
    if area in ("PHL", "NORTHEAST", "ALL") and include_all_airports:
        # PHL turnarounds (American hub)
        phl_ops = [
            ("PHL-A14", "N501AA", "AAL501"),     # American A321
            ("PHL-A18", "N512AA", "AAL512"),     # American A321
            ("PHL-B8", "N345EN", "ENY345"),      # Envoy E175
            ("PHL-B12", "N523AA", "AAL523"),     # American A320
            ("PHL-C22", "N901FR", "FFT901"),     # Frontier A320
        ]
        for gate, registration, callsign in phl_ops:
            manager.create_turnaround(
                gate=gate,
                registration=registration,
                inbound_flight=f"{callsign}_IN",
                outbound_flight=callsign,
            )

        # TTN (Trenton-Mercer) turnarounds
        ttn_ops = [
            ("TTN-1", "N611FR", "FFT611"),       # Frontier A320
            ("TTN-2", "N622FR", "FFT622"),       # Frontier A320
        ]
        for gate, registration, callsign in ttn_ops:
            manager.create_turnaround(
                gate=gate,
                registration=registration,
                inbound_flight=f"{callsign}_IN",
                outbound_flight=callsign,
            )

    # Midwest / Great Lakes turnarounds
    if area in ("MIDWEST", "ALL") and include_all_airports:
        # DTW turnarounds (Delta hub)
        dtw_ops = [
            ("DTW-A32", "N701DL", "DAL701"),     # Delta A320
            ("DTW-A40", "N712DL", "DAL712"),     # Delta B739
            ("DTW-B8", "N801NK", "NKS801"),      # Spirit A320
            ("DTW-B14", "N723DL", "DAL723"),     # Delta A321
        ]
        for gate, registration, callsign in dtw_ops:
            manager.create_turnaround(
                gate=gate,
                registration=registration,
                inbound_flight=f"{callsign}_IN",
                outbound_flight=callsign,
            )

        # CLE turnarounds (United legacy hub)
        cle_ops = [
            ("CLE-C4", "N811UA", "UAL811"),      # United B738
            ("CLE-C8", "N822FR", "FFT822"),      # Frontier A320
            ("CLE-D2", "N833WN", "SWA833"),      # Southwest B738
        ]
        for gate, registration, callsign in cle_ops:
            manager.create_turnaround(
                gate=gate,
                registration=registration,
                inbound_flight=f"{callsign}_IN",
                outbound_flight=callsign,
            )

        # PIT turnarounds (Southwest focus)
        pit_ops = [
            ("PIT-A7", "N901WN", "SWA901"),      # Southwest B738
            ("PIT-B3", "N912AA", "AAL912"),      # American A321
            ("PIT-C2", "N923DL", "DAL923"),      # Delta B738
        ]
        for gate, registration, callsign in pit_ops:
            manager.create_turnaround(
                gate=gate,
                registration=registration,
                inbound_flight=f"{callsign}_IN",
                outbound_flight=callsign,
            )

        # IND turnarounds (Delta/Southwest)
        ind_ops = [
            ("IND-A4", "N1001DL", "DAL1001"),    # Delta B738
            ("IND-B6", "N1012WN", "SWA1012"),    # Southwest B737
        ]
        for gate, registration, callsign in ind_ops:
            manager.create_turnaround(
                gate=gate,
                registration=registration,
                inbound_flight=f"{callsign}_IN",
                outbound_flight=callsign,
            )

        # CMH turnarounds
        cmh_ops = [
            ("CMH-A2", "N1101WN", "SWA1101"),    # Southwest B738
            ("CMH-B4", "N1112AA", "AAL1112"),    # American E175
        ]
        for gate, registration, callsign in cmh_ops:
            manager.create_turnaround(
                gate=gate,
                registration=registration,
                inbound_flight=f"{callsign}_IN",
                outbound_flight=callsign,
            )

        # BUF turnarounds (JetBlue focus)
        buf_ops = [
            ("BUF-10", "N1201JB", "JBU1201"),    # JetBlue A320
            ("BUF-14", "N1212WN", "SWA1212"),    # Southwest B737
        ]
        for gate, registration, callsign in buf_ops:
            manager.create_turnaround(
                gate=gate,
                registration=registration,
                inbound_flight=f"{callsign}_IN",
                outbound_flight=callsign,
            )

        # CVG turnarounds (Delta legacy, Allegiant focus)
        cvg_ops = [
            ("CVG-A3", "N1301DL", "DAL1301"),    # Delta CRJ9
            ("CVG-B5", "N1312G4", "AAY1312"),    # Allegiant A320
        ]
        for gate, registration, callsign in cvg_ops:
            manager.create_turnaround(
                gate=gate,
                registration=registration,
                inbound_flight=f"{callsign}_IN",
                outbound_flight=callsign,
            )

    return manager
