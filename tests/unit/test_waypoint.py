"""
Tests for navigation waypoints, fixes, and navaids.

Tests the core navigation entities used for flight planning
and aircraft guidance.
"""

import pytest
from atcsim.entities.aircraft import Position3D
from atcsim.navigation.waypoint import (
    NavaidType,
    NavaidClass,
    FixType,
    AirwayType,
    Navaid,
    Fix,
    AirwaySegment,
    Airway,
    Intersection,
    NYC_FIXES,
    NYC_NAVAIDS,
    create_nyc_fixes,
    create_nyc_navaids,
)


class TestNavaidType:
    """Tests for NavaidType enumeration."""

    def test_vor_types(self):
        """Test VOR-related navaid types exist."""
        assert NavaidType.VOR is not None
        assert NavaidType.VORTAC is not None
        assert NavaidType.VOR_DME is not None

    def test_ndb_types(self):
        """Test NDB-related navaid types exist."""
        assert NavaidType.NDB is not None
        assert NavaidType.NDB_DME is not None

    def test_ils_types(self):
        """Test ILS-related navaid types exist."""
        assert NavaidType.ILS is not None
        assert NavaidType.LOC is not None
        assert NavaidType.GS is not None
        assert NavaidType.OM is not None
        assert NavaidType.MM is not None
        assert NavaidType.IM is not None

    def test_other_types(self):
        """Test other navaid types exist."""
        assert NavaidType.TACAN is not None
        assert NavaidType.DME is not None


class TestNavaidClass:
    """Tests for NavaidClass enumeration."""

    def test_class_values(self):
        """Test navaid class values match FAA standards."""
        assert NavaidClass.TERMINAL.value == "T"  # 25 nm
        assert NavaidClass.LOW.value == "L"  # 40 nm
        assert NavaidClass.HIGH.value == "H"  # 130 nm


class TestFixType:
    """Tests for FixType enumeration."""

    def test_fix_types_exist(self):
        """Test all fix types are defined."""
        assert FixType.RNAV is not None
        assert FixType.NRS is not None
        assert FixType.CNF is not None
        assert FixType.REP_PT is not None
        assert FixType.COORD is not None
        assert FixType.MIL is not None
        assert FixType.ARTCC_BDRY is not None


class TestAirwayType:
    """Tests for AirwayType enumeration."""

    def test_airway_type_values(self):
        """Test airway type values are correct."""
        assert AirwayType.JET.value == "J"
        assert AirwayType.VICTOR.value == "V"
        assert AirwayType.TANGO.value == "T"
        assert AirwayType.QUEBEC.value == "Q"


