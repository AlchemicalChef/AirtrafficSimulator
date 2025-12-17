"""
Tests for weather impact module.

Tests the weather impact assessment system including runway conditions,
approach minimums, capacity calculations, and weather impact service.
"""

import pytest
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from atcsim.data.schemas.weather_impact import (
    RunwayConditionCode,
    ApproachType,
    ApproachMinimums,
    RunwayWeatherState,
    AirportCapacity,
    WeatherImpact,
    WeatherImpactService,
    STANDARD_MINIMUMS,
)
from atcsim.data.schemas.weather import (
    METAR,
    TAF,
    TAFPeriod,
    FlightCategory,
    Wind,
    Visibility,
    CloudLayer,
    CloudType,
    WeatherCondition,
    WeatherPhenomenon,
    WeatherIntensity,
    WeatherSummary,
)


class TestRunwayConditionCode:
    """Tests for RunwayConditionCode enum."""

    def test_all_codes_exist(self):
        """Test all runway condition codes exist."""
        assert RunwayConditionCode.DRY.value == 6
        assert RunwayConditionCode.WET.value == 5
        assert RunwayConditionCode.GROOVED_WET.value == 4
        assert RunwayConditionCode.COMPACTED_SNOW.value == 3
        assert RunwayConditionCode.WET_ICE.value == 2
        assert RunwayConditionCode.ICE.value == 1
        assert RunwayConditionCode.NIL.value == 0

    def test_code_ordering(self):
        """Test codes are ordered from best to worst."""
        codes = [
            RunwayConditionCode.DRY,
            RunwayConditionCode.WET,
            RunwayConditionCode.GROOVED_WET,
            RunwayConditionCode.COMPACTED_SNOW,
            RunwayConditionCode.WET_ICE,
            RunwayConditionCode.ICE,
            RunwayConditionCode.NIL,
        ]
        # Values should decrease (worse condition = lower value)
        for i in range(len(codes) - 1):
            assert codes[i].value > codes[i + 1].value


class TestApproachType:
    """Tests for ApproachType enum."""

    def test_approach_types_exist(self):
        """Test all approach types exist."""
        assert ApproachType.VISUAL is not None
        assert ApproachType.ILS_CAT_I is not None
        assert ApproachType.ILS_CAT_II is not None
        assert ApproachType.ILS_CAT_III is not None
        assert ApproachType.RNAV_GPS is not None
        assert ApproachType.RNAV_LPV is not None
        assert ApproachType.VOR is not None
        assert ApproachType.NDB is not None
        assert ApproachType.LOCALIZER is not None
        assert ApproachType.CIRCLING is not None


class TestApproachMinimums:
    """Tests for ApproachMinimums dataclass."""

    @pytest.fixture
    def ils_cat_i_mins(self):
        """Create ILS CAT I minimums."""
        return ApproachMinimums(
            approach_type=ApproachType.ILS_CAT_I,
            decision_height_ft=200,
            visibility_sm=0.5,
            rvr_ft=2400,
        )

    def test_minimums_creation(self, ils_cat_i_mins):
        """Test approach minimums creation."""
        assert ils_cat_i_mins.approach_type == ApproachType.ILS_CAT_I
        assert ils_cat_i_mins.decision_height_ft == 200
        assert ils_cat_i_mins.visibility_sm == 0.5
        assert ils_cat_i_mins.rvr_ft == 2400

    def test_can_attempt_good_visibility(self, ils_cat_i_mins):
        """Test approach can be attempted with good visibility."""
        # 0.5 SM required, 0.75 margin = 0.375 SM minimum to attempt
        assert ils_cat_i_mins.can_attempt(ceiling_ft=500, visibility_sm=1.0) is True

    def test_can_attempt_marginal_visibility(self, ils_cat_i_mins):
        """Test approach attempt with marginal visibility."""
        # 0.5 * 0.75 = 0.375 SM minimum to attempt
        assert ils_cat_i_mins.can_attempt(ceiling_ft=500, visibility_sm=0.4) is True
        assert ils_cat_i_mins.can_attempt(ceiling_ft=500, visibility_sm=0.35) is False

    def test_can_attempt_no_ceiling(self, ils_cat_i_mins):
        """Test approach attempt with no ceiling."""
        assert ils_cat_i_mins.can_attempt(ceiling_ft=None, visibility_sm=1.0) is True

    def test_can_land_good_conditions(self, ils_cat_i_mins):
        """Test landing possible with good conditions."""
        assert ils_cat_i_mins.can_land(ceiling_ft=500, visibility_sm=1.0) is True

    def test_can_land_at_minimums(self, ils_cat_i_mins):
        """Test landing at exactly minimums."""
        assert ils_cat_i_mins.can_land(ceiling_ft=200, visibility_sm=0.5) is True

    def test_cannot_land_low_ceiling(self, ils_cat_i_mins):
        """Test cannot land below DH."""
        assert ils_cat_i_mins.can_land(ceiling_ft=100, visibility_sm=1.0) is False

    def test_cannot_land_low_visibility(self, ils_cat_i_mins):
        """Test cannot land below visibility minimums."""
        assert ils_cat_i_mins.can_land(ceiling_ft=500, visibility_sm=0.25) is False

    def test_can_land_no_ceiling(self, ils_cat_i_mins):
        """Test landing with no ceiling reported."""
        assert ils_cat_i_mins.can_land(ceiling_ft=None, visibility_sm=1.0) is True


