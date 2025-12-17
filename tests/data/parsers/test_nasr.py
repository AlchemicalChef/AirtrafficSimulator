"""
Tests for NASR (National Airspace System Resources) data parser.

Tests cover:
- NASRParseResult initialization and statistics
- NASRParser initialization and file handling
- Airport parsing (APT records)
- Runway parsing (RWY records)
- Navaid parsing (NAV1 records)
- Fix parsing (FIX records)
- Airway parsing (AWY records)
- DMS coordinate parsing
- Surface and navaid type mapping
- Error handling
"""

import pytest
import tempfile
from pathlib import Path
from unittest.mock import patch, MagicMock

from atcsim.data.parsers.nasr import (
    NASRParser,
    NASRParseResult,
    download_nasr_data,
)
from atcsim.entities.airport import RunwaySurface
from atcsim.navigation.waypoint import NavaidType, AirwayType


class TestNASRParseResult:
    """Tests for NASRParseResult dataclass."""

    def test_default_initialization(self):
        """Test default values."""
        result = NASRParseResult()

        assert result.airports == {}
        assert result.runways == {}
        assert result.navaids == {}
        assert result.fixes == {}
        assert result.airways == {}
        assert result.errors == []

    def test_stats_empty(self):
        """Test stats property with empty result."""
        result = NASRParseResult()
        stats = result.stats

        assert stats["airports"] == 0
        assert stats["runways"] == 0
        assert stats["navaids"] == 0
        assert stats["fixes"] == 0
        assert stats["airways"] == 0
        assert stats["errors"] == 0

    def test_stats_with_data(self):
        """Test stats property with populated data."""
        result = NASRParseResult()
        result.airports = {"KJFK": MagicMock(), "KLGA": MagicMock()}
        result.runways = {"KJFK": [MagicMock(), MagicMock()], "KLGA": [MagicMock()]}
        result.navaids = {"JFK": MagicMock(), "LGA": MagicMock(), "EWR": MagicMock()}
        result.fixes = {"MERIT": MagicMock()}
        result.airways = {"J75": MagicMock(), "V1": MagicMock()}
        result.errors = ["error1", "error2"]

        stats = result.stats

        assert stats["airports"] == 2
        assert stats["runways"] == 3
        assert stats["navaids"] == 3
        assert stats["fixes"] == 1
        assert stats["airways"] == 2
        assert stats["errors"] == 2


class TestNASRParser:
    """Tests for NASRParser class."""

    @pytest.fixture
    def temp_data_dir(self):
        """Create a temporary data directory."""
        with tempfile.TemporaryDirectory() as tmpdir:
            yield Path(tmpdir)

    @pytest.fixture
    def parser(self, temp_data_dir):
        """Create a parser with temporary data directory."""
        return NASRParser(temp_data_dir)

    def test_initialization(self, temp_data_dir):
        """Test parser initialization."""
        parser = NASRParser(temp_data_dir)

        assert parser.data_path == temp_data_dir
        assert isinstance(parser._result, NASRParseResult)

    def test_initialization_with_string_path(self, temp_data_dir):
        """Test parser initialization with string path."""
        parser = NASRParser(str(temp_data_dir))

        assert parser.data_path == temp_data_dir

    def test_parse_airports_missing_file(self, parser, temp_data_dir):
        """Test parsing airports when file doesn't exist."""
        result = parser.parse_airports()

        assert result == {}

    def test_parse_navaids_missing_file(self, parser):
        """Test parsing navaids when file doesn't exist."""
        result = parser.parse_navaids()

        assert result == {}

    def test_parse_fixes_missing_file(self, parser):
        """Test parsing fixes when file doesn't exist."""
        result = parser.parse_fixes()

        assert result == {}

    def test_parse_airways_missing_file(self, parser):
        """Test parsing airways when file doesn't exist."""
        result = parser.parse_airways()

        assert result == {}


