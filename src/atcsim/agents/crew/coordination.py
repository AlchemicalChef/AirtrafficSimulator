"""
Crew coordination and CRM (Crew Resource Management) handling.

Models the authority gradient and communication dynamics between
Captain and First Officer. Key CRM concepts:
- FO assertiveness in challenging Captain decisions
- Captain receptiveness to FO input
- Coordinated decision-making under stress

Based on CRM research:
- Excessive authority gradient leads to accidents (e.g., Tenerife)
- Poor coordination causes 70%+ of crew-caused accidents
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
from atcsim.agents.crew.role import CrewRole, get_authority_weight
from atcsim.agents.crew.crm_constants import (
    P_FO_CHALLENGE_CAPTAIN,
    P_FO_CHALLENGE_CRITICAL,
    P_FO_CHALLENGE_MINOR,
    P_CAPTAIN_ACCEPT_CHALLENGE,
    P_CAPTAIN_ACCEPT_CRITICAL,
    P_PM_CALL_GO_AROUND,
    P_PF_ACCEPT_GO_AROUND,
    get_fatigue_modifier,
    get_experience_modifier,
)

if TYPE_CHECKING:
    from atcsim.agents.pilot.core import PilotAgent
    from atcsim.agents.pilot.tcas import TCASResponse


logger = logging.getLogger(__name__)


@dataclass
class ChallengeResult:
    """
    Result of FO challenging Captain's decision.

    Attributes:
        fo_challenged: Whether FO spoke up
        captain_accepted: Whether Captain accepted the challenge
        final_decision: Final decision after coordination
        coordination_time_seconds: Time spent coordinating
        callout: FO's verbal challenge (if made)
    """

    fo_challenged: bool
    captain_accepted: bool = False
    final_decision: Optional[str] = None
    coordination_time_seconds: float = 0.0
    callout: Optional[str] = None


@dataclass
class GoAroundCoordination:
    """
    Result of coordinated go-around decision.

    Attributes:
        pm_called_go_around: Whether PM called for go-around
        pf_accepted: Whether PF executed the go-around
        go_around_executed: Final outcome
        callout: PM's go-around call (if made)
    """

    pm_called_go_around: bool
    pf_accepted: bool = False
    go_around_executed: bool = False
    callout: Optional[str] = None


class CrewCoordinationHandler:
    """
    Handles CRM coordination between Captain and First Officer.

    Models:
    - Authority gradient effects on FO assertiveness
    - Captain receptiveness to challenges
    - Coordinated responses to TCAS and approach instability
    - Workload and fatigue effects on coordination
    """

    def __init__(
        self,
        captain_callsign: str,
        fo_callsign: str,
        sampler: ProbabilisticSampler,
        captain_experience: ExperienceLevel = ExperienceLevel.CAPTAIN,
        fo_experience: ExperienceLevel = ExperienceLevel.STANDARD,
    ):
        """
        Initialize the coordination handler.

        Args:
            captain_callsign: Captain's identifier
            fo_callsign: First Officer's identifier
            sampler: Probabilistic sampler for decisions
            captain_experience: Captain's experience level
            fo_experience: FO's experience level
        """
        self.captain_callsign = captain_callsign
        self.fo_callsign = fo_callsign
        self.sampler = sampler
        self.captain_experience = captain_experience
        self.fo_experience = fo_experience

        # Fatigue states (updated externally)
        self.captain_fatigue = FatigueLevel.NORMAL
        self.fo_fatigue = FatigueLevel.NORMAL

        # Statistics
        self.challenges_made = 0
        self.challenges_accepted = 0
        self.go_arounds_called = 0
        self.go_arounds_executed = 0

    def _calculate_fo_challenge_probability(
        self,
        error_severity: str,
    ) -> float:
        """
        Calculate probability FO will challenge Captain.

        Factors:
        - Base probability based on error severity
        - FO experience (more experienced = more assertive)
        - FO fatigue (fatigued = less assertive)
        - Authority gradient (modeled by experience gap)

        Args:
            error_severity: Severity of the error (minor, significant, critical)

        Returns:
            Probability FO speaks up
        """
        # Base probability by severity
        if error_severity == "critical":
            base_prob = P_FO_CHALLENGE_CRITICAL
        elif error_severity == "significant":
            base_prob = P_FO_CHALLENGE_CAPTAIN
        else:
            base_prob = P_FO_CHALLENGE_MINOR

        # FO experience modifier (more experienced = more assertive)
        prob = base_prob + get_experience_modifier(self.fo_experience.name)

        # FO fatigue modifier (fatigued = less assertive)
        prob += get_fatigue_modifier(self.fo_fatigue.name)

        # Authority gradient effect
        # Larger gap between captain and FO = less likely to challenge
        captain_weight = get_authority_weight(CrewRole.CAPTAIN)
        fo_weight = get_authority_weight(CrewRole.FIRST_OFFICER)
        gradient = captain_weight - fo_weight  # Typically 0.4

        # High gradient suppresses challenges slightly
        prob -= gradient * 0.1

        return max(0.0, min(1.0, prob))

    def _calculate_captain_acceptance_probability(
        self,
        error_severity: str,
    ) -> float:
        """
        Calculate probability Captain accepts FO's challenge.

        Good captains accept challenges, especially for critical issues.

        Args:
            error_severity: Severity of the issue

        Returns:
            Probability Captain accepts
        """
        if error_severity == "critical":
            base_prob = P_CAPTAIN_ACCEPT_CRITICAL
        else:
            base_prob = P_CAPTAIN_ACCEPT_CHALLENGE

        # Captain experience - senior captains often more receptive
        prob = base_prob + get_experience_modifier(self.captain_experience.name) * 0.5

        # Captain fatigue - fatigued captains less receptive
        prob += get_fatigue_modifier(self.captain_fatigue.name)

        return max(0.0, min(1.0, prob))

    def fo_challenges_decision(
        self,
        error_type: str,
        error_severity: str,
        fo_observation: str,
    ) -> ChallengeResult:
        """
        Determine if FO challenges Captain's decision.

        Args:
            error_type: Type of error (altitude, tcas, approach, etc.)
            error_severity: Severity (minor, significant, critical)
            fo_observation: What FO observed

        Returns:
            ChallengeResult with outcome
        """
        challenge_prob = self._calculate_fo_challenge_probability(error_severity)

        if self.sampler.sample_bernoulli(challenge_prob):
            self.challenges_made += 1

            # FO speaks up - will Captain accept?
            accept_prob = self._calculate_captain_acceptance_probability(error_severity)

            if self.sampler.sample_bernoulli(accept_prob):
                self.challenges_accepted += 1

                logger.info(
                    f"[CRM] FO {self.fo_callsign} challenged: '{fo_observation}' - "
                    f"Captain {self.captain_callsign} accepted"
                )

                return ChallengeResult(
                    fo_challenged=True,
                    captain_accepted=True,
                    final_decision="corrected",
                    coordination_time_seconds=2.0,
                    callout=fo_observation,
                )
            else:
                logger.warning(
                    f"[CRM] FO {self.fo_callsign} challenged: '{fo_observation}' - "
                    f"Captain {self.captain_callsign} REJECTED"
                )

                return ChallengeResult(
                    fo_challenged=True,
                    captain_accepted=False,
                    final_decision="captain_overruled",
                    coordination_time_seconds=1.5,
                    callout=fo_observation,
                )
        else:
            # FO did not speak up
            logger.debug(
                f"[CRM] FO {self.fo_callsign} observed error but did not challenge"
            )

            return ChallengeResult(
                fo_challenged=False,
                captain_accepted=False,
                final_decision="no_challenge",
                coordination_time_seconds=0.0,
            )

    def coordinate_tcas_response(
        self,
        pf_response: "TCASResponse",
        recommended_maneuver: str,
        pm_detected_error: bool,
    ) -> ChallengeResult:
        """
        Coordinate TCAS response between PF and PM.

        If PM detects PF is doing opposite maneuver, they must speak up.
        For TCAS, even junior FOs should challenge.

        Args:
            pf_response: PF's TCAS response
            recommended_maneuver: TCAS recommended direction
            pm_detected_error: Whether PM detected an error

        Returns:
            ChallengeResult with coordination outcome
        """
        from atcsim.atc.tcas_model import PilotResponse

        if not pm_detected_error:
            return ChallengeResult(
                fo_challenged=False,
                final_decision="no_error_detected",
            )

        # For TCAS errors, boost challenge probability significantly
        # This is trained behavior - TCAS errors can be fatal
        if pf_response.response == PilotResponse.OPPOSITE:
            challenge_prob = min(0.99, P_FO_CHALLENGE_CRITICAL + 0.05)
            callout = f"TCAS says {recommended_maneuver}! {recommended_maneuver}!"
            severity = "critical"
        elif pf_response.response == PilotResponse.IGNORE:
            challenge_prob = P_FO_CHALLENGE_CRITICAL
            callout = f"TCAS RA! {recommended_maneuver}!"
            severity = "critical"
        else:
            return ChallengeResult(
                fo_challenged=False,
                final_decision="correct_response",
            )

        if self.sampler.sample_bernoulli(challenge_prob):
            self.challenges_made += 1

            # For TCAS, captain acceptance should be very high
            accept_prob = min(0.99, P_CAPTAIN_ACCEPT_CRITICAL + 0.05)

            if self.sampler.sample_bernoulli(accept_prob):
                self.challenges_accepted += 1

                logger.warning(
                    f"[CRM] PM {self.fo_callsign}: '{callout}' - "
                    f"PF correcting to {recommended_maneuver}"
                )

                return ChallengeResult(
                    fo_challenged=True,
                    captain_accepted=True,
                    final_decision="corrected_to_" + recommended_maneuver.lower(),
                    coordination_time_seconds=1.0,  # Fast for TCAS
                    callout=callout,
                )
            else:
                # Very bad outcome - captain ignores critical TCAS callout
                logger.error(
                    f"[CRM] CRITICAL: Captain {self.captain_callsign} ignored "
                    f"PM TCAS callout!"
                )

                return ChallengeResult(
                    fo_challenged=True,
                    captain_accepted=False,
                    final_decision="captain_ignored_tcas",
                    coordination_time_seconds=1.0,
                    callout=callout,
                )

        return ChallengeResult(
            fo_challenged=False,
            final_decision="pm_did_not_challenge",
        )

    def coordinate_go_around(
        self,
        pm_detected_unstable: bool,
        instability_reason: Optional[str] = None,
    ) -> GoAroundCoordination:
        """
        Coordinate go-around decision between PM and PF.

        PM can call for go-around on unstable approach.
        PF should accept PM's go-around call.

        Args:
            pm_detected_unstable: Whether PM detected unstable approach
            instability_reason: Why approach is unstable

        Returns:
            GoAroundCoordination with outcome
        """
        if not pm_detected_unstable:
            return GoAroundCoordination(
                pm_called_go_around=False,
                go_around_executed=False,
            )

        # Calculate probability PM calls go-around
        call_prob = P_PM_CALL_GO_AROUND

        # FO experience affects willingness to call go-around
        call_prob += get_experience_modifier(self.fo_experience.name)

        # Fatigue reduces assertiveness
        call_prob += get_fatigue_modifier(self.fo_fatigue.name)

        if self.sampler.sample_bernoulli(call_prob):
            self.go_arounds_called += 1

            callout = f"Unstable! Go around! {instability_reason or ''}"

            # PF acceptance of go-around call
            accept_prob = P_PF_ACCEPT_GO_AROUND

            if self.sampler.sample_bernoulli(accept_prob):
                self.go_arounds_executed += 1

                logger.info(
                    f"[CRM] PM {self.fo_callsign}: '{callout}' - "
                    f"PF executing go-around"
                )

                return GoAroundCoordination(
                    pm_called_go_around=True,
                    pf_accepted=True,
                    go_around_executed=True,
                    callout=callout,
                )
            else:
                logger.warning(
                    f"[CRM] PM {self.fo_callsign} called go-around - "
                    f"PF {self.captain_callsign} continued approach"
                )

                return GoAroundCoordination(
                    pm_called_go_around=True,
                    pf_accepted=False,
                    go_around_executed=False,
                    callout=callout,
                )
        else:
            logger.debug(
                f"[CRM] PM {self.fo_callsign} detected unstable but did not call go-around"
            )

            return GoAroundCoordination(
                pm_called_go_around=False,
                go_around_executed=False,
            )

    def update_fatigue(
        self,
        captain_fatigue: Optional[FatigueLevel] = None,
        fo_fatigue: Optional[FatigueLevel] = None,
    ) -> None:
        """Update crew fatigue states."""
        if captain_fatigue is not None:
            self.captain_fatigue = captain_fatigue
        if fo_fatigue is not None:
            self.fo_fatigue = fo_fatigue

    def get_statistics(self) -> dict:
        """Get coordination statistics."""
        challenge_acceptance_rate = (
            self.challenges_accepted / self.challenges_made
            if self.challenges_made > 0
            else 1.0
        )
        go_around_execution_rate = (
            self.go_arounds_executed / self.go_arounds_called
            if self.go_arounds_called > 0
            else 1.0
        )

        return {
            "challenges_made": self.challenges_made,
            "challenges_accepted": self.challenges_accepted,
            "challenge_acceptance_rate": challenge_acceptance_rate,
            "go_arounds_called": self.go_arounds_called,
            "go_arounds_executed": self.go_arounds_executed,
            "go_around_execution_rate": go_around_execution_rate,
        }
