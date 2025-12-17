"""
Atmospheric model for the simulation.

Implements the International Standard Atmosphere (ISA) model
for calculating atmospheric conditions at various altitudes.
"""

from __future__ import annotations

import math
from dataclasses import dataclass


# ISA Constants
SEA_LEVEL_TEMPERATURE_K = 288.15  # Kelvin (15°C)
SEA_LEVEL_PRESSURE_PA = 101325.0  # Pascals
SEA_LEVEL_DENSITY = 1.225  # kg/m³
TEMPERATURE_LAPSE_RATE = 0.0065  # K/m (up to tropopause)
TROPOPAUSE_ALTITUDE_M = 11000  # meters
TROPOPAUSE_TEMPERATURE_K = 216.65  # Kelvin (-56.5°C)
GAS_CONSTANT = 287.05  # J/(kg·K)
GRAVITY = 9.80665  # m/s²
GAMMA = 1.4  # Ratio of specific heats for air

# Conversion factors
FEET_TO_METERS = 0.3048
METERS_TO_FEET = 3.28084
KNOTS_TO_MS = 0.514444
MS_TO_KNOTS = 1.94384


@dataclass
class AtmosphericConditions:
    """Atmospheric conditions at a given altitude."""

    altitude_ft: float  # Feet MSL
    temperature_k: float  # Kelvin
    temperature_c: float  # Celsius
    pressure_pa: float  # Pascals
    density: float  # kg/m³
    speed_of_sound: float  # m/s
    speed_of_sound_kts: float  # Knots

    @property
    def pressure_inhg(self) -> float:
        """Pressure in inches of mercury."""
        return self.pressure_pa * 0.0002953

    @property
    def pressure_mb(self) -> float:
        """Pressure in millibars."""
        return self.pressure_pa / 100.0

    @property
    def density_ratio(self) -> float:
        """Ratio of density to sea level density (sigma)."""
        return self.density / SEA_LEVEL_DENSITY


