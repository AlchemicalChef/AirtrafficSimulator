"""
Tests for the airport entity module.

Tests cover:
- RunwaySurface, RunwayCondition, AirportClass enums
- ILSData dataclass
- RunwayEnd with reciprocal designator calculation
- Runway with get_end and availability
- Gate with accommodation checking
- Taxiway dataclass
- AirportFrequency dataclass
- Airport with runway, gate, and frequency lookups
- create_kjfk factory function
"""

import pytest

from atcsim.entities.aircraft import Position3D
from atcsim.entities.airport import (
    Airport,
    AirportClass,
    AirportFrequency,
    Gate,
    ILSData,
    Runway,
    RunwayCondition,
    RunwayEnd,
    RunwaySurface,
    Taxiway,
    create_kjfk,
)


class TestRunwaySurface:
    """Tests for RunwaySurface enum."""

    def test_asphalt_exists(self):
        """Test ASPHALT surface exists."""
        assert RunwaySurface.ASPHALT is not None

    def test_concrete_exists(self):
        """Test CONCRETE surface exists."""
        assert RunwaySurface.CONCRETE is not None

    def test_asphalt_concrete_exists(self):
        """Test ASPHALT_CONCRETE surface exists."""
        assert RunwaySurface.ASPHALT_CONCRETE is not None

    def test_grass_exists(self):
        """Test GRASS surface exists."""
        assert RunwaySurface.GRASS is not None

    def test_gravel_exists(self):
        """Test GRAVEL surface exists."""
        assert RunwaySurface.GRAVEL is not None

    def test_dirt_exists(self):
        """Test DIRT surface exists."""
        assert RunwaySurface.DIRT is not None

    def test_water_exists(self):
        """Test WATER surface exists for seaplanes."""
        assert RunwaySurface.WATER is not None

    def test_all_surfaces_unique(self):
        """Test all surfaces have unique values."""
        surfaces = [
            RunwaySurface.ASPHALT,
            RunwaySurface.CONCRETE,
            RunwaySurface.ASPHALT_CONCRETE,
            RunwaySurface.GRASS,
            RunwaySurface.GRAVEL,
            RunwaySurface.DIRT,
            RunwaySurface.WATER,
        ]
        values = [s.value for s in surfaces]
        assert len(values) == len(set(values))


class TestRunwayCondition:
    """Tests for RunwayCondition enum."""

    def test_dry_condition_exists(self):
        """Test DRY condition exists."""
        assert RunwayCondition.DRY is not None

    def test_wet_condition_exists(self):
        """Test WET condition exists."""
        assert RunwayCondition.WET is not None

    def test_contaminated_condition_exists(self):
        """Test CONTAMINATED condition exists."""
        assert RunwayCondition.CONTAMINATED is not None

    def test_snow_condition_exists(self):
        """Test SNOW condition exists."""
        assert RunwayCondition.SNOW is not None

    def test_ice_condition_exists(self):
        """Test ICE condition exists."""
        assert RunwayCondition.ICE is not None

    def test_standing_water_condition_exists(self):
        """Test STANDING_WATER condition exists."""
        assert RunwayCondition.STANDING_WATER is not None


class TestAirportClass:
    """Tests for AirportClass enum."""

    def test_class_b_exists(self):
        """Test CLASS_B exists for major airports."""
        assert AirportClass.CLASS_B is not None
        assert AirportClass.CLASS_B.value == "B"

    def test_class_c_exists(self):
        """Test CLASS_C exists for busy radar airports."""
        assert AirportClass.CLASS_C is not None
        assert AirportClass.CLASS_C.value == "C"

    def test_class_d_exists(self):
        """Test CLASS_D exists for towered airports."""
        assert AirportClass.CLASS_D is not None
        assert AirportClass.CLASS_D.value == "D"

    def test_class_g_exists(self):
        """Test CLASS_G exists for uncontrolled airports."""
        assert AirportClass.CLASS_G is not None
        assert AirportClass.CLASS_G.value == "G"


