"""Core fuel management module.

Implements fuel state tracking, burn calculations, and reserve requirements
per 14 CFR 91.167/91.169 and AIM 5-5-15.

Key regulatory requirements:
- 14 CFR 91.167: IFR fuel requirements (alternate + 45 min at normal cruise)
- 14 CFR 91.169: IFR flight plan weather requirements
- 14 CFR 121.639-645: Domestic/flag/supplemental fuel requirements
- AIM 5-5-15: Fuel advisory procedures (MINIMUM FUEL, MAYDAY FUEL)
"""

from dataclasses import dataclass, field
from datetime import timedelta
from enum import Enum, auto
from typing import Optional


class FlightPhase(Enum):
    """Flight phases for fuel burn calculation."""

    TAXI = auto()
    TAKEOFF = auto()
    CLIMB = auto()
    CRUISE = auto()
    DESCENT = auto()
    APPROACH = auto()
    LANDING = auto()
    HOLDING = auto()


class FuelStatus(Enum):
    """Fuel status levels per AIM 5-5-15."""

    NORMAL = auto()  # No fuel concern
    MONITOR = auto()  # Below planned, monitoring
    MINIMUM_FUEL = auto()  # Cannot accept delay (advisory, not emergency)
    EMERGENCY_FUEL = auto()  # Immediate priority required (MAYDAY)


class FlightType(Enum):
    """Type of flight for reserve requirements."""

    DOMESTIC = auto()  # 30 min final reserve
    INTERNATIONAL = auto()  # 45 min final reserve
    PART_121 = auto()  # Part 121 requirements


@dataclass
class FuelState:
    """Current fuel state of an aircraft.

    Tracks real-time fuel quantities and consumption.
    """

    fuel_remaining_lbs: float = 0.0
    fuel_capacity_lbs: float = 0.0
    fuel_flow_lbs_hr: float = 0.0
    fuel_used_lbs: float = 0.0

    # Endurance tracking
    endurance_remaining_hr: float = 0.0

    def update(self, elapsed_hours: float) -> None:
        """Update fuel state based on elapsed time.

        Args:
            elapsed_hours: Time elapsed since last update
        """
        fuel_burned = self.fuel_flow_lbs_hr * elapsed_hours
        self.fuel_used_lbs += fuel_burned
        self.fuel_remaining_lbs = max(0.0, self.fuel_remaining_lbs - fuel_burned)

        # Update endurance
        if self.fuel_flow_lbs_hr > 0:
            self.endurance_remaining_hr = self.fuel_remaining_lbs / self.fuel_flow_lbs_hr
        else:
            self.endurance_remaining_hr = float('inf')

    def get_endurance_minutes(self) -> float:
        """Get remaining endurance in minutes."""
        if self.fuel_flow_lbs_hr > 0:
            return (self.fuel_remaining_lbs / self.fuel_flow_lbs_hr) * 60
        return float('inf')

    def get_fuel_percent(self) -> float:
        """Get fuel remaining as percentage of capacity."""
        if self.fuel_capacity_lbs > 0:
            return (self.fuel_remaining_lbs / self.fuel_capacity_lbs) * 100
        return 0.0


@dataclass
class FuelPlan:
    """Fuel plan for a flight.

    Per 14 CFR 91.167, IFR flights require:
    - Trip fuel (to destination)
    - Alternate fuel (if required)
    - Reserve fuel (45 min at normal cruise)
    - Contingency (typically 5% of trip)
    """

    trip_fuel_lbs: float = 0.0
    alternate_fuel_lbs: float = 0.0
    reserve_fuel_lbs: float = 0.0  # Final reserve (30/45 min)
    contingency_fuel_lbs: float = 0.0  # 5% of trip
    taxi_fuel_lbs: float = 0.0
    extra_fuel_lbs: float = 0.0  # Discretionary

    flight_type: FlightType = FlightType.DOMESTIC

    @property
    def minimum_required_lbs(self) -> float:
        """Minimum fuel required per 14 CFR."""
        return (
            self.trip_fuel_lbs
            + self.alternate_fuel_lbs
            + self.reserve_fuel_lbs
        )

    @property
    def planned_ramp_fuel_lbs(self) -> float:
        """Total planned fuel at gate."""
        return (
            self.trip_fuel_lbs
            + self.alternate_fuel_lbs
            + self.reserve_fuel_lbs
            + self.contingency_fuel_lbs
            + self.taxi_fuel_lbs
            + self.extra_fuel_lbs
        )

    @property
    def planned_takeoff_fuel_lbs(self) -> float:
        """Planned fuel at takeoff (after taxi)."""
        return self.planned_ramp_fuel_lbs - self.taxi_fuel_lbs


