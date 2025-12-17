"""
Tests for atmospheric model.

Tests cover:
- AtmosphericConditions dataclass properties
- Atmosphere ISA calculations
- Temperature variations with altitude
- Pressure calculations in troposphere and stratosphere
- Density calculations
- Speed of sound calculations
- Airspeed conversions (TAS, CAS, Mach)
- Pressure and density altitude calculations
"""

import pytest
import math

from atcsim.physics.atmosphere import (
    Atmosphere,
    AtmosphericConditions,
    SEA_LEVEL_TEMPERATURE_K,
    SEA_LEVEL_PRESSURE_PA,
    SEA_LEVEL_DENSITY,
    TROPOPAUSE_ALTITUDE_M,
    TROPOPAUSE_TEMPERATURE_K,
    FEET_TO_METERS,
    METERS_TO_FEET,
)


class TestAtmosphericConditions:
    """Tests for AtmosphericConditions dataclass."""

    @pytest.fixture
    def sea_level_conditions(self):
        """Standard sea level conditions."""
        return AtmosphericConditions(
            altitude_ft=0,
            temperature_k=SEA_LEVEL_TEMPERATURE_K,
            temperature_c=15.0,
            pressure_pa=SEA_LEVEL_PRESSURE_PA,
            density=SEA_LEVEL_DENSITY,
            speed_of_sound=340.3,
            speed_of_sound_kts=661.5,
        )

    def test_pressure_inhg(self, sea_level_conditions):
        """Test pressure in inches of mercury."""
        result = sea_level_conditions.pressure_inhg

        # Sea level is approximately 29.92 inHg
        assert pytest.approx(result, rel=0.01) == 29.92

    def test_pressure_mb(self, sea_level_conditions):
        """Test pressure in millibars."""
        result = sea_level_conditions.pressure_mb

        # Sea level is approximately 1013.25 mb
        assert pytest.approx(result, rel=0.01) == 1013.25

    def test_density_ratio_sea_level(self, sea_level_conditions):
        """Test density ratio at sea level is 1.0."""
        result = sea_level_conditions.density_ratio

        assert pytest.approx(result, rel=0.01) == 1.0


class TestAtmosphere:
    """Tests for Atmosphere class."""

    @pytest.fixture
    def standard_atmosphere(self):
        """Create a standard atmosphere (no ISA deviation)."""
        return Atmosphere(isa_deviation_c=0.0)

    @pytest.fixture
    def warm_atmosphere(self):
        """Create a warm atmosphere (ISA + 10°C)."""
        return Atmosphere(isa_deviation_c=10.0)

    @pytest.fixture
    def cold_atmosphere(self):
        """Create a cold atmosphere (ISA - 15°C)."""
        return Atmosphere(isa_deviation_c=-15.0)

    def test_initialization_default(self, standard_atmosphere):
        """Test default initialization."""
        assert standard_atmosphere.isa_deviation_c == 0.0

    def test_initialization_with_deviation(self):
        """Test initialization with ISA deviation."""
        atm = Atmosphere(isa_deviation_c=10.0)
        assert atm.isa_deviation_c == 10.0


class TestAtmosphereSeaLevel:
    """Tests for sea level conditions."""

    @pytest.fixture
    def atmosphere(self):
        return Atmosphere()

    def test_temperature_at_sea_level(self, atmosphere):
        """Test temperature at sea level."""
        conditions = atmosphere.at_altitude(0)

        assert pytest.approx(conditions.temperature_k, rel=0.01) == SEA_LEVEL_TEMPERATURE_K
        assert pytest.approx(conditions.temperature_c, rel=0.1) == 15.0

    def test_pressure_at_sea_level(self, atmosphere):
        """Test pressure at sea level."""
        conditions = atmosphere.at_altitude(0)

        assert pytest.approx(conditions.pressure_pa, rel=0.01) == SEA_LEVEL_PRESSURE_PA

    def test_density_at_sea_level(self, atmosphere):
        """Test density at sea level."""
        conditions = atmosphere.at_altitude(0)

        assert pytest.approx(conditions.density, rel=0.01) == SEA_LEVEL_DENSITY

    def test_speed_of_sound_at_sea_level(self, atmosphere):
        """Test speed of sound at sea level."""
        conditions = atmosphere.at_altitude(0)

        # Speed of sound at ISA sea level is approximately 340 m/s or 661 knots
        assert pytest.approx(conditions.speed_of_sound, rel=0.01) == 340.3
        assert pytest.approx(conditions.speed_of_sound_kts, rel=0.01) == 661.5