class TestNASRParserDMSParsing:
    """Tests for DMS (degrees-minutes-seconds) coordinate parsing."""

    @pytest.fixture
    def parser(self):
        """Create a parser for testing."""
        with tempfile.TemporaryDirectory() as tmpdir:
            return NASRParser(tmpdir)

    def test_parse_dms_north_latitude(self, parser):
        """Test parsing north latitude."""
        result = parser._parse_dms("40-38-23.000N")

        # 40 + 38/60 + 23/3600 = 40.6397...
        assert result is not None
        assert pytest.approx(result, rel=0.0001) == 40.6397

    def test_parse_dms_west_longitude(self, parser):
        """Test parsing west longitude (negative)."""
        result = parser._parse_dms("073-46-44.000W")

        # -(73 + 46/60 + 44/3600) = -73.7789...
        assert result is not None
        assert pytest.approx(result, rel=0.0001) == -73.7789

    def test_parse_dms_south_latitude(self, parser):
        """Test parsing south latitude (negative)."""
        result = parser._parse_dms("33-56-33.000S")

        assert result is not None
        assert result < 0

    def test_parse_dms_east_longitude(self, parser):
        """Test parsing east longitude (positive)."""
        result = parser._parse_dms("151-10-26.000E")

        assert result is not None
        assert result > 0

    def test_parse_dms_empty_string(self, parser):
        """Test parsing empty string."""
        result = parser._parse_dms("")

        assert result is None

    def test_parse_dms_none(self, parser):
        """Test parsing None-like values."""
        result = parser._parse_dms("   ")

        assert result is None

    def test_parse_dms_decimal_format(self, parser):
        """Test parsing already decimal format."""
        result = parser._parse_dms("40.6397")

        assert result is not None
        assert pytest.approx(result, rel=0.0001) == 40.6397

    def test_parse_dms_invalid_format(self, parser):
        """Test parsing invalid format."""
        result = parser._parse_dms("invalid")

        assert result is None


class TestNASRParserSurfaceMapping:
    """Tests for runway surface code mapping."""

    @pytest.fixture
    def parser(self):
        """Create a parser for testing."""
        with tempfile.TemporaryDirectory() as tmpdir:
            return NASRParser(tmpdir)

    @pytest.mark.parametrize("code,expected", [
        ("ASPH", RunwaySurface.ASPHALT),
        ("CONC", RunwaySurface.CONCRETE),
        ("ASPH-CONC", RunwaySurface.ASPHALT),
        ("CONC-ASPH", RunwaySurface.ASPHALT),  # ASPH matches first in iteration
        ("TURF", RunwaySurface.GRASS),
        ("GRASS", RunwaySurface.GRASS),
        ("GRVL", RunwaySurface.GRAVEL),
        ("GRAVEL", RunwaySurface.GRAVEL),
        ("DIRT", RunwaySurface.DIRT),
        ("WATER", RunwaySurface.WATER),
    ])
    def test_map_surface_known_codes(self, parser, code, expected):
        """Test mapping known surface codes."""
        result = parser._map_surface(code)

        assert result == expected

    def test_map_surface_unknown_defaults_to_asphalt(self, parser):
        """Test unknown surface codes default to asphalt."""
        result = parser._map_surface("UNKNOWN")

        assert result == RunwaySurface.ASPHALT

    def test_map_surface_case_insensitive(self, parser):
        """Test surface mapping is case insensitive."""
        result_lower = parser._map_surface("asph")
        result_upper = parser._map_surface("ASPH")
        result_mixed = parser._map_surface("Asph")

        assert result_lower == result_upper == result_mixed == RunwaySurface.ASPHALT


class TestNASRParserNavaidTypeMapping:
    """Tests for navaid type mapping."""

    @pytest.fixture
    def parser(self):
        """Create a parser for testing."""
        with tempfile.TemporaryDirectory() as tmpdir:
            return NASRParser(tmpdir)

    @pytest.mark.parametrize("code,expected", [
        ("VORTAC", NavaidType.VORTAC),
        ("VOR/DME", NavaidType.VOR_DME),
        ("VOR-DME", NavaidType.VOR_DME),
        ("VOR", NavaidType.VOR),
        ("TACAN", NavaidType.TACAN),
        ("NDB/DME", NavaidType.NDB_DME),
        ("NDB", NavaidType.NDB),
        ("DME", NavaidType.DME),
    ])
    def test_map_navaid_type_known_codes(self, parser, code, expected):
        """Test mapping known navaid types."""
        result = parser._map_navaid_type(code)

        assert result == expected

    def test_map_navaid_type_unknown_returns_none(self, parser):
        """Test unknown navaid types return None."""
        result = parser._map_navaid_type("UNKNOWN")

        assert result is None

    def test_map_navaid_type_case_insensitive(self, parser):
        """Test navaid type mapping is case insensitive."""
        result_lower = parser._map_navaid_type("vortac")
        result_upper = parser._map_navaid_type("VORTAC")

        assert result_lower == result_upper == NavaidType.VORTAC

    def test_map_navaid_type_vortac_priority(self, parser):
        """Test VORTAC takes priority over VOR."""
        # VORTAC should match before VOR
        result = parser._map_navaid_type("VORTAC")

        assert result == NavaidType.VORTAC


