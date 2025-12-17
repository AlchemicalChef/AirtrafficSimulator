"""
Probabilistic sampling utilities.

Provides reproducible random sampling for probabilistic models,
corresponding to PRISM model checker specifications.

PRISM Correspondence:
    specs/prism/dtmc/*.pm - Discrete probability sampling
    specs/prism/ctmc/*.pm - Exponential rate sampling
"""

from __future__ import annotations

import logging
import math
import random
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum, auto
from typing import Callable, Generic, Optional, TypeVar

logger = logging.getLogger(__name__)

T = TypeVar("T")


class SamplingMode(Enum):
    """Mode for probabilistic sampling."""

    STOCHASTIC = auto()  # Use random sampling
    DETERMINISTIC = auto()  # Always take most likely outcome
    WORST_CASE = auto()  # Always take worst outcome
    BEST_CASE = auto()  # Always take best outcome


@dataclass
class SamplingStats:
    """Statistics for sampling operations."""

    total_samples: int = 0
    bernoulli_samples: int = 0
    exponential_samples: int = 0
    categorical_samples: int = 0

    # Track outcomes for validation
    bernoulli_successes: int = 0
    bernoulli_failures: int = 0

    def reset(self) -> None:
        """Reset all statistics."""
        self.total_samples = 0
        self.bernoulli_samples = 0
        self.exponential_samples = 0
        self.categorical_samples = 0
        self.bernoulli_successes = 0
        self.bernoulli_failures = 0

    @property
    def empirical_success_rate(self) -> float:
        """Calculate empirical success rate from bernoulli samples."""
        if self.bernoulli_samples == 0:
            return 0.0
        return self.bernoulli_successes / self.bernoulli_samples


