"""Runway exit optimization for fuel efficiency.

Analyzes available runway exits and recommends optimal exit selection
based on aircraft performance, gate location, and fuel considerations.

Key features:
- High-speed vs standard exit identification
- Exit-to-gate taxi distance calculation
- Fuel-optimal exit recommendation
- Low fuel priority handling

Reference: FAA AC 150/5300-13A (Airport Design), FAA 7110.65 3-7-3.
"""

from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from atcsim.ground.taxiway_network import TaxiwayNetwork, TaxiRoute


class ExitType(Enum):
    """Type of runway exit."""

    HIGH_SPEED = auto()  # 30-degree acute angle, 50-60 kt exit speed
    STANDARD = auto()  # 90-degree exit, 10-15 kt exit speed
    OBTUSE = auto()  # 135-degree obtuse angle


class ExitSuitability(Enum):
    """Suitability rating for runway exit."""

    OPTIMAL = auto()  # Best choice for conditions
    SUITABLE = auto()  # Acceptable choice
    MARGINAL = auto()  # Use only if necessary
    UNSUITABLE = auto()  # Should not use


@dataclass
class RunwayExitPoint:
    """A runway exit point with characteristics.

    Represents a point where aircraft can vacate the runway
    onto a taxiway.
    """

    exit_id: str
    runway: str  # Runway designator (e.g., "13L")
    exit_name: str  # Taxiway name (e.g., "K", "M")

    # Location
    distance_from_threshold_ft: float = 0.0
    taxiway_node_id: str = ""

    # Exit characteristics
    exit_type: ExitType = ExitType.STANDARD
    exit_angle_deg: float = 90.0  # Angle from runway centerline

    # Speed requirements
    max_exit_speed_kt: float = 15.0  # For standard exits
    recommended_exit_speed_kt: float = 10.0

    # Aircraft restrictions
    max_wingspan_ft: Optional[float] = None
    max_weight_lbs: Optional[float] = None
    min_rvr_ft: int = 600  # Minimum RVR for exit use

    # Current status
    is_available: bool = True
    closure_reason: Optional[str] = None

    def can_accommodate(
        self,
        wingspan_ft: float,
        weight_lbs: float,
        touchdown_speed_kt: float
    ) -> bool:
        """Check if exit can accommodate aircraft.

        Args:
            wingspan_ft: Aircraft wingspan in feet
            weight_lbs: Aircraft weight in pounds
            touchdown_speed_kt: Touchdown speed

        Returns:
            True if aircraft can use this exit
        """
        if not self.is_available:
            return False

        if self.max_wingspan_ft and wingspan_ft > self.max_wingspan_ft:
            return False

        if self.max_weight_lbs and weight_lbs > self.max_weight_lbs:
            return False

        # Check if aircraft can slow down in time for exit type
        if self.exit_type == ExitType.STANDARD:
            # Standard exits require significant deceleration
            # Rough check: can't make 90-degree exit above 15 kt
            pass  # Deceleration calculation handled elsewhere

        return True


@dataclass
class RunwayExitOption:
    """Evaluated runway exit option with routing.

    Represents a complete exit option including taxi routing
    to the gate and fuel cost analysis.
    """

    exit_point: RunwayExitPoint
    gate_node_id: str

    # Routing
    route_to_gate: Optional["TaxiRoute"] = None
    taxi_distance_ft: float = 0.0

    # Fuel analysis
    estimated_taxi_fuel_lbs: float = 0.0
    runway_rollout_fuel_lbs: float = 0.0  # Fuel from touchdown to exit
    total_fuel_lbs: float = 0.0

    # Suitability
    suitability: ExitSuitability = ExitSuitability.SUITABLE
    suitability_reasons: list[str] = field(default_factory=list)

    # Timing
    estimated_rollout_time_sec: float = 0.0
    estimated_taxi_time_sec: float = 0.0

    @property
    def total_time_sec(self) -> float:
        """Total time from touchdown to gate."""
        return self.estimated_rollout_time_sec + self.estimated_taxi_time_sec


@dataclass
class ExitAnalysisRequest:
    """Request for runway exit analysis."""

    callsign: str
    aircraft_type: str
    runway: str
    gate_node_id: str

    # Aircraft characteristics
    wingspan_ft: float = 0.0
    landing_weight_lbs: float = 0.0
    approach_speed_kt: float = 130.0
    touchdown_speed_kt: float = 120.0

    # Current conditions
    current_rvr_ft: int = 6000
    braking_action: str = "GOOD"  # GOOD, FAIR, POOR, NIL

    # Priority flags
    is_low_fuel: bool = False
    is_emergency: bool = False
    prefer_high_speed_exit: bool = True


