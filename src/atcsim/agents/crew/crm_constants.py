"""
CRM (Crew Resource Management) probability constants.

These constants define the probabilistic behaviors for crew coordination,
cross-checking, and error detection. Based on aviation human factors research.

References:
- NTSB accident analyses
- FAA Advisory Circular 120-51E (CRM Training)
- NASA Aviation Safety Reporting System data
"""

from __future__ import annotations


# =============================================================================
# PM Cross-Check Probabilities
# =============================================================================

# Base probability that PM catches a PF error
P_PM_CATCH_ERROR: float = 0.85

# PM catches altitude selection error (altitude busts)
P_PM_CATCH_ALTITUDE: float = 0.90

# PM catches heading selection error
P_PM_CATCH_HEADING: float = 0.88

# PM catches speed selection error
P_PM_CATCH_SPEED: float = 0.85

# PM catches readback error
P_PM_CATCH_READBACK: float = 0.85

# PM catches TCAS opposite maneuver (critical safety)
P_PM_CATCH_TCAS_OPPOSITE: float = 0.95

# PM catches incorrect frequency selection
P_PM_CATCH_FREQUENCY: float = 0.80


# =============================================================================
# Approach Monitoring Probabilities
# =============================================================================

# PM detects unstable approach condition
P_PM_DETECT_UNSTABLE: float = 0.92

# PM calls go-around when detecting unstable approach
P_PM_CALL_GO_AROUND: float = 0.80

# PF accepts PM's go-around call
P_PF_ACCEPT_GO_AROUND: float = 0.95

# PM detects below glideslope
P_PM_DETECT_BELOW_GS: float = 0.90

# PM detects excessive sink rate
P_PM_DETECT_SINK_RATE: float = 0.88


# =============================================================================
# Authority Gradient Effects
# =============================================================================

# Base probability FO challenges Captain's decision
P_FO_CHALLENGE_CAPTAIN: float = 0.70

# FO challenge probability when error is critical
P_FO_CHALLENGE_CRITICAL: float = 0.90

# FO challenge probability when error is minor
P_FO_CHALLENGE_MINOR: float = 0.50

# Captain accepts FO's challenge
P_CAPTAIN_ACCEPT_CHALLENGE: float = 0.85

# Captain accepts challenge for critical issues
P_CAPTAIN_ACCEPT_CRITICAL: float = 0.95


# =============================================================================
# Fatigue Modifiers
# =============================================================================

# Modifier to catch probability when FATIGUED
FATIGUE_MODIFIER_FATIGUED: float = -0.10

# Modifier to catch probability when EXHAUSTED
FATIGUE_MODIFIER_EXHAUSTED: float = -0.20

# Modifier to catch probability when RESTED
FATIGUE_MODIFIER_RESTED: float = +0.05


# =============================================================================
# Experience Modifiers
# =============================================================================

# Modifier for CAPTAIN experience level
EXPERIENCE_MODIFIER_CAPTAIN: float = +0.05

# Modifier for SENIOR experience level
EXPERIENCE_MODIFIER_SENIOR: float = +0.03

# Modifier for STANDARD experience level
EXPERIENCE_MODIFIER_STANDARD: float = 0.0

# Modifier for JUNIOR experience level
EXPERIENCE_MODIFIER_JUNIOR: float = -0.05

# Modifier for STUDENT experience level
EXPERIENCE_MODIFIER_STUDENT: float = -0.10


# =============================================================================
# Workload Modifiers
# =============================================================================

# Modifier for HIGH workload
WORKLOAD_MODIFIER_HIGH: float = -0.10

# Modifier for OVERLOAD workload
WORKLOAD_MODIFIER_OVERLOAD: float = -0.20


# =============================================================================
# Response Time Constants (seconds)
# =============================================================================

# Base time for PM to cross-check an action
PM_CROSSCHECK_BASE_TIME: float = 1.5

# Time for PM to verbalize a correction
PM_CORRECTION_TIME: float = 2.0

# Time for TCAS callout
TCAS_CALLOUT_TIME: float = 1.0

# Time for go-around callout
GO_AROUND_CALLOUT_TIME: float = 1.5


# =============================================================================
# Callout Templates
# =============================================================================

CALLOUT_ALTITUDE_ERROR: str = "Check altitude, cleared {cleared}, set {selected}"
CALLOUT_HEADING_ERROR: str = "Check heading, assigned {assigned}"
CALLOUT_SPEED_ERROR: str = "Verify speed, cleared {cleared}"
CALLOUT_READBACK_ERROR: str = "Verify readback, I heard {heard}"
CALLOUT_TCAS_OPPOSITE: str = "TCAS says {recommended}!"
CALLOUT_UNSTABLE: str = "Unstable, go around!"
CALLOUT_BELOW_GLIDESLOPE: str = "Glideslope!"
CALLOUT_SINK_RATE: str = "Sink rate!"


def get_fatigue_modifier(fatigue_level: str) -> float:
    """
    Get the catch probability modifier for a fatigue level.

    Args:
        fatigue_level: Fatigue level string

    Returns:
        Modifier to apply to base probability
    """
    modifiers = {
        "RESTED": FATIGUE_MODIFIER_RESTED,
        "NORMAL": 0.0,
        "FATIGUED": FATIGUE_MODIFIER_FATIGUED,
        "EXHAUSTED": FATIGUE_MODIFIER_EXHAUSTED,
    }
    return modifiers.get(fatigue_level.upper(), 0.0)


def get_experience_modifier(experience_level: str) -> float:
    """
    Get the catch probability modifier for an experience level.

    Args:
        experience_level: Experience level string

    Returns:
        Modifier to apply to base probability
    """
    modifiers = {
        "CAPTAIN": EXPERIENCE_MODIFIER_CAPTAIN,
        "SENIOR": EXPERIENCE_MODIFIER_SENIOR,
        "STANDARD": EXPERIENCE_MODIFIER_STANDARD,
        "JUNIOR": EXPERIENCE_MODIFIER_JUNIOR,
        "STUDENT": EXPERIENCE_MODIFIER_STUDENT,
    }
    return modifiers.get(experience_level.upper(), 0.0)


def get_workload_modifier(workload_level: str) -> float:
    """
    Get the catch probability modifier for a workload level.

    Args:
        workload_level: Workload level string

    Returns:
        Modifier to apply to base probability
    """
    modifiers = {
        "LOW": 0.0,
        "NORMAL": 0.0,
        "HIGH": WORKLOAD_MODIFIER_HIGH,
        "OVERLOAD": WORKLOAD_MODIFIER_OVERLOAD,
    }
    return modifiers.get(workload_level.upper(), 0.0)
