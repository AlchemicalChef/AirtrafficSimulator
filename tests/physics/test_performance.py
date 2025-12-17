"""
Tests for aircraft performance models.

Tests cover:
- PerformanceEnvelope dataclass
- PerformanceData dataclass
- SimplifiedPerformanceModel calculations
- Performance model factory function
- Aircraft category mappings
"""

import pytest

from atcsim.physics.performance import (
    PerformanceEnvelope,
    PerformanceData,
    SimplifiedPerformanceModel,
    create_performance_model,
    get_aircraft_category,
    AIRCRAFT_CATEGORIES,
    OPENAP_AVAILABLE,
)
from atcsim.entities.aircraft import AircraftCategory, FlightPhase


class TestPerformanceEnvelope:
    """Tests for PerformanceEnvelope dataclass."""

    def test_default_values(self):
        """Test default performance envelope values."""
        envelope = PerformanceEnvelope()

        assert envelope.min_speed_clean == 180.0
        assert envelope.min_speed_landing == 120.0
        assert envelope.max_speed_below_10k == 250.0
        assert envelope.max_operating_speed == 350.0
        assert envelope.max_mach == 0.82

    def test_altitude_limits(self):
        """Test altitude limit defaults."""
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

    def test_custom_values(self):
        """Test creating envelope with custom values."""
        envelope = PerformanceEnvelope(
            max_altitude=43000.0,
            max_mach=0.85,
            max_takeoff_weight=650000.0,
        )

        assert envelope.max_altitude == 43000.0
        assert envelope.max_mach == 0.85
        assert envelope.max_takeoff_weight == 650000.0


class TestPerformanceData:
    """Tests for PerformanceData dataclass."""

    def test_default_values(self):
        """Test default performance data values."""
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

    def test_custom_values(self):
        """Test creating data with custom values."""
        data = PerformanceData(
            max_thrust=25000.0,
            fuel_flow=1200.0,
            optimal_climb_rate=3000.0,
        )

        assert data.max_thrust == 25000.0
        assert data.fuel_flow == 1200.0
        assert data.optimal_climb_rate == 3000.0


class TestSimplifiedPerformanceModel:
    """Tests for SimplifiedPerformanceModel class."""

    @pytest.fixture
    def large_model(self):
        """Create a model for large aircraft."""
        return SimplifiedPerformanceModel(AircraftCategory.LARGE)

    @pytest.fixture
    def heavy_model(self):
        """Create a model for heavy aircraft."""
        return SimplifiedPerformanceModel(AircraftCategory.HEAVY)

    @pytest.fixture
    def light_model(self):
        """Create a model for light aircraft."""
        return SimplifiedPerformanceModel(AircraftCategory.LIGHT)

    def test_initialization_large(self, large_model):
        """Test initialization with large category."""
        assert large_model.category == AircraftCategory.LARGE
        assert large_model.defaults is not None

    def test_initialization_all_categories(self):
        """Test initialization with all categories."""
        for category in AircraftCategory:
            model = SimplifiedPerformanceModel(category)
            assert model.category == category

    def test_get_envelope_large(self, large_model):
        """Test getting envelope for large aircraft."""
        envelope = large_model.get_envelope()

        assert envelope.max_operating_speed == 340  # B737 VMO is 340 kt
        assert envelope.max_mach == 0.82
        assert envelope.max_altitude == 41000

    def test_get_envelope_heavy(self, heavy_model):
        """Test getting envelope for heavy aircraft."""
        envelope = heavy_model.get_envelope()

        assert envelope.max_altitude == 43000
        assert envelope.max_takeoff_weight > 600000

    def test_get_envelope_light(self, light_model):
        """Test getting envelope for light aircraft."""
        envelope = light_model.get_envelope()

        assert envelope.max_altitude == 14000  # C172S service ceiling ~14,000 ft
        assert envelope.max_operating_speed == 140  # C172/PA28 ~120-140 kt
        assert envelope.max_takeoff_weight < 10000

    def test_envelope_relationships(self, large_model):
        """Test that envelope values have proper relationships."""
        envelope = large_model.get_envelope()

        # Max landing weight should be less than MTOW
        assert envelope.max_landing_weight < envelope.max_takeoff_weight

        # OEW should be less than max landing weight
        assert envelope.operating_empty_weight < envelope.max_landing_weight


