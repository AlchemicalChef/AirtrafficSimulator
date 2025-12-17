"""
Tests for weather data schemas and models.

Tests data structures for aviation weather products including
METAR, TAF, PIREPs, SIGMETs, and AIRMETs.
"""

import pytest
from datetime import datetime, timezone, timedelta
from atcsim.data.schemas.weather import (
    FlightCategory,
    CloudType,
    WeatherPhenomenon,
    WeatherIntensity,
    TurbulenceIntensity,
    IcingIntensity,
    IcingType,
    SigmetType,
    CloudLayer,
    WeatherCondition,
    Wind,
    Visibility,
    METAR,
    TAFPeriod,
    TAF,
    PIREP,
    SIGMETArea,
    SIGMET,
    AIRMET,
    WindsAloft,
    WeatherSummary,
)


class TestFlightCategory:
    """Tests for FlightCategory enumeration."""

    def test_categories_exist(self):
        """Test all flight categories are defined."""
        assert FlightCategory.VFR is not None
        assert FlightCategory.MVFR is not None
        assert FlightCategory.IFR is not None
        assert FlightCategory.LIFR is not None

    def test_category_ordering(self):
        """Test categories have correct ordering (VFR best, LIFR worst)."""
        assert FlightCategory.VFR.value < FlightCategory.MVFR.value
        assert FlightCategory.MVFR.value < FlightCategory.IFR.value
        assert FlightCategory.IFR.value < FlightCategory.LIFR.value


class TestCloudType:
    """Tests for CloudType enumeration."""

    def test_cloud_types_exist(self):
        """Test all cloud types are defined."""
        assert CloudType.SKC.value == "SKC"
        assert CloudType.CLR.value == "CLR"
        assert CloudType.FEW.value == "FEW"
        assert CloudType.SCT.value == "SCT"
        assert CloudType.BKN.value == "BKN"
        assert CloudType.OVC.value == "OVC"
        assert CloudType.VV.value == "VV"


class TestWeatherPhenomenon:
    """Tests for WeatherPhenomenon enumeration."""

    def test_precipitation_types(self):
        """Test precipitation phenomena exist."""
        assert WeatherPhenomenon.RA.value == "RA"
        assert WeatherPhenomenon.SN.value == "SN"
        assert WeatherPhenomenon.DZ.value == "DZ"
        assert WeatherPhenomenon.GR.value == "GR"

    def test_obscuration_types(self):
        """Test obscuration phenomena exist."""
        assert WeatherPhenomenon.FG.value == "FG"
        assert WeatherPhenomenon.BR.value == "BR"
        assert WeatherPhenomenon.HZ.value == "HZ"
        assert WeatherPhenomenon.VA.value == "VA"

    def test_other_types(self):
        """Test other phenomena exist."""
        assert WeatherPhenomenon.TS.value == "TS"
        assert WeatherPhenomenon.SQ.value == "SQ"
        assert WeatherPhenomenon.FC.value == "FC"


class TestWeatherIntensity:
    """Tests for WeatherIntensity enumeration."""

    def test_intensity_values(self):
        """Test intensity values match METAR conventions."""
        assert WeatherIntensity.LIGHT.value == "-"
        assert WeatherIntensity.MODERATE.value == ""
        assert WeatherIntensity.HEAVY.value == "+"
        assert WeatherIntensity.VICINITY.value == "VC"


class TestTurbulenceIntensity:
    """Tests for TurbulenceIntensity enumeration."""

    def test_turbulence_levels(self):
        """Test turbulence levels are ordered."""
        assert TurbulenceIntensity.NONE.value < TurbulenceIntensity.LIGHT.value
        assert TurbulenceIntensity.LIGHT.value < TurbulenceIntensity.MODERATE.value
        assert TurbulenceIntensity.MODERATE.value < TurbulenceIntensity.SEVERE.value


