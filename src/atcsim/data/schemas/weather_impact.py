"""
Weather impact on operations.

Models how weather conditions affect airport capacity, runway selection,
approach procedures, and overall operations.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum, auto
from typing import Optional

from atcsim.data.schemas.weather import (
    METAR,
    TAF,
    WeatherSummary,
    FlightCategory,
    WeatherPhenomenon,
    TurbulenceIntensity,
    IcingIntensity,
)


logger = logging.getLogger(__name__)


@dataclass
class WeatherConditions:
    """Simple weather conditions for flight planning.

    Used for 14 CFR 91.169 alternate airport 1-2-3 rule evaluation.
    1 hour before to 1 hour after ETA: ceiling >= 2000ft, visibility >= 3SM.

    Attributes:
        ceiling_ft: Ceiling height in feet AGL
        visibility_sm: Visibility in statute miles
        temperature_c: Temperature in Celsius
        wind_direction: Wind direction in degrees
        wind_speed_kt: Wind speed in knots
    """

    ceiling_ft: Optional[int] = None
    visibility_sm: float = 10.0
    temperature_c: float = 15.0
    wind_direction: Optional[int] = None
    wind_speed_kt: int = 0

    def requires_alternate_123_rule(self) -> bool:
        """Check if alternate is required per 14 CFR 91.169 1-2-3 rule.

        The 1-2-3 rule states that an alternate is required if, at the
        destination airport, from 1 hour before to 1 hour after ETA,
        the ceiling is forecast to be less than 2000 feet AGL or the
        visibility is forecast to be less than 3 statute miles.

        Returns:
            True if alternate is required
        """
        if self.ceiling_ft is not None and self.ceiling_ft < 2000:
            return True
        if self.visibility_sm < 3:
            return True
        return False


class BrakingAction(Enum):
    """
    Braking action reports per FAA 7110.65 3-3-5.

    Braking action reports are used to describe runway surface conditions
    and their effect on aircraft braking performance.

    References:
    - FAA 7110.65 3-3-5: Braking Action Advisories
    - AC 91-79A: Runway Overrun Prevention
    """

    GOOD = auto()  # Normal braking, no hydroplaning
    GOOD_MEDIUM = auto()  # Between good and medium
    MEDIUM = auto()  # Braking degraded, some hydroplaning possible
    MEDIUM_POOR = auto()  # Between medium and poor
    POOR = auto()  # Significantly degraded braking, hydroplaning likely
    NIL = auto()  # Minimal to no braking action


class RunwayConditionCode(Enum):
    """
    Runway Condition Codes (RCC) per FAA Advisory Circular.

    6 = Dry
    5 = Wet
    4 = Slippery when wet (grooved/pfc wet)
    3 = Compacted snow, standing water, slush
    2 = Wet ice, wet snow, slush over ice
    1 = Ice, very slippery
    0 = NIL braking
    """

    DRY = 6
    WET = 5
    GROOVED_WET = 4
    COMPACTED_SNOW = 3
    WET_ICE = 2
    ICE = 1
    NIL = 0


class ApproachType(Enum):
    """Type of approach procedure."""

    VISUAL = auto()
    ILS_CAT_I = auto()
    ILS_CAT_II = auto()
    ILS_CAT_III = auto()
    RNAV_GPS = auto()
    RNAV_LPV = auto()
    VOR = auto()
    NDB = auto()
    LOCALIZER = auto()
    CIRCLING = auto()


@dataclass
class ApproachMinimums:
    """Minimums for an approach procedure."""

    approach_type: ApproachType
    decision_height_ft: int  # DH or MDA in feet AGL
    visibility_sm: float  # Statute miles
    rvr_ft: Optional[int] = None  # RVR in feet if applicable

    def can_attempt(self, ceiling_ft: Optional[int], visibility_sm: float) -> bool:
        """Check if approach can be attempted given weather."""
        # Need visibility at or above minimums to START approach
        if visibility_sm < self.visibility_sm * 0.75:  # Allow some margin
            return False

        return True

    def can_land(self, ceiling_ft: Optional[int], visibility_sm: float) -> bool:
        """Check if landing is possible given weather."""
        if visibility_sm < self.visibility_sm:
            return False

        if ceiling_ft is not None and ceiling_ft < self.decision_height_ft:
            return False

        return True


# Standard approach minimums
STANDARD_MINIMUMS = {
    ApproachType.VISUAL: ApproachMinimums(
        ApproachType.VISUAL, 0, 3.0
    ),
    ApproachType.ILS_CAT_I: ApproachMinimums(
        ApproachType.ILS_CAT_I, 200, 0.5, rvr_ft=2400
    ),
    ApproachType.ILS_CAT_II: ApproachMinimums(
        ApproachType.ILS_CAT_II, 100, 0.25, rvr_ft=1200
    ),
    ApproachType.ILS_CAT_III: ApproachMinimums(
        ApproachType.ILS_CAT_III, 0, 0.0, rvr_ft=600
    ),
    ApproachType.RNAV_LPV: ApproachMinimums(
        ApproachType.RNAV_LPV, 250, 0.75, rvr_ft=4000
    ),
    ApproachType.RNAV_GPS: ApproachMinimums(
        ApproachType.RNAV_GPS, 400, 1.0
    ),
    ApproachType.VOR: ApproachMinimums(
        ApproachType.VOR, 500, 1.0
    ),
    ApproachType.LOCALIZER: ApproachMinimums(
        ApproachType.LOCALIZER, 400, 1.0
    ),
}


@dataclass
class RunwayWeatherState:
    """Weather-related state of a runway."""

    runway_id: str

    # Surface conditions
    condition_code: RunwayConditionCode = RunwayConditionCode.DRY
    friction_coefficient: float = 0.8  # 0.0 to 1.0
    contamination_type: Optional[str] = None  # e.g., "SNOW", "ICE", "WATER"
    contamination_depth_in: float = 0.0

    # Wind
    headwind_kt: float = 0.0
    crosswind_kt: float = 0.0
    tailwind_kt: float = 0.0
    is_gusty: bool = False
    max_gust_kt: float = 0.0

    # Approach conditions
    can_ils_cat_i: bool = True
    can_ils_cat_ii: bool = True
    can_ils_cat_iii: bool = True
    can_visual: bool = True

    # Operational
    is_usable: bool = True
    closure_reason: Optional[str] = None

    @property
    def crosswind_component(self) -> float:
        """Get absolute crosswind component."""
        return abs(self.crosswind_kt)

    def exceeds_crosswind_limit(self, limit_kt: float = 15.0) -> bool:
        """Check if crosswind exceeds limit."""
        return self.crosswind_component > limit_kt

    def exceeds_tailwind_limit(self, limit_kt: float = 10.0) -> bool:
        """Check if tailwind exceeds limit."""
        return self.tailwind_kt > limit_kt


@dataclass
class EnhancedRunwayWeatherState:
    """
    Enhanced runway weather state with braking action reporting.

    Extends RunwayWeatherState with detailed braking action information
    and performance factors for landing distance calculations.

    References:
    - FAA 7110.65 3-3-5: Braking Action Advisories
    - AC 91-79A: Runway Overrun Prevention
    """

    runway_id: str

    # Braking action per FAA 7110.65 3-3-5
    braking_action: BrakingAction = BrakingAction.GOOD

    # Performance factors
    landing_distance_factor: float = 1.0  # Multiplier for landing distance
    stopping_distance_factor: float = 1.0  # Multiplier for stopping distance

    # Inherit all fields from RunwayWeatherState
    condition_code: RunwayConditionCode = RunwayConditionCode.DRY
    friction_coefficient: float = 0.8
    contamination_type: Optional[str] = None
    contamination_depth_in: float = 0.0

    # Wind
    headwind_kt: float = 0.0
    crosswind_kt: float = 0.0
    tailwind_kt: float = 0.0
    is_gusty: bool = False
    max_gust_kt: float = 0.0

    # Approach conditions
    can_ils_cat_i: bool = True
    can_ils_cat_ii: bool = True
    can_ils_cat_iii: bool = True
    can_visual: bool = True

    # Operational
    is_usable: bool = True
    closure_reason: Optional[str] = None

    def calculate_performance_factors(self) -> None:
        """
        Calculate landing and stopping distance factors based on braking action.

        Per AC 91-79A, landing distances increase significantly with
        degraded braking action.
        """
        # Landing distance factors based on braking action
        # These are conservative estimates per AC 91-79A
        braking_factors = {
            BrakingAction.GOOD: 1.0,
            BrakingAction.GOOD_MEDIUM: 1.15,
            BrakingAction.MEDIUM: 1.3,
            BrakingAction.MEDIUM_POOR: 1.5,
            BrakingAction.POOR: 1.8,
            BrakingAction.NIL: 2.5,  # Essentially unusable
        }

        self.landing_distance_factor = braking_factors.get(
            self.braking_action, 1.0
        )

        # Stopping distance factors are higher
        self.stopping_distance_factor = self.landing_distance_factor * 1.2

        # Adjust friction coefficient based on braking action
        friction_values = {
            BrakingAction.GOOD: 0.8,
            BrakingAction.GOOD_MEDIUM: 0.7,
            BrakingAction.MEDIUM: 0.5,
            BrakingAction.MEDIUM_POOR: 0.35,
            BrakingAction.POOR: 0.2,
            BrakingAction.NIL: 0.05,
        }

        self.friction_coefficient = friction_values.get(
            self.braking_action, 0.8
        )

    def get_braking_action_phraseology(self) -> str:
        """
        Get ATC phraseology for braking action advisory.

        Per FAA 7110.65 3-3-5: "BRAKING ACTION [quality] BY [aircraft type]"

        Returns:
            Braking action advisory phraseology
        """
        # Convert enum to phraseology
        phraseology_map = {
            BrakingAction.GOOD: "GOOD",
            BrakingAction.GOOD_MEDIUM: "GOOD TO MEDIUM",
            BrakingAction.MEDIUM: "MEDIUM",
            BrakingAction.MEDIUM_POOR: "MEDIUM TO POOR",
            BrakingAction.POOR: "POOR",
            BrakingAction.NIL: "NIL",
        }

        action_text = phraseology_map.get(self.braking_action, "UNKNOWN")
        return f"BRAKING ACTION {action_text}"

    @property
    def crosswind_component(self) -> float:
        """Get absolute crosswind component."""
        return abs(self.crosswind_kt)

    def exceeds_crosswind_limit(self, limit_kt: float = 15.0) -> bool:
        """Check if crosswind exceeds limit."""
        return self.crosswind_component > limit_kt

    def exceeds_tailwind_limit(self, limit_kt: float = 10.0) -> bool:
        """Check if tailwind exceeds limit."""
        return self.tailwind_kt > limit_kt

    def is_reduced_runway_separation_available(self) -> bool:
        """
        Check if reduced runway separation (RRS) is available.

        Per FAA 7110.65 3-10-6, RRS requires good braking action
        and dry runway conditions.

        Returns:
            True if RRS criteria met
        """
        # Must have good braking action
        if self.braking_action not in (
            BrakingAction.GOOD,
            BrakingAction.GOOD_MEDIUM,
        ):
            return False

        # Must have dry runway
        if self.condition_code != RunwayConditionCode.DRY:
            return False

        return True


@dataclass
class AirportCapacity:
    """
    Airport operational capacity affected by weather.

    Capacity is typically measured in operations per hour.
    """

    # Base capacity (VMC)
    vmc_arrivals_per_hour: int = 60
    vmc_departures_per_hour: int = 60

    # Current capacity (weather-adjusted)
    arrivals_per_hour: int = 60
    departures_per_hour: int = 60

    # Factors
    weather_factor: float = 1.0  # 0.0 to 1.0
    runway_factor: float = 1.0  # Based on runway availability
    spacing_factor: float = 1.0  # Based on required spacing

    # Delay predictions
    expected_arrival_delay_min: float = 0.0
    expected_departure_delay_min: float = 0.0

    # Ground stop
    is_ground_stopped: bool = False
    ground_stop_reason: Optional[str] = None

    def calculate_capacity(self) -> None:
        """Calculate current capacity from factors."""
        combined_factor = self.weather_factor * self.runway_factor * self.spacing_factor
        self.arrivals_per_hour = int(self.vmc_arrivals_per_hour * combined_factor)
        self.departures_per_hour = int(self.vmc_departures_per_hour * combined_factor)


@dataclass
class WeatherImpact:
    """
    Comprehensive weather impact assessment for an airport.

    Evaluates how current and forecast weather affects operations.
    """

    airport_id: str
    assessment_time: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    # Source weather
    metar: Optional[METAR] = None
    taf: Optional[TAF] = None

    # Flight category
    current_category: FlightCategory = FlightCategory.VFR
    forecast_category: FlightCategory = FlightCategory.VFR

    # Runway states
    runway_states: dict[str, RunwayWeatherState] = field(default_factory=dict)

    # Capacity
    capacity: AirportCapacity = field(default_factory=AirportCapacity)

    # Available approaches
    available_approaches: list[ApproachType] = field(default_factory=list)
    recommended_approach: Optional[ApproachType] = None

    # Hazards
    has_thunderstorms: bool = False
    has_icing_conditions: bool = False
    has_low_level_windshear: bool = False
    has_microburst_potential: bool = False
    has_fog: bool = False
    has_snow: bool = False
    has_freezing_precipitation: bool = False

    # Restrictions
    atc_ground_stop: bool = False
    atc_ground_delay: bool = False
    departure_gate_hold: bool = False

    # Remarks
    remarks: list[str] = field(default_factory=list)

    def assess(self) -> None:
        """Perform comprehensive weather impact assessment."""
        self._assess_flight_category()
        self._assess_hazards()
        self._assess_approaches()
        self._assess_capacity()
        self._generate_remarks()

    def _assess_flight_category(self) -> None:
        """Assess flight category from weather data."""
        if self.metar:
            self.current_category = self.metar.flight_category

        if self.taf:
            self.forecast_category = self.taf.get_worst_category()

    def _assess_hazards(self) -> None:
        """Assess weather hazards."""
        self.has_thunderstorms = False
        self.has_fog = False
        self.has_snow = False
        self.has_freezing_precipitation = False
        self.has_low_level_windshear = False

        if self.metar:
            for wx in self.metar.weather:
                for phenom in wx.phenomena:
                    if phenom == WeatherPhenomenon.TS:
                        self.has_thunderstorms = True
                    elif phenom == WeatherPhenomenon.FG:
                        self.has_fog = True
                    elif phenom == WeatherPhenomenon.SN:
                        self.has_snow = True
                    elif phenom in (WeatherPhenomenon.RA, WeatherPhenomenon.DZ):
                        # Check for freezing
                        if wx.descriptor == "FZ":
                            self.has_freezing_precipitation = True

            # Check for convective activity in remarks
            if self.metar.remarks:
                remarks_upper = self.metar.remarks.upper()
                if "CB" in remarks_upper or "TS" in remarks_upper:
                    self.has_thunderstorms = True
                if "LLWS" in remarks_upper or "WS" in remarks_upper:
                    self.has_low_level_windshear = True

        # Microburst potential with thunderstorms
        if self.has_thunderstorms:
            self.has_microburst_potential = True

    def _assess_approaches(self) -> None:
        """Determine available approach types."""
        self.available_approaches = []
        self.recommended_approach = None

        if not self.metar:
            self.available_approaches = list(STANDARD_MINIMUMS.keys())
            self.recommended_approach = ApproachType.ILS_CAT_I
            return

        ceiling = self.metar.ceiling_ft
        visibility = self.metar.visibility.statute_miles if self.metar.visibility else 10.0

        # Check each approach type
        for approach_type, minimums in STANDARD_MINIMUMS.items():
            if minimums.can_attempt(ceiling, visibility):
                self.available_approaches.append(approach_type)

        # Determine recommended approach
        if self.current_category == FlightCategory.VFR:
            self.recommended_approach = ApproachType.VISUAL
        elif ApproachType.ILS_CAT_I in self.available_approaches:
            self.recommended_approach = ApproachType.ILS_CAT_I
        elif ApproachType.RNAV_LPV in self.available_approaches:
            self.recommended_approach = ApproachType.RNAV_LPV
        elif ApproachType.RNAV_GPS in self.available_approaches:
            self.recommended_approach = ApproachType.RNAV_GPS
        elif self.available_approaches:
            self.recommended_approach = self.available_approaches[0]

    def _assess_capacity(self) -> None:
        """Assess airport capacity impact."""
        self.capacity = AirportCapacity()

        # Weather factor based on flight category
        category_factors = {
            FlightCategory.VFR: 1.0,
            FlightCategory.MVFR: 0.9,
            FlightCategory.IFR: 0.7,
            FlightCategory.LIFR: 0.5,
        }
        self.capacity.weather_factor = category_factors.get(
            self.current_category, 1.0
        )

        # Additional reductions for hazards
        if self.has_thunderstorms:
            self.capacity.weather_factor *= 0.5
        if self.has_low_level_windshear:
            self.capacity.weather_factor *= 0.8
        if self.has_snow:
            self.capacity.weather_factor *= 0.7
        if self.has_fog:
            self.capacity.weather_factor *= 0.8

        # Calculate final capacity
        self.capacity.calculate_capacity()

        # Estimate delays
        if self.capacity.arrivals_per_hour < 40:
            self.capacity.expected_arrival_delay_min = 15.0
        if self.capacity.arrivals_per_hour < 30:
            self.capacity.expected_arrival_delay_min = 30.0

    def _generate_remarks(self) -> None:
        """Generate human-readable remarks."""
        self.remarks = []

        self.remarks.append(f"Flight Category: {self.current_category.name}")

        if self.has_thunderstorms:
            self.remarks.append("WARNING: Thunderstorms in area")
        if self.has_low_level_windshear:
            self.remarks.append("WARNING: Low-level windshear reported")
        if self.has_microburst_potential:
            self.remarks.append("CAUTION: Microburst potential")
        if self.has_freezing_precipitation:
            self.remarks.append("WARNING: Freezing precipitation")
        if self.has_fog:
            self.remarks.append("CAUTION: Fog present")
        if self.has_snow:
            self.remarks.append("CAUTION: Snow affecting operations")

        if self.recommended_approach:
            self.remarks.append(f"Recommended approach: {self.recommended_approach.name}")

        if self.capacity.arrivals_per_hour < self.capacity.vmc_arrivals_per_hour:
            reduction = int((1 - self.capacity.weather_factor) * 100)
            self.remarks.append(f"Capacity reduced {reduction}% due to weather")

    def calculate_runway_wind(
        self,
        runway_heading: float,
        wind_direction: Optional[int],
        wind_speed: int,
        gust_speed: Optional[int] = None,
    ) -> RunwayWeatherState:
        """
        Calculate wind components for a runway.

        Args:
            runway_heading: Runway magnetic heading
            wind_direction: Wind direction (degrees)
            wind_speed: Wind speed (knots)
            gust_speed: Gust speed if any (knots)

        Returns:
            RunwayWeatherState with wind components
        """
        import math

        state = RunwayWeatherState(
            runway_id=f"{int(runway_heading/10):02d}",
        )

        if wind_direction is None:
            # Variable wind
            state.crosswind_kt = wind_speed * 0.7  # Assume worst case
            state.headwind_kt = wind_speed * 0.7
            return state

        # Calculate wind angle relative to runway
        relative_angle = wind_direction - runway_heading
        relative_rad = math.radians(relative_angle)

        # Components
        headwind = wind_speed * math.cos(relative_rad)
        crosswind = wind_speed * math.sin(relative_rad)

        if headwind >= 0:
            state.headwind_kt = headwind
            state.tailwind_kt = 0
        else:
            state.headwind_kt = 0
            state.tailwind_kt = -headwind

        state.crosswind_kt = crosswind

        # Gusts
        if gust_speed:
            state.is_gusty = True
            state.max_gust_kt = gust_speed

        return state

    def get_best_runway(self, runway_headings: dict[str, float]) -> Optional[str]:
        """
        Determine best runway based on wind.

        Args:
            runway_headings: Dict of runway_id -> magnetic heading

        Returns:
            Best runway ID or None
        """
        if not self.metar or not self.metar.wind:
            return None

        best_runway = None
        best_headwind = -999

        for runway_id, heading in runway_headings.items():
            state = self.calculate_runway_wind(
                heading,
                self.metar.wind.direction_degrees,
                self.metar.wind.speed_kt,
                self.metar.wind.gust_kt,
            )

            # Score based on headwind (more is better) and crosswind (less is better)
            score = state.headwind_kt - state.tailwind_kt - abs(state.crosswind_kt) * 0.5

            if score > best_headwind:
                best_headwind = score
                best_runway = runway_id

        return best_runway


class WeatherImpactService:
    """
    Service for assessing weather impacts on operations.

    Integrates weather data with operational planning.
    """

    def __init__(self):
        """Initialize weather impact service."""
        self._impacts: dict[str, WeatherImpact] = {}

    def assess_airport(
        self,
        airport_id: str,
        metar: Optional[METAR] = None,
        taf: Optional[TAF] = None,
        summary: Optional[WeatherSummary] = None,
    ) -> WeatherImpact:
        """
        Assess weather impact for an airport.

        Args:
            airport_id: ICAO airport code
            metar: Current METAR
            taf: Current TAF
            summary: Weather summary if available

        Returns:
            WeatherImpact assessment
        """
        impact = WeatherImpact(airport_id=airport_id.upper())

        if summary:
            impact.metar = summary.metar
            impact.taf = summary.taf
        else:
            impact.metar = metar
            impact.taf = taf

        impact.assess()

        self._impacts[airport_id.upper()] = impact
        return impact

    def get_impact(self, airport_id: str) -> Optional[WeatherImpact]:
        """Get cached weather impact for an airport."""
        return self._impacts.get(airport_id.upper())

    def can_depart(
        self,
        airport_id: str,
        aircraft_category: str = "LARGE",
    ) -> tuple[bool, list[str]]:
        """
        Check if departure is possible.

        Args:
            airport_id: Departure airport
            aircraft_category: Aircraft wake category

        Returns:
            (can_depart, list of issues)
        """
        impact = self.get_impact(airport_id.upper())
        if not impact:
            return True, []

        issues = []

        if impact.atc_ground_stop:
            issues.append("Ground stop in effect")
            return False, issues

        if impact.has_thunderstorms:
            issues.append("Thunderstorms in departure path")

        if impact.has_microburst_potential:
            issues.append("Microburst potential - exercise caution")

        if impact.current_category == FlightCategory.LIFR:
            issues.append("Below takeoff minimums")
            return False, issues

        return len(issues) == 0 or issues[0] != "Ground stop in effect", issues

    def can_arrive(
        self,
        airport_id: str,
        aircraft_approach_capability: list[ApproachType],
    ) -> tuple[bool, list[str]]:
        """
        Check if arrival is possible.

        Args:
            airport_id: Arrival airport
            aircraft_approach_capability: Approaches aircraft can fly

        Returns:
            (can_arrive, list of issues)
        """
        impact = self.get_impact(airport_id.upper())
        if not impact:
            return True, []

        issues = []

        # Check if any capable approach is available
        capable_available = set(aircraft_approach_capability) & set(impact.available_approaches)

        if not capable_available:
            issues.append(f"No suitable approach available (need one of: {[a.name for a in aircraft_approach_capability]})")
            return False, issues

        if impact.has_thunderstorms:
            issues.append("Thunderstorms reported at destination")

        if impact.current_category == FlightCategory.LIFR:
            issues.append("LIFR conditions - CAT II/III required")

        if impact.capacity.expected_arrival_delay_min > 15:
            issues.append(f"Expected delay: {impact.capacity.expected_arrival_delay_min:.0f} minutes")

        return True, issues

    def get_alternate_requirements(
        self,
        destination_id: str,
    ) -> tuple[bool, str]:
        """
        Determine if alternate is required per FAR 91.169 / 121.619.

        Args:
            destination_id: Destination airport

        Returns:
            (alternate_required, reason)
        """
        impact = self.get_impact(destination_id.upper())
        if not impact:
            return False, "Weather data unavailable - alternate recommended"

        # 1-2-3 rule for Part 91
        # At ETA +/- 1 hour: ceiling 2000 ft and visibility 3 SM
        if impact.metar:
            ceiling = impact.metar.ceiling_ft
            vis = impact.metar.visibility.statute_miles if impact.metar.visibility else 10

            if ceiling is not None and ceiling < 2000:
                return True, f"Ceiling {ceiling} ft below 2000 ft"

            if vis < 3:
                return True, f"Visibility {vis} SM below 3 SM"

        # Check forecast
        if impact.forecast_category in (FlightCategory.IFR, FlightCategory.LIFR):
            return True, "IFR conditions forecast"

        return False, "VMC forecast - no alternate required"
