"""Center of gravity and weight-balance effects on aircraft performance.

Implements CG tracking as fuel burns and calculates performance penalties
when CG is outside optimal range. Critical for realistic fuel management
and aircraft performance modeling.

Key concepts:
- Center of Gravity (CG) location affects stability and performance
- CG moves as fuel burns from different tanks
- Forward CG: increased stability, higher fuel burn, reduced climb
- Aft CG: reduced stability, lower fuel burn, better climb
- CG must remain within certified envelope

Regulatory references:
- 14 CFR 25.27: Center of gravity limits
- 14 CFR 25.143: Controllability and maneuverability
- Aircraft Flight Manual weight and balance limitations
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class CGEnvelope:
    """Aircraft CG envelope limits.

    Defines the forward and aft CG limits as percentage of Mean
    Aerodynamic Chord (MAC). CG must remain within these limits
    for safe flight.

    Attributes:
        forward_limit_percent_mac: Forward CG limit (% MAC)
        aft_limit_percent_mac: Aft CG limit (% MAC)
        mac_inches: Mean Aerodynamic Chord length
    """

    forward_limit_percent_mac: float = 15.0  # Typical forward limit
    aft_limit_percent_mac: float = 35.0  # Typical aft limit
    mac_inches: float = 200.0  # Typical MAC length


@dataclass
class CGState:
    """Current center of gravity state.

    Tracks the current CG position and calculates associated
    performance penalties.

    Forward CG effects:
    - More stable but heavier controls
    - Higher fuel burn due to increased trim drag
    - Reduced climb performance
    - Better stall characteristics

    Aft CG effects:
    - Less stable, lighter controls
    - Lower fuel burn due to reduced trim drag
    - Better climb performance
    - Reduced stall margin

    Attributes:
        cg_percent_mac: CG position as % MAC
        cg_station_inches: CG position from datum
        gross_weight_lbs: Total aircraft weight
        fuel_burn_penalty_percent: Additional fuel burn (+ or -)
    """

    cg_percent_mac: float = 25.0  # Mid-range CG
    cg_station_inches: float = 0.0
    gross_weight_lbs: float = 0.0
    fuel_burn_penalty_percent: float = 0.0  # Performance penalty/benefit


@dataclass
class CGManager:
    """Manages center of gravity tracking and performance effects.

    Calculates CG position as fuel burns and determines performance
    penalties based on CG position relative to optimal range.

    The manager integrates with fuel tank systems to track fuel
    movement and calculate resulting CG shifts.

    Example:
        >>> manager = create_cg_manager("B738")
        >>> manager.calculate_cg(
        ...     fuel_moment=1500000,
        ...     fuel_weight=30000,
        ...     empty_weight=90000,
        ...     payload_weight=35000
        ... )
        >>> state = manager.get_cg_state()
        >>> state.fuel_burn_penalty_percent
        0.5  # Slight penalty for forward CG

    Attributes:
        aircraft_type: ICAO aircraft type code
        envelope: CG limits for this aircraft
        optimal_cg_percent_mac: Target CG for best performance
        empty_cg_station_inches: CG of empty aircraft
        payload_arm_inches: Typical payload arm
    """

    aircraft_type: str
    envelope: CGEnvelope
    optimal_cg_percent_mac: float = 25.0
    empty_cg_station_inches: float = 800.0
    payload_arm_inches: float = 850.0
    _current_state: CGState = field(default_factory=CGState)

    def calculate_cg(
        self,
        fuel_moment: float,
        fuel_weight: float,
        empty_weight: float,
        payload_weight: float,
        payload_moment: Optional[float] = None
    ) -> CGState:
        """Calculate current CG position and performance effects.

        Uses weight and moment data to determine CG location.
        Basic formula: CG = Total Moment / Total Weight

        Args:
            fuel_moment: Fuel moment in lb-in
            fuel_weight: Total fuel weight in lbs
            empty_weight: Empty aircraft weight in lbs
            payload_weight: Payload (pax + cargo) weight in lbs
            payload_moment: Payload moment (optional, calculated if None)

        Returns:
            Updated CGState with current position and penalties
        """
        # Calculate payload moment if not provided
        if payload_moment is None:
            payload_moment = payload_weight * self.payload_arm_inches

        # Calculate empty moment
        empty_moment = empty_weight * self.empty_cg_station_inches

        # Total weight and moment
        gross_weight = empty_weight + fuel_weight + payload_weight
        total_moment = empty_moment + fuel_moment + payload_moment

        # Calculate CG station
        if gross_weight > 0:
            cg_station = total_moment / gross_weight
        else:
            cg_station = self.empty_cg_station_inches

        # Convert to % MAC
        # Simplified: assume MAC leading edge at station 750"
        mac_leading_edge = 750.0  # Typical value
        cg_from_mac_le = cg_station - mac_leading_edge
        cg_percent_mac = (cg_from_mac_le / self.envelope.mac_inches) * 100

        # Calculate performance penalty
        fuel_burn_penalty = self._calculate_fuel_burn_penalty(cg_percent_mac)

        # Update state
        self._current_state = CGState(
            cg_percent_mac=cg_percent_mac,
            cg_station_inches=cg_station,
            gross_weight_lbs=gross_weight,
            fuel_burn_penalty_percent=fuel_burn_penalty,
        )

        return self._current_state

    def _calculate_fuel_burn_penalty(self, cg_percent_mac: float) -> float:
        """Calculate fuel burn penalty based on CG position.

        Forward CG increases trim drag, increasing fuel burn.
        Aft CG reduces trim drag, decreasing fuel burn.
        Optimal CG has zero penalty.

        Args:
            cg_percent_mac: CG position as % MAC

        Returns:
            Fuel burn penalty as percentage (positive = more burn)
        """
        # Deviation from optimal
        cg_deviation = cg_percent_mac - self.optimal_cg_percent_mac

        # Forward of optimal: penalty increases linearly
        # Aft of optimal: benefit increases linearly (but less stable!)
        # Max penalty: ~3% at forward limit
        # Max benefit: ~2% at aft limit

        if cg_deviation < 0:
            # Forward of optimal - penalty
            max_forward_deviation = self.optimal_cg_percent_mac - self.envelope.forward_limit_percent_mac
            if max_forward_deviation > 0:
                penalty_factor = abs(cg_deviation) / max_forward_deviation
                return penalty_factor * 3.0  # Max 3% penalty
            return 0.0
        else:
            # Aft of optimal - benefit (negative penalty)
            max_aft_deviation = self.envelope.aft_limit_percent_mac - self.optimal_cg_percent_mac
            if max_aft_deviation > 0:
                benefit_factor = cg_deviation / max_aft_deviation
                return -benefit_factor * 2.0  # Max 2% benefit
            return 0.0

    def check_cg_limits(self, cg_percent_mac: Optional[float] = None) -> tuple[bool, str]:
        """Check if CG is within certified limits.

        Args:
            cg_percent_mac: CG position to check (None = use current state)

        Returns:
            Tuple of (within_limits: bool, status_message: str)
        """
        if cg_percent_mac is None:
            cg_percent_mac = self._current_state.cg_percent_mac

        if cg_percent_mac < self.envelope.forward_limit_percent_mac:
            delta = self.envelope.forward_limit_percent_mac - cg_percent_mac
            return (
                False,
                f"CG {cg_percent_mac:.1f}% MAC forward of limit "
                f"{self.envelope.forward_limit_percent_mac:.1f}% (Δ{delta:.1f}%)"
            )

        if cg_percent_mac > self.envelope.aft_limit_percent_mac:
            delta = cg_percent_mac - self.envelope.aft_limit_percent_mac
            return (
                False,
                f"CG {cg_percent_mac:.1f}% MAC aft of limit "
                f"{self.envelope.aft_limit_percent_mac:.1f}% (Δ{delta:.1f}%)"
            )

        return True, f"CG {cg_percent_mac:.1f}% MAC within limits"

    def get_cg_margin(self) -> dict[str, float]:
        """Get CG margins from limits.

        Returns:
            Dictionary with forward_margin and aft_margin (% MAC)
        """
        cg = self._current_state.cg_percent_mac

        return {
            "forward_margin": cg - self.envelope.forward_limit_percent_mac,
            "aft_margin": self.envelope.aft_limit_percent_mac - cg,
        }

    def get_cg_state(self) -> CGState:
        """Get current CG state.

        Returns:
            Current CGState
        """
        return self._current_state

    def get_adjusted_fuel_flow(self, base_fuel_flow_lbs_hr: float) -> float:
        """Calculate fuel flow adjusted for CG effects.

        Args:
            base_fuel_flow_lbs_hr: Base fuel flow rate

        Returns:
            Adjusted fuel flow including CG penalty
        """
        penalty_factor = 1.0 + (self._current_state.fuel_burn_penalty_percent / 100.0)
        return base_fuel_flow_lbs_hr * penalty_factor

    def estimate_cg_after_fuel_burn(
        self,
        fuel_burned_lbs: float,
        fuel_moment_reduction: float,
        current_gross_weight: float
    ) -> float:
        """Estimate CG position after fuel burn.

        Useful for predicting CG movement during flight.

        Args:
            fuel_burned_lbs: Amount of fuel to burn
            fuel_moment_reduction: Reduction in fuel moment
            current_gross_weight: Current gross weight

        Returns:
            Estimated CG position (% MAC)
        """
        # New weight
        new_weight = current_gross_weight - fuel_burned_lbs

        if new_weight <= 0:
            return self._current_state.cg_percent_mac

        # Estimate new moment
        current_moment = self._current_state.cg_station_inches * current_gross_weight
        new_moment = current_moment - fuel_moment_reduction

        # New CG
        new_cg_station = new_moment / new_weight

        # Convert to % MAC
        mac_leading_edge = 750.0
        cg_from_mac_le = new_cg_station - mac_leading_edge
        new_cg_percent_mac = (cg_from_mac_le / self.envelope.mac_inches) * 100

        return new_cg_percent_mac


# CG envelope data by aircraft type
# Format: forward limit, aft limit, MAC length
CG_DATA: dict[str, CGEnvelope] = {
    # Wide-body
    "B77W": CGEnvelope(
        forward_limit_percent_mac=8.0,
        aft_limit_percent_mac=32.0,
        mac_inches=340.0,
    ),
    "B773": CGEnvelope(
        forward_limit_percent_mac=8.0,
        aft_limit_percent_mac=32.0,
        mac_inches=340.0,
    ),
    "B772": CGEnvelope(
        forward_limit_percent_mac=8.0,
        aft_limit_percent_mac=32.0,
        mac_inches=340.0,
    ),
    "B788": CGEnvelope(
        forward_limit_percent_mac=9.0,
        aft_limit_percent_mac=34.0,
        mac_inches=320.0,
    ),
    "B789": CGEnvelope(
        forward_limit_percent_mac=9.0,
        aft_limit_percent_mac=34.0,
        mac_inches=320.0,
    ),
    "B763": CGEnvelope(
        forward_limit_percent_mac=10.0,
        aft_limit_percent_mac=36.0,
        mac_inches=280.0,
    ),
    "B764": CGEnvelope(
        forward_limit_percent_mac=10.0,
        aft_limit_percent_mac=36.0,
        mac_inches=280.0,
    ),
    "A333": CGEnvelope(
        forward_limit_percent_mac=11.0,
        aft_limit_percent_mac=38.0,
        mac_inches=300.0,
    ),
    "A332": CGEnvelope(
        forward_limit_percent_mac=11.0,
        aft_limit_percent_mac=38.0,
        mac_inches=300.0,
    ),
    "A359": CGEnvelope(
        forward_limit_percent_mac=11.0,
        aft_limit_percent_mac=37.0,
        mac_inches=310.0,
    ),
    "A35K": CGEnvelope(
        forward_limit_percent_mac=11.0,
        aft_limit_percent_mac=37.0,
        mac_inches=310.0,
    ),
    "A388": CGEnvelope(
        forward_limit_percent_mac=13.0,
        aft_limit_percent_mac=39.0,
        mac_inches=360.0,
    ),

    # Narrow-body
    "A320": CGEnvelope(
        forward_limit_percent_mac=15.0,
        aft_limit_percent_mac=40.0,
        mac_inches=160.0,
    ),
    "A321": CGEnvelope(
        forward_limit_percent_mac=15.0,
        aft_limit_percent_mac=40.0,
        mac_inches=165.0,
    ),
    "A319": CGEnvelope(
        forward_limit_percent_mac=15.0,
        aft_limit_percent_mac=40.0,
        mac_inches=155.0,
    ),
    "A20N": CGEnvelope(
        forward_limit_percent_mac=15.0,
        aft_limit_percent_mac=40.0,
        mac_inches=160.0,
    ),
    "B738": CGEnvelope(
        forward_limit_percent_mac=15.0,
        aft_limit_percent_mac=39.0,
        mac_inches=155.0,
    ),
    "B739": CGEnvelope(
        forward_limit_percent_mac=15.0,
        aft_limit_percent_mac=39.0,
        mac_inches=158.0,
    ),
    "B737": CGEnvelope(
        forward_limit_percent_mac=15.0,
        aft_limit_percent_mac=39.0,
        mac_inches=150.0,
    ),
    "B37M": CGEnvelope(
        forward_limit_percent_mac=15.0,
        aft_limit_percent_mac=39.0,
        mac_inches=155.0,
    ),

    # Regional jets
    "CRJ2": CGEnvelope(
        forward_limit_percent_mac=18.0,
        aft_limit_percent_mac=42.0,
        mac_inches=120.0,
    ),
    "CRJ7": CGEnvelope(
        forward_limit_percent_mac=18.0,
        aft_limit_percent_mac=42.0,
        mac_inches=125.0,
    ),
    "CRJ9": CGEnvelope(
        forward_limit_percent_mac=18.0,
        aft_limit_percent_mac=42.0,
        mac_inches=125.0,
    ),
    "E170": CGEnvelope(
        forward_limit_percent_mac=17.0,
        aft_limit_percent_mac=41.0,
        mac_inches=130.0,
    ),
    "E175": CGEnvelope(
        forward_limit_percent_mac=17.0,
        aft_limit_percent_mac=41.0,
        mac_inches=130.0,
    ),
    "E190": CGEnvelope(
        forward_limit_percent_mac=17.0,
        aft_limit_percent_mac=41.0,
        mac_inches=140.0,
    ),
}

# Default envelope for unknown types
DEFAULT_CG_ENVELOPE = CGEnvelope(
    forward_limit_percent_mac=15.0,
    aft_limit_percent_mac=40.0,
    mac_inches=160.0,
)

# Optimal CG positions by aircraft type (% MAC)
# Typically around 25% for best performance/efficiency
OPTIMAL_CG: dict[str, float] = {
    # Wide-body - slightly aft for efficiency
    "B77W": 22.0,
    "B773": 22.0,
    "B772": 22.0,
    "B788": 23.0,
    "B789": 23.0,
    "B763": 24.0,
    "B764": 24.0,
    "A333": 26.0,
    "A332": 26.0,
    "A359": 25.0,
    "A35K": 25.0,
    "A388": 27.0,

    # Narrow-body
    "A320": 28.0,
    "A321": 28.0,
    "A319": 28.0,
    "A20N": 28.0,
    "B738": 27.0,
    "B739": 27.0,
    "B737": 27.0,
    "B37M": 27.0,

    # Regional jets
    "CRJ2": 30.0,
    "CRJ7": 30.0,
    "CRJ9": 30.0,
    "E170": 29.0,
    "E175": 29.0,
    "E190": 29.0,
}

DEFAULT_OPTIMAL_CG = 25.0


def create_cg_manager(aircraft_type: str) -> CGManager:
    """Create a CG manager for an aircraft.

    Factory function to create properly configured manager with
    aircraft-specific CG envelope and optimal position.

    Args:
        aircraft_type: ICAO aircraft type code

    Returns:
        CGManager configured for aircraft type

    Example:
        >>> manager = create_cg_manager("B738")
        >>> manager.envelope.forward_limit_percent_mac
        15.0
        >>> manager.optimal_cg_percent_mac
        27.0
    """
    envelope = CG_DATA.get(aircraft_type, DEFAULT_CG_ENVELOPE)
    optimal_cg = OPTIMAL_CG.get(aircraft_type, DEFAULT_OPTIMAL_CG)

    # Aircraft-specific empty CG and payload arm (simplified)
    # In reality these would come from aircraft performance data
    empty_cg_map = {
        "B77W": 850.0,
        "B773": 840.0,
        "B772": 835.0,
        "B788": 825.0,
        "B789": 830.0,
        "A333": 820.0,
        "A332": 815.0,
    }

    empty_cg_station = empty_cg_map.get(aircraft_type, 800.0)

    return CGManager(
        aircraft_type=aircraft_type,
        envelope=envelope,
        optimal_cg_percent_mac=optimal_cg,
        empty_cg_station_inches=empty_cg_station,
    )
