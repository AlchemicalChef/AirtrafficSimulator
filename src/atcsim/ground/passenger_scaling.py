"""
Passenger Count Scaling for Ground Operations.

Calculates activity durations based on passenger count, aircraft type,
and special requirements like wheelchair assistance.

Gap Addressed:
    - Previously: Fixed activity durations regardless of load factor
    - Now: Dynamic durations scaled by passenger count

Research Basis:
    - Average boarding rate: 12-20 passengers/minute (jetbridge)
    - Average boarding rate: 8-12 passengers/minute (stairs)
    - Deplaning typically 25% faster than boarding
    - Wheelchair/special assistance: +2-5 minutes per passenger
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Dict, List, Optional, Any


class BoardingMethod(Enum):
    """Method of boarding passengers."""

    JETBRIDGE = auto()         # Standard jetbridge boarding
    SINGLE_JETBRIDGE = auto()  # Single jetbridge (rear or front only)
    DUAL_JETBRIDGE = auto()    # Dual jetbridges (widebody)
    STAIRS_FRONT = auto()      # Front stairs only
    STAIRS_REAR = auto()       # Rear stairs only
    STAIRS_BOTH = auto()       # Front and rear stairs
    BUS_REMOTE = auto()        # Bus to remote stand


class BoardingStrategy(Enum):
    """Passenger boarding strategy."""

    RANDOM = auto()            # First come, first served
    BACK_TO_FRONT = auto()     # Board rear sections first
    FRONT_TO_BACK = auto()     # Board front sections first (rare)
    WINDOW_MIDDLE_AISLE = auto()  # Window seats first, then middle, then aisle
    ZONE_BOARDING = auto()     # Board by numbered zones
    PREMIUM_FIRST = auto()     # Board premium cabins first


class AircraftCategory(Enum):
    """Aircraft size category for scaling."""

    REGIONAL = auto()          # < 70 seats (CRJ, ERJ)
    NARROW_BODY_SMALL = auto() # 70-130 seats (A319, B737-700)
    NARROW_BODY = auto()       # 130-180 seats (A320, B737-800)
    NARROW_BODY_LARGE = auto() # 180-220 seats (A321, B757)
    WIDE_BODY_SMALL = auto()   # 220-300 seats (B767, A330-200)
    WIDE_BODY = auto()         # 300-400 seats (B777, A350)
    WIDE_BODY_LARGE = auto()   # > 400 seats (A380, B747)


@dataclass
class AircraftCapacity:
    """Aircraft capacity configuration."""

    icao_type: str
    category: AircraftCategory
    total_seats: int
    economy_seats: int
    premium_seats: int = 0       # Business/first combined
    cargo_positions: int = 0    # Lower deck cargo positions
    door_count: int = 2         # Boarding door count
    aisle_count: int = 1        # Single or twin aisle

    @property
    def is_widebody(self) -> bool:
        """Check if aircraft is widebody."""
        return self.aisle_count > 1


@dataclass
class PassengerManifest:
    """Passenger manifest for a flight."""

    total_passengers: int = 0
    economy_passengers: int = 0
    premium_passengers: int = 0

    # Special requirements
    wheelchair_passengers: int = 0
    unaccompanied_minors: int = 0
    passengers_needing_assistance: int = 0

    # Checked baggage
    checked_bags: int = 0
    oversized_bags: int = 0
    priority_bags: int = 0

    # Connections
    connecting_passengers: int = 0
    transfer_bags: int = 0

    @property
    def load_factor(self) -> float:
        """Calculate load factor (requires aircraft capacity)."""
        return 0.0  # Set externally

    @property
    def has_special_assistance(self) -> bool:
        """Check if any passengers need special assistance."""
        return (
            self.wheelchair_passengers > 0 or
            self.unaccompanied_minors > 0 or
            self.passengers_needing_assistance > 0
        )


# =============================================================================
# Aircraft Capacity Database
# =============================================================================

# Common aircraft configurations (typical 2-class or all-economy)
AIRCRAFT_CAPACITIES: Dict[str, AircraftCapacity] = {
    # Regional jets
    "CRJ2": AircraftCapacity("CRJ2", AircraftCategory.REGIONAL, 50, 50, 0, 0, 1, 1),
    "CRJ7": AircraftCapacity("CRJ7", AircraftCategory.REGIONAL, 70, 66, 4, 0, 1, 1),
    "CRJ9": AircraftCapacity("CRJ9", AircraftCategory.REGIONAL, 90, 76, 12, 0, 1, 1),
    "E170": AircraftCapacity("E170", AircraftCategory.REGIONAL, 70, 64, 6, 0, 1, 1),
    "E175": AircraftCapacity("E175", AircraftCategory.REGIONAL, 76, 64, 12, 0, 1, 1),
    "E190": AircraftCapacity("E190", AircraftCategory.NARROW_BODY_SMALL, 100, 88, 12, 4, 2, 1),
    "E195": AircraftCapacity("E195", AircraftCategory.NARROW_BODY_SMALL, 124, 112, 12, 4, 2, 1),

    # Narrow body - small
    "A319": AircraftCapacity("A319", AircraftCategory.NARROW_BODY_SMALL, 124, 116, 8, 3, 2, 1),
    "B737": AircraftCapacity("B737", AircraftCategory.NARROW_BODY_SMALL, 126, 118, 8, 4, 2, 1),

    # Narrow body - standard
    "A320": AircraftCapacity("A320", AircraftCategory.NARROW_BODY, 150, 138, 12, 4, 2, 1),
    "A20N": AircraftCapacity("A20N", AircraftCategory.NARROW_BODY, 160, 144, 16, 4, 2, 1),
    "B738": AircraftCapacity("B738", AircraftCategory.NARROW_BODY, 162, 150, 12, 4, 2, 1),
    "B38M": AircraftCapacity("B38M", AircraftCategory.NARROW_BODY, 172, 160, 12, 4, 2, 1),

    # Narrow body - large
    "A321": AircraftCapacity("A321", AircraftCategory.NARROW_BODY_LARGE, 185, 170, 15, 5, 2, 1),
    "A21N": AircraftCapacity("A21N", AircraftCategory.NARROW_BODY_LARGE, 195, 180, 15, 5, 2, 1),
    "B752": AircraftCapacity("B752", AircraftCategory.NARROW_BODY_LARGE, 200, 183, 17, 6, 2, 1),
    "B753": AircraftCapacity("B753", AircraftCategory.NARROW_BODY_LARGE, 243, 220, 23, 8, 2, 1),

    # Wide body - small
    "B763": AircraftCapacity("B763", AircraftCategory.WIDE_BODY_SMALL, 218, 175, 43, 8, 2, 2),
    "A332": AircraftCapacity("A332", AircraftCategory.WIDE_BODY_SMALL, 247, 198, 49, 8, 2, 2),
    "A333": AircraftCapacity("A333", AircraftCategory.WIDE_BODY_SMALL, 277, 222, 55, 9, 2, 2),

    # Wide body - standard
    "B772": AircraftCapacity("B772", AircraftCategory.WIDE_BODY, 305, 244, 61, 10, 2, 2),
    "B773": AircraftCapacity("B773", AircraftCategory.WIDE_BODY, 365, 292, 73, 11, 2, 2),
    "B77W": AircraftCapacity("B77W", AircraftCategory.WIDE_BODY, 396, 317, 79, 11, 2, 2),
    "A359": AircraftCapacity("A359", AircraftCategory.WIDE_BODY, 325, 260, 65, 10, 2, 2),
    "A35K": AircraftCapacity("A35K", AircraftCategory.WIDE_BODY, 366, 293, 73, 11, 2, 2),
    "B788": AircraftCapacity("B788", AircraftCategory.WIDE_BODY_SMALL, 242, 194, 48, 9, 2, 2),
    "B789": AircraftCapacity("B789", AircraftCategory.WIDE_BODY, 290, 232, 58, 10, 2, 2),
    "B78X": AircraftCapacity("B78X", AircraftCategory.WIDE_BODY, 330, 264, 66, 10, 2, 2),

    # Wide body - large
    "B744": AircraftCapacity("B744", AircraftCategory.WIDE_BODY_LARGE, 416, 333, 83, 12, 3, 2),
    "B748": AircraftCapacity("B748", AircraftCategory.WIDE_BODY_LARGE, 467, 374, 93, 14, 3, 2),
    "A388": AircraftCapacity("A388", AircraftCategory.WIDE_BODY_LARGE, 525, 420, 105, 16, 4, 2),
}


def get_aircraft_capacity(icao_type: str) -> AircraftCapacity:
    """
    Get aircraft capacity, with fallback for unknown types.

    Args:
        icao_type: ICAO aircraft type code

    Returns:
        AircraftCapacity configuration
    """
    if icao_type in AIRCRAFT_CAPACITIES:
        return AIRCRAFT_CAPACITIES[icao_type]

    # Fallback based on type prefix
    if icao_type.startswith("A32"):
        return AIRCRAFT_CAPACITIES["A320"]
    elif icao_type.startswith("A33"):
        return AIRCRAFT_CAPACITIES["A332"]
    elif icao_type.startswith("A35"):
        return AIRCRAFT_CAPACITIES["A359"]
    elif icao_type.startswith("A38"):
        return AIRCRAFT_CAPACITIES["A388"]
    elif icao_type.startswith("B73"):
        return AIRCRAFT_CAPACITIES["B738"]
    elif icao_type.startswith("B75"):
        return AIRCRAFT_CAPACITIES["B752"]
    elif icao_type.startswith("B76"):
        return AIRCRAFT_CAPACITIES["B763"]
    elif icao_type.startswith("B77"):
        return AIRCRAFT_CAPACITIES["B773"]
    elif icao_type.startswith("B78"):
        return AIRCRAFT_CAPACITIES["B789"]
    elif icao_type.startswith("B74"):
        return AIRCRAFT_CAPACITIES["B744"]
    elif icao_type.startswith("CRJ"):
        return AIRCRAFT_CAPACITIES["CRJ7"]
    elif icao_type.startswith("E1"):
        return AIRCRAFT_CAPACITIES["E175"]

    # Default to narrow body
    return AircraftCapacity(icao_type, AircraftCategory.NARROW_BODY, 150, 138, 12, 4, 2, 1)


# =============================================================================
# Boarding Rate Calculations
# =============================================================================

# Boarding rates (passengers per minute) by method
BOARDING_RATES: Dict[BoardingMethod, float] = {
    BoardingMethod.JETBRIDGE: 15.0,          # Single jetbridge
    BoardingMethod.SINGLE_JETBRIDGE: 15.0,
    BoardingMethod.DUAL_JETBRIDGE: 25.0,     # Two jetbridges (widebody)
    BoardingMethod.STAIRS_FRONT: 10.0,
    BoardingMethod.STAIRS_REAR: 10.0,
    BoardingMethod.STAIRS_BOTH: 16.0,        # Front + rear stairs
    BoardingMethod.BUS_REMOTE: 8.0,          # Slowest method
}

# Strategy efficiency multipliers (how much strategy affects boarding time)
STRATEGY_MULTIPLIERS: Dict[BoardingStrategy, float] = {
    BoardingStrategy.RANDOM: 0.85,           # Slowest, lots of blocking
    BoardingStrategy.BACK_TO_FRONT: 0.95,    # Some improvement
    BoardingStrategy.FRONT_TO_BACK: 0.80,    # Worst strategy
    BoardingStrategy.WINDOW_MIDDLE_AISLE: 1.0,  # Most efficient
    BoardingStrategy.ZONE_BOARDING: 0.92,    # Moderate improvement
    BoardingStrategy.PREMIUM_FIRST: 0.90,    # Premium delays main cabin
}


def calculate_boarding_rate(
    method: BoardingMethod,
    strategy: BoardingStrategy = BoardingStrategy.ZONE_BOARDING,
    is_widebody: bool = False,
) -> float:
    """
    Calculate effective boarding rate.

    Args:
        method: Boarding method
        strategy: Boarding strategy
        is_widebody: Whether aircraft is widebody

    Returns:
        Effective boarding rate (passengers/minute)
    """
    base_rate = BOARDING_RATES.get(method, 15.0)
    efficiency = STRATEGY_MULTIPLIERS.get(strategy, 0.9)

    # Widebody twin-aisle is faster per passenger
    if is_widebody and method in {BoardingMethod.JETBRIDGE, BoardingMethod.DUAL_JETBRIDGE}:
        base_rate *= 1.15

    return base_rate * efficiency


def calculate_deplaning_rate(
    method: BoardingMethod,
    is_widebody: bool = False,
) -> float:
    """
    Calculate deplaning rate (faster than boarding).

    Deplaning is typically 20-30% faster than boarding because
    passengers don't need to find seats or stow luggage.

    Args:
        method: Boarding method
        is_widebody: Whether aircraft is widebody

    Returns:
        Deplaning rate (passengers/minute)
    """
    base_rate = BOARDING_RATES.get(method, 15.0)

    # Deplaning is faster
    base_rate *= 1.25

    if is_widebody:
        base_rate *= 1.1

    return base_rate


# =============================================================================
# Duration Calculations
# =============================================================================

@dataclass
class ScaledDurations:
    """Calculated durations for passenger-dependent activities."""

    deplaning_minutes: float = 0.0
    boarding_minutes: float = 0.0
    baggage_unload_minutes: float = 0.0
    baggage_load_minutes: float = 0.0
    catering_minutes: float = 0.0
    cleaning_minutes: float = 0.0

    # Special assistance time
    wheelchair_time_minutes: float = 0.0
    unaccompanied_minor_time_minutes: float = 0.0

    # Total overhead
    special_assistance_overhead: float = 0.0


def calculate_deplaning_time(
    passenger_count: int,
    aircraft_type: str,
    method: BoardingMethod = BoardingMethod.JETBRIDGE,
    wheelchair_count: int = 0,
) -> float:
    """
    Calculate deplaning time based on passenger count.

    Args:
        passenger_count: Number of passengers to deplane
        aircraft_type: ICAO aircraft type
        method: Boarding method
        wheelchair_count: Passengers needing wheelchair assistance

    Returns:
        Deplaning time in minutes
    """
    capacity = get_aircraft_capacity(aircraft_type)
    rate = calculate_deplaning_rate(method, capacity.is_widebody)

    # Base time from passenger flow
    base_time = passenger_count / rate

    # Minimum time for door operations
    min_time = 3.0  # Jetbridge positioning, door opening

    # Wheelchair passengers add time (typically deplaned last)
    wheelchair_time = wheelchair_count * 2.5  # ~2.5 min per wheelchair passenger

    return max(min_time, base_time) + wheelchair_time


def calculate_boarding_time(
    passenger_count: int,
    aircraft_type: str,
    method: BoardingMethod = BoardingMethod.JETBRIDGE,
    strategy: BoardingStrategy = BoardingStrategy.ZONE_BOARDING,
    wheelchair_count: int = 0,
    unaccompanied_minors: int = 0,
) -> float:
    """
    Calculate boarding time based on passenger count.

    Args:
        passenger_count: Number of passengers to board
        aircraft_type: ICAO aircraft type
        method: Boarding method
        strategy: Boarding strategy
        wheelchair_count: Passengers needing wheelchair preboarding
        unaccompanied_minors: Unaccompanied minors (need escort)

    Returns:
        Boarding time in minutes
    """
    capacity = get_aircraft_capacity(aircraft_type)
    rate = calculate_boarding_rate(method, strategy, capacity.is_widebody)

    # Base time from passenger flow
    base_time = passenger_count / rate

    # Minimum boarding time
    min_time = 5.0

    # Preboarding time for special assistance (done before main boarding)
    preboard_time = wheelchair_count * 3.0  # ~3 min per wheelchair
    preboard_time += unaccompanied_minors * 2.0  # ~2 min per UM

    # Final check and door closure
    door_close_time = 2.0

    return max(min_time, base_time) + preboard_time + door_close_time


def calculate_baggage_unload_time(
    bag_count: int,
    aircraft_type: str,
    has_bulk_cargo: bool = False,
) -> float:
    """
    Calculate baggage unload time.

    Args:
        bag_count: Number of checked bags
        aircraft_type: ICAO aircraft type
        has_bulk_cargo: Whether bulk cargo needs unloading

    Returns:
        Unload time in minutes
    """
    capacity = get_aircraft_capacity(aircraft_type)

    # Base rates (bags/minute)
    # Narrowbody uses belt loader: ~30 bags/minute
    # Widebody uses container: ~40 bags/minute (per loader)
    if capacity.is_widebody:
        rate = 40.0  # Bags per minute per ULD loader
        # Widebody typically has 2 loaders
        rate *= 2
    else:
        rate = 30.0  # Belt loader rate

    base_time = bag_count / rate

    # Minimum time for equipment setup
    min_time = 5.0

    # Bulk cargo adds time
    bulk_time = 5.0 if has_bulk_cargo else 0.0

    return max(min_time, base_time) + bulk_time


def calculate_baggage_load_time(
    bag_count: int,
    aircraft_type: str,
    priority_bags: int = 0,
    oversized_bags: int = 0,
) -> float:
    """
    Calculate baggage load time.

    Loading is slightly slower than unloading due to weight/balance
    considerations and proper stowage.

    Args:
        bag_count: Number of checked bags
        aircraft_type: ICAO aircraft type
        priority_bags: Priority/first class bags
        oversized_bags: Oversized/special bags

    Returns:
        Load time in minutes
    """
    capacity = get_aircraft_capacity(aircraft_type)

    if capacity.is_widebody:
        rate = 35.0 * 2  # Slightly slower than unload, 2 loaders
    else:
        rate = 25.0

    base_time = bag_count / rate

    # Minimum time
    min_time = 5.0

    # Oversized bags take longer
    oversized_time = oversized_bags * 0.5

    return max(min_time, base_time) + oversized_time


def calculate_catering_time(
    passenger_count: int,
    aircraft_type: str,
    is_international: bool = False,
    meal_service: str = "standard",  # "none", "snack", "standard", "full"
) -> float:
    """
    Calculate catering time based on passenger count and service level.

    Args:
        passenger_count: Number of passengers
        aircraft_type: ICAO aircraft type
        is_international: International flight (more provisions)
        meal_service: Level of meal service

    Returns:
        Catering time in minutes
    """
    capacity = get_aircraft_capacity(aircraft_type)

    # Base time depends on service level
    base_times = {
        "none": 5.0,      # Just trash removal
        "snack": 10.0,    # Light refresh
        "standard": 15.0,  # Normal catering
        "full": 25.0,     # Full meal service
    }
    base_time = base_times.get(meal_service, 15.0)

    # Scale by passenger count (more passengers = more carts)
    passenger_factor = math.sqrt(passenger_count / 150)  # Normalized to B738

    # International flights need more provisions
    if is_international:
        base_time *= 1.3

    # Widebody needs more time (more galleys)
    if capacity.is_widebody:
        base_time *= 1.25

    return base_time * passenger_factor


def calculate_cleaning_time(
    passenger_count: int,
    aircraft_type: str,
    is_overnight: bool = False,
    needs_deep_clean: bool = False,
) -> float:
    """
    Calculate cabin cleaning time.

    Args:
        passenger_count: Number of passengers (more mess)
        aircraft_type: ICAO aircraft type
        is_overnight: Overnight layover (more thorough cleaning)
        needs_deep_clean: Bio-hazard or special cleaning needed

    Returns:
        Cleaning time in minutes
    """
    capacity = get_aircraft_capacity(aircraft_type)

    # Base time by aircraft category
    category_times = {
        AircraftCategory.REGIONAL: 8.0,
        AircraftCategory.NARROW_BODY_SMALL: 10.0,
        AircraftCategory.NARROW_BODY: 12.0,
        AircraftCategory.NARROW_BODY_LARGE: 15.0,
        AircraftCategory.WIDE_BODY_SMALL: 20.0,
        AircraftCategory.WIDE_BODY: 25.0,
        AircraftCategory.WIDE_BODY_LARGE: 35.0,
    }
    base_time = category_times.get(capacity.category, 12.0)

    # Higher load factor = more mess
    if passenger_count > 0 and capacity.total_seats > 0:
        load_factor = passenger_count / capacity.total_seats
        mess_factor = 0.8 + (0.4 * load_factor)  # 0.8x to 1.2x
        base_time *= mess_factor

    # Overnight gets more thorough cleaning
    if is_overnight:
        base_time *= 1.5

    # Deep clean is much longer
    if needs_deep_clean:
        base_time *= 2.5

    return base_time


# =============================================================================
# Complete Duration Calculator
# =============================================================================

def calculate_all_scaled_durations(
    manifest: PassengerManifest,
    aircraft_type: str,
    boarding_method: BoardingMethod = BoardingMethod.JETBRIDGE,
    boarding_strategy: BoardingStrategy = BoardingStrategy.ZONE_BOARDING,
    is_international: bool = False,
    meal_service: str = "standard",
) -> ScaledDurations:
    """
    Calculate all passenger-scaled activity durations.

    Args:
        manifest: Passenger manifest
        aircraft_type: ICAO aircraft type
        boarding_method: How passengers board
        boarding_strategy: Boarding strategy
        is_international: International flight
        meal_service: Meal service level

    Returns:
        ScaledDurations with all calculated times
    """
    durations = ScaledDurations()

    # Deplaning
    durations.deplaning_minutes = calculate_deplaning_time(
        passenger_count=manifest.total_passengers,
        aircraft_type=aircraft_type,
        method=boarding_method,
        wheelchair_count=manifest.wheelchair_passengers,
    )

    # Boarding
    durations.boarding_minutes = calculate_boarding_time(
        passenger_count=manifest.total_passengers,
        aircraft_type=aircraft_type,
        method=boarding_method,
        strategy=boarding_strategy,
        wheelchair_count=manifest.wheelchair_passengers,
        unaccompanied_minors=manifest.unaccompanied_minors,
    )

    # Baggage
    durations.baggage_unload_minutes = calculate_baggage_unload_time(
        bag_count=manifest.checked_bags + manifest.transfer_bags,
        aircraft_type=aircraft_type,
    )

    durations.baggage_load_minutes = calculate_baggage_load_time(
        bag_count=manifest.checked_bags,
        aircraft_type=aircraft_type,
        oversized_bags=manifest.oversized_bags,
    )

    # Catering
    durations.catering_minutes = calculate_catering_time(
        passenger_count=manifest.total_passengers,
        aircraft_type=aircraft_type,
        is_international=is_international,
        meal_service=meal_service,
    )

    # Cleaning
    durations.cleaning_minutes = calculate_cleaning_time(
        passenger_count=manifest.total_passengers,
        aircraft_type=aircraft_type,
    )

    # Special assistance overhead
    durations.wheelchair_time_minutes = manifest.wheelchair_passengers * 3.0
    durations.unaccompanied_minor_time_minutes = manifest.unaccompanied_minors * 2.0
    durations.special_assistance_overhead = (
        durations.wheelchair_time_minutes +
        durations.unaccompanied_minor_time_minutes
    )

    return durations


# =============================================================================
# Factory Functions
# =============================================================================

def create_manifest(
    total_passengers: int,
    checked_bags: Optional[int] = None,
    wheelchair_passengers: int = 0,
    unaccompanied_minors: int = 0,
    connecting_passengers: int = 0,
    bags_per_passenger: float = 0.8,
) -> PassengerManifest:
    """
    Create a passenger manifest.

    Args:
        total_passengers: Total passenger count
        checked_bags: Checked bag count (estimated if None)
        wheelchair_passengers: Wheelchair passengers
        unaccompanied_minors: Unaccompanied minors
        connecting_passengers: Passengers connecting from other flights
        bags_per_passenger: Average bags per passenger (for estimation)

    Returns:
        PassengerManifest instance
    """
    # Estimate bags if not provided
    if checked_bags is None:
        checked_bags = int(total_passengers * bags_per_passenger)

    # Estimate transfer bags
    transfer_bags = int(connecting_passengers * bags_per_passenger)

    return PassengerManifest(
        total_passengers=total_passengers,
        economy_passengers=int(total_passengers * 0.9),
        premium_passengers=int(total_passengers * 0.1),
        wheelchair_passengers=wheelchair_passengers,
        unaccompanied_minors=unaccompanied_minors,
        passengers_needing_assistance=wheelchair_passengers + unaccompanied_minors,
        checked_bags=checked_bags,
        connecting_passengers=connecting_passengers,
        transfer_bags=transfer_bags,
    )


def estimate_passenger_count(
    aircraft_type: str,
    load_factor: float = 0.85,
) -> int:
    """
    Estimate passenger count from aircraft type and load factor.

    Args:
        aircraft_type: ICAO aircraft type
        load_factor: Expected load factor (0.0-1.0)

    Returns:
        Estimated passenger count
    """
    capacity = get_aircraft_capacity(aircraft_type)
    return int(capacity.total_seats * load_factor)