@dataclass
class ProbabilisticSampler:
    """
    Reproducible probabilistic sampler for simulation models.

    Provides sampling methods that correspond to PRISM probability
    distributions, with optional deterministic modes for testing.

    PRISM Correspondence:
        - sample_bernoulli() -> DTMC transition probabilities
        - sample_exponential() -> CTMC transition rates
        - sample_categorical() -> Multiple outcome probabilities

    Attributes:
        seed: Random seed for reproducibility
        mode: Sampling mode (stochastic, deterministic, worst/best case)
        stats: Statistics tracking for validation
    """

    seed: Optional[int] = None
    mode: SamplingMode = SamplingMode.STOCHASTIC
    stats: SamplingStats = field(default_factory=SamplingStats)
    _rng: random.Random = field(default_factory=random.Random, repr=False)

    def __post_init__(self) -> None:
        """Initialize random number generator with seed."""
        if self.seed is not None:
            self._rng.seed(self.seed)
            logger.debug(f"Initialized probabilistic sampler with seed {self.seed}")
        else:
            # Use current time for non-reproducible sampling
            self._rng.seed()

    def reset(self, seed: Optional[int] = None) -> None:
        """Reset sampler with optional new seed."""
        if seed is not None:
            self.seed = seed
        if self.seed is not None:
            self._rng.seed(self.seed)
        else:
            self._rng.seed()
        self.stats.reset()

    def sample_bernoulli(
        self,
        probability: float,
        success_is_bad: bool = False,
    ) -> bool:
        """
        Sample from Bernoulli distribution (coin flip).

        Corresponds to PRISM DTMC transitions like:
            [] state=0 -> P_DETECT:(state'=1) + (1-P_DETECT):(state'=0)

        Args:
            probability: Probability of success (0.0 to 1.0)
            success_is_bad: If True, success represents bad outcome
                          (affects worst/best case modes)

        Returns:
            True with given probability, False otherwise

        Raises:
            ValueError: If probability not in [0, 1]
        """
        if not 0.0 <= probability <= 1.0:
            raise ValueError(f"Probability must be in [0, 1], got {probability}")

        self.stats.total_samples += 1
        self.stats.bernoulli_samples += 1

        result: bool
        if self.mode == SamplingMode.STOCHASTIC:
            result = self._rng.random() < probability
        elif self.mode == SamplingMode.DETERMINISTIC:
            result = probability >= 0.5
        elif self.mode == SamplingMode.WORST_CASE:
            result = success_is_bad  # Bad outcome always happens
        elif self.mode == SamplingMode.BEST_CASE:
            result = not success_is_bad  # Good outcome always happens
        else:
            result = self._rng.random() < probability

        if result:
            self.stats.bernoulli_successes += 1
        else:
            self.stats.bernoulli_failures += 1

        return result

    def sample_exponential(self, rate: float) -> float:
        """
        Sample from exponential distribution (time until event).

        Corresponds to PRISM CTMC transition rates like:
            [degrade] category=0 -> R_VFR_MVFR:(category'=1)

        The rate parameter is events per time unit.
        Returns time until next event.

        Args:
            rate: Rate parameter (events per time unit, must be > 0)

        Returns:
            Time until next event (always positive)

        Raises:
            ValueError: If rate <= 0
        """
        if rate <= 0:
            raise ValueError(f"Rate must be positive, got {rate}")

        self.stats.total_samples += 1
        self.stats.exponential_samples += 1

        if self.mode == SamplingMode.STOCHASTIC:
            # Exponential distribution: -ln(U) / rate
            return -math.log(self._rng.random()) / rate
        elif self.mode == SamplingMode.DETERMINISTIC:
            # Return mean of exponential distribution
            return 1.0 / rate
        elif self.mode == SamplingMode.WORST_CASE:
            # Event happens immediately
            return 0.0
        elif self.mode == SamplingMode.BEST_CASE:
            # Event takes very long (99th percentile)
            return -math.log(0.01) / rate
        else:
            return -math.log(self._rng.random()) / rate

    def sample_categorical(
        self,
        outcomes: list[T],
        probabilities: list[float],
        worst_index: Optional[int] = None,
        best_index: Optional[int] = None,
    ) -> T:
        """
        Sample from categorical distribution (multiple outcomes).

        Corresponds to PRISM DTMC transitions with multiple outcomes:
            [] state=3 -> P_COMPLY*P_RESOLVE:(state'=4) +
                         P_COMPLY*(1-P_RESOLVE):(state'=5) + ...

        Args:
            outcomes: List of possible outcomes
            probabilities: Probability for each outcome (must sum to 1)
            worst_index: Index of worst outcome for worst_case mode
            best_index: Index of best outcome for best_case mode

        Returns:
            Selected outcome

        Raises:
            ValueError: If outcomes/probabilities length mismatch or probs don't sum to 1
        """
        if len(outcomes) != len(probabilities):
            raise ValueError("Outcomes and probabilities must have same length")

        prob_sum = sum(probabilities)
        if not 0.999 <= prob_sum <= 1.001:
            raise ValueError(f"Probabilities must sum to 1, got {prob_sum}")

        self.stats.total_samples += 1
        self.stats.categorical_samples += 1

        if self.mode == SamplingMode.STOCHASTIC:
            # Use random.choices for weighted selection
            return self._rng.choices(outcomes, weights=probabilities, k=1)[0]
        elif self.mode == SamplingMode.DETERMINISTIC:
            # Return most likely outcome
            max_prob_idx = probabilities.index(max(probabilities))
            return outcomes[max_prob_idx]
        elif self.mode == SamplingMode.WORST_CASE:
            if worst_index is not None:
                return outcomes[worst_index]
            # Default: return last outcome (often worst in PRISM models)
            return outcomes[-1]
        elif self.mode == SamplingMode.BEST_CASE:
            if best_index is not None:
                return outcomes[best_index]
            # Default: return first outcome (often best in PRISM models)
            return outcomes[0]
        else:
            return self._rng.choices(outcomes, weights=probabilities, k=1)[0]

    def sample_uniform(self, low: float, high: float) -> float:
        """
        Sample from uniform distribution.

        Args:
            low: Lower bound
            high: Upper bound

        Returns:
            Value uniformly distributed in [low, high]
        """
        if low > high:
            raise ValueError(f"Low must be <= high, got low={low}, high={high}")

        self.stats.total_samples += 1

        if self.mode == SamplingMode.STOCHASTIC:
            return self._rng.uniform(low, high)
        elif self.mode == SamplingMode.DETERMINISTIC:
            return (low + high) / 2
        elif self.mode == SamplingMode.WORST_CASE:
            return high  # Assume higher is worse
        elif self.mode == SamplingMode.BEST_CASE:
            return low
        else:
            return self._rng.uniform(low, high)

    def sample_poisson_count(self, rate: float, time_period: float) -> int:
        """
        Sample count of events in a time period (Poisson process).

        Useful for counting arrivals, failures, etc. in a fixed period.

        Args:
            rate: Rate parameter (events per time unit)
            time_period: Length of time period

        Returns:
            Number of events in the period
        """
        if rate < 0 or time_period < 0:
            raise ValueError("Rate and time_period must be non-negative")

        self.stats.total_samples += 1
        lambda_t = rate * time_period

        if self.mode == SamplingMode.STOCHASTIC:
            # Poisson sampling
            return self._sample_poisson(lambda_t)
        elif self.mode == SamplingMode.DETERMINISTIC:
            return round(lambda_t)
        elif self.mode == SamplingMode.WORST_CASE:
            # 99th percentile (approximately lambda + 3*sqrt(lambda))
            return int(lambda_t + 3 * math.sqrt(lambda_t)) + 1
        elif self.mode == SamplingMode.BEST_CASE:
            return 0
        else:
            return self._sample_poisson(lambda_t)

    def _sample_poisson(self, lambda_t: float) -> int:
        """Sample from Poisson distribution using inverse transform."""
        if lambda_t == 0:
            return 0

        # Use inverse transform sampling
        L = math.exp(-lambda_t)
        k = 0
        p = 1.0

        while p > L:
            k += 1
            p *= self._rng.random()

        return k - 1

    def will_event_occur(
        self,
        rate: float,
        time_delta: float,
    ) -> bool:
        """
        Check if a rate-based event occurs in a time step.

        Useful for CTMC simulation: given rate λ and time step dt,
        probability of event is 1 - exp(-λ*dt).

        Args:
            rate: Event rate (per time unit)
            time_delta: Time step length

        Returns:
            True if event occurs in this time step
        """
        if rate <= 0:
            return False

        # Probability of at least one event in interval
        prob = 1.0 - math.exp(-rate * time_delta)
        return self.sample_bernoulli(prob, success_is_bad=True)


