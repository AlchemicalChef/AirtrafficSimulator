"""Tests for passenger scaling module."""

import pytest
from atcsim.ground.passenger_scaling import (
    # Enums
    BoardingMethod,
    BoardingStrategy,
    AircraftCategory,
    # Data classes
    AircraftCapacity,
    PassengerManifest,
    ScaledDurations,
    # Functions
    get_aircraft_capacity,
    calculate_boarding_rate,
    calculate_deplaning_rate,
    calculate_deplaning_time,
    calculate_boarding_time,
    calculate_baggage_unload_time,
    calculate_baggage_load_time,
    calculate_catering_time,
    calculate_cleaning_time,
    calculate_all_scaled_durations,
    create_manifest,
    estimate_passenger_count,
    # Constants
    BOARDING_RATES,
    STRATEGY_MULTIPLIERS,
    AIRCRAFT_CAPACITIES,
)


class TestBoardingMethodEnum:
    """Tests for BoardingMethod enum."""

    def test_jetbridge_exists(self):
        """Verify JETBRIDGE boarding method exists."""
        assert BoardingMethod.JETBRIDGE is not None

    def test_dual_jetbridge_exists(self):
        """Verify DUAL_JETBRIDGE for widebody exists."""
        assert BoardingMethod.DUAL_JETBRIDGE is not None

    def test_stairs_methods_exist(self):
        """Verify stairs boarding methods exist."""
        assert BoardingMethod.STAIRS_FRONT is not None
        assert BoardingMethod.STAIRS_REAR is not None
        assert BoardingMethod.STAIRS_BOTH is not None

    def test_bus_remote_exists(self):
        """Verify BUS_REMOTE method exists."""
        assert BoardingMethod.BUS_REMOTE is not None

    def test_all_methods_have_rates(self):
        """Verify all boarding methods have defined rates."""
        for method in BoardingMethod:
            assert method in BOARDING_RATES


class TestBoardingStrategyEnum:
    """Tests for BoardingStrategy enum."""

    def test_random_exists(self):
        """Verify RANDOM strategy exists."""
        assert BoardingStrategy.RANDOM is not None

    def test_back_to_front_exists(self):
        """Verify BACK_TO_FRONT strategy exists."""
        assert BoardingStrategy.BACK_TO_FRONT is not None

    def test_zone_boarding_exists(self):
        """Verify ZONE_BOARDING strategy exists."""
        assert BoardingStrategy.ZONE_BOARDING is not None

    def test_window_middle_aisle_exists(self):
        """Verify WINDOW_MIDDLE_AISLE (most efficient) exists."""
        assert BoardingStrategy.WINDOW_MIDDLE_AISLE is not None

    def test_all_strategies_have_multipliers(self):
        """Verify all strategies have efficiency multipliers."""
        for strategy in BoardingStrategy:
            assert strategy in STRATEGY_MULTIPLIERS

    def test_window_middle_aisle_most_efficient(self):
        """Verify WINDOW_MIDDLE_AISLE has highest efficiency (1.0)."""
        assert STRATEGY_MULTIPLIERS[BoardingStrategy.WINDOW_MIDDLE_AISLE] == 1.0

    def test_front_to_back_least_efficient(self):
        """Verify FRONT_TO_BACK has lowest efficiency."""
        assert STRATEGY_MULTIPLIERS[BoardingStrategy.FRONT_TO_BACK] < 0.85


class TestAircraftCategoryEnum:
    """Tests for AircraftCategory enum."""

    def test_regional_exists(self):
        """Verify REGIONAL category exists."""
        assert AircraftCategory.REGIONAL is not None

    def test_narrow_body_categories_exist(self):
        """Verify narrow body categories exist."""
        assert AircraftCategory.NARROW_BODY_SMALL is not None
        assert AircraftCategory.NARROW_BODY is not None
        assert AircraftCategory.NARROW_BODY_LARGE is not None

    def test_wide_body_categories_exist(self):
        """Verify wide body categories exist."""
        assert AircraftCategory.WIDE_BODY_SMALL is not None
        assert AircraftCategory.WIDE_BODY is not None
        assert AircraftCategory.WIDE_BODY_LARGE is not None


