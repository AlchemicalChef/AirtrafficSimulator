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
from atcsim.agents.crew import (
    AircraftCrew,
    ClearanceProcessingResult,
    TCASProcessingResult,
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
from atcsim.atc.separation import (
    SeparationManager,
    SeparationState,
    ConflictPrediction,
    ConflictSeverity,
)
from atcsim.atc.sequencing import (
    ArrivalSequencer,
    DepartureSequencer,
    FlowManager,
    SequenceEntry,
    SequenceStatus,
)
from atcsim.atc.safety_alerts import (
    SafetyAlert,
    AlertType,
    AlertSeverity,
)
from atcsim.agents.crew_scheduling import (
    CrewScheduler,
    CrewDutyState,
    CrewStatus,
)

if TYPE_CHECKING:
    from atcsim.entities.aircraft import Aircraft
    from atcsim.atc.facility import ATCFacility, ControllerPosition

logger = logging.getLogger(__name__)


# =============================================================================
# SEPARATION AND SEQUENCING DATA STRUCTURES
# =============================================================================


@dataclass
class SeparationCheckResult:
    """
    Result of checking separation for a proposed clearance.

    Used by FacilityController to verify that issuing a clearance
    will not cause a separation violation.
    """

    is_safe: bool
    conflicts: list[SeparationState] = field(default_factory=list)
    predictions: list[ConflictPrediction] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


@dataclass
class SequencingContext:
    """
    Sequencing information for an aircraft.

    Provides context about an aircraft's position in the arrival
    or departure sequence, including delay and spacing requirements.
    """

    callsign: str
    is_arrival: bool
    sequence_entry: Optional[SequenceEntry] = None
    position_in_sequence: int = 0
    estimated_delay_minutes: float = 0.0
    required_spacing_nm: float = 0.0
    preceding_aircraft: Optional[str] = None
    flow_restrictions: list[str] = field(default_factory=list)


# =============================================================================
# AIRCRAFT-PILOT INTEGRATION
# =============================================================================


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

        # CRITICAL: Apply clearance to aircraft when pilot complies
        if decision == PilotDecision.COMPLY and self.aircraft:
            self._apply_clearance_to_aircraft(clearance)

        # Log for debugging
        logger.debug(
            f"{self.callsign}: Clearance {clearance.clearance_type.name} "
            f"-> {decision.name}, readback_correct={readback.was_correct}"
        )

        return decision, readback

    def _apply_clearance_to_aircraft(self, clearance: Clearance) -> None:
        """
        Apply clearance values to the aircraft state.

        This is the critical link between pilot decisions and physics updates.
        The physics engine reads aircraft.assigned_* values to determine movement.

        Args:
            clearance: Clearance to apply
        """
        aircraft = self.aircraft
        if not aircraft:
            return

        # Apply altitude clearances
        if clearance.altitude is not None:
            if clearance.clearance_type in (
                ClearanceType.CLIMB_MAINTAIN,
                ClearanceType.DESCEND_MAINTAIN,
                ClearanceType.IFR_CLEARANCE,
            ):
                aircraft.assigned_altitude = clearance.altitude
                aircraft.cleared_altitude = clearance.altitude
                logger.info(
                    f"{self.callsign}: Applied altitude {clearance.altitude}ft"
                )

        # Apply heading clearances
        if clearance.heading is not None:
            if clearance.clearance_type in (
                ClearanceType.HEADING,
                ClearanceType.TURN,
                ClearanceType.TAKEOFF,
            ):
                aircraft.assigned_heading = clearance.heading
                logger.info(
                    f"{self.callsign}: Applied heading {clearance.heading}°"
                )

        # Apply speed clearances
        if clearance.speed is not None:
            if clearance.clearance_type == ClearanceType.SPEED:
                aircraft.assigned_speed = clearance.speed
                logger.info(
                    f"{self.callsign}: Applied speed {clearance.speed}kt"
                )

        # Apply squawk code
        if clearance.squawk_code is not None:
            if clearance.clearance_type in (
                ClearanceType.SQUAWK,
                ClearanceType.IFR_CLEARANCE,
            ):
                aircraft.squawk_code = clearance.squawk_code
                logger.info(
                    f"{self.callsign}: Applied squawk {clearance.squawk_code}"
                )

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

        # CRITICAL: Apply TCAS maneuver to aircraft
        if alert_type == TCASAlertType.RESOLUTION_ADVISORY and self.aircraft:
            self._apply_tcas_maneuver(response, recommended)

        if self.on_tcas_alert:
            self.on_tcas_alert(response)

        return response

    def _apply_tcas_maneuver(self, response: TCASResponse, maneuver: str) -> None:
        """
        Apply TCAS RA maneuver to aircraft.

        TCAS RAs override ATC clearances temporarily.
        Standard TCAS climb/descend rates are 1500-2000 fpm.

        Args:
            response: Pilot's TCAS response
            maneuver: "CLIMB" or "DESCEND"
        """
        aircraft = self.aircraft
        if not aircraft:
            return

        # TCAS standard vertical rates
        TCAS_CLIMB_RATE = 1500  # fpm
        TCAS_DESCEND_RATE = -1500  # fpm
        TCAS_ALTITUDE_OFFSET = 1000  # feet to climb/descend

        current_alt = aircraft.state.position.altitude_msl

        if maneuver == "CLIMB":
            # Set a target altitude 1000ft above current
            target_altitude = int(current_alt + TCAS_ALTITUDE_OFFSET)
            aircraft.assigned_altitude = target_altitude
            aircraft.cleared_altitude = target_altitude
            logger.warning(
                f"{self.callsign}: TCAS RA - Climbing to {target_altitude}ft"
            )
        elif maneuver == "DESCEND":
            # Set a target altitude 1000ft below current
            target_altitude = max(1000, int(current_alt - TCAS_ALTITUDE_OFFSET))
            aircraft.assigned_altitude = target_altitude
            aircraft.cleared_altitude = target_altitude
            logger.warning(
                f"{self.callsign}: TCAS RA - Descending to {target_altitude}ft"
            )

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


# =============================================================================
# AIRCRAFT-CREW INTEGRATION (Dual-Pilot)
# =============================================================================


@dataclass
class AircraftCrewIntegration:
    """
    Integration of Aircraft entity with dual-pilot AircraftCrew.

    Links an aircraft with a two-pilot crew (Captain + First Officer)
    to coordinate clearance handling, TCAS response, and decision-making
    with PM cross-checking.

    Usage:
        aircraft = Aircraft(callsign="DAL123", ...)
        ac_crew = AircraftCrewIntegration.create(aircraft)

        # Handle clearance with PM cross-check
        result = ac_crew.process_clearance(clearance)
        if result.corrected:
            print(f"PM caught error: {result.pm_cross_check.correction}")

        # Handle TCAS with PM monitoring
        result = ac_crew.handle_tcas_encounter(encounter)
    """

    aircraft_id: str
    callsign: str
    crew: AircraftCrew

    # Reference to aircraft (optional, avoids circular deps)
    _aircraft_ref: Optional[Callable[[], "Aircraft"]] = None

    # Event callbacks
    on_clearance_processed: Optional[Callable[[Clearance, ClearanceProcessingResult], None]] = None
    on_tcas_alert: Optional[Callable[[TCASProcessingResult], None]] = None
    on_pm_correction: Optional[Callable[[str, str], None]] = None  # (error_type, correction)

    @classmethod
    def create(
        cls,
        aircraft: "Aircraft",
        captain_experience: ExperienceLevel = ExperienceLevel.CAPTAIN,
        fo_experience: ExperienceLevel = ExperienceLevel.STANDARD,
        seed: Optional[int] = None,
        captain_as_pf: bool = True,
    ) -> "AircraftCrewIntegration":
        """
        Create an AircraftCrewIntegration from an Aircraft entity.

        Args:
            aircraft: The aircraft entity
            captain_experience: Captain's experience level
            fo_experience: First Officer's experience level
            seed: Random seed for reproducibility
            captain_as_pf: Whether Captain starts as Pilot Flying

        Returns:
            AircraftCrewIntegration linking aircraft and dual-pilot crew
        """
        crew = AircraftCrew.create(
            aircraft_id=aircraft.id,
            callsign=aircraft.callsign,
            captain_experience=captain_experience,
            fo_experience=fo_experience,
            seed=seed,
            captain_as_pf=captain_as_pf,
        )

        return cls(
            aircraft_id=aircraft.id,
            callsign=aircraft.callsign,
            crew=crew,
            _aircraft_ref=lambda: aircraft,
        )

    @property
    def aircraft(self) -> Optional["Aircraft"]:
        """Get the linked aircraft if reference is set."""
        if self._aircraft_ref:
            return self._aircraft_ref()
        return None

    @property
    def captain(self) -> PilotAgent:
        """Get the Captain pilot agent."""
        return self.crew.captain

    @property
    def first_officer(self) -> PilotAgent:
        """Get the First Officer pilot agent."""
        return self.crew.first_officer

    @property
    def pilot_flying(self) -> PilotAgent:
        """Get the current Pilot Flying."""
        return self.crew.pilot_flying

    @property
    def pilot_monitoring(self) -> PilotAgent:
        """Get the current Pilot Monitoring."""
        return self.crew.pilot_monitoring

    def process_clearance(
        self,
        clearance: Clearance,
    ) -> ClearanceProcessingResult:
        """
        Process a clearance through the dual-pilot crew.

        Args:
            clearance: Clearance from ATC

        Returns:
            ClearanceProcessingResult with decision, readback, and PM cross-check
        """
        result = self.crew.process_clearance(clearance)

        if self.on_clearance_processed:
            self.on_clearance_processed(clearance, result)

        if result.corrected and self.on_pm_correction:
            self.on_pm_correction(
                result.pm_cross_check.error_type,
                result.pm_cross_check.correction,
            )

        # CRITICAL: Apply clearance to aircraft when pilot complies
        if result.decision == PilotDecision.COMPLY and self.aircraft:
            self._apply_clearance_to_aircraft(clearance)

        # Log for debugging
        logger.debug(
            f"{self.callsign}: Clearance {clearance.clearance_type.name} "
            f"-> {result.decision.name}, readback_correct={result.readback.was_correct}, "
            f"pm_corrected={result.corrected}"
        )

        return result

    def _apply_clearance_to_aircraft(self, clearance: Clearance) -> None:
        """
        Apply clearance values to the aircraft state.

        This is the critical link between pilot decisions and physics updates.
        The physics engine reads aircraft.assigned_* values to determine movement.

        Args:
            clearance: Clearance to apply
        """
        aircraft = self.aircraft
        if not aircraft:
            return

        # Apply altitude clearances
        if clearance.altitude is not None:
            if clearance.clearance_type in (
                ClearanceType.CLIMB_MAINTAIN,
                ClearanceType.DESCEND_MAINTAIN,
                ClearanceType.IFR_CLEARANCE,
            ):
                aircraft.assigned_altitude = clearance.altitude
                aircraft.cleared_altitude = clearance.altitude
                logger.info(
                    f"{self.callsign}: Applied altitude {clearance.altitude}ft"
                )

        # Apply heading clearances
        if clearance.heading is not None:
            if clearance.clearance_type in (
                ClearanceType.HEADING,
                ClearanceType.TURN,
                ClearanceType.TAKEOFF,
            ):
                aircraft.assigned_heading = clearance.heading
                logger.info(
                    f"{self.callsign}: Applied heading {clearance.heading}°"
                )

        # Apply speed clearances
        if clearance.speed is not None:
            if clearance.clearance_type == ClearanceType.SPEED:
                aircraft.assigned_speed = clearance.speed
                logger.info(
                    f"{self.callsign}: Applied speed {clearance.speed}kt"
                )

        # Apply squawk code
        if clearance.squawk_code is not None:
            if clearance.clearance_type in (
                ClearanceType.SQUAWK,
                ClearanceType.IFR_CLEARANCE,
            ):
                aircraft.squawk_code = clearance.squawk_code
                logger.info(
                    f"{self.callsign}: Applied squawk {clearance.squawk_code}"
                )

    def handle_tcas_encounter(
        self,
        encounter: TCASEncounter,
    ) -> TCASProcessingResult:
        """
        Handle a TCAS encounter through the dual-pilot crew.

        Args:
            encounter: TCAS encounter from TCASPerformanceModel

        Returns:
            TCASProcessingResult with response and PM monitoring result
        """
        result = self.crew.handle_tcas_encounter(encounter)

        # CRITICAL: Apply TCAS maneuver to aircraft
        if encounter.alert_type == TCASAlertType.RESOLUTION_ADVISORY and self.aircraft:
            recommended = encounter.recommended_maneuver or "CLIMB"
            self._apply_tcas_maneuver(result.response, recommended)

        if self.on_tcas_alert:
            self.on_tcas_alert(result)

        if result.corrected and self.on_pm_correction:
            self.on_pm_correction("tcas", result.pm_callout)

        return result

    def _apply_tcas_maneuver(self, response: TCASResponse, maneuver: str) -> None:
        """
        Apply TCAS RA maneuver to aircraft.

        TCAS RAs override ATC clearances temporarily.
        Standard TCAS climb/descend rates are 1500-2000 fpm.

        Args:
            response: Pilot's TCAS response
            maneuver: "CLIMB" or "DESCEND"
        """
        aircraft = self.aircraft
        if not aircraft:
            return

        # TCAS standard vertical rates
        TCAS_ALTITUDE_OFFSET = 1000  # feet to climb/descend

        current_alt = aircraft.state.position.altitude_msl

        if maneuver == "CLIMB":
            # Set a target altitude 1000ft above current
            target_altitude = int(current_alt + TCAS_ALTITUDE_OFFSET)
            aircraft.assigned_altitude = target_altitude
            aircraft.cleared_altitude = target_altitude
            logger.warning(
                f"{self.callsign}: TCAS RA - Climbing to {target_altitude}ft"
            )
        elif maneuver == "DESCEND":
            # Set a target altitude 1000ft below current
            target_altitude = max(1000, int(current_alt - TCAS_ALTITUDE_OFFSET))
            aircraft.assigned_altitude = target_altitude
            aircraft.cleared_altitude = target_altitude
            logger.warning(
                f"{self.callsign}: TCAS RA - Descending to {target_altitude}ft"
            )

    def assess_weather(
        self,
        weather_state: WeatherState,
    ) -> Optional[dict]:
        """
        Assess weather (PF handles weather awareness).

        Args:
            weather_state: Current weather conditions

        Returns:
            Deviation request if needed, None otherwise
        """
        pf = self.crew.pilot_flying

        request_type = pf.assess_weather(weather_state)

        if request_type:
            request = pf.request_weather_deviation(
                deviation_type=request_type,
                direction="LEFT" if pf.sampler.sample_bernoulli(0.5) else "RIGHT",
                distance_nm=20.0,
            )
            return request

        return None

    def swap_duties(self) -> None:
        """Swap PF/PM roles between Captain and FO."""
        self.crew.swap_duties()

    def update_crew_fatigue(self) -> None:
        """Sync fatigue from CrewDutyState to both pilots."""
        self.crew.update_fatigue_from_crew_state()

    def update_duty_time(self, duty_hours: float) -> None:
        """Update both pilots' fatigue based on duty time."""
        self.crew.captain.update_fatigue(duty_hours)
        self.crew.first_officer.update_fatigue(duty_hours)

    def get_statistics(self) -> dict:
        """Get crew statistics including cross-check metrics."""
        return self.crew.get_statistics()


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

    # Separation and sequencing references
    _separation_manager: Optional[SeparationManager] = None
    _arrival_sequencer: Optional[ArrivalSequencer] = None
    _departure_sequencer: Optional[DepartureSequencer] = None

    # Event callbacks
    on_clearance_issued: Optional[Callable[[str, Clearance], None]] = None
    on_request_decision: Optional[Callable[[PilotRequest, RequestDecision], None]] = None
    on_handoff_initiated: Optional[Callable[[str, str], None]] = None
    on_separation_conflict: Optional[Callable[[str, str, ConflictSeverity], None]] = None
    on_sequence_update: Optional[Callable[[str, SequenceEntry], None]] = None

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
        check_separation: bool = True,
    ) -> Optional[tuple[PilotDecision, ReadbackResult]]:
        """
        Issue a clearance to an aircraft and process pilot response.

        By default, checks separation before issuing the clearance to prevent
        conflicts. Set check_separation=False only for emergency clearances.

        Args:
            callsign: Target aircraft
            clearance: Clearance to issue
            check_separation: Whether to verify separation (default True)

        Returns:
            (pilot_decision, readback) tuple or None if aircraft not tracked
            or clearance rejected due to separation conflict
        """
        if callsign not in self.aircraft_pilots:
            logger.warning(f"{self.position_id}: Aircraft {callsign} not tracked")
            return None

        # Check separation before issuing clearance (if manager available)
        if check_separation and self._separation_manager:
            sep_result = self.check_separation_for_clearance(callsign, clearance)
            if not sep_result.is_safe:
                logger.warning(
                    f"{self.position_id}: Clearance to {callsign} rejected - "
                    f"would violate separation with: {sep_result.conflicting_aircraft}"
                )
                # Notify via callback
                if self.on_separation_conflict:
                    for conflict in sep_result.conflicts:
                        self.on_separation_conflict(
                            conflict.aircraft1,
                            conflict.aircraft2,
                            conflict.severity,
                        )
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

    # =========================================================================
    # SEPARATION AND SEQUENCING INTEGRATION
    # =========================================================================

    def set_separation_manager(self, manager: SeparationManager) -> None:
        """Set reference to separation manager for separation-aware clearances."""
        self._separation_manager = manager

    def set_sequencers(
        self,
        arrival: Optional[ArrivalSequencer],
        departure: Optional[DepartureSequencer],
    ) -> None:
        """Set references to arrival and departure sequencers."""
        self._arrival_sequencer = arrival
        self._departure_sequencer = departure

    def check_separation_for_clearance(
        self,
        callsign: str,
        clearance: Clearance,
    ) -> SeparationCheckResult:
        """
        Check if a proposed clearance would maintain separation.

        This is the key method for separation-aware decision making.
        Called before issuing altitude, heading, or speed clearances.

        When geometric CD is available, uses analytical CPA for accurate
        time-to-conflict predictions. Otherwise falls back to discrete
        time-stepping.

        Args:
            callsign: Aircraft receiving the clearance
            clearance: Proposed clearance to check

        Returns:
            SeparationCheckResult indicating if clearance is safe
        """
        if not self._separation_manager:
            return SeparationCheckResult(is_safe=True)

        aircraft_pilot = self.aircraft_pilots.get(callsign)
        if not aircraft_pilot or not aircraft_pilot.aircraft:
            return SeparationCheckResult(is_safe=True)

        aircraft = aircraft_pilot.aircraft
        conflicts: list[SeparationState] = []
        predictions: list[ConflictPrediction] = []
        notes: list[str] = []

        # Check separation with all other tracked aircraft
        for other_callsign, other_pilot in self.aircraft_pilots.items():
            if other_callsign == callsign or not other_pilot.aircraft:
                continue

            # Check current separation
            sep_state = self._separation_manager.check_separation(
                aircraft, other_pilot.aircraft
            )

            if not sep_state.is_separated:
                conflicts.append(sep_state)
                notes.append(
                    f"Current conflict with {other_callsign}: "
                    f"{sep_state.lateral_nm:.1f}nm lateral, "
                    f"{sep_state.vertical_ft:.0f}ft vertical"
                )

            # Use geometric analysis if available for better CPA prediction
            if self._separation_manager.geometric_cd:
                geom_result = self._separation_manager.get_geometric_analysis(
                    aircraft, other_pilot.aircraft
                )
                if geom_result:
                    from atcsim.atc.geometric_cd import ConflictState
                    # Check for imminent or active conflicts
                    if geom_result.state in (
                        ConflictState.IMMINENT,
                        ConflictState.ACTIVE,
                        ConflictState.CRITICAL,
                    ):
                        # Convert to prediction for consistency
                        prediction = self._separation_manager.predict_conflict(
                            aircraft, other_pilot.aircraft
                        )
                        if prediction:
                            predictions.append(prediction)
                        notes.append(
                            f"Geometric CD: {geom_result.state.name} conflict with {other_callsign}, "
                            f"CPA {geom_result.cpa.horizontal_miss_nm:.2f}nm in {geom_result.cpa.time_to_cpa_sec:.0f}s"
                        )
                        # Add tau info if TCAS triggered
                        if geom_result.tau and geom_result.tau.ra_triggered:
                            notes.append(
                                f"TCAS RA triggered for {other_callsign} (tau={geom_result.tau.tau_horizontal_sec:.0f}s)"
                            )
                    elif geom_result.state == ConflictState.PREDICTED:
                        prediction = self._separation_manager.predict_conflict(
                            aircraft, other_pilot.aircraft
                        )
                        if prediction:
                            predictions.append(prediction)
                            notes.append(
                                f"Predicted conflict with {other_callsign}: "
                                f"CPA {geom_result.cpa.horizontal_miss_nm:.2f}nm in {geom_result.cpa.time_to_cpa_sec:.0f}s"
                            )
            else:
                # Fallback: use prediction without geometric analysis
                prediction = self._separation_manager.predict_conflict(
                    aircraft, other_pilot.aircraft
                )
                if prediction and prediction.severity in (
                    ConflictSeverity.WARNING,
                    ConflictSeverity.CAUTION,
                ):
                    predictions.append(prediction)
                    notes.append(
                        f"Predicted conflict with {other_callsign} in "
                        f"{prediction.time_to_cpa_sec:.0f}s"
                    )

        # Clearance is safe if no current conflicts and no severe predictions
        is_safe = len(conflicts) == 0 and all(
            p.severity in (ConflictSeverity.NONE, ConflictSeverity.ADVISORY)
            for p in predictions
        )

        return SeparationCheckResult(
            is_safe=is_safe,
            conflicts=conflicts,
            predictions=predictions,
            notes=notes,
        )

    def get_conflicts_involving(self, callsign: str) -> list[SeparationState]:
        """
        Get all current conflicts involving an aircraft.

        Args:
            callsign: Aircraft to check

        Returns:
            List of SeparationState for conflicts involving this aircraft
        """
        if not self._separation_manager:
            return []

        aircraft_pilot = self.aircraft_pilots.get(callsign)
        if not aircraft_pilot or not aircraft_pilot.aircraft:
            return []

        conflicts = []
        for other_callsign, other_pilot in self.aircraft_pilots.items():
            if other_callsign == callsign or not other_pilot.aircraft:
                continue

            sep_state = self._separation_manager.check_separation(
                aircraft_pilot.aircraft, other_pilot.aircraft
            )
            if sep_state.severity in (
                ConflictSeverity.WARNING,
                ConflictSeverity.VIOLATION,
            ):
                conflicts.append(sep_state)

        return conflicts

    def get_sequencing_context(self, callsign: str) -> Optional[SequencingContext]:
        """
        Get sequencing information for an aircraft.

        Args:
            callsign: Aircraft to query

        Returns:
            SequencingContext with sequence position and delays, or None
        """
        # Check arrival sequence
        if self._arrival_sequencer:
            entry = self._arrival_sequencer.get_entry(callsign)
            if entry:
                delay = self._arrival_sequencer.get_delay(callsign)
                return SequencingContext(
                    callsign=callsign,
                    is_arrival=True,
                    sequence_entry=entry,
                    position_in_sequence=entry.sequence_number,
                    estimated_delay_minutes=delay if delay else 0.0,
                    required_spacing_nm=entry.spacing_nm,
                    preceding_aircraft=entry.preceding_callsign,
                )

        # Check departure sequence
        if self._departure_sequencer:
            entry = self._departure_sequencer.get_entry(callsign)
            if entry:
                return SequencingContext(
                    callsign=callsign,
                    is_arrival=False,
                    sequence_entry=entry,
                    position_in_sequence=entry.sequence_number,
                    required_spacing_nm=entry.spacing_nm,
                    preceding_aircraft=entry.preceding_callsign,
                )

        return None

    def issue_clearance_to_with_separation_check(
        self,
        callsign: str,
        clearance: Clearance,
        skip_separation_check: bool = False,
    ) -> Optional[tuple[PilotDecision, ReadbackResult]]:
        """
        Issue a clearance with separation verification.

        DEPRECATED: Use issue_clearance_to() directly - it now includes
        separation checking by default. This method exists for backward
        compatibility.

        Args:
            callsign: Target aircraft
            clearance: Clearance to issue
            skip_separation_check: Skip separation check (for emergency)

        Returns:
            (pilot_decision, readback) tuple or None if failed/rejected
        """
        # Delegate to issue_clearance_to with appropriate flag
        return self.issue_clearance_to(
            callsign, clearance, check_separation=not skip_separation_check
        )