# Default global sampler
_default_sampler: Optional[ProbabilisticSampler] = None


def get_sampler() -> ProbabilisticSampler:
    """Get the default global sampler, creating if needed."""
    global _default_sampler
    if _default_sampler is None:
        _default_sampler = ProbabilisticSampler()
    return _default_sampler


def set_sampler(sampler: ProbabilisticSampler) -> None:
    """Set the default global sampler."""
    global _default_sampler
    _default_sampler = sampler


def reset_sampler(seed: Optional[int] = None) -> None:
    """Reset the default sampler with optional seed."""
    get_sampler().reset(seed)


# PRISM constant validation
@dataclass
class PRISMConstant:
    """
    A probability or rate constant from a PRISM model.

    Used to ensure Python code uses the same values as PRISM specs.
    """

    name: str
    value: float
    source_file: str
    description: str = ""
    min_value: float = 0.0
    max_value: float = 1.0

    def __post_init__(self) -> None:
        """Validate constant is in range."""
        if not self.min_value <= self.value <= self.max_value:
            raise ValueError(
                f"PRISM constant {self.name}={self.value} "
                f"outside valid range [{self.min_value}, {self.max_value}]"
            )

    def validate(self, python_value: float, tolerance: float = 1e-9) -> bool:
        """Check if a Python value matches this PRISM constant."""
        return abs(python_value - self.value) < tolerance


# Common PRISM constants from our models
class TCASConstants:
    """TCAS performance constants from tcas_performance.pm."""

    P_DETECT = PRISMConstant(
        "P_DETECT", 0.97,
        "specs/prism/dtmc/tcas_performance.pm",
        "Probability of detecting a genuine threat"
    )
    P_FALSE_POS = PRISMConstant(
        "P_FALSE_POS", 0.02,
        "specs/prism/dtmc/tcas_performance.pm",
        "False positive rate"
    )
    P_COMPLY = PRISMConstant(
        "P_COMPLY", 0.95,
        "specs/prism/dtmc/tcas_performance.pm",
        "Pilot RA compliance rate"
    )
    P_RESOLVE = PRISMConstant(
        "P_RESOLVE", 0.999,
        "specs/prism/dtmc/tcas_performance.pm",
        "Resolution success given compliance"
    )
    P_TA_GIVEN_PROXIMITY = PRISMConstant(
        "P_TA_GIVEN_PROXIMITY", 0.85,  # Synced with PRISM spec
        "specs/prism/dtmc/tcas_performance.pm",
        "TA probability given proximate traffic"
    )
    P_RA_GIVEN_TA = PRISMConstant(
        "P_RA_GIVEN_TA", 0.60,  # Synced with PRISM spec - only ~60% of TAs escalate to RAs
        "specs/prism/dtmc/tcas_performance.pm",
        "RA probability given TA (threat increases)"
    )


