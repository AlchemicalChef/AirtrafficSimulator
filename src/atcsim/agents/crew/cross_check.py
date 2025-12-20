"""
Cross-check handling for Pilot Monitoring (PM) role.

The PM is responsible for cross-checking PF actions and catching errors.
This is a critical safety layer that prevents many potential incidents.

Based on aviation human factors research:
- PM catches ~85% of PF readback errors
- PM catches ~95% of opposite-direction TCAS maneuvers
- PM detects ~92% of unstable approaches
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Optional, TYPE_CHECKING

from atcsim.core.probabilistic import ProbabilisticSampler
from atcsim.agents.human_factors import (
    ExperienceLevel,
    FatigueLevel,
    WorkloadState,
)
from atcsim.agents.crew.crm_constants import (
    P_PM_CATCH_ERROR,
    P_PM_CATCH_ALTITUDE,
    P_PM_CATCH_HEADING,
    P_PM_CATCH_SPEED,
    P_PM_CATCH_READBACK,
    P_PM_CATCH_TCAS_OPPOSITE,
    P_PM_CATCH_FREQUENCY,
    P_PM_DETECT_UNSTABLE,
    P_PM_DETECT_BELOW_GS,
    P_PM_DETECT_SINK_RATE,
    PM_CROSSCHECK_BASE_TIME,
    PM_CORRECTION_TIME,
    TCAS_CALLOUT_TIME,
    CALLOUT_ALTITUDE_ERROR,
    CALLOUT_HEADING_ERROR,
    CALLOUT_SPEED_ERROR,
    CALLOUT_READBACK_ERROR,
    CALLOUT_TCAS_OPPOSITE,
    CALLOUT_UNSTABLE,
    CALLOUT_BELOW_GLIDESLOPE,
    CALLOUT_SINK_RATE,
    get_fatigue_modifier,
    get_experience_modifier,
    get_workload_modifier,
)
from atcsim.agents.pilot.clearance import ReadbackResult
from atcsim.entities.clearance import Clearance

if TYPE_CHECKING:
    from atcsim.agents.pilot.core import PilotAgent
    from atcsim.agents.pilot.tcas import TCASResponse


logger = logging.getLogger(__name__)


@dataclass
class CrossCheckResult:
    """
    Result of PM cross-checking a PF action.

    Attributes:
        error_detected: Whether PM detected an error
        error_type: Type of error detected (altitude, heading, tcas, etc.)
        correction: PM's verbal correction/callout
        response_time_seconds: Time for PM to react
        severity: Error severity (minor, significant, critical)
    """

    error_detected: bool
    error_type: Optional[str] = None
    correction: Optional[str] = None
    response_time_seconds: float = 0.0
    severity: str = "minor"


@dataclass
class ApproachAssessment:
    """
    PM assessment of approach stability.

    Attributes:
        is_stable: Whether approach meets stability criteria
        instability_reason: Why approach is unstable (if applicable)
        go_around_recommended: Whether PM recommends go-around
        callout: PM's verbal callout
    """

    is_stable: bool
    instability_reason: Optional[str] = None
    go_around_recommended: bool = False
    callout: Optional[str] = None


class CrossCheckHandler:
    """
    Handles PM cross-checking of PF actions.

    The Pilot Monitoring (PM) continuously monitors:
    - Readbacks for accuracy
    - Altitude/heading/speed selections
    - TCAS maneuver direction
    - Approach stability

    When errors are detected, PM provides verbal corrections.
    """

    def __init__(
        self,
        pm_callsign: str,
        sampler: ProbabilisticSampler,
        experience: ExperienceLevel = ExperienceLevel.STANDARD,
        fatigue: FatigueLevel = FatigueLevel.NORMAL,
        workload: WorkloadState = WorkloadState.OPTIMAL,
    ):
        """
        Initialize the cross-check handler.

        Args:
            pm_callsign: Callsign (for logging)
            sampler: Probabilistic sampler for decisions
            experience: PM's experience level
            fatigue: PM's current fatigue level
            workload: PM's current workload state
        """
        self.pm_callsign = pm_callsign
        self.sampler = sampler
        self.experience = experience
        self.fatigue = fatigue
        self.workload = workload

        # Statistics
        self.errors_caught = 0
        self.errors_missed = 0
        self.cross_checks_performed = 0

    def _calculate_catch_probability(
        self,
        base_prob: float,
        error_severity: str = "minor",
    ) -> float:
        """
        Calculate adjusted catch probability based on PM state.

        Args:
            base_prob: Base probability before modifiers
            error_severity: Severity of the error (minor, significant, critical)

        Returns:
            Adjusted probability (clamped to 0.0-1.0)
        """
        # Apply modifiers
        prob = base_prob

        # Fatigue modifier
        prob += get_fatigue_modifier(self.fatigue.name)

        # Experience modifier
        prob += get_experience_modifier(self.experience.name)

        # Workload modifier
        prob += get_workload_modifier(self.workload.name)

        # Severity adjustment - more likely to catch critical errors
        if error_severity == "critical":
            prob += 0.05
        elif error_severity == "significant":
            prob += 0.02

        # Clamp to valid probability range
        return max(0.0, min(1.0, prob))

    def check_readback(
        self,
        clearance: Clearance,
        readback: ReadbackResult,
    ) -> CrossCheckResult:
        """
        Cross-check PF's readback against the clearance.

        Args:
            clearance: Original clearance from ATC
            readback: PF's readback result

        Returns:
            CrossCheckResult with any error detection
        """
        self.cross_checks_performed += 1

        # If readback was correct, nothing to catch
        if readback.was_correct:
            return CrossCheckResult(
                error_detected=False,
                response_time_seconds=PM_CROSSCHECK_BASE_TIME,
            )

        # Determine base probability based on error type
        error_type = readback.error_type or "other"
        if error_type == "altitude":
            base_prob = P_PM_CATCH_ALTITUDE
            severity = "significant"
        elif error_type == "heading":
            base_prob = P_PM_CATCH_HEADING
            severity = "minor"
        elif error_type == "frequency":
            base_prob = P_PM_CATCH_FREQUENCY
            severity = "minor"
        elif error_type == "callsign":
            base_prob = P_PM_CATCH_READBACK
            severity = "minor"
        else:
            base_prob = P_PM_CATCH_ERROR
            severity = "minor"

        catch_prob = self._calculate_catch_probability(base_prob, severity)

        # Sample whether PM catches the error
        if self.sampler.sample_bernoulli(catch_prob):
            self.errors_caught += 1

            # Generate correction callout
            if error_type == "altitude":
                correction = CALLOUT_ALTITUDE_ERROR.format(
                    cleared=readback.expected_value,
                    selected=readback.actual_value,
                )
            elif error_type == "heading":
                correction = CALLOUT_HEADING_ERROR.format(
                    assigned=readback.expected_value,
                )
            elif error_type == "frequency":
                correction = CALLOUT_READBACK_ERROR.format(
                    heard=readback.actual_value,
                )
            else:
                correction = f"Check readback - {error_type} error"

            logger.info(
                f"[PM {self.pm_callsign}] Caught {error_type} error: {correction}"
            )

            return CrossCheckResult(
                error_detected=True,
                error_type=error_type,
                correction=correction,
                response_time_seconds=PM_CROSSCHECK_BASE_TIME + PM_CORRECTION_TIME,
                severity=severity,
            )
        else:
            self.errors_missed += 1
            logger.debug(
                f"[PM {self.pm_callsign}] Missed {error_type} error"
            )
            return CrossCheckResult(
                error_detected=False,
                response_time_seconds=PM_CROSSCHECK_BASE_TIME,
            )

    def check_tcas_response(
        self,
        recommended_maneuver: str,
        actual_maneuver: Optional[str],
        tcas_response: "TCASResponse",
    ) -> CrossCheckResult:
        """
        Cross-check PF's TCAS response for opposite maneuver.

        This is a critical safety check - opposite maneuvers during
        TCAS RA can cause mid-air collisions.

        Args:
            recommended_maneuver: TCAS recommended direction (CLIMB/DESCEND)
            actual_maneuver: PF's actual maneuver direction
            tcas_response: Full TCAS response object

        Returns:
            CrossCheckResult with any error detection
        """
        from atcsim.atc.tcas_model import PilotResponse

        self.cross_checks_performed += 1

        # Check for opposite maneuver (critical error)
        if tcas_response.response == PilotResponse.OPPOSITE:
            catch_prob = self._calculate_catch_probability(
                P_PM_CATCH_TCAS_OPPOSITE,
                "critical",
            )

            if self.sampler.sample_bernoulli(catch_prob):
                self.errors_caught += 1

                correction = CALLOUT_TCAS_OPPOSITE.format(
                    recommended=recommended_maneuver,
                )

                logger.warning(
                    f"[PM {self.pm_callsign}] CRITICAL: Caught opposite TCAS maneuver! "
                    f"{correction}"
                )

                return CrossCheckResult(
                    error_detected=True,
                    error_type="tcas_opposite",
                    correction=correction,
                    response_time_seconds=TCAS_CALLOUT_TIME,
                    severity="critical",
                )
            else:
                self.errors_missed += 1
                logger.error(
                    f"[PM {self.pm_callsign}] MISSED opposite TCAS maneuver!"
                )
                return CrossCheckResult(
                    error_detected=False,
                    response_time_seconds=PM_CROSSCHECK_BASE_TIME,
                )

        # Check for ignored RA (significant error)
        if tcas_response.response == PilotResponse.IGNORE:
            catch_prob = self._calculate_catch_probability(
                P_PM_CATCH_ERROR,
                "significant",
            )

            if self.sampler.sample_bernoulli(catch_prob):
                self.errors_caught += 1
                correction = f"TCAS RA! {recommended_maneuver}!"

                logger.warning(
                    f"[PM {self.pm_callsign}] Caught ignored TCAS RA: {correction}"
                )

                return CrossCheckResult(
                    error_detected=True,
                    error_type="tcas_ignored",
                    correction=correction,
                    response_time_seconds=TCAS_CALLOUT_TIME,
                    severity="significant",
                )
            else:
                self.errors_missed += 1
                return CrossCheckResult(
                    error_detected=False,
                    response_time_seconds=PM_CROSSCHECK_BASE_TIME,
                )

        # Correct response - no error
        return CrossCheckResult(
            error_detected=False,
            response_time_seconds=PM_CROSSCHECK_BASE_TIME,
        )

    def check_altitude_selection(
        self,
        cleared_altitude: int,
        selected_altitude: int,
    ) -> CrossCheckResult:
        """
        Cross-check altitude set in MCP/FCU against clearance.

        Args:
            cleared_altitude: ATC cleared altitude
            selected_altitude: Altitude set by PF

        Returns:
            CrossCheckResult with any error detection
        """
        self.cross_checks_performed += 1

        if cleared_altitude == selected_altitude:
            return CrossCheckResult(
                error_detected=False,
                response_time_seconds=PM_CROSSCHECK_BASE_TIME,
            )

        # Altitude bust - significant error
        catch_prob = self._calculate_catch_probability(
            P_PM_CATCH_ALTITUDE,
            "significant",
        )

        if self.sampler.sample_bernoulli(catch_prob):
            self.errors_caught += 1

            correction = CALLOUT_ALTITUDE_ERROR.format(
                cleared=cleared_altitude,
                selected=selected_altitude,
            )

            logger.info(
                f"[PM {self.pm_callsign}] Caught altitude bust: {correction}"
            )

            return CrossCheckResult(
                error_detected=True,
                error_type="altitude_bust",
                correction=correction,
                response_time_seconds=PM_CROSSCHECK_BASE_TIME + PM_CORRECTION_TIME,
                severity="significant",
            )
        else:
            self.errors_missed += 1
            return CrossCheckResult(
                error_detected=False,
                response_time_seconds=PM_CROSSCHECK_BASE_TIME,
            )

    def assess_approach_stability(
        self,
        airspeed_deviation: float,
        glideslope_deviation: float,
        sink_rate_fpm: float,
        altitude_agl: float,
    ) -> ApproachAssessment:
        """
        Assess approach stability and recommend go-around if needed.

        Standard stabilized approach criteria (by 1000' AGL IMC / 500' VFR):
        - Airspeed: Vref +10/-5 knots
        - Glideslope: Within 1 dot
        - Sink rate: < 1000 fpm

        Args:
            airspeed_deviation: Knots from Vref (positive = fast)
            glideslope_deviation: Dots from glideslope (positive = high)
            sink_rate_fpm: Sink rate in feet per minute
            altitude_agl: Altitude above ground level

        Returns:
            ApproachAssessment with stability determination
        """
        self.cross_checks_performed += 1

        # Check stability criteria
        unstable_reasons = []

        # Airspeed check
        if airspeed_deviation > 10 or airspeed_deviation < -5:
            unstable_reasons.append("airspeed")

        # Glideslope check
        if abs(glideslope_deviation) > 1.0:
            if glideslope_deviation < -1.0:
                unstable_reasons.append("below_glideslope")
            else:
                unstable_reasons.append("above_glideslope")

        # Sink rate check
        if sink_rate_fpm > 1000:
            unstable_reasons.append("sink_rate")

        if not unstable_reasons:
            return ApproachAssessment(
                is_stable=True,
            )

        # Approach is unstable - does PM detect it?
        primary_reason = unstable_reasons[0]

        if primary_reason == "below_glideslope":
            detect_prob = P_PM_DETECT_BELOW_GS
            callout = CALLOUT_BELOW_GLIDESLOPE
        elif primary_reason == "sink_rate":
            detect_prob = P_PM_DETECT_SINK_RATE
            callout = CALLOUT_SINK_RATE
        else:
            detect_prob = P_PM_DETECT_UNSTABLE
            callout = CALLOUT_UNSTABLE

        detect_prob = self._calculate_catch_probability(
            detect_prob,
            "critical" if altitude_agl < 500 else "significant",
        )

        if self.sampler.sample_bernoulli(detect_prob):
            self.errors_caught += 1

            logger.warning(
                f"[PM {self.pm_callsign}] Detected unstable approach: "
                f"{', '.join(unstable_reasons)} - {callout}"
            )

            return ApproachAssessment(
                is_stable=False,
                instability_reason=", ".join(unstable_reasons),
                go_around_recommended=True,
                callout=callout,
            )
        else:
            self.errors_missed += 1
            return ApproachAssessment(
                is_stable=False,
                instability_reason=", ".join(unstable_reasons),
                go_around_recommended=False,
            )

    def update_state(
        self,
        experience: Optional[ExperienceLevel] = None,
        fatigue: Optional[FatigueLevel] = None,
        workload: Optional[WorkloadState] = None,
    ) -> None:
        """Update PM's human factors state."""
        if experience is not None:
            self.experience = experience
        if fatigue is not None:
            self.fatigue = fatigue
        if workload is not None:
            self.workload = workload

    def get_statistics(self) -> dict:
        """Get cross-check statistics."""
        total_errors = self.errors_caught + self.errors_missed
        catch_rate = self.errors_caught / total_errors if total_errors > 0 else 1.0

        return {
            "cross_checks_performed": self.cross_checks_performed,
            "errors_caught": self.errors_caught,
            "errors_missed": self.errors_missed,
            "catch_rate": catch_rate,
        }