# Fuel burn rates by aircraft type (lbs/hr)
# Format: {aircraft_type: {phase: burn_rate_lbs_hr}}
FUEL_BURN_RATES: dict[str, dict[FlightPhase, float]] = {
    # Regional jets
    "CRJ2": {
        FlightPhase.TAXI: 800,
        FlightPhase.TAKEOFF: 3500,
        FlightPhase.CLIMB: 2500,
        FlightPhase.CRUISE: 1800,
        FlightPhase.DESCENT: 1200,
        FlightPhase.APPROACH: 1500,
        FlightPhase.LANDING: 800,
        FlightPhase.HOLDING: 2000,
    },
    "CRJ7": {
        FlightPhase.TAXI: 850,
        FlightPhase.TAKEOFF: 4000,
        FlightPhase.CLIMB: 2800,
        FlightPhase.CRUISE: 2100,
        FlightPhase.DESCENT: 1400,
        FlightPhase.APPROACH: 1700,
        FlightPhase.LANDING: 850,
        FlightPhase.HOLDING: 2300,
    },
    "CRJ9": {
        FlightPhase.TAXI: 900,
        FlightPhase.TAKEOFF: 4200,
        FlightPhase.CLIMB: 3000,
        FlightPhase.CRUISE: 2300,
        FlightPhase.DESCENT: 1500,
        FlightPhase.APPROACH: 1800,
        FlightPhase.LANDING: 900,
        FlightPhase.HOLDING: 2500,
    },
    "E170": {
        FlightPhase.TAXI: 850,
        FlightPhase.TAKEOFF: 3800,
        FlightPhase.CLIMB: 2700,
        FlightPhase.CRUISE: 2000,
        FlightPhase.DESCENT: 1300,
        FlightPhase.APPROACH: 1600,
        FlightPhase.LANDING: 850,
        FlightPhase.HOLDING: 2200,
    },
    "E175": {
        FlightPhase.TAXI: 900,
        FlightPhase.TAKEOFF: 4000,
        FlightPhase.CLIMB: 2900,
        FlightPhase.CRUISE: 2200,
        FlightPhase.DESCENT: 1400,
        FlightPhase.APPROACH: 1700,
        FlightPhase.LANDING: 900,
        FlightPhase.HOLDING: 2400,
    },
    "E190": {
        FlightPhase.TAXI: 950,
        FlightPhase.TAKEOFF: 4500,
        FlightPhase.CLIMB: 3200,
        FlightPhase.CRUISE: 2500,
        FlightPhase.DESCENT: 1600,
        FlightPhase.APPROACH: 1900,
        FlightPhase.LANDING: 950,
        FlightPhase.HOLDING: 2700,
    },

    # Narrow-body
    "A319": {
        FlightPhase.TAXI: 1100,
        FlightPhase.TAKEOFF: 6000,
        FlightPhase.CLIMB: 5000,
        FlightPhase.CRUISE: 4200,
        FlightPhase.DESCENT: 2200,
        FlightPhase.APPROACH: 2800,
        FlightPhase.LANDING: 1100,
        FlightPhase.HOLDING: 4500,
    },
    "A320": {
        FlightPhase.TAXI: 1200,
        FlightPhase.TAKEOFF: 6500,
        FlightPhase.CLIMB: 5500,
        FlightPhase.CRUISE: 4800,
        FlightPhase.DESCENT: 2500,
        FlightPhase.APPROACH: 3000,
        FlightPhase.LANDING: 1200,
        FlightPhase.HOLDING: 5000,
    },
    "A321": {
        FlightPhase.TAXI: 1300,
        FlightPhase.TAKEOFF: 7000,
        FlightPhase.CLIMB: 6000,
        FlightPhase.CRUISE: 5300,
        FlightPhase.DESCENT: 2800,
        FlightPhase.APPROACH: 3300,
        FlightPhase.LANDING: 1300,
        FlightPhase.HOLDING: 5500,
    },
    "A20N": {  # A320neo
        FlightPhase.TAXI: 1100,
        FlightPhase.TAKEOFF: 6000,
        FlightPhase.CLIMB: 5000,
        FlightPhase.CRUISE: 4300,
        FlightPhase.DESCENT: 2300,
        FlightPhase.APPROACH: 2800,
        FlightPhase.LANDING: 1100,
        FlightPhase.HOLDING: 4500,
    },
    "B737": {
        FlightPhase.TAXI: 1200,
        FlightPhase.TAKEOFF: 6200,
        FlightPhase.CLIMB: 5300,
        FlightPhase.CRUISE: 4500,
        FlightPhase.DESCENT: 2400,
        FlightPhase.APPROACH: 2900,
        FlightPhase.LANDING: 1200,
        FlightPhase.HOLDING: 4800,
    },
    "B738": {
        FlightPhase.TAXI: 1300,
        FlightPhase.TAKEOFF: 6800,
        FlightPhase.CLIMB: 5800,
        FlightPhase.CRUISE: 5100,
        FlightPhase.DESCENT: 2700,
        FlightPhase.APPROACH: 3200,
        FlightPhase.LANDING: 1300,
        FlightPhase.HOLDING: 5300,
    },
    "B739": {
        FlightPhase.TAXI: 1400,
        FlightPhase.TAKEOFF: 7200,
        FlightPhase.CLIMB: 6200,
        FlightPhase.CRUISE: 5500,
        FlightPhase.DESCENT: 2900,
        FlightPhase.APPROACH: 3400,
        FlightPhase.LANDING: 1400,
        FlightPhase.HOLDING: 5700,
    },
    "B37M": {  # 737 MAX 8
        FlightPhase.TAXI: 1200,
        FlightPhase.TAKEOFF: 6300,
        FlightPhase.CLIMB: 5400,
        FlightPhase.CRUISE: 4700,
        FlightPhase.DESCENT: 2500,
        FlightPhase.APPROACH: 3000,
        FlightPhase.LANDING: 1200,
        FlightPhase.HOLDING: 4900,
    },

    # Wide-body
    "B763": {
        FlightPhase.TAXI: 2000,
        FlightPhase.TAKEOFF: 12000,
        FlightPhase.CLIMB: 10000,
        FlightPhase.CRUISE: 8500,
        FlightPhase.DESCENT: 4500,
        FlightPhase.APPROACH: 5500,
        FlightPhase.LANDING: 2000,
        FlightPhase.HOLDING: 9000,
    },
    "B764": {
        FlightPhase.TAXI: 2200,
        FlightPhase.TAKEOFF: 13000,
        FlightPhase.CLIMB: 11000,
        FlightPhase.CRUISE: 9500,
        FlightPhase.DESCENT: 5000,
        FlightPhase.APPROACH: 6000,
        FlightPhase.LANDING: 2200,
        FlightPhase.HOLDING: 10000,
    },
    "B772": {
        FlightPhase.TAXI: 2500,
        FlightPhase.TAKEOFF: 15000,
        FlightPhase.CLIMB: 13000,
        FlightPhase.CRUISE: 11500,
        FlightPhase.DESCENT: 6000,
        FlightPhase.APPROACH: 7000,
        FlightPhase.LANDING: 2500,
        FlightPhase.HOLDING: 12000,
    },
    "B773": {
        FlightPhase.TAXI: 2800,
        FlightPhase.TAKEOFF: 16500,
        FlightPhase.CLIMB: 14500,
        FlightPhase.CRUISE: 12800,
        FlightPhase.DESCENT: 6800,
        FlightPhase.APPROACH: 8000,
        FlightPhase.LANDING: 2800,
        FlightPhase.HOLDING: 13500,
    },
    "B77W": {  # 777-300ER
        FlightPhase.TAXI: 3000,
        FlightPhase.TAKEOFF: 18000,
        FlightPhase.CLIMB: 16000,
        FlightPhase.CRUISE: 14500,
        FlightPhase.DESCENT: 8000,
        FlightPhase.APPROACH: 9000,
        FlightPhase.LANDING: 3000,
        FlightPhase.HOLDING: 15000,
    },
    "B788": {
        FlightPhase.TAXI: 2200,
        FlightPhase.TAKEOFF: 13000,
        FlightPhase.CLIMB: 11000,
        FlightPhase.CRUISE: 9800,
        FlightPhase.DESCENT: 5200,
        FlightPhase.APPROACH: 6200,
        FlightPhase.LANDING: 2200,
        FlightPhase.HOLDING: 10500,
    },
    "B789": {
        FlightPhase.TAXI: 2400,
        FlightPhase.TAKEOFF: 14500,
        FlightPhase.CLIMB: 12500,
        FlightPhase.CRUISE: 11000,
        FlightPhase.DESCENT: 5800,
        FlightPhase.APPROACH: 7000,
        FlightPhase.LANDING: 2400,
        FlightPhase.HOLDING: 11800,
    },
    "A332": {
        FlightPhase.TAXI: 2300,
        FlightPhase.TAKEOFF: 13500,
        FlightPhase.CLIMB: 11500,
        FlightPhase.CRUISE: 10000,
        FlightPhase.DESCENT: 5300,
        FlightPhase.APPROACH: 6300,
        FlightPhase.LANDING: 2300,
        FlightPhase.HOLDING: 10800,
    },
    "A333": {
        FlightPhase.TAXI: 2500,
        FlightPhase.TAKEOFF: 14500,
        FlightPhase.CLIMB: 12500,
        FlightPhase.CRUISE: 11000,
        FlightPhase.DESCENT: 5800,
        FlightPhase.APPROACH: 7000,
        FlightPhase.LANDING: 2500,
        FlightPhase.HOLDING: 11800,
    },
    "A359": {  # A350-900
        FlightPhase.TAXI: 2200,
        FlightPhase.TAKEOFF: 13000,
        FlightPhase.CLIMB: 11000,
        FlightPhase.CRUISE: 9500,
        FlightPhase.DESCENT: 5000,
        FlightPhase.APPROACH: 6000,
        FlightPhase.LANDING: 2200,
        FlightPhase.HOLDING: 10200,
    },
    "A35K": {  # A350-1000
        FlightPhase.TAXI: 2500,
        FlightPhase.TAKEOFF: 15000,
        FlightPhase.CLIMB: 13000,
        FlightPhase.CRUISE: 11200,
        FlightPhase.DESCENT: 5900,
        FlightPhase.APPROACH: 7100,
        FlightPhase.LANDING: 2500,
        FlightPhase.HOLDING: 12000,
    },
    "A388": {  # A380
        FlightPhase.TAXI: 4000,
        FlightPhase.TAKEOFF: 25000,
        FlightPhase.CLIMB: 22000,
        FlightPhase.CRUISE: 19000,
        FlightPhase.DESCENT: 10000,
        FlightPhase.APPROACH: 12000,
        FlightPhase.LANDING: 4000,
        FlightPhase.HOLDING: 20000,
    },
}