class WeatherRates:
    """Weather transition rates from weather_transitions.pm (per hour)."""

    R_VFR_MVFR = PRISMConstant(
        "R_VFR_MVFR", 0.10,
        "specs/prism/ctmc/weather_transitions.pm",
        "VFR to MVFR degradation rate",
        max_value=10.0
    )
    R_MVFR_IFR = PRISMConstant(
        "R_MVFR_IFR", 0.15,
        "specs/prism/ctmc/weather_transitions.pm",
        "MVFR to IFR degradation rate",
        max_value=10.0
    )
    R_IFR_LIFR = PRISMConstant(
        "R_IFR_LIFR", 0.20,
        "specs/prism/ctmc/weather_transitions.pm",
        "IFR to LIFR degradation rate",
        max_value=10.0
    )
    R_LIFR_IFR = PRISMConstant(
        "R_LIFR_IFR", 0.25,
        "specs/prism/ctmc/weather_transitions.pm",
        "LIFR to IFR improvement rate",
        max_value=10.0
    )
    R_IFR_MVFR = PRISMConstant(
        "R_IFR_MVFR", 0.30,
        "specs/prism/ctmc/weather_transitions.pm",
        "IFR to MVFR improvement rate",
        max_value=10.0
    )
    R_MVFR_VFR = PRISMConstant(
        "R_MVFR_VFR", 0.35,
        "specs/prism/ctmc/weather_transitions.pm",
        "MVFR to VFR improvement rate",
        max_value=10.0
    )
    R_TS_ONSET = PRISMConstant(
        "R_TS_ONSET", 0.05,
        "specs/prism/ctmc/weather_transitions.pm",
        "Thunderstorm onset rate",
        max_value=10.0
    )
    R_TS_CLEAR = PRISMConstant(
        "R_TS_CLEAR", 0.30,
        "specs/prism/ctmc/weather_transitions.pm",
        "Thunderstorm clearing rate",
        max_value=10.0
    )
    R_FOG_FORM = PRISMConstant(
        "R_FOG_FORM", 0.08,
        "specs/prism/ctmc/weather_transitions.pm",
        "Fog formation rate",
        max_value=10.0
    )
    R_FOG_LIFT = PRISMConstant(
        "R_FOG_LIFT", 0.40,
        "specs/prism/ctmc/weather_transitions.pm",
        "Fog lifting rate",
        max_value=10.0
    )
    R_ICE_ONSET = PRISMConstant(
        "R_ICE_ONSET", 0.15,
        "specs/prism/ctmc/weather_transitions.pm",
        "Icing onset rate in IMC",
        max_value=10.0
    )
    R_ICE_CLEAR = PRISMConstant(
        "R_ICE_CLEAR", 0.50,
        "specs/prism/ctmc/weather_transitions.pm",
        "Icing clearing rate in VMC",
        max_value=10.0
    )


class EquipmentRates:
    """Equipment failure/repair rates from equipment_failure.pm (per hour)."""

    LAMBDA_PSR_FAIL = PRISMConstant(
        "LAMBDA_PSR_FAIL", 1e-5,
        "specs/prism/ctmc/equipment_failure.pm",
        "Primary radar failure rate",
        max_value=1.0
    )
    MU_PSR_REPAIR = PRISMConstant(
        "MU_PSR_REPAIR", 0.5,
        "specs/prism/ctmc/equipment_failure.pm",
        "Primary radar repair rate (~2hr)",
        max_value=10.0
    )
    LAMBDA_SSR_FAIL = PRISMConstant(
        "LAMBDA_SSR_FAIL", 5e-6,
        "specs/prism/ctmc/equipment_failure.pm",
        "Secondary radar failure rate",
        max_value=1.0
    )
    MU_SSR_REPAIR = PRISMConstant(
        "MU_SSR_REPAIR", 0.33,
        "specs/prism/ctmc/equipment_failure.pm",
        "Secondary radar repair rate (~3hr)",
        max_value=10.0
    )
    LAMBDA_VHF_FAIL = PRISMConstant(
        "LAMBDA_VHF_FAIL", 1e-5,
        "specs/prism/ctmc/equipment_failure.pm",
        "VHF comm failure rate",
        max_value=1.0
    )
    MU_VHF_REPAIR = PRISMConstant(
        "MU_VHF_REPAIR", 2.0,
        "specs/prism/ctmc/equipment_failure.pm",
        "VHF comm repair rate (~30min)",
        max_value=100.0
    )
    LAMBDA_ILS_FAIL = PRISMConstant(
        "LAMBDA_ILS_FAIL", 5e-7,
        "specs/prism/ctmc/equipment_failure.pm",
        "ILS failure rate (very reliable)",
        max_value=1.0
    )
    MU_ILS_REPAIR = PRISMConstant(
        "MU_ILS_REPAIR", 0.167,
        "specs/prism/ctmc/equipment_failure.pm",
        "ILS repair rate (~6hr)",
        max_value=10.0
    )