class TestIcingIntensity:
    """Tests for IcingIntensity enumeration."""

    def test_icing_levels(self):
        """Test icing levels are ordered."""
        assert IcingIntensity.NONE.value < IcingIntensity.TRACE.value
        assert IcingIntensity.TRACE.value < IcingIntensity.LIGHT.value
        assert IcingIntensity.LIGHT.value < IcingIntensity.MODERATE.value
        assert IcingIntensity.MODERATE.value < IcingIntensity.SEVERE.value


class TestCloudLayer:
    """Tests for CloudLayer class."""

    def test_cloud_layer_creation(self):
        """Test cloud layer creation."""
        layer = CloudLayer(
            coverage=CloudType.BKN,
            base_ft_agl=5000,
        )
        assert layer.coverage == CloudType.BKN
        assert layer.base_ft_agl == 5000
        assert layer.cloud_type is None

    def test_cloud_layer_with_type(self):
        """Test cloud layer with CB/TCU."""
        layer = CloudLayer(
            coverage=CloudType.SCT,
            base_ft_agl=3000,
            cloud_type="CB",
        )
        assert layer.cloud_type == "CB"

    def test_cloud_layer_str(self):
        """Test cloud layer string representation."""
        layer = CloudLayer(coverage=CloudType.BKN, base_ft_agl=5000)
        assert str(layer) == "BKN5000"

    def test_cloud_layer_str_with_type(self):
        """Test cloud layer string with cloud type."""
        layer = CloudLayer(coverage=CloudType.SCT, base_ft_agl=3000, cloud_type="CB")
        assert str(layer) == "SCT3000CB"


class TestWeatherCondition:
    """Tests for WeatherCondition class."""

    def test_weather_condition_creation(self):
        """Test weather condition creation."""
        condition = WeatherCondition(
            phenomena=[WeatherPhenomenon.RA],
            intensity=WeatherIntensity.LIGHT,
        )
        assert WeatherPhenomenon.RA in condition.phenomena
        assert condition.intensity == WeatherIntensity.LIGHT

    def test_weather_condition_multiple_phenomena(self):
        """Test condition with multiple phenomena."""
        condition = WeatherCondition(
            phenomena=[WeatherPhenomenon.TS, WeatherPhenomenon.RA],
            intensity=WeatherIntensity.HEAVY,
        )
        assert len(condition.phenomena) == 2

    def test_weather_condition_str_light_rain(self):
        """Test string representation of light rain."""
        condition = WeatherCondition(
            phenomena=[WeatherPhenomenon.RA],
            intensity=WeatherIntensity.LIGHT,
        )
        assert str(condition) == "-RA"

    def test_weather_condition_str_heavy_rain(self):
        """Test string representation of heavy rain."""
        condition = WeatherCondition(
            phenomena=[WeatherPhenomenon.RA],
            intensity=WeatherIntensity.HEAVY,
        )
        assert str(condition) == "+RA"

    def test_weather_condition_str_thunderstorm(self):
        """Test string representation of thunderstorm."""
        condition = WeatherCondition(
            phenomena=[WeatherPhenomenon.TS, WeatherPhenomenon.RA],
            intensity=WeatherIntensity.MODERATE,
        )
        assert str(condition) == "TSRA"

    def test_weather_condition_str_with_descriptor(self):
        """Test condition with descriptor."""
        condition = WeatherCondition(
            phenomena=[WeatherPhenomenon.RA],
            intensity=WeatherIntensity.MODERATE,
            descriptor="SH",
        )
        assert str(condition) == "SHRA"


