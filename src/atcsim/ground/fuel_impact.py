"""Ground Fuel Impact Calculator.

Calculates fuel consumption during ground operations including taxi,
holding, deicing, and delays. Implements fuel priority assessment for
minimum fuel and emergency fuel situations.

Key regulatory requirements:
- AIM 5-5-15: Pilot/Controller Roles and Responsibilities (MINIMUM FUEL)
- FAA 7110.65 10-1-1: Minimum Fuel Advisory
- FAA 7110.65 10-2-12: Emergency Situations
- 14 CFR 91.167: IFR Fuel Requirements

Ground fuel burn factors:
- Normal taxi: ~800-4000 lbs/hr depending on aircraft type
- Holding/queuing: Same as taxi (engines at idle)
- Deicing: Engines at higher power setting (30-50% increase)
- Pushback/idle: Engines at ground idle
- EDCT/GDP delays: May hold at gate or ramp
"""

from dataclasses import dataclass, field
from typing import Optional

# Import fuel burn rates from core module
import sys
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from core.fuel import FUEL_BURN_RATES, DEFAULT_BURN_RATES, FlightPhase


@dataclass
class GroundFuelBurnEstimate:
    """Estimated fuel burn for ground operations.

    Tracks fuel consumption across various ground phases to help
    pilots and dispatchers assess total ground fuel impact.

    All values in pounds (lbs).

    Attributes:
        callsign: Aircraft callsign
        aircraft_type: ICAO aircraft type code
        taxi_out_fuel_lbs: Fuel for taxi from gate to runway
        taxi_in_fuel_lbs: Fuel for taxi from runway to gate
        hold_short_fuel_lbs: Fuel burned holding short of runway
        deice_queue_fuel_lbs: Fuel burned waiting in deicing queue
        pushback_idle_fuel_lbs: Fuel during pushback and initial idle
        edct_delay_fuel_lbs: Fuel for EDCT/GDP delay (at gate or ramp)
    """

    callsign: str
    aircraft_type: str
    taxi_out_fuel_lbs: float = 0.0
    taxi_in_fuel_lbs: float = 0.0
    hold_short_fuel_lbs: float = 0.0
    deice_queue_fuel_lbs: float = 0.0
    pushback_idle_fuel_lbs: float = 0.0
    edct_delay_fuel_lbs: float = 0.0

    @property
    def total_ground_fuel_lbs(self) -> float:
        """Total estimated ground fuel burn."""
        return (
            self.taxi_out_fuel_lbs
            + self.taxi_in_fuel_lbs
            + self.hold_short_fuel_lbs
            + self.deice_queue_fuel_lbs
            + self.pushback_idle_fuel_lbs
            + self.edct_delay_fuel_lbs
        )


@dataclass
class FuelPriorityStatus:
    """Fuel priority status for ground operations.

    Per AIM 5-5-15, pilots should declare MINIMUM FUEL when they
    cannot accept any undue delay. This is an advisory to ATC,
    not an emergency.

    Priority scoring helps ground control prioritize aircraft:
    - Higher score = higher priority
    - Emergency fuel: Immediate priority
    - Minimum fuel: Expedited handling
    - Low fuel: Monitor closely

    Attributes:
        callsign: Aircraft callsign
        current_fuel_lbs: Current fuel remaining
        is_minimum_fuel: Aircraft has declared minimum fuel
        requires_expedited_taxi: Needs priority taxi clearance
        priority_score: Priority score (0-100, higher = more urgent)
        fuel_margin_minutes: Minutes of fuel above minimum reserves
    """

    callsign: str
    current_fuel_lbs: float
    is_minimum_fuel: bool
    requires_expedited_taxi: bool
    priority_score: float
    fuel_margin_minutes: float = 0.0