@dataclass
class ExitAnalysisResult:
    """Result of runway exit analysis."""

    request: ExitAnalysisRequest
    recommended_exit: Optional[RunwayExitOption] = None
    alternate_exits: list[RunwayExitOption] = field(default_factory=list)
    analysis_notes: list[str] = field(default_factory=list)


# Ground speed during taxi (kt) for fuel calculations
TAXI_SPEED_KT = 15.0

# Fuel consumption rates during taxi (lbs/hr) by aircraft category
# Simplified - actual rates depend on engine type, taxi technique
TAXI_FUEL_RATES: dict[str, float] = {
    # Regional
    "CRJ2": 400,
    "CRJ7": 450,
    "CRJ9": 500,
    "E170": 450,
    "E175": 480,
    "E190": 550,
    "E195": 580,
    # Narrow-body
    "A319": 650,
    "A320": 700,
    "A321": 800,
    "A20N": 650,
    "A21N": 750,
    "B737": 650,
    "B738": 700,
    "B739": 750,
    "B37M": 650,
    "B39M": 700,
    # Wide-body
    "B763": 1200,
    "B764": 1300,
    "B772": 1600,
    "B773": 1800,
    "B77W": 1800,
    "B788": 1400,
    "B789": 1500,
    "B78X": 1600,
    "A332": 1400,
    "A333": 1500,
    "A339": 1400,
    "A350": 1300,
    "A359": 1400,
    "A35K": 1500,
    "A388": 2500,
}

DEFAULT_TAXI_FUEL_RATE = 800.0  # lbs/hr


def get_taxi_fuel_rate(aircraft_type: str) -> float:
    """Get taxi fuel consumption rate for aircraft type.

    Args:
        aircraft_type: ICAO aircraft type code

    Returns:
        Fuel consumption rate in lbs/hr
    """
    return TAXI_FUEL_RATES.get(aircraft_type, DEFAULT_TAXI_FUEL_RATE)