# =============================================================================
# SIMULATION COORDINATOR
# =============================================================================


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

    # Separation and sequencing systems
    separation_manager: Optional[SeparationManager] = None
    arrival_sequencer: Optional[ArrivalSequencer] = None
    departure_sequencer: Optional[DepartureSequencer] = None
    flow_manager: Optional[FlowManager] = None

    # Crew scheduling (Part 117 compliance)
    crew_scheduler: Optional[CrewScheduler] = None

    # Airport configuration (for sequencers)
    airport_icao: str = ""
    runways: list[str] = field(default_factory=list)

    # Simulation state
    current_time: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    simulation_hours: float = 0.0

    # Event log
    events: list[dict] = field(default_factory=list)

    # Active TCAS encounters tracking (pair_key -> TCASEncounter)
    # pair_key is "{callsign1}:{callsign2}" sorted alphabetically
    active_tcas_encounters: dict[str, TCASEncounter] = field(default_factory=dict)

    # Callbacks
    on_weather_change: Optional[Callable[[WeatherState], None]] = None
    on_equipment_failure: Optional[Callable[[EquipmentState], None]] = None
    on_tcas_encounter: Optional[Callable[[str, str, TCASEncounter], None]] = None
    on_conflict_detected: Optional[Callable[[ConflictPrediction], None]] = None
    on_separation_violation: Optional[Callable[[SeparationState], None]] = None
    on_sequence_change: Optional[Callable[[str, SequenceEntry], None]] = None
    on_crew_fatigue: Optional[Callable[[str, str, float], None]] = None  # (crew_id, name, fdp_remaining)

    def __post_init__(self) -> None:
        """Initialize default models if not provided."""
        if self.weather_model is None:
            self.weather_model = WeatherTransitionModel()
        if self.equipment_model is None:
            self.equipment_model = EquipmentFailureModel()
        if self.tcas_model is None:
            self.tcas_model = TCASPerformanceModel()
        if self.crew_scheduler is None:
            self.crew_scheduler = CrewScheduler()

    def add_aircraft(self, aircraft_pilot: AircraftPilot) -> None:
        """Add an aircraft to the simulation."""
        self.aircraft_pilots[aircraft_pilot.callsign] = aircraft_pilot

        # Add to separation manager if available
        if self.separation_manager and aircraft_pilot.aircraft:
            self.separation_manager.add_aircraft(aircraft_pilot.aircraft)

    def remove_aircraft(self, callsign: str) -> Optional[AircraftPilot]:
        """Remove an aircraft from the simulation."""
        # Remove from separation manager
        if self.separation_manager:
            self.separation_manager.remove_aircraft(callsign)

        return self.aircraft_pilots.pop(callsign, None)

    def add_controller(self, controller: FacilityController) -> None:
        """Add a controller to the simulation with separation/sequencing wiring."""
        self.controllers[controller.position_id] = controller

        # Wire up separation and sequencing references
        if self.separation_manager:
            controller.set_separation_manager(self.separation_manager)
        if self.arrival_sequencer or self.departure_sequencer:
            controller.set_sequencers(
                self.arrival_sequencer,
                self.departure_sequencer,
            )

    def remove_controller(self, position_id: str) -> Optional[FacilityController]:
        """Remove a controller from the simulation."""
        return self.controllers.pop(position_id, None)

    def step(self, dt: float = 1.0) -> list[dict]:
        """
        Advance simulation by dt seconds.

        Processes:
        1. Weather transitions
        2. Equipment state changes
        3. Separation monitoring and conflict detection
        4. Sequencing updates
        5. TCAS encounters for proximate aircraft
        6. Updates fatigue for all agents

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

        # 3. Separation monitoring and conflict detection
        separation_events = self._step_separation(dt)
        step_events.extend(separation_events)

        # 4. Sequencing updates
        sequencing_events = self._step_sequencing(dt)
        step_events.extend(sequencing_events)

        # 5. TCAS encounters - check for close conflicts and generate encounters
        tcas_events = self._step_tcas(dt)
        step_events.extend(tcas_events)

        # 6. Crew scheduling updates (Part 117 compliance)
        crew_events = self._step_crew_scheduling(dt)
        step_events.extend(crew_events)

        # 7. Update fatigue for all agents
        for aircraft_pilot in self.aircraft_pilots.values():
            aircraft_pilot.update_duty_time(self.simulation_hours)

        for controller in self.controllers.values():
            controller.update_duty_time()

        # Store events
        self.events.extend(step_events)

        return step_events

    def _step_separation(self, dt: float) -> list[dict]:
        """
        Check separations and generate conflict events.

        Args:
            dt: Time step in seconds

        Returns:
            List of separation-related events
        """
        events = []
        if not self.separation_manager:
            return events

        # Check all current separations and get conflicts
        try:
            conflicts = self.separation_manager.get_conflicts()
        except Exception as e:
            logger.warning(f"Error getting conflicts: {e}")
            return events

        for conflict in conflicts:
            events.append({
                "type": "separation_conflict",
                "aircraft1": conflict.aircraft1,
                "aircraft2": conflict.aircraft2,
                "severity": conflict.severity.name,
                "lateral_nm": conflict.lateral_nm,
                "vertical_ft": conflict.vertical_ft,
                "time": self.simulation_hours,
            })

            # Notify via callback
            if self.on_separation_violation:
                self.on_separation_violation(conflict)

            # Notify relevant controllers
            self._notify_controllers_of_conflict(conflict)

        # Check for predicted conflicts
        try:
            predictions = self.separation_manager.predict_all_conflicts()
        except Exception as e:
            logger.warning(f"Error predicting conflicts: {e}")
            return events

        for prediction in predictions:
            if prediction.severity in (
                ConflictSeverity.WARNING,
                ConflictSeverity.CAUTION,
            ):
                events.append({
                    "type": "conflict_prediction",
                    "aircraft1": prediction.aircraft1,
                    "aircraft2": prediction.aircraft2,
                    "severity": prediction.severity.name,
                    "time_to_cpa_sec": prediction.time_to_cpa_sec,
                    "time": self.simulation_hours,
                })

                if self.on_conflict_detected:
                    self.on_conflict_detected(prediction)

        return events

    def _step_sequencing(self, dt: float) -> list[dict]:
        """
        Update sequences and generate sequencing events.

        Args:
            dt: Time step in seconds

        Returns:
            List of sequencing-related events
        """
        events = []

        # Update arrival sequence positions
        if self.arrival_sequencer:
            for callsign, ac_pilot in self.aircraft_pilots.items():
                if ac_pilot.aircraft:
                    try:
                        # Get aircraft position and groundspeed
                        aircraft = ac_pilot.aircraft
                        if hasattr(aircraft, 'state') and aircraft.state:
                            position = getattr(aircraft.state, 'position', None)
                            groundspeed = getattr(
                                aircraft.state, 'ground_speed',
                                getattr(aircraft.state, 'groundspeed', 250)
                            )
                            if position:
                                self.arrival_sequencer.update_position(
                                    callsign, position, groundspeed
                                )
                    except Exception as e:
                        logger.debug(f"Error updating arrival position for {callsign}: {e}")

        return events

    def _step_tcas(self, dt: float) -> list[dict]:
        """
        Generate TCAS encounters for proximate aircraft.

        Uses separation manager and geometric conflict detection to identify
        aircraft pairs that should trigger TCAS alerts. When aircraft are
        close enough, creates TCAS encounters and invokes pilot responses.

        TCAS thresholds (simplified):
        - TA: ~35-48 seconds to CPA (or ~6nm horizontal)
        - RA: ~15-35 seconds to CPA (depending on altitude)

        Args:
            dt: Time step in seconds

        Returns:
            List of TCAS-related events
        """
        events = []
        if not self.tcas_model or not self.separation_manager:
            return events

        # Check current conflicts for TCAS triggers
        try:
            conflicts = self.separation_manager.get_conflicts()
        except Exception as e:
            logger.debug(f"Error getting conflicts for TCAS: {e}")
            return events

        for conflict in conflicts:
            # Generate pair key (sorted for consistency)
            callsigns = sorted([conflict.aircraft1, conflict.aircraft2])
            pair_key = f"{callsigns[0]}:{callsigns[1]}"

            # Skip if already processing this pair
            if pair_key in self.active_tcas_encounters:
                encounter = self.active_tcas_encounters[pair_key]
                if not encounter.is_terminal:
                    continue
                else:
                    # Clean up resolved encounters
                    del self.active_tcas_encounters[pair_key]

            # Check if this conflict warrants TCAS
            # CRITICAL or VIOLATION severity = TCAS RA trigger
            if conflict.severity not in (ConflictSeverity.CRITICAL, ConflictSeverity.VIOLATION):
                continue

            # Get both aircraft pilots
            ac1_pilot = self.aircraft_pilots.get(conflict.aircraft1)
            ac2_pilot = self.aircraft_pilots.get(conflict.aircraft2)

            if not ac1_pilot or not ac2_pilot:
                continue
            if not ac1_pilot.aircraft or not ac2_pilot.aircraft:
                continue

            # Determine relative altitude for maneuver recommendation
            alt1 = ac1_pilot.aircraft.state.position.altitude_msl
            alt2 = ac2_pilot.aircraft.state.position.altitude_msl
            relative_alt = alt2 - alt1  # Positive = intruder above

            # Create TCAS encounter
            encounter = self.tcas_model.create_encounter(
                encounter_id=f"tcas_{pair_key}_{self.simulation_hours:.2f}",
                is_genuine_threat=True,
            )

            # Set encounter properties
            encounter.state = TCASState.RA_ACTIVE
            encounter.alert_type = TCASAlertType.RESOLUTION_ADVISORY
            encounter.intruder_relative_altitude = relative_alt

            # Determine recommended maneuvers (coordinated)
            # Aircraft 1 climbs if intruder is above, aircraft 2 descends
            if relative_alt > 0:
                # Intruder (ac2) is above, so ac1 should descend, ac2 should climb
                maneuver1 = "DESCEND"
                maneuver2 = "CLIMB"
            else:
                # Intruder (ac2) is below, so ac1 should climb, ac2 should descend
                maneuver1 = "CLIMB"
                maneuver2 = "DESCEND"

            # Store encounter
            self.active_tcas_encounters[pair_key] = encounter

            # Generate events for both aircraft
            logger.warning(
                f"TCAS RA: {conflict.aircraft1} vs {conflict.aircraft2}, "
                f"lateral={conflict.lateral_nm:.1f}nm, vertical={conflict.vertical_ft:.0f}ft"
            )

            # Invoke pilot responses
            try:
                # Create encounter for ac1 (with appropriate maneuver)
                encounter1 = TCASEncounter(
                    encounter_id=f"{encounter.encounter_id}_1",
                    state=TCASState.RA_ACTIVE,
                    alert_type=TCASAlertType.RESOLUTION_ADVISORY,
                    recommended_maneuver=maneuver1,
                    intruder_relative_altitude=relative_alt,
                    is_genuine_threat=True,
                )
                response1 = ac1_pilot.handle_tcas_encounter(encounter1)

                events.append({
                    "type": "tcas_ra",
                    "aircraft": conflict.aircraft1,
                    "intruder": conflict.aircraft2,
                    "maneuver": maneuver1,
                    "response": response1.response.name if response1 else "UNKNOWN",
                    "time": self.simulation_hours,
                })

                # Create encounter for ac2 (with coordinated maneuver)
                encounter2 = TCASEncounter(
                    encounter_id=f"{encounter.encounter_id}_2",
                    state=TCASState.RA_ACTIVE,
                    alert_type=TCASAlertType.RESOLUTION_ADVISORY,
                    recommended_maneuver=maneuver2,
                    intruder_relative_altitude=-relative_alt,
                    is_genuine_threat=True,
                )
                response2 = ac2_pilot.handle_tcas_encounter(encounter2)

                events.append({
                    "type": "tcas_ra",
                    "aircraft": conflict.aircraft2,
                    "intruder": conflict.aircraft1,
                    "maneuver": maneuver2,
                    "response": response2.response.name if response2 else "UNKNOWN",
                    "time": self.simulation_hours,
                })

                # Notify via callback
                if self.on_tcas_encounter:
                    self.on_tcas_encounter(
                        conflict.aircraft1, conflict.aircraft2, encounter
                    )

            except Exception as e:
                logger.error(f"Error processing TCAS encounter: {e}")

        # Also check predicted conflicts with short time to CPA
        try:
            predictions = self.separation_manager.predict_all_conflicts()
        except Exception as e:
            logger.debug(f"Error predicting conflicts for TCAS: {e}")
            return events

        for prediction in predictions:
            # Only trigger TCAS for imminent conflicts (< 40 seconds to CPA)
            if prediction.time_to_cpa_sec is None or prediction.time_to_cpa_sec > 40:
                continue

            callsigns = sorted([prediction.aircraft1, prediction.aircraft2])
            pair_key = f"{callsigns[0]}:{callsigns[1]}"

            # Skip if already tracking this pair
            if pair_key in self.active_tcas_encounters:
                continue

            # Get pilots and check if both are airborne
            ac1_pilot = self.aircraft_pilots.get(prediction.aircraft1)
            ac2_pilot = self.aircraft_pilots.get(prediction.aircraft2)

            if not ac1_pilot or not ac2_pilot:
                continue
            if not ac1_pilot.aircraft or not ac2_pilot.aircraft:
                continue

            # Skip ground aircraft
            alt1 = ac1_pilot.aircraft.state.position.altitude_msl
            alt2 = ac2_pilot.aircraft.state.position.altitude_msl
            if alt1 < 500 or alt2 < 500:  # Below 500ft AGL, likely on ground
                continue

            # Create Traffic Advisory for predicted conflicts (not full RA)
            relative_alt = alt2 - alt1

            events.append({
                "type": "tcas_ta",
                "aircraft": prediction.aircraft1,
                "intruder": prediction.aircraft2,
                "time_to_cpa_sec": prediction.time_to_cpa_sec,
                "severity": prediction.severity.name,
                "time": self.simulation_hours,
            })

            logger.info(
                f"TCAS TA: {prediction.aircraft1} vs {prediction.aircraft2}, "
                f"time_to_CPA={prediction.time_to_cpa_sec:.0f}s"
            )

        return events

    def _step_crew_scheduling(self, dt: float) -> list[dict]:
        """
        Update crew scheduling and check for fatigue issues.

        Implements Part 117 compliance monitoring:
        - Updates crew time tracking
        - Monitors FDP (Flight Duty Period) limits
        - Generates events for crew nearing limits

        Args:
            dt: Time step in seconds

        Returns:
            List of crew scheduling events
        """
        events = []
        if not self.crew_scheduler:
            return events

        # Update crew scheduler time
        self.crew_scheduler.update_time(self.current_time)

        # Check each registered crew member
        for crew in self.crew_scheduler.get_all_crew():
            # Calculate remaining FDP (Flight Duty Period)
            # Part 117 FDP limits vary from 9-14 hours based on start time and segments
            fdp_limit_hours = 12.0  # Simplified - actual varies by acclimation and start time
            fdp_used_hours = crew.duty_time_minutes / 60.0
            fdp_remaining_hours = max(0, fdp_limit_hours - fdp_used_hours)

            # Check for fatigue warnings
            if fdp_remaining_hours < 2.0 and crew.status == CrewStatus.ON_DUTY:
                events.append({
                    "type": "crew_fatigue_warning",
                    "crew_id": crew.crew_id,
                    "name": crew.name,
                    "fdp_remaining_hours": fdp_remaining_hours,
                    "status": crew.status.name,
                    "time": self.simulation_hours,
                })

                logger.warning(
                    f"Crew {crew.name} ({crew.crew_id}): "
                    f"FDP warning - {fdp_remaining_hours:.1f}h remaining"
                )

                # Notify via callback
                if self.on_crew_fatigue:
                    self.on_crew_fatigue(crew.crew_id, crew.name, fdp_remaining_hours)

            # Check for exceeded limits (Part 117 violation)
            if fdp_remaining_hours <= 0 and crew.status == CrewStatus.ON_DUTY:
                events.append({
                    "type": "crew_fdp_exceeded",
                    "crew_id": crew.crew_id,
                    "name": crew.name,
                    "fdp_used_hours": fdp_used_hours,
                    "severity": "CRITICAL",
                    "time": self.simulation_hours,
                })

                logger.error(
                    f"Part 117 VIOLATION: Crew {crew.name} ({crew.crew_id}) "
                    f"exceeded FDP limit - {fdp_used_hours:.1f}h on duty"
                )

        return events

    def _notify_controllers_of_conflict(self, conflict: SeparationState) -> None:
        """
        Notify relevant controllers of a separation conflict.

        Enriches alerts with geometric CD data (CPA, tau) when available.

        Args:
            conflict: The separation conflict to notify about
        """
        # Get geometric analysis if available
        conflict_result = None
        cpa_time_sec = None
        cpa_horizontal_nm = None
        cpa_vertical_ft = None
        tau_ra_triggered = False

        if self.separation_manager and self.separation_manager.geometric_cd:
            ac1_pilot = self.aircraft_pilots.get(conflict.aircraft1)
            ac2_pilot = self.aircraft_pilots.get(conflict.aircraft2)
            if ac1_pilot and ac2_pilot and ac1_pilot.aircraft and ac2_pilot.aircraft:
                try:
                    conflict_result = self.separation_manager.get_geometric_analysis(
                        ac1_pilot.aircraft, ac2_pilot.aircraft
                    )
                    if conflict_result:
                        cpa_time_sec = conflict_result.cpa.time_to_cpa_sec
                        cpa_horizontal_nm = conflict_result.cpa.horizontal_miss_nm
                        cpa_vertical_ft = conflict_result.cpa.vertical_miss_ft
                        if conflict_result.tau:
                            tau_ra_triggered = conflict_result.tau.ra_triggered
                except Exception as e:
                    logger.debug(f"Error getting geometric analysis: {e}")

        for controller in self.controllers.values():
            # Check if controller is tracking either aircraft
            if (conflict.aircraft1 in controller.aircraft_pilots or
                    conflict.aircraft2 in controller.aircraft_pilots):
                # Create and queue safety alert with geometric CD data
                try:
                    alert = SafetyAlert(
                        alert_type=AlertType.CA,
                        severity=(
                            AlertSeverity.CRITICAL
                            if conflict.severity == ConflictSeverity.VIOLATION
                            else AlertSeverity.WARNING
                        ),
                        callsign=conflict.aircraft1,
                        conflict_callsign=conflict.aircraft2,
                        horizontal_distance_nm=conflict.lateral_nm,
                        vertical_distance_ft=conflict.vertical_ft,
                        time_to_conflict_seconds=conflict.time_to_conflict_sec,
                        # Geometric CD data
                        conflict_result=conflict_result,
                        cpa_time_sec=cpa_time_sec,
                        cpa_horizontal_nm=cpa_horizontal_nm,
                        cpa_vertical_ft=cpa_vertical_ft,
                        tau_ra_triggered=tau_ra_triggered,
                    )
                    controller.controller.queue_safety_alert(alert)
                except Exception as e:
                    logger.warning(f"Error creating safety alert: {e}")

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
    airport_icao: str = "",
    runways: Optional[list[str]] = None,
    enable_separation: bool = True,
    enable_sequencing: bool = True,
) -> SimulationCoordinator:
    """
    Create a new simulation coordinator with default models.

    Args:
        seed: Random seed for reproducibility
        airport_icao: Airport ICAO code for sequencing (e.g., "KJFK")
        runways: List of runways for sequencing (e.g., ["04L", "04R", "31L", "31R"])
        enable_separation: Enable separation monitoring
        enable_sequencing: Enable arrival/departure sequencing

    Returns:
        Configured SimulationCoordinator with separation and sequencing
    """
    from atcsim.core.probabilistic import ProbabilisticSampler

    sampler = ProbabilisticSampler(seed=seed) if seed else None

    weather_model = WeatherTransitionModel(sampler=sampler)
    equipment_model = EquipmentFailureModel(sampler=sampler)
    tcas_model = TCASPerformanceModel(sampler=sampler)

    # Create separation manager
    separation_manager = None
    if enable_separation:
        separation_manager = SeparationManager(is_terminal=True)

    # Create sequencers if airport configured
    arrival_sequencer = None
    departure_sequencer = None
    flow_manager = None

    if enable_sequencing and airport_icao and runways:
        arrival_sequencer = ArrivalSequencer(
            airport_icao,
            runways,
            separation_manager,
        )
        departure_sequencer = DepartureSequencer(
            airport_icao,
            runways,
            separation_manager,
        )
        flow_manager = FlowManager(
            airport_icao,
            arrival_sequencer,
            departure_sequencer,
        )

    return SimulationCoordinator(
        weather_model=weather_model,
        equipment_model=equipment_model,
        tcas_model=tcas_model,
        separation_manager=separation_manager,
        arrival_sequencer=arrival_sequencer,
        departure_sequencer=departure_sequencer,
        flow_manager=flow_manager,
        airport_icao=airport_icao,
        runways=runways or [],
    )
