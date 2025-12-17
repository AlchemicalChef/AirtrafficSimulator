"""
Tests for aircraft performance models.

Tests performance data and models with focus on SimplifiedPerformanceModel
since OpenAP is an optional dependency.
"""

import pytest
from atcsim.entities.aircraft import AircraftCategory, FlightPhase
from atcsim.physics.performance import (
    PerformanceEnvelope,
    PerformanceData,
    SimplifiedPerformanceModel,
    create_performance_model,
    AIRCRAFT_CATEGORIES,
    get_aircraft_category,
    OPENAP_AVAILABLE,
)


class TestPerformanceEnvelope:
    """Tests for PerformanceEnvelope class."""

    def test_default_values(self):
        """Test envelope default values."""
        envelope = PerformanceEnvelope()
        assert envelope.min_speed_clean == 180.0
        assert envelope.min_speed_landing == 120.0
        assert envelope.max_speed_below_10k == 250.0
        assert envelope.max_operating_speed == 350.0
        assert envelope.max_mach == 0.82

    def test_altitude_limits(self):
        """Test altitude limits."""
        envelope = PerformanceEnvelope()
        assert envelope.max_altitude == 41000.0
        assert envelope.optimal_altitude == 35000.0

    def test_rate_limits(self):
        """Test climb/descent rate limits."""
        envelope = PerformanceEnvelope()
        assert envelope.max_climb_rate == 3500.0
        assert envelope.max_descent_rate == 4000.0
        assert envelope.service_ceiling_climb_rate == 100.0

    def test_weight_limits(self):
        """Test weight limits."""
        envelope = PerformanceEnvelope()
        assert envelope.max_takeoff_weight == 180000.0
        assert envelope.max_landing_weight == 150000.0
        assert envelope.operating_empty_weight == 90000.0
        assert envelope.max_fuel_capacity == 45000.0

    def test_custom_envelope(self):
        """Test envelope with custom values."""
        envelope = PerformanceEnvelope(
            max_operating_speed=340,
            max_mach=0.84,
            max_altitude=43000,
        )
        assert envelope.max_operating_speed == 340
        assert envelope.max_mach == 0.84
        assert envelope.max_altitude == 43000


class TestPerformanceData:
    """Tests for PerformanceData class."""

    def test_default_values(self):
        """Test data default values."""
        data = PerformanceData()
        assert data.max_thrust == 0.0
        assert data.required_thrust == 0.0
        assert data.drag == 0.0
        assert data.fuel_flow == 0.0

    def test_optimal_speeds(self):
        """Test default optimal speeds."""
        data = PerformanceData()
        assert data.optimal_climb_speed == 280.0
        assert data.optimal_cruise_speed == 0.78
        assert data.optimal_descent_speed == 290.0

    def test_optimal_rates(self):
        """Test default optimal rates."""
        data = PerformanceData()
        assert data.optimal_climb_rate == 2000.0
        assert data.optimal_descent_rate == 1800.0

    def test_custom_data(self):
        """Test data with custom values."""
        data = PerformanceData(
            max_thrust=250000,
            fuel_flow=6000,
            optimal_climb_rate=2500,
        )
        assert data.max_thrust == 250000
        assert data.fuel_flow == 6000
        assert data.optimal_climb_rate == 2500


