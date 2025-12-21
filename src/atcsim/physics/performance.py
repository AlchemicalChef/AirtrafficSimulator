"""
Aircraft performance models.

Provides aircraft performance data using OpenAP when available,
with fallback to simplified models.
"""

from __future__ import annotations

import logging
import math
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional

from atcsim.entities.aircraft import Aircraft, FlightPhase, AircraftCategory
from atcsim.physics.atmosphere import Atmosphere


logger = logging.getLogger(__name__)


# Try to import OpenAP
try:
    from openap import prop, Thrust, Drag, FuelFlow, WRAP
    OPENAP_AVAILABLE = True
    logger.info("OpenAP available - using high-fidelity performance models")
except ImportError:
    OPENAP_AVAILABLE = False
    logger.warning("OpenAP not available - using simplified performance models")


@dataclass
class PerformanceEnvelope:
    """Aircraft performance envelope."""

    # Speed limits (knots)
    min_speed_clean: float = 180.0
    min_speed_landing: float = 120.0
    max_speed_below_10k: float = 250.0
    max_operating_speed: float = 350.0
    max_mach: float = 0.82

    # V-speeds (knots)
    v_ref: float = 130.0        # Reference landing speed (1.3 * Vs)
    v_app: float = 137.0        # Approach speed (Vref + wind additive)
    v_fe: float = 162.0         # Maximum flaps extended speed
    v_le: float = 270.0         # Maximum landing gear extended speed
    v_lo: float = 270.0         # Maximum landing gear operating speed

    # Altitude limits (feet)
    max_altitude: float = 41000.0
    optimal_altitude: float = 35000.0

    # Rate limits
    max_climb_rate: float = 3500.0  # fpm
    max_descent_rate: float = 4000.0  # fpm
    service_ceiling_climb_rate: float = 100.0  # fpm at ceiling

    # Weights (pounds)
    max_takeoff_weight: float = 180000.0
    max_landing_weight: float = 150000.0
    operating_empty_weight: float = 90000.0
    max_fuel_capacity: float = 45000.0

    # Field performance (feet) - per AC 150/5300-13A
    # These are base distances at sea level, ISA, no wind, max weight
    base_landing_distance_ft: float = 5500.0  # Landing distance required
    base_takeoff_distance_ft: float = 7000.0  # Takeoff distance required


@dataclass
class PerformanceData:
    """Performance data at current conditions."""

    # Thrust
    max_thrust: float = 0.0  # Newtons
    required_thrust: float = 0.0  # Newtons

    # Drag
    drag: float = 0.0  # Newtons

    # Fuel flow
    fuel_flow: float = 0.0  # kg/s

    # Speeds
    optimal_climb_speed: float = 280.0  # kts IAS
    optimal_cruise_speed: float = 0.78  # Mach
    optimal_descent_speed: float = 290.0  # kts IAS

    # Rates
    optimal_climb_rate: float = 2000.0  # fpm
    optimal_descent_rate: float = 1800.0  # fpm