class TestILSData:
    """Tests for ILSData dataclass."""

    def test_basic_creation(self):
        """Test basic ILS creation."""
        ils = ILSData(frequency="110.90", course=44.0)

        assert ils.frequency == "110.90"
        assert ils.course == 44.0

    def test_default_values(self):
        """Test ILS default values."""
        ils = ILSData(frequency="110.90", course=44.0)

        assert ils.glideslope_angle == 3.0
        assert ils.threshold_crossing_height == 50.0
        assert ils.category == "I"
        assert ils.has_dme is True
        assert ils.identifier == ""

    def test_custom_glideslope(self):
        """Test custom glideslope angle."""
        ils = ILSData(frequency="110.90", course=44.0, glideslope_angle=3.5)

        assert ils.glideslope_angle == 3.5

    def test_category_iii_ils(self):
        """Test CAT III ILS."""
        ils = ILSData(
            frequency="110.90",
            course=44.0,
            category="III",
            identifier="IJFK",
        )

        assert ils.category == "III"
        assert ils.identifier == "IJFK"


class TestRunwayEnd:
    """Tests for RunwayEnd dataclass."""

    @pytest.fixture
    def sample_runway_end(self):
        """Create a sample runway end."""
        return RunwayEnd(
            designator="04L",
            heading=44.0,
            threshold_position=Position3D(40.6253, -73.8017, 12),
            threshold_elevation=12.0,
        )

    def test_basic_creation(self, sample_runway_end):
        """Test basic runway end creation."""
        assert sample_runway_end.designator == "04L"
        assert sample_runway_end.heading == 44.0
        assert sample_runway_end.threshold_elevation == 12.0

    def test_default_values(self, sample_runway_end):
        """Test runway end default values."""
        assert sample_runway_end.displaced_threshold == 0.0
        assert sample_runway_end.ils is None
        assert sample_runway_end.has_vasi is False
        assert sample_runway_end.has_papi is True
        assert sample_runway_end.approach_lights == "MALSR"
        assert sample_runway_end.runway_lights == "HIRL"

    def test_reciprocal_designator_left_to_right(self):
        """Test reciprocal designator for L -> R."""
        end = RunwayEnd(
            designator="04L",
            heading=44.0,
            threshold_position=Position3D(40.0, -74.0, 10),
            threshold_elevation=10.0,
        )

        assert end.reciprocal_designator == "22R"

    def test_reciprocal_designator_right_to_left(self):
        """Test reciprocal designator for R -> L."""
        end = RunwayEnd(
            designator="22R",
            heading=224.0,
            threshold_position=Position3D(40.0, -74.0, 10),
            threshold_elevation=10.0,
        )

        assert end.reciprocal_designator == "04L"

    def test_reciprocal_designator_center(self):
        """Test reciprocal designator for C -> C."""
        end = RunwayEnd(
            designator="09C",
            heading=90.0,
            threshold_position=Position3D(40.0, -74.0, 10),
            threshold_elevation=10.0,
        )

        # Center stays center
        assert end.reciprocal_designator == "27C"

    def test_reciprocal_designator_no_suffix(self):
        """Test reciprocal designator without suffix."""
        end = RunwayEnd(
            designator="09",
            heading=90.0,
            threshold_position=Position3D(40.0, -74.0, 10),
            threshold_elevation=10.0,
        )

        assert end.reciprocal_designator == "27"

    def test_reciprocal_designator_runway_36(self):
        """Test reciprocal for runway 36 -> 18."""
        end = RunwayEnd(
            designator="36",
            heading=360.0,
            threshold_position=Position3D(40.0, -74.0, 10),
            threshold_elevation=10.0,
        )

        assert end.reciprocal_designator == "18"

    def test_reciprocal_designator_runway_18(self):
        """Test reciprocal for runway 18 -> 36."""
        end = RunwayEnd(
            designator="18",
            heading=180.0,
            threshold_position=Position3D(40.0, -74.0, 10),
            threshold_elevation=10.0,
        )

        assert end.reciprocal_designator == "36"

    def test_repr_without_ils(self, sample_runway_end):
        """Test runway end repr without ILS."""
        result = repr(sample_runway_end)

        assert "04L" in result
        assert "HDG 44" in result
        assert "ILS" not in result

    def test_repr_with_ils(self):
        """Test runway end repr with ILS."""
        end = RunwayEnd(
            designator="04L",
            heading=44.0,
            threshold_position=Position3D(40.0, -74.0, 10),
            threshold_elevation=10.0,
            ils=ILSData(frequency="110.90", course=44.0),
        )

        result = repr(end)

        assert "ILS 110.90" in result