class TestAtmosphereTroposphere:
    """Tests for tropospheric conditions (0 to ~36,000 ft)."""

    @pytest.fixture
    def atmosphere(self):
        return Atmosphere()

    def test_temperature_decreases_with_altitude(self, atmosphere):
        """Test that temperature decreases in troposphere."""
        sea_level = atmosphere.at_altitude(0)
        fl100 = atmosphere.at_altitude(10000)
        fl200 = atmosphere.at_altitude(20000)

        assert fl100.temperature_k < sea_level.temperature_k
        assert fl200.temperature_k < fl100.temperature_k

    def test_temperature_at_10000ft(self, atmosphere):
        """Test temperature at 10,000 ft."""
        conditions = atmosphere.at_altitude(10000)

        # ISA temperature at 10,000 ft is approximately -4.8°C
        assert pytest.approx(conditions.temperature_c, abs=1.0) == -4.8

    def test_temperature_at_20000ft(self, atmosphere):
        """Test temperature at 20,000 ft."""
        conditions = atmosphere.at_altitude(20000)

        # ISA temperature at 20,000 ft is approximately -24.6°C
        assert pytest.approx(conditions.temperature_c, abs=1.0) == -24.6

    def test_pressure_decreases_with_altitude(self, atmosphere):
        """Test that pressure decreases with altitude."""
        sea_level = atmosphere.at_altitude(0)
        fl100 = atmosphere.at_altitude(10000)
        fl200 = atmosphere.at_altitude(20000)

        assert fl100.pressure_pa < sea_level.pressure_pa
        assert fl200.pressure_pa < fl100.pressure_pa

    def test_pressure_at_18000ft(self, atmosphere):
        """Test pressure at 18,000 ft (transition altitude)."""
        conditions = atmosphere.at_altitude(18000)

        # Pressure at 18,000 ft is approximately 50% of sea level
        assert conditions.pressure_pa < SEA_LEVEL_PRESSURE_PA * 0.6
        assert conditions.pressure_pa > SEA_LEVEL_PRESSURE_PA * 0.4

    def test_density_decreases_with_altitude(self, atmosphere):
        """Test that density decreases with altitude."""
        sea_level = atmosphere.at_altitude(0)
        fl100 = atmosphere.at_altitude(10000)

        assert fl100.density < sea_level.density

    def test_density_ratio_at_altitude(self, atmosphere):
        """Test density ratio at altitude."""
        conditions = atmosphere.at_altitude(30000)

        # At 30,000 ft, density is roughly 40% of sea level
        assert conditions.density_ratio < 0.5
        assert conditions.density_ratio > 0.3


class TestAtmosphereStratosphere:
    """Tests for stratospheric conditions (above ~36,000 ft)."""

    @pytest.fixture
    def atmosphere(self):
        return Atmosphere()

    def test_temperature_constant_in_stratosphere(self, atmosphere):
        """Test that temperature is constant in stratosphere."""
        fl360 = atmosphere.at_altitude(36089)  # Near tropopause
        fl400 = atmosphere.at_altitude(40000)
        fl450 = atmosphere.at_altitude(45000)

        # Temperature should be approximately constant (with ISA deviation)
        assert pytest.approx(fl400.temperature_k, abs=1.0) == fl360.temperature_k
        assert pytest.approx(fl450.temperature_k, abs=1.0) == fl400.temperature_k

    def test_temperature_at_tropopause(self, atmosphere):
        """Test temperature at tropopause."""
        # Tropopause is at about 36,089 ft (11,000 m)
        tropopause_ft = TROPOPAUSE_ALTITUDE_M * METERS_TO_FEET
        conditions = atmosphere.at_altitude(tropopause_ft)

        assert pytest.approx(conditions.temperature_k, abs=1.0) == TROPOPAUSE_TEMPERATURE_K

    def test_pressure_continues_decreasing_in_stratosphere(self, atmosphere):
        """Test that pressure continues to decrease in stratosphere."""
        fl380 = atmosphere.at_altitude(38000)
        fl410 = atmosphere.at_altitude(41000)

        assert fl410.pressure_pa < fl380.pressure_pa


