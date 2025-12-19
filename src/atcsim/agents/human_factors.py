"""
Human Factors Constants for Agent Behavior.

Provides probability distributions and rates for human performance
modeling based on aviation human factors research.

Data Sources:
    - NASA Aviation Safety Reporting System (ASRS)
    - FAA Human Factors Design Standard (HFDS)
    - Eurocontrol Human Performance studies
    - NTSB accident investigation data
    - FAA AC 120-51E (Crew Resource Management)

PRISM Correspondence:
    specs/prism/constants/human_factors.const (planned)
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, auto
from typing import Optional

from atcsim.core.probabilistic import PRISMConstant


class ExperienceLevel(Enum):
    """Pilot or controller experience level."""

    STUDENT = auto()  # In training
    JUNIOR = auto()  # < 2 years experience
    STANDARD = auto()  # 2-10 years experience
    SENIOR = auto()  # > 10 years experience
    CAPTAIN = auto()  # PIC with extensive experience


class FatigueLevel(Enum):
    """Fatigue level affecting performance."""

    RESTED = auto()  # Fully rested, beginning of duty
    NORMAL = auto()  # Mid-duty, normal alertness
    FATIGUED = auto()  # Late duty, reduced alertness
    EXHAUSTED = auto()  # Extended duty, significantly impaired


class WorkloadState(Enum):
    """Current workload state."""

    UNDERLOAD = auto()  # Too little to do, complacency risk
    OPTIMAL = auto()  # Good workload, peak performance
    HIGH = auto()  # High workload, some degradation
    OVERLOAD = auto()  # Overloaded, significant degradation


# =============================================================================
# PILOT HUMAN FACTORS CONSTANTS
# =============================================================================

class PilotResponseTime:
    """
    Pilot response time distributions (seconds).

    Based on NASA/FAA human factors research and ASRS data.
    """

    # Clearance readback - time to begin speaking after ATC transmission ends
    READBACK_MEAN = PRISMConstant(
        "READBACK_MEAN", 2.5,
        "human_factors",
        "Mean readback delay (seconds)",
        min_value=0.5, max_value=10.0
    )
    READBACK_STD = PRISMConstant(
        "READBACK_STD", 1.0,
        "human_factors",
        "Readback delay std dev",
        min_value=0.1, max_value=5.0
    )

    # TCAS RA response - time to initiate maneuver after RA
    TCAS_RA_MEAN = PRISMConstant(
        "TCAS_RA_MEAN", 5.0,
        "human_factors",
        "Mean TCAS RA response time (seconds)",
        min_value=1.0, max_value=15.0
    )
    TCAS_RA_STD = PRISMConstant(
        "TCAS_RA_STD", 2.0,
        "human_factors",
        "TCAS RA response std dev",
        min_value=0.5, max_value=5.0
    )

    # Clearance execution - time to begin complying after readback
    EXECUTION_MEAN = PRISMConstant(
        "EXECUTION_MEAN", 3.0,
        "human_factors",
        "Mean clearance execution delay (seconds)",
        min_value=1.0, max_value=10.0
    )

    # Emergency response - time to begin emergency actions
    EMERGENCY_MEAN = PRISMConstant(
        "EMERGENCY_MEAN", 2.0,
        "human_factors",
        "Mean emergency response time (seconds)",
        min_value=0.5, max_value=5.0
    )


class PilotComplianceRates:
    """
    Pilot compliance probabilities.

    Probabilities of correctly following clearances and procedures.
    """

    # Normal clearance compliance (non-conflicting)
    CLEARANCE_COMPLY = PRISMConstant(
        "P_CLEARANCE_COMPLY", 0.995,
        "human_factors",
        "Probability of complying with normal clearance"
    )

    # TCAS RA compliance (from FAA/Eurocontrol data)
    TCAS_RA_COMPLY = PRISMConstant(
        "P_TCAS_RA_COMPLY", 0.95,
        "human_factors",
        "Probability of following TCAS RA"
    )

    # TCAS RA opposite maneuver (pilot flies opposite direction)
    TCAS_RA_OPPOSITE = PRISMConstant(
        "P_TCAS_RA_OPPOSITE", 0.02,
        "human_factors",
        "Probability of opposite TCAS response"
    )

    # Altitude readback accuracy
    ALTITUDE_READBACK_CORRECT = PRISMConstant(
        "P_ALT_READBACK_CORRECT", 0.97,
        "human_factors",
        "Probability of correct altitude readback"
    )

    # Heading readback accuracy
    HEADING_READBACK_CORRECT = PRISMConstant(
        "P_HDG_READBACK_CORRECT", 0.98,
        "human_factors",
        "Probability of correct heading readback"
    )

    # Frequency readback accuracy
    FREQ_READBACK_CORRECT = PRISMConstant(
        "P_FREQ_READBACK_CORRECT", 0.96,
        "human_factors",
        "Probability of correct frequency readback"
    )

    # Callsign confusion probability
    CALLSIGN_CONFUSION = PRISMConstant(
        "P_CALLSIGN_CONFUSION", 0.02,
        "human_factors",
        "Probability of callsign confusion error"
    )


class PilotErrorRates:
    """
    Pilot error probabilities by type.

    Based on ASRS data and NTSB accident analysis.
    """

    # Altitude bust (level off at wrong altitude)
    ALTITUDE_BUST = PRISMConstant(
        "P_ALTITUDE_BUST", 0.005,
        "human_factors",
        "Probability of altitude deviation error"
    )

    # Heading deviation (fly wrong heading)
    HEADING_DEVIATION = PRISMConstant(
        "P_HEADING_DEVIATION", 0.003,
        "human_factors",
        "Probability of heading deviation error"
    )

    # Missed approach trigger (fail to go around when required)
    MISSED_APPROACH_DELAY = PRISMConstant(
        "P_MISSED_APPROACH_DELAY", 0.02,
        "human_factors",
        "Probability of delayed go-around decision"
    )

    # Runway incursion (taxi onto wrong runway/taxiway)
    RUNWAY_INCURSION = PRISMConstant(
        "P_RUNWAY_INCURSION", 0.0001,
        "human_factors",
        "Probability of runway incursion error"
    )

    # Unstabilized approach continuation
    UNSTABLE_CONTINUE = PRISMConstant(
        "P_UNSTABLE_CONTINUE", 0.03,
        "human_factors",
        "Probability of continuing unstable approach"
    )


# =============================================================================
# CONTROLLER HUMAN FACTORS CONSTANTS
# =============================================================================

class ControllerResponseTime:
    """
    Controller response time distributions (seconds).
    """

    # Response to pilot request
    REQUEST_RESPONSE_MEAN = PRISMConstant(
        "CTL_REQUEST_MEAN", 8.0,
        "human_factors",
        "Mean time to respond to pilot request (seconds)",
        min_value=2.0, max_value=30.0
    )
    REQUEST_RESPONSE_STD = PRISMConstant(
        "CTL_REQUEST_STD", 4.0,
        "human_factors",
        "Request response std dev",
        min_value=1.0, max_value=15.0
    )

    # Conflict alert response
    CONFLICT_RESPONSE_MEAN = PRISMConstant(
        "CTL_CONFLICT_MEAN", 4.0,
        "human_factors",
        "Mean conflict alert response time (seconds)",
        min_value=1.0, max_value=10.0
    )

    # Handoff initiation
    HANDOFF_INITIATION_MEAN = PRISMConstant(
        "CTL_HANDOFF_MEAN", 15.0,
        "human_factors",
        "Mean time before handoff (seconds before boundary)",
        min_value=5.0, max_value=60.0
    )


class ControllerErrorRates:
    """
    Controller error rates by workload level.

    Errors increase significantly under high workload.
    """

    # Base error rate (optimal workload)
    BASE_ERROR_RATE = PRISMConstant(
        "CTL_BASE_ERROR", 0.001,
        "human_factors",
        "Base controller error rate (optimal workload)"
    )

    # High workload multiplier
    HIGH_WORKLOAD_MULTIPLIER = PRISMConstant(
        "CTL_HIGH_WL_MULT", 3.0,
        "human_factors",
        "Error rate multiplier at high workload",
        min_value=1.0, max_value=10.0
    )

    # Overload multiplier
    OVERLOAD_MULTIPLIER = PRISMConstant(
        "CTL_OVERLOAD_MULT", 10.0,
        "human_factors",
        "Error rate multiplier at overload",
        min_value=5.0, max_value=50.0
    )

    # Clearance readback verification miss
    READBACK_MISS = PRISMConstant(
        "CTL_READBACK_MISS", 0.05,
        "human_factors",
        "Probability of missing readback error"
    )


class ControllerDecisionFactors:
    """
    Factors affecting controller decision-making.
    """

    # Probability of approving marginal request
    APPROVE_MARGINAL = PRISMConstant(
        "CTL_APPROVE_MARGINAL", 0.7,
        "human_factors",
        "Probability of approving borderline request"
    )

    # Probability of offering alternative
    OFFER_ALTERNATIVE = PRISMConstant(
        "CTL_OFFER_ALT", 0.8,
        "human_factors",
        "Probability of offering alternative when denying"
    )

    # Time pressure threshold (seconds) - faster if behind
    TIME_PRESSURE_THRESHOLD = PRISMConstant(
        "CTL_TIME_PRESSURE", 5.0,
        "human_factors",
        "Response speedup when behind (seconds)",
        min_value=0.0, max_value=30.0
    )


# =============================================================================
# FATIGUE AND EXPERIENCE MODIFIERS
# =============================================================================

@dataclass
class FatigueModifiers:
    """
    Modifiers to apply based on fatigue level.

    Fatigue increases error rates and response times.
    """

    error_rate_multiplier: float = 1.0
    response_time_multiplier: float = 1.0
    compliance_reduction: float = 0.0  # Subtracted from compliance prob

    @classmethod
    def for_level(cls, level: FatigueLevel) -> "FatigueModifiers":
        """Get modifiers for fatigue level."""
        modifiers = {
            FatigueLevel.RESTED: cls(1.0, 1.0, 0.0),
            FatigueLevel.NORMAL: cls(1.0, 1.0, 0.0),
            FatigueLevel.FATIGUED: cls(2.0, 1.3, 0.02),
            FatigueLevel.EXHAUSTED: cls(5.0, 1.8, 0.05),
        }
        return modifiers.get(level, cls())


@dataclass
class ExperienceModifiers:
    """
    Modifiers to apply based on experience level.

    Experience reduces error rates and response times.
    """

    error_rate_multiplier: float = 1.0
    response_time_multiplier: float = 1.0
    compliance_bonus: float = 0.0  # Added to compliance prob

    @classmethod
    def for_level(cls, level: ExperienceLevel) -> "ExperienceModifiers":
        """Get modifiers for experience level."""
        modifiers = {
            ExperienceLevel.STUDENT: cls(3.0, 1.5, -0.05),
            ExperienceLevel.JUNIOR: cls(1.5, 1.2, -0.02),
            ExperienceLevel.STANDARD: cls(1.0, 1.0, 0.0),
            ExperienceLevel.SENIOR: cls(0.7, 0.9, 0.01),
            ExperienceLevel.CAPTAIN: cls(0.5, 0.8, 0.02),
        }
        return modifiers.get(level, cls())


@dataclass
class WorkloadModifiers:
    """
    Modifiers to apply based on workload state.
    """

    error_rate_multiplier: float = 1.0
    response_time_multiplier: float = 1.0
    attention_factor: float = 1.0  # Affects detection probability

    @classmethod
    def for_state(cls, state: WorkloadState) -> "WorkloadModifiers":
        """Get modifiers for workload state."""
        modifiers = {
            WorkloadState.UNDERLOAD: cls(1.5, 1.2, 0.8),  # Complacency
            WorkloadState.OPTIMAL: cls(1.0, 1.0, 1.0),
            WorkloadState.HIGH: cls(2.0, 1.3, 0.9),
            WorkloadState.OVERLOAD: cls(5.0, 2.0, 0.7),
        }
        return modifiers.get(state, cls())


# =============================================================================
# COMMUNICATION FACTORS
# =============================================================================

class CommunicationFactors:
    """
    Factors affecting radio communication quality.
    """

    # Probability of successful first transmission
    FIRST_TX_SUCCESS = PRISMConstant(
        "P_FIRST_TX_SUCCESS", 0.95,
        "human_factors",
        "Probability of successful first transmission"
    )

    # Probability of hearback error (pilot hears wrong)
    HEARBACK_ERROR = PRISMConstant(
        "P_HEARBACK_ERROR", 0.03,
        "human_factors",
        "Probability of pilot mishearing transmission"
    )

    # Probability of blocked transmission detection
    BLOCKED_DETECT = PRISMConstant(
        "P_BLOCKED_DETECT", 0.8,
        "human_factors",
        "Probability of detecting blocked transmission"
    )

    # Step-on probability (simultaneous transmission)
    STEP_ON = PRISMConstant(
        "P_STEP_ON", 0.02,
        "human_factors",
        "Probability of stepping on another transmission"
    )


# =============================================================================
# SITUATIONAL AWARENESS
# =============================================================================

class SituationalAwareness:
    """
    Factors affecting situational awareness.
    """

    # Traffic awareness (probability of noticing proximate traffic)
    TRAFFIC_AWARE_VFR = PRISMConstant(
        "P_TRAFFIC_AWARE_VFR", 0.7,
        "human_factors",
        "Traffic awareness probability in VMC"
    )
    TRAFFIC_AWARE_IFR = PRISMConstant(
        "P_TRAFFIC_AWARE_IFR", 0.3,
        "human_factors",
        "Traffic awareness probability in IMC"
    )

    # Weather awareness (probability of noticing deteriorating weather)
    WEATHER_AWARE = PRISMConstant(
        "P_WEATHER_AWARE", 0.85,
        "human_factors",
        "Probability of noticing weather change"
    )

    # Equipment failure awareness
    EQUIPMENT_AWARE = PRISMConstant(
        "P_EQUIPMENT_AWARE", 0.95,
        "human_factors",
        "Probability of noticing equipment failure"
    )


def get_adjusted_probability(
    base_probability: float,
    experience: ExperienceLevel = ExperienceLevel.STANDARD,
    fatigue: FatigueLevel = FatigueLevel.NORMAL,
    workload: WorkloadState = WorkloadState.OPTIMAL,
) -> float:
    """
    Adjust a base probability for human factors.

    Args:
        base_probability: Base probability value
        experience: Pilot/controller experience level
        fatigue: Current fatigue level
        workload: Current workload state

    Returns:
        Adjusted probability clamped to [0, 1]
    """
    exp_mod = ExperienceModifiers.for_level(experience)
    fat_mod = FatigueModifiers.for_level(fatigue)
    wl_mod = WorkloadModifiers.for_state(workload)

    # For compliance-type probabilities, add bonuses/reductions
    adjusted = base_probability
    adjusted += exp_mod.compliance_bonus
    adjusted -= fat_mod.compliance_reduction

    # Clamp to valid probability range
    return max(0.0, min(1.0, adjusted))


def get_adjusted_response_time(
    base_time: float,
    experience: ExperienceLevel = ExperienceLevel.STANDARD,
    fatigue: FatigueLevel = FatigueLevel.NORMAL,
    workload: WorkloadState = WorkloadState.OPTIMAL,
) -> float:
    """
    Adjust a base response time for human factors.

    Args:
        base_time: Base response time in seconds
        experience: Pilot/controller experience level
        fatigue: Current fatigue level
        workload: Current workload state

    Returns:
        Adjusted response time (always positive)
    """
    exp_mod = ExperienceModifiers.for_level(experience)
    fat_mod = FatigueModifiers.for_level(fatigue)
    wl_mod = WorkloadModifiers.for_state(workload)

    adjusted = base_time
    adjusted *= exp_mod.response_time_multiplier
    adjusted *= fat_mod.response_time_multiplier
    adjusted *= wl_mod.response_time_multiplier

    return max(0.1, adjusted)


def get_adjusted_error_rate(
    base_rate: float,
    experience: ExperienceLevel = ExperienceLevel.STANDARD,
    fatigue: FatigueLevel = FatigueLevel.NORMAL,
    workload: WorkloadState = WorkloadState.OPTIMAL,
) -> float:
    """
    Adjust a base error rate for human factors.

    Args:
        base_rate: Base error probability
        experience: Pilot/controller experience level
        fatigue: Current fatigue level
        workload: Current workload state

    Returns:
        Adjusted error rate clamped to [0, 1]
    """
    exp_mod = ExperienceModifiers.for_level(experience)
    fat_mod = FatigueModifiers.for_level(fatigue)
    wl_mod = WorkloadModifiers.for_state(workload)

    adjusted = base_rate
    adjusted *= exp_mod.error_rate_multiplier
    adjusted *= fat_mod.error_rate_multiplier
    adjusted *= wl_mod.error_rate_multiplier

    return max(0.0, min(1.0, adjusted))


def sample_response_time(
    base_time: float,
    sampler: "ProbabilisticSampler",
    experience: ExperienceLevel = ExperienceLevel.STANDARD,
    fatigue: FatigueLevel = FatigueLevel.NORMAL,
    workload: WorkloadState = WorkloadState.OPTIMAL,
    std_ratio: float = 0.3,
    min_time: float = 1.0,
) -> float:
    """
    Sample a response time with human factors adjustment.

    Applies human factors modifiers to the base time, then samples
    from a Gaussian distribution.

    Args:
        base_time: Base response time in seconds
        sampler: Probabilistic sampler for random sampling
        experience: Agent experience level
        fatigue: Current fatigue level
        workload: Current workload state
        std_ratio: Standard deviation as ratio of adjusted time (default 0.3)
        min_time: Minimum returned time (default 1.0 second)

    Returns:
        Sampled response time (at least min_time)
    """
    from atcsim.core.probabilistic import ProbabilisticSampler

    adjusted_base = get_adjusted_response_time(
        base_time, experience, fatigue, workload
    )
    std = adjusted_base * std_ratio
    time = sampler._rng.gauss(adjusted_base, std)
    return max(min_time, time)
