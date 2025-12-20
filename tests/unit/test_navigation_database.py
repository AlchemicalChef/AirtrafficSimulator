"""
Tests for navigation database management.

Tests the central repository for navigation data including
fixes, navaids, airways, and procedures.
"""

import pytest
from atcsim.entities.aircraft import Position3D
from atcsim.navigation.waypoint import (
    Fix,
    Navaid,
    Airway,
    AirwaySegment,
    AirwayType,
    NavaidType,
    FixType,
)
from atcsim.navigation.procedures import SID, STAR, Approach, ApproachType
from atcsim.navigation.database import (
    NavDatabaseStats,
    RouteSegment,
    NavigationDatabase,
)


class TestNavDatabaseStats:
    """Tests for NavDatabaseStats class."""

    def test_stats_default_values(self):
        """Test stats default values are zero."""
        stats = NavDatabaseStats()
        assert stats.fix_count == 0
        assert stats.navaid_count == 0
        assert stats.airway_count == 0
        assert stats.sid_count == 0
        assert stats.star_count == 0
        assert stats.approach_count == 0

    def test_stats_with_values(self):
        """Test stats with specific values."""
        stats = NavDatabaseStats(
            fix_count=100,
            navaid_count=50,
            airway_count=25,
            sid_count=10,
            star_count=15,
            approach_count=20,
        )
        assert stats.fix_count == 100
        assert stats.navaid_count == 50


class TestRouteSegment:
    """Tests for RouteSegment class."""

    def test_segment_creation(self):
        """Test route segment creation."""
        seg = RouteSegment(
            from_point="JFK",
            to_point="MERIT",
            via="J80",
            distance_nm=22.0,
            course_magnetic=95.0,
        )
        assert seg.from_point == "JFK"
        assert seg.to_point == "MERIT"
        assert seg.via == "J80"
        assert seg.distance_nm == 22.0
        assert seg.course_magnetic == 95.0

    def test_segment_default_values(self):
        """Test route segment default values."""
        seg = RouteSegment(from_point="A", to_point="B")
        assert seg.via is None
        assert seg.distance_nm == 0.0
        assert seg.course_magnetic == 0.0


class TestNavigationDatabaseInit:
    """Tests for NavigationDatabase initialization."""

    def test_empty_database(self):
        """Test empty database initialization."""
        navdb = NavigationDatabase()
        stats = navdb.stats
        assert stats.fix_count == 0
        assert stats.navaid_count == 0
        assert stats.airway_count == 0

    def test_database_repr_empty(self):
        """Test database string representation when empty."""
        navdb = NavigationDatabase()
        repr_str = repr(navdb)
        assert "NavigationDatabase" in repr_str
        assert "fixes=0" in repr_str


