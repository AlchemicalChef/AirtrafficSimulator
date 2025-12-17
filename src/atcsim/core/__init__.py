"""Core simulation engine components."""

from atcsim.core.time_manager import TimeManager
from atcsim.core.event_bus import EventBus, SimEvent, EventType
from atcsim.core.engine import SimulationEngine
from atcsim.core.probabilistic import (
    ProbabilisticSampler,
    SamplingMode,
    SamplingStats,
    PRISMConstant,
    TCASConstants,
    WeatherRates,
    EquipmentRates,
    get_sampler,
    set_sampler,
    reset_sampler,
)

# Lazy imports for probabilistic_integration to avoid circular import
# with atcsim.atc.tcas_model
def __getattr__(name: str):
    """Lazy loading for probabilistic_integration module."""
    _lazy_imports = {
        "ProbabilisticWeatherService",
        "ProbabilisticEquipmentService",
        "ProbabilisticTCASService",
        "SimulationEnvironment",
        "create_simulation_environment",
        "run_simulation",
    }
    if name in _lazy_imports:
        from atcsim.core import probabilistic_integration
        return getattr(probabilistic_integration, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    "TimeManager",
    "EventBus",
    "SimEvent",
    "EventType",
    "SimulationEngine",
    # Probabilistic sampling
    "ProbabilisticSampler",
    "SamplingMode",
    "SamplingStats",
    "PRISMConstant",
    "TCASConstants",
    "WeatherRates",
    "EquipmentRates",
    "get_sampler",
    "set_sampler",
    "reset_sampler",
    # Probabilistic integration (lazy loaded)
    "ProbabilisticWeatherService",
    "ProbabilisticEquipmentService",
    "ProbabilisticTCASService",
    "SimulationEnvironment",
    "create_simulation_environment",
    "run_simulation",
]
