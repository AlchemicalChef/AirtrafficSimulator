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
from atcsim.core.fuel_jettison import (
    JettisonStatus,
    JettisonCapability,
    JettisonClearance,
    FuelJettisonManager,
    create_fuel_jettison_manager,
)
from atcsim.core.fuel_tanks import (
    TankType,
    FuelTank,
    FuelTransfer,
    FuelTankSystem,
    create_fuel_tank_system,
)
from atcsim.core.fuel_thresholds import (
    FuelThresholdStatus,
    TacticalFuelThresholds,
    TacticalFuelMonitor,
    calculate_tactical_thresholds,
    create_tactical_fuel_monitor,
)
from atcsim.core.taxi_fuel import (
    TaxiPhase,
    TaxiFuelTracker,
    TaxiFuelManager,
    create_taxi_fuel_manager,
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
    # Fuel Jettison
    "JettisonStatus",
    "JettisonCapability",
    "JettisonClearance",
    "FuelJettisonManager",
    "create_fuel_jettison_manager",
    # Fuel Tanks
    "TankType",
    "FuelTank",
    "FuelTransfer",
    "FuelTankSystem",
    "create_fuel_tank_system",
    # Fuel Thresholds
    "FuelThresholdStatus",
    "TacticalFuelThresholds",
    "TacticalFuelMonitor",
    "calculate_tactical_thresholds",
    "create_tactical_fuel_monitor",
    # Taxi Fuel
    "TaxiPhase",
    "TaxiFuelTracker",
    "TaxiFuelManager",
    "create_taxi_fuel_manager",
]