class TestNavigationDatabaseAddMethods:
    """Tests for NavigationDatabase add methods."""

    @pytest.fixture
    def navdb(self):
        """Create empty navigation database."""
        return NavigationDatabase()

    def test_add_fix(self, navdb):
        """Test adding a fix."""
        fix = Fix(
            identifier="MERIT",
            position=Position3D(40.5894, -73.3064, 0),
        )
        navdb.add_fix(fix)
        assert navdb.stats.fix_count == 1

    def test_add_navaid(self, navdb):
        """Test adding a navaid."""
        navaid = Navaid(
            identifier="JFK",
            navaid_type=NavaidType.VOR_DME,
            position=Position3D(40.6397, -73.7789, 0),
            frequency=115.9,
        )
        navdb.add_navaid(navaid)
        assert navdb.stats.navaid_count == 1

    def test_add_airway(self, navdb):
        """Test adding an airway."""
        airway = Airway(
            identifier="J80",
            airway_type=AirwayType.JET,
            fixes=["COATE", "JFK"],
        )
        navdb.add_airway(airway)
        assert navdb.stats.airway_count == 1

    def test_add_airway_updates_fix_references(self, navdb):
        """Test adding airway updates fix on_airways references."""
        fix = Fix(identifier="MERIT", position=Position3D(40.5894, -73.3064, 0))
        navdb.add_fix(fix)

        airway = Airway(identifier="J80", fixes=["MERIT"])
        navdb.add_airway(airway)

        # Check fix was updated with airway reference
        merit = navdb.get_fix("MERIT")
        assert "J80" in merit.on_airways

    def test_add_sid(self, navdb):
        """Test adding a SID."""
        sid = SID(
            identifier="KENNDY2",
            airport_icao="KJFK",
        )
        navdb.add_sid(sid)
        assert navdb.stats.sid_count == 1

    def test_add_multiple_sids_same_airport(self, navdb):
        """Test adding multiple SIDs for same airport."""
        navdb.add_sid(SID(identifier="KENNDY2", airport_icao="KJFK"))
        navdb.add_sid(SID(identifier="DEEZZ4", airport_icao="KJFK"))
        assert navdb.stats.sid_count == 2

    def test_add_star(self, navdb):
        """Test adding a STAR."""
        star = STAR(
            identifier="LENDY6",
            airport_icao="KJFK",
        )
        navdb.add_star(star)
        assert navdb.stats.star_count == 1

    def test_add_approach(self, navdb):
        """Test adding an approach."""
        approach = Approach(
            identifier="I22L",
            airport_icao="KJFK",
            runway="22L",
        )
        navdb.add_approach(approach)
        assert navdb.stats.approach_count == 1


