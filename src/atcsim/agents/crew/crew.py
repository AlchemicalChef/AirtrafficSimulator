"""
AircraftCrew - Dual-pilot crew with Captain and First Officer.

Models the interaction between Captain (PIC) and First Officer (SIC)
with Pilot Flying (PF) and Pilot Monitoring (PM) role assignments.

The crew provides a safety layer through cross-checking where PM
monitors PF actions and catches errors.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Optional, Callable, TYPE_CHECKING

from atcsim.core.probabilistic import ProbabilisticSampler, get_sampler
from atcsim.agents.human_factors import (
    ExperienceLevel,
    FatigueLevel,
    WorkloadState,
)
from atcsim.agents.crew.role import CrewRole, PilotDuty, default_duty_for_role
from atcsim.agents.crew.cross_check import CrossCheckHandler, CrossCheckResult
from atcsim.agents.crew.coordination import (
    CrewCoordinationHandler,
    ChallengeResult,
    GoAroundCoordination,
)
from atcsim.agents.pilot.clearance import PilotDecision, ReadbackResult
from atcsim.agents.pilot.tcas import TCASResponse
from atcsim.entities.clearance import Clearance

if TYPE_CHECKING:
    from atcsim.agents.pilot.core import PilotAgent
    from atcsim.agents.crew_scheduling import CrewDutyState
    from atcsim.atc.tcas_model import TCASEncounter


logger = logging.getLogger(__name__)


@dataclass
class ClearanceProcessingResult:
    """
    Result of dual-pilot clearance processing.

    Attributes:
        decision: PF's compliance decision
        readback: PF's readback result
        pm_cross_check: PM's cross-check result (if error detected)
        corrected: Whether PM corrected an error
        final_readback_correct: Final correctness after PM cross-check
    """

    decision: PilotDecision
    readback: ReadbackResult
    pm_cross_check: Optional[CrossCheckResult] = None
    corrected: bool = False
    final_readback_correct: bool = True


@dataclass
class TCASProcessingResult:
    """
    Result of dual-pilot TCAS response.

    Attributes:
        response: PF's TCAS response
        pm_cross_check: PM's cross-check result (if error detected)
        pm_callout: PM's verbal callout (if any)
        corrected: Whether PM corrected the response
        final_maneuver: Final maneuver after PM intervention
    """

    response: TCASResponse
    pm_cross_check: Optional[CrossCheckResult] = None
    pm_callout: Optional[str] = None
    corrected: bool = False
    final_maneuver: Optional[str] = None


@dataclass
class AircraftCrew:
    """
    Dual-pilot crew for an aircraft.

    Provides the key safety layer of cross-checking between Pilot Flying
    and Pilot Monitoring. PM catches errors made by PF with high probability.

    Usage:
        crew = AircraftCrew.create(aircraft, ExperienceLevel.CAPTAIN, ExperienceLevel.STANDARD)

        # Process clearance with cross-check
        result = crew.process_clearance(clearance)
        if result.corrected:
            print(f"PM caught error: {result.pm_cross_check.correction}")

        # Handle TCAS with PM monitoring
        result = crew.handle_tcas_encounter(encounter)
        if result.pm_callout:
            print(f"PM callout: {result.pm_callout}")

        # Swap PF/PM duties for next leg
        crew.swap_duties()
    """

    aircraft_id: str
    callsign: str

    # Crew members
    captain: "PilotAgent"
    first_officer: "PilotAgent"

    # Role assignments (which role is PF)
    captain_duty: PilotDuty = PilotDuty.PILOT_FLYING

    # Handlers
    _cross_check_handler: CrossCheckHandler = field(default=None, repr=False)
    _coordination_handler: CrewCoordinationHandler = field(default=None, repr=False)

    # Crew scheduling link (for independent fatigue tracking)
    captain_crew_state: Optional["CrewDutyState"] = None
    first_officer_crew_state: Optional["CrewDutyState"] = None

    # Statistics
    cross_checks_total: int = 0
    errors_caught: int = 0
    errors_missed: int = 0

    def __post_init__(self) -> None:
        """Initialize handlers after dataclass creation."""
        if self._cross_check_handler is None:
            # PM performs cross-checks
            pm = self.pilot_monitoring
            self._cross_check_handler = CrossCheckHandler(
                pm_callsign=pm.callsign,
                sampler=pm.sampler,
                experience=pm.experience,
                fatigue=pm.fatigue,
                workload=pm.workload,
            )

        if self._coordination_handler is None:
            self._coordination_handler = CrewCoordinationHandler(
                captain_callsign=self.captain.callsign,
                fo_callsign=self.first_officer.callsign,
                sampler=self.captain.sampler,
                captain_experience=self.captain.experience,
                fo_experience=self.first_officer.experience,
            )

    @property
    def pilot_flying(self) -> "PilotAgent":
        """Get the Pilot Flying (PF)."""
        if self.captain_duty == PilotDuty.PILOT_FLYING:
            return self.captain
        return self.first_officer

    @property
    def pilot_monitoring(self) -> "PilotAgent":
        """Get the Pilot Monitoring (PM)."""
        if self.captain_duty == PilotDuty.PILOT_FLYING:
            return self.first_officer
        return self.captain

    @property
    def pf_role(self) -> CrewRole:
        """Get the crew role of the current PF."""
        if self.captain_duty == PilotDuty.PILOT_FLYING:
            return CrewRole.CAPTAIN
        return CrewRole.FIRST_OFFICER

    @property
    def pm_role(self) -> CrewRole:
        """Get the crew role of the current PM."""
        if self.captain_duty == PilotDuty.PILOT_FLYING:
            return CrewRole.FIRST_OFFICER
        return CrewRole.CAPTAIN

    @classmethod
    def create(
        cls,
        aircraft_id: str,
        callsign: str,
        captain_experience: ExperienceLevel = ExperienceLevel.CAPTAIN,
        fo_experience: ExperienceLevel = ExperienceLevel.STANDARD,
        seed: Optional[int] = None,
        captain_as_pf: bool = True,
    ) -> "AircraftCrew":
        """
        Create a dual-pilot crew.

        Args:
            aircraft_id: Aircraft identifier
            callsign: Aircraft callsign
            captain_experience: Captain's experience level
            fo_experience: First Officer's experience level
            seed: Random seed for reproducibility
            captain_as_pf: Whether Captain starts as PF (typical for first leg)

        Returns:
            Configured AircraftCrew
        """
        from atcsim.agents.pilot.core import PilotAgent

        sampler = ProbabilisticSampler(seed=seed) if seed else get_sampler()

        # Create captain
        captain = PilotAgent(
            callsign=callsign,
            pilot_id=f"{callsign}_CPT",
            experience=captain_experience,
            sampler=sampler,
        )

        # Create first officer
        fo = PilotAgent(
            callsign=callsign,
            pilot_id=f"{callsign}_FO",
            experience=fo_experience,
            sampler=sampler,
        )

        captain_duty = (
            PilotDuty.PILOT_FLYING if captain_as_pf else PilotDuty.PILOT_MONITORING
        )

        return cls(
            aircraft_id=aircraft_id,
            callsign=callsign,
            captain=captain,
            first_officer=fo,
            captain_duty=captain_duty,
        )

    def swap_duties(self) -> None:
        """
        Swap PF/PM roles between Captain and First Officer.

        Typically done between flight legs.
        """
        if self.captain_duty == PilotDuty.PILOT_FLYING:
            self.captain_duty = PilotDuty.PILOT_MONITORING
        else:
            self.captain_duty = PilotDuty.PILOT_FLYING

        # Update cross-check handler to use new PM
        pm = self.pilot_monitoring
        self._cross_check_handler = CrossCheckHandler(
            pm_callsign=pm.callsign,
            sampler=pm.sampler,
            experience=pm.experience,
            fatigue=pm.fatigue,
            workload=pm.workload,
        )

        logger.info(
            f"{self.callsign}: Duties swapped - Captain now "
            f"{self.captain_duty.name}, FO now "
            f"{PilotDuty.PILOT_FLYING.name if self.captain_duty == PilotDuty.PILOT_MONITORING else PilotDuty.PILOT_MONITORING.name}"
        )

    def process_clearance(
        self,
        clearance: Clearance,
    ) -> ClearanceProcessingResult:
        """
        Process a clearance through dual-pilot flow.

        Flow:
        1. PF receives clearance and generates readback
        2. PM cross-checks readback for errors
        3. If PM catches error, PM provides correction
        4. Return combined result

        Args:
            clearance: Clearance from ATC

        Returns:
            ClearanceProcessingResult with decision, readback, and PM cross-check
        """
        pf = self.pilot_flying

        # Step 1: PF processes clearance
        decision, readback = pf.receive_clearance(clearance)

        # Step 2: PM cross-checks the readback
        self.cross_checks_total += 1
        pm_result = self._cross_check_handler.check_readback(clearance, readback)

        # Step 3: Determine final outcome
        corrected = False
        final_readback_correct = readback.was_correct

        if pm_result.error_detected:
            self.errors_caught += 1
            corrected = True
            final_readback_correct = True  # PM would correct it

            logger.info(
                f"{self.callsign} PM: Caught error - {pm_result.correction}"
            )
        elif not readback.was_correct:
            # PM missed the error
            self.errors_missed += 1
            logger.debug(
                f"{self.callsign} PM: Missed {readback.error_type} error"
            )

        return ClearanceProcessingResult(
            decision=decision,
            readback=readback,
            pm_cross_check=pm_result if pm_result.error_detected else None,
            corrected=corrected,
            final_readback_correct=final_readback_correct,
        )

    def handle_tcas_encounter(
        self,
        encounter: "TCASEncounter",
    ) -> TCASProcessingResult:
        """
        Handle a TCAS encounter through dual-pilot flow.

        Flow:
        1. PF receives TCAS alert and responds
        2. PM monitors for incorrect maneuver (opposite direction)
        3. If PM catches error, PM provides callout
        4. CRM coordination for correction

        Args:
            encounter: TCAS encounter from TCASPerformanceModel

        Returns:
            TCASProcessingResult with response and PM monitoring result
        """
        from atcsim.atc.tcas_model import TCASState, TCASAlertType, PilotResponse

        pf = self.pilot_flying

        # Determine recommended maneuver
        recommended = "CLIMB"
        if encounter.state == TCASState.RA_ACTIVE:
            if encounter.recommended_maneuver:
                recommended = encounter.recommended_maneuver
            elif encounter.intruder_relative_altitude > 0:
                recommended = "DESCEND"

        # Determine alert type
        if encounter.alert_type == TCASAlertType.RESOLUTION_ADVISORY:
            alert_type = TCASAlertType.RESOLUTION_ADVISORY
        elif encounter.alert_type == TCASAlertType.TRAFFIC_ADVISORY:
            alert_type = TCASAlertType.TRAFFIC_ADVISORY
        else:
            alert_type = (
                TCASAlertType.RESOLUTION_ADVISORY
                if encounter.state == TCASState.RA_ACTIVE
                else TCASAlertType.TRAFFIC_ADVISORY
            )

        # Step 1: PF responds to TCAS
        response = pf.receive_tcas_alert(alert_type, recommended)

        # Step 2: PM cross-checks for error (especially opposite maneuver)
        self.cross_checks_total += 1
        pm_result = self._cross_check_handler.check_tcas_response(
            recommended_maneuver=recommended,
            actual_maneuver=response.maneuver_direction,
            tcas_response=response,
        )

        # Step 3: CRM coordination if PM detected error
        pm_callout = None
        corrected = False
        final_maneuver = response.maneuver_direction

        if pm_result.error_detected:
            self.errors_caught += 1

            # PM detected error - attempt coordination
            crm_result = self._coordination_handler.coordinate_tcas_response(
                pf_response=response,
                recommended_maneuver=recommended,
                pm_detected_error=True,
            )

            pm_callout = pm_result.correction
            if crm_result.captain_accepted:
                corrected = True
                final_maneuver = recommended
                logger.warning(
                    f"{self.callsign} PM: Corrected TCAS response to {recommended}"
                )
            else:
                logger.error(
                    f"{self.callsign}: PM callout rejected - dangerous situation!"
                )

        elif response.response in (PilotResponse.OPPOSITE, PilotResponse.IGNORE):
            # PM missed a critical error
            self.errors_missed += 1
            logger.error(
                f"{self.callsign} PM: MISSED {response.response.name} TCAS error!"
            )

        return TCASProcessingResult(
            response=response,
            pm_cross_check=pm_result if pm_result.error_detected else None,
            pm_callout=pm_callout,
            corrected=corrected,
            final_maneuver=final_maneuver,
        )

    def assess_approach_stability(
        self,
        altitude_agl: float,
        airspeed_deviation: float,
        glideslope_deviation: float,
        sink_rate_fpm: float = 0.0,
    ) -> tuple[bool, Optional[str], bool]:
        """
        Assess approach stability with PM monitoring.

        PM can call for go-around on unstable approach.

        Args:
            altitude_agl: Altitude above ground level
            airspeed_deviation: Knots from Vref
            glideslope_deviation: Dots from glideslope
            sink_rate_fpm: Sink rate in feet per minute

        Returns:
            (is_stable, reason_if_unstable, pm_called_go_around)
        """
        # PM assesses approach stability
        assessment = self._cross_check_handler.assess_approach_stability(
            airspeed_deviation=airspeed_deviation,
            glideslope_deviation=glideslope_deviation,
            sink_rate_fpm=sink_rate_fpm,
            altitude_agl=altitude_agl,
        )

        pm_called_go_around = False

        if not assessment.is_stable and assessment.go_around_recommended:
            # PM detected unstable - coordinate go-around call
            go_around_result = self._coordination_handler.coordinate_go_around(
                pm_detected_unstable=True,
                instability_reason=assessment.instability_reason,
            )

            if go_around_result.pm_called_go_around:
                pm_called_go_around = go_around_result.go_around_executed
                if go_around_result.go_around_executed:
                    logger.info(
                        f"{self.callsign} PM: Called go-around - {assessment.instability_reason}"
                    )

        return (
            assessment.is_stable,
            assessment.instability_reason,
            pm_called_go_around,
        )

    def update_fatigue_from_crew_state(self) -> None:
        """
        Sync fatigue levels from CrewDutyState to pilots.

        Called periodically to update pilot fatigue based on
        crew scheduling system's duty time tracking.
        """
        if self.captain_crew_state:
            fatigue = self._get_fatigue_from_duty_hours(
                self.captain_crew_state.current_fdp_hours
            )
            self.captain.fatigue = fatigue
            self._coordination_handler.captain_fatigue = fatigue

        if self.first_officer_crew_state:
            fatigue = self._get_fatigue_from_duty_hours(
                self.first_officer_crew_state.current_fdp_hours
            )
            self.first_officer.fatigue = fatigue
            self._coordination_handler.fo_fatigue = fatigue

        # Update cross-check handler with PM's current state
        pm = self.pilot_monitoring
        self._cross_check_handler.update_state(
            fatigue=pm.fatigue,
            experience=pm.experience,
            workload=pm.workload,
        )

    def _get_fatigue_from_duty_hours(self, duty_hours: float) -> FatigueLevel:
        """Convert duty hours to fatigue level."""
        if duty_hours < 4:
            return FatigueLevel.RESTED
        elif duty_hours < 8:
            return FatigueLevel.NORMAL
        elif duty_hours < 12:
            return FatigueLevel.FATIGUED
        else:
            return FatigueLevel.EXHAUSTED

    def get_statistics(self) -> dict:
        """Get crew performance statistics."""
        captain_stats = self.captain.get_statistics()
        fo_stats = self.first_officer.get_statistics()
        cross_check_stats = self._cross_check_handler.get_statistics()
        coordination_stats = self._coordination_handler.get_statistics()

        error_catch_rate = (
            self.errors_caught / (self.errors_caught + self.errors_missed)
            if (self.errors_caught + self.errors_missed) > 0
            else 1.0
        )

        return {
            "callsign": self.callsign,
            "captain_duty": self.captain_duty.name,
            "captain_stats": captain_stats,
            "fo_stats": fo_stats,
            "cross_checks_total": self.cross_checks_total,
            "errors_caught": self.errors_caught,
            "errors_missed": self.errors_missed,
            "error_catch_rate": error_catch_rate,
            "cross_check_stats": cross_check_stats,
            "coordination_stats": coordination_stats,
        }