class GroundFuelImpactCalculator:
    """Calculates fuel impact of ground operations.

    Provides detailed fuel burn estimates for various ground phases
    to help optimize ground operations and identify aircraft requiring
    expedited handling.

    Uses fuel burn rates from core.fuel module, applying adjustments
    for different ground operation types:
    - Normal taxi: TAXI phase burn rate
    - Holding: TAXI phase burn rate (engines at idle)
    - Deicing: TAXI phase * 1.3 (higher power setting)
    - Pushback: TAXI phase * 0.7 (ground idle)
    """

    def __init__(self) -> None:
        """Initialize ground fuel impact calculator."""
        # Ground operation fuel multipliers (relative to taxi burn rate)
        self.pushback_multiplier = 0.7  # Ground idle, lower power
        self.deice_multiplier = 1.3  # Higher power for deicing operations
        self.progressive_taxi_multiplier = 0.85  # Slower taxi, less fuel

        # Typical taxi distances and times (can be customized per airport)
        self.default_taxi_distance_nm = 1.5  # Average taxi distance
        self.default_taxi_speed_kt = 15.0  # Average taxi speed

    def get_taxi_burn_rate(
        self,
        aircraft_type: str,
        progressive: bool = False
    ) -> float:
        """Get taxi fuel burn rate for aircraft type.

        Args:
            aircraft_type: ICAO aircraft type code
            progressive: If True, apply slower taxi multiplier

        Returns:
            Fuel burn rate in lbs/hr
        """
        rates = FUEL_BURN_RATES.get(aircraft_type, DEFAULT_BURN_RATES)
        base_rate = rates.get(FlightPhase.TAXI, DEFAULT_BURN_RATES[FlightPhase.TAXI])

        if progressive:
            return base_rate * self.progressive_taxi_multiplier

        return base_rate

    def calculate_taxi_fuel(
        self,
        aircraft_type: str,
        route_distance_nm: Optional[float] = None,
        progressive: bool = False
    ) -> float:
        """Calculate fuel for taxi operation.

        Args:
            aircraft_type: ICAO aircraft type code
            route_distance_nm: Taxi route distance (nm), uses default if None
            progressive: Progressive taxi (slower, less fuel)

        Returns:
            Estimated taxi fuel in lbs

        Example:
            >>> calc = GroundFuelImpactCalculator()
            >>> fuel = calc.calculate_taxi_fuel("B738", route_distance_nm=2.0)
            >>> print(f"Taxi fuel: {fuel:.1f} lbs")
        """
        distance = route_distance_nm or self.default_taxi_distance_nm
        burn_rate = self.get_taxi_burn_rate(aircraft_type, progressive)

        # Calculate time based on distance and average taxi speed
        time_hours = distance / self.default_taxi_speed_kt

        return burn_rate * time_hours

    def calculate_hold_fuel(
        self,
        aircraft_type: str,
        duration_min: float
    ) -> float:
        """Calculate fuel for holding on ground.

        Used for:
        - Holding short of runway
        - Holding for sequence
        - Holding for crossing traffic

        Args:
            aircraft_type: ICAO aircraft type code
            duration_min: Hold duration in minutes

        Returns:
            Estimated hold fuel in lbs
        """
        burn_rate = self.get_taxi_burn_rate(aircraft_type)
        time_hours = duration_min / 60.0

        return burn_rate * time_hours

    def calculate_deice_fuel(
        self,
        aircraft_type: str,
        queue_wait_min: float,
        treatment_time_min: float = 15.0
    ) -> tuple[float, float]:
        """Calculate fuel for deicing operations.

        Deicing involves:
        - Queue wait time (engines at taxi/idle power)
        - Treatment time (engines at higher power for anti-ice)

        Args:
            aircraft_type: ICAO aircraft type code
            queue_wait_min: Time waiting in deice queue
            treatment_time_min: Time receiving deice treatment

        Returns:
            Tuple of (queue_fuel_lbs, treatment_fuel_lbs)
        """
        base_rate = self.get_taxi_burn_rate(aircraft_type)

        # Queue wait at normal taxi rate
        queue_fuel = base_rate * (queue_wait_min / 60.0)

        # Treatment at higher power
        treatment_rate = base_rate * self.deice_multiplier
        treatment_fuel = treatment_rate * (treatment_time_min / 60.0)

        return queue_fuel, treatment_fuel

    def calculate_pushback_fuel(
        self,
        aircraft_type: str,
        duration_min: float = 5.0
    ) -> tuple[float, float]:
        """Calculate fuel for pushback and initial engine start.

        Typical pushback sequence:
        - Engine start: 2-3 minutes
        - Pushback: 2-3 minutes
        - Post-pushback idle/taxi clearance: 1-2 minutes

        Args:
            aircraft_type: ICAO aircraft type code
            duration_min: Total pushback duration (default: 5 min)

        Returns:
            Tuple of (pushback_fuel_lbs, idle_fuel_lbs)
            Split evenly between pushback and idle phases
        """
        base_rate = self.get_taxi_burn_rate(aircraft_type)
        pushback_rate = base_rate * self.pushback_multiplier

        # Total fuel for pushback phase
        total_fuel = pushback_rate * (duration_min / 60.0)

        # Split evenly between pushback and idle
        pushback_fuel = total_fuel * 0.5
        idle_fuel = total_fuel * 0.5

        return pushback_fuel, idle_fuel

    def calculate_edct_delay_fuel(
        self,
        aircraft_type: str,
        delay_min: float,
        hold_at_gate: bool = True
    ) -> float:
        """Calculate fuel for EDCT/GDP delay.

        EDCT (Expect Departure Clearance Time) and GDP (Ground Delay Program)
        delays can be absorbed either:
        - At gate (APU fuel, not calculated here)
        - On ramp with engines running (taxi fuel rate)

        Args:
            aircraft_type: ICAO aircraft type code
            delay_min: Delay duration in minutes
            hold_at_gate: If True, returns 0 (APU only, minimal impact)

        Returns:
            Estimated delay fuel in lbs
        """
        if hold_at_gate:
            # At gate with APU - minimal fuel impact
            # APU burns ~100-200 lbs/hr, but not counted in flight fuel
            return 0.0

        # On ramp with engines running
        burn_rate = self.get_taxi_burn_rate(aircraft_type)
        return burn_rate * (delay_min / 60.0)

    def get_fuel_priority(
        self,
        callsign: str,
        current_fuel_lbs: float,
        reserve_fuel_lbs: float,
        trip_fuel_lbs: float,
        time_to_destination_min: float = 0.0
    ) -> FuelPriorityStatus:
        """Determine fuel priority status for ground operations.

        Per AIM 5-5-15:
        - MINIMUM FUEL: Advisory, cannot accept undue delay
        - EMERGENCY FUEL (MAYDAY): Immediate priority required

        Priority scoring (0-100):
        - 90-100: Emergency fuel (less than final reserves at dest)
        - 70-89: Minimum fuel (less than 10% margin above reserves)
        - 50-69: Low fuel (less than 20% margin)
        - 0-49: Normal fuel status

        Args:
            callsign: Aircraft callsign
            current_fuel_lbs: Current fuel remaining
            reserve_fuel_lbs: Required final reserves
            trip_fuel_lbs: Planned trip fuel
            time_to_destination_min: Time to destination (for margin calc)

        Returns:
            FuelPriorityStatus with priority assessment
        """
        # Calculate fuel margin above reserves
        fuel_margin = current_fuel_lbs - trip_fuel_lbs - reserve_fuel_lbs

        # Calculate margin in minutes (assume average burn rate)
        # Use 5000 lbs/hr as average cruise burn for margin calculation
        avg_burn_rate = 5000.0  # lbs/hr
        fuel_margin_minutes = (fuel_margin / avg_burn_rate) * 60.0

        # Determine status
        is_emergency = fuel_margin < 0
        is_minimum = 0 <= fuel_margin < (reserve_fuel_lbs * 0.10)
        is_low = fuel_margin < (reserve_fuel_lbs * 0.20)

        # Calculate priority score
        if is_emergency:
            # Critical - less than reserves
            priority_score = 95.0
            requires_expedited = True
        elif is_minimum:
            # Minimum fuel - limited margin
            # Score 70-89 based on margin
            margin_ratio = fuel_margin / (reserve_fuel_lbs * 0.10)
            priority_score = 70.0 + (1.0 - margin_ratio) * 19.0
            requires_expedited = True
        elif is_low:
            # Low fuel - monitor
            margin_ratio = fuel_margin / (reserve_fuel_lbs * 0.20)
            priority_score = 50.0 + (1.0 - margin_ratio) * 19.0
            requires_expedited = False
        else:
            # Normal - adequate fuel
            priority_score = min(49.0, (fuel_margin / reserve_fuel_lbs) * 10.0)
            requires_expedited = False

        return FuelPriorityStatus(
            callsign=callsign,
            current_fuel_lbs=current_fuel_lbs,
            is_minimum_fuel=is_minimum or is_emergency,
            requires_expedited_taxi=requires_expedited,
            priority_score=priority_score,
            fuel_margin_minutes=fuel_margin_minutes
        )

    def estimate_total_ground_fuel(
        self,
        callsign: str,
        aircraft_type: str,
        taxi_out_distance_nm: Optional[float] = None,
        taxi_in_distance_nm: Optional[float] = None,
        hold_short_min: float = 0.0,
        deice_queue_min: float = 0.0,
        deice_treatment_min: float = 0.0,
        pushback_min: float = 5.0,
        edct_delay_min: float = 0.0,
        progressive_taxi: bool = False
    ) -> GroundFuelBurnEstimate:
        """Estimate total ground fuel burn for all phases.

        Comprehensive ground fuel calculation including all ground
        operations from gate departure to takeoff.

        Args:
            callsign: Aircraft callsign
            aircraft_type: ICAO aircraft type code
            taxi_out_distance_nm: Taxi out distance
            taxi_in_distance_nm: Taxi in distance
            hold_short_min: Time holding short of runway
            deice_queue_min: Time in deicing queue
            deice_treatment_min: Deicing treatment time
            pushback_min: Pushback duration
            edct_delay_min: EDCT/GDP delay time
            progressive_taxi: Use progressive taxi rates

        Returns:
            Complete ground fuel burn estimate
        """
        # Calculate each component
        taxi_out = self.calculate_taxi_fuel(
            aircraft_type,
            taxi_out_distance_nm,
            progressive_taxi
        )

        taxi_in = self.calculate_taxi_fuel(
            aircraft_type,
            taxi_in_distance_nm,
            progressive_taxi
        )

        hold_fuel = self.calculate_hold_fuel(aircraft_type, hold_short_min)

        deice_queue_fuel = 0.0
        deice_treatment_fuel = 0.0
        if deice_queue_min > 0 or deice_treatment_min > 0:
            deice_queue_fuel, deice_treatment_fuel = self.calculate_deice_fuel(
                aircraft_type,
                deice_queue_min,
                deice_treatment_min
            )

        pushback_fuel, idle_fuel = self.calculate_pushback_fuel(
            aircraft_type,
            pushback_min
        )

        edct_fuel = self.calculate_edct_delay_fuel(
            aircraft_type,
            edct_delay_min,
            hold_at_gate=True  # Assume at gate for EDCT delays
        )

        return GroundFuelBurnEstimate(
            callsign=callsign,
            aircraft_type=aircraft_type,
            taxi_out_fuel_lbs=taxi_out,
            taxi_in_fuel_lbs=taxi_in,
            hold_short_fuel_lbs=hold_fuel,
            deice_queue_fuel_lbs=deice_queue_fuel + deice_treatment_fuel,
            pushback_idle_fuel_lbs=pushback_fuel + idle_fuel,
            edct_delay_fuel_lbs=edct_fuel
        )


def create_ground_fuel_calculator() -> GroundFuelImpactCalculator:
    """Factory function to create ground fuel impact calculator.

    Returns:
        Configured GroundFuelImpactCalculator instance

    Example:
        >>> calc = create_ground_fuel_calculator()
        >>> estimate = calc.estimate_total_ground_fuel(
        ...     callsign="UAL123",
        ...     aircraft_type="B738",
        ...     taxi_out_distance_nm=2.5,
        ...     hold_short_min=3.0,
        ...     deice_queue_min=10.0,
        ...     deice_treatment_min=12.0
        ... )
        >>> print(f"Total ground fuel: {estimate.total_ground_fuel_lbs:.1f} lbs")
        >>>
        >>> priority = calc.get_fuel_priority(
        ...     callsign="UAL123",
        ...     current_fuel_lbs=15000.0,
        ...     reserve_fuel_lbs=4000.0,
        ...     trip_fuel_lbs=10500.0
        ... )
        >>> if priority.requires_expedited_taxi:
        ...     print(f"{priority.callsign} requires expedited taxi")
    """
    return GroundFuelImpactCalculator()
