"""Fuel-based priority integration for ATC sequencing and conflict resolution.

Integrates fuel state into ATC priority decision-making, ensuring aircraft
with critical fuel situations receive appropriate handling and sequencing
priority per FAA Order 7110.65.

Key regulatory requirements:
- FAA 7110.65 10-1-1: Fuel emergencies receive priority handling
- AIM 5-5-15: MINIMUM FUEL advisory vs MAYDAY FUEL emergency
- 14 CFR 91.3: PIC emergency authority

Priority levels ensure:
- Fuel emergencies get immediate priority (like medical emergencies)
- Minimum fuel aircraft cannot accept delay
- Normal fuel state aircraft follow standard sequencing
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional

logger = logging.getLogger(__name__)


class FuelPriorityLevel(Enum):
    """Priority levels based on fuel state.

    Lower values = higher priority (0 = highest priority).
    Compatible with standard ATC priority systems where emergencies
    receive priority over normal operations.
    """

    FUEL_EMERGENCY = 0  # MAYDAY FUEL - immediate priority
    MINIMUM_FUEL = 20  # Cannot accept delay - high priority
    MONITOR = 80  # Below planned, monitoring - elevated priority
    NORMAL = 100  # Normal fuel state - standard priority


@dataclass
class FuelPriorityState:
    """Aircraft fuel-based priority state.

    Combines fuel quantity, endurance, and threshold status to
    determine appropriate ATC priority level.

    Attributes:
        callsign: Aircraft callsign
        fuel_remaining_lbs: Current fuel quantity
        endurance_minutes: Remaining endurance in minutes
        priority_score: Numerical priority (0-100, lower = higher priority)
        priority_level: Categorical priority level
        reason: Reason for priority assignment
    """

    callsign: str
    fuel_remaining_lbs: float
    endurance_minutes: float
    priority_score: int = 100
    priority_level: FuelPriorityLevel = FuelPriorityLevel.NORMAL
    reason: str = "Normal fuel state"

    def is_emergency(self) -> bool:
        """Check if this is a fuel emergency."""
        return self.priority_level == FuelPriorityLevel.FUEL_EMERGENCY

    def is_minimum_fuel(self) -> bool:
        """Check if declared MINIMUM FUEL."""
        return self.priority_level == FuelPriorityLevel.MINIMUM_FUEL

    def requires_priority(self) -> bool:
        """Check if requires priority handling."""
        return self.priority_score < FuelPriorityLevel.NORMAL.value


@dataclass
class FuelAwarePriorityManager:
    """Manages fuel-based priority for ATC operations.

    Integrates fuel state monitoring with ATC priority systems to
    ensure appropriate handling of low-fuel situations.

    The manager determines priority based on:
    1. Fuel emergency declarations (MAYDAY FUEL)
    2. Minimum fuel advisories (cannot accept delay)
    3. Fuel reserves and endurance
    4. Distance to destination vs fuel remaining

    Example:
        >>> manager = create_fuel_priority_manager()
        >>> state = manager.calculate_priority(
        ...     callsign="UAL123",
        ...     fuel_remaining_lbs=8000,
        ...     fuel_flow_lbs_hr=5000,
        ...     reserve_fuel_lbs=3825,
        ...     time_to_dest_min=45
        ... )
        >>> if state.requires_priority():
        ...     print(f"{state.callsign} needs priority: {state.reason}")

    Attributes:
        aircraft_states: Dictionary of callsign -> FuelPriorityState
        emergency_callsigns: Set of aircraft with fuel emergencies
        minimum_fuel_callsigns: Set of aircraft with MINIMUM FUEL
    """

    aircraft_states: dict[str, FuelPriorityState] = field(default_factory=dict)
    emergency_callsigns: set[str] = field(default_factory=set)
    minimum_fuel_callsigns: set[str] = field(default_factory=set)

    def calculate_priority(
        self,
        callsign: str,
        fuel_remaining_lbs: float,
        fuel_flow_lbs_hr: float,
        reserve_fuel_lbs: float,
        time_to_dest_min: float,
        has_declared_minimum_fuel: bool = False,
        has_declared_emergency: bool = False
    ) -> FuelPriorityState:
        """Calculate fuel-based priority for an aircraft.

        Determines priority level based on fuel state, declarations,
        and regulatory requirements.

        Priority logic:
        1. Declared emergency -> FUEL_EMERGENCY (priority 0)
        2. Declared minimum fuel -> MINIMUM_FUEL (priority 20)
        3. Fuel at dest < reserves -> MINIMUM_FUEL (priority 20)
        4. Fuel at dest < 1.1 * reserves -> MONITOR (priority 80)
        5. Otherwise -> NORMAL (priority 100)

        Args:
            callsign: Aircraft callsign
            fuel_remaining_lbs: Current fuel quantity
            fuel_flow_lbs_hr: Current fuel flow rate
            reserve_fuel_lbs: Required reserve fuel
            time_to_dest_min: Time to destination in minutes
            has_declared_minimum_fuel: Pilot declared MINIMUM FUEL
            has_declared_emergency: Pilot declared MAYDAY FUEL

        Returns:
            FuelPriorityState with calculated priority
        """
        # Calculate endurance
        endurance_minutes = (fuel_remaining_lbs / fuel_flow_lbs_hr) * 60 if fuel_flow_lbs_hr > 0 else float('inf')

        # Calculate fuel at destination
        fuel_to_dest = fuel_flow_lbs_hr * (time_to_dest_min / 60.0)
        fuel_at_dest = fuel_remaining_lbs - fuel_to_dest

        # Determine priority level
        if has_declared_emergency:
            priority_level = FuelPriorityLevel.FUEL_EMERGENCY
            priority_score = FuelPriorityLevel.FUEL_EMERGENCY.value
            reason = "MAYDAY FUEL - Fuel emergency declared"
            self.emergency_callsigns.add(callsign)

        elif has_declared_minimum_fuel:
            priority_level = FuelPriorityLevel.MINIMUM_FUEL
            priority_score = FuelPriorityLevel.MINIMUM_FUEL.value
            reason = "MINIMUM FUEL - Cannot accept delay (pilot declaration)"
            self.minimum_fuel_callsigns.add(callsign)

        elif fuel_at_dest < reserve_fuel_lbs:
            # Will arrive with less than required reserves
            priority_level = FuelPriorityLevel.MINIMUM_FUEL
            priority_score = FuelPriorityLevel.MINIMUM_FUEL.value
            deficit = reserve_fuel_lbs - fuel_at_dest
            reason = f"Fuel critical - {deficit:.0f} lbs below required reserves at destination"
            self.minimum_fuel_callsigns.add(callsign)

        elif fuel_at_dest < (reserve_fuel_lbs * 1.10):
            # Will arrive with less than 10% margin above reserves
            priority_level = FuelPriorityLevel.MONITOR
            priority_score = FuelPriorityLevel.MONITOR.value
            margin = fuel_at_dest - reserve_fuel_lbs
            reason = f"Low fuel margin - only {margin:.0f} lbs above reserves at destination"

        else:
            # Normal fuel state
            priority_level = FuelPriorityLevel.NORMAL
            priority_score = FuelPriorityLevel.NORMAL.value
            margin = fuel_at_dest - reserve_fuel_lbs
            reason = f"Normal fuel state - {margin:.0f} lbs above reserves at destination"

        # Create priority state
        state = FuelPriorityState(
            callsign=callsign,
            fuel_remaining_lbs=fuel_remaining_lbs,
            endurance_minutes=endurance_minutes,
            priority_score=priority_score,
            priority_level=priority_level,
            reason=reason,
        )

        # Store state
        self.aircraft_states[callsign] = state

        # Log priority changes
        if state.requires_priority():
            logger.info(
                f"{callsign} assigned fuel priority {priority_level.name} "
                f"(score {priority_score}): {reason}"
            )

        return state

    def update_priority_declaration(
        self,
        callsign: str,
        minimum_fuel: bool = False,
        fuel_emergency: bool = False
    ) -> Optional[FuelPriorityState]:
        """Update priority based on pilot declaration.

        Args:
            callsign: Aircraft callsign
            minimum_fuel: Pilot declared MINIMUM FUEL
            fuel_emergency: Pilot declared MAYDAY FUEL

        Returns:
            Updated FuelPriorityState or None if aircraft not tracked
        """
        state = self.aircraft_states.get(callsign)
        if not state:
            logger.warning(f"Cannot update priority for unknown aircraft {callsign}")
            return None

        # Update priority level
        if fuel_emergency:
            state.priority_level = FuelPriorityLevel.FUEL_EMERGENCY
            state.priority_score = FuelPriorityLevel.FUEL_EMERGENCY.value
            state.reason = "MAYDAY FUEL - Fuel emergency declared"
            self.emergency_callsigns.add(callsign)
            logger.warning(f"{callsign} DECLARED FUEL EMERGENCY")

        elif minimum_fuel:
            state.priority_level = FuelPriorityLevel.MINIMUM_FUEL
            state.priority_score = FuelPriorityLevel.MINIMUM_FUEL.value
            state.reason = "MINIMUM FUEL - Cannot accept delay (pilot declaration)"
            self.minimum_fuel_callsigns.add(callsign)
            logger.warning(f"{callsign} DECLARED MINIMUM FUEL")

        return state

    def get_priority_state(self, callsign: str) -> Optional[FuelPriorityState]:
        """Get current priority state for an aircraft.

        Args:
            callsign: Aircraft callsign

        Returns:
            FuelPriorityState or None if not tracked
        """
        return self.aircraft_states.get(callsign)

    def get_sorted_by_priority(self) -> list[FuelPriorityState]:
        """Get all aircraft sorted by priority.

        Returns:
            List of FuelPriorityState sorted by priority (highest priority first)
        """
        return sorted(
            self.aircraft_states.values(),
            key=lambda s: (s.priority_score, s.endurance_minutes)
        )

    def get_emergency_aircraft(self) -> list[str]:
        """Get list of aircraft with fuel emergencies.

        Returns:
            List of callsigns with MAYDAY FUEL
        """
        return list(self.emergency_callsigns)

    def get_minimum_fuel_aircraft(self) -> list[str]:
        """Get list of aircraft with MINIMUM FUEL.

        Returns:
            List of callsigns with MINIMUM FUEL advisory
        """
        return list(self.minimum_fuel_callsigns)

    def get_priority_aircraft(self) -> list[str]:
        """Get list of all aircraft requiring priority.

        Returns:
            List of callsigns needing priority (emergency or minimum fuel)
        """
        return [
            callsign
            for callsign, state in self.aircraft_states.items()
            if state.requires_priority()
        ]

    def clear_aircraft(self, callsign: str) -> None:
        """Remove aircraft from priority tracking.

        Args:
            callsign: Aircraft callsign to remove
        """
        self.aircraft_states.pop(callsign, None)
        self.emergency_callsigns.discard(callsign)
        self.minimum_fuel_callsigns.discard(callsign)

    def resolve_conflict_priority(
        self,
        callsign1: str,
        callsign2: str
    ) -> Optional[str]:
        """Determine which aircraft has priority in conflict resolution.

        When two aircraft are in conflict, fuel state may determine
        which receives priority for resolution.

        Args:
            callsign1: First aircraft callsign
            callsign2: Second aircraft callsign

        Returns:
            Callsign of aircraft with priority, or None if equal
        """
        state1 = self.aircraft_states.get(callsign1)
        state2 = self.aircraft_states.get(callsign2)

        # If one not tracked, other gets priority
        if state1 and not state2:
            return callsign1
        if state2 and not state1:
            return callsign2
        if not state1 and not state2:
            return None

        # Compare priority scores
        if state1.priority_score < state2.priority_score:
            return callsign1
        elif state2.priority_score < state1.priority_score:
            return callsign2

        # If equal priority, use endurance (lower endurance = priority)
        if state1.endurance_minutes < state2.endurance_minutes:
            return callsign1
        elif state2.endurance_minutes < state1.endurance_minutes:
            return callsign2

        return None  # Equal priority

    def get_approach_sequence_priority(
        self,
        callsigns: list[str]
    ) -> list[str]:
        """Sort aircraft for approach sequencing based on fuel priority.

        Integrates fuel priority with approach sequencing. Aircraft with
        fuel emergencies or MINIMUM FUEL should be sequenced first.

        Args:
            callsigns: List of aircraft callsigns to sequence

        Returns:
            List of callsigns sorted by priority (highest priority first)
        """
        # Get states for all aircraft
        states = [
            self.aircraft_states.get(cs)
            for cs in callsigns
        ]

        # Create tuples of (callsign, state)
        aircraft_with_state = [
            (cs, state if state else FuelPriorityState(
                callsign=cs,
                fuel_remaining_lbs=0,
                endurance_minutes=float('inf'),
                priority_score=100,
                priority_level=FuelPriorityLevel.NORMAL
            ))
            for cs, state in zip(callsigns, states)
        ]

        # Sort by priority score, then endurance
        sorted_aircraft = sorted(
            aircraft_with_state,
            key=lambda x: (x[1].priority_score, x[1].endurance_minutes)
        )

        return [cs for cs, _ in sorted_aircraft]

    def get_status_summary(self) -> dict[str, int]:
        """Get summary of aircraft by priority level.

        Returns:
            Dictionary mapping priority level name to count
        """
        summary = {
            "FUEL_EMERGENCY": 0,
            "MINIMUM_FUEL": 0,
            "MONITOR": 0,
            "NORMAL": 0,
        }

        for state in self.aircraft_states.values():
            summary[state.priority_level.name] += 1

        return summary


def create_fuel_priority_manager() -> FuelAwarePriorityManager:
    """Create a fuel-aware priority manager.

    Factory function to create a new priority manager instance.

    Returns:
        FuelAwarePriorityManager ready for use

    Example:
        >>> manager = create_fuel_priority_manager()
        >>> manager.calculate_priority(
        ...     callsign="DAL456",
        ...     fuel_remaining_lbs=12000,
        ...     fuel_flow_lbs_hr=5000,
        ...     reserve_fuel_lbs=3825,
        ...     time_to_dest_min=60
        ... )
    """
    return FuelAwarePriorityManager()


def integrate_with_base_priority(
    fuel_priority_score: int,
    base_priority_score: int,
    fuel_weight: float = 0.6
) -> int:
    """Integrate fuel priority with other priority factors.

    Combines fuel-based priority with other priority considerations
    (e.g., medical emergencies, equipment failures) to determine
    overall priority.

    Fuel emergencies typically receive highest priority along with
    medical emergencies and security threats.

    Args:
        fuel_priority_score: Fuel-based priority (0-100)
        base_priority_score: Base priority from other factors (0-100)
        fuel_weight: Weight for fuel priority (0.0-1.0, default 0.6)

    Returns:
        Integrated priority score (0-100, lower = higher priority)
    """
    # Fuel emergencies always get priority
    if fuel_priority_score == FuelPriorityLevel.FUEL_EMERGENCY.value:
        return 0

    # Weighted average of fuel and base priority
    integrated = (
        fuel_priority_score * fuel_weight +
        base_priority_score * (1.0 - fuel_weight)
    )

    return int(integrated)