class TestWind:
    """Tests for Wind class."""

    def test_wind_creation(self):
        """Test wind creation."""
        wind = Wind(direction_degrees=270, speed_kt=15)
        assert wind.direction_degrees == 270
        assert wind.speed_kt == 15
        assert wind.gust_kt is None

    def test_wind_with_gusts(self):
        """Test wind with gusts."""
        wind = Wind(direction_degrees=270, speed_kt=15, gust_kt=25)
        assert wind.gust_kt == 25

    def test_wind_is_variable(self):
        """Test variable wind detection."""
        variable = Wind(direction_degrees=None, speed_kt=5)
        assert variable.is_variable is True

        steady = Wind(direction_degrees=270, speed_kt=15)
        assert steady.is_variable is False

    def test_wind_is_gusty(self):
        """Test gusty wind detection."""
        gusty = Wind(direction_degrees=270, speed_kt=15, gust_kt=25)
        assert gusty.is_gusty is True

        not_gusty = Wind(direction_degrees=270, speed_kt=15)
        assert not_gusty.is_gusty is False

    def test_wind_str_standard(self):
        """Test standard wind string."""
        wind = Wind(direction_degrees=270, speed_kt=15)
        assert str(wind) == "27015KT"

    def test_wind_str_with_gusts(self):
        """Test wind string with gusts."""
        wind = Wind(direction_degrees=270, speed_kt=15, gust_kt=25)
        assert str(wind) == "27015G25KT"

    def test_wind_str_variable(self):
        """Test variable wind string."""
        wind = Wind(direction_degrees=None, speed_kt=5)
        assert str(wind) == "VRB05KT"


class TestVisibility:
    """Tests for Visibility class."""

    def test_visibility_creation(self):
        """Test visibility creation."""
        vis = Visibility(statute_miles=10.0)
        assert vis.statute_miles == 10.0
        assert vis.is_variable is False

    def test_visibility_str_10sm(self):
        """Test visibility >= 10SM."""
        vis = Visibility(statute_miles=10.0)
        assert str(vis) == "10SM"

    def test_visibility_str_whole_miles(self):
        """Test visibility in whole miles."""
        vis = Visibility(statute_miles=5.0)
        assert str(vis) == "5SM"

    def test_visibility_str_fraction(self):
        """Test fractional visibility."""
        vis_quarter = Visibility(statute_miles=0.25)
        assert str(vis_quarter) == "1/4SM"

        vis_half = Visibility(statute_miles=0.5)
        assert str(vis_half) == "1/2SM"


class TestMETAR:
    """Tests for METAR class."""

    @pytest.fixture
    def vfr_metar(self):
        """Create VFR METAR."""
        return METAR(
            station_id="KJFK",
            wind=Wind(direction_degrees=270, speed_kt=10),
            visibility=Visibility(statute_miles=10.0),
            clouds=[CloudLayer(coverage=CloudType.FEW, base_ft_agl=5000)],
            temperature_c=20,
            dewpoint_c=12,
            altimeter_inhg=29.92,
        )

    @pytest.fixture
    def ifr_metar(self):
        """Create IFR METAR."""
        return METAR(
            station_id="KJFK",
            visibility=Visibility(statute_miles=2.0),
            clouds=[CloudLayer(coverage=CloudType.OVC, base_ft_agl=800)],
            weather=[WeatherCondition(phenomena=[WeatherPhenomenon.RA])],
        )

    def test_metar_creation(self, vfr_metar):
        """Test METAR creation."""
        assert vfr_metar.station_id == "KJFK"
        assert vfr_metar.temperature_c == 20
        assert vfr_metar.dewpoint_c == 12

    def test_metar_flight_category_vfr(self, vfr_metar):
        """Test VFR flight category computation."""
        assert vfr_metar.flight_category == FlightCategory.VFR

    def test_metar_flight_category_ifr(self, ifr_metar):
        """Test IFR flight category computation."""
        assert ifr_metar.flight_category == FlightCategory.IFR

    def test_metar_flight_category_lifr_ceiling(self):
        """Test LIFR from low ceiling."""
        metar = METAR(
            station_id="KJFK",
            visibility=Visibility(statute_miles=5.0),
            clouds=[CloudLayer(coverage=CloudType.OVC, base_ft_agl=300)],
        )
        assert metar.flight_category == FlightCategory.LIFR

    def test_metar_flight_category_lifr_visibility(self):
        """Test LIFR from low visibility."""
        metar = METAR(
            station_id="KJFK",
            visibility=Visibility(statute_miles=0.5),
            clouds=[CloudLayer(coverage=CloudType.SCT, base_ft_agl=5000)],
        )
        assert metar.flight_category == FlightCategory.LIFR

    def test_metar_flight_category_mvfr(self):
        """Test MVFR flight category."""
        metar = METAR(
            station_id="KJFK",
            visibility=Visibility(statute_miles=4.0),
            clouds=[CloudLayer(coverage=CloudType.BKN, base_ft_agl=2500)],
        )
        assert metar.flight_category == FlightCategory.MVFR

    def test_metar_ceiling_property(self, ifr_metar):
        """Test ceiling property."""
        assert ifr_metar.ceiling_ft == 800

    def test_metar_ceiling_none(self, vfr_metar):
        """Test ceiling when no BKN/OVC."""
        # Only FEW layer, no ceiling
        assert vfr_metar.ceiling_ft is None

    def test_metar_is_vfr(self, vfr_metar):
        """Test is_vfr property."""
        assert vfr_metar.is_vfr is True

    def test_metar_is_ifr(self, ifr_metar):
        """Test is_ifr property."""
        assert ifr_metar.is_ifr is True

    def test_metar_density_altitude(self, vfr_metar):
        """Test density altitude calculation."""
        # With standard temp (15C) and pressure (29.92)
        # Density altitude should be close to pressure altitude
        da = vfr_metar.density_altitude_ft
        assert da is not None
        # 20C is 5 degrees above standard, so DA higher than PA
        assert da > 0

    def test_metar_density_altitude_none(self):
        """Test density altitude when data missing."""
        metar = METAR(station_id="KJFK")
        assert metar.density_altitude_ft is None

    def test_metar_age_minutes(self, vfr_metar):
        """Test observation age calculation."""
        # Recent observation should have small age
        age = vfr_metar.age_minutes()
        assert age >= 0


