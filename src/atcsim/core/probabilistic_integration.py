"""
Probabilistic Model Integration.

Integrates PRISM-based probabilistic models with existing simulation
services for weather, equipment, and safety alerts.

This module provides enhanced services that use stochastic models
to simulate realistic operational conditions.

PRISM Correspondence:
    specs/prism/dtmc/tcas_performance.pm
    specs/prism/ctmc/weather_transitions.pm
    specs/prism/ctmc/equipment_failure.pm
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Callable, Optional, TYPE_CHECKING

from atcsim.core.probabilistic import (
    ProbabilisticSampler,
    SamplingMode,
    get_sampler,
)
from atcsim.data.weather_transitions import (
    WeatherTransitionModel,
    WeatherState,
    WeatherTransitionEvent,
)
from atcsim.atc.equipment_reliability import (
    EquipmentFailureModel,
    EquipmentState,
    EquipmentFailureEvent,
)
from atcsim.atc.tcas_model import (
    TCASPerformanceModel,
    TCASEncounter,
    TCASEncounterEvent,
    TCASState,
)
from atcsim.data.schemas.weather import FlightCategory
from atcsim.data.schemas.weather_impact import (
    WeatherImpact,
    WeatherImpactService,
    AirportCapacity,
)
from atcsim.atc.safety_alerts import (
    SafetyAlertManager,
    SafetyAlert,
    AlertType,
    AlertSeverity,
)

if TYPE_CHECKING:
    from atcsim.entities.aircraft import Aircraft

logger = logging.getLogger(__name__)


@dataclass
class ProbabilisticWeatherService:
    """
    Enhanced weather service with stochastic transitions.

    Wraps WeatherImpactService with WeatherTransitionModel to provide
    time-evolving weather conditions.

    PRISM Correspondence:
        specs/prism/ctmc/weather_transitions.pm
    """

    # Core services
    weather_model: WeatherTransitionModel = field(
        default_factory=WeatherTransitionModel
    )
    impact_service: WeatherImpactService = field(
        default_factory=WeatherImpactService
    )

    # Airport weather states (keyed by airport ID)
    airport_weather: dict[str, WeatherTransitionModel] = field(default_factory=dict)

    # Callbacks
    on_weather_change: Optional[Callable[[str, WeatherState], None]] = None
    on_significant_change: Optional[Callable[[str, WeatherTransitionEvent], None]] = None

    def __post_init__(self) -> None:
        """Set up model callbacks."""
        self.weather_model.on_transition = self._handle_weather_transition

    def register_airport(
        self,
        airport_id: str,
        initial_state: Optional[WeatherState] = None,
        sampler: Optional[ProbabilisticSampler] = None,
    ) -> WeatherTransitionModel:
        """
        Register an airport for weather simulation.

        Args:
            airport_id: ICAO airport code
            initial_state: Starting weather state
            sampler: Probabilistic sampler to use

        Returns:
            Weather model for the airport
        """
        model = WeatherTransitionModel(sampler=sampler or get_sampler())
        if initial_state:
            model.state = initial_state
        model.on_transition = lambda e: self._handle_airport_transition(airport_id, e)
        self.airport_weather[airport_id.upper()] = model
        return model

    def step_all(self, time_delta_hours: float) -> dict[str, list[WeatherTransitionEvent]]:
        """
        Advance weather simulation for all airports.

        Args:
            time_delta_hours: Time step in hours

        Returns:
            Dict of airport_id -> events that occurred
        """
        results: dict[str, list[WeatherTransitionEvent]] = {}
        for airport_id, model in self.airport_weather.items():
            events = model.step(time_delta_hours)
            if events:
                results[airport_id] = events
                # Update impact service with new state
                self._update_impact(airport_id, model.state)
        return results

    def get_weather_state(self, airport_id: str) -> Optional[WeatherState]:
        """Get current weather state for an airport."""
        model = self.airport_weather.get(airport_id.upper())
        return model.state if model else None

    def get_capacity_factor(self, airport_id: str) -> float:
        """
        Get current capacity factor for an airport.

        This value corresponds to PRISM reward 'capacity'.
        """
        state = self.get_weather_state(airport_id)
        if state:
            return state.capacity_factor
        return 1.0  # Default full capacity

    def is_flyable(self, airport_id: str) -> bool:
        """Check if conditions are flyable at airport."""
        state = self.get_weather_state(airport_id)
        if state:
            return state.is_flyable
        return True  # Assume flyable if no data

    def get_flight_category(self, airport_id: str) -> FlightCategory:
        """Get current flight category for airport."""
        state = self.get_weather_state(airport_id)
        if state:
            return state.flight_category
        return FlightCategory.VFR

    def _handle_weather_transition(self, event: WeatherTransitionEvent) -> None:
        """Handle weather transition from default model."""
        logger.info(
            f"Weather transition: {event.transition_type} "
            f"({event.from_state.flight_category.name} -> "
            f"{event.to_state.flight_category.name})"
        )

    def _handle_airport_transition(
        self,
        airport_id: str,
        event: WeatherTransitionEvent,
    ) -> None:
        """Handle weather transition for specific airport."""
        logger.info(
            f"{airport_id} weather: {event.transition_type} "
            f"({event.from_state.flight_category.name} -> "
            f"{event.to_state.flight_category.name})"
        )

        if self.on_weather_change:
            self.on_weather_change(airport_id, event.to_state)

        # Check for significant changes
        significant_transitions = {
            "ts_start", "ts_end",  # Thunderstorm
            "degrade_ifr", "degrade_lifr",  # Degradation to IMC
            "fog_form", "fog_dense",  # Fog
            "ice_start",  # Icing
        }
        if event.transition_type in significant_transitions:
            if self.on_significant_change:
                self.on_significant_change(airport_id, event)

    def _update_impact(self, airport_id: str, state: WeatherState) -> None:
        """Update impact service with current weather state."""
        impact = self.impact_service.get_impact(airport_id)
        if impact:
            impact.current_category = state.flight_category
            impact.has_thunderstorms = state.thunderstorm
            impact.has_fog = state.fog
            impact.has_icing_conditions = state.icing
            impact.capacity.weather_factor = state.capacity_factor
            impact.capacity.calculate_capacity()


@dataclass
class ProbabilisticEquipmentService:
    """
    Enhanced equipment service with stochastic failures.

    Wraps equipment reliability model to provide realistic
    system failures and repairs.

    PRISM Correspondence:
        specs/prism/ctmc/equipment_failure.pm
    """

    # Core model
    equipment_model: EquipmentFailureModel = field(
        default_factory=EquipmentFailureModel
    )

    # Facility equipment states (keyed by facility ID)
    facility_equipment: dict[str, EquipmentFailureModel] = field(default_factory=dict)

    # Callbacks
    on_failure: Optional[Callable[[str, EquipmentFailureEvent], None]] = None
    on_repair: Optional[Callable[[str, EquipmentFailureEvent], None]] = None
    on_critical_failure: Optional[Callable[[str, EquipmentState], None]] = None

    def __post_init__(self) -> None:
        """Set up model callbacks."""
        self.equipment_model.on_failure = self._handle_failure_default
        self.equipment_model.on_repair = self._handle_repair_default

    def register_facility(
        self,
        facility_id: str,
        initial_state: Optional[EquipmentState] = None,
        sampler: Optional[ProbabilisticSampler] = None,
    ) -> EquipmentFailureModel:
        """
        Register a facility for equipment simulation.

        Args:
            facility_id: Facility identifier
            initial_state: Starting equipment state
            sampler: Probabilistic sampler to use

        Returns:
            Equipment model for the facility
        """
        model = EquipmentFailureModel(sampler=sampler or get_sampler())
        if initial_state:
            model.state = initial_state
        model.on_failure = lambda e: self._handle_facility_failure(facility_id, e)
        model.on_repair = lambda e: self._handle_facility_repair(facility_id, e)
        self.facility_equipment[facility_id] = model
        return model

    def step_all(
        self,
        time_delta_hours: float,
    ) -> dict[str, list[EquipmentFailureEvent]]:
        """
        Advance equipment simulation for all facilities.

        Args:
            time_delta_hours: Time step in hours

        Returns:
            Dict of facility_id -> events that occurred
        """
        results: dict[str, list[EquipmentFailureEvent]] = {}
        for facility_id, model in self.facility_equipment.items():
            events = model.step(time_delta_hours)
            if events:
                results[facility_id] = events
                # Check for critical failure state
                if model.state.ground.critical_failure:
                    if self.on_critical_failure:
                        self.on_critical_failure(facility_id, model.state)
        return results

    def get_equipment_state(self, facility_id: str) -> Optional[EquipmentState]:
        """Get current equipment state for a facility."""
        model = self.facility_equipment.get(facility_id)
        return model.state if model else None

    def has_radar(self, facility_id: str) -> bool:
        """Check if facility has radar capability."""
        state = self.get_equipment_state(facility_id)
        if state:
            return state.ground.radar_available
        return True

    def has_communications(self, facility_id: str) -> bool:
        """Check if facility has communication capability."""
        state = self.get_equipment_state(facility_id)
        if state:
            return state.ground.vhf_operational
        return True

    def has_ils(self, facility_id: str) -> bool:
        """Check if facility has ILS capability."""
        state = self.get_equipment_state(facility_id)
        if state:
            return state.ground.precision_available
        return True

    def is_minimum_equipment(self, facility_id: str) -> bool:
        """Check if facility has minimum equipment for operations."""
        state = self.get_equipment_state(facility_id)
        if state:
            return state.ground.minimum_equipment
        return True

    def get_availability(self, facility_id: str) -> float:
        """Get average availability for a facility."""
        model = self.facility_equipment.get(facility_id)
        if model:
            return model.average_availability
        return 1.0

    def _handle_failure_default(self, event: EquipmentFailureEvent) -> None:
        """Handle failure from default model."""
        logger.warning(f"Equipment FAILURE: {event.transition_type}")

    def _handle_repair_default(self, event: EquipmentFailureEvent) -> None:
        """Handle repair from default model."""
        logger.info(f"Equipment REPAIR: {event.transition_type}")

    def _handle_facility_failure(
        self,
        facility_id: str,
        event: EquipmentFailureEvent,
    ) -> None:
        """Handle failure for specific facility."""
        logger.warning(f"{facility_id} equipment FAILURE: {event.transition_type}")
        if self.on_failure:
            self.on_failure(facility_id, event)

    def _handle_facility_repair(
        self,
        facility_id: str,
        event: EquipmentFailureEvent,
    ) -> None:
        """Handle repair for specific facility."""
        logger.info(f"{facility_id} equipment REPAIR: {event.transition_type}")
        if self.on_repair:
            self.on_repair(facility_id, event)


@dataclass
class ProbabilisticTCASService:
    """
    Enhanced TCAS service with probabilistic detection and response.

    Integrates TCASPerformanceModel with SafetyAlertManager to provide
    realistic TCAS behavior based on PRISM model probabilities.

    PRISM Correspondence:
        specs/prism/dtmc/tcas_performance.pm
    """

    # Core services
    tcas_model: TCASPerformanceModel = field(
        default_factory=TCASPerformanceModel
    )
    alert_manager: Optional[SafetyAlertManager] = None

    # Active TCAS encounters by aircraft pair
    _encounter_counter: int = field(default=0, repr=False)

    def set_alert_manager(self, manager: SafetyAlertManager) -> None:
        """Set the safety alert manager to use."""
        self.alert_manager = manager

    def evaluate_encounter(
        self,
        aircraft: "Aircraft",
        intruder: "Aircraft",
        horizontal_distance_nm: float,
        vertical_distance_ft: float,
        closure_rate_kts: float,
    ) -> Optional[TCASEncounter]:
        """
        Evaluate a potential TCAS encounter.

        Uses probabilistic model to determine if TCAS detects
        the encounter and what alerts are generated.

        Args:
            aircraft: Own aircraft
            intruder: Intruding aircraft
            horizontal_distance_nm: Horizontal separation
            vertical_distance_ft: Vertical separation
            closure_rate_kts: Closure rate

        Returns:
            TCASEncounter if detection occurred, None otherwise
        """
        # Check if this is a genuine threat based on separation
        is_threat = (
            horizontal_distance_nm < 6.0 and
            vertical_distance_ft < 1200 and
            closure_rate_kts > 100
        )

        # Create encounter
        self._encounter_counter += 1
        encounter_id = f"{aircraft.callsign}_{intruder.callsign}_{self._encounter_counter}"

        encounter = self.tcas_model.create_encounter(
            encounter_id=encounter_id,
            is_genuine_threat=is_threat,
        )

        # Run through detection and alerting
        self._setup_tcas_callbacks(aircraft, intruder)
        self.tcas_model.run_encounter_to_completion(encounter)
        self._clear_tcas_callbacks()

        return encounter

    def _setup_tcas_callbacks(
        self,
        aircraft: "Aircraft",
        intruder: "Aircraft",
    ) -> None:
        """Set up callbacks to generate alerts."""
        def on_ta(encounter: TCASEncounter) -> None:
            if self.alert_manager:
                self.alert_manager.generate_tcas_alert(
                    aircraft=aircraft,
                    intruder_callsign=intruder.callsign,
                    is_ra=False,
                )

        def on_ra(encounter: TCASEncounter) -> None:
            if self.alert_manager:
                # Determine climb or descend based on relative altitude
                sense = "CLIMB" if aircraft.state.position.altitude_msl < intruder.state.position.altitude_msl else "DESCEND"
                self.alert_manager.generate_tcas_alert(
                    aircraft=aircraft,
                    intruder_callsign=intruder.callsign,
                    is_ra=True,
                    sense=sense,
                )

        def on_resolution(encounter: TCASEncounter) -> None:
            if self.alert_manager:
                self.alert_manager.clear_tcas_ra(aircraft.callsign)

        def on_nmac(encounter: TCASEncounter) -> None:
            logger.critical(
                f"NMAC: {aircraft.callsign} and {intruder.callsign}"
            )

        self.tcas_model.on_ta = on_ta
        self.tcas_model.on_ra = on_ra
        self.tcas_model.on_resolution = on_resolution
        self.tcas_model.on_nmac = on_nmac

    def _clear_tcas_callbacks(self) -> None:
        """Clear callbacks after encounter."""
        self.tcas_model.on_ta = None
        self.tcas_model.on_ra = None
        self.tcas_model.on_resolution = None
        self.tcas_model.on_nmac = None

    def get_statistics(self) -> dict:
        """Get TCAS performance statistics."""
        return self.tcas_model.get_statistics()


@dataclass
class SimulationEnvironment:
    """
    Integrated simulation environment with probabilistic models.

    Combines weather, equipment, and TCAS services into a unified
    simulation environment that can be stepped forward in time.
    """

    # Services
    weather_service: ProbabilisticWeatherService = field(
        default_factory=ProbabilisticWeatherService
    )
    equipment_service: ProbabilisticEquipmentService = field(
        default_factory=ProbabilisticEquipmentService
    )
    tcas_service: ProbabilisticTCASService = field(
        default_factory=ProbabilisticTCASService
    )
    alert_manager: SafetyAlertManager = field(
        default_factory=SafetyAlertManager
    )

    # Simulation time
    simulation_time_hours: float = 0.0

    # Sampler for reproducibility
    sampler: Optional[ProbabilisticSampler] = None

    def __post_init__(self) -> None:
        """Connect services."""
        self.tcas_service.set_alert_manager(self.alert_manager)

    def setup_airport(
        self,
        airport_id: str,
        initial_weather: Optional[WeatherState] = None,
        initial_equipment: Optional[EquipmentState] = None,
    ) -> None:
        """
        Set up simulation for an airport.

        Args:
            airport_id: ICAO airport code
            initial_weather: Starting weather state
            initial_equipment: Starting equipment state
        """
        self.weather_service.register_airport(
            airport_id,
            initial_state=initial_weather,
            sampler=self.sampler,
        )
        self.equipment_service.register_facility(
            airport_id,
            initial_state=initial_equipment,
            sampler=self.sampler,
        )

    def step(self, time_delta_hours: float) -> dict:
        """
        Advance simulation by given time step.

        Args:
            time_delta_hours: Time step in hours

        Returns:
            Dict with events that occurred
        """
        weather_events = self.weather_service.step_all(time_delta_hours)
        equipment_events = self.equipment_service.step_all(time_delta_hours)

        # Check for alert escalations
        escalated_alerts = self.alert_manager.check_escalations()

        self.simulation_time_hours += time_delta_hours

        return {
            "weather_events": weather_events,
            "equipment_events": equipment_events,
            "escalated_alerts": escalated_alerts,
            "simulation_time": self.simulation_time_hours,
        }

    def get_operational_status(self, airport_id: str) -> dict:
        """
        Get current operational status for an airport.

        Returns comprehensive status including weather,
        equipment, and any active alerts.
        """
        weather_state = self.weather_service.get_weather_state(airport_id)
        equipment_state = self.equipment_service.get_equipment_state(airport_id)

        return {
            "airport_id": airport_id,
            "simulation_time_hours": self.simulation_time_hours,
            "weather": {
                "flight_category": weather_state.flight_category.name if weather_state else "VFR",
                "capacity_factor": self.weather_service.get_capacity_factor(airport_id),
                "is_flyable": self.weather_service.is_flyable(airport_id),
                "thunderstorm": weather_state.thunderstorm if weather_state else False,
                "fog": weather_state.fog if weather_state else False,
                "icing": weather_state.icing if weather_state else False,
            },
            "equipment": {
                "has_radar": self.equipment_service.has_radar(airport_id),
                "has_communications": self.equipment_service.has_communications(airport_id),
                "has_ils": self.equipment_service.has_ils(airport_id),
                "minimum_equipment": self.equipment_service.is_minimum_equipment(airport_id),
                "availability": self.equipment_service.get_availability(airport_id),
                "critical_failure": equipment_state.ground.critical_failure if equipment_state else False,
            },
            "alerts": {
                "active_count": len(self.alert_manager.get_all_active_alerts()),
                "critical_count": len(self.alert_manager.get_critical_alerts()),
            },
        }


def create_simulation_environment(
    seed: Optional[int] = None,
    mode: SamplingMode = SamplingMode.STOCHASTIC,
) -> SimulationEnvironment:
    """
    Create a configured simulation environment.

    Args:
        seed: Random seed for reproducibility
        mode: Sampling mode (stochastic, deterministic, etc.)

    Returns:
        Configured SimulationEnvironment
    """
    sampler = ProbabilisticSampler(seed=seed, mode=mode)

    env = SimulationEnvironment(sampler=sampler)

    return env


def run_simulation(
    duration_hours: float,
    time_step_hours: float = 0.1,
    airports: list[str] = None,
    seed: Optional[int] = None,
) -> tuple[SimulationEnvironment, list[dict]]:
    """
    Run a complete simulation.

    Args:
        duration_hours: Total simulation time
        time_step_hours: Time step size
        airports: List of airport IDs to simulate
        seed: Random seed for reproducibility

    Returns:
        (environment, results) tuple
    """
    airports = airports or ["KJFK"]
    env = create_simulation_environment(seed=seed)

    for airport_id in airports:
        env.setup_airport(airport_id)

    results: list[dict] = []
    time = 0.0

    while time < duration_hours:
        step_result = env.step(time_step_hours)
        results.append(step_result)
        time += time_step_hours

    return env, results
