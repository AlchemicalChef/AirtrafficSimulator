"""Multi-tank fuel system with crossfeed and transfer capabilities.

Implements realistic fuel tank management for aircraft with multiple fuel tanks,
including center tanks, main tanks, auxiliary tanks, and fuel transfer systems.

Key concepts:
- Tank configuration varies by aircraft type
- Fuel burn sequence typically: center -> mains -> aux
- Crossfeed allows fuel from one side to feed opposite engine
- Fuel transfer maintains lateral balance
- Tank arm affects center of gravity position

Regulatory references:
- 14 CFR 25.951-959: Fuel system requirements
- Aircraft Flight Manual fuel system procedures
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Optional

logger = logging.getLogger(__name__)


class TankType(Enum):
    """Aircraft fuel tank types."""

    CENTER = auto()  # Center/fuselage tank
    LEFT_MAIN = auto()  # Left wing main tank
    RIGHT_MAIN = auto()  # Right wing main tank
    LEFT_AUX = auto()  # Left wing auxiliary tank
    RIGHT_AUX = auto()  # Right wing auxiliary tank


@dataclass
class FuelTank:
    """Individual fuel tank specification.

    Represents a single fuel tank with its capacity, current fuel,
    and position for weight and balance calculations.

    Attributes:
        tank_id: Unique identifier for this tank
        tank_type: Type/location of tank
        capacity_lbs: Maximum fuel capacity
        current_fuel_lbs: Current fuel quantity
        arm_inches: Longitudinal distance from datum (for CG calc)
    """

    tank_id: str
    tank_type: TankType
    capacity_lbs: float
    current_fuel_lbs: float = 0.0
    arm_inches: float = 0.0  # Distance from aircraft datum

    def get_fuel_percent(self) -> float:
        """Get fuel quantity as percentage of capacity."""
        if self.capacity_lbs > 0:
            return (self.current_fuel_lbs / self.capacity_lbs) * 100
        return 0.0

    def add_fuel(self, fuel_lbs: float) -> float:
        """Add fuel to tank.

        Args:
            fuel_lbs: Amount of fuel to add

        Returns:
            Amount actually added (limited by capacity)
        """
        available_capacity = self.capacity_lbs - self.current_fuel_lbs
        fuel_added = min(fuel_lbs, available_capacity)
        self.current_fuel_lbs += fuel_added
        return fuel_added

    def remove_fuel(self, fuel_lbs: float) -> float:
        """Remove fuel from tank.

        Args:
            fuel_lbs: Amount of fuel to remove

        Returns:
            Amount actually removed (limited by current fuel)
        """
        fuel_removed = min(fuel_lbs, self.current_fuel_lbs)
        self.current_fuel_lbs -= fuel_removed
        return fuel_removed

    def is_empty(self) -> bool:
        """Check if tank is empty (within tolerance)."""
        return self.current_fuel_lbs < 1.0  # 1 lb tolerance

    def is_full(self) -> bool:
        """Check if tank is full (within tolerance)."""
        return self.current_fuel_lbs >= (self.capacity_lbs - 1.0)


@dataclass
class FuelTransfer:
    """Fuel transfer operation between tanks.

    Represents an active fuel transfer, typically used for:
    - Maintaining lateral balance
    - Managing center of gravity
    - Emergency fuel routing

    Attributes:
        from_tank: Source tank ID
        to_tank: Destination tank ID
        rate_lbs_min: Transfer rate in lbs/minute
        target_quantity_lbs: Stop transfer when reached
    """

    from_tank: str
    to_tank: str
    rate_lbs_min: float
    target_quantity_lbs: Optional[float] = None


@dataclass
class FuelTankSystem:
    """Multi-tank fuel system manager.

    Manages multiple fuel tanks with realistic fuel sequencing,
    crossfeed, and transfer capabilities.

    Typical fuel burn sequence:
    1. Center tank (if equipped) - reduces structural stress
    2. Main tanks (left/right) - primary wing tanks
    3. Auxiliary tanks (if equipped) - extended range

    Example:
        >>> system = create_fuel_tank_system("B77W")
        >>> system.get_total_fuel()
        320000.0
        >>> system.burn_fuel(1000.0)  # Burns from center tank first
        >>> system.enable_crossfeed()
        >>> imbalance = system.get_lateral_imbalance()

    Attributes:
        aircraft_type: ICAO aircraft type code
        tanks: Dictionary of fuel tanks by tank_id
        active_transfer: Current fuel transfer operation
        crossfeed_enabled: Whether crossfeed is active
        burn_sequence: Order in which to burn fuel
    """

    aircraft_type: str
    tanks: dict[str, FuelTank] = field(default_factory=dict)
    active_transfer: Optional[FuelTransfer] = None
    crossfeed_enabled: bool = False
    burn_sequence: list[str] = field(default_factory=list)

    def get_total_fuel(self) -> float:
        """Get total fuel across all tanks."""
        return sum(tank.current_fuel_lbs for tank in self.tanks.values())

    def get_tank_fuel(self, tank_id: str) -> float:
        """Get fuel quantity in specific tank.

        Args:
            tank_id: Tank identifier

        Returns:
            Fuel in lbs (0 if tank not found)
        """
        tank = self.tanks.get(tank_id)
        return tank.current_fuel_lbs if tank else 0.0

    def get_lateral_imbalance(self) -> float:
        """Calculate lateral fuel imbalance.

        Returns:
            Difference in lbs (positive = left heavy, negative = right heavy)
        """
        left_fuel = sum(
            tank.current_fuel_lbs
            for tank in self.tanks.values()
            if tank.tank_type in (TankType.LEFT_MAIN, TankType.LEFT_AUX)
        )

        right_fuel = sum(
            tank.current_fuel_lbs
            for tank in self.tanks.values()
            if tank.tank_type in (TankType.RIGHT_MAIN, TankType.RIGHT_AUX)
        )

        return left_fuel - right_fuel

    def get_fuel_moment(self) -> float:
        """Calculate total fuel moment for CG calculation.

        Returns:
            Fuel moment in lb-in
        """
        return sum(
            tank.current_fuel_lbs * tank.arm_inches
            for tank in self.tanks.values()
        )

    def burn_fuel(self, fuel_lbs: float) -> dict[str, float]:
        """Burn fuel from tanks following proper sequence.

        Burns fuel according to the defined burn sequence, typically:
        1. Center tank first (structural reasons)
        2. Main tanks symmetrically
        3. Auxiliary tanks last

        Args:
            fuel_lbs: Total fuel to burn

        Returns:
            Dictionary mapping tank_id to fuel burned from that tank
        """
        fuel_burned_by_tank: dict[str, float] = {}
        remaining_to_burn = fuel_lbs

        # Follow burn sequence
        for tank_id in self.burn_sequence:
            if remaining_to_burn <= 0:
                break

            tank = self.tanks.get(tank_id)
            if not tank or tank.is_empty():
                continue

            # Burn from this tank
            fuel_from_tank = tank.remove_fuel(remaining_to_burn)
            fuel_burned_by_tank[tank_id] = fuel_from_tank
            remaining_to_burn -= fuel_from_tank

        # If crossfeed enabled and sequence exhausted, allow burning from any tank
        if remaining_to_burn > 0 and self.crossfeed_enabled:
            for tank in self.tanks.values():
                if remaining_to_burn <= 0:
                    break

                if tank.tank_id not in fuel_burned_by_tank and not tank.is_empty():
                    fuel_from_tank = tank.remove_fuel(remaining_to_burn)
                    fuel_burned_by_tank[tank.tank_id] = fuel_from_tank
                    remaining_to_burn -= fuel_from_tank

        total_burned = sum(fuel_burned_by_tank.values())
        if total_burned > 0:
            logger.debug(
                f"{self.aircraft_type} burned {total_burned:.1f} lbs from tanks: "
                f"{fuel_burned_by_tank}"
            )

        return fuel_burned_by_tank

    def initiate_transfer(
        self,
        from_tank: str,
        to_tank: str,
        rate_lbs_min: float,
        target_quantity_lbs: Optional[float] = None
    ) -> tuple[bool, str]:
        """Initiate fuel transfer between tanks.

        Args:
            from_tank: Source tank ID
            to_tank: Destination tank ID
            rate_lbs_min: Transfer rate in lbs/minute
            target_quantity_lbs: Optional target quantity in destination tank

        Returns:
            Tuple of (success: bool, message: str)
        """
        # Validate tanks exist
        if from_tank not in self.tanks:
            return False, f"Source tank '{from_tank}' not found"
        if to_tank not in self.tanks:
            return False, f"Destination tank '{to_tank}' not found"

        # Check source has fuel
        source = self.tanks[from_tank]
        if source.is_empty():
            return False, f"Source tank '{from_tank}' is empty"

        # Check destination not full
        dest = self.tanks[to_tank]
        if dest.is_full():
            return False, f"Destination tank '{to_tank}' is full"

        # Create transfer
        self.active_transfer = FuelTransfer(
            from_tank=from_tank,
            to_tank=to_tank,
            rate_lbs_min=rate_lbs_min,
            target_quantity_lbs=target_quantity_lbs
        )

        logger.info(
            f"{self.aircraft_type} initiated fuel transfer: "
            f"{from_tank} -> {to_tank} at {rate_lbs_min:.1f} lbs/min"
        )

        return True, "Transfer initiated"

    def update_transfer(self, elapsed_minutes: float) -> tuple[float, bool]:
        """Update active fuel transfer.

        Args:
            elapsed_minutes: Time elapsed since last update

        Returns:
            Tuple of (fuel_transferred: float, is_complete: bool)
        """
        if not self.active_transfer:
            return 0.0, False

        transfer = self.active_transfer
        source = self.tanks[transfer.from_tank]
        dest = self.tanks[transfer.to_tank]

        # Calculate transfer amount
        max_transfer = transfer.rate_lbs_min * elapsed_minutes

        # Limit by source available
        max_transfer = min(max_transfer, source.current_fuel_lbs)

        # Limit by dest capacity
        dest_available = dest.capacity_lbs - dest.current_fuel_lbs
        max_transfer = min(max_transfer, dest_available)

        # Limit by target if specified
        if transfer.target_quantity_lbs is not None:
            remaining_to_target = transfer.target_quantity_lbs - dest.current_fuel_lbs
            max_transfer = min(max_transfer, remaining_to_target)

        # Perform transfer
        if max_transfer > 0:
            source.remove_fuel(max_transfer)
            dest.add_fuel(max_transfer)

        # Check if complete
        is_complete = (
            source.is_empty()
            or dest.is_full()
            or (
                transfer.target_quantity_lbs is not None
                and dest.current_fuel_lbs >= transfer.target_quantity_lbs
            )
        )

        if is_complete:
            logger.info(
                f"{self.aircraft_type} completed fuel transfer: "
                f"{max_transfer:.1f} lbs transferred"
            )
            self.active_transfer = None

        return max_transfer, is_complete

    def cancel_transfer(self) -> None:
        """Cancel active fuel transfer."""
        if self.active_transfer:
            logger.info(f"{self.aircraft_type} cancelled fuel transfer")
            self.active_transfer = None

    def enable_crossfeed(self) -> None:
        """Enable fuel crossfeed.

        Allows engines to draw fuel from opposite wing tanks.
        Used for managing fuel imbalance or engine-out situations.
        """
        self.crossfeed_enabled = True
        logger.info(f"{self.aircraft_type} enabled fuel crossfeed")

    def disable_crossfeed(self) -> None:
        """Disable fuel crossfeed."""
        self.crossfeed_enabled = False
        logger.info(f"{self.aircraft_type} disabled fuel crossfeed")

    def get_tank_summary(self) -> dict[str, dict[str, float]]:
        """Get summary of all tanks.

        Returns:
            Dictionary mapping tank_id to tank info (fuel, capacity, percent)
        """
        return {
            tank_id: {
                "current_fuel_lbs": tank.current_fuel_lbs,
                "capacity_lbs": tank.capacity_lbs,
                "percent_full": tank.get_fuel_percent(),
            }
            for tank_id, tank in self.tanks.items()
        }


# Tank configurations by aircraft type
# Format: {aircraft_type: list of FuelTank specifications}
TANK_CONFIGURATIONS: dict[str, list[FuelTank]] = {
    # Wide-body with center tank
    "B77W": [
        FuelTank("CENTER", TankType.CENTER, 96000, 96000, 0),  # Fuselage center
        FuelTank("LEFT_MAIN", TankType.LEFT_MAIN, 112000, 112000, -400),
        FuelTank("RIGHT_MAIN", TankType.RIGHT_MAIN, 112000, 112000, -400),
    ],
    "B773": [
        FuelTank("CENTER", TankType.CENTER, 55000, 55000, 0),
        FuelTank("LEFT_MAIN", TankType.LEFT_MAIN, 60000, 60000, -400),
        FuelTank("RIGHT_MAIN", TankType.RIGHT_MAIN, 60000, 60000, -400),
    ],
    "B772": [
        FuelTank("CENTER", TankType.CENTER, 60000, 60000, 0),
        FuelTank("LEFT_MAIN", TankType.LEFT_MAIN, 60000, 60000, -400),
        FuelTank("RIGHT_MAIN", TankType.RIGHT_MAIN, 60000, 60000, -400),
    ],
    "B788": [
        FuelTank("CENTER", TankType.CENTER, 60000, 60000, 0),
        FuelTank("LEFT_MAIN", TankType.LEFT_MAIN, 80000, 80000, -400),
        FuelTank("RIGHT_MAIN", TankType.RIGHT_MAIN, 80000, 80000, -400),
    ],
    "B789": [
        FuelTank("CENTER", TankType.CENTER, 70000, 70000, 0),
        FuelTank("LEFT_MAIN", TankType.LEFT_MAIN, 90000, 90000, -400),
        FuelTank("RIGHT_MAIN", TankType.RIGHT_MAIN, 90000, 90000, -400),
    ],
    "B763": [
        FuelTank("CENTER", TankType.CENTER, 30000, 30000, 0),
        FuelTank("LEFT_MAIN", TankType.LEFT_MAIN, 30000, 30000, -350),
        FuelTank("RIGHT_MAIN", TankType.RIGHT_MAIN, 30000, 30000, -350),
    ],
    "B764": [
        FuelTank("CENTER", TankType.CENTER, 35000, 35000, 0),
        FuelTank("LEFT_MAIN", TankType.LEFT_MAIN, 40000, 40000, -350),
        FuelTank("RIGHT_MAIN", TankType.RIGHT_MAIN, 40000, 40000, -350),
    ],
    "A333": [
        FuelTank("CENTER", TankType.CENTER, 60000, 60000, 0),
        FuelTank("LEFT_MAIN", TankType.LEFT_MAIN, 70000, 70000, -400),
        FuelTank("RIGHT_MAIN", TankType.RIGHT_MAIN, 70000, 70000, -400),
        FuelTank("LEFT_AUX", TankType.LEFT_AUX, 10000, 10000, -500),
        FuelTank("RIGHT_AUX", TankType.RIGHT_AUX, 10000, 10000, -500),
    ],
    "A332": [
        FuelTank("CENTER", TankType.CENTER, 50000, 50000, 0),
        FuelTank("LEFT_MAIN", TankType.LEFT_MAIN, 55000, 55000, -400),
        FuelTank("RIGHT_MAIN", TankType.RIGHT_MAIN, 55000, 55000, -400),
        FuelTank("LEFT_AUX", TankType.LEFT_AUX, 5000, 5000, -500),
        FuelTank("RIGHT_AUX", TankType.RIGHT_AUX, 5000, 5000, -500),
    ],
    "A359": [
        FuelTank("CENTER", TankType.CENTER, 65000, 65000, 0),
        FuelTank("LEFT_MAIN", TankType.LEFT_MAIN, 70000, 70000, -400),
        FuelTank("RIGHT_MAIN", TankType.RIGHT_MAIN, 70000, 70000, -400),
        FuelTank("LEFT_AUX", TankType.LEFT_AUX, 10000, 10000, -500),
        FuelTank("RIGHT_AUX", TankType.RIGHT_AUX, 10000, 10000, -500),
    ],
    "A35K": [
        FuelTank("CENTER", TankType.CENTER, 75000, 75000, 0),
        FuelTank("LEFT_MAIN", TankType.LEFT_MAIN, 85000, 85000, -400),
        FuelTank("RIGHT_MAIN", TankType.RIGHT_MAIN, 85000, 85000, -400),
        FuelTank("LEFT_AUX", TankType.LEFT_AUX, 10000, 10000, -500),
        FuelTank("RIGHT_AUX", TankType.RIGHT_AUX, 10000, 10000, -500),
    ],
    "A388": [
        FuelTank("CENTER", TankType.CENTER, 160000, 160000, 0),
        FuelTank("LEFT_MAIN", TankType.LEFT_MAIN, 160000, 160000, -450),
        FuelTank("RIGHT_MAIN", TankType.RIGHT_MAIN, 160000, 160000, -450),
        FuelTank("LEFT_AUX", TankType.LEFT_AUX, 40000, 40000, -550),
        FuelTank("RIGHT_AUX", TankType.RIGHT_AUX, 40000, 40000, -550),
    ],

    # Narrow-body (typically no center tank)
    "A320": [
        FuelTank("LEFT_MAIN", TankType.LEFT_MAIN, 19500, 19500, -350),
        FuelTank("RIGHT_MAIN", TankType.RIGHT_MAIN, 19500, 19500, -350),
        FuelTank("CENTER", TankType.CENTER, 3000, 3000, 0),  # ACT (Additional Center Tank)
    ],
    "A321": [
        FuelTank("LEFT_MAIN", TankType.LEFT_MAIN, 22500, 22500, -350),
        FuelTank("RIGHT_MAIN", TankType.RIGHT_MAIN, 22500, 22500, -350),
        FuelTank("CENTER", TankType.CENTER, 3000, 3000, 0),
    ],
    "A319": [
        FuelTank("LEFT_MAIN", TankType.LEFT_MAIN, 19000, 19000, -350),
        FuelTank("RIGHT_MAIN", TankType.RIGHT_MAIN, 19000, 19000, -350),
        FuelTank("CENTER", TankType.CENTER, 3000, 3000, 0),
    ],
    "A20N": [
        FuelTank("LEFT_MAIN", TankType.LEFT_MAIN, 20500, 20500, -350),
        FuelTank("RIGHT_MAIN", TankType.RIGHT_MAIN, 20500, 20500, -350),
        FuelTank("CENTER", TankType.CENTER, 3000, 3000, 0),
    ],
    "B738": [
        FuelTank("LEFT_MAIN", TankType.LEFT_MAIN, 21000, 21000, -350),
        FuelTank("RIGHT_MAIN", TankType.RIGHT_MAIN, 21000, 21000, -350),
        FuelTank("CENTER", TankType.CENTER, 4000, 4000, 0),
    ],
    "B739": [
        FuelTank("LEFT_MAIN", TankType.LEFT_MAIN, 24250, 24250, -350),
        FuelTank("RIGHT_MAIN", TankType.RIGHT_MAIN, 24250, 24250, -350),
        FuelTank("CENTER", TankType.CENTER, 6000, 6000, 0),
    ],
    "B737": [
        FuelTank("LEFT_MAIN", TankType.LEFT_MAIN, 16000, 16000, -350),
        FuelTank("RIGHT_MAIN", TankType.RIGHT_MAIN, 16000, 16000, -350),
        FuelTank("CENTER", TankType.CENTER, 3000, 3000, 0),
    ],
    "B37M": [
        FuelTank("LEFT_MAIN", TankType.LEFT_MAIN, 21500, 21500, -350),
        FuelTank("RIGHT_MAIN", TankType.RIGHT_MAIN, 21500, 21500, -350),
        FuelTank("CENTER", TankType.CENTER, 4000, 4000, 0),
    ],

    # Regional jets (main tanks only)
    "CRJ2": [
        FuelTank("LEFT_MAIN", TankType.LEFT_MAIN, 6637, 6637, -300),
        FuelTank("RIGHT_MAIN", TankType.RIGHT_MAIN, 6638, 6638, -300),
    ],
    "CRJ7": [
        FuelTank("LEFT_MAIN", TankType.LEFT_MAIN, 9800, 9800, -300),
        FuelTank("RIGHT_MAIN", TankType.RIGHT_MAIN, 9800, 9800, -300),
    ],
    "CRJ9": [
        FuelTank("LEFT_MAIN", TankType.LEFT_MAIN, 9800, 9800, -300),
        FuelTank("RIGHT_MAIN", TankType.RIGHT_MAIN, 9800, 9800, -300),
    ],
    "E170": [
        FuelTank("LEFT_MAIN", TankType.LEFT_MAIN, 10250, 10250, -300),
        FuelTank("RIGHT_MAIN", TankType.RIGHT_MAIN, 10250, 10250, -300),
    ],
    "E175": [
        FuelTank("LEFT_MAIN", TankType.LEFT_MAIN, 10250, 10250, -300),
        FuelTank("RIGHT_MAIN", TankType.RIGHT_MAIN, 10250, 10250, -300),
    ],
    "E190": [
        FuelTank("LEFT_MAIN", TankType.LEFT_MAIN, 14000, 14000, -300),
        FuelTank("RIGHT_MAIN", TankType.RIGHT_MAIN, 14000, 14000, -300),
    ],
}

# Default burn sequences by aircraft type
# Typically: center tank first, then mains symmetrically, then aux
BURN_SEQUENCES: dict[str, list[str]] = {
    # Wide-body with center tank
    "B77W": ["CENTER", "LEFT_MAIN", "RIGHT_MAIN"],
    "B773": ["CENTER", "LEFT_MAIN", "RIGHT_MAIN"],
    "B772": ["CENTER", "LEFT_MAIN", "RIGHT_MAIN"],
    "B788": ["CENTER", "LEFT_MAIN", "RIGHT_MAIN"],
    "B789": ["CENTER", "LEFT_MAIN", "RIGHT_MAIN"],
    "B763": ["CENTER", "LEFT_MAIN", "RIGHT_MAIN"],
    "B764": ["CENTER", "LEFT_MAIN", "RIGHT_MAIN"],
    "A333": ["CENTER", "LEFT_MAIN", "RIGHT_MAIN", "LEFT_AUX", "RIGHT_AUX"],
    "A332": ["CENTER", "LEFT_MAIN", "RIGHT_MAIN", "LEFT_AUX", "RIGHT_AUX"],
    "A359": ["CENTER", "LEFT_MAIN", "RIGHT_MAIN", "LEFT_AUX", "RIGHT_AUX"],
    "A35K": ["CENTER", "LEFT_MAIN", "RIGHT_MAIN", "LEFT_AUX", "RIGHT_AUX"],
    "A388": ["CENTER", "LEFT_MAIN", "RIGHT_MAIN", "LEFT_AUX", "RIGHT_AUX"],

    # Narrow-body (center tank small, used last or first depending on type)
    "A320": ["CENTER", "LEFT_MAIN", "RIGHT_MAIN"],
    "A321": ["CENTER", "LEFT_MAIN", "RIGHT_MAIN"],
    "A319": ["CENTER", "LEFT_MAIN", "RIGHT_MAIN"],
    "A20N": ["CENTER", "LEFT_MAIN", "RIGHT_MAIN"],
    "B738": ["CENTER", "LEFT_MAIN", "RIGHT_MAIN"],
    "B739": ["CENTER", "LEFT_MAIN", "RIGHT_MAIN"],
    "B737": ["CENTER", "LEFT_MAIN", "RIGHT_MAIN"],
    "B37M": ["CENTER", "LEFT_MAIN", "RIGHT_MAIN"],

    # Regional jets (main tanks only)
    "CRJ2": ["LEFT_MAIN", "RIGHT_MAIN"],
    "CRJ7": ["LEFT_MAIN", "RIGHT_MAIN"],
    "CRJ9": ["LEFT_MAIN", "RIGHT_MAIN"],
    "E170": ["LEFT_MAIN", "RIGHT_MAIN"],
    "E175": ["LEFT_MAIN", "RIGHT_MAIN"],
    "E190": ["LEFT_MAIN", "RIGHT_MAIN"],
}


def create_fuel_tank_system(
    aircraft_type: str,
    initial_fuel_lbs: Optional[float] = None
) -> FuelTankSystem:
    """Create a fuel tank system for an aircraft.

    Factory function to create properly configured multi-tank system
    with aircraft-specific tank configuration and burn sequence.

    Args:
        aircraft_type: ICAO aircraft type code
        initial_fuel_lbs: Total initial fuel (None = full tanks,
                         fuel will be distributed across tanks proportionally)

    Returns:
        FuelTankSystem configured for aircraft type

    Example:
        >>> system = create_fuel_tank_system("B77W", initial_fuel_lbs=250000)
        >>> system.get_total_fuel()
        250000.0
        >>> system.burn_fuel(1000.0)  # Burns from center tank first
    """
    # Get tank configuration
    tank_specs = TANK_CONFIGURATIONS.get(aircraft_type, [])

    # If no configuration, create simple dual-tank system
    if not tank_specs:
        logger.warning(f"No tank configuration for {aircraft_type}, using default")
        tank_specs = [
            FuelTank("LEFT_MAIN", TankType.LEFT_MAIN, 22500, 22500, -350),
            FuelTank("RIGHT_MAIN", TankType.RIGHT_MAIN, 22500, 22500, -350),
        ]

    # Create tank instances (deep copy to avoid shared state)
    tanks: dict[str, FuelTank] = {}
    total_capacity = sum(spec.capacity_lbs for spec in tank_specs)

    for spec in tank_specs:
        # Calculate initial fuel for this tank
        if initial_fuel_lbs is not None:
            # Distribute proportionally by capacity
            tank_fuel = (spec.capacity_lbs / total_capacity) * initial_fuel_lbs
        else:
            # Full tank
            tank_fuel = spec.capacity_lbs

        tanks[spec.tank_id] = FuelTank(
            tank_id=spec.tank_id,
            tank_type=spec.tank_type,
            capacity_lbs=spec.capacity_lbs,
            current_fuel_lbs=tank_fuel,
            arm_inches=spec.arm_inches,
        )

    # Get burn sequence
    burn_sequence = BURN_SEQUENCES.get(
        aircraft_type,
        ["LEFT_MAIN", "RIGHT_MAIN"]  # Default sequence
    )

    return FuelTankSystem(
        aircraft_type=aircraft_type,
        tanks=tanks,
        burn_sequence=burn_sequence,
    )
