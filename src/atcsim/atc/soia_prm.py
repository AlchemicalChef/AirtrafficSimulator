"""SOIA/PRM parallel approach operations.

Manages Simultaneous Offset Instrument Approach (SOIA) and Precision Runway
Monitor (PRM) operations for closely-spaced parallel runways.

References:
- FAA 7110.65 5-9-7: Simultaneous Independent Parallel ILS/RNAV/GLS Approaches
- AIM 5-4-14: Parallel ILS Approaches (Simultaneous Close Parallel)
- FAA Order 7110.308: PRM Procedures
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum, auto
from typing import Optional


logger = logging.getLogger(__name__)


class SOIAApproachType(Enum):
    """
    Type of parallel approach operation.

    Per FAA 7110.65 5-9-7 and FAA Order 7110.308.
    """

    # Standard parallel approaches (>= 4300 ft spacing)
    PRM = auto()  # Precision Runway Monitor (< 4300 ft, >= 3000 ft)

    # Simultaneous Offset Instrument Approach (< 3000 ft)
    SOIA = auto()  # Uses offset approach with steep glidepath

    # Converging Simultaneous Precision Approach
    CSPA = auto()  # Special case with converging final approach courses


@dataclass
class SOIAConfiguration:
    """
    Configuration for SOIA/PRM operations.

    Defines the parallel runway geometry and operational parameters
    for closely-spaced parallel approaches.

    Per FAA Order 7110.308, PRM requires:
    - Final monitor controller
    - High-update radar (1 second updates)
    - No Transgression Zone (NTZ) monitoring
    - Precision monitoring system
    """

    airport: str

    # Runway identifiers
    primary_runway: str  # e.g., "28L"
    offset_runway: str  # e.g., "28R"

    # Runway spacing (centerline to centerline)
    runway_spacing_ft: int

    # Offset angle for SOIA (degrees)
    offset_angle_deg: Optional[float] = None

    # No Transgression Zone (NTZ) width (feet per side)
    ntz_width_ft: int = 2000

    # Approach type
    approach_type: SOIAApproachType = SOIAApproachType.PRM

    # Equipment requirements
    requires_prm_monitor: bool = True
    requires_breakout_instructions: bool = True

    # Operational limits
    min_visibility_sm: float = 3.0
    min_ceiling_ft: int = 1000

    # Special procedures
    requires_special_pilot_training: bool = True
    requires_pbn_rnav: bool = False  # Required for RNAV/RNP PRM

    def __post_init__(self):
        """Validate configuration."""
        # Validate runway spacing based on approach type
        if self.approach_type == SOIAApproachType.PRM:
            if self.runway_spacing_ft >= 4300:
                logger.warning(
                    f"PRM typically used for spacing < 4300 ft, "
                    f"current spacing: {self.runway_spacing_ft} ft"
                )
        elif self.approach_type == SOIAApproachType.SOIA:
            if self.runway_spacing_ft >= 3000:
                logger.warning(
                    f"SOIA typically used for spacing < 3000 ft, "
                    f"current spacing: {self.runway_spacing_ft} ft"
                )
            if self.offset_angle_deg is None:
                logger.warning("SOIA requires offset angle")

        logger.info(
            f"SOIA/PRM configuration for {self.airport}: "
            f"{self.primary_runway}/{self.offset_runway}, "
            f"spacing {self.runway_spacing_ft}ft, "
            f"type {self.approach_type.name}"
        )


@dataclass
class PRMMonitorState:
    """
    State of PRM monitoring system.

    Tracks the status of precision runway monitoring for
    transgression detection and breakout management.
    """

    # Monitor active
    is_active: bool = False

    # No Transgression Zone (NTZ) clear
    no_transgression_zone_clear: bool = True

    # Last radar update time
    last_update_time: Optional[datetime] = None

    # Update rate (seconds) - must be <= 1.0 second for PRM
    radar_update_rate_sec: float = 1.0

    # Transgression alerts
    active_transgressions: list[str] = field(default_factory=list)

    # Breakout issued
    breakouts_issued: list[tuple[str, str]] = field(default_factory=list)
    # (callsign, reason)

    def check_update_rate(self) -> bool:
        """
        Verify radar update rate meets PRM requirements.

        Per FAA Order 7110.308, PRM requires 1-second radar updates.

        Returns:
            True if update rate is adequate
        """
        return self.radar_update_rate_sec <= 1.0


@dataclass
class SOIAApproachClearance:
    """
    SOIA/PRM approach clearance information.

    Contains all elements required for SOIA/PRM approach clearance
    per FAA 7110.65 5-9-7.
    """

    callsign: str
    runway: str
    approach_type: str  # "ILS PRM", "RNAV PRM", "LDA PRM"

    # Altitude restrictions
    cleared_altitude_ft: Optional[int] = None

    # Special instructions
    maintain_visual_separation: bool = False
    monitor_tower_frequency: Optional[float] = None

    # PRM-specific
    advised_prm_procedures: bool = False
    breakout_instructions_acknowledged: bool = False

    def get_phraseology(self) -> str:
        """
        Generate clearance phraseology per FAA 7110.65 5-9-7.

        Returns:
            ATC clearance phraseology
        """
        clearance = f"{self.callsign}, cleared {self.approach_type} Runway {self.runway}"

        if self.cleared_altitude_ft:
            clearance += f", maintain {self.cleared_altitude_ft}"

        if self.maintain_visual_separation:
            clearance += ", maintain visual separation"

        if self.monitor_tower_frequency:
            clearance += f", monitor tower {self.monitor_tower_frequency}"

        return clearance


class SOIAManager:
    """
    Manages SOIA/PRM approach operations.

    Coordinates closely-spaced parallel approaches with precision
    runway monitoring and breakout procedures per FAA 7110.65 5-9-7.

    Per FAA Order 7110.308, PRM operations require:
    1. Final monitor controller dedicated to monitoring NTZ
    2. High-update surveillance (1-second updates)
    3. No Transgression Zone (NTZ) between final approach courses
    4. Standard breakout phraseology and procedures
    5. Special pilot training and airport qualification

    References:
    - FAA 7110.65 5-9-7: Simultaneous Independent ILS/RNAV/GLS Approaches
    - FAA Order 7110.308: Precision Runway Monitor (PRM) Procedures
    - AIM 5-4-14: Parallel ILS Approaches
    """

    def __init__(self, configuration: SOIAConfiguration):
        """
        Initialize SOIA/PRM manager.

        Args:
            configuration: SOIA/PRM configuration
        """
        self.config = configuration

        # PRM monitor state
        self.monitor_state = PRMMonitorState()

        # Active approaches on each runway
        self.primary_approaches: dict[str, SOIAApproachClearance] = {}
        self.offset_approaches: dict[str, SOIAApproachClearance] = {}

        # Statistics
        self.total_approaches: int = 0
        self.total_breakouts: int = 0
        self.total_transgressions: int = 0

        logger.info(
            f"SOIAManager initialized for {configuration.airport}: "
            f"{configuration.primary_runway}/{configuration.offset_runway}"
        )

    def activate_prm_monitor(self) -> bool:
        """
        Activate PRM monitoring system.

        Verifies that all requirements are met before activating
        precision runway monitoring.

        Returns:
            True if successfully activated
        """
        # Check configuration requirements
        if not self.config.requires_prm_monitor:
            logger.warning("Configuration does not require PRM monitor")
            return False

        # Verify radar update rate
        if not self.monitor_state.check_update_rate():
            logger.error(
                f"Radar update rate {self.monitor_state.radar_update_rate_sec}s "
                f"exceeds PRM requirement of 1.0s"
            )
            return False

        self.monitor_state.is_active = True
        self.monitor_state.last_update_time = datetime.now(timezone.utc)

        logger.info("PRM monitor activated")
        return True

    def deactivate_prm_monitor(self) -> None:
        """Deactivate PRM monitoring system."""
        self.monitor_state.is_active = False
        logger.info("PRM monitor deactivated")

    def can_conduct_operations(
        self,
        ceiling_ft: Optional[int],
        visibility_sm: float,
    ) -> tuple[bool, str]:
        """
        Check if weather meets SOIA/PRM minimums.

        Args:
            ceiling_ft: Current ceiling in feet
            visibility_sm: Current visibility in statute miles

        Returns:
            Tuple of (can_conduct, reason)
        """
        # Check visibility
        if visibility_sm < self.config.min_visibility_sm:
            return False, (
                f"Visibility {visibility_sm} SM below minimum "
                f"{self.config.min_visibility_sm} SM"
            )

        # Check ceiling
        if ceiling_ft is not None and ceiling_ft < self.config.min_ceiling_ft:
            return False, (
                f"Ceiling {ceiling_ft} ft below minimum "
                f"{self.config.min_ceiling_ft} ft"
            )

        # Verify PRM monitor active
        if self.config.requires_prm_monitor and not self.monitor_state.is_active:
            return False, "PRM monitor not active"

        return True, "Weather meets SOIA/PRM minimums"

    def clear_approach(
        self,
        callsign: str,
        runway: str,
        approach_type: str,
        altitude_ft: Optional[int] = None,
    ) -> Optional[SOIAApproachClearance]:
        """
        Issue SOIA/PRM approach clearance.

        Args:
            callsign: Aircraft callsign
            runway: Runway identifier
            approach_type: Approach type (e.g., "ILS PRM", "RNAV PRM")
            altitude_ft: Cleared altitude

        Returns:
            Approach clearance or None if not authorized
        """
        # Verify runway is part of configuration
        if runway not in (self.config.primary_runway, self.config.offset_runway):
            logger.warning(
                f"Runway {runway} not part of SOIA/PRM configuration"
            )
            return None

        # Create clearance
        clearance = SOIAApproachClearance(
            callsign=callsign,
            runway=runway,
            approach_type=approach_type,
            cleared_altitude_ft=altitude_ft,
            advised_prm_procedures=self.config.requires_prm_monitor,
        )

        # Track approach
        if runway == self.config.primary_runway:
            self.primary_approaches[callsign] = clearance
        else:
            self.offset_approaches[callsign] = clearance

        self.total_approaches += 1

        logger.info(
            f"Cleared {callsign} for {approach_type} Runway {runway}"
        )

        return clearance

    def check_ntz_transgression(
        self,
        callsign: str,
        lateral_deviation_ft: float,
        assigned_runway: str,
    ) -> bool:
        """
        Check if aircraft is transgressing the No Transgression Zone.

        Per FAA Order 7110.308, the NTZ is a 2000-foot-wide zone
        between the two final approach courses. Any penetration
        requires immediate breakout instructions.

        Args:
            callsign: Aircraft callsign
            lateral_deviation_ft: Lateral deviation from centerline (positive = right)
            assigned_runway: Runway aircraft is cleared to

        Returns:
            True if transgressing NTZ
        """
        # Determine which side of NTZ the aircraft should be on
        if assigned_runway == self.config.primary_runway:
            # Aircraft on primary runway - check if deviating toward offset runway
            # NTZ starts at runway spacing / 2 - ntz_width / 2
            ntz_threshold = (self.config.runway_spacing_ft / 2) - (self.config.ntz_width_ft / 2)

            if lateral_deviation_ft > ntz_threshold:
                logger.warning(
                    f"NTZ TRANSGRESSION: {callsign} on {assigned_runway} "
                    f"deviating {lateral_deviation_ft}ft (threshold: {ntz_threshold}ft)"
                )
                return True

        elif assigned_runway == self.config.offset_runway:
            # Aircraft on offset runway - check if deviating toward primary runway
            ntz_threshold = -(self.config.runway_spacing_ft / 2) + (self.config.ntz_width_ft / 2)

            if lateral_deviation_ft < ntz_threshold:
                logger.warning(
                    f"NTZ TRANSGRESSION: {callsign} on {assigned_runway} "
                    f"deviating {lateral_deviation_ft}ft (threshold: {ntz_threshold}ft)"
                )
                return True

        return False

    def issue_breakout(
        self,
        callsign: str,
        reason: str,
        breakout_heading: int,
        breakout_altitude_ft: int,
    ) -> str:
        """
        Issue breakout instructions.

        Per FAA Order 7110.308, breakout phraseology must be:
        "TRAFFIC ALERT, (callsign) TURN (left/right) IMMEDIATELY,
        HEADING (degrees), CLIMB AND MAINTAIN (altitude)"

        Args:
            callsign: Aircraft callsign
            reason: Reason for breakout
            breakout_heading: Heading to fly
            breakout_altitude_ft: Altitude to maintain

        Returns:
            Breakout phraseology
        """
        # Determine turn direction from current runway
        turn_direction = "left"  # Default

        # Record breakout
        self.monitor_state.breakouts_issued.append((callsign, reason))
        self.total_breakouts += 1

        # Remove from approach tracking
        self.primary_approaches.pop(callsign, None)
        self.offset_approaches.pop(callsign, None)

        # Generate phraseology per FAA Order 7110.308
        phraseology = (
            f"TRAFFIC ALERT, {callsign} TURN {turn_direction.upper()} IMMEDIATELY, "
            f"HEADING {breakout_heading:03d}, CLIMB AND MAINTAIN {breakout_altitude_ft}"
        )

        logger.warning(f"BREAKOUT ISSUED: {phraseology} - Reason: {reason}")

        return phraseology

    def update_radar(
        self,
        aircraft_positions: dict[str, tuple[float, float]],
        current_time: Optional[datetime] = None,
    ) -> list[str]:
        """
        Update radar surveillance and check for NTZ transgressions.

        Per FAA Order 7110.308, PRM requires 1-second radar updates.

        Args:
            aircraft_positions: Dict of callsign -> (lateral_deviation_ft, distance_from_threshold_nm)
            current_time: Current time (defaults to now)

        Returns:
            List of callsigns requiring breakout
        """
        if current_time is None:
            current_time = datetime.now(timezone.utc)

        self.monitor_state.last_update_time = current_time

        breakout_required = []
        self.monitor_state.active_transgressions = []

        # Check each aircraft on approach
        all_approaches = {**self.primary_approaches, **self.offset_approaches}

        for callsign, clearance in all_approaches.items():
            if callsign in aircraft_positions:
                lateral_dev, distance_nm = aircraft_positions[callsign]

                # Check for NTZ transgression
                if self.check_ntz_transgression(
                    callsign,
                    lateral_dev,
                    clearance.runway
                ):
                    self.monitor_state.active_transgressions.append(callsign)
                    breakout_required.append(callsign)
                    self.total_transgressions += 1

        # Update NTZ clear status
        self.monitor_state.no_transgression_zone_clear = (
            len(self.monitor_state.active_transgressions) == 0
        )

        return breakout_required

    def get_approach_count(self) -> tuple[int, int]:
        """
        Get count of active approaches.

        Returns:
            Tuple of (primary_count, offset_count)
        """
        return len(self.primary_approaches), len(self.offset_approaches)

    def complete_approach(self, callsign: str) -> None:
        """
        Mark approach as completed.

        Args:
            callsign: Aircraft callsign
        """
        removed = False

        if callsign in self.primary_approaches:
            del self.primary_approaches[callsign]
            removed = True

        if callsign in self.offset_approaches:
            del self.offset_approaches[callsign]
            removed = True

        if removed:
            logger.debug(f"Completed approach for {callsign}")

    def get_statistics(self) -> dict:
        """
        Get SOIA/PRM operation statistics.

        Returns:
            Statistics dictionary
        """
        primary_count, offset_count = self.get_approach_count()

        return {
            "airport": self.config.airport,
            "approach_type": self.config.approach_type.name,
            "prm_monitor_active": self.monitor_state.is_active,
            "ntz_clear": self.monitor_state.no_transgression_zone_clear,
            "active_approaches_primary": primary_count,
            "active_approaches_offset": offset_count,
            "total_approaches": self.total_approaches,
            "total_breakouts": self.total_breakouts,
            "total_transgressions": self.total_transgressions,
            "breakout_rate": (
                (self.total_breakouts / self.total_approaches * 100)
                if self.total_approaches > 0 else 0
            ),
        }


def create_soia_manager(configuration: SOIAConfiguration) -> SOIAManager:
    """
    Factory function to create SOIA/PRM manager.

    Args:
        configuration: SOIA/PRM configuration

    Returns:
        New SOIAManager instance
    """
    return SOIAManager(configuration)