class TestAtmosphereISADeviation:
    """Tests for ISA temperature deviation."""

    def test_warm_day_increases_temperature(self):
        """Test that positive ISA deviation increases temperature."""
        standard = Atmosphere(isa_deviation_c=0.0)
        warm = Atmosphere(isa_deviation_c=20.0)

        std_conditions = standard.at_altitude(10000)
        warm_conditions = warm.at_altitude(10000)

        assert warm_conditions.temperature_k > std_conditions.temperature_k
        assert pytest.approx(
            warm_conditions.temperature_k - std_conditions.temperature_k, abs=0.1
        ) == 20.0

    def test_cold_day_decreases_temperature(self):
        """Test that negative ISA deviation decreases temperature."""
        standard = Atmosphere(isa_deviation_c=0.0)
        cold = Atmosphere(isa_deviation_c=-15.0)

        std_conditions = standard.at_altitude(10000)
        cold_conditions = cold.at_altitude(10000)

        assert cold_conditions.temperature_k < std_conditions.temperature_k


class TestAtmosphereAirspeedConversions:
    """Tests for airspeed conversions."""

    @pytest.fixture
    def atmosphere(self):
        return Atmosphere()

    def test_mach_to_tas_sea_level(self, atmosphere):
        """Test Mach to TAS conversion at sea level."""
        # Mach 1 at sea level should be approximately 661 knots
        tas = atmosphere.mach_to_tas(1.0, 0)

        assert pytest.approx(tas, rel=0.01) == 661.5

    def test_mach_to_tas_at_altitude(self, atmosphere):
        """Test Mach to TAS conversion at altitude."""
        # At 35,000 ft, speed of sound is lower, so TAS for same Mach is lower
        tas_sea_level = atmosphere.mach_to_tas(0.80, 0)
        tas_fl350 = atmosphere.mach_to_tas(0.80, 35000)

        assert tas_fl350 < tas_sea_level

    def test_tas_to_mach_roundtrip(self, atmosphere):
        """Test TAS to Mach and back."""
        original_mach = 0.78
        altitude = 35000

        tas = atmosphere.mach_to_tas(original_mach, altitude)
        recovered_mach = atmosphere.tas_to_mach(tas, altitude)

        assert pytest.approx(recovered_mach, rel=0.001) == original_mach

    def test_cas_to_tas_sea_level(self, atmosphere):
        """Test CAS to TAS conversion at sea level."""
        # At sea level, CAS ≈ TAS (density ratio = 1)
        cas = 250.0
        tas = atmosphere.cas_to_tas(cas, 0)

        assert pytest.approx(tas, rel=0.01) == cas

    def test_cas_to_tas_at_altitude(self, atmosphere):
        """Test CAS to TAS conversion at altitude."""
        # At altitude, TAS > CAS due to lower air density
        cas = 250.0
        tas = atmosphere.cas_to_tas(cas, 30000)

        assert tas > cas

    def test_tas_to_cas_roundtrip(self, atmosphere):
        """Test TAS to CAS and back."""
        original_cas = 280.0
        altitude = 25000

        tas = atmosphere.cas_to_tas(original_cas, altitude)
        recovered_cas = atmosphere.tas_to_cas(tas, altitude)

        assert pytest.approx(recovered_cas, rel=0.001) == original_cas

    def test_cas_tas_relationship_at_altitude(self, atmosphere):
        """Test CAS/TAS relationship increases with altitude."""
        cas = 280.0

        ratio_10k = atmosphere.cas_to_tas(cas, 10000) / cas
        ratio_30k = atmosphere.cas_to_tas(cas, 30000) / cas

        # TAS/CAS ratio should increase with altitude
        assert ratio_30k > ratio_10k


