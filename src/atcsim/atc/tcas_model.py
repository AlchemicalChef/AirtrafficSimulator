"""
TCAS Performance Model (DTMC).

Discrete-time Markov chain model of TCAS detection, alerting,
pilot response, and resolution outcomes.

PRISM Correspondence:
    specs/prism/dtmc/tcas_performance.pm

TLA+ Correspondence:
    specs/tla/SafetyAlerts.tla
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import IntEnum, auto
from typing import Callable, Optional

from atcsim.core.probabilistic import (
    ProbabilisticSampler,
    TCASConstants,
    get_sampler,
)

logger = logging.getLogger(__name__)


class TCASState(IntEnum):
    """
    TCAS encounter state matching PRISM model.

    PRISM variable: state : [0..6]
    """

    CLEAR = 0  # No traffic
    PROXIMATE = 1  # Traffic detected in proximity
    TA_ACTIVE = 2  # Traffic Advisory issued
    RA_ACTIVE = 3  # Resolution Advisory issued
    MANEUVERING = 4  # Pilot executing RA
    RESOLVED = 5  # Conflict resolved
    NMAC = 6  # Near Mid-Air Collision


class PilotResponse(IntEnum):
    """Pilot response to RA."""

    COMPLY = auto()  # Follow RA guidance
    IGNORE = auto()  # No response
    OPPOSITE = auto()  # Maneuver opposite to RA


class TCASAlertType(IntEnum):
    """Type of TCAS alert."""

    NONE = 0
    TRAFFIC_ADVISORY = 1
    RESOLUTION_ADVISORY = 2


class RAType(IntEnum):
    """Resolution Advisory types per TCAS II v7.1."""

    NONE = 0
    # Corrective RAs (require pilot action)
    CLIMB = 1
    CLIMB_NOW = 2
    INCREASE_CLIMB = 3
    DESCEND = 4
    DESCEND_NOW = 5
    INCREASE_DESCEND = 6
    # Preventive RAs (maintain current state)
    MONITOR_VS = 10
    DONT_CLIMB = 11
    DONT_DESCEND = 12
    LIMIT_CLIMB = 13      # Do not exceed X fpm climb
    LIMIT_DESCEND = 14    # Do not exceed X fpm descent
    # Weakening/Reversal
    ADJUST_VS = 20
    LEVEL_OFF = 21


@dataclass
class TCASThresholds:
    """
    TCAS II sensitivity level thresholds.

    Per RTCA DO-185B / FAA TSO-C119c.
    Tau = time to collision (seconds)
    DMOD = Distance MODification (nm) - horizontal miss distance threshold
    ZTHR = altitude threshold (feet)
    ALIM = altitude limit for RA (target vertical separation to achieve)
    """

    sensitivity_level: int
    altitude_floor_agl: int   # Minimum altitude AGL for this SL
    altitude_ceiling_agl: int  # Maximum altitude AGL for this SL
    tau_ta: int               # TA tau threshold (seconds)
    tau_ra: int               # RA tau threshold (seconds)
    dmod_ta: float            # TA DMOD (nm)
    dmod_ra: float            # RA DMOD (nm)
    zthr_ta: int              # TA altitude threshold (feet)
    zthr_ra: int              # RA altitude threshold (feet)
    alim: int                 # Target vertical separation (feet)


# TCAS II Sensitivity Level definitions per RTCA DO-185B
TCAS_SENSITIVITY_LEVELS = {
    # SL2: TA-only mode (very low altitude)
    2: TCASThresholds(
        sensitivity_level=2,
        altitude_floor_agl=0,
        altitude_ceiling_agl=1000,
        tau_ta=20, tau_ra=0,      # No RA below 1000 AGL
        dmod_ta=0.30, dmod_ra=0.0,
        zthr_ta=850, zthr_ra=0,
        alim=0,
    ),
    # SL3: Low altitude
    3: TCASThresholds(
        sensitivity_level=3,
        altitude_floor_agl=1000,
        altitude_ceiling_agl=2350,
        tau_ta=25, tau_ra=15,
        dmod_ta=0.33, dmod_ra=0.20,
        zthr_ta=850, zthr_ra=300,
        alim=300,
    ),
    # SL4: Transition altitude
    4: TCASThresholds(
        sensitivity_level=4,
        altitude_floor_agl=2350,
        altitude_ceiling_agl=5000,
        tau_ta=30, tau_ra=20,
        dmod_ta=0.48, dmod_ra=0.35,
        zthr_ta=850, zthr_ra=300,
        alim=300,
    ),
    # SL5: Medium altitude
    5: TCASThresholds(
        sensitivity_level=5,
        altitude_floor_agl=5000,
        altitude_ceiling_agl=10000,
        tau_ta=40, tau_ra=25,
        dmod_ta=0.75, dmod_ra=0.55,
        zthr_ta=850, zthr_ra=350,
        alim=350,
    ),
    # SL6: Higher altitude
    6: TCASThresholds(
        sensitivity_level=6,
        altitude_floor_agl=10000,
        altitude_ceiling_agl=20000,
        tau_ta=45, tau_ra=30,
        dmod_ta=1.00, dmod_ra=0.80,
        zthr_ta=850, zthr_ra=400,
        alim=400,
    ),
    # SL7: High altitude (FL200+)
    7: TCASThresholds(
        sensitivity_level=7,
        altitude_floor_agl=20000,
        altitude_ceiling_agl=100000,
        tau_ta=48, tau_ra=35,
        dmod_ta=1.30, dmod_ra=1.10,
        zthr_ta=850, zthr_ra=600,
        alim=600,
    ),
}


def get_sensitivity_level(altitude_agl: float) -> int:
    """
    Get TCAS sensitivity level for a given altitude AGL.

    Args:
        altitude_agl: Altitude above ground level in feet

    Returns:
        Sensitivity level (2-7)
    """
    if altitude_agl < 1000:
        return 2  # TA-only
    elif altitude_agl < 2350:
        return 3
    elif altitude_agl < 5000:
        return 4
    elif altitude_agl < 10000:
        return 5
    elif altitude_agl < 20000:
        return 6
    else:
        return 7


def get_tcas_thresholds(altitude_agl: float) -> TCASThresholds:
    """
    Get TCAS thresholds for a given altitude AGL.

    Args:
        altitude_agl: Altitude above ground level in feet

    Returns:
        TCASThresholds for the appropriate sensitivity level
    """
    sl = get_sensitivity_level(altitude_agl)
    return TCAS_SENSITIVITY_LEVELS[sl]


def is_ra_inhibited(altitude_agl: float, ra_type: RAType = RAType.DESCEND) -> bool:
    """
    Check if an RA type is inhibited at the given altitude.

    Per TCAS II v7.1 altitude-based inhibits:
    - All RAs inhibited below 500 ft AGL (approach) / 400 ft (takeoff)
    - Descend RA inhibited below 1100 ft AGL
    - Increase Descend inhibited below 1450 ft AGL

    Args:
        altitude_agl: Altitude above ground level in feet
        ra_type: Type of RA to check

    Returns:
        True if the RA should be inhibited at this altitude
    """
    # All RAs inhibited below 500 ft AGL
    if altitude_agl < 500:
        return True

    # Descend RAs inhibited below 1100 ft AGL
    if ra_type in (RAType.DESCEND, RAType.DESCEND_NOW) and altitude_agl < 1100:
        return True

    # Increase Descend inhibited below 1450 ft AGL
    if ra_type == RAType.INCREASE_DESCEND and altitude_agl < 1450:
        return True

    return False


@dataclass
class TCASEncounter:
    """
    A single TCAS encounter from detection to resolution.

    Tracks the progression through TCAS states with probabilities
    matching the PRISM specification.
    """

    encounter_id: str
    start_time: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    # Current state
    state: TCASState = TCASState.CLEAR

    # Encounter properties
    is_genuine_threat: bool = True
    is_false_positive: bool = False

    # Detection
    was_detected: bool = False
    detection_time: Optional[datetime] = None

    # Alerting
    alert_type: TCASAlertType = TCASAlertType.NONE
    ta_time: Optional[datetime] = None
    ra_time: Optional[datetime] = None

    # RA guidance
    recommended_maneuver: Optional[str] = None  # "CLIMB", "DESCEND", "LEVEL_OFF", etc.
    ra_type: RAType = RAType.NONE  # Actual RA type from enum
    intruder_relative_altitude: float = 0.0  # Positive = above, negative = below

    # Aircraft state for RA selection
    own_vertical_rate: float = 0.0  # Own aircraft vertical rate (fpm), positive = climbing
    intruder_vertical_rate: float = 0.0  # Intruder vertical rate (fpm)
    closure_rate: float = 0.0  # Vertical closure rate (fpm)
    altitude_agl: float = 10000.0  # Own altitude AGL for sensitivity level
    tau: float = 0.0  # Time to CPA in seconds

    # RA history for reversal detection (per DO-185B)
    ra_history: list["RAType"] = field(default_factory=list)  # Sequence of RAs issued
    vertical_separation: float = 0.0  # Current vertical separation (feet)
    previous_separation: float = 0.0  # Previous separation for trend
    separation_trend: float = 0.0  # Separation change rate (ft/s)
    time_in_maneuver: float = 0.0  # Seconds since RA compliance began
    alim_target: int = 0  # Target ALIM (altitude limit) for current RA

    # Pilot response
    pilot_response: Optional[PilotResponse] = None
    response_time_seconds: float = 0.0

    # Outcome
    resolution_time: Optional[datetime] = None
    final_state: Optional[TCASState] = None
    resolution_success: Optional[bool] = None  # Whether RA maneuver succeeded
    reversal_count: int = 0  # Number of RA reversals during encounter

    @property
    def is_resolved(self) -> bool:
        """Check if encounter reached resolution."""
        return self.state == TCASState.RESOLVED

    @property
    def is_nmac(self) -> bool:
        """Check if encounter resulted in NMAC."""
        return self.state == TCASState.NMAC

    @property
    def is_terminal(self) -> bool:
        """Check if encounter reached terminal state."""
        return self.state in (TCASState.RESOLVED, TCASState.NMAC)


@dataclass
class TCASEncounterEvent:
    """Event during a TCAS encounter."""

    timestamp: datetime
    encounter_id: str
    transition: str
    from_state: TCASState
    to_state: TCASState
    probability_used: float


@dataclass
class TCASPerformanceModel:
    """
    Discrete-Time Markov Chain model for TCAS performance.

    Simulates TCAS encounters using probabilities from PRISM
    specification tcas_performance.pm.

    Key Probabilities (from FAA/Eurocontrol data):
        P_DETECT = 0.97      Detection probability
        P_FALSE_POS = 0.02   False positive rate
        P_COMPLY = 0.95      Pilot RA compliance
        P_RESOLVE = 0.999    Resolution success given compliance

    Usage:
        model = TCASPerformanceModel()
        encounter = model.create_encounter("ENC001")
        while not encounter.is_terminal:
            model.step_encounter(encounter)

    PRISM Correspondence:
        This class implements the same state machine as
        specs/prism/dtmc/tcas_performance.pm with identical
        transition probabilities.
    """

    # Sampler for probabilistic transitions
    sampler: Optional[ProbabilisticSampler] = None

    # Active encounters
    encounters: dict[str, TCASEncounter] = field(default_factory=dict)

    # Event history
    history: list[TCASEncounterEvent] = field(default_factory=list)
    max_history: int = 1000

    # Statistics
    total_encounters: int = 0
    total_detections: int = 0
    total_tas: int = 0
    total_ras: int = 0
    total_resolved: int = 0
    total_nmacs: int = 0
    total_compliant: int = 0

    # Callbacks
    on_ta: Optional[Callable[[TCASEncounter], None]] = None
    on_ra: Optional[Callable[[TCASEncounter], None]] = None
    on_resolution: Optional[Callable[[TCASEncounter], None]] = None
    on_nmac: Optional[Callable[[TCASEncounter], None]] = None

    def __post_init__(self) -> None:
        """Initialize sampler if not provided."""
        if self.sampler is None:
            self.sampler = get_sampler()

    def reset(self) -> None:
        """Reset model state."""
        self.encounters.clear()
        self.history.clear()
        self.total_encounters = 0
        self.total_detections = 0
        self.total_tas = 0
        self.total_ras = 0
        self.total_resolved = 0
        self.total_nmacs = 0
        self.total_compliant = 0

    def create_encounter(
        self,
        encounter_id: str,
        is_genuine_threat: bool = True,
    ) -> TCASEncounter:
        """
        Create a new TCAS encounter.

        Args:
            encounter_id: Unique identifier for this encounter
            is_genuine_threat: Whether this is a real threat or false alarm

        Returns:
            New TCASEncounter in CLEAR state
        """
        encounter = TCASEncounter(
            encounter_id=encounter_id,
            is_genuine_threat=is_genuine_threat,
            is_false_positive=not is_genuine_threat,
        )
        self.encounters[encounter_id] = encounter
        self.total_encounters += 1
        return encounter

    def step_encounter(self, encounter: TCASEncounter) -> Optional[TCASEncounterEvent]:
        """
        Advance encounter by one state transition.

        Implements PRISM DTMC transitions:
            [detect] state=0 -> P_DETECT:(state'=1) + ...
            [ta] state=1 -> P_TA:(state'=2) + ...
            [ra] state=2 -> P_RA:(state'=3) + ...
            [respond] state=3 -> ... complex response tree

        Args:
            encounter: The encounter to advance

        Returns:
            Event describing the transition, or None if terminal
        """
        if encounter.is_terminal:
            return None

        old_state = encounter.state
        event: Optional[TCASEncounterEvent] = None

        if encounter.state == TCASState.CLEAR:
            event = self._process_detection(encounter)
        elif encounter.state == TCASState.PROXIMATE:
            event = self._process_ta_escalation(encounter)
        elif encounter.state == TCASState.TA_ACTIVE:
            event = self._process_ra_escalation(encounter)
        elif encounter.state == TCASState.RA_ACTIVE:
            event = self._process_pilot_response(encounter)
        elif encounter.state == TCASState.MANEUVERING:
            event = self._process_resolution(encounter)

        if event:
            self._record_event(event)

        return event

    def run_encounter_to_completion(
        self,
        encounter: TCASEncounter,
        max_steps: int = 20,
    ) -> list[TCASEncounterEvent]:
        """
        Run encounter until terminal state.

        Args:
            encounter: The encounter to run
            max_steps: Maximum transitions (safety limit)

        Returns:
            List of all events during encounter
        """
        events: list[TCASEncounterEvent] = []

        for _ in range(max_steps):
            event = self.step_encounter(encounter)
            if event:
                events.append(event)
            if encounter.is_terminal:
                break

        return events

    def _process_detection(
        self,
        encounter: TCASEncounter,
    ) -> TCASEncounterEvent:
        """
        Process CLEAR -> PROXIMATE transition.

        PRISM: [detect] state=0 & time<60 ->
            P_DETECT:(state'=1) & (genuine'=true) +
            P_FALSE_POS:(state'=1) & (genuine'=false) +
            (1-P_DETECT-P_FALSE_POS):(state'=0)
        """
        now = datetime.now(timezone.utc)

        if encounter.is_genuine_threat:
            # Genuine threat - use detection probability
            detected = self.sampler.sample_bernoulli(
                TCASConstants.P_DETECT.value
            )
            prob_used = TCASConstants.P_DETECT.value
        else:
            # Check for false positive
            detected = self.sampler.sample_bernoulli(
                TCASConstants.P_FALSE_POS.value
            )
            prob_used = TCASConstants.P_FALSE_POS.value

        if detected:
            encounter.state = TCASState.PROXIMATE
            encounter.was_detected = True
            encounter.detection_time = now
            self.total_detections += 1
            transition = "detect_success"
        else:
            # Stay in clear or go to NMAC if genuine undetected threat
            if encounter.is_genuine_threat:
                # Undetected genuine threat - potential NMAC
                # Simplified: small chance of NMAC if not detected
                if self.sampler.sample_bernoulli(0.01, success_is_bad=True):
                    encounter.state = TCASState.NMAC
                    encounter.final_state = TCASState.NMAC
                    self.total_nmacs += 1
                    transition = "undetected_nmac"
                    if self.on_nmac:
                        self.on_nmac(encounter)
                else:
                    encounter.state = TCASState.RESOLVED
                    encounter.final_state = TCASState.RESOLVED
                    self.total_resolved += 1
                    transition = "miss_safe"
            else:
                encounter.state = TCASState.RESOLVED
                encounter.final_state = TCASState.RESOLVED
                self.total_resolved += 1
                transition = "no_false_alarm"

        return TCASEncounterEvent(
            timestamp=now,
            encounter_id=encounter.encounter_id,
            transition=transition,
            from_state=TCASState.CLEAR,
            to_state=encounter.state,
            probability_used=prob_used,
        )

    def _process_ta_escalation(
        self,
        encounter: TCASEncounter,
    ) -> TCASEncounterEvent:
        """
        Process PROXIMATE -> TA_ACTIVE transition.

        PRISM: [ta] state=1 ->
            P_TA_GIVEN_PROXIMITY:(state'=2) +
            (1-P_TA):(state'=0)
        """
        now = datetime.now(timezone.utc)

        ta_issued = self.sampler.sample_bernoulli(
            TCASConstants.P_TA_GIVEN_PROXIMITY.value
        )

        if ta_issued:
            encounter.state = TCASState.TA_ACTIVE
            encounter.alert_type = TCASAlertType.TRAFFIC_ADVISORY
            encounter.ta_time = now
            self.total_tas += 1
            transition = "ta_issued"
            if self.on_ta:
                self.on_ta(encounter)
        else:
            # Traffic diverges, return to clear/resolved
            encounter.state = TCASState.RESOLVED
            encounter.final_state = TCASState.RESOLVED
            self.total_resolved += 1
            transition = "traffic_diverged"

        return TCASEncounterEvent(
            timestamp=now,
            encounter_id=encounter.encounter_id,
            transition=transition,
            from_state=TCASState.PROXIMATE,
            to_state=encounter.state,
            probability_used=TCASConstants.P_TA_GIVEN_PROXIMITY.value,
        )

    def _select_ra_type(
        self,
        encounter: TCASEncounter,
        sense: str,  # "UP" or "DOWN"
    ) -> RAType:
        """
        Select appropriate RA type per RTCA DO-185B.

        Implements preventive vs corrective RA selection based on:
        - Own aircraft vertical rate
        - Intruder vertical rate
        - Vertical closure rate
        - Altitude separation trend

        Args:
            encounter: Current encounter with aircraft state
            sense: RA sense direction ("UP" for climb, "DOWN" for descend)

        Returns:
            Appropriate RAType enum value

        Per DO-185B:
        - Corrective RAs: Require immediate pilot action
        - Preventive RAs: Maintain current state (don't do something that would worsen)
        """
        own_vs = encounter.own_vertical_rate  # fpm, positive = climbing
        closure = abs(encounter.closure_rate)  # fpm

        # Thresholds for RA selection (per DO-185B)
        LEVEL_THRESHOLD = 300  # fpm - considered level flight
        LIMIT_RATE = 1500  # fpm - rate limiting threshold
        URGENT_CLOSURE = 4000  # fpm - high closure rate requiring immediate action

        is_level = abs(own_vs) < LEVEL_THRESHOLD
        is_climbing = own_vs >= LEVEL_THRESHOLD
        is_descending = own_vs <= -LEVEL_THRESHOLD

        if sense == "UP":
            # Need to climb or not descend

            if is_climbing:
                # Already climbing in desired direction
                if own_vs > LIMIT_RATE and closure > URGENT_CLOSURE:
                    # Need to climb faster
                    return RAType.INCREASE_CLIMB
                elif own_vs < 1000:
                    # Climbing but slowly - need more
                    return RAType.CLIMB
                else:
                    # Climbing adequately - preventive: monitor
                    return RAType.MONITOR_VS

            elif is_level:
                # Level flight - check if current state is safe
                if closure < URGENT_CLOSURE / 2:
                    # Low closure rate - preventive: don't descend
                    return RAType.DONT_DESCEND
                else:
                    # Higher closure - corrective: climb needed
                    return RAType.CLIMB

            else:
                # Descending - wrong direction
                if closure > URGENT_CLOSURE:
                    # Urgent - climb immediately
                    return RAType.CLIMB_NOW
                else:
                    # Corrective - stop descent and climb
                    return RAType.CLIMB

        else:  # sense == "DOWN"
            # Need to descend or not climb

            # Check altitude-based inhibits
            if is_ra_inhibited(encounter.altitude_agl, RAType.DESCEND):
                # Can't issue descend RA at this altitude
                # Issue preventive don't climb instead
                return RAType.DONT_CLIMB

            if is_descending:
                # Already descending in desired direction
                if abs(own_vs) > LIMIT_RATE and closure > URGENT_CLOSURE:
                    # Need to descend faster
                    return RAType.INCREASE_DESCEND
                elif abs(own_vs) < 1000:
                    # Descending but slowly - need more
                    return RAType.DESCEND
                else:
                    # Descending adequately - preventive: monitor
                    return RAType.MONITOR_VS

            elif is_level:
                # Level flight - check if current state is safe
                if closure < URGENT_CLOSURE / 2:
                    # Low closure rate - preventive: don't climb
                    return RAType.DONT_CLIMB
                else:
                    # Higher closure - corrective: descend needed
                    return RAType.DESCEND

            else:
                # Climbing - wrong direction
                if closure > URGENT_CLOSURE:
                    # Urgent - descend immediately
                    return RAType.DESCEND_NOW
                else:
                    # Corrective - stop climb and descend
                    return RAType.DESCEND

    def _ra_type_to_maneuver_string(self, ra_type: RAType) -> str:
        """Convert RAType to legacy maneuver string for backwards compatibility."""
        climb_types = {
            RAType.CLIMB, RAType.CLIMB_NOW, RAType.INCREASE_CLIMB,
            RAType.DONT_DESCEND, RAType.LIMIT_DESCEND,
        }
        descend_types = {
            RAType.DESCEND, RAType.DESCEND_NOW, RAType.INCREASE_DESCEND,
            RAType.DONT_CLIMB, RAType.LIMIT_CLIMB,
        }

        if ra_type in climb_types:
            return "CLIMB"
        elif ra_type in descend_types:
            return "DESCEND"
        elif ra_type == RAType.MONITOR_VS:
            return "MONITOR"
        elif ra_type in (RAType.ADJUST_VS, RAType.LEVEL_OFF):
            return "LEVEL_OFF"
        else:
            return "UNKNOWN"

    def _get_ra_sense(self, ra_type: RAType) -> str:
        """Get the sense (direction) of an RA type."""
        climb_types = {
            RAType.CLIMB, RAType.CLIMB_NOW, RAType.INCREASE_CLIMB,
            RAType.DONT_DESCEND, RAType.LIMIT_DESCEND,
        }
        if ra_type in climb_types:
            return "UP"
        return "DOWN"

    def _evaluate_ra_effectiveness(
        self,
        encounter: TCASEncounter,
    ) -> Optional[RAType]:
        """
        Evaluate if current RA is effective or needs modification.

        Per RTCA DO-185B, TCAS monitors RA effectiveness and issues:
        - Strengthening RA: When current RA insufficient
        - Weakening RA: When threat is clearing
        - Reversal RA: When initial RA made things worse

        Args:
            encounter: Current encounter with state

        Returns:
            New RAType if modification needed, None if current RA effective
        """
        current_ra = encounter.ra_type
        if current_ra == RAType.NONE:
            return None

        # Get ALIM for current altitude (target separation to achieve)
        thresholds = get_tcas_thresholds(encounter.altitude_agl)
        alim = thresholds.alim
        encounter.alim_target = alim

        # Update separation trend
        encounter.previous_separation = encounter.vertical_separation
        # In real implementation, vertical_separation would be updated from sensor
        # Here we estimate based on closure rate
        encounter.separation_trend = -encounter.closure_rate / 60  # ft/s

        current_sense = self._get_ra_sense(current_ra)
        time_elapsed = encounter.time_in_maneuver

        # Thresholds for RA modification (per DO-185B)
        REVERSAL_TIME_THRESHOLD = 5.0  # seconds - min time before considering reversal
        STRENGTHENING_CLOSURE = 3000  # fpm - closure rate requiring stronger RA
        WEAKENING_SEPARATION = 1.5  # multiplier of ALIM when we can weaken

        # Check if reversal is needed
        # Reversal triggered if: separation still decreasing after compliance time
        if (time_elapsed > REVERSAL_TIME_THRESHOLD and
            encounter.separation_trend < 0 and
            encounter.pilot_response == PilotResponse.COMPLY):

            # Separation still decreasing despite compliance - need reversal
            new_sense = "DOWN" if current_sense == "UP" else "UP"

            # Check altitude inhibits for reversal
            if new_sense == "DOWN" and is_ra_inhibited(encounter.altitude_agl, RAType.DESCEND):
                # Can't reverse to descend at low altitude
                logger.warning(
                    f"TCAS reversal to DESCEND inhibited at {encounter.altitude_agl:.0f}ft AGL"
                )
                # Issue stronger climb instead
                return RAType.INCREASE_CLIMB

            encounter.reversal_count += 1
            logger.info(
                f"TCAS RA reversal #{encounter.reversal_count}: {current_ra.name} -> "
                f"reversing to {new_sense} (separation trend: {encounter.separation_trend:.0f}ft/s)"
            )

            # Select appropriate reversal RA
            if new_sense == "UP":
                return RAType.CLIMB_NOW  # Urgent after failed RA
            else:
                return RAType.DESCEND_NOW

        # Check if strengthening is needed
        if (time_elapsed > 2.0 and
            encounter.closure_rate > STRENGTHENING_CLOSURE and
            encounter.pilot_response == PilotResponse.COMPLY):

            # Need stronger RA
            if current_sense == "UP":
                if current_ra in (RAType.CLIMB, RAType.DONT_DESCEND, RAType.MONITOR_VS):
                    logger.debug(f"TCAS strengthening: {current_ra.name} -> INCREASE_CLIMB")
                    return RAType.INCREASE_CLIMB
            else:
                if current_ra in (RAType.DESCEND, RAType.DONT_CLIMB, RAType.MONITOR_VS):
                    if not is_ra_inhibited(encounter.altitude_agl, RAType.INCREASE_DESCEND):
                        logger.debug(f"TCAS strengthening: {current_ra.name} -> INCREASE_DESCEND")
                        return RAType.INCREASE_DESCEND

        # Check if weakening is appropriate (threat clearing)
        if (encounter.vertical_separation > alim * WEAKENING_SEPARATION and
            encounter.separation_trend > 0):

            # Threat is clearing - can weaken RA
            if current_ra in (RAType.CLIMB_NOW, RAType.INCREASE_CLIMB):
                logger.debug(f"TCAS weakening: {current_ra.name} -> CLIMB")
                return RAType.CLIMB
            elif current_ra in (RAType.DESCEND_NOW, RAType.INCREASE_DESCEND):
                logger.debug(f"TCAS weakening: {current_ra.name} -> DESCEND")
                return RAType.DESCEND
            elif current_ra in (RAType.CLIMB, RAType.DESCEND):
                # Can transition to level off
                logger.debug(f"TCAS weakening: {current_ra.name} -> LEVEL_OFF")
                return RAType.LEVEL_OFF

        # Current RA is effective
        return None

    def update_encounter_state(
        self,
        encounter: TCASEncounter,
        own_vs: float,
        intruder_vs: float,
        vertical_separation: float,
        delta_time: float = 1.0,
    ) -> Optional[RAType]:
        """
        Update encounter state and check for RA modification.

        Call this method each simulation step to update the encounter
        with current aircraft states and check if RA needs modification.

        Args:
            encounter: The encounter to update
            own_vs: Own aircraft vertical speed (fpm)
            intruder_vs: Intruder vertical speed (fpm)
            vertical_separation: Current vertical separation (feet)
            delta_time: Time since last update (seconds)

        Returns:
            New RAType if modification issued, None otherwise
        """
        encounter.own_vertical_rate = own_vs
        encounter.intruder_vertical_rate = intruder_vs
        encounter.closure_rate = intruder_vs - own_vs  # Positive = converging
        encounter.vertical_separation = abs(vertical_separation)

        if encounter.state == TCASState.MANEUVERING:
            encounter.time_in_maneuver += delta_time

            # Evaluate if RA needs modification
            new_ra = self._evaluate_ra_effectiveness(encounter)
            if new_ra is not None:
                encounter.ra_history.append(encounter.ra_type)
                encounter.ra_type = new_ra
                encounter.recommended_maneuver = self._ra_type_to_maneuver_string(new_ra)

                if self.on_ra:
                    self.on_ra(encounter)

                return new_ra

        return None

    def _process_ra_escalation(
        self,
        encounter: TCASEncounter,
    ) -> TCASEncounterEvent:
        """
        Process TA_ACTIVE -> RA_ACTIVE transition.

        PRISM: [ra] state=2 ->
            P_RA_GIVEN_TA:(state'=3) +
            (1-P_RA):(state'=5)

        Implements DO-185B RA selection with preventive and corrective RAs.
        """
        now = datetime.now(timezone.utc)

        ra_issued = self.sampler.sample_bernoulli(
            TCASConstants.P_RA_GIVEN_TA.value
        )

        if ra_issued:
            encounter.state = TCASState.RA_ACTIVE
            encounter.alert_type = TCASAlertType.RESOLUTION_ADVISORY
            encounter.ra_time = now
            self.total_ras += 1
            transition = "ra_issued"

            # Determine RA sense based on relative altitude
            # In reality, TCAS coordinates with the other aircraft's TCAS
            # to issue complementary RAs (CAS logic).
            if encounter.intruder_relative_altitude > 0:
                # Intruder above - we should descend
                sense = "DOWN"
            elif encounter.intruder_relative_altitude < 0:
                # Intruder below - we should climb
                sense = "UP"
            else:
                # Level or unknown - randomly select to ensure coordination
                sense = "UP" if self.sampler.sample_bernoulli(0.5) else "DOWN"

            # Select appropriate RA type (corrective vs preventive)
            ra_type = self._select_ra_type(encounter, sense)
            encounter.ra_type = ra_type
            encounter.ra_history.append(ra_type)  # Record initial RA
            encounter.recommended_maneuver = self._ra_type_to_maneuver_string(ra_type)

            # Set ALIM target for this encounter
            thresholds = get_tcas_thresholds(encounter.altitude_agl)
            encounter.alim_target = thresholds.alim

            logger.debug(
                f"TCAS RA selected: {ra_type.name} (sense={sense}, "
                f"own_vs={encounter.own_vertical_rate:.0f}fpm, "
                f"closure={encounter.closure_rate:.0f}fpm, "
                f"ALIM={encounter.alim_target}ft)"
            )

            if self.on_ra:
                self.on_ra(encounter)
        else:
            # TA clears without RA
            encounter.state = TCASState.RESOLVED
            encounter.final_state = TCASState.RESOLVED
            self.total_resolved += 1
            transition = "ta_cleared"

        return TCASEncounterEvent(
            timestamp=now,
            encounter_id=encounter.encounter_id,
            transition=transition,
            from_state=TCASState.TA_ACTIVE,
            to_state=encounter.state,
            probability_used=TCASConstants.P_RA_GIVEN_TA.value,
        )

    def _process_pilot_response(
        self,
        encounter: TCASEncounter,
    ) -> TCASEncounterEvent:
        """
        Process RA_ACTIVE -> MANEUVERING/NMAC transition.

        PRISM: [respond] state=3 ->
            P_COMPLY:(state'=4) & (complied'=true) +
            P_OPPOSITE:(state'=4) & (opposite'=true) +
            P_IGNORE:(state'=5|6)  // simplified
        """
        now = datetime.now(timezone.utc)

        # Sample pilot response
        complied = self.sampler.sample_bernoulli(
            TCASConstants.P_COMPLY.value
        )

        if complied:
            encounter.pilot_response = PilotResponse.COMPLY
            encounter.state = TCASState.MANEUVERING
            self.total_compliant += 1
            transition = "pilot_comply"

            # Sample response time (mean ~5 seconds)
            encounter.response_time_seconds = self.sampler.sample_exponential(0.2)
        else:
            # Non-compliance - sample opposite vs ignore
            opposite = self.sampler.sample_bernoulli(0.3)  # P_OPPOSITE given non-comply
            if opposite:
                encounter.pilot_response = PilotResponse.OPPOSITE
                encounter.state = TCASState.MANEUVERING
                transition = "pilot_opposite"
            else:
                encounter.pilot_response = PilotResponse.IGNORE
                # Ignored RA - higher NMAC risk
                nmac = self.sampler.sample_bernoulli(0.1, success_is_bad=True)
                if nmac:
                    encounter.state = TCASState.NMAC
                    encounter.final_state = TCASState.NMAC
                    self.total_nmacs += 1
                    transition = "ignore_nmac"
                    if self.on_nmac:
                        self.on_nmac(encounter)
                else:
                    encounter.state = TCASState.RESOLVED
                    encounter.final_state = TCASState.RESOLVED
                    self.total_resolved += 1
                    transition = "ignore_safe"

        return TCASEncounterEvent(
            timestamp=now,
            encounter_id=encounter.encounter_id,
            transition=transition,
            from_state=TCASState.RA_ACTIVE,
            to_state=encounter.state,
            probability_used=TCASConstants.P_COMPLY.value,
        )

    def _process_resolution(
        self,
        encounter: TCASEncounter,
    ) -> TCASEncounterEvent:
        """
        Process MANEUVERING -> RESOLVED/NMAC transition.

        PRISM: Depends on compliance and opposite maneuver:
            complied -> P_RESOLVE:(state'=5) + (1-P_RESOLVE):(state'=6)
            opposite -> P_RESOLVE_OPPOSITE:(state'=5|6)
        """
        now = datetime.now(timezone.utc)

        if encounter.pilot_response == PilotResponse.COMPLY:
            # High resolution probability when compliant
            resolved = self.sampler.sample_bernoulli(
                TCASConstants.P_RESOLVE.value
            )
            prob_used = TCASConstants.P_RESOLVE.value
        else:
            # Opposite maneuver - lower success rate
            resolved = self.sampler.sample_bernoulli(0.90)
            prob_used = 0.90

        if resolved:
            encounter.state = TCASState.RESOLVED
            encounter.final_state = TCASState.RESOLVED
            encounter.resolution_time = now
            encounter.resolution_success = True
            self.total_resolved += 1
            transition = "resolved"
            if self.on_resolution:
                self.on_resolution(encounter)
        else:
            encounter.state = TCASState.NMAC
            encounter.final_state = TCASState.NMAC
            encounter.resolution_success = False
            self.total_nmacs += 1
            transition = "nmac"
            if self.on_nmac:
                self.on_nmac(encounter)

        return TCASEncounterEvent(
            timestamp=now,
            encounter_id=encounter.encounter_id,
            transition=transition,
            from_state=TCASState.MANEUVERING,
            to_state=encounter.state,
            probability_used=prob_used,
        )

    def _record_event(self, event: TCASEncounterEvent) -> None:
        """Record event to history."""
        self.history.append(event)
        if len(self.history) > self.max_history:
            self.history.pop(0)

        logger.debug(
            f"TCAS {event.encounter_id}: {event.transition} "
            f"({event.from_state.name} -> {event.to_state.name})"
        )

    def get_statistics(self) -> dict:
        """Get performance statistics matching PRISM properties."""
        if self.total_encounters == 0:
            return {}

        # PRISM: P=? [ F "nmac" ]
        p_nmac = self.total_nmacs / self.total_encounters

        # PRISM: P=? [ F "resolved" ]
        p_resolved = self.total_resolved / self.total_encounters

        # Detection rate
        detection_rate = (
            self.total_detections / self.total_encounters
            if self.total_encounters > 0
            else 0
        )

        # Compliance rate among RAs
        compliance_rate = (
            self.total_compliant / self.total_ras
            if self.total_ras > 0
            else 0
        )

        return {
            "total_encounters": self.total_encounters,
            "total_detections": self.total_detections,
            "total_tas": self.total_tas,
            "total_ras": self.total_ras,
            "total_resolved": self.total_resolved,
            "total_nmacs": self.total_nmacs,
            "p_nmac": p_nmac,
            "p_resolved": p_resolved,
            "detection_rate": detection_rate,
            "compliance_rate": compliance_rate,
            "faa_target_met": p_nmac < 1e-9,
        }


def simulate_encounters(
    num_encounters: int,
    genuine_threat_rate: float = 0.98,
    seed: Optional[int] = None,
) -> tuple[TCASPerformanceModel, dict]:
    """
    Convenience function to simulate multiple TCAS encounters.

    Args:
        num_encounters: Number of encounters to simulate
        genuine_threat_rate: Fraction of genuine vs false alarms
        seed: Random seed for reproducibility

    Returns:
        (model, statistics) tuple
    """
    sampler = ProbabilisticSampler(seed=seed)
    model = TCASPerformanceModel(sampler=sampler)

    for i in range(num_encounters):
        is_genuine = sampler.sample_bernoulli(genuine_threat_rate)
        encounter = model.create_encounter(f"ENC{i:06d}", is_genuine_threat=is_genuine)
        model.run_encounter_to_completion(encounter)

    return model, model.get_statistics()
