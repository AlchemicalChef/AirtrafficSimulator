"""Intersection departure operations.

Manages intersection departures per FAA 7110.65 3-7-1, ensuring
safe operations when aircraft depart from points other than the
runway threshold.

References:
- FAA 7110.65 3-7-1: Intersection Departures
- AIM 4-3-11: Intersection Takeoffs
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from enum import Enum, auto
from typing import Optional


logger = logging.getLogger(__name__)


class AircraftWakeCategory(Enum):
    """
    Aircraft wake turbulence categories.

    Per FAA 7110.65 Table 5-5-1.
    """

    SUPER = auto()  # A380
    HEAVY = auto()  # > 255,000 lbs
    B757 = auto()  # B757 (special category)
    LARGE = auto()  # 41,000 - 255,000 lbs
    SMALL = auto()  # < 41,000 lbs


@dataclass
class IntersectionPoint:
    """
    Runway intersection departure point.

    Defines a point on the runway where aircraft can begin their takeoff roll,
    with reduced runway length available.

    Per FAA 7110.65 3-7-1, pilots must be informed of the distance available
    if it is less than the published runway length.
    """

    intersection_id: str  # e.g., "A", "B", "ALPHA", "BRAVO"
    runway: str  # e.g., "27L"

    # Distance from runway threshold (feet)
    distance_from_threshold_ft: int

    # Taxiway that connects to this intersection
    taxiway: str

    # Maximum aircraft category that can use this intersection
    max_aircraft_category: Optional[AircraftWakeCategory] = None

    # Whether this intersection is available for night operations
    night_ops_approved: bool = True

    # Any restrictions or notes
    restrictions: list[str] = None

    def __post_init__(self):
        """Initialize restrictions list."""
        if self.restrictions is None:
            self.restrictions = []


@dataclass
class IntersectionDepartureEvaluation:
    """
    Result of intersection departure evaluation.

    Indicates whether an intersection departure is safe for a specific
    aircraft based on runway length available and aircraft performance.
    """

    intersection: IntersectionPoint
    available_distance_ft: int
    required_distance_ft: int
    is_adequate: bool

    # Safety margin
    margin_ft: Optional[int] = None

    # Issues or restrictions
    issues: list[str] = None

    def __post_init__(self):
        """Initialize issues list and calculate margin."""
        if self.issues is None:
            self.issues = []

        if self.is_adequate:
            self.margin_ft = self.available_distance_ft - self.required_distance_ft


class IntersectionDepartureManager:
    """
    Manages intersection departure operations.

    Validates intersection departure safety per FAA 7110.65 3-7-1,
    ensuring aircraft have adequate runway length and informing
    pilots of available distance.

    Per FAA 7110.65 3-7-1:
    - Inform pilot of runway length available from intersection
    - Pilot must specifically request or accept intersection departure
    - If runway length is < published, state the distance available
    - Do not authorize intersection departure in low visibility unless
      intersection position can be determined

    References:
    - FAA 7110.65 3-7-1: Intersection Departures
    - AIM 4-3-11: Intersection Takeoffs
    """

    def __init__(self, airport: str):
        """
        Initialize intersection departure manager.

        Args:
            airport: Airport identifier
        """
        self.airport = airport

        # Intersection database (runway -> list of intersections)
        self.intersections: dict[str, list[IntersectionPoint]] = {}

        # Aircraft performance database (aircraft_type -> required_takeoff_distance_ft)
        self.performance_database: dict[str, int] = {}

        # Full runway lengths (runway -> length_ft)
        self.runway_lengths: dict[str, int] = {}

        logger.info(f"IntersectionDepartureManager initialized for {airport}")

    def register_intersection(self, intersection: IntersectionPoint) -> None:
        """
        Register an intersection departure point.

        Args:
            intersection: Intersection point to register
        """
        if intersection.runway not in self.intersections:
            self.intersections[intersection.runway] = []

        self.intersections[intersection.runway].append(intersection)

        logger.debug(
            f"Registered intersection {intersection.intersection_id} on "
            f"runway {intersection.runway} at {intersection.distance_from_threshold_ft}ft"
        )

    def register_runway_length(self, runway: str, length_ft: int) -> None:
        """
        Register full runway length.

        Args:
            runway: Runway identifier
            length_ft: Full runway length in feet
        """
        self.runway_lengths[runway] = length_ft
        logger.debug(f"Registered runway {runway} length: {length_ft}ft")

    def register_aircraft_performance(
        self,
        aircraft_type: str,
        required_takeoff_distance_ft: int
    ) -> None:
        """
        Register aircraft takeoff performance.

        Args:
            aircraft_type: Aircraft type code
            required_takeoff_distance_ft: Required takeoff distance
        """
        self.performance_database[aircraft_type] = required_takeoff_distance_ft

        logger.debug(
            f"Registered performance for {aircraft_type}: "
            f"takeoff {required_takeoff_distance_ft}ft"
        )

    def get_available_distance(
        self,
        runway: str,
        intersection_id: str
    ) -> Optional[int]:
        """
        Calculate available runway distance from an intersection.

        Per FAA 7110.65 3-7-1, this is the distance from the intersection
        to the end of the runway.

        Args:
            runway: Runway identifier
            intersection_id: Intersection identifier

        Returns:
            Available distance in feet, or None if not found
        """
        # Get full runway length
        full_length = self.runway_lengths.get(runway)
        if full_length is None:
            logger.warning(f"Runway {runway} length not registered")
            return None

        # Find intersection
        intersection = self.get_intersection(runway, intersection_id)
        if intersection is None:
            return None

        # Calculate available distance
        available = full_length - intersection.distance_from_threshold_ft

        logger.debug(
            f"Available distance from {intersection_id}/{runway}: {available}ft "
            f"({full_length}ft - {intersection.distance_from_threshold_ft}ft)"
        )

        return available

    def get_intersection(
        self,
        runway: str,
        intersection_id: str
    ) -> Optional[IntersectionPoint]:
        """
        Get intersection by ID and runway.

        Args:
            runway: Runway identifier
            intersection_id: Intersection identifier

        Returns:
            IntersectionPoint or None if not found
        """
        intersections = self.intersections.get(runway, [])
        for intersection in intersections:
            if intersection.intersection_id == intersection_id:
                return intersection

        logger.warning(
            f"Intersection {intersection_id} not found on runway {runway}"
        )
        return None

    def evaluate_intersection_departure(
        self,
        runway: str,
        intersection_id: str,
        aircraft_type: str,
        wake_category: Optional[AircraftWakeCategory] = None,
        is_night: bool = False,
        visibility_sm: Optional[float] = None,
    ) -> Optional[IntersectionDepartureEvaluation]:
        """
        Evaluate if intersection departure is safe for aircraft.

        Per FAA 7110.65 3-7-1, validates that:
        1. Aircraft has adequate runway length
        2. Intersection is approved for aircraft category
        3. Intersection is usable in current conditions

        Args:
            runway: Runway identifier
            intersection_id: Intersection identifier
            aircraft_type: Aircraft type code
            wake_category: Aircraft wake category
            is_night: Whether operation is at night
            visibility_sm: Current visibility in statute miles

        Returns:
            IntersectionDepartureEvaluation or None if invalid
        """
        # Get intersection
        intersection = self.get_intersection(runway, intersection_id)
        if intersection is None:
            return None

        # Get available distance
        available_distance = self.get_available_distance(runway, intersection_id)
        if available_distance is None:
            return None

        # Get required distance
        required_distance = self.performance_database.get(aircraft_type)
        if required_distance is None:
            logger.warning(
                f"Performance data not found for {aircraft_type}"
            )
            return IntersectionDepartureEvaluation(
                intersection=intersection,
                available_distance_ft=available_distance,
                required_distance_ft=0,
                is_adequate=False,
                issues=[f"Performance data not available for {aircraft_type}"],
            )

        # Initialize evaluation
        evaluation = IntersectionDepartureEvaluation(
            intersection=intersection,
            available_distance_ft=available_distance,
            required_distance_ft=required_distance,
            is_adequate=True,
            issues=[],
        )

        # Check runway length
        if available_distance < required_distance:
            evaluation.is_adequate = False
            evaluation.issues.append(
                f"Insufficient runway: {available_distance}ft available, "
                f"{required_distance}ft required"
            )

        # Check aircraft category restrictions
        if intersection.max_aircraft_category is not None and wake_category is not None:
            # Define category hierarchy (higher index = larger/heavier)
            hierarchy = [
                AircraftWakeCategory.SMALL,
                AircraftWakeCategory.LARGE,
                AircraftWakeCategory.B757,
                AircraftWakeCategory.HEAVY,
                AircraftWakeCategory.SUPER,
            ]

            try:
                max_level = hierarchy.index(intersection.max_aircraft_category)
                aircraft_level = hierarchy.index(wake_category)

                if aircraft_level > max_level:
                    evaluation.is_adequate = False
                    evaluation.issues.append(
                        f"Aircraft category {wake_category.name} exceeds "
                        f"intersection limit {intersection.max_aircraft_category.name}"
                    )
            except ValueError:
                pass

        # Check night operations
        if is_night and not intersection.night_ops_approved:
            evaluation.is_adequate = False
            evaluation.issues.append(
                f"Intersection {intersection_id} not approved for night operations"
            )

        # Check low visibility restrictions per 7110.65 3-7-1
        if visibility_sm is not None and visibility_sm < 1.0:
            evaluation.is_adequate = False
            evaluation.issues.append(
                "Intersection departures not authorized in low visibility "
                "unless intersection position can be determined"
            )

        # Add any specific restrictions
        for restriction in intersection.restrictions:
            evaluation.issues.append(restriction)

        logger.info(
            f"Intersection departure evaluation for {aircraft_type} at "
            f"{intersection_id}/{runway}: "
            f"{'ADEQUATE' if evaluation.is_adequate else 'NOT ADEQUATE'}"
        )

        if evaluation.issues:
            for issue in evaluation.issues:
                logger.debug(f"  - {issue}")

        return evaluation

    def get_clearance_phraseology(
        self,
        callsign: str,
        runway: str,
        intersection_id: str,
        available_distance_ft: int,
    ) -> str:
        """
        Generate intersection departure clearance phraseology.

        Per FAA 7110.65 3-7-1, must inform pilot of available distance.

        Args:
            callsign: Aircraft callsign
            runway: Runway identifier
            intersection_id: Intersection identifier
            available_distance_ft: Available runway distance

        Returns:
            Clearance phraseology
        """
        # Per 7110.65 3-7-1: "STATE THE DISTANCE AVAILABLE IF THE REMAINING
        # RUNWAY LENGTH IS LESS THAN THE PUBLISHED RUNWAY LENGTH."

        full_length = self.runway_lengths.get(runway, 0)

        if available_distance_ft < full_length:
            return (
                f"{callsign}, Runway {runway} at {intersection_id}, "
                f"{available_distance_ft} feet available, cleared for takeoff"
            )
        else:
            return (
                f"{callsign}, Runway {runway} at {intersection_id}, "
                f"cleared for takeoff"
            )

    def get_intersections_for_runway(
        self,
        runway: str
    ) -> list[IntersectionPoint]:
        """
        Get all intersections for a runway.

        Args:
            runway: Runway identifier

        Returns:
            List of intersection points
        """
        return self.intersections.get(runway, [])

    def get_suitable_intersections(
        self,
        runway: str,
        aircraft_type: str,
        wake_category: Optional[AircraftWakeCategory] = None,
        is_night: bool = False,
        visibility_sm: Optional[float] = None,
    ) -> list[IntersectionDepartureEvaluation]:
        """
        Get all suitable intersections for an aircraft.

        Args:
            runway: Runway identifier
            aircraft_type: Aircraft type code
            wake_category: Aircraft wake category
            is_night: Whether operation is at night
            visibility_sm: Current visibility

        Returns:
            List of suitable intersection evaluations, sorted by available distance
        """
        intersections = self.get_intersections_for_runway(runway)
        evaluations = []

        for intersection in intersections:
            eval_result = self.evaluate_intersection_departure(
                runway,
                intersection.intersection_id,
                aircraft_type,
                wake_category,
                is_night,
                visibility_sm,
            )

            if eval_result and eval_result.is_adequate:
                evaluations.append(eval_result)

        # Sort by available distance (more distance = better)
        evaluations.sort(
            key=lambda e: e.available_distance_ft,
            reverse=True
        )

        logger.info(
            f"Found {len(evaluations)} suitable intersections for {aircraft_type} "
            f"on runway {runway}"
        )

        return evaluations

    def can_accept_intersection_departure(
        self,
        runway: str,
        intersection_id: str,
        aircraft_type: str,
    ) -> tuple[bool, str]:
        """
        Quick check if intersection departure can be accepted.

        Args:
            runway: Runway identifier
            intersection_id: Intersection identifier
            aircraft_type: Aircraft type code

        Returns:
            Tuple of (can_accept, reason)
        """
        evaluation = self.evaluate_intersection_departure(
            runway,
            intersection_id,
            aircraft_type,
        )

        if evaluation is None:
            return False, "Intersection not found"

        if evaluation.is_adequate:
            return True, f"{evaluation.available_distance_ft}ft available"
        else:
            return False, "; ".join(evaluation.issues)


def create_intersection_departure_manager(airport: str) -> IntersectionDepartureManager:
    """
    Factory function to create intersection departure manager.

    Args:
        airport: Airport identifier

    Returns:
        New IntersectionDepartureManager instance
    """
    return IntersectionDepartureManager(airport)