class Atmosphere:
    """
    International Standard Atmosphere (ISA) model.

    Provides atmospheric conditions at any altitude based on the
    ISA model. Can also apply temperature deviations from ISA.
    """

    def __init__(self, isa_deviation_c: float = 0.0):
        """
        Initialize atmosphere with optional ISA deviation.

        Args:
            isa_deviation_c: Temperature deviation from ISA in Celsius
                            (positive = warmer than standard)
        """
        self.isa_deviation_c = isa_deviation_c

    def at_altitude(self, altitude_ft: float) -> AtmosphericConditions:
        """
        Calculate atmospheric conditions at a given altitude.

        Args:
            altitude_ft: Altitude in feet MSL

        Returns:
            AtmosphericConditions at that altitude
        """
        altitude_m = altitude_ft * FEET_TO_METERS

        # Calculate temperature based on altitude region
        if altitude_m <= TROPOPAUSE_ALTITUDE_M:
            # Troposphere: temperature decreases linearly
            temperature_k = SEA_LEVEL_TEMPERATURE_K - TEMPERATURE_LAPSE_RATE * altitude_m
        else:
            # Stratosphere: temperature is constant (simplified)
            temperature_k = TROPOPAUSE_TEMPERATURE_K

        # Apply ISA deviation
        temperature_k += self.isa_deviation_c

        # Calculate pressure
        if altitude_m <= TROPOPAUSE_ALTITUDE_M:
            # Troposphere pressure formula
            exponent = GRAVITY / (TEMPERATURE_LAPSE_RATE * GAS_CONSTANT)
            pressure_pa = SEA_LEVEL_PRESSURE_PA * (
                (temperature_k - self.isa_deviation_c) / SEA_LEVEL_TEMPERATURE_K
            ) ** exponent
        else:
            # Stratosphere pressure formula (isothermal)
            tropo_pressure = SEA_LEVEL_PRESSURE_PA * (
                TROPOPAUSE_TEMPERATURE_K / SEA_LEVEL_TEMPERATURE_K
            ) ** (GRAVITY / (TEMPERATURE_LAPSE_RATE * GAS_CONSTANT))

            altitude_above_tropo = altitude_m - TROPOPAUSE_ALTITUDE_M
            pressure_pa = tropo_pressure * math.exp(
                -GRAVITY * altitude_above_tropo / (GAS_CONSTANT * TROPOPAUSE_TEMPERATURE_K)
            )

        # Calculate density from ideal gas law
        density = pressure_pa / (GAS_CONSTANT * temperature_k)

        # Calculate speed of sound
        speed_of_sound = math.sqrt(GAMMA * GAS_CONSTANT * temperature_k)

        return AtmosphericConditions(
            altitude_ft=altitude_ft,
            temperature_k=temperature_k,
            temperature_c=temperature_k - 273.15,
            pressure_pa=pressure_pa,
            density=density,
            speed_of_sound=speed_of_sound,
            speed_of_sound_kts=speed_of_sound * MS_TO_KNOTS,
        )

    def mach_to_tas(self, mach: float, altitude_ft: float) -> float:
        """
        Convert Mach number to True Airspeed.

        Args:
            mach: Mach number
            altitude_ft: Altitude in feet MSL

        Returns:
            True airspeed in knots
        """
        conditions = self.at_altitude(altitude_ft)
        return mach * conditions.speed_of_sound_kts

    def tas_to_mach(self, tas_kts: float, altitude_ft: float) -> float:
        """
        Convert True Airspeed to Mach number.

        Args:
            tas_kts: True airspeed in knots
            altitude_ft: Altitude in feet MSL

        Returns:
            Mach number
        """
        conditions = self.at_altitude(altitude_ft)
        return tas_kts / conditions.speed_of_sound_kts

    def cas_to_tas(self, cas_kts: float, altitude_ft: float) -> float:
        """
        Convert Calibrated Airspeed to True Airspeed.

        This is a simplified conversion that works well for subsonic flight.

        Args:
            cas_kts: Calibrated airspeed in knots (≈ IAS at low altitude)
            altitude_ft: Altitude in feet MSL

        Returns:
            True airspeed in knots
        """
        conditions = self.at_altitude(altitude_ft)

        # Simplified conversion using density ratio
        # TAS = CAS / sqrt(sigma)
        sigma = conditions.density_ratio
        return cas_kts / math.sqrt(sigma) if sigma > 0 else cas_kts

    def tas_to_cas(self, tas_kts: float, altitude_ft: float) -> float:
        """
        Convert True Airspeed to Calibrated Airspeed.

        Args:
            tas_kts: True airspeed in knots
            altitude_ft: Altitude in feet MSL

        Returns:
            Calibrated airspeed in knots
        """
        conditions = self.at_altitude(altitude_ft)
        sigma = conditions.density_ratio
        return tas_kts * math.sqrt(sigma)

    def pressure_altitude(self, indicated_altitude_ft: float, altimeter_setting_inhg: float) -> float:
        """
        Convert indicated altitude to pressure altitude.

        Args:
            indicated_altitude_ft: Indicated altitude from altimeter
            altimeter_setting_inhg: Altimeter setting in inches of mercury

        Returns:
            Pressure altitude in feet
        """
        # Standard altimeter setting is 29.92 inHg
        # Each 0.01 inHg difference equals approximately 10 feet
        standard_setting = 29.92
        difference = (standard_setting - altimeter_setting_inhg) * 1000
        return indicated_altitude_ft + difference

    def density_altitude(self, pressure_altitude_ft: float) -> float:
        """
        Calculate density altitude.

        Args:
            pressure_altitude_ft: Pressure altitude in feet

        Returns:
            Density altitude in feet
        """
        conditions = self.at_altitude(pressure_altitude_ft)

        # Calculate ISA temperature at this pressure altitude
        isa_temp_k = SEA_LEVEL_TEMPERATURE_K - TEMPERATURE_LAPSE_RATE * (
            pressure_altitude_ft * FEET_TO_METERS
        )

        # Density altitude increases with temperature
        if isa_temp_k > 0:
            temp_ratio = conditions.temperature_k / isa_temp_k
            density_alt = pressure_altitude_ft + (temp_ratio - 1) * pressure_altitude_ft
            return density_alt

        return pressure_altitude_ft
