"""Aircraft-specific runway suitability validation.

Validates whether a runway is suitable for a specific aircraft type
based on performance requirements, weight limits, and equipment compatibility.

References:
- FAA 7110.65 3-10: Runway Selection
- AC 150/5300-13A: Airport Design Standards
- Aircraft Flight Manual (AFM) Performance Data
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from enum import Enum, auto
from typing import Optional


logger = logging.getLogger(__name__)


class ILSCategory(Enum):
    """ILS approach categories."""

    NONE = auto()  # No ILS
    CAT_I = auto()  # DH 200 ft, RVR 2400 ft
    CAT_II = auto()  # DH 100 ft, RVR 1200 ft
    CAT_III_A = auto()  # DH 50 ft or no DH, RVR 700 ft
    CAT_III_B = auto()  # DH below 50 ft or no DH, RVR 150 ft
    CAT_III_C = auto()  # No DH, no RVR


@dataclass
class AircraftPerformanceRequirements:
    """
    Performance requirements for a specific aircraft type.

    Defines the minimum runway characteristics needed for safe operations
    based on aircraft weight, performance, and equipment capabilities.

    References:
    - AC 150/5300-13A: Airport Design Standards
    - Aircraft Flight Manual (AFM) performance data
    """

    aircraft_type: str  # e.g., "B738", "A320", "B77W"

    # Landing performance (feet)
    required_landing_distance_ft: int
    # Takeoff performance (feet)
    required_takeoff_distance_ft: int

    # Weight limits (pounds)
    max_landing_weight_lbs: int

    # Equipment requirements
    required_ils_category: ILSCategory = ILSCategory.NONE

    # Optional restrictions
    min_runway_width_ft: Optional[int] = None
    requires_grooved_surface: bool = False
    requires_papi_vasi: bool = False


@dataclass
class RunwaySuitabilityResult:
    """
    Result of runway suitability evaluation.

    Indicates whether a runway meets all requirements for the aircraft
    and provides detailed information about each check.
    """

    runway: str
    is_suitable: bool

    # Individual checks
    length_adequate: bool
    weight_adequate: bool
    ils_compatible: bool

    # Additional details
    available_landing_distance_ft: int
    available_takeoff_distance_ft: int
    runway_ils_category: ILSCategory

    # Margin information
    landing_margin_ft: Optional[int] = None
    takeoff_margin_ft: Optional[int] = None

    # Issues if not suitable
    issues: list[str] = None

    def __post_init__(self):
        """Initialize issues list."""
        if self.issues is None:
            self.issues = []


class RunwaySuitabilityChecker:
    """
    Validates runway suitability for specific aircraft.

    Performs comprehensive checks to ensure a runway meets all requirements
    for safe aircraft operations, including length, weight, and equipment.

    Per FAA 7110.65 3-10, controllers must ensure runway assignments are
    appropriate for aircraft type and operational requirements.

    References:
    - FAA 7110.65 3-10: Runway Selection
    - AC 150/5300-13A: Airport Design Standards
    """

    def __init__(self):
        """Initialize runway suitability checker."""
        # Runway characteristics database (runway_id -> properties)
        self.runway_database: dict[str, dict] = {}

        # Performance requirements database (aircraft_type -> requirements)
        self.performance_database: dict[str, AircraftPerformanceRequirements] = {}

        logger.info("RunwaySuitabilityChecker initialized")

    def register_runway(
        self,
        runway_id: str,
        length_ft: int,
        width_ft: int,
        ils_category: ILSCategory = ILSCategory.NONE,
        max_weight_lbs: Optional[int] = None,
        grooved: bool = False,
        has_papi: bool = False,
        has_vasi: bool = False,
    ) -> None:
        """
        Register a runway with its characteristics.

        Args:
            runway_id: Runway identifier (e.g., "27L")
            length_ft: Runway length in feet
            width_ft: Runway width in feet
            ils_category: ILS category available
            max_weight_lbs: Maximum landing weight for runway (if applicable)
            grooved: Whether runway has grooved surface
            has_papi: Whether runway has PAPI
            has_vasi: Whether runway has VASI
        """
        self.runway_database[runway_id] = {
            "length_ft": length_ft,
            "width_ft": width_ft,
            "ils_category": ils_category,
            "max_weight_lbs": max_weight_lbs,
            "grooved": grooved,
            "has_papi": has_papi,
            "has_vasi": has_vasi,
        }

        logger.debug(
            f"Registered runway {runway_id}: {length_ft}ft x {width_ft}ft, "
            f"ILS {ils_category.name}"
        )

    def register_aircraft_performance(
        self,
        requirements: AircraftPerformanceRequirements
    ) -> None:
        """
        Register performance requirements for an aircraft type.

        Args:
            requirements: Aircraft performance requirements
        """
        self.performance_database[requirements.aircraft_type] = requirements

        logger.debug(
            f"Registered performance for {requirements.aircraft_type}: "
            f"Landing {requirements.required_landing_distance_ft}ft, "
            f"Takeoff {requirements.required_takeoff_distance_ft}ft"
        )

    def check_suitability(
        self,
        runway_id: str,
        aircraft_type: str,
        operation: str = "landing",
        current_weight_lbs: Optional[int] = None,
        required_ils: Optional[ILSCategory] = None,
    ) -> RunwaySuitabilityResult:
        """
        Check if runway is suitable for aircraft operation.

        Performs comprehensive validation per FAA 7110.65 3-10 to ensure
        runway assignment is appropriate for aircraft type and operation.

        Args:
            runway_id: Runway identifier
            aircraft_type: Aircraft type code
            operation: "landing" or "takeoff"
            current_weight_lbs: Current aircraft weight (if known)
            required_ils: Required ILS category for operation (overrides aircraft default)

        Returns:
            RunwaySuitabilityResult with detailed evaluation
        """
        # Get runway data
        runway_data = self.runway_database.get(runway_id)
        if not runway_data:
            return RunwaySuitabilityResult(
                runway=runway_id,
                is_suitable=False,
                length_adequate=False,
                weight_adequate=False,
                ils_compatible=False,
                available_landing_distance_ft=0,
                available_takeoff_distance_ft=0,
                runway_ils_category=ILSCategory.NONE,
                issues=[f"Runway {runway_id} not found in database"],
            )

        # Get aircraft performance
        perf = self.performance_database.get(aircraft_type)
        if not perf:
            return RunwaySuitabilityResult(
                runway=runway_id,
                is_suitable=False,
                length_adequate=False,
                weight_adequate=False,
                ils_compatible=False,
                available_landing_distance_ft=runway_data["length_ft"],
                available_takeoff_distance_ft=runway_data["length_ft"],
                runway_ils_category=runway_data["ils_category"],
                issues=[f"Aircraft type {aircraft_type} not found in database"],
            )

        # Initialize result
        result = RunwaySuitabilityResult(
            runway=runway_id,
            is_suitable=True,
            length_adequate=True,
            weight_adequate=True,
            ils_compatible=True,
            available_landing_distance_ft=runway_data["length_ft"],
            available_takeoff_distance_ft=runway_data["length_ft"],
            runway_ils_category=runway_data["ils_category"],
            issues=[],
        )

        # Check length
        if operation == "landing":
            required_distance = perf.required_landing_distance_ft
            available_distance = runway_data["length_ft"]

            if available_distance < required_distance:
                result.length_adequate = False
                result.is_suitable = False
                result.issues.append(
                    f"Insufficient landing distance: {available_distance}ft available, "
                    f"{required_distance}ft required"
                )
            else:
                result.landing_margin_ft = available_distance - required_distance

        elif operation == "takeoff":
            required_distance = perf.required_takeoff_distance_ft
            available_distance = runway_data["length_ft"]

            if available_distance < required_distance:
                result.length_adequate = False
                result.is_suitable = False
                result.issues.append(
                    f"Insufficient takeoff distance: {available_distance}ft available, "
                    f"{required_distance}ft required"
                )
            else:
                result.takeoff_margin_ft = available_distance - required_distance

        # Check weight limits
        if runway_data["max_weight_lbs"] is not None:
            if current_weight_lbs is not None:
                if current_weight_lbs > runway_data["max_weight_lbs"]:
                    result.weight_adequate = False
                    result.is_suitable = False
                    result.issues.append(
                        f"Aircraft weight {current_weight_lbs}lbs exceeds "
                        f"runway limit {runway_data['max_weight_lbs']}lbs"
                    )
            elif perf.max_landing_weight_lbs > runway_data["max_weight_lbs"]:
                result.weight_adequate = False
                result.is_suitable = False
                result.issues.append(
                    f"Maximum landing weight {perf.max_landing_weight_lbs}lbs exceeds "
                    f"runway limit {runway_data['max_weight_lbs']}lbs"
                )

        # Check ILS category
        required_cat = required_ils if required_ils else perf.required_ils_category

        if required_cat != ILSCategory.NONE:
            runway_cat = runway_data["ils_category"]

            # Check if runway ILS meets requirement
            if not self._ils_meets_requirement(runway_cat, required_cat):
                result.ils_compatible = False
                result.is_suitable = False
                result.issues.append(
                    f"ILS {required_cat.name} required, "
                    f"runway has {runway_cat.name}"
                )

        # Check width requirements
        if perf.min_runway_width_ft is not None:
            if runway_data["width_ft"] < perf.min_runway_width_ft:
                result.is_suitable = False
                result.issues.append(
                    f"Runway width {runway_data['width_ft']}ft less than "
                    f"required {perf.min_runway_width_ft}ft"
                )

        # Check grooved surface requirement
        if perf.requires_grooved_surface and not runway_data["grooved"]:
            result.is_suitable = False
            result.issues.append("Aircraft requires grooved runway surface")

        # Check visual approach aids
        if perf.requires_papi_vasi:
            if not (runway_data["has_papi"] or runway_data["has_vasi"]):
                result.is_suitable = False
                result.issues.append("Aircraft requires PAPI or VASI")

        logger.debug(
            f"Suitability check for {aircraft_type} on {runway_id}: "
            f"{'SUITABLE' if result.is_suitable else 'NOT SUITABLE'}"
        )

        if result.issues:
            for issue in result.issues:
                logger.debug(f"  - {issue}")

        return result

    def _ils_meets_requirement(
        self,
        runway_cat: ILSCategory,
        required_cat: ILSCategory
    ) -> bool:
        """
        Check if runway ILS category meets requirement.

        Args:
            runway_cat: ILS category available on runway
            required_cat: ILS category required by operation

        Returns:
            True if runway meets or exceeds requirement
        """
        # Define capability hierarchy (higher index = more capable)
        hierarchy = [
            ILSCategory.NONE,
            ILSCategory.CAT_I,
            ILSCategory.CAT_II,
            ILSCategory.CAT_III_A,
            ILSCategory.CAT_III_B,
            ILSCategory.CAT_III_C,
        ]

        try:
            runway_level = hierarchy.index(runway_cat)
            required_level = hierarchy.index(required_cat)
            return runway_level >= required_level
        except ValueError:
            return False

    def get_suitable_runways(
        self,
        aircraft_type: str,
        operation: str = "landing",
        current_weight_lbs: Optional[int] = None,
        required_ils: Optional[ILSCategory] = None,
    ) -> list[RunwaySuitabilityResult]:
        """
        Get all suitable runways for an aircraft operation.

        Args:
            aircraft_type: Aircraft type code
            operation: "landing" or "takeoff"
            current_weight_lbs: Current aircraft weight
            required_ils: Required ILS category

        Returns:
            List of suitable runways, sorted by landing/takeoff margin
        """
        results = []

        for runway_id in self.runway_database.keys():
            result = self.check_suitability(
                runway_id,
                aircraft_type,
                operation,
                current_weight_lbs,
                required_ils,
            )

            if result.is_suitable:
                results.append(result)

        # Sort by margin (more margin = better)
        if operation == "landing":
            results.sort(
                key=lambda r: r.landing_margin_ft if r.landing_margin_ft else 0,
                reverse=True
            )
        else:
            results.sort(
                key=lambda r: r.takeoff_margin_ft if r.takeoff_margin_ft else 0,
                reverse=True
            )

        logger.info(
            f"Found {len(results)} suitable runways for {aircraft_type} {operation}"
        )

        return results

    def get_best_runway(
        self,
        aircraft_type: str,
        operation: str = "landing",
        current_weight_lbs: Optional[int] = None,
        required_ils: Optional[ILSCategory] = None,
        wind_favored_runways: Optional[list[str]] = None,
    ) -> Optional[RunwaySuitabilityResult]:
        """
        Get the best runway for an aircraft operation.

        Considers suitability, performance margins, and wind favor.

        Args:
            aircraft_type: Aircraft type code
            operation: "landing" or "takeoff"
            current_weight_lbs: Current aircraft weight
            required_ils: Required ILS category
            wind_favored_runways: List of runways favored by wind (in priority order)

        Returns:
            Best runway or None if no suitable runways
        """
        suitable = self.get_suitable_runways(
            aircraft_type,
            operation,
            current_weight_lbs,
            required_ils,
        )

        if not suitable:
            return None

        # If wind-favored runways specified, prefer those
        if wind_favored_runways:
            for favored in wind_favored_runways:
                for result in suitable:
                    if result.runway == favored:
                        logger.info(
                            f"Best runway for {aircraft_type}: {favored} "
                            f"(wind-favored)"
                        )
                        return result

        # Otherwise return runway with best margin
        best = suitable[0]
        logger.info(
            f"Best runway for {aircraft_type}: {best.runway} "
            f"(best performance margin)"
        )
        return best


def create_runway_suitability_checker() -> RunwaySuitabilityChecker:
    """
    Factory function to create runway suitability checker.

    Returns:
        New RunwaySuitabilityChecker instance
    """
    return RunwaySuitabilityChecker()