class TestRunway:
    """Tests for Runway dataclass."""

    @pytest.fixture
    def sample_runway(self):
        """Create a sample runway."""
        return Runway(
            identifier="04L/22R",
            length=12000.0,
            width=150.0,
            surface=RunwaySurface.ASPHALT_CONCRETE,
            primary_end=RunwayEnd(
                designator="04L",
                heading=44.0,
                threshold_position=Position3D(40.0, -74.0, 10),
                threshold_elevation=10.0,
            ),
            secondary_end=RunwayEnd(
                designator="22R",
                heading=224.0,
                threshold_position=Position3D(40.1, -73.9, 10),
                threshold_elevation=10.0,
            ),
        )

    def test_basic_creation(self, sample_runway):
        """Test basic runway creation."""
        assert sample_runway.identifier == "04L/22R"
        assert sample_runway.length == 12000.0
        assert sample_runway.width == 150.0

    def test_default_values(self):
        """Test runway default values."""
        runway = Runway()

        assert runway.condition == RunwayCondition.DRY
        assert runway.is_active is True
        assert runway.is_closed is False
        assert runway.weight_bearing_capacity is None

    def test_get_end_primary(self, sample_runway):
        """Test getting primary end by designator."""
        end = sample_runway.get_end("04L")

        assert end is not None
        assert end.designator == "04L"

    def test_get_end_secondary(self, sample_runway):
        """Test getting secondary end by designator."""
        end = sample_runway.get_end("22R")

        assert end is not None
        assert end.designator == "22R"

    def test_get_end_not_found(self, sample_runway):
        """Test getting non-existent end."""
        end = sample_runway.get_end("09L")

        assert end is None

    def test_available_when_active_and_open(self, sample_runway):
        """Test runway is available when active and not closed."""
        assert sample_runway.available is True

    def test_not_available_when_inactive(self, sample_runway):
        """Test runway is not available when inactive."""
        sample_runway.is_active = False

        assert sample_runway.available is False

    def test_not_available_when_closed(self, sample_runway):
        """Test runway is not available when closed."""
        sample_runway.is_closed = True

        assert sample_runway.available is False

    def test_repr(self, sample_runway):
        """Test runway repr."""
        result = repr(sample_runway)

        assert "04L/22R" in result
        assert "12000" in result
        assert "150" in result