# Default burn rate for unknown types (narrow-body average)
DEFAULT_BURN_RATES: dict[FlightPhase, float] = {
    FlightPhase.TAXI: 1200,
    FlightPhase.TAKEOFF: 6500,
    FlightPhase.CLIMB: 5500,
    FlightPhase.CRUISE: 4800,
    FlightPhase.DESCENT: 2500,
    FlightPhase.APPROACH: 3000,
    FlightPhase.LANDING: 1200,
    FlightPhase.HOLDING: 5000,
}

# Fuel capacity by aircraft type (lbs)
FUEL_CAPACITY: dict[str, float] = {
    "CRJ2": 13275,
    "CRJ7": 19600,
    "CRJ9": 19600,
    "E170": 20500,
    "E175": 20500,
    "E190": 28000,
    "A319": 41000,
    "A320": 42000,
    "A321": 48000,
    "A20N": 44000,
    "B737": 35000,
    "B738": 46000,
    "B739": 54500,
    "B37M": 47000,
    "B763": 90000,
    "B764": 115000,
    "B772": 180000,
    "B773": 175000,
    "B77W": 320000,
    "B788": 220000,
    "B789": 250000,
    "A332": 170000,
    "A333": 220000,
    "A359": 225000,
    "A35K": 265000,
    "A388": 560000,
}

