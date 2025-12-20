"""
Crew package for dual-pilot flight deck operations.

This package implements realistic dual-pilot crew coordination:
- Captain (PIC) and First Officer crew roles
- Pilot Flying (PF) vs Pilot Monitoring (PM) duty assignments
- Cross-check behavior where PM catches PF errors
- CRM (Crew Resource Management) coordination
- Independent fatigue tracking per crew member

The cross-check layer is a critical safety mechanism that models
how errors caught by one pilot prevent accidents.
"""

from atcsim.agents.crew.role import (
    CrewRole,
    PilotDuty,
    get_authority_weight,
    default_duty_for_role,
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
    P_PM_CALL_GO_AROUND,
    P_PF_ACCEPT_GO_AROUND,
    get_fatigue_modifier,
    get_experience_modifier,
    get_workload_modifier,
)
from atcsim.agents.crew.cross_check import (
    CrossCheckHandler,
    CrossCheckResult,
    ApproachAssessment,
)
from atcsim.agents.crew.coordination import (
    CrewCoordinationHandler,
    ChallengeResult,
    GoAroundCoordination,
)
from atcsim.agents.crew.crew import (
    AircraftCrew,
    ClearanceProcessingResult,
    TCASProcessingResult,
)

__all__ = [
    # Role enums
    "CrewRole",
    "PilotDuty",
    "get_authority_weight",
    "default_duty_for_role",
    # Key probabilities
    "P_PM_CATCH_ERROR",
    "P_PM_CATCH_ALTITUDE",
    "P_PM_CATCH_HEADING",
    "P_PM_CATCH_SPEED",
    "P_PM_CATCH_READBACK",
    "P_PM_CATCH_TCAS_OPPOSITE",
    "P_PM_CATCH_FREQUENCY",
    "P_PM_DETECT_UNSTABLE",
    "P_PM_CALL_GO_AROUND",
    "P_PF_ACCEPT_GO_AROUND",
    # Modifier functions
    "get_fatigue_modifier",
    "get_experience_modifier",
    "get_workload_modifier",
    # Cross-check
    "CrossCheckHandler",
    "CrossCheckResult",
    "ApproachAssessment",
    # Coordination
    "CrewCoordinationHandler",
    "ChallengeResult",
    "GoAroundCoordination",
    # Aircraft Crew
    "AircraftCrew",
    "ClearanceProcessingResult",
    "TCASProcessingResult",
]