class TestGate:
    """Tests for Gate dataclass."""

    @pytest.fixture
    def sample_gate(self):
        """Create a sample gate."""
        return Gate(
            identifier="A1",
            terminal="Terminal 1",
            position=Position3D(40.6413, -73.7781, 13.0),
            heading=90.0,
        )

    def test_basic_creation(self, sample_gate):
        """Test basic gate creation."""
        assert sample_gate.identifier == "A1"
        assert sample_gate.terminal == "Terminal 1"
        assert sample_gate.heading == 90.0

    def test_default_values(self):
        """Test gate default values."""
        gate = Gate()

        assert gate.jet_bridge is True
        assert gate.ground_power is True
        assert gate.max_aircraft_size == "C"
        assert gate.is_occupied is False
        assert gate.occupied_by is None
        assert gate.is_available is True

    def test_can_accommodate_smaller_aircraft(self, sample_gate):
        """Test gate can accommodate smaller aircraft."""
        sample_gate.max_aircraft_size = "D"

        assert sample_gate.can_accommodate("A") is True
        assert sample_gate.can_accommodate("B") is True
        assert sample_gate.can_accommodate("C") is True
        assert sample_gate.can_accommodate("D") is True

    def test_cannot_accommodate_larger_aircraft(self, sample_gate):
        """Test gate cannot accommodate larger aircraft."""
        sample_gate.max_aircraft_size = "C"

        assert sample_gate.can_accommodate("D") is False
        assert sample_gate.can_accommodate("E") is False
        assert sample_gate.can_accommodate("F") is False

    def test_can_accommodate_same_size(self, sample_gate):
        """Test gate can accommodate same size aircraft."""
        sample_gate.max_aircraft_size = "C"

        assert sample_gate.can_accommodate("C") is True

    def test_can_accommodate_invalid_category(self, sample_gate):
        """Test gate rejects invalid aircraft category."""
        assert sample_gate.can_accommodate("X") is False
        assert sample_gate.can_accommodate("") is False

    def test_repr_available(self, sample_gate):
        """Test gate repr when available."""
        result = repr(sample_gate)

        assert "A1" in result
        assert "Terminal 1" in result
        assert "available" in result

    def test_repr_occupied(self, sample_gate):
        """Test gate repr when occupied."""
        sample_gate.is_occupied = True

        result = repr(sample_gate)

        assert "occupied" in result


class TestTaxiway:
    """Tests for Taxiway dataclass."""

    def test_basic_creation(self):
        """Test basic taxiway creation."""
        taxiway = Taxiway(
            identifier="A",
            width=75.0,
        )

        assert taxiway.identifier == "A"
        assert taxiway.width == 75.0

    def test_default_values(self):
        """Test taxiway default values."""
        taxiway = Taxiway()

        assert taxiway.centerline == []
        assert taxiway.width == 75.0
        assert taxiway.weight_limit is None
        assert taxiway.wingspan_limit is None
        assert taxiway.is_one_way is False
        assert taxiway.direction is None
        assert taxiway.connects_to_runway is None
        assert taxiway.connects_to_gates == []

    def test_one_way_taxiway(self):
        """Test one-way taxiway."""
        taxiway = Taxiway(
            identifier="K",
            is_one_way=True,
            direction=90.0,
        )

        assert taxiway.is_one_way is True
        assert taxiway.direction == 90.0

    def test_repr(self):
        """Test taxiway repr."""
        taxiway = Taxiway(identifier="A")

        result = repr(taxiway)

        assert "A" in result


class TestAirportFrequency:
    """Tests for AirportFrequency dataclass."""

    def test_basic_creation(self):
        """Test basic frequency creation."""
        freq = AirportFrequency(
            frequency="123.900",
            name="JFK Tower",
            frequency_type="TOWER",
        )

        assert freq.frequency == "123.900"
        assert freq.name == "JFK Tower"
        assert freq.frequency_type == "TOWER"
        assert freq.sector is None

    def test_split_frequency(self):
        """Test split frequency with sector."""
        freq = AirportFrequency(
            frequency="121.650",
            name="JFK Ground",
            frequency_type="GROUND",
            sector="NORTH",
        )

        assert freq.sector == "NORTH"

    def test_repr(self):
        """Test frequency repr."""
        freq = AirportFrequency(
            frequency="123.900",
            name="JFK Tower",
            frequency_type="TOWER",
        )

        result = repr(freq)

        assert "JFK Tower" in result
        assert "123.900" in result


