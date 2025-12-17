"""
Flight plan entity and related models.

Defines flight plans, waypoints, and route structures.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum, auto
from typing import Optional
from uuid import uuid4

from atcsim.entities.aircraft import Position3D


class FlightRules(Enum):
    """Flight rules for the flight plan."""

    IFR = auto()  # Instrument Flight Rules
    VFR = auto()  # Visual Flight Rules
    SVFR = auto()  # Special VFR
    DVFR = auto()  # Defense VFR


class FlightType(Enum):
    """Type of flight operation."""

    SCHEDULED = auto()  # Scheduled airline service
    CHARTER = auto()  # Charter operation
    CARGO = auto()  # Cargo flight
    GENERAL_AVIATION = auto()  # General aviation
    MILITARY = auto()  # Military operation
    FERRY = auto()  # Ferry/positioning flight
    TEST = auto()  # Test flight


class WaypointType(Enum):
    """Type of navigation waypoint."""

    AIRPORT = auto()
    VOR = auto()
    NDB = auto()
    FIX = auto()
    DME = auto()
    RNAV = auto()
    LATLON = auto()
    RUNWAY = auto()


class AltitudeConstraintType(Enum):
    """Type of altitude constraint."""

    AT = auto()  # At exactly this altitude
    AT_OR_ABOVE = auto()  # At or above
    AT_OR_BELOW = auto()  # At or below
    BETWEEN = auto()  # Between two altitudes


class LegType(Enum):
    """
    ARINC 424 path terminator types.

    These define how an aircraft transitions from one waypoint to the next.
    """

    IF = auto()  # Initial Fix
    TF = auto()  # Track to Fix
    CF = auto()  # Course to Fix
    DF = auto()  # Direct to Fix
    FA = auto()  # Fix to Altitude
    FC = auto()  # Fix to Course
    FD = auto()  # Fix to DME
    FM = auto()  # Fix to Manual
    HA = auto()  # Holding to Altitude
    HF = auto()  # Holding to Fix
    HM = auto()  # Holding to Manual
    RF = auto()  # Radius to Fix (arc)
    VA = auto()  # Vector to Altitude
    VI = auto()  # Vector to Intercept
    VM = auto()  # Vector to Manual
    CA = auto()  # Course to Altitude
    CD = auto()  # Course to DME
    CI = auto()  # Course to Intercept
    CR = auto()  # Course to Radial


@dataclass
class AltitudeConstraint:
    """Altitude constraint for a waypoint."""

    constraint_type: AltitudeConstraintType
    altitude1: int  # Primary altitude in feet
    altitude2: Optional[int] = None  # Secondary altitude for BETWEEN

    def is_satisfied(self, altitude: float) -> bool:
        """Check if the given altitude satisfies this constraint."""
        if self.constraint_type == AltitudeConstraintType.AT:
            return abs(altitude - self.altitude1) <= 100  # 100ft tolerance
        elif self.constraint_type == AltitudeConstraintType.AT_OR_ABOVE:
            return altitude >= self.altitude1 - 100
        elif self.constraint_type == AltitudeConstraintType.AT_OR_BELOW:
            return altitude <= self.altitude1 + 100
        elif self.constraint_type == AltitudeConstraintType.BETWEEN:
            return self.altitude2 is not None and (
                self.altitude2 - 100 <= altitude <= self.altitude1 + 100
            )
        return True

    def __str__(self) -> str:
        if self.constraint_type == AltitudeConstraintType.AT:
            return f"@{self.altitude1}"
        elif self.constraint_type == AltitudeConstraintType.AT_OR_ABOVE:
            return f"+{self.altitude1}"
        elif self.constraint_type == AltitudeConstraintType.AT_OR_BELOW:
            return f"-{self.altitude1}"
        elif self.constraint_type == AltitudeConstraintType.BETWEEN:
            return f"{self.altitude2}-{self.altitude1}"
        return ""


@dataclass
class SpeedConstraint:
    """Speed constraint for a waypoint."""

    constraint_type: AltitudeConstraintType  # Reuse AT/AT_OR_ABOVE/AT_OR_BELOW
    speed: int  # Knots IAS

    def is_satisfied(self, speed: float) -> bool:
        """Check if the given speed satisfies this constraint."""
        if self.constraint_type == AltitudeConstraintType.AT:
            return abs(speed - self.speed) <= 10  # 10kt tolerance
        elif self.constraint_type == AltitudeConstraintType.AT_OR_ABOVE:
            return speed >= self.speed - 10
        elif self.constraint_type == AltitudeConstraintType.AT_OR_BELOW:
            return speed <= self.speed + 10
        return True

    def __str__(self) -> str:
        if self.constraint_type == AltitudeConstraintType.AT:
            return f"@{self.speed}kt"
        elif self.constraint_type == AltitudeConstraintType.AT_OR_BELOW:
            return f"-{self.speed}kt"
        return f"{self.speed}kt"


@dataclass
class Waypoint:
    """
    A navigation waypoint.

    Can be a fix, navaid, airport, or lat/lon coordinate.
    """

    identifier: str  # "MERIT", "JFK", "40N073W"
    position: Position3D
    waypoint_type: WaypointType = WaypointType.FIX

    # Optional navaid data
    frequency: Optional[str] = None  # For VOR/NDB
    magnetic_variation: Optional[float] = None

    def distance_to(self, other: "Waypoint") -> float:
        """Calculate distance to another waypoint in nautical miles."""
        return self.position.distance_to(other.position)

    def bearing_to(self, other: "Waypoint") -> float:
        """Calculate bearing to another waypoint in degrees true."""
        return self.position.bearing_to(other.position)

    def __repr__(self) -> str:
        return f"Waypoint({self.identifier}, {self.waypoint_type.name})"


@dataclass
class FlightPlanLeg:
    """
    A single leg of a flight plan.

    Represents the path from the previous waypoint to this one.
    """

    sequence: int  # Order in the route
    waypoint: Waypoint

    # Path definition
    leg_type: LegType = LegType.TF

    # Constraints
    altitude_constraint: Optional[AltitudeConstraint] = None
    speed_constraint: Optional[SpeedConstraint] = None

    # Course guidance
    course: Optional[float] = None  # Magnetic course to fly
    turn_direction: Optional[str] = None  # "L" or "R" for required turn

    # Holding
    hold_inbound_course: Optional[float] = None
    hold_turn_direction: Optional[str] = None
    hold_leg_time: Optional[float] = None  # Minutes
    hold_leg_distance: Optional[float] = None  # NM

    # Arc data (for RF legs)
    arc_radius: Optional[float] = None  # NM
    arc_center: Optional[Position3D] = None

    # Flags
    flyover: bool = False  # Must overfly (vs fly-by)
    iaf: bool = False  # Initial Approach Fix
    faf: bool = False  # Final Approach Fix
    missed_approach_point: bool = False

    def __repr__(self) -> str:
        constraints = ""
        if self.altitude_constraint:
            constraints += f" {self.altitude_constraint}"
        if self.speed_constraint:
            constraints += f" {self.speed_constraint}"
        return f"Leg({self.sequence}: {self.waypoint.identifier}{constraints})"


@dataclass
class FlightPlan:
    """
    Complete flight plan.

    Contains the full route from departure to destination including
    all procedures and constraints.
    """

    id: str = field(default_factory=lambda: str(uuid4()))

    # Flight identification
    callsign: str = ""  # "AAL123"
    aircraft_type: str = ""  # "B738"
    flight_rules: FlightRules = FlightRules.IFR
    flight_type: FlightType = FlightType.SCHEDULED

    # Airports
    departure_airport: str = ""  # "KJFK"
    destination_airport: str = ""  # "KLAX"
    alternate_airport: Optional[str] = None  # "KONT"

    # Procedures
    sid: Optional[str] = None  # "KENNEDY2"
    sid_transition: Optional[str] = None  # "MERIT"
    star: Optional[str] = None  # "RIIVR2"
    star_transition: Optional[str] = None  # "BOTON"
    approach: Optional[str] = None  # "ILS25L"
    approach_transition: Optional[str] = None

    # Runway assignments
    departure_runway: Optional[str] = None  # "13R"
    arrival_runway: Optional[str] = None  # "25L"

    # Route
    route: list[FlightPlanLeg] = field(default_factory=list)
    route_string: str = ""  # "KJFK KENNEDY2 MERIT J80 BOTON RIIVR2 KLAX"

    # Performance
    cruise_altitude: int = 0  # Feet (e.g., 35000)
    cruise_speed: int = 0  # Knots TAS
    cruise_mach: Optional[float] = None  # Mach number (e.g., 0.78)

    # Fuel
    fuel_planned: float = 0.0  # Pounds
    fuel_minimum: float = 0.0  # Pounds (reserves)
    fuel_alternate: float = 0.0  # Pounds

    # Weights
    zero_fuel_weight: float = 0.0  # Pounds
    takeoff_weight: float = 0.0  # Pounds
    landing_weight: float = 0.0  # Pounds

    # Times (planned)
    scheduled_departure: Optional[datetime] = None
    scheduled_arrival: Optional[datetime] = None
    estimated_enroute_time: Optional[float] = None  # Minutes

    # Times (actual)
    actual_departure: Optional[datetime] = None
    actual_arrival: Optional[datetime] = None

    # Progress tracking
    current_leg_index: int = 0
    legs_completed: int = 0

    @property
    def current_leg(self) -> Optional[FlightPlanLeg]:
        """Get the current leg being flown."""
        if 0 <= self.current_leg_index < len(self.route):
            return self.route[self.current_leg_index]
        return None

    @property
    def next_leg(self) -> Optional[FlightPlanLeg]:
        """Get the next leg in the route."""
        next_idx = self.current_leg_index + 1
        if next_idx < len(self.route):
            return self.route[next_idx]
        return None

    @property
    def remaining_legs(self) -> list[FlightPlanLeg]:
        """Get all remaining legs."""
        return self.route[self.current_leg_index:]

    @property
    def total_distance(self) -> float:
        """Calculate total route distance in nautical miles."""
        if len(self.route) < 2:
            return 0.0

        total = 0.0
        for i in range(len(self.route) - 1):
            total += self.route[i].waypoint.distance_to(self.route[i + 1].waypoint)
        return total

    @property
    def remaining_distance(self) -> float:
        """Calculate remaining distance in nautical miles."""
        remaining = self.route[self.current_leg_index:]
        if len(remaining) < 2:
            return 0.0

        total = 0.0
        for i in range(len(remaining) - 1):
            total += remaining[i].waypoint.distance_to(remaining[i + 1].waypoint)
        return total

    def advance_leg(self) -> Optional[FlightPlanLeg]:
        """
        Advance to the next leg.

        Returns the new current leg, or None if route is complete.
        """
        if self.current_leg_index < len(self.route) - 1:
            self.legs_completed += 1
            self.current_leg_index += 1
            return self.current_leg
        return None

    def get_waypoint_by_id(self, identifier: str) -> Optional[Waypoint]:
        """Find a waypoint in the route by identifier."""
        for leg in self.route:
            if leg.waypoint.identifier == identifier:
                return leg.waypoint
        return None

    def get_leg_to_waypoint(self, identifier: str) -> Optional[FlightPlanLeg]:
        """Find the leg that terminates at a waypoint."""
        for leg in self.route:
            if leg.waypoint.identifier == identifier:
                return leg
        return None

    def __repr__(self) -> str:
        return (
            f"FlightPlan({self.callsign}: {self.departure_airport}-"
            f"{self.destination_airport}, {len(self.route)} legs)"
        )