class TestTAF:
    """Tests for TAF class."""

    @pytest.fixture
    def taf(self):
        """Create a sample TAF."""
        now = datetime.now(timezone.utc)
        return TAF(
            station_id="KJFK",
            valid_from=now,
            valid_to=now + timedelta(hours=24),
            periods=[
                TAFPeriod(
                    start_time=now,
                    end_time=now + timedelta(hours=6),
                    change_type="FM",
                    wind=Wind(direction_degrees=270, speed_kt=10),
                    visibility=Visibility(statute_miles=6.0),
                    clouds=[CloudLayer(coverage=CloudType.SCT, base_ft_agl=3000)],
                ),
                TAFPeriod(
                    start_time=now + timedelta(hours=6),
                    end_time=now + timedelta(hours=12),
                    change_type="FM",
                    visibility=Visibility(statute_miles=2.0),
                    clouds=[CloudLayer(coverage=CloudType.OVC, base_ft_agl=400)],  # LIFR: < 500 ft
                ),
            ],
        )

    def test_taf_creation(self, taf):
        """Test TAF creation."""
        assert taf.station_id == "KJFK"
        assert len(taf.periods) == 2

    def test_taf_get_forecast_at(self, taf):
        """Test getting forecast at specific time."""
        now = datetime.now(timezone.utc)
        period = taf.get_forecast_at(now + timedelta(hours=1))
        assert period is not None
        assert period.change_type == "FM"

    def test_taf_get_forecast_at_outside_validity(self, taf):
        """Test forecast outside validity period."""
        future = datetime.now(timezone.utc) + timedelta(days=2)
        period = taf.get_forecast_at(future)
        assert period is None

    def test_taf_get_worst_category(self, taf):
        """Test getting worst flight category."""
        # Second period has OVC004 (400 ft ceiling), should be LIFR
        worst = taf.get_worst_category()
        assert worst == FlightCategory.LIFR