class PerformanceModel(ABC):
    """Abstract base class for aircraft performance models."""

    @abstractmethod
    def get_envelope(self) -> PerformanceEnvelope:
        """Get the aircraft's performance envelope."""
        pass

    @abstractmethod
    def get_performance(
        self,
        altitude: float,
        speed: float,
        weight: float,
        phase: FlightPhase,
    ) -> PerformanceData:
        """
        Get performance data at current conditions.

        Args:
            altitude: Current altitude in feet
            speed: Current speed in knots TAS
            weight: Current weight in pounds
            phase: Current flight phase

        Returns:
            PerformanceData for current conditions
        """
        pass

    @abstractmethod
    def get_climb_rate(
        self,
        altitude: float,
        speed: float,
        weight: float,
    ) -> float:
        """Get optimal climb rate at current conditions."""
        pass

    @abstractmethod
    def get_fuel_flow(
        self,
        altitude: float,
        speed: float,
        weight: float,
        phase: FlightPhase,
    ) -> float:
        """Get fuel flow rate in pounds per hour."""
        pass

    @abstractmethod
    def get_landing_distance(
        self,
        weight: float,
        elevation_ft: float = 0.0,
        temperature_c: float = 15.0,
        headwind_kt: float = 0.0,
        runway_condition: str = "DRY",
    ) -> float:
        """
        Calculate required landing distance.

        Per AC 150/5300-13A and 14 CFR 25.125, accounts for:
        - Aircraft weight (lighter = shorter distance)
        - Airport elevation (higher = longer distance)
        - Temperature (hotter = longer distance)
        - Wind (headwind = shorter, tailwind = longer)
        - Runway condition (wet/contaminated = longer)

        Args:
            weight: Aircraft weight in pounds
            elevation_ft: Airport elevation in feet
            temperature_c: Temperature in Celsius
            headwind_kt: Headwind component (negative = tailwind)
            runway_condition: "DRY", "WET", "CONTAMINATED"

        Returns:
            Required landing distance in feet
        """
        pass

    @abstractmethod
    def get_takeoff_distance(
        self,
        weight: float,
        elevation_ft: float = 0.0,
        temperature_c: float = 15.0,
        headwind_kt: float = 0.0,
        runway_condition: str = "DRY",
        flap_setting: str = "NORMAL",
    ) -> float:
        """
        Calculate required takeoff distance.

        Per AC 150/5300-13A and 14 CFR 25.113, accounts for:
        - Aircraft weight (heavier = longer distance)
        - Airport elevation (higher = longer distance)
        - Temperature (hotter = longer distance)
        - Wind (headwind = shorter, tailwind = longer)
        - Runway condition (wet = longer)
        - Flap configuration

        Args:
            weight: Aircraft weight in pounds
            elevation_ft: Airport elevation in feet
            temperature_c: Temperature in Celsius
            headwind_kt: Headwind component (negative = tailwind)
            runway_condition: "DRY", "WET", "CONTAMINATED"
            flap_setting: "NORMAL", "REDUCED"

        Returns:
            Required takeoff distance in feet
        """
        pass