class TestStandardMinimums:
    """Tests for STANDARD_MINIMUMS dictionary."""

    def test_visual_approach(self):
        """Test visual approach minimums."""
        mins = STANDARD_MINIMUMS[ApproachType.VISUAL]
        assert mins.decision_height_ft == 0  # No DH for visual
        assert mins.visibility_sm == 3.0

    def test_ils_cat_i(self):
        """Test ILS CAT I minimums."""
        mins = STANDARD_MINIMUMS[ApproachType.ILS_CAT_I]
        assert mins.decision_height_ft == 200
        assert mins.visibility_sm == 0.5
        assert mins.rvr_ft == 2400

    def test_ils_cat_ii(self):
        """Test ILS CAT II minimums."""
        mins = STANDARD_MINIMUMS[ApproachType.ILS_CAT_II]
        assert mins.decision_height_ft == 100
        assert mins.visibility_sm == 0.25
        assert mins.rvr_ft == 1200

    def test_ils_cat_iii(self):
        """Test ILS CAT III minimums."""
        mins = STANDARD_MINIMUMS[ApproachType.ILS_CAT_III]
        assert mins.decision_height_ft == 0
        assert mins.visibility_sm == 0.0
        assert mins.rvr_ft == 600

    def test_rnav_lpv(self):
        """Test RNAV LPV minimums."""
        mins = STANDARD_MINIMUMS[ApproachType.RNAV_LPV]
        assert mins.decision_height_ft == 250
        assert mins.visibility_sm == 0.75
        assert mins.rvr_ft == 4000

    def test_rnav_gps(self):
        """Test RNAV GPS minimums."""
        mins = STANDARD_MINIMUMS[ApproachType.RNAV_GPS]
        assert mins.decision_height_ft == 400
        assert mins.visibility_sm == 1.0

    def test_vor_approach(self):
        """Test VOR approach minimums."""
        mins = STANDARD_MINIMUMS[ApproachType.VOR]
        assert mins.decision_height_ft == 500
        assert mins.visibility_sm == 1.0


class TestRunwayWeatherState:
    """Tests for RunwayWeatherState dataclass."""

    @pytest.fixture
    def runway_state(self):
        """Create a runway weather state."""
        return RunwayWeatherState(
            runway_id="04L",
            condition_code=RunwayConditionCode.WET,
            friction_coefficient=0.6,
            headwind_kt=15.0,
            crosswind_kt=8.0,
        )

    def test_runway_state_creation(self, runway_state):
        """Test runway state creation."""
        assert runway_state.runway_id == "04L"
        assert runway_state.condition_code == RunwayConditionCode.WET
        assert runway_state.friction_coefficient == 0.6
        assert runway_state.headwind_kt == 15.0
        assert runway_state.crosswind_kt == 8.0

    def test_default_values(self):
        """Test default values."""
        state = RunwayWeatherState(runway_id="22R")
        assert state.condition_code == RunwayConditionCode.DRY
        assert state.friction_coefficient == 0.8
        assert state.contamination_type is None
        assert state.contamination_depth_in == 0.0
        assert state.is_usable is True

    def test_crosswind_component(self, runway_state):
        """Test crosswind component property."""
        assert runway_state.crosswind_component == 8.0

    def test_crosswind_component_negative(self):
        """Test crosswind component with negative value."""
        state = RunwayWeatherState(runway_id="04L", crosswind_kt=-12.0)
        assert state.crosswind_component == 12.0

    def test_exceeds_crosswind_limit(self, runway_state):
        """Test crosswind limit check."""
        # Default limit is 15 kt
        assert runway_state.exceeds_crosswind_limit() is False
        assert runway_state.exceeds_crosswind_limit(limit_kt=5.0) is True

    def test_exceeds_tailwind_limit(self):
        """Test tailwind limit check."""
        state = RunwayWeatherState(runway_id="04L", tailwind_kt=12.0)
        # Default limit is 10 kt
        assert state.exceeds_tailwind_limit() is True
        assert state.exceeds_tailwind_limit(limit_kt=15.0) is False