class TestAirport:
    """Tests for Airport dataclass."""

    @pytest.fixture
    def sample_airport(self):
        """Create a sample airport with infrastructure."""
        runway = Runway(
            identifier="04L/22R",
            length=12000.0,
            width=150.0,
            primary_end=RunwayEnd(
                designator="04L",
                heading=44.0,
                threshold_position=Position3D(40.0, -74.0, 10),
                threshold_elevation=10.0,
            ),
            secondary_end=RunwayEnd(
                designator="22R",
                heading=224.0,
                threshold_position=Position3D(40.1, -73.9, 10),
                threshold_elevation=10.0,
            ),
        )

        gate_a1 = Gate(identifier="A1", terminal="T1", is_available=True)
        gate_a2 = Gate(identifier="A2", terminal="T1", is_available=True, is_occupied=True)
        gate_b1 = Gate(identifier="B1", terminal="T2", is_available=False)

        freq_tower = AirportFrequency(
            frequency="123.900", name="Test Tower", frequency_type="TOWER"
        )
        freq_ground = AirportFrequency(
            frequency="121.900", name="Test Ground", frequency_type="GROUND"
        )

        return Airport(
            icao="KXYZ",
            iata="XYZ",
            name="Test International Airport",
            position=Position3D(40.0, -74.0, 50.0),
            elevation=50.0,
            runways={"04L/22R": runway},
            gates={"A1": gate_a1, "A2": gate_a2, "B1": gate_b1},
            frequencies=[freq_tower, freq_ground],
        )

    def test_basic_creation(self, sample_airport):
        """Test basic airport creation."""
        assert sample_airport.icao == "KXYZ"
        assert sample_airport.iata == "XYZ"
        assert sample_airport.name == "Test International Airport"

    def test_default_values(self):
        """Test airport default values."""
        airport = Airport()

        assert airport.airport_class == AirportClass.CLASS_B
        assert airport.is_towered is True
        assert airport.operating_hours == "24HR"
        assert airport.runways == {}
        assert airport.gates == {}
        assert airport.taxiways == {}
        assert airport.frequencies == []

    def test_get_runway_by_full_identifier(self, sample_airport):
        """Test getting runway by full identifier."""
        runway = sample_airport.get_runway("04L/22R")

        assert runway is not None
        assert runway.identifier == "04L/22R"

    def test_get_runway_by_end_designator(self, sample_airport):
        """Test getting runway by end designator."""
        runway = sample_airport.get_runway("04L")

        assert runway is not None
        assert runway.identifier == "04L/22R"

    def test_get_runway_not_found(self, sample_airport):
        """Test getting non-existent runway."""
        runway = sample_airport.get_runway("09L")

        assert runway is None

    def test_get_runway_end(self, sample_airport):
        """Test getting runway end by designator."""
        end = sample_airport.get_runway_end("04L")

        assert end is not None
        assert end.designator == "04L"

    def test_get_runway_end_secondary(self, sample_airport):
        """Test getting secondary runway end."""
        end = sample_airport.get_runway_end("22R")

        assert end is not None
        assert end.designator == "22R"

    def test_get_runway_end_not_found(self, sample_airport):
        """Test getting non-existent runway end."""
        end = sample_airport.get_runway_end("09L")

        assert end is None

    def test_get_frequency(self, sample_airport):
        """Test getting frequency by type."""
        tower_freq = sample_airport.get_frequency("TOWER")

        assert tower_freq == "123.900"

    def test_get_frequency_not_found(self, sample_airport):
        """Test getting non-existent frequency type."""
        atis_freq = sample_airport.get_frequency("ATIS")

        assert atis_freq is None

    def test_active_runways(self, sample_airport):
        """Test getting active runways."""
        active = sample_airport.active_runways

        assert len(active) == 1
        assert active[0].identifier == "04L/22R"

    def test_active_runways_excludes_inactive(self, sample_airport):
        """Test active runways excludes inactive ones."""
        # Mark the only runway as inactive
        sample_airport.runways["04L/22R"].is_active = False

        active = sample_airport.active_runways

        assert len(active) == 0

    def test_available_gates(self, sample_airport):
        """Test getting available gates."""
        available = sample_airport.available_gates

        # Only A1 is available (not occupied)
        assert len(available) == 1
        assert available[0].identifier == "A1"

    def test_repr(self, sample_airport):
        """Test airport repr."""
        result = repr(sample_airport)

        assert "KXYZ" in result
        assert "XYZ" in result
        assert "runways=" in result
        assert "gates=" in result