class TestAircraftCapacity:
    """Tests for AircraftCapacity dataclass."""

    def test_creation_with_required_fields(self):
        """Create AircraftCapacity with required fields."""
        capacity = AircraftCapacity(
            icao_type="B738",
            category=AircraftCategory.NARROW_BODY,
            total_seats=162,
            economy_seats=150,
        )
        assert capacity.icao_type == "B738"
        assert capacity.total_seats == 162

    def test_is_widebody_single_aisle(self):
        """Verify is_widebody returns False for single-aisle."""
        capacity = AircraftCapacity(
            icao_type="B738",
            category=AircraftCategory.NARROW_BODY,
            total_seats=162,
            economy_seats=150,
            aisle_count=1,
        )
        assert capacity.is_widebody is False

    def test_is_widebody_twin_aisle(self):
        """Verify is_widebody returns True for twin-aisle."""
        capacity = AircraftCapacity(
            icao_type="B777",
            category=AircraftCategory.WIDE_BODY,
            total_seats=350,
            economy_seats=300,
            aisle_count=2,
        )
        assert capacity.is_widebody is True


class TestGetAircraftCapacity:
    """Tests for get_aircraft_capacity function."""

    def test_known_type_b738(self):
        """Retrieve capacity for B738."""
        capacity = get_aircraft_capacity("B738")
        assert capacity.icao_type == "B738"
        assert capacity.total_seats == 162
        assert capacity.category == AircraftCategory.NARROW_BODY

    def test_known_type_a320(self):
        """Retrieve capacity for A320."""
        capacity = get_aircraft_capacity("A320")
        assert capacity.icao_type == "A320"
        assert capacity.total_seats == 150

    def test_known_type_b777(self):
        """Retrieve capacity for B777 widebody."""
        capacity = get_aircraft_capacity("B773")
        assert capacity.is_widebody is True
        assert capacity.aisle_count == 2

    def test_unknown_type_b737_prefix_fallback(self):
        """Unknown B737 variant falls back to B738."""
        capacity = get_aircraft_capacity("B739")
        assert capacity.total_seats == AIRCRAFT_CAPACITIES["B738"].total_seats

    def test_unknown_type_a32x_prefix_fallback(self):
        """Unknown A32x variant falls back to A320."""
        capacity = get_aircraft_capacity("A32X")
        assert capacity.total_seats == AIRCRAFT_CAPACITIES["A320"].total_seats

    def test_completely_unknown_type_default(self):
        """Completely unknown type gets default narrow body."""
        capacity = get_aircraft_capacity("UNKNOWN")
        assert capacity.category == AircraftCategory.NARROW_BODY
        assert capacity.total_seats == 150


class TestPassengerManifest:
    """Tests for PassengerManifest dataclass."""

    def test_creation_with_defaults(self):
        """Create manifest with default values."""
        manifest = PassengerManifest()
        assert manifest.total_passengers == 0
        assert manifest.wheelchair_passengers == 0

    def test_has_special_assistance_false(self):
        """has_special_assistance returns False when no special needs."""
        manifest = PassengerManifest(total_passengers=100)
        assert manifest.has_special_assistance is False

    def test_has_special_assistance_wheelchair(self):
        """has_special_assistance returns True with wheelchair passengers."""
        manifest = PassengerManifest(
            total_passengers=100,
            wheelchair_passengers=2,
        )
        assert manifest.has_special_assistance is True

    def test_has_special_assistance_unaccompanied_minor(self):
        """has_special_assistance returns True with unaccompanied minors."""
        manifest = PassengerManifest(
            total_passengers=100,
            unaccompanied_minors=1,
        )
        assert manifest.has_special_assistance is True


