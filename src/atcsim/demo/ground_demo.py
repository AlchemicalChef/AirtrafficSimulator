"""
Demo Ground Operations with Crew Integration.

Provides realistic turnaround operations linked to crew scheduling,
including crew transfer time between aircraft and rotation tracking.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum, auto
from typing import Optional, Any
from uuid import uuid4

logger = logging.getLogger(__name__)


# =============================================================================
# Crew Transfer Time Constants
# =============================================================================

# Transfer time in minutes based on gate proximity
SAME_GATE_TRANSFER_MIN = 5       # Crew stays at same gate (same aircraft)
ADJACENT_GATE_TRANSFER_MIN = 10  # Adjacent gates in same terminal
SAME_TERMINAL_TRANSFER_MIN = 15  # Different gates, same terminal
INTER_TERMINAL_TRANSFER_MIN = 30 # Different terminals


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

        # Metrics
        self._turnarounds_started = 0
        self._turnarounds_completed = 0
        self._total_delay_minutes = 0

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
        }


# =============================================================================
# Factory Functions
# =============================================================================


def create_demo_crew_rotation(
    num_pairings: int = 6,
    base: str = "JFK",
) -> CrewRotation:
    """
    Create a demo crew rotation.

    Args:
        num_pairings: Number of crew pairings to create
        base: Home base code

    Returns:
        CrewRotation with generated pairings
    """
    rotation = CrewRotation()

    gates = ["B20", "B22", "B24", "B26", "B28", "B30", "B32", "B34"]
    airlines = ["AAL", "UAL", "DAL", "JBU", "SWA", "FFT"]

    for i in range(num_pairings):
        crew_base = i * 2
        pairing = CrewPairing(
            crew_ids=[f"crew_{crew_base:02d}", f"crew_{crew_base + 1:02d}"],
            crew_names=[f"Captain_{i + 1}", f"FO_{i + 1}"],
            flight_ids=[
                f"{airlines[i % len(airlines)]}{100 + i * 10}",
                f"{airlines[i % len(airlines)]}{100 + i * 10 + 1}",
            ],
            gates=[
                gates[i % len(gates)],
                gates[(i + 1) % len(gates)],
            ],
            base=base,
        )
        rotation.add_pairing(pairing)

    return rotation


def create_demo_turnaround_manager(
    start_time: datetime,
    num_turnarounds: int = 4,
) -> DemoTurnaroundManager:
    """
    Create a demo turnaround manager with sample turnarounds.

    Args:
        start_time: Demo start time
        num_turnarounds: Number of initial turnarounds

    Returns:
        Configured DemoTurnaroundManager
    """
    crew_rotation = create_demo_crew_rotation()
    manager = DemoTurnaroundManager(start_time, crew_rotation)

    # Create initial turnarounds
    gates = ["B24", "B28", "B32", "B20"]
    registrations = ["N123AA", "N456UA", "N789DL", "N415JB"]
    callsigns = ["AAL123", "UAL456", "DAL789", "JBU415"]

    for i in range(min(num_turnarounds, len(gates))):
        manager.create_turnaround(
            gate=gates[i],
            registration=registrations[i],
            inbound_flight=f"{callsigns[i]}_IN",
            outbound_flight=callsigns[i],
        )

    return manager
