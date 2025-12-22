"""
Environment Controller for interactive simulation manipulation.

Provides a facade for injecting changes into the simulation environment:
- Weather conditions (wind, visibility, ceiling, precipitation)
- Traffic (spawn arrivals/departures, trigger emergencies)
- Operations (runway closures, ground stops, equipment failures)
"""

from __future__ import annotations

import random
import logging
from dataclasses import dataclass, field
from typing import Optional, TYPE_CHECKING

from atcsim.entities.aircraft import (
    Aircraft,
    AircraftState,
    AircraftCategory,
    FlightPhase,
    Position3D,
    Velocity3D,
)

if TYPE_CHECKING:
    from atcsim.core.engine import SimulationEngine
    from atcsim.demo.arrival_scheduler import ArrivalScheduler
    from atcsim.demo.emergency_manager import EmergencyManager, EmergencyType
    from atcsim.demo.emergency_coordinator import EmergencyCoordinator

logger = logging.getLogger(__name__)


@dataclass
class SimulationWeatherState:
    """Current weather state for the simulation."""

    wind_direction: int = 280  # Degrees magnetic
    wind_speed_kt: int = 10  # Knots
    wind_gust_kt: Optional[int] = None  # Gust speed if present
    visibility_sm: float = 10.0  # Statute miles
    ceiling_ft: int = 25000  # Feet AGL (25000 = unlimited)
    precipitation: Optional[str] = None  # RA, SN, TSRA, etc.
    flight_rules: str = "VFR"  # VFR, MVFR, IFR, LIFR
    rvr_ft: int = 6000  # Runway visual range
    temperature_c: int = 15  # Celsius
    dewpoint_c: int = 10  # Celsius
    altimeter_inhg: float = 29.92  # Inches of mercury

    def get_flight_rules(self) -> str:
        """Determine flight rules based on ceiling and visibility."""
        if self.ceiling_ft < 500 or self.visibility_sm < 1.0:
            return "LIFR"
        elif self.ceiling_ft < 1000 or self.visibility_sm < 3.0:
            return "IFR"
        elif self.ceiling_ft < 3000 or self.visibility_sm < 5.0:
            return "MVFR"
        else:
            return "VFR"

    def update_flight_rules(self) -> None:
        """Update flight rules based on current conditions."""
        self.flight_rules = self.get_flight_rules()


@dataclass
class EnvironmentMenuState:
    """State for the environment control menu navigation."""

    current_menu: str = "main"  # main, weather, traffic, operations
    selected_index: int = 0
    edit_mode: bool = False  # True when adjusting a value with arrows