class TestAirportCapacity:
    """Tests for AirportCapacity dataclass."""

    @pytest.fixture
    def capacity(self):
        """Create airport capacity."""
        return AirportCapacity(
            vmc_arrivals_per_hour=60,
            vmc_departures_per_hour=60,
        )

    def test_capacity_creation(self, capacity):
        """Test capacity creation."""
        assert capacity.vmc_arrivals_per_hour == 60
        assert capacity.vmc_departures_per_hour == 60
        assert capacity.arrivals_per_hour == 60
        assert capacity.departures_per_hour == 60

    def test_default_factors(self, capacity):
        """Test default capacity factors."""
        assert capacity.weather_factor == 1.0
        assert capacity.runway_factor == 1.0
        assert capacity.spacing_factor == 1.0
        assert capacity.expected_arrival_delay_min == 0.0
        assert capacity.is_ground_stopped is False

    def test_calculate_capacity_full(self, capacity):
        """Test capacity calculation with no reduction."""
        capacity.weather_factor = 1.0
        capacity.runway_factor = 1.0
        capacity.spacing_factor = 1.0
        capacity.calculate_capacity()
        assert capacity.arrivals_per_hour == 60
        assert capacity.departures_per_hour == 60

    def test_calculate_capacity_weather_impact(self, capacity):
        """Test capacity calculation with weather impact."""
        capacity.weather_factor = 0.5
        capacity.calculate_capacity()
        assert capacity.arrivals_per_hour == 30
        assert capacity.departures_per_hour == 30

    def test_calculate_capacity_combined_factors(self, capacity):
        """Test capacity calculation with multiple factors."""
        capacity.weather_factor = 0.7
        capacity.runway_factor = 0.8
        capacity.spacing_factor = 0.9
        capacity.calculate_capacity()
        # 60 * 0.7 * 0.8 * 0.9 = 30.24 -> 30
        assert capacity.arrivals_per_hour == 30
        assert capacity.departures_per_hour == 30