class TestNavaid:
    """Tests for Navaid class."""

    @pytest.fixture
    def jfk_vor(self):
        """Create JFK VOR for testing."""
        return Navaid(
            identifier="JFK",
            name="Kennedy",
            navaid_type=NavaidType.VOR_DME,
            position=Position3D(40.6397, -73.7789, 0),
            frequency=115.9,
            navaid_class=NavaidClass.HIGH,
            range_nm=130.0,
            artcc="ZNY",
            state="NY",
        )

    def test_navaid_creation(self, jfk_vor):
        """Test navaid basic creation."""
        assert jfk_vor.identifier == "JFK"
        assert jfk_vor.name == "Kennedy"
        assert jfk_vor.navaid_type == NavaidType.VOR_DME
        assert jfk_vor.frequency == 115.9
        assert jfk_vor.operational is True

    def test_navaid_default_values(self):
        """Test navaid default values."""
        navaid = Navaid()
        assert navaid.identifier == ""
        assert navaid.navaid_type == NavaidType.VOR
        assert navaid.navaid_class == NavaidClass.HIGH
        assert navaid.range_nm == 130.0
        assert navaid.operational is True
        assert navaid.magnetic_variation == 0.0

    def test_format_frequency_vor(self, jfk_vor):
        """Test VOR frequency formatting."""
        assert jfk_vor.format_frequency() == "115.90"

    def test_format_frequency_ndb(self):
        """Test NDB frequency formatting."""
        ndb = Navaid(
            identifier="ABC",
            navaid_type=NavaidType.NDB,
            frequency=350.0,
        )
        assert ndb.format_frequency() == "350 kHz"

    def test_format_frequency_none(self):
        """Test frequency formatting when no frequency."""
        navaid = Navaid(identifier="DME")
        assert navaid.format_frequency() == ""

    def test_is_in_range_within(self, jfk_vor):
        """Test position within navaid range."""
        # Position ~50nm from JFK
        pos = Position3D(41.0, -73.5, 10000)
        assert jfk_vor.is_in_range(pos) is True

    def test_is_in_range_outside(self, jfk_vor):
        """Test position outside navaid range."""
        # Position ~200nm from JFK
        pos = Position3D(43.0, -70.0, 10000)
        assert jfk_vor.is_in_range(pos) is False

    def test_bearing_from(self, jfk_vor):
        """Test bearing calculation from navaid."""
        # Position northeast of JFK
        pos = Position3D(41.0, -73.0, 10000)
        bearing = jfk_vor.bearing_from(pos)
        # Should be in northeast quadrant (0-90 degrees)
        assert 0 <= bearing <= 90

    def test_navaid_repr(self, jfk_vor):
        """Test navaid string representation."""
        repr_str = repr(jfk_vor)
        assert "JFK" in repr_str
        assert "VOR_DME" in repr_str
        assert "115.90" in repr_str


class TestFix:
    """Tests for Fix class."""

    @pytest.fixture
    def merit_fix(self):
        """Create MERIT fix for testing."""
        return Fix(
            identifier="MERIT",
            position=Position3D(40.5894, -73.3064, 0),
            fix_type=FixType.RNAV,
            artcc="ZNY",
            is_compulsory_reporting=True,
        )

    def test_fix_creation(self, merit_fix):
        """Test fix basic creation."""
        assert merit_fix.identifier == "MERIT"
        assert merit_fix.fix_type == FixType.RNAV
        assert merit_fix.is_compulsory_reporting is True

    def test_fix_default_values(self):
        """Test fix default values."""
        fix = Fix()
        assert fix.identifier == ""
        assert fix.fix_type == FixType.RNAV
        assert fix.is_compulsory_reporting is False
        assert fix.on_airways == []

    def test_distance_to(self, merit_fix):
        """Test distance calculation between fixes."""
        other = Fix(
            identifier="CCC",
            position=Position3D(41.0611, -72.7922, 0),
        )
        distance = merit_fix.distance_to(other)
        # Should be approximately 35-40 nm
        assert 30 <= distance <= 50

    def test_bearing_to(self, merit_fix):
        """Test bearing calculation between fixes."""
        other = Fix(
            identifier="CCC",
            position=Position3D(41.0611, -72.7922, 0),
        )
        bearing = merit_fix.bearing_to(other)
        # CCC is northeast of MERIT
        assert 0 <= bearing <= 90

    def test_fix_repr(self, merit_fix):
        """Test fix string representation."""
        assert repr(merit_fix) == "Fix(MERIT)"

    def test_fix_hash(self, merit_fix):
        """Test fix is hashable."""
        fix_set = {merit_fix}
        assert merit_fix in fix_set

    def test_fix_equality(self, merit_fix):
        """Test fix equality based on identifier."""
        other = Fix(identifier="MERIT")
        assert merit_fix == other

    def test_fix_inequality(self, merit_fix):
        """Test fix inequality."""
        other = Fix(identifier="COATE")
        assert merit_fix != other

    def test_fix_inequality_wrong_type(self, merit_fix):
        """Test fix inequality with wrong type."""
        assert merit_fix != "MERIT"