class TestPIREP:
    """Tests for PIREP class."""

    @pytest.fixture
    def pirep(self):
        """Create a sample PIREP."""
        return PIREP(
            is_urgent=True,
            location="JFK",
            altitude_ft=15000,
            aircraft_type="B738",
            turbulence_intensity=TurbulenceIntensity.MODERATE,
            icing_intensity=IcingIntensity.LIGHT,
            icing_type=IcingType.RIME,
        )

    def test_pirep_creation(self, pirep):
        """Test PIREP creation."""
        assert pirep.is_urgent is True
        assert pirep.location == "JFK"
        assert pirep.altitude_ft == 15000
        assert pirep.aircraft_type == "B738"

    def test_pirep_has_significant_turbulence(self, pirep):
        """Test significant turbulence detection."""
        assert pirep.has_significant_turbulence is True

        mild = PIREP(turbulence_intensity=TurbulenceIntensity.LIGHT)
        assert mild.has_significant_turbulence is False

    def test_pirep_has_significant_icing(self, pirep):
        """Test significant icing detection."""
        # LIGHT icing is not significant
        assert pirep.has_significant_icing is False

        moderate_icing = PIREP(icing_intensity=IcingIntensity.MODERATE)
        assert moderate_icing.has_significant_icing is True


class TestSIGMETArea:
    """Tests for SIGMETArea class."""

    @pytest.fixture
    def area(self):
        """Create a SIGMET area."""
        return SIGMETArea(
            vertices=[
                (40.0, -74.0),
                (41.0, -74.0),
                (41.0, -73.0),
                (40.0, -73.0),
            ],
            base_ft=10000,
            top_ft=40000,
        )

    def test_area_creation(self, area):
        """Test area creation."""
        assert len(area.vertices) == 4
        assert area.base_ft == 10000
        assert area.top_ft == 40000

    def test_area_contains_inside(self, area):
        """Test point inside area."""
        # Center of the area
        assert area.contains(40.5, -73.5) is True

    def test_area_contains_outside(self, area):
        """Test point outside area."""
        assert area.contains(45.0, -70.0) is False

    def test_area_contains_empty(self):
        """Test contains with no vertices."""
        area = SIGMETArea()
        assert area.contains(40.0, -73.0) is False


class TestSIGMET:
    """Tests for SIGMET class."""

    @pytest.fixture
    def sigmet(self):
        """Create a sample SIGMET."""
        now = datetime.now(timezone.utc)
        return SIGMET(
            sigmet_id="SIGMET ALPHA 1",
            sigmet_type=SigmetType.CONVECTIVE,
            valid_from=now - timedelta(hours=1),
            valid_to=now + timedelta(hours=3),
            hazard="SEV TURB BLW FL180",
        )

    def test_sigmet_creation(self, sigmet):
        """Test SIGMET creation."""
        assert sigmet.sigmet_id == "SIGMET ALPHA 1"
        assert sigmet.sigmet_type == SigmetType.CONVECTIVE

    def test_sigmet_is_convective(self, sigmet):
        """Test convective SIGMET detection."""
        assert sigmet.is_convective is True

        non_conv = SIGMET(sigmet_type=SigmetType.NON_CONVECTIVE)
        assert non_conv.is_convective is False

    def test_sigmet_is_active(self, sigmet):
        """Test active SIGMET detection."""
        assert sigmet.is_active is True

    def test_sigmet_is_not_active(self):
        """Test inactive SIGMET detection."""
        past = SIGMET(
            valid_from=datetime.now(timezone.utc) - timedelta(hours=5),
            valid_to=datetime.now(timezone.utc) - timedelta(hours=2),
        )
        assert past.is_active is False


