"""
Approach and landing handling for pilot agent.

Handles approach stability assessment and go-around decisions
with probabilistic error modeling.

Implements TLA+ StabilizedApproach properties:
- MeetsStabilizationCriteria: gear, flaps, speed, glidepath, localizer, sink rate
- MustGoAround: mandatory triggers for unsafe conditions
- CrosswindLimitsRespected: wind limits enforced

Correspondence: specs/tla/StabilizedApproach.tla

AC 120-71A Compliance:
- Stabilized approach gates enforced at 1000ft IMC / 500ft VMC
- Mandatory go-around for unstable approaches below gate
- All stabilization criteria tracked and logged
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum, auto
from typing import Callable, Optional, TYPE_CHECKING

from atcsim.core.probabilistic import ProbabilisticSampler
from atcsim.agents.human_factors import (
    ExperienceLevel,
    FatigueLevel,
    WorkloadState,
    PilotErrorRates,
    get_adjusted_error_rate,
)

if TYPE_CHECKING:
    from atcsim.agents.pilot.clearance import PilotAction


logger = logging.getLogger(__name__)


# =============================================================================
# AC 120-71A STABILIZED APPROACH GATE ENFORCEMENT
# =============================================================================


class GateComplianceStatus(Enum):
    """Compliance status for stabilized approach gate per AC 120-71A."""

    COMPLIANT = auto()  # Met all criteria at gate
    NON_COMPLIANT_CONTINUED = auto()  # Failed but continued (violation)
    GO_AROUND_INITIATED = auto()  # Unstable, executed go-around (proper response)
    ABOVE_GATE = auto()  # Aircraft still above gate altitude
    EXEMPTED = auto()  # Valid exemption (e.g., visual approach)


@dataclass
class StabilizationCriterion:
    """Individual stabilization criterion per AC 120-71A."""

    name: str
    met: bool
    actual_value: float
    limit_value: float
    unit: str
    notes: str = ""

    def __str__(self) -> str:
        status = "OK" if self.met else "FAIL"
        return f"{self.name}: {self.actual_value:.1f}{self.unit} ({status})"


@dataclass
class GateCrossingEvent:
    """
    Records when aircraft crosses a stabilization gate per AC 120-71A.

    AC 120-71A requires:
    - 1000ft AGL gate for IMC approaches
    - 500ft AGL gate for VMC approaches
    - All stabilization criteria met at gate crossing
    """

    callsign: str
    gate_altitude_ft: float  # 1000 or 500 typically
    actual_altitude_ft: float  # AGL at assessment
    timestamp: datetime
    is_imc: bool
    runway: str

    # Gate assessment results
    criteria_met: list[StabilizationCriterion] = field(default_factory=list)
    all_criteria_passed: bool = False
    compliance_status: GateComplianceStatus = GateComplianceStatus.ABOVE_GATE

    # Critical values at gate crossing
    airspeed_deviation_kts: float = 0.0
    vertical_speed_fpm: float = 0.0
    glideslope_deviation_dots: float = 0.0
    localizer_deviation_dots: float = 0.0

    # Configuration state
    gear_down: bool = False
    flaps_landing: bool = False
    speedbrake_stowed: bool = True
    thrust_stabilized: bool = True

    def get_failed_criteria(self) -> list[str]:
        """Get list of criteria that were not met at gate."""
        return [c.name for c in self.criteria_met if not c.met]

    def get_summary(self) -> str:
        """Get summary string for gate crossing event."""
        status = "STABLE" if self.all_criteria_passed else "UNSTABLE"
        failed = self.get_failed_criteria()
        if failed:
            return f"{self.callsign} {status} at {self.gate_altitude_ft:.0f}ft: {', '.join(failed)}"
        return f"{self.callsign} {status} at {self.gate_altitude_ft:.0f}ft gate"


@dataclass
class StabilizedApproachEnforcer:
    """
    Enforces stabilized approach gates per AC 120-71A.

    AC 120-71A Advisory Circular specifies:
    - Flight crew procedures for approach and landing
    - Stabilized approach criteria
    - Gate altitudes (1000ft IMC / 500ft VMC)
    - Required go-around for non-compliance

    This class tracks gate crossings and enforces compliance.
    """

    # Gate configurations per AC 120-71A
    IMC_GATE_FT: float = 1000.0
    VMC_GATE_FT: float = 500.0

    # Speed limits (Vref relative)
    MAX_SPEED_FAST_KTS: float = 10.0  # Vref + 10 max
    MAX_SPEED_SLOW_KTS: float = 5.0  # Vref - 5 max

    # Vertical speed limits
    MAX_SINK_RATE_FPM: float = 1000.0  # 1000 fpm max for stable

    # Navigation limits
    MAX_GLIDESLOPE_DOTS: float = 1.0  # 1 dot max deviation
    MAX_LOCALIZER_DOTS: float = 1.0  # 1 dot max deviation

    # Statistics tracking
    gate_crossings: list[GateCrossingEvent] = field(default_factory=list)
    compliant_crossings: int = 0
    non_compliant_continued: int = 0
    go_arounds_initiated: int = 0

    def assess_at_gate(
        self,
        callsign: str,
        runway: str,
        altitude_agl_ft: float,
        is_imc: bool,
        airspeed_deviation_kts: float,
        vertical_speed_fpm: float,
        glideslope_deviation_dots: float,
        localizer_deviation_dots: float,
        gear_down: bool,
        flaps_landing: bool,
        speedbrake_stowed: bool = True,
        thrust_stabilized: bool = True,
        vref: float = 135.0,
    ) -> GateCrossingEvent:
        """
        Assess stabilization criteria at gate crossing per AC 120-71A.

        Args:
            callsign: Aircraft callsign
            runway: Runway identifier
            altitude_agl_ft: Current altitude AGL in feet
            is_imc: Whether conditions are IMC
            airspeed_deviation_kts: Speed deviation from target (+ = fast)
            vertical_speed_fpm: Vertical speed (negative = descending)
            glideslope_deviation_dots: GS deviation (+ = above)
            localizer_deviation_dots: LOC deviation (+ = right)
            gear_down: Landing gear extended
            flaps_landing: Flaps in landing configuration
            speedbrake_stowed: Speed brakes retracted
            thrust_stabilized: Thrust stable for approach

        Returns:
            GateCrossingEvent with complete assessment
        """
        gate_altitude = self.IMC_GATE_FT if is_imc else self.VMC_GATE_FT

        # Build criteria list
        criteria = []

        # Speed criterion - per AC 120-71A, Vref +10/-5 typically
        speed_met = -self.MAX_SPEED_SLOW_KTS <= airspeed_deviation_kts <= self.MAX_SPEED_FAST_KTS
        criteria.append(StabilizationCriterion(
            name="Speed",
            met=speed_met,
            actual_value=airspeed_deviation_kts,
            limit_value=self.MAX_SPEED_FAST_KTS,
            unit=" kts deviation",
            notes=f"Vref +{self.MAX_SPEED_FAST_KTS:.0f}/-{self.MAX_SPEED_SLOW_KTS:.0f}" if not speed_met else "",
        ))

        # Sink rate criterion
        sink_rate = abs(vertical_speed_fpm)
        sink_met = sink_rate <= self.MAX_SINK_RATE_FPM
        criteria.append(StabilizationCriterion(
            name="Sink Rate",
            met=sink_met,
            actual_value=sink_rate,
            limit_value=self.MAX_SINK_RATE_FPM,
            unit=" fpm",
            notes=f"Max {self.MAX_SINK_RATE_FPM:.0f} fpm" if not sink_met else "",
        ))

        # Glideslope criterion
        gs_deviation = abs(glideslope_deviation_dots)
        gs_met = gs_deviation <= self.MAX_GLIDESLOPE_DOTS
        criteria.append(StabilizationCriterion(
            name="Glideslope",
            met=gs_met,
            actual_value=gs_deviation,
            limit_value=self.MAX_GLIDESLOPE_DOTS,
            unit=" dots",
        ))

        # Localizer criterion
        loc_deviation = abs(localizer_deviation_dots)
        loc_met = loc_deviation <= self.MAX_LOCALIZER_DOTS
        criteria.append(StabilizationCriterion(
            name="Localizer",
            met=loc_met,
            actual_value=loc_deviation,
            limit_value=self.MAX_LOCALIZER_DOTS,
            unit=" dots",
        ))

        # Gear criterion
        criteria.append(StabilizationCriterion(
            name="Landing Gear",
            met=gear_down,
            actual_value=1.0 if gear_down else 0.0,
            limit_value=1.0,
            unit="",
            notes="DOWN required" if not gear_down else "",
        ))

        # Flaps criterion
        criteria.append(StabilizationCriterion(
            name="Flaps",
            met=flaps_landing,
            actual_value=1.0 if flaps_landing else 0.0,
            limit_value=1.0,
            unit="",
            notes="LANDING required" if not flaps_landing else "",
        ))

        # Speedbrake criterion
        criteria.append(StabilizationCriterion(
            name="Speedbrake",
            met=speedbrake_stowed,
            actual_value=1.0 if speedbrake_stowed else 0.0,
            limit_value=1.0,
            unit="",
            notes="STOWED required" if not speedbrake_stowed else "",
        ))

        # Thrust criterion
        criteria.append(StabilizationCriterion(
            name="Thrust",
            met=thrust_stabilized,
            actual_value=1.0 if thrust_stabilized else 0.0,
            limit_value=1.0,
            unit="",
            notes="STABILIZED required" if not thrust_stabilized else "",
        ))

        # Check all criteria
        all_passed = all(c.met for c in criteria)

        # Determine compliance status
        if altitude_agl_ft > gate_altitude:
            status = GateComplianceStatus.ABOVE_GATE
        elif all_passed:
            status = GateComplianceStatus.COMPLIANT
            self.compliant_crossings += 1
        else:
            # Initially mark as non-compliant - caller decides if go-around occurs
            status = GateComplianceStatus.NON_COMPLIANT_CONTINUED

        event = GateCrossingEvent(
            callsign=callsign,
            gate_altitude_ft=gate_altitude,
            actual_altitude_ft=altitude_agl_ft,
            timestamp=datetime.now(),
            is_imc=is_imc,
            runway=runway,
            criteria_met=criteria,
            all_criteria_passed=all_passed,
            compliance_status=status,
            airspeed_deviation_kts=airspeed_deviation_kts,
            vertical_speed_fpm=vertical_speed_fpm,
            glideslope_deviation_dots=glideslope_deviation_dots,
            localizer_deviation_dots=localizer_deviation_dots,
            gear_down=gear_down,
            flaps_landing=flaps_landing,
            speedbrake_stowed=speedbrake_stowed,
            thrust_stabilized=thrust_stabilized,
        )

        self.gate_crossings.append(event)

        # Log the gate crossing
        if all_passed:
            logger.info(f"AC 120-71A: {callsign} STABILIZED at {gate_altitude:.0f}ft gate on {runway}")
        else:
            failed = event.get_failed_criteria()
            logger.warning(
                f"AC 120-71A: {callsign} UNSTABLE at {gate_altitude:.0f}ft gate on {runway}: "
                f"{', '.join(failed)}"
            )

        return event

    def record_go_around(self, callsign: str) -> None:
        """Record that aircraft initiated go-around (proper response to unstable)."""
        # Find most recent gate crossing for this callsign
        for event in reversed(self.gate_crossings):
            if event.callsign == callsign:
                if event.compliance_status == GateComplianceStatus.NON_COMPLIANT_CONTINUED:
                    event.compliance_status = GateComplianceStatus.GO_AROUND_INITIATED
                    self.go_arounds_initiated += 1
                    # Only decrement if counter is positive
                    if self.non_compliant_continued > 0:
                        self.non_compliant_continued -= 1
                    logger.info(
                        f"AC 120-71A: {callsign} initiated go-around (proper response)"
                    )
                break

    def record_continued_unstable(self, callsign: str) -> None:
        """Record that aircraft continued unstable approach (violation)."""
        for event in reversed(self.gate_crossings):
            if event.callsign == callsign:
                if event.compliance_status == GateComplianceStatus.NON_COMPLIANT_CONTINUED:
                    self.non_compliant_continued += 1
                    logger.error(
                        f"AC 120-71A VIOLATION: {callsign} continued unstable below gate"
                    )
                break

    def get_statistics(self) -> dict:
        """Get enforcement statistics."""
        total = self.compliant_crossings + self.non_compliant_continued + self.go_arounds_initiated
        compliance_rate = (self.compliant_crossings / total * 100) if total > 0 else 100.0

        return {
            "total_gate_crossings": total,
            "compliant": self.compliant_crossings,
            "non_compliant_continued": self.non_compliant_continued,
            "go_arounds_initiated": self.go_arounds_initiated,
            "compliance_rate_percent": compliance_rate,
            "recent_events": [e.get_summary() for e in self.gate_crossings[-5:]],
        }

    def get_violations(self) -> list[GateCrossingEvent]:
        """Get all gate crossing events that were violations."""
        return [
            e for e in self.gate_crossings
            if e.compliance_status == GateComplianceStatus.NON_COMPLIANT_CONTINUED
        ]


# Stabilization criteria constants (from TLA+ spec)
DEFAULT_VREF = 135.0  # Typical Vref for narrowbody
MAX_SPEED_DEVIATION = 10.0  # Vref +/- 10 knots for stable
MAX_FINAL_SPEED_OVER = 25.0  # Vref + 25 = mandatory go-around
MAX_DESCENT_RATE_STABLE = 1000.0  # fpm - stable limit
MAX_DESCENT_RATE_MANDATORY = 1500.0  # fpm - mandatory go-around
MAX_GLIDESLOPE_DEVIATION = 1.0  # dots
MAX_LOCALIZER_DEVIATION = 1.0  # dots
MAX_CROSSWIND_IMC = 20.0  # knots
MAX_CROSSWIND_VMC = 25.0  # knots
MAX_GUST_FACTOR = 15.0  # knots above steady wind


@dataclass
class ApproachConfig:
    """
    Configuration for stabilized approach criteria.

    These values can be customized per aircraft type or airline SOP.
    """

    # Speed limits
    vref: float = DEFAULT_VREF  # Reference landing speed
    max_speed_deviation: float = MAX_SPEED_DEVIATION  # +/- for stable
    max_final_speed_over: float = MAX_FINAL_SPEED_OVER  # Mandatory go-around

    # Sink rate limits (fpm, positive values)
    max_descent_rate_stable: float = MAX_DESCENT_RATE_STABLE
    max_descent_rate_mandatory: float = MAX_DESCENT_RATE_MANDATORY

    # Glidepath/localizer
    max_glideslope_deviation: float = MAX_GLIDESLOPE_DEVIATION  # dots
    max_localizer_deviation: float = MAX_LOCALIZER_DEVIATION  # dots

    # Wind limits
    max_crosswind_imc: float = MAX_CROSSWIND_IMC  # knots
    max_crosswind_vmc: float = MAX_CROSSWIND_VMC  # knots
    max_gust_factor: float = MAX_GUST_FACTOR  # knots

    # Stabilization gates (feet AGL)
    stabilization_gate_imc: float = 1000.0
    stabilization_gate_vmc: float = 500.0

    def get_stabilization_gate(self, is_imc: bool) -> float:
        """Get stabilization gate altitude for weather conditions."""
        return self.stabilization_gate_imc if is_imc else self.stabilization_gate_vmc

    def get_max_crosswind(self, is_imc: bool) -> float:
        """Get maximum crosswind for weather conditions."""
        return self.max_crosswind_imc if is_imc else self.max_crosswind_vmc


@dataclass
class ApproachState:
    """
    Current state of aircraft on approach.

    Captures all parameters needed for stabilization assessment
    per TLA+ MeetsStabilizationCriteria.
    """

    # Configuration state
    gear_down: bool = False
    flaps_set: bool = False  # Flaps in landing configuration

    # Navigation state
    on_glidepath: bool = True  # Within glideslope tolerance
    on_localizer: bool = True  # Within localizer tolerance

    # Performance state
    airspeed: float = 140.0  # Current indicated airspeed (knots)
    vertical_speed: float = -700.0  # fpm (negative = descending)
    altitude_agl: float = 2000.0  # Altitude above ground level

    # Deviations
    glideslope_deviation: float = 0.0  # Dots (+/- 1.0 range)
    localizer_deviation: float = 0.0  # Dots (+/- 1.0 range)

    # Visual conditions
    runway_in_sight: bool = True
    is_imc: bool = False  # IMC vs VMC

    # Wind conditions
    crosswind: float = 5.0  # knots (absolute value)
    gust_factor: float = 0.0  # knots above steady wind


class ApproachHandler:
    """
    Handles approach stability assessment and go-around decisions.

    Models the probability of continuing an unstable approach,
    which should be zero per SOP but realistically is non-zero.

    Implements TLA+ StabilizedApproach criteria:
    - MeetsStabilizationCriteria: all parameters within limits
    - MustGoAround: mandatory triggers that override pilot discretion
    """

    def __init__(
        self,
        callsign: str,
        sampler: ProbabilisticSampler,
        experience: ExperienceLevel = ExperienceLevel.STANDARD,
        fatigue: FatigueLevel = FatigueLevel.NORMAL,
        workload: WorkloadState = WorkloadState.OPTIMAL,
        on_error: Optional[Callable[["PilotAction"], None]] = None,
        config: Optional[ApproachConfig] = None,
    ):
        """
        Initialize the approach handler.

        Args:
            callsign: Aircraft callsign
            sampler: Probabilistic sampler for decisions
            experience: Pilot experience level
            fatigue: Current fatigue level
            workload: Current workload state
            on_error: Callback when pilot error occurs
            config: Approach configuration (defaults to standard values)
        """
        self.callsign = callsign
        self.sampler = sampler
        self.experience = experience
        self.fatigue = fatigue
        self.workload = workload
        self.on_error = on_error
        self.config = config or ApproachConfig()

        # Statistics
        self.total_errors = 0

    def check_mandatory_go_around(
        self,
        state: ApproachState,
    ) -> tuple[bool, Optional[str]]:
        """
        Check for mandatory go-around conditions per TLA+ MustGoAround.

        These conditions override pilot discretion - a go-around is mandatory.

        Args:
            state: Current approach state

        Returns:
            (must_go_around, reason_if_mandatory)
        """
        reasons = []

        # TLA+: Excessive sink rate (> 1500 fpm)
        descent_rate = abs(state.vertical_speed)
        if descent_rate > self.config.max_descent_rate_mandatory:
            reasons.append(f"sink rate {descent_rate:.0f} fpm")

        # TLA+: Speed exceedance (Vref + 25)
        speed_over = state.airspeed - self.config.vref
        if speed_over > self.config.max_final_speed_over:
            reasons.append(f"speed +{speed_over:.0f} kts")

        # TLA+: Crosswind exceeds limits
        max_crosswind = self.config.get_max_crosswind(state.is_imc)
        if state.crosswind > max_crosswind:
            reasons.append(f"crosswind {state.crosswind:.0f} kts")

        # TLA+: Gust exceeds limits
        if state.gust_factor > self.config.max_gust_factor:
            reasons.append(f"gusts +{state.gust_factor:.0f} kts")

        # TLA+: At DA without runway in sight (IMC only)
        stabilization_gate = self.config.get_stabilization_gate(state.is_imc)
        if (state.is_imc and
            state.altitude_agl <= stabilization_gate and
            not state.runway_in_sight):
            reasons.append("no runway visual at DA")

        if reasons:
            return True, ", ".join(reasons)
        return False, None

    def meets_stabilization_criteria(
        self,
        state: ApproachState,
    ) -> tuple[bool, list[str]]:
        """
        Check if approach meets stabilization criteria per TLA+ MeetsStabilizationCriteria.

        Args:
            state: Current approach state

        Returns:
            (is_stabilized, list_of_deviations)
        """
        deviations = []

        # TLA+: gearDown[ac]
        if not state.gear_down:
            deviations.append("gear up")

        # TLA+: flapsSet[ac]
        if not state.flaps_set:
            deviations.append("flaps not set")

        # TLA+: airspeed within Vref +/- deviation
        speed_deviation = state.airspeed - self.config.vref
        if abs(speed_deviation) > self.config.max_speed_deviation:
            direction = "fast" if speed_deviation > 0 else "slow"
            deviations.append(f"speed {direction} ({abs(speed_deviation):.0f} kts)")

        # TLA+: verticalSpeed >= MaxDescentRate
        descent_rate = abs(state.vertical_speed)
        if descent_rate > self.config.max_descent_rate_stable:
            deviations.append(f"sink rate ({descent_rate:.0f} fpm)")

        # TLA+: onGlidepath[ac]
        if abs(state.glideslope_deviation) > self.config.max_glideslope_deviation:
            direction = "high" if state.glideslope_deviation > 0 else "low"
            deviations.append(f"glideslope {direction}")

        # TLA+: onLocalizer[ac]
        if abs(state.localizer_deviation) > self.config.max_localizer_deviation:
            direction = "right" if state.localizer_deviation > 0 else "left"
            deviations.append(f"localizer {direction}")

        return len(deviations) == 0, deviations

    def assess_stability_full(
        self,
        state: ApproachState,
    ) -> tuple[bool, Optional[str], bool]:
        """
        Full stability assessment using TLA+ criteria.

        Args:
            state: Current approach state

        Returns:
            (is_stable, reason_if_unstable, is_mandatory_go_around)
        """
        from atcsim.agents.pilot.clearance import PilotAction

        # First check mandatory go-around conditions
        must_go_around, mandatory_reason = self.check_mandatory_go_around(state)
        if must_go_around:
            logger.info(
                f"{self.callsign}: MANDATORY go-around ({mandatory_reason})"
            )
            return False, mandatory_reason, True

        # Then check stabilization criteria
        is_stabilized, deviations = self.meets_stabilization_criteria(state)

        if is_stabilized:
            return True, None, False

        # Unstable - check if at or below stabilization gate
        stabilization_gate = self.config.get_stabilization_gate(state.is_imc)

        if state.altitude_agl <= stabilization_gate:
            # At or below gate and unstable - should go around
            # But model pilot error (continuing unstable)
            continue_prob = get_adjusted_error_rate(
                PilotErrorRates.UNSTABLE_CONTINUE.value,
                self.experience, self.fatigue, self.workload
            )

            if self.sampler.sample_bernoulli(continue_prob):
                # Error: continuing unstable below gate
                self.total_errors += 1
                reason_str = ", ".join(deviations)
                logger.warning(
                    f"{self.callsign}: Continuing unstable approach below gate "
                    f"({reason_str})"
                )
                if self.on_error:
                    action = PilotAction(
                        action_type="unstable_continue",
                        was_error=True,
                        error_type="unstable_approach",
                    )
                    self.on_error(action)
                return False, None, False  # Continuing anyway (error)

        reason_str = ", ".join(deviations)
        return False, reason_str, False

    def assess_stability(
        self,
        altitude_agl: float,
        airspeed_deviation: float,
        glideslope_deviation: float,
        localizer_deviation: float,
        configured: bool,
    ) -> tuple[bool, Optional[str]]:
        """
        Assess approach stability and decide go-around.

        Legacy method for backward compatibility. For full TLA+ compliance,
        use assess_stability_full() with ApproachState.

        Args:
            altitude_agl: Altitude above ground level
            airspeed_deviation: Speed deviation from target (knots)
            glideslope_deviation: Glideslope deviation (dots)
            localizer_deviation: Localizer deviation (dots)
            configured: Whether aircraft is properly configured

        Returns:
            (is_stable, reason_if_unstable)
        """
        from atcsim.agents.pilot.clearance import PilotAction

        # Check stability criteria at 1000 ft AGL (or 500 ft for visual)
        stability_gate = 1000 if altitude_agl > 500 else 500

        unstable_reasons = []

        if abs(airspeed_deviation) > self.config.max_speed_deviation:
            unstable_reasons.append("speed")
        if abs(glideslope_deviation) > self.config.max_glideslope_deviation:
            unstable_reasons.append("glideslope")
        if abs(localizer_deviation) > self.config.max_localizer_deviation:
            unstable_reasons.append("localizer")
        if not configured:
            unstable_reasons.append("configuration")

        if not unstable_reasons:
            return True, None

        # Unstable - decide whether to continue or go around
        # Probability of continuing unstable approach (should be 0 per SOP!)
        continue_prob = get_adjusted_error_rate(
            PilotErrorRates.UNSTABLE_CONTINUE.value,
            self.experience, self.fatigue, self.workload
        )

        if self.sampler.sample_bernoulli(continue_prob):
            # Error: continuing unstable
            self.total_errors += 1
            logger.warning(
                f"{self.callsign}: Continuing unstable approach "
                f"({', '.join(unstable_reasons)})"
            )
            if self.on_error:
                action = PilotAction(
                    action_type="unstable_continue",
                    was_error=True,
                    error_type="unstable_approach",
                )
                self.on_error(action)
            return False, None  # Continuing anyway
        else:
            return False, ", ".join(unstable_reasons)

    @staticmethod
    def calculate_vref(aircraft_type: str, weight_kg: float) -> float:
        """
        Calculate Vref based on aircraft type and weight.

        Simplified model - real calculation would use performance tables.

        Args:
            aircraft_type: ICAO aircraft type code
            weight_kg: Current landing weight in kg

        Returns:
            Vref in knots
        """
        # Simplified Vref calculation based on aircraft category
        # Real Vref depends on weight, flap setting, and other factors
        base_vref = {
            # Regional jets
            "E170": 120, "E175": 122, "E190": 128, "E195": 130,
            "CRJ7": 125, "CRJ9": 128, "CRJ1": 130,
            # Narrowbody
            "A319": 125, "A320": 130, "A321": 135, "A20N": 130, "A21N": 135,
            "B737": 132, "B738": 134, "B739": 138, "B38M": 135, "B39M": 140,
            "B752": 135, "B753": 140,
            # Widebody
            "A332": 140, "A333": 142, "A359": 140, "A35K": 142,
            "B763": 138, "B764": 140, "B772": 145, "B77W": 150, "B77L": 148,
            "B788": 140, "B789": 142, "B78X": 145,
            "B744": 155, "B748": 155,
            # Super-heavy
            "A380": 145, "A388": 145,
        }

        # Get base Vref or default
        vref_base = base_vref.get(aircraft_type, DEFAULT_VREF)

        # Weight correction (simplified: +1 kt per 2000 kg above base weight)
        # Assume base weight is typical landing weight for the type
        base_weights = {
            "A320": 60000, "A321": 70000, "B738": 58000, "B788": 130000,
            "B77W": 190000, "A380": 390000,
        }
        base_weight = base_weights.get(aircraft_type, 65000)
        weight_correction = max(0, (weight_kg - base_weight) / 2000)

        return vref_base + weight_correction


# =============================================================================
# PILOT PROCEDURE ENFORCEMENT (V-Speeds, Gear, Flaps)
# =============================================================================


class VSpeedType(Enum):
    """Aircraft V-speeds for procedure enforcement."""

    V1 = auto()  # Takeoff decision speed
    VR = auto()  # Rotation speed
    V2 = auto()  # Takeoff safety speed
    VREF = auto()  # Landing reference speed
    VAPP = auto()  # Approach speed (Vref + wind correction)
    VFE = auto()  # Maximum flap extended speed
    VLO = auto()  # Maximum gear operating speed
    VLE = auto()  # Maximum gear extended speed
    VS0 = auto()  # Stall speed in landing config
    VS1 = auto()  # Stall speed in clean config
    VMO = auto()  # Maximum operating speed
    VMCA = auto()  # Minimum control speed in air


class FlapSetting(Enum):
    """Standard flap settings."""

    RETRACTED = 0
    FLAPS_1 = 1
    FLAPS_5 = 5
    FLAPS_10 = 10
    FLAPS_15 = 15
    FLAPS_20 = 20
    FLAPS_25 = 25
    FLAPS_30 = 30
    FLAPS_40 = 40


class GearPosition(Enum):
    """Landing gear positions."""

    UP = auto()
    IN_TRANSIT = auto()
    DOWN = auto()


class ProcedureViolationType(Enum):
    """Types of pilot procedure violations."""

    OVERSPEED = auto()  # Exceeded VMO/MMO
    FLAP_OVERSPEED = auto()  # Exceeded VFE for flap setting
    GEAR_OVERSPEED = auto()  # Exceeded VLO/VLE
    UNSTABILIZED = auto()  # Failed to meet stabilization criteria
    GEAR_NOT_DOWN = auto()  # Gear not down at required altitude
    FLAPS_NOT_SET = auto()  # Flaps not in landing config
    BELOW_VREF = auto()  # Speed below Vref
    V1_EXCEEDED = auto()  # Continued takeoff after V1 call


@dataclass
class VSpeedProfile:
    """V-speed profile for an aircraft type."""

    aircraft_type: str
    weight_kg: float

    # Takeoff speeds (calculated based on weight)
    v1: float = 130.0
    vr: float = 135.0
    v2: float = 140.0

    # Approach speeds
    vref: float = 130.0
    vapp: float = 135.0  # Vref + wind correction

    # Structural limits
    vfe: dict[int, float] = field(default_factory=dict)  # Flap -> speed
    vlo: float = 250.0  # Gear operating speed
    vle: float = 280.0  # Gear extended speed

    # Clean/dirty stall speeds
    vs0: float = 105.0  # Landing config
    vs1: float = 120.0  # Clean config

    # Operating limits
    vmo: float = 340.0  # Max operating speed (IAS)
    mmo: float = 0.82  # Max Mach number

    def calculate_vapp(
        self,
        headwind: float = 0.0,
        gust: float = 0.0,
    ) -> float:
        """
        Calculate approach speed per standard additive corrections.

        Standard: Vref + 1/2 headwind + full gust (max +20)

        Args:
            headwind: Headwind component in knots
            gust: Gust factor in knots

        Returns:
            Calculated Vapp
        """
        additive = (headwind / 2) + gust
        additive = min(20, additive)  # Cap at 20 knots
        return self.vref + additive


@dataclass
class ProcedureViolation:
    """Record of a pilot procedure violation."""

    callsign: str
    violation_type: ProcedureViolationType
    timestamp: datetime

    # Details
    current_value: float = 0.0
    limit_value: float = 0.0
    altitude_ft: float = 0.0
    phase: str = ""  # TAKEOFF, CLIMB, CRUISE, DESCENT, APPROACH, LANDING

    # Severity
    safety_critical: bool = False
    notes: str = ""


@dataclass
class PilotProcedureEnforcer:
    """
    Enforces pilot procedures for V-speeds, gear, and flaps.

    Validates that pilots follow proper procedures for:
    - Takeoff V-speeds (V1, VR, V2)
    - Approach speeds (Vref, Vapp)
    - Flap extension limits (VFE)
    - Gear extension limits (VLO, VLE)
    - Configuration requirements at altitude gates

    This is part of the flight crew standard operating procedures (SOPs)
    required for safe operations.
    """

    callsign: str = ""
    aircraft_type: str = ""

    # V-speed profile
    v_speeds: Optional[VSpeedProfile] = None

    # Current state
    current_flaps: FlapSetting = FlapSetting.RETRACTED
    current_gear: GearPosition = GearPosition.UP
    current_speed_kts: float = 250.0
    current_mach: float = 0.0
    current_altitude_ft: float = 10000.0

    # Violation tracking
    violations: list[ProcedureViolation] = field(default_factory=list)
    warnings_issued: int = 0
    violations_count: int = 0

    # Configuration gates
    GEAR_EXTENSION_GATE_FT: float = 2500.0  # Gear must be down by this altitude
    FLAPS_LANDING_GATE_FT: float = 1500.0  # Landing flaps by this altitude

    def initialize_v_speeds(
        self,
        aircraft_type: str,
        weight_kg: float,
    ) -> VSpeedProfile:
        """
        Initialize V-speed profile for aircraft type and weight.

        Args:
            aircraft_type: Aircraft type code
            weight_kg: Current weight in kg

        Returns:
            VSpeedProfile for the aircraft
        """
        # Calculate Vref using ApproachHandler's static method
        vref = ApproachHandler.calculate_vref(aircraft_type, weight_kg)

        # VFE limits by flap setting (simplified)
        vfe_limits = {
            1: 230, 5: 220, 10: 210, 15: 200,
            20: 185, 25: 180, 30: 170, 40: 160,
        }

        profile = VSpeedProfile(
            aircraft_type=aircraft_type,
            weight_kg=weight_kg,
            vref=vref,
            vapp=vref + 5,  # Default +5 for approach
            vfe=vfe_limits,
        )

        self.v_speeds = profile
        self.aircraft_type = aircraft_type
        return profile

    def check_speed_limits(
        self,
        current_speed_kts: float,
        current_mach: float,
        current_flaps: FlapSetting,
        phase: str = "",
    ) -> list[ProcedureViolation]:
        """
        Check current speed against limits.

        Args:
            current_speed_kts: Current indicated airspeed in knots
            current_mach: Current Mach number
            current_flaps: Current flap setting
            phase: Current flight phase

        Returns:
            List of violations (empty if none)
        """
        violations = []
        now = datetime.now()

        if not self.v_speeds:
            return violations

        # Check VMO/MMO
        if current_speed_kts > self.v_speeds.vmo:
            violation = ProcedureViolation(
                callsign=self.callsign,
                violation_type=ProcedureViolationType.OVERSPEED,
                timestamp=now,
                current_value=current_speed_kts,
                limit_value=self.v_speeds.vmo,
                altitude_ft=self.current_altitude_ft,
                phase=phase,
                safety_critical=current_speed_kts > self.v_speeds.vmo + 10,
                notes=f"Exceeded VMO by {current_speed_kts - self.v_speeds.vmo:.0f}kts",
            )
            violations.append(violation)
            self.violations.append(violation)
            logger.warning(f"OVERSPEED: {self.callsign} at {current_speed_kts}kts (VMO: {self.v_speeds.vmo})")

        # Check MMO
        if current_mach > self.v_speeds.mmo:
            violation = ProcedureViolation(
                callsign=self.callsign,
                violation_type=ProcedureViolationType.OVERSPEED,
                timestamp=now,
                current_value=current_mach,
                limit_value=self.v_speeds.mmo,
                altitude_ft=self.current_altitude_ft,
                phase=phase,
                safety_critical=True,
                notes=f"Exceeded MMO: M{current_mach:.2f} vs M{self.v_speeds.mmo:.2f}",
            )
            violations.append(violation)
            self.violations.append(violation)

        # Check VFE for current flap setting
        flap_value = current_flaps.value
        if flap_value > 0 and flap_value in self.v_speeds.vfe:
            vfe_limit = self.v_speeds.vfe[flap_value]
            if current_speed_kts > vfe_limit:
                violation = ProcedureViolation(
                    callsign=self.callsign,
                    violation_type=ProcedureViolationType.FLAP_OVERSPEED,
                    timestamp=now,
                    current_value=current_speed_kts,
                    limit_value=vfe_limit,
                    altitude_ft=self.current_altitude_ft,
                    phase=phase,
                    safety_critical=True,
                    notes=f"Exceeded VFE for Flaps {flap_value}: {current_speed_kts}kts > {vfe_limit}kts",
                )
                violations.append(violation)
                self.violations.append(violation)
                logger.error(f"FLAP OVERSPEED: {self.callsign} Flaps {flap_value} at {current_speed_kts}kts")

        self.violations_count += len(violations)
        return violations

    def check_gear_limits(
        self,
        current_speed_kts: float,
        gear_position: GearPosition,
    ) -> list[ProcedureViolation]:
        """
        Check gear extension speed limits.

        Args:
            current_speed_kts: Current indicated airspeed
            gear_position: Current gear position

        Returns:
            List of violations
        """
        violations = []
        now = datetime.now()

        if not self.v_speeds:
            return violations

        # Gear operating limit (extending/retracting)
        if gear_position == GearPosition.IN_TRANSIT:
            if current_speed_kts > self.v_speeds.vlo:
                violation = ProcedureViolation(
                    callsign=self.callsign,
                    violation_type=ProcedureViolationType.GEAR_OVERSPEED,
                    timestamp=now,
                    current_value=current_speed_kts,
                    limit_value=self.v_speeds.vlo,
                    altitude_ft=self.current_altitude_ft,
                    safety_critical=True,
                    notes=f"Gear operation above VLO: {current_speed_kts}kts > {self.v_speeds.vlo}kts",
                )
                violations.append(violation)
                self.violations.append(violation)
                logger.error(f"GEAR OVERSPEED: {self.callsign} operating gear at {current_speed_kts}kts")

        # Gear extended limit
        if gear_position == GearPosition.DOWN:
            if current_speed_kts > self.v_speeds.vle:
                violation = ProcedureViolation(
                    callsign=self.callsign,
                    violation_type=ProcedureViolationType.GEAR_OVERSPEED,
                    timestamp=now,
                    current_value=current_speed_kts,
                    limit_value=self.v_speeds.vle,
                    altitude_ft=self.current_altitude_ft,
                    safety_critical=True,
                    notes=f"Gear extended above VLE: {current_speed_kts}kts > {self.v_speeds.vle}kts",
                )
                violations.append(violation)
                self.violations.append(violation)

        self.violations_count += len(violations)
        return violations

    def check_configuration_gates(
        self,
        altitude_agl_ft: float,
        gear_position: GearPosition,
        flap_setting: FlapSetting,
    ) -> list[ProcedureViolation]:
        """
        Check configuration at altitude gates per SOP.

        Standard gates:
        - Gear down by 2500ft AGL
        - Landing flaps by 1500ft AGL

        Args:
            altitude_agl_ft: Altitude above ground level
            gear_position: Current gear position
            flap_setting: Current flap setting

        Returns:
            List of violations
        """
        violations = []
        now = datetime.now()

        # Gear gate
        if altitude_agl_ft <= self.GEAR_EXTENSION_GATE_FT:
            if gear_position != GearPosition.DOWN:
                violation = ProcedureViolation(
                    callsign=self.callsign,
                    violation_type=ProcedureViolationType.GEAR_NOT_DOWN,
                    timestamp=now,
                    current_value=altitude_agl_ft,
                    limit_value=self.GEAR_EXTENSION_GATE_FT,
                    altitude_ft=altitude_agl_ft,
                    phase="APPROACH",
                    safety_critical=altitude_agl_ft < 1000,
                    notes=f"Gear not down at {altitude_agl_ft:.0f}ft AGL",
                )
                violations.append(violation)
                self.violations.append(violation)
                logger.warning(f"GEAR WARNING: {self.callsign} gear not down at {altitude_agl_ft:.0f}ft AGL")

        # Flaps gate
        if altitude_agl_ft <= self.FLAPS_LANDING_GATE_FT:
            # Check for landing flaps (30 or higher typically)
            if flap_setting.value < 25:  # Not in landing config
                violation = ProcedureViolation(
                    callsign=self.callsign,
                    violation_type=ProcedureViolationType.FLAPS_NOT_SET,
                    timestamp=now,
                    current_value=float(flap_setting.value),
                    limit_value=25.0,  # Minimum landing flaps
                    altitude_ft=altitude_agl_ft,
                    phase="APPROACH",
                    safety_critical=altitude_agl_ft < 500,
                    notes=f"Flaps {flap_setting.value} (not landing config) at {altitude_agl_ft:.0f}ft AGL",
                )
                violations.append(violation)
                self.violations.append(violation)
                logger.warning(f"FLAPS WARNING: {self.callsign} not in landing config at {altitude_agl_ft:.0f}ft AGL")

        self.violations_count += len(violations)
        return violations

    def check_approach_speed(
        self,
        current_speed_kts: float,
        altitude_agl_ft: float,
    ) -> list[ProcedureViolation]:
        """
        Check approach speed relative to Vref.

        Args:
            current_speed_kts: Current indicated airspeed
            altitude_agl_ft: Altitude above ground level

        Returns:
            List of violations
        """
        violations = []

        if not self.v_speeds:
            return violations

        # Check if significantly below Vref in the pattern/approach
        if altitude_agl_ft < 2000:
            if current_speed_kts < self.v_speeds.vref - 5:
                now = datetime.now()
                violation = ProcedureViolation(
                    callsign=self.callsign,
                    violation_type=ProcedureViolationType.BELOW_VREF,
                    timestamp=now,
                    current_value=current_speed_kts,
                    limit_value=self.v_speeds.vref,
                    altitude_ft=altitude_agl_ft,
                    phase="APPROACH",
                    safety_critical=current_speed_kts < self.v_speeds.vref - 10,
                    notes=f"Below Vref by {self.v_speeds.vref - current_speed_kts:.0f}kts at {altitude_agl_ft:.0f}ft AGL",
                )
                violations.append(violation)
                self.violations.append(violation)
                logger.warning(f"LOW SPEED: {self.callsign} at {current_speed_kts}kts (Vref: {self.v_speeds.vref})")

        self.violations_count += len(violations)
        return violations

    def get_statistics(self) -> dict:
        """Get procedure enforcement statistics."""
        violation_counts = {}
        for v in self.violations:
            vtype = v.violation_type.name
            violation_counts[vtype] = violation_counts.get(vtype, 0) + 1

        critical_count = sum(1 for v in self.violations if v.safety_critical)

        return {
            "callsign": self.callsign,
            "aircraft_type": self.aircraft_type,
            "total_violations": self.violations_count,
            "critical_violations": critical_count,
            "violation_counts": violation_counts,
            "warnings_issued": self.warnings_issued,
            "v_speeds": {
                "vref": self.v_speeds.vref if self.v_speeds else None,
                "vmo": self.v_speeds.vmo if self.v_speeds else None,
            } if self.v_speeds else None,
        }