class OpenAPPerformanceModel(PerformanceModel):
    """
    Performance model using OpenAP library.

    OpenAP provides physics-based aircraft performance using open data.
    """

    def __init__(self, aircraft_type: str):
        """
        Initialize OpenAP model for an aircraft type.

        Args:
            aircraft_type: ICAO aircraft type designator (e.g., "B738")
        """
        if not OPENAP_AVAILABLE:
            raise RuntimeError("OpenAP is not available")

        self.aircraft_type = aircraft_type.upper()

        try:
            # Load OpenAP models
            self.properties = prop.aircraft(self.aircraft_type)
            self.thrust_model = Thrust(self.aircraft_type)
            self.drag_model = Drag(self.aircraft_type)
            self.fuel_model = FuelFlow(self.aircraft_type)
            self.wrap = WRAP(self.aircraft_type)

            logger.info(f"Loaded OpenAP model for {self.aircraft_type}")
        except Exception as e:
            logger.error(f"Failed to load OpenAP model for {aircraft_type}: {e}")
            raise

    def get_envelope(self) -> PerformanceEnvelope:
        """Get the aircraft's performance envelope from OpenAP."""
        # OpenAP returns ceiling in meters, convert to feet
        ceiling_m = self.properties.get("limits", {}).get("ceiling", 12500)  # default ~41000 ft
        ceiling_ft = ceiling_m * 3.28084  # meters to feet

        return PerformanceEnvelope(
            max_operating_speed=self.properties.get("limits", {}).get("VMO", 350),
            max_mach=self.properties.get("limits", {}).get("MMO", 0.82),
            max_altitude=ceiling_ft,
            max_takeoff_weight=self.properties.get("mtow", 180000) * 2.205,  # kg to lb
            max_landing_weight=self.properties.get("mlw", 150000) * 2.205,
            operating_empty_weight=self.properties.get("oew", 90000) * 2.205,
            max_fuel_capacity=self.properties.get("mfc", 45000) * 2.205,
        )

    def get_performance(
        self,
        altitude: float,
        speed: float,
        weight: float,
        phase: FlightPhase,
    ) -> PerformanceData:
        """Get performance data using OpenAP."""
        # Convert units
        alt_m = altitude * 0.3048  # feet to meters
        speed_ms = speed * 0.514444  # knots to m/s
        mass_kg = weight / 2.205  # pounds to kg

        # Get performance
        data = PerformanceData()

        try:
            # Thrust
            if phase in (FlightPhase.TAKEOFF_ROLL, FlightPhase.INITIAL_CLIMB):
                data.max_thrust = self.thrust_model.takeoff(alt_m, speed_ms)
            elif phase == FlightPhase.CLIMB:
                data.max_thrust = self.thrust_model.climb(alt_m, speed_ms, 0)
            elif phase == FlightPhase.CRUISE:
                data.max_thrust = self.thrust_model.cruise(alt_m, speed_ms)
            else:
                data.max_thrust = self.thrust_model.descent_idle(alt_m, speed_ms)

            # Drag (simplified)
            cd0 = self.properties.get("cd0", {}).get("clean", 0.02)
            k = 0.05  # Induced drag factor
            data.drag = self.drag_model.clean(mass_kg, speed_ms, alt_m)

            # Fuel flow
            if phase in (FlightPhase.TAKEOFF_ROLL, FlightPhase.INITIAL_CLIMB):
                # Takeoff uses max thrust - approximate with climb at low altitude with high VS
                vs = 3000 / 196.85  # High VS in m/s for takeoff
                try:
                    data.fuel_flow = self.fuel_model.climb(speed_ms, 0, vs) * 2.205 * 3600 * 1.3  # 30% more than climb
                except Exception:
                    data.fuel_flow = 8000  # Default takeoff fuel flow lb/hr
            elif phase == FlightPhase.CLIMB:
                vs = 2000 / 196.85  # Approximate VS in m/s
                try:
                    data.fuel_flow = self.fuel_model.climb(speed_ms, alt_m, vs) * 2.205 * 3600
                except Exception:
                    data.fuel_flow = 6000  # Default climb fuel flow lb/hr
            elif phase == FlightPhase.CRUISE:
                try:
                    data.fuel_flow = self.fuel_model.cruise(speed_ms, alt_m) * 2.205 * 3600  # to lb/hr
                except Exception:
                    data.fuel_flow = 5000  # Default cruise fuel flow lb/hr
            elif phase in (FlightPhase.DESCENT, FlightPhase.APPROACH):
                try:
                    data.fuel_flow = self.fuel_model.descent_idle(speed_ms, alt_m) * 2.205 * 3600
                except Exception:
                    data.fuel_flow = 2000  # Default descent fuel flow lb/hr
            elif phase.is_on_ground:
                data.fuel_flow = 1000  # Taxi/ground fuel flow lb/hr
            else:
                data.fuel_flow = 4000  # Default fuel flow lb/hr

            # Optimal speeds from WRAP
            data.optimal_climb_speed = self.wrap.climb_cas(alt_m) * 1.944  # m/s to knots
            data.optimal_cruise_speed = self.wrap.cruise_mach(alt_m)
            data.optimal_descent_speed = self.wrap.descent_cas(alt_m) * 1.944

        except Exception as e:
            logger.warning(f"OpenAP performance calculation failed: {e}")

        return data

    def get_climb_rate(
        self,
        altitude: float,
        speed: float,
        weight: float,
    ) -> float:
        """Get optimal climb rate using OpenAP."""
        try:
            alt_m = altitude * 0.3048
            mass_kg = weight / 2.205

            # Use WRAP for climb rate
            climb_rate_ms = self.wrap.climb_rate(alt_m, mass_kg)
            return climb_rate_ms * 196.85  # m/s to fpm
        except Exception:
            # Altitude-dependent fallback (climb rate decreases with altitude)
            max_rate = 3000.0
            ceiling = 41000.0
            alt_factor = max(0.1, 1.0 - altitude / ceiling)
            return max_rate * alt_factor

    def get_fuel_flow(
        self,
        altitude: float,
        speed: float,
        weight: float,
        phase: FlightPhase,
    ) -> float:
        """Get fuel flow in pounds per hour."""
        data = self.get_performance(altitude, speed, weight, phase)
        return data.fuel_flow

    def get_landing_distance(
        self,
        weight: float,
        elevation_ft: float = 0.0,
        temperature_c: float = 15.0,
        headwind_kt: float = 0.0,
        runway_condition: str = "DRY",
    ) -> float:
        """Calculate required landing distance using OpenAP data."""
        envelope = self.get_envelope()

        # Base distance at max landing weight
        base_distance = envelope.base_landing_distance_ft

        # Weight factor (lighter = shorter)
        mlw = envelope.max_landing_weight
        weight_ratio = weight / mlw if mlw > 0 else 1.0
        weight_factor = 0.7 + (0.3 * weight_ratio)  # 70-100% based on weight

        # Elevation factor (~7% increase per 1000ft)
        elevation_factor = 1.0 + (elevation_ft / 1000.0) * 0.07

        # Temperature factor (~1% increase per degree above ISA)
        isa_temp = 15.0 - (elevation_ft * 0.00198)  # ISA temperature lapse
        temp_delta = temperature_c - isa_temp
        temp_factor = 1.0 + (max(0, temp_delta) * 0.01)

        # Wind factor (~1.5% decrease per kt headwind, 2% increase per kt tailwind)
        if headwind_kt >= 0:
            wind_factor = max(0.7, 1.0 - (headwind_kt * 0.015))
        else:
            wind_factor = 1.0 + (abs(headwind_kt) * 0.02)  # Tailwind penalty

        # Runway condition factor
        condition_factors = {
            "DRY": 1.0,
            "WET": 1.15,  # 15% increase for wet
            "CONTAMINATED": 1.50,  # 50% increase for contaminated
        }
        condition_factor = condition_factors.get(runway_condition.upper(), 1.0)

        # Calculate total distance
        distance = base_distance * weight_factor * elevation_factor * temp_factor * wind_factor * condition_factor

        return distance

    def get_takeoff_distance(
        self,
        weight: float,
        elevation_ft: float = 0.0,
        temperature_c: float = 15.0,
        headwind_kt: float = 0.0,
        runway_condition: str = "DRY",
        flap_setting: str = "NORMAL",
    ) -> float:
        """Calculate required takeoff distance using OpenAP data."""
        envelope = self.get_envelope()

        # Base distance at max takeoff weight
        base_distance = envelope.base_takeoff_distance_ft

        # Weight factor (heavier = longer)
        mtow = envelope.max_takeoff_weight
        weight_ratio = weight / mtow if mtow > 0 else 1.0
        weight_factor = 0.6 + (0.4 * weight_ratio)  # 60-100% based on weight

        # Elevation factor (~7% increase per 1000ft)
        elevation_factor = 1.0 + (elevation_ft / 1000.0) * 0.07

        # Temperature factor (~1% increase per degree above ISA)
        isa_temp = 15.0 - (elevation_ft * 0.00198)
        temp_delta = temperature_c - isa_temp
        temp_factor = 1.0 + (max(0, temp_delta) * 0.01)

        # Wind factor (~1.5% decrease per kt headwind, 2.5% increase per kt tailwind)
        if headwind_kt >= 0:
            wind_factor = max(0.7, 1.0 - (headwind_kt * 0.015))
        else:
            wind_factor = 1.0 + (abs(headwind_kt) * 0.025)  # Tailwind penalty

        # Runway condition factor (per AC 25-7C)
        condition_factors = {
            "DRY": 1.0,
            "WET": 1.10,  # 10% increase for wet
            "CONTAMINATED": 1.30,  # 30% increase for contaminated
        }
        condition_factor = condition_factors.get(runway_condition.upper(), 1.0)

        # Flap setting factor
        flap_factors = {
            "NORMAL": 1.0,
            "REDUCED": 1.15,  # Reduced flaps = longer distance but better climb
        }
        flap_factor = flap_factors.get(flap_setting.upper(), 1.0)

        # Calculate total distance
        distance = base_distance * weight_factor * elevation_factor * temp_factor * wind_factor * condition_factor * flap_factor

        return distance


