"""
Dynamic Emergency Manager for ATC Simulator.

Generates and manages emergency situations during simulation,
including random emergency events, state tracking, and realistic
progression of emergency scenarios.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum, auto
from typing import TYPE_CHECKING, Optional, Callable

if TYPE_CHECKING:
    from atcsim.entities.aircraft import Aircraft
    from atcsim.core.engine import SimulationEngine


class EmergencyType(Enum):
    """Types of aircraft emergencies."""
    ENGINE_FAILURE = auto()      # Single or dual engine failure
    ENGINE_FIRE = auto()         # Engine fire
    FUEL_EMERGENCY = auto()      # Minimum/emergency fuel
    MEDICAL = auto()             # Passenger or crew medical emergency
    HYDRAULIC_FAILURE = auto()   # Hydraulic system failure
    BIRD_STRIKE = auto()         # Bird strike damage
    PRESSURIZATION = auto()      # Cabin pressurization failure
    SMOKE_IN_CABIN = auto()      # Smoke or fumes in cabin
    GEAR_MALFUNCTION = auto()    # Landing gear problem
    ELECTRICAL_FAILURE = auto()  # Electrical system failure


class EmergencySeverity(Enum):
    """Severity levels for emergencies."""
    PAN_PAN = 1      # Urgency - serious but not immediate danger
    MAYDAY = 2       # Distress - immediate danger
    MAYDAY_FUEL = 3  # Fuel emergency - critical


@dataclass
class EmergencyState:
    """Tracks the state of an active emergency."""
    callsign: str
    emergency_type: EmergencyType
    severity: EmergencySeverity
    declared_time: float  # Simulation time when declared

    # Dynamic state
    fuel_remaining_lbs: float = 5000.0
    fuel_burn_rate: float = 50.0  # lbs per sim second (accelerated)
    engines_operating: int = 2
    fire_contained: bool = True
    passenger_condition: str = "stable"

    # Progression tracking
    phase: int = 0  # Communication phase
    resolved: bool = False
    resolution_time: Optional[float] = None

    # Additional details
    souls_on_board: int = 155
    injuries: int = 0
    description: str = ""


@dataclass
class EmergencyManager:
    """
    Manages dynamic emergency situations during simulation.

    Features:
    - Random emergency generation based on probability
    - Emergency state tracking and progression
    - Realistic fuel burn and system degradation
    - Communication script generation
    """

    engine: Optional["SimulationEngine"] = None

    # Active emergencies by callsign
    emergencies: dict[str, EmergencyState] = field(default_factory=dict)

    # Configuration
    emergency_probability: float = 0.002  # Per aircraft per update cycle
    min_time_between_emergencies: float = 300.0  # 5 minutes sim time
    max_concurrent_emergencies: int = 3

    # Tracking
    last_emergency_time: float = 0.0
    total_emergencies_generated: int = 0

    # Callbacks
    on_emergency_declared: Optional[Callable[[str, EmergencyState], None]] = None
    on_emergency_update: Optional[Callable[[str, EmergencyState], None]] = None
    on_emergency_resolved: Optional[Callable[[str, EmergencyState], None]] = None

    # Random seed for reproducibility
    _rng: random.Random = field(default_factory=random.Random)

    def __post_init__(self):
        self._rng = random.Random()

    def set_seed(self, seed: int) -> None:
        """Set random seed for reproducibility."""
        self._rng.seed(seed)

    def update(self, sim_time: float, aircraft_list: list["Aircraft"]) -> list[EmergencyState]:
        """
        Update emergency states and potentially generate new emergencies.

        Args:
            sim_time: Current simulation time in seconds
            aircraft_list: List of all aircraft in simulation

        Returns:
            List of newly declared emergencies
        """
        new_emergencies = []

        # Update existing emergencies
        for callsign, state in list(self.emergencies.items()):
            if not state.resolved:
                self._update_emergency_state(state, sim_time, aircraft_list)

        # Check if we can generate new emergencies
        time_since_last = sim_time - self.last_emergency_time
        active_count = sum(1 for e in self.emergencies.values() if not e.resolved)

        if (time_since_last >= self.min_time_between_emergencies and
            active_count < self.max_concurrent_emergencies):

            # Try to generate emergency for eligible aircraft
            for aircraft in aircraft_list:
                if self._should_generate_emergency(aircraft, sim_time):
                    emergency = self._generate_emergency(aircraft, sim_time)
                    if emergency:
                        new_emergencies.append(emergency)
                        self.last_emergency_time = sim_time
                        break  # Only one new emergency per update

        return new_emergencies

    def _should_generate_emergency(self, aircraft: "Aircraft", sim_time: float) -> bool:
        """Determine if an emergency should be generated for this aircraft."""
        from atcsim.entities.aircraft import FlightPhase

        # Skip if already has emergency
        if aircraft.callsign in self.emergencies:
            return False

        # Skip if already squawking emergency
        if aircraft.squawk_code == "7700":
            return False

        # Only generate for airborne aircraft
        if aircraft.phase.is_on_ground:
            return False

        # Higher probability during climb/cruise (more realistic)
        phase_multiplier = 1.0
        if aircraft.phase in (FlightPhase.CLIMB, FlightPhase.CRUISE):
            phase_multiplier = 1.5
        elif aircraft.phase in (FlightPhase.APPROACH, FlightPhase.FINAL_APPROACH):
            phase_multiplier = 0.5  # Less likely during approach

        # Roll the dice
        return self._rng.random() < (self.emergency_probability * phase_multiplier)

    def _generate_emergency(self, aircraft: "Aircraft", sim_time: float) -> Optional[EmergencyState]:
        """Generate a new emergency for an aircraft."""
        # Choose emergency type based on weighted probabilities
        emergency_weights = {
            EmergencyType.MEDICAL: 35,           # Most common
            EmergencyType.ENGINE_FAILURE: 15,
            EmergencyType.HYDRAULIC_FAILURE: 12,
            EmergencyType.FUEL_EMERGENCY: 10,
            EmergencyType.BIRD_STRIKE: 8,
            EmergencyType.ELECTRICAL_FAILURE: 7,
            EmergencyType.PRESSURIZATION: 5,
            EmergencyType.SMOKE_IN_CABIN: 4,
            EmergencyType.ENGINE_FIRE: 3,
            EmergencyType.GEAR_MALFUNCTION: 1,
        }

        emergency_type = self._rng.choices(
            list(emergency_weights.keys()),
            weights=list(emergency_weights.values()),
            k=1
        )[0]

        # Determine severity
        severity = self._get_severity_for_type(emergency_type)

        # Create emergency state
        souls = self._rng.randint(85, 189)

        state = EmergencyState(
            callsign=aircraft.callsign,
            emergency_type=emergency_type,
            severity=severity,
            declared_time=sim_time,
            fuel_remaining_lbs=aircraft.state.fuel_remaining,
            fuel_burn_rate=self._get_fuel_burn_rate(emergency_type),
            engines_operating=1 if emergency_type == EmergencyType.ENGINE_FAILURE else 2,
            fire_contained=emergency_type != EmergencyType.ENGINE_FIRE,
            passenger_condition="critical" if emergency_type == EmergencyType.MEDICAL else "stable",
            souls_on_board=souls,
            injuries=self._rng.randint(0, 3) if emergency_type == EmergencyType.MEDICAL else 0,
            description=self._get_emergency_description(emergency_type),
        )

        # Set squawk to 7700
        aircraft.squawk_code = "7700"

        # Store emergency
        self.emergencies[aircraft.callsign] = state
        self.total_emergencies_generated += 1

        # Notify callback
        if self.on_emergency_declared:
            self.on_emergency_declared(aircraft.callsign, state)

        return state

    def _get_severity_for_type(self, emergency_type: EmergencyType) -> EmergencySeverity:
        """Get appropriate severity for emergency type."""
        mayday_types = {
            EmergencyType.ENGINE_FIRE,
            EmergencyType.SMOKE_IN_CABIN,
            EmergencyType.PRESSURIZATION,
            EmergencyType.ENGINE_FAILURE,
        }

        if emergency_type == EmergencyType.FUEL_EMERGENCY:
            return EmergencySeverity.MAYDAY_FUEL
        elif emergency_type in mayday_types:
            return EmergencySeverity.MAYDAY
        else:
            return EmergencySeverity.PAN_PAN

    def _get_fuel_burn_rate(self, emergency_type: EmergencyType) -> float:
        """Get fuel burn rate based on emergency type (lbs per minute).

        Realistic rates: A320 burns ~5000-6000 lbs/hour = ~80-100 lbs/min
        """
        if emergency_type == EmergencyType.ENGINE_FAILURE:
            return 50.0  # Lower with one engine (~3000 lbs/hr)
        elif emergency_type == EmergencyType.FUEL_EMERGENCY:
            return 120.0  # Higher due to leaks (~7200 lbs/hr)
        else:
            return 80.0  # Normal cruise (~4800 lbs/hr)

    def _get_emergency_description(self, emergency_type: EmergencyType) -> str:
        """Get description for emergency type."""
        descriptions = {
            EmergencyType.ENGINE_FAILURE: "engine failure, single engine operation",
            EmergencyType.ENGINE_FIRE: "engine fire indication, running checklist",
            EmergencyType.FUEL_EMERGENCY: "minimum fuel, request priority handling",
            EmergencyType.MEDICAL: "medical emergency, passenger requiring immediate medical attention",
            EmergencyType.HYDRAULIC_FAILURE: "hydraulic system failure, manual reversion",
            EmergencyType.BIRD_STRIKE: "bird strike, checking systems",
            EmergencyType.PRESSURIZATION: "cabin pressurization failure, emergency descent",
            EmergencyType.SMOKE_IN_CABIN: "smoke in cabin, running smoke checklist",
            EmergencyType.GEAR_MALFUNCTION: "landing gear malfunction, attempting alternate extension",
            EmergencyType.ELECTRICAL_FAILURE: "partial electrical failure, operating on backup",
        }
        return descriptions.get(emergency_type, "emergency condition")

    def _update_emergency_state(
        self,
        state: EmergencyState,
        sim_time: float,
        aircraft_list: list["Aircraft"],
    ) -> None:
        """Update the state of an active emergency."""
        from atcsim.entities.aircraft import FlightPhase

        # Find the aircraft
        aircraft = next((a for a in aircraft_list if a.callsign == state.callsign), None)
        if not aircraft:
            return

        # Update fuel realistically (burn rate is lbs/minute, update every ~60 sim seconds)
        # Minimum 500 lbs - aircraft would declare emergency and land before hitting 0
        elapsed = sim_time - state.declared_time
        elapsed_minutes = elapsed / 60.0
        expected_burn = state.fuel_burn_rate * elapsed_minutes

        # Calculate remaining fuel but never go below minimum reserve
        min_fuel = 500.0  # Absolute minimum - would have landed by now
        initial_fuel = state.fuel_remaining_lbs + expected_burn  # Back-calculate initial
        if not hasattr(state, '_initial_fuel'):
            state._initial_fuel = state.fuel_remaining_lbs  # type: ignore
        new_fuel = state._initial_fuel - expected_burn  # type: ignore
        state.fuel_remaining_lbs = max(min_fuel, new_fuel)

        # Update based on emergency type
        if state.emergency_type == EmergencyType.ENGINE_FIRE:
            # Fire may become contained after some time
            if elapsed > 60 and self._rng.random() < 0.3:
                state.fire_contained = True

        elif state.emergency_type == EmergencyType.MEDICAL:
            # Patient condition may change
            if elapsed > 120 and state.passenger_condition == "critical":
                if self._rng.random() < 0.2:
                    state.passenger_condition = "stabilized"

        # Check for resolution (aircraft landed)
        if aircraft.phase in (FlightPhase.LANDING_ROLL, FlightPhase.TAXI_IN, FlightPhase.PARKED):
            if not state.resolved:
                state.resolved = True
                state.resolution_time = sim_time
                if self.on_emergency_resolved:
                    self.on_emergency_resolved(aircraft.callsign, state)

        # Notify update callback
        if self.on_emergency_update:
            self.on_emergency_update(aircraft.callsign, state)

    def get_emergency(self, callsign: str) -> Optional[EmergencyState]:
        """Get emergency state for a callsign."""
        return self.emergencies.get(callsign)

    def get_active_emergencies(self) -> list[EmergencyState]:
        """Get all active (unresolved) emergencies."""
        return [e for e in self.emergencies.values() if not e.resolved]

    def declare_emergency(
        self,
        aircraft: "Aircraft",
        emergency_type: EmergencyType,
        sim_time: float,
        severity: Optional[EmergencySeverity] = None,
        description: Optional[str] = None,
    ) -> EmergencyState:
        """
        Manually declare an emergency for an aircraft.

        Args:
            aircraft: The aircraft declaring emergency
            emergency_type: Type of emergency
            sim_time: Current simulation time
            severity: Optional severity override
            description: Optional custom description

        Returns:
            The created EmergencyState
        """
        if severity is None:
            severity = self._get_severity_for_type(emergency_type)

        if description is None:
            description = self._get_emergency_description(emergency_type)

        state = EmergencyState(
            callsign=aircraft.callsign,
            emergency_type=emergency_type,
            severity=severity,
            declared_time=sim_time,
            fuel_remaining_lbs=aircraft.state.fuel_remaining,
            fuel_burn_rate=self._get_fuel_burn_rate(emergency_type),
            engines_operating=1 if emergency_type == EmergencyType.ENGINE_FAILURE else 2,
            fire_contained=emergency_type != EmergencyType.ENGINE_FIRE,
            souls_on_board=self._rng.randint(85, 189),
            description=description,
        )

        aircraft.squawk_code = "7700"
        self.emergencies[aircraft.callsign] = state

        if self.on_emergency_declared:
            self.on_emergency_declared(aircraft.callsign, state)

        return state

    def get_communication_for_state(self, state: EmergencyState, sim_time: float) -> list[tuple[str, str, str]]:
        """
        Generate appropriate communications for current emergency state.

        Returns list of (sender, message, frequency) tuples.
        """
        comms = []
        elapsed = sim_time - state.declared_time

        # Determine call type
        if state.severity == EmergencySeverity.MAYDAY:
            call_type = "MAYDAY MAYDAY MAYDAY"
        elif state.severity == EmergencySeverity.MAYDAY_FUEL:
            call_type = "MAYDAY MAYDAY MAYDAY, fuel"
        else:
            call_type = "PAN PAN PAN"

        # Phase 0: Initial declaration
        if state.phase == 0:
            comms.append((
                "PILOT",
                f"{call_type}, {state.callsign}, {state.description}",
                "121.5"
            ))

        # Dynamic updates based on emergency type
        if state.emergency_type == EmergencyType.ENGINE_FIRE:
            if not state.fire_contained and elapsed > 30:
                comms.append((
                    "PILOT",
                    f"fire not contained, increasing descent rate",
                    "121.5"
                ))
            elif state.fire_contained and state.phase < 2:
                comms.append((
                    "PILOT",
                    f"fire indication out, continuing emergency descent",
                    "121.5"
                ))

        elif state.emergency_type == EmergencyType.FUEL_EMERGENCY:
            # Rough estimate: assume ~100 lbs/min burn rate for time remaining
            fuel_min = max(5, int(state.fuel_remaining_lbs / 100))  # At least 5 minutes
            if state.fuel_remaining_lbs < 2000:
                comms.append((
                    "PILOT",
                    f"fuel critical, approximately {fuel_min} minutes remaining, need immediate approach",
                    "121.5"
                ))

        elif state.emergency_type == EmergencyType.MEDICAL:
            if state.passenger_condition == "critical":
                comms.append((
                    "PILOT",
                    f"patient condition critical, need medical on arrival",
                    "121.5"
                ))
            elif state.passenger_condition == "stabilized":
                comms.append((
                    "PILOT",
                    f"patient stabilized, still requesting priority",
                    "121.5"
                ))

        return comms
