"""
Aircraft separation rules based on FAA Order 7110.65.

Implements radar and non-radar separation standards for terminal
and enroute operations.

Enhanced with geometric conflict detection (CPA, tau) for
accurate time-to-conflict prediction.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Optional, TYPE_CHECKING

from atcsim.entities.aircraft import Aircraft, Position3D, FlightPhase, AircraftCategory
from atcsim.utils.geometry import velocity_to_cartesian_kts
from atcsim.atc.constants import (
    TERMINAL_LATERAL_NM,
    ENROUTE_LATERAL_NM,
    TERMINAL_RADIUS_NM,
    RVSM_FLOOR_FT,
    RVSM_CEILING_FT,
    STANDARD_VERTICAL_FT,
    PREDICTION_HORIZON_SEC,
    PREDICTION_STEP_SEC,
    CONFLICT_ALERT_TIME_SEC,
    CONFLICT_WARNING_SEC,
    CONFLICT_CAUTION_SEC,
    CONFLICT_ADVISORY_SEC,
)

if TYPE_CHECKING:
    from atcsim.atc.geometric_cd import GeometricConflictDetector, ConflictResult, CPAResult


logger = logging.getLogger(__name__)


class SeparationType(Enum):
    """Type of separation applied."""

    RADAR_LATERAL = auto()  # Horizontal radar separation
    RADAR_VERTICAL = auto()  # Vertical separation
    WAKE_TURBULENCE = auto()  # Wake turbulence separation
    RUNWAY = auto()  # Runway separation
    DIVERGING = auto()  # Diverging course separation
    VISUAL = auto()  # Visual separation (pilot-applied)
    NON_RADAR = auto()  # Non-radar procedural separation


class SeparationLogicMode(Enum):
    """
    Determines whether separation requirements use OR or AND logic.

    Per FAA 7110.65:
    - EITHER: Standard radar separation - lateral OR vertical is sufficient
    - BOTH: Specific situations where both components are required
    - LATERAL_ONLY: Situations requiring only lateral separation
    - VERTICAL_ONLY: Situations requiring only vertical separation
    """

    EITHER = auto()  # Lateral OR vertical (standard radar separation)
    BOTH = auto()  # Lateral AND vertical (wake in same stratum, special cases)
    LATERAL_ONLY = auto()  # Only lateral matters (same-altitude procedures)
    VERTICAL_ONLY = auto()  # Only vertical matters (stacked holding)


class ConflictSeverity(Enum):
    """Severity level of a conflict."""

    NONE = auto()  # No conflict
    ADVISORY = auto()  # Monitor situation
    CAUTION = auto()  # May become loss of separation
    WARNING = auto()  # Loss of separation imminent
    VIOLATION = auto()  # Separation lost


@dataclass
class SeparationStandard:
    """A specific separation standard."""

    name: str
    lateral_nm: float  # Nautical miles
    vertical_ft: float  # Feet
    reference: str  # FAA 7110.65 reference
    conditions: Optional[str] = None


@dataclass
class SeparationRequirement:
    """Required separation between two aircraft."""

    leading: str  # Leading aircraft callsign
    trailing: str  # Trailing aircraft callsign
    lateral_nm: float  # Required lateral separation
    vertical_ft: float  # Required vertical separation
    separation_type: SeparationType
    standard: SeparationStandard
    notes: list[str] = field(default_factory=list)
    logic_mode: SeparationLogicMode = SeparationLogicMode.EITHER  # Per 7110.65 5-5-4

    def is_separated(
        self,
        actual_lateral_nm: float,
        actual_vertical_ft: float,
    ) -> bool:
        """
        Check if actual separation meets requirements per FAA 7110.65.

        The logic mode determines how lateral and vertical are combined:
        - EITHER: Lateral OR vertical is sufficient (standard 5-5-4)
        - BOTH: Lateral AND vertical are both required (special cases)
        - LATERAL_ONLY: Only lateral separation matters
        - VERTICAL_ONLY: Only vertical separation matters

        Args:
            actual_lateral_nm: Actual lateral separation in nm
            actual_vertical_ft: Actual vertical separation in feet

        Returns:
            True if separation requirements are met
        """
        lateral_ok = actual_lateral_nm >= self.lateral_nm
        vertical_ok = actual_vertical_ft >= self.vertical_ft

        if self.logic_mode == SeparationLogicMode.EITHER:
            return lateral_ok or vertical_ok
        elif self.logic_mode == SeparationLogicMode.BOTH:
            return lateral_ok and vertical_ok
        elif self.logic_mode == SeparationLogicMode.LATERAL_ONLY:
            return lateral_ok
        elif self.logic_mode == SeparationLogicMode.VERTICAL_ONLY:
            return vertical_ok
        else:
            # Default to standard OR logic
            return lateral_ok or vertical_ok


@dataclass
class SeparationState:
    """Current separation state between two aircraft."""

    aircraft1: str
    aircraft2: str

    # Current separation
    lateral_nm: float
    vertical_ft: float

    # Required separation
    required_lateral_nm: float
    required_vertical_ft: float

    # Status
    separation_type: SeparationType
    is_separated: bool
    severity: ConflictSeverity
    logic_mode: SeparationLogicMode = SeparationLogicMode.EITHER

    # Trends
    closing_rate_kts: float = 0.0  # Horizontal closing rate
    vertical_rate_fpm: float = 0.0  # Vertical convergence rate
    time_to_conflict_sec: Optional[float] = None  # Estimated time to loss of separation

    def __repr__(self) -> str:
        status = "OK" if self.is_separated else "CONFLICT"
        logic = "AND" if self.logic_mode == SeparationLogicMode.BOTH else "OR"
        return (
            f"Separation({self.aircraft1}/{self.aircraft2}: "
            f"{self.lateral_nm:.1f}nm/{self.vertical_ft:.0f}ft [{status}] [{logic}])"
        )


class SeparationStandards:
    """
    FAA 7110.65 separation standards.

    Reference: FAA Order 7110.65 Air Traffic Control
    """

    # ===========================================
    # Radar Separation Standards (5-5-4)
    # ===========================================

    # Terminal Area (within 40nm of radar antenna)
    TERMINAL_RADAR = SeparationStandard(
        name="Terminal Radar",
        lateral_nm=3.0,
        vertical_ft=1000,
        reference="5-5-4a",
        conditions="Within 40nm of antenna, below FL600",
    )

    # Enroute Radar
    ENROUTE_RADAR = SeparationStandard(
        name="Enroute Radar",
        lateral_nm=5.0,
        vertical_ft=1000,
        reference="5-5-4b",
        conditions="Beyond 40nm of antenna",
    )

    # RVSM Airspace (FL290-FL410)
    RVSM_VERTICAL = SeparationStandard(
        name="RVSM Vertical",
        lateral_nm=5.0,
        vertical_ft=1000,
        reference="5-5-4c",
        conditions="RVSM airspace FL290-FL410",
    )

    # Non-RVSM above FL290
    NON_RVSM_HIGH = SeparationStandard(
        name="Non-RVSM High Altitude",
        lateral_nm=5.0,
        vertical_ft=2000,
        reference="5-5-4d",
        conditions="Above FL290, non-RVSM equipped",
    )

    # ===========================================
    # Wake Turbulence Separation (5-5-4, 7-4-5)
    # ===========================================

    # IFR departures same runway (7-4-5)
    WAKE_SUPER_SUPER = SeparationStandard(
        name="Wake: Super behind Super",
        lateral_nm=0.0,  # Time-based
        vertical_ft=1000,
        reference="7-4-5",
        conditions="Super behind Super, same runway",
    )

    WAKE_SUPER_HEAVY = SeparationStandard(
        name="Wake: Heavy behind Super",
        lateral_nm=6.0,
        vertical_ft=1000,
        reference="5-5-4g",
    )

    WAKE_SUPER_LARGE = SeparationStandard(
        name="Wake: Large behind Super",
        lateral_nm=7.0,
        vertical_ft=1000,
        reference="5-5-4g",
    )

    WAKE_SUPER_SMALL = SeparationStandard(
        name="Wake: Small behind Super",
        lateral_nm=8.0,
        vertical_ft=1000,
        reference="5-5-4g",
    )

    WAKE_HEAVY_HEAVY = SeparationStandard(
        name="Wake: Heavy behind Heavy",
        lateral_nm=4.0,
        vertical_ft=1000,
        reference="5-5-4g",
    )

    WAKE_HEAVY_LARGE = SeparationStandard(
        name="Wake: Large behind Heavy",
        lateral_nm=5.0,
        vertical_ft=1000,
        reference="5-5-4g",
    )

    WAKE_HEAVY_SMALL = SeparationStandard(
        name="Wake: Small behind Heavy",
        lateral_nm=6.0,
        vertical_ft=1000,
        reference="5-5-4g",
    )

    WAKE_LARGE_SMALL = SeparationStandard(
        name="Wake: Small behind Large",
        lateral_nm=4.0,
        vertical_ft=1000,
        reference="5-5-4g",
    )

    # ===========================================
    # Runway Separation (3-10)
    # ===========================================

    RUNWAY_SAME = SeparationStandard(
        name="Same Runway",
        lateral_nm=6000 / 6076,  # 6000 feet in nm
        vertical_ft=0,
        reference="3-10-3",
        conditions="Same runway operations",
    )

    RUNWAY_PARALLEL_CLOSE = SeparationStandard(
        name="Parallel Runways <2500ft",
        lateral_nm=0.0,
        vertical_ft=0,
        reference="3-10-4",
        conditions="Parallel runways less than 2500ft apart",
    )

    RUNWAY_PARALLEL_4300 = SeparationStandard(
        name="Parallel Runways 4300ft+",
        lateral_nm=0.0,  # Diagonal allowed
        vertical_ft=0,
        reference="3-10-4",
        conditions="Parallel runways 4300ft or more apart",
    )

    # ===========================================
    # Non-Radar Separation (6-5)
    # ===========================================

    NON_RADAR_LATERAL = SeparationStandard(
        name="Non-Radar Lateral",
        lateral_nm=15.0,
        vertical_ft=1000,
        reference="6-5-1",
    )

    NON_RADAR_LONGITUDINAL = SeparationStandard(
        name="Non-Radar Longitudinal",
        lateral_nm=20.0,  # 20 min or specific distance
        vertical_ft=1000,
        reference="6-5-2",
    )


# Wake turbulence separation matrix (nm) - leading/trailing
# Wake separation applies when HEAVIER aircraft leads LIGHTER aircraft
# Per FAA 7110.65 5-5-4: separation applies to following aircraft
# When lighter leads heavier, minimum radar separation (MRS) applies instead
# MRS = 3nm terminal, 5nm enroute (handled by base separation logic)
WAKE_SEPARATION_MATRIX = {
    # Super leading - all followers need wake separation
    (AircraftCategory.SUPER, AircraftCategory.SUPER): 0.0,   # Same category = MRS only
    (AircraftCategory.SUPER, AircraftCategory.HEAVY): 6.0,
    (AircraftCategory.SUPER, AircraftCategory.LARGE): 7.0,
    (AircraftCategory.SUPER, AircraftCategory.SMALL): 8.0,
    (AircraftCategory.SUPER, AircraftCategory.LIGHT): 8.0,
    # Heavy leading - lighter followers need wake separation
    (AircraftCategory.HEAVY, AircraftCategory.SUPER): 0.0,   # Heavier following = MRS
    (AircraftCategory.HEAVY, AircraftCategory.HEAVY): 4.0,
    (AircraftCategory.HEAVY, AircraftCategory.LARGE): 5.0,
    (AircraftCategory.HEAVY, AircraftCategory.SMALL): 6.0,
    (AircraftCategory.HEAVY, AircraftCategory.LIGHT): 6.0,
    # Large leading - only small/light need wake separation
    (AircraftCategory.LARGE, AircraftCategory.SUPER): 0.0,   # Heavier following = MRS
    (AircraftCategory.LARGE, AircraftCategory.HEAVY): 0.0,   # Heavier following = MRS
    (AircraftCategory.LARGE, AircraftCategory.LARGE): 0.0,   # Same category = MRS
    (AircraftCategory.LARGE, AircraftCategory.SMALL): 4.0,
    (AircraftCategory.LARGE, AircraftCategory.LIGHT): 4.0,   # Same as small per 7110.65
    # Small leading - only light needs consideration, use MRS
    (AircraftCategory.SMALL, AircraftCategory.SUPER): 0.0,   # Heavier following = MRS
    (AircraftCategory.SMALL, AircraftCategory.HEAVY): 0.0,   # Heavier following = MRS
    (AircraftCategory.SMALL, AircraftCategory.LARGE): 0.0,   # Heavier following = MRS
    (AircraftCategory.SMALL, AircraftCategory.SMALL): 0.0,   # Same category = MRS
    (AircraftCategory.SMALL, AircraftCategory.LIGHT): 0.0,   # MRS applies - no specific wake req
    # Light leading - no wake concern for any follower
    (AircraftCategory.LIGHT, AircraftCategory.SUPER): 0.0,
    (AircraftCategory.LIGHT, AircraftCategory.HEAVY): 0.0,
    (AircraftCategory.LIGHT, AircraftCategory.LARGE): 0.0,
    (AircraftCategory.LIGHT, AircraftCategory.SMALL): 0.0,
    (AircraftCategory.LIGHT, AircraftCategory.LIGHT): 0.0,
}

# Departure wake turbulence intervals (seconds) per FAA 7110.65 3-9-6/3-9-7
WAKE_DEPARTURE_INTERVALS = {
    # Super leading - 2 min (120s) for Super/Heavy, 3 min (180s) for Large/Small/Light per 7110.65 7-4-4
    (AircraftCategory.SUPER, AircraftCategory.SUPER): 120,   # 2 min - Super still generates wake
    (AircraftCategory.SUPER, AircraftCategory.HEAVY): 120,   # 2 min
    (AircraftCategory.SUPER, AircraftCategory.LARGE): 180,   # 3 min per 7110.65 7-4-4
    (AircraftCategory.SUPER, AircraftCategory.SMALL): 180,   # 3 min
    (AircraftCategory.SUPER, AircraftCategory.LIGHT): 180,   # 3 min
    # Heavy leading - 2 min (120s) for Heavy/Large, 3 min (180s) for Small/Light per 7110.65 7-4-4
    (AircraftCategory.HEAVY, AircraftCategory.HEAVY): 120,   # 2 min per 7110.65
    (AircraftCategory.HEAVY, AircraftCategory.LARGE): 120,   # 2 min
    (AircraftCategory.HEAVY, AircraftCategory.SMALL): 180,   # 3 min per 7110.65 7-4-4
    (AircraftCategory.HEAVY, AircraftCategory.LIGHT): 180,   # 3 min for light aircraft
    # Large leading - only B757 requires intervals, but conservative 60s for small/light
    (AircraftCategory.LARGE, AircraftCategory.SMALL): 60,    # B757 specific per 7110.65
    (AircraftCategory.LARGE, AircraftCategory.LIGHT): 60,
    (AircraftCategory.SMALL, AircraftCategory.LIGHT): 60,
}


@dataclass
class ConflictPrediction:
    """Predicted conflict between two aircraft."""

    aircraft1: str
    aircraft2: str

    # Predicted closest approach
    min_lateral_nm: float
    min_vertical_ft: float
    time_to_cpa_sec: float  # Time to closest point of approach

    # Current trajectories
    aircraft1_position: Position3D
    aircraft2_position: Position3D
    aircraft1_velocity: tuple[float, float, float]  # knots in x, y, z
    aircraft2_velocity: tuple[float, float, float]

    # Conflict assessment
    severity: ConflictSeverity
    required_lateral_nm: float
    required_vertical_ft: float
    separation_lost_in_sec: Optional[float] = None


# =============================================================================
# PARALLEL RUNWAY SEPARATION (FAA 7110.65 3-10-4)
# =============================================================================

@dataclass
class ParallelRunwayConfig:
    """
    Parallel runway separation configuration per FAA 7110.65 3-10-4.

    Runway spacing determines what type of operations are permitted.
    """

    runway_pair: tuple[str, str]  # e.g., ("04L", "04R")
    spacing_ft: float  # Centerline spacing in feet
    independent_ops: bool = False  # Can conduct independent IFR approaches
    stagger_required_nm: float = 0.0  # Required stagger for dependent ops

    @property
    def same_runway_rules_apply(self) -> bool:
        """Check if runways are close enough for same-runway rules (<2500ft)."""
        return self.spacing_ft < 2500

    @property
    def dependent_only(self) -> bool:
        """Check if only dependent operations allowed (2500-4300ft)."""
        return 2500 <= self.spacing_ft < 4300

    @property
    def independent_capable(self) -> bool:
        """Check if independent operations possible (>=4300ft)."""
        return self.spacing_ft >= 4300


def get_parallel_runway_separation(
    runway_spacing_ft: float,
    operation_type: str = "APPROACH",
) -> SeparationStandard:
    """
    Get required separation for parallel runway operations per 7110.65 3-10-4.

    Args:
        runway_spacing_ft: Centerline spacing between parallel runways in feet
        operation_type: "APPROACH" or "DEPARTURE"

    Returns:
        Appropriate SeparationStandard for the runway configuration
    """
    if runway_spacing_ft < 2500:
        # Close parallels - treated as single runway for separation
        # Apply same-runway separation standards
        return SeparationStandards.RUNWAY_SAME
    elif runway_spacing_ft < 4300:
        # Dependent operations only - require stagger
        return SeparationStandards.RUNWAY_PARALLEL_CLOSE
    else:
        # Independent operations possible
        return SeparationStandards.RUNWAY_PARALLEL_4300


def validate_parallel_runway_separation(
    aircraft1: Aircraft,
    aircraft2: Aircraft,
    runway_config: ParallelRunwayConfig,
) -> tuple[bool, Optional[str]]:
    """
    Validate separation for parallel runway operations per 7110.65 3-10-4.

    Args:
        aircraft1: First aircraft (typically leader)
        aircraft2: Second aircraft (typically follower)
        runway_config: Parallel runway configuration

    Returns:
        Tuple of (separation_adequate, violation_reason)
    """
    spacing = runway_config.spacing_ft

    if spacing < 2500:
        # Close parallels - use same-runway separation
        # Calculate longitudinal distance
        distance = aircraft1.state.position.distance_to(aircraft2.state.position)

        # Wake turbulence separation applies
        wake_sep = get_wake_separation(aircraft1, aircraft2)

        if distance < wake_sep:
            return False, (
                f"Insufficient separation on close parallels: "
                f"{distance:.1f}nm < {wake_sep:.1f}nm required"
            )

    elif spacing < 4300:
        # Dependent operations - require diagonal separation
        # 1nm diagonal stagger or vertical separation
        lat_distance = aircraft1.state.position.distance_to(aircraft2.state.position)
        vert_separation = abs(
            aircraft1.state.position.altitude_msl -
            aircraft2.state.position.altitude_msl
        )

        # Per 3-10-4: diagonal separation of 1nm or 1000ft vertical
        stagger_nm = runway_config.stagger_required_nm or 1.0

        if lat_distance < stagger_nm and vert_separation < 1000:
            return False, (
                f"Dependent parallel ops require {stagger_nm:.1f}nm stagger or "
                f"1000ft vertical: got {lat_distance:.2f}nm / {vert_separation:.0f}ft"
            )

    else:
        # Independent operations - simultaneous approaches permitted
        # Per 3-10-4d: no wake turbulence separation required between
        # aircraft on parallel runways separated by 4300ft or more
        #
        # Still monitor for NMAC (Near Mid-Air Collision) as basic safety check.
        # NMAC thresholds per FAA Order 8020.11:
        # - Less than 500ft vertical AND less than 0.5nm lateral
        lat_distance = aircraft1.state.position.distance_to(aircraft2.state.position)
        vert_separation = abs(
            aircraft1.state.position.altitude_msl -
            aircraft2.state.position.altitude_msl
        )

        # NMAC check - only flag actual collision risk, not separation requirement
        NMAC_LATERAL_NM = 0.5
        NMAC_VERTICAL_FT = 500.0

        if lat_distance < NMAC_LATERAL_NM and vert_separation < NMAC_VERTICAL_FT:
            return False, (
                f"NMAC warning on independent parallels: "
                f"{lat_distance:.2f}nm lateral / {vert_separation:.0f}ft vertical"
            )

        # Log independent operation at debug level for statistics
        logger.debug(
            f"Independent parallel operation: {aircraft1.callsign}/{aircraft2.callsign} "
            f"on {runway_config.runway_pair} ({spacing:.0f}ft spacing) - "
            f"lateral {lat_distance:.2f}nm, vertical {vert_separation:.0f}ft"
        )

    return True, None


def calculate_parallel_stagger_distance(
    lead_position: Position3D,
    trail_position: Position3D,
    runway_heading: float,
) -> float:
    """
    Calculate the longitudinal stagger between aircraft on parallel runways.

    Stagger is measured along the runway centerline direction.

    Args:
        lead_position: Position of leading aircraft
        trail_position: Position of trailing aircraft
        runway_heading: Runway heading in degrees true

    Returns:
        Stagger distance in nautical miles (positive if lead is ahead)
    """
    import math

    # Calculate bearing from trail to lead
    bearing = trail_position.bearing_to(lead_position)

    # Calculate total distance
    distance = trail_position.distance_to(lead_position)

    # Project onto runway centerline
    # Angle between bearing and runway heading
    angle_diff = math.radians(bearing - runway_heading)

    # Longitudinal component (along runway)
    stagger = distance * math.cos(angle_diff)

    return stagger


class SeparationManager:
    """
    Manages separation between aircraft.

    Calculates required separation based on aircraft characteristics,
    position, and phase of flight. Detects conflicts and predicts
    future loss of separation.

    Uses geometric conflict detection (analytical CPA, tau) for
    accurate time-to-conflict prediction when enabled.
    """

    def __init__(
        self,
        is_terminal: bool = True,
        antenna_position: Optional[Position3D] = None,
        use_geometric_cd: bool = True,
    ):
        """
        Initialize separation manager.

        Args:
            is_terminal: Whether this is terminal (TRACON) or enroute (Center)
            antenna_position: Radar antenna position for distance calculations
            use_geometric_cd: Whether to use geometric conflict detection (CPA, tau)
        """
        self.is_terminal = is_terminal
        self.antenna_position = antenna_position
        self.use_geometric_cd = use_geometric_cd

        # Track active aircraft
        self._aircraft: dict[str, Aircraft] = {}

        # Cache separation states
        self._separation_cache: dict[tuple[str, str], SeparationState] = {}

        # Active conflicts
        self._conflicts: list[ConflictPrediction] = []

        # Geometric conflict detector (lazy initialized)
        self._geometric_cd: Optional[GeometricConflictDetector] = None
        if use_geometric_cd:
            self._init_geometric_cd()

    def _init_geometric_cd(self) -> None:
        """Initialize geometric conflict detector."""
        from atcsim.atc.geometric_cd import GeometricConflictDetector
        self._geometric_cd = GeometricConflictDetector(
            is_terminal=self.is_terminal,
            position_uncertainty_nm=0.1 if self.is_terminal else 0.2,
        )

    @property
    def geometric_cd(self) -> Optional[GeometricConflictDetector]:
        """Get the geometric conflict detector if enabled."""
        return self._geometric_cd

    def add_aircraft(self, aircraft: Aircraft) -> None:
        """Add an aircraft to track."""
        self._aircraft[aircraft.callsign] = aircraft
        # Clear cache entries for this aircraft
        self._clear_cache_for(aircraft.callsign)

    def remove_aircraft(self, callsign: str) -> None:
        """Remove an aircraft from tracking."""
        if callsign in self._aircraft:
            del self._aircraft[callsign]
            self._clear_cache_for(callsign)

    def _clear_cache_for(self, callsign: str) -> None:
        """Clear cached separation states involving an aircraft."""
        to_remove = [
            key for key in self._separation_cache
            if callsign in key
        ]
        for key in to_remove:
            del self._separation_cache[key]

    def get_required_separation(
        self,
        aircraft1: Aircraft,
        aircraft2: Aircraft,
    ) -> SeparationRequirement:
        """
        Get the required separation between two aircraft.

        Considers wake turbulence, radar coverage, and flight phase.

        Per FAA 7110.65 5-5-4, determines when EITHER (OR) or BOTH (AND)
        separation logic applies.
        """
        # Determine applicable standard
        lateral_nm = TERMINAL_LATERAL_NM if self.is_terminal else ENROUTE_LATERAL_NM
        vertical_ft = float(STANDARD_VERTICAL_FT)
        sep_type = SeparationType.RADAR_LATERAL
        standard = SeparationStandards.TERMINAL_RADAR if self.is_terminal else SeparationStandards.ENROUTE_RADAR
        notes = []
        logic_mode = SeparationLogicMode.EITHER  # Default: lateral OR vertical

        # Check for RVSM - validate equipment status per 7110.65 5-5-4c
        alt1 = aircraft1.state.position.altitude_msl
        alt2 = aircraft2.state.position.altitude_msl
        avg_alt = (alt1 + alt2) / 2

        if avg_alt >= RVSM_FLOOR_FT:
            # Use RVSM-aware vertical separation calculation
            vertical_ft = float(get_required_vertical_separation(aircraft1, aircraft2))

            if avg_alt <= RVSM_CEILING_FT:
                # RVSM airspace (FL290-FL410)
                if aircraft1.rvsm_equipped and aircraft2.rvsm_equipped:
                    standard = SeparationStandards.RVSM_VERTICAL
                    notes.append("RVSM airspace - both aircraft equipped")
                else:
                    standard = SeparationStandards.NON_RVSM_HIGH
                    non_rvsm = []
                    if not aircraft1.rvsm_equipped:
                        non_rvsm.append(aircraft1.callsign)
                    if not aircraft2.rvsm_equipped:
                        non_rvsm.append(aircraft2.callsign)
                    notes.append(f"Non-RVSM separation required: {', '.join(non_rvsm)} not equipped")
            else:
                # Above FL410
                standard = SeparationStandards.NON_RVSM_HIGH
                notes.append("Above RVSM airspace - 2000ft vertical required")

        # Check for wake turbulence requirements
        wake_sep = self._get_wake_separation(aircraft1, aircraft2)
        if wake_sep > lateral_nm:
            lateral_nm = wake_sep
            sep_type = SeparationType.WAKE_TURBULENCE
            notes.append(f"Wake turbulence: {aircraft1.category.name} leading {aircraft2.category.name}")

            # Determine if BOTH logic applies per 7110.65 5-5-4g and 7-4-4
            logic_mode = self._determine_wake_logic_mode(aircraft1, aircraft2, wake_sep)
            if logic_mode == SeparationLogicMode.BOTH:
                notes.append("BOTH lateral AND vertical required for wake (7-4-4)")

        # Check if diverging (reduced separation allowed)
        if self._are_diverging(aircraft1, aircraft2):
            # Diverging courses allow reduced separation
            sep_type = SeparationType.DIVERGING
            notes.append("Diverging courses")

        return SeparationRequirement(
            leading=aircraft1.callsign,
            trailing=aircraft2.callsign,
            lateral_nm=lateral_nm,
            vertical_ft=vertical_ft,
            separation_type=sep_type,
            standard=standard,
            notes=notes,
            logic_mode=logic_mode,
        )

    def _determine_wake_logic_mode(
        self,
        leading: Aircraft,
        trailing: Aircraft,
        wake_sep_nm: float,
    ) -> SeparationLogicMode:
        """
        Determine separation logic mode for wake turbulence per FAA 7110.65.

        Per 7-4-4, when following a heavy/super on approach in the same
        altitude stratum (within 1000ft), BOTH lateral AND vertical
        separation may be required to ensure safe passage.

        Additionally, per 5-5-4g, wake turbulence separation requirements
        consider aircraft in the same altitude band as potentially affected
        by wake vortices.

        Args:
            leading: Leading (generating) aircraft
            trailing: Trailing (encountering) aircraft
            wake_sep_nm: Required wake separation

        Returns:
            SeparationLogicMode.BOTH if enhanced logic required, else EITHER
        """
        # If no wake separation needed, use standard OR logic
        if wake_sep_nm <= 0:
            return SeparationLogicMode.EITHER

        # Check altitude differential
        alt_diff = abs(
            leading.state.position.altitude_msl -
            trailing.state.position.altitude_msl
        )

        # Per 7-4-4 and wake turbulence physics:
        # - Wake vortices descend at ~300-500 fpm and persist for ~2 minutes
        # - Aircraft within 1000ft vertically and behind a heavier aircraft
        #   are in the wake encounter zone
        WAKE_ALTITUDE_BAND_FT = 1000

        # If trailing is behind and in same altitude stratum as a Super/Heavy
        if leading.category in (AircraftCategory.SUPER, AircraftCategory.HEAVY):
            if alt_diff < WAKE_ALTITUDE_BAND_FT:
                # In the wake zone - require BOTH for enhanced safety
                # This prevents vertical-only separation from being used
                # when the trailing aircraft could still encounter wake
                logger.debug(
                    f"BOTH separation required: {trailing.callsign} behind "
                    f"{leading.category.name} {leading.callsign}, alt diff {alt_diff:.0f}ft"
                )
                return SeparationLogicMode.BOTH

        # Standard OR logic for other cases
        return SeparationLogicMode.EITHER

    def _get_wake_separation(
        self,
        leading: Aircraft,
        trailing: Aircraft,
    ) -> float:
        """Get wake turbulence separation requirement in nm."""
        key = (leading.category, trailing.category)
        return WAKE_SEPARATION_MATRIX.get(key, 0.0)

    def _are_diverging(
        self,
        aircraft1: Aircraft,
        aircraft2: Aircraft,
        divergence_angle: float = 15.0,
    ) -> bool:
        """Check if aircraft are on diverging courses."""
        hdg1 = aircraft1.state.heading
        hdg2 = aircraft2.state.heading

        # Calculate relative heading difference
        diff = abs(hdg1 - hdg2)
        if diff > 180:
            diff = 360 - diff

        # Check if courses are diverging (more than threshold apart)
        return diff >= divergence_angle

    def check_separation(
        self,
        aircraft1: Aircraft,
        aircraft2: Aircraft,
    ) -> SeparationState:
        """
        Check current separation between two aircraft.

        Returns detailed separation state including whether
        separation requirements are met per FAA 7110.65.

        Per 5-5-4, separation logic uses EITHER (lateral OR vertical)
        for standard cases, but BOTH (lateral AND vertical) for specific
        situations like wake turbulence in the same altitude stratum.
        """
        # Get current positions
        pos1 = aircraft1.state.position
        pos2 = aircraft2.state.position

        # Calculate current separation
        lateral_nm = pos1.distance_to(pos2)
        vertical_ft = abs(pos1.altitude_msl - pos2.altitude_msl)

        # Get required separation (includes logic_mode determination)
        req = self.get_required_separation(aircraft1, aircraft2)

        # Use the requirement's is_separated method which applies correct logic
        is_separated = req.is_separated(lateral_nm, vertical_ft)

        # Calculate closing rates
        closing_rate = self._calculate_closing_rate(aircraft1, aircraft2)
        vertical_rate = self._calculate_vertical_convergence(aircraft1, aircraft2)

        # Estimate time to conflict if closing
        time_to_conflict = None
        if closing_rate > 0 and lateral_nm < req.lateral_nm * 2:
            time_to_conflict = (lateral_nm - req.lateral_nm) / (closing_rate / 3600) if closing_rate > 0 else None
            if time_to_conflict and time_to_conflict < 0:
                time_to_conflict = 0

        # Determine severity (also considers logic mode)
        severity = self._assess_severity(
            lateral_nm, vertical_ft,
            req.lateral_nm, req.vertical_ft,
            time_to_conflict,
            logic_mode=req.logic_mode,
        )

        return SeparationState(
            aircraft1=aircraft1.callsign,
            aircraft2=aircraft2.callsign,
            lateral_nm=lateral_nm,
            vertical_ft=vertical_ft,
            required_lateral_nm=req.lateral_nm,
            required_vertical_ft=req.vertical_ft,
            separation_type=req.separation_type,
            is_separated=is_separated,
            severity=severity,
            logic_mode=req.logic_mode,
            closing_rate_kts=closing_rate,
            vertical_rate_fpm=vertical_rate,
            time_to_conflict_sec=time_to_conflict,
        )

    def _calculate_closing_rate(
        self,
        aircraft1: Aircraft,
        aircraft2: Aircraft,
    ) -> float:
        """Calculate horizontal closing rate in knots."""
        pos1 = aircraft1.state.position
        pos2 = aircraft2.state.position

        # Get velocities and convert from ground_speed/track to components
        v1_vx, v1_vy, _ = velocity_to_cartesian_kts(aircraft1.state.velocity)
        v2_vx, v2_vy, _ = velocity_to_cartesian_kts(aircraft2.state.velocity)

        # Calculate relative velocity
        rel_vx = v1_vx - v2_vx
        rel_vy = v1_vy - v2_vy

        # Calculate bearing from a1 to a2
        bearing = math.radians(pos1.bearing_to(pos2))

        # Project relative velocity onto bearing
        closing_rate = -(rel_vx * math.sin(bearing) + rel_vy * math.cos(bearing))

        return closing_rate

    def _calculate_vertical_convergence(
        self,
        aircraft1: Aircraft,
        aircraft2: Aircraft,
    ) -> float:
        """Calculate vertical convergence rate in fpm."""
        vs1 = aircraft1.state.velocity.vertical_speed  # Already in fpm
        vs2 = aircraft2.state.velocity.vertical_speed

        # Positive = converging, negative = diverging
        alt1 = aircraft1.state.position.altitude_msl
        alt2 = aircraft2.state.position.altitude_msl

        if alt1 > alt2:
            return vs2 - vs1  # Lower climbing or higher descending = converging
        else:
            return vs1 - vs2

    def _assess_severity(
        self,
        lateral_nm: float,
        vertical_ft: float,
        req_lateral: float,
        req_vertical: float,
        time_to_conflict: Optional[float],
        logic_mode: SeparationLogicMode = SeparationLogicMode.EITHER,
    ) -> ConflictSeverity:
        """
        Assess conflict severity per FAA 7110.65.

        Args:
            lateral_nm: Actual lateral separation in nm
            vertical_ft: Actual vertical separation in feet
            req_lateral: Required lateral separation in nm
            req_vertical: Required vertical separation in feet
            time_to_conflict: Time until separation loss (seconds)
            logic_mode: Whether EITHER or BOTH separation is required

        Returns:
            ConflictSeverity level
        """
        # Check if already in conflict
        is_laterally_ok = lateral_nm >= req_lateral
        is_vertically_ok = vertical_ft >= req_vertical

        # Apply appropriate logic mode per 7110.65 5-5-4
        if logic_mode == SeparationLogicMode.BOTH:
            # BOTH required - violation if either is insufficient
            is_separated = is_laterally_ok and is_vertically_ok
        elif logic_mode == SeparationLogicMode.LATERAL_ONLY:
            is_separated = is_laterally_ok
        elif logic_mode == SeparationLogicMode.VERTICAL_ONLY:
            is_separated = is_vertically_ok
        else:
            # EITHER (standard) - separated if either is sufficient
            is_separated = is_laterally_ok or is_vertically_ok

        if not is_separated:
            return ConflictSeverity.VIOLATION

        # Check time to conflict
        if time_to_conflict is not None:
            if time_to_conflict <= 0:
                return ConflictSeverity.VIOLATION
            elif time_to_conflict < CONFLICT_WARNING_SEC:
                return ConflictSeverity.WARNING
            elif time_to_conflict < CONFLICT_CAUTION_SEC:
                return ConflictSeverity.CAUTION
            elif time_to_conflict < CONFLICT_ADVISORY_SEC:
                return ConflictSeverity.ADVISORY

        # Check separation margins
        lateral_margin = lateral_nm / req_lateral if req_lateral > 0 else float('inf')
        vertical_margin = vertical_ft / req_vertical if req_vertical > 0 else float('inf')

        # For BOTH mode, use minimum margin (more conservative)
        # For EITHER mode, use maximum margin (either is sufficient)
        if logic_mode == SeparationLogicMode.BOTH:
            effective_margin = min(lateral_margin, vertical_margin)
        elif logic_mode == SeparationLogicMode.LATERAL_ONLY:
            effective_margin = lateral_margin
        elif logic_mode == SeparationLogicMode.VERTICAL_ONLY:
            effective_margin = vertical_margin
        else:
            effective_margin = max(lateral_margin, vertical_margin)

        if effective_margin < 1.0:
            return ConflictSeverity.WARNING
        elif effective_margin < 1.5:
            return ConflictSeverity.CAUTION
        elif effective_margin < 2.0:
            return ConflictSeverity.ADVISORY

        return ConflictSeverity.NONE

    def predict_conflict(
        self,
        aircraft1: Aircraft,
        aircraft2: Aircraft,
        horizon_sec: Optional[float] = None,
    ) -> Optional[ConflictPrediction]:
        """
        Predict if a conflict will occur between two aircraft.

        When geometric CD is enabled, uses analytical CPA calculation.
        Falls back to linear extrapolation otherwise.
        """
        if horizon_sec is None:
            horizon_sec = PREDICTION_HORIZON_SEC

        # Get required separation
        req = self.get_required_separation(aircraft1, aircraft2)

        # Get current states
        pos1 = aircraft1.state.position
        pos2 = aircraft2.state.position
        vel1 = aircraft1.state.velocity
        vel2 = aircraft2.state.velocity

        # Use geometric CD if available (analytical CPA)
        if self._geometric_cd is not None:
            return self._predict_conflict_geometric(
                aircraft1, aircraft2, req, horizon_sec
            )

        # Fallback: discrete time-stepping prediction
        return self._predict_conflict_discrete(
            aircraft1, aircraft2, req, horizon_sec
        )

    def _predict_conflict_geometric(
        self,
        aircraft1: Aircraft,
        aircraft2: Aircraft,
        req: SeparationRequirement,
        horizon_sec: float,
    ) -> Optional[ConflictPrediction]:
        """Predict conflict using geometric CPA (analytical solution)."""
        from atcsim.atc.geometric_cd import ConflictState

        result = self._geometric_cd.detect_conflict(
            aircraft1, aircraft2,
            required_lateral_nm=req.lateral_nm,
            required_vertical_ft=req.vertical_ft,
        )

        # Filter by horizon
        if result.cpa.time_to_cpa_sec > horizon_sec:
            # CPA beyond horizon - check if we'll enter conflict before horizon
            if result.time_to_loss_sec is None or result.time_to_loss_sec > horizon_sec:
                return None

        # Map geometric state to severity
        state_to_severity = {
            ConflictState.CLEAR: ConflictSeverity.NONE,
            ConflictState.MONITORING: ConflictSeverity.ADVISORY,
            ConflictState.PREDICTED: ConflictSeverity.ADVISORY,
            ConflictState.IMMINENT: ConflictSeverity.CAUTION,
            ConflictState.ACTIVE: ConflictSeverity.VIOLATION,
            ConflictState.CRITICAL: ConflictSeverity.VIOLATION,
        }
        severity = state_to_severity.get(result.state, ConflictSeverity.NONE)

        # Upgrade based on time to loss
        if result.time_to_loss_sec is not None:
            if result.time_to_loss_sec <= 0:
                severity = ConflictSeverity.VIOLATION
            elif result.time_to_loss_sec < 60:
                severity = max(severity, ConflictSeverity.WARNING)
            elif result.time_to_loss_sec < 120:
                severity = max(severity, ConflictSeverity.CAUTION)

        if severity == ConflictSeverity.NONE:
            return None

        # Build velocity tuples
        v1_vx, v1_vy, v1_vz = velocity_to_cartesian_kts(aircraft1.state.velocity)
        v2_vx, v2_vy, v2_vz = velocity_to_cartesian_kts(aircraft2.state.velocity)

        return ConflictPrediction(
            aircraft1=aircraft1.callsign,
            aircraft2=aircraft2.callsign,
            min_lateral_nm=result.cpa.horizontal_miss_nm,
            min_vertical_ft=result.cpa.vertical_miss_ft,
            time_to_cpa_sec=result.cpa.time_to_cpa_sec,
            aircraft1_position=aircraft1.state.position,
            aircraft2_position=aircraft2.state.position,
            aircraft1_velocity=(v1_vx, v1_vy, v1_vz),
            aircraft2_velocity=(v2_vx, v2_vy, v2_vz),
            severity=severity,
            required_lateral_nm=req.lateral_nm,
            required_vertical_ft=req.vertical_ft,
            separation_lost_in_sec=result.time_to_loss_sec,
        )

    def _predict_conflict_discrete(
        self,
        aircraft1: Aircraft,
        aircraft2: Aircraft,
        req: SeparationRequirement,
        horizon_sec: float,
    ) -> Optional[ConflictPrediction]:
        """Predict conflict using discrete time-stepping (fallback method)."""
        pos1 = aircraft1.state.position
        pos2 = aircraft2.state.position
        vel1 = aircraft1.state.velocity
        vel2 = aircraft2.state.velocity

        # Find closest point of approach
        min_lateral = float('inf')
        min_vertical = float('inf')
        time_to_cpa = 0.0
        time_to_loss = None

        # Convert velocities from ground_speed/track to vx/vy components
        v1_vx, v1_vy, _ = velocity_to_cartesian_kts(vel1)
        v2_vx, v2_vy, _ = velocity_to_cartesian_kts(vel2)

        # Convert to nm/sec for projection
        v1_nm_sec = (v1_vx / 3600, v1_vy / 3600, vel1.vertical_speed / 60)
        v2_nm_sec = (v2_vx / 3600, v2_vy / 3600, vel2.vertical_speed / 60)

        for t in range(0, int(horizon_sec), PREDICTION_STEP_SEC):
            # Project positions

            # Simple linear extrapolation (ignores Earth curvature)
            lat1 = pos1.latitude + v1_nm_sec[1] * t / 60  # Rough lat conversion
            lon1 = pos1.longitude + v1_nm_sec[0] * t / 60
            alt1 = pos1.altitude_msl + vel1.vertical_speed * t / 60  # fpm to ft over t seconds

            lat2 = pos2.latitude + v2_nm_sec[1] * t / 60
            lon2 = pos2.longitude + v2_nm_sec[0] * t / 60
            alt2 = pos2.altitude_msl + vel2.vertical_speed * t / 60

            future_pos1 = Position3D(lat1, lon1, alt1)
            future_pos2 = Position3D(lat2, lon2, alt2)

            lateral = future_pos1.distance_to(future_pos2)
            vertical = abs(alt1 - alt2)

            if lateral < min_lateral:
                min_lateral = lateral
                min_vertical = vertical
                time_to_cpa = t

            # Check for loss of separation
            if lateral < req.lateral_nm and vertical < req.vertical_ft:
                if time_to_loss is None:
                    time_to_loss = float(t)

        # Assess severity
        severity = ConflictSeverity.NONE
        if min_lateral < req.lateral_nm and min_vertical < req.vertical_ft:
            if time_to_loss is not None and time_to_loss < CONFLICT_WARNING_SEC:
                severity = ConflictSeverity.WARNING
            elif time_to_loss is not None and time_to_loss < CONFLICT_CAUTION_SEC:
                severity = ConflictSeverity.CAUTION
            else:
                severity = ConflictSeverity.ADVISORY

        if severity == ConflictSeverity.NONE:
            return None

        return ConflictPrediction(
            aircraft1=aircraft1.callsign,
            aircraft2=aircraft2.callsign,
            min_lateral_nm=min_lateral,
            min_vertical_ft=min_vertical,
            time_to_cpa_sec=time_to_cpa,
            aircraft1_position=pos1,
            aircraft2_position=pos2,
            aircraft1_velocity=(v1_vx, v1_vy, vel1.vertical_speed),
            aircraft2_velocity=(v2_vx, v2_vy, vel2.vertical_speed),
            severity=severity,
            required_lateral_nm=req.lateral_nm,
            required_vertical_ft=req.vertical_ft,
            separation_lost_in_sec=time_to_loss,
        )

    def get_geometric_analysis(
        self,
        aircraft1: Aircraft,
        aircraft2: Aircraft,
    ) -> Optional[ConflictResult]:
        """
        Get detailed geometric conflict analysis for two aircraft.

        Returns full geometric analysis including CPA, tau, and encounter geometry.
        Returns None if geometric CD is not enabled.
        """
        if self._geometric_cd is None:
            return None

        req = self.get_required_separation(aircraft1, aircraft2)
        return self._geometric_cd.detect_conflict(
            aircraft1, aircraft2,
            required_lateral_nm=req.lateral_nm,
            required_vertical_ft=req.vertical_ft,
        )

    def get_all_geometric_conflicts(self) -> list[ConflictResult]:
        """
        Get geometric conflict analysis for all aircraft pairs.

        Returns list of non-CLEAR conflict results, sorted by severity.
        Returns empty list if geometric CD is not enabled.
        """
        if self._geometric_cd is None:
            return []

        aircraft_list = list(self._aircraft.values())
        return self._geometric_cd.check_all_pairs(aircraft_list)

    def check_all_separations(self) -> list[SeparationState]:
        """Check separation between all tracked aircraft pairs."""
        results = []
        callsigns = list(self._aircraft.keys())

        for i, cs1 in enumerate(callsigns):
            for cs2 in callsigns[i + 1:]:
                ac1 = self._aircraft[cs1]
                ac2 = self._aircraft[cs2]
                state = self.check_separation(ac1, ac2)
                results.append(state)

                # Cache the result
                key = tuple(sorted([cs1, cs2]))
                self._separation_cache[key] = state

        return results

    def get_conflicts(self) -> list[SeparationState]:
        """Get all current conflicts (separation violations or warnings)."""
        states = self.check_all_separations()
        return [
            s for s in states
            if s.severity in (ConflictSeverity.WARNING, ConflictSeverity.VIOLATION)
        ]

    def predict_all_conflicts(
        self,
        horizon_sec: Optional[float] = None,
    ) -> list[ConflictPrediction]:
        """Predict conflicts for all aircraft pairs."""
        predictions = []
        callsigns = list(self._aircraft.keys())

        for i, cs1 in enumerate(callsigns):
            for cs2 in callsigns[i + 1:]:
                ac1 = self._aircraft[cs1]
                ac2 = self._aircraft[cs2]
                pred = self.predict_conflict(ac1, ac2, horizon_sec)
                if pred:
                    predictions.append(pred)

        self._conflicts = predictions
        return predictions

    def get_wake_departure_interval(
        self,
        leading: Aircraft,
        trailing: Aircraft,
    ) -> int:
        """
        Get required departure interval for wake turbulence.

        Returns interval in seconds.
        """
        key = (leading.category, trailing.category)
        return WAKE_DEPARTURE_INTERVALS.get(key, 0)


def get_required_vertical_separation(
    aircraft1: Aircraft,
    aircraft2: Aircraft,
) -> int:
    """
    Get required vertical separation considering RVSM per FAA 7110.65 5-5-4c.

    RVSM (Reduced Vertical Separation Minimum) allows 1000ft separation
    between FL290-FL410, but ONLY if BOTH aircraft are RVSM-equipped.
    Non-RVSM aircraft require 2000ft separation above FL290.

    Args:
        aircraft1: First aircraft
        aircraft2: Second aircraft

    Returns:
        Required vertical separation in feet
    """
    alt1 = aircraft1.state.position.altitude_msl
    alt2 = aircraft2.state.position.altitude_msl
    avg_alt = (alt1 + alt2) / 2

    # Below FL290: Always 1000ft
    if avg_alt < RVSM_FLOOR_FT:
        return STANDARD_VERTICAL_FT  # 1000ft

    # FL290-FL410: RVSM airspace
    if avg_alt <= RVSM_CEILING_FT:
        # Both must be RVSM-equipped for 1000ft separation
        if aircraft1.rvsm_equipped and aircraft2.rvsm_equipped:
            return STANDARD_VERTICAL_FT  # 1000ft RVSM
        else:
            # Non-RVSM requires 2000ft per 7110.65 5-5-4d
            logger.debug(
                f"Non-RVSM separation required: {aircraft1.callsign} "
                f"(RVSM={aircraft1.rvsm_equipped}) vs {aircraft2.callsign} "
                f"(RVSM={aircraft2.rvsm_equipped})"
            )
            return 2000

    # Above FL410: 2000ft (above RVSM airspace)
    return 2000


def calculate_compression_point(
    lead_speed: float,
    trail_speed: float,
    initial_spacing: float,
    required_spacing: float,
) -> Optional[float]:
    """
    Calculate distance to compression point.

    When trailing aircraft is faster, calculate where
    separation will be lost.

    Args:
        lead_speed: Leading aircraft speed in knots
        trail_speed: Trailing aircraft speed in knots
        initial_spacing: Current spacing in nm
        required_spacing: Required spacing in nm

    Returns:
        Distance to compression point in nm, or None if not compressing
    """
    if trail_speed <= lead_speed:
        return None  # Not compressing

    closure_rate = trail_speed - lead_speed  # knots
    spacing_to_lose = initial_spacing - required_spacing

    if spacing_to_lose <= 0:
        return 0.0  # Already at minimum

    time_to_compression = spacing_to_lose / closure_rate  # hours
    distance = lead_speed * time_to_compression  # nm

    return distance


# =============================================================================
# NON-RADAR SEPARATION (FAA 7110.65 Chapter 6)
# =============================================================================


def get_non_radar_separation(
    aircraft1: Aircraft,
    aircraft2: Aircraft,
) -> SeparationRequirement:
    """
    Get required non-radar separation per FAA 7110.65 Chapter 6.

    Non-radar separation is used when:
    - Radar is unavailable or failed
    - Aircraft are outside radar coverage
    - Radar contact is lost

    Non-radar standards are more conservative than radar separation
    to account for position uncertainty without radar surveillance.

    Args:
        aircraft1: First aircraft
        aircraft2: Second aircraft

    Returns:
        SeparationRequirement for non-radar operations
    """
    # Determine if aircraft are on same or crossing routes
    hdg1 = aircraft1.state.heading
    hdg2 = aircraft2.state.heading
    hdg_diff = abs(hdg1 - hdg2)
    if hdg_diff > 180:
        hdg_diff = 360 - hdg_diff

    notes = ["Non-radar separation - no radar surveillance"]

    # Same direction or nearly same (within 45 degrees)
    if hdg_diff <= 45:
        # Longitudinal separation applies (20nm or time-based)
        standard = SeparationStandards.NON_RADAR_LONGITUDINAL
        lateral_nm = 20.0  # 20nm longitudinal
        notes.append("Longitudinal: same direction traffic")
    elif hdg_diff >= 135:
        # Opposite direction - lateral separation
        standard = SeparationStandards.NON_RADAR_LATERAL
        lateral_nm = 15.0  # 15nm lateral
        notes.append("Lateral: opposite direction traffic")
    else:
        # Crossing traffic - use lateral
        standard = SeparationStandards.NON_RADAR_LATERAL
        lateral_nm = 15.0
        notes.append("Lateral: crossing traffic")

    # Vertical separation - same as radar (1000ft or 2000ft depending on RVSM)
    vertical_ft = float(get_required_vertical_separation(aircraft1, aircraft2))

    return SeparationRequirement(
        leading=aircraft1.callsign,
        trailing=aircraft2.callsign,
        lateral_nm=lateral_nm,
        vertical_ft=vertical_ft,
        separation_type=SeparationType.NON_RADAR,
        standard=standard,
        notes=notes,
    )


def calculate_time_based_separation(
    lead_aircraft: Aircraft,
    trail_aircraft: Aircraft,
    minutes: float = 20.0,
) -> float:
    """
    Calculate distance for time-based longitudinal separation per FAA 7110.65 6-5-2.

    Non-radar longitudinal separation can be expressed in time (minutes)
    or distance (nm). This function converts time to distance based on
    aircraft speeds.

    Args:
        lead_aircraft: Aircraft in the lead
        trail_aircraft: Aircraft following
        minutes: Required separation in minutes (default 20 min)

    Returns:
        Required separation distance in nautical miles
    """
    # Use trailing aircraft ground speed for conservative calculation
    # If trailing is faster, it will close the gap
    trail_gs = trail_aircraft.state.ground_speed

    # Distance = speed (nm/hr) * time (hr)
    distance_nm = trail_gs * (minutes / 60.0)

    return distance_nm


def get_separation_for_radar_status(
    aircraft1: Aircraft,
    aircraft2: Aircraft,
    radar_available: bool,
    is_terminal: bool = True,
) -> SeparationRequirement:
    """
    Get required separation based on radar availability per FAA 7110.65.

    This is the primary entry point for determining separation when
    radar status may vary.

    Args:
        aircraft1: First aircraft
        aircraft2: Second aircraft
        radar_available: Whether radar is operational
        is_terminal: Whether operating in terminal area

    Returns:
        Appropriate SeparationRequirement for the situation
    """
    if not radar_available:
        # Non-radar separation per Chapter 6
        logger.info(
            f"Non-radar separation applied: {aircraft1.callsign} / {aircraft2.callsign}"
        )
        return get_non_radar_separation(aircraft1, aircraft2)

    # Normal radar separation
    # Create a temporary manager to get the requirement
    manager = SeparationManager(is_terminal=is_terminal, use_geometric_cd=False)
    return manager.get_required_separation(aircraft1, aircraft2)


def get_wake_separation(
    leading: Aircraft,
    trailing: Aircraft,
) -> float:
    """
    Get wake turbulence separation requirement in nm.

    Convenience function for external use (e.g., parallel runway validation).

    Args:
        leading: Leading aircraft
        trailing: Trailing aircraft

    Returns:
        Required wake separation in nautical miles
    """
    key = (leading.category, trailing.category)
    return WAKE_SEPARATION_MATRIX.get(key, 0.0)


# =============================================================================
# DIAGONAL SEPARATION FOR PARALLEL RUNWAYS (FAA 7110.65 3-10-4)
# =============================================================================


@dataclass
class DiagonalSeparation:
    """
    Diagonal separation calculation result for parallel runways per 7110.65 3-10-4.

    For dependent parallel approaches on runways separated by less than 4300ft,
    diagonal separation is measured from the leading aircraft to the trailing
    aircraft, accounting for both the lateral (runway spacing) and longitudinal
    (along-track) components.
    """

    longitudinal_nm: float  # Along-track separation
    lateral_nm: float  # Cross-track separation (based on runway spacing)
    diagonal_nm: float  # True diagonal distance
    stagger_required_nm: float  # Required stagger for dependent ops
    is_adequate: bool  # Whether separation is adequate
    runway_spacing_ft: float  # Runway centerline spacing


def calculate_diagonal_separation(
    lead_position: Position3D,
    trail_position: Position3D,
    runway_heading: float,
    runway_spacing_ft: float,
) -> DiagonalSeparation:
    """
    Calculate diagonal separation for parallel runway operations per FAA 7110.65 3-10-4.

    For runways between 2500ft and 4300ft apart, dependent parallel approaches
    require a minimum diagonal separation. This function calculates the current
    diagonal separation between two aircraft approaching parallel runways.

    Args:
        lead_position: Position of leading aircraft
        trail_position: Position of trailing aircraft
        runway_heading: Runway heading in degrees true
        runway_spacing_ft: Centerline spacing between parallel runways in feet

    Returns:
        DiagonalSeparation with calculated values and adequacy check
    """
    # Calculate bearing and distance from trail to lead
    bearing = trail_position.bearing_to(lead_position)
    distance = trail_position.distance_to(lead_position)

    # Calculate angle difference between bearing and runway heading
    angle_diff = math.radians(bearing - runway_heading)

    # Decompose into longitudinal (along runway) and lateral (across runway) components
    longitudinal_nm = distance * math.cos(angle_diff)
    lateral_nm = abs(distance * math.sin(angle_diff))

    # Calculate true diagonal distance
    diagonal_nm = math.sqrt(longitudinal_nm**2 + lateral_nm**2)

    # Determine required stagger based on runway spacing per 3-10-4
    # Runways 2500-4300ft: 1.0nm diagonal stagger required for dependent ops
    # Runways <2500ft: treated as single runway (same runway rules apply)
    # Runways >=4300ft: independent ops allowed, no stagger required
    if runway_spacing_ft < 2500:
        # Close parallels - same runway separation applies
        stagger_required = 0.0  # Use wake/same-runway separation instead
    elif runway_spacing_ft < 4300:
        # Dependent operations - 1.0nm diagonal stagger
        stagger_required = 1.0
    else:
        # Independent operations possible - no minimum stagger
        stagger_required = 0.0

    # Check if diagonal separation is adequate
    # For dependent ops, need either 1nm diagonal OR vertical separation
    is_adequate = diagonal_nm >= stagger_required or stagger_required == 0.0

    return DiagonalSeparation(
        longitudinal_nm=longitudinal_nm,
        lateral_nm=lateral_nm,
        diagonal_nm=diagonal_nm,
        stagger_required_nm=stagger_required,
        is_adequate=is_adequate,
        runway_spacing_ft=runway_spacing_ft,
    )


def validate_diagonal_separation(
    aircraft1: Aircraft,
    aircraft2: Aircraft,
    runway_heading: float,
    runway_spacing_ft: float,
) -> tuple[bool, Optional[str], DiagonalSeparation]:
    """
    Validate diagonal separation for parallel runway operations per 7110.65 3-10-4.

    For dependent parallel approaches (runways 2500-4300ft apart), validates
    that the required diagonal stagger exists between aircraft.

    Args:
        aircraft1: First aircraft (typically leader)
        aircraft2: Second aircraft (typically follower)
        runway_heading: Runway heading in degrees true
        runway_spacing_ft: Centerline spacing between runways in feet

    Returns:
        Tuple of (is_adequate, violation_reason, diagonal_separation)
    """
    diag_sep = calculate_diagonal_separation(
        aircraft1.state.position,
        aircraft2.state.position,
        runway_heading,
        runway_spacing_ft,
    )

    # Check vertical separation as alternative
    vertical_sep_ft = abs(
        aircraft1.state.position.altitude_msl -
        aircraft2.state.position.altitude_msl
    )

    # Per 3-10-4: either diagonal separation OR 1000ft vertical
    if diag_sep.is_adequate:
        return True, None, diag_sep

    if vertical_sep_ft >= 1000:
        return True, None, diag_sep

    # Both insufficient
    violation_reason = (
        f"Dependent parallel ops require {diag_sep.stagger_required_nm:.1f}nm "
        f"diagonal OR 1000ft vertical: got {diag_sep.diagonal_nm:.2f}nm diagonal, "
        f"{vertical_sep_ft:.0f}ft vertical"
    )

    return False, violation_reason, diag_sep


# =============================================================================
# RVR-DEPENDENT SEPARATION (FAA 7110.65 3-9 / 3-10)
# =============================================================================


class RVRCategory(Enum):
    """
    RVR (Runway Visual Range) categories per FAA 7110.65.

    Different RVR conditions affect runway separation requirements.
    """

    CAT_I = auto()  # RVR >= 2400ft (standard ILS)
    CAT_II = auto()  # RVR >= 1200ft, < 2400ft
    CAT_IIIA = auto()  # RVR >= 700ft, < 1200ft
    CAT_IIIB = auto()  # RVR >= 150ft, < 700ft
    CAT_IIIC = auto()  # RVR < 150ft (zero visibility)
    STANDARD = auto()  # RVR >= 4000ft or VFR conditions


@dataclass
class RVRSeparation:
    """
    RVR-dependent separation requirements per FAA 7110.65 3-9/3-10.
    """

    rvr_ft: int  # Current RVR in feet
    rvr_category: RVRCategory
    departure_interval_sec: int  # Minimum departure interval
    arrival_separation_nm: float  # Minimum arrival separation
    requires_lights: bool  # Whether runway/approach lights required
    notes: list[str]


# RVR thresholds and corresponding requirements per 7110.65 3-9-8
RVR_THRESHOLDS = {
    RVRCategory.CAT_IIIC: (0, 150),
    RVRCategory.CAT_IIIB: (150, 700),
    RVRCategory.CAT_IIIA: (700, 1200),
    RVRCategory.CAT_II: (1200, 2400),
    RVRCategory.CAT_I: (2400, 4000),
    RVRCategory.STANDARD: (4000, float('inf')),
}


def get_rvr_category(rvr_ft: int) -> RVRCategory:
    """
    Determine RVR category from RVR value per FAA 7110.65.

    Args:
        rvr_ft: Runway Visual Range in feet

    Returns:
        Corresponding RVRCategory
    """
    for category, (min_rvr, max_rvr) in RVR_THRESHOLDS.items():
        if min_rvr <= rvr_ft < max_rvr:
            return category
    return RVRCategory.STANDARD


def get_rvr_dependent_separation(
    rvr_ft: int,
    leading: Optional[Aircraft] = None,
    trailing: Optional[Aircraft] = None,
    is_departure: bool = False,
) -> RVRSeparation:
    """
    Get RVR-dependent separation requirements per FAA 7110.65 3-9/3-10.

    Low visibility operations require increased separation and/or
    time intervals to ensure safety.

    Args:
        rvr_ft: Current RVR in feet
        leading: Leading aircraft (optional, for wake turbulence consideration)
        trailing: Trailing aircraft (optional)
        is_departure: Whether this is for departure operations

    Returns:
        RVRSeparation with applicable requirements
    """
    category = get_rvr_category(rvr_ft)
    notes = []

    # Base separation requirements by category
    if category == RVRCategory.CAT_IIIC:
        # Zero visibility - maximum intervals and separation
        departure_interval = 180  # 3 minutes
        arrival_separation = 6.0  # 6nm ILS spacing
        requires_lights = True
        notes.append("CAT IIIC: zero visibility operations")
        notes.append("Maximum separation intervals applied")

    elif category == RVRCategory.CAT_IIIB:
        # Very low visibility
        departure_interval = 150  # 2.5 minutes
        arrival_separation = 5.0  # 5nm
        requires_lights = True
        notes.append("CAT IIIB: RVR 150-700ft")

    elif category == RVRCategory.CAT_IIIA:
        departure_interval = 120  # 2 minutes
        arrival_separation = 4.0  # 4nm
        requires_lights = True
        notes.append("CAT IIIA: RVR 700-1200ft")

    elif category == RVRCategory.CAT_II:
        departure_interval = 90  # 1.5 minutes
        arrival_separation = 4.0  # 4nm
        requires_lights = True
        notes.append("CAT II: RVR 1200-2400ft")

    elif category == RVRCategory.CAT_I:
        departure_interval = 60  # 1 minute standard
        arrival_separation = 3.0  # Standard terminal separation
        requires_lights = True
        notes.append("CAT I: RVR 2400-4000ft")

    else:  # STANDARD
        departure_interval = 0  # Wake turbulence only
        arrival_separation = 3.0  # Standard terminal
        requires_lights = False
        notes.append("Standard visibility: RVR >= 4000ft or VFR")

    # Apply wake turbulence adjustments if aircraft provided
    if leading and trailing and is_departure:
        wake_interval = WAKE_DEPARTURE_INTERVALS.get(
            (leading.category, trailing.category), 0
        )
        if wake_interval > departure_interval:
            departure_interval = wake_interval
            notes.append(f"Wake turbulence interval: {wake_interval}s")

    if leading and trailing and not is_departure:
        wake_sep = get_wake_separation(leading, trailing)
        if wake_sep > arrival_separation:
            arrival_separation = wake_sep
            notes.append(f"Wake turbulence separation: {wake_sep:.1f}nm")

    return RVRSeparation(
        rvr_ft=rvr_ft,
        rvr_category=category,
        departure_interval_sec=departure_interval,
        arrival_separation_nm=arrival_separation,
        requires_lights=requires_lights,
        notes=notes,
    )


def validate_rvr_separation(
    rvr_ft: int,
    actual_interval_sec: Optional[float] = None,
    actual_separation_nm: Optional[float] = None,
    leading: Optional[Aircraft] = None,
    trailing: Optional[Aircraft] = None,
    is_departure: bool = False,
) -> tuple[bool, Optional[str]]:
    """
    Validate that RVR-dependent separation requirements are met per 7110.65 3-9/3-10.

    Args:
        rvr_ft: Current RVR in feet
        actual_interval_sec: Actual departure interval (for departures)
        actual_separation_nm: Actual separation distance (for arrivals)
        leading: Leading aircraft
        trailing: Trailing aircraft
        is_departure: Whether this is for departure operations

    Returns:
        Tuple of (is_adequate, violation_reason)
    """
    req = get_rvr_dependent_separation(
        rvr_ft, leading, trailing, is_departure
    )

    if is_departure and actual_interval_sec is not None:
        if actual_interval_sec < req.departure_interval_sec:
            return False, (
                f"RVR {rvr_ft}ft ({req.rvr_category.name}) requires "
                f"{req.departure_interval_sec}s departure interval: "
                f"got {actual_interval_sec:.0f}s"
            )

    if not is_departure and actual_separation_nm is not None:
        if actual_separation_nm < req.arrival_separation_nm:
            return False, (
                f"RVR {rvr_ft}ft ({req.rvr_category.name}) requires "
                f"{req.arrival_separation_nm:.1f}nm arrival separation: "
                f"got {actual_separation_nm:.2f}nm"
            )

    return True, None


# =============================================================================
# WAKE TURBULENCE VALIDATION ON FINAL (FAA 7110.65 7-4-4)
# =============================================================================


@dataclass
class WakeTurbulenceFinalValidation:
    """
    Wake turbulence validation result for final approach per FAA 7110.65 7-4-4.

    Validates that wake turbulence separation is properly maintained
    during the final approach phase where wake effects are most critical.
    """

    leading_callsign: str
    trailing_callsign: str
    leading_category: AircraftCategory
    trailing_category: AircraftCategory

    # Separation values
    current_separation_nm: float
    required_separation_nm: float
    separation_adequate: bool

    # Position information
    leading_distance_to_threshold_nm: float
    trailing_distance_to_threshold_nm: float

    # Wake hazard assessment
    wake_hazard_level: str  # "NONE", "CAUTION", "WARNING", "CRITICAL"
    altitude_differential_ft: float
    on_same_glidepath: bool

    # Timing
    time_to_threshold_sec: Optional[float]
    estimated_compression_nm: Optional[float]

    notes: list[str] = field(default_factory=list)


@dataclass
class WakeFinalApproachMonitor:
    """
    Monitor wake turbulence separation on final approach per FAA 7110.65 7-4-4.

    Per 7-4-4: Wake turbulence cautionary advisories shall be given to
    all aircraft when a larger aircraft is operating on final approach.

    This monitor tracks aircraft on final and validates wake separation
    requirements are maintained throughout the approach.
    """

    runway: str
    threshold_position: Optional[Position3D] = None

    # Aircraft on final (callsign -> distance to threshold nm)
    aircraft_on_final: dict[str, tuple[Aircraft, float]] = field(default_factory=dict)

    # Wake advisories issued
    advisories_issued: list[tuple[str, str, str]] = field(default_factory=list)
    # (trailing_callsign, leading_callsign, advisory_text)

    # Violation history
    violations: list[WakeTurbulenceFinalValidation] = field(default_factory=list)

    # Configuration
    FINAL_APPROACH_DISTANCE_NM: float = 10.0  # Consider on final within 10nm
    COMPRESSION_WARNING_NM: float = 1.0  # Warn if separation < required + 1nm
    ALTITUDE_TOLERANCE_FT: float = 500.0  # Same glidepath if within 500ft

    def add_aircraft_on_final(
        self,
        aircraft: Aircraft,
        distance_to_threshold_nm: float,
    ) -> None:
        """
        Add aircraft to final approach monitoring.

        Args:
            aircraft: Aircraft on final
            distance_to_threshold_nm: Distance to runway threshold
        """
        if distance_to_threshold_nm <= self.FINAL_APPROACH_DISTANCE_NM:
            self.aircraft_on_final[aircraft.callsign] = (aircraft, distance_to_threshold_nm)
            logger.debug(
                f"Monitoring {aircraft.callsign} ({aircraft.category.name}) "
                f"on final {self.runway} at {distance_to_threshold_nm:.1f}nm"
            )

    def remove_aircraft(self, callsign: str) -> None:
        """Remove aircraft from final approach monitoring (landed or go-around)."""
        self.aircraft_on_final.pop(callsign, None)

    def update_position(
        self,
        callsign: str,
        aircraft: Aircraft,
        distance_to_threshold_nm: float,
    ) -> None:
        """Update aircraft position on final."""
        if callsign in self.aircraft_on_final:
            self.aircraft_on_final[callsign] = (aircraft, distance_to_threshold_nm)

    def validate_wake_separation(
        self,
        trailing_callsign: str,
        leading_callsign: str,
    ) -> WakeTurbulenceFinalValidation:
        """
        Validate wake turbulence separation between two aircraft on final.

        Per FAA 7110.65 7-4-4, wake turbulence separation must be maintained
        for aircraft following larger aircraft on the same approach path.

        Args:
            trailing_callsign: Trailing aircraft callsign
            leading_callsign: Leading aircraft callsign

        Returns:
            WakeTurbulenceFinalValidation with detailed assessment
        """
        if trailing_callsign not in self.aircraft_on_final:
            raise ValueError(f"Aircraft {trailing_callsign} not on final")
        if leading_callsign not in self.aircraft_on_final:
            raise ValueError(f"Aircraft {leading_callsign} not on final")

        trailing_ac, trailing_dist = self.aircraft_on_final[trailing_callsign]
        leading_ac, leading_dist = self.aircraft_on_final[leading_callsign]

        # Calculate current separation
        current_separation = trailing_dist - leading_dist

        # Get required wake turbulence separation
        required_separation = get_wake_separation(leading_ac, trailing_ac)

        # Use minimum radar separation if no specific wake requirement
        if required_separation == 0.0:
            required_separation = 3.0  # Terminal MRS

        separation_adequate = current_separation >= required_separation

        # Altitude differential
        alt_diff = abs(
            trailing_ac.state.position.altitude_msl -
            leading_ac.state.position.altitude_msl
        )

        # Check if on same glidepath
        on_same_glidepath = alt_diff <= self.ALTITUDE_TOLERANCE_FT

        # Assess wake hazard level
        hazard_level = "NONE"
        notes = []

        if not separation_adequate:
            hazard_level = "CRITICAL"
            notes.append(f"Separation violation: {current_separation:.2f}nm < {required_separation:.1f}nm required")
        elif current_separation < required_separation + self.COMPRESSION_WARNING_NM:
            hazard_level = "WARNING"
            notes.append("Separation compression - approaching minimum")
        elif leading_ac.category in (AircraftCategory.SUPER, AircraftCategory.HEAVY):
            hazard_level = "CAUTION"
            notes.append(f"Caution - following {leading_ac.category.name}")

        # Additional wake caution if trailing is below leading on approach
        if trailing_ac.state.position.altitude_msl < leading_ac.state.position.altitude_msl:
            if on_same_glidepath:
                notes.append("Trailing below leading on same glidepath - wake descent expected")
                if hazard_level == "NONE":
                    hazard_level = "CAUTION"

        # Calculate time to threshold for trailing
        time_to_threshold = None
        if trailing_ac.state.ground_speed > 0:
            time_to_threshold = (trailing_dist / trailing_ac.state.ground_speed) * 3600  # seconds

        # Estimate compression (if trailing faster)
        compression = None
        if trailing_ac.state.ground_speed > leading_ac.state.ground_speed:
            closure_rate = trailing_ac.state.ground_speed - leading_ac.state.ground_speed
            # How much separation will be lost by the time trailing reaches threshold
            time_for_trailing = trailing_dist / trailing_ac.state.ground_speed  # hours
            separation_loss = closure_rate * time_for_trailing
            compression = current_separation - separation_loss
            if compression < required_separation:
                notes.append(f"Compression predicted: {compression:.2f}nm at threshold")
                if hazard_level in ("NONE", "CAUTION"):
                    hazard_level = "WARNING"

        validation = WakeTurbulenceFinalValidation(
            leading_callsign=leading_callsign,
            trailing_callsign=trailing_callsign,
            leading_category=leading_ac.category,
            trailing_category=trailing_ac.category,
            current_separation_nm=current_separation,
            required_separation_nm=required_separation,
            separation_adequate=separation_adequate,
            leading_distance_to_threshold_nm=leading_dist,
            trailing_distance_to_threshold_nm=trailing_dist,
            wake_hazard_level=hazard_level,
            altitude_differential_ft=alt_diff,
            on_same_glidepath=on_same_glidepath,
            time_to_threshold_sec=time_to_threshold,
            estimated_compression_nm=compression,
            notes=notes,
        )

        # Record violations
        if not separation_adequate:
            self.violations.append(validation)
            logger.warning(
                f"WAKE SEPARATION VIOLATION: {trailing_callsign} "
                f"{current_separation:.2f}nm behind {leading_callsign} "
                f"(required: {required_separation:.1f}nm)"
            )

        return validation

    def check_all_wake_separations(self) -> list[WakeTurbulenceFinalValidation]:
        """
        Check wake separation for all aircraft pairs on final.

        Returns:
            List of validations for any pairs with inadequate separation or warnings
        """
        results = []

        # Sort by distance to threshold (closest first = leader)
        sorted_aircraft = sorted(
            self.aircraft_on_final.items(),
            key=lambda x: x[1][1]  # Sort by distance
        )

        # Check each trailing/leading pair
        for i in range(1, len(sorted_aircraft)):
            trailing_callsign = sorted_aircraft[i][0]
            leading_callsign = sorted_aircraft[i - 1][0]

            validation = self.validate_wake_separation(
                trailing_callsign, leading_callsign
            )

            if validation.wake_hazard_level != "NONE":
                results.append(validation)

        return results

    def get_wake_advisory(
        self,
        trailing_callsign: str,
        leading_callsign: str,
    ) -> Optional[str]:
        """
        Generate wake turbulence advisory per FAA 7110.65 7-4-4.

        Args:
            trailing_callsign: Trailing aircraft callsign
            leading_callsign: Leading aircraft callsign

        Returns:
            Advisory string or None if not needed
        """
        if trailing_callsign not in self.aircraft_on_final:
            return None
        if leading_callsign not in self.aircraft_on_final:
            return None

        leading_ac, leading_dist = self.aircraft_on_final[leading_callsign]
        trailing_ac, trailing_dist = self.aircraft_on_final[trailing_callsign]

        # Per 7-4-4: Issue caution for Super or Heavy
        if leading_ac.category in (AircraftCategory.SUPER, AircraftCategory.HEAVY):
            aircraft_type = leading_ac.category.name.lower()
            advisory = (
                f"Caution wake turbulence, {aircraft_type} "
                f"{leading_callsign} preceding"
            )

            # Record advisory
            self.advisories_issued.append(
                (trailing_callsign, leading_callsign, advisory)
            )

            return advisory

        # Per 7-4-4: Issue caution for B757 (special case - large but significant wake)
        # B757 is typically classified as LARGE but requires special consideration
        # We'd need aircraft type info to check this - for now, just Super/Heavy

        return None

    def get_statistics(self) -> dict:
        """Get wake monitoring statistics."""
        return {
            "runway": self.runway,
            "aircraft_on_final": len(self.aircraft_on_final),
            "advisories_issued": len(self.advisories_issued),
            "violations_count": len(self.violations),
            "current_aircraft": [
                {
                    "callsign": cs,
                    "category": ac.category.name,
                    "distance_nm": dist,
                }
                for cs, (ac, dist) in self.aircraft_on_final.items()
            ],
        }