class TestAirwaySegment:
    """Tests for AirwaySegment class."""

    @pytest.fixture
    def segment(self):
        """Create a test segment."""
        return AirwaySegment(
            from_fix="COATE",
            to_fix="LENDY",
            minimum_enroute_altitude=19000,
            minimum_obstruction_clearance=18000,
            maximum_authorized_altitude=45000,
            distance_nm=25.0,
            course_magnetic=135.0,
            course_true=140.0,
        )

    def test_segment_creation(self, segment):
        """Test segment basic creation."""
        assert segment.from_fix == "COATE"
        assert segment.to_fix == "LENDY"
        assert segment.minimum_enroute_altitude == 19000
        assert segment.distance_nm == 25.0

    def test_segment_default_values(self):
        """Test segment default values."""
        seg = AirwaySegment(from_fix="A", to_fix="B")
        assert seg.minimum_enroute_altitude == 0
        assert seg.minimum_obstruction_clearance is None
        assert seg.maximum_authorized_altitude is None
        assert seg.direction is None

    def test_segment_direction_restriction(self):
        """Test one-way segment."""
        seg = AirwaySegment(
            from_fix="A",
            to_fix="B",
            direction="E",
        )
        assert seg.direction == "E"

    def test_segment_repr(self, segment):
        """Test segment string representation."""
        repr_str = repr(segment)
        assert "COATE" in repr_str
        assert "LENDY" in repr_str
        assert "25.0nm" in repr_str


class TestAirway:
    """Tests for Airway class."""

    @pytest.fixture
    def j80_airway(self):
        """Create J80 jet route for testing."""
        return Airway(
            identifier="J80",
            airway_type=AirwayType.JET,
            base_altitude=18000,
            top_altitude=45000,
            fixes=["COATE", "LENDY", "JFK", "MERIT", "CCC"],
            segments=[
                AirwaySegment(
                    from_fix="COATE",
                    to_fix="LENDY",
                    distance_nm=25.0,
                ),
                AirwaySegment(
                    from_fix="LENDY",
                    to_fix="JFK",
                    distance_nm=18.0,
                ),
                AirwaySegment(
                    from_fix="JFK",
                    to_fix="MERIT",
                    distance_nm=22.0,
                ),
                AirwaySegment(
                    from_fix="MERIT",
                    to_fix="CCC",
                    distance_nm=35.0,
                ),
            ],
        )

    def test_airway_creation(self, j80_airway):
        """Test airway basic creation."""
        assert j80_airway.identifier == "J80"
        assert j80_airway.airway_type == AirwayType.JET
        assert j80_airway.base_altitude == 18000
        assert len(j80_airway.fixes) == 5

    def test_airway_default_values(self):
        """Test airway default values."""
        airway = Airway()
        assert airway.identifier == ""
        assert airway.airway_type == AirwayType.JET
        assert airway.base_altitude == 0
        assert airway.top_altitude == 60000
        assert airway.segments == []
        assert airway.fixes == []

    def test_total_distance(self, j80_airway):
        """Test total airway distance calculation."""
        assert j80_airway.total_distance == 100.0  # 25 + 18 + 22 + 35

    def test_get_fixes_between_forward(self, j80_airway):
        """Test getting fixes in forward direction."""
        fixes = j80_airway.get_fixes_between("LENDY", "MERIT")
        assert fixes == ["LENDY", "JFK", "MERIT"]

    def test_get_fixes_between_reverse(self, j80_airway):
        """Test getting fixes in reverse direction."""
        fixes = j80_airway.get_fixes_between("MERIT", "LENDY")
        assert fixes == ["MERIT", "JFK", "LENDY"]

    def test_get_fixes_between_invalid(self, j80_airway):
        """Test getting fixes with invalid fix."""
        fixes = j80_airway.get_fixes_between("LENDY", "INVALID")
        assert fixes == []

    def test_contains_fix_true(self, j80_airway):
        """Test fix containment - found."""
        assert j80_airway.contains_fix("MERIT") is True

    def test_contains_fix_false(self, j80_airway):
        """Test fix containment - not found."""
        assert j80_airway.contains_fix("WAVEY") is False

    def test_airway_repr(self, j80_airway):
        """Test airway string representation."""
        repr_str = repr(j80_airway)
        assert "J80" in repr_str
        assert "5 fixes" in repr_str
        assert "100nm" in repr_str


