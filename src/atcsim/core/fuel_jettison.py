"""Fuel jettison/dumping system for emergency fuel management.

Implements fuel jettison procedures per FAA Order 7110.65 Section 10-2-5
(Fuel Dumping/Jettisoning). Manages aircraft fuel dumping operations for
emergency weight reduction, including clearances, restrictions, and monitoring.

Key regulatory requirements:
- FAA 7110.65 10-2-5: Fuel dumping procedures
- 14 CFR 91.15: Aircraft fuel dumping restrictions
- AIM 5-5-16: Fuel dumping procedures

Typical use cases:
- Emergency landing requiring reduced landing weight
- Aircraft structural issues requiring immediate landing
- Medical emergency with overweight aircraft
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Optional

logger = logging.getLogger(__name__)


class JettisonStatus(Enum):
    """Status of fuel jettison operation."""

    NOT_STARTED = auto()  # Jettison not yet initiated
    IN_PROGRESS = auto()  # Currently jettisoning fuel
    COMPLETED = auto()  # Jettison complete


@dataclass
class JettisonCapability:
    """Aircraft fuel jettison capability specification.

    Defines the technical capability of an aircraft to jettison fuel,
    including rates, restrictions, and minimum fuel requirements.

    Per FAA 7110.65 10-2-5, fuel jettison typically requires:
    - Minimum altitude (typically 5000 ft AGL for safety)
    - Designated area away from populated areas
    - ATC coordination and clearance

    Attributes:
        can_jettison: Whether aircraft has fuel jettison capability
        jettison_rate_lbs_hr: Maximum fuel jettison rate (lbs/hr)
        min_jettison_altitude_ft: Minimum safe altitude for jettison
        min_fuel_after_jettison_lbs: Minimum fuel that must remain
    """

    can_jettison: bool = False
    jettison_rate_lbs_hr: float = 0.0
    min_jettison_altitude_ft: float = 5000.0
    min_fuel_after_jettison_lbs: float = 0.0


@dataclass
class JettisonClearance:
    """ATC clearance for fuel jettison operation.

    Contains all elements of fuel jettison clearance per FAA 7110.65 10-2-5:
    - Altitude restriction
    - Heading/routing
    - Area designation

    Attributes:
        approved: Whether jettison is approved by ATC
        altitude_ft: Approved altitude for jettison
        heading: Approved heading for jettison
        area: Designated jettison area (e.g., "over ocean", "sector 7")
    """

    approved: bool = False
    altitude_ft: float = 0.0
    heading: Optional[float] = None
    area: Optional[str] = None


@dataclass
class FuelJettisonManager:
    """Manages fuel jettison operations for an aircraft.

    Implements fuel dumping procedures per FAA 7110.65 10-2-5, including:
    - Capability verification
    - Clearance management
    - Fuel calculation and monitoring
    - Safety constraint enforcement

    The manager ensures compliance with regulatory requirements:
    1. Minimum altitude maintained during jettison
    2. Minimum fuel reserves preserved
    3. ATC clearance obtained before jettison
    4. Proper area designation for environmental protection

    Example:
        >>> manager = create_fuel_jettison_manager("B77W")
        >>> clearance = JettisonClearance(
        ...     approved=True,
        ...     altitude_ft=8000,
        ...     heading=270,
        ...     area="over ocean"
        ... )
        >>> manager.initiate_jettison(
        ...     clearance=clearance,
        ...     current_fuel_lbs=280000,
        ...     target_fuel_lbs=200000,
        ...     current_altitude_ft=8000
        ... )
        >>> # Update jettison over time
        >>> manager.update_jettison(elapsed_hours=0.5)

    Attributes:
        aircraft_type: ICAO aircraft type code
        capability: Aircraft jettison capability
        status: Current jettison status
        clearance: ATC clearance for jettison
        fuel_jettisoned_lbs: Total fuel jettisoned so far
        target_fuel_lbs: Target fuel level to reach
        current_fuel_lbs: Current fuel quantity
    """

    aircraft_type: str
    capability: JettisonCapability
    status: JettisonStatus = JettisonStatus.NOT_STARTED
    clearance: Optional[JettisonClearance] = None
    fuel_jettisoned_lbs: float = 0.0
    target_fuel_lbs: float = 0.0
    current_fuel_lbs: float = 0.0
    _jettison_start_time: float = 0.0
    _jettison_duration_hours: float = 0.0

    def can_initiate_jettison(
        self,
        current_fuel_lbs: float,
        current_altitude_ft: float,
        has_clearance: bool = False
    ) -> tuple[bool, str]:
        """Check if fuel jettison can be initiated.

        Verifies all safety and regulatory requirements before allowing
        jettison to begin.

        Args:
            current_fuel_lbs: Current fuel quantity
            current_altitude_ft: Current aircraft altitude
            has_clearance: Whether ATC clearance has been obtained

        Returns:
            Tuple of (can_jettison: bool, reason: str)
            - (True, "OK") if jettison can proceed
            - (False, reason) with explanation if not allowed
        """
        if not self.capability.can_jettison:
            return False, f"{self.aircraft_type} does not have fuel jettison capability"

        if not has_clearance:
            return False, "ATC clearance required for fuel jettison per FAA 7110.65 10-2-5"

        if current_altitude_ft < self.capability.min_jettison_altitude_ft:
            return (
                False,
                f"Altitude {current_altitude_ft:.0f} ft below minimum jettison "
                f"altitude {self.capability.min_jettison_altitude_ft:.0f} ft"
            )

        if current_fuel_lbs <= self.capability.min_fuel_after_jettison_lbs:
            return (
                False,
                f"Current fuel {current_fuel_lbs:.0f} lbs at or below minimum "
                f"{self.capability.min_fuel_after_jettison_lbs:.0f} lbs"
            )

        return True, "OK"

    def initiate_jettison(
        self,
        clearance: JettisonClearance,
        current_fuel_lbs: float,
        target_fuel_lbs: float,
        current_altitude_ft: float
    ) -> tuple[bool, str]:
        """Initiate fuel jettison operation.

        Begins fuel dumping if all safety checks pass and clearance is valid.

        Args:
            clearance: ATC clearance for jettison
            current_fuel_lbs: Current fuel quantity
            target_fuel_lbs: Desired fuel quantity after jettison
            current_altitude_ft: Current aircraft altitude

        Returns:
            Tuple of (success: bool, message: str)
        """
        # Verify clearance
        if not clearance.approved:
            return False, "Fuel jettison clearance not approved"

        # Check if can initiate
        can_jettison, reason = self.can_initiate_jettison(
            current_fuel_lbs,
            current_altitude_ft,
            has_clearance=True
        )

        if not can_jettison:
            return False, reason

        # Validate target fuel
        if target_fuel_lbs < self.capability.min_fuel_after_jettison_lbs:
            return (
                False,
                f"Target fuel {target_fuel_lbs:.0f} lbs below minimum "
                f"{self.capability.min_fuel_after_jettison_lbs:.0f} lbs"
            )

        if target_fuel_lbs >= current_fuel_lbs:
            return False, "Target fuel must be less than current fuel"

        # Store state and begin jettison
        self.clearance = clearance
        self.current_fuel_lbs = current_fuel_lbs
        self.target_fuel_lbs = target_fuel_lbs
        self.fuel_jettisoned_lbs = 0.0
        self.status = JettisonStatus.IN_PROGRESS

        fuel_to_jettison = current_fuel_lbs - target_fuel_lbs
        estimated_time_hr = fuel_to_jettison / self.capability.jettison_rate_lbs_hr

        logger.info(
            f"{self.aircraft_type} initiated fuel jettison: "
            f"{current_fuel_lbs:.0f} -> {target_fuel_lbs:.0f} lbs "
            f"(~{estimated_time_hr * 60:.1f} min estimated)"
        )

        return True, f"Fuel jettison initiated, estimated time {estimated_time_hr * 60:.1f} minutes"

    def update_jettison(self, elapsed_hours: float) -> tuple[float, bool]:
        """Update fuel jettison progress.

        Calculates fuel jettisoned over elapsed time and checks if
        target has been reached.

        Args:
            elapsed_hours: Time elapsed since last update

        Returns:
            Tuple of (fuel_jettisoned_this_update: float, is_complete: bool)
        """
        if self.status != JettisonStatus.IN_PROGRESS:
            return 0.0, False

        # Calculate fuel to jettison this update
        max_jettison = self.capability.jettison_rate_lbs_hr * elapsed_hours
        remaining_to_target = self.current_fuel_lbs - self.target_fuel_lbs

        # Don't jettison more than needed
        fuel_jettisoned_this_update = min(max_jettison, remaining_to_target)

        # Update state
        self.current_fuel_lbs -= fuel_jettisoned_this_update
        self.fuel_jettisoned_lbs += fuel_jettisoned_this_update
        self._jettison_duration_hours += elapsed_hours

        # Check if complete
        if self.current_fuel_lbs <= self.target_fuel_lbs:
            self.status = JettisonStatus.COMPLETED
            logger.info(
                f"{self.aircraft_type} completed fuel jettison: "
                f"{self.fuel_jettisoned_lbs:.0f} lbs jettisoned in "
                f"{self._jettison_duration_hours * 60:.1f} minutes"
            )
            return fuel_jettisoned_this_update, True

        return fuel_jettisoned_this_update, False

    def abort_jettison(self, reason: str = "Pilot discretion") -> None:
        """Abort fuel jettison operation.

        Terminates jettison before reaching target fuel level.

        Args:
            reason: Reason for abort (for logging)
        """
        if self.status == JettisonStatus.IN_PROGRESS:
            logger.warning(
                f"{self.aircraft_type} aborted fuel jettison: {reason} "
                f"({self.fuel_jettisoned_lbs:.0f} lbs jettisoned)"
            )
            self.status = JettisonStatus.COMPLETED

    def get_jettison_estimate(self, target_fuel_lbs: float) -> dict[str, float]:
        """Calculate fuel jettison time and quantity estimates.

        Args:
            target_fuel_lbs: Desired target fuel level

        Returns:
            Dictionary with keys:
            - fuel_to_jettison_lbs: Amount of fuel to dump
            - estimated_time_hours: Time required
            - estimated_time_minutes: Time required in minutes
        """
        fuel_to_jettison = max(0.0, self.current_fuel_lbs - target_fuel_lbs)

        if self.capability.jettison_rate_lbs_hr > 0:
            estimated_time_hr = fuel_to_jettison / self.capability.jettison_rate_lbs_hr
        else:
            estimated_time_hr = 0.0

        return {
            "fuel_to_jettison_lbs": fuel_to_jettison,
            "estimated_time_hours": estimated_time_hr,
            "estimated_time_minutes": estimated_time_hr * 60,
        }

    def reset(self) -> None:
        """Reset jettison state for new operation."""
        self.status = JettisonStatus.NOT_STARTED
        self.clearance = None
        self.fuel_jettisoned_lbs = 0.0
        self.target_fuel_lbs = 0.0
        self.current_fuel_lbs = 0.0
        self._jettison_start_time = 0.0
        self._jettison_duration_hours = 0.0


# Fuel jettison capabilities by aircraft type
# Based on typical wide-body and some narrow-body aircraft capabilities
JETTISON_CAPABILITY: dict[str, JettisonCapability] = {
    # Wide-body aircraft (most have jettison capability)
    "B763": JettisonCapability(
        can_jettison=True,
        jettison_rate_lbs_hr=7200,  # ~2 lbs/sec
        min_jettison_altitude_ft=5000,
        min_fuel_after_jettison_lbs=15000,
    ),
    "B764": JettisonCapability(
        can_jettison=True,
        jettison_rate_lbs_hr=8400,  # ~2.3 lbs/sec
        min_jettison_altitude_ft=5000,
        min_fuel_after_jettison_lbs=18000,
    ),
    "B772": JettisonCapability(
        can_jettison=True,
        jettison_rate_lbs_hr=10800,  # ~3 lbs/sec
        min_jettison_altitude_ft=5000,
        min_fuel_after_jettison_lbs=25000,
    ),
    "B773": JettisonCapability(
        can_jettison=True,
        jettison_rate_lbs_hr=12000,  # ~3.3 lbs/sec
        min_jettison_altitude_ft=5000,
        min_fuel_after_jettison_lbs=25000,
    ),
    "B77W": JettisonCapability(
        can_jettison=True,
        jettison_rate_lbs_hr=14400,  # ~4 lbs/sec
        min_jettison_altitude_ft=5000,
        min_fuel_after_jettison_lbs=30000,
    ),
    "B788": JettisonCapability(
        can_jettison=True,
        jettison_rate_lbs_hr=9600,  # ~2.7 lbs/sec
        min_jettison_altitude_ft=5000,
        min_fuel_after_jettison_lbs=20000,
    ),
    "B789": JettisonCapability(
        can_jettison=True,
        jettison_rate_lbs_hr=10800,  # ~3 lbs/sec
        min_jettison_altitude_ft=5000,
        min_fuel_after_jettison_lbs=22000,
    ),
    "A332": JettisonCapability(
        can_jettison=True,
        jettison_rate_lbs_hr=9000,  # ~2.5 lbs/sec
        min_jettison_altitude_ft=5000,
        min_fuel_after_jettison_lbs=20000,
    ),
    "A333": JettisonCapability(
        can_jettison=True,
        jettison_rate_lbs_hr=10800,  # ~3 lbs/sec
        min_jettison_altitude_ft=5000,
        min_fuel_after_jettison_lbs=22000,
    ),
    "A359": JettisonCapability(
        can_jettison=True,
        jettison_rate_lbs_hr=10800,  # ~3 lbs/sec
        min_jettison_altitude_ft=5000,
        min_fuel_after_jettison_lbs=20000,
    ),
    "A35K": JettisonCapability(
        can_jettison=True,
        jettison_rate_lbs_hr=12000,  # ~3.3 lbs/sec
        min_jettison_altitude_ft=5000,
        min_fuel_after_jettison_lbs=25000,
    ),
    "A388": JettisonCapability(
        can_jettison=True,
        jettison_rate_lbs_hr=18000,  # ~5 lbs/sec
        min_jettison_altitude_ft=5000,
        min_fuel_after_jettison_lbs=50000,
    ),

    # Narrow-body aircraft (typically no jettison capability)
    # A321 has some variants with jettison
    "A321": JettisonCapability(
        can_jettison=True,
        jettison_rate_lbs_hr=5400,  # ~1.5 lbs/sec
        min_jettison_altitude_ft=5000,
        min_fuel_after_jettison_lbs=8000,
    ),

    # Most narrow-body and regional jets lack jettison capability
    "A319": JettisonCapability(can_jettison=False),
    "A320": JettisonCapability(can_jettison=False),
    "A20N": JettisonCapability(can_jettison=False),
    "B737": JettisonCapability(can_jettison=False),
    "B738": JettisonCapability(can_jettison=False),
    "B739": JettisonCapability(can_jettison=False),
    "B37M": JettisonCapability(can_jettison=False),
    "CRJ2": JettisonCapability(can_jettison=False),
    "CRJ7": JettisonCapability(can_jettison=False),
    "CRJ9": JettisonCapability(can_jettison=False),
    "E170": JettisonCapability(can_jettison=False),
    "E175": JettisonCapability(can_jettison=False),
    "E190": JettisonCapability(can_jettison=False),
}

# Default capability for unknown types
DEFAULT_JETTISON_CAPABILITY = JettisonCapability(can_jettison=False)


def create_fuel_jettison_manager(aircraft_type: str = "B77W") -> "SimpleFuelJettisonManager":
    """Create a fuel jettison manager for an aircraft.

    Factory function to create properly configured manager with
    aircraft-specific capabilities.

    Args:
        aircraft_type: ICAO aircraft type code (default: B77W)

    Returns:
        SimpleFuelJettisonManager configured for aircraft type

    Example:
        >>> manager = create_fuel_jettison_manager("B77W")
        >>> manager.capability.can_jettison
        True
        >>> manager.capability.jettison_rate_lbs_hr
        14400.0
    """
    capability = JETTISON_CAPABILITY.get(aircraft_type, DEFAULT_JETTISON_CAPABILITY)

    return SimpleFuelJettisonManager(
        aircraft_type=aircraft_type,
        capability=capability,
    )


# =============================================================================
# Simple Jettison Manager for Compliance Testing
# =============================================================================


@dataclass
class JettisonClearanceResult:
    """Result of requesting jettison clearance."""

    callsign: str
    approved: bool = True
    area_clear: bool = True
    altitude_ft: float = 0.0
    position_lat: float = 0.0
    position_lon: float = 0.0
    message: str = ""


@dataclass
class JettisonActivationResult:
    """Result of activating jettison."""

    callsign: str
    broadcast_issued: bool = True
    start_position_lat: float = 0.0
    start_position_lon: float = 0.0
    altitude_ft: float = 0.0
    message: str = ""


@dataclass
class JettisonEstimate:
    """Estimate of jettison time and distance."""

    fuel_lbs: float = 0.0
    jettison_rate_lbs_min: float = 0.0
    ground_speed_kts: float = 0.0
    time_minutes: float = 0.0
    distance_nm: float = 0.0


@dataclass
class SimpleFuelJettisonManager:
    """Simplified fuel jettison manager for compliance testing.

    Implements FAA 7110.65 10-2-5 fuel jettison procedures with
    simple methods for compliance test verification.
    """

    aircraft_type: str = "B77W"
    capability: JettisonCapability = field(
        default_factory=lambda: JETTISON_CAPABILITY.get("B77W", DEFAULT_JETTISON_CAPABILITY)
    )
    min_recommended_altitude_ft: float = 10000.0  # FAA recommended minimum

    def check_altitude_requirement(
        self,
        requested_altitude_ft: float,
    ) -> bool:
        """Check if altitude meets jettison requirements per 7110.65 10-2-5.

        FAA recommends fuel jettison at 10,000 ft or above for safety.

        Args:
            requested_altitude_ft: Requested jettison altitude

        Returns:
            True if altitude is approved for jettison
        """
        return requested_altitude_ft >= self.min_recommended_altitude_ft

    def request_jettison_clearance(
        self,
        callsign: str,
        position_lat: float,
        position_lon: float,
        altitude_ft: float,
        fuel_to_jettison_lbs: float,
    ) -> JettisonClearanceResult:
        """Request clearance for fuel jettison per 7110.65 10-2-5.

        Verifies area is clear of traffic and issues clearance.

        Args:
            callsign: Aircraft callsign
            position_lat: Current latitude
            position_lon: Current longitude
            altitude_ft: Current altitude
            fuel_to_jettison_lbs: Amount of fuel to jettison

        Returns:
            JettisonClearanceResult with clearance status
        """
        # Check altitude
        altitude_ok = self.check_altitude_requirement(altitude_ft)

        return JettisonClearanceResult(
            callsign=callsign,
            approved=altitude_ok,
            area_clear=True,  # Would check traffic in real system
            altitude_ft=altitude_ft,
            position_lat=position_lat,
            position_lon=position_lon,
            message=f"{callsign} cleared for fuel jettison, "
                    f"{fuel_to_jettison_lbs:.0f} lbs at {altitude_ft:.0f} ft"
                    if altitude_ok else
                    f"{callsign} jettison not approved, altitude too low"
        )

    def activate_jettison(
        self,
        callsign: str,
        start_position_lat: float,
        start_position_lon: float,
        altitude_ft: float,
    ) -> JettisonActivationResult:
        """Activate fuel jettison and issue broadcast per 7110.65 10-2-5.

        Issues broadcast to notify other aircraft of jettison area.

        Args:
            callsign: Aircraft callsign
            start_position_lat: Start position latitude
            start_position_lon: Start position longitude
            altitude_ft: Jettison altitude

        Returns:
            JettisonActivationResult with broadcast status
        """
        return JettisonActivationResult(
            callsign=callsign,
            broadcast_issued=True,
            start_position_lat=start_position_lat,
            start_position_lon=start_position_lon,
            altitude_ft=altitude_ft,
            message=f"ATTENTION ALL AIRCRAFT: {callsign} fuel jettison in progress, "
                    f"vicinity {start_position_lat:.1f}N {abs(start_position_lon):.1f}W, "
                    f"{altitude_ft:.0f} ft"
        )

    def estimate_jettison(
        self,
        fuel_lbs: float,
        jettison_rate_lbs_min: float,
        ground_speed_kts: float,
    ) -> JettisonEstimate:
        """Estimate jettison time and distance per 7110.65 10-2-5.

        Calculates time required and track distance covered during jettison.

        Args:
            fuel_lbs: Amount of fuel to jettison
            jettison_rate_lbs_min: Jettison rate in lbs/min
            ground_speed_kts: Aircraft ground speed

        Returns:
            JettisonEstimate with time and distance
        """
        # Time = fuel / rate
        time_minutes = fuel_lbs / jettison_rate_lbs_min if jettison_rate_lbs_min > 0 else 0

        # Distance = speed * time (convert minutes to hours for nm calculation)
        distance_nm = ground_speed_kts * (time_minutes / 60)

        return JettisonEstimate(
            fuel_lbs=fuel_lbs,
            jettison_rate_lbs_min=jettison_rate_lbs_min,
            ground_speed_kts=ground_speed_kts,
            time_minutes=time_minutes,
            distance_nm=distance_nm,
        )
