"""
Flight Management System (FMS) simulation.

Provides route-following logic for aircraft, including lateral navigation
(LNAV) and vertical navigation (VNAV) guidance.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Optional

from atcsim.entities.aircraft import Aircraft, Position3D, FlightPhase
from atcsim.entities.flight_plan import (
    FlightPlan,
    FlightPlanLeg,
    Waypoint,
    AltitudeConstraint,
    AltitudeConstraintType,
)
from atcsim.navigation.database import NavigationDatabase


logger = logging.getLogger(__name__)


class LNAVMode(Enum):
    """Lateral navigation mode."""

    HEADING = auto()  # Flying assigned heading
    TRACK = auto()  # Flying direct track to waypoint
    NAV = auto()  # Following flight plan route
    APPROACH = auto()  # On approach course
    HOLD = auto()  # In holding pattern


class VNAVMode(Enum):
    """Vertical navigation mode."""

    ALT_HOLD = auto()  # Holding altitude
    VS = auto()  # Vertical speed mode
    VNAV_PATH = auto()  # Following VNAV path
    VNAV_SPD = auto()  # Speed priority (idle descent)
    GS = auto()  # Glideslope capture


class SpeedMode(Enum):
    """Speed management mode."""

    MANUAL = auto()  # Pilot-set speed
    SPEED = auto()  # Holding assigned speed
    ECON = auto()  # Economy cruise
    VNAV_SPD = auto()  # VNAV speed schedule


@dataclass
class FMSTarget:
    """Current FMS target values."""

    # Lateral
    target_waypoint: Optional[str] = None
    target_heading: Optional[float] = None  # Magnetic
    target_track: Optional[float] = None  # To waypoint

    # Vertical
    target_altitude: Optional[int] = None  # Feet
    target_vs: Optional[float] = None  # Feet per minute

    # Speed
    target_speed: Optional[int] = None  # Knots IAS
    target_mach: Optional[float] = None


@dataclass
class WaypointETA:
    """Estimated arrival at a waypoint."""

    waypoint: str
    distance_nm: float
    eta_seconds: float  # Seconds from now
    altitude_estimate: float  # Expected altitude at waypoint


@dataclass
class FMSState:
    """Current FMS state."""

    # Active modes
    lnav_mode: LNAVMode = LNAVMode.HEADING
    vnav_mode: VNAVMode = VNAVMode.ALT_HOLD
    speed_mode: SpeedMode = SpeedMode.MANUAL

    # Active leg
    active_leg_index: int = 0
    legs_completed: int = 0

    # Sequencing
    waypoint_sequence_armed: bool = True
    holding: bool = False

    # Approach
    approach_armed: bool = False
    glideslope_armed: bool = False
    glideslope_captured: bool = False
    localizer_captured: bool = False


class FlightManagementSystem:
    """
    Simplified Flight Management System.

    Provides LNAV (lateral) and VNAV (vertical) guidance for
    route following. Generates steering commands for the autopilot.

    This is a simplified model suitable for ATC simulation rather
    than a full FMS implementation.
    """

    # Waypoint sequencing parameters
    WAYPOINT_CAPTURE_NM = 0.3  # Distance to capture waypoint
    TURN_ANTICIPATION_FACTOR = 0.02  # Turn anticipation (TAS * factor)
    MAX_BANK_ANGLE = 25.0  # Maximum bank angle for turns

    # VNAV parameters
    DESCENT_GRADIENT = 3.0  # Degrees descent path
    CLIMB_GRADIENT = 5.0  # Degrees climb path
    ALTITUDE_CAPTURE_FT = 1000  # Start capturing altitude

    def __init__(
        self,
        aircraft: Aircraft,
        navdb: Optional[NavigationDatabase] = None,
    ):
        """
        Initialize FMS for an aircraft.

        Args:
            aircraft: The aircraft this FMS controls
            navdb: Navigation database for waypoint lookup
        """
        self.aircraft = aircraft
        self.navdb = navdb
        self.flight_plan: Optional[FlightPlan] = None
        self.state = FMSState()
        self.target = FMSTarget()

        # Performance parameters (simplified)
        self.climb_rate = 2000  # fpm
        self.descent_rate = 1800  # fpm
        self.cruise_speed = 280  # kts IAS
        self.descent_speed = 290  # kts IAS
        self.approach_speed = 180  # kts IAS

    def load_flight_plan(self, flight_plan: FlightPlan) -> None:
        """Load a flight plan into the FMS."""
        self.flight_plan = flight_plan
        self.state.active_leg_index = 0
        self.state.legs_completed = 0
        logger.info(
            f"FMS loaded flight plan for {self.aircraft.callsign}: "
            f"{flight_plan.departure_airport} -> {flight_plan.destination_airport}"
        )

    def set_direct_to(self, fix: str) -> bool:
        """
        Set direct-to a waypoint.

        Creates a direct path from current position to the specified fix.

        Args:
            fix: Fix identifier

        Returns:
            True if successful
        """
        if self.navdb:
            fix_pos = self.navdb.get_point(fix)
            if fix_pos:
                self.target.target_waypoint = fix.upper()
                self.state.lnav_mode = LNAVMode.TRACK
                logger.info(f"FMS direct to {fix}")
                return True
        return False

    def set_heading(self, heading: float) -> None:
        """Set heading mode with specified heading."""
        self.target.target_heading = heading % 360
        self.state.lnav_mode = LNAVMode.HEADING
        logger.info(f"FMS heading {heading:.0f}")

    def set_altitude(self, altitude: int) -> None:
        """Set target altitude."""
        self.target.target_altitude = altitude
        current_alt = self.aircraft.state.position.altitude_msl

        if abs(altitude - current_alt) < 100:
            self.state.vnav_mode = VNAVMode.ALT_HOLD
        elif altitude > current_alt:
            self.state.vnav_mode = VNAVMode.VS
            self.target.target_vs = self.climb_rate
        else:
            self.state.vnav_mode = VNAVMode.VS
            self.target.target_vs = -self.descent_rate

    def set_speed(self, speed: int) -> None:
        """Set target speed."""
        self.target.target_speed = speed
        self.state.speed_mode = SpeedMode.SPEED

    def engage_lnav(self) -> None:
        """Engage lateral navigation (route following)."""
        if self.flight_plan and len(self.flight_plan.route) > 0:
            self.state.lnav_mode = LNAVMode.NAV
            logger.info("FMS LNAV engaged")

    def engage_vnav(self) -> None:
        """Engage vertical navigation."""
        if self.flight_plan:
            self.state.vnav_mode = VNAVMode.VNAV_PATH
            logger.info("FMS VNAV engaged")

    def update(self, delta_t: float) -> None:
        """
        Update FMS state and compute guidance.

        Should be called each simulation tick.

        Args:
            delta_t: Time step in seconds
        """
        if self.flight_plan is None:
            return

        # Update lateral guidance
        self._update_lnav(delta_t)

        # Update vertical guidance
        self._update_vnav(delta_t)

        # Update speed guidance
        self._update_speed(delta_t)

        # Apply guidance to aircraft
        self._apply_guidance()

    def _update_lnav(self, delta_t: float) -> None:
        """Update lateral navigation."""
        if self.state.lnav_mode == LNAVMode.HEADING:
            # Heading mode - nothing to update, target already set
            pass

        elif self.state.lnav_mode == LNAVMode.TRACK:
            # Track mode - update track to target waypoint
            if self.target.target_waypoint and self.navdb:
                target_pos = self.navdb.get_point(self.target.target_waypoint)
                if target_pos:
                    self._update_track_to_waypoint(target_pos)

        elif self.state.lnav_mode == LNAVMode.NAV:
            # NAV mode - follow flight plan
            self._update_nav_mode()

    def _update_track_to_waypoint(self, target_pos: Position3D) -> None:
        """Update track guidance to a waypoint."""
        current_pos = self.aircraft.state.position
        distance = current_pos.distance_to(target_pos)
        bearing = current_pos.bearing_to(target_pos)

        self.target.target_track = bearing

        # Check for waypoint capture
        if distance < self.WAYPOINT_CAPTURE_NM:
            self._sequence_waypoint()

    def _update_nav_mode(self) -> None:
        """Update navigation following flight plan."""
        if not self.flight_plan or not self.flight_plan.route:
            return

        # Get current leg
        if self.state.active_leg_index >= len(self.flight_plan.route):
            return

        current_leg = self.flight_plan.route[self.state.active_leg_index]
        if not current_leg.waypoint or not current_leg.waypoint.position:
            return

        target_pos = current_leg.waypoint.position
        current_pos = self.aircraft.state.position

        distance = current_pos.distance_to(target_pos)
        bearing = current_pos.bearing_to(target_pos)

        self.target.target_waypoint = current_leg.waypoint.identifier
        self.target.target_track = bearing

        # Calculate turn anticipation
        turn_anticipation = self._calculate_turn_anticipation()

        # Check for waypoint sequencing
        if distance < max(self.WAYPOINT_CAPTURE_NM, turn_anticipation):
            if self.state.waypoint_sequence_armed:
                self._sequence_waypoint()

    def _calculate_turn_anticipation(self) -> float:
        """
        Calculate turn anticipation distance.

        Returns the distance at which to start turning to the next waypoint.
        """
        if not self.flight_plan or not self.flight_plan.route:
            return 0.0

        current_idx = self.state.active_leg_index
        if current_idx + 1 >= len(self.flight_plan.route):
            return 0.0

        current_leg = self.flight_plan.route[current_idx]
        next_leg = self.flight_plan.route[current_idx + 1]

        if not current_leg.waypoint or not next_leg.waypoint:
            return 0.0

        # Calculate turn angle
        current_pos = self.aircraft.state.position
        wp1 = current_leg.waypoint.position
        wp2 = next_leg.waypoint.position

        inbound_track = current_pos.bearing_to(wp1)
        outbound_track = wp1.bearing_to(wp2)

        turn_angle = abs((outbound_track - inbound_track + 180) % 360 - 180)

        # Turn anticipation based on ground speed and turn angle
        ground_speed = self.aircraft.state.velocity.ground_speed
        if ground_speed < 50:
            return 0.0

        # Simple approximation: higher speed or sharper turn = more anticipation
        base_anticipation = ground_speed * self.TURN_ANTICIPATION_FACTOR
        angle_factor = turn_angle / 90.0  # Normalize to 90 degree turn

        return base_anticipation * angle_factor

    def _sequence_waypoint(self) -> None:
        """Sequence to the next waypoint."""
        if not self.flight_plan:
            return

        self.state.legs_completed += 1
        self.state.active_leg_index += 1

        if self.state.active_leg_index < len(self.flight_plan.route):
            next_leg = self.flight_plan.route[self.state.active_leg_index]
            if next_leg.waypoint:
                logger.info(
                    f"FMS sequencing to {next_leg.waypoint.identifier} "
                    f"(leg {self.state.active_leg_index + 1}/{len(self.flight_plan.route)})"
                )
        else:
            logger.info("FMS reached end of route")

    def _update_vnav(self, delta_t: float) -> None:
        """Update vertical navigation."""
        current_alt = self.aircraft.state.position.altitude_msl

        if self.state.vnav_mode == VNAVMode.ALT_HOLD:
            # Hold current altitude
            self.target.target_vs = 0

        elif self.state.vnav_mode == VNAVMode.VS:
            # Vertical speed mode - check for altitude capture
            if self.target.target_altitude:
                alt_diff = self.target.target_altitude - current_alt

                # Check if approaching target
                if abs(alt_diff) < self.ALTITUDE_CAPTURE_FT:
                    # Reduce VS for smooth capture
                    capture_vs = alt_diff * 2  # Proportional control
                    if self.target.target_vs and self.target.target_vs > 0:
                        self.target.target_vs = min(self.target.target_vs, capture_vs)
                    elif self.target.target_vs and self.target.target_vs < 0:
                        self.target.target_vs = max(self.target.target_vs, capture_vs)

                # Check if at altitude
                if abs(alt_diff) < 100:
                    self.state.vnav_mode = VNAVMode.ALT_HOLD
                    self.target.target_vs = 0
                    logger.info(f"FMS level at {self.target.target_altitude}")

        elif self.state.vnav_mode == VNAVMode.VNAV_PATH:
            # VNAV path mode - follow altitude constraints
            self._update_vnav_path()

    def _update_vnav_path(self) -> None:
        """Update VNAV path following."""
        if not self.flight_plan or not self.flight_plan.route:
            return

        # Look for next altitude constraint
        for i in range(self.state.active_leg_index, len(self.flight_plan.route)):
            leg = self.flight_plan.route[i]
            if leg.altitude_constraint:
                self._compute_vnav_target(leg, i)
                break

    def _compute_vnav_target(self, leg: FlightPlanLeg, leg_index: int) -> None:
        """Compute VNAV target based on constraint."""
        if not leg.altitude_constraint or not leg.waypoint:
            return

        constraint = leg.altitude_constraint
        current_alt = self.aircraft.state.position.altitude_msl
        target_alt = constraint.altitude1

        # Estimate distance to constraint
        if self.navdb and leg.waypoint.identifier:
            target_pos = self.navdb.get_point(leg.waypoint.identifier)
            if target_pos:
                distance = self.aircraft.state.position.distance_to(target_pos)
                ground_speed = self.aircraft.state.velocity.ground_speed

                if ground_speed > 50:
                    # Time to waypoint in minutes
                    time_min = (distance / ground_speed) * 60

                    # Required VS to meet constraint
                    alt_diff = target_alt - current_alt
                    required_vs = alt_diff / time_min if time_min > 0 else 0

                    # Apply constraint type
                    if constraint.constraint_type == AltitudeConstraintType.AT:
                        self.target.target_altitude = target_alt
                        self.target.target_vs = max(-3000, min(3000, required_vs))
                    elif constraint.constraint_type == AltitudeConstraintType.AT_OR_ABOVE:
                        if current_alt < target_alt:
                            self.target.target_altitude = target_alt
                            self.target.target_vs = max(500, min(3000, required_vs))
                    elif constraint.constraint_type == AltitudeConstraintType.AT_OR_BELOW:
                        if current_alt > target_alt:
                            self.target.target_altitude = target_alt
                            self.target.target_vs = min(-500, max(-3000, required_vs))

    def _update_speed(self, delta_t: float) -> None:
        """Update speed guidance."""
        if self.state.speed_mode == SpeedMode.SPEED:
            # Speed mode - target already set
            pass
        elif self.state.speed_mode == SpeedMode.VNAV_SPD:
            # VNAV speed - use phase-appropriate speed
            phase = self.aircraft.phase
            if phase == FlightPhase.CLIMB:
                self.target.target_speed = 280
            elif phase == FlightPhase.CRUISE:
                self.target.target_speed = self.cruise_speed
            elif phase == FlightPhase.DESCENT:
                self.target.target_speed = self.descent_speed
            elif phase in (FlightPhase.APPROACH, FlightPhase.FINAL_APPROACH):
                self.target.target_speed = self.approach_speed

    def _apply_guidance(self) -> None:
        """Apply FMS guidance to aircraft."""
        # Apply heading/track
        if self.state.lnav_mode == LNAVMode.HEADING:
            if self.target.target_heading is not None:
                self.aircraft.assigned_heading = int(self.target.target_heading)
        elif self.state.lnav_mode in (LNAVMode.TRACK, LNAVMode.NAV):
            if self.target.target_track is not None:
                self.aircraft.assigned_heading = int(self.target.target_track)

        # Apply altitude
        if self.target.target_altitude is not None:
            self.aircraft.assigned_altitude = self.target.target_altitude
            self.aircraft.cleared_altitude = self.target.target_altitude

        # Apply speed
        if self.target.target_speed is not None:
            self.aircraft.assigned_speed = self.target.target_speed

    def get_progress(self) -> dict:
        """Get current FMS progress information."""
        return {
            "lnav_mode": self.state.lnav_mode.name,
            "vnav_mode": self.state.vnav_mode.name,
            "active_waypoint": self.target.target_waypoint,
            "target_altitude": self.target.target_altitude,
            "target_speed": self.target.target_speed,
            "legs_completed": self.state.legs_completed,
            "total_legs": len(self.flight_plan.route) if self.flight_plan else 0,
        }

    def get_eta_to_waypoint(self, waypoint: str) -> Optional[WaypointETA]:
        """Calculate ETA to a specific waypoint."""
        if not self.navdb:
            return None

        target_pos = self.navdb.get_point(waypoint)
        if not target_pos:
            return None

        current_pos = self.aircraft.state.position
        distance = current_pos.distance_to(target_pos)
        ground_speed = self.aircraft.state.velocity.ground_speed

        if ground_speed < 10:
            return None

        eta_seconds = (distance / ground_speed) * 3600

        # Estimate altitude
        current_alt = current_pos.altitude_msl
        if self.target.target_vs:
            eta_minutes = eta_seconds / 60
            alt_change = self.target.target_vs * eta_minutes
            alt_estimate = current_alt + alt_change
        else:
            alt_estimate = current_alt

        return WaypointETA(
            waypoint=waypoint,
            distance_nm=distance,
            eta_seconds=eta_seconds,
            altitude_estimate=alt_estimate,
        )

    def __repr__(self) -> str:
        return (
            f"FMS({self.aircraft.callsign}, "
            f"LNAV={self.state.lnav_mode.name}, "
            f"VNAV={self.state.vnav_mode.name}, "
            f"WPT={self.target.target_waypoint})"
        )
