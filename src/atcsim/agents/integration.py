"""
Agent Integration with Simulation Systems.

Connects PilotAgent and ControllerAgent with:
- Aircraft entities
- ATC facilities and controller positions
- Probabilistic models (TCAS, weather, equipment)
- Simulation loop

This module provides the bridge between the agent behavior models
and the rest of the simulation infrastructure.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Callable, Optional, TYPE_CHECKING
from uuid import uuid4

from atcsim.agents.pilot import (
    PilotAgent,
    PilotDecision,
    ReadbackResult,
    TCASResponse,
    create_pilot,
)
from atcsim.agents.controller import (
    ControllerAgent,
    RequestPriority,
    RequestDecision,
    PilotRequest,
    create_controller,
)
from atcsim.agents.human_factors import (
    ExperienceLevel,
    FatigueLevel,
    WorkloadState,
)
from atcsim.core.probabilistic import get_sampler
from atcsim.entities.clearance import Clearance, ClearanceType, ClearanceStatus
from atcsim.atc.tcas_model import (
    TCASPerformanceModel,
    TCASEncounter,
    TCASAlertType,
    TCASState,
    PilotResponse,
)
from atcsim.data.weather_transitions import (
    WeatherTransitionModel,
    WeatherState,
)
from atcsim.atc.equipment_reliability import (
    EquipmentFailureModel,
    EquipmentState,
)

if TYPE_CHECKING:
    from atcsim.entities.aircraft import Aircraft
    from atcsim.atc.facility import ATCFacility, ControllerPosition

logger = logging.getLogger(__name__)


@dataclass
class AircraftPilot:
    """
    Integration of Aircraft entity with PilotAgent.

    Links an aircraft with its pilot agent to coordinate
    clearance handling, TCAS response, and decision-making.

    Usage:
        aircraft = Aircraft(callsign="DAL123", ...)
        ac_pilot = AircraftPilot.create(aircraft)

        # Handle clearance
        decision, readback = ac_pilot.process_clearance(clearance)

        # Handle TCAS
        response = ac_pilot.handle_tcas_encounter(encounter)
    """

    aircraft_id: str
    callsign: str
    pilot: PilotAgent

    # Reference to aircraft (optional, avoids circular deps)
    _aircraft_ref: Optional[Callable[[], "Aircraft"]] = None

    # Event callbacks
    on_clearance_processed: Optional[Callable[[Clearance, PilotDecision, ReadbackResult], None]] = None
    on_tcas_alert: Optional[Callable[[TCASResponse], None]] = None
    on_deviation_request: Optional[Callable[[str, dict], None]] = None

    @classmethod
    def create(
        cls,
        aircraft: "Aircraft",
        experience: ExperienceLevel = ExperienceLevel.STANDARD,
        seed: Optional[int] = None,
    ) -> "AircraftPilot":
        """
        Create an AircraftPilot from an Aircraft entity.

        Args:
            aircraft: The aircraft entity
            experience: Pilot experience level
            seed: Random seed for reproducibility

        Returns:
            AircraftPilot instance linking aircraft and pilot agent
        """
        pilot = create_pilot(
            callsign=aircraft.callsign,
            experience=experience,
            seed=seed,
        )

        return cls(
            aircraft_id=aircraft.id,
            callsign=aircraft.callsign,
            pilot=pilot,
            _aircraft_ref=lambda: aircraft,
        )

    @property
    def aircraft(self) -> Optional["Aircraft"]:
        """Get the linked aircraft if reference is set."""
        if self._aircraft_ref:
            return self._aircraft_ref()
        return None

    def process_clearance(
        self,
        clearance: Clearance,
    ) -> tuple[PilotDecision, ReadbackResult]:
        """
        Process a clearance through the pilot agent.

        Args:
            clearance: Clearance from ATC

        Returns:
            (decision, readback_result) tuple
        """
        decision, readback = self.pilot.receive_clearance(clearance)

        if self.on_clearance_processed:
            self.on_clearance_processed(clearance, decision, readback)

        # Log for debugging
        logger.debug(
            f"{self.callsign}: Clearance {clearance.clearance_type.name} "
            f"-> {decision.name}, readback_correct={readback.was_correct}"
        )

        return decision, readback

    def handle_tcas_encounter(
        self,
        encounter: TCASEncounter,
    ) -> TCASResponse:
        """
        Handle a TCAS encounter through the pilot agent.

        Args:
            encounter: TCAS encounter from TCASPerformanceModel

        Returns:
            Pilot's TCAS response
        """
        # Determine recommended maneuver from encounter
        recommended = "CLIMB"  # Default fallback

        if encounter.state == TCASState.RA_ACTIVE:
            # Use the recommended maneuver from the TCAS encounter
            if encounter.recommended_maneuver:
                recommended = encounter.recommended_maneuver
            else:
                # Fallback: determine from relative altitude
                # Intruder above (positive) -> DESCEND, below (negative) -> CLIMB
                if encounter.intruder_relative_altitude > 0:
                    recommended = "DESCEND"
                else:
                    recommended = "CLIMB"

        # Determine alert type based on encounter state
        if encounter.alert_type == TCASAlertType.RESOLUTION_ADVISORY:
            alert_type = TCASAlertType.RESOLUTION_ADVISORY
        elif encounter.alert_type == TCASAlertType.TRAFFIC_ADVISORY:
            alert_type = TCASAlertType.TRAFFIC_ADVISORY
        else:
            # Infer from state
            alert_type = (
                TCASAlertType.RESOLUTION_ADVISORY
                if encounter.state == TCASState.RA_ACTIVE
                else TCASAlertType.TRAFFIC_ADVISORY
            )

        response = self.pilot.receive_tcas_alert(
            alert_type=alert_type,
            recommended_maneuver=recommended,
        )

        if self.on_tcas_alert:
            self.on_tcas_alert(response)

        return response

    def assess_weather(
        self,
        weather_state: WeatherState,
    ) -> Optional[dict]:
        """
        Assess weather and possibly request deviation.

        Args:
            weather_state: Current weather conditions

        Returns:
            Deviation request if needed, None otherwise
        """
        request_type = self.pilot.assess_weather(weather_state)

        if request_type:
            request = self.pilot.request_weather_deviation(
                deviation_type=request_type,
                direction="LEFT" if self.pilot.sampler.sample_bernoulli(0.5) else "RIGHT",
                distance_nm=20.0,
            )

            if self.on_deviation_request:
                self.on_deviation_request(request_type, request)

            return request

        return None

    def update_duty_time(self, duty_hours: float) -> None:
        """Update pilot fatigue based on duty time."""
        self.pilot.update_fatigue(duty_hours)


@dataclass
class FacilityController:
    """
    Integration of ATC Position with ControllerAgent.

    Links an ATC controller position with its controller agent
    to coordinate request handling, clearance issuance, and handoffs.

    Usage:
        controller = FacilityController.create("N90_APP", "N90")
        controller.accept_aircraft("DAL123")

        request = PilotRequest(callsign="DAL123", request_type="altitude")
        decision = controller.handle_request(request)
    """

    position_id: str
    facility_id: str
    controller: ControllerAgent

    # Mapped aircraft with their pilots
    aircraft_pilots: dict[str, AircraftPilot] = field(default_factory=dict)

    # Equipment model reference
    _equipment_model: Optional[EquipmentFailureModel] = None

    # Event callbacks
    on_clearance_issued: Optional[Callable[[str, Clearance], None]] = None
    on_request_decision: Optional[Callable[[PilotRequest, RequestDecision], None]] = None
    on_handoff_initiated: Optional[Callable[[str, str], None]] = None

    @classmethod
    def create(
        cls,
        position_id: str,
        facility_id: str = "",
        experience: ExperienceLevel = ExperienceLevel.STANDARD,
        seed: Optional[int] = None,
    ) -> "FacilityController":
        """
        Create a FacilityController for an ATC position.

        Args:
            position_id: Controller position identifier
            facility_id: Facility identifier
            experience: Controller experience level
            seed: Random seed for reproducibility

        Returns:
            FacilityController instance
        """
        controller = create_controller(
            position_id=position_id,
            facility=facility_id,
            experience=experience,
            seed=seed,
        )

        return cls(
            position_id=position_id,
            facility_id=facility_id,
            controller=controller,
        )

    def accept_aircraft(
        self,
        aircraft_pilot: AircraftPilot,
    ) -> None:
        """
        Accept an aircraft onto this controller's frequency.

        Args:
            aircraft_pilot: AircraftPilot to accept
        """
        self.controller.add_aircraft(aircraft_pilot.callsign)
        self.aircraft_pilots[aircraft_pilot.callsign] = aircraft_pilot

        logger.debug(
            f"{self.position_id}: Accepted {aircraft_pilot.callsign}, "
            f"workload now {self.controller.workload.name}"
        )

    def release_aircraft(self, callsign: str) -> Optional[AircraftPilot]:
        """
        Release an aircraft from this controller.

        Args:
            callsign: Aircraft callsign to release

        Returns:
            The released AircraftPilot or None if not found
        """
        self.controller.remove_aircraft(callsign)
        return self.aircraft_pilots.pop(callsign, None)

    def handle_request(
        self,
        request: PilotRequest,
    ) -> RequestDecision:
        """
        Handle a pilot request through the controller agent.

        Args:
            request: Pilot request

        Returns:
            Controller's decision
        """
        self.controller.receive_request(request)
        result = self.controller.process_next_request()

        if result:
            processed_request, decision = result
            if self.on_request_decision:
                self.on_request_decision(processed_request, decision)
            return decision

        return RequestDecision.STANDBY

    def issue_clearance_to(
        self,
        callsign: str,
        clearance: Clearance,
    ) -> Optional[tuple[PilotDecision, ReadbackResult]]:
        """
        Issue a clearance to an aircraft and process pilot response.

        Args:
            callsign: Target aircraft
            clearance: Clearance to issue

        Returns:
            (pilot_decision, readback) tuple or None if aircraft not tracked
        """
        if callsign not in self.aircraft_pilots:
            logger.warning(f"{self.position_id}: Aircraft {callsign} not tracked")
            return None

        # Controller issues clearance
        issued_clearance, response_time = self.controller.issue_clearance(
            callsign, clearance
        )

        if self.on_clearance_issued:
            self.on_clearance_issued(callsign, issued_clearance)

        # Pilot processes clearance
        aircraft_pilot = self.aircraft_pilots[callsign]
        decision, readback = aircraft_pilot.process_clearance(issued_clearance)

        # Controller verifies readback
        verified = self.controller.verify_readback(callsign, readback.was_correct)

        if not verified:
            # Readback error caught - would re-issue in real scenario
            logger.info(
                f"{self.position_id}: Requesting re-read from {callsign}"
            )

        return decision, readback

    def initiate_handoff(
        self,
        callsign: str,
        receiving_facility: "FacilityController",
    ) -> bool:
        """
        Initiate handoff of an aircraft to another controller.

        Args:
            callsign: Aircraft to hand off
            receiving_facility: Controller receiving the aircraft

        Returns:
            True if handoff initiated successfully
        """
        if callsign not in self.aircraft_pilots:
            logger.warning(f"{self.position_id}: Cannot handoff {callsign} - not tracked")
            return False

        # Controller initiates handoff
        handoff_time = self.controller.initiate_handoff(
            callsign, receiving_facility.position_id
        )

        # Receiving controller accepts
        accepted = receiving_facility.controller.accept_handoff(
            callsign, self.position_id
        )

        if accepted:
            # Transfer aircraft pilot
            aircraft_pilot = self.release_aircraft(callsign)
            if aircraft_pilot:
                receiving_facility.accept_aircraft(aircraft_pilot)

            if self.on_handoff_initiated:
                self.on_handoff_initiated(callsign, receiving_facility.position_id)

            return True

        return False

    def update_equipment_status(
        self,
        equipment_state: EquipmentState,
    ) -> None:
        """Update controller's equipment status from reliability model."""
        degraded = equipment_state.ground.degraded or equipment_state.ground.critical_failure
        self.controller.set_equipment_status(degraded)

    def update_duty_time(self) -> None:
        """Update controller fatigue based on duty time."""
        self.controller.update_fatigue()