@dataclass
class EnvironmentController:
    """
    Facade for controlling simulation environment.

    Coordinates between various subsystems to allow interactive
    manipulation of weather, traffic, and operations.
    """

    engine: "SimulationEngine"
    arrival_scheduler: Optional["ArrivalScheduler"] = None
    emergency_manager: Optional["EmergencyManager"] = None
    emergency_coordinator: Optional["EmergencyCoordinator"] = None
    weather_state: SimulationWeatherState = field(default_factory=SimulationWeatherState)
    closed_runways: dict[str, str] = field(default_factory=dict)  # runway_id -> reason
    ground_stops: list[str] = field(default_factory=list)  # Airport codes
    failed_equipment: list[str] = field(default_factory=list)  # System names
    menu_state: EnvironmentMenuState = field(default_factory=EnvironmentMenuState)

    # Counters
    arrivals_spawned: int = 0
    departures_spawned: int = 0

    def set_wind(self, direction: int, speed: int, gust: Optional[int] = None) -> None:
        """
        Set wind conditions.

        Args:
            direction: Wind direction in degrees (0-360)
            speed: Wind speed in knots
            gust: Optional gust speed in knots
        """
        self.weather_state.wind_direction = direction % 360
        self.weather_state.wind_speed_kt = max(0, min(100, speed))
        self.weather_state.wind_gust_kt = gust
        self.weather_state.update_flight_rules()
        logger.info(f"Wind set to {direction:03d}/{speed}kt" +
                   (f"G{gust}" if gust else ""))

    def adjust_wind_direction(self, delta: int) -> None:
        """Adjust wind direction by delta degrees."""
        new_dir = (self.weather_state.wind_direction + delta) % 360
        self.set_wind(new_dir, self.weather_state.wind_speed_kt,
                     self.weather_state.wind_gust_kt)

    def adjust_wind_speed(self, delta: int) -> None:
        """Adjust wind speed by delta knots."""
        new_speed = max(0, min(100, self.weather_state.wind_speed_kt + delta))
        self.set_wind(self.weather_state.wind_direction, new_speed,
                     self.weather_state.wind_gust_kt)

    def set_visibility(self, visibility_sm: float) -> None:
        """
        Set visibility in statute miles.

        Args:
            visibility_sm: Visibility (0.25 to 10+ SM)
        """
        self.weather_state.visibility_sm = max(0.25, min(15.0, visibility_sm))
        self.weather_state.update_flight_rules()
        logger.info(f"Visibility set to {visibility_sm}SM")

    def adjust_visibility(self, delta: float) -> None:
        """Adjust visibility by delta statute miles."""
        new_vis = max(0.25, min(15.0, self.weather_state.visibility_sm + delta))
        self.set_visibility(new_vis)

    def set_ceiling(self, ceiling_ft: int) -> None:
        """
        Set ceiling height in feet AGL.

        Args:
            ceiling_ft: Ceiling in feet (200 to 25000 for unlimited)
        """
        self.weather_state.ceiling_ft = max(200, min(25000, ceiling_ft))
        self.weather_state.update_flight_rules()
        logger.info(f"Ceiling set to {ceiling_ft}ft")

    def adjust_ceiling(self, delta: int) -> None:
        """Adjust ceiling by delta feet."""
        new_ceiling = max(200, min(25000, self.weather_state.ceiling_ft + delta))
        self.set_ceiling(new_ceiling)

    def set_precipitation(self, precip: Optional[str]) -> None:
        """
        Set precipitation type.

        Args:
            precip: Precipitation code (None, RA, SN, TSRA, FZRA, etc.)
        """
        valid_precip = [None, "RA", "SN", "TSRA", "FZRA", "FZDZ", "BR", "FG", "HZ"]
        if precip in valid_precip:
            self.weather_state.precipitation = precip
            logger.info(f"Precipitation set to {precip or 'NONE'}")

    def cycle_precipitation(self) -> None:
        """Cycle through precipitation options."""
        options = [None, "RA", "SN", "TSRA", "FZRA", "BR", "FG"]
        current_idx = 0
        if self.weather_state.precipitation in options:
            current_idx = options.index(self.weather_state.precipitation)
        next_idx = (current_idx + 1) % len(options)
        self.set_precipitation(options[next_idx])

    def set_ifr_conditions(self) -> None:
        """Set standard IFR conditions (800ft ceiling, 3SM visibility)."""
        self.weather_state.ceiling_ft = 800
        self.weather_state.visibility_sm = 3.0
        self.weather_state.update_flight_rules()
        logger.info("Set IFR conditions: 800ft / 3SM")

    def set_lifr_conditions(self) -> None:
        """Set LIFR conditions (200ft ceiling, 0.5SM visibility)."""
        self.weather_state.ceiling_ft = 200
        self.weather_state.visibility_sm = 0.5
        self.weather_state.update_flight_rules()
        logger.info("Set LIFR conditions: 200ft / 0.5SM")

    def set_mvfr_conditions(self) -> None:
        """Set MVFR conditions (1500ft ceiling, 4SM visibility)."""
        self.weather_state.ceiling_ft = 1500
        self.weather_state.visibility_sm = 4.0
        self.weather_state.update_flight_rules()
        logger.info("Set MVFR conditions: 1500ft / 4SM")

    def set_vfr_conditions(self) -> None:
        """Set clear VFR conditions."""
        self.weather_state.ceiling_ft = 25000
        self.weather_state.visibility_sm = 10.0
        self.weather_state.precipitation = None
        self.weather_state.update_flight_rules()
        logger.info("Set VFR conditions: unlimited / 10SM")

    def inject_arrival(
        self,
        destination: str = "JFK",
        route_name: Optional[str] = None,
        airline_icao: Optional[str] = None,
        aircraft_type: Optional[str] = None,
    ) -> Optional[Aircraft]:
        """
        Inject a new arrival aircraft immediately.

        Args:
            destination: Destination airport code
            route_name: Optional specific arrival route
            airline_icao: Optional airline ICAO code
            aircraft_type: Optional aircraft type

        Returns:
            The spawned Aircraft or None if scheduler unavailable
        """
        if not self.arrival_scheduler:
            logger.warning("No arrival scheduler available")
            return None

        # Use arrival scheduler's inject method
        aircraft = self.arrival_scheduler.inject_arrival(
            destination=destination,
            route_name=route_name,
            airline_icao=airline_icao,
            aircraft_type=aircraft_type,
        )

        if aircraft:
            self.engine.add_aircraft(aircraft)
            self.arrivals_spawned += 1
            logger.info(f"Injected arrival: {aircraft.callsign} -> {destination}")

        return aircraft

    def inject_departure(
        self,
        origin: str = "JFK",
        destination: str = "LAX",
        airline_icao: Optional[str] = None,
        aircraft_type: Optional[str] = None,
    ) -> Optional[Aircraft]:
        """
        Inject a new departure aircraft at a gate.

        Args:
            origin: Origin airport code
            destination: Destination airport code
            airline_icao: Optional airline ICAO code
            aircraft_type: Optional aircraft type

        Returns:
            The spawned Aircraft or None
        """
        from atcsim.demo.arrival_scheduler import (
            AIRLINES_BY_AIRPORT,
            AIRLINES_BASE,
            AIRCRAFT_CATEGORIES,
            AIRPORT_POSITIONS,
        )

        # Get airport position
        if origin not in AIRPORT_POSITIONS:
            logger.warning(f"Unknown airport: {origin}")
            return None

        apt_pos = AIRPORT_POSITIONS[origin]

        # Select airline
        if airline_icao:
            airline = next(
                (a for a in AIRLINES_BASE if a[0] == airline_icao),
                AIRLINES_BASE[0]
            )
        else:
            airport_airlines = AIRLINES_BY_AIRPORT.get(origin, AIRLINES_BASE)
            airline = random.choice(airport_airlines)

        icao, _, reg_prefix, aircraft_types = airline

        # Select aircraft type
        if aircraft_type and aircraft_type in AIRCRAFT_CATEGORIES:
            ac_type = aircraft_type
        else:
            ac_type = random.choice(aircraft_types)

        category = AIRCRAFT_CATEGORIES.get(ac_type, AircraftCategory.LARGE)

        # Generate callsign
        flight_num = random.randint(100, 999)
        callsign = f"{icao}{flight_num}"

        # Generate registration
        reg_suffix = "".join(random.choices("ABCDEFGHJKLMNPRSTUVWXYZ", k=4))
        registration = f"N{reg_suffix}" if reg_prefix == "N" else f"{reg_prefix}-{reg_suffix}"

        # Create aircraft at gate
        aircraft = Aircraft(
            callsign=callsign,
            aircraft_type=ac_type,
            category=category,
            airline_icao=icao,
            registration=registration,
            state=AircraftState(
                position=Position3D(
                    latitude=apt_pos.latitude,
                    longitude=apt_pos.longitude,
                    altitude_msl=apt_pos.altitude_msl,
                ),
                velocity=Velocity3D(ground_speed=0, vertical_speed=0, track=0),
                heading=0.0,
                indicated_airspeed=0,
                fuel_remaining=random.randint(25000, 45000),
                gross_weight=random.randint(140000, 170000),
            ),
            phase=FlightPhase.PREFLIGHT,
            squawk_code=f"{random.randint(0, 7)}{random.randint(0, 7)}{random.randint(0, 7)}{random.randint(0, 7)}",
        )

        self.engine.add_aircraft(aircraft)
        self.departures_spawned += 1
        logger.info(f"Injected departure: {callsign} at {origin} -> {destination}")

        return aircraft

    def trigger_emergency(
        self,
        callsign: str,
        emergency_type: str = "FUEL",
    ) -> bool:
        """
        Trigger an emergency for a specific aircraft.

        Args:
            callsign: Aircraft callsign
            emergency_type: Type of emergency (FUEL, ENGINE, MEDICAL, FIRE)

        Returns:
            True if emergency was triggered
        """
        if not self.emergency_manager:
            logger.warning("No emergency manager available")
            return False

        from atcsim.demo.emergency_manager import EmergencyType

        # Map string to EmergencyType
        type_map = {
            "FUEL": EmergencyType.FUEL_EMERGENCY,
            "ENGINE": EmergencyType.ENGINE_FAILURE,
            "MEDICAL": EmergencyType.MEDICAL,
            "FIRE": EmergencyType.FIRE,
            "HYDRAULIC": EmergencyType.HYDRAULIC_FAILURE,
            "PRESSURIZATION": EmergencyType.PRESSURIZATION,
        }

        etype = type_map.get(emergency_type.upper(), EmergencyType.FUEL_EMERGENCY)

        # Find aircraft
        aircraft = self.engine.get_aircraft(callsign)
        if not aircraft:
            logger.warning(f"Aircraft not found: {callsign}")
            return False

        # Declare emergency
        sim_time = self.engine.sim_time.epoch_seconds
        self.emergency_manager.declare_emergency(aircraft, etype, sim_time)

        # Set squawk
        aircraft.squawk_code = "7700"

        logger.info(f"Triggered {emergency_type} emergency for {callsign}")
        return True

    def close_runway(self, runway_id: str, reason: str = "MAINTENANCE") -> bool:
        """
        Close a runway.

        Args:
            runway_id: Runway identifier (e.g., "4L", "13R")
            reason: Reason for closure

        Returns:
            True if runway was closed
        """
        if runway_id in self.closed_runways:
            logger.info(f"Runway {runway_id} already closed")
            return False

        self.closed_runways[runway_id] = reason
        logger.info(f"Closed runway {runway_id}: {reason}")

        # Notify runway configuration manager if available
        if hasattr(self.engine, 'runway_config_manager'):
            self.engine.runway_config_manager.close_runway(runway_id, reason)

        return True

    def reopen_runway(self, runway_id: str) -> bool:
        """
        Reopen a previously closed runway.

        Args:
            runway_id: Runway identifier

        Returns:
            True if runway was reopened
        """
        if runway_id not in self.closed_runways:
            logger.info(f"Runway {runway_id} not closed")
            return False

        del self.closed_runways[runway_id]
        logger.info(f"Reopened runway {runway_id}")

        # Notify runway configuration manager if available
        if hasattr(self.engine, 'runway_config_manager'):
            self.engine.runway_config_manager.reopen_runway(runway_id)

        return True

    def toggle_ground_stop(self, airport: str) -> bool:
        """
        Toggle ground stop for an airport.

        When ground stop is issued, inbound aircraft are put into holding.
        When lifted, holding aircraft are resumed.

        Args:
            airport: Airport ICAO code

        Returns:
            True if ground stop is now active, False if lifted
        """
        sim_time = self.engine.sim_time.epoch_seconds

        if airport in self.ground_stops:
            self.ground_stops.remove(airport)
            logger.info(f"Ground stop lifted for {airport}")

            if self.emergency_coordinator:
                instructions = self.emergency_coordinator.lift_ground_stop_for_airport(
                    airport, sim_time
                )
                for instr in instructions:
                    logger.info(f"ATC: {instr.callsign} - {instr.instruction}")
            return False
        else:
            self.ground_stops.append(airport)
            logger.info(f"Ground stop issued for {airport}")

            if self.emergency_coordinator:
                instructions = self.emergency_coordinator.issue_ground_stop_for_airport(
                    airport, "ENV_CONTROL", sim_time
                )
                for instr in instructions:
                    logger.info(f"ATC: {instr.callsign} - {instr.instruction}")
            return True

    def fail_equipment(self, system_name: str) -> bool:
        """
        Simulate equipment failure.

        Args:
            system_name: Name of system to fail (ILS, RADAR, ADSB, etc.)

        Returns:
            True if failure was simulated
        """
        valid_systems = ["ILS", "RADAR", "ADSB", "VOR", "DME", "GROUND_RADAR"]

        if system_name.upper() not in valid_systems:
            logger.warning(f"Unknown system: {system_name}")
            return False

        if system_name.upper() in self.failed_equipment:
            # Restore equipment
            self.failed_equipment.remove(system_name.upper())
            logger.info(f"Restored {system_name}")
            return False
        else:
            self.failed_equipment.append(system_name.upper())
            logger.info(f"Failed {system_name}")
            return True

    def get_active_emergencies_count(self) -> int:
        """Get count of active emergencies."""
        if not self.emergency_manager:
            return 0
        return len(self.emergency_manager.get_active_emergencies())

    def get_summary(self) -> dict:
        """
        Get summary of current environment state.

        Returns:
            Dictionary with environment summary
        """
        return {
            "weather": {
                "wind": f"{self.weather_state.wind_direction:03d}/{self.weather_state.wind_speed_kt}kt",
                "visibility": f"{self.weather_state.visibility_sm}SM",
                "ceiling": f"{self.weather_state.ceiling_ft}ft",
                "precipitation": self.weather_state.precipitation or "NONE",
                "flight_rules": self.weather_state.flight_rules,
            },
            "traffic": {
                "arrivals_spawned": self.arrivals_spawned,
                "departures_spawned": self.departures_spawned,
                "active_emergencies": self.get_active_emergencies_count(),
            },
            "operations": {
                "closed_runways": list(self.closed_runways.keys()),
                "ground_stops": self.ground_stops.copy(),
                "failed_equipment": self.failed_equipment.copy(),
            },
        }

    # Menu navigation methods
    def navigate_to_menu(self, menu: str) -> None:
        """Navigate to a specific menu."""
        valid_menus = ["main", "weather", "traffic", "operations"]
        if menu in valid_menus:
            self.menu_state.current_menu = menu
            self.menu_state.selected_index = 0
            self.menu_state.edit_mode = False

    def go_back(self) -> None:
        """Go back to main menu."""
        if self.menu_state.edit_mode:
            self.menu_state.edit_mode = False
        elif self.menu_state.current_menu != "main":
            self.menu_state.current_menu = "main"
            self.menu_state.selected_index = 0

    def handle_key(self, key: str) -> Optional[str]:
        """
        Handle a key press in the environment menu.

        Args:
            key: Key pressed (1, 2, 3, w, v, c, p, i, l, m, a, d, e, g, x, q, left, right, enter)

        Returns:
            Optional feedback message
        """
        menu = self.menu_state.current_menu

        # Handle edit mode (left/right adjustment)
        if self.menu_state.edit_mode:
            if key == "left":
                return self._adjust_current_value(-1)
            elif key == "right":
                return self._adjust_current_value(1)
            elif key in ("enter", "q"):
                self.menu_state.edit_mode = False
                return None
            return None

        # Main menu navigation
        if menu == "main":
            if key == "1":
                self.navigate_to_menu("weather")
                return "Weather submenu"
            elif key == "2":
                self.navigate_to_menu("traffic")
                return "Traffic submenu"
            elif key == "3":
                self.navigate_to_menu("operations")
                return "Operations submenu"
            elif key == "q":
                return "EXIT"

        # Weather submenu
        elif menu == "weather":
            if key == "w":
                self.menu_state.selected_index = 0
                self.menu_state.edit_mode = True
                return "Adjust wind direction (←/→)"
            elif key == "s":  # Wind speed
                self.menu_state.selected_index = 1
                self.menu_state.edit_mode = True
                return "Adjust wind speed (←/→)"
            elif key == "v":
                self.menu_state.selected_index = 2
                self.menu_state.edit_mode = True
                return "Adjust visibility (←/→)"
            elif key == "c":
                self.menu_state.selected_index = 3
                self.menu_state.edit_mode = True
                return "Adjust ceiling (←/→)"
            elif key == "p":
                self.cycle_precipitation()
                return f"Precipitation: {self.weather_state.precipitation or 'NONE'}"
            elif key == "i":
                self.set_ifr_conditions()
                return "Set IFR conditions"
            elif key == "l":
                self.set_lifr_conditions()
                return "Set LIFR conditions"
            elif key == "m":
                self.set_mvfr_conditions()
                return "Set MVFR conditions"
            elif key == "f":
                self.set_vfr_conditions()
                return "Set VFR conditions"
            elif key == "q":
                self.go_back()
                return None

        # Traffic submenu
        elif menu == "traffic":
            if key == "a":
                ac = self.inject_arrival()
                return f"Spawned arrival: {ac.callsign}" if ac else "Failed to spawn"
            elif key == "d":
                ac = self.inject_departure()
                return f"Spawned departure: {ac.callsign}" if ac else "Failed to spawn"
            elif key == "e":
                # Trigger emergency on random aircraft
                aircraft_list = self.engine.get_all_aircraft()
                airborne = [a for a in aircraft_list if a.phase.is_airborne and a.squawk_code != "7700"]
                if airborne:
                    ac = random.choice(airborne)
                    self.trigger_emergency(ac.callsign, "FUEL")
                    return f"Emergency declared: {ac.callsign}"
                return "No eligible aircraft"
            elif key == "q":
                self.go_back()
                return None

        # Operations submenu
        elif menu == "operations":
            if key == "r":
                # Toggle runway (simplified - toggle 4L)
                if "4L" in self.closed_runways:
                    self.reopen_runway("4L")
                    return "Reopened runway 4L"
                else:
                    self.close_runway("4L", "USER")
                    return "Closed runway 4L"
            elif key == "g":
                active = self.toggle_ground_stop("JFK")
                return f"Ground stop {'ACTIVE' if active else 'LIFTED'} for JFK"
            elif key == "x":
                active = self.fail_equipment("ILS")
                return f"ILS {'FAILED' if active else 'RESTORED'}"
            elif key == "q":
                self.go_back()
                return None

        return None

    def _adjust_current_value(self, direction: int) -> Optional[str]:
        """Adjust the currently selected value."""
        idx = self.menu_state.selected_index

        if self.menu_state.current_menu == "weather":
            if idx == 0:  # Wind direction
                self.adjust_wind_direction(direction * 10)
                return f"Wind: {self.weather_state.wind_direction:03d}/{self.weather_state.wind_speed_kt}kt"
            elif idx == 1:  # Wind speed
                self.adjust_wind_speed(direction * 5)
                return f"Wind: {self.weather_state.wind_direction:03d}/{self.weather_state.wind_speed_kt}kt"
            elif idx == 2:  # Visibility
                self.adjust_visibility(direction * 0.5)
                return f"Visibility: {self.weather_state.visibility_sm}SM"
            elif idx == 3:  # Ceiling
                self.adjust_ceiling(direction * 500)
                return f"Ceiling: {self.weather_state.ceiling_ft}ft"

        return None