class TestAtmospherePressureAltitude:
    """Tests for pressure altitude calculations."""

    @pytest.fixture
    def atmosphere(self):
        return Atmosphere()

    def test_pressure_altitude_standard_setting(self, atmosphere):
        """Test pressure altitude with standard altimeter setting."""
        # With standard setting (29.92 inHg), pressure altitude = indicated altitude
        pressure_alt = atmosphere.pressure_altitude(10000, 29.92)

        assert pytest.approx(pressure_alt, abs=10) == 10000

    def test_pressure_altitude_low_pressure(self, atmosphere):
        """Test pressure altitude with low pressure (below standard)."""
        # Lower pressure = higher pressure altitude
        # 29.82 inHg is 0.10 lower than standard ≈ 100 ft higher
        pressure_alt = atmosphere.pressure_altitude(10000, 29.82)

        assert pressure_alt > 10000
        assert pytest.approx(pressure_alt, abs=20) == 10100

    def test_pressure_altitude_high_pressure(self, atmosphere):
        """Test pressure altitude with high pressure (above standard)."""
        # Higher pressure = lower pressure altitude
        pressure_alt = atmosphere.pressure_altitude(10000, 30.02)

        assert pressure_alt < 10000


class TestAtmosphereDensityAltitude:
    """Tests for density altitude calculations."""

    @pytest.fixture
    def standard_atmosphere(self):
        return Atmosphere(isa_deviation_c=0.0)

    @pytest.fixture
    def warm_atmosphere(self):
        return Atmosphere(isa_deviation_c=20.0)

    def test_density_altitude_standard_day(self, standard_atmosphere):
        """Test density altitude on standard day."""
        # On a standard day, density altitude ≈ pressure altitude
        density_alt = standard_atmosphere.density_altitude(5000)

        assert pytest.approx(density_alt, rel=0.05) == 5000

    def test_density_altitude_hot_day(self, warm_atmosphere):
        """Test density altitude on hot day."""
        # On a hot day, density altitude > pressure altitude
        density_alt = warm_atmosphere.density_altitude(5000)

        assert density_alt > 5000


class TestAtmosphereIntegration:
    """Integration tests for atmosphere calculations."""

    @pytest.fixture
    def atmosphere(self):
        return Atmosphere()

    def test_flight_profile_conditions(self, atmosphere):
        """Test atmospheric conditions throughout a typical flight profile."""
        # Departure (sea level)
        departure = atmosphere.at_altitude(0)
        assert departure.temperature_c > 10  # Reasonable surface temp

        # Initial climb (10,000 ft)
        climb = atmosphere.at_altitude(10000)
        assert climb.temperature_c < departure.temperature_c

        # Cruise (35,000 ft)
        cruise = atmosphere.at_altitude(35000)
        assert cruise.temperature_c < climb.temperature_c
        assert cruise.density < departure.density * 0.5

        # Speed of sound decreases with temperature
        assert cruise.speed_of_sound < departure.speed_of_sound

    def test_mach_cruise_at_typical_altitude(self, atmosphere):
        """Test Mach 0.78 cruise at FL350."""
        altitude = 35000
        mach = 0.78

        tas = atmosphere.mach_to_tas(mach, altitude)
        conditions = atmosphere.at_altitude(altitude)

        # TAS should be reasonable for high-altitude cruise
        assert 445 < tas < 550  # Typical cruise TAS range

        # Verify calculation consistency
        calculated_mach = tas / conditions.speed_of_sound_kts
        assert pytest.approx(calculated_mach, rel=0.001) == mach

    def test_250kts_below_10000ft(self, atmosphere):
        """Test 250 KIAS limit below 10,000 ft."""
        altitude = 8000
        cas = 250.0

        tas = atmosphere.cas_to_tas(cas, altitude)

        # TAS should be slightly higher than CAS at 8000 ft
        assert tas > cas
        assert tas < cas * 1.15  # Reasonable ratio
