"""Pilot fuel management and advisory procedures.

Implements pilot fuel decision-making per AIM 5-5-15:
- MINIMUM FUEL declaration: Cannot accept undue delay
- MAYDAY FUEL: Immediate landing required

References:
- AIM 5-5-15: Fuel State Advisory
- 14 CFR 91.167: IFR fuel requirements
- AC 91-70B: Flight risk assessment
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum, auto
from typing import Optional

from atcsim.core.fuel import (
    FuelState,
    FuelPlan,
    FuelStatus,
    FlightPhase,
    get_fuel_burn_rate,
    check_fuel_status,
    estimate_fuel_at_destination,
)


class FuelAdvisory(Enum):
    """Fuel advisory level per AIM 5-5-15."""

    NORMAL = auto()  # No concern
    MONITOR = auto()  # Monitoring, below planned
    MINIMUM_FUEL = auto()  # Cannot accept delay (advisory, not emergency)
    EMERGENCY_FUEL = auto()  # Immediate priority (MAYDAY)


@dataclass
class FuelDecision:
    """Result of a fuel management decision."""

    advisory: FuelAdvisory
    action_required: bool = False
    message: Optional[str] = None
    request_direct: bool = False
    request_lower_altitude: bool = False
    request_priority_handling: bool = False
    divert_recommended: bool = False
    divert_airport: Optional[str] = None


@dataclass
class FuelMonitorState:
    """Tracks fuel monitoring over time."""

    last_check_time: Optional[datetime] = None
    last_fuel_remaining: float = 0.0
    actual_burn_rate: float = 0.0  # Computed from actual consumption
    trend: str = "stable"  # "improving", "stable", "degrading"
    warnings_issued: int = 0
    minimum_fuel_declared: bool = False
    emergency_declared: bool = False


class PilotFuelManager:
    """Manages pilot fuel decisions and advisories.

    Monitors fuel state and triggers appropriate actions:
    - Fuel burn tracking and trend analysis
    - MINIMUM FUEL advisory when delays unacceptable
    - MAYDAY FUEL when emergency landing required
    - Direct routing requests for fuel conservation
    """

    # Thresholds (as ratio above reserve)
    MONITOR_THRESHOLD = 0.20  # 20% above reserve
    MINIMUM_FUEL_THRESHOLD = 0.10  # 10% above reserve
    EMERGENCY_THRESHOLD = 0.0  # At or below reserve

    def __init__(
        self,
        callsign: str,
        aircraft_type: str,
        fuel_plan: FuelPlan
    ):
        """Initialize pilot fuel manager.

        Args:
            callsign: Aircraft callsign
            aircraft_type: ICAO aircraft type
            fuel_plan: Planned fuel for flight
        """
        self.callsign = callsign
        self.aircraft_type = aircraft_type
        self.fuel_plan = fuel_plan

        # Current state
        self.fuel_state = FuelState()
        self.monitor_state = FuelMonitorState()

        # Flight tracking
        self.current_phase = FlightPhase.TAXI
        self.distance_remaining_nm: float = 0.0
        self.ground_speed_kt: float = 0.0
        self.alternate_distance_nm: float = 100.0

    def initialize_fuel(self, fuel_lbs: float) -> None:
        """Initialize fuel state at departure.

        Args:
            fuel_lbs: Actual fuel on board at gate
        """
        from atcsim.core.fuel import get_fuel_capacity

        capacity = get_fuel_capacity(self.aircraft_type)
        flow_rate = get_fuel_burn_rate(self.aircraft_type, FlightPhase.TAXI)

        self.fuel_state = FuelState(
            fuel_remaining_lbs=fuel_lbs,
            fuel_capacity_lbs=capacity,
            fuel_flow_lbs_hr=flow_rate,
            fuel_used_lbs=0.0,
            endurance_remaining_hr=fuel_lbs / flow_rate if flow_rate > 0 else float('inf')
        )

        self.monitor_state = FuelMonitorState(
            last_fuel_remaining=fuel_lbs
        )

    def update_phase(self, phase: FlightPhase) -> None:
        """Update flight phase and adjust burn rate.

        Args:
            phase: New flight phase
        """
        self.current_phase = phase
        self.fuel_state.fuel_flow_lbs_hr = get_fuel_burn_rate(
            self.aircraft_type, phase
        )

    def update_position(
        self,
        distance_remaining_nm: float,
        ground_speed_kt: float
    ) -> None:
        """Update position-related parameters.

        Args:
            distance_remaining_nm: Distance to destination
            ground_speed_kt: Current ground speed
        """
        self.distance_remaining_nm = distance_remaining_nm
        self.ground_speed_kt = ground_speed_kt

    def tick(
        self,
        elapsed_seconds: float,
        current_time: datetime
    ) -> Optional[FuelDecision]:
        """Update fuel state and check for required actions.

        Called each simulation tick to consume fuel and
        evaluate fuel status.

        Args:
            elapsed_seconds: Time since last tick
            current_time: Current simulation time

        Returns:
            FuelDecision if action required, None otherwise
        """
        elapsed_hours = elapsed_seconds / 3600.0

        # Update fuel state
        self.fuel_state.update(elapsed_hours)

        # Update monitoring
        self._update_monitor(current_time)

        # Check fuel status
        return self._evaluate_fuel_status()

    def _update_monitor(self, current_time: datetime) -> None:
        """Update fuel monitoring state."""
        if self.monitor_state.last_check_time:
            elapsed = (current_time - self.monitor_state.last_check_time).total_seconds()
            if elapsed > 0:
                fuel_burned = (
                    self.monitor_state.last_fuel_remaining
                    - self.fuel_state.fuel_remaining_lbs
                )
                self.monitor_state.actual_burn_rate = (fuel_burned / elapsed) * 3600

                # Determine trend
                expected = self.fuel_state.fuel_flow_lbs_hr
                if self.monitor_state.actual_burn_rate > expected * 1.1:
                    self.monitor_state.trend = "degrading"
                elif self.monitor_state.actual_burn_rate < expected * 0.9:
                    self.monitor_state.trend = "improving"
                else:
                    self.monitor_state.trend = "stable"

        self.monitor_state.last_check_time = current_time
        self.monitor_state.last_fuel_remaining = self.fuel_state.fuel_remaining_lbs

    def _evaluate_fuel_status(self) -> Optional[FuelDecision]:
        """Evaluate current fuel status and return decision if needed."""
        # Calculate time to destination
        if self.ground_speed_kt > 0:
            time_to_dest_min = (self.distance_remaining_nm / self.ground_speed_kt) * 60
        else:
            time_to_dest_min = 0.0

        # Check fuel status
        status = check_fuel_status(
            self.fuel_state.fuel_remaining_lbs,
            self.fuel_plan.reserve_fuel_lbs,
            time_to_dest_min,
            self.fuel_state.fuel_flow_lbs_hr
        )

        # Map to advisory
        advisory = FuelAdvisory.NORMAL
        if status == FuelStatus.MONITOR:
            advisory = FuelAdvisory.MONITOR
        elif status == FuelStatus.MINIMUM_FUEL:
            advisory = FuelAdvisory.MINIMUM_FUEL
        elif status == FuelStatus.EMERGENCY_FUEL:
            advisory = FuelAdvisory.EMERGENCY_FUEL

        # Check if action needed
        if advisory == FuelAdvisory.EMERGENCY_FUEL:
            if not self.monitor_state.emergency_declared:
                self.monitor_state.emergency_declared = True
                return FuelDecision(
                    advisory=advisory,
                    action_required=True,
                    message=self._generate_mayday_fuel_message(),
                    request_priority_handling=True,
                    divert_recommended=self._should_divert()
                )

        elif advisory == FuelAdvisory.MINIMUM_FUEL:
            if not self.monitor_state.minimum_fuel_declared:
                self.monitor_state.minimum_fuel_declared = True
                return FuelDecision(
                    advisory=advisory,
                    action_required=True,
                    message=self._generate_minimum_fuel_message(),
                    request_direct=True
                )

        elif advisory == FuelAdvisory.MONITOR:
            self.monitor_state.warnings_issued += 1
            # Request direct routing if trending badly
            if self.monitor_state.trend == "degrading":
                return FuelDecision(
                    advisory=advisory,
                    action_required=False,
                    request_direct=True,
                    message=f"{self.callsign}, request direct for fuel"
                )

        return None

    def _generate_minimum_fuel_message(self) -> str:
        """Generate MINIMUM FUEL advisory per AIM 5-5-15.

        'MINIMUM FUEL' indicates that an aircraft's fuel supply
        has reached a state where, upon reaching the destination,
        it can accept little or no delay.
        """
        endurance = self.fuel_state.get_endurance_minutes()
        return (
            f"{self.callsign}, MINIMUM FUEL, "
            f"{endurance:.0f} minutes remaining"
        )

    def _generate_mayday_fuel_message(self) -> str:
        """Generate MAYDAY FUEL declaration per AIM 5-5-15.

        Declare a fuel emergency when the remaining usable fuel
        is below the required reserve.
        """
        endurance = self.fuel_state.get_endurance_minutes()
        souls = "SOULS ON BOARD UNKNOWN"  # Would be provided by crew
        return (
            f"MAYDAY MAYDAY MAYDAY, {self.callsign}, "
            f"FUEL EMERGENCY, {endurance:.0f} minutes fuel remaining, "
            f"{souls}"
        )

    def _should_divert(self) -> bool:
        """Determine if diversion is recommended."""
        # Estimate fuel at destination
        est_fuel = estimate_fuel_at_destination(
            self.fuel_state.fuel_remaining_lbs,
            self.distance_remaining_nm,
            self.ground_speed_kt,
            self.fuel_state.fuel_flow_lbs_hr
        )

        # Divert if we won't have enough reserve at destination
        return est_fuel < self.fuel_plan.reserve_fuel_lbs * 0.5

    def get_fuel_summary(self) -> dict:
        """Get current fuel status summary.

        Returns:
            Dict with fuel status information
        """
        endurance = self.fuel_state.get_endurance_minutes()
        fuel_percent = self.fuel_state.get_fuel_percent()

        # Estimate at destination
        est_at_dest = estimate_fuel_at_destination(
            self.fuel_state.fuel_remaining_lbs,
            self.distance_remaining_nm,
            self.ground_speed_kt,
            self.fuel_state.fuel_flow_lbs_hr
        )

        return {
            "callsign": self.callsign,
            "fuel_remaining_lbs": self.fuel_state.fuel_remaining_lbs,
            "fuel_percent": fuel_percent,
            "fuel_flow_lbs_hr": self.fuel_state.fuel_flow_lbs_hr,
            "endurance_minutes": endurance,
            "estimated_at_destination": est_at_dest,
            "required_reserve": self.fuel_plan.reserve_fuel_lbs,
            "trend": self.monitor_state.trend,
            "minimum_fuel_declared": self.monitor_state.minimum_fuel_declared,
            "emergency_declared": self.monitor_state.emergency_declared
        }

    def can_accept_delay(self, delay_minutes: float) -> bool:
        """Determine if aircraft can accept a delay.

        Per AIM 5-5-15, MINIMUM FUEL means cannot accept delay.

        Args:
            delay_minutes: Proposed delay time

        Returns:
            True if delay is acceptable
        """
        if self.monitor_state.minimum_fuel_declared:
            return False

        if self.monitor_state.emergency_declared:
            return False

        # Calculate fuel impact
        delay_fuel = self.fuel_state.fuel_flow_lbs_hr * (delay_minutes / 60.0)
        remaining_after = self.fuel_state.fuel_remaining_lbs - delay_fuel

        # Check if we'd go below minimum fuel threshold
        min_acceptable = self.fuel_plan.reserve_fuel_lbs * (1 + self.MINIMUM_FUEL_THRESHOLD)
        return remaining_after >= min_acceptable

    def request_fuel_conservation_measures(self) -> list[str]:
        """Get list of fuel conservation requests to make.

        Returns:
            List of ATC requests for fuel conservation
        """
        requests = []

        if self.distance_remaining_nm > 50:
            requests.append("request direct destination")

        if self.current_phase == FlightPhase.CRUISE:
            # Lower altitude = denser air = more drag but check if helps
            pass

        if self.current_phase in (FlightPhase.APPROACH, FlightPhase.HOLDING):
            requests.append("request short approach")

        if self.current_phase == FlightPhase.HOLDING:
            requests.append("request expect approach clearance time")

        return requests


def create_pilot_fuel_manager(
    callsign: str,
    aircraft_type: str,
    trip_distance_nm: float,
    alternate_distance_nm: float = 100.0
) -> PilotFuelManager:
    """Factory function to create a pilot fuel manager.

    Args:
        callsign: Aircraft callsign
        aircraft_type: ICAO aircraft type
        trip_distance_nm: Distance to destination
        alternate_distance_nm: Distance to alternate

    Returns:
        Configured PilotFuelManager
    """
    from atcsim.core.fuel import create_fuel_plan

    fuel_plan = create_fuel_plan(
        aircraft_type,
        trip_distance_nm,
        alternate_distance_nm
    )

    return PilotFuelManager(callsign, aircraft_type, fuel_plan)
