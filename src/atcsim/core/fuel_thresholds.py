"""Tactical fuel thresholds (Bingo, Joker) for operational fuel management.

Implements military-style tactical fuel planning thresholds used in commercial
aviation for critical decision-making. These thresholds provide clear action
points for fuel management decisions.

Key concepts:
- Bingo fuel: Minimum fuel to reach divert airport plus reserves
- Joker fuel: Advisory level, prompts divert consideration
- Divert decision fuel: Point where divert decision must be made
- Emergency fuel: Critical low fuel requiring immediate action

These thresholds complement regulatory minimums (14 CFR 91.167) with
operational planning levels that account for contingencies and give
pilots clear decision points.

Regulatory references:
- 14 CFR 91.167: IFR fuel requirements
- AIM 5-5-15: Fuel advisory procedures (MINIMUM FUEL, MAYDAY FUEL)
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from enum import Enum
from typing import Optional

logger = logging.getLogger(__name__)


class FuelThresholdStatus(Enum):
    """Fuel status relative to tactical thresholds.

    Status levels from normal to emergency, triggering different
    operational responses.
    """

    NORMAL = 100  # Above joker fuel, normal operations
    JOKER = 80  # At joker fuel, consider divert
    BINGO = 20  # At bingo fuel, must divert now
    EMERGENCY = 0  # Below bingo, declare emergency


@dataclass
class TacticalFuelThresholds:
    """Tactical fuel threshold values.

    Defines the key fuel quantity decision points for a flight.

    Threshold definitions:
    - Bingo: Fuel required to reach divert + reserves + margin
             Going below bingo = cannot reach divert safely
    - Joker: Bingo + contingency fuel + holding fuel
             Going below joker = should consider divert
    - Divert decision: Point where divert/continue decision must be made
                      Accounts for time to divert airport

    Attributes:
        bingo_fuel_lbs: Minimum fuel to reach divert with reserves
        joker_fuel_lbs: Advisory fuel level to consider divert
        divert_decision_fuel_lbs: Fuel level to make divert decision
    """

    bingo_fuel_lbs: float
    joker_fuel_lbs: float
    divert_decision_fuel_lbs: float

    def __post_init__(self) -> None:
        """Validate threshold ordering."""
        if not (self.bingo_fuel_lbs < self.joker_fuel_lbs < self.divert_decision_fuel_lbs):
            logger.warning(
                f"Tactical fuel thresholds not properly ordered: "
                f"Bingo={self.bingo_fuel_lbs:.0f}, Joker={self.joker_fuel_lbs:.0f}, "
                f"Divert={self.divert_decision_fuel_lbs:.0f}"
            )


@dataclass
class TacticalFuelMonitor:
    """Monitors fuel against tactical thresholds.

    Tracks current fuel state against defined thresholds and
    determines appropriate status and actions.

    The monitor provides clear operational guidance:
    - NORMAL: Continue as planned
    - JOKER: Evaluate divert options, increase monitoring
    - BINGO: Execute divert immediately
    - EMERGENCY: Declare fuel emergency (MAYDAY FUEL)

    Example:
        >>> monitor = create_tactical_fuel_monitor(
        ...     aircraft_type="B738",
        ...     destination="KJFK",
        ...     alternate="KEWR",
        ...     distance_to_dest_nm=150,
        ...     distance_to_alternate_nm=180
        ... )
        >>> status = monitor.check_fuel_status(15000)
        >>> if status == FuelThresholdStatus.JOKER:
        ...     print("Consider divert")

    Attributes:
        aircraft_type: ICAO aircraft type code
        thresholds: Tactical fuel threshold values
        current_fuel_lbs: Current fuel quantity
        destination: Destination airport
        alternate: Alternate/divert airport
    """

    aircraft_type: str
    thresholds: TacticalFuelThresholds
    current_fuel_lbs: float = 0.0
    destination: str = ""
    alternate: str = ""

    def update_fuel(self, fuel_lbs: float) -> FuelThresholdStatus:
        """Update current fuel and return status.

        Args:
            fuel_lbs: Current fuel quantity

        Returns:
            Current FuelThresholdStatus
        """
        self.current_fuel_lbs = fuel_lbs
        return self.check_fuel_status(fuel_lbs)

    def check_fuel_status(self, fuel_lbs: Optional[float] = None) -> FuelThresholdStatus:
        """Check fuel status against thresholds.

        Args:
            fuel_lbs: Fuel to check (None = use current_fuel_lbs)

        Returns:
            FuelThresholdStatus indicating current status
        """
        if fuel_lbs is None:
            fuel_lbs = self.current_fuel_lbs

        # Check from most critical to least
        if fuel_lbs < self.thresholds.bingo_fuel_lbs:
            return FuelThresholdStatus.EMERGENCY

        if fuel_lbs < self.thresholds.joker_fuel_lbs:
            return FuelThresholdStatus.BINGO

        if fuel_lbs < self.thresholds.divert_decision_fuel_lbs:
            return FuelThresholdStatus.JOKER

        return FuelThresholdStatus.NORMAL

    def get_fuel_margin(self, fuel_lbs: Optional[float] = None) -> dict[str, float]:
        """Get fuel margins above each threshold.

        Args:
            fuel_lbs: Fuel to check (None = use current_fuel_lbs)

        Returns:
            Dictionary with margins above each threshold
        """
        if fuel_lbs is None:
            fuel_lbs = self.current_fuel_lbs

        return {
            "above_bingo": fuel_lbs - self.thresholds.bingo_fuel_lbs,
            "above_joker": fuel_lbs - self.thresholds.joker_fuel_lbs,
            "above_divert_decision": fuel_lbs - self.thresholds.divert_decision_fuel_lbs,
        }

    def get_time_to_threshold(
        self,
        threshold_name: str,
        fuel_flow_lbs_hr: float,
        current_fuel_lbs: Optional[float] = None
    ) -> float:
        """Calculate time until reaching a threshold.

        Args:
            threshold_name: "bingo", "joker", or "divert_decision"
            fuel_flow_lbs_hr: Current fuel flow rate
            current_fuel_lbs: Current fuel (None = use stored value)

        Returns:
            Time to threshold in hours (negative if already below)
        """
        if current_fuel_lbs is None:
            current_fuel_lbs = self.current_fuel_lbs

        if fuel_flow_lbs_hr <= 0:
            return float('inf')

        # Get threshold value
        threshold_map = {
            "bingo": self.thresholds.bingo_fuel_lbs,
            "joker": self.thresholds.joker_fuel_lbs,
            "divert_decision": self.thresholds.divert_decision_fuel_lbs,
        }

        threshold_fuel = threshold_map.get(threshold_name, 0.0)

        # Calculate time
        fuel_above_threshold = current_fuel_lbs - threshold_fuel
        return fuel_above_threshold / fuel_flow_lbs_hr

    def should_divert(self, fuel_lbs: Optional[float] = None) -> tuple[bool, str]:
        """Determine if aircraft should divert.

        Args:
            fuel_lbs: Current fuel (None = use stored value)

        Returns:
            Tuple of (should_divert: bool, reason: str)
        """
        status = self.check_fuel_status(fuel_lbs)

        if status == FuelThresholdStatus.EMERGENCY:
            return True, f"FUEL EMERGENCY: Below bingo fuel ({self.thresholds.bingo_fuel_lbs:.0f} lbs)"

        if status == FuelThresholdStatus.BINGO:
            return True, f"AT BINGO: Must divert to {self.alternate}"

        if status == FuelThresholdStatus.JOKER:
            return False, f"AT JOKER: Consider divert to {self.alternate}"

        return False, "Fuel normal, continue to destination"

    def get_status_message(self, fuel_lbs: Optional[float] = None) -> str:
        """Get human-readable status message.

        Args:
            fuel_lbs: Current fuel (None = use stored value)

        Returns:
            Status message string
        """
        if fuel_lbs is None:
            fuel_lbs = self.current_fuel_lbs

        status = self.check_fuel_status(fuel_lbs)
        margins = self.get_fuel_margin(fuel_lbs)

        if status == FuelThresholdStatus.EMERGENCY:
            return (
                f"FUEL EMERGENCY: {fuel_lbs:.0f} lbs remaining, "
                f"{abs(margins['above_bingo']):.0f} lbs BELOW bingo. "
                f"Declare MAYDAY FUEL."
            )

        if status == FuelThresholdStatus.BINGO:
            return (
                f"AT BINGO FUEL: {fuel_lbs:.0f} lbs remaining, "
                f"{margins['above_bingo']:.0f} lbs above bingo. "
                f"Execute immediate divert to {self.alternate}."
            )

        if status == FuelThresholdStatus.JOKER:
            return (
                f"AT JOKER FUEL: {fuel_lbs:.0f} lbs remaining, "
                f"{margins['above_joker']:.0f} lbs above joker. "
                f"Evaluate divert options."
            )

        # NORMAL
        return (
            f"Fuel NORMAL: {fuel_lbs:.0f} lbs remaining, "
            f"{margins['above_divert_decision']:.0f} lbs above divert decision point."
        )


def calculate_tactical_thresholds(
    aircraft_type: str,
    destination_distance_nm: float,
    alternate_distance_nm: float,
    cruise_fuel_flow_lbs_hr: float,
    reserve_fuel_lbs: float,
    contingency_percent: float = 5.0,
    holding_fuel_lbs: float = 0.0
) -> TacticalFuelThresholds:
    """Calculate tactical fuel thresholds for a flight.

    Computes bingo, joker, and divert decision fuel values based on
    flight parameters and fuel requirements.

    Calculation methodology:
    - Bingo = Fuel to alternate + reserves + 10% margin
    - Joker = Bingo + contingency fuel (5-10%)
    - Divert decision = Joker + planned holding fuel

    Args:
        aircraft_type: ICAO aircraft type code
        destination_distance_nm: Distance to destination
        alternate_distance_nm: Distance to alternate from current position
        cruise_fuel_flow_lbs_hr: Cruise fuel flow rate
        reserve_fuel_lbs: Required reserve fuel (45 min)
        contingency_percent: Contingency fuel percentage (default 5%)
        holding_fuel_lbs: Planned holding fuel

    Returns:
        TacticalFuelThresholds with calculated values
    """
    # Estimate fuel to alternate (simplified: use cruise fuel flow)
    # In reality would account for climb/descent
    cruise_speed_kt = 450.0  # Typical narrow-body cruise speed
    time_to_alternate_hr = alternate_distance_nm / cruise_speed_kt
    fuel_to_alternate = cruise_fuel_flow_lbs_hr * time_to_alternate_hr

    # Bingo: fuel to alternate + reserves + 10% safety margin
    bingo_fuel = (fuel_to_alternate + reserve_fuel_lbs) * 1.10

    # Joker: bingo + contingency fuel
    contingency_fuel = bingo_fuel * (contingency_percent / 100.0)
    joker_fuel = bingo_fuel + contingency_fuel

    # Divert decision: joker + holding fuel (if any)
    divert_decision_fuel = joker_fuel + holding_fuel_lbs

    logger.debug(
        f"Calculated tactical fuel for {aircraft_type}: "
        f"Bingo={bingo_fuel:.0f}, Joker={joker_fuel:.0f}, "
        f"Divert={divert_decision_fuel:.0f}"
    )

    return TacticalFuelThresholds(
        bingo_fuel_lbs=bingo_fuel,
        joker_fuel_lbs=joker_fuel,
        divert_decision_fuel_lbs=divert_decision_fuel,
    )


def create_tactical_fuel_monitor(
    aircraft_type: str,
    destination: str,
    alternate: str,
    distance_to_dest_nm: float,
    distance_to_alternate_nm: float,
    cruise_fuel_flow_lbs_hr: float,
    reserve_fuel_lbs: float,
    initial_fuel_lbs: float = 0.0,
    contingency_percent: float = 5.0,
    holding_fuel_lbs: float = 0.0
) -> TacticalFuelMonitor:
    """Create a tactical fuel monitor for a flight.

    Factory function to create a properly configured monitor with
    calculated thresholds based on flight parameters.

    Args:
        aircraft_type: ICAO aircraft type code
        destination: Destination airport ICAO code
        alternate: Alternate airport ICAO code
        distance_to_dest_nm: Distance to destination
        distance_to_alternate_nm: Distance to alternate from current position
        cruise_fuel_flow_lbs_hr: Cruise fuel flow rate
        reserve_fuel_lbs: Required reserve fuel
        initial_fuel_lbs: Initial fuel quantity
        contingency_percent: Contingency fuel percentage
        holding_fuel_lbs: Planned holding fuel

    Returns:
        TacticalFuelMonitor configured for the flight

    Example:
        >>> monitor = create_tactical_fuel_monitor(
        ...     aircraft_type="B738",
        ...     destination="KJFK",
        ...     alternate="KEWR",
        ...     distance_to_dest_nm=150,
        ...     distance_to_alternate_nm=180,
        ...     cruise_fuel_flow_lbs_hr=5100,
        ...     reserve_fuel_lbs=3825,
        ...     initial_fuel_lbs=25000
        ... )
        >>> monitor.check_fuel_status()
        <FuelThresholdStatus.NORMAL: 100>
    """
    # Calculate thresholds
    thresholds = calculate_tactical_thresholds(
        aircraft_type=aircraft_type,
        destination_distance_nm=distance_to_dest_nm,
        alternate_distance_nm=distance_to_alternate_nm,
        cruise_fuel_flow_lbs_hr=cruise_fuel_flow_lbs_hr,
        reserve_fuel_lbs=reserve_fuel_lbs,
        contingency_percent=contingency_percent,
        holding_fuel_lbs=holding_fuel_lbs,
    )

    return TacticalFuelMonitor(
        aircraft_type=aircraft_type,
        thresholds=thresholds,
        current_fuel_lbs=initial_fuel_lbs,
        destination=destination,
        alternate=alternate,
    )


def create_simple_tactical_fuel_monitor(
    flight_type: str = "IFR",
    burn_rate_lbs_hr: float = 5500.0,
    initial_fuel_lbs: float = 20000.0,
) -> "SimpleTacticalFuelMonitor":
    """Create a simple tactical fuel monitor for compliance testing.

    Simplified factory for basic fuel monitoring without full flight planning.

    Args:
        flight_type: "IFR" or "VFR" (affects reserve requirements)
        burn_rate_lbs_hr: Cruise fuel burn rate
        initial_fuel_lbs: Initial fuel quantity

    Returns:
        SimpleTacticalFuelMonitor instance
    """
    # Calculate reserve based on flight type per 14 CFR
    if flight_type == "IFR":
        reserve_minutes = 45  # 14 CFR 91.167
    else:
        reserve_minutes = 30  # 14 CFR 91.151 (VFR day)

    reserve_lbs = burn_rate_lbs_hr * (reserve_minutes / 60)

    return SimpleTacticalFuelMonitor(
        burn_rate_lbs_hr=burn_rate_lbs_hr,
        reserve_lbs=reserve_lbs,
        current_fuel_lbs=initial_fuel_lbs,
    )


@dataclass
class SimpleTacticalFuelMonitor:
    """Simplified tactical fuel monitor for compliance testing.

    Provides basic fuel status checking and burn rate monitoring
    without requiring full flight planning parameters.
    """

    burn_rate_lbs_hr: float = 5500.0
    reserve_lbs: float = 4125.0  # 45 min at 5500 lbs/hr
    current_fuel_lbs: float = 20000.0

    def check_fuel_status(
        self,
        current_fuel_lbs: float,
        burn_rate_lbs_hr: float,
        time_remaining_min: float,
    ) -> FuelThresholdStatus:
        """Check fuel status against thresholds.

        Args:
            current_fuel_lbs: Current fuel quantity
            burn_rate_lbs_hr: Current burn rate
            time_remaining_min: Time remaining to destination

        Returns:
            FuelThresholdStatus indicating current status
        """
        # Calculate fuel needed to reach destination
        fuel_needed = burn_rate_lbs_hr * (time_remaining_min / 60)

        # Calculate fuel at destination
        fuel_at_dest = current_fuel_lbs - fuel_needed

        # Check against reserve
        if fuel_at_dest < 0:
            return FuelThresholdStatus.EMERGENCY
        elif fuel_at_dest < self.reserve_lbs * 0.5:
            return FuelThresholdStatus.BINGO
        elif fuel_at_dest < self.reserve_lbs:
            return FuelThresholdStatus.JOKER
        else:
            return FuelThresholdStatus.NORMAL

    def check_burn_rate_deviation(
        self,
        planned_burn_lbs_hr: float,
        actual_burn_lbs_hr: float,
    ) -> float:
        """Check deviation between planned and actual burn rate.

        Args:
            planned_burn_lbs_hr: Planned cruise burn rate
            actual_burn_lbs_hr: Actual observed burn rate

        Returns:
            Deviation percentage (positive = higher than planned)
        """
        if planned_burn_lbs_hr <= 0:
            return 0.0

        deviation = ((actual_burn_lbs_hr - planned_burn_lbs_hr) / planned_burn_lbs_hr) * 100
        return deviation