class TestSimplifiedPerformanceModelPerformance:
    """Tests for SimplifiedPerformanceModel.get_performance()."""

    @pytest.fixture
    def model(self):
        return SimplifiedPerformanceModel(AircraftCategory.LARGE)

    def test_get_performance_cruise(self, model):
        """Test getting performance during cruise."""
        data = model.get_performance(
            altitude=35000,
            speed=450,
            weight=150000,
            phase=FlightPhase.CRUISE,
        )

        assert data.optimal_climb_speed == 280
        assert data.optimal_descent_speed == 290
        assert data.fuel_flow > 0

    def test_get_performance_climb(self, model):
        """Test getting performance during climb."""
        data = model.get_performance(
            altitude=20000,
            speed=280,
            weight=170000,
            phase=FlightPhase.CLIMB,
        )

        assert data.optimal_climb_rate > 0
        assert data.fuel_flow > 0

    def test_performance_varies_with_altitude(self, model):
        """Test that performance varies with altitude."""
        low_alt = model.get_performance(5000, 250, 150000, FlightPhase.CLIMB)
        high_alt = model.get_performance(35000, 250, 150000, FlightPhase.CLIMB)

        # Climb rate should decrease with altitude
        assert high_alt.optimal_climb_rate < low_alt.optimal_climb_rate

    def test_performance_varies_with_weight(self, model):
        """Test that performance varies with weight."""
        light = model.get_performance(20000, 280, 100000, FlightPhase.CLIMB)
        heavy = model.get_performance(20000, 280, 170000, FlightPhase.CLIMB)

        # Climb rate should decrease with weight
        assert heavy.optimal_climb_rate < light.optimal_climb_rate


class TestSimplifiedPerformanceModelClimbRate:
    """Tests for SimplifiedPerformanceModel.get_climb_rate()."""

    @pytest.fixture
    def model(self):
        return SimplifiedPerformanceModel(AircraftCategory.LARGE)

    def test_climb_rate_at_sea_level(self, model):
        """Test climb rate at sea level."""
        envelope = model.get_envelope()
        climb_rate = model.get_climb_rate(0, 250, 150000)

        # At sea level with moderate weight, should be near max
        assert climb_rate > envelope.max_climb_rate * 0.5
        assert climb_rate <= envelope.max_climb_rate

    def test_climb_rate_decreases_with_altitude(self, model):
        """Test that climb rate decreases with altitude."""
        rate_5k = model.get_climb_rate(5000, 280, 150000)
        rate_20k = model.get_climb_rate(20000, 280, 150000)
        rate_35k = model.get_climb_rate(35000, 280, 150000)

        assert rate_20k < rate_5k
        assert rate_35k < rate_20k

    def test_climb_rate_decreases_with_weight(self, model):
        """Test that climb rate decreases with weight."""
        rate_light = model.get_climb_rate(20000, 280, 100000)
        rate_heavy = model.get_climb_rate(20000, 280, 170000)

        assert rate_heavy < rate_light

    def test_climb_rate_always_positive(self, model):
        """Test that climb rate is always positive."""
        envelope = model.get_envelope()

        # Even at max altitude and weight
        rate = model.get_climb_rate(
            envelope.max_altitude,
            250,
            envelope.max_takeoff_weight,
        )

        assert rate > 0


