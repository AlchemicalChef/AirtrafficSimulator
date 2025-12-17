"""Domain entities for the simulation."""

from atcsim.entities.aircraft import (
    Aircraft,
    AircraftState,
    FlightPhase,
    AircraftCategory,
    Position3D,
    Velocity3D,
)
from atcsim.entities.airport import Airport, Runway, RunwayEnd, Gate
from atcsim.entities.flight_plan import FlightPlan, FlightPlanLeg, Waypoint
from atcsim.entities.clearance import Clearance, ClearanceType
from atcsim.entities.request import (
    PilotRequest,
    RequestType,
    RequestReason,
    RequestStatus,
    RequestPriority,
    create_altitude_request,
    create_direct_request,
    create_weather_deviation_request,
    create_runway_request,
)
from atcsim.entities.emergency import (
    Emergency,
    EmergencyType,
    EmergencySeverity,
    EmergencyStatus,
    EmergencyInfo,
    AircraftCapabilities,
    create_emergency,
    create_fuel_emergency,
    create_medical_emergency,
    create_engine_failure,
    create_nordo,
    SQUAWK_EMERGENCY,
    SQUAWK_RADIO_FAILURE,
    SQUAWK_HIJACK,
)

__all__ = [
    "Aircraft",
    "AircraftState",
    "FlightPhase",
    "AircraftCategory",
    "Position3D",
    "Velocity3D",
    "Airport",
    "Runway",
    "RunwayEnd",
    "Gate",
    "FlightPlan",
    "FlightPlanLeg",
    "Waypoint",
    "Clearance",
    "ClearanceType",
    # Pilot requests
    "PilotRequest",
    "RequestType",
    "RequestReason",
    "RequestStatus",
    "RequestPriority",
    "create_altitude_request",
    "create_direct_request",
    "create_weather_deviation_request",
    "create_runway_request",
    # Emergency
    "Emergency",
    "EmergencyType",
    "EmergencySeverity",
    "EmergencyStatus",
    "EmergencyInfo",
    "AircraftCapabilities",
    "create_emergency",
    "create_fuel_emergency",
    "create_medical_emergency",
    "create_engine_failure",
    "create_nordo",
    "SQUAWK_EMERGENCY",
    "SQUAWK_RADIO_FAILURE",
    "SQUAWK_HIJACK",
]