DEFAULT_FUEL_CAPACITY = 45000  # lbs


def get_fuel_burn_rate(aircraft_type: str, phase: FlightPhase) -> float:
    """Get fuel burn rate for aircraft type and phase.

    Args:
        aircraft_type: ICAO aircraft type code
        phase: Current flight phase

    Returns:
        Fuel burn rate in lbs/hr
    """
    rates = FUEL_BURN_RATES.get(aircraft_type, DEFAULT_BURN_RATES)
    return rates.get(phase, DEFAULT_BURN_RATES[phase])


def get_fuel_capacity(aircraft_type: str) -> float:
    """Get fuel tank capacity for aircraft type.

    Args:
        aircraft_type: ICAO aircraft type code

    Returns:
        Fuel capacity in lbs
    """
    return FUEL_CAPACITY.get(aircraft_type, DEFAULT_FUEL_CAPACITY)


def calculate_fuel_burn(
    aircraft_type: str,
    phase: FlightPhase,
    duration_minutes: float
) -> float:
    """Calculate fuel burned for a duration in a phase.

    Args:
        aircraft_type: ICAO aircraft type code
        phase: Flight phase
        duration_minutes: Time in phase

    Returns:
        Fuel burned in lbs
    """
    rate = get_fuel_burn_rate(aircraft_type, phase)
    return rate * (duration_minutes / 60.0)