class TestAIRMET:
    """Tests for AIRMET class."""

    @pytest.fixture
    def airmet_sierra(self):
        """Create an AIRMET SIERRA."""
        now = datetime.now(timezone.utc)
        return AIRMET(
            airmet_id="AIRMET SIERRA 1",
            airmet_type=SigmetType.AIRMET_SIERRA,
            valid_from=now - timedelta(hours=1),
            valid_to=now + timedelta(hours=5),
            ceiling_below_ft=1000,
            visibility_below_sm=3.0,
        )

    @pytest.fixture
    def airmet_tango(self):
        """Create an AIRMET TANGO."""
        now = datetime.now(timezone.utc)
        return AIRMET(
            airmet_id="AIRMET TANGO 1",
            airmet_type=SigmetType.AIRMET_TANGO,
            valid_from=now - timedelta(hours=1),
            valid_to=now + timedelta(hours=5),
            turbulence_intensity=TurbulenceIntensity.MODERATE,
            llws=True,
        )

    def test_airmet_creation(self, airmet_sierra):
        """Test AIRMET creation."""
        assert airmet_sierra.airmet_id == "AIRMET SIERRA 1"
        assert airmet_sierra.airmet_type == SigmetType.AIRMET_SIERRA

    def test_airmet_is_active(self, airmet_sierra):
        """Test active AIRMET detection."""
        assert airmet_sierra.is_active is True

    def test_airmet_sierra_ifr_conditions(self, airmet_sierra):
        """Test AIRMET SIERRA has IFR conditions."""
        assert airmet_sierra.ceiling_below_ft == 1000
        assert airmet_sierra.visibility_below_sm == 3.0

    def test_airmet_tango_turbulence(self, airmet_tango):
        """Test AIRMET TANGO has turbulence info."""
        assert airmet_tango.turbulence_intensity == TurbulenceIntensity.MODERATE
        assert airmet_tango.llws is True


class TestWindsAloft:
    """Tests for WindsAloft class."""

    @pytest.fixture
    def winds(self):
        """Create winds aloft data."""
        return WindsAloft(
            station_id="KJFK",
            levels={
                3000: (270, 15, None),
                6000: (280, 25, 5),
                9000: (290, 35, 0),
                12000: (300, 45, -5),
                18000: (310, 55, -15),
                24000: (320, 65, -30),
            },
        )

    def test_winds_creation(self, winds):
        """Test winds aloft creation."""
        assert winds.station_id == "KJFK"
        assert len(winds.levels) == 6

    def test_get_wind_at_exact_level(self, winds):
        """Test getting wind at exact level."""
        direction, speed = winds.get_wind_at(6000)
        assert direction == 280
        assert speed == 25

    def test_get_wind_at_interpolated(self, winds):
        """Test getting interpolated wind."""
        direction, speed = winds.get_wind_at(7500)
        # Should be between 6000 (280/25) and 9000 (290/35)
        assert 280 <= direction <= 290
        assert 25 <= speed <= 35

    def test_get_wind_at_below_lowest(self, winds):
        """Test wind below lowest level."""
        direction, speed = winds.get_wind_at(1000)
        # Should return lowest level
        assert direction == 270
        assert speed == 15

    def test_get_wind_at_above_highest(self, winds):
        """Test wind above highest level."""
        direction, speed = winds.get_wind_at(30000)
        # Should return highest level
        assert direction == 320
        assert speed == 65

    def test_get_temp_at_exact_level(self, winds):
        """Test getting temperature at exact level."""
        temp = winds.get_temp_at(12000)
        assert temp == -5

    def test_get_temp_at_interpolated(self, winds):
        """Test getting interpolated temperature."""
        temp = winds.get_temp_at(15000)
        # Should be between 12000 (-5) and 18000 (-15)
        assert -15 <= temp <= -5

    def test_get_wind_empty(self):
        """Test getting wind from empty data."""
        winds = WindsAloft()
        direction, speed = winds.get_wind_at(10000)
        assert direction is None
        assert speed == 0