class TestSimplifiedPerformanceModelFuelFlow:
    """Tests for SimplifiedPerformanceModel.get_fuel_flow()."""

    @pytest.fixture
    def model(self):
        return SimplifiedPerformanceModel(AircraftCategory.LARGE)

    def test_fuel_flow_takeoff(self, model):
        """Test fuel flow during takeoff."""
        fuel_flow = model.get_fuel_flow(0, 150, 170000, FlightPhase.TAKEOFF_ROLL)

        assert fuel_flow > 0

    def test_fuel_flow_climb(self, model):
        """Test fuel flow during climb."""
        fuel_flow = model.get_fuel_flow(15000, 280, 165000, FlightPhase.CLIMB)

        assert fuel_flow > 0

    def test_fuel_flow_cruise(self, model):
        """Test fuel flow during cruise."""
        fuel_flow = model.get_fuel_flow(35000, 450, 140000, FlightPhase.CRUISE)

        assert fuel_flow > 0

    def test_fuel_flow_descent(self, model):
        """Test fuel flow during descent."""
        fuel_flow = model.get_fuel_flow(25000, 290, 135000, FlightPhase.DESCENT)

        assert fuel_flow > 0

    def test_fuel_flow_on_ground(self, model):
        """Test fuel flow on ground (taxi)."""
        fuel_flow = model.get_fuel_flow(0, 20, 170000, FlightPhase.TAXI_OUT)

        assert fuel_flow > 0

    def test_fuel_flow_phase_comparison(self, model):
        """Test that fuel flow varies appropriately by phase."""
        weight = 150000
        altitude = 10000
        speed = 280

        takeoff_ff = model.get_fuel_flow(0, 150, weight, FlightPhase.TAKEOFF_ROLL)
        climb_ff = model.get_fuel_flow(altitude, speed, weight, FlightPhase.CLIMB)
        cruise_ff = model.get_fuel_flow(35000, 450, weight, FlightPhase.CRUISE)
        descent_ff = model.get_fuel_flow(altitude, speed, weight, FlightPhase.DESCENT)
        taxi_ff = model.get_fuel_flow(0, 20, weight, FlightPhase.TAXI_IN)

        # Takeoff should be highest
        assert takeoff_ff > climb_ff
        assert takeoff_ff > cruise_ff

        # Descent and taxi should be lowest
        assert descent_ff < cruise_ff
        assert taxi_ff < cruise_ff

    def test_cruise_fuel_flow_altitude_effect(self, model):
        """Test that cruise fuel flow decreases with altitude."""
        ff_low = model.get_fuel_flow(20000, 400, 150000, FlightPhase.CRUISE)
        ff_high = model.get_fuel_flow(35000, 450, 150000, FlightPhase.CRUISE)

        # Higher altitude should be more efficient
        assert ff_high < ff_low


class TestCreatePerformanceModel:
    """Tests for create_performance_model factory function."""

    def test_creates_simplified_model_for_unknown_type(self):
        """Test that factory creates simplified model for unknown aircraft."""
        model = create_performance_model("XXXX", AircraftCategory.LARGE)

        assert isinstance(model, SimplifiedPerformanceModel)

    def test_creates_model_with_correct_category(self):
        """Test that factory uses the specified category."""
        model = create_performance_model("XXXX", AircraftCategory.HEAVY)

        assert isinstance(model, SimplifiedPerformanceModel)
        assert model.category == AircraftCategory.HEAVY

    def test_creates_model_for_all_categories(self):
        """Test creating models for all categories."""
        for category in AircraftCategory:
            model = create_performance_model("UNKNOWN", category)
            assert model is not None


class TestGetAircraftCategory:
    """Tests for get_aircraft_category function."""

    @pytest.mark.parametrize("aircraft_type,expected", [
        ("A388", AircraftCategory.SUPER),
        ("A380", AircraftCategory.SUPER),
        ("B744", AircraftCategory.HEAVY),
        ("B772", AircraftCategory.HEAVY),
        ("B788", AircraftCategory.HEAVY),
        ("B738", AircraftCategory.LARGE),
        ("A320", AircraftCategory.LARGE),
        ("E175", AircraftCategory.LARGE),
        ("CRJ2", AircraftCategory.SMALL),
        ("CRJ9", AircraftCategory.SMALL),
        ("C172", AircraftCategory.LIGHT),
        ("PA28", AircraftCategory.LIGHT),
    ])
    def test_known_aircraft_types(self, aircraft_type, expected):
        """Test category lookup for known aircraft types."""
        result = get_aircraft_category(aircraft_type)

        assert result == expected

    def test_unknown_aircraft_defaults_to_large(self):
        """Test that unknown aircraft defaults to LARGE."""
        result = get_aircraft_category("UNKNOWN")

        assert result == AircraftCategory.LARGE

    def test_case_insensitive(self):
        """Test that lookup is case insensitive."""
        result_upper = get_aircraft_category("B738")
        result_lower = get_aircraft_category("b738")
        result_mixed = get_aircraft_category("B738")

        assert result_upper == result_lower == result_mixed


class TestAircraftCategoriesMapping:
    """Tests for AIRCRAFT_CATEGORIES constant."""

    def test_super_aircraft_exist(self):
        """Test that super category aircraft are defined."""
        super_aircraft = [k for k, v in AIRCRAFT_CATEGORIES.items()
                        if v == AircraftCategory.SUPER]
        assert len(super_aircraft) >= 1
        assert "A388" in super_aircraft or "A380" in super_aircraft

    def test_heavy_aircraft_exist(self):
        """Test that heavy category aircraft are defined."""
        heavy_aircraft = [k for k, v in AIRCRAFT_CATEGORIES.items()
                        if v == AircraftCategory.HEAVY]
        assert len(heavy_aircraft) >= 5

    def test_large_aircraft_exist(self):
        """Test that large category aircraft are defined."""
        large_aircraft = [k for k, v in AIRCRAFT_CATEGORIES.items()
                        if v == AircraftCategory.LARGE]
        assert len(large_aircraft) >= 10
        assert "B738" in large_aircraft
        assert "A320" in large_aircraft

    def test_small_aircraft_exist(self):
        """Test that small category aircraft are defined."""
        small_aircraft = [k for k, v in AIRCRAFT_CATEGORIES.items()
                        if v == AircraftCategory.SMALL]
        assert len(small_aircraft) >= 3

    def test_light_aircraft_exist(self):
        """Test that light category aircraft are defined."""
        light_aircraft = [k for k, v in AIRCRAFT_CATEGORIES.items()
                        if v == AircraftCategory.LIGHT]
        assert len(light_aircraft) >= 2