class SimplifiedPerformanceModel(PerformanceModel):
    """
    Simplified performance model using basic physics.

    Used when OpenAP is not available or for unsupported aircraft types.
    """

    # Default performance by aircraft category
    CATEGORY_DEFAULTS = {
        AircraftCategory.SUPER: {
            "max_speed": 340,
            "max_mach": 0.89,      # A380 MMO is 0.89
            "max_altitude": 43000,
            "climb_rate": 2000,
            "fuel_flow_cruise": 24000,  # A380 cruise ~22,000-26,000 lb/hr
            "mtow": 1268000,       # A380-800 actual MTOW
            # V-speeds (A380 typical)
            "v_ref": 140,          # A380 Vref at typical landing weight
            "v_app": 145,          # Vref + 5 kt wind additive
            "v_fe": 180,           # Max flaps extended (Config Full)
            "v_le": 270,           # Max gear extended speed
            "v_lo": 250,           # Max gear operating speed
            # Field performance (A380)
            "base_landing_distance_ft": 7500,
            "base_takeoff_distance_ft": 9600,
        },
        AircraftCategory.HEAVY: {
            "max_speed": 350,      # B777/B787/A330 VMO range
            "max_mach": 0.87,      # Average MMO for modern widebodies
            "max_altitude": 43000,
            "climb_rate": 2200,    # More realistic at MTOW
            "fuel_flow_cruise": 14000,  # Better average for B777/B787/A330
            "mtow": 650000,
            # V-speeds (B777/B787 typical)
            "v_ref": 135,          # B777 Vref at typical landing weight
            "v_app": 140,          # Vref + 5 kt wind additive
            "v_fe": 175,           # Max flaps extended (Flaps 30)
            "v_le": 270,           # Max gear extended speed
            "v_lo": 250,           # Max gear operating speed
            # Field performance (B777/B787)
            "base_landing_distance_ft": 6200,
            "base_takeoff_distance_ft": 8500,
        },
        AircraftCategory.LARGE: {
            "max_speed": 340,      # B737 VMO is 340 kt
            "max_mach": 0.82,
            "max_altitude": 41000,
            "climb_rate": 2500,    # More realistic at typical weights
            "fuel_flow_cruise": 5200,  # B737-800 cruise ~5,000-5,500 lb/hr
            "mtow": 180000,
            # V-speeds (B737/A320 typical)
            "v_ref": 130,          # B737-800 Vref at typical landing weight
            "v_app": 137,          # Vref + 5-7 kt wind additive
            "v_fe": 162,           # Max flaps extended (Flaps 40)
            "v_le": 270,           # Max gear extended speed
            "v_lo": 270,           # Max gear operating speed
            # Field performance (B737/A320)
            "base_landing_distance_ft": 5500,
            "base_takeoff_distance_ft": 7000,
        },
        AircraftCategory.SMALL: {
            "max_speed": 315,      # CRJ-900 VMO ~315 kt
            "max_mach": 0.80,      # CRJ/Citation average
            "max_altitude": 41000,  # CRJ-900 ceiling 41,000 ft
            "climb_rate": 3000,    # Regional jets climb well
            "fuel_flow_cruise": 2800,  # CRJ-900 ~3,000 lb/hr, Citations ~2,200 lb/hr
            "mtow": 75000,         # CRJ-900 MTOW ~84,500 lb
            # V-speeds (CRJ/Citation typical)
            "v_ref": 120,          # CRJ-900 Vref at typical landing weight
            "v_app": 125,          # Vref + 5 kt wind additive
            "v_fe": 150,           # Max flaps extended
            "v_le": 250,           # Max gear extended speed
            "v_lo": 250,           # Max gear operating speed
            # Field performance (CRJ/Citation)
            "base_landing_distance_ft": 4500,
            "base_takeoff_distance_ft": 5500,
        },
        AircraftCategory.LIGHT: {
            "max_speed": 140,      # C172/PA28 typical cruise ~120-140 kt
            "max_mach": 0.21,      # Irrelevant at these altitudes, but accurate
            "max_altitude": 14000,  # C172S service ceiling ~14,000 ft
            "climb_rate": 700,     # C172S ~730 fpm, PA28 ~720 fpm
            "fuel_flow_cruise": 60,  # ~10 gph = ~60 lb/hr
            "mtow": 3400,          # C172S: 2,550 lb, PA28-181: 2,550 lb
            # V-speeds (C172/PA28 typical)
            "v_ref": 60,           # 1.3 * Vso (~46 kt for C172)
            "v_app": 65,           # Short final approach speed
            "v_fe": 85,            # Vfe full flaps (C172: 85 kt)
            "v_le": 140,           # Vle (C172: 140 kt)
            "v_lo": 140,           # Vlo (same as Vle for fixed gear)
            # Field performance (C172/PA28)
            "base_landing_distance_ft": 1300,
            "base_takeoff_distance_ft": 1800,
        },
    }

    def __init__(self, category: AircraftCategory = AircraftCategory.LARGE):
        """
        Initialize simplified model.

        Args:
            category: Aircraft wake turbulence category
        """
        self.category = category
        self.defaults = self.CATEGORY_DEFAULTS.get(category, self.CATEGORY_DEFAULTS[AircraftCategory.LARGE])

    def get_envelope(self) -> PerformanceEnvelope:
        """Get performance envelope based on category."""
        return PerformanceEnvelope(
            max_operating_speed=self.defaults["max_speed"],
            max_mach=self.defaults["max_mach"],
            max_altitude=self.defaults["max_altitude"],
            max_climb_rate=self.defaults["climb_rate"],
            max_takeoff_weight=self.defaults["mtow"],
            max_landing_weight=self.defaults["mtow"] * 0.85,
            operating_empty_weight=self.defaults["mtow"] * 0.5,
            max_fuel_capacity=self.defaults["mtow"] * 0.25,
            # V-speeds
            v_ref=self.defaults["v_ref"],
            v_app=self.defaults["v_app"],
            v_fe=self.defaults["v_fe"],
            v_le=self.defaults["v_le"],
            v_lo=self.defaults["v_lo"],
            # Field performance
            base_landing_distance_ft=self.defaults.get("base_landing_distance_ft", 5500.0),
            base_takeoff_distance_ft=self.defaults.get("base_takeoff_distance_ft", 7000.0),
        )

    def get_performance(
        self,
        altitude: float,
        speed: float,
        weight: float,
        phase: FlightPhase,
    ) -> PerformanceData:
        """Get simplified performance data."""
        envelope = self.get_envelope()

        # Altitude factor (performance decreases with altitude)
        alt_factor = 1.0 - (altitude / envelope.max_altitude) * 0.5

        # Weight factor (heavier = worse performance)
        weight_factor = 1.0 - (weight / envelope.max_takeoff_weight) * 0.3

        base_climb_rate = envelope.max_climb_rate * alt_factor * weight_factor

        return PerformanceData(
            optimal_climb_speed=280,
            optimal_cruise_speed=envelope.max_mach,
            optimal_descent_speed=290,
            optimal_climb_rate=base_climb_rate,
            optimal_descent_rate=1800,
            fuel_flow=self.get_fuel_flow(altitude, speed, weight, phase),
        )

    def get_climb_rate(
        self,
        altitude: float,
        speed: float,
        weight: float,
    ) -> float:
        """Get climb rate based on altitude and weight."""
        envelope = self.get_envelope()

        # Linear decrease with altitude
        alt_factor = max(0.1, 1.0 - altitude / envelope.max_altitude)

        # Weight effect
        weight_ratio = weight / envelope.max_takeoff_weight
        weight_factor = max(0.5, 1.0 - weight_ratio * 0.4)

        return envelope.max_climb_rate * alt_factor * weight_factor

    def get_fuel_flow(
        self,
        altitude: float,
        speed: float,
        weight: float,
        phase: FlightPhase,
    ) -> float:
        """Get simplified fuel flow in lb/hr."""
        base_flow = self.defaults["fuel_flow_cruise"]

        # Phase adjustments
        if phase in (FlightPhase.TAKEOFF_ROLL, FlightPhase.INITIAL_CLIMB):
            return base_flow * 1.8
        elif phase == FlightPhase.CLIMB:
            return base_flow * 1.4
        elif phase == FlightPhase.CRUISE:
            # Altitude factor - better efficiency at altitude
            alt_factor = 1.0 - (altitude / 40000) * 0.15
            return base_flow * alt_factor
        elif phase in (FlightPhase.DESCENT, FlightPhase.APPROACH):
            return base_flow * 0.4
        elif phase.is_on_ground:
            return base_flow * 0.2
        else:
            return base_flow

    def get_landing_distance(
        self,
        weight: float,
        elevation_ft: float = 0.0,
        temperature_c: float = 15.0,
        headwind_kt: float = 0.0,
        runway_condition: str = "DRY",
    ) -> float:
        """Calculate required landing distance using simplified model."""
        envelope = self.get_envelope()

        # Base distance at max landing weight
        base_distance = envelope.base_landing_distance_ft

        # Weight factor (lighter = shorter)
        mlw = envelope.max_landing_weight
        weight_ratio = weight / mlw if mlw > 0 else 1.0
        weight_factor = 0.7 + (0.3 * weight_ratio)

        # Elevation factor (~7% increase per 1000ft)
        elevation_factor = 1.0 + (elevation_ft / 1000.0) * 0.07

        # Temperature factor (~1% increase per degree above ISA)
        isa_temp = 15.0 - (elevation_ft * 0.00198)
        temp_delta = temperature_c - isa_temp
        temp_factor = 1.0 + (max(0, temp_delta) * 0.01)

        # Wind factor
        if headwind_kt >= 0:
            wind_factor = max(0.7, 1.0 - (headwind_kt * 0.015))
        else:
            wind_factor = 1.0 + (abs(headwind_kt) * 0.02)

        # Runway condition factor
        condition_factors = {
            "DRY": 1.0,
            "WET": 1.15,
            "CONTAMINATED": 1.50,
        }
        condition_factor = condition_factors.get(runway_condition.upper(), 1.0)

        return base_distance * weight_factor * elevation_factor * temp_factor * wind_factor * condition_factor

    def get_takeoff_distance(
        self,
        weight: float,
        elevation_ft: float = 0.0,
        temperature_c: float = 15.0,
        headwind_kt: float = 0.0,
        runway_condition: str = "DRY",
        flap_setting: str = "NORMAL",
    ) -> float:
        """Calculate required takeoff distance using simplified model."""
        envelope = self.get_envelope()

        # Base distance at max takeoff weight
        base_distance = envelope.base_takeoff_distance_ft

        # Weight factor (heavier = longer)
        mtow = envelope.max_takeoff_weight
        weight_ratio = weight / mtow if mtow > 0 else 1.0
        weight_factor = 0.6 + (0.4 * weight_ratio)

        # Elevation factor (~7% increase per 1000ft)
        elevation_factor = 1.0 + (elevation_ft / 1000.0) * 0.07

        # Temperature factor (~1% increase per degree above ISA)
        isa_temp = 15.0 - (elevation_ft * 0.00198)
        temp_delta = temperature_c - isa_temp
        temp_factor = 1.0 + (max(0, temp_delta) * 0.01)

        # Wind factor
        if headwind_kt >= 0:
            wind_factor = max(0.7, 1.0 - (headwind_kt * 0.015))
        else:
            wind_factor = 1.0 + (abs(headwind_kt) * 0.025)

        # Runway condition factor
        condition_factors = {
            "DRY": 1.0,
            "WET": 1.10,
            "CONTAMINATED": 1.30,
        }
        condition_factor = condition_factors.get(runway_condition.upper(), 1.0)

        # Flap setting factor
        flap_factors = {
            "NORMAL": 1.0,
            "REDUCED": 1.15,
        }
        flap_factor = flap_factors.get(flap_setting.upper(), 1.0)

        return base_distance * weight_factor * elevation_factor * temp_factor * wind_factor * condition_factor * flap_factor