class TestCreateKJFK:
    """Tests for the create_kjfk factory function."""

    @pytest.fixture
    def kjfk(self):
        """Create JFK airport."""
        return create_kjfk()

    def test_identifiers(self, kjfk):
        """Test JFK identifiers."""
        assert kjfk.icao == "KJFK"
        assert kjfk.iata == "JFK"
        assert kjfk.faa_id == "JFK"

    def test_name(self, kjfk):
        """Test JFK name."""
        assert "Kennedy" in kjfk.name

    def test_position(self, kjfk):
        """Test JFK position is in New York area."""
        assert 40.0 < kjfk.position.latitude < 41.0
        assert -74.5 < kjfk.position.longitude < -73.0

    def test_elevation(self, kjfk):
        """Test JFK elevation."""
        assert kjfk.elevation == 13.0

    def test_magnetic_variation(self, kjfk):
        """Test JFK magnetic variation is west."""
        assert kjfk.magnetic_variation < 0  # West is negative

    def test_airport_class(self, kjfk):
        """Test JFK is Class B."""
        assert kjfk.airport_class == AirportClass.CLASS_B

    def test_is_towered(self, kjfk):
        """Test JFK is towered."""
        assert kjfk.is_towered is True

    def test_has_four_runways(self, kjfk):
        """Test JFK has 4 runways."""
        assert len(kjfk.runways) == 4

    def test_runway_04l_22r_exists(self, kjfk):
        """Test runway 04L/22R exists."""
        runway = kjfk.get_runway("04L/22R")

        assert runway is not None
        assert runway.length > 12000  # Longest runway

    def test_runway_13r_31l_exists(self, kjfk):
        """Test runway 13R/31L exists."""
        runway = kjfk.get_runway("13R/31L")

        assert runway is not None
        assert runway.length > 14000  # Very long runway

    def test_runways_have_ils(self, kjfk):
        """Test runways have ILS data."""
        end_04l = kjfk.get_runway_end("04L")

        assert end_04l is not None
        assert end_04l.ils is not None
        assert end_04l.ils.frequency == "110.90"
        assert end_04l.ils.identifier == "IJFK"

    def test_has_frequencies(self, kjfk):
        """Test JFK has frequencies."""
        assert len(kjfk.frequencies) >= 5

    def test_has_tower_frequency(self, kjfk):
        """Test JFK has tower frequency."""
        tower_freq = kjfk.get_frequency("TOWER")

        assert tower_freq is not None

    def test_has_ground_frequency(self, kjfk):
        """Test JFK has ground frequency."""
        ground_freq = kjfk.get_frequency("GROUND")

        assert ground_freq is not None

    def test_has_atis_frequency(self, kjfk):
        """Test JFK has ATIS frequency."""
        atis_freq = kjfk.get_frequency("ATIS")

        assert atis_freq is not None

    def test_has_clearance_delivery_frequency(self, kjfk):
        """Test JFK has clearance delivery frequency."""
        cd_freq = kjfk.get_frequency("CLEARANCE")

        assert cd_freq is not None

    def test_runway_surface_type(self, kjfk):
        """Test runway surface types."""
        runway = kjfk.get_runway("04L/22R")

        assert runway.surface == RunwaySurface.ASPHALT_CONCRETE

    def test_time_zone(self, kjfk):
        """Test JFK time zone."""
        assert kjfk.time_zone == "America/New_York"