@dataclass
class SimulationCoordinator:
    """
    Coordinates agents with probabilistic models in simulation.

    Manages the interaction between:
    - Aircraft/pilots (AircraftPilot instances)
    - Controllers (FacilityController instances)
    - Weather transitions (WeatherTransitionModel)
    - Equipment reliability (EquipmentFailureModel)
    - TCAS encounters (TCASPerformanceModel)

    Usage:
        coordinator = SimulationCoordinator()
        coordinator.add_aircraft(aircraft_pilot)
        coordinator.add_controller(facility_controller)

        # Step simulation
        coordinator.step(dt=1.0)  # Advance 1 second
    """

    # Tracked entities
    aircraft_pilots: dict[str, AircraftPilot] = field(default_factory=dict)
    controllers: dict[str, FacilityController] = field(default_factory=dict)

    # Probabilistic models
    weather_model: Optional[WeatherTransitionModel] = None
    equipment_model: Optional[EquipmentFailureModel] = None
    tcas_model: Optional[TCASPerformanceModel] = None

    # Simulation state
    current_time: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    simulation_hours: float = 0.0

    # Event log
    events: list[dict] = field(default_factory=list)

    # Callbacks
    on_weather_change: Optional[Callable[[WeatherState], None]] = None
    on_equipment_failure: Optional[Callable[[EquipmentState], None]] = None
    on_tcas_encounter: Optional[Callable[[str, str, TCASEncounter], None]] = None

    def __post_init__(self) -> None:
        """Initialize default models if not provided."""
        if self.weather_model is None:
            self.weather_model = WeatherTransitionModel()
        if self.equipment_model is None:
            self.equipment_model = EquipmentFailureModel()
        if self.tcas_model is None:
            self.tcas_model = TCASPerformanceModel()

    def add_aircraft(self, aircraft_pilot: AircraftPilot) -> None:
        """Add an aircraft to the simulation."""
        self.aircraft_pilots[aircraft_pilot.callsign] = aircraft_pilot

    def remove_aircraft(self, callsign: str) -> Optional[AircraftPilot]:
        """Remove an aircraft from the simulation."""
        return self.aircraft_pilots.pop(callsign, None)

    def add_controller(self, controller: FacilityController) -> None:
        """Add a controller to the simulation."""
        self.controllers[controller.position_id] = controller

    def remove_controller(self, position_id: str) -> Optional[FacilityController]:
        """Remove a controller from the simulation."""
        return self.controllers.pop(position_id, None)

    def step(self, dt: float = 1.0) -> list[dict]:
        """
        Advance simulation by dt seconds.

        Processes:
        1. Weather transitions
        2. Equipment state changes
        3. TCAS encounters for proximate aircraft
        4. Updates fatigue for all agents

        Args:
            dt: Time step in seconds

        Returns:
            List of events that occurred during this step
        """
        step_events = []

        # Update simulation time
        dt_hours = dt / 3600.0
        self.simulation_hours += dt_hours

        # 1. Weather transitions
        if self.weather_model:
            weather_events = self.weather_model.step(dt_hours)
            for weather_event in weather_events:
                step_events.append({
                    "type": "weather",
                    "event": weather_event,
                    "time": self.simulation_hours,
                })
                if self.on_weather_change:
                    self.on_weather_change(self.weather_model.state)

                # Notify aircraft of weather change
                for aircraft_pilot in self.aircraft_pilots.values():
                    request = aircraft_pilot.assess_weather(
                        self.weather_model.state
                    )
                    if request:
                        step_events.append({
                            "type": "weather_deviation_request",
                            "callsign": aircraft_pilot.callsign,
                            "request": request,
                            "time": self.simulation_hours,
                        })

        # 2. Equipment state
        if self.equipment_model:
            equipment_events = self.equipment_model.step(dt_hours)
            for equipment_event in equipment_events:
                step_events.append({
                    "type": "equipment",
                    "event": equipment_event,
                    "time": self.simulation_hours,
                })
                if self.on_equipment_failure:
                    self.on_equipment_failure(self.equipment_model.state)

                # Update controllers with equipment status
                for controller in self.controllers.values():
                    controller.update_equipment_status(
                        self.equipment_model.state
                    )

        # 3. TCAS encounters (simplified - would need aircraft positions)
        # In full implementation, would check all aircraft pairs
        # and simulate encounters for proximate aircraft

        # 4. Update fatigue for all agents
        for aircraft_pilot in self.aircraft_pilots.values():
            aircraft_pilot.update_duty_time(self.simulation_hours)

        for controller in self.controllers.values():
            controller.update_duty_time()

        # Store events
        self.events.extend(step_events)

        return step_events

    def get_statistics(self) -> dict:
        """Get aggregate simulation statistics."""
        pilot_stats = [ap.pilot.get_statistics() for ap in self.aircraft_pilots.values()]
        controller_stats = [fc.controller.get_statistics() for fc in self.controllers.values()]

        return {
            "simulation_hours": self.simulation_hours,
            "aircraft_count": len(self.aircraft_pilots),
            "controller_count": len(self.controllers),
            "total_events": len(self.events),
            "weather_state": (
                self.weather_model.state.flight_category.name
                if self.weather_model
                else None
            ),
            "equipment_nominal": (
                self.equipment_model.state.ground.all_operational
                if self.equipment_model
                else None
            ),
            "pilot_statistics": pilot_stats,
            "controller_statistics": controller_stats,
        }


def create_simulation(
    seed: Optional[int] = None,
) -> SimulationCoordinator:
    """
    Create a new simulation coordinator with default models.

    Args:
        seed: Random seed for reproducibility

    Returns:
        Configured SimulationCoordinator
    """
    from atcsim.core.probabilistic import ProbabilisticSampler

    sampler = ProbabilisticSampler(seed=seed) if seed else None

    weather_model = WeatherTransitionModel(sampler=sampler)
    equipment_model = EquipmentFailureModel(sampler=sampler)
    tcas_model = TCASPerformanceModel(sampler=sampler)

    return SimulationCoordinator(
        weather_model=weather_model,
        equipment_model=equipment_model,
        tcas_model=tcas_model,
    )