class TestSimplifiedPerformanceModel:
    """Tests for SimplifiedPerformanceModel class."""

    def test_default_category(self):
        """Test model with default category."""
        model = SimplifiedPerformanceModel()
        assert model.category == AircraftCategory.LARGE

    def test_super_category(self):
        """Test model for SUPER category."""
        model = SimplifiedPerformanceModel(AircraftCategory.SUPER)
        envelope = model.get_envelope()
        assert envelope.max_mach == 0.89  # A380 MMO
        assert envelope.max_altitude == 43000
        assert envelope.max_takeoff_weight == 1268000  # A380-800 actual MTOW

    def test_heavy_category(self):
        """Test model for HEAVY category."""
        model = SimplifiedPerformanceModel(AircraftCategory.HEAVY)
        envelope = model.get_envelope()
        assert envelope.max_mach == 0.87  # B777/B787/A330/A350 average MMO
        assert envelope.max_altitude == 43000
        assert envelope.max_takeoff_weight == 650000

    def test_large_category(self):
        """Test model for LARGE category."""
        model = SimplifiedPerformanceModel(AircraftCategory.LARGE)
        envelope = model.get_envelope()
        assert envelope.max_mach == 0.82
        assert envelope.max_altitude == 41000
        assert envelope.max_takeoff_weight == 180000

    def test_small_category(self):
        """Test model for SMALL category."""
        model = SimplifiedPerformanceModel(AircraftCategory.SMALL)
        envelope = model.get_envelope()
        assert envelope.max_mach == 0.80  # CRJ-900 MMO
        assert envelope.max_altitude == 41000  # CRJ-900 ceiling
        assert envelope.max_takeoff_weight == 75000  # CRJ-900 MTOW ~84,500 lb

    def test_light_category(self):
        """Test model for LIGHT category."""
        model = SimplifiedPerformanceModel(AircraftCategory.LIGHT)
        envelope = model.get_envelope()
        assert envelope.max_mach == 0.21  # ~140 kts at sea level (Mach irrelevant at low altitudes)
        assert envelope.max_altitude == 14000  # C172S service ceiling ~14,000 ft
        assert envelope.max_takeoff_weight == 3400  # C172S: 2,550 lb, this represents light GA average

    def test_get_envelope_derived_values(self):
        """Test envelope derived values."""
        model = SimplifiedPerformanceModel(AircraftCategory.LARGE)
        envelope = model.get_envelope()
        # MLW = MTOW * 0.85
        assert envelope.max_landing_weight == pytest.approx(180000 * 0.85)
        # OEW = MTOW * 0.5
        assert envelope.operating_empty_weight == pytest.approx(180000 * 0.5)
        # Max fuel = MTOW * 0.25
        assert envelope.max_fuel_capacity == pytest.approx(180000 * 0.25)


class TestSimplifiedPerformanceModelMethods:
    """Tests for SimplifiedPerformanceModel calculation methods."""

    @pytest.fixture
    def model(self):
        """Create a LARGE category model."""
        return SimplifiedPerformanceModel(AircraftCategory.LARGE)

    def test_get_performance_cruise(self, model):
        """Test performance data in cruise."""
        data = model.get_performance(
            altitude=35000,
            speed=450,
            weight=150000,
            phase=FlightPhase.CRUISE,
        )
        assert data.optimal_climb_speed == 280
        assert data.optimal_descent_speed == 290
        assert data.optimal_descent_rate == 1800
        assert data.fuel_flow > 0

    def test_get_performance_altitude_effect(self, model):
        """Test altitude affects climb rate."""
        data_low = model.get_performance(
            altitude=10000,
            speed=300,
            weight=150000,
            phase=FlightPhase.CLIMB,
        )
        data_high = model.get_performance(
            altitude=35000,
            speed=300,
            weight=150000,
            phase=FlightPhase.CLIMB,
        )
        # Climb rate should be lower at higher altitude
        assert data_high.optimal_climb_rate < data_low.optimal_climb_rate

    def test_get_performance_weight_effect(self, model):
        """Test weight affects climb rate."""
        data_light = model.get_performance(
            altitude=20000,
            speed=300,
            weight=100000,
            phase=FlightPhase.CLIMB,
        )
        data_heavy = model.get_performance(
            altitude=20000,
            speed=300,
            weight=170000,
            phase=FlightPhase.CLIMB,
        )
        # Climb rate should be lower when heavier
        assert data_heavy.optimal_climb_rate < data_light.optimal_climb_rate

    def test_get_climb_rate_sea_level(self, model):
        """Test climb rate at sea level."""
        rate = model.get_climb_rate(
            altitude=0,
            speed=250,
            weight=150000,
        )
        assert rate > 0
        envelope = model.get_envelope()
        assert rate <= envelope.max_climb_rate

    def test_get_climb_rate_high_altitude(self, model):
        """Test climb rate at high altitude."""
        rate_low = model.get_climb_rate(altitude=1000, speed=250, weight=150000)
        rate_high = model.get_climb_rate(altitude=35000, speed=250, weight=150000)
        # Higher altitude = lower climb rate
        assert rate_high < rate_low

    def test_get_climb_rate_heavy_weight(self, model):
        """Test climb rate with heavy weight."""
        rate_light = model.get_climb_rate(altitude=10000, speed=250, weight=100000)
        rate_heavy = model.get_climb_rate(altitude=10000, speed=250, weight=175000)
        # Heavier = lower climb rate
        assert rate_heavy < rate_light


