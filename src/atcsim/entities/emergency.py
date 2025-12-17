"""
Emergency entity and related models.

Defines emergency conditions, severity levels, and aircraft emergency states
for realistic handling of abnormal situations.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum, auto
from typing import Any, Optional
from uuid import uuid4


class EmergencyType(Enum):
    """Types of aircraft emergencies."""

    # Engine/powerplant
    ENGINE_FAILURE_SINGLE = auto()  # Single engine failure (multi-engine)
    ENGINE_FAILURE_DUAL = auto()  # Dual/all engine failure
    ENGINE_FIRE = auto()  # Engine fire
    ENGINE_SHUTDOWN = auto()  # Precautionary shutdown

    # Pressurization
    PRESSURIZATION_LOSS = auto()  # Cabin depressurization
    RAPID_DECOMPRESSION = auto()  # Rapid/explosive decompression

    # Systems
    HYDRAULIC_FAILURE = auto()  # Hydraulic system failure
    HYDRAULIC_LOW = auto()  # Low hydraulic pressure/quantity
    ELECTRICAL_FAILURE = auto()  # Electrical system failure
    ELECTRICAL_SMOKE = auto()  # Electrical smoke/fire
    FLIGHT_CONTROL = auto()  # Flight control malfunction
    GEAR_MALFUNCTION = auto()  # Landing gear problem

    # Fuel
    FUEL_EMERGENCY = auto()  # Declared fuel emergency
    MINIMUM_FUEL = auto()  # Minimum fuel (advisory, not emergency)
    FUEL_LEAK = auto()  # Fuel leak
    FUEL_IMBALANCE = auto()  # Fuel imbalance

    # Medical
    MEDICAL_EMERGENCY = auto()  # Medical emergency onboard
    MEDICAL_DIVERSION = auto()  # Requesting diversion for medical

    # Security
    HIJACK = auto()  # Aircraft hijacking (squawk 7500)
    SECURITY_THREAT = auto()  # Security threat (bomb, etc.)
    UNRULY_PASSENGER = auto()  # Unruly/dangerous passenger

    # Communications
    NORDO = auto()  # Lost communications (squawk 7600)
    RADIO_FAILURE = auto()  # Partial radio failure

    # Weather/environmental
    ICING = auto()  # Severe icing encounter
    WINDSHEAR = auto()  # Windshear encounter
    TURBULENCE_SEVERE = auto()  # Severe turbulence encounter
    BIRD_STRIKE = auto()  # Bird strike

    # Structural
    STRUCTURAL_DAMAGE = auto()  # Structural damage
    CARGO_FIRE = auto()  # Cargo compartment fire
    CABIN_FIRE = auto()  # Cabin fire

    # Other
    OTHER = auto()  # Other emergency


class EmergencySeverity(Enum):
    """
    Severity level following ICAO/FAA classification.

    NORMAL -> ABNORMAL -> URGENCY (PAN-PAN) -> DISTRESS (MAYDAY)
    """

    NORMAL = auto()  # No emergency
    ABNORMAL = auto()  # Abnormal situation, monitoring
    URGENCY = auto()  # PAN-PAN - urgent situation, assistance needed
    DISTRESS = auto()  # MAYDAY - immediate assistance required


class EmergencyStatus(Enum):
    """Current status of an emergency."""

    ACTIVE = auto()  # Emergency is ongoing
    HANDLED = auto()  # Emergency is being handled
    RESOLVED = auto()  # Emergency has been resolved
    CANCELLED = auto()  # Emergency was cancelled (false alarm)


# Standard emergency squawk codes
SQUAWK_EMERGENCY = "7700"  # General emergency
SQUAWK_RADIO_FAILURE = "7600"  # Lost communications
SQUAWK_HIJACK = "7500"  # Hijacking


@dataclass
class MinimumFuelAdvisory:
    """
    Minimum fuel advisory state (NOT an emergency).

    When a pilot declares "minimum fuel", they are advising ATC that they
    cannot accept any additional delays. This is NOT an emergency declaration -
    it's an advisory that requires ATC to prioritize but does NOT give emergency
    handling.

    If the situation worsens, the pilot must explicitly declare FUEL EMERGENCY.
    """

    id: str = field(default_factory=lambda: str(uuid4()))

    # Aircraft identification
    callsign: str = ""
    aircraft_id: str = ""

    # Advisory details
    fuel_remaining_lbs: float = 0.0
    fuel_endurance_minutes: float = 0.0
    destination: str = ""  # Where the aircraft is going

    # Timing
    declared_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    cancelled_at: Optional[datetime] = None

    # Whether advisory was escalated to actual emergency
    escalated_to_emergency: bool = False
    emergency_id: Optional[str] = None  # ID of resulting emergency if escalated

    @property
    def is_active(self) -> bool:
        """Check if advisory is still active."""
        return self.cancelled_at is None and not self.escalated_to_emergency

    @property
    def fuel_endurance_hours(self) -> float:
        """Fuel endurance in hours."""
        return self.fuel_endurance_minutes / 60.0

    def cancel(self) -> None:
        """Cancel the minimum fuel advisory (situation improved)."""
        self.cancelled_at = datetime.now(timezone.utc)

    def escalate_to_emergency(self, emergency_id: str) -> None:
        """Mark that this advisory was escalated to a fuel emergency."""
        self.escalated_to_emergency = True
        self.emergency_id = emergency_id

    def generate_advisory_text(self) -> str:
        """Generate pilot advisory phraseology."""
        return (
            f"{self.callsign} MINIMUM FUEL, "
            f"{self.fuel_endurance_minutes:.0f} MINUTES FUEL REMAINING"
        )

    def __repr__(self) -> str:
        status = "ACTIVE" if self.is_active else "CANCELLED"
        if self.escalated_to_emergency:
            status = "ESCALATED"
        return f"MinimumFuelAdvisory({self.callsign} {status})"


@dataclass
class AircraftCapabilities:
    """
    Track degraded aircraft capabilities during emergency.

    Used to inform ATC of available aircraft systems.
    """

    # Engine status
    engines_operative: int = 2  # Number of operative engines
    engines_total: int = 2  # Total number of engines

    # Flight controls
    autopilot_available: bool = True
    autothrottle_available: bool = True
    flight_director_available: bool = True

    # Navigation
    gps_available: bool = True
    vor_available: bool = True
    ils_available: bool = True

    # Landing gear
    gear_normal_extension: bool = True
    gear_alternate_extension: bool = True
    antiskid_available: bool = True
    thrust_reverse_available: bool = True

    # Hydraulics
    hydraulic_systems_operative: int = 3  # Typically 3 systems
    hydraulic_systems_total: int = 3

    # Electrical
    electrical_buses_operative: list[str] = field(
        default_factory=lambda: ["AC1", "AC2", "DC1", "DC2"]
    )

    # Pressurization
    pressurization_available: bool = True
    max_altitude_ft: int = 43000  # Maximum operable altitude

    # Communication
    vhf1_available: bool = True
    vhf2_available: bool = True
    satcom_available: bool = True

    # Braking
    braking_available: bool = True
    spoilers_available: bool = True

    @property
    def engines_inoperative(self) -> int:
        """Number of inoperative engines."""
        return self.engines_total - self.engines_operative

    @property
    def is_degraded(self) -> bool:
        """Check if aircraft has any degraded capabilities."""
        return (
            self.engines_operative < self.engines_total
            or not self.autopilot_available
            or not self.gear_normal_extension
            or self.hydraulic_systems_operative < self.hydraulic_systems_total
            or not self.pressurization_available
            or not self.braking_available
        )

    def apply_engine_failure(self, engines_lost: int = 1) -> None:
        """Apply engine failure degradation."""
        self.engines_operative = max(0, self.engines_operative - engines_lost)
        if self.engines_operative == 0:
            self.autothrottle_available = False

    def apply_hydraulic_failure(self, systems_lost: int = 1) -> None:
        """Apply hydraulic failure degradation."""
        self.hydraulic_systems_operative = max(
            0, self.hydraulic_systems_operative - systems_lost
        )
        if self.hydraulic_systems_operative == 0:
            self.gear_normal_extension = False
            self.spoilers_available = False
            self.braking_available = False
            self.antiskid_available = False

    def apply_pressurization_failure(self) -> None:
        """Apply pressurization failure degradation."""
        self.pressurization_available = False
        self.max_altitude_ft = 10000  # Descent to 10,000ft required


@dataclass
class EmergencyInfo:
    """
    Information about souls on board and fuel for emergency response.

    Required information when declaring emergency.
    """

    souls_on_board: int = 0  # Total persons (crew + passengers)
    crew_count: int = 0  # Flight crew + cabin crew
    passenger_count: int = 0  # Passengers

    fuel_remaining_lbs: float = 0.0  # Fuel in pounds
    fuel_endurance_minutes: float = 0.0  # Estimated flying time remaining

    hazmat_on_board: bool = False  # Hazardous materials
    hazmat_description: str = ""  # Description of hazmat

    special_assistance_needed: bool = False  # Wheelchairs, etc.
    special_assistance_details: str = ""

    @property
    def fuel_endurance_hours(self) -> float:
        """Fuel endurance in hours."""
        return self.fuel_endurance_minutes / 60.0

    def to_atc_report(self) -> str:
        """Generate ATC report format."""
        parts = [
            f"SOULS ON BOARD {self.souls_on_board}",
            f"FUEL REMAINING {self.fuel_endurance_minutes:.0f} MINUTES",
        ]
        if self.hazmat_on_board:
            parts.append(f"HAZMAT ON BOARD {self.hazmat_description}")
        return ", ".join(parts)


@dataclass
class Emergency:
    """
    An aircraft emergency condition.

    Tracks the full lifecycle of an emergency from declaration
    through resolution.
    """

    id: str = field(default_factory=lambda: str(uuid4()))

    # Aircraft identification
    callsign: str = ""
    aircraft_id: str = ""

    # Emergency details
    emergency_type: EmergencyType = EmergencyType.OTHER
    severity: EmergencySeverity = EmergencySeverity.ABNORMAL
    status: EmergencyStatus = EmergencyStatus.ACTIVE

    # Initial severity tracking - allows any severity for initial declaration,
    # but escalation/de-escalation must be one level at a time
    initial_severity: Optional[EmergencySeverity] = None  # Set when emergency first declared

    # Description
    description: str = ""  # Pilot's description
    nature_of_emergency: str = ""  # Standardized description

    # Required information
    emergency_info: EmergencyInfo = field(default_factory=EmergencyInfo)
    capabilities: AircraftCapabilities = field(default_factory=AircraftCapabilities)

    # Intentions
    pilot_intentions: str = ""  # What pilot wants to do
    requested_runway: Optional[str] = None
    requested_approach: Optional[str] = None
    diversion_airport: Optional[str] = None

    # ATC response
    squawk_assigned: str = ""  # Emergency squawk code
    priority_handling: bool = False  # Priority over other traffic
    arff_notified: bool = False  # Fire/rescue notified
    supervisor_notified: bool = False  # ATC supervisor notified
    response_notes: str = ""  # ATC notes

    # Timing
    declared_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    resolved_at: Optional[datetime] = None
    last_updated: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    # Position at declaration
    position_lat: Optional[float] = None
    position_lon: Optional[float] = None
    altitude_ft: Optional[int] = None

    # Communication
    frequency: str = ""  # Frequency emergency declared on
    controller_position: str = ""  # Controller handling

    @property
    def is_active(self) -> bool:
        """Check if emergency is currently active."""
        return self.status == EmergencyStatus.ACTIVE

    @property
    def is_mayday(self) -> bool:
        """Check if this is a MAYDAY (distress) situation."""
        return self.severity == EmergencySeverity.DISTRESS

    @property
    def is_pan_pan(self) -> bool:
        """Check if this is a PAN-PAN (urgency) situation."""
        return self.severity == EmergencySeverity.URGENCY

    @property
    def requires_arff(self) -> bool:
        """Check if ARFF (fire/rescue) should be notified."""
        return self.emergency_type in (
            EmergencyType.ENGINE_FIRE,
            EmergencyType.ENGINE_FAILURE_DUAL,
            EmergencyType.GEAR_MALFUNCTION,
            EmergencyType.HYDRAULIC_FAILURE,
            EmergencyType.ELECTRICAL_SMOKE,
            EmergencyType.CARGO_FIRE,
            EmergencyType.CABIN_FIRE,
            EmergencyType.FUEL_LEAK,
            EmergencyType.STRUCTURAL_DAMAGE,
            EmergencyType.BIRD_STRIKE,
        ) or self.severity == EmergencySeverity.DISTRESS

    @property
    def duration_seconds(self) -> float:
        """Get emergency duration in seconds."""
        end_time = self.resolved_at or datetime.now(timezone.utc)
        return (end_time - self.declared_at).total_seconds()

    def get_recommended_squawk(self) -> str:
        """Get recommended squawk code based on emergency type."""
        if self.emergency_type == EmergencyType.HIJACK:
            return SQUAWK_HIJACK
        elif self.emergency_type in (EmergencyType.NORDO, EmergencyType.RADIO_FAILURE):
            return SQUAWK_RADIO_FAILURE
        else:
            return SQUAWK_EMERGENCY

    def escalate(self) -> bool:
        """
        Escalate emergency severity to next level (one level at a time).

        Returns:
            True if escalation succeeded, False if already at maximum severity.

        Note:
            Initial declaration can be at ANY severity level. This one-level
            constraint only applies to escalation DURING an active emergency.
        """
        if self.severity == EmergencySeverity.DISTRESS:
            return False  # Already at maximum severity
        elif self.severity == EmergencySeverity.NORMAL:
            self.severity = EmergencySeverity.ABNORMAL
        elif self.severity == EmergencySeverity.ABNORMAL:
            self.severity = EmergencySeverity.URGENCY
        elif self.severity == EmergencySeverity.URGENCY:
            self.severity = EmergencySeverity.DISTRESS
        self.last_updated = datetime.now(timezone.utc)
        return True

    def deescalate(self) -> bool:
        """
        De-escalate emergency severity (one level at a time).

        Returns:
            True if de-escalation succeeded, False if already at minimum severity.

        Note:
            This one-level constraint only applies during an active emergency.
        """
        if self.severity == EmergencySeverity.NORMAL:
            return False  # Already at minimum severity
        elif self.severity == EmergencySeverity.DISTRESS:
            self.severity = EmergencySeverity.URGENCY
        elif self.severity == EmergencySeverity.URGENCY:
            self.severity = EmergencySeverity.ABNORMAL
        elif self.severity == EmergencySeverity.ABNORMAL:
            self.severity = EmergencySeverity.NORMAL
        self.last_updated = datetime.now(timezone.utc)
        return True

    def resolve(self) -> None:
        """Mark emergency as resolved."""
        self.status = EmergencyStatus.RESOLVED
        self.resolved_at = datetime.now(timezone.utc)
        self.last_updated = datetime.now(timezone.utc)

    def cancel(self) -> None:
        """Cancel emergency (false alarm or situation resolved)."""
        self.status = EmergencyStatus.CANCELLED
        self.resolved_at = datetime.now(timezone.utc)
        self.last_updated = datetime.now(timezone.utc)

    def generate_declaration_text(self) -> str:
        """
        Generate pilot declaration phraseology.

        Returns:
            Standard emergency declaration format
        """
        prefix = "MAYDAY MAYDAY MAYDAY" if self.is_mayday else "PAN PAN PAN"

        parts = [
            prefix,
            self.callsign,
            self.nature_of_emergency or self.description,
        ]

        if self.pilot_intentions:
            parts.append(f"REQUEST {self.pilot_intentions}")

        return " ".join(parts)

    def generate_atc_acknowledgment(self) -> str:
        """
        Generate ATC acknowledgment phraseology.

        Returns:
            Standard ATC acknowledgment format
        """
        parts = [
            self.callsign,
            "ROGER",
            "MAYDAY" if self.is_mayday else "PAN PAN",
        ]

        if self.squawk_assigned:
            parts.append(f"SQUAWK {self.squawk_assigned}")

        parts.append("SAY SOULS ON BOARD AND FUEL REMAINING")

        return " ".join(parts)

    def __repr__(self) -> str:
        return (
            f"Emergency({self.callsign} {self.emergency_type.name} "
            f"severity={self.severity.name} status={self.status.name})"
        )


def create_emergency(
    callsign: str,
    emergency_type: EmergencyType,
    severity: EmergencySeverity = EmergencySeverity.URGENCY,
    description: str = "",
    souls_on_board: int = 0,
    fuel_minutes: float = 0.0,
) -> Emergency:
    """
    Create an emergency declaration.

    Note:
        Initial severity can be at ANY level - pilots may declare MAYDAY directly
        without going through ABNORMAL/URGENCY first. The one-level escalation
        constraint only applies to changes AFTER initial declaration.

    Args:
        callsign: Aircraft callsign
        emergency_type: Type of emergency
        severity: Initial severity level (can be any level)
        description: Description of the situation
        souls_on_board: Number of persons on board
        fuel_minutes: Fuel remaining in minutes

    Returns:
        Configured Emergency instance
    """
    emergency = Emergency(
        callsign=callsign,
        emergency_type=emergency_type,
        severity=severity,
        initial_severity=severity,  # Track initial declaration level
        description=description,
    )

    emergency.emergency_info.souls_on_board = souls_on_board
    emergency.emergency_info.fuel_endurance_minutes = fuel_minutes

    # Set recommended squawk
    emergency.squawk_assigned = emergency.get_recommended_squawk()

    # Set standard nature description
    emergency.nature_of_emergency = _get_nature_description(emergency_type)

    return emergency


def _get_nature_description(emergency_type: EmergencyType) -> str:
    """Get standardized nature of emergency description."""
    descriptions = {
        EmergencyType.ENGINE_FAILURE_SINGLE: "ENGINE FAILURE",
        EmergencyType.ENGINE_FAILURE_DUAL: "DUAL ENGINE FAILURE",
        EmergencyType.ENGINE_FIRE: "ENGINE FIRE",
        EmergencyType.PRESSURIZATION_LOSS: "LOSS OF CABIN PRESSURE",
        EmergencyType.RAPID_DECOMPRESSION: "RAPID DECOMPRESSION",
        EmergencyType.HYDRAULIC_FAILURE: "HYDRAULIC FAILURE",
        EmergencyType.ELECTRICAL_FAILURE: "ELECTRICAL FAILURE",
        EmergencyType.ELECTRICAL_SMOKE: "SMOKE IN COCKPIT",
        EmergencyType.FLIGHT_CONTROL: "FLIGHT CONTROL PROBLEM",
        EmergencyType.GEAR_MALFUNCTION: "LANDING GEAR PROBLEM",
        EmergencyType.FUEL_EMERGENCY: "FUEL EMERGENCY",
        EmergencyType.MINIMUM_FUEL: "MINIMUM FUEL",
        EmergencyType.MEDICAL_EMERGENCY: "MEDICAL EMERGENCY",
        EmergencyType.HIJACK: "UNLAWFUL INTERFERENCE",
        EmergencyType.NORDO: "RADIO FAILURE",
        EmergencyType.ICING: "SEVERE ICING",
        EmergencyType.WINDSHEAR: "WINDSHEAR",
        EmergencyType.BIRD_STRIKE: "BIRD STRIKE",
        EmergencyType.CARGO_FIRE: "CARGO FIRE",
        EmergencyType.CABIN_FIRE: "CABIN FIRE",
    }
    return descriptions.get(emergency_type, "EMERGENCY")


def create_fuel_emergency(
    callsign: str,
    fuel_minutes: float,
    souls_on_board: int = 0,
) -> Emergency:
    """Create a fuel emergency."""
    severity = (
        EmergencySeverity.DISTRESS
        if fuel_minutes < 30
        else EmergencySeverity.URGENCY
    )
    return create_emergency(
        callsign=callsign,
        emergency_type=EmergencyType.FUEL_EMERGENCY,
        severity=severity,
        description=f"FUEL EMERGENCY, {fuel_minutes:.0f} MINUTES FUEL REMAINING",
        souls_on_board=souls_on_board,
        fuel_minutes=fuel_minutes,
    )


def create_medical_emergency(
    callsign: str,
    description: str = "MEDICAL EMERGENCY",
    souls_on_board: int = 0,
    fuel_minutes: float = 0.0,
    diversion_requested: Optional[str] = None,
) -> Emergency:
    """Create a medical emergency."""
    emergency = create_emergency(
        callsign=callsign,
        emergency_type=EmergencyType.MEDICAL_EMERGENCY,
        severity=EmergencySeverity.URGENCY,
        description=description,
        souls_on_board=souls_on_board,
        fuel_minutes=fuel_minutes,
    )
    if diversion_requested:
        emergency.pilot_intentions = f"DIVERT TO {diversion_requested}"
        emergency.diversion_airport = diversion_requested
    return emergency


def create_engine_failure(
    callsign: str,
    engines_failed: int = 1,
    total_engines: int = 2,
    souls_on_board: int = 0,
    fuel_minutes: float = 0.0,
) -> Emergency:
    """Create an engine failure emergency."""
    if engines_failed >= total_engines:
        emergency_type = EmergencyType.ENGINE_FAILURE_DUAL
        severity = EmergencySeverity.DISTRESS
    else:
        emergency_type = EmergencyType.ENGINE_FAILURE_SINGLE
        severity = EmergencySeverity.URGENCY

    emergency = create_emergency(
        callsign=callsign,
        emergency_type=emergency_type,
        severity=severity,
        description=f"ENGINE FAILURE, {total_engines - engines_failed} ENGINE{'S' if total_engines - engines_failed > 1 else ''} REMAINING",
        souls_on_board=souls_on_board,
        fuel_minutes=fuel_minutes,
    )

    # Update capabilities
    emergency.capabilities.engines_total = total_engines
    emergency.capabilities.apply_engine_failure(engines_failed)

    return emergency


def create_nordo(
    callsign: str,
    last_known_altitude: Optional[int] = None,
) -> Emergency:
    """
    Create a NORDO (lost communications) emergency.

    Note: In real ops, the aircraft squawks 7600 and follows
    the lost comm procedures in the AIM.
    """
    emergency = Emergency(
        callsign=callsign,
        emergency_type=EmergencyType.NORDO,
        severity=EmergencySeverity.ABNORMAL,  # NORDO starts as abnormal
        initial_severity=EmergencySeverity.ABNORMAL,
        description="LOST COMMUNICATIONS",
        nature_of_emergency="RADIO FAILURE",
        squawk_assigned=SQUAWK_RADIO_FAILURE,
    )

    if last_known_altitude:
        emergency.altitude_ft = last_known_altitude

    # NORDO aircraft can't communicate, so no pilot intentions known
    emergency.pilot_intentions = "FOLLOWING LOST COMM PROCEDURES"

    return emergency


def create_minimum_fuel_advisory(
    callsign: str,
    fuel_minutes: float,
    fuel_lbs: float = 0.0,
    destination: str = "",
) -> MinimumFuelAdvisory:
    """
    Create a minimum fuel advisory.

    Note:
        MINIMUM FUEL is an ADVISORY, not an emergency. It informs ATC that
        the aircraft cannot accept any additional delays. If the situation
        worsens, the pilot must explicitly declare FUEL EMERGENCY.

    Args:
        callsign: Aircraft callsign
        fuel_minutes: Fuel remaining in minutes
        fuel_lbs: Fuel remaining in pounds (optional)
        destination: Destination airport (optional)

    Returns:
        MinimumFuelAdvisory instance
    """
    return MinimumFuelAdvisory(
        callsign=callsign,
        fuel_endurance_minutes=fuel_minutes,
        fuel_remaining_lbs=fuel_lbs,
        destination=destination,
    )
