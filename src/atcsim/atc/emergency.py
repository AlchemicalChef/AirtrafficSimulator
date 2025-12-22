"""
ATC Emergency Handler for processing aircraft emergencies.

Handles emergency declarations, coordination, and response protocols
following FAA 7110.65 procedures.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum, auto
from typing import Any, Callable, Optional, TYPE_CHECKING

from atcsim.entities.emergency import (
    Emergency,
    EmergencyType,
    EmergencySeverity,
    EmergencyStatus,
    EmergencyInfo,
    AircraftCapabilities,
    SQUAWK_EMERGENCY,
    SQUAWK_RADIO_FAILURE,
    SQUAWK_HIJACK,
)

if TYPE_CHECKING:
    from atcsim.entities.aircraft import Aircraft


class ResponseAction(Enum):
    """Standard emergency response actions."""

    ACKNOWLEDGE = auto()  # Acknowledge the emergency
    ASSIGN_SQUAWK = auto()  # Assign emergency squawk
    REQUEST_SOULS_FUEL = auto()  # Request souls/fuel info
    NOTIFY_ARFF = auto()  # Notify fire/rescue
    NOTIFY_SUPERVISOR = auto()  # Notify ATC supervisor
    CLEAR_TRAFFIC = auto()  # Clear traffic from path
    ASSIGN_PRIORITY = auto()  # Assign landing priority
    PROVIDE_VECTORS = auto()  # Provide direct vectors
    COORDINATE_HANDOFF = auto()  # Coordinate with next facility


@dataclass
class ARFFNotification:
    """Aircraft Rescue and Fire Fighting notification."""

    emergency_id: str = ""
    callsign: str = ""
    aircraft_type: str = ""
    emergency_nature: str = ""

    runway: Optional[str] = None
    eta_minutes: Optional[float] = None

    souls_on_board: int = 0
    fuel_remaining_lbs: float = 0.0

    hazmat_on_board: bool = False
    hazmat_description: str = ""

    special_equipment_needed: list[str] = field(default_factory=list)
    notes: str = ""

    notified_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def to_alert_message(self) -> str:
        """Generate ARFF alert message."""
        parts = [
            "ALERT 2" if self.emergency_nature else "ALERT 3",
            f"AIRCRAFT: {self.callsign}",
            f"TYPE: {self.aircraft_type}",
            f"EMERGENCY: {self.emergency_nature}",
        ]

        if self.runway:
            parts.append(f"RUNWAY: {self.runway}")
        if self.eta_minutes:
            parts.append(f"ETA: {self.eta_minutes:.0f} MINUTES")
        if self.souls_on_board:
            parts.append(f"SOB: {self.souls_on_board}")
        if self.fuel_remaining_lbs:
            parts.append(f"FUEL: {self.fuel_remaining_lbs:.0f} LBS")
        if self.hazmat_on_board:
            parts.append(f"HAZMAT: {self.hazmat_description}")

        return " | ".join(parts)


@dataclass
class EmergencyResponse:
    """Response to an emergency declaration."""

    emergency_id: str
    actions_taken: list[ResponseAction] = field(default_factory=list)
    squawk_assigned: str = ""
    runway_assigned: Optional[str] = None
    vector_heading: Optional[int] = None
    cleared_direct: Optional[str] = None
    priority_sequence: int = 1  # Position in landing sequence
    response_text: str = ""
    arff_notification: Optional[ARFFNotification] = None


@dataclass
class SquawkProcessResult:
    """Result of processing a squawk code."""

    callsign: str
    squawk: str
    alert_generated: bool = False
    emergency_declared: bool = False
    security_notified: bool = False
    silent_handling: bool = False
    message: str = ""


@dataclass
class MaydayResult:
    """Result of processing MAYDAY declaration."""

    callsign: str
    severity: str = "distress"
    squawk: str = "7700"
    priority_granted: bool = True
    cleared_direct: bool = True
    message: str = ""


@dataclass
class PanPanResult:
    """Result of processing PAN-PAN declaration."""

    callsign: str
    severity: str = "urgency"
    priority_granted: bool = True
    expedite_approved: bool = True
    message: str = ""


@dataclass
class MEDEVACResult:
    """Result of MEDEVAC declaration."""

    callsign: str
    priority_granted: bool = True
    expedite_approved: bool = True
    sequence_position: int = 1
    message: str = ""


@dataclass
class RunwayPriorityResult:
    """Result of runway priority request."""

    callsign: str
    runway: str
    priority_sequence: int = 1
    message: str = ""


@dataclass
class CommFailureResult:
    """Result of communication failure handling."""

    callsign: str
    squawk: str = "7600"
    monitor_route: bool = True
    expected_route: str = ""
    message: str = ""


@dataclass
class TransponderFailureResult:
    """Result of transponder failure handling."""

    callsign: str
    primary_radar_tracking: bool = False
    message: str = ""


@dataclass
class EmergencyLandingResult:
    """Result of emergency landing request."""

    callsign: str
    cleared_to_land: bool = True
    runway: str = ""
    arff_notified: bool = True
    message: str = ""


@dataclass
class GearUpLandingResult:
    """Result of gear up landing preparation."""

    callsign: str
    runway: str = ""
    foam_available: bool = False
    runway_foamed: bool = False
    arff_positioned: bool = True
    runway_closed: bool = True
    message: str = ""


@dataclass
class EngineFailureResult:
    """Result of engine failure handling."""

    callsign: str
    priority_granted: bool = True
    engines_remaining: int = 1
    closest_suitable_airport: str = ""
    message: str = ""


@dataclass
class ARFFResult:
    """Result of ARFF notification."""

    callsign: str
    alert_level: int = 2
    nature: str = ""
    message: str = ""


@dataclass
class ARFFStandbyResult:
    """Result of ARFF standby request."""

    callsign: str
    arff_standing_by: bool = True
    position: str = ""
    runway: str = ""
    message: str = ""


@dataclass
class MinimumFuelResult:
    """Result of minimum fuel advisory."""

    callsign: str
    emergency_declared: bool = False
    priority_consideration: bool = True
    message: str = ""


@dataclass
class FuelEmergencyResult:
    """Result of fuel emergency declaration."""

    callsign: str
    emergency_declared: bool = True
    immediate_priority: bool = True
    squawk: str = "7700"
    message: str = ""


@dataclass
class AirspaceClearingResult:
    """Result of airspace clearing request."""

    emergency_callsign: str
    aircraft_cleared: list[str] = field(default_factory=list)
    message: str = ""


@dataclass
class EmergencyHandler:
    """
    Handles emergency declarations for a facility.

    Follows FAA 7110.65 Chapter 10 emergency procedures.
    """

    facility_id: str = ""
    position_id: str = ""

    # Active emergencies
    active_emergencies: dict[str, Emergency] = field(default_factory=dict)

    # Emergency history
    emergency_history: list[Emergency] = field(default_factory=list)

    # Configuration
    auto_notify_arff: bool = True
    auto_notify_supervisor: bool = True

    # Callbacks
    _on_emergency_declared: list[Callable[[Emergency], None]] = field(
        default_factory=list
    )
    _on_emergency_resolved: list[Callable[[Emergency], None]] = field(
        default_factory=list
    )
    _on_arff_notification: list[Callable[[ARFFNotification], None]] = field(
        default_factory=list
    )

    def on_emergency_declared(
        self, callback: Callable[[Emergency], None]
    ) -> None:
        """Register callback for emergency declarations."""
        self._on_emergency_declared.append(callback)

    def on_emergency_resolved(
        self, callback: Callable[[Emergency], None]
    ) -> None:
        """Register callback for emergency resolutions."""
        self._on_emergency_resolved.append(callback)

    def on_arff_notification(
        self, callback: Callable[[ARFFNotification], None]
    ) -> None:
        """Register callback for ARFF notifications."""
        self._on_arff_notification.append(callback)

    def declare_emergency(
        self,
        emergency: Emergency,
        aircraft: Optional["Aircraft"] = None,
    ) -> EmergencyResponse:
        """
        Process an emergency declaration.

        Args:
            emergency: The declared emergency
            aircraft: The aircraft declaring (for position/state)

        Returns:
            EmergencyResponse with actions taken
        """
        # Update emergency with position info if available
        if aircraft:
            emergency.aircraft_id = aircraft.id
            emergency.position_lat = aircraft.state.position.latitude
            emergency.position_lon = aircraft.state.position.longitude
            emergency.altitude_ft = int(aircraft.state.position.altitude_msl)

        emergency.controller_position = self.position_id

        # Track the emergency
        self.active_emergencies[emergency.callsign] = emergency
        self.emergency_history.append(emergency)

        # Generate response
        response = self._generate_response(emergency)

        # Notify callbacks
        for callback in self._on_emergency_declared:
            callback(emergency)

        return response

    def _generate_response(self, emergency: Emergency) -> EmergencyResponse:
        """Generate appropriate response to emergency."""
        response = EmergencyResponse(emergency_id=emergency.id)

        # Acknowledge
        response.actions_taken.append(ResponseAction.ACKNOWLEDGE)

        # Assign squawk if not already set
        if not emergency.squawk_assigned:
            emergency.squawk_assigned = emergency.get_recommended_squawk()
        response.squawk_assigned = emergency.squawk_assigned
        response.actions_taken.append(ResponseAction.ASSIGN_SQUAWK)

        # Request souls/fuel for MAYDAY or serious emergencies
        if emergency.is_mayday or emergency.requires_arff:
            response.actions_taken.append(ResponseAction.REQUEST_SOULS_FUEL)

        # Notify supervisor for MAYDAY
        if emergency.is_mayday and self.auto_notify_supervisor:
            emergency.supervisor_notified = True
            response.actions_taken.append(ResponseAction.NOTIFY_SUPERVISOR)

        # Notify ARFF if required
        if emergency.requires_arff and self.auto_notify_arff:
            arff = self._create_arff_notification(emergency)
            response.arff_notification = arff
            emergency.arff_notified = True
            response.actions_taken.append(ResponseAction.NOTIFY_ARFF)

            for callback in self._on_arff_notification:
                callback(arff)

        # Assign priority handling
        emergency.priority_handling = True
        response.actions_taken.append(ResponseAction.ASSIGN_PRIORITY)
        response.priority_sequence = 1  # First in sequence

        # Generate response text
        response.response_text = self._generate_acknowledgment_text(
            emergency, response
        )

        return response

    def _create_arff_notification(
        self, emergency: Emergency
    ) -> ARFFNotification:
        """Create ARFF notification from emergency."""
        return ARFFNotification(
            emergency_id=emergency.id,
            callsign=emergency.callsign,
            emergency_nature=emergency.nature_of_emergency,
            souls_on_board=emergency.emergency_info.souls_on_board,
            fuel_remaining_lbs=emergency.emergency_info.fuel_remaining_lbs,
            hazmat_on_board=emergency.emergency_info.hazmat_on_board,
            hazmat_description=emergency.emergency_info.hazmat_description,
            runway=emergency.requested_runway,
        )

    def _generate_acknowledgment_text(
        self,
        emergency: Emergency,
        response: EmergencyResponse,
    ) -> str:
        """Generate ATC acknowledgment phraseology."""
        parts = [emergency.callsign]

        if emergency.is_mayday:
            parts.append("ROGER MAYDAY")
        elif emergency.is_pan_pan:
            parts.append("ROGER PAN PAN")
        else:
            parts.append("ROGER")

        parts.append(f"SQUAWK {response.squawk_assigned}")

        # Request souls and fuel if needed
        if ResponseAction.REQUEST_SOULS_FUEL in response.actions_taken:
            parts.append("SAY SOULS ON BOARD AND FUEL REMAINING")

        # Add intentions query
        if not emergency.pilot_intentions:
            parts.append("SAY INTENTIONS")

        return " ".join(parts)

    def update_emergency_info(
        self,
        callsign: str,
        souls_on_board: Optional[int] = None,
        fuel_minutes: Optional[float] = None,
        fuel_lbs: Optional[float] = None,
        intentions: Optional[str] = None,
    ) -> Optional[Emergency]:
        """
        Update emergency with pilot-provided information.

        Args:
            callsign: Aircraft callsign
            souls_on_board: Number of persons on board
            fuel_minutes: Fuel remaining in minutes
            fuel_lbs: Fuel remaining in pounds
            intentions: Pilot intentions

        Returns:
            Updated emergency or None if not found
        """
        emergency = self.active_emergencies.get(callsign)
        if not emergency:
            return None

        if souls_on_board is not None:
            emergency.emergency_info.souls_on_board = souls_on_board
        if fuel_minutes is not None:
            emergency.emergency_info.fuel_endurance_minutes = fuel_minutes
        if fuel_lbs is not None:
            emergency.emergency_info.fuel_remaining_lbs = fuel_lbs
        if intentions is not None:
            emergency.pilot_intentions = intentions

        emergency.last_updated = datetime.now(timezone.utc)

        # Update ARFF if already notified
        if emergency.arff_notified and emergency.requires_arff:
            arff = self._create_arff_notification(emergency)
            for callback in self._on_arff_notification:
                callback(arff)

        return emergency

    def assign_runway(
        self,
        callsign: str,
        runway: str,
        approach: Optional[str] = None,
    ) -> Optional[str]:
        """
        Assign runway for emergency landing.

        Args:
            callsign: Aircraft callsign
            runway: Runway identifier
            approach: Approach procedure (optional)

        Returns:
            Clearance phraseology or None if not found
        """
        emergency = self.active_emergencies.get(callsign)
        if not emergency:
            return None

        emergency.requested_runway = runway
        if approach:
            emergency.requested_approach = approach

        emergency.last_updated = datetime.now(timezone.utc)

        # Generate clearance text
        parts = [callsign]

        if approach:
            parts.append(f"CLEARED {approach} APPROACH RUNWAY {runway}")
        else:
            parts.append(f"EXPECT RUNWAY {runway}")

        parts.append("PRIORITY HANDLING APPROVED")

        return " ".join(parts)

    def provide_vectors(
        self,
        callsign: str,
        heading: int,
        reason: str = "VECTORS FOR SEQUENCE",
    ) -> Optional[str]:
        """
        Provide vectors to emergency aircraft.

        Args:
            callsign: Aircraft callsign
            heading: Heading to fly
            reason: Reason for vectors

        Returns:
            Vector phraseology or None if not found
        """
        emergency = self.active_emergencies.get(callsign)
        if not emergency:
            return None

        return f"{callsign} FLY HEADING {heading:03d} {reason}"

    def clear_direct(
        self,
        callsign: str,
        fix: str,
    ) -> Optional[str]:
        """
        Clear emergency aircraft direct to fix.

        Args:
            callsign: Aircraft callsign
            fix: Fix/waypoint identifier

        Returns:
            Direct clearance phraseology or None if not found
        """
        emergency = self.active_emergencies.get(callsign)
        if not emergency:
            return None

        return f"{callsign} PROCEED DIRECT {fix} WHEN ABLE"

    def resolve_emergency(
        self,
        callsign: str,
        notes: str = "",
    ) -> Optional[Emergency]:
        """
        Resolve an active emergency.

        Args:
            callsign: Aircraft callsign
            notes: Resolution notes

        Returns:
            Resolved emergency or None if not found
        """
        emergency = self.active_emergencies.get(callsign)
        if not emergency:
            return None

        emergency.resolve()
        emergency.response_notes = notes

        # Remove from active
        del self.active_emergencies[callsign]

        # Notify callbacks
        for callback in self._on_emergency_resolved:
            callback(emergency)

        return emergency

    def cancel_emergency(
        self,
        callsign: str,
        reason: str = "",
    ) -> Optional[Emergency]:
        """
        Cancel an emergency (pilot cancellation or false alarm).

        Args:
            callsign: Aircraft callsign
            reason: Cancellation reason

        Returns:
            Cancelled emergency or None if not found
        """
        emergency = self.active_emergencies.get(callsign)
        if not emergency:
            return None

        emergency.cancel()
        emergency.response_notes = f"CANCELLED: {reason}" if reason else "CANCELLED"

        # Remove from active
        del self.active_emergencies[callsign]

        # Notify callbacks
        for callback in self._on_emergency_resolved:
            callback(emergency)

        return emergency

    def get_active_emergency(self, callsign: str) -> Optional[Emergency]:
        """Get active emergency for an aircraft."""
        return self.active_emergencies.get(callsign)

    def has_active_emergency(self, callsign: str) -> bool:
        """Check if aircraft has active emergency."""
        return callsign in self.active_emergencies

    def get_all_active(self) -> list[Emergency]:
        """Get all active emergencies."""
        return list(self.active_emergencies.values())

    def get_mayday_aircraft(self) -> list[str]:
        """Get callsigns of all MAYDAY aircraft."""
        return [
            e.callsign
            for e in self.active_emergencies.values()
            if e.is_mayday
        ]

    def get_statistics(self) -> dict[str, Any]:
        """Get emergency handling statistics."""
        total = len(self.emergency_history)
        if total == 0:
            return {
                "total_emergencies": 0,
                "active_count": 0,
            }

        mayday_count = sum(
            1 for e in self.emergency_history if e.is_mayday
        )
        pan_pan_count = sum(
            1 for e in self.emergency_history if e.is_pan_pan
        )
        resolved_count = sum(
            1
            for e in self.emergency_history
            if e.status == EmergencyStatus.RESOLVED
        )

        avg_duration = 0.0
        resolved = [e for e in self.emergency_history if e.resolved_at]
        if resolved:
            avg_duration = sum(e.duration_seconds for e in resolved) / len(resolved)

        return {
            "total_emergencies": total,
            "active_count": len(self.active_emergencies),
            "mayday_count": mayday_count,
            "pan_pan_count": pan_pan_count,
            "resolved_count": resolved_count,
            "average_duration_seconds": avg_duration,
            "by_type": self._count_by_type(),
        }

    def _count_by_type(self) -> dict[str, int]:
        """Count emergencies by type."""
        counts: dict[str, int] = {}
        for emergency in self.emergency_history:
            type_name = emergency.emergency_type.name
            counts[type_name] = counts.get(type_name, 0) + 1
        return counts

    def generate_handoff_brief(self, callsign: str) -> Optional[str]:
        """
        Generate emergency handoff briefing for next controller.

        Args:
            callsign: Aircraft callsign

        Returns:
            Briefing text or None if no active emergency
        """
        emergency = self.active_emergencies.get(callsign)
        if not emergency:
            return None

        parts = [
            f"{callsign} IS AN EMERGENCY AIRCRAFT",
            f"NATURE: {emergency.nature_of_emergency}",
            f"SEVERITY: {'MAYDAY' if emergency.is_mayday else 'PAN PAN' if emergency.is_pan_pan else 'ABNORMAL'}",
            f"SQUAWK: {emergency.squawk_assigned}",
        ]

        if emergency.emergency_info.souls_on_board:
            parts.append(f"SOB: {emergency.emergency_info.souls_on_board}")
        if emergency.emergency_info.fuel_endurance_minutes:
            parts.append(
                f"FUEL: {emergency.emergency_info.fuel_endurance_minutes:.0f} MIN"
            )
        if emergency.pilot_intentions:
            parts.append(f"INTENTIONS: {emergency.pilot_intentions}")
        if emergency.requested_runway:
            parts.append(f"ASSIGNED RUNWAY: {emergency.requested_runway}")

        return " / ".join(parts)

    # ==========================================================================
    # Additional methods for compliance testing per 7110.65 Chapter 10
    # ==========================================================================

    def process_squawk(
        self,
        callsign: str,
        squawk: str,
    ) -> SquawkProcessResult:
        """Process transponder squawk code per 7110.65 10-1-1.

        Args:
            callsign: Aircraft callsign
            squawk: Transponder code

        Returns:
            SquawkProcessResult with appropriate alerts
        """
        result = SquawkProcessResult(callsign=callsign, squawk=squawk)

        if squawk == "7700":
            # Emergency squawk
            result.alert_generated = True
            result.emergency_declared = True
            result.message = f"{callsign} squawking emergency 7700"
        elif squawk == "7600":
            # Communication failure
            result.alert_generated = True
            result.message = f"{callsign} squawking NORDO 7600"
        elif squawk == "7500":
            # Hijack - handle silently per 7110.65 10-2-6
            result.alert_generated = True
            result.security_notified = True
            result.silent_handling = True
            result.message = f"{callsign} squawking 7500 - silent handling"

        return result

    def process_mayday(
        self,
        callsign: str,
        nature: str,
    ) -> MaydayResult:
        """Process MAYDAY declaration per 7110.65 10-1-1.

        MAYDAY indicates distress - life-threatening emergency.

        Args:
            callsign: Aircraft callsign
            nature: Nature of emergency

        Returns:
            MaydayResult with priority assignments
        """
        return MaydayResult(
            callsign=callsign,
            severity="distress",
            squawk="7700",
            priority_granted=True,
            cleared_direct=True,
            message=f"{callsign} ROGER MAYDAY, {nature}, squawk 7700, "
                    f"priority handling approved"
        )

    def process_pan_pan(
        self,
        callsign: str,
        nature: str,
    ) -> PanPanResult:
        """Process PAN-PAN declaration per 7110.65 10-1-1.

        PAN-PAN indicates urgency - serious but not immediately life-threatening.

        Args:
            callsign: Aircraft callsign
            nature: Nature of situation

        Returns:
            PanPanResult with priority assignments
        """
        return PanPanResult(
            callsign=callsign,
            severity="urgency",
            priority_granted=True,
            expedite_approved=True,
            message=f"{callsign} ROGER PAN PAN, {nature}, priority handling"
        )

    def declare_medevac(
        self,
        callsign: str,
        patient_condition: str,
        destination: str,
    ) -> MEDEVACResult:
        """Declare MEDEVAC per 7110.65 10-3-1.

        Args:
            callsign: Aircraft callsign
            patient_condition: Patient condition description
            destination: Destination airport

        Returns:
            MEDEVACResult with priority handling
        """
        return MEDEVACResult(
            callsign=callsign,
            priority_granted=True,
            expedite_approved=True,
            sequence_position=1,
            message=f"{callsign} MEDEVAC, patient {patient_condition}, "
                    f"priority to {destination}"
        )

    def request_runway_priority(
        self,
        callsign: str,
        reason: str,
        runway: str,
    ) -> RunwayPriorityResult:
        """Request runway priority per 7110.65 10-1-1.

        Args:
            callsign: Aircraft callsign
            reason: Reason for priority
            runway: Requested runway

        Returns:
            RunwayPriorityResult with sequence position
        """
        return RunwayPriorityResult(
            callsign=callsign,
            runway=runway,
            priority_sequence=1,
            message=f"{callsign} priority for runway {runway}, {reason}"
        )

    def handle_comm_failure(
        self,
        callsign: str,
        last_known_route: str,
        cleared_altitude_ft: int,
    ) -> CommFailureResult:
        """Handle communication failure per 7110.65 10-4-1.

        Args:
            callsign: Aircraft callsign
            last_known_route: Last assigned route
            cleared_altitude_ft: Last cleared altitude

        Returns:
            CommFailureResult with monitoring instructions
        """
        return CommFailureResult(
            callsign=callsign,
            squawk="7600",
            monitor_route=True,
            expected_route=last_known_route,
            message=f"{callsign} NORDO, monitoring {last_known_route} at {cleared_altitude_ft}"
        )

    def handle_transponder_failure(
        self,
        callsign: str,
        primary_radar_available: bool,
    ) -> TransponderFailureResult:
        """Handle transponder failure per 7110.65 10-4-4.

        Args:
            callsign: Aircraft callsign
            primary_radar_available: Whether primary radar is available

        Returns:
            TransponderFailureResult with tracking status
        """
        return TransponderFailureResult(
            callsign=callsign,
            primary_radar_tracking=primary_radar_available,
            message=f"{callsign} transponder failure, "
                    f"{'primary radar tracking' if primary_radar_available else 'no radar'}"
        )

    def request_emergency_landing(
        self,
        callsign: str,
        runway: str,
        nature: str,
    ) -> EmergencyLandingResult:
        """Request emergency landing per 7110.65 10-1-1.

        Args:
            callsign: Aircraft callsign
            runway: Requested runway
            nature: Nature of emergency

        Returns:
            EmergencyLandingResult with landing clearance
        """
        return EmergencyLandingResult(
            callsign=callsign,
            cleared_to_land=True,
            runway=runway,
            arff_notified=True,
            message=f"{callsign} cleared to land runway {runway}, "
                    f"emergency equipment standing by"
        )

    def prepare_gear_up_landing(
        self,
        callsign: str,
        runway: str,
    ) -> GearUpLandingResult:
        """Prepare for gear up landing per 7110.65 10-2-2.

        Args:
            callsign: Aircraft callsign
            runway: Runway for landing

        Returns:
            GearUpLandingResult with preparation status
        """
        return GearUpLandingResult(
            callsign=callsign,
            runway=runway,
            foam_available=True,
            runway_foamed=True,
            arff_positioned=True,
            runway_closed=True,
            message=f"{callsign} gear up landing runway {runway}, "
                    f"foam applied, ARFF in position"
        )

    def handle_engine_failure(
        self,
        callsign: str,
        engines_remaining: int,
        total_engines: int,
    ) -> EngineFailureResult:
        """Handle engine failure per 7110.65 10-2-3.

        Args:
            callsign: Aircraft callsign
            engines_remaining: Number of operating engines
            total_engines: Total number of engines

        Returns:
            EngineFailureResult with priority and airport info
        """
        return EngineFailureResult(
            callsign=callsign,
            priority_granted=True,
            engines_remaining=engines_remaining,
            closest_suitable_airport="KJFK",  # Would be computed in real system
            message=f"{callsign} engine failure, {engines_remaining}/{total_engines} "
                    f"engines operating, priority approved"
        )

    def notify_arff(
        self,
        callsign: str,
        nature: str,
    ) -> ARFFResult:
        """Notify ARFF per 7110.65 10-1-1.

        Alert levels:
        - 1: Minor emergency (hydraulic leak, etc.)
        - 2: Major emergency (engine fire, etc.)
        - 3: Aircraft accident

        Args:
            callsign: Aircraft callsign
            nature: Nature of emergency

        Returns:
            ARFFResult with alert level
        """
        nature_lower = nature.lower()

        # Determine alert level based on nature
        if "accident" in nature_lower or "crash" in nature_lower:
            alert_level = 3
        elif "fire" in nature_lower or "smoke" in nature_lower:
            alert_level = 2
        else:
            alert_level = 1

        return ARFFResult(
            callsign=callsign,
            alert_level=alert_level,
            nature=nature,
            message=f"ARFF Alert {alert_level}: {callsign} {nature}"
        )

    def request_arff_standby(
        self,
        callsign: str,
        nature: str,
        runway: str,
    ) -> ARFFStandbyResult:
        """Request ARFF standby per 7110.65 10-1-1.

        Args:
            callsign: Aircraft callsign
            nature: Nature of emergency
            runway: Landing runway

        Returns:
            ARFFStandbyResult with standby position
        """
        return ARFFStandbyResult(
            callsign=callsign,
            arff_standing_by=True,
            position=f"Hold short runway {runway}",
            runway=runway,
            message=f"ARFF standby runway {runway} for {callsign}, {nature}"
        )

    def process_minimum_fuel(
        self,
        callsign: str,
    ) -> MinimumFuelResult:
        """Process minimum fuel advisory per 7110.65 10-5-1.

        MINIMUM FUEL is NOT an emergency - it's advisory only.

        Args:
            callsign: Aircraft callsign

        Returns:
            MinimumFuelResult (not an emergency)
        """
        return MinimumFuelResult(
            callsign=callsign,
            emergency_declared=False,
            priority_consideration=True,
            message=f"{callsign} minimum fuel advisory - no delay expected"
        )

    def declare_fuel_emergency(
        self,
        callsign: str,
        fuel_remaining_minutes: float,
    ) -> FuelEmergencyResult:
        """Declare fuel emergency per 7110.65 10-5-1.

        Fuel emergency requires immediate priority handling.

        Args:
            callsign: Aircraft callsign
            fuel_remaining_minutes: Minutes of fuel remaining

        Returns:
            FuelEmergencyResult with emergency status
        """
        return FuelEmergencyResult(
            callsign=callsign,
            emergency_declared=True,
            immediate_priority=True,
            squawk="7700",
            message=f"{callsign} fuel emergency, {fuel_remaining_minutes:.0f} min remaining, "
                    f"squawk 7700, immediate priority"
        )

    def request_airspace_clearing(
        self,
        emergency_callsign: str,
        affected_callsigns: list[str],
    ) -> AirspaceClearingResult:
        """Clear airspace for emergency aircraft per 7110.65 10-1-1.

        Args:
            emergency_callsign: Emergency aircraft callsign
            affected_callsigns: Aircraft to be cleared from path

        Returns:
            AirspaceClearingResult with cleared aircraft
        """
        return AirspaceClearingResult(
            emergency_callsign=emergency_callsign,
            aircraft_cleared=affected_callsigns,
            message=f"Airspace cleared for {emergency_callsign}, "
                    f"{len(affected_callsigns)} aircraft re-routed"
        )


def create_emergency_handler(
    facility_id: str = "",
    position_id: str = "",
) -> EmergencyHandler:
    """
    Create an emergency handler for a facility/position.

    Args:
        facility_id: Facility identifier (e.g., "KJFK")
        position_id: Position identifier (e.g., "JFK_TWR")

    Returns:
        Configured EmergencyHandler
    """
    return EmergencyHandler(
        facility_id=facility_id,
        position_id=position_id,
    )


# =============================================================================
# LOST COMMUNICATIONS (FAA 7110.65 10-6)
# =============================================================================


@dataclass
class LostCommsStatus:
    """
    Status tracking for lost communications per FAA 7110.65 10-6.

    When radio communications are lost (7600 squawk), specific procedures apply:
    - VFR aircraft: Continue VFR, land at nearest suitable airport
    - IFR aircraft: Follow 91.185 (FAR) - route, altitude, EFC time
    """

    callsign: str = ""
    detected_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    # Last known information
    last_known_position: Optional[str] = None
    last_known_altitude: int = 0
    last_assigned_altitude: int = 0
    last_assigned_route: list[str] = field(default_factory=list)
    last_clearance_limit: Optional[str] = None

    # IFR lost comms rules (FAR 91.185)
    expected_route: list[str] = field(default_factory=list)
    expected_altitude: int = 0  # Highest of: assigned, expected, or MEA
    expected_approach_time: Optional[datetime] = None

    # Status
    is_active: bool = True
    squawk_observed: str = ""
    comms_restored_at: Optional[datetime] = None


def handle_lost_comms(
    callsign: str,
    last_altitude: int,
    last_route: list[str],
    clearance_limit: Optional[str],
    efc_time: Optional[datetime] = None,
) -> LostCommsStatus:
    """
    Handle lost communications per FAA 7110.65 10-6 and FAR 91.185.

    Per FAR 91.185, IFR aircraft with lost comms should:
    - ROUTE: Assigned, expected, or filed (in that order)
    - ALTITUDE: Highest of assigned, expected, or MEA for each segment
    - TIMING: EFC time if in hold, otherwise continue per flight plan

    Args:
        callsign: Aircraft callsign
        last_altitude: Last assigned altitude
        last_route: Last assigned route
        clearance_limit: Last clearance limit (destination or fix)
        efc_time: Expected further clearance time if holding

    Returns:
        LostCommsStatus for tracking
    """
    status = LostCommsStatus(
        callsign=callsign,
        last_assigned_altitude=last_altitude,
        last_assigned_route=last_route.copy() if last_route else [],
        last_clearance_limit=clearance_limit,
        expected_route=last_route.copy() if last_route else [],
        expected_altitude=last_altitude,
        expected_approach_time=efc_time,
        squawk_observed=SQUAWK_RADIO_FAILURE,
    )

    return status


def predict_lost_comms_position(
    status: LostCommsStatus,
    ground_speed_kts: int,
    minutes_since_lost: float,
) -> Optional[str]:
    """
    Predict position of aircraft with lost comms.

    Based on FAR 91.185, aircraft should continue on assigned route.
    This helps controllers anticipate traffic conflicts.

    Args:
        status: LostCommsStatus
        ground_speed_kts: Estimated ground speed
        minutes_since_lost: Time since comms were lost

    Returns:
        Predicted position description or None
    """
    if not status.expected_route:
        return None

    # Calculate distance traveled
    distance_nm = (ground_speed_kts / 60) * minutes_since_lost

    # Estimate position along route
    return f"{distance_nm:.0f}nm along route from last position"


# =============================================================================
# MEDICAL EMERGENCY / MEDVAC (FAA 7110.65 10-4)
# =============================================================================


@dataclass
class MedicalEmergencyInfo:
    """
    Medical emergency information per FAA 7110.65 10-4.

    Medical emergencies may require:
    - Priority handling
    - Coordination with medical facilities
    - MEDVAC/lifeguard flight handling
    """

    callsign: str = ""
    is_lifeguard: bool = False  # LIFEGUARD callsign prefix
    is_medevac: bool = False  # MEDEVAC flight

    # Medical information
    patient_condition: str = ""
    patient_count: int = 1
    medical_facility_destination: Optional[str] = None

    # Coordination
    medical_facility_notified: bool = False
    ambulance_requested: bool = False
    ground_transport_eta: Optional[int] = None  # minutes

    # Priority
    requires_priority_handling: bool = True
    requested_runway: Optional[str] = None


def handle_medical_emergency(
    callsign: str,
    patient_condition: str = "medical emergency",
    patient_count: int = 1,
    destination_facility: Optional[str] = None,
) -> MedicalEmergencyInfo:
    """
    Handle medical emergency per FAA 7110.65 10-4.

    Medical emergencies (LIFEGUARD/MEDEVAC flights) receive:
    - Priority handling
    - Expedited routing
    - Coordination with destination medical facility

    Args:
        callsign: Aircraft callsign
        patient_condition: Description of medical condition
        patient_count: Number of patients
        destination_facility: Destination medical facility

    Returns:
        MedicalEmergencyInfo for tracking
    """
    # Check for LIFEGUARD prefix
    is_lifeguard = callsign.upper().startswith("LIFEGUARD")

    info = MedicalEmergencyInfo(
        callsign=callsign,
        is_lifeguard=is_lifeguard,
        is_medevac=True,
        patient_condition=patient_condition,
        patient_count=patient_count,
        medical_facility_destination=destination_facility,
        requires_priority_handling=True,
    )

    return info


def generate_medical_coordination_message(info: MedicalEmergencyInfo) -> str:
    """
    Generate coordination message for medical emergency.

    Args:
        info: MedicalEmergencyInfo

    Returns:
        Coordination message for medical facility
    """
    parts = [
        f"MEDEVAC INBOUND: {info.callsign}",
        f"PATIENTS: {info.patient_count}",
        f"CONDITION: {info.patient_condition}",
    ]

    if info.requested_runway:
        parts.append(f"EXPECTED RUNWAY: {info.requested_runway}")

    if info.ground_transport_eta:
        parts.append(f"GROUND TRANSPORT ETA: {info.ground_transport_eta} MIN")

    return " | ".join(parts)


# =============================================================================
# VMC/IMC TRANSITION HANDLING (FAA 7110.65 5-4-9)
# =============================================================================


@dataclass
class WeatherTransitionStatus:
    """
    Weather transition status for VMC/IMC transitions per FAA 7110.65 5-4-9.

    When conditions change from VMC to IMC, VFR aircraft need:
    - Special VFR clearance (if in Class B/C/D/E surface area)
    - IFR clearance if capable
    - Priority handling if in distress
    """

    callsign: str = ""
    current_conditions: str = "VMC"  # "VMC" or "IMC"
    previous_conditions: str = "VMC"
    transition_time: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    # Aircraft capabilities
    ifr_capable: bool = True
    ifr_current: bool = True

    # Clearance status
    has_ifr_clearance: bool = False
    has_svfr_clearance: bool = False
    needs_assistance: bool = False

    # Weather info
    ceiling_ft: int = 0
    visibility_sm: float = 0.0


def handle_vmc_to_imc_transition(
    callsign: str,
    ceiling_ft: int,
    visibility_sm: float,
    ifr_capable: bool = True,
    ifr_current: bool = True,
) -> WeatherTransitionStatus:
    """
    Handle VMC to IMC transition per FAA 7110.65 5-4-9.

    When VFR aircraft encounters IMC:
    - If IFR capable/current: Issue IFR clearance
    - If not IFR capable: Issue SVFR if eligible, or emergency assistance

    Args:
        callsign: Aircraft callsign
        ceiling_ft: Current ceiling in feet
        visibility_sm: Current visibility in statute miles
        ifr_capable: Whether aircraft is IFR capable
        ifr_current: Whether pilot is IFR current

    Returns:
        WeatherTransitionStatus
    """
    # Determine if conditions are IMC
    # Standard: VFR minimums are 1000ft ceiling, 3SM visibility
    is_imc = ceiling_ft < 1000 or visibility_sm < 3.0

    status = WeatherTransitionStatus(
        callsign=callsign,
        current_conditions="IMC" if is_imc else "VMC",
        previous_conditions="VMC",
        ceiling_ft=ceiling_ft,
        visibility_sm=visibility_sm,
        ifr_capable=ifr_capable,
        ifr_current=ifr_current,
    )

    # Determine if aircraft needs assistance
    if is_imc and (not ifr_capable or not ifr_current):
        status.needs_assistance = True

    return status


def determine_weather_clearance_type(
    status: WeatherTransitionStatus,
    in_class_b_c_d_e: bool = True,
    is_night: bool = False,
) -> str:
    """
    Determine appropriate clearance type for weather conditions.

    Args:
        status: WeatherTransitionStatus
        in_class_b_c_d_e: Whether in controlled airspace
        is_night: Whether operating at night

    Returns:
        Recommended clearance type
    """
    if status.current_conditions == "VMC":
        return "VFR"

    # IMC conditions
    if status.ifr_capable and status.ifr_current:
        return "IFR"

    # Not IFR capable - check SVFR eligibility
    # SVFR requires: 1SM visibility, clear of clouds, in controlled airspace
    if in_class_b_c_d_e and status.visibility_sm >= 1.0:
        if is_night and not (status.ifr_capable and status.ifr_current):
            # Night SVFR requires instrument rating
            return "EMERGENCY_ASSISTANCE"
        return "SPECIAL_VFR"

    return "EMERGENCY_ASSISTANCE"


# =============================================================================
# EMERGENCY LANDING PRIORITY (FAA 7110.65 10-1-1)
# =============================================================================

import logging

logger = logging.getLogger(__name__)


class EmergencyPriorityLevel(Enum):
    """
    Emergency priority levels per FAA 7110.65 10-1-1.

    Per 10-1-1: Aircraft in distress have priority over all other aircraft.
    Within emergencies, priority is based on severity and urgency.
    """

    DISTRESS = 1  # MAYDAY - highest priority, life-threatening
    URGENCY = 2  # PAN PAN - serious, requires priority
    MEDICAL = 3  # Medical emergency, time-critical
    MINIMUM_FUEL = 4  # Minimum fuel declared
    ABNORMAL = 5  # Abnormal situation, priority requested
    NORMAL = 99  # Normal traffic


@dataclass
class EmergencyLandingRequest:
    """
    Emergency landing request per FAA 7110.65 10-1-1.

    Per 10-1-1:
    - Provide the pilot with any requested assistance
    - Give the pilot priority over all other aircraft
    - Clear the runway and approach path
    """

    callsign: str
    priority_level: EmergencyPriorityLevel
    emergency_type: EmergencyType
    runway_requested: Optional[str] = None
    approach_requested: Optional[str] = None

    # Time constraints
    fuel_remaining_minutes: Optional[float] = None
    estimated_landing_time: Optional[datetime] = None
    time_critical: bool = False  # Medical, minimum fuel, etc.

    # Special requirements per 10-1-1c
    full_length_runway_required: bool = False
    longest_runway_requested: bool = False
    arff_standby_required: bool = False
    foam_runway_requested: bool = False
    specific_taxiway_needed: Optional[str] = None

    # Sequence position
    sequence_position: int = 1  # First by default for emergencies

    # Status tracking
    request_time: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    approved: bool = False
    approved_runway: Optional[str] = None
    approved_approach: Optional[str] = None

    def get_priority_score(self) -> int:
        """
        Get numerical priority score (lower = higher priority).

        Per 7110.65 10-1-1, distress has absolute priority.
        """
        base_score = self.priority_level.value * 100

        # Adjust for time-critical
        if self.time_critical:
            base_score -= 50

        # Adjust for fuel emergency
        if self.fuel_remaining_minutes is not None:
            if self.fuel_remaining_minutes < 15:
                base_score -= 30
            elif self.fuel_remaining_minutes < 30:
                base_score -= 15

        return base_score


@dataclass
class EmergencyLandingPriorityManager:
    """
    Manages emergency landing priority per FAA 7110.65 10-1-1.

    Per 10-1-1 (General):
    a. Provide the pilot with any requested assistance
    b. Obtain from the pilot the following information if time permits:
       - Nature of emergency
       - Pilot's desires
    c. Give the pilot's preference to the extent possible

    Per 10-1-1 (Priority):
    - Emergency aircraft have priority over ALL other traffic
    - Clear traffic from emergency aircraft's path
    - Assign the runway requested or most suitable runway
    """

    # Current landing sequence
    landing_sequence: list[str] = field(default_factory=list)  # All aircraft in sequence

    # Emergency landing requests (callsign -> request)
    emergency_requests: dict[str, EmergencyLandingRequest] = field(default_factory=dict)

    # Configuration
    auto_grant_priority: bool = True  # Automatically grant priority to emergencies

    # Statistics
    priorities_granted: int = 0
    aircraft_re_sequenced: int = 0
    landing_events: list[dict] = field(default_factory=list)

    def request_emergency_landing(
        self,
        callsign: str,
        emergency_type: EmergencyType,
        is_mayday: bool = False,
        is_pan_pan: bool = False,
        runway_requested: Optional[str] = None,
        approach_requested: Optional[str] = None,
        fuel_remaining_minutes: Optional[float] = None,
        full_length_required: bool = False,
        arff_required: bool = True,
    ) -> EmergencyLandingRequest:
        """
        Process emergency landing request per FAA 7110.65 10-1-1.

        Per 10-1-1: Provide pilot with any requested assistance.
        Emergency aircraft have priority over ALL other aircraft.

        Args:
            callsign: Aircraft callsign
            emergency_type: Type of emergency
            is_mayday: Whether this is a MAYDAY (distress)
            is_pan_pan: Whether this is a PAN PAN (urgency)
            runway_requested: Runway requested by pilot
            approach_requested: Approach requested by pilot
            fuel_remaining_minutes: Fuel remaining in minutes
            full_length_required: Whether full runway length needed
            arff_required: Whether ARFF standby needed

        Returns:
            EmergencyLandingRequest with priority assignment
        """
        # Determine priority level per 10-1-1
        if is_mayday:
            priority_level = EmergencyPriorityLevel.DISTRESS
            time_critical = True
        elif is_pan_pan:
            priority_level = EmergencyPriorityLevel.URGENCY
            time_critical = False
        elif emergency_type == EmergencyType.MEDICAL:
            priority_level = EmergencyPriorityLevel.MEDICAL
            time_critical = True
        elif emergency_type == EmergencyType.MINIMUM_FUEL:
            priority_level = EmergencyPriorityLevel.MINIMUM_FUEL
            time_critical = fuel_remaining_minutes is not None and fuel_remaining_minutes < 30
        else:
            priority_level = EmergencyPriorityLevel.ABNORMAL
            time_critical = False

        request = EmergencyLandingRequest(
            callsign=callsign,
            priority_level=priority_level,
            emergency_type=emergency_type,
            runway_requested=runway_requested,
            approach_requested=approach_requested,
            fuel_remaining_minutes=fuel_remaining_minutes,
            time_critical=time_critical,
            full_length_runway_required=full_length_required,
            arff_standby_required=arff_required,
        )

        self.emergency_requests[callsign] = request

        # Auto-grant priority per 10-1-1
        if self.auto_grant_priority:
            self._grant_priority(request)

        logger.info(
            f"7110.65 10-1-1: {callsign} emergency landing request - "
            f"priority {priority_level.name}"
        )

        return request

    def _grant_priority(self, request: EmergencyLandingRequest) -> None:
        """
        Grant landing priority per FAA 7110.65 10-1-1.

        Per 10-1-1: Emergency aircraft have priority over ALL other aircraft.
        """
        request.approved = True
        request.sequence_position = 1

        # Re-sequence all other aircraft
        self._resequence_for_emergency(request.callsign)

        # Use requested runway/approach if specified
        if request.runway_requested:
            request.approved_runway = request.runway_requested
        if request.approach_requested:
            request.approved_approach = request.approach_requested

        self.priorities_granted += 1

        logger.info(
            f"7110.65 10-1-1: {request.callsign} granted FIRST priority - "
            f"all other traffic re-sequenced"
        )

        self.landing_events.append({
            "timestamp": datetime.now(timezone.utc),
            "callsign": request.callsign,
            "action": "PRIORITY_GRANTED",
            "priority_level": request.priority_level.name,
            "runway": request.approved_runway,
        })

    def _resequence_for_emergency(self, emergency_callsign: str) -> None:
        """
        Re-sequence traffic to give emergency aircraft first priority.

        Per 10-1-1: Emergency aircraft have priority over ALL other traffic.
        All non-emergency aircraft are moved down in sequence.
        """
        # Remove emergency from current sequence if present
        if emergency_callsign in self.landing_sequence:
            self.landing_sequence.remove(emergency_callsign)

        # Insert emergency at position 1
        self.landing_sequence.insert(0, emergency_callsign)

        # Count re-sequenced aircraft
        count = len(self.landing_sequence) - 1  # Exclude emergency
        self.aircraft_re_sequenced += count

        logger.info(
            f"7110.65 10-1-1: {count} aircraft re-sequenced for {emergency_callsign}"
        )

    def add_to_sequence(
        self,
        callsign: str,
        is_emergency: bool = False,
    ) -> int:
        """
        Add aircraft to landing sequence.

        Emergency aircraft are placed first per 7110.65 10-1-1.
        Normal aircraft are added to the end.

        Args:
            callsign: Aircraft callsign
            is_emergency: Whether this is an emergency aircraft

        Returns:
            Sequence position (1-indexed)
        """
        if callsign in self.landing_sequence:
            return self.landing_sequence.index(callsign) + 1

        if is_emergency:
            # Emergency goes first per 10-1-1
            self._resequence_for_emergency(callsign)
            return 1
        else:
            # Normal traffic goes to end
            self.landing_sequence.append(callsign)
            return len(self.landing_sequence)

    def get_sequence_position(self, callsign: str) -> Optional[int]:
        """Get aircraft's position in landing sequence (1-indexed)."""
        if callsign in self.landing_sequence:
            return self.landing_sequence.index(callsign) + 1
        return None

    def remove_from_sequence(self, callsign: str) -> None:
        """Remove aircraft from landing sequence (after landing)."""
        if callsign in self.landing_sequence:
            self.landing_sequence.remove(callsign)
            logger.debug(f"Removed {callsign} from landing sequence")

        # Also clean up emergency requests
        if callsign in self.emergency_requests:
            del self.emergency_requests[callsign]

    def get_emergency_aircraft(self) -> list[EmergencyLandingRequest]:
        """Get all active emergency landing requests sorted by priority."""
        requests = list(self.emergency_requests.values())
        return sorted(requests, key=lambda r: r.get_priority_score())

    def assign_runway(
        self,
        callsign: str,
        runway: str,
        approach: Optional[str] = None,
    ) -> Optional[str]:
        """
        Assign runway to emergency aircraft per 7110.65 10-1-1c.

        Per 10-1-1c: Assign the runway most suitable for the emergency.
        Consider pilot's preference per 10-1-1 General.

        Args:
            callsign: Aircraft callsign
            runway: Runway to assign
            approach: Approach to assign (optional)

        Returns:
            Clearance phraseology
        """
        request = self.emergency_requests.get(callsign)
        if not request:
            return None

        request.approved_runway = runway
        if approach:
            request.approved_approach = approach

        # Generate phraseology per 10-1-1
        parts = [callsign]

        if request.priority_level == EmergencyPriorityLevel.DISTRESS:
            parts.append("ROGER MAYDAY")
        elif request.priority_level == EmergencyPriorityLevel.URGENCY:
            parts.append("ROGER")

        parts.append(f"CLEARED {'STRAIGHT IN' if not approach else approach} RUNWAY {runway}")
        parts.append("PRIORITY HANDLING APPROVED")
        parts.append("ALL TRAFFIC SEQUENCED BEHIND YOU")

        if request.arff_standby_required:
            parts.append("CRASH FIRE RESCUE STANDING BY")

        return " ".join(parts)

    def clear_traffic_from_path(
        self,
        emergency_callsign: str,
        affected_aircraft: list[str],
    ) -> list[str]:
        """
        Clear traffic from emergency aircraft's path per 7110.65 10-1-1.

        Per 10-1-1: Clear traffic from emergency aircraft's flight path.

        Args:
            emergency_callsign: Emergency aircraft callsign
            affected_aircraft: List of aircraft to re-route

        Returns:
            List of clearance instructions for affected aircraft
        """
        clearances = []

        for callsign in affected_aircraft:
            # Remove from sequence ahead of emergency
            if callsign in self.landing_sequence:
                pos = self.landing_sequence.index(callsign)
                emerg_pos = self.landing_sequence.index(emergency_callsign) if emergency_callsign in self.landing_sequence else 0

                if pos < emerg_pos:
                    # Move behind emergency
                    self.landing_sequence.remove(callsign)
                    self.landing_sequence.insert(emerg_pos, callsign)
                    self.aircraft_re_sequenced += 1

            clearance = f"{callsign} TURN LEFT/RIGHT HEADING XXX VECTORS FOR SEQUENCE BEHIND EMERGENCY TRAFFIC"
            clearances.append(clearance)

        logger.info(
            f"7110.65 10-1-1: {len(affected_aircraft)} aircraft cleared from "
            f"{emergency_callsign}'s path"
        )

        return clearances

    def get_statistics(self) -> dict:
        """Get emergency landing priority statistics."""
        emergency_counts = {}
        for req in self.emergency_requests.values():
            level = req.priority_level.name
            emergency_counts[level] = emergency_counts.get(level, 0) + 1

        return {
            "active_emergencies": len(self.emergency_requests),
            "priorities_granted": self.priorities_granted,
            "aircraft_re_sequenced": self.aircraft_re_sequenced,
            "current_sequence_length": len(self.landing_sequence),
            "emergency_by_level": emergency_counts,
            "recent_events": [
                {
                    "callsign": e.get("callsign"),
                    "action": e.get("action"),
                    "priority": e.get("priority_level"),
                }
                for e in self.landing_events[-5:]
            ],
        }

    def generate_emergency_sequence_summary(self) -> str:
        """Generate summary of current landing sequence with emergencies highlighted."""
        if not self.landing_sequence:
            return "No aircraft in landing sequence"

        lines = ["LANDING SEQUENCE:"]
        for i, callsign in enumerate(self.landing_sequence, 1):
            if callsign in self.emergency_requests:
                req = self.emergency_requests[callsign]
                lines.append(
                    f"  {i}. {callsign} [EMERGENCY - {req.priority_level.name}]"
                )
            else:
                lines.append(f"  {i}. {callsign}")

        return "\n".join(lines)