class TestIntersection:
    """Tests for Intersection class."""

    def test_intersection_creation(self):
        """Test intersection basic creation."""
        fix = Fix(identifier="MERIT", position=Position3D(40.5894, -73.3064, 0))
        intersection = Intersection(
            fix=fix,
            airways=["J80", "V16"],
            defined_by=[("JFK", 95.0), ("LGA", 180.0)],
        )
        assert intersection.fix == fix
        assert "J80" in intersection.airways
        assert len(intersection.defined_by) == 2

    def test_intersection_repr(self):
        """Test intersection string representation."""
        fix = Fix(identifier="MERIT")
        intersection = Intersection(
            fix=fix,
            airways=["J80", "V16"],
        )
        repr_str = repr(intersection)
        assert "MERIT" in repr_str
        assert "J80" in repr_str


class TestNYCData:
    """Tests for NYC area navigation data."""

    def test_nyc_fixes_populated(self):
        """Test NYC fixes dictionary is populated."""
        assert len(NYC_FIXES) > 0
        # Check some known fixes
        assert "MERIT" in NYC_FIXES
        assert "COATE" in NYC_FIXES
        assert "LENDY" in NYC_FIXES

    def test_nyc_fixes_valid_coordinates(self):
        """Test NYC fixes have valid coordinates."""
        for fix_id, (lat, lon) in NYC_FIXES.items():
            assert -90 <= lat <= 90, f"Invalid latitude for {fix_id}"
            assert -180 <= lon <= 180, f"Invalid longitude for {fix_id}"
            # NYC area should be roughly 39-42N, 72-75W
            assert 39 <= lat <= 43, f"Latitude out of NYC range for {fix_id}"
            assert -76 <= lon <= -72, f"Longitude out of NYC range for {fix_id}"

    def test_create_nyc_fixes(self):
        """Test create_nyc_fixes factory function."""
        fixes = create_nyc_fixes()
        assert isinstance(fixes, dict)
        assert len(fixes) == len(NYC_FIXES)

        # Check a specific fix
        merit = fixes.get("MERIT")
        assert merit is not None
        assert merit.identifier == "MERIT"
        assert merit.fix_type == FixType.RNAV
        assert merit.artcc == "ZNY"

    def test_nyc_navaids_populated(self):
        """Test NYC navaids dictionary is populated."""
        assert len(NYC_NAVAIDS) > 0
        # Check some known navaids
        assert "JFK" in NYC_NAVAIDS
        assert "LGA" in NYC_NAVAIDS
        assert "EWR" in NYC_NAVAIDS

    def test_nyc_navaids_valid_data(self):
        """Test NYC navaids have valid data."""
        for nav_id, (lat, lon, freq, nav_type) in NYC_NAVAIDS.items():
            assert -90 <= lat <= 90, f"Invalid latitude for {nav_id}"
            assert -180 <= lon <= 180, f"Invalid longitude for {nav_id}"
            # VOR frequencies should be 108.0-117.95 MHz
            assert 108.0 <= freq <= 118.0, f"Invalid VOR frequency for {nav_id}"
            assert isinstance(nav_type, NavaidType)

    def test_create_nyc_navaids(self):
        """Test create_nyc_navaids factory function."""
        navaids = create_nyc_navaids()
        assert isinstance(navaids, dict)
        assert len(navaids) == len(NYC_NAVAIDS)

        # Check a specific navaid
        jfk = navaids.get("JFK")
        assert jfk is not None
        assert jfk.identifier == "JFK"
        assert jfk.navaid_type == NavaidType.VOR_DME
        assert jfk.frequency == 115.9
        assert jfk.artcc == "ZNY"

    def test_navaid_class_assignment(self):
        """Test navaids get correct class based on type."""
        navaids = create_nyc_navaids()
        for navaid in navaids.values():
            if navaid.navaid_type in (NavaidType.VOR, NavaidType.VORTAC, NavaidType.VOR_DME):
                assert navaid.navaid_class == NavaidClass.HIGH