class TestWeatherSummary:
    """Tests for WeatherSummary class."""

    @pytest.fixture
    def vfr_summary(self):
        """Create a VFR weather summary."""
        return WeatherSummary(
            station_id="KJFK",
            metar=METAR(
                station_id="KJFK",
                visibility=Visibility(statute_miles=10.0),
                clouds=[CloudLayer(coverage=CloudType.FEW, base_ft_agl=5000)],
            ),
        )

    @pytest.fixture
    def hazardous_summary(self):
        """Create a summary with hazards."""
        now = datetime.now(timezone.utc)
        return WeatherSummary(
            station_id="KJFK",
            metar=METAR(
                station_id="KJFK",
                visibility=Visibility(statute_miles=2.0),
                clouds=[CloudLayer(coverage=CloudType.OVC, base_ft_agl=500)],
                weather=[WeatherCondition(phenomena=[WeatherPhenomenon.TS, WeatherPhenomenon.RA])],
            ),
            sigmets=[
                SIGMET(
                    sigmet_type=SigmetType.CONVECTIVE,
                    valid_from=now - timedelta(hours=1),
                    valid_to=now + timedelta(hours=3),
                    hazard="CONVECTIVE SIGMET",
                ),
            ],
            pireps=[
                PIREP(
                    turbulence_intensity=TurbulenceIntensity.SEVERE,
                    icing_intensity=IcingIntensity.MODERATE,
                ),
            ],
        )

    def test_summary_creation(self, vfr_summary):
        """Test summary creation."""
        assert vfr_summary.station_id == "KJFK"

    def test_assess_vfr_conditions(self, vfr_summary):
        """Test assessing VFR conditions."""
        vfr_summary.assess_conditions()
        assert vfr_summary.flight_category == FlightCategory.VFR
        assert vfr_summary.hazard_level == "LOW"

    def test_assess_hazardous_conditions(self, hazardous_summary):
        """Test assessing hazardous conditions."""
        hazardous_summary.assess_conditions()
        assert hazardous_summary.has_thunderstorms is True
        assert hazardous_summary.has_turbulence is True
        assert hazardous_summary.has_icing is True
        assert hazardous_summary.hazard_level == "HIGH"

    def test_assess_volcanic_ash(self):
        """Test volcanic ash sets SEVERE hazard."""
        now = datetime.now(timezone.utc)
        summary = WeatherSummary(
            station_id="KJFK",
            sigmets=[
                SIGMET(
                    valid_from=now - timedelta(hours=1),
                    valid_to=now + timedelta(hours=3),
                    hazard="VOLCANIC ASH",
                ),
            ],
        )
        summary.assess_conditions()
        assert summary.has_volcanic_ash is True
        assert summary.hazard_level == "SEVERE"

    def test_briefing_text(self, vfr_summary):
        """Test generating briefing text."""
        vfr_summary.assess_conditions()
        text = vfr_summary.get_briefing_text()
        assert "KJFK" in text
        assert "VFR" in text

    def test_briefing_text_with_hazards(self, hazardous_summary):
        """Test briefing text includes hazards."""
        hazardous_summary.assess_conditions()
        text = hazardous_summary.get_briefing_text()
        assert "HIGH" in text
        assert "Thunderstorms" in text

    def test_assess_airmet_sierra(self):
        """Test AIRMET SIERRA affects IFR flags."""
        now = datetime.now(timezone.utc)
        summary = WeatherSummary(
            station_id="KJFK",
            airmets=[
                AIRMET(
                    airmet_type=SigmetType.AIRMET_SIERRA,
                    valid_from=now - timedelta(hours=1),
                    valid_to=now + timedelta(hours=3),
                    ceiling_below_ft=800,
                    visibility_below_sm=2.0,
                ),
            ],
        )
        summary.assess_conditions()
        assert summary.has_low_visibility is True
        assert summary.has_low_ceiling is True

    def test_assess_airmet_tango(self):
        """Test AIRMET TANGO affects turbulence flags."""
        now = datetime.now(timezone.utc)
        summary = WeatherSummary(
            station_id="KJFK",
            airmets=[
                AIRMET(
                    airmet_type=SigmetType.AIRMET_TANGO,
                    valid_from=now - timedelta(hours=1),
                    valid_to=now + timedelta(hours=3),
                    llws=True,
                ),
            ],
        )
        summary.assess_conditions()
        assert summary.has_turbulence is True
        assert summary.has_wind_shear is True

    def test_assess_airmet_zulu(self):
        """Test AIRMET ZULU affects icing flags."""
        now = datetime.now(timezone.utc)
        summary = WeatherSummary(
            station_id="KJFK",
            airmets=[
                AIRMET(
                    airmet_type=SigmetType.AIRMET_ZULU,
                    valid_from=now - timedelta(hours=1),
                    valid_to=now + timedelta(hours=3),
                    icing_intensity=IcingIntensity.MODERATE,
                ),
            ],
        )
        summary.assess_conditions()
        assert summary.has_icing is True