class TestNavigationDatabaseLookup:
    """Tests for NavigationDatabase lookup methods."""

    @pytest.fixture
    def populated_navdb(self):
        """Create navigation database with sample data."""
        navdb = NavigationDatabase()

        # Add fixes
        navdb.add_fix(Fix(identifier="MERIT", position=Position3D(40.5894, -73.3064, 0)))
        navdb.add_fix(Fix(identifier="COATE", position=Position3D(41.2833, -74.3667, 0)))

        # Add navaids
        navdb.add_navaid(Navaid(
            identifier="JFK",
            navaid_type=NavaidType.VOR_DME,
            position=Position3D(40.6397, -73.7789, 0),
            frequency=115.9,
        ))

        # Add airways
        navdb.add_airway(Airway(
            identifier="J80",
            fixes=["COATE", "JFK", "MERIT"],
            segments=[
                AirwaySegment(from_fix="COATE", to_fix="JFK", distance_nm=25.0),
                AirwaySegment(from_fix="JFK", to_fix="MERIT", distance_nm=22.0),
            ],
        ))

        # Add procedures
        navdb.add_sid(SID(identifier="KENNDY2", airport_icao="KJFK"))
        navdb.add_star(STAR(identifier="LENDY6", airport_icao="KJFK"))
        navdb.add_approach(Approach(
            identifier="I22L",
            airport_icao="KJFK",
            runway="22L",
        ))

        return navdb

    def test_get_fix_found(self, populated_navdb):
        """Test getting a fix that exists."""
        fix = populated_navdb.get_fix("MERIT")
        assert fix is not None
        assert fix.identifier == "MERIT"

    def test_get_fix_case_insensitive(self, populated_navdb):
        """Test fix lookup is case insensitive."""
        fix = populated_navdb.get_fix("merit")
        assert fix is not None
        assert fix.identifier == "MERIT"

    def test_get_fix_not_found(self, populated_navdb):
        """Test getting a fix that doesn't exist."""
        fix = populated_navdb.get_fix("INVALID")
        assert fix is None

    def test_get_navaid_found(self, populated_navdb):
        """Test getting a navaid that exists."""
        navaid = populated_navdb.get_navaid("JFK")
        assert navaid is not None
        assert navaid.identifier == "JFK"

    def test_get_navaid_not_found(self, populated_navdb):
        """Test getting a navaid that doesn't exist."""
        navaid = populated_navdb.get_navaid("INVALID")
        assert navaid is None

    def test_get_airway_found(self, populated_navdb):
        """Test getting an airway that exists."""
        airway = populated_navdb.get_airway("J80")
        assert airway is not None
        assert airway.identifier == "J80"

    def test_get_airway_not_found(self, populated_navdb):
        """Test getting an airway that doesn't exist."""
        airway = populated_navdb.get_airway("INVALID")
        assert airway is None

    def test_get_point_fix(self, populated_navdb):
        """Test getting position from fix."""
        pos = populated_navdb.get_point("MERIT")
        assert pos is not None
        assert pos.latitude == pytest.approx(40.5894, rel=0.01)

    def test_get_point_navaid(self, populated_navdb):
        """Test getting position from navaid."""
        pos = populated_navdb.get_point("JFK")
        assert pos is not None
        assert pos.latitude == pytest.approx(40.6397, rel=0.01)

    def test_get_point_not_found(self, populated_navdb):
        """Test getting position that doesn't exist."""
        pos = populated_navdb.get_point("INVALID")
        assert pos is None

    def test_get_sid_found(self, populated_navdb):
        """Test getting a SID."""
        sid = populated_navdb.get_sid("KJFK", "KENNDY2")
        assert sid is not None
        assert sid.identifier == "KENNDY2"

    def test_get_sid_not_found(self, populated_navdb):
        """Test getting SID that doesn't exist."""
        sid = populated_navdb.get_sid("KJFK", "INVALID")
        assert sid is None

    def test_get_sid_wrong_airport(self, populated_navdb):
        """Test getting SID for wrong airport."""
        sid = populated_navdb.get_sid("KLGA", "KENNDY2")
        assert sid is None

    def test_get_star_found(self, populated_navdb):
        """Test getting a STAR."""
        star = populated_navdb.get_star("KJFK", "LENDY6")
        assert star is not None
        assert star.identifier == "LENDY6"

    def test_get_star_not_found(self, populated_navdb):
        """Test getting STAR that doesn't exist."""
        star = populated_navdb.get_star("KJFK", "INVALID")
        assert star is None

    def test_get_approach_found(self, populated_navdb):
        """Test getting an approach."""
        approach = populated_navdb.get_approach("KJFK", "I22L")
        assert approach is not None
        assert approach.identifier == "I22L"

    def test_get_approach_not_found(self, populated_navdb):
        """Test getting approach that doesn't exist."""
        approach = populated_navdb.get_approach("KJFK", "INVALID")
        assert approach is None


