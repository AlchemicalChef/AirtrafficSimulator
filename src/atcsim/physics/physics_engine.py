"""
Physics engine for aircraft motion.

Updates aircraft positions based on velocity, handles basic flight dynamics,
and integrates with the atmospheric model.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional

from atcsim.entities.aircraft import (
    Aircraft,
    AircraftState,
    FlightPhase,
    Position3D,
    Velocity3D,
)
from atcsim.physics.atmosphere import Atmosphere


# Constants
EARTH_RADIUS_NM = 3440.065
FEET_PER_NM = 6076.12
SECONDS_PER_HOUR = 3600.0


@dataclass
class PhysicsConfig:
    """Configuration for the physics engine."""

    # Enable/disable features
    enable_wind: bool = False  # Wind effects (future)
    enable_fuel_burn: bool = True  # Fuel consumption
    enable_weight_effects: bool = True  # Weight affects performance

    # Simplified performance limits (will be replaced by OpenAP)
    max_bank_angle: float = 30.0  # Degrees
    standard_rate_turn: float = 3.0  # Degrees per second
    max_climb_rate: float = 3000.0  # Feet per minute
    max_descent_rate: float = 4000.0  # Feet per minute

    # Ground operations
    taxi_speed: float = 20.0  # Knots
    pushback_speed: float = 3.0  # Knots


class PhysicsEngine:
    """
    Core physics engine for aircraft motion.

    Provides simplified flight dynamics suitable for ATC simulation.
    Does not model detailed aerodynamics - focused on position updates
    and reasonable flight behavior.
    """

    def __init__(
        self,
        atmosphere: Optional[Atmosphere] = None,
        config: Optional[PhysicsConfig] = None,
    ):
        """
        Initialize the physics engine.

        Args:
            atmosphere: Atmospheric model (uses ISA if not provided)
            config: Physics configuration
        """
        self.atmosphere = atmosphere or Atmosphere()
        self.config = config or PhysicsConfig()

    def update(self, aircraft: Aircraft, delta_t: float) -> None:
        """
        Update aircraft state for one time step.

        This is the main physics update called each simulation tick.

        Args:
            aircraft: Aircraft to update
            delta_t: Time step in seconds
        """
        if delta_t <= 0:
            return

        state = aircraft.state

        # Update based on flight phase
        if aircraft.phase.is_on_ground:
            self._update_ground(aircraft, delta_t)
        else:
            self._update_airborne(aircraft, delta_t)

        # Update fuel if enabled
        if self.config.enable_fuel_burn and state.engine_running:
            self._update_fuel(aircraft, delta_t)

    def _update_ground(self, aircraft: Aircraft, delta_t: float) -> None:
        """Update aircraft during ground operations."""
        state = aircraft.state

        # Ground speed based on phase
        if aircraft.phase == FlightPhase.PUSHBACK:
            target_speed = self.config.pushback_speed
        elif aircraft.phase in (FlightPhase.TAXI_OUT, FlightPhase.TAXI_IN):
            target_speed = self.config.taxi_speed
        elif aircraft.phase == FlightPhase.TAKEOFF_ROLL:
            # Accelerate during takeoff roll
            target_speed = min(state.velocity.ground_speed + 5.0, 160.0)
        elif aircraft.phase == FlightPhase.LANDING_ROLL:
            # Decelerate after landing
            target_speed = max(state.velocity.ground_speed - 10.0, 0.0)
        else:
            target_speed = 0.0

        # Update velocity
        new_velocity = Velocity3D(
            ground_speed=target_speed,
            vertical_speed=0.0,
            track=state.heading,  # Ground track follows heading
        )

        # Update position
        new_position = self._project_position(
            state.position,
            state.heading,
            target_speed,
            delta_t,
        )
        new_position.altitude_msl = state.position.altitude_msl  # Stay on ground

        # Update state
        aircraft.state = AircraftState(
            position=new_position,
            velocity=new_velocity,
            heading=state.heading,
            indicated_airspeed=0.0 if target_speed < 30 else target_speed,
            true_airspeed=0.0 if target_speed < 30 else target_speed,
            mach=0.0,
            fuel_remaining=state.fuel_remaining,
            gross_weight=state.gross_weight,
            configuration=state.configuration,
            gear_down=True,
            engine_running=state.engine_running,
            thrust_setting=state.thrust_setting,
            autopilot_engaged=False,
            autothrottle_engaged=False,
        )

    def _update_airborne(self, aircraft: Aircraft, delta_t: float) -> None:
        """Update aircraft during flight."""
        state = aircraft.state

        # Get target values from clearances or current state
        target_altitude = aircraft.cleared_altitude or aircraft.assigned_altitude
        target_heading = aircraft.assigned_heading
        target_speed = aircraft.assigned_speed

        # Calculate new heading (turn towards target if assigned)
        new_heading = state.heading
        if target_heading is not None:
            new_heading = self._calculate_turn(
                state.heading, target_heading, delta_t
            )

        # Calculate vertical speed
        new_vs = state.velocity.vertical_speed
        if target_altitude is not None:
            altitude_diff = target_altitude - state.position.altitude_msl
            if abs(altitude_diff) > 5:  # More than 5ft from target (tight level-off)
                # Calculate required VS based on phase
                # Departures climb more aggressively
                if altitude_diff > 0:
                    # Climbing
                    if aircraft.phase in (FlightPhase.INITIAL_CLIMB, FlightPhase.CLIMB):
                        # Aggressive climb for departures - maintain high VS until close to target
                        if altitude_diff > 200:
                            required_vs = self.config.max_climb_rate  # Full climb rate
                        else:
                            # Smooth but not too slow approach to target (min 500 fpm)
                            required_vs = max(500, min(altitude_diff * 5.0, self.config.max_climb_rate))
                    else:
                        # Conservative climb for level-off - use higher gain to reach target
                        # altitude_diff * 20 gives reasonable approach (1000fpm at 50ft diff)
                        required_vs = min(altitude_diff * 20.0, self.config.max_climb_rate)
                    new_vs = min(state.velocity.vertical_speed + 500, required_vs)
                else:
                    # Descending
                    if abs(altitude_diff) > 500:
                        required_vs = max(-self.config.max_descent_rate, altitude_diff * 0.5)
                    else:
                        required_vs = max(altitude_diff * 2.0, -self.config.max_descent_rate)
                    new_vs = max(state.velocity.vertical_speed - 500, required_vs)
            else:
                # Level off
                new_vs = 0.0

        # Calculate new altitude
        altitude_change = (new_vs / 60.0) * delta_t  # VS is in fpm
        new_altitude = state.position.altitude_msl + altitude_change

        # Clamp altitude if we've reached target
        if target_altitude is not None:
            if new_vs > 0 and new_altitude >= target_altitude:
                new_altitude = target_altitude
                new_vs = 0.0
            elif new_vs < 0 and new_altitude <= target_altitude:
                new_altitude = target_altitude
                new_vs = 0.0

        # Calculate speed
        # Use assigned speed or maintain current
        ias = target_speed if target_speed else state.indicated_airspeed
        if ias < 150:  # Minimum reasonable airspeed
            ias = 250.0  # Default cruise-ish speed

        # Convert IAS to TAS
        tas = self.atmosphere.cas_to_tas(ias, new_altitude)
        mach = self.atmosphere.tas_to_mach(tas, new_altitude)

        # Ground speed (simplified - ignoring wind)
        ground_speed = tas

        # Calculate new velocity
        new_velocity = Velocity3D(
            ground_speed=ground_speed,
            vertical_speed=new_vs,
            track=new_heading,
        )

        # Calculate new position
        new_position = self._project_position(
            state.position,
            new_heading,
            ground_speed,
            delta_t,
        )
        new_position.altitude_msl = new_altitude

        # Determine configuration based on phase and altitude
        configuration = state.configuration
        gear_down = state.gear_down

        if aircraft.phase in (FlightPhase.APPROACH, FlightPhase.FINAL_APPROACH):
            gear_down = True
        elif aircraft.phase == FlightPhase.INITIAL_CLIMB and new_altitude > 1000:
            gear_down = False

        # Calculate bank angle for turn
        turn_rate = abs(new_heading - state.heading)
        if turn_rate > 180:
            turn_rate = 360 - turn_rate
        turn_rate = turn_rate / delta_t if delta_t > 0 else 0
        bank = min(turn_rate * 5, self.config.max_bank_angle)  # Rough approximation

        # Update state
        aircraft.state = AircraftState(
            position=new_position,
            velocity=new_velocity,
            heading=new_heading,
            pitch=self._estimate_pitch(new_vs),
            bank=bank if new_heading != state.heading else 0.0,
            indicated_airspeed=ias,
            true_airspeed=tas,
            mach=mach,
            fuel_remaining=state.fuel_remaining,
            gross_weight=state.gross_weight,
            configuration=configuration,
            gear_down=gear_down,
            speed_brake_deployed=state.speed_brake_deployed,
            engine_running=state.engine_running,
            thrust_setting=state.thrust_setting,
            autopilot_engaged=state.autopilot_engaged,
            autothrottle_engaged=state.autothrottle_engaged,
        )

    def _project_position(
        self,
        position: Position3D,
        heading: float,
        ground_speed: float,
        delta_t: float,
    ) -> Position3D:
        """
        Project a new position given heading and ground speed.

        Args:
            position: Current position
            heading: Heading in degrees (magnetic, treated as true for simplicity)
            ground_speed: Ground speed in knots
            delta_t: Time step in seconds

        Returns:
            New position
        """
        # Distance traveled in nautical miles
        distance_nm = (ground_speed / SECONDS_PER_HOUR) * delta_t

        if distance_nm < 0.0001:  # Less than ~0.6 feet
            return Position3D(
                position.latitude,
                position.longitude,
                position.altitude_msl,
            )

        # Project new position
        return position.project(heading, distance_nm)

    def _calculate_turn(
        self,
        current_heading: float,
        target_heading: float,
        delta_t: float,
    ) -> float:
        """
        Calculate new heading after turning towards target.

        Uses standard rate turn (3 degrees per second).

        Args:
            current_heading: Current heading in degrees
            target_heading: Target heading in degrees
            delta_t: Time step in seconds

        Returns:
            New heading in degrees
        """
        # Normalize headings
        current = current_heading % 360
        target = target_heading % 360

        # Calculate shortest turn direction
        diff = (target - current + 540) % 360 - 180

        # Calculate turn amount (limited by standard rate)
        max_turn = self.config.standard_rate_turn * delta_t
        turn_amount = max(-max_turn, min(max_turn, diff))

        # Apply turn
        new_heading = (current + turn_amount) % 360
        return new_heading

    def _estimate_pitch(self, vertical_speed: float) -> float:
        """
        Estimate pitch angle from vertical speed.

        This is a rough approximation for display purposes.

        Args:
            vertical_speed: Vertical speed in feet per minute

        Returns:
            Estimated pitch in degrees
        """
        # Rough approximation: 1 degree pitch per 500 fpm
        return vertical_speed / 500.0

    def _update_fuel(self, aircraft: Aircraft, delta_t: float) -> None:
        """
        Update fuel consumption.

        Uses phase-aware fuel burn rates with detailed ground operations modeling.
        Ground phases use specific rates per taxi_fuel.py integration.

        Integrates with FuelTankSystem for multi-tank fuel management when
        available, otherwise falls back to simple fuel tracking.

        Args:
            aircraft: Aircraft to update
            delta_t: Time step in seconds
        """
        state = aircraft.state

        # Get aircraft type for fuel burn lookup
        aircraft_type = aircraft.aircraft_type

        # Phase-aware fuel burn rates (pounds per hour)
        # Ground operations - detailed per taxi_fuel.py
        if aircraft.phase == FlightPhase.PUSHBACK:
            # Pushback: engines typically at idle, APU may be running
            fuel_burn_rate = self._get_ground_fuel_rate(aircraft_type, "pushback")
        elif aircraft.phase == FlightPhase.TAXI_OUT:
            # Taxi out: higher fuel burn than taxi in (more stops/starts)
            fuel_burn_rate = self._get_ground_fuel_rate(aircraft_type, "taxi_out")
        elif aircraft.phase == FlightPhase.HOLDING_SHORT:
            # Holding short: idle fuel burn
            fuel_burn_rate = self._get_ground_fuel_rate(aircraft_type, "idle")
        elif aircraft.phase == FlightPhase.TAXI_IN:
            # Taxi in: more continuous movement
            fuel_burn_rate = self._get_ground_fuel_rate(aircraft_type, "taxi_in")
        elif aircraft.phase in (FlightPhase.PREFLIGHT, FlightPhase.PARKED):
            # At gate: APU or ground power, minimal fuel burn
            fuel_burn_rate = self._get_ground_fuel_rate(aircraft_type, "gate") if state.engine_running else 0.0

        # Airborne operations
        elif aircraft.phase == FlightPhase.TAKEOFF_ROLL:
            fuel_burn_rate = self._get_ground_fuel_rate(aircraft_type, "takeoff")
        elif aircraft.phase == FlightPhase.ROTATION:
            fuel_burn_rate = self._get_ground_fuel_rate(aircraft_type, "takeoff")
        elif aircraft.phase == FlightPhase.INITIAL_CLIMB:
            fuel_burn_rate = 8000.0  # Higher during initial climb
        elif aircraft.phase == FlightPhase.CLIMB:
            fuel_burn_rate = 7000.0  # High during climb
        elif aircraft.phase == FlightPhase.CRUISE:
            fuel_burn_rate = 5000.0  # ~5000 lb/hr for narrowbody
        elif aircraft.phase in (FlightPhase.DESCENT, FlightPhase.APPROACH, FlightPhase.FINAL_APPROACH):
            fuel_burn_rate = 2000.0  # Lower during descent
        elif aircraft.phase == FlightPhase.LANDING_ROLL:
            fuel_burn_rate = self._get_ground_fuel_rate(aircraft_type, "idle")
        elif aircraft.phase == FlightPhase.GO_AROUND:
            fuel_burn_rate = 9000.0  # High thrust during go-around
        elif aircraft.phase == FlightPhase.HOLDING:
            fuel_burn_rate = 4500.0  # Holding pattern fuel burn
        elif aircraft.phase == FlightPhase.DIVERTING:
            fuel_burn_rate = 6000.0  # Divert may be at lower altitude
        else:
            fuel_burn_rate = 1000.0 if state.engine_running else 0.0

        # Apply CG-based fuel burn adjustment if CGManager available
        if aircraft.cg_manager:
            adjusted_rate = aircraft.cg_manager.get_adjusted_fuel_flow(fuel_burn_rate)
            fuel_burn_rate = adjusted_rate

        # Calculate fuel burned
        fuel_burned = (fuel_burn_rate / SECONDS_PER_HOUR) * delta_t

        # Use FuelTankSystem if available for multi-tank burn
        if aircraft.fuel_tank_system:
            # Burn from tanks following proper sequence
            aircraft.fuel_tank_system.burn_fuel(fuel_burned)

            # Update aircraft state from tank system
            state.fuel_remaining = aircraft.fuel_tank_system.get_total_fuel()

            # Update CG calculation if manager available
            if aircraft.cg_manager:
                # Get payload weight (gross - empty - fuel)
                # Estimate empty weight as 45% of current gross for CG calc
                empty_weight_estimate = state.gross_weight * 0.45
                payload_weight = state.gross_weight - empty_weight_estimate - state.fuel_remaining

                aircraft.cg_manager.calculate_cg(
                    fuel_moment=aircraft.fuel_tank_system.get_fuel_moment(),
                    fuel_weight=state.fuel_remaining,
                    empty_weight=empty_weight_estimate,
                    payload_weight=max(0, payload_weight)
                )
        else:
            # Fallback: simple fuel tracking
            state.fuel_remaining = max(0.0, state.fuel_remaining - fuel_burned)

        # Update weight (fuel burned reduces weight)
        state.gross_weight = max(0.0, state.gross_weight - fuel_burned)

        # Update aircraft fuel flow for monitoring
        aircraft.fuel_flow_lbs_hr = fuel_burn_rate

    def _get_ground_fuel_rate(self, aircraft_type: str, phase: str) -> float:
        """
        Get ground fuel burn rate for aircraft type and ground phase.

        Uses category-based estimates for different ground operations.
        Integrates with taxi_fuel.py data when available.

        Args:
            aircraft_type: ICAO aircraft type code
            phase: Ground phase ("pushback", "taxi_out", "taxi_in", "idle", "gate", "takeoff")

        Returns:
            Fuel burn rate in pounds per hour
        """
        # Base rates by aircraft category (estimated)
        # These align with taxi_fuel.py TAXI_FUEL_RATES
        heavy_rates = {
            "pushback": 1200,
            "taxi_out": 1600,
            "taxi_in": 1400,
            "idle": 1000,
            "gate": 400,  # APU only
            "takeoff": 12000,
        }
        large_rates = {
            "pushback": 700,
            "taxi_out": 900,
            "taxi_in": 800,
            "idle": 600,
            "gate": 250,
            "takeoff": 8000,
        }
        small_rates = {
            "pushback": 400,
            "taxi_out": 500,
            "taxi_in": 450,
            "idle": 350,
            "gate": 150,
            "takeoff": 4000,
        }
        light_rates = {
            "pushback": 50,
            "taxi_out": 60,
            "taxi_in": 55,
            "idle": 40,
            "gate": 20,
            "takeoff": 100,
        }

        # Determine category from aircraft type
        heavy_types = {"B77W", "B773", "B772", "B788", "B789", "B763", "B764",
                       "A333", "A332", "A359", "A35K", "A388", "B744", "B748"}
        super_types = {"A388", "A380"}
        small_types = {"CRJ2", "CRJ7", "CRJ9", "E145", "E135", "C560", "C680"}
        light_types = {"C172", "C182", "PA28", "PA32", "SR22"}

        if aircraft_type in super_types:
            rates = {k: v * 2.5 for k, v in heavy_rates.items()}  # Super is ~2.5x heavy
        elif aircraft_type in heavy_types:
            rates = heavy_rates
        elif aircraft_type in small_types:
            rates = small_rates
        elif aircraft_type in light_types:
            rates = light_rates
        else:
            rates = large_rates  # Default to large

        return rates.get(phase, 600.0)

    def calculate_distance(self, pos1: Position3D, pos2: Position3D) -> float:
        """Calculate distance between two positions in nautical miles."""
        return pos1.distance_to(pos2)

    def calculate_bearing(self, pos1: Position3D, pos2: Position3D) -> float:
        """Calculate bearing from pos1 to pos2 in degrees true."""
        return pos1.bearing_to(pos2)

    def time_to_waypoint(
        self,
        aircraft: Aircraft,
        waypoint_position: Position3D,
    ) -> float:
        """
        Calculate time to reach a waypoint in seconds.

        Assumes direct flight at current ground speed.

        Args:
            aircraft: Aircraft
            waypoint_position: Waypoint position

        Returns:
            Estimated time in seconds
        """
        distance = self.calculate_distance(
            aircraft.state.position, waypoint_position
        )
        if aircraft.state.velocity.ground_speed > 0:
            return (distance / aircraft.state.velocity.ground_speed) * SECONDS_PER_HOUR
        return float("inf")