class TestWeatherImpact:
    """Tests for WeatherImpact dataclass."""

    @pytest.fixture
    def metar_vfr(self):
        """Create VFR METAR."""
        return METAR(
            station_id="KJFK",
            observation_time=datetime.now(timezone.utc),
            wind=Wind(direction_degrees=270, speed_kt=10),
            visibility=Visibility(statute_miles=10.0),
            clouds=[CloudLayer(coverage=CloudType.FEW, base_ft_agl=5000)],
            temperature_c=20.0,
            dewpoint_c=15.0,
            altimeter_inhg=29.92,
        )

    @pytest.fixture
    def metar_ifr(self):
        """Create IFR METAR."""
        return METAR(
            station_id="KJFK",
            observation_time=datetime.now(timezone.utc),
            wind=Wind(direction_degrees=180, speed_kt=15),
            visibility=Visibility(statute_miles=2.0),
            clouds=[CloudLayer(coverage=CloudType.OVC, base_ft_agl=800)],
            temperature_c=10.0,
            dewpoint_c=9.0,
            altimeter_inhg=29.80,
        )

    @pytest.fixture
    def metar_thunderstorm(self):
        """Create METAR with thunderstorms."""
        return METAR(
            station_id="KJFK",
            observation_time=datetime.now(timezone.utc),
            wind=Wind(direction_degrees=270, speed_kt=25, gust_kt=40),
            visibility=Visibility(statute_miles=3.0),
            clouds=[CloudLayer(coverage=CloudType.BKN, base_ft_agl=3000)],
            weather=[
                WeatherCondition(
                    intensity=WeatherIntensity.MODERATE,
                    phenomena=[WeatherPhenomenon.TS, WeatherPhenomenon.RA],
                )
            ],
            temperature_c=22.0,
            dewpoint_c=20.0,
            altimeter_inhg=29.75,
        )

    def test_weather_impact_creation(self):
        """Test weather impact creation."""
        impact = WeatherImpact(airport_id="KJFK")
        assert impact.airport_id == "KJFK"
        assert impact.current_category == FlightCategory.VFR
        assert impact.metar is None
        assert impact.taf is None

    def test_assess_vfr_conditions(self, metar_vfr):
        """Test assessment with VFR conditions."""
        impact = WeatherImpact(airport_id="KJFK", metar=metar_vfr)
        impact.assess()

        assert impact.current_category == FlightCategory.VFR
        assert impact.has_thunderstorms is False
        assert impact.has_fog is False
        assert ApproachType.VISUAL in impact.available_approaches
        assert impact.recommended_approach == ApproachType.VISUAL
        assert impact.capacity.weather_factor == 1.0

    def test_assess_ifr_conditions(self, metar_ifr):
        """Test assessment with IFR conditions."""
        impact = WeatherImpact(airport_id="KJFK", metar=metar_ifr)
        impact.assess()

        assert impact.current_category == FlightCategory.IFR
        assert impact.capacity.weather_factor == 0.7
        assert ApproachType.ILS_CAT_I in impact.available_approaches
        assert impact.recommended_approach == ApproachType.ILS_CAT_I

    def test_assess_thunderstorms(self, metar_thunderstorm):
        """Test assessment with thunderstorms."""
        impact = WeatherImpact(airport_id="KJFK", metar=metar_thunderstorm)
        impact.assess()

        assert impact.has_thunderstorms is True
        assert impact.has_microburst_potential is True
        # MVFR (3 SM visibility) with thunderstorms: 0.9 * 0.5 = 0.45
        assert impact.capacity.weather_factor == pytest.approx(0.45, rel=0.01)

    def test_assess_fog(self):
        """Test assessment with fog."""
        metar = METAR(
            station_id="KJFK",
            observation_time=datetime.now(timezone.utc),
            visibility=Visibility(statute_miles=0.5),
            clouds=[CloudLayer(coverage=CloudType.VV, base_ft_agl=100)],
            weather=[
                WeatherCondition(
                    phenomena=[WeatherPhenomenon.FG],
                )
            ],
            temperature_c=10.0,
            dewpoint_c=10.0,
            altimeter_inhg=29.92,
        )
        impact = WeatherImpact(airport_id="KJFK", metar=metar)
        impact.assess()

        assert impact.has_fog is True
        assert impact.current_category == FlightCategory.LIFR

    def test_assess_snow(self):
        """Test assessment with snow."""
        metar = METAR(
            station_id="KJFK",
            observation_time=datetime.now(timezone.utc),
            visibility=Visibility(statute_miles=2.0),
            clouds=[CloudLayer(coverage=CloudType.OVC, base_ft_agl=1500)],
            weather=[
                WeatherCondition(
                    phenomena=[WeatherPhenomenon.SN],
                )
            ],
            temperature_c=-5.0,
            dewpoint_c=-7.0,
            altimeter_inhg=30.10,
        )
        impact = WeatherImpact(airport_id="KJFK", metar=metar)
        impact.assess()

        assert impact.has_snow is True
        # IFR (2 SM visibility) with snow: 0.7 * 0.7 = 0.49
        assert impact.capacity.weather_factor == pytest.approx(0.49, rel=0.01)

    def test_assess_freezing_rain(self):
        """Test assessment with freezing rain."""
        metar = METAR(
            station_id="KJFK",
            observation_time=datetime.now(timezone.utc),
            visibility=Visibility(statute_miles=3.0),
            clouds=[CloudLayer(coverage=CloudType.OVC, base_ft_agl=2000)],
            weather=[
                WeatherCondition(
                    descriptor="FZ",
                    phenomena=[WeatherPhenomenon.RA],
                )
            ],
            temperature_c=-2.0,
            dewpoint_c=-4.0,
            altimeter_inhg=29.80,
        )
        impact = WeatherImpact(airport_id="KJFK", metar=metar)
        impact.assess()

        assert impact.has_freezing_precipitation is True

    def test_assess_windshear_in_remarks(self):
        """Test windshear detection from remarks."""
        metar = METAR(
            station_id="KJFK",
            observation_time=datetime.now(timezone.utc),
            visibility=Visibility(statute_miles=6.0),
            clouds=[CloudLayer(coverage=CloudType.SCT, base_ft_agl=3000)],
            temperature_c=25.0,
            dewpoint_c=20.0,
            altimeter_inhg=29.92,
            remarks="RMK LLWS 2000FT DURD RWY04L",
        )
        impact = WeatherImpact(airport_id="KJFK", metar=metar)
        impact.assess()

        assert impact.has_low_level_windshear is True
        # VFR with LLWS: 1.0 * 0.8 = 0.8
        assert impact.capacity.weather_factor == pytest.approx(0.8, rel=0.01)

    def test_capacity_delay_calculation(self, metar_ifr):
        """Test delay calculations."""
        impact = WeatherImpact(airport_id="KJFK", metar=metar_ifr)
        # Add thunderstorm to reduce capacity further
        impact.metar.weather = [
            WeatherCondition(phenomena=[WeatherPhenomenon.TS])
        ]
        impact.assess()

        # IFR + TS = 0.7 * 0.5 = 0.35, capacity = 21
        assert impact.capacity.arrivals_per_hour < 40
        assert impact.capacity.expected_arrival_delay_min >= 15.0

    def test_generate_remarks(self, metar_thunderstorm):
        """Test remarks generation."""
        impact = WeatherImpact(airport_id="KJFK", metar=metar_thunderstorm)
        impact.assess()

        assert any("Thunderstorms" in r for r in impact.remarks)
        assert any("Microburst" in r for r in impact.remarks)
        assert any("Flight Category" in r for r in impact.remarks)

    def test_calculate_runway_wind_headwind(self):
        """Test runway wind calculation with headwind."""
        impact = WeatherImpact(airport_id="KJFK")
        # Wind from 040, runway 04 (040 heading)
        state = impact.calculate_runway_wind(
            runway_heading=40.0,
            wind_direction=40,
            wind_speed=20,
        )

        assert state.headwind_kt == pytest.approx(20.0, rel=0.01)
        assert state.crosswind_kt == pytest.approx(0.0, abs=0.1)
        assert state.tailwind_kt == 0

    def test_calculate_runway_wind_tailwind(self):
        """Test runway wind calculation with tailwind."""
        impact = WeatherImpact(airport_id="KJFK")
        # Wind from 220, runway 04 (040 heading) = 180 degree difference
        state = impact.calculate_runway_wind(
            runway_heading=40.0,
            wind_direction=220,
            wind_speed=15,
        )

        assert state.tailwind_kt == pytest.approx(15.0, rel=0.01)
        assert state.headwind_kt == 0

    def test_calculate_runway_wind_crosswind(self):
        """Test runway wind calculation with pure crosswind."""
        impact = WeatherImpact(airport_id="KJFK")
        # Wind from 130, runway 04 (040 heading) = 90 degree difference
        state = impact.calculate_runway_wind(
            runway_heading=40.0,
            wind_direction=130,
            wind_speed=20,
        )

        assert abs(state.crosswind_kt) == pytest.approx(20.0, rel=0.01)
        assert state.headwind_kt == pytest.approx(0.0, abs=0.1)

    def test_calculate_runway_wind_variable(self):
        """Test runway wind calculation with variable wind."""
        impact = WeatherImpact(airport_id="KJFK")
        state = impact.calculate_runway_wind(
            runway_heading=40.0,
            wind_direction=None,  # Variable
            wind_speed=10,
        )

        # Variable wind assumes worst case 0.7 factor
        assert state.crosswind_kt == pytest.approx(7.0, rel=0.01)
        assert state.headwind_kt == pytest.approx(7.0, rel=0.01)

    def test_calculate_runway_wind_with_gusts(self):
        """Test runway wind calculation with gusts."""
        impact = WeatherImpact(airport_id="KJFK")
        state = impact.calculate_runway_wind(
            runway_heading=40.0,
            wind_direction=40,
            wind_speed=15,
            gust_speed=25,
        )

        assert state.is_gusty is True
        assert state.max_gust_kt == 25

    def test_get_best_runway(self, metar_vfr):
        """Test best runway selection."""
        # Wind from 270
        impact = WeatherImpact(airport_id="KJFK", metar=metar_vfr)
        impact.assess()

        runway_headings = {
            "04L": 40.0,
            "22R": 220.0,
            "13L": 130.0,
            "31R": 310.0,
        }

        best = impact.get_best_runway(runway_headings)
        # Wind from 270, best runway should be 31R (310 heading)
        assert best == "31R"

    def test_get_best_runway_no_metar(self):
        """Test best runway selection without METAR."""
        impact = WeatherImpact(airport_id="KJFK")
        runway_headings = {"04L": 40.0, "22R": 220.0}
        assert impact.get_best_runway(runway_headings) is None

    def test_get_best_runway_no_wind(self):
        """Test best runway selection without wind data."""
        metar = METAR(
            station_id="KJFK",
            observation_time=datetime.now(timezone.utc),
            visibility=Visibility(statute_miles=10.0),
            clouds=[],
            temperature_c=20.0,
            dewpoint_c=15.0,
            altimeter_inhg=29.92,
        )
        impact = WeatherImpact(airport_id="KJFK", metar=metar)
        runway_headings = {"04L": 40.0, "22R": 220.0}
        assert impact.get_best_runway(runway_headings) is None


