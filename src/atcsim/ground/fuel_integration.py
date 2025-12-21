"""Fuel-aware ground operations coordinator.

Orchestrates fuel-aware ground operations by integrating:
- Ground fuel impact calculator
- Taxiway routing optimization
- Runway exit selection
- GDP/EDCT delay fuel impact
- De-icing and pushback fuel tracking

Reference: FAA 7110.65 Chapter 3, AIM 5-5-15 (Fuel State Awareness).
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum, auto
from typing import Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from atcsim.ground.taxiway_network import TaxiwayNetwork, TaxiRoute
    from atcsim.ground.runway_exit import RunwayExitAnalyzer, RunwayExitOption
    from atcsim.ground.deicing import DeicingManager
    from atcsim.ground.pushback import PushbackManager
    from atcsim.atc.tfm import TFMManager


class FuelAlertLevel(Enum):
    """Fuel alert level for ground operations."""

    NORMAL = auto()  # Normal fuel state
    ADVISORY = auto()  # Monitor fuel burn
    CAUTION = auto()  # Expedite if possible
    MINIMUM_FUEL = auto()  # Minimum fuel declared
    EMERGENCY = auto()  # Fuel emergency


@dataclass
class GroundFuelBurnEstimate:
    """Comprehensive fuel burn estimate for ground operations.

    Consolidates all ground fuel consumption components.
    """

    callsign: str
    aircraft_type: str

    # Departure fuel components
    pushback_fuel_lbs: float = 0.0
    engine_start_fuel_lbs: float = 0.0
    taxi_out_fuel_lbs: float = 0.0
    hold_short_fuel_lbs: float = 0.0
    deice_queue_fuel_lbs: float = 0.0
    deice_treatment_fuel_lbs: float = 0.0
    edct_delay_fuel_lbs: float = 0.0
    runway_queue_fuel_lbs: float = 0.0

    # Arrival fuel components
    runway_rollout_fuel_lbs: float = 0.0
    taxi_in_fuel_lbs: float = 0.0

    # Timing estimates (minutes)
    estimated_pushback_time_min: float = 0.0
    estimated_taxi_out_time_min: float = 0.0
    estimated_taxi_in_time_min: float = 0.0
    estimated_delay_time_min: float = 0.0

    @property
    def total_departure_fuel_lbs(self) -> float:
        """Total fuel for departure ground operations."""
        return (
            self.pushback_fuel_lbs +
            self.engine_start_fuel_lbs +
            self.taxi_out_fuel_lbs +
            self.hold_short_fuel_lbs +
            self.deice_queue_fuel_lbs +
            self.deice_treatment_fuel_lbs +
            self.edct_delay_fuel_lbs +
            self.runway_queue_fuel_lbs
        )

    @property
    def total_arrival_fuel_lbs(self) -> float:
        """Total fuel for arrival ground operations."""
        return self.runway_rollout_fuel_lbs + self.taxi_in_fuel_lbs

    @property
    def total_ground_fuel_lbs(self) -> float:
        """Total ground operations fuel."""
        return self.total_departure_fuel_lbs + self.total_arrival_fuel_lbs


@dataclass
class FuelPriorityStatus:
    """Fuel priority status for ground movement sequencing."""

    callsign: str
    current_fuel_lbs: float
    trip_fuel_lbs: float  # Required fuel for flight
    reserve_fuel_lbs: float  # Required reserve
    contingency_fuel_lbs: float = 0.0

    # Calculated values
    available_ground_fuel_lbs: float = 0.0  # Fuel available for ground ops
    alert_level: FuelAlertLevel = FuelAlertLevel.NORMAL

    # Priority flags
    requires_expedited_taxi: bool = False
    requires_direct_routing: bool = False
    skip_deice_queue: bool = False

    # Priority score (lower = higher priority)
    priority_score: float = 100.0

    def calculate_available_ground_fuel(self) -> float:
        """Calculate fuel available for ground operations.

        Returns:
            Available fuel in lbs
        """
        required = self.trip_fuel_lbs + self.reserve_fuel_lbs + self.contingency_fuel_lbs
        self.available_ground_fuel_lbs = max(0, self.current_fuel_lbs - required)
        return self.available_ground_fuel_lbs


@dataclass
class DepartureFuelPlan:
    """Complete fuel plan for departure ground operations."""

    callsign: str
    aircraft_type: str
    gate: str
    runway: str

    # Route and timing
    taxi_route: Optional["TaxiRoute"] = None
    needs_deicing: bool = False
    has_edct: bool = False
    edct_time: Optional[datetime] = None

    # Fuel estimates
    fuel_estimate: Optional[GroundFuelBurnEstimate] = None
    fuel_priority: Optional[FuelPriorityStatus] = None

    # Recommendations
    recommended_hold_location: str = "gate"  # gate, penalty_box, runway_queue
    use_progressive_taxi: bool = False
    expedite_taxi: bool = False

    # Alerts
    fuel_alert_level: FuelAlertLevel = FuelAlertLevel.NORMAL
    alert_messages: list[str] = field(default_factory=list)


@dataclass
class ArrivalFuelPlan:
    """Complete fuel plan for arrival ground operations."""

    callsign: str
    aircraft_type: str
    runway: str
    gate: str

    # Exit and routing
    recommended_exit: Optional["RunwayExitOption"] = None
    alternate_exits: list["RunwayExitOption"] = field(default_factory=list)

    # Fuel estimates
    fuel_estimate: Optional[GroundFuelBurnEstimate] = None
    fuel_priority: Optional[FuelPriorityStatus] = None

    # Flags
    is_low_fuel: bool = False
    requires_priority_gate: bool = False


# Fuel consumption rates (lbs/hr) by aircraft category
GROUND_FUEL_RATES: dict[str, dict[str, float]] = {
    # Regional jets
    "CRJ2": {"taxi": 400, "idle": 300, "start": 50},
    "CRJ7": {"taxi": 450, "idle": 340, "start": 55},
    "CRJ9": {"taxi": 500, "idle": 380, "start": 60},
    "E170": {"taxi": 450, "idle": 340, "start": 55},
    "E175": {"taxi": 480, "idle": 360, "start": 58},
    "E190": {"taxi": 550, "idle": 420, "start": 65},
    "E195": {"taxi": 580, "idle": 440, "start": 68},

    # Narrow-body
    "A319": {"taxi": 650, "idle": 500, "start": 80},
    "A320": {"taxi": 700, "idle": 530, "start": 85},
    "A321": {"taxi": 800, "idle": 610, "start": 95},
    "A20N": {"taxi": 650, "idle": 490, "start": 80},
    "A21N": {"taxi": 750, "idle": 570, "start": 90},
    "B737": {"taxi": 650, "idle": 500, "start": 80},
    "B738": {"taxi": 700, "idle": 530, "start": 85},
    "B739": {"taxi": 750, "idle": 570, "start": 90},
    "B37M": {"taxi": 650, "idle": 490, "start": 80},
    "B39M": {"taxi": 700, "idle": 530, "start": 85},

    # Wide-body
    "B763": {"taxi": 1200, "idle": 900, "start": 150},
    "B764": {"taxi": 1300, "idle": 980, "start": 160},
    "B772": {"taxi": 1600, "idle": 1200, "start": 200},
    "B773": {"taxi": 1800, "idle": 1350, "start": 220},
    "B77W": {"taxi": 1800, "idle": 1350, "start": 220},
    "B788": {"taxi": 1400, "idle": 1050, "start": 170},
    "B789": {"taxi": 1500, "idle": 1130, "start": 180},
    "B78X": {"taxi": 1600, "idle": 1200, "start": 190},
    "A332": {"taxi": 1400, "idle": 1050, "start": 170},
    "A333": {"taxi": 1500, "idle": 1130, "start": 180},
    "A339": {"taxi": 1400, "idle": 1050, "start": 170},
    "A350": {"taxi": 1300, "idle": 980, "start": 160},
    "A359": {"taxi": 1400, "idle": 1050, "start": 170},
    "A35K": {"taxi": 1500, "idle": 1130, "start": 180},
    "A388": {"taxi": 2500, "idle": 1900, "start": 300},
}

# Default rates for unknown aircraft
DEFAULT_FUEL_RATES = {"taxi": 800, "idle": 600, "start": 100}


def get_fuel_rates(aircraft_type: str) -> dict[str, float]:
    """Get fuel consumption rates for aircraft type.

    Args:
        aircraft_type: ICAO aircraft type code

    Returns:
        Dict with taxi, idle, and start fuel rates (lbs/hr)
    """
    return GROUND_FUEL_RATES.get(aircraft_type, DEFAULT_FUEL_RATES)


class GroundFuelImpactCalculator:
    """Calculates fuel impact for all ground operations.

    Provides accurate fuel consumption estimates for:
    - Taxi operations (out and in)
    - Hold short waiting
    - De-icing queue and treatment
    - Pushback and engine start
    - EDCT/GDP delays
    """

    def __init__(self):
        """Initialize fuel impact calculator."""
        self._taxi_speed_kt = 15.0  # Average taxi speed
        self._progressive_speed_kt = 10.0  # Speed during progressive taxi

    def calculate_taxi_fuel(
        self,
        aircraft_type: str,
        distance_ft: float,
        progressive: bool = False
    ) -> float:
        """Calculate fuel for taxi distance.

        Args:
            aircraft_type: ICAO aircraft type
            distance_ft: Taxi distance in feet
            progressive: Whether using progressive taxi (slower)

        Returns:
            Estimated fuel burn in lbs
        """
        rates = get_fuel_rates(aircraft_type)
        taxi_rate = rates["taxi"]

        # Calculate time
        speed_kt = self._progressive_speed_kt if progressive else self._taxi_speed_kt
        speed_fps = speed_kt * 1.68781  # kt to ft/s
        time_sec = distance_ft / speed_fps
        time_hours = time_sec / 3600

        return taxi_rate * time_hours

    def calculate_hold_fuel(
        self,
        aircraft_type: str,
        duration_min: float
    ) -> float:
        """Calculate fuel for hold/wait duration.

        Args:
            aircraft_type: ICAO aircraft type
            duration_min: Hold duration in minutes

        Returns:
            Estimated fuel burn in lbs
        """
        rates = get_fuel_rates(aircraft_type)
        idle_rate = rates["idle"]

        time_hours = duration_min / 60
        return idle_rate * time_hours

    def calculate_deice_fuel(
        self,
        aircraft_type: str,
        queue_time_min: float,
        treatment_time_min: float
    ) -> tuple[float, float]:
        """Calculate fuel for de-icing operation.

        Args:
            aircraft_type: ICAO aircraft type
            queue_time_min: Time waiting in queue
            treatment_time_min: Time during treatment

        Returns:
            Tuple of (queue_fuel_lbs, treatment_fuel_lbs)
        """
        rates = get_fuel_rates(aircraft_type)
        idle_rate = rates["idle"]

        queue_hours = queue_time_min / 60
        treatment_hours = treatment_time_min / 60

        queue_fuel = idle_rate * queue_hours
        treatment_fuel = idle_rate * treatment_hours

        return queue_fuel, treatment_fuel

    def calculate_pushback_fuel(
        self,
        aircraft_type: str,
        pushback_duration_min: float
    ) -> tuple[float, float]:
        """Calculate fuel for pushback operation.

        Args:
            aircraft_type: ICAO aircraft type
            pushback_duration_min: Pushback duration

        Returns:
            Tuple of (idle_fuel_lbs, engine_start_fuel_lbs)
        """
        rates = get_fuel_rates(aircraft_type)
        idle_rate = rates["idle"]
        start_fuel = rates["start"]

        time_hours = pushback_duration_min / 60
        idle_fuel = idle_rate * time_hours

        # Engine start fuel is per-start (typically start 1-2 engines)
        engine_start_fuel = start_fuel * 2  # Assume 2-engine start

        return idle_fuel, engine_start_fuel

    def calculate_edct_delay_fuel(
        self,
        aircraft_type: str,
        delay_min: float,
        hold_at_gate: bool = True
    ) -> float:
        """Calculate fuel for EDCT delay.

        Args:
            aircraft_type: ICAO aircraft type
            delay_min: EDCT delay duration
            hold_at_gate: Whether holding at gate vs penalty box

        Returns:
            Estimated fuel burn in lbs
        """
        rates = get_fuel_rates(aircraft_type)

        if hold_at_gate:
            # APU or ground power - minimal fuel use
            # Assume ~5% of idle rate for APU
            rate = rates["idle"] * 0.05
        else:
            # Engines running in penalty box
            rate = rates["idle"]

        time_hours = delay_min / 60
        return rate * time_hours

    def estimate_departure_fuel(
        self,
        callsign: str,
        aircraft_type: str,
        taxi_distance_ft: float,
        pushback_duration_min: float = 5.0,
        deice_queue_min: float = 0.0,
        deice_treatment_min: float = 0.0,
        edct_delay_min: float = 0.0,
        runway_queue_min: float = 3.0,
        hold_at_gate: bool = True
    ) -> GroundFuelBurnEstimate:
        """Estimate total departure ground fuel.

        Args:
            callsign: Aircraft callsign
            aircraft_type: ICAO aircraft type
            taxi_distance_ft: Taxi distance to runway
            pushback_duration_min: Expected pushback duration
            deice_queue_min: Expected de-icing queue time
            deice_treatment_min: Expected de-icing treatment time
            edct_delay_min: EDCT delay (if any)
            runway_queue_min: Expected runway queue time
            hold_at_gate: Whether EDCT hold is at gate

        Returns:
            Comprehensive fuel estimate
        """
        estimate = GroundFuelBurnEstimate(
            callsign=callsign,
            aircraft_type=aircraft_type
        )

        # Pushback and engine start
        pushback_fuel, start_fuel = self.calculate_pushback_fuel(
            aircraft_type, pushback_duration_min
        )
        estimate.pushback_fuel_lbs = pushback_fuel
        estimate.engine_start_fuel_lbs = start_fuel
        estimate.estimated_pushback_time_min = pushback_duration_min

        # Taxi out
        estimate.taxi_out_fuel_lbs = self.calculate_taxi_fuel(
            aircraft_type, taxi_distance_ft
        )
        taxi_speed_fps = self._taxi_speed_kt * 1.68781
        estimate.estimated_taxi_out_time_min = (taxi_distance_ft / taxi_speed_fps) / 60

        # De-icing
        if deice_queue_min > 0 or deice_treatment_min > 0:
            queue_fuel, treatment_fuel = self.calculate_deice_fuel(
                aircraft_type, deice_queue_min, deice_treatment_min
            )
            estimate.deice_queue_fuel_lbs = queue_fuel
            estimate.deice_treatment_fuel_lbs = treatment_fuel

        # EDCT delay
        if edct_delay_min > 0:
            estimate.edct_delay_fuel_lbs = self.calculate_edct_delay_fuel(
                aircraft_type, edct_delay_min, hold_at_gate
            )
            estimate.estimated_delay_time_min = edct_delay_min

        # Runway queue
        if runway_queue_min > 0:
            estimate.runway_queue_fuel_lbs = self.calculate_hold_fuel(
                aircraft_type, runway_queue_min
            )

        return estimate

    def estimate_arrival_fuel(
        self,
        callsign: str,
        aircraft_type: str,
        rollout_time_sec: float,
        taxi_distance_ft: float
    ) -> GroundFuelBurnEstimate:
        """Estimate total arrival ground fuel.

        Args:
            callsign: Aircraft callsign
            aircraft_type: ICAO aircraft type
            rollout_time_sec: Time from touchdown to exit
            taxi_distance_ft: Taxi distance to gate

        Returns:
            Fuel estimate for arrival
        """
        estimate = GroundFuelBurnEstimate(
            callsign=callsign,
            aircraft_type=aircraft_type
        )

        rates = get_fuel_rates(aircraft_type)

        # Rollout at reduced thrust
        rollout_hours = rollout_time_sec / 3600
        estimate.runway_rollout_fuel_lbs = rates["idle"] * 0.3 * rollout_hours

        # Taxi in
        estimate.taxi_in_fuel_lbs = self.calculate_taxi_fuel(
            aircraft_type, taxi_distance_ft
        )
        taxi_speed_fps = self._taxi_speed_kt * 1.68781
        estimate.estimated_taxi_in_time_min = (taxi_distance_ft / taxi_speed_fps) / 60

        return estimate

    def get_fuel_priority(
        self,
        callsign: str,
        current_fuel_lbs: float,
        trip_fuel_lbs: float,
        reserve_fuel_lbs: float,
        estimated_ground_fuel_lbs: float = 0.0
    ) -> FuelPriorityStatus:
        """Determine fuel priority status.

        Args:
            callsign: Aircraft callsign
            current_fuel_lbs: Current fuel on board
            trip_fuel_lbs: Required fuel for flight
            reserve_fuel_lbs: Required reserve fuel
            estimated_ground_fuel_lbs: Estimated ground ops fuel

        Returns:
            Fuel priority status with recommendations
        """
        status = FuelPriorityStatus(
            callsign=callsign,
            current_fuel_lbs=current_fuel_lbs,
            trip_fuel_lbs=trip_fuel_lbs,
            reserve_fuel_lbs=reserve_fuel_lbs
        )

        status.calculate_available_ground_fuel()

        # Determine alert level based on available fuel vs estimated needs
        fuel_margin = status.available_ground_fuel_lbs - estimated_ground_fuel_lbs

        if fuel_margin < 0:
            # Will eat into required fuel
            status.alert_level = FuelAlertLevel.EMERGENCY
            status.priority_score = 0
            status.requires_expedited_taxi = True
            status.requires_direct_routing = True
            status.skip_deice_queue = True

        elif fuel_margin < estimated_ground_fuel_lbs * 0.2:
            # Less than 20% margin
            status.alert_level = FuelAlertLevel.MINIMUM_FUEL
            status.priority_score = 20
            status.requires_expedited_taxi = True
            status.requires_direct_routing = True

        elif fuel_margin < estimated_ground_fuel_lbs * 0.5:
            # Less than 50% margin
            status.alert_level = FuelAlertLevel.CAUTION
            status.priority_score = 40
            status.requires_expedited_taxi = True

        elif fuel_margin < estimated_ground_fuel_lbs:
            # Margin less than estimate
            status.alert_level = FuelAlertLevel.ADVISORY
            status.priority_score = 70

        else:
            status.alert_level = FuelAlertLevel.NORMAL
            status.priority_score = 100

        return status


class FuelAwareGroundCoordinator:
    """Orchestrates fuel-aware ground operations.

    Integrates multiple ground systems to provide:
    - Fuel-optimized taxi routing
    - Priority-aware sequencing
    - Delay fuel impact assessment
    - Arrival exit optimization
    """

    def __init__(
        self,
        taxiway_network: Optional["TaxiwayNetwork"] = None,
        exit_analyzer: Optional["RunwayExitAnalyzer"] = None,
        deicing_manager: Optional["DeicingManager"] = None,
        pushback_manager: Optional["PushbackManager"] = None,
        tfm_manager: Optional["TFMManager"] = None
    ):
        """Initialize fuel-aware ground coordinator.

        Args:
            taxiway_network: Taxiway network for routing
            exit_analyzer: Runway exit analyzer
            deicing_manager: De-icing operations manager
            pushback_manager: Pushback operations manager
            tfm_manager: Traffic flow management
        """
        self.taxiway_network = taxiway_network
        self.exit_analyzer = exit_analyzer
        self.deicing_manager = deicing_manager
        self.pushback_manager = pushback_manager
        self.tfm_manager = tfm_manager

        self.fuel_calculator = GroundFuelImpactCalculator()

        # Track active fuel priorities
        self._fuel_priorities: dict[str, FuelPriorityStatus] = {}

    def plan_departure(
        self,
        callsign: str,
        aircraft_type: str,
        gate_node_id: str,
        runway_node_id: str,
        current_fuel_lbs: float,
        trip_fuel_lbs: float,
        reserve_fuel_lbs: float,
        wingspan_ft: float = 0.0,
        needs_deicing: bool = False,
        edct_time: Optional[datetime] = None,
        current_time: Optional[datetime] = None
    ) -> DepartureFuelPlan:
        """Create comprehensive departure fuel plan.

        Args:
            callsign: Aircraft callsign
            aircraft_type: ICAO aircraft type
            gate_node_id: Starting gate node
            runway_node_id: Departure runway entry node
            current_fuel_lbs: Current fuel on board
            trip_fuel_lbs: Required trip fuel
            reserve_fuel_lbs: Required reserve fuel
            wingspan_ft: Aircraft wingspan for routing
            needs_deicing: Whether de-icing is required
            edct_time: EDCT if assigned
            current_time: Current simulation time

        Returns:
            Complete departure fuel plan
        """
        plan = DepartureFuelPlan(
            callsign=callsign,
            aircraft_type=aircraft_type,
            gate=gate_node_id,
            runway=runway_node_id,
            needs_deicing=needs_deicing,
            has_edct=edct_time is not None,
            edct_time=edct_time
        )

        # Get taxi route
        taxi_distance = 5000.0  # Default estimate
        if self.taxiway_network:
            route = self.taxiway_network.find_route(
                gate_node_id,
                runway_node_id,
                wingspan_ft
            )
            if route:
                plan.taxi_route = route
                taxi_distance = route.total_distance_ft

        # Calculate pushback duration
        pushback_min = 5.0  # Default
        if self.pushback_manager:
            from atcsim.ground.pushback import get_pushback_duration
            pushback_min = get_pushback_duration(aircraft_type).total_seconds() / 60

        # Estimate de-icing times
        deice_queue_min = 0.0
        deice_treatment_min = 0.0
        if needs_deicing:
            deice_queue_min = 10.0  # Default queue estimate
            deice_treatment_min = 10.0  # Default treatment
            if self.deicing_manager:
                avg_wait = self.deicing_manager.get_average_wait_time()
                deice_queue_min = avg_wait.total_seconds() / 60

        # Calculate EDCT delay
        edct_delay_min = 0.0
        if edct_time and current_time:
            delay = edct_time - current_time
            if delay.total_seconds() > 0:
                edct_delay_min = delay.total_seconds() / 60

        # Estimate fuel
        plan.fuel_estimate = self.fuel_calculator.estimate_departure_fuel(
            callsign=callsign,
            aircraft_type=aircraft_type,
            taxi_distance_ft=taxi_distance,
            pushback_duration_min=pushback_min,
            deice_queue_min=deice_queue_min,
            deice_treatment_min=deice_treatment_min,
            edct_delay_min=edct_delay_min
        )

        # Calculate priority
        plan.fuel_priority = self.fuel_calculator.get_fuel_priority(
            callsign=callsign,
            current_fuel_lbs=current_fuel_lbs,
            trip_fuel_lbs=trip_fuel_lbs,
            reserve_fuel_lbs=reserve_fuel_lbs,
            estimated_ground_fuel_lbs=plan.fuel_estimate.total_departure_fuel_lbs
        )

        # Store priority
        self._fuel_priorities[callsign] = plan.fuel_priority

        # Set recommendations based on priority
        plan.fuel_alert_level = plan.fuel_priority.alert_level
        plan.expedite_taxi = plan.fuel_priority.requires_expedited_taxi

        # Determine hold location for EDCT
        if edct_delay_min > 0:
            if edct_delay_min > 30:
                plan.recommended_hold_location = "gate"
                plan.alert_messages.append("Hold at gate for EDCT - saves significant fuel")
            elif edct_delay_min > 10:
                plan.recommended_hold_location = "gate"
                plan.alert_messages.append("Recommend gate hold for EDCT delay")
            else:
                plan.recommended_hold_location = "runway_queue"

        # Check for fuel alerts
        if plan.fuel_alert_level == FuelAlertLevel.EMERGENCY:
            plan.alert_messages.append("FUEL EMERGENCY - Expedite all ground operations")
        elif plan.fuel_alert_level == FuelAlertLevel.MINIMUM_FUEL:
            plan.alert_messages.append("MINIMUM FUEL - Expedite taxi, direct routing")
        elif plan.fuel_alert_level == FuelAlertLevel.CAUTION:
            plan.alert_messages.append("Fuel caution - Monitor ground fuel burn")

        return plan

    def plan_arrival(
        self,
        callsign: str,
        aircraft_type: str,
        runway: str,
        gate_node_id: str,
        current_fuel_lbs: float,
        is_low_fuel: bool = False,
        wingspan_ft: float = 0.0,
        touchdown_speed_kt: float = 120.0
    ) -> ArrivalFuelPlan:
        """Create arrival fuel plan with exit optimization.

        Args:
            callsign: Aircraft callsign
            aircraft_type: ICAO aircraft type
            runway: Landing runway
            gate_node_id: Destination gate node
            current_fuel_lbs: Expected fuel at landing
            is_low_fuel: Whether low fuel declared
            wingspan_ft: Aircraft wingspan
            touchdown_speed_kt: Expected touchdown speed

        Returns:
            Arrival fuel plan with exit recommendations
        """
        plan = ArrivalFuelPlan(
            callsign=callsign,
            aircraft_type=aircraft_type,
            runway=runway,
            gate=gate_node_id,
            is_low_fuel=is_low_fuel
        )

        # Get optimal exit
        if self.exit_analyzer:
            exit_option = self.exit_analyzer.get_optimal_exit(
                runway=runway,
                gate_node_id=gate_node_id,
                aircraft_type=aircraft_type,
                touchdown_speed_kt=touchdown_speed_kt,
                is_low_fuel=is_low_fuel
            )
            if exit_option:
                plan.recommended_exit = exit_option

                # Estimate fuel
                plan.fuel_estimate = self.fuel_calculator.estimate_arrival_fuel(
                    callsign=callsign,
                    aircraft_type=aircraft_type,
                    rollout_time_sec=exit_option.estimated_rollout_time_sec,
                    taxi_distance_ft=exit_option.taxi_distance_ft
                )

        # If low fuel, prioritize close gate
        if is_low_fuel:
            plan.requires_priority_gate = True

        return plan

    def recalculate_on_delay(
        self,
        callsign: str,
        additional_delay_min: float
    ) -> Optional[GroundFuelBurnEstimate]:
        """Recalculate fuel impact after delay added.

        Args:
            callsign: Aircraft callsign
            additional_delay_min: Additional delay in minutes

        Returns:
            Updated fuel estimate, or None if not tracked
        """
        priority = self._fuel_priorities.get(callsign)
        if not priority:
            return None

        # Calculate additional fuel burn
        # Use idle rate as approximation
        aircraft_type = "B738"  # Default for estimate
        additional_fuel = self.fuel_calculator.calculate_hold_fuel(
            aircraft_type, additional_delay_min
        )

        # Update priority
        priority.current_fuel_lbs -= additional_fuel

        # Recalculate status
        new_priority = self.fuel_calculator.get_fuel_priority(
            callsign=callsign,
            current_fuel_lbs=priority.current_fuel_lbs,
            trip_fuel_lbs=priority.trip_fuel_lbs,
            reserve_fuel_lbs=priority.reserve_fuel_lbs,
            estimated_ground_fuel_lbs=additional_fuel
        )

        self._fuel_priorities[callsign] = new_priority

        return GroundFuelBurnEstimate(
            callsign=callsign,
            aircraft_type=aircraft_type,
            edct_delay_fuel_lbs=additional_fuel,
            estimated_delay_time_min=additional_delay_min
        )

    def get_departure_sequence_by_fuel(
        self,
        callsigns: list[str]
    ) -> list[str]:
        """Get departure sequence prioritized by fuel state.

        Args:
            callsigns: List of callsigns to sequence

        Returns:
            Sorted list with fuel-critical aircraft first
        """
        # Get priorities for tracked aircraft
        priorities = []
        for cs in callsigns:
            priority = self._fuel_priorities.get(cs)
            if priority:
                priorities.append((cs, priority.priority_score))
            else:
                priorities.append((cs, 100.0))  # Normal priority

        # Sort by priority score (lower = higher priority)
        priorities.sort(key=lambda x: x[1])

        return [cs for cs, _ in priorities]

    def get_fuel_priority(self, callsign: str) -> Optional[FuelPriorityStatus]:
        """Get fuel priority status for aircraft.

        Args:
            callsign: Aircraft callsign

        Returns:
            Fuel priority status, or None if not tracked
        """
        return self._fuel_priorities.get(callsign)

    def clear_priority(self, callsign: str) -> None:
        """Clear fuel priority tracking for aircraft.

        Args:
            callsign: Aircraft callsign
        """
        self._fuel_priorities.pop(callsign, None)


def create_ground_fuel_coordinator(
    taxiway_network: Optional["TaxiwayNetwork"] = None,
    exit_analyzer: Optional["RunwayExitAnalyzer"] = None,
    deicing_manager: Optional["DeicingManager"] = None,
    pushback_manager: Optional["PushbackManager"] = None,
    tfm_manager: Optional["TFMManager"] = None
) -> FuelAwareGroundCoordinator:
    """Create a fuel-aware ground coordinator.

    Args:
        taxiway_network: Taxiway network for routing
        exit_analyzer: Runway exit analyzer
        deicing_manager: De-icing operations manager
        pushback_manager: Pushback operations manager
        tfm_manager: Traffic flow management

    Returns:
        Configured FuelAwareGroundCoordinator
    """
    return FuelAwareGroundCoordinator(
        taxiway_network=taxiway_network,
        exit_analyzer=exit_analyzer,
        deicing_manager=deicing_manager,
        pushback_manager=pushback_manager,
        tfm_manager=tfm_manager
    )


def create_ground_fuel_calculator() -> GroundFuelImpactCalculator:
    """Create a ground fuel impact calculator.

    Returns:
        Configured GroundFuelImpactCalculator
    """
    return GroundFuelImpactCalculator()