class RunwayExitAnalyzer:
    """Analyzes runway exits and recommends optimal selection.

    Considers:
    - Aircraft performance and braking
    - Gate location and taxi routing
    - Fuel efficiency
    - Current runway/taxiway conditions
    """

    def __init__(self, taxiway_network: Optional["TaxiwayNetwork"] = None):
        """Initialize runway exit analyzer.

        Args:
            taxiway_network: Taxiway network for routing
        """
        self.taxiway_network = taxiway_network

        # Runway exit points indexed by runway
        self._exits: dict[str, list[RunwayExitPoint]] = {}

        # Deceleration assumptions (ft/s^2)
        self._normal_decel = 4.0  # ~0.12g, normal braking
        self._good_braking_decel = 5.0  # ~0.15g
        self._poor_braking_decel = 2.5  # ~0.08g

    def add_exit(self, exit_point: RunwayExitPoint) -> None:
        """Add a runway exit point.

        Args:
            exit_point: Exit point to add
        """
        runway = exit_point.runway
        if runway not in self._exits:
            self._exits[runway] = []
        self._exits[runway].append(exit_point)

        # Sort exits by distance from threshold
        self._exits[runway].sort(key=lambda e: e.distance_from_threshold_ft)

    def get_exits_for_runway(self, runway: str) -> list[RunwayExitPoint]:
        """Get all exit points for a runway.

        Args:
            runway: Runway designator

        Returns:
            List of exit points ordered by distance
        """
        return self._exits.get(runway, []).copy()

    def analyze_exits(self, request: ExitAnalysisRequest) -> ExitAnalysisResult:
        """Analyze runway exits and recommend optimal choice.

        Args:
            request: Analysis request with aircraft and conditions

        Returns:
            Analysis result with recommendations
        """
        result = ExitAnalysisResult(request=request)

        exits = self.get_exits_for_runway(request.runway)
        if not exits:
            result.analysis_notes.append(f"No exits configured for runway {request.runway}")
            return result

        # Get deceleration rate based on braking action
        decel = self._get_deceleration(request.braking_action)

        # Evaluate each exit
        options: list[RunwayExitOption] = []

        for exit_point in exits:
            option = self._evaluate_exit(exit_point, request, decel)
            if option:
                options.append(option)

        if not options:
            result.analysis_notes.append("No suitable exits found")
            return result

        # Sort by suitability and fuel cost
        options.sort(key=lambda o: (
            o.suitability.value,  # Lower is better (OPTIMAL=1)
            o.total_fuel_lbs  # Then by fuel
        ))

        result.recommended_exit = options[0]
        result.alternate_exits = options[1:3]  # Top 2 alternates

        # Add notes
        if request.is_low_fuel:
            result.analysis_notes.append("Low fuel - prioritizing shortest taxi route")
        if request.braking_action != "GOOD":
            result.analysis_notes.append(
                f"Braking action {request.braking_action} - exit selection adjusted"
            )

        return result

    def _evaluate_exit(
        self,
        exit_point: RunwayExitPoint,
        request: ExitAnalysisRequest,
        decel: float
    ) -> Optional[RunwayExitOption]:
        """Evaluate a single exit option.

        Args:
            exit_point: Exit point to evaluate
            request: Analysis request
            decel: Deceleration rate (ft/s^2)

        Returns:
            Exit option if suitable, None otherwise
        """
        # Check basic compatibility
        if not exit_point.can_accommodate(
            request.wingspan_ft,
            request.landing_weight_lbs,
            request.touchdown_speed_kt
        ):
            return None

        # Check RVR
        if request.current_rvr_ft < exit_point.min_rvr_ft:
            return None

        option = RunwayExitOption(
            exit_point=exit_point,
            gate_node_id=request.gate_node_id
        )

        # Calculate if aircraft can make this exit
        can_make_exit, rollout_time = self._can_make_exit(
            exit_point,
            request.touchdown_speed_kt,
            decel
        )

        if not can_make_exit:
            option.suitability = ExitSuitability.UNSUITABLE
            option.suitability_reasons.append("Cannot decelerate in time")
            return option

        option.estimated_rollout_time_sec = rollout_time

        # Calculate route to gate
        if self.taxiway_network and exit_point.taxiway_node_id:
            route = self.taxiway_network.find_route(
                exit_point.taxiway_node_id,
                request.gate_node_id,
                request.wingspan_ft
            )
            if route:
                option.route_to_gate = route
                option.taxi_distance_ft = route.total_distance_ft

                # Estimate taxi time
                taxi_speed_fps = TAXI_SPEED_KT * 1.68781  # kt to ft/s
                option.estimated_taxi_time_sec = route.total_distance_ft / taxi_speed_fps

        # Calculate fuel costs
        fuel_rate = get_taxi_fuel_rate(request.aircraft_type)

        # Rollout fuel (idle thrust during deceleration)
        rollout_hours = option.estimated_rollout_time_sec / 3600
        option.runway_rollout_fuel_lbs = fuel_rate * 0.3 * rollout_hours  # ~30% of taxi rate

        # Taxi fuel
        taxi_hours = option.estimated_taxi_time_sec / 3600
        option.estimated_taxi_fuel_lbs = fuel_rate * taxi_hours

        option.total_fuel_lbs = option.runway_rollout_fuel_lbs + option.estimated_taxi_fuel_lbs

        # Determine suitability
        option.suitability = self._assess_suitability(option, exit_point, request)

        return option

    def _can_make_exit(
        self,
        exit_point: RunwayExitPoint,
        touchdown_speed_kt: float,
        decel: float
    ) -> tuple[bool, float]:
        """Determine if aircraft can make the exit.

        Args:
            exit_point: Exit point
            touchdown_speed_kt: Touchdown speed in knots
            decel: Deceleration rate (ft/s^2)

        Returns:
            Tuple of (can_make_exit, time_to_exit_sec)
        """
        # Convert touchdown speed to ft/s
        v0 = touchdown_speed_kt * 1.68781  # kt to ft/s

        # Target exit speed
        v_exit = exit_point.max_exit_speed_kt * 1.68781

        # Required distance to decelerate: d = (v0^2 - v_exit^2) / (2 * a)
        if v0 <= v_exit:
            required_distance = 0
        else:
            required_distance = (v0**2 - v_exit**2) / (2 * decel)

        available_distance = exit_point.distance_from_threshold_ft

        # Add safety margin (10%)
        can_make = available_distance >= required_distance * 1.1

        # Time to exit: t = (v0 - v_exit) / a
        if can_make:
            time_to_exit = (v0 - v_exit) / decel
        else:
            time_to_exit = 0

        return can_make, time_to_exit

    def _get_deceleration(self, braking_action: str) -> float:
        """Get deceleration rate based on braking action.

        Args:
            braking_action: Reported braking action

        Returns:
            Deceleration rate in ft/s^2
        """
        braking_map = {
            "GOOD": self._good_braking_decel,
            "FAIR": self._normal_decel,
            "MEDIUM": self._normal_decel,
            "POOR": self._poor_braking_decel,
            "NIL": self._poor_braking_decel * 0.5
        }
        return braking_map.get(braking_action.upper(), self._normal_decel)

    def _assess_suitability(
        self,
        option: RunwayExitOption,
        exit_point: RunwayExitPoint,
        request: ExitAnalysisRequest
    ) -> ExitSuitability:
        """Assess overall suitability of exit option.

        Args:
            option: Exit option being evaluated
            exit_point: The exit point
            request: Analysis request

        Returns:
            Suitability rating
        """
        # Start with suitable
        suitability = ExitSuitability.SUITABLE
        reasons = option.suitability_reasons

        # Check for low fuel priority
        if request.is_low_fuel:
            # For low fuel, shortest taxi is optimal
            if option.taxi_distance_ft < 3000:  # Short taxi
                suitability = ExitSuitability.OPTIMAL
                reasons.append("Short taxi route for low fuel")
            elif option.taxi_distance_ft > 8000:  # Long taxi
                suitability = ExitSuitability.MARGINAL
                reasons.append("Long taxi route not ideal for low fuel")

        # High speed exits preferred when available
        if exit_point.exit_type == ExitType.HIGH_SPEED:
            if request.prefer_high_speed_exit:
                if suitability != ExitSuitability.OPTIMAL:
                    suitability = ExitSuitability.OPTIMAL
                    reasons.append("High-speed exit for faster clearing")

        # Emergency gets priority routing
        if request.is_emergency:
            suitability = ExitSuitability.OPTIMAL
            reasons.append("Emergency - priority routing")

        return suitability

    def get_optimal_exit(
        self,
        runway: str,
        gate_node_id: str,
        aircraft_type: str,
        touchdown_speed_kt: float = 120.0,
        is_low_fuel: bool = False
    ) -> Optional[RunwayExitOption]:
        """Convenience method to get optimal exit.

        Args:
            runway: Landing runway
            gate_node_id: Destination gate node
            aircraft_type: ICAO aircraft type
            touchdown_speed_kt: Expected touchdown speed
            is_low_fuel: Whether fuel is critical

        Returns:
            Optimal exit option, or None if none suitable
        """
        request = ExitAnalysisRequest(
            callsign="",  # Not needed for simple query
            aircraft_type=aircraft_type,
            runway=runway,
            gate_node_id=gate_node_id,
            touchdown_speed_kt=touchdown_speed_kt,
            is_low_fuel=is_low_fuel
        )

        result = self.analyze_exits(request)
        return result.recommended_exit


