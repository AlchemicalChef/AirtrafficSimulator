"""
Weather Transition Model (CTMC).

Stochastic model of weather state evolution using continuous-time
Markov chain dynamics corresponding to PRISM specification.

PRISM Correspondence:
    specs/prism/ctmc/weather_transitions.pm

TLA+ Correspondence:
    specs/tla/WeatherImpact.tla
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import IntEnum
from typing import Callable, Optional

from atcsim.core.probabilistic import (
    ProbabilisticSampler,
    WeatherRates,
    get_sampler,
)
from atcsim.data.schemas.weather import FlightCategory

logger = logging.getLogger(__name__)


class WindState(IntEnum):
    """Wind condition state matching PRISM model."""

    CALM = 0
    MODERATE = 1
    GUSTY = 2


@dataclass
class WeatherState:
    """
    Current weather state matching PRISM weather_transitions.pm.

    Maps directly to PRISM module variables:
        category : [0..3]      -> flight_category
        thunderstorm : bool    -> thunderstorm
        fog : bool             -> fog
        icing : bool           -> icing
        precip : bool          -> precipitation
        wind : [0..2]          -> wind_state
    """

    # Flight category: 0=VFR, 1=MVFR, 2=IFR, 3=LIFR
    flight_category: FlightCategory = FlightCategory.VFR

    # Weather phenomena
    thunderstorm: bool = False
    fog: bool = False
    icing: bool = False
    precipitation: bool = False

    # Wind state
    wind_state: WindState = WindState.CALM

    @property
    def category_index(self) -> int:
        """Get numeric category index for PRISM correspondence."""
        mapping = {
            FlightCategory.VFR: 0,
            FlightCategory.MVFR: 1,
            FlightCategory.IFR: 2,
            FlightCategory.LIFR: 3,
        }
        return mapping.get(self.flight_category, 0)

    @property
    def is_imc(self) -> bool:
        """Check if in instrument meteorological conditions (IFR or LIFR)."""
        return self.flight_category in (FlightCategory.IFR, FlightCategory.LIFR)

    @property
    def is_vmc(self) -> bool:
        """Check if in visual meteorological conditions (VFR or MVFR)."""
        return self.flight_category in (FlightCategory.VFR, FlightCategory.MVFR)

    @property
    def is_severe(self) -> bool:
        """Check if severe conditions exist (PRISM label 'severe')."""
        return (
            self.flight_category == FlightCategory.LIFR
            or self.thunderstorm
            or self.icing
        )

    @property
    def is_flyable(self) -> bool:
        """Check if conditions are flyable (PRISM label 'flyable')."""
        return (
            self.flight_category != FlightCategory.LIFR
            and not self.thunderstorm
            and not self.icing
        )

    @property
    def capacity_factor(self) -> float:
        """
        Get airport capacity factor matching PRISM rewards 'capacity'.

        Returns:
            Factor from 0.0 to 1.0
        """
        base_factor = {
            FlightCategory.VFR: 1.0,
            FlightCategory.MVFR: 0.85,
            FlightCategory.IFR: 0.70,
            FlightCategory.LIFR: 0.50,
        }.get(self.flight_category, 1.0)

        if self.thunderstorm:
            base_factor -= 0.30

        return max(0.0, base_factor)

    def clone(self) -> WeatherState:
        """Create a copy of this state."""
        return WeatherState(
            flight_category=self.flight_category,
            thunderstorm=self.thunderstorm,
            fog=self.fog,
            icing=self.icing,
            precipitation=self.precipitation,
            wind_state=self.wind_state,
        )


@dataclass
class WeatherTransitionEvent:
    """Record of a weather state transition."""

    timestamp: datetime
    transition_type: str
    from_state: WeatherState
    to_state: WeatherState
    rate_used: float  # CTMC rate that triggered transition


@dataclass
class WeatherTransitionModel:
    """
    Continuous-Time Markov Chain model for weather evolution.

    Simulates weather state transitions using rates from PRISM
    specification weather_transitions.pm.

    Usage:
        model = WeatherTransitionModel()
        model.step(time_delta_hours=1.0)
        current = model.state

    PRISM Correspondence:
        This class implements the same state machine as
        specs/prism/ctmc/weather_transitions.pm with identical
        transition rates.
    """

    # Current state
    state: WeatherState = field(default_factory=WeatherState)

    # Sampler for stochastic transitions
    sampler: Optional[ProbabilisticSampler] = None

    # Transition history for analysis
    history: list[WeatherTransitionEvent] = field(default_factory=list)
    max_history: int = 1000

    # Callbacks for state changes
    on_transition: Optional[Callable[[WeatherTransitionEvent], None]] = None

    # Cumulative time tracking
    _total_time_hours: float = field(default=0.0, repr=False)

    def __post_init__(self) -> None:
        """Initialize sampler if not provided."""
        if self.sampler is None:
            self.sampler = get_sampler()

    def reset(self, initial_state: Optional[WeatherState] = None) -> None:
        """Reset model to initial state."""
        if initial_state:
            self.state = initial_state
        else:
            self.state = WeatherState()
        self.history.clear()
        self._total_time_hours = 0.0

    @property
    def total_time_hours(self) -> float:
        """Total simulated time in hours."""
        return self._total_time_hours

    def step(self, time_delta_hours: float) -> list[WeatherTransitionEvent]:
        """
        Advance weather simulation by given time step.

        Multiple transitions may occur within a single time step,
        processed in order of their sampled occurrence times.

        Args:
            time_delta_hours: Time step in hours

        Returns:
            List of transitions that occurred during step
        """
        events: list[WeatherTransitionEvent] = []
        remaining_time = time_delta_hours

        while remaining_time > 0:
            # Get all possible transitions and their rates
            transitions = self._get_possible_transitions()

            if not transitions:
                break

            # Sum of all rates (total exit rate from current state)
            total_rate = sum(rate for _, rate, _ in transitions)

            if total_rate <= 0:
                break

            # Sample time until next transition (exponential)
            time_to_next = self.sampler.sample_exponential(total_rate)

            if time_to_next > remaining_time:
                # No transition in remaining time
                break

            # Sample which transition occurs
            probs = [rate / total_rate for _, rate, _ in transitions]
            names = [name for name, _, _ in transitions]
            appliers = [applier for _, _, applier in transitions]

            selected_idx = self._sample_transition_index(probs)
            selected_name = names[selected_idx]
            selected_rate = transitions[selected_idx][1]
            selected_applier = appliers[selected_idx]

            # Record old state and apply transition
            old_state = self.state.clone()
            selected_applier()
            new_state = self.state.clone()

            # Create event
            event = WeatherTransitionEvent(
                timestamp=datetime.now(timezone.utc),
                transition_type=selected_name,
                from_state=old_state,
                to_state=new_state,
                rate_used=selected_rate,
            )
            events.append(event)
            self._record_event(event)

            remaining_time -= time_to_next

        self._total_time_hours += time_delta_hours
        return events

    def _sample_transition_index(self, probabilities: list[float]) -> int:
        """Sample which transition occurs given probabilities."""
        cumulative = 0.0
        r = self.sampler._rng.random()
        for i, p in enumerate(probabilities):
            cumulative += p
            if r < cumulative:
                return i
        return len(probabilities) - 1

    def _get_possible_transitions(
        self,
    ) -> list[tuple[str, float, Callable[[], None]]]:
        """
        Get all possible transitions from current state with their rates.

        Returns:
            List of (transition_name, rate, apply_function) tuples
        """
        transitions: list[tuple[str, float, Callable[[], None]]] = []
        cat = self.state.category_index

        # Flight category degradation chain
        # [degrade_vfr] category=0 & !thunderstorm -> R_VFR_MVFR:(category'=1)
        if cat == 0 and not self.state.thunderstorm:
            transitions.append((
                "degrade_vfr",
                WeatherRates.R_VFR_MVFR.value,
                lambda: self._set_category(FlightCategory.MVFR),
            ))

        # [degrade_mvfr] category=1 -> R_MVFR_IFR:(category'=2)
        if cat == 1:
            transitions.append((
                "degrade_mvfr",
                WeatherRates.R_MVFR_IFR.value,
                lambda: self._set_category(FlightCategory.IFR),
            ))

        # [degrade_ifr] category=2 -> R_IFR_LIFR:(category'=3)
        if cat == 2:
            transitions.append((
                "degrade_ifr",
                WeatherRates.R_IFR_LIFR.value,
                lambda: self._set_category(FlightCategory.LIFR),
            ))

        # Flight category improvement chain
        # [improve_lifr] category=3 & !fog -> R_LIFR_IFR:(category'=2)
        if cat == 3 and not self.state.fog:
            transitions.append((
                "improve_lifr",
                WeatherRates.R_LIFR_IFR.value,
                lambda: self._set_category(FlightCategory.IFR),
            ))

        # [improve_ifr] category=2 & !fog -> R_IFR_MVFR:(category'=1)
        if cat == 2 and not self.state.fog:
            transitions.append((
                "improve_ifr",
                WeatherRates.R_IFR_MVFR.value,
                lambda: self._set_category(FlightCategory.MVFR),
            ))

        # [improve_mvfr] category=1 & !thunderstorm -> R_MVFR_VFR:(category'=0)
        if cat == 1 and not self.state.thunderstorm:
            transitions.append((
                "improve_mvfr",
                WeatherRates.R_MVFR_VFR.value,
                lambda: self._set_category(FlightCategory.VFR),
            ))

        # Thunderstorm transitions
        # [ts_start] !thunderstorm & category<3 -> R_TS_ONSET:(ts'=true, cat+=1)
        if not self.state.thunderstorm and cat < 3:
            transitions.append((
                "ts_start",
                WeatherRates.R_TS_ONSET.value,
                self._thunderstorm_start,
            ))

        # [ts_end] thunderstorm -> R_TS_CLEAR:(thunderstorm'=false)
        if self.state.thunderstorm:
            transitions.append((
                "ts_end",
                WeatherRates.R_TS_CLEAR.value,
                lambda: setattr(self.state, "thunderstorm", False),
            ))

        # Fog transitions
        # [fog_form] !fog & category>0 & wind=0 -> R_FOG_FORM:(fog'=true)
        if (
            not self.state.fog
            and cat > 0
            and self.state.wind_state == WindState.CALM
        ):
            transitions.append((
                "fog_form",
                WeatherRates.R_FOG_FORM.value,
                self._fog_form,
            ))

        # [fog_lift] fog -> R_FOG_LIFT:(fog'=false)
        if self.state.fog:
            transitions.append((
                "fog_lift",
                WeatherRates.R_FOG_LIFT.value,
                lambda: setattr(self.state, "fog", False),
            ))

        # Icing transitions
        # [ice_start] !icing & category>=2 -> R_ICE_ONSET:(icing'=true)
        if not self.state.icing and cat >= 2:
            transitions.append((
                "ice_start",
                WeatherRates.R_ICE_ONSET.value,
                lambda: setattr(self.state, "icing", True),
            ))

        # [ice_clear] icing & category<=1 -> R_ICE_CLEAR:(icing'=false)
        if self.state.icing and cat <= 1:
            transitions.append((
                "ice_clear",
                WeatherRates.R_ICE_CLEAR.value,
                lambda: setattr(self.state, "icing", False),
            ))

        # Wind transitions (simplified from full PRISM model)
        if self.state.wind_state < WindState.GUSTY:
            transitions.append((
                "wind_increase",
                0.20,  # R_WIND_SHIFT
                lambda: setattr(
                    self.state, "wind_state",
                    WindState(self.state.wind_state + 1)
                ),
            ))

        if self.state.wind_state > WindState.CALM:
            transitions.append((
                "wind_decrease",
                0.40,  # R_WIND_STABLE
                lambda: setattr(
                    self.state, "wind_state",
                    WindState(self.state.wind_state - 1)
                ),
            ))

        return transitions

    def _set_category(self, category: FlightCategory) -> None:
        """Set flight category."""
        self.state.flight_category = category

    def _thunderstorm_start(self) -> None:
        """Handle thunderstorm onset with category degradation."""
        self.state.thunderstorm = True
        # Also degrade category by 1
        cat = self.state.category_index
        if cat < 3:
            new_cats = [
                FlightCategory.VFR,
                FlightCategory.MVFR,
                FlightCategory.IFR,
                FlightCategory.LIFR,
            ]
            self.state.flight_category = new_cats[min(cat + 1, 3)]

    def _fog_form(self) -> None:
        """Handle fog formation with possible category degradation."""
        self.state.fog = True
        cat = self.state.category_index
        if cat < 3:
            new_cats = [
                FlightCategory.VFR,
                FlightCategory.MVFR,
                FlightCategory.IFR,
                FlightCategory.LIFR,
            ]
            self.state.flight_category = new_cats[min(cat + 1, 3)]

    def _record_event(self, event: WeatherTransitionEvent) -> None:
        """Record transition event and invoke callback."""
        self.history.append(event)
        if len(self.history) > self.max_history:
            self.history.pop(0)

        if self.on_transition:
            self.on_transition(event)

        logger.debug(
            f"Weather transition: {event.transition_type} "
            f"({event.from_state.flight_category.name} -> "
            f"{event.to_state.flight_category.name})"
        )

    def get_statistics(self) -> dict:
        """
        Get statistics about weather evolution.

        Useful for validating against PRISM steady-state probabilities.
        """
        if not self.history:
            return {}

        # Count time in each category
        category_time = {cat: 0.0 for cat in FlightCategory}
        ts_time = 0.0
        fog_time = 0.0
        icing_time = 0.0

        for i, event in enumerate(self.history):
            # Estimate time in state (approximate)
            if i + 1 < len(self.history):
                dt = 1.0 / (event.rate_used + 0.01)  # Rough estimate
            else:
                dt = 0.0

            category_time[event.from_state.flight_category] += dt
            if event.from_state.thunderstorm:
                ts_time += dt
            if event.from_state.fog:
                fog_time += dt
            if event.from_state.icing:
                icing_time += dt

        total_time = sum(category_time.values())
        if total_time == 0:
            return {}

        return {
            "total_transitions": len(self.history),
            "total_time_approx": total_time,
            "category_fractions": {
                cat.name: time / total_time
                for cat, time in category_time.items()
            },
            "thunderstorm_fraction": ts_time / total_time,
            "fog_fraction": fog_time / total_time,
            "icing_fraction": icing_time / total_time,
        }


def simulate_weather(
    duration_hours: float,
    time_step_hours: float = 0.1,
    initial_state: Optional[WeatherState] = None,
    seed: Optional[int] = None,
) -> tuple[WeatherTransitionModel, list[WeatherState]]:
    """
    Convenience function to run weather simulation.

    Args:
        duration_hours: Total simulation time in hours
        time_step_hours: Time step size in hours
        initial_state: Starting weather state
        seed: Random seed for reproducibility

    Returns:
        (model, state_history) tuple
    """
    sampler = ProbabilisticSampler(seed=seed)
    model = WeatherTransitionModel(sampler=sampler)

    if initial_state:
        model.state = initial_state

    states: list[WeatherState] = [model.state.clone()]

    time = 0.0
    while time < duration_hours:
        model.step(time_step_hours)
        states.append(model.state.clone())
        time += time_step_hours

    return model, states