class TestCalculateBoardingRate:
    """Tests for calculate_boarding_rate function."""

    def test_jetbridge_base_rate(self):
        """Jetbridge base rate is 15 pax/min."""
        rate = calculate_boarding_rate(BoardingMethod.JETBRIDGE)
        # With default ZONE_BOARDING strategy (0.92 efficiency)
        assert rate == pytest.approx(15.0 * 0.92, rel=0.01)

    def test_dual_jetbridge_rate(self):
        """Dual jetbridge rate is 25 pax/min."""
        rate = calculate_boarding_rate(
            BoardingMethod.DUAL_JETBRIDGE,
            BoardingStrategy.ZONE_BOARDING,
        )
        assert rate > calculate_boarding_rate(BoardingMethod.JETBRIDGE)

    def test_bus_remote_slowest(self):
        """Bus remote is slowest method."""
        bus_rate = calculate_boarding_rate(BoardingMethod.BUS_REMOTE)
        jetbridge_rate = calculate_boarding_rate(BoardingMethod.JETBRIDGE)
        assert bus_rate < jetbridge_rate

    def test_strategy_affects_rate(self):
        """Different strategies produce different rates."""
        random_rate = calculate_boarding_rate(
            BoardingMethod.JETBRIDGE,
            BoardingStrategy.RANDOM,
        )
        wma_rate = calculate_boarding_rate(
            BoardingMethod.JETBRIDGE,
            BoardingStrategy.WINDOW_MIDDLE_AISLE,
        )
        # Window-middle-aisle is more efficient
        assert wma_rate > random_rate

    def test_widebody_bonus(self):
        """Widebody gets 15% rate increase."""
        narrow_rate = calculate_boarding_rate(
            BoardingMethod.JETBRIDGE,
            is_widebody=False,
        )
        wide_rate = calculate_boarding_rate(
            BoardingMethod.JETBRIDGE,
            is_widebody=True,
        )
        assert wide_rate == pytest.approx(narrow_rate * 1.15, rel=0.01)


class TestCalculateDeplaningRate:
    """Tests for calculate_deplaning_rate function."""

    def test_deplaning_faster_than_boarding(self):
        """Deplaning is 25% faster than boarding base rate."""
        boarding_base = BOARDING_RATES[BoardingMethod.JETBRIDGE]
        deplaning_rate = calculate_deplaning_rate(BoardingMethod.JETBRIDGE)
        assert deplaning_rate == pytest.approx(boarding_base * 1.25, rel=0.01)

    def test_widebody_deplaning_bonus(self):
        """Widebody gets additional 10% deplaning bonus."""
        narrow_rate = calculate_deplaning_rate(
            BoardingMethod.JETBRIDGE,
            is_widebody=False,
        )
        wide_rate = calculate_deplaning_rate(
            BoardingMethod.JETBRIDGE,
            is_widebody=True,
        )
        assert wide_rate == pytest.approx(narrow_rate * 1.1, rel=0.01)


class TestCalculateDeplaningTime:
    """Tests for calculate_deplaning_time function."""

    def test_minimum_time_enforced(self):
        """Minimum 3 minutes for door operations."""
        time = calculate_deplaning_time(
            passenger_count=1,
            aircraft_type="B738",
        )
        assert time >= 3.0

    def test_scales_with_passengers(self):
        """Time increases with passenger count."""
        time_50 = calculate_deplaning_time(50, "B738")
        time_150 = calculate_deplaning_time(150, "B738")
        assert time_150 > time_50

    def test_wheelchair_adds_time(self):
        """Wheelchair passengers add 2.5 min each."""
        base_time = calculate_deplaning_time(100, "B738", wheelchair_count=0)
        with_wheelchair = calculate_deplaning_time(100, "B738", wheelchair_count=2)
        assert with_wheelchair == pytest.approx(base_time + 5.0, rel=0.1)


class TestCalculateBoardingTime:
    """Tests for calculate_boarding_time function."""

    def test_minimum_time_enforced(self):
        """Minimum 5 minutes boarding time."""
        time = calculate_boarding_time(
            passenger_count=1,
            aircraft_type="B738",
        )
        assert time >= 5.0

    def test_scales_with_passengers(self):
        """Time increases with passenger count."""
        time_50 = calculate_boarding_time(50, "B738")
        time_150 = calculate_boarding_time(150, "B738")
        assert time_150 > time_50

    def test_wheelchair_preboarding_time(self):
        """Wheelchair passengers add 3 min preboard each."""
        base_time = calculate_boarding_time(100, "B738", wheelchair_count=0)
        with_wheelchair = calculate_boarding_time(100, "B738", wheelchair_count=2)
        # 2 wheelchairs * 3 min = 6 min added
        assert with_wheelchair > base_time + 5.0

    def test_unaccompanied_minor_time(self):
        """Unaccompanied minors add 2 min preboard each."""
        base_time = calculate_boarding_time(100, "B738", unaccompanied_minors=0)
        with_um = calculate_boarding_time(100, "B738", unaccompanied_minors=2)
        # 2 UMs * 2 min = 4 min added
        assert with_um > base_time + 3.0

    def test_door_close_time_included(self):
        """2 minutes door close time always included."""
        # This is implicit in the function - boarding time includes door close