class TestNavigationDatabaseSearch:
    """Tests for NavigationDatabase search methods."""

    @pytest.fixture
    def populated_navdb(self):
        """Create navigation database with sample data."""
        navdb = NavigationDatabase()

        # Add multiple fixes at different distances from JFK
        navdb.add_fix(Fix(identifier="MERIT", position=Position3D(40.5894, -73.3064, 0)))
        navdb.add_fix(Fix(identifier="COATE", position=Position3D(41.2833, -74.3667, 0)))
        navdb.add_fix(Fix(identifier="LENDY", position=Position3D(41.0167, -73.8000, 0)))

        # Add navaids
        navdb.add_navaid(Navaid(
            identifier="JFK",
            navaid_type=NavaidType.VOR_DME,
            position=Position3D(40.6397, -73.7789, 0),
        ))
        navdb.add_navaid(Navaid(
            identifier="LGA",
            navaid_type=NavaidType.VOR_DME,
            position=Position3D(40.7833, -73.8833, 0),
        ))

        # Add airway through MERIT
        navdb.add_fix(Fix(identifier="MERIT", position=Position3D(40.5894, -73.3064, 0)))
        airway = Airway(identifier="J80", fixes=["MERIT"])
        navdb.add_airway(airway)

        # Add procedures for multiple airports
        navdb.add_sid(SID(identifier="KENNDY2", airport_icao="KJFK"))
        navdb.add_sid(SID(identifier="DEEZZ4", airport_icao="KJFK"))
        navdb.add_sid(SID(identifier="TNNIS4", airport_icao="KLGA"))

        navdb.add_star(STAR(identifier="LENDY6", airport_icao="KJFK"))
        navdb.add_star(STAR(identifier="CAMRN4", airport_icao="KJFK"))

        navdb.add_approach(Approach(identifier="I22L", airport_icao="KJFK", runway="22L"))
        navdb.add_approach(Approach(identifier="I13L", airport_icao="KJFK", runway="13L"))
        navdb.add_approach(Approach(identifier="I22R", airport_icao="KJFK", runway="22R"))

        return navdb

    def test_get_sids_for_airport(self, populated_navdb):
        """Test getting all SIDs for an airport."""
        sids = populated_navdb.get_sids_for_airport("KJFK")
        assert len(sids) == 2
        ids = [s.identifier for s in sids]
        assert "KENNDY2" in ids
        assert "DEEZZ4" in ids

    def test_get_sids_for_airport_empty(self, populated_navdb):
        """Test getting SIDs for airport with none."""
        sids = populated_navdb.get_sids_for_airport("KEWR")
        assert sids == []

    def test_get_stars_for_airport(self, populated_navdb):
        """Test getting all STARs for an airport."""
        stars = populated_navdb.get_stars_for_airport("KJFK")
        assert len(stars) == 2
        ids = [s.identifier for s in stars]
        assert "LENDY6" in ids
        assert "CAMRN4" in ids

    def test_get_approaches_for_airport(self, populated_navdb):
        """Test getting all approaches for an airport."""
        approaches = populated_navdb.get_approaches_for_airport("KJFK")
        assert len(approaches) == 3

    def test_get_approaches_for_runway(self, populated_navdb):
        """Test getting approaches for specific runway."""
        approaches = populated_navdb.get_approaches_for_runway("KJFK", "22L")
        assert len(approaches) == 1
        assert approaches[0].identifier == "I22L"

    def test_get_approaches_for_runway_none(self, populated_navdb):
        """Test getting approaches for runway with none."""
        approaches = populated_navdb.get_approaches_for_runway("KJFK", "04R")
        assert approaches == []

    def test_find_fixes_near(self, populated_navdb):
        """Test finding fixes near a position."""
        # Position at JFK
        pos = Position3D(40.6397, -73.7789, 0)
        results = populated_navdb.find_fixes_near(pos, 50.0)

        # Should find some fixes
        assert len(results) > 0

        # Results should be sorted by distance
        distances = [r[1] for r in results]
        assert distances == sorted(distances)

    def test_find_fixes_near_none(self, populated_navdb):
        """Test finding fixes with none in range."""
        # Position far from NYC
        pos = Position3D(30.0, -80.0, 0)
        results = populated_navdb.find_fixes_near(pos, 10.0)
        assert results == []

    def test_find_navaids_near(self, populated_navdb):
        """Test finding navaids near a position."""
        # Position at JFK
        pos = Position3D(40.6397, -73.7789, 0)
        results = populated_navdb.find_navaids_near(pos, 50.0)

        # Should find JFK and LGA
        assert len(results) >= 2

        # Results should be sorted by distance
        distances = [r[1] for r in results]
        assert distances == sorted(distances)

    def test_find_airways_through_fix(self, populated_navdb):
        """Test finding airways through a fix."""
        airways = populated_navdb.find_airways_through_fix("MERIT")
        assert len(airways) >= 1
        assert any(a.identifier == "J80" for a in airways)

    def test_find_airways_through_fix_none(self, populated_navdb):
        """Test finding airways through fix not on any airway."""
        airways = populated_navdb.find_airways_through_fix("COATE")
        # COATE wasn't added to any airway in this fixture
        assert len(airways) == 0

    def test_search_fixes_prefix(self, populated_navdb):
        """Test searching fixes by prefix."""
        matches = populated_navdb.search_fixes("MER")
        assert len(matches) >= 1
        assert any(f.identifier == "MERIT" for f in matches)

    def test_search_fixes_limit(self, populated_navdb):
        """Test search fixes respects limit."""
        matches = populated_navdb.search_fixes("", limit=2)
        assert len(matches) <= 2