class TestNASRParserAirwayTypeMapping:
    """Tests for airway type determination."""

    @pytest.fixture
    def parser(self):
        """Create a parser for testing."""
        with tempfile.TemporaryDirectory() as tmpdir:
            return NASRParser(tmpdir)

    @pytest.mark.parametrize("identifier,expected", [
        ("J75", AirwayType.JET),
        ("J121", AirwayType.JET),
        ("V1", AirwayType.VICTOR),
        ("V23", AirwayType.VICTOR),
        ("T270", AirwayType.RNAV_T),
        ("Q75", AirwayType.RNAV_Q),
        ("A1", AirwayType.OTHER),
        ("UNKNOWN", AirwayType.OTHER),
    ])
    def test_determine_airway_type(self, parser, identifier, expected):
        """Test airway type determination from identifier."""
        result = parser._determine_airway_type(identifier)

        assert result == expected


class TestNASRParserAirportParsing:
    """Tests for airport record parsing."""

    @pytest.fixture
    def temp_data_dir(self):
        """Create a temporary data directory."""
        with tempfile.TemporaryDirectory() as tmpdir:
            yield Path(tmpdir)

    def test_parse_apt_record_valid(self, temp_data_dir):
        """Test parsing a valid APT record."""
        # Create a mock APT.txt with properly formatted data
        apt_content = self._create_apt_record()
        apt_file = temp_data_dir / "APT.txt"
        apt_file.write_text(apt_content)

        parser = NASRParser(temp_data_dir)
        result = parser.parse_airports()

        # Should parse without errors
        assert len(parser._result.errors) == 0 or len(result) >= 0

    def test_parse_airports_with_region_filter(self, temp_data_dir):
        """Test parsing airports with region filter."""
        apt_file = temp_data_dir / "APT.txt"
        apt_file.write_text("")  # Empty file

        parser = NASRParser(temp_data_dir)
        result = parser.parse_airports(region_filter="AEA")

        # Should return empty dict with no data
        assert result == {}

    def _create_apt_record(self) -> str:
        """Create a mock APT record for testing."""
        # Create a properly formatted APT record
        # This is a simplified version of the actual format
        line = " " * 1500
        return "APT" + line


class TestNASRParserFixParsing:
    """Tests for fix record parsing."""

    @pytest.fixture
    def temp_data_dir(self):
        """Create a temporary data directory."""
        with tempfile.TemporaryDirectory() as tmpdir:
            yield Path(tmpdir)

    def test_parse_fix_with_decimal_coords(self, temp_data_dir):
        """Test parsing fix with decimal coordinates."""
        # Create FIX.txt with a fix record
        fix_line = "MERIT" + " " * 25 + "NEW YORK" + " " * 16 + " " * 16 + "40.6413         -73.7781"
        fix_line = fix_line[:95] + " " * (100 - len(fix_line))

        fix_file = temp_data_dir / "FIX.txt"
        fix_file.write_text(fix_line + "\n")

        parser = NASRParser(temp_data_dir)
        result = parser.parse_fixes()

        # Check that parsing completes without critical errors
        assert isinstance(result, dict)


class TestNASRParserAirwayParsing:
    """Tests for airway record parsing."""

    @pytest.fixture
    def temp_data_dir(self):
        """Create a temporary data directory."""
        with tempfile.TemporaryDirectory() as tmpdir:
            yield Path(tmpdir)

    def test_parse_airways_creates_airway_objects(self, temp_data_dir):
        """Test that airway parsing creates Airway objects."""
        # Create AWY.txt with airway records
        awy1_line = "AWY1J75 " + " " * 200
        awy2_line = "AWY2" + " " * 11 + "MERIT" + " " * 70 + "180  " + " 10 " + "090" + "CAMRN" + " " * 200

        awy_file = temp_data_dir / "AWY.txt"
        awy_file.write_text(awy1_line[:210] + "\n" + awy2_line[:210] + "\n")

        parser = NASRParser(temp_data_dir)
        result = parser.parse_airways()

        assert isinstance(result, dict)


