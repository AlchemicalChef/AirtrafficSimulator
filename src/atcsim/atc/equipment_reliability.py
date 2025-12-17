"""
Equipment Failure Model (CTMC).

Stochastic model of ATC and aircraft system reliability using
continuous-time Markov chain dynamics corresponding to PRISM specification.

PRISM Correspondence:
    specs/prism/ctmc/equipment_failure.pm

TLA+ Correspondence:
    specs/tla/RadioProtocol.tla
    specs/tla/FMSNavigation.tla
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import IntEnum
from typing import Callable, Optional

from atcsim.core.probabilistic import (
    EquipmentRates,
    ProbabilisticSampler,
    get_sampler,
)

logger = logging.getLogger(__name__)


class RadarStatus(IntEnum):
    """Radar system status matching PRISM model."""

    FAILED = 0
    BACKUP = 1
    PRIMARY = 2


class SystemStatus(IntEnum):
    """Generic system status for single-redundancy systems."""

    FAILED = 0
    OPERATIONAL = 1


@dataclass
class GroundSystemState:
    """
    Ground ATC equipment state matching PRISM ground_systems module.

    PRISM variables:
        psr : [0..2]  -> psr (0=failed, 1=backup, 2=primary)
        ssr : [0..2]  -> ssr
        vhf : [0..3]  -> vhf_count (redundant frequencies)
        vor : [0..1]  -> vor
        ils : [0..1]  -> ils
        atis : [0..1] -> atis
        fdp : [0..2]  -> fdp
        rdp : [0..2]  -> rdp
    """

    # Primary Surveillance Radar
    psr: RadarStatus = RadarStatus.PRIMARY

    # Secondary Surveillance Radar (Mode S)
    ssr: RadarStatus = RadarStatus.PRIMARY

    # VHF Communications (0-3 working frequencies)
    vhf_count: int = 3

    # Navigation aids
    vor: SystemStatus = SystemStatus.OPERATIONAL
    ils: SystemStatus = SystemStatus.OPERATIONAL

    # ATIS
    atis: SystemStatus = SystemStatus.OPERATIONAL

    # Data processing systems
    fdp: RadarStatus = RadarStatus.PRIMARY  # Flight Data Processing
    rdp: RadarStatus = RadarStatus.PRIMARY  # Radar Data Processing

    @property
    def psr_operational(self) -> bool:
        """Check if any PSR capability exists (PRISM label)."""
        return self.psr > RadarStatus.FAILED

    @property
    def ssr_operational(self) -> bool:
        """Check if any SSR capability exists (PRISM label)."""
        return self.ssr > RadarStatus.FAILED

    @property
    def radar_available(self) -> bool:
        """Check if any radar is available (PRISM label)."""
        return self.psr_operational or self.ssr_operational

    @property
    def no_radar(self) -> bool:
        """Check if total radar loss (PRISM label 'no_radar')."""
        return self.psr == RadarStatus.FAILED and self.ssr == RadarStatus.FAILED

    @property
    def vhf_operational(self) -> bool:
        """Check if any VHF communication exists (PRISM label)."""
        return self.vhf_count > 0

    @property
    def comm_loss(self) -> bool:
        """Check if total ground comm loss (PRISM label 'comm_loss')."""
        return self.vhf_count == 0

    @property
    def full_comm(self) -> bool:
        """Check if full communication redundancy (PRISM label)."""
        return self.vhf_count >= 2

    @property
    def precision_available(self) -> bool:
        """Check if precision approach available (PRISM label)."""
        return self.ils == SystemStatus.OPERATIONAL

    @property
    def navaid_operational(self) -> bool:
        """Check if any navaid operational (PRISM label)."""
        return (
            self.vor == SystemStatus.OPERATIONAL
            or self.ils == SystemStatus.OPERATIONAL
        )

    @property
    def processing_operational(self) -> bool:
        """Check if data processing operational (PRISM label)."""
        return self.fdp > RadarStatus.FAILED and self.rdp > RadarStatus.FAILED

    @property
    def all_operational(self) -> bool:
        """Check if all systems fully operational (PRISM label)."""
        return (
            self.psr == RadarStatus.PRIMARY
            and self.ssr == RadarStatus.PRIMARY
            and self.vhf_count >= 2
            and self.ils == SystemStatus.OPERATIONAL
            and self.vor == SystemStatus.OPERATIONAL
            and self.fdp == RadarStatus.PRIMARY
            and self.rdp == RadarStatus.PRIMARY
        )

    @property
    def degraded(self) -> bool:
        """Check if any system is degraded (PRISM label)."""
        return (
            self.psr < RadarStatus.PRIMARY
            or self.ssr < RadarStatus.PRIMARY
            or self.vhf_count < 2
            or self.ils == SystemStatus.FAILED
            or self.fdp < RadarStatus.PRIMARY
            or self.rdp < RadarStatus.PRIMARY
        )

    @property
    def critical_failure(self) -> bool:
        """Check if critical failure (PRISM label)."""
        return self.no_radar or self.comm_loss

    @property
    def minimum_equipment(self) -> bool:
        """Check if minimum equipment for ops (PRISM label)."""
        return self.radar_available and self.vhf_operational

    def clone(self) -> GroundSystemState:
        """Create a copy of this state."""
        return GroundSystemState(
            psr=self.psr,
            ssr=self.ssr,
            vhf_count=self.vhf_count,
            vor=self.vor,
            ils=self.ils,
            atis=self.atis,
            fdp=self.fdp,
            rdp=self.rdp,
        )


@dataclass
class AircraftSystemState:
    """
    Aircraft equipment state matching PRISM aircraft_systems module.

    PRISM variables:
        xpdr : [0..1]      -> transponder
        acft_vhf : [0..2]  -> vhf_count (dual installation)
        fms : [0..1]       -> fms
    """

    # Transponder
    transponder: SystemStatus = SystemStatus.OPERATIONAL

    # VHF radios (dual installation typical)
    vhf_count: int = 2

    # Flight Management System
    fms: SystemStatus = SystemStatus.OPERATIONAL

    @property
    def xpdr_operational(self) -> bool:
        """Check if transponder operational (PRISM label)."""
        return self.transponder == SystemStatus.OPERATIONAL

    @property
    def acft_comm_available(self) -> bool:
        """Check if aircraft has comm capability (PRISM label)."""
        return self.vhf_count > 0

    @property
    def fms_operational(self) -> bool:
        """Check if FMS operational (PRISM label)."""
        return self.fms == SystemStatus.OPERATIONAL

    @property
    def nordo(self) -> bool:
        """Check if NORDO (no radio) condition (PRISM label)."""
        return self.vhf_count == 0

    def clone(self) -> AircraftSystemState:
        """Create a copy of this state."""
        return AircraftSystemState(
            transponder=self.transponder,
            vhf_count=self.vhf_count,
            fms=self.fms,
        )


@dataclass
class EquipmentState:
    """Combined ground and aircraft equipment state."""

    ground: GroundSystemState = field(default_factory=GroundSystemState)
    aircraft: AircraftSystemState = field(default_factory=AircraftSystemState)

    @property
    def total_comm_loss(self) -> bool:
        """Check for total comm loss - ground AND aircraft (PRISM label)."""
        return self.ground.comm_loss and self.aircraft.nordo

    @property
    def ground_comm_loss(self) -> bool:
        """Ground comm lost but aircraft has comm (PRISM label)."""
        return self.ground.comm_loss and not self.aircraft.nordo

    @property
    def aircraft_comm_loss(self) -> bool:
        """Aircraft comm lost but ground has comm (PRISM label)."""
        return not self.ground.comm_loss and self.aircraft.nordo

    def clone(self) -> EquipmentState:
        """Create a copy of this state."""
        return EquipmentState(
            ground=self.ground.clone(),
            aircraft=self.aircraft.clone(),
        )


@dataclass
class EquipmentFailureEvent:
    """Record of an equipment state transition."""

    timestamp: datetime
    transition_type: str
    system: str
    from_status: int
    to_status: int
    rate_used: float
    is_failure: bool  # True if degradation, False if repair


@dataclass
class EquipmentFailureModel:
    """
    Continuous-Time Markov Chain model for equipment failures.

    Simulates equipment failure and repair using rates from PRISM
    specification equipment_failure.pm.

    Usage:
        model = EquipmentFailureModel()
        model.step(time_delta_hours=1.0)
        if model.state.ground.critical_failure:
            handle_emergency()

    PRISM Correspondence:
        This class implements the same state machine as
        specs/prism/ctmc/equipment_failure.pm with identical
        failure and repair rates.
    """

    # Current state
    state: EquipmentState = field(default_factory=EquipmentState)

    # Sampler for stochastic transitions
    sampler: Optional[ProbabilisticSampler] = None

    # Failure/event history
    history: list[EquipmentFailureEvent] = field(default_factory=list)
    max_history: int = 1000

    # Callbacks
    on_failure: Optional[Callable[[EquipmentFailureEvent], None]] = None
    on_repair: Optional[Callable[[EquipmentFailureEvent], None]] = None

    # Cumulative tracking
    _total_time_hours: float = field(default=0.0, repr=False)
    _cumulative_availability: float = field(default=0.0, repr=False)
    _cumulative_ops_impact: float = field(default=0.0, repr=False)

    def __post_init__(self) -> None:
        """Initialize sampler if not provided."""
        if self.sampler is None:
            self.sampler = get_sampler()

    def reset(self, initial_state: Optional[EquipmentState] = None) -> None:
        """Reset model to initial state."""
        if initial_state:
            self.state = initial_state
        else:
            self.state = EquipmentState()
        self.history.clear()
        self._total_time_hours = 0.0
        self._cumulative_availability = 0.0
        self._cumulative_ops_impact = 0.0

    @property
    def total_time_hours(self) -> float:
        """Total simulated time in hours."""
        return self._total_time_hours

    @property
    def average_availability(self) -> float:
        """Average availability over simulation (PRISM reward)."""
        if self._total_time_hours == 0:
            return 1.0
        return self._cumulative_availability / self._total_time_hours

    @property
    def cumulative_ops_impact(self) -> float:
        """Cumulative operational impact (PRISM reward)."""
        return self._cumulative_ops_impact

    def step(self, time_delta_hours: float) -> list[EquipmentFailureEvent]:
        """
        Advance equipment simulation by given time step.

        Args:
            time_delta_hours: Time step in hours

        Returns:
            List of failure/repair events that occurred
        """
        events: list[EquipmentFailureEvent] = []
        remaining_time = time_delta_hours

        # Accumulate availability reward at start of step
        self._cumulative_availability += (
            self._calculate_availability() * time_delta_hours
        )
        self._cumulative_ops_impact += (
            self._calculate_ops_impact() * time_delta_hours
        )

        while remaining_time > 0:
            transitions = self._get_possible_transitions()

            if not transitions:
                break

            total_rate = sum(rate for _, rate, _, _ in transitions)

            if total_rate <= 0:
                break

            time_to_next = self.sampler.sample_exponential(total_rate)

            if time_to_next > remaining_time:
                break

            # Select transition
            probs = [rate / total_rate for _, rate, _, _ in transitions]
            selected_idx = self._sample_transition_index(probs)
            name, rate, is_failure, applier = transitions[selected_idx]

            # Get old status before applying
            old_status = self._get_system_status(name)
            applier()
            new_status = self._get_system_status(name)

            # Create event
            event = EquipmentFailureEvent(
                timestamp=datetime.now(timezone.utc),
                transition_type=name,
                system=name.split("_")[0],
                from_status=old_status,
                to_status=new_status,
                rate_used=rate,
                is_failure=is_failure,
            )
            events.append(event)
            self._record_event(event)

            remaining_time -= time_to_next

        self._total_time_hours += time_delta_hours
        return events

    def _sample_transition_index(self, probabilities: list[float]) -> int:
        """Sample which transition occurs."""
        cumulative = 0.0
        r = self.sampler._rng.random()
        for i, p in enumerate(probabilities):
            cumulative += p
            if r < cumulative:
                return i
        return len(probabilities) - 1

    def _get_system_status(self, transition_name: str) -> int:
        """Get current status of system affected by transition."""
        g = self.state.ground
        a = self.state.aircraft

        if "psr" in transition_name:
            return int(g.psr)
        elif "ssr" in transition_name:
            return int(g.ssr)
        elif "vhf_fail" in transition_name or "vhf_repair" in transition_name:
            return g.vhf_count
        elif "vor" in transition_name:
            return int(g.vor)
        elif "ils" in transition_name:
            return int(g.ils)
        elif "atis" in transition_name:
            return int(g.atis)
        elif "fdp" in transition_name:
            return int(g.fdp)
        elif "rdp" in transition_name:
            return int(g.rdp)
        elif "xpdr" in transition_name:
            return int(a.transponder)
        elif "acft_vhf" in transition_name:
            return a.vhf_count
        elif "fms" in transition_name:
            return int(a.fms)
        return 0

    def _get_possible_transitions(
        self,
    ) -> list[tuple[str, float, bool, Callable[[], None]]]:
        """
        Get all possible transitions with rates.

        Returns:
            List of (name, rate, is_failure, apply_function) tuples
        """
        transitions: list[tuple[str, float, bool, Callable[[], None]]] = []
        g = self.state.ground
        a = self.state.aircraft

        # PSR transitions
        if g.psr == RadarStatus.PRIMARY:
            transitions.append((
                "psr_fail_primary",
                EquipmentRates.LAMBDA_PSR_FAIL.value,
                True,
                lambda: setattr(self.state.ground, "psr", RadarStatus.BACKUP),
            ))
        if g.psr == RadarStatus.BACKUP:
            transitions.append((
                "psr_fail_backup",
                EquipmentRates.LAMBDA_PSR_FAIL.value,
                True,
                lambda: setattr(self.state.ground, "psr", RadarStatus.FAILED),
            ))
        if g.psr == RadarStatus.FAILED:
            transitions.append((
                "psr_repair",
                EquipmentRates.MU_PSR_REPAIR.value,
                False,
                lambda: setattr(self.state.ground, "psr", RadarStatus.PRIMARY),
            ))
        if g.psr == RadarStatus.BACKUP:
            transitions.append((
                "psr_restore",
                EquipmentRates.MU_PSR_REPAIR.value,
                False,
                lambda: setattr(self.state.ground, "psr", RadarStatus.PRIMARY),
            ))

        # SSR transitions
        if g.ssr == RadarStatus.PRIMARY:
            transitions.append((
                "ssr_fail_primary",
                EquipmentRates.LAMBDA_SSR_FAIL.value,
                True,
                lambda: setattr(self.state.ground, "ssr", RadarStatus.BACKUP),
            ))
        if g.ssr == RadarStatus.BACKUP:
            transitions.append((
                "ssr_fail_backup",
                EquipmentRates.LAMBDA_SSR_FAIL.value,
                True,
                lambda: setattr(self.state.ground, "ssr", RadarStatus.FAILED),
            ))
        if g.ssr < RadarStatus.PRIMARY:
            transitions.append((
                "ssr_repair",
                EquipmentRates.MU_SSR_REPAIR.value,
                False,
                lambda: setattr(self.state.ground, "ssr", RadarStatus.PRIMARY),
            ))

        # VHF transitions (rate scales with count)
        if g.vhf_count > 0:
            transitions.append((
                "vhf_fail",
                EquipmentRates.LAMBDA_VHF_FAIL.value * g.vhf_count,
                True,
                lambda: setattr(
                    self.state.ground, "vhf_count",
                    max(0, self.state.ground.vhf_count - 1)
                ),
            ))
        if g.vhf_count < 3:
            transitions.append((
                "vhf_repair",
                EquipmentRates.MU_VHF_REPAIR.value,
                False,
                lambda: setattr(
                    self.state.ground, "vhf_count",
                    min(3, self.state.ground.vhf_count + 1)
                ),
            ))

        # VOR transitions
        if g.vor == SystemStatus.OPERATIONAL:
            transitions.append((
                "vor_fail",
                1e-6,  # LAMBDA_VOR_FAIL
                True,
                lambda: setattr(
                    self.state.ground, "vor", SystemStatus.FAILED
                ),
            ))
        if g.vor == SystemStatus.FAILED:
            transitions.append((
                "vor_repair",
                0.25,  # MU_VOR_REPAIR
                False,
                lambda: setattr(
                    self.state.ground, "vor", SystemStatus.OPERATIONAL
                ),
            ))

        # ILS transitions
        if g.ils == SystemStatus.OPERATIONAL:
            transitions.append((
                "ils_fail",
                EquipmentRates.LAMBDA_ILS_FAIL.value,
                True,
                lambda: setattr(
                    self.state.ground, "ils", SystemStatus.FAILED
                ),
            ))
        if g.ils == SystemStatus.FAILED:
            transitions.append((
                "ils_repair",
                EquipmentRates.MU_ILS_REPAIR.value,
                False,
                lambda: setattr(
                    self.state.ground, "ils", SystemStatus.OPERATIONAL
                ),
            ))

        # ATIS transitions
        if g.atis == SystemStatus.OPERATIONAL:
            transitions.append((
                "atis_fail",
                1e-4,  # LAMBDA_ATIS_FAIL
                True,
                lambda: setattr(
                    self.state.ground, "atis", SystemStatus.FAILED
                ),
            ))
        if g.atis == SystemStatus.FAILED:
            transitions.append((
                "atis_repair",
                1.0,  # MU_ATIS_REPAIR
                False,
                lambda: setattr(
                    self.state.ground, "atis", SystemStatus.OPERATIONAL
                ),
            ))

        # FDP transitions
        if g.fdp > RadarStatus.FAILED:
            transitions.append((
                "fdp_fail",
                1e-6,  # LAMBDA_FDP_FAIL
                True,
                lambda: setattr(
                    self.state.ground, "fdp",
                    RadarStatus(max(0, int(self.state.ground.fdp) - 1))
                ),
            ))
        if g.fdp < RadarStatus.PRIMARY:
            transitions.append((
                "fdp_repair",
                0.5,  # MU_FDP_REPAIR
                False,
                lambda: setattr(
                    self.state.ground, "fdp",
                    RadarStatus(min(2, int(self.state.ground.fdp) + 1))
                ),
            ))

        # RDP transitions
        if g.rdp > RadarStatus.FAILED:
            transitions.append((
                "rdp_fail",
                1e-6,  # LAMBDA_RDP_FAIL
                True,
                lambda: setattr(
                    self.state.ground, "rdp",
                    RadarStatus(max(0, int(self.state.ground.rdp) - 1))
                ),
            ))
        if g.rdp < RadarStatus.PRIMARY:
            transitions.append((
                "rdp_repair",
                0.5,  # MU_RDP_REPAIR
                False,
                lambda: setattr(
                    self.state.ground, "rdp",
                    RadarStatus(min(2, int(self.state.ground.rdp) + 1))
                ),
            ))

        # Aircraft transponder (no in-flight repair)
        if a.transponder == SystemStatus.OPERATIONAL:
            transitions.append((
                "xpdr_fail",
                2e-6,  # LAMBDA_XPDR_FAIL
                True,
                lambda: setattr(
                    self.state.aircraft, "transponder", SystemStatus.FAILED
                ),
            ))

        # Aircraft VHF (no in-flight repair, rate scales with count)
        if a.vhf_count > 0:
            transitions.append((
                "acft_vhf_fail",
                3e-6 * a.vhf_count,  # LAMBDA_ACFT_VHF_FAIL
                True,
                lambda: setattr(
                    self.state.aircraft, "vhf_count",
                    max(0, self.state.aircraft.vhf_count - 1)
                ),
            ))

        # Aircraft FMS (no in-flight repair)
        if a.fms == SystemStatus.OPERATIONAL:
            transitions.append((
                "fms_fail",
                1e-6,  # LAMBDA_FMS_FAIL
                True,
                lambda: setattr(
                    self.state.aircraft, "fms", SystemStatus.FAILED
                ),
            ))

        return transitions

    def _calculate_availability(self) -> float:
        """
        Calculate instantaneous availability score.

        Corresponds to PRISM reward 'availability'.
        """
        g = self.state.ground
        a = self.state.aircraft
        score = 0.0

        # PSR contribution (0.15 primary, 0.10 backup)
        if g.psr == RadarStatus.PRIMARY:
            score += 0.15
        elif g.psr == RadarStatus.BACKUP:
            score += 0.10

        # SSR contribution (0.20 primary, 0.15 backup)
        if g.ssr == RadarStatus.PRIMARY:
            score += 0.20
        elif g.ssr == RadarStatus.BACKUP:
            score += 0.15

        # VHF contribution (0.20 if >=2, 0.10 if 1)
        if g.vhf_count >= 2:
            score += 0.20
        elif g.vhf_count == 1:
            score += 0.10

        # ILS contribution (0.15)
        if g.ils == SystemStatus.OPERATIONAL:
            score += 0.15

        # VOR contribution (0.05)
        if g.vor == SystemStatus.OPERATIONAL:
            score += 0.05

        # FDP contribution (0.10 primary, 0.05 backup)
        if g.fdp == RadarStatus.PRIMARY:
            score += 0.10
        elif g.fdp == RadarStatus.BACKUP:
            score += 0.05

        # RDP contribution (0.10 primary, 0.05 backup)
        if g.rdp == RadarStatus.PRIMARY:
            score += 0.10
        elif g.rdp == RadarStatus.BACKUP:
            score += 0.05

        # ATIS contribution (0.05)
        if g.atis == SystemStatus.OPERATIONAL:
            score += 0.05

        return score

    def _calculate_ops_impact(self) -> float:
        """
        Calculate instantaneous operational impact.

        Corresponds to PRISM reward 'ops_impact'.
        """
        g = self.state.ground
        a = self.state.aircraft
        impact = 0.0

        # No radar - critical
        if g.no_radar:
            impact += 10.0
        elif g.psr == RadarStatus.FAILED:
            impact += 3.0
        if g.ssr == RadarStatus.FAILED:
            impact += 4.0

        # No communication
        if g.comm_loss:
            impact += 8.0

        # No ILS - visual only
        if g.ils == SystemStatus.FAILED:
            impact += 2.0

        # No data processing
        if g.fdp == RadarStatus.FAILED or g.rdp == RadarStatus.FAILED:
            impact += 5.0

        return impact

    def _record_event(self, event: EquipmentFailureEvent) -> None:
        """Record event and invoke callbacks."""
        self.history.append(event)
        if len(self.history) > self.max_history:
            self.history.pop(0)

        if event.is_failure and self.on_failure:
            self.on_failure(event)
        elif not event.is_failure and self.on_repair:
            self.on_repair(event)

        log_level = logging.WARNING if event.is_failure else logging.INFO
        logger.log(
            log_level,
            f"Equipment {'FAILURE' if event.is_failure else 'REPAIR'}: "
            f"{event.transition_type} ({event.from_status} -> {event.to_status})"
        )

    def get_failure_statistics(self) -> dict:
        """Get statistics about equipment failures."""
        if not self.history:
            return {}

        failures = [e for e in self.history if e.is_failure]
        repairs = [e for e in self.history if not e.is_failure]

        # Count by system
        failure_counts = {}
        for event in failures:
            system = event.system
            failure_counts[system] = failure_counts.get(system, 0) + 1

        return {
            "total_failures": len(failures),
            "total_repairs": len(repairs),
            "failures_by_system": failure_counts,
            "average_availability": self.average_availability,
            "cumulative_ops_impact": self.cumulative_ops_impact,
            "simulation_hours": self.total_time_hours,
        }


def simulate_equipment(
    duration_hours: float,
    time_step_hours: float = 0.1,
    initial_state: Optional[EquipmentState] = None,
    seed: Optional[int] = None,
) -> tuple[EquipmentFailureModel, list[EquipmentState]]:
    """
    Convenience function to run equipment simulation.

    Args:
        duration_hours: Total simulation time
        time_step_hours: Time step size
        initial_state: Starting equipment state
        seed: Random seed for reproducibility

    Returns:
        (model, state_history) tuple
    """
    sampler = ProbabilisticSampler(seed=seed)
    model = EquipmentFailureModel(sampler=sampler)

    if initial_state:
        model.state = initial_state

    states: list[EquipmentState] = [model.state.clone()]

    time = 0.0
    while time < duration_hours:
        model.step(time_step_hours)
        states.append(model.state.clone())
        time += time_step_hours

    return model, states