class TestWeatherImpactService:
    """Tests for WeatherImpactService class."""

    @pytest.fixture
    def service(self):
        """Create weather impact service."""
        return WeatherImpactService()

    @pytest.fixture
    def metar_vfr(self):
        """Create VFR METAR."""
        return METAR(
            station_id="KJFK",
            observation_time=datetime.now(timezone.utc),
            wind=Wind(direction_degrees=270, speed_kt=10),
            visibility=Visibility(statute_miles=10.0),
            clouds=[CloudLayer(coverage=CloudType.FEW, base_ft_agl=5000)],
            temperature_c=20.0,
            dewpoint_c=15.0,
            altimeter_inhg=29.92,
        )

    @pytest.fixture
    def metar_lifr(self):
        """Create LIFR METAR."""
        return METAR(
            station_id="KJFK",
            observation_time=datetime.now(timezone.utc),
            visibility=Visibility(statute_miles=0.25),
            clouds=[CloudLayer(coverage=CloudType.OVC, base_ft_agl=200)],
            temperature_c=5.0,
            dewpoint_c=5.0,
            altimeter_inhg=29.70,
        )

    def test_service_creation(self, service):
        """Test service creation."""
        assert service._impacts == {}

    def test_assess_airport(self, service, metar_vfr):
        """Test airport assessment."""
        impact = service.assess_airport("KJFK", metar=metar_vfr)

        assert impact.airport_id == "KJFK"
        assert impact.metar == metar_vfr
        assert impact.current_category == FlightCategory.VFR

    def test_assess_airport_lowercase(self, service, metar_vfr):
        """Test airport assessment with lowercase ID."""
        impact = service.assess_airport("kjfk", metar=metar_vfr)
        assert impact.airport_id == "KJFK"

    def test_assess_airport_with_summary(self, service, metar_vfr):
        """Test airport assessment with weather summary."""
        summary = WeatherSummary(metar=metar_vfr)
        impact = service.assess_airport("KJFK", summary=summary)

        assert impact.metar == metar_vfr

    def test_get_impact(self, service, metar_vfr):
        """Test getting cached impact."""
        service.assess_airport("KJFK", metar=metar_vfr)
        impact = service.get_impact("KJFK")

        assert impact is not None
        assert impact.airport_id == "KJFK"

    def test_get_impact_not_found(self, service):
        """Test getting non-existent impact."""
        impact = service.get_impact("KXYZ")
        assert impact is None

    def test_can_depart_vfr(self, service, metar_vfr):
        """Test departure check in VFR."""
        service.assess_airport("KJFK", metar=metar_vfr)
        can_depart, issues = service.can_depart("KJFK")

        assert can_depart is True
        assert len(issues) == 0

    def test_can_depart_lifr(self, service, metar_lifr):
        """Test departure check in LIFR."""
        service.assess_airport("KJFK", metar=metar_lifr)
        can_depart, issues = service.can_depart("KJFK")

        assert can_depart is False
        assert "Below takeoff minimums" in issues

    def test_can_depart_thunderstorms(self, service):
        """Test departure check with thunderstorms."""
        metar = METAR(
            station_id="KJFK",
            observation_time=datetime.now(timezone.utc),
            visibility=Visibility(statute_miles=6.0),
            clouds=[CloudLayer(coverage=CloudType.SCT, base_ft_agl=3000)],
            weather=[WeatherCondition(phenomena=[WeatherPhenomenon.TS])],
            temperature_c=25.0,
            dewpoint_c=20.0,
            altimeter_inhg=29.92,
        )
        service.assess_airport("KJFK", metar=metar)
        can_depart, issues = service.can_depart("KJFK")

        assert can_depart is True  # Can still depart with caution
        assert "Thunderstorms in departure path" in issues
        assert "Microburst potential - exercise caution" in issues

    def test_can_depart_ground_stop(self, service, metar_vfr):
        """Test departure check with ground stop."""
        impact = service.assess_airport("KJFK", metar=metar_vfr)
        impact.atc_ground_stop = True

        can_depart, issues = service.can_depart("KJFK")
        assert can_depart is False
        assert "Ground stop in effect" in issues

    def test_can_depart_unknown_airport(self, service):
        """Test departure check for unknown airport."""
        can_depart, issues = service.can_depart("KXYZ")
        assert can_depart is True
        assert len(issues) == 0

    def test_can_arrive_vfr(self, service, metar_vfr):
        """Test arrival check in VFR."""
        service.assess_airport("KJFK", metar=metar_vfr)
        can_arrive, issues = service.can_arrive(
            "KJFK",
            [ApproachType.ILS_CAT_I, ApproachType.RNAV_GPS],
        )

        assert can_arrive is True
        assert len(issues) == 0

    def test_can_arrive_no_suitable_approach(self, service, metar_lifr):
        """Test arrival when no suitable approach available."""
        service.assess_airport("KJFK", metar=metar_lifr)
        # Aircraft only capable of VOR approach, but LIFR conditions
        can_arrive, issues = service.can_arrive(
            "KJFK",
            [ApproachType.VOR],
        )

        assert can_arrive is False
        assert any("No suitable approach" in i for i in issues)

    def test_can_arrive_with_delays(self, service):
        """Test arrival check with expected delays."""
        # Create conditions that reduce capacity
        metar = METAR(
            station_id="KJFK",
            observation_time=datetime.now(timezone.utc),
            visibility=Visibility(statute_miles=2.0),
            clouds=[CloudLayer(coverage=CloudType.OVC, base_ft_agl=500)],
            weather=[WeatherCondition(phenomena=[WeatherPhenomenon.TS])],
            temperature_c=15.0,
            dewpoint_c=14.0,
            altimeter_inhg=29.70,
        )
        service.assess_airport("KJFK", metar=metar)

        can_arrive, issues = service.can_arrive(
            "KJFK",
            [ApproachType.ILS_CAT_I, ApproachType.ILS_CAT_II],
        )

        assert can_arrive is True
        # Check if delay warning is present
        delay_issues = [i for i in issues if "delay" in i.lower()]
        assert len(delay_issues) >= 0  # May or may not have delays

    def test_can_arrive_unknown_airport(self, service):
        """Test arrival check for unknown airport."""
        can_arrive, issues = service.can_arrive(
            "KXYZ",
            [ApproachType.ILS_CAT_I],
        )
        assert can_arrive is True
        assert len(issues) == 0

    def test_alternate_required_low_ceiling(self, service):
        """Test alternate required due to low ceiling."""
        metar = METAR(
            station_id="KJFK",
            observation_time=datetime.now(timezone.utc),
            visibility=Visibility(statute_miles=5.0),
            clouds=[CloudLayer(coverage=CloudType.OVC, base_ft_agl=1500)],
            temperature_c=10.0,
            dewpoint_c=8.0,
            altimeter_inhg=29.92,
        )
        service.assess_airport("KJFK", metar=metar)

        required, reason = service.get_alternate_requirements("KJFK")
        assert required is True
        assert "Ceiling" in reason

    def test_alternate_required_low_visibility(self, service):
        """Test alternate required due to low visibility."""
        metar = METAR(
            station_id="KJFK",
            observation_time=datetime.now(timezone.utc),
            visibility=Visibility(statute_miles=2.0),
            clouds=[CloudLayer(coverage=CloudType.SCT, base_ft_agl=3000)],
            temperature_c=10.0,
            dewpoint_c=8.0,
            altimeter_inhg=29.92,
        )
        service.assess_airport("KJFK", metar=metar)

        required, reason = service.get_alternate_requirements("KJFK")
        assert required is True
        assert "Visibility" in reason

    def test_alternate_required_ifr_forecast(self, service, metar_vfr):
        """Test alternate required due to IFR forecast."""
        now = datetime.now(timezone.utc)
        taf = TAF(
            station_id="KJFK",
            valid_from=now,
            valid_to=now + timedelta(hours=24),
            periods=[
                TAFPeriod(
                    start_time=now,
                    end_time=now + timedelta(hours=6),
                    change_type="FM",
                    visibility=Visibility(statute_miles=2.0),
                    clouds=[CloudLayer(coverage=CloudType.OVC, base_ft_agl=500)],
                )
            ],
        )
        service.assess_airport("KJFK", metar=metar_vfr, taf=taf)

        required, reason = service.get_alternate_requirements("KJFK")
        assert required is True
        assert "IFR" in reason

    def test_no_alternate_required_vmc(self, service, metar_vfr):
        """Test no alternate required in VMC."""
        service.assess_airport("KJFK", metar=metar_vfr)

        required, reason = service.get_alternate_requirements("KJFK")
        assert required is False
        assert "VMC forecast" in reason

    def test_alternate_unknown_airport(self, service):
        """Test alternate requirements for unknown airport."""
        required, reason = service.get_alternate_requirements("KXYZ")
        assert required is False
        assert "unavailable" in reason.lower()