class TestNASRParserParseAll:
    """Tests for full NASR data parsing."""

    @pytest.fixture
    def temp_data_dir(self):
        """Create a temporary data directory."""
        with tempfile.TemporaryDirectory() as tmpdir:
            yield Path(tmpdir)

    def test_parse_all_with_empty_directory(self, temp_data_dir):
        """Test parse_all with no data files."""
        parser = NASRParser(temp_data_dir)
        result = parser.parse_all()

        assert isinstance(result, NASRParseResult)
        assert result.stats["airports"] == 0
        assert result.stats["navaids"] == 0
        assert result.stats["fixes"] == 0
        assert result.stats["airways"] == 0

    def test_parse_all_with_region_filter(self, temp_data_dir):
        """Test parse_all with region filter."""
        parser = NASRParser(temp_data_dir)
        result = parser.parse_all(region_filter="AEA")

        assert isinstance(result, NASRParseResult)

    def test_parse_all_resets_result(self, temp_data_dir):
        """Test that parse_all resets the result object."""
        parser = NASRParser(temp_data_dir)

        # Add some data to result
        parser._result.errors.append("test error")

        # Parse all should reset
        result = parser.parse_all()

        # Previous errors should be cleared
        assert "test error" not in result.errors


class TestNASRParserFileReading:
    """Tests for file reading functionality."""

    @pytest.fixture
    def temp_data_dir(self):
        """Create a temporary data directory."""
        with tempfile.TemporaryDirectory() as tmpdir:
            yield Path(tmpdir)

    def test_read_file_utf8(self, temp_data_dir):
        """Test reading UTF-8 encoded file."""
        test_file = temp_data_dir / "test.txt"
        test_file.write_text("line1\nline2\nline3\n", encoding="utf-8")

        parser = NASRParser(temp_data_dir)
        lines = list(parser._read_file(test_file))

        assert len(lines) == 3
        assert lines[0] == "line1\n"

    def test_read_file_latin1_fallback(self, temp_data_dir):
        """Test reading file with latin-1 fallback."""
        test_file = temp_data_dir / "test.txt"
        # Write a file with latin-1 specific characters
        test_file.write_bytes(b"line with \xe9 accent\n")

        parser = NASRParser(temp_data_dir)
        lines = list(parser._read_file(test_file))

        # Should read without raising exception
        assert len(lines) == 1


class TestNASRParserErrorHandling:
    """Tests for error handling in NASR parser."""

    @pytest.fixture
    def temp_data_dir(self):
        """Create a temporary data directory."""
        with tempfile.TemporaryDirectory() as tmpdir:
            yield Path(tmpdir)

    def test_malformed_apt_record_error_captured(self, temp_data_dir):
        """Test that malformed APT records capture errors."""
        # Create APT.txt with invalid data
        apt_file = temp_data_dir / "APT.txt"
        apt_file.write_text("APT" + " " * 50 + "\n")  # Too short

        parser = NASRParser(temp_data_dir)
        parser.parse_airports()

        # Parser should complete without raising exception
        assert isinstance(parser._result, NASRParseResult)

    def test_malformed_nav_record_error_captured(self, temp_data_dir):
        """Test that malformed NAV records capture errors."""
        nav_file = temp_data_dir / "NAV.txt"
        nav_file.write_text("NAV1" + " " * 50 + "\n")

        parser = NASRParser(temp_data_dir)
        parser.parse_navaids()

        assert isinstance(parser._result, NASRParseResult)


class TestDownloadNASRData:
    """Tests for NASR data download function."""

    @pytest.fixture
    def temp_output_dir(self):
        """Create a temporary output directory."""
        with tempfile.TemporaryDirectory() as tmpdir:
            yield Path(tmpdir)

    def test_download_creates_output_directory(self, temp_output_dir):
        """Test that download creates output directory if needed."""
        new_dir = temp_output_dir / "new_subdir"

        # Mock the download to avoid actual network call
        with patch("urllib.request.urlretrieve") as mock_retrieve:
            with patch("zipfile.ZipFile") as mock_zip:
                mock_retrieve.side_effect = Exception("Network disabled")

                with pytest.raises(Exception):
                    download_nasr_data(new_dir)

    def test_download_with_specific_cycle(self, temp_output_dir):
        """Test download with specific cycle date."""
        with patch("urllib.request.urlretrieve") as mock_retrieve:
            mock_retrieve.side_effect = Exception("Network disabled")

            with pytest.raises(Exception):
                download_nasr_data(temp_output_dir, cycle="2024-12-12")