def create_runway_exit_analyzer(
    taxiway_network: Optional["TaxiwayNetwork"] = None
) -> RunwayExitAnalyzer:
    """Create a runway exit analyzer.

    Args:
        taxiway_network: Optional taxiway network for routing

    Returns:
        Configured RunwayExitAnalyzer
    """
    return RunwayExitAnalyzer(taxiway_network)


def create_sample_exits(runway: str) -> list[RunwayExitPoint]:
    """Create sample runway exits for testing.

    Args:
        runway: Runway designator

    Returns:
        List of sample exit points
    """
    exits = [
        RunwayExitPoint(
            exit_id=f"{runway}_A",
            runway=runway,
            exit_name="A",
            distance_from_threshold_ft=4000,
            exit_type=ExitType.HIGH_SPEED,
            exit_angle_deg=30,
            max_exit_speed_kt=50
        ),
        RunwayExitPoint(
            exit_id=f"{runway}_B",
            runway=runway,
            exit_name="B",
            distance_from_threshold_ft=5500,
            exit_type=ExitType.HIGH_SPEED,
            exit_angle_deg=30,
            max_exit_speed_kt=50
        ),
        RunwayExitPoint(
            exit_id=f"{runway}_K",
            runway=runway,
            exit_name="K",
            distance_from_threshold_ft=7000,
            exit_type=ExitType.STANDARD,
            exit_angle_deg=90,
            max_exit_speed_kt=15
        ),
        RunwayExitPoint(
            exit_id=f"{runway}_M",
            runway=runway,
            exit_name="M",
            distance_from_threshold_ft=8500,
            exit_type=ExitType.STANDARD,
            exit_angle_deg=90,
            max_exit_speed_kt=15
        ),
    ]
    return exits
