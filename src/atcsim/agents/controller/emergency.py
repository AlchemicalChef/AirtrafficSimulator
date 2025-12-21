"""
Controller Emergency Handler.

Handles controller-side emergency response per FAA 7110.65 Chapter 10.
- Detecting and acknowledging emergencies
- Requesting souls and fuel information
- Providing vectors and clearances
- Coordinating with ARFF and supervisor
- Issuing priority landing clearances

FAA Reference:
- 7110.65 Chapter 10 (Emergency Procedures)
- 7110.65 10-1-1 (Information Requirements)
- 7110.65 10-2-1 through 10-2-7 (Emergency Assistance)
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum, auto
from typing import TYPE_CHECKING, Optional, Callable, Any

from atcsim.atc.emergency import (
    EmergencyHandler,
    EmergencyResponse,
    ResponseAction,
    ARFFNotification,
)
from atcsim.entities.emergency import (
    Emergency,
    EmergencyType,
    EmergencySeverity,
    EmergencyInfo,
    SQUAWK_EMERGENCY,
)
from atcsim.entities.clearance import Clearance, ClearanceType

if TYPE_CHECKING:
    from atcsim.entities.aircraft import Aircraft
    from atcsim.entities.clearance import ClearanceDelivery


logger = logging.getLogger(__name__)


class ControllerEmergencyPhase(Enum):
    """Phases of emergency handling from controller perspective."""

    NONE = auto()                    # No active emergency
    DETECTING = auto()               # Detected 7700 squawk
    ACKNOWLEDGING = auto()           # Acknowledging pilot declaration
    GATHERING_INFO = auto()          # Requesting souls/fuel
    COORDINATING = auto()            # Coordinating with other facilities
    VECTORING = auto()               # Providing vectors to airport
    SEQUENCING = auto()              # Sequencing for approach
    APPROACH = auto()                # On approach
    MONITORING = auto()              # Monitoring until landing
    RESOLVED = auto()                # Emergency resolved


@dataclass
class EmergencyTrafficAction:
    """Action taken for traffic management during emergency."""

    action_type: str   # "DIVERT", "HOLD", "STOP_DEPARTURES", "CLEAR_RUNWAY"
    callsign: Optional[str] = None
    details: str = ""
    taken_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


@dataclass
class ControllerEmergencyHandler:
    """
    Handles emergency situations from the controller's perspective.

    Integrates with the core EmergencyHandler for protocol compliance
    and adds controller-specific actions.

    Responsibilities:
    - Detecting emergencies (7700 squawk, MAYDAY/PAN PAN calls)
    - Following FAA 7110.65 Chapter 10 procedures
    - Issuing priority handling and clearances
    - Coordinating traffic (holds, diversions, ground stops)
    - Coordinating with emergency services
    """

    position_id: str = ""
    facility: str = ""

    # Core emergency handler (FAA procedures)
    emergency_handler: EmergencyHandler = field(
        default_factory=lambda: EmergencyHandler()
    )

    # Clearance delivery for issuing clearances
    clearance_delivery: Optional["ClearanceDelivery"] = None

    # Current state
    phase: ControllerEmergencyPhase = ControllerEmergencyPhase.NONE
    active_emergency_callsign: Optional[str] = None

    # Traffic management actions taken
    traffic_actions: list[EmergencyTrafficAction] = field(default_factory=list)
    diverted_aircraft: set[str] = field(default_factory=set)
    holding_aircraft: set[str] = field(default_factory=set)
    ground_stop_active: bool = False

    # Callbacks
    on_emergency_detected: Optional[Callable[[str, Emergency], None]] = None
    on_transmission: Optional[Callable[[str, str], None]] = None  # (position, message)
    on_traffic_action: Optional[Callable[[EmergencyTrafficAction], None]] = None
    on_clearance_issued: Optional[Callable[[str, Clearance], None]] = None

    def __post_init__(self):
        """Initialize the emergency handler with facility info."""
        self.emergency_handler.facility_id = self.facility
        self.emergency_handler.position_id = self.position_id

    def set_clearance_delivery(self, cd: "ClearanceDelivery") -> None:
        """Set the clearance delivery system."""
        self.clearance_delivery = cd

    def detect_emergency(
        self,
        aircraft: "Aircraft",
        declaration_text: Optional[str] = None,
    ) -> Optional[EmergencyResponse]:
        """
        Detect and process an emergency from an aircraft.

        This can be triggered by:
        - Squawk 7700 detection on radar
        - MAYDAY/PAN PAN radio call

        Args:
            aircraft: The aircraft with emergency
            declaration_text: Optional text from pilot's radio call

        Returns:
            EmergencyResponse with actions to take
        """
        callsign = aircraft.callsign
        squawk = aircraft.squawk_code

        # Check if already handling this emergency
        if self.emergency_handler.has_active_emergency(callsign):
            return None

        # Determine emergency type and severity from squawk/text
        emergency_type = EmergencyType.OTHER
        severity = EmergencySeverity.URGENCY

        if declaration_text:
            text_lower = declaration_text.lower()
            if "mayday" in text_lower:
                severity = EmergencySeverity.DISTRESS
            elif "pan" in text_lower:
                severity = EmergencySeverity.URGENCY

            # Try to determine type from text
            if "engine" in text_lower and "fire" in text_lower:
                emergency_type = EmergencyType.ENGINE_FIRE
            elif "engine" in text_lower:
                emergency_type = EmergencyType.ENGINE_FAILURE_SINGLE
            elif "fuel" in text_lower:
                emergency_type = EmergencyType.FUEL_EMERGENCY
            elif "medical" in text_lower:
                emergency_type = EmergencyType.MEDICAL_EMERGENCY
            elif "hydraulic" in text_lower:
                emergency_type = EmergencyType.HYDRAULIC_FAILURE
            elif "smoke" in text_lower or "fire" in text_lower:
                emergency_type = EmergencyType.ELECTRICAL_SMOKE
            elif "pressur" in text_lower:
                emergency_type = EmergencyType.PRESSURIZATION_LOSS
            elif "gear" in text_lower:
                emergency_type = EmergencyType.GEAR_MALFUNCTION

        # Create emergency record
        emergency = Emergency(
            callsign=callsign,
            emergency_type=emergency_type,
            severity=severity,
            nature_of_emergency=declaration_text or "Emergency declared",
            squawk_assigned=SQUAWK_EMERGENCY,
        )

        # Get aircraft state
        emergency.aircraft_id = aircraft.id
        emergency.position_lat = aircraft.state.position.latitude
        emergency.position_lon = aircraft.state.position.longitude
        emergency.altitude_ft = int(aircraft.state.position.altitude_msl)

        # Process through core handler
        response = self.emergency_handler.declare_emergency(emergency, aircraft)

        # Update our state
        self.phase = ControllerEmergencyPhase.ACKNOWLEDGING
        self.active_emergency_callsign = callsign

        # Generate acknowledgment transmission
        self._transmit_acknowledgment(callsign, response)

        # Notify callback
        if self.on_emergency_detected:
            self.on_emergency_detected(callsign, emergency)

        logger.warning(
            f"{self.position_id}: Emergency detected - {callsign} - "
            f"{emergency_type.name}"
        )

        return response

    def _transmit_acknowledgment(
        self,
        callsign: str,
        response: EmergencyResponse,
    ) -> None:
        """Transmit acknowledgment to pilot."""
        if self.on_transmission:
            self.on_transmission(self.position_id, response.response_text)

    def request_souls_fuel(self, callsign: str) -> str:
        """
        Request souls on board and fuel remaining from pilot.

        Per FAA 7110.65 10-2-1(c)

        Args:
            callsign: Aircraft callsign

        Returns:
            Radio transmission text
        """
        self.phase = ControllerEmergencyPhase.GATHERING_INFO

        transmission = f"{callsign}, say souls on board and fuel remaining"

        if self.on_transmission:
            self.on_transmission(self.position_id, transmission)

        return transmission

    def update_souls_fuel(
        self,
        callsign: str,
        souls: int,
        fuel_minutes: Optional[float] = None,
        fuel_lbs: Optional[float] = None,
    ) -> None:
        """
        Update emergency record with souls/fuel information.

        Args:
            callsign: Aircraft callsign
            souls: Souls on board
            fuel_minutes: Fuel remaining in minutes
            fuel_lbs: Fuel remaining in pounds
        """
        self.emergency_handler.update_emergency_info(
            callsign=callsign,
            souls_on_board=souls,
            fuel_minutes=fuel_minutes,
            fuel_lbs=fuel_lbs,
        )

        logger.info(
            f"{self.position_id}: Updated {callsign} - "
            f"SOB: {souls}, Fuel: {fuel_minutes or fuel_lbs}"
        )

    def provide_vectors(
        self,
        callsign: str,
        heading: int,
        altitude: int,
        airport: str,
        runway: str,
    ) -> str:
        """
        Provide vectors to emergency aircraft.

        Args:
            callsign: Aircraft callsign
            heading: Heading to fly
            altitude: Altitude to descend to
            airport: Destination airport
            runway: Expected runway

        Returns:
            Radio transmission text
        """
        self.phase = ControllerEmergencyPhase.VECTORING

        # Update emergency record
        self.emergency_handler.assign_runway(callsign, runway)

        # Generate transmission
        transmission = (
            f"{callsign}, fly heading {heading:03d}, descend and maintain {altitude}, "
            f"vectors {airport} runway {runway}, emergency services advised"
        )

        if self.on_transmission:
            self.on_transmission(self.position_id, transmission)

        logger.info(
            f"{self.position_id}: Vectoring {callsign} to {airport} runway {runway}"
        )

        return transmission

    def issue_approach_clearance(
        self,
        callsign: str,
        approach: str,
        runway: str,
    ) -> tuple[str, Optional[Clearance]]:
        """
        Issue approach clearance to emergency aircraft.

        Args:
            callsign: Aircraft callsign
            approach: Approach name (e.g., "ILS", "VISUAL")
            runway: Runway identifier

        Returns:
            (transmission_text, clearance) tuple
        """
        self.phase = ControllerEmergencyPhase.APPROACH

        # Create clearance
        clearance = Clearance(
            clearance_type=ClearanceType.APPROACH,
            aircraft_callsign=callsign,
            issued_by=self.position_id,
            runway=runway,
            approach=f"{approach} RUNWAY {runway}",
        )

        # Issue through clearance delivery if available
        if self.clearance_delivery:
            clearance_id, error = self.clearance_delivery.issue(
                clearance, validate=False  # Emergency bypass
            )
            if error:
                logger.error(f"Failed to issue APPROACH clearance: {error}")

        # Generate transmission
        transmission = (
            f"{callsign}, cleared {approach} approach runway {runway}, "
            f"wind calm, runway {runway} cleared to land when ready"
        )

        if self.on_transmission:
            self.on_transmission(self.position_id, transmission)

        if self.on_clearance_issued:
            self.on_clearance_issued(callsign, clearance)

        return transmission, clearance

    def issue_landing_clearance(
        self,
        callsign: str,
        runway: str,
        wind: str = "calm",
    ) -> tuple[str, Optional[Clearance]]:
        """
        Issue landing clearance to emergency aircraft.

        Args:
            callsign: Aircraft callsign
            runway: Runway identifier
            wind: Wind information

        Returns:
            (transmission_text, clearance) tuple
        """
        # Create clearance
        clearance = Clearance(
            clearance_type=ClearanceType.LAND,
            aircraft_callsign=callsign,
            issued_by=self.position_id,
            runway=runway,
        )

        # Issue through clearance delivery if available
        if self.clearance_delivery:
            clearance_id, error = self.clearance_delivery.issue(
                clearance, validate=False  # Emergency bypass
            )
            if error:
                logger.error(f"Failed to issue LAND clearance: {error}")

        # Generate transmission
        transmission = (
            f"{callsign}, wind {wind}, runway {runway}, cleared to land, "
            f"emergency equipment standing by"
        )

        if self.on_transmission:
            self.on_transmission(self.position_id, transmission)

        if self.on_clearance_issued:
            self.on_clearance_issued(callsign, clearance)

        return transmission, clearance

    def issue_priority_clearances(
        self,
        callsign: str,
        runway: str,
    ) -> None:
        """
        Issue both APPROACH and LAND clearances for emergency aircraft.

        This is the standard flow for emergency handling.

        Args:
            callsign: Aircraft callsign
            runway: Runway identifier
        """
        if not self.clearance_delivery:
            logger.warning("No clearance delivery - cannot issue clearances")
            return

        # Issue APPROACH clearance
        approach_clearance = Clearance(
            clearance_type=ClearanceType.APPROACH,
            aircraft_callsign=callsign,
            issued_by=self.position_id,
            runway=runway,
            approach=f"EMERGENCY VISUAL RUNWAY {runway}",
        )
        self.clearance_delivery.issue(approach_clearance, validate=False)

        # Issue LAND clearance
        land_clearance = Clearance(
            clearance_type=ClearanceType.LAND,
            aircraft_callsign=callsign,
            issued_by=self.position_id,
            runway=runway,
        )
        self.clearance_delivery.issue(land_clearance, validate=False)

        logger.info(f"{self.position_id}: Issued priority clearances for {callsign}")

    def divert_traffic(
        self,
        callsign: str,
        reason: str,
        heading: Optional[int] = None,
        hold_fix: Optional[str] = None,
    ) -> str:
        """
        Divert traffic to make way for emergency aircraft.

        Args:
            callsign: Aircraft to divert
            reason: Reason for diversion
            heading: New heading to fly
            hold_fix: Fix to hold at

        Returns:
            Radio transmission text
        """
        action_type = "HOLD" if hold_fix else "DIVERT"

        action = EmergencyTrafficAction(
            action_type=action_type,
            callsign=callsign,
            details=reason,
        )
        self.traffic_actions.append(action)

        if hold_fix:
            self.holding_aircraft.add(callsign)
            transmission = (
                f"{callsign}, hold at {hold_fix}, expect further clearance, "
                f"emergency traffic inbound"
            )
        elif heading:
            self.diverted_aircraft.add(callsign)
            transmission = (
                f"{callsign}, turn right heading {heading:03d}, "
                f"vectors for traffic, emergency aircraft"
            )
        else:
            transmission = f"{callsign}, standby, emergency traffic"

        if self.on_transmission:
            self.on_transmission(self.position_id, transmission)

        if self.on_traffic_action:
            self.on_traffic_action(action)

        return transmission

    def issue_ground_stop(self, airport: str, reason: str) -> str:
        """
        Issue ground stop for an airport.

        Args:
            airport: Airport identifier
            reason: Reason for ground stop

        Returns:
            Radio transmission/notification text
        """
        self.ground_stop_active = True

        action = EmergencyTrafficAction(
            action_type="STOP_DEPARTURES",
            details=f"Ground stop {airport}: {reason}",
        )
        self.traffic_actions.append(action)

        if self.on_traffic_action:
            self.on_traffic_action(action)

        logger.warning(f"{self.position_id}: Ground stop issued - {airport}")

        return f"GROUND STOP: {airport} - {reason}"

    def clear_runway(self, runway: str, reason: str) -> str:
        """
        Ensure runway is clear for emergency landing.

        Args:
            runway: Runway to clear
            reason: Reason

        Returns:
            Status message
        """
        action = EmergencyTrafficAction(
            action_type="CLEAR_RUNWAY",
            details=f"Runway {runway} cleared: {reason}",
        )
        self.traffic_actions.append(action)

        if self.on_traffic_action:
            self.on_traffic_action(action)

        return f"Runway {runway} cleared for emergency"

    def resolve_emergency(
        self,
        callsign: str,
        notes: str = "Aircraft landed safely",
    ) -> Optional[Emergency]:
        """
        Resolve an emergency after aircraft lands.

        Args:
            callsign: Aircraft callsign
            notes: Resolution notes

        Returns:
            Resolved emergency record
        """
        emergency = self.emergency_handler.resolve_emergency(callsign, notes)

        if emergency:
            self.phase = ControllerEmergencyPhase.RESOLVED
            self.active_emergency_callsign = None

            # Resume diverted traffic
            self._resume_normal_operations()

            logger.info(f"{self.position_id}: Emergency resolved - {callsign}")

        return emergency

    def _resume_normal_operations(self) -> None:
        """Resume normal operations after emergency resolved."""
        self.ground_stop_active = False
        self.diverted_aircraft.clear()
        self.holding_aircraft.clear()

    def has_active_emergency(self) -> bool:
        """Check if there's an active emergency."""
        return self.phase not in (
            ControllerEmergencyPhase.NONE,
            ControllerEmergencyPhase.RESOLVED,
        )

    def get_status(self) -> dict[str, Any]:
        """Get current emergency handling status."""
        return {
            "position_id": self.position_id,
            "phase": self.phase.name,
            "active_emergency": self.active_emergency_callsign,
            "has_emergency": self.has_active_emergency(),
            "ground_stop_active": self.ground_stop_active,
            "diverted_count": len(self.diverted_aircraft),
            "holding_count": len(self.holding_aircraft),
            "actions_taken": len(self.traffic_actions),
        }


def create_controller_emergency_handler(
    position_id: str,
    facility: str = "",
    clearance_delivery: Optional["ClearanceDelivery"] = None,
) -> ControllerEmergencyHandler:
    """Create a controller emergency handler."""
    handler = ControllerEmergencyHandler(
        position_id=position_id,
        facility=facility,
    )
    if clearance_delivery:
        handler.set_clearance_delivery(clearance_delivery)
    return handler