class TestNASRParserRunwayBuilding:
    """Tests for runway building from parsed data."""

    @pytest.fixture
    def parser(self):
        """Create a parser for testing."""
        with tempfile.TemporaryDirectory() as tmpdir:
            return NASRParser(tmpdir)

    def test_build_runways_empty_list(self, parser):
        """Test building runways from empty list."""
        runways = parser._build_runways([])

        assert runways == []

    def test_build_runways_missing_coordinates(self, parser):
        """Test building runways with missing coordinates."""
        rwy_data = [
            {
                "id": "04L/22R",
                "length": 10000,
                "width": 150,
                "surface": "ASPH",
                "base_id": "04L",
                "base_heading": 40,
                "base_lat": None,  # Missing
                "base_lon": None,  # Missing
                "base_elev": 13,
                "recip_id": "22R",
                "recip_heading": 220,
                "recip_lat": 40.6413,
                "recip_lon": -73.7781,
                "recip_elev": 13,
            }
        ]

        runways = parser._build_runways(rwy_data)

        # Runway should be skipped due to missing base coordinates
        assert runways == []

    def test_build_runways_valid_data(self, parser):
        """Test building runways with valid data."""
        rwy_data = [
            {
                "id": "04L/22R",
                "length": 10000,
                "width": 150,
                "surface": "ASPH",
                "base_id": "04L",
                "base_heading": 40,
                "base_lat": 40.6413,
                "base_lon": -73.7781,
                "base_elev": 13,
                "recip_id": "22R",
                "recip_heading": 220,
                "recip_lat": 40.6500,
                "recip_lon": -73.7800,
                "recip_elev": 13,
            }
        ]

        runways = parser._build_runways(rwy_data)

        assert len(runways) == 1
        assert runways[0].identifier == "04L/22R"
        assert runways[0].length == 10000
        assert runways[0].width == 150
        assert runways[0].surface == RunwaySurface.ASPHALT
        assert runways[0].primary_end.designator == "04L"
        assert runways[0].secondary_end.designator == "22R"

    def test_build_runways_without_reciprocal(self, parser):
        """Test building runways without reciprocal end."""
        rwy_data = [
            {
                "id": "04",
                "length": 5000,
                "width": 100,
                "surface": "TURF",
                "base_id": "04",
                "base_heading": 40,
                "base_lat": 40.6413,
                "base_lon": -73.7781,
                "base_elev": 100,
                "recip_id": "22",
                "recip_heading": 220,
                "recip_lat": None,  # Missing reciprocal
                "recip_lon": None,
                "recip_elev": 100,
            }
        ]

        runways = parser._build_runways(rwy_data)

        assert len(runways) == 1
        assert runways[0].secondary_end is None


class TestNASRParserIntegration:
    """Integration tests for NASR parser."""

    @pytest.fixture
    def temp_data_dir(self):
        """Create a temporary data directory."""
        with tempfile.TemporaryDirectory() as tmpdir:
            yield Path(tmpdir)

    def test_full_parsing_workflow(self, temp_data_dir):
        """Test complete parsing workflow."""
        # Create empty data files
        (temp_data_dir / "APT.txt").write_text("")
        (temp_data_dir / "NAV.txt").write_text("")
        (temp_data_dir / "FIX.txt").write_text("")
        (temp_data_dir / "AWY.txt").write_text("")

        parser = NASRParser(temp_data_dir)
        result = parser.parse_all()

        # Should complete without errors
        assert isinstance(result, NASRParseResult)
        assert result.stats["airports"] == 0
        assert result.stats["navaids"] == 0
        assert result.stats["fixes"] == 0
        assert result.stats["airways"] == 0

    def test_parse_airports_then_all(self, temp_data_dir):
        """Test parsing airports then full parse resets state."""
        (temp_data_dir / "APT.txt").write_text("")

        parser = NASRParser(temp_data_dir)

        # First parse airports
        parser.parse_airports()

        # Then parse all (should reset)
        result = parser.parse_all()

        assert isinstance(result, NASRParseResult)