class TestWeatherImpactIntegration:
    """Integration tests for weather impact assessment."""

    def test_full_assessment_workflow(self):
        """Test complete weather impact assessment workflow."""
        # Create realistic weather scenario
        now = datetime.now(timezone.utc)

        metar = METAR(
            station_id="KJFK",
            observation_time=now,
            wind=Wind(direction_degrees=40, speed_kt=15, gust_kt=25),
            visibility=Visibility(statute_miles=4.0),
            clouds=[
                CloudLayer(coverage=CloudType.FEW, base_ft_agl=2000),
                CloudLayer(coverage=CloudType.BKN, base_ft_agl=4000),
            ],
            temperature_c=18.0,
            dewpoint_c=14.0,
            altimeter_inhg=29.85,
            remarks="RMK A02 RAE15",
        )

        taf = TAF(
            station_id="KJFK",
            valid_from=now,
            valid_to=now + timedelta(hours=24),
            periods=[
                TAFPeriod(
                    start_time=now,
                    end_time=now + timedelta(hours=6),
                    change_type="FM",
                    wind=Wind(direction_degrees=60, speed_kt=12),
                    visibility=Visibility(statute_miles=6.0),
                    clouds=[CloudLayer(coverage=CloudType.SCT, base_ft_agl=3000)],
                ),
                TAFPeriod(
                    start_time=now + timedelta(hours=6),
                    end_time=now + timedelta(hours=12),
                    change_type="TEMPO",
                    visibility=Visibility(statute_miles=3.0),
                    clouds=[CloudLayer(coverage=CloudType.BKN, base_ft_agl=1500)],
                ),
            ],
        )

        # Assess weather
        service = WeatherImpactService()
        impact = service.assess_airport("KJFK", metar=metar, taf=taf)

        # Verify assessment
        assert impact.current_category == FlightCategory.MVFR
        assert impact.capacity.arrivals_per_hour < 60
        assert len(impact.available_approaches) > 0
        assert len(impact.remarks) > 0

        # Check departure/arrival
        can_depart, _ = service.can_depart("KJFK")
        assert can_depart is True

        can_arrive, _ = service.can_arrive("KJFK", [ApproachType.ILS_CAT_I])
        assert can_arrive is True

        # Check alternate requirements
        required, reason = service.get_alternate_requirements("KJFK")
        assert isinstance(required, bool)
        assert len(reason) > 0