def calculate_trip_fuel(
    aircraft_type: str,
    distance_nm: float,
    cruise_altitude_ft: float = 35000,
    headwind_kt: float = 0.0
) -> float:
    """Estimate trip fuel for a flight.

    Simplified calculation using average phases.

    Args:
        aircraft_type: ICAO aircraft type code
        distance_nm: Great circle distance
        cruise_altitude_ft: Cruise altitude
        headwind_kt: Headwind component (negative = tailwind)

    Returns:
        Estimated trip fuel in lbs
    """
    # Estimate cruise speed (simplified)
    cruise_speeds = {
        "CRJ2": 450, "CRJ7": 460, "CRJ9": 460,
        "E170": 470, "E175": 470, "E190": 480,
        "A319": 450, "A320": 450, "A321": 450, "A20N": 450,
        "B737": 455, "B738": 455, "B739": 455, "B37M": 455,
        "B763": 480, "B764": 480,
        "B772": 490, "B773": 490, "B77W": 490,
        "B788": 490, "B789": 490,
        "A332": 480, "A333": 480, "A359": 490, "A35K": 490,
        "A388": 480,
    }

    cruise_speed = cruise_speeds.get(aircraft_type, 460)
    ground_speed = cruise_speed - headwind_kt

    # Calculate phase times (simplified)
    # Climb: ~25 min, Descent: ~20 min, rest is cruise
    climb_min = 25.0
    descent_min = 20.0

    # Distance covered in climb/descent (rough estimate)
    climb_descent_dist = 150  # nm

    cruise_dist = max(0, distance_nm - climb_descent_dist)
    cruise_min = (cruise_dist / ground_speed) * 60 if ground_speed > 0 else 0

    # Calculate fuel for each phase
    climb_fuel = calculate_fuel_burn(aircraft_type, FlightPhase.CLIMB, climb_min)
    cruise_fuel = calculate_fuel_burn(aircraft_type, FlightPhase.CRUISE, cruise_min)
    descent_fuel = calculate_fuel_burn(aircraft_type, FlightPhase.DESCENT, descent_min)

    return climb_fuel + cruise_fuel + descent_fuel


def calculate_reserve_fuel(
    aircraft_type: str,
    flight_type: FlightType = FlightType.DOMESTIC
) -> float:
    """Calculate required reserve fuel.

    Per 14 CFR 91.167:
    - 45 minutes at normal cruise

    Args:
        aircraft_type: ICAO aircraft type code
        flight_type: Type of flight

    Returns:
        Required reserve fuel in lbs
    """
    cruise_rate = get_fuel_burn_rate(aircraft_type, FlightPhase.CRUISE)

    if flight_type == FlightType.INTERNATIONAL:
        # 45 minutes for international per 14 CFR 91.167
        return cruise_rate * 0.75
    elif flight_type == FlightType.PART_121:
        # 45 minutes final reserve for Part 121 per 14 CFR 121.639
        return cruise_rate * 0.75
    else:
        # 30 minutes for VFR domestic day per 14 CFR 91.151
        return cruise_rate * 0.5


def calculate_alternate_fuel(
    aircraft_type: str,
    alternate_distance_nm: float
) -> float:
    """Calculate fuel to fly to alternate airport.

    Args:
        aircraft_type: ICAO aircraft type code
        alternate_distance_nm: Distance to alternate

    Returns:
        Alternate fuel in lbs
    """
    return calculate_trip_fuel(aircraft_type, alternate_distance_nm)


