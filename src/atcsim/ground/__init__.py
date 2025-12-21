"""Ground operations and services module."""

from atcsim.ground.taxiway_network import (
    # Enums
    NodeType,
    TaxiwayCategory,
    MovementDirection,
    # Data Classes
    TaxiwayNode,
    TaxiwaySegment,
    TaxiConflict,
    TaxiRoute,
    # Main Class
    TaxiwayNetwork,
    # Factory
    create_sample_network,
)
from atcsim.ground.pushback import (
    # Enums
    PushbackDirection,
    PushbackPhase,
    TugType,
    # Data Classes
    TugUnit,
    PushbackOperation,
    # Manager
    PushbackManager,
    # Functions
    get_pushback_duration,
    create_pushback_manager,
    create_default_tug_fleet,
)
from atcsim.ground.deicing import (
    # Enums
    FluidType,
    PrecipitationType,
    DeicingPhase,
    # Data Classes
    DeicePad,
    HoldoverTimeEntry,
    DeicingOperation,
    # Manager
    DeicingManager,
    # Functions
    get_holdover_time,
    create_deicing_manager,
    create_default_deice_pads,
)
from atcsim.ground.ramp import (
    # Enums
    RampArea,
    GateType,
    GateStatus,
    # Data Classes
    Gate,
    RampEvent,
    EquipmentRequest,
    # Coordinator
    RampCoordinator,
    # Functions
    create_ramp_coordinator,
    create_default_gates,
    create_default_equipment_pool,
)
from atcsim.ground.turnaround import (
    Turnaround,
    TurnaroundPhase,
    TurnaroundActivity,
    ActivityType,
    ActivityStatus,
    create_standard_turnaround,
    create_quick_turnaround,
    create_passenger_scaled_turnaround,
)
from atcsim.ground.services import (
    GroundServicesManager,
    ServiceProvider,
    GroundEquipment,
    EquipmentType,
    EquipmentStatus,
    GateAssignment,
    create_ground_services_manager,
    create_default_service_provider,
)
from atcsim.ground.passenger_scaling import (
    # Enums
    BoardingMethod,
    BoardingStrategy,
    AircraftCategory,
    # Data classes
    AircraftCapacity,
    PassengerManifest,
    ScaledDurations,
    # Functions
    get_aircraft_capacity,
    calculate_boarding_rate,
    calculate_deplaning_rate,
    calculate_deplaning_time,
    calculate_boarding_time,
    calculate_baggage_unload_time,
    calculate_baggage_load_time,
    calculate_catering_time,
    calculate_cleaning_time,
    calculate_all_scaled_durations,
    create_manifest,
    estimate_passenger_count,
)
from atcsim.ground.coordinators import (
    # Service Coordinators
    FuelingCoordinator,
    BaggageCoordinator,
    CateringCoordinator,
    GateCoordinator,
    # Coordinator Data Classes
    FuelPlan,
    FuelPlanStatus,
    LoadPlan,
    LoadPlanStatus,
    CateringPlan,
    CateringLevel,
    GateOperation,
    JetbridgeStatus,
    # Orchestration Layer
    GroundOperationsCoordinator,
    TurnaroundState,
    # Factory Functions
    create_ground_operations_coordinator,
)
from atcsim.ground.fuel_integration import (
    FuelAlertLevel,
    DepartureFuelPlan,
    ArrivalFuelPlan,
    FuelAwareGroundCoordinator,
    GroundFuelImpactCalculator,
    create_ground_fuel_coordinator,
    create_ground_fuel_calculator,
)
from atcsim.ground.runway_exit import (
    ExitType,
    ExitSuitability,
    RunwayExitPoint,
    RunwayExitOption,
    ExitAnalysisRequest,
    ExitAnalysisResult,
    RunwayExitAnalyzer,
    create_runway_exit_analyzer,
    create_sample_exits,
)

__all__ = [
    # Taxiway Network
    "NodeType",
    "TaxiwayCategory",
    "MovementDirection",
    "TaxiwayNode",
    "TaxiwaySegment",
    "TaxiConflict",
    "TaxiRoute",
    "TaxiwayNetwork",
    "create_sample_network",
    # Pushback
    "PushbackDirection",
    "PushbackPhase",
    "TugType",
    "TugUnit",
    "PushbackOperation",
    "PushbackManager",
    "get_pushback_duration",
    "create_pushback_manager",
    "create_default_tug_fleet",
    # De-icing
    "FluidType",
    "PrecipitationType",
    "DeicingPhase",
    "DeicePad",
    "HoldoverTimeEntry",
    "DeicingOperation",
    "DeicingManager",
    "get_holdover_time",
    "create_deicing_manager",
    "create_default_deice_pads",
    # Ramp
    "RampArea",
    "GateType",
    "GateStatus",
    "Gate",
    "RampEvent",
    "EquipmentRequest",
    "RampCoordinator",
    "create_ramp_coordinator",
    "create_default_gates",
    "create_default_equipment_pool",
    # Turnaround
    "Turnaround",
    "TurnaroundPhase",
    "TurnaroundActivity",
    "ActivityType",
    "ActivityStatus",
    "create_standard_turnaround",
    "create_quick_turnaround",
    "create_passenger_scaled_turnaround",
    # Services
    "GroundServicesManager",
    "ServiceProvider",
    "GroundEquipment",
    "EquipmentType",
    "EquipmentStatus",
    "GateAssignment",
    "create_ground_services_manager",
    "create_default_service_provider",
    # Passenger Scaling - Enums
    "BoardingMethod",
    "BoardingStrategy",
    "AircraftCategory",
    # Passenger Scaling - Data Classes
    "AircraftCapacity",
    "PassengerManifest",
    "ScaledDurations",
    # Passenger Scaling - Functions
    "get_aircraft_capacity",
    "calculate_boarding_rate",
    "calculate_deplaning_rate",
    "calculate_deplaning_time",
    "calculate_boarding_time",
    "calculate_baggage_unload_time",
    "calculate_baggage_load_time",
    "calculate_catering_time",
    "calculate_cleaning_time",
    "calculate_all_scaled_durations",
    "create_manifest",
    "estimate_passenger_count",
    # Service Coordinators
    "FuelingCoordinator",
    "BaggageCoordinator",
    "CateringCoordinator",
    "GateCoordinator",
    # Coordinator Data Classes
    "FuelPlan",
    "FuelPlanStatus",
    "LoadPlan",
    "LoadPlanStatus",
    "CateringPlan",
    "CateringLevel",
    "GateOperation",
    "JetbridgeStatus",
    # Orchestration Layer
    "GroundOperationsCoordinator",
    "TurnaroundState",
    # Factory Functions
    "create_ground_operations_coordinator",
    # Fuel Integration
    "FuelAlertLevel",
    "DepartureFuelPlan",
    "ArrivalFuelPlan",
    "FuelAwareGroundCoordinator",
    "GroundFuelImpactCalculator",
    "create_ground_fuel_coordinator",
    "create_ground_fuel_calculator",
    # Runway Exit Analysis
    "ExitType",
    "ExitSuitability",
    "RunwayExitPoint",
    "RunwayExitOption",
    "ExitAnalysisRequest",
    "ExitAnalysisResult",
    "RunwayExitAnalyzer",
    "create_runway_exit_analyzer",
    "create_sample_exits",
]