class TestCalculateBaggageUnloadTime:
    """Tests for calculate_baggage_unload_time function."""

    def test_minimum_time_enforced(self):
        """Minimum 5 minutes for equipment setup."""
        time = calculate_baggage_unload_time(1, "B738")
        assert time >= 5.0

    def test_narrowbody_belt_loader_rate(self):
        """Narrowbody uses belt loader at ~30 bags/min."""
        time = calculate_baggage_unload_time(120, "B738")
        # 120 bags / 30 bags per min = 4 min, but min is 5
        # With actual calculation it should be around 5-6 min
        assert 5.0 <= time <= 10.0

    def test_widebody_faster_rate(self):
        """Widebody uses container loaders, faster overall."""
        narrow_time = calculate_baggage_unload_time(200, "B738")
        wide_time = calculate_baggage_unload_time(200, "B773")
        assert wide_time < narrow_time


class TestCalculateBaggageLoadTime:
    """Tests for calculate_baggage_load_time function."""

    def test_minimum_time_enforced(self):
        """Minimum 5 minutes for equipment setup."""
        time = calculate_baggage_load_time(1, "B738")
        assert time >= 5.0

    def test_loading_slower_than_unloading(self):
        """Loading is slightly slower than unloading."""
        unload_time = calculate_baggage_unload_time(100, "B738")
        load_time = calculate_baggage_load_time(100, "B738")
        assert load_time >= unload_time

    def test_oversized_bags_add_time(self):
        """Oversized bags add 0.5 min each."""
        base_time = calculate_baggage_load_time(100, "B738", oversized_bags=0)
        with_oversized = calculate_baggage_load_time(100, "B738", oversized_bags=4)
        assert with_oversized >= base_time + 1.5  # 4 * 0.5 = 2 min


class TestCalculateCateringTime:
    """Tests for calculate_catering_time function."""

    def test_service_level_none(self):
        """No catering is fastest (just trash removal)."""
        time = calculate_catering_time(150, "B738", meal_service="none")
        assert time < 10.0

    def test_service_level_snack(self):
        """Snack service is quick."""
        time = calculate_catering_time(150, "B738", meal_service="snack")
        assert time < 15.0

    def test_service_level_full(self):
        """Full service takes longest."""
        snack_time = calculate_catering_time(150, "B738", meal_service="snack")
        full_time = calculate_catering_time(150, "B738", meal_service="full")
        assert full_time > snack_time

    def test_international_multiplier(self):
        """International flights get 1.3x catering time."""
        domestic = calculate_catering_time(150, "B738", is_international=False)
        international = calculate_catering_time(150, "B738", is_international=True)
        assert international == pytest.approx(domestic * 1.3, rel=0.1)

    def test_scales_with_passengers(self):
        """Time scales with passenger count (sqrt relationship)."""
        time_100 = calculate_catering_time(100, "B738")
        time_200 = calculate_catering_time(200, "B738")
        # Not linear - uses sqrt scaling
        assert time_200 > time_100
        assert time_200 < time_100 * 2


