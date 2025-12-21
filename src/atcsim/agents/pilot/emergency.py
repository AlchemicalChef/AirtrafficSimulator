"""
Pilot Emergency Handler.

Handles pilot-side emergency declaration and communication per FAA regulations.
- Declaring MAYDAY/PAN PAN
- Communicating souls on board, fuel remaining
- Receiving and complying with ATC emergency instructions
- Squawking 7700

FAA Reference:
- AIM 6-3-1 through 6-3-5 (Distress and Urgency Procedures)
- 14 CFR 91.3 (Pilot in Command authority)
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum, auto
from typing import TYPE_CHECKING, Optional, Callable, Any

if TYPE_CHECKING:
    from atcsim.entities.aircraft import Aircraft


logger = logging.getLogger(__name__)


class EmergencyPhase(Enum):
    """Phases of emergency handling from pilot perspective."""

    NONE = auto()                    # No emergency
    DETECTING = auto()               # Crew detecting abnormal situation
    CHECKLIST = auto()               # Running emergency checklist
    DECLARING = auto()               # Declaring to ATC
    AWAITING_RESPONSE = auto()       # Waiting for ATC acknowledgment
    RECEIVING_VECTORS = auto()       # Receiving vectors from ATC
    APPROACH = auto()                # On approach for emergency landing
    LANDED = auto()                  # Emergency resolved (landed)


class EmergencyType(Enum):
    """Types of aircraft emergencies."""

    ENGINE_FAILURE = auto()
    ENGINE_FIRE = auto()
    FUEL_EMERGENCY = auto()
    MEDICAL = auto()
    HYDRAULIC_FAILURE = auto()
    BIRD_STRIKE = auto()
    PRESSURIZATION = auto()
    SMOKE_IN_CABIN = auto()
    GEAR_MALFUNCTION = auto()
    ELECTRICAL_FAILURE = auto()


class EmergencySeverity(Enum):
    """Emergency severity levels."""

    PAN_PAN = 1      # Urgency - serious but not immediate danger
    MAYDAY = 2       # Distress - immediate danger to aircraft/persons


@dataclass
class EmergencyDeclaration:
    """Represents a pilot emergency declaration."""

    callsign: str
    emergency_type: EmergencyType
    severity: EmergencySeverity

    # Required information per AIM 6-3-1
    nature: str = ""              # Nature of emergency
    pilot_intentions: str = ""    # Pilot intentions (land at X airport)
    souls_on_board: int = 0       # Persons on board
    fuel_remaining_lbs: float = 0.0
    fuel_remaining_minutes: float = 0.0

    # Current state
    current_altitude: int = 0     # feet
    current_heading: int = 0      # degrees
    current_position: str = ""    # Position description

    # Optional
    air_speed: int = 0
    aircraft_type: str = ""
    any_hazmat: bool = False
    hazmat_description: str = ""

    # Timing
    declared_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def get_mayday_transmission(self) -> str:
        """Generate proper MAYDAY/PAN PAN radio transmission."""
        if self.severity == EmergencySeverity.MAYDAY:
            prefix = "MAYDAY MAYDAY MAYDAY"
        else:
            prefix = "PAN PAN PAN"

        parts = [
            prefix,
            self.callsign,
            self.nature,
        ]

        if self.current_position:
            parts.append(f"position {self.current_position}")

        if self.current_altitude:
            parts.append(f"altitude {self.current_altitude}")

        if self.current_heading:
            parts.append(f"heading {self.current_heading:03d}")

        if self.pilot_intentions:
            parts.append(f"request {self.pilot_intentions}")

        if self.souls_on_board:
            parts.append(f"{self.souls_on_board} souls on board")

        if self.fuel_remaining_minutes > 0:
            parts.append(f"{int(self.fuel_remaining_minutes)} minutes fuel remaining")

        return ", ".join(parts)

    def get_souls_fuel_report(self) -> str:
        """Generate souls and fuel report response."""
        parts = [self.callsign]

        if self.souls_on_board:
            parts.append(f"{self.souls_on_board} souls on board")
        else:
            parts.append("souls on board unknown")

        if self.fuel_remaining_minutes > 0:
            parts.append(f"{int(self.fuel_remaining_minutes)} minutes fuel")
        elif self.fuel_remaining_lbs > 0:
            parts.append(f"{int(self.fuel_remaining_lbs)} pounds fuel")
        else:
            parts.append("fuel critical")

        if self.any_hazmat:
            parts.append(f"hazmat on board: {self.hazmat_description}")

        return ", ".join(parts)


@dataclass
class ATCEmergencyInstruction:
    """Instruction received from ATC during emergency."""

    callsign: str
    instruction_type: str   # "VECTORS", "ALTITUDE", "RUNWAY", "CLEARED_APPROACH", "CLEARED_LAND"

    # Instruction details
    heading: Optional[int] = None
    altitude: Optional[int] = None
    runway: Optional[str] = None
    approach: Optional[str] = None
    frequency: Optional[str] = None

    # Additional info
    emergency_services_notified: bool = False
    special_instructions: str = ""

    received_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


@dataclass
class PilotEmergencyHandler:
    """
    Handles emergency situations from the pilot's perspective.

    Responsibilities:
    - Detecting emergency conditions
    - Running appropriate checklists
    - Communicating with ATC per FAA procedures
    - Receiving and complying with ATC instructions
    - Tracking emergency resolution
    """

    callsign: str = ""
    aircraft: Optional["Aircraft"] = None

    # Current emergency state
    phase: EmergencyPhase = EmergencyPhase.NONE
    current_emergency: Optional[EmergencyDeclaration] = None

    # Communication tracking
    atc_acknowledged: bool = False
    souls_fuel_reported: bool = False
    instructions_received: list[ATCEmergencyInstruction] = field(default_factory=list)

    # Assigned by ATC
    assigned_runway: Optional[str] = None
    assigned_approach: Optional[str] = None
    assigned_heading: Optional[int] = None
    assigned_altitude: Optional[int] = None

    # Callbacks
    on_emergency_declared: Optional[Callable[[EmergencyDeclaration], None]] = None
    on_transmission: Optional[Callable[[str, str], None]] = None  # (callsign, message)
    on_squawk_change: Optional[Callable[[str], None]] = None

    def declare_emergency(
        self,
        emergency_type: EmergencyType,
        severity: EmergencySeverity,
        nature: str = "",
        intentions: str = "",
    ) -> EmergencyDeclaration:
        """
        Declare an emergency to ATC.

        This initiates the emergency communication protocol:
        1. Squawk 7700
        2. Transmit MAYDAY/PAN PAN on current frequency
        3. Provide required information

        Args:
            emergency_type: Type of emergency
            severity: MAYDAY or PAN PAN
            nature: Description of the emergency
            intentions: What the pilot wants to do (land at X airport)

        Returns:
            EmergencyDeclaration with all details
        """
        # Get aircraft state if available
        altitude = 0
        heading = 0
        fuel_lbs = 0.0

        if self.aircraft:
            altitude = int(self.aircraft.state.position.altitude_msl)
            heading = int(self.aircraft.state.heading)
            fuel_lbs = self.aircraft.state.fuel_remaining

            # Set squawk to 7700
            self.aircraft.squawk_code = "7700"
            if self.on_squawk_change:
                self.on_squawk_change("7700")

        # Calculate fuel time (rough estimate: 100 lbs/min for transport)
        fuel_minutes = fuel_lbs / 100.0 if fuel_lbs > 0 else 0

        # Create declaration
        if not nature:
            nature = self._get_nature_description(emergency_type)

        declaration = EmergencyDeclaration(
            callsign=self.callsign,
            emergency_type=emergency_type,
            severity=severity,
            nature=nature,
            pilot_intentions=intentions,
            souls_on_board=155,  # Default for transport aircraft
            fuel_remaining_lbs=fuel_lbs,
            fuel_remaining_minutes=fuel_minutes,
            current_altitude=altitude,
            current_heading=heading,
        )

        self.current_emergency = declaration
        self.phase = EmergencyPhase.DECLARING
        self.atc_acknowledged = False
        self.souls_fuel_reported = False

        # Generate and send transmission
        transmission = declaration.get_mayday_transmission()
        if self.on_transmission:
            self.on_transmission(self.callsign, transmission)

        # Notify callback
        if self.on_emergency_declared:
            self.on_emergency_declared(declaration)

        logger.warning(f"{self.callsign}: EMERGENCY DECLARED - {nature}")

        return declaration

    def _get_nature_description(self, emergency_type: EmergencyType) -> str:
        """Get standard description for emergency type."""
        descriptions = {
            EmergencyType.ENGINE_FAILURE: "engine failure",
            EmergencyType.ENGINE_FIRE: "engine fire",
            EmergencyType.FUEL_EMERGENCY: "minimum fuel emergency",
            EmergencyType.MEDICAL: "medical emergency",
            EmergencyType.HYDRAULIC_FAILURE: "hydraulic failure",
            EmergencyType.BIRD_STRIKE: "bird strike",
            EmergencyType.PRESSURIZATION: "cabin pressurization failure",
            EmergencyType.SMOKE_IN_CABIN: "smoke in cabin",
            EmergencyType.GEAR_MALFUNCTION: "landing gear malfunction",
            EmergencyType.ELECTRICAL_FAILURE: "electrical failure",
        }
        return descriptions.get(emergency_type, "emergency")

    def receive_atc_acknowledgment(self, response_text: str) -> None:
        """
        Process ATC acknowledgment of emergency.

        Args:
            response_text: ATC response text
        """
        self.atc_acknowledged = True
        self.phase = EmergencyPhase.AWAITING_RESPONSE

        logger.info(f"{self.callsign}: ATC acknowledged emergency")

    def provide_souls_fuel(self, souls: int, fuel_minutes: float) -> str:
        """
        Provide souls on board and fuel remaining to ATC.

        Args:
            souls: Number of persons on board
            fuel_minutes: Fuel remaining in minutes

        Returns:
            Radio transmission text
        """
        if self.current_emergency:
            self.current_emergency.souls_on_board = souls
            self.current_emergency.fuel_remaining_minutes = fuel_minutes

            transmission = self.current_emergency.get_souls_fuel_report()
            self.souls_fuel_reported = True

            if self.on_transmission:
                self.on_transmission(self.callsign, transmission)

            return transmission

        return f"{self.callsign}, {souls} souls, {int(fuel_minutes)} minutes fuel"

    def receive_instruction(self, instruction: ATCEmergencyInstruction) -> str:
        """
        Receive and acknowledge an ATC emergency instruction.

        Args:
            instruction: The instruction from ATC

        Returns:
            Pilot readback text
        """
        self.instructions_received.append(instruction)

        # Update assigned values
        if instruction.heading is not None:
            self.assigned_heading = instruction.heading
            if self.aircraft:
                self.aircraft.assigned_heading = instruction.heading

        if instruction.altitude is not None:
            self.assigned_altitude = instruction.altitude
            if self.aircraft:
                self.aircraft.assigned_altitude = instruction.altitude
                self.aircraft.cleared_altitude = instruction.altitude

        if instruction.runway:
            self.assigned_runway = instruction.runway
            if self.aircraft:
                self.aircraft.cleared_runway = instruction.runway

        if instruction.approach:
            self.assigned_approach = instruction.approach

        # Update phase
        if instruction.instruction_type == "VECTORS":
            self.phase = EmergencyPhase.RECEIVING_VECTORS
        elif instruction.instruction_type in ("CLEARED_APPROACH", "CLEARED_LAND"):
            self.phase = EmergencyPhase.APPROACH

        # Generate readback
        readback = self._generate_readback(instruction)

        if self.on_transmission:
            self.on_transmission(self.callsign, readback)

        logger.info(f"{self.callsign}: Received instruction - {instruction.instruction_type}")

        return readback

    def _generate_readback(self, instruction: ATCEmergencyInstruction) -> str:
        """Generate pilot readback of ATC instruction."""
        parts = []

        if instruction.heading is not None:
            parts.append(f"heading {instruction.heading:03d}")

        if instruction.altitude is not None:
            alt_fl = instruction.altitude // 100
            if instruction.altitude >= 18000:
                parts.append(f"flight level {alt_fl}")
            else:
                parts.append(f"descend maintain {instruction.altitude}")

        if instruction.runway:
            if instruction.instruction_type == "CLEARED_LAND":
                parts.append(f"cleared to land runway {instruction.runway}")
            else:
                parts.append(f"expect runway {instruction.runway}")

        if instruction.approach:
            parts.append(f"cleared {instruction.approach}")

        if instruction.frequency:
            parts.append(f"contact {instruction.frequency}")

        parts.append(self.callsign)

        return ", ".join(parts)

    def notify_landing(self) -> None:
        """Mark emergency as resolved after landing."""
        self.phase = EmergencyPhase.LANDED

        if self.current_emergency:
            logger.info(
                f"{self.callsign}: Emergency resolved - landed safely"
            )

    def cancel_emergency(self, reason: str = "") -> str:
        """
        Cancel the emergency (situation resolved).

        Args:
            reason: Reason for cancellation

        Returns:
            Radio transmission text
        """
        self.phase = EmergencyPhase.NONE
        self.current_emergency = None
        self.atc_acknowledged = False
        self.souls_fuel_reported = False

        # Reset squawk
        if self.aircraft:
            self.aircraft.squawk_code = "1200"  # VFR squawk
            if self.on_squawk_change:
                self.on_squawk_change("1200")

        transmission = f"{self.callsign}, cancel emergency"
        if reason:
            transmission += f", {reason}"

        if self.on_transmission:
            self.on_transmission(self.callsign, transmission)

        logger.info(f"{self.callsign}: Emergency cancelled - {reason}")

        return transmission

    def has_active_emergency(self) -> bool:
        """Check if there's an active emergency."""
        return self.phase not in (EmergencyPhase.NONE, EmergencyPhase.LANDED)

    def get_status(self) -> dict[str, Any]:
        """Get current emergency status."""
        return {
            "callsign": self.callsign,
            "phase": self.phase.name,
            "has_emergency": self.has_active_emergency(),
            "atc_acknowledged": self.atc_acknowledged,
            "souls_fuel_reported": self.souls_fuel_reported,
            "assigned_runway": self.assigned_runway,
            "assigned_heading": self.assigned_heading,
            "instructions_count": len(self.instructions_received),
        }


def create_emergency_handler(
    callsign: str,
    aircraft: Optional["Aircraft"] = None,
) -> PilotEmergencyHandler:
    """Create a pilot emergency handler."""
    return PilotEmergencyHandler(
        callsign=callsign,
        aircraft=aircraft,
    )
