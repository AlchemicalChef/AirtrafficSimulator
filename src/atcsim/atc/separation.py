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

    # Trends
    closing_rate_kts: float = 0.0  # Horizontal closing rate
    vertical_rate_fpm: float = 0.0  # Vertical convergence rate
    time_to_conflict_sec: Optional[float] = None  # Estimated time to loss of separation

    def __repr__(self) -> str:
        status = "OK" if self.is_separated else "CONFLICT"
        return (
            f"Separation({self.aircraft1}/{self.aircraft2}: "
            f"{self.lateral_nm:.1f}nm/{self.vertical_ft:.0f}ft [{status}])"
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
    # Super leading - 2 min (120s) for heavy, 3 min (180s) for smaller
    (AircraftCategory.SUPER, AircraftCategory.SUPER): 120,   # 2 min - Super still generates wake
    (AircraftCategory.SUPER, AircraftCategory.HEAVY): 120,   # 2 min
    (AircraftCategory.SUPER, AircraftCategory.LARGE): 120,   # 2 min
    (AircraftCategory.SUPER, AircraftCategory.SMALL): 180,   # 3 min
    (AircraftCategory.SUPER, AircraftCategory.LIGHT): 180,   # 3 min
    # Heavy leading - 2 min (120s) for most, 3 min (180s) for light
    (AircraftCategory.HEAVY, AircraftCategory.HEAVY): 120,   # 2 min per 7110.65
    (AircraftCategory.HEAVY, AircraftCategory.LARGE): 120,   # 2 min
    (AircraftCategory.HEAVY, AircraftCategory.SMALL): 120,   # 2 min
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
        """
        # Determine applicable standard
        lateral_nm = TERMINAL_LATERAL_NM if self.is_terminal else ENROUTE_LATERAL_NM
        vertical_ft = float(STANDARD_VERTICAL_FT)
        sep_type = SeparationType.RADAR_LATERAL
        standard = SeparationStandards.TERMINAL_RADAR if self.is_terminal else SeparationStandards.ENROUTE_RADAR
        notes = []

        # Check for RVSM
        alt1 = aircraft1.state.position.altitude_msl
        alt2 = aircraft2.state.position.altitude_msl

        if alt1 >= RVSM_FLOOR_FT and alt2 >= RVSM_FLOOR_FT:
            if alt1 <= RVSM_CEILING_FT and alt2 <= RVSM_CEILING_FT:
                # RVSM airspace
                vertical_ft = float(STANDARD_VERTICAL_FT)
                standard = SeparationStandards.RVSM_VERTICAL
                notes.append("RVSM airspace")

        # Check for wake turbulence requirements
        wake_sep = self._get_wake_separation(aircraft1, aircraft2)
        if wake_sep > lateral_nm:
            lateral_nm = wake_sep
            sep_type = SeparationType.WAKE_TURBULENCE
            notes.append(f"Wake turbulence: {aircraft1.category.name} leading {aircraft2.category.name}")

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
        )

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
        separation requirements are met.
        """
        # Get current positions
        pos1 = aircraft1.state.position
        pos2 = aircraft2.state.position

        # Calculate current separation
        lateral_nm = pos1.distance_to(pos2)
        vertical_ft = abs(pos1.altitude_msl - pos2.altitude_msl)

        # Get required separation
        req = self.get_required_separation(aircraft1, aircraft2)

        # Determine if separated
        is_laterally_separated = lateral_nm >= req.lateral_nm
        is_vertically_separated = vertical_ft >= req.vertical_ft
        is_separated = is_laterally_separated or is_vertically_separated

        # Calculate closing rates
        closing_rate = self._calculate_closing_rate(aircraft1, aircraft2)
        vertical_rate = self._calculate_vertical_convergence(aircraft1, aircraft2)

        # Estimate time to conflict if closing
        time_to_conflict = None
        if closing_rate > 0 and lateral_nm < req.lateral_nm * 2:
            time_to_conflict = (lateral_nm - req.lateral_nm) / (closing_rate / 3600) if closing_rate > 0 else None
            if time_to_conflict and time_to_conflict < 0:
                time_to_conflict = 0

        # Determine severity
        severity = self._assess_severity(
            lateral_nm, vertical_ft,
            req.lateral_nm, req.vertical_ft,
            time_to_conflict,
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
    ) -> ConflictSeverity:
        """Assess conflict severity."""
        # Check if already in conflict
        is_laterally_ok = lateral_nm >= req_lateral
        is_vertically_ok = vertical_ft >= req_vertical

        if not is_laterally_ok and not is_vertically_ok:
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

        min_margin = min(lateral_margin, vertical_margin)

        if min_margin < 1.0:
            return ConflictSeverity.WARNING
        elif min_margin < 1.5:
            return ConflictSeverity.CAUTION
        elif min_margin < 2.0:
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
