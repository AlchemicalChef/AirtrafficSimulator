"""Taxi Fuel Management Module.

Tracks fuel consumption during ground operations with detailed phase tracking.
Integrates with core fuel system to provide comprehensive ground fuel monitoring.

Key regulatory requirements:
- 14 CFR 91.167: IFR Fuel Requirements (includes taxi fuel)
- AIM 4-3-11: Taxi During Low Visibility
- AIM 5-5-15: Fuel Advisory Procedures
- FAA 7110.65 3-7-2: Taxi and Ground Movement Procedures

Taxi fuel considerations:
- Pre-departure: Pushback, taxi-out, holding, deicing
- Post-arrival: Taxi-in from runway to gate
- Delays: EDCT, sequencing, crossing traffic
- Special operations: Progressive taxi, single-engine taxi
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum, auto
from typing import Optional

# Import fuel burn rates from core module
from .fuel import FUEL_BURN_RATES, DEFAULT_BURN_RATES, FlightPhase


class TaxiPhase(Enum):
    """Ground operation phases for fuel tracking.

    Each phase may have different fuel burn characteristics
    based on engine power settings and movement.
    """

    PUSHBACK = auto()  # Engine start and pushback from gate
    TAXI_OUT = auto()  # Taxi from ramp to departure runway
    HOLDING_SHORT = auto()  # Holding short of runway (in sequence)
    DE_ICE_WAIT = auto()  # Waiting in deicing queue or receiving treatment
    GDP_HOLD = auto()  # Ground delay program hold (ramp/gate)
    TAXI_IN = auto()  # Taxi from landing runway to gate


@dataclass
class TaxiFuelTracker:
    """Tracks fuel consumption during taxi operations.

    Maintains detailed fuel burn tracking across all ground phases
    to provide accurate fuel accounting and identify excessive
    ground delays.

    Attributes:
        callsign: Aircraft callsign
        aircraft_type: ICAO aircraft type code
        total_taxi_fuel_lbs: Total fuel burned during all ground ops
        phase_fuel_lbs: Fuel burned in each phase
        phase_start_times: Start time of current/last phase
        phase_durations_min: Duration of each completed phase
        current_phase: Currently active taxi phase
        phase_start_fuel_lbs: Fuel remaining at phase start
    """

    callsign: str
    aircraft_type: str
    total_taxi_fuel_lbs: float = 0.0
    phase_fuel_lbs: dict[TaxiPhase, float] = field(default_factory=dict)
    phase_start_times: dict[TaxiPhase, datetime] = field(default_factory=dict)
    phase_durations_min: dict[TaxiPhase, float] = field(default_factory=dict)
    current_phase: Optional[TaxiPhase] = None
    phase_start_fuel_lbs: float = 0.0

    def get_phase_fuel(self, phase: TaxiPhase) -> float:
        """Get fuel burned in specific phase."""
        return self.phase_fuel_lbs.get(phase, 0.0)

    def get_phase_duration(self, phase: TaxiPhase) -> float:
        """Get duration of specific phase in minutes."""
        return self.phase_durations_min.get(phase, 0.0)


class TaxiFuelManager:
    """Manages fuel tracking for ground operations.

    Provides detailed fuel burn tracking across all taxi phases,
    from gate departure through takeoff and arrival taxi to gate.
    Helps identify:
    - Excessive taxi times
    - Fuel-critical aircraft requiring priority
    - Ground delay impacts on fuel
    - Deicing fuel consumption

    Integrates with core fuel system burn rates and applies
    phase-specific multipliers for different operations.
    """

    def __init__(self) -> None:
        """Initialize taxi fuel manager."""
        # Active taxi trackers by callsign
        self.trackers: dict[str, TaxiFuelTracker] = {}

        # Phase-specific fuel burn multipliers (relative to TAXI rate)
        self.phase_multipliers = {
            TaxiPhase.PUSHBACK: 0.7,  # Ground idle during pushback
            TaxiPhase.TAXI_OUT: 1.0,  # Normal taxi burn rate
            TaxiPhase.HOLDING_SHORT: 1.0,  # Idle power at holdpoint
            TaxiPhase.DE_ICE_WAIT: 1.3,  # Higher power for anti-ice systems
            TaxiPhase.GDP_HOLD: 0.0,  # At gate with APU (not counted)
            TaxiPhase.TAXI_IN: 1.0,  # Normal taxi burn rate
        }

    def start_tracking(
        self,
        callsign: str,
        aircraft_type: str,
        initial_fuel_lbs: float
    ) -> TaxiFuelTracker:
        """Start tracking taxi fuel for an aircraft.

        Args:
            callsign: Aircraft callsign
            aircraft_type: ICAO aircraft type code
            initial_fuel_lbs: Fuel remaining at start of ground ops

        Returns:
            New TaxiFuelTracker instance
        """
        tracker = TaxiFuelTracker(
            callsign=callsign,
            aircraft_type=aircraft_type,
            phase_start_fuel_lbs=initial_fuel_lbs
        )
        self.trackers[callsign] = tracker
        return tracker

    def start_phase(
        self,
        callsign: str,
        phase: TaxiPhase,
        current_fuel_lbs: float,
        timestamp: Optional[datetime] = None
    ) -> bool:
        """Start a new taxi phase.

        Args:
            callsign: Aircraft callsign
            phase: Taxi phase to start
            current_fuel_lbs: Current fuel remaining
            timestamp: Phase start time (default: now)

        Returns:
            True if phase started successfully
        """
        if callsign not in self.trackers:
            return False

        tracker = self.trackers[callsign]
        timestamp = timestamp or datetime.now()

        # End current phase if one is active
        if tracker.current_phase is not None:
            self.end_phase(callsign, current_fuel_lbs, timestamp)

        # Start new phase
        tracker.current_phase = phase
        tracker.phase_start_fuel_lbs = current_fuel_lbs
        tracker.phase_start_times[phase] = timestamp

        return True

    def end_phase(
        self,
        callsign: str,
        current_fuel_lbs: float,
        timestamp: Optional[datetime] = None
    ) -> Optional[float]:
        """End the current taxi phase and calculate fuel burned.

        Args:
            callsign: Aircraft callsign
            current_fuel_lbs: Current fuel remaining
            timestamp: Phase end time (default: now)

        Returns:
            Fuel burned in this phase, or None if no active phase
        """
        if callsign not in self.trackers:
            return None

        tracker = self.trackers[callsign]
        if tracker.current_phase is None:
            return None

        timestamp = timestamp or datetime.now()
        phase = tracker.current_phase

        # Calculate fuel burned
        fuel_burned = tracker.phase_start_fuel_lbs - current_fuel_lbs

        # Calculate duration
        start_time = tracker.phase_start_times[phase]
        duration = (timestamp - start_time).total_seconds() / 60.0  # minutes

        # Update tracker
        tracker.phase_fuel_lbs[phase] = tracker.phase_fuel_lbs.get(phase, 0.0) + fuel_burned
        tracker.phase_durations_min[phase] = tracker.phase_durations_min.get(phase, 0.0) + duration
        tracker.total_taxi_fuel_lbs += fuel_burned

        # Clear current phase
        tracker.current_phase = None

        return fuel_burned

    def estimate_phase_fuel(
        self,
        aircraft_type: str,
        phase: TaxiPhase,
        duration_min: float
    ) -> float:
        """Estimate fuel burn for a phase duration.

        Uses phase-specific multipliers applied to base taxi burn rate.

        Args:
            aircraft_type: ICAO aircraft type code
            phase: Taxi phase
            duration_min: Expected duration in minutes

        Returns:
            Estimated fuel burn in lbs
        """
        # Get base taxi burn rate
        rates = FUEL_BURN_RATES.get(aircraft_type, DEFAULT_BURN_RATES)
        base_rate = rates.get(FlightPhase.TAXI, DEFAULT_BURN_RATES[FlightPhase.TAXI])

        # Apply phase multiplier
        multiplier = self.phase_multipliers.get(phase, 1.0)
        phase_rate = base_rate * multiplier

        # Calculate fuel
        return phase_rate * (duration_min / 60.0)

    def get_tracker(self, callsign: str) -> Optional[TaxiFuelTracker]:
        """Get taxi fuel tracker for aircraft.

        Args:
            callsign: Aircraft callsign

        Returns:
            TaxiFuelTracker or None if not tracking
        """
        return self.trackers.get(callsign)

    def stop_tracking(self, callsign: str) -> Optional[TaxiFuelTracker]:
        """Stop tracking and return final tracker.

        Args:
            callsign: Aircraft callsign

        Returns:
            Final TaxiFuelTracker or None
        """
        if callsign not in self.trackers:
            return None

        tracker = self.trackers[callsign]

        # End current phase if active
        if tracker.current_phase is not None:
            # Estimate current fuel (can't get actual without param)
            # Just clear the phase without updating fuel
            tracker.current_phase = None

        # Remove from active trackers
        return self.trackers.pop(callsign)

    def calculate_total_ground_fuel(
        self,
        aircraft_type: str,
        pushback_min: float = 5.0,
        taxi_out_min: float = 12.0,
        hold_short_min: float = 0.0,
        deice_wait_min: float = 0.0,
        taxi_in_min: float = 8.0
    ) -> dict[str, float]:
        """Calculate total ground fuel for a typical operation.

        Utility function for flight planning to estimate total
        ground fuel requirements.

        Args:
            aircraft_type: ICAO aircraft type code
            pushback_min: Pushback duration
            taxi_out_min: Taxi out duration
            hold_short_min: Holding short duration
            deice_wait_min: Deicing queue/treatment time
            taxi_in_min: Taxi in duration

        Returns:
            Dictionary with phase fuel amounts and total
        """
        result = {}

        # Calculate each phase
        if pushback_min > 0:
            result['pushback'] = self.estimate_phase_fuel(
                aircraft_type, TaxiPhase.PUSHBACK, pushback_min
            )

        if taxi_out_min > 0:
            result['taxi_out'] = self.estimate_phase_fuel(
                aircraft_type, TaxiPhase.TAXI_OUT, taxi_out_min
            )

        if hold_short_min > 0:
            result['holding_short'] = self.estimate_phase_fuel(
                aircraft_type, TaxiPhase.HOLDING_SHORT, hold_short_min
            )

        if deice_wait_min > 0:
            result['deice_wait'] = self.estimate_phase_fuel(
                aircraft_type, TaxiPhase.DE_ICE_WAIT, deice_wait_min
            )

        if taxi_in_min > 0:
            result['taxi_in'] = self.estimate_phase_fuel(
                aircraft_type, TaxiPhase.TAXI_IN, taxi_in_min
            )

        # Calculate total
        result['total'] = sum(result.values())

        return result

    def get_active_trackers(self) -> dict[str, TaxiFuelTracker]:
        """Get all active taxi fuel trackers.

        Returns:
            Dictionary of callsign -> TaxiFuelTracker
        """
        return self.trackers.copy()

    def get_high_fuel_burn_aircraft(
        self,
        threshold_lbs: float = 2000.0
    ) -> list[str]:
        """Identify aircraft with excessive ground fuel burn.

        Helps identify:
        - Unusually long taxi times
        - Excessive delays
        - Aircraft requiring investigation

        Args:
            threshold_lbs: Fuel burn threshold for flagging

        Returns:
            List of callsigns exceeding threshold
        """
        high_burn = []
        for callsign, tracker in self.trackers.items():
            if tracker.total_taxi_fuel_lbs > threshold_lbs:
                high_burn.append(callsign)
        return high_burn

    def get_phase_statistics(
        self,
        phase: TaxiPhase
    ) -> dict[str, float]:
        """Get statistics for a specific phase across all aircraft.

        Useful for analyzing ground operations efficiency.

        Args:
            phase: Taxi phase to analyze

        Returns:
            Dictionary with avg_duration_min, avg_fuel_lbs, max_duration_min
        """
        durations = []
        fuel_burns = []

        for tracker in self.trackers.values():
            if phase in tracker.phase_durations_min:
                durations.append(tracker.phase_durations_min[phase])
                fuel_burns.append(tracker.phase_fuel_lbs.get(phase, 0.0))

        if not durations:
            return {
                'avg_duration_min': 0.0,
                'avg_fuel_lbs': 0.0,
                'max_duration_min': 0.0,
                'aircraft_count': 0
            }

        return {
            'avg_duration_min': sum(durations) / len(durations),
            'avg_fuel_lbs': sum(fuel_burns) / len(fuel_burns),
            'max_duration_min': max(durations),
            'aircraft_count': len(durations)
        }


def create_taxi_fuel_manager() -> TaxiFuelManager:
    """Factory function to create taxi fuel manager.

    Returns:
        Configured TaxiFuelManager instance

    Example:
        >>> manager = create_taxi_fuel_manager()
        >>>
        >>> # Start tracking for departure
        >>> tracker = manager.start_tracking("UAL123", "B738", 25000.0)
        >>>
        >>> # Track each phase
        >>> manager.start_phase("UAL123", TaxiPhase.PUSHBACK, 25000.0)
        >>> # ... time passes ...
        >>> manager.end_phase("UAL123", 24950.0)
        >>>
        >>> manager.start_phase("UAL123", TaxiPhase.TAXI_OUT, 24950.0)
        >>> # ... time passes ...
        >>> manager.end_phase("UAL123", 24700.0)
        >>>
        >>> # Get final results
        >>> final = manager.stop_tracking("UAL123")
        >>> print(f"Total taxi fuel: {final.total_taxi_fuel_lbs:.1f} lbs")
        >>>
        >>> # Or estimate for planning
        >>> fuel_breakdown = manager.calculate_total_ground_fuel(
        ...     aircraft_type="B738",
        ...     taxi_out_min=15.0,
        ...     hold_short_min=3.0,
        ...     taxi_in_min=8.0
        ... )
        >>> print(f"Estimated total: {fuel_breakdown['total']:.1f} lbs")
    """
    return TaxiFuelManager()