class TestSimplifiedPerformanceModelCategoryDefaults:
    """Tests for category-specific default values."""

    def test_super_category_defaults(self):
        """Test super category has appropriate defaults."""
        model = SimplifiedPerformanceModel(AircraftCategory.SUPER)
        envelope = model.get_envelope()

        assert envelope.max_takeoff_weight > 1000000
        assert envelope.max_altitude >= 43000

    def test_heavy_category_defaults(self):
        """Test heavy category has appropriate defaults."""
        model = SimplifiedPerformanceModel(AircraftCategory.HEAVY)
        envelope = model.get_envelope()

        assert envelope.max_takeoff_weight > 500000
        assert envelope.max_altitude >= 43000

    def test_large_category_defaults(self):
        """Test large category has appropriate defaults."""
        model = SimplifiedPerformanceModel(AircraftCategory.LARGE)
        envelope = model.get_envelope()

        assert 100000 < envelope.max_takeoff_weight < 300000
        assert envelope.max_altitude >= 40000

    def test_small_category_defaults(self):
        """Test small category has appropriate defaults."""
        model = SimplifiedPerformanceModel(AircraftCategory.SMALL)
        envelope = model.get_envelope()

        assert 30000 < envelope.max_takeoff_weight < 100000
        assert envelope.max_altitude >= 30000

    def test_light_category_defaults(self):
        """Test light category has appropriate defaults."""
        model = SimplifiedPerformanceModel(AircraftCategory.LIGHT)
        envelope = model.get_envelope()

        assert envelope.max_takeoff_weight < 10000
        assert envelope.max_altitude <= 25000
        assert envelope.max_operating_speed <= 250


class TestPerformanceModelIntegration:
    """Integration tests for performance models."""

    @pytest.fixture
    def b738_model(self):
        """Create a B737-800 model."""
        category = get_aircraft_category("B738")
        return create_performance_model("B738", category)

    def test_realistic_b738_envelope(self, b738_model):
        """Test B737-800 has realistic envelope."""
        envelope = b738_model.get_envelope()

        # B737-800 typical values
        assert 150000 < envelope.max_takeoff_weight < 200000
        assert envelope.max_altitude >= 40000
        assert 0.78 <= envelope.max_mach <= 0.85

    def test_realistic_climb_profile(self, b738_model):
        """Test realistic climb profile."""
        weight = 160000

        # Climb rates should decrease with altitude
        rates = []
        for alt in [5000, 15000, 25000, 35000]:
            rate = b738_model.get_climb_rate(alt, 280, weight)
            rates.append(rate)
            assert rate > 0

        # Each rate should be less than the previous
        for i in range(1, len(rates)):
            assert rates[i] < rates[i-1]

    def test_realistic_fuel_flow_profile(self, b738_model):
        """Test realistic fuel flow through flight phases."""
        weight = 155000

        # Get fuel flows for different phases
        taxi_ff = b738_model.get_fuel_flow(0, 20, weight, FlightPhase.TAXI_OUT)
        takeoff_ff = b738_model.get_fuel_flow(0, 150, weight, FlightPhase.TAKEOFF_ROLL)
        climb_ff = b738_model.get_fuel_flow(15000, 280, weight, FlightPhase.CLIMB)
        cruise_ff = b738_model.get_fuel_flow(35000, 450, weight, FlightPhase.CRUISE)
        descent_ff = b738_model.get_fuel_flow(20000, 290, weight, FlightPhase.DESCENT)

        # All should be positive
        assert all(ff > 0 for ff in [taxi_ff, takeoff_ff, climb_ff, cruise_ff, descent_ff])

        # Takeoff should be highest
        assert takeoff_ff > climb_ff > cruise_ff > descent_ff