class TestSimplifiedFuelFlow:
    """Tests for simplified fuel flow calculations."""

    @pytest.fixture
    def model(self):
        """Create a LARGE category model."""
        return SimplifiedPerformanceModel(AircraftCategory.LARGE)

    def test_fuel_flow_takeoff(self, model):
        """Test fuel flow during takeoff is highest."""
        ff_takeoff = model.get_fuel_flow(0, 150, 180000, FlightPhase.TAKEOFF_ROLL)
        ff_cruise = model.get_fuel_flow(35000, 450, 150000, FlightPhase.CRUISE)
        assert ff_takeoff > ff_cruise

    def test_fuel_flow_initial_climb(self, model):
        """Test fuel flow during initial climb."""
        ff_climb = model.get_fuel_flow(3000, 200, 175000, FlightPhase.INITIAL_CLIMB)
        ff_cruise = model.get_fuel_flow(35000, 450, 150000, FlightPhase.CRUISE)
        # Takeoff/initial climb uses 1.8x base flow
        assert ff_climb > ff_cruise

    def test_fuel_flow_climb(self, model):
        """Test fuel flow during climb."""
        ff_climb = model.get_fuel_flow(20000, 300, 160000, FlightPhase.CLIMB)
        ff_cruise = model.get_fuel_flow(35000, 450, 150000, FlightPhase.CRUISE)
        # Climb uses 1.4x base flow
        assert ff_climb > ff_cruise

    def test_fuel_flow_cruise_altitude_effect(self, model):
        """Test cruise fuel flow improves with altitude."""
        ff_low = model.get_fuel_flow(10000, 350, 150000, FlightPhase.CRUISE)
        ff_high = model.get_fuel_flow(38000, 450, 150000, FlightPhase.CRUISE)
        # Better efficiency at altitude
        assert ff_high < ff_low

    def test_fuel_flow_descent(self, model):
        """Test fuel flow during descent is low."""
        ff_descent = model.get_fuel_flow(15000, 300, 130000, FlightPhase.DESCENT)
        ff_cruise = model.get_fuel_flow(35000, 450, 150000, FlightPhase.CRUISE)
        # Descent uses 0.4x base flow
        assert ff_descent < ff_cruise

    def test_fuel_flow_approach(self, model):
        """Test fuel flow during approach."""
        ff_approach = model.get_fuel_flow(3000, 180, 120000, FlightPhase.APPROACH)
        ff_cruise = model.get_fuel_flow(35000, 450, 150000, FlightPhase.CRUISE)
        # Approach uses 0.4x base flow
        assert ff_approach < ff_cruise

    def test_fuel_flow_taxi(self, model):
        """Test fuel flow during taxi is lowest."""
        ff_taxi = model.get_fuel_flow(0, 20, 180000, FlightPhase.TAXI_OUT)
        ff_cruise = model.get_fuel_flow(35000, 450, 150000, FlightPhase.CRUISE)
        # Ground ops use 0.2x base flow
        assert ff_taxi < ff_cruise

    def test_fuel_flow_by_category(self):
        """Test fuel flow varies by category."""
        light_model = SimplifiedPerformanceModel(AircraftCategory.LIGHT)
        heavy_model = SimplifiedPerformanceModel(AircraftCategory.HEAVY)

        ff_light = light_model.get_fuel_flow(10000, 150, 4000, FlightPhase.CRUISE)
        ff_heavy = heavy_model.get_fuel_flow(35000, 480, 500000, FlightPhase.CRUISE)

        # Heavy burns much more fuel
        assert ff_heavy > ff_light * 10


class TestCreatePerformanceModel:
    """Tests for create_performance_model factory function."""

    def test_creates_model(self):
        """Test factory creates a model."""
        model = create_performance_model("B738", AircraftCategory.LARGE)
        assert model is not None

    def test_model_is_performance_model(self):
        """Test returned model implements PerformanceModel."""
        model = create_performance_model("B738", AircraftCategory.LARGE)
        assert hasattr(model, "get_envelope")
        assert hasattr(model, "get_performance")
        assert hasattr(model, "get_climb_rate")
        assert hasattr(model, "get_fuel_flow")

    def test_model_for_unknown_type(self):
        """Test factory handles unknown aircraft types."""
        model = create_performance_model("XXXX", AircraftCategory.LARGE)
        # Should still return a model (simplified)
        assert model is not None
        envelope = model.get_envelope()
        assert envelope is not None

    def test_model_uses_category(self):
        """Test factory respects category for simplified model."""
        light_model = create_performance_model("UNKNOWN", AircraftCategory.LIGHT)
        heavy_model = create_performance_model("UNKNOWN", AircraftCategory.HEAVY)

        light_env = light_model.get_envelope()
        heavy_env = heavy_model.get_envelope()

        # Different categories should have different limits
        assert light_env.max_altitude < heavy_env.max_altitude
        assert light_env.max_takeoff_weight < heavy_env.max_takeoff_weight

    @pytest.mark.skipif(not OPENAP_AVAILABLE, reason="OpenAP not installed")
    def test_creates_openap_model_when_available(self):
        """Test factory creates OpenAP model when available."""
        from atcsim.physics.performance import OpenAPPerformanceModel
        model = create_performance_model("B738", AircraftCategory.LARGE)
        assert isinstance(model, OpenAPPerformanceModel)


