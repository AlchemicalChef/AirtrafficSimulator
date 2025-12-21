"""
Instrument flight procedures - Core classes.

Defines SIDs, STARs, and approach procedures following ARINC 424 conventions.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Optional
from uuid import uuid4

from atcsim.entities.aircraft import Position3D
from atcsim.entities.flight_plan import (
    AltitudeConstraint,
    AltitudeConstraintType,
    SpeedConstraint,
    LegType,
)


class ProcedureType(Enum):
    """Type of instrument procedure."""

    SID = auto()  # Standard Instrument Departure
    STAR = auto()  # Standard Terminal Arrival Route
    APPROACH = auto()  # Instrument Approach Procedure
    MISSED_APPROACH = auto()  # Missed Approach Procedure


class ApproachType(Enum):
    """Type of approach procedure."""

    ILS = auto()  # ILS or ILS/DME
    ILS_CAT_II = auto()  # Category II ILS
    ILS_CAT_III = auto()  # Category III ILS
    LOC = auto()  # Localizer only
    LOC_BC = auto()  # Localizer back course
    LDA = auto()  # Localizer-type Directional Aid
    VOR = auto()  # VOR approach
    VOR_DME = auto()  # VOR/DME approach
    NDB = auto()  # NDB approach
    RNAV_GPS = auto()  # RNAV (GPS)
    RNAV_RNP = auto()  # RNAV (RNP)
    LPV = auto()  # Localizer Performance with Vertical
    LNAV = auto()  # Lateral Navigation
    LNAV_VNAV = auto()  # LNAV/VNAV
    VISUAL = auto()  # Visual approach


@dataclass
class ProcedureLeg:
    """
    A single leg of an instrument procedure.

    Based on ARINC 424 path terminator definitions.
    """

    sequence: int  # Order in the procedure
    leg_type: LegType = LegType.TF

    # Waypoint/fix
    fix_identifier: Optional[str] = None
    fix_position: Optional[Position3D] = None

    # Course guidance
    course: Optional[float] = None  # Magnetic course
    distance: Optional[float] = None  # Distance in nm
    turn_direction: Optional[str] = None  # "L" or "R"

    # Altitude constraints
    altitude_constraint: Optional[AltitudeConstraint] = None

    # Speed constraints
    speed_constraint: Optional[SpeedConstraint] = None

    # Navaid reference (for CF, AF legs)
    navaid_identifier: Optional[str] = None
    theta: Optional[float] = None  # Bearing from navaid (degrees)
    rho: Optional[float] = None  # Distance from navaid (nm)

    # Arc data (for RF legs)
    arc_radius: Optional[float] = None  # nm
    arc_center_lat: Optional[float] = None
    arc_center_lon: Optional[float] = None

    # Flags
    flyover: bool = False  # Must overfly (vs fly-by)
    hold_in_lieu_of_pt: bool = False  # Hold pattern in lieu of procedure turn
    initial_approach_fix: bool = False  # IAF
    intermediate_fix: bool = False  # IF
    final_approach_fix: bool = False  # FAF
    missed_approach_point: bool = False  # MAP
    final_approach_course_fix: bool = False  # FACF

    def __repr__(self) -> str:
        fix = self.fix_identifier or "---"
        leg = self.leg_type.name
        alt = f" {self.altitude_constraint}" if self.altitude_constraint else ""
        return f"Leg({self.sequence}: {leg} {fix}{alt})"


@dataclass
class ProcedureTransition:
    """
    A transition within a procedure.

    For SIDs: runway transition or enroute transition
    For STARs: enroute transition or runway transition
    For Approaches: transition from STAR or vectors
    """

    name: str  # Transition name (runway, fix, or "ALL")
    transition_type: str = "common"  # "runway", "enroute", "common"
    legs: list[ProcedureLeg] = field(default_factory=list)

    @property
    def first_fix(self) -> Optional[str]:
        """Get the first fix of the transition."""
        for leg in self.legs:
            if leg.fix_identifier:
                return leg.fix_identifier
        return None

    @property
    def last_fix(self) -> Optional[str]:
        """Get the last fix of the transition."""
        for leg in reversed(self.legs):
            if leg.fix_identifier:
                return leg.fix_identifier
        return None

    def __repr__(self) -> str:
        return f"Transition({self.name}, {len(self.legs)} legs)"


@dataclass
class Procedure:
    """
    Base class for instrument flight procedures (SID, STAR, Approach).
    """

    id: str = field(default_factory=lambda: str(uuid4()))
    identifier: str = ""  # e.g., "RNGRR6", "ILS22L"
    name: str = ""  # Full name, e.g., "RNGRR SIX"
    procedure_type: ProcedureType = ProcedureType.SID

    # Airport and runway
    airport_icao: str = ""
    runway: Optional[str] = None  # Primary runway (or None for multiple)

    # Computer code (ARINC 424)
    computer_code: str = ""

    # Transitions
    transitions: list[ProcedureTransition] = field(default_factory=list)

    # Common route (shared by all transitions)
    common_route: list[ProcedureLeg] = field(default_factory=list)

    def get_transition(self, name: str) -> Optional[ProcedureTransition]:
        """Get a transition by name."""
        for trans in self.transitions:
            if trans.name.upper() == name.upper():
                return trans
        return None

    def get_runway_transitions(self) -> list[ProcedureTransition]:
        """Get all runway transitions."""
        return [t for t in self.transitions if t.transition_type == "runway"]

    def get_enroute_transitions(self) -> list[ProcedureTransition]:
        """Get all enroute transitions."""
        return [t for t in self.transitions if t.transition_type == "enroute"]

    def get_full_route(
        self, runway_trans: Optional[str] = None, enroute_trans: Optional[str] = None
    ) -> list[ProcedureLeg]:
        """
        Get the full procedure route with specified transitions.

        For SIDs: runway_trans -> common_route -> enroute_trans
        For STARs: enroute_trans -> common_route -> runway_trans
        """
        legs = []

        if self.procedure_type == ProcedureType.SID:
            # SID: runway -> common -> enroute
            if runway_trans:
                trans = self.get_transition(runway_trans)
                if trans:
                    legs.extend(trans.legs)
            legs.extend(self.common_route)
            if enroute_trans:
                trans = self.get_transition(enroute_trans)
                if trans:
                    legs.extend(trans.legs)
        else:
            # STAR/Approach: enroute -> common -> runway
            if enroute_trans:
                trans = self.get_transition(enroute_trans)
                if trans:
                    legs.extend(trans.legs)
            legs.extend(self.common_route)
            if runway_trans:
                trans = self.get_transition(runway_trans)
                if trans:
                    legs.extend(trans.legs)

        # Renumber sequences
        for i, leg in enumerate(legs):
            leg.sequence = i + 1

        return legs

    def __repr__(self) -> str:
        return f"{self.procedure_type.name}({self.identifier}, {self.airport_icao})"


@dataclass
class SID(Procedure):
    """Standard Instrument Departure procedure."""

    def __post_init__(self):
        self.procedure_type = ProcedureType.SID

    @property
    def departure_end(self) -> Optional[str]:
        """Get the final fix of the SID."""
        if self.common_route:
            for leg in reversed(self.common_route):
                if leg.fix_identifier:
                    return leg.fix_identifier
        return None


@dataclass
class STAR(Procedure):
    """Standard Terminal Arrival Route."""

    def __post_init__(self):
        self.procedure_type = ProcedureType.STAR

    @property
    def entry_points(self) -> list[str]:
        """Get all entry points (first fixes of enroute transitions)."""
        points = []
        for trans in self.get_enroute_transitions():
            if trans.first_fix:
                points.append(trans.first_fix)
        return points


@dataclass
class Approach(Procedure):
    """Instrument Approach Procedure."""

    approach_type: ApproachType = ApproachType.ILS

    # Approach-specific data
    final_approach_course: float = 0.0  # Magnetic
    glideslope_angle: float = 3.0  # Degrees
    threshold_crossing_height: float = 50.0  # Feet
    decision_altitude: Optional[int] = None  # DA for precision
    minimum_descent_altitude: Optional[int] = None  # MDA for non-precision
    visibility_minimum: float = 0.5  # Statute miles

    # Missed approach
    missed_approach: list[ProcedureLeg] = field(default_factory=list)

    def __post_init__(self):
        self.procedure_type = ProcedureType.APPROACH

    @property
    def is_precision(self) -> bool:
        """Check if this is a precision approach."""
        return self.approach_type in (
            ApproachType.ILS,
            ApproachType.ILS_CAT_II,
            ApproachType.ILS_CAT_III,
        )

    @property
    def is_visual(self) -> bool:
        """Check if this is a visual approach."""
        return self.approach_type == ApproachType.VISUAL


@dataclass
class VisualApproach(Approach):
    """
    Visual approach per FAA 7110.65 5-4-23.

    A visual approach may be issued when:
    - Airport is reporting ceiling >= 1000ft and visibility >= 3SM
    - Pilot has airport or preceding aircraft in sight
    - ATC provides separation until pilot reports traffic/runway in sight

    Unlike instrument approaches, visual approaches have no published
    minimums and require the pilot to maintain visual contact.
    """

    # Visual approach specific requirements
    ceiling_required_ft: int = 1000  # Minimum ceiling for visual
    visibility_required_sm: float = 3.0  # Minimum visibility in statute miles
    requires_runway_in_sight: bool = True  # Pilot must report runway in sight
    requires_traffic_in_sight: bool = False  # If following traffic

    # Traffic to follow (if applicable)
    preceding_traffic: Optional[str] = None  # Callsign to follow

    def __post_init__(self):
        self.procedure_type = ProcedureType.APPROACH
        self.approach_type = ApproachType.VISUAL
        # Visual approaches have no decision altitude
        self.decision_altitude = None
        self.minimum_descent_altitude = None

    def check_weather_requirements(
        self,
        ceiling_ft: int,
        visibility_sm: float,
    ) -> tuple[bool, Optional[str]]:
        """
        Check if weather meets visual approach requirements per 5-4-23.

        Args:
            ceiling_ft: Reported ceiling in feet
            visibility_sm: Reported visibility in statute miles

        Returns:
            Tuple of (meets_requirements, reason_if_not)
        """
        if ceiling_ft < self.ceiling_required_ft:
            return False, f"Ceiling {ceiling_ft}ft below minimum {self.ceiling_required_ft}ft"

        if visibility_sm < self.visibility_required_sm:
            return False, f"Visibility {visibility_sm}SM below minimum {self.visibility_required_sm}SM"

        return True, None

    @property
    def is_precision(self) -> bool:
        """Visual approaches are never precision."""
        return False

    @property
    def is_visual(self) -> bool:
        """Check if this is a visual approach."""
        return True


def create_visual_approach(
    airport_icao: str,
    runway: str,
    ceiling_ft: int = 1000,
    visibility_sm: float = 3.0,
    preceding_traffic: Optional[str] = None,
) -> VisualApproach:
    """
    Create a visual approach clearance per FAA 7110.65 5-4-23.

    Args:
        airport_icao: Airport ICAO code
        runway: Runway designator
        ceiling_ft: Current ceiling in feet (for validation)
        visibility_sm: Current visibility in SM (for validation)
        preceding_traffic: Callsign of traffic to follow (if applicable)

    Returns:
        VisualApproach procedure instance
    """
    approach = VisualApproach(
        identifier=f"VISUAL{runway}",
        name=f"Visual Approach Runway {runway}",
        airport_icao=airport_icao,
        runway=runway,
        ceiling_required_ft=ceiling_ft,
        visibility_required_sm=visibility_sm,
        preceding_traffic=preceding_traffic,
        requires_traffic_in_sight=preceding_traffic is not None,
    )

    return approach


# =============================================================================
# SID CLIMB GRADIENT ENFORCEMENT (FAA 7110.65 3-3)
# =============================================================================

import logging
from datetime import datetime

logger = logging.getLogger(__name__)


@dataclass
class ClimbGradientRequirement:
    """
    SID climb gradient requirement per FAA 7110.65 3-3.

    Standard IFR climb gradient is 200 ft/nm. SIDs may require
    higher gradients for obstacle clearance. Aircraft that cannot
    meet the published gradient must advise ATC for alternative routing.
    """

    sid_identifier: str
    airport_icao: str
    runway: str

    # Gradient requirements
    standard_gradient_ft_nm: float = 200.0  # Standard IFR climb (200 ft/nm)
    required_gradient_ft_nm: float = 200.0  # SID-required gradient
    required_climb_rate_fpm: Optional[int] = None  # Alternative fpm requirement

    # Altitude constraints
    minimum_altitude_ft: int = 0  # Altitude that must be reached
    by_distance_nm: Optional[float] = None  # Distance from departure end
    by_fix: Optional[str] = None  # Fix where altitude must be reached

    # Obstacle information
    obstacle_clearance_required: bool = False
    obstacle_description: str = ""

    # Notes
    notes: str = ""

    def calculate_required_climb_rate(
        self,
        ground_speed_kts: int,
    ) -> int:
        """
        Calculate required climb rate in fpm for a given ground speed.

        Climb Rate (fpm) = Gradient (ft/nm) × Ground Speed (nm/hr) / 60

        Args:
            ground_speed_kts: Ground speed in knots

        Returns:
            Required climb rate in feet per minute
        """
        return int(self.required_gradient_ft_nm * ground_speed_kts / 60)


@dataclass
class ClimbGradientCapability:
    """Aircraft climb gradient capability for SID compliance."""

    aircraft_type: str
    callsign: str

    # Performance
    max_climb_rate_fpm: int = 2000  # Maximum sustainable climb rate
    typical_initial_climb_fpm: int = 1500  # Typical initial climb rate
    initial_climb_speed_kts: int = 200  # Typical departure speed

    # Weight considerations
    weight_limited: bool = False
    weight_penalty_percent: float = 0.0

    # Temperature considerations
    hot_day_penalty_percent: float = 0.0

    def get_achievable_gradient(
        self,
        ground_speed_kts: Optional[int] = None,
    ) -> float:
        """
        Calculate achievable climb gradient at given ground speed.

        Gradient (ft/nm) = Climb Rate (fpm) × 60 / Ground Speed (nm/hr)

        Args:
            ground_speed_kts: Ground speed (uses typical if None)

        Returns:
            Achievable gradient in ft/nm
        """
        speed = ground_speed_kts or self.initial_climb_speed_kts
        if speed == 0:
            return 0.0

        # Apply penalties
        effective_climb = self.typical_initial_climb_fpm
        if self.weight_limited:
            effective_climb *= (1 - self.weight_penalty_percent / 100)
        if self.hot_day_penalty_percent > 0:
            effective_climb *= (1 - self.hot_day_penalty_percent / 100)

        return effective_climb * 60 / speed


@dataclass
class ClimbGradientViolation:
    """Record of climb gradient violation per FAA 7110.65 3-3."""

    callsign: str
    sid_identifier: str
    airport_icao: str
    runway: str
    timestamp: datetime

    required_gradient_ft_nm: float
    achievable_gradient_ft_nm: float
    gradient_deficit_ft_nm: float

    required_climb_rate_fpm: int
    achievable_climb_rate_fpm: int

    action_taken: str = ""  # e.g., "ALTERNATIVE ROUTING ISSUED"


@dataclass
class ClimbGradientEnforcer:
    """
    Enforces SID climb gradient requirements per FAA 7110.65 3-3.

    Per 7110.65:
    - Standard IFR climb gradient is 200 ft/nm
    - SIDs may require higher gradients for obstacle clearance
    - ATC must issue alternative routing if aircraft cannot meet gradient
    - Pilots must advise if unable to meet published gradient
    """

    # Standard climb gradient per FAA
    STANDARD_GRADIENT_FT_NM: float = 200.0

    # Known SID requirements (sid_id -> requirement)
    sid_requirements: dict[str, ClimbGradientRequirement] = field(default_factory=dict)

    # Aircraft capabilities (callsign -> capability)
    aircraft_capabilities: dict[str, ClimbGradientCapability] = field(default_factory=dict)

    # Violations
    violations: list[ClimbGradientViolation] = field(default_factory=list)
    gradient_checks: int = 0
    alternatives_issued: int = 0

    def register_sid_gradient(
        self,
        sid_identifier: str,
        airport_icao: str,
        runway: str,
        required_gradient: float,
        minimum_altitude: int = 0,
        by_fix: Optional[str] = None,
        notes: str = "",
    ) -> ClimbGradientRequirement:
        """
        Register a SID's climb gradient requirement.

        Args:
            sid_identifier: SID identifier (e.g., "RNGRR6")
            airport_icao: Airport ICAO code
            runway: Runway designator
            required_gradient: Required gradient in ft/nm
            minimum_altitude: Altitude that must be reached
            by_fix: Fix where altitude must be reached
            notes: Additional notes

        Returns:
            ClimbGradientRequirement
        """
        requirement = ClimbGradientRequirement(
            sid_identifier=sid_identifier,
            airport_icao=airport_icao,
            runway=runway,
            required_gradient_ft_nm=required_gradient,
            minimum_altitude_ft=minimum_altitude,
            by_fix=by_fix,
            obstacle_clearance_required=required_gradient > self.STANDARD_GRADIENT_FT_NM,
            notes=notes,
        )

        key = f"{airport_icao}_{sid_identifier}_{runway}"
        self.sid_requirements[key] = requirement

        if required_gradient > self.STANDARD_GRADIENT_FT_NM:
            logger.info(
                f"7110.65 3-3: Registered {sid_identifier} {runway} with "
                f"{required_gradient:.0f} ft/nm gradient requirement"
            )

        return requirement

    def register_aircraft_capability(
        self,
        callsign: str,
        aircraft_type: str,
        max_climb_rate: int,
        typical_climb_rate: int = 1500,
        climb_speed: int = 200,
        weight_limited: bool = False,
    ) -> ClimbGradientCapability:
        """
        Register an aircraft's climb capability.

        Args:
            callsign: Aircraft callsign
            aircraft_type: Aircraft type code
            max_climb_rate: Maximum climb rate in fpm
            typical_climb_rate: Typical initial climb rate
            climb_speed: Initial climb speed in knots
            weight_limited: Whether weight-limited on this departure

        Returns:
            ClimbGradientCapability
        """
        capability = ClimbGradientCapability(
            aircraft_type=aircraft_type,
            callsign=callsign,
            max_climb_rate_fpm=max_climb_rate,
            typical_initial_climb_fpm=typical_climb_rate,
            initial_climb_speed_kts=climb_speed,
            weight_limited=weight_limited,
        )

        self.aircraft_capabilities[callsign] = capability
        return capability

    def validate_sid_clearance(
        self,
        callsign: str,
        sid_identifier: str,
        airport_icao: str,
        runway: str,
    ) -> tuple[bool, Optional[str], Optional[ClimbGradientViolation]]:
        """
        Validate if aircraft can fly SID per FAA 7110.65 3-3.

        Per 3-3, if aircraft cannot meet the published gradient,
        ATC must issue alternative routing.

        Args:
            callsign: Aircraft callsign
            sid_identifier: SID identifier
            airport_icao: Airport ICAO code
            runway: Runway designator

        Returns:
            (can_fly, reason_if_not, violation_if_any)
        """
        self.gradient_checks += 1

        # Get SID requirement
        key = f"{airport_icao}_{sid_identifier}_{runway}"
        requirement = self.sid_requirements.get(key)

        # If no specific requirement, assume standard gradient
        if not requirement:
            # Use standard gradient
            required_gradient = self.STANDARD_GRADIENT_FT_NM
        else:
            required_gradient = requirement.required_gradient_ft_nm

        # Get aircraft capability
        capability = self.aircraft_capabilities.get(callsign)
        if not capability:
            # No capability registered - assume can meet standard
            if required_gradient <= self.STANDARD_GRADIENT_FT_NM:
                return True, None, None
            else:
                # Unknown capability but non-standard gradient required
                logger.warning(
                    f"7110.65 3-3: {callsign} capability unknown for "
                    f"{sid_identifier} requiring {required_gradient:.0f} ft/nm"
                )
                return True, "Aircraft capability unknown - verify with pilot", None

        # Calculate achievable gradient
        achievable_gradient = capability.get_achievable_gradient()

        # Check if meets requirement
        if achievable_gradient >= required_gradient:
            logger.debug(
                f"7110.65 3-3: {callsign} can fly {sid_identifier} "
                f"({achievable_gradient:.0f} >= {required_gradient:.0f} ft/nm)"
            )
            return True, None, None

        # Cannot meet gradient - create violation
        deficit = required_gradient - achievable_gradient

        violation = ClimbGradientViolation(
            callsign=callsign,
            sid_identifier=sid_identifier,
            airport_icao=airport_icao,
            runway=runway,
            timestamp=datetime.now(),
            required_gradient_ft_nm=required_gradient,
            achievable_gradient_ft_nm=achievable_gradient,
            gradient_deficit_ft_nm=deficit,
            required_climb_rate_fpm=requirement.calculate_required_climb_rate(
                capability.initial_climb_speed_kts
            ) if requirement else int(required_gradient * capability.initial_climb_speed_kts / 60),
            achievable_climb_rate_fpm=capability.typical_initial_climb_fpm,
        )

        self.violations.append(violation)

        logger.warning(
            f"7110.65 3-3 GRADIENT VIOLATION: {callsign} cannot fly {sid_identifier} "
            f"({achievable_gradient:.0f} < {required_gradient:.0f} ft/nm, "
            f"deficit {deficit:.0f} ft/nm) - ALTERNATIVE ROUTING REQUIRED"
        )

        reason = (
            f"Cannot meet {sid_identifier} climb gradient "
            f"({achievable_gradient:.0f} vs {required_gradient:.0f} ft/nm required)"
        )

        return False, reason, violation

    def issue_alternative_routing(
        self,
        callsign: str,
        original_sid: str,
        alternative_clearance: str,
    ) -> str:
        """
        Issue alternative routing per FAA 7110.65 3-3.

        When aircraft cannot meet SID gradient, ATC issues alternative.

        Args:
            callsign: Aircraft callsign
            original_sid: SID that couldn't be flown
            alternative_clearance: Alternative clearance text

        Returns:
            Phraseology for alternative routing
        """
        self.alternatives_issued += 1

        # Update violation record if exists
        for violation in reversed(self.violations):
            if violation.callsign == callsign and violation.sid_identifier == original_sid:
                violation.action_taken = f"ALTERNATIVE: {alternative_clearance}"
                break

        logger.info(
            f"7110.65 3-3: {callsign} issued alternative routing "
            f"(unable {original_sid}): {alternative_clearance}"
        )

        return (
            f"{callsign} UNABLE {original_sid} DUE CLIMB GRADIENT, "
            f"{alternative_clearance}"
        )

    def get_statistics(self) -> dict:
        """Get climb gradient enforcement statistics."""
        violation_count = len(self.violations)
        compliance_rate = (
            (self.gradient_checks - violation_count) / self.gradient_checks * 100
            if self.gradient_checks > 0
            else 100.0
        )

        return {
            "gradient_checks": self.gradient_checks,
            "violations": violation_count,
            "alternatives_issued": self.alternatives_issued,
            "compliance_rate_percent": compliance_rate,
            "sids_with_requirements": len(self.sid_requirements),
            "aircraft_registered": len(self.aircraft_capabilities),
            "recent_violations": [
                {
                    "callsign": v.callsign,
                    "sid": v.sid_identifier,
                    "required": f"{v.required_gradient_ft_nm:.0f} ft/nm",
                    "achievable": f"{v.achievable_gradient_ft_nm:.0f} ft/nm",
                }
                for v in self.violations[-5:]
            ],
        }