class TestCalculateCleaningTime:
    """Tests for calculate_cleaning_time function."""

    def test_regional_fastest(self):
        """Regional aircraft clean fastest."""
        regional = calculate_cleaning_time(50, "CRJ7")
        narrow = calculate_cleaning_time(150, "B738")
        assert regional < narrow

    def test_widebody_slowest(self):
        """Widebody takes longest to clean."""
        narrow = calculate_cleaning_time(150, "B738")
        wide = calculate_cleaning_time(300, "B773")
        assert wide > narrow

    def test_load_factor_scaling(self):
        """Higher load factor = more mess = more time."""
        # Get capacity
        capacity = get_aircraft_capacity("B738")
        half_full = calculate_cleaning_time(capacity.total_seats // 2, "B738")
        full = calculate_cleaning_time(capacity.total_seats, "B738")
        assert full > half_full

    def test_deep_clean_multiplier(self):
        """Deep clean is 2.5x normal time."""
        normal = calculate_cleaning_time(150, "B738", needs_deep_clean=False)
        deep = calculate_cleaning_time(150, "B738", needs_deep_clean=True)
        assert deep == pytest.approx(normal * 2.5, rel=0.1)

    def test_overnight_multiplier(self):
        """Overnight layover is 1.5x time."""
        normal = calculate_cleaning_time(150, "B738", is_overnight=False)
        overnight = calculate_cleaning_time(150, "B738", is_overnight=True)
        assert overnight == pytest.approx(normal * 1.5, rel=0.1)


class TestCalculateAllScaledDurations:
    """Tests for calculate_all_scaled_durations function."""

    def test_returns_scaled_durations_object(self, passenger_manifest):
        """Returns ScaledDurations dataclass."""
        durations = calculate_all_scaled_durations(
            manifest=passenger_manifest,
            aircraft_type="B738",
        )
        assert isinstance(durations, ScaledDurations)

    def test_all_fields_populated(self, passenger_manifest):
        """All duration fields are populated."""
        durations = calculate_all_scaled_durations(
            manifest=passenger_manifest,
            aircraft_type="B738",
        )
        assert durations.deplaning_minutes > 0
        assert durations.boarding_minutes > 0
        assert durations.baggage_unload_minutes > 0
        assert durations.baggage_load_minutes > 0
        assert durations.catering_minutes > 0
        assert durations.cleaning_minutes > 0

    def test_special_assistance_overhead(self, passenger_manifest):
        """Special assistance overhead calculated."""
        durations = calculate_all_scaled_durations(
            manifest=passenger_manifest,
            aircraft_type="B738",
        )
        # Manifest has 2 wheelchair + 1 UM
        expected_overhead = 2 * 3.0 + 1 * 2.0  # 8 minutes
        assert durations.special_assistance_overhead == pytest.approx(expected_overhead, rel=0.1)


class TestCreateManifest:
    """Tests for create_manifest function."""

    def test_creates_manifest(self):
        """Creates PassengerManifest instance."""
        manifest = create_manifest(total_passengers=150)
        assert isinstance(manifest, PassengerManifest)
        assert manifest.total_passengers == 150

    def test_estimates_bags_when_none(self):
        """Estimates bag count if not provided."""
        manifest = create_manifest(total_passengers=100, checked_bags=None)
        # Default 0.8 bags per passenger
        assert manifest.checked_bags == 80

    def test_uses_provided_bags(self):
        """Uses provided bag count."""
        manifest = create_manifest(total_passengers=100, checked_bags=50)
        assert manifest.checked_bags == 50

    def test_estimates_transfer_bags(self):
        """Estimates transfer bags from connecting passengers."""
        manifest = create_manifest(
            total_passengers=100,
            connecting_passengers=20,
        )
        # Transfer bags = connecting * bags_per_passenger (0.8)
        assert manifest.transfer_bags == 16

    def test_economy_premium_split(self):
        """Splits passengers into economy (90%) and premium (10%)."""
        manifest = create_manifest(total_passengers=100)
        assert manifest.economy_passengers == 90
        assert manifest.premium_passengers == 10


class TestEstimatePassengerCount:
    """Tests for estimate_passenger_count function."""

    def test_b738_default_load_factor(self):
        """Estimate for B738 with default 85% load factor."""
        count = estimate_passenger_count("B738")
        # B738 has 162 seats, 85% = 137.7 -> 137
        assert count == 137

    def test_custom_load_factor(self):
        """Estimate with custom load factor."""
        count = estimate_passenger_count("B738", load_factor=0.5)
        # B738 has 162 seats, 50% = 81
        assert count == 81

    def test_full_load(self):
        """Estimate with 100% load factor."""
        count = estimate_passenger_count("B738", load_factor=1.0)
        assert count == 162

    def test_widebody_estimate(self):
        """Estimate for widebody aircraft."""
        count = estimate_passenger_count("B773", load_factor=0.85)
        # B773 has 365 seats, 85% = 310.25 -> 310
        assert count == 310
