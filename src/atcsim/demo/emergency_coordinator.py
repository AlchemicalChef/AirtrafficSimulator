"""
Emergency Coordinator for ATC Simulator.

Coordinates ATC response to emergencies including:
- Traffic diversion (hold patterns, route changes)
- Runway clearing
- Priority sequencing
- Communication with affected aircraft
- Redirecting emergency aircraft towards nearest airport
- Auto-issuing landing clearances for emergency aircraft
- Lost communications handling per FAA 7110.65 10-6
- Medical emergency / MEDEVAC per FAA 7110.65 10-4
- VMC/IMC transition handling per FAA 7110.65 5-4-9
- RVR-dependent separation per FAA 7110.65 3-9/3-10
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Optional, Callable

from atcsim.entities.aircraft import FlightPhase
from atcsim.atc.emergency import (
    handle_lost_comms,
    handle_medical_emergency,
    handle_vmc_to_imc_transition,
    determine_weather_clearance_type,
    LostCommsStatus,
    MedicalEmergencyInfo,
    WeatherTransitionStatus,
)
from atcsim.atc.separation import (
    get_rvr_dependent_separation,
    get_rvr_category,
    RVRCategory,
    RVRSeparation,
)

if TYPE_CHECKING:
    from atcsim.entities.aircraft import Aircraft
    from atcsim.demo.emergency_manager import EmergencyManager, EmergencyState
    from atcsim.atc.emergency import EmergencyHandler
    from atcsim.atc.sequencing import ArrivalSequencer
    from atcsim.entities.clearance import ClearanceDelivery
    from atcsim.agents.controller.core import ControllerAgent
    from atcsim.agents.pilot.core import PilotAgent


logger = logging.getLogger(__name__)


# Airport positions for routing (lat, lon, field_elevation)
AIRPORT_POSITIONS = {
    "JFK": (40.6398, -73.7789, 13),
    "EWR": (40.6895, -74.1745, 18),
    "LGA": (40.7769, -73.8740, 21),
    "TEB": (40.8501, -74.0608, 9),
}

# Available runways at each airport (runway_id, heading, length_ft)
AIRPORT_RUNWAYS = {
    "JFK": [
        ("04L", 40, 12079),
        ("04R", 40, 8400),
        ("13L", 130, 14511),
        ("13R", 130, 14572),
        ("22L", 220, 12079),
        ("22R", 220, 8400),
        ("31L", 310, 14511),
        ("31R", 310, 14572),
    ],
    "EWR": [
        ("04L", 40, 11000),
        ("04R", 40, 10000),
        ("11", 110, 6800),
        ("22L", 220, 11000),
        ("22R", 220, 10000),
        ("29", 290, 6800),
    ],
    "LGA": [
        ("04", 40, 7001),
        ("13", 130, 7003),
        ("22", 220, 7001),
        ("31", 310, 7003),
    ],
    "TEB": [
        ("01", 10, 7000),
        ("06", 60, 6013),
        ("19", 190, 7000),
        ("24", 240, 6013),
    ],
}


# Phases where aircraft can be diverted
DIVERTABLE_PHASES = (
    FlightPhase.CRUISE,
    FlightPhase.DESCENT,
    FlightPhase.APPROACH,
)

# Phases where aircraft should enter holding
HOLDABLE_PHASES = (
    FlightPhase.APPROACH,
    FlightPhase.HOLDING,
)

# Ground phases - aircraft to be held in position
GROUND_PHASES = (
    FlightPhase.PREFLIGHT,
    FlightPhase.PUSHBACK,
    FlightPhase.TAXI_OUT,
    FlightPhase.HOLDING_SHORT,
)


@dataclass
class DivertedAircraft:
    """Tracks an aircraft that was diverted due to emergency."""

    callsign: str
    original_phase: FlightPhase
    diversion_type: str  # "HOLD", "GROUND_STOP", "EXTEND_DOWNWIND"
    diversion_time: float
    reason: str
    resume_time: Optional[float] = None


@dataclass
class ATCInstruction:
    """An instruction issued by ATC."""

    callsign: str
    instruction: str
    frequency: str = "121.5"
    timestamp: Optional[str] = None
    priority: str = "NORMAL"  # NORMAL, URGENT, EMERGENCY


@dataclass
class EmergencyCoordinator:
    """
    Coordinates ATC response to aircraft emergencies.

    Handles:
    - Detecting emergencies (via EmergencyManager)
    - Diverting traffic to clear the path
    - Issuing holding instructions
    - Ground stop coordination
    - Priority sequencing updates
    - Auto-issuing APPROACH and LAND clearances for emergencies
    """

    emergency_manager: Optional["EmergencyManager"] = None

    # Clearance delivery for issuing emergency landing clearances
    clearance_delivery: Optional["ClearanceDelivery"] = None

    # Track diverted aircraft
    diverted_aircraft: dict[str, DivertedAircraft] = field(default_factory=dict)

    # Ground-stopped aircraft
    ground_stopped: set[str] = field(default_factory=set)

    # Aircraft in holding patterns
    holding_aircraft: dict[str, str] = field(default_factory=dict)  # callsign -> fix

    # Recent ATC instructions
    instructions: list[ATCInstruction] = field(default_factory=list)

    # Configuration
    diversion_radius_nm: float = 20.0  # Divert aircraft within this radius
    holding_altitude_separation: int = 1000  # Feet between holding aircraft

    # Callbacks
    on_instruction: Optional[Callable[[ATCInstruction], None]] = None
    on_diversion: Optional[Callable[[str, str], None]] = None  # callsign, reason
    on_resume: Optional[Callable[[str], None]] = None  # callsign

    # Track which emergency aircraft have been redirected
    redirected_aircraft: set[str] = field(default_factory=set)

    # Track which emergency aircraft have received clearances
    cleared_for_landing: set[str] = field(default_factory=set)

    # Controller agent for proper ATC communication (optional)
    controller_agent: Optional["ControllerAgent"] = None

    # Pilot agents by callsign for communication (optional)
    pilot_agents: dict[str, "PilotAgent"] = field(default_factory=dict)

    # Lost communications tracking (FAA 7110.65 10-6)
    lost_comms_aircraft: dict[str, LostCommsStatus] = field(default_factory=dict)

    # Medical emergency tracking (FAA 7110.65 10-4)
    medical_emergencies: dict[str, MedicalEmergencyInfo] = field(default_factory=dict)

    # Weather transition tracking (FAA 7110.65 5-4-9)
    weather_transitions: dict[str, WeatherTransitionStatus] = field(default_factory=dict)

    # Current RVR conditions for separation (FAA 7110.65 3-9/3-10)
    current_rvr_ft: int = 6000  # Default: good visibility
    current_rvr_separation: Optional[RVRSeparation] = None

    def __post_init__(self):
        # Connect to emergency manager if provided
        if self.emergency_manager:
            self.emergency_manager.on_emergency_declared = self._on_emergency_declared
            self.emergency_manager.on_emergency_resolved = self._on_emergency_resolved

    def connect_emergency_manager(self, em: "EmergencyManager") -> None:
        """Connect to an emergency manager."""
        self.emergency_manager = em
        em.on_emergency_declared = self._on_emergency_declared
        em.on_emergency_resolved = self._on_emergency_resolved

    def _on_emergency_declared(self, callsign: str, state: "EmergencyState") -> None:
        """Handle emergency declaration - divert traffic."""
        logger.warning(f"Emergency declared: {callsign} - {state.emergency_type.name}")

        # The diversion logic is applied during update() based on aircraft positions
        # Here we just log the emergency

    def _on_emergency_resolved(self, callsign: str, state: "EmergencyState") -> None:
        """Handle emergency resolution - resume normal operations."""
        logger.info(f"Emergency resolved: {callsign}")

        # Remove from redirected tracking
        self.redirected_aircraft.discard(callsign)
        self.cleared_for_landing.discard(callsign)

        # Resume diverted aircraft
        self._resume_diverted_traffic(callsign, state.resolution_time or 0.0)

    def set_clearance_delivery(self, cd: "ClearanceDelivery") -> None:
        """Set the clearance delivery system for issuing emergency clearances."""
        self.clearance_delivery = cd

    def set_controller_agent(self, controller: "ControllerAgent") -> None:
        """
        Set the controller agent for proper ATC communication.

        When a controller agent is set, emergency handling will use proper
        radio communication protocols through the agent.

        Args:
            controller: The controller agent handling the airspace
        """
        self.controller_agent = controller
        # Also set clearance delivery from controller if available
        if hasattr(controller, '_clearance_delivery') and controller._clearance_delivery:
            self.clearance_delivery = controller._clearance_delivery

    def register_pilot_agent(self, callsign: str, pilot: "PilotAgent") -> None:
        """
        Register a pilot agent for communication.

        Args:
            callsign: Aircraft callsign
            pilot: The pilot agent for this aircraft
        """
        self.pilot_agents[callsign] = pilot

    def unregister_pilot_agent(self, callsign: str) -> None:
        """Unregister a pilot agent."""
        self.pilot_agents.pop(callsign, None)

    def _handle_emergency_with_agents(
        self,
        aircraft: "Aircraft",
        emergency_state: "EmergencyState",
        sim_time: float,
    ) -> Optional[ATCInstruction]:
        """
        Handle emergency using proper pilot/controller communication.

        This uses the agent-based communication flow:
        1. Controller detects emergency (7700 squawk)
        2. Controller acknowledges and requests souls/fuel
        3. Pilot provides souls/fuel information
        4. Controller provides vectors and clearances
        5. Pilot reads back instructions

        Args:
            aircraft: The emergency aircraft
            emergency_state: Current emergency state
            sim_time: Current simulation time

        Returns:
            ATCInstruction if one was issued
        """
        callsign = aircraft.callsign

        # Get the emergency description for communication
        nature = emergency_state.description or "emergency"

        # Use controller agent if available for proper communication
        if self.controller_agent:
            # Have controller detect and process the emergency
            ack_text = self.controller_agent.detect_emergency(
                aircraft,
                f"MAYDAY, {callsign}, {nature}",
            )

            if ack_text:
                # Create instruction record
                instruction = ATCInstruction(
                    callsign=callsign,
                    instruction=ack_text,
                    frequency="121.5",
                    timestamp=self._format_time(sim_time),
                    priority="EMERGENCY",
                )

                if self.on_instruction:
                    self.on_instruction(instruction)

                # If we have a pilot agent, have them acknowledge
                pilot = self.pilot_agents.get(callsign)
                if pilot:
                    pilot.receive_emergency_ack(ack_text)

                return instruction

        # Fall back to direct handling if no controller agent
        return self._redirect_emergency_aircraft(aircraft, sim_time)

    def _provide_vectors_with_agents(
        self,
        aircraft: "Aircraft",
        airport: str,
        runway: str,
        heading: int,
        altitude: int,
        sim_time: float,
    ) -> Optional[ATCInstruction]:
        """
        Provide vectors to emergency aircraft using proper communication.

        Args:
            aircraft: The emergency aircraft
            airport: Destination airport
            runway: Assigned runway
            heading: Heading to fly
            altitude: Altitude to maintain
            sim_time: Current simulation time

        Returns:
            ATCInstruction if one was issued
        """
        callsign = aircraft.callsign

        if self.controller_agent:
            # Have controller issue vectors
            transmission = self.controller_agent.provide_emergency_vectors(
                callsign, heading, altitude, airport, runway
            )

            # Issue clearances through controller
            self.controller_agent.issue_priority_clearances(callsign, runway)

            instruction = ATCInstruction(
                callsign=callsign,
                instruction=transmission,
                frequency="121.5",
                timestamp=self._format_time(sim_time),
                priority="EMERGENCY",
            )

            if self.on_instruction:
                self.on_instruction(instruction)

            # Have pilot read back if available
            pilot = self.pilot_agents.get(callsign)
            if pilot:
                from atcsim.agents.pilot.emergency import ATCEmergencyInstruction
                instr = ATCEmergencyInstruction(
                    callsign=callsign,
                    instruction_type="VECTORS",
                    heading=heading,
                    altitude=altitude,
                    runway=runway,
                    emergency_services_notified=True,
                )
                pilot.receive_emergency_instruction(instr)

            return instruction

        return None

    def _issue_emergency_landing_clearances(self, aircraft: "Aircraft", runway: str) -> bool:
        """
        Issue APPROACH and LAND clearances for emergency aircraft.

        Emergency aircraft get priority clearances to land immediately.
        This bypasses normal clearance validation since emergencies take priority.

        Args:
            aircraft: The emergency aircraft
            runway: The assigned runway

        Returns:
            True if clearances were issued successfully
        """
        if not self.clearance_delivery:
            logger.warning(f"No clearance delivery - cannot issue clearances for {aircraft.callsign}")
            return False

        callsign = aircraft.callsign

        # Already cleared?
        if callsign in self.cleared_for_landing:
            return True

        # Import here to avoid circular imports
        from atcsim.entities.clearance import Clearance, ClearanceType

        # Issue APPROACH clearance first (prerequisite for LAND)
        approach_clearance = Clearance(
            clearance_type=ClearanceType.APPROACH,
            aircraft_callsign=callsign,
            issued_by="EMERGENCY",
            runway=runway,
            approach=f"EMERGENCY VISUAL RUNWAY {runway}",
        )
        approach_id, approach_error = self.clearance_delivery.issue(
            approach_clearance, validate=False  # Bypass validation for emergency
        )

        if not approach_id:
            logger.error(f"Failed to issue APPROACH clearance for {callsign}: {approach_error}")
            return False

        # Issue LAND clearance
        land_clearance = Clearance(
            clearance_type=ClearanceType.LAND,
            aircraft_callsign=callsign,
            issued_by="EMERGENCY",
            runway=runway,
        )
        land_id, land_error = self.clearance_delivery.issue(
            land_clearance, validate=False  # Bypass validation for emergency
        )

        if not land_id:
            logger.error(f"Failed to issue LAND clearance for {callsign}: {land_error}")
            return False

        # Mark as cleared
        self.cleared_for_landing.add(callsign)
        logger.info(f"Issued emergency APPROACH and LAND clearances for {callsign} runway {runway}")
        return True

    def _find_nearest_airport(self, aircraft: "Aircraft") -> tuple[str, float, float]:
        """
        Find the nearest airport and calculate bearing to it.

        Returns:
            (airport_code, bearing, distance_nm)
        """
        ac_lat = aircraft.state.position.latitude
        ac_lon = aircraft.state.position.longitude

        nearest_airport = "JFK"
        min_distance = float('inf')
        bearing = 0.0

        for airport, (apt_lat, apt_lon, elev) in AIRPORT_POSITIONS.items():
            # Calculate distance (simplified)
            lat_diff = apt_lat - ac_lat
            lon_diff = apt_lon - ac_lon
            lat_nm = lat_diff * 60.0
            lon_nm = lon_diff * 60.0 * math.cos(math.radians(ac_lat))
            distance = math.sqrt(lat_nm**2 + lon_nm**2)

            if distance < min_distance:
                min_distance = distance
                nearest_airport = airport

                # Calculate bearing to airport
                bearing = math.degrees(math.atan2(lon_nm, lat_nm))
                if bearing < 0:
                    bearing += 360

        return nearest_airport, bearing, min_distance

    def _select_best_runway(
        self,
        airport: str,
        approach_heading: float,
    ) -> tuple[str, float]:
        """
        Select the best runway for emergency landing based on approach direction.

        Prefers:
        1. Runway most aligned with approach heading (minimal turn required)
        2. Longer runways (more margin for emergency)

        Args:
            airport: Airport code
            approach_heading: Current heading towards airport

        Returns:
            (runway_id, runway_heading)
        """
        runways = AIRPORT_RUNWAYS.get(airport, [])
        if not runways:
            return ("01", 10)  # Fallback

        best_runway = runways[0]
        best_score = float('-inf')

        for runway_id, rwy_heading, length_ft in runways:
            # Calculate heading difference (how much turn needed)
            heading_diff = abs(approach_heading - rwy_heading)
            if heading_diff > 180:
                heading_diff = 360 - heading_diff

            # Score: prefer aligned runways (low heading diff) and longer runways
            # Alignment is most important (0-180 scale inverted)
            # Length bonus: 1 point per 1000ft over 6000ft
            alignment_score = 180 - heading_diff  # 180 = perfect, 0 = opposite direction
            length_bonus = max(0, (length_ft - 6000) / 1000)

            score = alignment_score * 2 + length_bonus

            if score > best_score:
                best_score = score
                best_runway = (runway_id, rwy_heading, length_ft)

        return best_runway[0], best_runway[1]

    def _redirect_emergency_aircraft(
        self,
        aircraft: "Aircraft",
        sim_time: float,
    ) -> Optional[ATCInstruction]:
        """
        Redirect an emergency aircraft towards the nearest airport.

        Dynamically selects the best runway based on approach direction.
        Sets the aircraft's assigned_heading and assigned_altitude.
        """
        callsign = aircraft.callsign

        # Only redirect once
        if callsign in self.redirected_aircraft:
            return None

        # Find nearest airport
        airport, bearing, distance = self._find_nearest_airport(aircraft)

        # Select best runway based on approach heading
        runway_id, runway_heading = self._select_best_runway(airport, bearing)

        # Set aircraft heading towards airport
        aircraft.assigned_heading = bearing

        # Set appropriate altitude for approach
        current_alt = aircraft.state.position.altitude_msl
        if distance > 15:
            # Far out - descend to approach altitude
            target_alt = 6000
        elif distance > 8:
            # Getting closer - lower
            target_alt = 3000
        else:
            # Close - pattern altitude
            target_alt = 2000

        # Only descend, don't climb
        if target_alt < current_alt:
            aircraft.assigned_altitude = target_alt
            aircraft.cleared_altitude = target_alt

        # Set cleared runway (dynamically selected)
        aircraft.cleared_runway = runway_id

        # Issue APPROACH and LAND clearances for emergency aircraft
        self._issue_emergency_landing_clearances(aircraft, runway_id)

        # Mark as redirected
        self.redirected_aircraft.add(callsign)

        # Create instruction
        timestamp = self._format_time(sim_time)
        instruction = ATCInstruction(
            callsign=callsign,
            instruction=f"fly heading {int(bearing):03d}, vectors {airport} runway {runway_id}, descend and maintain {target_alt}, cleared to land",
            frequency="121.5",
            timestamp=timestamp,
            priority="EMERGENCY",
        )

        if self.on_instruction:
            self.on_instruction(instruction)

        logger.info(f"Redirected {callsign} to {airport} runway {runway_id}, heading {int(bearing):03d}")
        return instruction

    def _update_emergency_tracking(self, aircraft: "Aircraft") -> None:
        """
        Continuously update heading for emergency aircraft approaching airport.

        Adjusts heading to track towards the airport as the aircraft moves.
        Dynamically updates runway assignment based on approach direction.
        Sets proper descent profile to enable landing (need <=100ft at 0.5nm).
        """
        # Only update if still airborne
        if aircraft.phase.is_on_ground:
            return

        # Find nearest airport and update heading
        airport, bearing, distance = self._find_nearest_airport(aircraft)

        # Update heading to track to airport
        aircraft.assigned_heading = bearing

        # Update altitude based on distance - need to get down to landing altitude
        # Flight progression requires: altitude <= 100ft AND distance <= 0.5nm
        current_alt = aircraft.state.position.altitude_msl
        if distance > 15:
            target_alt = 6000
        elif distance > 8:
            target_alt = 3000
        elif distance > 5:
            target_alt = 2000
        elif distance > 3:
            target_alt = 1500
        elif distance > 2:
            target_alt = 1000
        elif distance > 1:
            # Short final - set up for landing
            target_alt = 500

            # Select best runway and align with it
            runway_id, runway_heading = self._select_best_runway(airport, bearing)
            aircraft.assigned_heading = runway_heading
            aircraft.cleared_runway = runway_id

            # Ensure clearances are issued
            self._issue_emergency_landing_clearances(aircraft, runway_id)
        elif distance > 0.5:
            # Very short final - 200ft pattern
            target_alt = 200
            runway_id, runway_heading = self._select_best_runway(airport, bearing)
            aircraft.assigned_heading = runway_heading
        else:
            # At threshold - touchdown altitude (field elevation ~20ft)
            target_alt = 50
            runway_id, runway_heading = self._select_best_runway(airport, bearing)
            aircraft.assigned_heading = runway_heading

        # Always descend toward target (critical for landing)
        if target_alt < current_alt:
            aircraft.assigned_altitude = target_alt
            aircraft.cleared_altitude = target_alt

    def update(
        self,
        sim_time: float,
        aircraft_list: list["Aircraft"],
        emergency_aircraft: Optional["Aircraft"] = None,
    ) -> list[ATCInstruction]:
        """
        Update emergency coordination.

        Args:
            sim_time: Current simulation time
            aircraft_list: All aircraft in simulation
            emergency_aircraft: The aircraft with emergency (if any)

        Returns:
            List of ATC instructions issued this update
        """
        new_instructions: list[ATCInstruction] = []

        if not self.emergency_manager:
            return new_instructions

        # Get active emergencies
        active_emergencies = self.emergency_manager.get_active_emergencies()
        if not active_emergencies:
            return new_instructions

        # For each emergency, check if we need to divert traffic
        for em_state in active_emergencies:
            em_aircraft = next(
                (ac for ac in aircraft_list if ac.callsign == em_state.callsign),
                None
            )
            if not em_aircraft:
                continue

            # Find aircraft that need to be diverted
            instructions = self._coordinate_traffic(
                sim_time, em_aircraft, em_state, aircraft_list
            )
            new_instructions.extend(instructions)

        # Store instructions
        self.instructions.extend(new_instructions)
        if len(self.instructions) > 100:
            self.instructions = self.instructions[-100:]

        return new_instructions

    def _coordinate_traffic(
        self,
        sim_time: float,
        em_aircraft: "Aircraft",
        em_state: "EmergencyState",
        aircraft_list: list["Aircraft"],
    ) -> list[ATCInstruction]:
        """Coordinate traffic around emergency aircraft."""
        instructions: list[ATCInstruction] = []
        em_pos = em_aircraft.state.position
        timestamp = self._format_time(sim_time)

        # First, redirect the emergency aircraft towards nearest airport
        redirect_instruction = self._redirect_emergency_aircraft(em_aircraft, sim_time)
        if redirect_instruction:
            instructions.append(redirect_instruction)

        # Continuously update heading for emergency aircraft already redirected
        if em_aircraft.callsign in self.redirected_aircraft:
            self._update_emergency_tracking(em_aircraft)

        for aircraft in aircraft_list:
            if aircraft.callsign == em_aircraft.callsign:
                continue  # Skip the emergency aircraft itself

            # Already diverted?
            if aircraft.callsign in self.diverted_aircraft:
                continue

            # Check if aircraft is in conflict path
            if self._is_in_conflict_path(aircraft, em_aircraft):
                instruction = self._divert_aircraft(
                    aircraft, em_aircraft, sim_time, timestamp
                )
                if instruction:
                    instructions.append(instruction)

            # Ground stop departures at same airport
            if self._should_ground_stop(aircraft, em_aircraft):
                instruction = self._issue_ground_stop(aircraft, sim_time, timestamp)
                if instruction:
                    instructions.append(instruction)

        return instructions

    def _is_in_conflict_path(
        self,
        aircraft: "Aircraft",
        em_aircraft: "Aircraft",
    ) -> bool:
        """Check if aircraft is in the emergency aircraft's path."""
        import math

        ac_pos = aircraft.state.position
        em_pos = em_aircraft.state.position

        # Calculate distance
        lat_diff = ac_pos.latitude - em_pos.latitude
        lon_diff = ac_pos.longitude - em_pos.longitude
        # Approximate: 1 degree lat ≈ 60nm, 1 degree lon ≈ 60nm * cos(lat)
        lat_nm = lat_diff * 60.0
        lon_nm = lon_diff * 60.0 * math.cos(math.radians(em_pos.latitude))
        distance = math.sqrt(lat_nm**2 + lon_nm**2)

        # Check if within diversion radius
        if distance > self.diversion_radius_nm:
            return False

        # Check altitude conflict (within 2000 feet)
        alt_diff = abs(ac_pos.altitude_msl - em_pos.altitude_msl)
        if alt_diff > 2000:
            return False

        # Check if on approach to same runway
        if (aircraft.cleared_runway == em_aircraft.cleared_runway and
            aircraft.cleared_runway is not None):
            return True

        # Check if in approach or final phases converging on same area
        if aircraft.phase in (FlightPhase.APPROACH, FlightPhase.FINAL_APPROACH):
            if em_aircraft.phase in (FlightPhase.APPROACH, FlightPhase.FINAL_APPROACH):
                return True

        return False

    def _should_ground_stop(
        self,
        aircraft: "Aircraft",
        em_aircraft: "Aircraft",
    ) -> bool:
        """Check if aircraft should be ground-stopped."""
        # Only ground stop aircraft on the ground
        if aircraft.phase not in GROUND_PHASES:
            return False

        # Already ground stopped?
        if aircraft.callsign in self.ground_stopped:
            return False

        # Ground stop if emergency is landing on same runway
        if (aircraft.cleared_runway == em_aircraft.cleared_runway and
            aircraft.cleared_runway is not None):
            return True

        # Ground stop all departures if emergency is critical
        if em_aircraft.phase in (FlightPhase.FINAL_APPROACH, FlightPhase.LANDING_ROLL):
            return True

        return False

    def _divert_aircraft(
        self,
        aircraft: "Aircraft",
        em_aircraft: "Aircraft",
        sim_time: float,
        timestamp: str,
    ) -> Optional[ATCInstruction]:
        """Issue diversion instruction to aircraft."""
        callsign = aircraft.callsign
        phase = aircraft.phase

        # Determine diversion type based on phase
        if phase in HOLDABLE_PHASES:
            diversion_type = "HOLD"
            instruction_text = (
                f"TRAFFIC ALERT, emergency aircraft inbound. "
                f"Hold present position, expect further clearance."
            )
            # Assign holding fix based on position
            holding_fix = self._get_holding_fix(aircraft)
            self.holding_aircraft[callsign] = holding_fix

        elif phase in (FlightPhase.FINAL_APPROACH,):
            diversion_type = "GO_AROUND"
            instruction_text = (
                f"GO AROUND, emergency aircraft on runway. "
                f"Fly heading {int(aircraft.state.heading):03d}, climb and maintain 3000."
            )

        elif phase in (FlightPhase.DESCENT, FlightPhase.CRUISE):
            diversion_type = "EXTEND"
            instruction_text = (
                f"TRAFFIC, emergency aircraft inbound, "
                f"turn right heading {int((aircraft.state.heading + 30) % 360):03d}, "
                f"expect delay for sequencing."
            )

        else:
            return None  # No diversion needed

        # Track the diversion
        self.diverted_aircraft[callsign] = DivertedAircraft(
            callsign=callsign,
            original_phase=phase,
            diversion_type=diversion_type,
            diversion_time=sim_time,
            reason=f"Emergency: {em_aircraft.callsign}",
        )

        # Create instruction
        instruction = ATCInstruction(
            callsign=callsign,
            instruction=instruction_text,
            frequency="121.5",
            timestamp=timestamp,
            priority="URGENT",
        )

        # Notify callback
        if self.on_instruction:
            self.on_instruction(instruction)
        if self.on_diversion:
            self.on_diversion(callsign, f"Emergency: {em_aircraft.callsign}")

        logger.info(f"Diverted {callsign}: {diversion_type}")
        return instruction

    def _issue_ground_stop(
        self,
        aircraft: "Aircraft",
        sim_time: float,
        timestamp: str,
    ) -> Optional[ATCInstruction]:
        """Issue ground stop to aircraft."""
        callsign = aircraft.callsign

        if callsign in self.ground_stopped:
            return None

        self.ground_stopped.add(callsign)

        instruction = ATCInstruction(
            callsign=callsign,
            instruction="HOLD POSITION, emergency aircraft inbound. Expect delay.",
            frequency="121.9",
            timestamp=timestamp,
            priority="URGENT",
        )

        if self.on_instruction:
            self.on_instruction(instruction)

        logger.info(f"Ground stopped {callsign}")
        return instruction

    def _get_holding_fix(self, aircraft: "Aircraft") -> str:
        """Get appropriate holding fix for aircraft position."""
        # Simplified: use a generic fix based on direction
        heading = aircraft.state.heading

        if heading < 90:
            return "ROBER"
        elif heading < 180:
            return "CAMRN"
        elif heading < 270:
            return "MERIT"
        else:
            return "LENDY"

    def _resume_diverted_traffic(self, em_callsign: str, sim_time: float) -> None:
        """Resume normal operations for diverted aircraft."""
        timestamp = self._format_time(sim_time)

        # Resume holding aircraft
        for callsign in list(self.holding_aircraft.keys()):
            del self.holding_aircraft[callsign]

            instruction = ATCInstruction(
                callsign=callsign,
                instruction="Resume normal operations, cleared direct destination.",
                frequency="125.9",
                timestamp=timestamp,
                priority="NORMAL",
            )
            self.instructions.append(instruction)

            if self.on_instruction:
                self.on_instruction(instruction)
            if self.on_resume:
                self.on_resume(callsign)

            logger.info(f"Resumed {callsign} from holding")

        # Clear ground stops
        for callsign in list(self.ground_stopped):
            self.ground_stopped.discard(callsign)

            instruction = ATCInstruction(
                callsign=callsign,
                instruction="Ground stop cancelled, resume taxi.",
                frequency="121.9",
                timestamp=timestamp,
                priority="NORMAL",
            )
            self.instructions.append(instruction)

            if self.on_instruction:
                self.on_instruction(instruction)
            if self.on_resume:
                self.on_resume(callsign)

            logger.info(f"Released {callsign} from ground stop")

        # Clear diverted aircraft tracking
        for callsign in list(self.diverted_aircraft.keys()):
            diversion = self.diverted_aircraft[callsign]
            diversion.resume_time = sim_time
            del self.diverted_aircraft[callsign]

    def _format_time(self, sim_time: float) -> str:
        """Format simulation time as HH:MM:SS."""
        hours = int(sim_time // 3600)
        minutes = int((sim_time % 3600) // 60)
        seconds = int(sim_time % 60)
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}"

    def get_active_diversions(self) -> list[DivertedAircraft]:
        """Get list of currently diverted aircraft."""
        return list(self.diverted_aircraft.values())

    def get_ground_stopped_count(self) -> int:
        """Get count of ground-stopped aircraft."""
        return len(self.ground_stopped)

    def get_holding_count(self) -> int:
        """Get count of aircraft in holding patterns."""
        return len(self.holding_aircraft)

    def get_recent_instructions(self, count: int = 10) -> list[ATCInstruction]:
        """Get recent ATC instructions."""
        return self.instructions[-count:]

    # =========================================================================
    # FAA 7110.65 COMPLIANCE METHODS
    # =========================================================================

    def handle_lost_communications(
        self,
        callsign: str,
        last_altitude: int,
        last_route: list[str],
        clearance_limit: str,
        sim_time: float,
        efc_time: Optional[datetime] = None,
    ) -> LostCommsStatus:
        """
        Handle lost communications per FAA 7110.65 10-6.

        When an aircraft squawks 7600 (lost comms), controllers must:
        1. Attempt contact on all frequencies
        2. Clear airspace along expected route
        3. Expect pilot to follow FAR 91.185 (last assigned, expected, filed)

        Args:
            callsign: Aircraft callsign
            last_altitude: Last assigned altitude
            last_route: Last assigned route
            clearance_limit: Clearance limit (destination or fix)
            sim_time: Current simulation time
            efc_time: Expected further clearance time (if in hold)

        Returns:
            LostCommsStatus with expected routing
        """
        status = handle_lost_comms(
            callsign=callsign,
            last_altitude=last_altitude,
            last_route=last_route,
            clearance_limit=clearance_limit,
            efc_time=efc_time,
        )

        # Track the lost comms aircraft
        self.lost_comms_aircraft[callsign] = status

        # Issue instruction to clear airspace along expected route
        timestamp = self._format_time(sim_time)
        instruction = ATCInstruction(
            callsign=callsign,
            instruction=(
                f"LOST COMMUNICATIONS PROCEDURES IN EFFECT. "
                f"Expecting {callsign} to proceed via {', '.join(status.expected_route)} "
                f"at {status.expected_altitude}ft per FAR 91.185."
            ),
            frequency="121.5",
            timestamp=timestamp,
            priority="EMERGENCY",
        )

        self.instructions.append(instruction)
        if self.on_instruction:
            self.on_instruction(instruction)

        logger.warning(f"Lost comms: {callsign} - expecting route {status.expected_route}")
        return status

    def handle_medevac_emergency(
        self,
        callsign: str,
        patient_condition: str,
        patient_count: int,
        destination_facility: str,
        sim_time: float,
    ) -> MedicalEmergencyInfo:
        """
        Handle medical emergency / MEDEVAC per FAA 7110.65 10-4.

        Medical emergencies receive priority handling:
        1. MEDEVAC/LIFEGUARD call signs get priority
        2. Direct routing to appropriate medical facility
        3. Coordination with airport emergency services

        Args:
            callsign: Aircraft callsign
            patient_condition: Patient condition description
            patient_count: Number of patients
            destination_facility: Destination medical facility
            sim_time: Current simulation time

        Returns:
            MedicalEmergencyInfo with coordination details
        """
        info = handle_medical_emergency(
            callsign=callsign,
            patient_condition=patient_condition,
            patient_count=patient_count,
            destination_facility=destination_facility,
        )

        # Track medical emergency
        self.medical_emergencies[callsign] = info

        # Issue priority handling instruction
        timestamp = self._format_time(sim_time)
        priority_text = "MEDEVAC" if info.is_medevac else "LIFEGUARD" if info.is_lifeguard else "MEDICAL PRIORITY"

        instruction = ATCInstruction(
            callsign=callsign,
            instruction=(
                f"{priority_text}, {callsign}, priority handling approved. "
                f"Direct {destination_facility}. "
                f"Emergency services notified. "
                f"Report souls and fuel when able."
            ),
            frequency="121.5",
            timestamp=timestamp,
            priority="EMERGENCY",
        )

        self.instructions.append(instruction)
        if self.on_instruction:
            self.on_instruction(instruction)

        logger.info(f"Medical emergency: {callsign} - {priority_text} to {destination_facility}")
        return info

    def handle_weather_transition(
        self,
        callsign: str,
        ceiling_ft: int,
        visibility_sm: float,
        ifr_capable: bool,
        ifr_current: bool,
        in_class_b_c_d_e: bool,
        is_night: bool,
        sim_time: float,
    ) -> WeatherTransitionStatus:
        """
        Handle VMC to IMC transition per FAA 7110.65 5-4-9.

        When weather transitions from VMC to IMC:
        1. VFR aircraft may need assistance
        2. Special VFR may be required
        3. IFR clearances should be offered

        Args:
            callsign: Aircraft callsign
            ceiling_ft: Current ceiling in feet
            visibility_sm: Current visibility in statute miles
            ifr_capable: Whether aircraft is IFR capable
            ifr_current: Whether pilot is IFR current
            in_class_b_c_d_e: Whether in controlled airspace
            is_night: Whether it is nighttime
            sim_time: Current simulation time

        Returns:
            WeatherTransitionStatus with recommended clearance type
        """
        status = handle_vmc_to_imc_transition(
            callsign=callsign,
            ceiling_ft=ceiling_ft,
            visibility_sm=visibility_sm,
            ifr_capable=ifr_capable,
            ifr_current=ifr_current,
        )

        # Determine recommended clearance type
        clearance_type = determine_weather_clearance_type(
            status, in_class_b_c_d_e, is_night
        )

        # Track weather transition
        self.weather_transitions[callsign] = status

        # Issue advisory
        timestamp = self._format_time(sim_time)

        if status.needs_assistance:
            instruction = ATCInstruction(
                callsign=callsign,
                instruction=(
                    f"WEATHER ADVISORY: Conditions deteriorating. "
                    f"Ceiling {ceiling_ft}ft, visibility {visibility_sm}SM. "
                    f"{clearance_type} recommended. Advise intentions."
                ),
                frequency="121.5",
                timestamp=timestamp,
                priority="URGENT",
            )
        else:
            instruction = ATCInstruction(
                callsign=callsign,
                instruction=(
                    f"WEATHER UPDATE: Ceiling {ceiling_ft}ft, visibility {visibility_sm}SM. "
                    f"Current conditions: {status.current_conditions}."
                ),
                frequency="121.5",
                timestamp=timestamp,
                priority="NORMAL",
            )

        self.instructions.append(instruction)
        if self.on_instruction:
            self.on_instruction(instruction)

        logger.info(f"Weather transition: {callsign} - {status.current_conditions}, recommending {clearance_type}")
        return status

    def update_rvr_conditions(
        self,
        rvr_ft: int,
        sim_time: float,
    ) -> RVRSeparation:
        """
        Update RVR conditions and separation requirements per FAA 7110.65 3-9/3-10.

        Low visibility operations require increased separation:
        - CAT I (2400-4000ft): Standard separation
        - CAT II (1200-2400ft): 4nm arrival, 90s departure
        - CAT III (<1200ft): 5-6nm arrival, 120-180s departure

        Args:
            rvr_ft: Current RVR in feet
            sim_time: Current simulation time

        Returns:
            RVRSeparation with applicable requirements
        """
        self.current_rvr_ft = rvr_ft
        self.current_rvr_separation = get_rvr_dependent_separation(rvr_ft)

        category = get_rvr_category(rvr_ft)

        # Log RVR change
        timestamp = self._format_time(sim_time)

        if category in (RVRCategory.CAT_II, RVRCategory.CAT_IIIA, RVRCategory.CAT_IIIB, RVRCategory.CAT_IIIC):
            logger.warning(
                f"RVR {rvr_ft}ft ({category.name}): "
                f"Arrival sep {self.current_rvr_separation.arrival_separation_nm}nm, "
                f"Departure interval {self.current_rvr_separation.departure_interval_sec}s"
            )
        else:
            logger.info(f"RVR {rvr_ft}ft ({category.name}): Standard separation")

        return self.current_rvr_separation

    def get_current_separation_requirement(
        self,
        is_departure: bool = False,
    ) -> tuple[float, int]:
        """
        Get current separation requirement based on RVR.

        Args:
            is_departure: Whether this is for departure operations

        Returns:
            Tuple of (separation_nm for arrivals, interval_sec for departures)
        """
        if self.current_rvr_separation is None:
            self.current_rvr_separation = get_rvr_dependent_separation(self.current_rvr_ft)

        return (
            self.current_rvr_separation.arrival_separation_nm,
            self.current_rvr_separation.departure_interval_sec,
        )

    def get_lost_comms_status(self, callsign: str) -> Optional[LostCommsStatus]:
        """Get lost communications status for an aircraft."""
        return self.lost_comms_aircraft.get(callsign)

    def get_medical_emergency_info(self, callsign: str) -> Optional[MedicalEmergencyInfo]:
        """Get medical emergency info for an aircraft."""
        return self.medical_emergencies.get(callsign)

    def clear_lost_comms(self, callsign: str) -> None:
        """Clear lost communications status when communications restored."""
        if callsign in self.lost_comms_aircraft:
            del self.lost_comms_aircraft[callsign]
            logger.info(f"Communications restored: {callsign}")

    def clear_medical_emergency(self, callsign: str) -> None:
        """Clear medical emergency when resolved."""
        if callsign in self.medical_emergencies:
            del self.medical_emergencies[callsign]
            logger.info(f"Medical emergency resolved: {callsign}")