class TestNavigationDatabaseRouting:
    """Tests for NavigationDatabase routing methods."""

    @pytest.fixture
    def routing_navdb(self):
        """Create navigation database with routing data."""
        navdb = NavigationDatabase()

        # Add fixes
        navdb.add_fix(Fix(identifier="COATE", position=Position3D(41.2833, -74.3667, 0)))
        navdb.add_fix(Fix(identifier="LENDY", position=Position3D(41.0167, -73.8000, 0)))
        navdb.add_fix(Fix(identifier="MERIT", position=Position3D(40.5894, -73.3064, 0)))
        navdb.add_fix(Fix(identifier="CCC", position=Position3D(41.0611, -72.7922, 0)))

        # Add navaid
        navdb.add_navaid(Navaid(
            identifier="JFK",
            position=Position3D(40.6397, -73.7789, 0),
        ))

        # Add airway
        navdb.add_airway(Airway(
            identifier="J80",
            fixes=["COATE", "LENDY", "JFK", "MERIT", "CCC"],
            segments=[
                AirwaySegment(from_fix="COATE", to_fix="LENDY", distance_nm=25.0),
                AirwaySegment(from_fix="LENDY", to_fix="JFK", distance_nm=18.0),
                AirwaySegment(from_fix="JFK", to_fix="MERIT", distance_nm=22.0),
                AirwaySegment(from_fix="MERIT", to_fix="CCC", distance_nm=35.0),
            ],
        ))

        return navdb

    def test_find_route_direct(self, routing_navdb):
        """Test finding direct route between two points."""
        seg = routing_navdb.find_route_direct("JFK", "MERIT")
        assert seg is not None
        assert seg.from_point == "JFK"
        assert seg.to_point == "MERIT"
        assert seg.distance_nm > 0
        assert seg.via is None

    def test_find_route_direct_invalid_from(self, routing_navdb):
        """Test direct route with invalid from point."""
        seg = routing_navdb.find_route_direct("INVALID", "MERIT")
        assert seg is None

    def test_find_route_direct_invalid_to(self, routing_navdb):
        """Test direct route with invalid to point."""
        seg = routing_navdb.find_route_direct("JFK", "INVALID")
        assert seg is None

    def test_find_route_via_airway(self, routing_navdb):
        """Test finding route via airway."""
        segments = routing_navdb.find_route_via_airway("LENDY", "MERIT", "J80")
        assert len(segments) == 2  # LENDY->JFK, JFK->MERIT
        assert all(s.via == "J80" for s in segments)

    def test_find_route_via_airway_invalid_airway(self, routing_navdb):
        """Test airway route with invalid airway."""
        segments = routing_navdb.find_route_via_airway("LENDY", "MERIT", "INVALID")
        assert segments == []

    def test_find_route_via_airway_fix_not_on_airway(self, routing_navdb):
        """Test airway route with fix not on airway."""
        # Add a fix not on J80
        routing_navdb.add_fix(Fix(identifier="OTHER", position=Position3D(40.0, -74.0, 0)))
        segments = routing_navdb.find_route_via_airway("OTHER", "MERIT", "J80")
        assert segments == []

    def test_expand_route_string_direct(self, routing_navdb):
        """Test expanding route string with direct segment."""
        segments = routing_navdb.expand_route_string("JFK DCT MERIT")
        assert len(segments) == 1
        assert segments[0].from_point == "JFK"
        assert segments[0].to_point == "MERIT"

    def test_expand_route_string_airway(self, routing_navdb):
        """Test expanding route string via airway."""
        segments = routing_navdb.expand_route_string("LENDY J80 MERIT")
        assert len(segments) == 2
        assert segments[0].from_point == "LENDY"
        assert segments[1].to_point == "MERIT"

    def test_expand_route_string_implicit_direct(self, routing_navdb):
        """Test expanding route string with implicit direct."""
        segments = routing_navdb.expand_route_string("JFK MERIT")
        assert len(segments) == 1
        assert segments[0].from_point == "JFK"
        assert segments[0].to_point == "MERIT"

    def test_expand_route_string_short(self, routing_navdb):
        """Test expanding too-short route string."""
        segments = routing_navdb.expand_route_string("JFK")
        assert segments == []

    def test_expand_route_string_direct_keyword(self, routing_navdb):
        """Test DIRECT keyword in route string."""
        segments = routing_navdb.expand_route_string("JFK DIRECT MERIT")
        assert len(segments) == 1

    def test_expand_route_string_complex(self, routing_navdb):
        """Test complex route string."""
        segments = routing_navdb.expand_route_string("COATE J80 MERIT DCT CCC")
        # Should have airway segments + direct segment
        assert len(segments) >= 3