def check_fuel_status(
    current_fuel: float,
    required_reserves: float,
    time_to_destination_min: float,
    fuel_flow_lbs_hr: float
) -> FuelStatus:
    """Check fuel status and determine advisory level.

    Per AIM 5-5-15:
    - MINIMUM FUEL: Cannot accept delay
    - MAYDAY FUEL: Immediate landing required

    Args:
        current_fuel: Current fuel remaining (lbs)
        required_reserves: Required reserve fuel (lbs)
        time_to_destination_min: Time to destination
        fuel_flow_lbs_hr: Current burn rate

    Returns:
        FuelStatus level
    """
    # Calculate fuel at destination
    fuel_to_dest = fuel_flow_lbs_hr * (time_to_destination_min / 60.0)
    fuel_at_dest = current_fuel - fuel_to_dest

    # Emergency: Less than final reserve at destination
    if fuel_at_dest < required_reserves:
        return FuelStatus.EMERGENCY_FUEL

    # Minimum fuel: Less than 10% margin above reserves
    margin_threshold = required_reserves * 1.10
    if fuel_at_dest < margin_threshold:
        return FuelStatus.MINIMUM_FUEL

    # Monitor: Less than 20% margin
    monitor_threshold = required_reserves * 1.20
    if fuel_at_dest < monitor_threshold:
        return FuelStatus.MONITOR

    return FuelStatus.NORMAL


def estimate_fuel_at_destination(
    current_fuel: float,
    distance_remaining_nm: float,
    ground_speed_kt: float,
    fuel_flow_lbs_hr: float
) -> float:
    """Estimate fuel remaining at destination.

    Args:
        current_fuel: Current fuel (lbs)
        distance_remaining_nm: Distance to destination
        ground_speed_kt: Current ground speed
        fuel_flow_lbs_hr: Current fuel flow

    Returns:
        Estimated fuel at destination (lbs)
    """
    if ground_speed_kt <= 0:
        return 0.0

    time_to_dest_hr = distance_remaining_nm / ground_speed_kt
    fuel_to_burn = fuel_flow_lbs_hr * time_to_dest_hr

    return max(0.0, current_fuel - fuel_to_burn)


def create_fuel_plan(
    aircraft_type: str,
    trip_distance_nm: float,
    alternate_distance_nm: float = 100.0,
    flight_type: FlightType = FlightType.DOMESTIC,
    taxi_time_min: float = 15.0,
    extra_fuel_lbs: float = 0.0
) -> FuelPlan:
    """Create a complete fuel plan for a flight.

    Args:
        aircraft_type: ICAO aircraft type code
        trip_distance_nm: Distance to destination
        alternate_distance_nm: Distance to alternate airport
        flight_type: Type of flight
        taxi_time_min: Expected taxi time
        extra_fuel_lbs: Additional discretionary fuel

    Returns:
        Complete FuelPlan
    """
    trip_fuel = calculate_trip_fuel(aircraft_type, trip_distance_nm)
    alternate_fuel = calculate_alternate_fuel(aircraft_type, alternate_distance_nm)
    reserve_fuel = calculate_reserve_fuel(aircraft_type, flight_type)
    contingency_fuel = trip_fuel * 0.10  # 10% contingency per 14 CFR 121.639
    taxi_fuel = calculate_fuel_burn(aircraft_type, FlightPhase.TAXI, taxi_time_min)

    return FuelPlan(
        trip_fuel_lbs=trip_fuel,
        alternate_fuel_lbs=alternate_fuel,
        reserve_fuel_lbs=reserve_fuel,
        contingency_fuel_lbs=contingency_fuel,
        taxi_fuel_lbs=taxi_fuel,
        extra_fuel_lbs=extra_fuel_lbs,
        flight_type=flight_type
    )


def create_fuel_state(
    aircraft_type: str,
    fuel_lbs: Optional[float] = None,
    phase: FlightPhase = FlightPhase.TAXI
) -> FuelState:
    """Create initial fuel state.

    Args:
        aircraft_type: ICAO aircraft type code
        fuel_lbs: Initial fuel (None = full tanks)
        phase: Initial flight phase

    Returns:
        FuelState instance
    """
    capacity = get_fuel_capacity(aircraft_type)
    initial_fuel = fuel_lbs if fuel_lbs is not None else capacity
    flow_rate = get_fuel_burn_rate(aircraft_type, phase)

    return FuelState(
        fuel_remaining_lbs=initial_fuel,
        fuel_capacity_lbs=capacity,
        fuel_flow_lbs_hr=flow_rate,
        fuel_used_lbs=0.0,
        endurance_remaining_hr=initial_fuel / flow_rate if flow_rate > 0 else float('inf')
    )