def create_performance_model(
    aircraft_type: str, category: AircraftCategory
) -> PerformanceModel:
    """
    Factory function to create appropriate performance model.

    Tries OpenAP first, falls back to simplified model.

    Args:
        aircraft_type: ICAO aircraft type designator
        category: Wake turbulence category

    Returns:
        PerformanceModel instance
    """
    if OPENAP_AVAILABLE:
        try:
            return OpenAPPerformanceModel(aircraft_type)
        except Exception as e:
            logger.warning(
                f"Could not create OpenAP model for {aircraft_type}, "
                f"falling back to simplified: {e}"
            )

    return SimplifiedPerformanceModel(category)


# Common aircraft type mappings
AIRCRAFT_CATEGORIES = {
    # Super
    "A388": AircraftCategory.SUPER,
    "A380": AircraftCategory.SUPER,
    # Heavy
    # Note: B757 requires HEAVY wake separation per FAA 7110.65 despite LARGE MTOW category
    "B752": AircraftCategory.HEAVY,  # B757-200 (special wake treatment)
    "B753": AircraftCategory.HEAVY,  # B757-300 (special wake treatment)
    "B763": AircraftCategory.HEAVY,  # B767-300
    "B764": AircraftCategory.HEAVY,  # B767-400
    "B744": AircraftCategory.HEAVY,
    "B748": AircraftCategory.HEAVY,
    "B772": AircraftCategory.HEAVY,
    "B77L": AircraftCategory.HEAVY,
    "B77W": AircraftCategory.HEAVY,
    "B788": AircraftCategory.HEAVY,
    "B789": AircraftCategory.HEAVY,
    "B78X": AircraftCategory.HEAVY,
    "A332": AircraftCategory.HEAVY,
    "A333": AircraftCategory.HEAVY,
    "A339": AircraftCategory.HEAVY,
    "A342": AircraftCategory.HEAVY,
    "A343": AircraftCategory.HEAVY,
    "A359": AircraftCategory.HEAVY,
    "A35K": AircraftCategory.HEAVY,
    "MD11": AircraftCategory.HEAVY,  # MD-11
    "DC10": AircraftCategory.HEAVY,  # DC-10
    # Large
    "B737": AircraftCategory.LARGE,
    "B738": AircraftCategory.LARGE,
    "B739": AircraftCategory.LARGE,
    "B38M": AircraftCategory.LARGE,
    "B39M": AircraftCategory.LARGE,
    "A318": AircraftCategory.LARGE,
    "A319": AircraftCategory.LARGE,
    "A320": AircraftCategory.LARGE,
    "A321": AircraftCategory.LARGE,
    "A20N": AircraftCategory.LARGE,
    "A21N": AircraftCategory.LARGE,
    "E170": AircraftCategory.LARGE,
    "E175": AircraftCategory.LARGE,
    "E190": AircraftCategory.LARGE,
    "E195": AircraftCategory.LARGE,
    # Small
    "CRJ2": AircraftCategory.SMALL,
    "CRJ7": AircraftCategory.SMALL,
    "CRJ9": AircraftCategory.SMALL,
    "E145": AircraftCategory.SMALL,
    "E135": AircraftCategory.SMALL,
    "C560": AircraftCategory.SMALL,  # Citation V
    "C680": AircraftCategory.SMALL,  # Citation Sovereign
    "C750": AircraftCategory.SMALL,  # Citation X
    "GLF5": AircraftCategory.SMALL,  # Gulfstream V
    "GLF6": AircraftCategory.SMALL,  # Gulfstream G650
    "PC12": AircraftCategory.SMALL,  # Pilatus PC-12
    "BE20": AircraftCategory.SMALL,  # King Air 200
    "BE30": AircraftCategory.SMALL,  # King Air 300
    "BE35": AircraftCategory.SMALL,  # King Air 350
    # Light
    "C172": AircraftCategory.LIGHT,
    "C182": AircraftCategory.LIGHT,
    "C206": AircraftCategory.LIGHT,  # Cessna 206
    "PA28": AircraftCategory.LIGHT,
    "PA32": AircraftCategory.LIGHT,
    "PA46": AircraftCategory.LIGHT,  # Piper Malibu/M-class
    "SR22": AircraftCategory.LIGHT,  # Cirrus SR22
    "DA40": AircraftCategory.LIGHT,  # Diamond DA40
    "DA42": AircraftCategory.LIGHT,  # Diamond DA42
}


def get_aircraft_category(aircraft_type: str) -> AircraftCategory:
    """Get the category for an aircraft type."""
    return AIRCRAFT_CATEGORIES.get(aircraft_type.upper(), AircraftCategory.LARGE)