class TestAircraftCategories:
    """Tests for aircraft category mappings."""

    def test_super_aircraft(self):
        """Test SUPER category aircraft."""
        assert AIRCRAFT_CATEGORIES["A388"] == AircraftCategory.SUPER
        assert AIRCRAFT_CATEGORIES["A380"] == AircraftCategory.SUPER

    def test_heavy_aircraft(self):
        """Test HEAVY category aircraft."""
        heavy_types = ["B744", "B748", "B772", "B788", "A332", "A359"]
        for ac_type in heavy_types:
            assert AIRCRAFT_CATEGORIES.get(ac_type) == AircraftCategory.HEAVY

    def test_large_aircraft(self):
        """Test LARGE category aircraft."""
        large_types = ["B737", "B738", "B739", "A320", "A321", "E190"]
        for ac_type in large_types:
            assert AIRCRAFT_CATEGORIES.get(ac_type) == AircraftCategory.LARGE

    def test_small_aircraft(self):
        """Test SMALL category aircraft."""
        small_types = ["CRJ2", "CRJ7", "CRJ9", "E145", "C560"]
        for ac_type in small_types:
            assert AIRCRAFT_CATEGORIES.get(ac_type) == AircraftCategory.SMALL

    def test_light_aircraft(self):
        """Test LIGHT category aircraft."""
        light_types = ["C172", "C182", "PA28", "PA32"]
        for ac_type in light_types:
            assert AIRCRAFT_CATEGORIES.get(ac_type) == AircraftCategory.LIGHT


class TestGetAircraftCategory:
    """Tests for get_aircraft_category function."""

    def test_known_types(self):
        """Test known aircraft types."""
        assert get_aircraft_category("B738") == AircraftCategory.LARGE
        assert get_aircraft_category("A388") == AircraftCategory.SUPER
        assert get_aircraft_category("C172") == AircraftCategory.LIGHT

    def test_case_insensitive(self):
        """Test lookup is case insensitive."""
        assert get_aircraft_category("b738") == AircraftCategory.LARGE
        assert get_aircraft_category("B738") == AircraftCategory.LARGE

    def test_unknown_type_defaults_to_large(self):
        """Test unknown types default to LARGE."""
        assert get_aircraft_category("UNKNOWN") == AircraftCategory.LARGE
        assert get_aircraft_category("XXXX") == AircraftCategory.LARGE

    def test_common_narrow_body(self):
        """Test common narrow-body jets."""
        narrow_body = ["B737", "B738", "B739", "B38M", "A319", "A320", "A321"]
        for ac_type in narrow_body:
            assert get_aircraft_category(ac_type) == AircraftCategory.LARGE

    def test_wide_body(self):
        """Test wide-body jets."""
        wide_body = ["B772", "B77W", "B788", "B789", "A332", "A333", "A359"]
        for ac_type in wide_body:
            assert get_aircraft_category(ac_type) == AircraftCategory.HEAVY


class TestCategoryDefaults:
    """Tests for category default values."""

    def test_all_categories_have_defaults(self):
        """Test all categories have default performance values."""
        for category in AircraftCategory:
            model = SimplifiedPerformanceModel(category)
            assert model.defaults is not None
            assert "max_speed" in model.defaults
            assert "climb_rate" in model.defaults
            assert "fuel_flow_cruise" in model.defaults
            assert "mtow" in model.defaults

    def test_category_hierarchy(self):
        """Test category performance hierarchy makes sense."""
        super_model = SimplifiedPerformanceModel(AircraftCategory.SUPER)
        heavy_model = SimplifiedPerformanceModel(AircraftCategory.HEAVY)
        large_model = SimplifiedPerformanceModel(AircraftCategory.LARGE)
        small_model = SimplifiedPerformanceModel(AircraftCategory.SMALL)
        light_model = SimplifiedPerformanceModel(AircraftCategory.LIGHT)

        # MTOW should decrease: SUPER > HEAVY > LARGE > SMALL > LIGHT
        assert super_model.defaults["mtow"] > heavy_model.defaults["mtow"]
        assert heavy_model.defaults["mtow"] > large_model.defaults["mtow"]
        assert large_model.defaults["mtow"] > small_model.defaults["mtow"]
        assert small_model.defaults["mtow"] > light_model.defaults["mtow"]

        # Max altitude should generally decrease
        assert super_model.defaults["max_altitude"] >= light_model.defaults["max_altitude"]
