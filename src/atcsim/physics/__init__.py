"""Physics and performance models."""

from atcsim.physics.atmosphere import (
    AtmosphericConditions,
    Atmosphere,
)
from atcsim.physics.performance import (
    PerformanceEnvelope,
    PerformanceData,
    PerformanceModel,
    OpenAPPerformanceModel,
    SimplifiedPerformanceModel,
    create_performance_model,
    get_aircraft_category,
)
from atcsim.physics.physics_engine import (
    PhysicsConfig,
    PhysicsEngine,
)
from atcsim.physics.weight_balance import (
    CGEnvelope,
    CGState,
    CGManager,
    create_cg_manager,
)

__all__ = [
    # Atmosphere
    "AtmosphericConditions",
    "Atmosphere",
    # Performance
    "PerformanceEnvelope",
    "PerformanceData",
    "PerformanceModel",
    "OpenAPPerformanceModel",
    "SimplifiedPerformanceModel",
    "create_performance_model",
    "get_aircraft_category",
    # Physics Engine
    "PhysicsConfig",
    "PhysicsEngine",
    # Weight & Balance
    "CGEnvelope",
    "CGState",
    "CGManager",
    "create_cg_manager",
]
