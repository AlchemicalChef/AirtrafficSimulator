"""
Flight Progression Manager.

Handles automatic flight phase transitions based on aircraft state,
position, altitude, and speed. Makes the simulation actually progress
through realistic flight phases.

Implements TLA+ properties for clearance-gated transitions:
- HOLDING_SHORT → TAKEOFF_ROLL requires TAKEOFF clearance
- APPROACH → FINAL_APPROACH requires LANDING clearance

Correspondence:
    TLA+: specs/tla/AircraftStateMachine.tla
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Optional, Callable
from enum import Enum

from atcsim.entities.aircraft import Aircraft, FlightPhase, Position3D

if TYPE_CHECKING:
    from atcsim.core.engine import SimulationEngine
    from atcsim.atc.go_around import GoAroundReason
    from atcsim.entities.clearance import ClearanceDelivery, ClearanceType
    from atcsim.atc.tfm import TFMManager

logger = logging.getLogger(__name__)


# JFK reference point for distance calculations
JFK_POSITION = Position3D(latitude=40.6413, longitude=-73.7781, altitude_msl=13.0)

# Runway thresholds (approximate)
RUNWAY_13L_THRESHOLD = Position3D(latitude=40.6505, longitude=-73.7945, altitude_msl=13.0)
RUNWAY_31L_THRESHOLD = Position3D(latitude=40.6275, longitude=-73.7615, altitude_msl=13.0)


@dataclass
class ProgressionConfig:
    """Configuration for flight progression."""

    # Ground operations timing (seconds)
    min_pushback_time: float = 120.0  # 2 minutes
    min_taxi_time: float = 180.0  # 3 minutes

    # Altitude thresholds (feet)
    initial_climb_altitude: float = 1500.0
    climb_altitude: float = 10000.0
    cruise_altitude: float = 18000.0
    descent_start_distance: float = 80.0  # nm from destination
    approach_altitude: float = 6000.0
    final_approach_altitude: float = 2500.0

    # Speed thresholds (knots)
    rotation_speed: float = 150.0
    landing_rollout_speed: float = 60.0
    taxi_speed: float = 25.0

    # Distance thresholds (nm)
    final_approach_distance: float = 8.0
    runway_threshold_distance: float = 0.5


class FlightProgressionManager:
    """
    Manages automatic flight phase transitions.

    Monitors aircraft state and transitions phases based on:
    - Position relative to airport/runway
    - Altitude
    - Speed
    - Time in phase
    - Clearance status (for clearance-gated transitions)

    Implements TLA+ AircraftStateMachine properties:
    - HOLDING_SHORT → TAKEOFF_ROLL requires TAKEOFF clearance
    - APPROACH → FINAL_APPROACH requires LANDING/APPROACH clearance
    - HOLDING → exit requires CANCEL_HOLD or release clearance
    """

    def __init__(
        self,
        config: Optional[ProgressionConfig] = None,
        airport_position: Optional[Position3D] = None,
        clearance_manager: Optional["ClearanceDelivery"] = None,
        require_clearances: bool = True,
        tfm_manager: Optional["TFMManager"] = None,
    ):
        """
        Initialize the progression manager.

        Args:
            config: Progression configuration
            airport_position: Reference airport position
            clearance_manager: Optional clearance delivery for validation
            require_clearances: Whether to require clearances for gated transitions
            tfm_manager: Optional TFM manager for ground stop checking
        """
        self.config = config or ProgressionConfig()
        self.airport_position = airport_position or JFK_POSITION
        self.clearance_manager = clearance_manager
        self.require_clearances = require_clearances
        self.tfm_manager: Optional["TFMManager"] = tfm_manager

        # Track time in current phase for each aircraft
        self._phase_start_times: dict[str, float] = {}

        # Callbacks for phase changes
        self._on_phase_change: list[Callable[[Aircraft, FlightPhase, FlightPhase], None]] = []

    def register_phase_change_callback(
        self,
        callback: Callable[[Aircraft, FlightPhase, FlightPhase], None],
    ) -> None:
        """Register a callback for phase changes."""
        self._on_phase_change.append(callback)

    def set_clearance_manager(self, clearance_manager: "ClearanceDelivery") -> None:
        """Set the clearance manager for gated transitions."""
        self.clearance_manager = clearance_manager

    def set_tfm_manager(self, tfm_manager: "TFMManager") -> None:
        """Set the TFM manager for ground stop checking."""
        self.tfm_manager = tfm_manager

    def _is_destination_ground_stopped(self, aircraft: Aircraft) -> bool:
        """
        Check if aircraft's destination is under a ground stop.

        Per FAA 7110.65 5-7, departures to airports under ground stop
        are prohibited until the ground stop is lifted.

        Args:
            aircraft: Aircraft to check

        Returns:
            True if destination is ground stopped, False otherwise
        """
        if not self.tfm_manager:
            return False

        # Get destination from flight plan
        destination = None
        if aircraft.flight_plan and aircraft.flight_plan.destination:
            destination = aircraft.flight_plan.destination
        elif hasattr(aircraft, 'destination'):
            destination = aircraft.destination

        if not destination:
            return False

        # Check TFM for ground stop
        return self.tfm_manager.is_ground_stopped(destination)

    def _has_clearance(self, callsign: str, clearance_type_name: str) -> bool:
        """
        Check if aircraft has the specified clearance.

        FAIL CLOSED: If no clearance manager is set, this returns False
        to prevent aircraft from transitioning without proper ATC oversight.

        Args:
            callsign: Aircraft callsign
            clearance_type_name: Name of clearance type to check

        Returns:
            True if clearance is present and active, False otherwise
        """
        if not self.clearance_manager:
            # FAIL CLOSED: No clearance manager means no clearances
            # This prevents aircraft from taking off/landing without ATC
            if self.require_clearances:
                logger.warning(
                    f"No clearance manager set - blocking {callsign} {clearance_type_name}"
                )
                return False
            # Only bypass if explicitly configured for testing/demo mode
            return True

        # Import here to avoid circular imports
        from atcsim.entities.clearance import ClearanceType

        try:
            clearance_type = ClearanceType[clearance_type_name]
            return self.clearance_manager.has_clearance(callsign, clearance_type)
        except (KeyError, AttributeError):
            logger.warning(f"Unknown clearance type: {clearance_type_name}")
            # FAIL CLOSED on unknown clearance types
            return False

    def update(self, aircraft: Aircraft, sim_time: float) -> Optional[FlightPhase]:
        """
        Check and update aircraft phase if transition is needed.

        Args:
            aircraft: Aircraft to check
            sim_time: Current simulation time in seconds

        Returns:
            New phase if transition occurred, None otherwise
        """
        callsign = aircraft.callsign
        current_phase = aircraft.phase

        # Track phase start time
        if callsign not in self._phase_start_times:
            self._phase_start_times[callsign] = sim_time

        time_in_phase = sim_time - self._phase_start_times[callsign]

        # Determine new phase based on current phase
        new_phase = self._check_transition(aircraft, time_in_phase)

        if new_phase and new_phase != current_phase:
            old_phase = aircraft.phase
            aircraft.phase = new_phase
            self._phase_start_times[callsign] = sim_time

            # Set appropriate altitude/speed targets for the new phase
            self._set_phase_targets(aircraft, new_phase)

            logger.info(f"{callsign}: {old_phase.name} → {new_phase.name}")

            # Notify callbacks
            for callback in self._on_phase_change:
                try:
                    callback(aircraft, old_phase, new_phase)
                except Exception as e:
                    logger.error(f"Phase change callback error: {e}")

            return new_phase

        return None

    def _check_transition(
        self,
        aircraft: Aircraft,
        time_in_phase: float,
    ) -> Optional[FlightPhase]:
        """
        Check if aircraft should transition to a new phase.

        Args:
            aircraft: Aircraft to check
            time_in_phase: Time spent in current phase (seconds)

        Returns:
            New phase if transition needed, None otherwise
        """
        phase = aircraft.phase
        state = aircraft.state
        altitude = state.position.altitude_msl
        speed = state.velocity.ground_speed

        # Calculate distance to airport
        distance_to_airport = state.position.distance_to(self.airport_position)

        # =====================================================================
        # DEPARTURE PROGRESSION
        # =====================================================================

        if phase == FlightPhase.PREFLIGHT:
            # Ready for pushback after some preflight time
            # REQUIRES PUSHBACK clearance from ground control
            if time_in_phase >= 60.0:  # 1 minute preflight
                if self._has_clearance(aircraft.callsign, "PUSHBACK"):
                    return FlightPhase.PUSHBACK
                # No pushback clearance yet
                elif time_in_phase % 60 < 1:  # Log every ~60 seconds
                    logger.debug(f"{aircraft.callsign}: Ready for pushback, awaiting clearance")

        elif phase == FlightPhase.PUSHBACK:
            # Pushback complete after min time
            # REQUIRES TAXI clearance from ground control
            if time_in_phase >= self.config.min_pushback_time:
                if self._has_clearance(aircraft.callsign, "TAXI"):
                    return FlightPhase.TAXI_OUT
                # No taxi clearance yet
                elif time_in_phase % 60 < 1:
                    logger.debug(f"{aircraft.callsign}: Pushback complete, awaiting taxi clearance")

        elif phase == FlightPhase.TAXI_OUT:
            # Reached hold short line (simplified: after min taxi time)
            if time_in_phase >= self.config.min_taxi_time:
                return FlightPhase.HOLDING_SHORT

        elif phase == FlightPhase.HOLDING_SHORT:
            # TLA+ Property: HOLDING_SHORT → TAKEOFF_ROLL requires TAKEOFF clearance
            # FAA 7110.65 5-7: No departures to ground-stopped airports
            # Wait for ATC clearance before taking the runway
            if time_in_phase >= 30.0:  # 30 second minimum hold
                # Check ground stop FIRST - per FAA 7110.65 5-7
                if self._is_destination_ground_stopped(aircraft):
                    # Log periodically
                    if time_in_phase % 60 < 1:
                        dest = "unknown"
                        if aircraft.flight_plan and aircraft.flight_plan.destination:
                            dest = aircraft.flight_plan.destination
                        logger.info(
                            f"7110.65 5-7: {aircraft.callsign} held - ground stop in effect for {dest}"
                        )
                    # Cannot depart - stay holding short
                elif self._has_clearance(aircraft.callsign, "TAKEOFF"):
                    return FlightPhase.TAKEOFF_ROLL
                # No clearance yet - continue holding (don't log every tick)
                elif time_in_phase % 60 < 1:  # Log every ~60 seconds
                    logger.debug(f"{aircraft.callsign}: Holding short, awaiting takeoff clearance")

        elif phase == FlightPhase.TAKEOFF_ROLL:
            # Rotation when speed exceeds rotation speed
            if speed >= self.config.rotation_speed:
                return FlightPhase.INITIAL_CLIMB

        elif phase == FlightPhase.INITIAL_CLIMB:
            # Transition to climb above initial climb altitude (with 10ft tolerance)
            if altitude >= self.config.initial_climb_altitude - 10:
                return FlightPhase.CLIMB

        elif phase == FlightPhase.CLIMB:
            # Transition to cruise at cruise altitude
            target_alt = aircraft.assigned_altitude or self.config.cruise_altitude
            if altitude >= target_alt - 500:  # Within 500ft of target
                return FlightPhase.CRUISE

        # =====================================================================
        # ARRIVAL PROGRESSION
        # =====================================================================

        elif phase == FlightPhase.CRUISE:
            # Start descent when approaching destination
            if distance_to_airport <= self.config.descent_start_distance:
                return FlightPhase.DESCENT

        elif phase == FlightPhase.DESCENT:
            # Transition to approach at approach altitude
            if altitude <= self.config.approach_altitude:
                return FlightPhase.APPROACH

        elif phase == FlightPhase.APPROACH:
            # TLA+ Property: APPROACH → FINAL_APPROACH requires LAND or APPROACH clearance
            # Check position/altitude requirements
            if altitude <= self.config.final_approach_altitude or \
               distance_to_airport <= self.config.final_approach_distance:
                # Must have landing or approach clearance to continue to final
                if self._has_clearance(aircraft.callsign, "LAND") or \
                   self._has_clearance(aircraft.callsign, "APPROACH"):
                    return FlightPhase.FINAL_APPROACH
                # No clearance - may need to hold or go around
                elif time_in_phase % 60 < 1:
                    logger.debug(
                        f"{aircraft.callsign}: On approach, awaiting landing clearance"
                    )

        elif phase == FlightPhase.FINAL_APPROACH:
            # Touchdown when very close to runway and low altitude
            # REQUIRES LAND clearance to prevent unauthorized landings
            if distance_to_airport <= self.config.runway_threshold_distance and \
               altitude <= 100:
                if self._has_clearance(aircraft.callsign, "LAND"):
                    return FlightPhase.LANDING_ROLL
                # No landing clearance - must go around!
                elif time_in_phase % 30 < 1:  # Log periodically
                    logger.warning(
                        f"{aircraft.callsign}: At runway threshold without landing "
                        f"clearance - should go around!"
                    )
            # Also transition if altitude is essentially ground level (with clearance)
            if altitude <= 50 and speed > 50:
                if self._has_clearance(aircraft.callsign, "LAND"):
                    return FlightPhase.LANDING_ROLL
                # At ground level without clearance - critical safety violation
                elif time_in_phase % 30 < 1:
                    logger.warning(
                        f"{aircraft.callsign}: At ground level without landing "
                        f"clearance - go-around required!"
                    )

        elif phase == FlightPhase.LANDING_ROLL:
            # Transition to taxi when slowed down
            if speed <= self.config.taxi_speed:
                return FlightPhase.TAXI_IN

        elif phase == FlightPhase.TAXI_IN:
            # Parked when very slow and after min taxi time
            if speed <= 5 and time_in_phase >= self.config.min_taxi_time:
                return FlightPhase.PARKED

        # =====================================================================
        # HOLDING
        # =====================================================================

        elif phase == FlightPhase.HOLDING:
            # TLA+ Property: HOLDING → exit requires CANCEL_HOLD or other release
            # Check for explicit release clearance or timeout with clearance
            if self._has_clearance(aircraft.callsign, "CANCEL_HOLD") or \
               self._has_clearance(aircraft.callsign, "APPROACH") or \
               self._has_clearance(aircraft.callsign, "DIRECT"):
                if altitude > self.config.approach_altitude:
                    return FlightPhase.DESCENT
                else:
                    return FlightPhase.APPROACH
            # Fallback after 5 minutes if clearances disabled
            elif time_in_phase >= 300.0 and not self.require_clearances:
                if altitude > self.config.approach_altitude:
                    return FlightPhase.DESCENT
                else:
                    return FlightPhase.APPROACH
            elif time_in_phase % 60 < 1:
                logger.debug(f"{aircraft.callsign}: Holding, awaiting release clearance")

        # =====================================================================
        # GO-AROUND (Missed Approach)
        # =====================================================================

        elif phase == FlightPhase.GO_AROUND:
            # Aircraft executing missed approach procedure
            # Transition back to APPROACH when:
            # 1. Reached missed approach altitude
            # 2. Ready for re-sequencing

            missed_approach_altitude = aircraft.assigned_altitude or 3000.0
            if altitude >= missed_approach_altitude - 100:
                # Ready for re-sequence
                return FlightPhase.APPROACH

        return None

    def _set_phase_targets(self, aircraft: Aircraft, new_phase: FlightPhase) -> None:
        """
        Set appropriate altitude and speed targets for the new phase.

        This ensures the physics engine has targets to fly towards
        after phase transitions.

        Args:
            aircraft: Aircraft that just transitioned
            new_phase: The new flight phase
        """
        # Set targets based on the new phase
        if new_phase == FlightPhase.INITIAL_CLIMB:
            # Climb to initial climb altitude
            if aircraft.cleared_altitude is None:
                aircraft.cleared_altitude = self.config.initial_climb_altitude
            if aircraft.assigned_speed is None:
                aircraft.assigned_speed = 200.0  # V2 + 20

        elif new_phase == FlightPhase.CLIMB:
            # Climb towards cruise altitude
            target_alt = aircraft.assigned_altitude or self.config.cruise_altitude
            if aircraft.cleared_altitude is None or aircraft.cleared_altitude < target_alt:
                aircraft.cleared_altitude = target_alt  # Clear to target altitude
            if aircraft.assigned_speed is None:
                aircraft.assigned_speed = 280.0  # Climb speed

        elif new_phase == FlightPhase.CRUISE:
            # Level off at cruise
            target_alt = aircraft.assigned_altitude or self.config.cruise_altitude
            aircraft.cleared_altitude = target_alt
            if aircraft.assigned_speed is None:
                aircraft.assigned_speed = 300.0  # Cruise speed

        elif new_phase == FlightPhase.DESCENT:
            # Begin descent towards approach altitude
            if aircraft.cleared_altitude is None or aircraft.cleared_altitude > self.config.approach_altitude:
                aircraft.cleared_altitude = self.config.approach_altitude
            if aircraft.assigned_speed is None:
                aircraft.assigned_speed = 280.0

        elif new_phase == FlightPhase.APPROACH:
            # Continue descent towards final approach
            if aircraft.cleared_altitude is None or aircraft.cleared_altitude > self.config.final_approach_altitude:
                aircraft.cleared_altitude = self.config.final_approach_altitude
            if aircraft.assigned_speed is None:
                aircraft.assigned_speed = 180.0

        elif new_phase == FlightPhase.FINAL_APPROACH:
            # Descend to runway
            aircraft.cleared_altitude = 0  # Field elevation
            aircraft.assigned_speed = 140.0  # Final approach speed

        elif new_phase == FlightPhase.LANDING_ROLL:
            # On the ground, decelerate
            aircraft.cleared_altitude = aircraft.state.position.altitude_msl
            aircraft.assigned_speed = 0.0

        elif new_phase == FlightPhase.TAXI_IN:
            # Taxi speed
            aircraft.assigned_speed = 20.0

        elif new_phase == FlightPhase.GO_AROUND:
            # Climb to missed approach altitude
            # Typical missed approach: climb to 3000ft, maintain approach speed
            aircraft.cleared_altitude = 3000.0  # Standard missed approach altitude
            aircraft.assigned_speed = 160.0  # V approach + 10

    def update_all(
        self,
        aircraft_list: list[Aircraft],
        sim_time: float,
    ) -> dict[str, FlightPhase]:
        """
        Update all aircraft phases.

        Args:
            aircraft_list: List of aircraft to update
            sim_time: Current simulation time

        Returns:
            Dict of callsign -> new phase for aircraft that transitioned
        """
        transitions = {}
        for aircraft in aircraft_list:
            new_phase = self.update(aircraft, sim_time)
            if new_phase:
                transitions[aircraft.callsign] = new_phase
        return transitions

    def set_cleared_for_takeoff(self, callsign: str) -> None:
        """Mark an aircraft as cleared for takeoff."""
        # Reset phase timer to trigger immediate transition
        if callsign in self._phase_start_times:
            self._phase_start_times[callsign] -= 1000  # Force transition

    def set_cleared_to_land(self, callsign: str) -> None:
        """Mark an aircraft as cleared to land."""
        if callsign in self._phase_start_times:
            self._phase_start_times[callsign] -= 1000

    def trigger_go_around(
        self,
        callsign: str,
        reason: "GoAroundReason",
    ) -> None:
        """
        Trigger a go-around for an aircraft.

        Called by GoAroundManager when safety conditions require
        a missed approach. The aircraft phase will be set to GO_AROUND
        and appropriate climb targets will be configured.

        Args:
            callsign: Aircraft callsign
            reason: GoAroundReason (for logging)

        Note:
            The actual aircraft state change requires the aircraft object.
            This method tracks the go-around request; the phase change
            happens when the aircraft is next updated.
        """
        # Track that this aircraft should transition to go-around
        # The actual phase change will happen via direct aircraft.phase assignment
        # by the GoAroundManager which has access to the aircraft object
        if callsign in self._phase_start_times:
            # Reset phase timer for the new phase
            self._phase_start_times[callsign] = 0.0

        logger.info(f"{callsign}: Go-around triggered ({reason.name})")

    def check_runway_crossing_clearance(
        self,
        callsign: str,
        crossing_runway: str,
    ) -> bool:
        """
        Check if aircraft has clearance to cross a runway per FAA 7110.65 3-10-9.

        This method should be called before allowing an aircraft to cross
        an active runway during taxi operations. No aircraft may cross a
        runway without explicit ATC clearance.

        Args:
            callsign: Aircraft callsign
            crossing_runway: Runway designator to cross (e.g., "04L", "31R")

        Returns:
            True if aircraft has CROSS_RUNWAY clearance, False otherwise
        """
        if not self.clearance_manager:
            if self.require_clearances:
                logger.warning(
                    f"{callsign}: Runway crossing blocked - no clearance manager"
                )
                return False
            return True  # Testing/demo mode

        # Check for CROSS_RUNWAY clearance
        from atcsim.entities.clearance import ClearanceType

        clearance = self.clearance_manager.get_active_by_type(
            callsign, ClearanceType.CROSS_RUNWAY
        )

        if clearance is None:
            logger.debug(
                f"{callsign}: No runway crossing clearance for {crossing_runway}"
            )
            return False

        # Verify the clearance is for this runway
        rwy = clearance.crossing_runway or clearance.runway
        if rwy and rwy != crossing_runway:
            logger.warning(
                f"{callsign}: Crossing clearance is for {rwy}, not {crossing_runway}"
            )
            return False

        return True

    def check_hold_short_required(
        self,
        callsign: str,
        runway: str,
    ) -> bool:
        """
        Check if aircraft must hold short of a runway.

        Per FAA 7110.65 3-10-9, aircraft must hold short unless cleared
        to cross or enter a runway.

        Args:
            callsign: Aircraft callsign
            runway: Runway to check

        Returns:
            True if aircraft must hold short (no crossing/takeoff clearance)
        """
        # Check for any clearance that would allow runway entry
        if self._has_clearance(callsign, "CROSS_RUNWAY"):
            return False
        if self._has_clearance(callsign, "TAKEOFF"):
            return False
        if self._has_clearance(callsign, "LINE_UP_WAIT"):
            return False

        # Must hold short
        return True