class TestNavigationDatabaseLoadDefault:
    """Tests for loading default navigation data."""

    def test_load_default_data(self):
        """Test loading default NYC metro data."""
        navdb = NavigationDatabase()
        navdb.load_default_data()

        stats = navdb.stats
        assert stats.fix_count > 0
        assert stats.navaid_count > 0
        assert stats.airway_count > 0
        assert stats.sid_count > 0
        assert stats.star_count > 0
        assert stats.approach_count > 0

    def test_load_default_has_nyc_fixes(self):
        """Test default data includes NYC fixes."""
        navdb = NavigationDatabase()
        navdb.load_default_data()

        # Check for known NYC fixes
        assert navdb.get_fix("MERIT") is not None
        assert navdb.get_fix("COATE") is not None
        assert navdb.get_fix("LENDY") is not None

    def test_load_default_has_nyc_navaids(self):
        """Test default data includes NYC navaids."""
        navdb = NavigationDatabase()
        navdb.load_default_data()

        # Check for known NYC navaids
        assert navdb.get_navaid("JFK") is not None
        assert navdb.get_navaid("LGA") is not None
        assert navdb.get_navaid("EWR") is not None

    def test_load_default_has_jfk_procedures(self):
        """Test default data includes JFK procedures."""
        navdb = NavigationDatabase()
        navdb.load_default_data()

        # Check for JFK SIDs
        jfk_sids = navdb.get_sids_for_airport("KJFK")
        assert len(jfk_sids) > 0

        # Check for JFK STARs
        jfk_stars = navdb.get_stars_for_airport("KJFK")
        assert len(jfk_stars) > 0

        # Check for JFK approaches
        jfk_approaches = navdb.get_approaches_for_airport("KJFK")
        assert len(jfk_approaches) > 0

    def test_load_default_has_airways(self):
        """Test default data includes sample airways."""
        navdb = NavigationDatabase()
        navdb.load_default_data()

        # Check for J80 jet route
        j80 = navdb.get_airway("J80")
        assert j80 is not None
        assert j80.airway_type == AirwayType.JET

        # Check for V16 victor airway
        v16 = navdb.get_airway("V16")
        assert v16 is not None
        assert v16.airway_type == AirwayType.VICTOR

    def test_load_default_repr(self):
        """Test database repr after loading data."""
        navdb = NavigationDatabase()
        navdb.load_default_data()
        repr_str = repr(navdb)

        # Should show non-zero counts
        assert "fixes=" in repr_str
        assert "navaids=" in repr_str
        assert "airways=" in repr_str
